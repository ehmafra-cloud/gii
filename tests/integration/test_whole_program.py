"""Percurso inteiro: da pasta vazia à restauração, passando por todas as etapas (E7 e E13)."""

import shutil
from datetime import date

import pytest
import respx
from fixtures import at
from helpers import accept, clock_at, make_runner, open_state
from market import b3_line, save_b3
from phase2 import NEFIN, cot_json, daily_zip, h15_csv, registry_zip
from typer.testing import CliRunner

from gii.calc.exposure import values_by, weights
from gii.cli import app
from gii.core.config import load_config, load_env
from gii.data.asof import asof_series
from gii.data.db import database_path, open_db
from gii.portfolio.loader import parse_portfolio, save_version
from gii.portfolio.valuation import value_portfolio
from gii.report.bulletin import list_published
from gii.report.dossier import build_dossier
from gii.report.verify import run_checks
from gii.sources.quotes import Quotes

pytestmark = pytest.mark.integration
KEY = "chave-falsa-0123456789"
TESOURO = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
    "PU Compra Manha;PU Venda Manha;PU Base Manha\n"
    "Tesouro IPCA+;15/05/2035;04/01/2027;7,00;7,12;2000;1990;1990\n"
    "Tesouro IPCA+;15/08/2040;04/01/2027;7,20;7,32;1500;1490;1490\n"
    "Tesouro Prefixado;01/01/2029;04/01/2027;13,00;13,12;800;790;790\n"
    "Tesouro Prefixado;01/01/2032;04/01/2027;13,50;13,62;600;590;590\n"
)
PORTFOLIO = (
    "ticker;quantidade;moeda;classe\nConta;1000;BRL;caixa\nTesouro IPCA+ 2035;1;BRL;tesouro\n"
    "PETR4;100;BRL;acao\nXPTO3;5;BRL;acao"
)


def mock_sources() -> None:
    respx.get(host="api.bcb.gov.br").respond(json=[{"data": "04/01/2027", "valor": "5.4321"}])
    respx.get(host="olinda.bcb.gov.br").respond(json={"value": []})
    respx.get(host="www.tesourotransparente.gov.br").respond(text=TESOURO)
    respx.get(host="nefin.com.br").respond(text=NEFIN)
    respx.get(url__regex=r".*/inf_diario_fi_\d+\.zip").respond(content=daily_zip())
    respx.get(url__regex=r".*/registro_fundo_classe\.zip$").respond(
        content=registry_zip("1;1;11111111000111;9;C;F;Em Funcionamento Normal;Ações;N")
    )
    respx.get(url__regex=r".*/cad_fi\.csv$").respond(
        text="CNPJ_FUNDO;DENOM_SOCIAL;SIT;CLASSE;FUNDO_COTAS\n"
    )
    respx.get(host="www.federalreserve.gov").respond(content=h15_csv(["2027-01-04,4,4.6,5"]))
    respx.get(host="publicreporting.cftc.gov").respond(
        content=cot_json([("2026-12-29", "13874A", 1000, 300, 500)])
    )


SOURCES = (
    "bcb_sgs",
    "bcb_focus",
    "tesouro_direto",
    "nefin_factors",
    "cvm_informe_diario",
    "cvm_cadastro",
    "fed_board",
    "cftc_cot",
)


@respx.mock
def test_e7_3_whole_path(root, tmp_path_factory, monkeypatch):
    copy = tmp_path_factory.mktemp("copia") / "backup"
    (root / ".env").write_text(f"BRAPI_TOKEN={KEY}\nGII_BACKUP_DIR={copy}\n", "utf-8")
    mock_sources()
    untouched = {p: p.read_bytes() for n in ("configs", "docs", "src") for p in _files(root / n)}

    # Sem aceite, nenhuma requisição.
    assert "Nenhuma fonte liberada" in make_runner(root, clock_at(2027, 1, 4, 12)).update().message
    assert not respx.calls

    accept(root, clock_at(2027, 1, 5), *SOURCES)
    first = make_runner(root, clock_at(2027, 1, 5, 12)).update()
    assert first.status == "ok", first
    state = open_state(root, clock_at(2027, 1, 6))
    save_version(state, PORTFOLIO.encode(), date(2027, 1, 6), date(2027, 1, 6))
    second = make_runner(root, clock_at(2027, 1, 12, 12)).update()
    assert second.status == "ok" and "2027-S01" in second.message and "Backup" in second.message
    text = (list_published(root)[0].folder / "boletim.md").read_text("utf-8")
    assert "## Carteira" in text and "2 de 4 posições" in text

    now = clock_at(2027, 1, 12, 13)
    path = build_dossier(open_state(root, now), load_config(root), load_env(root))
    dossier = path.read_text("utf-8")
    for part in ("Instruções para a IA", "Meta Selic", "Lacunas conhecidas", "Minha pergunta"):
        assert part in dossier

    report = run_checks(open_state(root, now), load_config(root), load_env(root))
    failed = {c.name for c in report.checks if c.state == "FALHOU"}
    assert failed <= {"Posicionamento", "IPCA do mês (%)", "Fundos por classe"}, report.checks

    with open_db(database_path(root)) as con:
        before = asof_series(con, "bcb_sgs:1", now.now())["value"].tolist()
    make_runner(root, clock_at(2027, 1, 13, 12)).update()  # novo backup, com o dossiê
    shutil.rmtree(root / "dados")
    shutil.rmtree(root / "resultados")
    restored = CliRunner().invoke(app, ["restore", str(copy)])
    assert restored.exit_code == 0, restored.output
    with open_db(database_path(root)) as con:
        assert asof_series(con, "bcb_sgs:1", now.now())["value"].tolist() == before
    assert list_published(root)[0].intact and path.exists()

    # T12 e T13: nenhuma chave gravada, nenhum arquivo do programa mudou.
    for name in ("dados", "logs", "resultados"):
        for file in _files(root / name):
            assert KEY.encode() not in file.read_bytes(), file
    assert {p: p.read_bytes() for p in untouched} == untouched


