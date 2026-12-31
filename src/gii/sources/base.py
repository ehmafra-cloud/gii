"""Contrato dos conectores (seção 6.1)."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

import pandas as pd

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
    key_param: str = ""  # nome do parâmetro da chave, se a fonte não aceitar no cabeçalho
    must_contain: str = ""  # sem este texto, a resposta 200 é uma mensagem de erro


SERIES_COLUMNS = ["series_id", "name", "unit", "currency", "frequency"]
OBSERVATION_COLUMNS = ["series_id", "valid_start", "valid_end", "value", "published_at"]


@dataclass(frozen=True)
class ParsedCapture:
    """Resultado da leitura de uma captura. Valor ausente na fonte não gera linha."""

    scope: str  # início do código das séries que este recurso traz: 'bcb_sgs:433'
    covers: tuple[date, date] | None  # intervalo de datas que a captura cobre
    series: pd.DataFrame  # SERIES_COLUMNS
    observations: pd.DataFrame  # OBSERVATION_COLUMNS
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)  # tabelas próprias da fase 2


def only_tables(scope: str, **tables: pd.DataFrame) -> ParsedCapture:
    """Captura que não vira série: só preenche tabelas próprias."""
    return ParsedCapture(
        scope,
        None,
        pd.DataFrame(columns=SERIES_COLUMNS),
        pd.DataFrame(columns=OBSERVATION_COLUMNS),
        tables,
    )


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
