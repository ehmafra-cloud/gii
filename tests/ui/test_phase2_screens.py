"""Telas da fase 2 com dados sintéticos, inclusive o que elas NÃO podem mostrar."""

import re
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest
from fixtures import read, save_sgs, save_tesouro
from helpers import accept, open_state
from market import b3_line, save_b3, weekdays
from phase2 import (
    bls_json,
    cot_json,
    daily_zip,
    fake_factors,
    h15_csv,
    nefin_csv,
    registry_zip,
    xlsx,
)
from test_capture_screens import values
from test_explorer import metrics
from test_screens import open_screen

from gii.core.clock import Clock, to_local
from gii.core.config import load_config, load_env
from gii.data.vault import save_capture
from gii.thesis.store import list_theses
from gii.validation.registry import list_experiments, register, run_development
from gii.validation.stats import net_series

pytestmark = pytest.mark.ui
FUND = "CLASSES - FIF;11.111.111/0001-11;;{day};1;1.0;{worth};{inflow};0;3"


def save(root, source_id, resource, ext, content) -> None:
    when = Clock().now() - timedelta(hours=1)
    save_capture(root, source_id, resource, ext, content, when, "https://x", "teste")


@pytest.fixture
def today(root):
    return to_local(Clock().now()).date()


def tables(screen) -> str:
    return " ".join(frame.value.to_string() for frame in screen.dataframe)


def click(screen, label):
    return next(b for b in screen.button if b.label == label).click().run(timeout=120)


def test_interest_screen(root, today):
    now = Clock().now()
    day = f"{today - timedelta(days=1):%d/%m/%Y}"
    save_sgs(root, now - timedelta(hours=2), [(day, "15.00")], code=432)
    lines = [
        f"{name};01/01/{today.year + years};{day};{rate};1;1;1;1"
        for name, years, rate in (
            ("Tesouro Prefixado", 2, "13,00"),
            ("Tesouro Prefixado", 6, "14,00"),
            ("Tesouro IPCA+", 3, "7,00"),
            ("Tesouro IPCA+", 9, "7,00"),
        )
    ]
    save_tesouro(root, now - timedelta(hours=2), lines)
    read(root)
    screen = open_screen("juros")
    assert not screen.exception and not screen.error
    assert metrics(screen)["Meta Selic"] == "15,00%"
    assert "não é a ETTJ da ANBIMA" in values(screen.caption)
    assert "Inflação implícita" in tables(screen)


def test_funds_screen(root, today):
    days = weekdays(today - timedelta(days=1), 3)
    rows = [FUND.format(day=d.isoformat(), worth=1e9, inflow=2e6 * n) for n, d in enumerate(days)]
    save(root, "cvm_informe_diario", "inf_diario_202612", "zip", daily_zip(*rows))
    registry = registry_zip("1;1;11111111000111;9;C;F;Em Funcionamento Normal;Ações;N")
    save(root, "cvm_cadastro", "registro_fundo_classe", "zip", registry)
    read(root)
    screen = open_screen("fundos")
    assert not screen.exception and not screen.error
    assert "Ações" in tables(screen) and "+6,0" in tables(screen)
    assert "100,0% está nas classes" in values(screen.caption)


def test_usa_screen(root, today):
    year = today.year
    months = [(str(year - 1), f"M{m:02d}", str(300 + m)) for m in range(1, 13)]
    older = [(str(year - 2), f"M{m:02d}", str(290 + m)) for m in range(1, 13)]
    for code in ("CUUR0000SA0", "CUUR0000SA0L1E", "LNS14000000", "CES0000000001"):
        save(root, "bls", f"serie_{code.lower()}", "json", bls_json(code, months + older))
    save(root, "fed_board", "h15_tesouro", "csv", h15_csv([f"{today:%Y-%m-%d},4.0,4.6,5.0"]))
    sheet = xlsx(
        [
            ["DATE", "ROUTPUT26M2", "ROUTPUT26M5"],
            ["2025:Q3", 100, 100],
            ["2025:Q4", 101, 102],
        ]
    )
    save(root, "philly_rtdsm", "routputmvqd", "xlsx", sheet)
    read(root)
    screen = open_screen("macro_eua")
    assert not screen.exception and not screen.error
    shown = metrics(screen)
    assert shown["Inflação em 12 meses"] == "3,31%"  # 312 / 302
    assert shown["Diferença, 10 menos 2 anos"] == "+0,60 p.p."
    assert "+4,1%" in tables(screen) and "+8,2%" in tables(screen)
    text = values(screen.caption)
    # E11, teste 3: atribuições obrigatórias na tela.
    assert "BLS.gov cannot vouch" in text and "Board of Governors" in text
    assert "Federal Reserve Bank of Philadelphia" in text
    assert "A fonte publica as versões" in text and "Só as versões que o GII capturou" in text


