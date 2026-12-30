"""NEFIN: fatores de risco do Brasil, versão ponderada por valor. Só captura até a E8."""

from datetime import datetime

from gii.core.config import ActiveSource
from gii.sources.base import CaptureOnly, FetchTask


class NefinConnector(CaptureOnly):
    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [FetchTask(self.source_id, "fatores_diarios", "csv", self._url, {}, {}, "week")]