def _files(folder):
    return [p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts]


@respx.mock
def test_e7_2_restricted_prices_never_reach_the_dossier(root, monkeypatch):
    """Nem o preço consultado na hora, nem o do arquivo da B3, nem com valores em reais."""
    mock_sources()
    accept(root, clock_at(2027, 1, 5), "bcb_sgs", "tesouro_direto")
    make_runner(root, clock_at(2027, 1, 5, 12)).update()
    folder = root / "precos"
    monkeypatch.setenv("GII_PRICES_DIR", str(folder))
    save_b3(folder, 2027, [b3_line("PETR4", date(2027, 1, 5), 37.41)])
    state = open_state(root, clock_at(2027, 1, 6, 12))
    lines = PORTFOLIO + "\nVALE3;10;BRL;acao"
    save_version(state, lines.encode(), date(2027, 1, 6), date(2027, 1, 6))
    positions = parse_portfolio(lines.encode(), date(2027, 1, 6))
    quotes = Quotes(at(2027, 1, 6, 12), frozenset({"VALE3"}), {"VALE3": 61.87})
    with open_db(database_path(root)) as con:
        live = value_portfolio(con, positions, at(2027, 1, 6, 12), None, quotes)
    config, env = load_config(root), load_env(root)
    texts = [
        build_dossier(state, config, env, with_values=True).read_text("utf-8"),
        build_dossier(state, config, env, with_values=True, valuation=live).read_text("utf-8"),
    ]
    assert "PETR4" in texts[0] and "VALE3" in texts[1]
    for text in texts:
        for price in ("37,41", "37.41", "61,87", "61.87"):
            assert price not in text, price
        # Sem a quantidade, o valor da classe não deixa deduzir o preço.
        assert "quantidade" not in text.lower() and "| PETR4 | " in texts[0]
    assert "XPTO3: sem preço" in texts[0] and "Valor total" in texts[0]
    names = sorted(p.name for p in (root / "resultados/dossies").iterdir())
    assert names == ["2027-01-06_dossie-2.md", "2027-01-06_dossie.md"]
    assert weights(values_by(live, "ativo"))


def test_dossier_and_verify_work_on_an_empty_program(root):
    runner = CliRunner()
    done = runner.invoke(app, ["dossier"])
    assert done.exit_code == 0 and "sai do seu computador" in done.output
    text = next((root / "resultados/dossies").iterdir()).read_text("utf-8")
    assert "Nenhuma carteira enviada" in text and "Pendente" in text
    checked = runner.invoke(app, ["verify"])
    assert checked.exit_code == 0 and "PENDENTE" in checked.output


@respx.mock
def test_verify_shows_what_is_wrong(root):
    mock_sources()
    respx.get(host="nefin.com.br").respond(text="Data,Outra\n2026-01-01,1\n")
    accept(root, clock_at(2027, 1, 5), "bcb_sgs", "nefin_factors")
    assert make_runner(root, clock_at(2027, 1, 5, 12)).update().status == "partial"
    clock = clock_at(2027, 1, 6)
    report = run_checks(open_state(root, clock), load_config(root), load_env(root))
    found = {c.name: c for c in report.checks}
    assert found["NEFIN (USP), fatores de risco do Brasil"].state == "FALHOU"
    assert "faltam colunas" in found["NEFIN (USP), fatores de risco do Brasil"].detail
    assert found["Dólar (R$)"].state == "OK" and found["Backup"].state == "PENDENTE"
    assert "FALHOU" in report.path.read_text("utf-8") and report.failed >= 1
