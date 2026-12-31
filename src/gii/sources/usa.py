"""Estados Unidos: BLS, BEA, Federal Reserve Board, Fed da Filadélfia e CFTC."""

import csv
import io
import json
import re
from datetime import date, datetime

import pandas as pd

from gii.core.config import ActiveSource
from gii.sources.base import OBSERVATION_COLUMNS, SERIES_COLUMNS, FetchTask, ParsedCapture
from gii.sources.xlsx import first_sheet


def _parsed(
    scope: str, described: list[tuple], rows: list[tuple], tables: dict | None = None
) -> ParsedCapture:
    """described: linhas de SERIES_COLUMNS. rows: (série, início, fim, valor)."""
    if not rows:
        raise ValueError("a resposta não trouxe nenhum valor")
    observations = pd.DataFrame(rows, columns=OBSERVATION_COLUMNS[:-1])
    observations["published_at"] = pd.NaT
    for name in ("valid_start", "valid_end"):
        observations[name] = pd.to_datetime(observations[name])
    covers = (observations["valid_start"].min().date(), observations["valid_end"].max().date())
    series = pd.DataFrame(described, columns=SERIES_COLUMNS)
    return ParsedCapture(scope, covers, series, observations, tables or {})


def month_period(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    return start, (pd.Timestamp(start) + pd.offsets.MonthEnd(0)).date()


def quarter_period(year: int, quarter: int) -> tuple[date, date]:
    return date(year, quarter * 3 - 2, 1), month_period(year, quarter * 3)[1]


class _Usa:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso


# ---------------------------------------------------------------------------- BLS

BLS_SERIES = {
    "CUUR0000SA0": ("Inflação ao consumidor (CPI-U), sem ajuste sazonal", "índice"),
    "CUUR0000SA0L1E": ("Inflação sem alimentos e energia, sem ajuste sazonal", "índice"),
    "LNS14000000": ("Desemprego, com ajuste sazonal", "%"),
    "CES0000000001": ("Empregos fora do campo, com ajuste sazonal", "milhares"),
}


class BlsConnector(_Usa):
    """API 1.0, sem cadastro: um pedido por série, com os três anos mais recentes."""

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            FetchTask(
                self.source_id,
                f"serie_{code.lower()}",
                "json",
                f"{self._url}{code}",
                {},
                {},
                "month",
                must_contain="REQUEST_SUCCEEDED",
            )
            for code in BLS_SERIES
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        answer = json.loads(content.decode("utf-8-sig"))
        if answer.get("status") != "REQUEST_SUCCEEDED":
            raise ValueError(f"o BLS respondeu: {answer.get('message') or answer.get('status')}")
        series = answer["Results"]["series"][0]
        code = series["seriesID"]
        name, unit = BLS_SERIES[code]
        series_id = f"{self.source_id}:{code}"
        rows = [
            (
                series_id,
                *month_period(int(r["year"]), int(r["period"][1:])),
                float(r["value"].replace(",", "")),
            )
            for r in series["data"]
            # M13 é a média do ano; '-' marca mês sem coleta
            if re.fullmatch(r"M(0[1-9]|1[0-2])", r["period"]) and r["value"].strip("- ")
        ]
        return _parsed(series_id, [(series_id, name, unit, None, "mensal")], rows)


# ---------------------------------------------------------------------------- BEA

BEA_LINES = {  # tabela: (frequência, {linha: (nome, unidade)})
    "T10101": ("Q", {"1": ("PIB real, variação anualizada no trimestre", "% ao ano")}),
    "T20600": ("M", {"1": ("Renda pessoal, taxa anualizada", "US$ milhões")}),
}


class BeaConnector(_Usa):
    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            FetchTask(
                self.source_id,
                f"nipa_{table.lower()}",
                "json",
                self._url,
                {
                    "method": "GetData",
                    "DatasetName": "NIPA",
                    "TableName": table,
                    "Frequency": frequency,
                    "Year": "ALL",
                    "ResultFormat": "JSON",
                },
                {},
                "month",
                key_param="UserID",
                must_contain='"DataValue"',
            )
            for table, (frequency, _) in BEA_LINES.items()
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        table = meta["resource"].removeprefix("nipa_").upper()
        frequency, lines = BEA_LINES[table]
        data = json.loads(content.decode("utf-8-sig"))["BEAAPI"]["Results"]["Data"]
        rows = []
        for item in data:
            if item["LineNumber"] not in lines:
                continue
            year, number = re.fullmatch(r"(\d{4})[QM](\d{1,2})", item["TimePeriod"]).groups()
            period = quarter_period if frequency == "Q" else month_period
            value = float(item["DataValue"].replace(",", ""))
            code = f"{self.source_id}:{table.lower()}-{item['LineNumber']}"
            rows.append((code, *period(int(year), int(number)), value))
        described = [
            (
                f"{self.source_id}:{table.lower()}-{line}",
                name,
                unit,
                None,
                "trimestral" if frequency == "Q" else "mensal",
            )
            for line, (name, unit) in lines.items()
        ]
        return _parsed(f"{self.source_id}:{table.lower()}-1", described, rows)


# ------------------------------------------------------------------ Fed Board, H.15

TREASURY_YEARS = {
    "RIFLGFCM01": 1 / 12,
    "RIFLGFCM03": 0.25,
    "RIFLGFCM06": 0.5,
    "RIFLGFCY01": 1,
    "RIFLGFCY02": 2,
    "RIFLGFCY03": 3,
    "RIFLGFCY05": 5,
    "RIFLGFCY07": 7,
    "RIFLGFCY10": 10,
    "RIFLGFCY20": 20,
    "RIFLGFCY30": 30,
}


class FedBoardConnector(_Usa):
    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            FetchTask(
                self.source_id,
                "h15_tesouro",
                "csv",
                self._url,
                {},
                {},
                "day",
                must_contain="Time Period",
            )
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        lines = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
        top = next((n for n, line in enumerate(lines) if line and line[0] == "Time Period"), None)
        if top is None:
            raise ValueError("o arquivo do Fed não tem a linha 'Time Period'")
        columns = {
            position: name.strip().removesuffix("_N.B")
            for position, name in enumerate(lines[top])
            if name.strip().removesuffix("_N.B") in TREASURY_YEARS
        }
        if "RIFLGFCY10" not in columns.values():
            raise ValueError("o arquivo do Fed não traz o título de 10 anos")
        rows = []
        for line in lines[top + 1 :]:
            if not line or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", line[0]):
                continue
            day = date.fromisoformat(line[0])
            for position, name in columns.items():
                # 'ND' é dia sem negociação
                if position < len(line) and re.fullmatch(r"-?\d+(\.\d+)?", line[position].strip()):
                    rows.append((f"{self.source_id}:{name}", day, day, float(line[position])))
        described = [
            (
                f"{self.source_id}:{name}",
                f"Título dos EUA, {_term(name)}",
                "% ao ano",
                None,
                "diaria",
            )
            for name in columns.values()
        ]
        return _parsed(self.source_id, described, rows)


def _term(name: str) -> str:
    kind, number = name[-3], int(name[-2:])
    word = ("mês", "meses") if kind == "M" else ("ano", "anos")
    return f"{number} {word[number > 1]}"


# ------------------------------------------------------------ Fed da Filadélfia

PHILLY_FILES = {  # arquivo: (prefixo das colunas, nome, unidade, frequência)
    "routputMvQd": ("ROUTPUT", "PIB real dos EUA", "US$ bilhões, base varia", "trimestral"),
    "pcpiMvMd": ("PCPI", "Inflação ao consumidor (CPI)", "índice, base varia", "mensal"),
}


def vintage_date(label: str, prefix: str) -> date | None:
    """'ROUTPUT65M11' e 'PCPI2005M1': último dia do mês. A fonte não informa o dia exato."""
    match = re.fullmatch(rf"{prefix}(\d{{2}}|\d{{4}})([MQ])(\d{{1,2}})", label.strip().upper())
    if not match:
        return None
    year, number = int(match[1]), int(match[3])
    if year < 100:
        year += 1900 if year >= 60 else 2000
    return month_period(year, number * 3 if match[2] == "Q" else number)[1]


class PhillyConnector(_Usa):
    """Cada coluna da planilha é a série inteira como publicada naquele mês."""

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            FetchTask(
                self.source_id,
                name.lower(),
                "xlsx",
                f"{self._url}{name}.xlsx",
                {},
                {},
                "month",
            )
            for name in PHILLY_FILES
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        file = next(name for name in PHILLY_FILES if name.lower() == meta["resource"])
        prefix, name, unit, frequency = PHILLY_FILES[file]
        sheet = first_sheet(content)
        header = sheet[0]
        dates = {n: vintage_date(text, prefix) for n, text in enumerate(header)}
        dates = {n: day for n, day in dates.items() if day}
        if not dates:
            raise ValueError(f"nenhuma coluna {prefix} na planilha do Fed da Filadélfia")
        series_id = f"{self.source_id}:{prefix.lower()}"
        versions = []
        for line in sheet[1:]:
            match = re.fullmatch(r"(\d{4}):(Q?)(\d{1,2})", line[0].strip()) if line else None
            if not match:
                continue
            period = quarter_period if match[2] else month_period
            start, end = period(int(match[1]), int(match[3]))
            for column, day in dates.items():
                text = line[column].strip() if column < len(line) else ""
                if re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", text):  # '#N/A' é sem valor
                    versions.append((series_id, start, end, day, float(text)))
        table = pd.DataFrame(
            versions, columns=["series_id", "valid_start", "valid_end", "published_at", "value"]
        )
        latest = [v for v in versions if v[3] == max(dates.values())]
        rows = [(series, start, end, value) for series, start, end, _, value in latest]
        described = [(series_id, name, unit, None, frequency)]
        return _parsed(series_id, described, rows, {"vintages": table})


# --------------------------------------------------------------------------- CFTC

COT_MARKETS = {  # código do contrato: nome
    "13874A": "S&P 500 (E-mini)",
    "209742": "Nasdaq 100 (E-mini)",
    "043602": "Título dos EUA de 10 anos",
    "098662": "Índice do dólar",
    "099741": "Euro",
    "102741": "Real",
}
COT_GROUPS = {  # nome no GII: (coluna comprada, coluna vendida, descrição)
    "gestoras": ("asset_mgr_positions_long", "asset_mgr_positions_short", "gestoras"),
    "alavancados": (
        "lev_money_positions_long",
        "lev_money_positions_short",
        "fundos alavancados",
    ),
    "bancos": ("dealer_positions_long_all", "dealer_positions_short_all", "bancos e corretoras"),
}


class CftcConnector(_Usa):
    """Relatório de futuros financeiros (TFF), só futuros."""

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        codes = ",".join(f"'{code}'" for code in COT_MARKETS)
        fields = [name for long, short, _ in COT_GROUPS.values() for name in (long, short)]
        columns = [
            "report_date_as_yyyy_mm_dd",
            "cftc_contract_market_code",
            "open_interest_all",
            *fields,
        ]
        return [
            FetchTask(
                self.source_id,
                "tff_futuros",
                "json",
                self._url,
                {
                    "$select": ",".join(columns),
                    "$where": f"cftc_contract_market_code in({codes})",
                    "$order": "report_date_as_yyyy_mm_dd,cftc_contract_market_code",
                    "$limit": "50000",
                },
                {},
                "week",
                must_contain="report_date_as_yyyy_mm_dd",
            )
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        """O período é a terça de referência. A divulgação costuma ser na sexta seguinte."""
        rows, described = [], {}
        for item in json.loads(content.decode("utf-8-sig")):
            code = item["cftc_contract_market_code"].strip()
            if code not in COT_MARKETS or not item.get("open_interest_all"):
                continue
            day = date.fromisoformat(item["report_date_as_yyyy_mm_dd"][:10])
            values = {"total": (float(item["open_interest_all"]), "contratos em aberto")}
            for group, (long, short, label) in COT_GROUPS.items():
                if item.get(long) is not None and item.get(short) is not None:
                    values[group] = (float(item[long]) - float(item[short]), f"{label}, líquido")
            for name, (value, label) in values.items():
                series_id = f"{self.source_id}:{code.lower()}:{name}"
                rows.append((series_id, day, day, value))
                described[series_id] = (
                    series_id,
                    f"{COT_MARKETS[code]}, {label}",
                    "contratos",
                    None,
                    "semanal",
                )
        return _parsed(self.source_id, list(described.values()), rows)
