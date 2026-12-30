"""Banco Central: séries temporais (SGS) e expectativas de mercado (Focus). Só captura."""

import re
import unicodedata
from datetime import date, datetime, timedelta

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import CaptureOnly, FetchTask

WINDOW_YEARS = 10  # limite do Banco Central por consulta
SGS_RECENT_DAYS = 120
FOCUS_RECENT_DAYS = 60


def slug(text: str) -> str:
    """'PIB Total' vira 'pib-total'."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def sgs_windows(start: date, today: date) -> list[tuple[int, int, date, date]]:
    """Janelas de até 10 anos: (ano inicial, ano final, de, até), sem buraco nem sobreposição."""
    windows = []
    for first in range(start.year, today.year + 1, WINDOW_YEARS):
        last = first + WINDOW_YEARS - 1
        windows.append((first, last, max(start, date(first, 1, 1)), min(today, date(last, 12, 31))))
    return windows


class SgsConnector(CaptureOnly):
    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._source = source

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        today = to_local(now).date()
        tasks = []
        for series in self._source.series:
            name = f"sgs_{series.codigo}"
            recent = today - timedelta(days=SGS_RECENT_DAYS)
            tasks.append(self._task(series.codigo, f"{name}_recente", recent, today, "day"))
            for first, last, begin, end in sgs_windows(self._source.inicio_carga, today):
                tasks.append(
                    self._task(series.codigo, f"{name}_{first}_{last}", begin, end, "month")
                )
        return tasks

    def _task(self, code: int, resource: str, begin: date, end: date, every: str) -> FetchTask:
        return FetchTask(
            source_id=self.source_id,
            resource=resource,
            ext="json",
            url=self._source.acesso.partition("?")[0].replace("{codigo}", str(code)),
            params={
                "formato": "json",
                "dataInicial": f"{begin:%d/%m/%Y}",
                "dataFinal": f"{end:%d/%m/%Y}",
            },
            headers={},
            every=every,
        )


class FocusConnector(CaptureOnly):
    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._source = source

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        today = to_local(now).date()
        tasks = []
        for indicator in self._source.indicadores:
            name = f"anuais_{slug(indicator)}"
            recent = today - timedelta(days=FOCUS_RECENT_DAYS)
            tasks.append(self._task(indicator, f"{name}_recente", recent, today, "day"))
            for year in range(self._source.inicio_carga.year, today.year + 1):
                every = "month" if year >= today.year - 1 else "once"
                begin, end = date(year, 1, 1), date(year, 12, 31)
                tasks.append(self._task(indicator, f"{name}_{year}", begin, end, every))
        return tasks

    def _task(self, indicator: str, resource: str, begin: date, end: date, every: str) -> FetchTask:
        return FetchTask(
            source_id=self.source_id,
            resource=resource,
            ext="json",
            url=self._source.acesso,
            params={
                "$format": "json",
                "$filter": f"Indicador eq '{indicator}' and Data ge '{begin}' and Data le '{end}'",
                # Ordem fixa: sem ela, a mesma resposta em outra ordem pareceria novidade.
                "$orderby": "Data asc,DataReferencia asc,baseCalculo asc",
            },
            headers={},
            every=every,
        )
