"""Estados Unidos: BLS, BEA, Federal Reserve Board, Fed da Filadélfia e CFTC."""

import csv
import io
import json
import re
from datetime import date, datetime

import pandas as pd

from gii.core.config import ActiveSource
from gii.sources.base import FetchTask, ParsedCapture, only_tables, series_capture
from gii.sources.sheets import sheet_rows, text_of
from gii.sources.texts import TEXT_COLUMNS, page_text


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

BLS_SERIES = {  # até 25 consultas por dia, uma por série
    "CUSR0000SA0": ("Inflação ao consumidor (CPI-U), com ajuste sazonal", "índice"),
    "CUSR0000SA0L1E": ("CPI sem alimentos e energia, com ajuste sazonal", "índice"),
    "CUSR0000SAH1": ("CPI de moradia, com ajuste sazonal", "índice"),
    "CUSR0000SASLE": ("CPI de serviços sem energia, com ajuste sazonal", "índice"),
    "CUSR0000SACL1E": ("CPI de bens sem alimentos e energia, com ajuste sazonal", "índice"),
    "CUSR0000SAF1": ("CPI de alimentos, com ajuste sazonal", "índice"),
    "WPSFD4": ("Preços ao produtor, demanda final, com ajuste sazonal", "índice"),
    "CUUR0000SA0": ("Inflação ao consumidor (CPI-U), sem ajuste sazonal", "índice"),
    "CUUR0000SA0L1E": ("Inflação sem alimentos e energia, sem ajuste sazonal", "índice"),
    "LNS14000000": ("Desemprego, com ajuste sazonal", "%"),
    "LNS13327709": ("Desemprego ampliado (U-6), com ajuste sazonal", "%"),
    "LNS12300060": ("Emprego de 25 a 54 anos sobre a população, com ajuste sazonal", "%"),
    "CES0000000001": ("Empregos fora do campo, com ajuste sazonal", "milhares"),
    "CES0500000003": ("Salário médio por hora, setor privado, com ajuste sazonal", "US$"),
    "JTS000000000000000JOL": ("Vagas em aberto (JOLTS), com ajuste sazonal", "milhares"),
    "JTS000000000000000QUR": ("Taxa de demissões voluntárias (JOLTS), com ajuste", "%"),
}


