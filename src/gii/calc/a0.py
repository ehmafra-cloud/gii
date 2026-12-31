"""Experimento A0: momentum com risco gerenciado. Código de referência da seção 11.2."""

import pandas as pd


def _month_starts(index: pd.DatetimeIndex) -> pd.Series:
    month = pd.Series(index.to_period("M"), index=index)
    return month.ne(month.shift())


def managed_weights(wml: pd.Series, target_vol: float, window: int, cap: float) -> pd.Series:
    """Peso do mês, definido no 1º pregão só com retornos até o pregão ANTERIOR."""
    vol = wml.pow(2).rolling(window).mean().pow(0.5) * 252**0.5
    weight = (target_vol / vol).clip(upper=cap).shift(1)
    return weight.where(_month_starts(wml.index)).ffill()


def net_returns(
    wml: pd.Series,
    weight: pd.Series,
    side_cost: float,
    turnover: float,
    borrow_year: float,
    stress: float = 1.0,
) -> pd.Series:
    """Retorno diário líquido da carteira. stress=2 dobra todos os custos."""
    w = weight.fillna(0.0)
    resize = 2 * w.diff().abs().fillna(w)  # mudança de tamanho, duas pontas
    renewal = (4 * turnover * w).where(_month_starts(w.index), 0.0)  # vende e compra em cada ponta
    cost = side_cost * (resize + renewal) + borrow_year / 252 * w
    return (w * wml - stress * cost)[weight.notna()]


def recent_volatility(wml: pd.Series, window: int) -> float | None:
    """Volatilidade anual dos últimos `window` pregões, pela mesma conta dos pesos."""
    if len(wml) < window:
        return None
    return float((wml.tail(window) ** 2).mean() ** 0.5 * 252**0.5)
