"""Mundo: OCDE, BIS, Banco Mundial, Fed de Nova York, EIA, Tesouro dos EUA, GPR, EPU e ONS."""

import csv
import io
import json
import re
import zipfile
from datetime import datetime

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import FetchTask, ParsedCapture, series_capture
from gii.sources.sheets import day_of, number_of, sheet_rows, text_of


class _World:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso
        self._more = source.recursos

    def _task(self, name: str, ext: str, url: str, every: str, **more) -> FetchTask:
        params = more.pop("params", {})
        return FetchTask(self.source_id, name, ext, url, params, {}, every, **more)

    def _months(self, table: dict[str, tuple[str, str, dict]]) -> ParsedCapture:
        """table: código -> (nome, unidade, {mês: valor})."""
        rows, described = [], []
        for code, (name, unit, values) in table.items():
            series_id = f"{self.source_id}:{code}"
            described.append((series_id, name, unit, None, "mensal"))
            for month, value in values.items():
                start = pd.Timestamp(month).replace(day=1)
                rows.append((series_id, start, start + pd.offsets.MonthEnd(0), value))
        return series_capture(self.source_id, described, rows)


# --------------------------------------------------------------------------- OCDE

CLI_AREAS = {
    "G20": "G20",
    "USA": "Estados Unidos",
    "BRA": "Brasil",
    "CHN": "China",
    "DEU": "Alemanha",
    "FRA": "França",
    "ITA": "Itália",
    "GBR": "Reino Unido",
    "JPN": "Japão",
    "IND": "Índia",
    "KOR": "Coreia do Sul",
    "MEX": "México",
    "CAN": "Canadá",
    "AUS": "Austrália",
    "TUR": "Turquia",
    "IDN": "Indonésia",
    "ZAF": "África do Sul",
    "ESP": "Espanha",
}


class OecdConnector(_World):
    """Indicador antecedente com amplitude ajustada. 100 é a tendência."""

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        key = f"{'+'.join(CLI_AREAS)}.M.LI.IX._Z.AA.IX._Z.H"
        params = {
            "startPeriod": "1990-01",
            "dimensionAtObservation": "AllDimensions",
            "format": "jsondata",
        }
        return [self._task("cli", "json", f"{self._url}{key}", "week", params=params)]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        data = json.loads(content.decode("utf-8-sig"))["data"]
        dimensions = data["structure"]["dimensions"]["observation"]
        place = {d["id"]: n for n, d in enumerate(dimensions)}
        labels = [[v["id"] for v in d["values"]] for d in dimensions]
        table: dict[str, tuple[str, str, dict]] = {}
        for key, value in data["dataSets"][0]["observations"].items():
            position = [int(n) for n in key.split(":")]
            area = labels[place["REF_AREA"]][position[place["REF_AREA"]]]
            month = labels[place["TIME_PERIOD"]][position[place["TIME_PERIOD"]]]
            if value[0] is None:
                continue
            name = f"Indicador antecedente, {CLI_AREAS.get(area, area)}"
            table.setdefault(area, (name, "índice", {}))[2][month] = float(value[0])
        return self._months(dict(sorted(table.items())))


# ---------------------------------------------------------------------------- BIS

BIS_AREAS = {
    "BR": "Brasil",
    "US": "Estados Unidos",
    "CN": "China",
    "XM": "zona do euro",
    "GB": "Reino Unido",
    "JP": "Japão",
    "IN": "Índia",
    "KR": "Coreia do Sul",
    "MX": "México",
    "ZA": "África do Sul",
    "TR": "Turquia",
    "CL": "Chile",
}


