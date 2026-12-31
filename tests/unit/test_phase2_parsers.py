"""Leitura das fontes da fase 2. Tudo sintético, no formato de cada fonte."""

import json
from datetime import date

import pytest
from helpers import clock_at
from phase2 import (
    CAD_FI,
    DAILY_OLD,
    NEFIN,
    bls_json,
    cot_json,
    daily_zip,
    h15_csv,
    registry_zip,
    xlsx,
)

from gii.core.config import load_config
from gii.sources.registry import CONNECTORS, find_source
from gii.sources.sheets import sheet_rows
from gii.sources.usa import BLS_SERIES, vintage_date


def connector(root, source_id):
    return CONNECTORS[source_id](find_source(load_config(root).sources, source_id))


def parse(root, source_id, resource, content):
    meta = {"source_id": source_id, "resource": resource, "url": "https://x"}
    return connector(root, source_id).parse(meta, content)


def values(parsed) -> dict:
    data = parsed.observations
    return {
        (r.series_id, r.valid_start.date(), r.valid_end.date()): r.value for r in data.itertuples()
    }


def test_nefin_accepts_the_known_spellings(root):
    expected = values(parse(root, "nefin_factors", "fatores_diarios", NEFIN.encode()))
    assert len(expected) == 12
    assert expected["nefin_factors:WML", date(2026, 6, 30), date(2026, 6, 30)] == -0.003
    site = NEFIN.replace("Rm_minus_Rf", "rm_minus_rf").replace("Risk_Free", "risk_free")
    old = "year,month,day,Rm-Rf,SMB,HML,WML,IML,Risk_free\n2026,6,30,-0.01,0.001,0.002,-0.003,0,0\n"
    assert values(parse(root, "nefin_factors", "fatores_diarios", site.encode())) == expected
    assert len(values(parse(root, "nefin_factors", "fatores_diarios", old.encode()))) == 6
    indexed = "\n".join(f"{n},{line}" for n, line in enumerate(NEFIN.splitlines()))
    assert values(parse(root, "nefin_factors", "fatores_diarios", indexed.encode())) == expected


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (("WML", "MOM"), "faltam colunas"),
        (("0.003", "3.0"), "unidade"),
        (("2026-06-30", "2026-06-29"), "repete datas"),
        (("Date", "Quando"), "coluna de data"),
    ],
)
def test_nefin_refuses_what_it_does_not_understand(root, change, message):
    with pytest.raises(ValueError, match=message):
        parse(root, "nefin_factors", "fatores_diarios", NEFIN.replace(*change).encode())


def test_cvm_daily_old_and_new_layouts(root):
    new = daily_zip("CLASSES - FIF;11.111.111/0001-11;SUB1;2026-12-01;10;1.5;1000.5;50;20;3")
    old = daily_zip("FI;11.111.111/0001-11;2020-01-02;10;1.5;900;;20;3", header=DAILY_OLD)
    first = parse(root, "cvm_informe_diario", "inf_diario_202612", new).tables["fund_daily"]
    second = parse(root, "cvm_informe_diario", "inf_diario_202001", old).tables["fund_daily"]
    assert first.iloc[0][["cnpj", "subclass", "net_worth"]].tolist() == [
        "11111111000111",
        "SUB1",
        1000.5,
    ]
    assert second.iloc[0]["subclass"] == "" and second["inflow"].isna().all()
    with pytest.raises(ValueError, match="VL_QUOTA"):
        parse(root, "cvm_informe_diario", "x", daily_zip("1;2", header="CNPJ_FUNDO;DT_COMPTC"))


def test_cvm_registry_joins_both_files(root):
    new = registry_zip(
        "1;1;1111000111;9;Classe;FUNDO A;Em Funcionamento Normal;Renda Fixa;N",
        "1;2;22222222000122;9;Classe;FUNDO B;Em Funcionamento Normal;Ações;S",
        "1;3;33333333000133;9;Classe;FUNDO C;Cancelado;Ações;N",
        "1;4;44444444000144;9;Classe;FUNDO D;Em Funcionamento Normal;Cambial;",
    )
    old = "\n".join(
        [
            CAD_FI,
            "FI;55.555.555/0001-55;FUNDO E;EM FUNCIONAMENTO NORMAL;Fundo de Ações;N",
            "FI;11.111.111/0001-11;FUNDO A;CANCELADA;Fundo Cambial;N",
        ]
    ).encode("cp1252")
    a = parse(root, "cvm_cadastro", "registro_fundo_classe", new).tables["fund_registry"]
    assert a["cnpj"].tolist() == ["00001111000111", "22222222000122", "44444444000144"]
    assert a["is_fund_of_funds"].tolist()[:2] == [False, True] and a["is_fund_of_funds"].isna()[3]
    b = parse(root, "cvm_cadastro", "cad_fi", old).tables["fund_registry"]
    assert b[["cnpj", "fund_class"]].to_numpy().tolist() == [["55555555000155", "Ações"]]


