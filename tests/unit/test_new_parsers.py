"""Leitura das fontes novas. Tudo inventado, no formato de cada fonte."""

import json
from datetime import date

import pandas as pd
import pytest
from helpers import clock_at
from phase2 import xlsx, zipped
from test_phase2_parsers import connector, parse, values

from gii.sources.http import find_link


def rows_of(parsed, table):
    frame = parsed.tables[table]
    return frame.astype("object").where(frame.notna(), None).to_dict("records")


# ------------------------------------------------------------------------------- IBGE


def test_ibge_reads_values_and_skips_marks(root):
    answer = [{
        "variavel": "Taxa", "unidade": "%",
        "resultados": [{"classificacoes": [], "series": [
            {"serie": {"202610": "5.4", "202611": "5.2", "202612": "..."}}]}],
    }]  # fmt: skip
    found = values(parse(root, "ibge_sidra", "desocupacao", json.dumps(answer).encode()))
    assert found == {
        ("ibge_sidra:desocupacao", date(2026, 10, 1), date(2026, 10, 31)): 5.4,
        ("ibge_sidra:desocupacao", date(2026, 11, 1), date(2026, 11, 30)): 5.2,
    }


def test_ibge_quarters_and_groups(root):
    def result(code, name, serie):
        return {"classificacoes": [{"categoria": {code: name}}], "series": [{"serie": serie}]}

    pib = [
        {
            "variavel": "PIB",
            "unidade": "índice",
            "resultados": [result("90707", "PIB", {"202603": "180.5"})],
        }
    ]
    found = values(parse(root, "ibge_sidra", "pib", json.dumps(pib).encode()))
    assert found == {("ibge_sidra:pib_sa", date(2026, 7, 1), date(2026, 9, 30)): 180.5}
    groups = [
        result("7169", "Geral", {"202611": "0.3"}),
        result("7170", "Alimentação", {"202611": "0.8"}),
    ]
    ipca = [{"variavel": "IPCA", "unidade": "%", "resultados": groups}]
    found = parse(root, "ibge_sidra", "ipca_variacao", json.dumps(ipca).encode())
    assert sorted(found.observations["series_id"]) == [
        "ibge_sidra:ipca_alimentacao",
        "ibge_sidra:ipca_geral",
    ]
    with pytest.raises(ValueError, match="sem nenhuma"):
        parse(root, "ibge_sidra", "pib", b"[]")


# ------------------------------------------------------------------------------ mundo


def test_oecd_places_each_dimension_by_name(root):
    data = {
        "structure": {"dimensions": {"observation": [
            {"id": "TIME_PERIOD", "values": [{"id": "2026-10"}, {"id": "2026-11"}]},
            {"id": "REF_AREA", "values": [{"id": "BRA"}, {"id": "G20"}]}]}},
        "dataSets": [{"observations": {"0:0": [99.5], "1:0": [99.9], "1:1": [100.2], "0:1": [None]}}],
    }  # fmt: skip
    found = values(parse(root, "ocde_cli", "cli", json.dumps({"data": data}).encode()))
    assert found[("ocde_cli:BRA", date(2026, 11, 1), date(2026, 11, 30))] == 99.9
    assert len(found) == 3


def test_bis_keeps_the_gap_of_the_listed_countries(root):
    header = (
        "FREQ: Frequency,BORROWERS_CTY: Country,CG_DTYPE: Type,TIME_PERIOD: Time,OBS_VALUE: Value"
    )
    lines = [
        header,
        "Q: Quarterly,BR: Brazil,C: Gap,2026-Q2,12.5",
        "Q: Quarterly,BR: Brazil,A: Ratio,2026-Q2,90.1",
        "Q: Quarterly,FR: France,C: Gap,2026-Q2,3.1",
        "Q: Quarterly,US: United States,C: Gap,2026-Q2,NaN",
    ]
    found = values(parse(root, "bis_dados", "hiato", zipped(**{"WS": "\n".join(lines)})))
    assert found == {("bis_dados:hiato:BR", date(2026, 4, 1), date(2026, 6, 30)): 12.5}
    with pytest.raises(ValueError, match="mudaram"):
        parse(root, "bis_dados", "dsr", zipped(**{"WS": "a,b\n1,2"}))