class BisConnector(_World):
    """Arquivos com tudo. Cada célula vem como 'BR: Brazil', e cada coluna, como 'FREQ: ...'."""

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [
            self._task("hiato", "zip", self._url, "month"),
            self._task("dsr", "zip", self._more["dsr"], "month"),
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        kind = meta["resource"]
        rows, described = [], {}
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            member = max(archive.infolist(), key=lambda i: i.file_size)
            with archive.open(member) as raw:
                lines = csv.reader(io.TextIOWrapper(raw, "utf-8-sig", newline=""))
                header = [name.partition(":")[0].strip().upper() for name in next(lines)]
                column = {name: n for n, name in enumerate(header)}
                area = next((c for c in ("BORROWERS_CTY", "REF_AREA") if c in column), None)
                needed = ("TIME_PERIOD", "OBS_VALUE")
                if area is None or any(c not in column for c in needed):
                    raise ValueError("as colunas do arquivo do BIS mudaram")
                for line in lines:
                    codes = {c: line[n].partition(":")[0].strip() for c, n in column.items()}
                    if codes[area] not in BIS_AREAS or not self._wanted(kind, codes):
                        continue
                    period = re.fullmatch(r"(\d{4})-Q(\d)", codes["TIME_PERIOD"])
                    if not period or not re.fullmatch(r"-?\d+(\.\d+)?", codes["OBS_VALUE"]):
                        continue
                    start = pd.Timestamp(int(period[1]), int(period[2]) * 3 - 2, 1)
                    series_id = f"{self.source_id}:{kind}:{codes[area]}"
                    end = start + pd.offsets.QuarterEnd(0)
                    rows.append((series_id, start, end, float(codes["OBS_VALUE"])))
                    what = "Excesso de crédito" if kind == "hiato" else "Serviço da dívida privada"
                    unit = "pontos do PIB" if kind == "hiato" else "% da renda"
                    name = f"{what}, {BIS_AREAS[codes[area]]}"
                    described[series_id] = (series_id, name, unit, None, "trimestral")
        return series_capture(f"{self.source_id}:{kind}", sorted(described.values()), rows)

    @staticmethod
    def _wanted(kind: str, codes: dict[str, str]) -> bool:
        if kind == "hiato":  # C é a distância entre o crédito e a tendência
            return codes.get("CG_DTYPE", "C") == "C"
        return codes.get("DSR_BORROWERS", "P") == "P"  # setor privado não financeiro


# ------------------------------------------------------------------ Banco Mundial

COMMODITIES = {  # começo do nome na planilha: (código no GII, nome)
    "Crude oil, Brent": ("CRUDE_BRENT", "Petróleo Brent"),
    "Crude oil, WTI": ("CRUDE_WTI", "Petróleo WTI"),
    "Natural gas, Europe": ("NGAS_EUR", "Gás natural, Europa"),
    "Coal, Australian": ("COAL_AUS", "Carvão"),
    "Coffee, Arabica": ("COFFEE_ARABIC", "Café arábica"),
    "Cocoa": ("COCOA", "Cacau"),
    "Soybeans": ("SOYBEANS", "Soja"),
    "Maize": ("MAIZE", "Milho"),
    "Wheat, US HRW": ("WHEAT_US_HRW", "Trigo"),
    "Rice, Thai 5%": ("RICE_05", "Arroz"),
    "Beef": ("BEEF", "Carne bovina"),
    "Sugar, world": ("SUGAR_WLD", "Açúcar"),
    "Cotton, A Index": ("COTTON_A_INDX", "Algodão"),
    "Urea": ("UREA_EE_BULK", "Ureia"),
    "Aluminum": ("ALUMINUM", "Alumínio"),
    "Iron ore, cfr spot": ("IRON_ORE", "Minério de ferro"),
    "Copper": ("COPPER", "Cobre"),
    "Nickel": ("NICKEL", "Níquel"),
    "Gold": ("GOLD", "Ouro"),
    "Silver": ("SILVER", "Prata"),
}


class PinkSheetConnector(_World):
    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        link = r"CMO-Historical-Data-Monthly\.xlsx$"
        return [self._task("precos_mensais", "xlsx", self._url, "week", link=link)]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        """Uma linha com os nomes, outra com as unidades, e os meses como '1960M01'."""
        sheet = [[text_of(c).strip() for c in row] for row in sheet_rows(content, "Monthly Prices")]
        first = next((n for n, r in enumerate(sheet) if re.fullmatch(r"\d{4}M\d\d", r[0])), None)
        if first is None:
            raise ValueError("a planilha do Banco Mundial não tem meses como 1960M01")
        header = next(
            (n for n in range(first) if any(c.startswith("Crude oil, Brent") for c in sheet[n])),
            None,
        )
        if header is None:
            raise ValueError("a planilha do Banco Mundial não tem o petróleo Brent")
        table = {}
        for column, title in enumerate(sheet[header]):
            clean = title.replace("*", "").strip()
            known = next((v for k, v in COMMODITIES.items() if clean == k), None) or next(
                (v for k, v in COMMODITIES.items() if clean.startswith(k)), None
            )
            if known is None or known[0] in table:
                continue
            unit = sheet[header + 1][column].strip("() ") if header + 1 < first else ""
            values = {
                f"{row[0][:4]}-{row[0][5:]}-01": float(row[column])
                for row in sheet[first:]
                if re.fullmatch(r"\d{4}M\d\d", row[0]) and re.fullmatch(r"\d+(\.\d+)?", row[column])
            }
            if values:
                table[known[0]] = (known[1], unit.replace("$", "US$") or "US$", values)
        return self._months(table)


# --------------------------------------------------------------- Fed de Nova York


class NewYorkFedConnector(_World):
    parser_version = 2  # datas dos gargalos em texto

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [
            self._task("premio_de_prazo", "xls", self._url, "month"),
            self._task("recessao", "xls", self._more["recessao"], "month"),
            self._task("gargalos", "xls", self._more["gargalos"], "month"),
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        kind = meta["resource"]
        if kind == "premio_de_prazo":
            wanted = {
                "ACMTP10": ("Prêmio de prazo dos EUA, 10 anos", "pontos", 1.0),
                "ACMTP02": ("Prêmio de prazo dos EUA, 2 anos", "pontos", 1.0),
            }
            return self._months(dated_sheet(sheet_rows(content, "Monthly"), wanted, "DATE"))
        if kind == "recessao":
            wanted = {
                "Rec_prob": ("Chance de recessão em 12 meses", "%", 100.0),
                "NBER_Rec": ("Recessão oficial dos EUA (NBER)", "0 ou 1", 1.0),
            }
            return self._months(dated_sheet(sheet_rows(content), wanted, "Date"))
        values = {}
        for row in sheet_rows(content, "Monthly"):
            day = (day_of(row[0]) or _text_day(text_of(row[0]))) if row else None
            number = number_of(row[1]) if len(row) > 1 else None
            if day and number is not None:
                values[f"{day:%Y-%m-01}"] = number
        if len(values) < 100:
            raise ValueError("a planilha de gargalos do Fed de Nova York veio sem a série")
        return self._months({"gscpi": ("Gargalos globais de suprimento", "desvios", values)})


def dated_sheet(
    sheet: list[list], wanted: dict[str, tuple[str, str, float]], date_name: str
) -> dict[str, tuple[str, str, dict]]:
    """Planilha com uma linha de nomes e uma coluna de datas. O código sai em minúsculas."""
    names = {k.lower(): k for k in (*wanted, date_name)}
    top = next(
        (
            n
            for n, row in enumerate(sheet)
            if {k.lower() for k in wanted} <= {text_of(c).strip().lower() for c in row}
        ),
        None,
    )
    if top is None:
        raise ValueError(f"faltam colunas na planilha: {', '.join(wanted)}")
    place = {names.get(text_of(c).strip().lower()): n for n, c in enumerate(sheet[top])}
    when = place.get(date_name, 0)
    table = {}
    for name, (label, unit, factor) in wanted.items():
        values = {}
        for row in sheet[top + 1 :]:
            day = day_of(row[when]) or _text_day(text_of(row[when]))
            number = number_of(row[place[name]])
            if day and number is not None:
                values[f"{day:%Y-%m-01}"] = number * factor
        code = name if name.isupper() else name.lower()
        table[code] = (label, unit, values)
    return table


def _text_day(text: str):
    try:
        return datetime.strptime(text.strip(), "%d-%b-%Y").date()  # noqa: DTZ007
    except ValueError:
        return None


# ------------------------------------------------------------ EIA, Tesouro dos EUA

EIA_FILES = {
    "brent": ("pet/hist_xls/RBRTEd.xls", "Petróleo Brent, à vista", "US$ por barril"),
    "wti": ("pet/hist_xls/RWTCd.xls", "Petróleo WTI, à vista", "US$ por barril"),
    "gas": ("ng/hist_xls/RNGWHHDd.xls", "Gás natural, Henry Hub", "US$ por milhão de BTU"),
}


class EiaConnector(_World):
    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [
            self._task(name, "xls", f"{self._url}{path}", "day")
            for name, (path, *_) in EIA_FILES.items()
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        _, name, unit = EIA_FILES[meta["resource"]]
        series_id = f"{self.source_id}:{meta['resource']}"
        rows = []
        for row in sheet_rows(content, "Data 1"):
            day = day_of(row[0]) if row else None
            value = number_of(row[1]) if len(row) > 1 else None
            if day and value is not None:
                rows.append((series_id, day, day, value))
        return series_capture(series_id, [(series_id, name, unit, "USD", "diaria")], rows)


class TreasuryConnector(_World):
    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        params = {
            "fields": "record_date,tot_pub_debt_out_amt",
            "sort": "-record_date",
            "page[size]": "10000",
        }
        need = "tot_pub_debt_out_amt"
        return [self._task("divida", "json", self._url, "week", params=params, must_contain=need)]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        series_id = f"{self.source_id}:divida"
        rows = [
            (series_id, r["record_date"], r["record_date"], float(r["tot_pub_debt_out_amt"]) / 1e12)
            for r in json.loads(content.decode("utf-8-sig"))["data"]
            if re.fullmatch(r"\d+(\.\d+)?", str(r["tot_pub_debt_out_amt"]))
        ]
        about = (series_id, "Dívida pública total dos EUA", "US$ trilhões", "USD", "diaria")
        return series_capture(series_id, [about], rows)


# ---------------------------------------------------------------- incerteza (GPR, EPU)


class GprConnector(_World):
    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [self._task("mensal", "xls", self._url, "week")]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        wanted = {
            "GPR": ("Risco geopolítico mundial", "índice", 1.0),
            "GPRC_BRA": ("Risco geopolítico, Brasil", "% dos artigos", 1.0),
        }
        return self._months(dated_sheet(sheet_rows(content), wanted, "month"))


class EpuConnector(_World):
    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        return [self._task("mundial", "xlsx", self._url, "week")]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        """Colunas Year, Month e GEPU_current. A última linha é uma nota."""
        sheet = sheet_rows(content)
        names = [text_of(c).strip() for c in sheet[0]]
        if not {"Year", "Month", "GEPU_current"} <= set(names):
            raise ValueError("as colunas do índice de incerteza mudaram")
        year, month, value = (names.index(n) for n in ("Year", "Month", "GEPU_current"))
        values = {}
        for row in sheet[1:]:
            parts = [text_of(row[n]).strip() for n in (year, month)]
            number = number_of(row[value])
            if all(p.isdigit() for p in parts) and number is not None:
                values[f"{int(parts[0])}-{int(parts[1]):02d}-01"] = number
        name = "Incerteza da política econômica mundial"
        return self._months({"GEPU_current": (name, "índice", values)})


# ---------------------------------------------------------------------------- ONS


class OnsConnector:
    """Carga de energia por subsistema e dia. O GII soma os subsistemas e faz a média do mês."""

    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso
        self._start = source.inicio_carga.year

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        today = to_local(now).date()
        return [
            FetchTask(
                self.source_id,
                f"carga_{year}",
                "csv",
                self._url.replace("{AAAA}", str(year)),
                {},
                {},
                "week" if year == today.year else "month" if year == today.year - 1 else "once",
                may_be_missing=year == today.year,
            )
            for year in range(self._start, today.year + 1)
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        data = pd.read_csv(io.BytesIO(content), sep=";", encoding="utf-8-sig", dtype="str")
        data.columns = [c.strip().lower() for c in data.columns]
        day = next((c for c in data if c.startswith("din_")), None)
        value = next((c for c in data if c.startswith("val_carga")), None)
        if day is None or value is None:
            raise ValueError("as colunas do arquivo do ONS mudaram")
        load = pd.to_numeric(data[value].str.replace(",", ".", regex=False), errors="coerce")
        dates = pd.to_datetime(data[day].str[:10])
        total = load.groupby(dates).sum(min_count=1).dropna()
        count = load.groupby(dates).count()
        total = total[count == count.max()]  # dia sem um dos subsistemas não é comparável
        series_id = f"{self.source_id}:diaria"
        monthly_id = f"{self.source_id}:sin"
        rows = [(series_id, d, d, float(v)) for d, v in total.items()]
        month = total.groupby(total.index.to_period("M"))
        for period, values in month:
            if len(values) == period.days_in_month:  # só mês completo
                start, end = period.start_time, period.end_time.normalize()
                rows.append((monthly_id, start, end, float(values.mean())))
        described = [
            (series_id, "Consumo de energia do país, por dia", "MW médios", None, "diaria"),
            (monthly_id, "Consumo de energia do país, média do mês", "MW médios", None, "mensal"),
        ]
        return series_capture(series_id, described, rows)
