"""Contrato dos conectores (seção 6.1)."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

from gii.core.errors import GiiError


@dataclass(frozen=True)
class FetchTask:
    source_id: str
    resource: str  # nome fixo do que se baixa (5.2)
    ext: str  # "json", "csv" ou "zip"
    url: str  # sem chave: ela vai no cabeçalho sempre que a fonte aceitar
    params: dict[str, str]
    headers: dict[str, str] = field(repr=False)
    every: str  # "once", "day", "week" ou "month"
    may_be_missing: bool = False  # 404 vira not_published, não falha


@dataclass(frozen=True)
class ParsedCapture:
    """Resultado da leitura de uma captura. As tabelas são preenchidas a partir da E3."""

    covers: tuple[date, date] | None = None
    series: list[dict] = field(default_factory=list)
    observations: list[dict] = field(default_factory=list)
    prices: list[dict] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)


class Connector(Protocol):
    source_id: str
    parser_version: int  # 0 enquanto a fonte só captura

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]: ...
    def parse(self, meta: dict, content: bytes) -> ParsedCapture: ...


class CaptureOnly:
    """Base das fontes que ainda só capturam."""

    parser_version = 0

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        raise GiiError(f"a leitura de {meta['source_id']} ainda não foi criada")
