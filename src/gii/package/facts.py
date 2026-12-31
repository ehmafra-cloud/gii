"""Cada número do pacote tem um código. Nada aparece numa tabela sem estar em `fatos.csv` (R15)."""

import math
import re
from dataclasses import dataclass, field

FACT_ID = re.compile(r"[a-z0-9_]+(?:\.[a-z0-9_]+)+")
COLUMNS = (
    "id",
    "valor",
    "unidade",
    "ref",
    "fonte",
    "metodo",
    "confiabilidade",
    "historico",
    "insumos",
)


@dataclass(frozen=True)
class Origin:
    """De onde veio uma linha: vale para todos os números dela."""

    ref: str = ""
    source: str = ""
    method: str = ""
    grade: str = ""
    history: str = ""
    inputs: str = ""


@dataclass(frozen=True)
class Fact:
    id: str
    value: float
    unit: str
    origin: Origin
    places: int  # casas mostradas na leitura


@dataclass
class Book:
    facts: dict[str, Fact] = field(default_factory=dict)

    def add(self, name: str, value: float, unit: str, origin: Origin, places: int) -> None:
        if not FACT_ID.fullmatch(name):
            raise ValueError(f"código de fato inválido: {name}")
        fact = Fact(name, float(value), unit, origin, places)
        old = self.facts.get(name)
        if old is not None and abs(old.value - fact.value) > 1e-9 * max(1.0, abs(old.value)):
            raise ValueError(f"o mesmo código com dois valores: {name}")
        if old is None:
            self.facts[name] = fact

    def rows(self) -> list[tuple]:
        """Precisão inteira, em ordem de código."""
        return [
            (
                f.id,
                repr(round(f.value, 10)),
                f.unit,
                f.origin.ref,
                f.origin.source,
                f.origin.method,
                f.origin.grade,
                f.origin.history,
                f.origin.inputs,
            )
            for f in sorted(self.facts.values(), key=lambda f: f.id)
        ]


def places_for(value: float) -> int:
    """Três ou quatro algarismos significativos."""
    size = abs(value)
    if size >= 1000:
        return 0
    if size >= 100:
        return 1
    if size >= 1 or size < 1e-9:
        return 2
    return min(2 + int(-math.floor(math.log10(size))), 6)


def number(value: float, places: int, signed: bool = False) -> str:
    """Ponto decimal, sem separador de milhar. Nunca '-0'."""
    text = f"{value:.{places}f}"
    if not text.strip("-0."):
        return text.removeprefix("-")
    return f"+{text}" if signed and value > 0 else text


@dataclass(frozen=True)
class Column:
    """name: título da tabela e fim do código do fato."""

    name: str
    unit: str = ""
    places: int | None = None  # None: pelo tamanho do número
    signed: bool = False


@dataclass
class Table:
    """Tabela em Markdown. A primeira coluna é o código da linha; texto não vira fato."""

    book: Book
    columns: list[Column]
    first: str = "id"
    lines: list[str] = field(default_factory=list)

    def header(self) -> str:
        names = [self.first, *(c.name for c in self.columns)]
        return "|" + "|".join(names) + "|\n|" + "-|" * len(names)

    def row(self, name: str, cells: dict, origin: Origin, unit: str = "") -> str:
        """Linha pronta, com os números já registrados. Vazio = não existe."""
        texts = [name]
        for column in self.columns:
            value = cells.get(column.name)
            if value is None or (isinstance(value, float) and not math.isfinite(value)):
                texts.append("")
            elif isinstance(value, str):
                texts.append(clean_cell(value))
            else:
                places = places_for(value) if column.places is None else column.places
                self.book.add(f"{name}.{column.name}", value, column.unit or unit, origin, places)
                texts.append(number(float(value), places, column.signed))
        return "|" + "|".join(texts) + "|"

    def add(self, name: str, cells: dict, origin: Origin, unit: str = "") -> None:
        self.lines.append(self.row(name, cells, origin, unit))

    def text(self) -> str:
        return "\n".join([self.header(), *self.lines])


def clean_cell(text: str) -> str:
    return " ".join(str(text).replace("|", "/").split())
