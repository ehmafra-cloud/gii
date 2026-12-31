"""Amplitude: quantos dos ativos acompanhados subiram na semana."""

from dataclasses import dataclass

import pandas as pd

WEEK = 5  # pregões


@dataclass(frozen=True)
class Breadth:
    rising: int
    total: int

    @property
    def share(self) -> float:
        return self.rising / self.total if self.total else 0.0


def weekly_breadth(prices: dict[str, pd.Series]) -> Breadth:
    """Só conta quem tem ao menos seis pregões e dado na última semana do conjunto."""
    known = {name: series for name, series in prices.items() if len(series) > WEEK}
    if not known:
        return Breadth(0, 0)
    latest = max(series.index[-1] for series in known.values())
    current = [s for s in known.values() if (latest - s.index[-1]).days <= 7]
    rising = sum(bool(series.iloc[-1] > series.iloc[-1 - WEEK]) for series in current)
    return Breadth(rising, len(current))
