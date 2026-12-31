"""Tudo o que um pacote sabe: os dados conhecidos numa data e os resultados de cada cálculo."""

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import Config, EnvSettings
from gii.features.indicators import Panel
from gii.package.facts import Book


@dataclass(frozen=True)
class Gap:
    """Falta declarada. `what`: o que não existe. `why`: por quê."""

    block: str
    what: str
    why: str


@dataclass(frozen=True)
class Previous:
    """O último pacote publicado, só para dizer o que mudou."""

    name: str
    known_at: datetime
    facts: dict[str, float]
    refs: dict[str, str]  # indicador -> período do último dado


@dataclass(frozen=True)
class Section:
    """Trecho pronto de um arquivo do pacote. Os números já estão registrados no livro."""

    doc: str
    order: int  # menor vem antes. Se não couber, sai primeiro o de maior ordem
    title: str
    body: str
    essential: bool = False


@dataclass
class Study:
    root: Path
    config: Config
    env: EnvSettings
    known_at: datetime
    panel: Panel
    previous: Previous | None = None
    results: dict[str, Any] = field(default_factory=dict)
    gaps: list[Gap] = field(default_factory=list)
    book: Book = field(default_factory=Book)
    sections: list[Section] = field(default_factory=list)
    data: dict[str, pd.DataFrame] = field(default_factory=dict)  # arquivos de dados/

    @property
    def today(self) -> date:
        return to_local(self.known_at).date()

    @property
    def stamp(self) -> pd.Timestamp:
        return pd.Timestamp(self.today)

    @property
    def name(self) -> str:
        return f"GII_{to_local(self.known_at):%Y%m%d_%H%M}"

    def gap(self, block: str, what: str, why: str) -> None:
        entry = Gap(block, what, why)
        if entry not in self.gaps:
            self.gaps.append(entry)

    def section(self, doc: str, order: int, title: str, body: str, essential: bool = False) -> None:
        if body.strip():
            self.sections.append(Section(doc, order, title, body.strip(), essential))

    def value(self, name: str) -> float | None:
        """Último valor de um indicador, ou None."""
        item = self.panel.items.get(name)
        return None if item is None else item.last

    def get(self, name: str, default: Any = None) -> Any:
        return self.results.get(name, default)
