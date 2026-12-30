"""Medidas de risco a partir de fechamentos. Descrevem o passado: não são previsão."""

from dataclasses import dataclass
from datetime import date
from itertools import combinations

import numpy as np
import pandas as pd

YEAR = 252  # pregões
MIN_SESSIONS = 60
JUMP_DOWN, JUMP_UP = 0.6, 1.6  # preço do dia dividido pelo anterior
MAX_GAP_DAYS = 30


@dataclass(frozen=True)
class Risk:
    first_day: date
    last_day: date
    sessions: int
    change_month: float | None
    change_year: float | None
    volatility: float | None  # anual, sobre o último ano
    drawdown: float  # maior queda desde um pico, no período
    drawdown_day: date
    break_day: date | None  # possível desdobramento ou falta de dados: a conta começa nele


def after_last_break(prices: pd.Series) -> tuple[pd.Series, date | None]:
    """A conta recomeça depois de um salto ou de um intervalo sem dados.

    Preço sem ajuste cai pela metade num desdobramento, e isso não é prejuízo.
    """
    ratio = prices / prices.shift()
    gap = prices.index.to_series().diff() > pd.Timedelta(days=MAX_GAP_DAYS)
    breaks = prices.index[(ratio <= JUMP_DOWN) | (ratio >= JUMP_UP) | gap]
    if breaks.empty:
        return prices, None
    return prices[prices.index >= breaks[-1]], breaks[-1].date()


def _change(prices: pd.Series, months: int) -> float | None:
    start = prices.index[-1] - pd.DateOffset(months=months)
    earlier = prices[prices.index <= start]
    return None if earlier.empty else float(prices.iloc[-1] / earlier.iloc[-1] - 1)


def measure(prices: pd.Series) -> Risk:
    clean, start = after_last_break(prices)
    returns = np.log(clean / clean.shift()).dropna().tail(YEAR)
    falls = clean / clean.cummax() - 1
    enough = len(returns) >= MIN_SESSIONS
    return Risk(
        first_day=clean.index[0].date(),
        last_day=clean.index[-1].date(),
        sessions=len(clean),
        change_month=_change(clean, 1),
        change_year=_change(clean, 12),
        volatility=float(returns.std(ddof=1) * np.sqrt(YEAR)) if enough else None,
        drawdown=float(falls.min()),
        drawdown_day=falls.idxmin().date(),
        break_day=start,
    )


def correlations(
    histories: dict[str, pd.Series], minimum: int
) -> dict[tuple[str, str], float | None]:
    """Correlação dos retornos diários no último ano em comum. None: histórico insuficiente."""
    found = {}
    for left, right in combinations(sorted(histories), 2):
        pair = pd.concat(
            [after_last_break(histories[left])[0], after_last_break(histories[right])[0]],
            axis=1,
            join="inner",
        ).sort_index()
        returns = np.log(pair / pair.shift()).dropna().tail(YEAR)
        value = None
        if len(returns) >= minimum and (returns.std() > 0).all():
            value = float(returns.iloc[:, 0].corr(returns.iloc[:, 1]))
        found[left, right] = value
    return found