def test_positioning_screen_shows_both_dates_and_breaks(root, today):
    tuesday = today - timedelta(days=(today.weekday() - 1) % 7 + 7)
    weeks = [tuesday - timedelta(days=7 * n) for n in range(3)]
    rows = [(d.isoformat(), "13874A", 1000, 300 + 10 * n, 500) for n, d in enumerate(weeks)]
    save(root, "cftc_cot", "tff_futuros", "json", cot_json(rows))
    read(root)
    screen = open_screen("posicionamento")
    assert not screen.exception and not screen.error
    assert metrics(screen)["Posição líquida"] == "-20,0%"
    text = values(screen.markdown)
    assert f"Data de referência:** {tuesday:%d/%m/%Y}" in text and "Conhecido pelo GII em" in text
    assert "Commodity Futures" in values(screen.caption)
    screen.text_input[0].set_value("Aviso de teste")
    click(screen, "Anotar")
    record = open_state(root, Clock()).read("rupturas")[0]
    assert record["motivo"] == "Aviso de teste" and record["contrato"] == "13874A"
    assert not open_screen("posicionamento").exception


def test_changes_screen(root, today):
    days = weekdays(today - timedelta(days=1), 300)
    steady = 30 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.005, 300)))
    steady[-1] = steady[-2] * 1.10
    for year in {d.year for d in days}:
        lines = [
            b3_line("BOVA11", d, float(p))
            for d, p in zip(days, steady, strict=True)
            if d.year == year
        ]
        save_b3(root / "usuario" / "Downloads", year, lines)
    screen = open_screen("mudancas")
    assert not screen.exception and not screen.error
    text = values(screen.markdown)
    assert "BOVA11.SA. Variação fora do padrão" in text and "convites a investigar" in text
    assert "Causa indeterminada" in values(screen.caption)


def test_thesis_screen_creates_and_charges(root, today):
    screen = open_screen("teses")
    click(screen, "Gravar")
    assert "falta preencher" in values(screen.error)
    screen = open_screen("teses")
    screen.text_input[0].set_value("Minha ideia")
    for area in screen.text_area:
        area.set_value("texto")
    click(screen, "Gravar")
    assert not screen.exception and "Tese gravada: Minha ideia, versão 1." in values(screen.success)
    # E12, teste 3: vencida sem avaliação aparece em destaque.
    path = next((root / "dados/estado/teses").rglob("v0001.json"))
    text = re.sub(r'"vencimento": "[^"]+"', '"vencimento": "2020-01-01"', path.read_text("utf-8"))
    path.write_text(text, "utf-8")
    screen = open_screen("teses")
    assert "Teses vencidas, esperando avaliação" in values(screen.warning)
    for radio in screen.radio:
        radio.set_value("sim")
    click(screen, "Gravar avaliação")
    assert not screen.exception
    assert list_theses(root)[0].avaliacao["cenario"] == "sim"


# -------------------------------------------------------- sinais e laboratório


@pytest.fixture
def factors(root) -> pd.DataFrame:
    data = fake_factors(27, 1.5, 4)
    data = data[data.index <= "2026-06-30"]
    save(root, "nefin_factors", "fatores_diarios", "csv", nefin_csv(data))
    accept(root, Clock(), "nefin_factors")
    read(root)
    return data


