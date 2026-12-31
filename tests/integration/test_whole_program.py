"""Percurso inteiro: aceite, captura, pacote, resposta, backup e restauração. E a migração (N43)."""

import json
import shutil

import pytest
import respx
from fixtures import save_sgs
from helpers import accept, clock_at, make_runner, open_state
from phase2 import NEFIN, cot_json, daily_zip, h15_csv, registry_zip
from replies import answer, good_block
from typer.testing import CliRunner

from gii.cli import app
from gii.core.config import load_config, load_env
from gii.data.asof import asof_series
from gii.data.db import database_path, open_db
from gii.engine.run import build_package
from gii.package.publish import current_package
from gii.reply.inbox import receive
from gii.report.verify import run_checks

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
SOURCES = (
    "bcb_sgs",
    "bcb_focus",
    "tesouro_direto",
    "nefin_factors",
    "cvm_informe_diario",
    "cvm_cadastro",
    "cftc_cot",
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


def files(folder):
    return [p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts]


@respx.mock
def test_whole_path(root, tmp_path_factory):
    copy = tmp_path_factory.mktemp("copia") / "backup"
    (root / ".env").write_text(f"CONTATO_SEC={KEY}\nGII_BACKUP_DIR={copy}\n", "utf-8")
    mock_sources()
    untouched = {
        p: p.read_bytes() for n in ("configs", "docs", "src", "skill") for p in files(root / n)
    }
    # Sem aceite, nenhuma requisição.
    assert "Nenhuma fonte liberada" in make_runner(root, clock_at(2027, 1, 4, 12)).update().message
    assert not respx.calls

    accept(root, clock_at(2027, 1, 5), *SOURCES)
    first = make_runner(root, clock_at(2027, 1, 5, 12)).update()
    assert first.status == "ok" and "Backup" in first.message, first
    now = clock_at(2027, 1, 5, 13)
    state = open_state(root, now)
    done = build_package(state, load_config(root), load_env(root))
    assert done.status == "ok", done
    folder = current_package(root)
    assert folder.name == "GII_20270105_1000"
    panel = (folder / "01_painel.md").read_text("utf-8")
    assert "|br_dolar|5.43|" in panel and "|br_juro_pre_5a|" in panel
    block = good_block_without_forecast(folder)
    assert receive(state, answer(block), "colada").accepted

    report = run_checks(open_state(root, now), load_config(root), load_env(root))
    found = {c.name: c for c in report.checks}
    for name in ("Pacote atual", "Skill para o Claude", "Capturas íntegras", "Dólar (R$)"):
        assert found[name].state == "OK", found[name]
    assert "IPCA" in found["IPCA do mês (%)"].name

    with open_db(database_path(root)) as con:
        before = asof_series(con, "bcb_sgs:1", now.now())["value"].tolist()
    make_runner(root, clock_at(2027, 1, 6, 12)).update()  # novo backup, com a resposta
    shutil.rmtree(root / "dados")
    restored = CliRunner().invoke(app, ["restore", str(copy)])
    assert restored.exit_code == 0, restored.output
    with open_db(database_path(root)) as con:
        assert asof_series(con, "bcb_sgs:1", now.now())["value"].tolist() == before
    assert list((root / "dados/estado/respostas").glob("*.json"))

    # T12 e T13: nenhuma chave gravada, nenhum arquivo do programa mudou.
    for name in ("dados", "logs", "pacotes"):
        for file in files(root / name):
            assert KEY.encode() not in file.read_bytes(), file
    assert {p: p.read_bytes() for p in untouched} == untouched


def good_block_without_forecast(folder) -> dict:
    try:
        return good_block(folder) | {"previsoes": []}
    except StopIteration:  # com um dia de dados, não há alvo de inflação
        return {"esquema": "gii-resposta/1", "pacote": folder.name}


def test_empty_program_explains_what_to_do(root):
    runner = CliRunner()
    done = runner.invoke(app, ["package"])
    assert done.exit_code == 1 and "Aceite os termos" in done.output
    checked = runner.invoke(app, ["verify"])
    assert checked.exit_code == 0 and "PENDENTE" in checked.output
    assert "Nenhuma previsão" in runner.invoke(app, ["score"]).output
    assert "Nenhuma resposta nova" in runner.invoke(app, ["reply"]).output
    assert runner.invoke(app, ["quiz"]).exit_code == 1


@respx.mock
def test_verify_shows_what_is_wrong(root):
    mock_sources()
    respx.get(host="nefin.com.br").respond(text="Data,Outra\n2026-01-01,1\n")
    accept(root, clock_at(2027, 1, 5), "bcb_sgs", "nefin_factors")
    assert make_runner(root, clock_at(2027, 1, 5, 12)).update().status == "partial"
    report = run_checks(open_state(root, clock_at(2027, 1, 6)), load_config(root), load_env(root))
    found = {c.name: c for c in report.checks}
    assert found["NEFIN (USP), fatores de risco do Brasil"].state == "FALHOU"
    assert "faltam colunas" in found["NEFIN (USP), fatores de risco do Brasil"].detail
    assert found["Dólar (R$)"].state == "OK" and found["Backup"].state == "PENDENTE"
    assert "FALHOU" in report.path.read_text("utf-8") and report.failed >= 1


def test_n43_data_of_the_old_version_opens(root):
    """Aceites, tentativas, experimentos e capturas da 0.2.0 seguem valendo."""
    accept(root, clock_at(2026, 12, 30), "bcb_sgs")
    state = root / "dados/estado"
    old = {"at": "2026-12-30T12:00:00.000000+00:00", "run_id": "velho"}
    with (state / "termos.jsonl").open("a", encoding="utf-8") as file:
        for source in ("brapi_lista", "bea"):  # fontes que saíram do catálogo
            answers = {"terms_url": "https://x", "automation": "yes", "storage": "permanent"}
            file.write(json.dumps(old | {"source_id": source} | answers) + "\n")
        optional = {"source_id": "cvm_dfp", "enabled": "yes", "storage": "license_bound"}
        address = "https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp"
        file.write(json.dumps(old | optional | {"automation": "yes", "terms_url": address}) + "\n")
    (state / "execucoes.jsonl").write_text(
        json.dumps(old | {"event": "start", "kind": "bulletin"}) + "\n", "utf-8"
    )
    (state / "experimentos/A0-1").mkdir(parents=True)
    (state / "experimentos/A0-1/registro.json").write_text("{}", "utf-8")
    (root / "resultados/boletins").mkdir(parents=True)
    (root / "resultados/boletins/b.html").write_text("velho", "utf-8")
    save_sgs(root, clock_at(2026, 12, 30).now(), [("29/12/2026", "5.5")], code=1)
    with open_db(database_path(root)) as con:  # banco com a estrutura antiga
        con.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR NOT NULL)")
        con.execute("INSERT INTO meta VALUES ('schema_version', '2')")
        con.execute("CREATE TABLE prices (x INTEGER)")
    before = {p: p.read_bytes() for p in files(root / "dados/estado") if p.suffix != ".lock"}
    captures = {p: p.read_bytes() for p in files(root / "dados/brutos")}

    runner = CliRunner()
    listed = runner.invoke(app, ["terms", "list"]).output
    assert "bcb_sgs              Liberada" in listed and "cvm_dfp              Liberada" in listed
    assert runner.invoke(app, ["rebuild"]).exit_code == 0
    problems = [x for x in runner.invoke(app, ["verify"]).output.splitlines() if "FALHOU" in x]
    assert all("não apareceu no banco" in x for x in problems)  # só uma série foi guardada aqui
    done = runner.invoke(app, ["package"])
    assert done.exit_code == 0, done.output
    for path, content in before.items():
        assert path.read_bytes().startswith(content), path
    assert {p: p.read_bytes() for p in captures} == captures