class BlsConnector(_Usa):
    """API 1.0, sem cadastro: um pedido por série, com os três anos mais recentes."""

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [
            FetchTask(
                self.source_id,
                f"serie_{code.lower()}",
                "json",
                f"{self._url}{code}",
                {},
                {},
                "week",  # sai no meio do mês: uma vez por mês poderia chegar com 30 dias de atraso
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
        return series_capture(series_id, [(series_id, name, unit, None, "mensal")], rows)


# ---------------------------------------------------------------------------- BEA

BEA_SERIES = {  # código da série: (nome, unidade, frequência)
    "A191RL": ("PIB real, variação anualizada no trimestre", "% ao ano", "trimestral"),
    "A191RX": ("PIB real, em dólares encadeados", "US$ milhões", "trimestral"),
    "DPCERX": ("Consumo real das famílias", "US$ milhões", "mensal"),
    "A067RX": ("Renda disponível real", "US$ milhões", "mensal"),
    "A072RC": ("Taxa de poupança das famílias", "%", "mensal"),
    "DPCERG": ("Índice de preços PCE", "índice", "mensal"),
    "DPCCRG": ("Índice de preços PCE sem alimentos e energia", "índice", "mensal"),
}


class BeaConnector(_Usa):
    """Arquivos com todas as tabelas: 'código,período,"valor"'. Lê só as séries da lista."""

    def __init__(self, source: ActiveSource) -> None:
        super().__init__(source)
        self._monthly = source.recursos["mensal"]

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        files = (("nipa_trimestral", self._url), ("nipa_mensal", self._monthly))
        return [
            FetchTask(self.source_id, name, "txt", url, {}, {}, "month", must_contain="DPCERG")
            for name, url in files
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        letter, frequency = ("M", "mensal") if "mensal" in meta["resource"] else ("Q", "trimestral")
        period = month_period if letter == "M" else quarter_period
        wanted = {code for code, (*_, f) in BEA_SERIES.items() if f == frequency}
        pattern = re.compile(rf'"?(\w+)"?,"?(\d{{4}}){letter}(\d{{1,2}})"?,"?(-?[\d,.]+)"?\s*$')
        rows = []
        for line in io.StringIO(content.decode("utf-8-sig")):
            match = pattern.match(line)
            if match and match[1] in wanted:
                value = float(match[4].replace(",", ""))
                code = f"{self.source_id}:{match[1]}"
                rows.append((code, *period(int(match[2]), int(match[3])), value))
        found = {row[0].partition(":")[2] for row in rows}
        if wanted - found:
            raise ValueError(
                f"faltam séries no arquivo do BEA: {', '.join(sorted(wanted - found))}"
            )
        described = [
            (f"{self.source_id}:{code}", *BEA_SERIES[code][:2], None, frequency) for code in found
        ]
        return series_capture(f"{self.source_id}:{letter}", sorted(described), rows)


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


TIPS = {
    "TIPSY05": ("Juro real dos EUA, 5 anos", "% ao ano"),
    "TIPSY10": ("Juro real dos EUA, 10 anos", "% ao ano"),
    "BKEVEN05": ("Inflação embutida, 5 anos", "% ao ano"),
    "BKEVEN10": ("Inflação embutida, 10 anos", "% ao ano"),
}
CREDIT = {
    "ebp": ("Prêmio de risco de crédito (EBP)", "pontos"),
    "gz_spread": ("Diferença de juro entre empresas e governo", "pontos"),
}
FOMC_LINK = r"/newsevents/pressreleases/monetary\d{8}a\.htm$"


class FedBoardConnector(_Usa):
    parser_version = 2

    def __init__(self, source: ActiveSource) -> None:
        super().__init__(source)
        self._more = source.recursos

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        def task(name: str, ext: str, url: str, every: str, **more) -> FetchTask:
            return FetchTask(self.source_id, name, ext, url, {}, {}, every, **more)

        page = self._more["fomc"]
        return [
            task("h15_tesouro", "csv", self._url, "day", must_contain="Time Period"),
            task("juro_real", "csv", self._more["tips"], "week", must_contain="TIPSY10"),
            task("premio_credito", "csv", self._more["ebp"], "week", must_contain="ebp"),
            task("fomc_atual", "html", page, "week", link=FOMC_LINK),
            task("fomc_anterior", "html", page, "week", link=FOMC_LINK, link_from_last=1),
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        kind = meta["resource"]
        if kind.startswith("fomc"):
            return self._statement(meta, content)
        if kind == "juro_real":
            return dated_columns(self.source_id, content, TIPS, "diaria")
        if kind == "premio_credito":
            return dated_columns(self.source_id, content, CREDIT, "mensal")
        return self._yields(content)

    def _statement(self, meta: dict, content: bytes) -> ParsedCapture:
        day = re.search(r"monetary(\d{8})a", meta["url"])
        if not day:
            raise ValueError("o endereço do comunicado do Fed não traz a data")
        text = page_text(content.decode("utf-8", "replace"))
        start = re.search(r"For release at[^\n]*\n", text)
        text = text[start.end() :] if start else text
        end = re.search(r"For media inquiries|Implementation Note issued|Last Update", text)
        text = text[: end.start()].strip() if end else text.strip()
        if len(text) < 200:
            raise ValueError("o comunicado do Fed veio sem texto")
        row = pd.DataFrame(
            [("fomc", pd.Timestamp(day[1]).date(), "Comunicado do Fed", text)], columns=TEXT_COLUMNS
        )
        return only_tables(f"{self.source_id}:{meta['resource']}", texts=row)

    def _yields(self, content: bytes) -> ParsedCapture:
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
        return series_capture(self.source_id, described, rows)


def dated_columns(
    source_id: str, content: bytes, wanted: dict[str, tuple[str, str]], frequency: str
) -> ParsedCapture:
    """CSV com linhas de aviso no começo, uma coluna de data e uma coluna por série."""
    lines = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
    top = next((n for n, x in enumerate(lines) if x and x[0].strip().lower() == "date"), None)
    if top is None:
        raise ValueError("o arquivo não tem a coluna de data")
    columns = {name.strip(): n for n, name in enumerate(lines[top])}
    missing = [name for name in wanted if name not in columns]
    if missing:
        raise ValueError(f"faltam colunas: {', '.join(missing)}")
    data = pd.DataFrame(
        [line for line in lines[top + 1 :] if len(line) == len(lines[top])], columns=lines[top]
    )
    days = pd.to_datetime(data.iloc[:, 0].str.strip(), format="mixed")
    parts = []
    for name in wanted:
        values = pd.to_numeric(data.iloc[:, columns[name]].str.strip(), errors="coerce")
        start = days.dt.to_period("M").dt.start_time if frequency == "mensal" else days
        end = start + pd.offsets.MonthEnd(0) if frequency == "mensal" else days
        part = pd.DataFrame({"s": f"{source_id}:{name}", "a": start, "b": end, "v": values})
        parts.append(part.dropna(subset=["v"]))
    described = [(f"{source_id}:{n}", *about, None, frequency) for n, about in wanted.items()]
    rows = pd.concat(parts, ignore_index=True).to_numpy().tolist()
    return series_capture(f"{source_id}:{next(iter(wanted))}", described, rows)


def _term(name: str) -> str:
    kind, number = name[-3], int(name[-2:])
    word = ("mês", "meses") if kind == "M" else ("ano", "anos")
    return f"{number} {word[number > 1]}"


# ------------------------------------------------------------ Fed da Filadélfia

PHILLY_FILES = {  # arquivo: (prefixo das colunas, nome, unidade, frequência)
    "routputMvQd": ("ROUTPUT", "PIB real dos EUA", "US$ bilhões, base varia", "trimestral"),
    "pcpiMvMd": ("PCPI", "Inflação ao consumidor (CPI)", "índice, base varia", "mensal"),
    "pcpixMvMd": ("PCPIX", "CPI sem alimentos e energia", "índice, base varia", "mensal"),
    "iptMvMd": ("IPT", "Produção industrial", "índice, base varia", "mensal"),
    "employMvMd": ("EMPLOY", "Empregos fora do campo", "milhares", "mensal"),
    "rucQvMd": ("RUC", "Desemprego", "%", "mensal"),
    "hstartsMvMd": ("HSTARTS", "Início de construção de casas", "milhares, taxa anual", "mensal"),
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

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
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
        sheet = [[text_of(cell) for cell in row] for row in sheet_rows(content)]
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
        return series_capture(series_id, described, rows, {"vintages": table})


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

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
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
        return series_capture(self.source_id, list(described.values()), rows)
