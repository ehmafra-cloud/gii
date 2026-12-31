"""Chance de um evento: frequência histórica (régua) e, quando houver, a parcela das trajetórias."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gii.core.config import Event
from gii.forecast.history import History, Monthly
from gii.forecast.targets import goal_date, happened, label, measured

MIN_CASES = 36
SAHM_HISTORY = 14


@dataclass(frozen=True)
class EventChance:
    event: Event
    goal: pd.Timestamp
    start: float
    base: float  # frequência histórica
    cases: int
    model: float | None = None
    used: float = 0.0
    method: str = "frequência histórica"

    @property
    def date(self) -> str:
        return label(self.goal)


def base_rate(event: Event, series: pd.Series, quarterly: bool) -> tuple[float, int] | None:
    """Em quantas das janelas passadas do mesmo tamanho o evento aconteceu. Regra de Laplace."""
    values = series.to_numpy("float64")
    size = max(event.meses // 3, 1) if quarterly else event.meses
    first = SAHM_HISTORY if event.regra == "sahm" else 1
    hits = []
    for start in range(first - 1, len(values) - size):
        path = values[start + 1 : start + 1 + size]
        if event.regra == "sahm":
            path = values[start + 1 - SAHM_HISTORY : start + 1 + size]
        hits.append(bool(happened(event, path, values[start])))
    if len(hits) < MIN_CASES:
        return None
    # As janelas se sobrepõem: o número de casos independentes é bem menor.
    independent = max(len(hits) / size, 1)
    rate = (np.mean(hits) * independent + 0.5) / (independent + 1)
    return float(rate), len(hits)


def event_chances(history: History, events: list[Event], today: pd.Timestamp) -> list[EventChance]:
    found = []
    for event in events:
        data = history.monthly(event.indicador)
        if data is None:
            continue
        item = history.panel.items.get(event.indicador)
        frequency = item.spec.freq if item else "diaria"
        chance = _one(event, data, today, frequency)
        if chance:
            found.append(chance)
    return found


def _one(event: Event, data: Monthly, today: pd.Timestamp, frequency: str) -> EventChance | None:
    known = measured(data.at(today), event.medida)
    if known.empty:
        return None
    rate = base_rate(event, known, frequency == "trimestral")
    if rate is None:
        return None
    goal = goal_date(event, frequency, today, event.meses)
    return EventChance(event, goal, float(known.iloc[-1]), *rate, used=rate[0])
