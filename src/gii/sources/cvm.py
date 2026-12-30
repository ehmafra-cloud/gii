"""CVM: informe diário, cadastro e, se você ligar, DFP, ITR e CDA. Só captura."""

import re
from datetime import datetime

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import CaptureOnly, FetchTask


def months_back(now: datetime, count: int) -> list[str]:
    """Meses AAAAMM, do atual (em São Paulo) para trás."""
    today = to_local(now).date()
    current = today.year * 12 + today.month - 1
    return [f"{n // 12}{n % 12 + 1:02d}" for n in range(current, current - count, -1)]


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

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [
            self._zip(f"inf_diario_{month}", "week" if n < 2 else "month", n < 2, AAAAMM=month)
            for n, month in enumerate(months_back(now, 12))
        ]


class RegistryConnector(_CvmConnector):
    """Dois arquivos: fundos adaptados e não adaptados à Resolução CVM 175."""

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        tasks = []
        for url in re.findall(r"https?://\S+", self._address):
            name, _, ext = url.rpartition("/")[2].partition(".")
            tasks.append(FetchTask(self.source_id, name, ext, url, {}, {}, "month"))
        return tasks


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