def test_pink_sheet_finds_names_by_their_beginning(root):
    sheet = [
        ["World Bank Commodity Price Data"],
        [None, "Crude oil, Brent", "Gold", "Coisa sem interesse", "Soybeans **"],
        [None, "($/bbl)", "($/troy oz)", "($)", "($/mt)"],
        ["2026M10", 71.5, 4000, 1, "…"],
        ["2026M11", 70.5, 4100.5, 1, 420],
    ]
    found = values(parse(root, "bm_commodities", "precos_mensais", xlsx(sheet, "Monthly Prices")))
    assert found[("bm_commodities:CRUDE_BRENT", date(2026, 11, 1), date(2026, 11, 30))] == 70.5
    assert {k[0].partition(":")[2] for k in found} == {"CRUDE_BRENT", "GOLD", "SOYBEANS"}
    assert len(found) == 5
    with pytest.raises(ValueError, match="1960M01"):
        parse(root, "bm_commodities", "precos_mensais", xlsx([["x"]], "Monthly Prices"))


def test_new_york_fed_files(root):
    acm = [["DATE", "ACMTP02", "ACMTP10"], ["30-Oct-2026", 0.1, 0.55], ["30-Nov-2026", 0.2, 0.6]]
    found = values(parse(root, "fed_ny", "premio_de_prazo", xlsx(acm, "ACM Monthly")))
    assert found[("fed_ny:ACMTP10", date(2026, 11, 1), date(2026, 11, 30))] == 0.6
    chance = [["Date", "Rec_prob", "NBER_Rec"], [date(2027, 11, 30), 0.231, None]]
    found = values(parse(root, "fed_ny", "recessao", xlsx(chance)))
    assert found == {
        ("fed_ny:rec_prob", date(2027, 11, 1), date(2027, 11, 30)): pytest.approx(23.1)
    }
    months = [d.date() for d in pd.date_range("2015-01-31", periods=120, freq="ME")]
    supply = [["GSCPI"], *([m, n / 100] for n, m in enumerate(months))]
    found = values(parse(root, "fed_ny", "gargalos", xlsx(supply, "GSCPI Monthly Data")))
    assert len(found) == 120
    as_text = [["Date", "GSCPI"], ["", ""], *([f"{m:%d-%b-%Y}", 0.5] for m in months)]
    found = values(parse(root, "fed_ny", "gargalos", xlsx(as_text, "GSCPI Monthly Data")))
    assert len(found) == 120  # o arquivo de verdade traz a data como texto
    with pytest.raises(ValueError, match="sem a série"):
        parse(root, "fed_ny", "gargalos", xlsx(supply[:20], "GSCPI Monthly Data"))


def test_eia_treasury_gpr_and_epu(root):
    prices = [
        ["Back to Contents"],
        ["Date", "Brent"],
        [date(2026, 12, 28), 70.1],
        [date(2026, 12, 29), None],
    ]
    found = values(parse(root, "eia_precos", "brent", xlsx(prices, "Data 1")))
    assert found == {("eia_precos:brent", date(2026, 12, 28), date(2026, 12, 28)): 70.1}
    debt = {"data": [{"record_date": "2026-12-29", "tot_pub_debt_out_amt": "38500000000000.00"},
                     {"record_date": "2026-12-28", "tot_pub_debt_out_amt": "null"}]}  # fmt: skip
    found = values(parse(root, "us_treasury", "divida", json.dumps(debt).encode()))
    assert found == {("us_treasury:divida", date(2026, 12, 29), date(2026, 12, 29)): 38.5}
    risk = [["month", "GPR", "GPRC_BRA"], [date(2026, 11, 1), 130.5, 0.03]]
    found = values(parse(root, "gpr", "mensal", xlsx(risk)))
    assert found[("gpr:GPR", date(2026, 11, 1), date(2026, 11, 30))] == 130.5
    doubt = [["Year", "Month", "GEPU_current"], [2026, 10, 310.4], ["Fonte: x", None, None]]
    found = values(parse(root, "epu", "mundial", xlsx(doubt)))
    assert found == {("epu:GEPU_current", date(2026, 10, 1), date(2026, 10, 31)): 310.4}


