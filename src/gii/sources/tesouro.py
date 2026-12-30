"""Tesouro Direto: um só arquivo com o histórico completo de preços e taxas. Só captura."""

from datetime import datetime

from gii.core.config import ActiveSource
from gii.sources.base import CaptureOnly, FetchTask


class TesouroConnector(CaptureOnly):
    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [FetchTask(self.source_id, "precos_e_taxas", "csv", self._url, {}, {}, "day")]
