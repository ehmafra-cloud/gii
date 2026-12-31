"""Fundos, EUA, teses e detecções: da captura ao resultado (E10, E11 e E12)."""

from datetime import date

import pandas as pd
import pytest
import respx
from fixtures import at, read, table
from helpers import accept, attempts, clock_at, make_runner
from phase2 import (
    CAD_FI,
    bls_json,
    cot_json,
    daily_zip,
    h15_csv,
    registry_zip,
    xlsx,
)

from gii.calc.funds import last_days, net_flow, split_flows
from gii.data.asof import asof_fund_flows, asof_series
from gii.data.db import database_path, open_db
from gii.data.vault import save_capture
from gii.sources.usa import BEA_SERIES, BLS_SERIES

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
    """Percurso real de captura, com respostas simuladas. O contato não vaza (T12)."""
    key = "chave-falsa-bea-123456"
    (root / ".env").write_text(f"CONTATO_SEC={key}\n", "utf-8")
    accept(
        root, clock_at(2027, 1, 4), "bls", "bea_arquivos", "fed_board", "philly_rtdsm", "cftc_cot"
    )
    for code in BLS_SERIES:
        respx.get(url__regex=rf".*/{code}$").respond(
            content=bls_json(code, [("2026", "M11", "320")])
        )
    codes = {"Q": ("A191RL", "A191RX"), "M": [c for c in BEA_SERIES if not c.startswith("A191")]}
    for letter, names in codes.items():
        period = "2026Q3" if letter == "Q" else "2026M10"
        text = "".join(f'{name},{period},"2,104.5"\n' for name in names) + "DPCERG,1959M01,15\n"
        respx.get(url__regex=f".*NipaData{letter}.*").respond(text=text)
    fed = r"https://www\.federalreserve\.gov/"
    respx.get(url__regex=fed + ".*feds200805.*").respond(
        text="aviso\nDate,BKEVEN05,BKEVEN10,TIPSY05,TIPSY10\n2026-12-28,2.2,2.3,1.8,2.1\n"
    )
    respx.get(url__regex=fed + ".*ebp.*").respond(
        text="date,gz_spread,ebp,est_prob\n2026-11-01,1.2,-0.1,0.2\n"
    )
    links = "".join(
        f'<a href="/newsevents/pressreleases/monetary{day}a.htm">HTML</a>'
        for day in ("20261028", "20261209")
    )
    respx.get(url__regex=fed + ".*fomccalendars.*").respond(html=links)
    texts = {
        day: f"<p>For release at 2:00</p><p>{day} {'texto ' * 60}</p>"
        for day in ("20261028", "20261209")
    }
    for day, text in texts.items():
        respx.get(url__regex=fed + f".*monetary{day}a.*").respond(html=text)
    respx.get(url__regex=fed + ".*H15.*").respond(content=h15_csv(["2026-12-28,4,4.6,5"]))
    respx.get(url__regex=r".*/routputMvQd\.xlsx$").respond(
        content=xlsx([["DATE", "ROUTPUT26M12"], ["2026:Q3", 1.5]])
    )
    respx.get(url__regex=r".*/pcpiMvMd\.xlsx$").respond(
        content=xlsx([["DATE", "PCPI26M12"], ["2026:11", 1.5]])
    )
    others = ("PCPIX", "EMPLOY", "RUC", "IPT", "HSTARTS")
    rest = [["DATE", *(f"{name}26M12" for name in others)], ["2026:11", 1, 2, 3, 4, 5]]
    respx.get(host="www.philadelphiafed.org").respond(content=xlsx(rest))
    respx.get(host="publicreporting.cftc.gov").respond(
        content=cot_json([("2026-12-29", "13874A", 10, 3, 5)])
    )
    result = make_runner(root, clock_at(2027, 1, 4)).update()
    assert result.status == "ok", [
        a["message"] or a["resource"] for a in attempts(root) if a["message"]
    ]
    sources = {row[0] for row in table(root, "SELECT DISTINCT source_id FROM series")}
    assert sources == {"bls", "bea_arquivos", "fed_board", "philly_rtdsm", "cftc_cot"}
    # N23: o endereço do comunicado muda a cada reunião e é achado na página
    days = [row[0].isoformat() for row in table(root, "SELECT valid_start FROM texts ORDER BY 1")]
    assert days == ["2026-10-28", "2026-12-09"]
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