def test_ons_adds_the_regions_and_needs_the_whole_month(root):
    days = [f"2026-11-{d:02d}" for d in range(1, 31)] + ["2026-12-01"]
    lines = ["id_subsistema;nom_subsistema;din_instante;val_cargaenergiamwmed"]
    lines += [f"{s};x;{d};{v}" for d in days for s, v in (("SE", "40000.5"), ("S", "12000"))]
    lines.append("SE;x;2026-12-02;41000")
    found = values(parse(root, "ons_carga", "carga_2026", "\n".join(lines).encode()))
    monthly = {k: v for k, v in found.items() if k[0] == "ons_carga:sin"}
    assert monthly == {("ons_carga:sin", date(2026, 11, 1), date(2026, 11, 30)): 52000.5}
    assert ("ons_carga:diaria", date(2026, 12, 2), date(2026, 12, 2)) not in found


def test_n23_link_that_changes_every_month_is_found_in_the_page():
    page = b'<a href="/doc/abc123/CMO-Historical-Data-Monthly.xlsx">x</a><a href="/outro.pdf">y</a>'
    base = "https://www.worldbank.org/en/research/commodity-markets"
    found = find_link(page.decode(), r"CMO-Historical-Data-Monthly\.xlsx$", 0, base)
    assert found == "https://www.worldbank.org/doc/abc123/CMO-Historical-Data-Monthly.xlsx"
    with pytest.raises(Exception, match="link"):
        find_link(page.decode(), r"outra-coisa\.xls$", 0, base)


# --------------------------------------------------------------------------- empresas

ITR_HEAD = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;"
    "DT_INI_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)
INDEX = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;CATEG_DOC;ID_DOC;DT_RECEB;LINK_DOC"


def itr(rows, scope="con", received="2026-11-10"):
    def line(cnpj, code, text, value, scale="MIL"):
        return f"{cnpj};2026-09-30;1;EMPRESA;1;x;REAL;{scale};ÚLTIMO;2026-07-01;2026-09-30;{code};{text};{value};S"

    return zipped(**{
        "itr_cia_aberta_2026": f"{INDEX}\n11.111.111/0001-11;2026-09-30;1;E;1;ITR;9;{received};x\n",
        f"itr_cia_aberta_DRE_{scope}_2026": "\n".join([ITR_HEAD, *(line(*r) for r in rows)]),
    })  # fmt: skip


def test_n37_statement_scale_date_and_wrong_description(root):
    cnpj = "11.111.111/0001-11"
    rows = [
        (cnpj, "3.01", "Receita de Venda de Bens e/ou Serviços", "1500.0000"),
        (cnpj, "3.03", "Resultado Bruto de Intermediação Financeira", "900"),  # banco: outra conta
        (cnpj, "3.11", "Lucro/Prejuízo Consolidado do Período", "200"),
        (cnpj, "3.04", "Despesas", "1"),
    ]
    found = rows_of(parse(root, "cvm_itr", "itr_2026", itr(rows)), "statements")
    assert {(r["field"], r["value"]) for r in found} == {("receita", 1.5e6), ("lucro", 2e5)}
    assert all(str(r["received"])[:10] == "2026-11-10" for r in found)
    with pytest.raises(ValueError, match="nenhuma conta"):
        parse(root, "cvm_itr", "itr_2026", itr(rows[3:]))


