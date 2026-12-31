"""Fundos, EUA, teses e detecções: da captura ao resultado (E10, E11 e E12)."""

import json
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest
import respx
from fixtures import at, read, save_sgs, table
from helpers import accept, attempts, clock_at, make_runner, open_state
from phase2 import (
    CAD_FI,
    bls_json,
    cot_json,
    daily_zip,
    h15_csv,
    registry_zip,
    xlsx,
)
from test_bulletin import check, contents, publish_at

from gii.calc.funds import last_days, net_flow, split_flows
from gii.core.config import load_config
from gii.core.errors import GiiError
from gii.data.asof import asof_fund_flows, asof_series
from gii.data.db import database_path, open_db
from gii.data.vault import save_capture
from gii.sources.usa import BLS_SERIES
from gii.thesis.store import Thesis, list_theses, list_versions, save_thesis
from gii.validation.history import history_for_test

pytestmark = pytest.mark.integration
A, B, C = "11.111.111/0001-11", "22.222.222/0001-22", "33.333.333/0001-33"
DAILY, REGISTRY = "cvm_informe_diario", "cvm_cadastro"


def save(root, source_id, resource, ext, content, when) -> None:
    save_capture(root, source_id, resource, ext, content, when, "https://x", "teste")


def fund(cnpj, day, worth, inflow, outflow) -> str:
    return f"CLASSES - FIF;{cnpj};;2026-12-{day:02d};1;1.0;{worth};{inflow};{outflow};3"


def flows(root, when) -> tuple[pd.DataFrame, dict]:
    with open_db(database_path(root)) as con:
        return split_flows(asof_fund_flows(con, date(2026, 11, 1), when))


@pytest.fixture
def funds(root):
    registry = registry_zip(
        f"1;1;{A};9;C;FUNDO A;Em Funcionamento Normal;Renda Fixa;N",
        f"1;2;{B};9;C;FUNDO B;Em Funcionamento Normal;Renda Fixa;S",
    )
    save(root, REGISTRY, "registro_fundo_classe", "zip", registry, at(2026, 12, 3))
    save(root, REGISTRY, "cad_fi", "csv", CAD_FI.encode(), at(2026, 12, 3, 1))
    first = daily_zip(
        fund(A, 1, 1000, 0, 0),
        fund(A, 2, 1100, 150, 50),
        fund(B, 1, 500, 0, 0),
        fund(B, 2, 900, 400, 0),
        fund(C, 2, 500, 9, 0),
    )
    save(root, DAILY, "inf_diario_202612", "zip", first, at(2026, 12, 3))
    read(root)
    return root


def test_e10_3_fund_of_funds_is_not_added(funds):
    data, coverage = flows(funds, at(2026, 12, 4))
    result = net_flow(data)
    assert result[["fund_class", "net", "previous"]].to_numpy().tolist() == [
        ["Renda Fixa", 100.0, 1000.0]
    ]
    assert result["share"].iloc[0] == pytest.approx(0.1)
    assert coverage == pytest.approx({"classificado": 0.44, "cotas": 0.36, "sem_classe": 0.2})


def test_e10_2_restated_value_keeps_both_versions(funds):
    restated = daily_zip(fund(A, 1, 1000, 0, 0), fund(A, 2, 1200, 250, 50))
    save(funds, DAILY, "inf_diario_202612", "zip", restated, at(2026, 12, 10))
    read(funds)
    assert net_flow(flows(funds, at(2026, 12, 4))[0])["net"].tolist() == [100]
    assert net_flow(flows(funds, at(2026, 12, 11))[0])["net"].tolist() == [200]
    count = "SELECT count(*) FROM fund_daily WHERE cnpj = '11111111000111'"
    assert table(funds, count) == [(3,)]  # T5: só a linha que mudou entrou


