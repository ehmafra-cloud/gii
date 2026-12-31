"""O que se conhecia em cada data do passado. É a base do teste em tempo simulado (seção 5.1)."""

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.data.asof import asof_many, ids_like
from gii.features.derived import Evaluator
from gii.features.indicators import Panel
from gii.forecast.targets import by_month


def next_monday(day: pd.Timestamp) -> pd.Timestamp:
    """O Focus sai na segunda: a pesquisa vale a partir do primeiro dia da semana seguinte."""
    return day + pd.Timedelta(days=7 - day.day_of_week)


@dataclass(frozen=True)
class Monthly:
    """Série por mês, com a data em que cada valor passou a ser conhecido."""

    values: pd.Series
    known: pd.DatetimeIndex  # mesma ordem dos valores
    daily: pd.Series | None = None  # valor de cada dia, pela data em que ficou conhecido
    _seen: dict[pd.Timestamp, pd.Series] = field(default_factory=dict, compare=False, repr=False)

    def at(self, day: pd.Timestamp) -> pd.Series:
        """Valores conhecidos em `day`. Em série diária, o mês corrente traz o último dia."""
        if day not in self._seen:
            self._seen[day] = self._at(day)
        return self._seen[day]

    def _at(self, day: pd.Timestamp) -> pd.Series:
        if self.daily is None:
            return self.values[: int(self.known.searchsorted(day, side="right"))]
        month = day + pd.offsets.MonthEnd(0)
        place = int(self.daily.index.searchsorted(day, side="right")) - 1
        closed = self.values[: int(self.values.index.searchsorted(month, side="left"))]
        if place < 0:
            return closed.iloc[:0]
        if (day - self.daily.index[place]).days > 45:
            return closed[: int(self.known.searchsorted(day, side="right"))]
        now = pd.Series([self.daily.iloc[place]], index=pd.DatetimeIndex([month]))
        return pd.concat([closed, now])


@dataclass
class Surveys:
    """Focus: uma linha por data de pesquisa, uma coluna por alvo. Repete a última resposta."""

    known: pd.DatetimeIndex
    goals: list[str]
    table: np.ndarray

    def row(self, day: pd.Timestamp) -> dict[str, float]:
        place = int(self.known.searchsorted(day, side="right")) - 1
        if place < 0 or (day - self.known[place]).days > 60:
            return {}
        line = self.table[place]
        return {g: float(v) for g, v in zip(self.goals, line, strict=True) if np.isfinite(v)}


@dataclass
class History:
    panel: Panel
    evaluator: Evaluator
    anchor: int = 31  # dia do mês do pacote: as datas de teste caem sempre nele
    _monthly: dict[str, Monthly | None] = field(default_factory=dict)
    _surveys: dict[str, Surveys | None] = field(default_factory=dict)
    extra: dict[str, Monthly] = field(default_factory=dict)  # séries que não são do catálogo

    def monthly(self, name: str) -> Monthly | None:
        """Indicador por mês. Em série revisada, supõe o atraso normal de publicação."""
        if name in self.extra:
            return self.extra[name]
        if name not in self._monthly:
            item = self.panel.items.get(name)
            if item is None:
                self._monthly[name] = None
            else:
                values = by_month(item.values, item.spec.freq)
                lag = max(item.spec.atraso, 1)
                known = values.index + pd.Timedelta(days=lag)
                if item.spec.historico == "pesquisa":
                    known = pd.DatetimeIndex([next_monday(d) for d in values.index])
                daily = None
                if item.spec.freq in ("diaria", "semanal"):
                    if item.spec.historico == "pesquisa":
                        dates = pd.DatetimeIndex([next_monday(d) for d in item.values.index])
                    else:
                        dates = item.values.index + pd.Timedelta(days=lag)
                    daily = pd.Series(item.values.to_numpy("float64"), index=dates)
                self._monthly[name] = Monthly(values, known, daily)
        return self._monthly[name]

    def surveys(self, indicator: str, mark: str) -> Surveys | None:
        """mark: 'm' por mês, 'r' por reunião, '' por ano."""
        key = f"{indicator}:{mark}"
        if key not in self._surveys:
            self._surveys[key] = self._load(indicator, mark)
        return self._surveys[key]

    def _load(self, indicator: str, mark: str) -> Surveys | None:
        stem = f"bcb_focus:{indicator}:{f'{mark}:' if mark else ''}"
        ids = ids_like(self.evaluator.con, stem, ":mediana", self.evaluator.known_at)
        pattern = re.compile(re.escape(stem) + r"(\d{4}[^:]*):mediana")
        goals = {match[1]: name for name in ids if (match := pattern.fullmatch(name))}
        frames = asof_many(self.evaluator.con, list(goals.values()), self.evaluator.known_at)
        columns = {
            goal: pd.Series(f["value"].to_numpy(), index=pd.DatetimeIndex(f["valid_end"]))
            for goal, name in goals.items()
            if (f := frames.get(name)) is not None
        }
        if not columns:
            return None
        table = pd.DataFrame(columns).sort_index().ffill(limit=10)
        known = pd.DatetimeIndex([next_monday(d) for d in table.index])
        return Surveys(known, list(table.columns), table.to_numpy("float64"))
