"""Arquivos sintéticos das fontes da fase 2, no formato de cada uma. Nenhum número é real."""

import io
import json
import zipfile
from datetime import date

import numpy as np
import pandas as pd

NEFIN = (
    "Date,Rm_minus_Rf,SMB,HML,WML,IML,Risk_Free\n"
    "2026-06-29,0.01,0.001,0.002,0.003,0.004,0.0005\n"
    "2026-06-30,-0.01,0.001,0.002,-0.003,0.004,0.0005\n"
)
DAILY_NEW = (
    "TP_FUNDO_CLASSE;CNPJ_FUNDO_CLASSE;ID_SUBCLASSE;DT_COMPTC;VL_TOTAL;VL_QUOTA;"
    "VL_PATRIM_LIQ;CAPTC_DIA;RESG_DIA;NR_COTST"
)
DAILY_OLD = (
    "TP_FUNDO;CNPJ_FUNDO;DT_COMPTC;VL_TOTAL;VL_QUOTA;VL_PATRIM_LIQ;CAPTC_DIA;RESG_DIA;NR_COTST"
)
CLASSES = (
    "ID_Registro_Fundo;ID_Registro_Classe;CNPJ_Classe;Codigo_CVM;Tipo_Classe;"
    "Denominacao_Social;Situacao;Classificacao;Classe_Cotas"
)
CAD_FI = "TP_FUNDO;CNPJ_FUNDO;DENOM_SOCIAL;SIT;CLASSE;FUNDO_COTAS"


def zipped(**files: str) -> bytes:
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(f"{name}.csv", text.encode("cp1252"))
    return target.getvalue()


def daily_zip(*rows: str, header: str = DAILY_NEW) -> bytes:
    rows = rows or ("CLASSES - FIF;11.111.111/0001-11;;2026-12-01;10;1.5;1000;50;20;3",)
    return zipped(inf_diario=" \n".join([header, *rows]).replace(" \n", "\n"))


def registry_zip(*rows: str) -> bytes:
    return zipped(registro_classe="\n".join([CLASSES, *rows]), registro_fundo="ID;X\n1;2")


def nefin_csv(factors: pd.DataFrame) -> bytes:
    return factors.rename_axis("Date").to_csv().encode()


def fake_factors(
    years: float, sharpe: float = 0.0, seed: int = 1, start="2001-01-02", vol=0.15
) -> pd.DataFrame:
    """Fatores artificiais. `sharpe` é o do momentum, antes dos custos."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, periods=int(years * 252))
    daily = vol / 252**0.5
    data = {name: rng.normal(0, 0.008, len(days)) for name in ("Rm_minus_Rf", "SMB", "HML", "IML")}
    data["WML"] = rng.normal(sharpe * vol / 252, daily, len(days))
    data["Risk_Free"] = 0.0004
    return pd.DataFrame(data, index=days)


def bls_json(code: str, rows: list[tuple[str, str, str]]) -> bytes:
    data = [{"year": y, "period": p, "value": v, "footnotes": [{}]} for y, p, v in rows]
    body = {
        "status": "REQUEST_SUCCEEDED",
        "Results": {"series": [{"seriesID": code, "data": data}]},
    }
    return json.dumps(body).encode()


def h15_csv(rows: list[str]) -> bytes:
    names = ["RIFLGFCY02_N.B", "RIFLGFCY10_N.B", "RIFLGFCY30_N.B"]
    lines = [
        '"Series Description","2 anos","10 anos","30 anos"',
        '"Unit:","Percent:_Per_Year","Percent:_Per_Year","Percent:_Per_Year"',
        '"Unique Identifier: ",' + ",".join(f'"H15/H15/{n}"' for n in names),
        '"Time Period",' + ",".join(f'"{n}"' for n in names),
        *rows,
    ]
    return "\n".join(lines).encode()


def xlsx(rows: list[list], name: str = "Planilha") -> bytes:
    """Planilha mínima: textos em sharedStrings, números direto, como o Excel grava."""
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    texts: list[str] = []
    lines = []
    for number, row in enumerate(rows, start=1):
        cells = []
        for column, value in enumerate(row):
            place = f"{chr(65 + column)}{number}"
            if value is None:
                continue
            if isinstance(value, str):
                texts.append(value)
                cells.append(f'<c r="{place}" t="s"><v>{len(texts) - 1}</v></c>')
            elif isinstance(value, date):
                serial = (value - date(1899, 12, 30)).days
                cells.append(f'<c r="{place}" s="1"><v>{serial}</v></c>')
            else:
                cells.append(f'<c r="{place}"><v>{value}</v></c>')
        lines.append(f'<row r="{number}">{"".join(cells)}</row>')
    shared = "".join(f"<si><t>{text}</t></si>" for text in texts)
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            f"<worksheet {space}><sheetData>{''.join(lines)}</sheetData></worksheet>",
        )
        archive.writestr("xl/sharedStrings.xml", f"<sst {space}>{shared}</sst>")
        office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook {space} xmlns:r="{office}"><sheets>'
            f'<sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        relations = "http://schemas.openxmlformats.org/package/2006/relationships"
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{relations}">'
            f'<Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{office}/sharedStrings" Target="sharedStrings.xml"/>'
            f'<Relationship Id="rId3" Type="{office}/styles" Target="styles.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "xl/styles.xml",
            f'<styleSheet {space}><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14"/>'
            "</cellXfs></styleSheet>",
        )
        archive.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{relations}"><Relationship Id="rId1" '
            f'Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
    return target.getvalue()


def cot_json(rows: list[tuple[str, str, int, int, int]]) -> bytes:
    """rows: (data, contrato, total, alavancados comprados, alavancados vendidos)."""
    return json.dumps(
        [
            {
                "report_date_as_yyyy_mm_dd": f"{day}T00:00:00.000",
                "cftc_contract_market_code": code,
                "open_interest_all": str(total),
                "asset_mgr_positions_long": "10",
                "asset_mgr_positions_short": "30",
                "lev_money_positions_long": str(long),
                "lev_money_positions_short": str(short),
                "dealer_positions_long_all": "5",
                "dealer_positions_short_all": "5",
            }
            for day, code, total, long, short in rows
        ]
    ).encode()