def test_bls(root):
    content = bls_json(
        "CUUR0000SA0",
        [("2026", "M11", "320.1"), ("2026", "M10", "-"), ("2025", "M13", "310")],
    )
    found = values(parse(root, "bls", "serie_cuur0000sa0", content))
    assert found == {("bls:CUUR0000SA0", date(2026, 11, 1), date(2026, 11, 30)): 320.1}
    refused = json.dumps({"status": "REQUEST_NOT_PROCESSED", "message": ["limite"]}).encode()
    with pytest.raises(ValueError, match="limite"):
        parse(root, "bls", "serie_cuur0000sa0", refused)


def test_bea_reads_only_the_listed_series(root):
    lines = [
        "%SeriesCode,Period,Value",
        'DPCERX,2026M10,"16,500.1"',
        "A067RX,2026M10,17000",
        "A072RC,2026M10,4.6",
        "DPCERG,2026M10,128.1",
        "DPCCRG,2026M10,127.5",
        "OUTRA,2026M10,1",
    ]
    found = values(parse(root, "bea_arquivos", "nipa_mensal", "\r\n".join(lines).encode()))
    month = date(2026, 10, 1), date(2026, 10, 31)
    assert found["bea_arquivos:DPCERX", *month] == 16500.1 and len(found) == 5
    with pytest.raises(ValueError, match="DPCCRG"):
        parse(root, "bea_arquivos", "nipa_mensal", "\n".join(lines[:5]).encode())


def test_fed_board(root):
    content = h15_csv(["2026-12-28,4.1,4.6,5.0", "2026-12-25,ND,ND,ND", "2026-12-29,4.2,4.7,"])
    parsed = parse(root, "fed_board", "h15_tesouro", content)
    found = values(parsed)
    day = date(2026, 12, 29)
    assert found["fed_board:RIFLGFCY10", day, day] == 4.7 and len(found) == 5
    assert "Título dos EUA, 10 anos" in parsed.series["name"].tolist()
    with pytest.raises(ValueError, match="Time Period"):
        parse(root, "fed_board", "h15_tesouro", b"<html>")


def test_philly_keeps_every_vintage(root):
    sheet = xlsx(
        [
            ["DATE", "ROUTPUT26M2", "ROUTPUT26M5"],
            ["2025:Q4", 100.0, 101.0],
            ["2026:Q1", "#N/A", 103.5],
        ]
    )
    assert sheet_rows(sheet)[2] == ["2026:Q1", "#N/A", 103.5]
    parsed = parse(root, "philly_rtdsm", "routputmvqd", sheet)
    table = parsed.tables["vintages"]
    assert [(r.published_at, r.value) for r in table.itertuples()] == [
        (date(2026, 2, 28), 100.0),
        (date(2026, 5, 31), 101.0),
        (date(2026, 5, 31), 103.5),
    ]
    assert values(parsed)["philly_rtdsm:routput", date(2025, 10, 1), date(2025, 12, 31)] == 101.0


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("ROUTPUT65M11", date(1965, 11, 30)),
        ("ROUTPUT05M1", date(2005, 1, 31)),
        ("ROUTPUT2005Q4", date(2005, 12, 31)),
        ("OUTRA05M1", None),
    ],
)
def test_vintage_labels(label, expected):
    assert vintage_date(label, "ROUTPUT") == expected


def test_cftc_net_positions(root):
    found = values(
        parse(
            root,
            "cftc_cot",
            "tff_futuros",
            cot_json([("2026-12-22", "13874A", 1000, 300, 500), ("2026-12-22", "XXX", 1, 1, 1)]),
        )
    )
    day = date(2026, 12, 22)
    assert found["cftc_cot:13874a:alavancados", day, day] == -200
    assert found["cftc_cot:13874a:gestoras", day, day] == -20
    assert found["cftc_cot:13874a:total", day, day] == 1000 and len(found) == 4


def test_plans_have_no_key_and_respect_the_limits(root):
    now = clock_at(2027, 1, 4).now()
    bls = connector(root, "bls").plan(now, 2024)
    assert len(bls) == len(BLS_SERIES) <= 25  # limite diário sem cadastro
    for source_id in ("fed_board", "philly_rtdsm", "cftc_cot"):
        for task in connector(root, source_id).plan(now, 2024):
            assert task.url.startswith("https://") and "{" not in task.url


def test_forbidden_sources_have_no_connector(root):
    """E11, teste 4: não existe conector para FRED, ALFRED ou ICI."""
    names = " ".join(CONNECTORS)
    assert not any(word in names for word in ("fred", "alfred", "ici", "yahoo", "stooq", "b3"))