def test_e10_1_reading_again_and_late_reading(funds):
    before = table(funds, "SELECT * FROM fund_daily ORDER BY ALL")
    database_path(funds).unlink()  # lida só agora, meses depois: vale a data da captura (T9)
    read(funds)
    assert table(funds, "SELECT * FROM fund_daily ORDER BY ALL") == before
    assert read(funds).rows == 0
    assert flows(funds, at(2026, 12, 2))[0].empty  # T2: antes da captura, nada


def test_flow_over_several_days():
    frame = pd.DataFrame(
        {
            "ref_date": pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"]),
            "fund_class": "Ações",
            "net": [10.0, 20.0, -5.0],
            "previous": [100.0, 110.0, 130.0],
        }
    )
    row = last_days(net_flow(frame), 2).iloc[0]
    assert (row["net"], row["start"]) == (15, 110)


# --------------------------------------------------------------------- EUA


def test_e11_1_history_uses_the_vintage_of_the_time(root):
    sheet = xlsx(
        [["DATE", "ROUTPUT26M2", "ROUTPUT26M5"], ["2025:Q3", 100, 100], ["2025:Q4", 101, 109]]
    )
    save(root, "philly_rtdsm", "routputmvqd", "xlsx", sheet, at(2026, 12, 1))
    read(root)
    catalog, series = load_config(root).sources, ["philly_rtdsm:routput"]
    with open_db(database_path(root)) as con:

        def known(day):
            return history_for_test(con, catalog, series, day, at(2026, 12, 2))["value"].tolist()

        assert known(date(2026, 2, 28)) == []  # vale a partir do dia seguinte
        assert known(date(2026, 3, 1)) == [100, 101]
        assert known(date(2026, 6, 1)) == [100, 109]
        assert asof_series(con, series[0], at(2026, 12, 2))["value"].tolist() == [100, 109]


def test_e11_2_cot_is_known_only_after_the_capture(root):
    content = cot_json([("2026-12-22", "13874A", 1000, 300, 500)])  # terça
    save(root, "cftc_cot", "tff_futuros", "json", content, at(2026, 12, 26))
    read(root)
    with open_db(database_path(root)) as con:
        series = "cftc_cot:13874a:alavancados"
        assert asof_series(con, series, at(2026, 12, 25)).empty
        row = asof_series(con, series, at(2026, 12, 27)).iloc[0]
    assert row["valid_start"].date() == date(2026, 12, 22)
    assert row["available_at"].date() == date(2026, 12, 26)


@respx.mock
def test_capture_from_every_new_source(root):
    """Percurso real de captura, com respostas simuladas. A chave do BEA não vaza (T12)."""
    key = "chave-falsa-bea-123456"
    (root / ".env").write_text(f"BEA_API_KEY={key}\n", "utf-8")
    accept(root, clock_at(2027, 1, 4), "bls", "bea", "fed_board", "philly_rtdsm", "cftc_cot")
    for code in BLS_SERIES:
        respx.get(url__regex=rf".*/{code}$").respond(
            content=bls_json(code, [("2026", "M11", "320")])
        )
    line = {"LineNumber": "1", "TimePeriod": "2026Q3", "DataValue": "2.1"}
    month = line | {"TimePeriod": "2026M10"}
    bea = respx.get(host="apps.bea.gov")
    bea.side_effect = [
        respx.MockResponse(json={"BEAAPI": {"Results": {"Data": [item]}}}) for item in (line, month)
    ]
    respx.get(host="www.federalreserve.gov").respond(content=h15_csv(["2026-12-28,4,4.6,5"]))
    respx.get(url__regex=r".*/routputMvQd\.xlsx$").respond(
        content=xlsx([["DATE", "ROUTPUT26M12"], ["2026:Q3", 1.5]])
    )
    respx.get(url__regex=r".*/pcpiMvMd\.xlsx$").respond(
        content=xlsx([["DATE", "PCPI26M12"], ["2026:11", 1.5]])
    )
    respx.get(host="publicreporting.cftc.gov").respond(
        content=cot_json([("2026-12-29", "13874A", 10, 3, 5)])
    )
    result = make_runner(root, clock_at(2027, 1, 4)).update()
    assert result.status == "ok", [a["message"] for a in attempts(root)]
    assert bea.calls[0].request.url.params["UserID"] == key
    sources = {row[0] for row in table(root, "SELECT DISTINCT source_id FROM series")}
    assert sources == {"bls", "bea", "fed_board", "philly_rtdsm", "cftc_cot"}
    for path in (root / "dados").rglob("*"):
        if path.is_file():
            assert key.encode() not in path.read_bytes(), path