def test_listing_registry_and_filings(root):
    fca = zipped(**{
        "fca_cia_aberta_valor_mobiliario_2026":
            "CNPJ_Companhia;Data_Referencia;Versao;Valor_Mobiliario;Codigo_Negociacao\n"
            "11.111.111/0001-11;2026-01-01;1;Ações Ordinárias;abcd3\n"
            "11.111.111/0001-11;2026-01-01;1;Debêntures;XX\n",
    })  # fmt: skip
    found = rows_of(parse(root, "cvm_fca", "fca_2026", fca), "listings")
    assert [(r["cnpj"], r["ticker"]) for r in found] == [("11111111000111", "ABCD3")]
    cad = "CNPJ_CIA;DENOM_SOCIAL;DENOM_COMERC;SETOR_ATIV;SIT;SIT_EMISSOR\n" \
        "11.111.111/0001-11;EMPRESA SA;EMPRESA;Comércio;ATIVO;FASE OPERACIONAL\n"  # fmt: skip
    found = rows_of(parse(root, "cvm_cad", "companhias", cad.encode("cp1252")), "companies")
    assert found[0]["sector"] == "Comércio" and found[0]["cnpj"] == "11111111000111"
    ipe = zipped(**{
        "ipe_cia_aberta_2026":
            "CNPJ_Companhia;Data_Entrega;Categoria;Assunto;Protocolo_Entrega;Link_Download\n"
            "11.111.111/0001-11;2026-12-01;Fato Relevante;Compra de empresa;7;https://x\n"
            "11.111.111/0001-11;2026-12-01;Calendário de Eventos;y;8;https://x\n",
    })  # fmt: skip
    found = rows_of(parse(root, "cvm_ipe", "ipe_2026", ipe), "filings")
    assert len(found) == 1 and found[0]["subject"] == "Compra de empresa"


def test_insiders_add_buys_and_sells(root):
    head = "CNPJ_Companhia;Data_Referencia;Versao;Tipo_Cargo;Tipo_Movimentacao;Tipo_Ativo;Volume"
    lines = [
        head,
        "11.111.111/0001-11;2026-11-01;1;Diretor;Compra à vista;Ações;1000.5",
        "11.111.111/0001-11;2026-11-01;1;Diretor;Venda à vista;Ações;200",
        "11.111.111/0001-11;2026-11-01;1;Diretor;Compra à vista;Debêntures;999",
        "11.111.111/0001-11;2026-11-01;1;Diretor;Desligamento;Ações;5",
    ]
    content = zipped(**{"vlmo_cia_aberta_con_2026": "\n".join(lines)})
    found = rows_of(parse(root, "cvm_vlmo", "vlmo_2026", content), "insiders")
    assert len(found) == 1 and (found[0]["bought"], found[0]["sold"]) == (1000.5, 200)


def test_property_funds_join_both_files(root):
    general = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Nome_Fundo_Classe;Codigo_ISIN;Segmento_Atuacao;Mandato;Data_Entrega\n"
        "22.222.222/0001-22;2026-11-01;1;FUNDO X;BRXXXXCTF001;Logística;Renda;2026-12-10\n"
    )
    detail = (
        "CNPJ_Fundo_Classe;Data_Referencia;Versao;Patrimonio_Liquido;Valor_Ativo;Cotas_Emitidas;"
        "Valor_Patrimonial_Cotas;Percentual_Dividend_Yield_Mes;Total_Numero_Cotistas\n"
        "22.222.222/0001-22;2026-11-01;1;1000000;1100000;10000;100;0.0085;500\n"
    )
    content = zipped(
        **{"inf_mensal_fii_geral_2026": general, "inf_mensal_fii_complemento_2026": detail}
    )
    found = rows_of(parse(root, "cvm_fii", "fii_2026", content), "fii_monthly")
    assert found[0]["net_worth"] == 1e6 and found[0]["dividend_yield"] == 0.0085
    assert found[0]["isin"] == "BRXXXXCTF001"


def test_sec_frames_tickers_and_plan(root):
    names = {"0": {"cik_str": 320193, "ticker": "aapl", "title": "Apple Inc."}}
    found = rows_of(parse(root, "sec_edgar", "empresas", json.dumps(names).encode()), "us_tickers")
    assert found == [{"cik": 320193, "ticker": "AAPL", "name": "Apple Inc."}]
    frame = {"data": [{"cik": 320193, "start": "2026-07-01", "end": "2026-09-30", "val": 1000}]}
    parsed = parse(root, "sec_edgar", "netincomeloss_2026q3", json.dumps(frame).encode())
    assert rows_of(parsed, "us_statements")[0]["field"] == "lucro"
    plan = connector(root, "sec_edgar").plan(clock_at(2027, 1, 4).now(), 2020)
    assert all(t.contact and t.may_be_missing for t in plan)
    assert len({t.resource for t in plan}) == len(plan)
