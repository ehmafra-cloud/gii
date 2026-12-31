import json
from datetime import date

import pandas as pd
import pytest
from fixtures import TESOURO_HEADER

from gii.core.config import load_config
from gii.sources.brazil import numbers
from gii.sources.registry import CONNECTORS, find_source


def parse(root, source_id, resource, content: bytes, url="https://x"):
    source = find_source(load_config(root).sources, source_id)
    meta = {"source_id": source_id, "resource": resource, "url": url}
    return CONNECTORS[source_id](source).parse(meta, content)


def values(parsed) -> dict:
    return parsed.observations.set_index("series_id")["value"].to_dict()


SGS_URL = "https://x?dataInicial=01/09/2026&dataFinal=30/12/2026"


def test_monthly_value_and_period(root):
    rows = [{"data": "01/11/2026", "valor": "0,45"}, {"data": "01/12/2026", "valor": ""}]
    parsed = parse(root, "bcb_sgs", "sgs_433_recente", json.dumps(rows).encode(), SGS_URL)
    assert len(parsed.observations) == 1  # valor ausente não gera linha
    row = parsed.observations.iloc[0]
    assert (row["series_id"], row["value"]) == ("bcb_sgs:433", 0.45)
    assert (str(row["valid_start"].date()), str(row["valid_end"].date())) == (
        "2026-11-01",
        "2026-11-30",
    )
    assert parsed.covers == (date(2026, 9, 1), date(2026, 12, 30))


def test_daily_period_and_bad_answers(root):
    rows = json.dumps([{"data": "30/12/2026", "valor": "0.054266"}]).encode()
    row = parse(root, "bcb_sgs", "sgs_11_recente", rows, SGS_URL).observations.iloc[0]
    assert row["valid_start"] == row["valid_end"] and row["value"] == 0.054266
    for content, resource in (
        (b'{"erro": "x"}', "sgs_11_recente"),
        (rows, "sgs_99999_recente"),
        (rows.replace(b"30/12", b"31/02"), "sgs_11_recente"),
        (rows.replace(b"0.054266", b"abc"), "sgs_11_recente"),
    ):
        with pytest.raises((ValueError, TypeError)):
            parse(root, "bcb_sgs", resource, content, SGS_URL)


def test_brazilian_numbers():
    got = numbers(pd.Series(["1.234,56", "0,45", "-3,1", "12.5", "7", "", None, " 2,0 "]))
    assert got.dropna().tolist() == [1234.56, 0.45, -3.1, 12.5, 7.0, 2.0]
    assert got.isna().sum() == 2


def focus(**changes) -> dict:
    return {
        "Indicador": "Câmbio",
        "IndicadorDetalhe": None,
        "Data": "2026-12-24",
        "DataReferencia": "2027",
        "Mediana": 5.5,
        "baseCalculo": 0,
    } | changes


FOCUS_URL = (
    "https://x?$format=json&$filter=Indicador%20eq%20'C'%20and%20Data%20ge%20'2026-11-01'"
    "%20and%20Data%20le%20'2026-12-30'"
)


def test_focus_makes_one_series_per_target_year(root):
    rows = [
        focus(),
        focus(baseCalculo=1, Mediana=9.9),
        focus(DataReferencia=2028, Mediana=5.6),
        focus(IndicadorDetalhe="Média do ano", Mediana=5.4),
        focus(Mediana=None, Data="2026-12-23"),
    ]
    content = json.dumps({"value": rows}).encode()
    parsed = parse(root, "bcb_focus", "anuais_cambio_recente", content, FOCUS_URL)
    assert dict(
        zip(parsed.observations["series_id"], parsed.observations["value"], strict=True)
    ) == {
        "bcb_focus:cambio:2027:mediana": 5.5,
        "bcb_focus:cambio:2028:mediana": 5.6,
        "bcb_focus:cambio:media-do-ano:2027:mediana": 5.4,
    }
    assert "Câmbio para 2027, mediana" in parsed.series["name"].tolist()


def test_focus_other_services(root):
    rows = [focus(Indicador="IPCA", DataReferencia="01/2028", DesvioPadrao=0.1)]
    content = json.dumps({"value": rows}).encode()
    url = FOCUS_URL.replace("'C'", "'IPCA'")
    parsed = parse(root, "bcb_focus", "mensais_ipca_recente", content, url)
    assert values(parsed) == {
        "bcb_focus:ipca:m:2028-01:mediana": 5.5,
        "bcb_focus:ipca:m:2028-01:dp": 0.1,
    }
    assert parsed.covers == (date(2026, 11, 1), date(2026, 12, 30))
    meeting = {k: v for k, v in focus(Indicador="Selic").items() if k != "DataReferencia"}
    content = json.dumps({"value": [meeting | {"Reuniao": "R1/2027"}]}).encode()
    found = values(parse(root, "bcb_focus", "reunioes_selic_2026", content, FOCUS_URL))
    assert found == {"bcb_focus:selic:r:2027-r1:mediana": 5.5}
    year = {k: v for k, v in focus(Indicador="IPCA").items() if k != "DataReferencia"}
    content = json.dumps({"value": [year | {"Suavizada": "S"}]}).encode()
    found = values(parse(root, "bcb_focus", "doze_ipca_2026", content, FOCUS_URL))
    assert found == {"bcb_focus:ipca:12m:mediana": 5.5}


def test_focus_empty_or_wrong_answers(root):
    empty = parse(root, "bcb_focus", "anuais_cambio_2015", b'{"value": []}', FOCUS_URL)
    assert empty.observations.empty and empty.series.empty
    for row in ({"Indicador": "Câmbio"}, focus(Indicador="IPCA")):
        with pytest.raises(ValueError):
            content = json.dumps({"value": [row]}).encode()
            parse(root, "bcb_focus", "anuais_cambio_recente", content, FOCUS_URL)


def test_tesouro_series_names_and_fields(root):
    line = "Tesouro IPCA+ com Juros Semestrais;15/05/2035;30/12/2026;7,12;7,24;4.012,34;3.990,00;"
    parsed = parse(
        root, "tesouro_direto", "precos_e_taxas", f"{TESOURO_HEADER}\n{line}\n".encode("cp1252")
    )
    prefix = "tesouro_direto:tesouro-ipca+-com-juros-semestrais:2035-05-15"
    assert dict(
        zip(parsed.observations["series_id"], parsed.observations["value"], strict=True)
    ) == {
        f"{prefix}:taxa_compra": 7.12,
        f"{prefix}:taxa_venda": 7.24,
        f"{prefix}:pu_compra": 4012.34,
        f"{prefix}:pu_venda": 3990.0,
    }
    assert len(parsed.series) == 5
    with pytest.raises(ValueError, match="PU Base Manha"):
        parse(root, "tesouro_direto", "x", b"Tipo Titulo;Data Vencimento\n")
    with pytest.raises(ValueError, match="sem nenhuma linha"):
        parse(root, "tesouro_direto", "x", TESOURO_HEADER.encode())
