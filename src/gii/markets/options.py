"""Volatilidade embutida nas opções da B3 (K05): preço médio do dia, invertido por Black e Scholes."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm

MIN_TRADES = 20
TARGET_DAYS = 30


@dataclass(frozen=True)
class OptionView:
    underlying: str
    day: pd.Timestamp
    middle: float  # volatilidade no dinheiro, 30 dias, % ao ano
    fear: float | None  # volatilidade a 10% de queda menos a do dinheiro, em pontos
    trades: int


def black_scholes(spot, strike, years, rate, vol, call: bool) -> float:
    d1 = (np.log(spot / strike) + (rate + vol**2 / 2) * years) / (vol * np.sqrt(years))
    d2, sign = d1 - vol * np.sqrt(years), 1 if call else -1
    value = spot * norm.cdf(sign * d1) - strike * np.exp(-rate * years) * norm.cdf(sign * d2)
    return float(sign * value)


def implied_vol(price, spot, strike, years, rate, call: bool) -> float | None:
    """None quando o preço não respeita os limites sem arbitragem."""

    def gap(vol):
        return black_scholes(spot, strike, years, rate, vol, call) - price

    if gap(0.02) >= 0 or gap(4.0) <= 0:
        return None
    return float(brentq(gap, 0.02, 4.0, xtol=1e-6))


def option_view(
    options: pd.DataFrame, ticker: str, spot: pd.Series, rate: float
) -> OptionView | None:
    """Usa os 5 últimos pregões do papel. A raiz do código (4 letras) liga a opção à ação."""
    root = ticker[:4]
    mine = options[options["ticker"].str.startswith(root) & (options["trades"] >= MIN_TRADES)]
    days = sorted(mine["date"].unique())[-5:]
    mine = mine[mine["date"].isin(days)]
    rows = []
    for o in mine.itertuples():
        if o.date not in spot.index or pd.isna(o.expiry):
            continue
        years = (o.expiry - o.date).days / 365.25
        now = float(spot[o.date])
        moneyness = np.log(o.strike / now)
        out = o.strike >= now if o.call else o.strike <= now  # só fora do dinheiro
        if not (10 <= years * 365.25 <= 75 and out and abs(moneyness) < 0.25 and o.avg > 0):
            continue
        vol = implied_vol(o.avg, now, o.strike, years, rate, o.call)
        if vol is not None:
            rows.append((moneyness, years * 365.25, vol, o.trades))
    if len(rows) < 5:
        return None
    money, days_left, vols, trades = (np.array(c, float) for c in zip(*rows, strict=True))
    # Superfície simples: nível, inclinação e curvatura no preço, e o prazo. Peso pelos negócios.
    x = np.column_stack([np.ones(len(money)), money, money**2, (days_left - TARGET_DAYS) / 30])
    weight = np.sqrt(trades)
    beta = np.linalg.lstsq(x * weight[:, None], vols * weight, rcond=None)[0]
    middle = float(beta[0])
    lower = float(beta @ [1.0, np.log(0.9), np.log(0.9) ** 2, 0.0])
    if not 0.03 < middle < 3:
        return None
    reach = money.min() < np.log(0.93)  # sem opção de queda negociada, não há o que medir
    return OptionView(
        ticker, pd.Timestamp(days[-1]), 100 * middle, 100 * (lower - middle) if reach else None,
        int(trades.sum()),
    )  # fmt: skip