def everything(screen) -> str:
    kinds = ("markdown", "caption", "warning", "info", "header", "subheader", "success", "error")
    parts = [values(getattr(screen, kind)) for kind in kinds]
    return " ".join([*parts, *map(str, metrics(screen).values()), tables(screen)])


def test_e8_5_signals_screen_never_shows_performance(root, factors):
    screen = open_screen("sinais")
    assert not screen.exception and not screen.error
    shown = metrics(screen)
    assert set(shown) == {"Última data do NEFIN", "Atraso", "Volatilidade recente", "Peso atual"}
    assert "Sinal não validado" in values(screen.warning)
    assert not screen.get("plotly_chart") and not screen.dataframe
    net = net_series(factors, load_config(root).experiment)
    wealth = (1 + net).cumprod()
    text = everything(screen)
    for number in (
        (wealth.iloc[-1] - 1) * 100,
        net.mean() / net.std() * 252**0.5,
        (wealth / wealth.cummax() - 1).min() * 100,
    ):
        assert f"{abs(number):.2f}".replace(".", ",") not in text
        assert f"{abs(number):.1f}%".replace(".", ",") not in text
    save_sgs(root, Clock().now() - timedelta(minutes=30), [("01/12/2026", "15")], code=432)
    read(root)
    options = open_screen("explorador").selectbox[0].options
    assert not any("NEFIN" in option for option in options)


def test_laboratory_screen_from_rule_to_decision(root, factors):
    screen = open_screen("laboratorio")
    assert not screen.exception and "Falta você escolher a regra" in values(screen.info)
    path = root / "configs/experimento.yaml"
    path.write_text(path.read_text("utf-8").replace("regra: null", "regra: moderada"), "utf-8")
    screen = click(open_screen("laboratorio"), "Registrar experimento")
    assert not screen.exception and "configuração está congelada" in values(screen.success)
    screen = click(screen, "Rodar o desenvolvimento")
    text = everything(screen)
    assert "Em validação" in text and "O que este resultado não prova" in text
    assert "versão revisada de hoje" in text
    assert not re.search(r"\b202[1-5]-\d\d-\d\d\b", text)  # nada do período reservado
    identifier = list_experiments(root)[0].id
    screen.text_input(key="confirmar_abertura").set_value("errado")
    assert "não confere" in values(click(screen, "Abrir agora").error)
    screen.text_input(key="confirmar_abertura").set_value(identifier)
    screen = click(screen, "Abrir agora")
    assert not screen.exception
    text = everything(screen)
    assert "Período inteiro" in text and "Poucos dados novos" in text
    assert "não uma prova de retorno" in text
    options = open_screen("explorador").selectbox[0].options
    assert any("NEFIN" in option for option in options)  # depois da abertura, pode


def test_weak_signal_can_be_marked_as_useful(root):
    data = fake_factors(27, -1.0, 4)
    save(root, "nefin_factors", "fatores_diarios", "csv", nefin_csv(data[data.index < "2026-07"]))
    accept(root, Clock(), "nefin_factors")
    read(root)
    path = root / "configs/experimento.yaml"
    path.write_text(path.read_text("utf-8").replace("regra: null", "regra: rigida"), "utf-8")
    config, state = load_config(root), open_state(root, Clock())
    run_development(state, config, register(state, config, load_env(root)).id)
    screen = open_screen("laboratorio")
    assert "Descartado" in values(screen.header)
    screen.text_input(key="motivo_util").set_value("mostra o custo")
    assert "Só contexto" in values(click(screen, "Marcar como útil").header)
    assert "Decisão no Laboratório: Só contexto" in values(open_screen("sinais").info)


def test_dossier_button_and_general_check(root):
    screen = open_screen("boletins")
    screen.text_area(key="pergunta_boletins").set_value("O que mudou?")
    screen = click(screen, "Gerar dossiê")
    assert not screen.exception and "Leia tudo antes" in values(screen.warning)
    assert "O que mudou?" in next((root / "resultados/dossies").iterdir()).read_text("utf-8")
    screen = click(open_screen("ajuda"), "Conferir tudo")
    assert not screen.exception and "PENDENTE" in tables(screen)
    assert list((root / "logs").glob("verificacao_*.md"))