@respx.mock
def test_error_message_with_status_200_is_not_a_capture(root):
    accept(root, clock_at(2027, 1, 4), "bls")
    respx.get(host="api.bls.gov").respond(json={"status": "REQUEST_NOT_PROCESSED"})
    result = make_runner(root, clock_at(2027, 1, 4)).update()
    assert result.status == "failed" and not list((root / "dados").rglob("*.captura.json"))
    assert "mensagem de erro" in attempts(root)[0]["message"]


# ------------------------------------------------------------------- teses

IDEA = Thesis(
    titulo="Selic cai em 2027",
    hipotese="A inflação cede",
    concorrente="A atividade enfraquece",
    a_favor="",
    contra="",
    invalidacao="IPCA acima de 5%",
    vencimento="2027-02-01",
    referencia="CDI",
    fontes="Focus",
)


def test_e12_2_old_version_never_changes(root):
    first = save_thesis(open_state(root, clock_at(2027, 1, 5)), IDEA)
    path = root / "dados/estado/teses" / first.id / "v0001.json"
    before = path.read_bytes()
    second = save_thesis(
        open_state(root, clock_at(2027, 1, 6)), replace(first, hipotese="Outra razão")
    )
    assert path.read_bytes() == before and second.versao == 2
    assert [v.hipotese for v in list_versions(root, first.id)] == ["A inflação cede", "Outra razão"]
    assert list_theses(root, at(2027, 1, 5, 12))[0].versao == 1
    assert json.loads(before)["run_id"] == "teste"
    for wrong in (
        {"invalidacao": " "},
        {"vencimento": "amanhã"},
        {"avaliacao": {"cenario": "sim"}},
    ):
        with pytest.raises(GiiError):
            save_thesis(open_state(root, clock_at(2027, 1, 7)), replace(first, **wrong))
    answers = {"cenario": "sim", "preco": "nao", "ganho": "nao_da_para_saber"}
    done = save_thesis(open_state(root, clock_at(2027, 2, 2)), replace(second, avaliacao=answers))
    assert second.state(date(2027, 2, 1)) == "vencida" and done.state(date(2027, 3, 1)) == (
        "avaliada"
    )


def test_e12_4_bulletin_lists_what_changed_and_open_theses(root):
    save_sgs(root, at(2027, 1, 5), [("04/01/2027", "5.00")], code=1)
    read(root)
    check(root, 2027, 1, 5)
    assert publish_at(root, 2027, 1, 11, 12) == ["2027-S01"]
    old = contents(root, "2027-S01")
    days = pd.bdate_range(end="2027-01-14", periods=300)
    values = 5 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.005, 300)))
    values[-1] = values[-2] * 1.08
    rows = [(f"{d:%d/%m/%Y}", f"{v:.4f}") for d, v in zip(days, values, strict=True)]
    save_sgs(root, at(2027, 1, 14, 22), rows, code=1)
    read(root)
    save_thesis(open_state(root, clock_at(2027, 1, 13)), IDEA)
    save_thesis(open_state(root, clock_at(2027, 1, 19)), IDEA)  # depois do corte
    check(root, 2027, 1, 14)
    publish_at(root, 2027, 1, 18, 12)
    text = contents(root, "2027-S02")["boletim.md"].decode()
    assert "## O que mudou" in text and "Dólar PTAX: variou" in text
    assert text.count("Selic cai em 2027") == 1 and "aberta, prazo 01/02/2027" in text
    assert "Convites a investigar" in text
    assert contents(root, "2027-S01") == old
