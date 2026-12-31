"""CVM: informe diário e cadastro, com leitura. DFP, ITR e CDA, se você ligar: só captura."""

import io
import re
import zipfile
from datetime import datetime

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import CaptureOnly, FetchTask, ParsedCapture, only_tables


def months_back(now: datetime, count: int) -> list[str]:
    """Meses AAAAMM, do atual (em São Paulo) para trás."""
    today = to_local(now).date()
    current = today.year * 12 + today.month - 1
    return [f"{n // 12}{n % 12 + 1:02d}" for n in range(current, current - count, -1)]


# Nome no GII: nomes que a CVM já usou, do mais novo ao mais antigo.
DAILY = {
    "cnpj": ("CNPJ_FUNDO_CLASSE", "CNPJ_FUNDO"),
    "ref_date": ("DT_COMPTC",),
    "quota": ("VL_QUOTA",),
    "net_worth": ("VL_PATRIM_LIQ",),
    "inflow": ("CAPTC_DIA",),
    "outflow": ("RESG_DIA",),
    "holders": ("NR_COTST",),
}
OLD_REGISTRY = {
    "cnpj": ("CNPJ_FUNDO",),
    "name": ("DENOM_SOCIAL",),
    "status": ("SIT",),
    "fund_class": ("CLASSE",),
    "is_fund_of_funds": ("FUNDO_COTAS",),
}
NEW_REGISTRY = {
    "cnpj": ("CNPJ_CLASSE",),
    "name": ("DENOMINACAO_SOCIAL",),
    "status": ("SITUACAO",),
    "fund_class": ("CLASSIFICACAO",),
    "is_fund_of_funds": ("CLASSE_COTAS",),
}


def _read_csv(content: bytes) -> pd.DataFrame:
    data = pd.read_csv(
        io.BytesIO(content), sep=";", dtype="str", encoding="cp1252", quoting=3, na_values=[""]
    )
    data.columns = [str(name).strip().strip('"').upper() for name in data.columns]
    return data


def _members(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {
            name.rpartition("/")[2].lower(): archive.read(name)
            for name in archive.namelist()
            if name.lower().endswith(".csv")
        }


def _pick(data: pd.DataFrame, names: dict[str, tuple[str, ...]]) -> pd.DataFrame:
    chosen = {}
    for field, options in names.items():
        column = next((name for name in options if name in data), None)
        if column is None:
            raise ValueError(f"falta a coluna {options[0]} no arquivo da CVM")
        chosen[field] = data[column]
    return pd.DataFrame(chosen)


def _cnpj(texts: pd.Series) -> pd.Series:
    """Só os 14 algarismos: os dois arquivos escrevem o CNPJ de formas diferentes."""
    return texts.str.replace(r"\D", "", regex=True).str.zfill(14)


def fund_class(texts: pd.Series) -> pd.Series:
    """'Fundo de Ações' e 'Ações' são a mesma classe."""
    return texts.str.strip().str.replace(r"^Fundo (?:de )?", "", regex=True)


class _CvmConnector(CaptureOnly):
    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._address = source.acesso

    def _zip(self, resource: str, every: str, may_be_missing: bool, **parts: str) -> FetchTask:
        url = self._address
        for name, value in parts.items():
            url = url.replace("{" + name + "}", value)
        return FetchTask(self.source_id, resource, "zip", url, {}, {}, every, may_be_missing)


class DailyReportConnector(_CvmConnector):
    """Mês atual e anterior toda semana; os dez meses antes desses, todo mês."""

    parser_version = 1

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            self._zip(f"inf_diario_{month}", "week" if n < 2 else "month", n < 2, AAAAMM=month)
            for n, month in enumerate(months_back(now, 12))
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        files = [_read_csv(raw) for raw in _members(content).values()]
        if not files:
            raise ValueError("o arquivo da CVM veio sem CSV")
        parts = []
        for data in files:
            part = _pick(data, DAILY)
            part["subclass"] = data["ID_SUBCLASSE"].fillna("") if "ID_SUBCLASSE" in data else ""
            parts.append(part)
        rows = pd.concat(parts, ignore_index=True).dropna(subset=["cnpj", "ref_date"])
        rows["cnpj"] = _cnpj(rows["cnpj"])
        rows["ref_date"] = pd.to_datetime(rows["ref_date"], format="%Y-%m-%d")
        for name in ("quota", "net_worth", "inflow", "outflow", "holders"):
            rows[name] = pd.to_numeric(rows[name], errors="raise")
        return only_tables(self.source_id, fund_daily=rows)


class RegistryConnector(_CvmConnector):
    """Dois arquivos: fundos adaptados e não adaptados à Resolução CVM 175."""

    parser_version = 1

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        tasks = []
        for url in re.findall(r"https?://\S+", self._address):
            name, _, ext = url.rpartition("/")[2].partition(".")
            tasks.append(FetchTask(self.source_id, name, ext, url, {}, {}, "month"))
        return tasks

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        if meta["resource"] == "cad_fi":
            rows = _pick(_read_csv(content), OLD_REGISTRY)
        else:
            files = _members(content)
            if "registro_classe.csv" not in files:
                raise ValueError("falta registro_classe.csv no cadastro da CVM")
            rows = _pick(_read_csv(files["registro_classe.csv"]), NEW_REGISTRY)
        # Registro cancelado de um fundo que continua no outro arquivo não pode valer sobre ele.
        rows = rows[~rows["status"].fillna("").str.upper().str.startswith("CANCELAD")]
        rows = rows.dropna(subset=["cnpj", "fund_class"]).drop(columns="status")
        rows["cnpj"] = _cnpj(rows["cnpj"])
        rows["fund_class"] = fund_class(rows["fund_class"])
        marks = rows["is_fund_of_funds"].str.strip().str.upper()
        rows["is_fund_of_funds"] = marks.map({"S": True, "N": False}).astype("boolean")
        return only_tables(self.source_id, fund_registry=rows)


class YearlyConnector(_CvmConnector):
    """DFP e ITR: ano atual e anterior."""

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        year = to_local(now).year
        prefix = self.source_id.removeprefix("cvm_")
        return [self._zip(f"{prefix}_{y}", "month", True, AAAA=str(y)) for y in (year, year - 1)]


class PortfolioConnector(_CvmConnector):
    """CDA: os três últimos meses encerrados. O mês em curso ainda não existe na fonte."""

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            self._zip(f"cda_{month}", "month", True, AAAAMM=month)
            for month in months_back(now, 4)[1:]
        ]
