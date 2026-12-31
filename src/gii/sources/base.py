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
    ext: str  # um dos tipos de http.check_content
    url: str  # sem chave: ela vai no cabeçalho sempre que a fonte aceitar
    params: dict[str, str]
    headers: dict[str, str] = field(repr=False)
    every: str  # "once", "day", "week", "month" ou "quarter"
    may_be_missing: bool = False  # 404 vira not_published, não falha
    key_param: str = ""  # nome do parâmetro da chave, se a fonte não aceitar no cabeçalho
    must_contain: str = ""  # sem este texto, a resposta 200 é uma mensagem de erro
    link: str = ""  # o endereço muda: expressão que acha o arquivo na página `url`
    contact: bool = False  # manda o e-mail de contato no cabeçalho
    link_from_last: int = 0  # 0 é o último link em ordem alfabética, 1 é o penúltimo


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


def series_capture(
    scope: str, described: list[tuple], rows: pd.DataFrame | list[tuple], tables: dict | None = None
) -> ParsedCapture:
    """described: linhas de SERIES_COLUMNS. rows: (série, início, fim, valor)."""
    observations = pd.DataFrame(rows, columns=OBSERVATION_COLUMNS[:-1])
    if observations.empty:
        raise ValueError("a resposta não trouxe nenhum valor")
    observations["published_at"] = pd.NaT
    for name in ("valid_start", "valid_end"):
        observations[name] = pd.to_datetime(observations[name])
    covers = (observations["valid_start"].min().date(), observations["valid_end"].max().date())
    series = pd.DataFrame(described, columns=SERIES_COLUMNS)
    return ParsedCapture(scope, covers, series, observations, tables or {})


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

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        """`since`: primeiro ano que interessa, para as fontes com um arquivo por ano."""
        ...

    def parse(self, meta: dict, content: bytes) -> ParsedCapture: ...


class CaptureOnly:
    """Base das fontes que ainda só capturam."""

    parser_version = 0

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        raise GiiError(f"a leitura de {meta['source_id']} ainda não foi criada")
