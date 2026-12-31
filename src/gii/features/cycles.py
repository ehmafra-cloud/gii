"""Ajuste sazonal, ciclo e pontos de virada."""

import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.seasonal import STL

MIN_SEASONAL_YEARS = 4


def deseasonalize(series: pd.Series, period: int, log: bool) -> pd.Series:
    """STL robusto. Série curta, com buracos ou com valores negativos em log volta como veio."""
    values = series.astype("float64")
    if len(values) < MIN_SEASONAL_YEARS * period or values.isna().any():
        return series
    if log and (values <= 0).any():
        return series
    data = np.log(values) if log else values
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fitted = STL(data.to_numpy(), period=period, robust=True).fit()
    clean = data - fitted.seasonal
    return np.exp(clean) if log else clean


def hamilton_cycle(values: np.ndarray, horizon: int = 24, lags: int = 12) -> float:
    """Distância da tendência: resíduo de y(t) contra o que se sabia `horizon` períodos antes."""
    y = values[np.isfinite(values)]
    if len(y) < horizon + lags + 60:
        return float("nan")
    rows = len(y) - horizon - lags + 1
    x = np.column_stack(
        [np.ones(rows)] + [y[lags - 1 - i : lags - 1 - i + rows] for i in range(lags)]
    )
    target = y[horizon + lags - 1 :]
    beta, *_ = np.linalg.lstsq(x, target, rcond=None)
    return float(target[-1] - x[-1] @ beta)


def last_turn(
    series: pd.Series, window: int = 5, min_phase: int = 6
) -> tuple[str, pd.Timestamp] | None:
    """Último pico ou vale: maior ou menor valor numa janela, alternados e com fase mínima.

    Regra de Harding e Pagan. A virada só é reconhecida `window` períodos depois.
    """
    y = series.dropna()
    if len(y) < 4 * window:
        return None
    values = y.to_numpy()
    turns: list[tuple[int, str]] = []
    for t in range(window, len(values) - window):
        around = values[t - window : t + window + 1]
        kind = "pico" if values[t] == around.max() else "vale" if values[t] == around.min() else ""
        if not kind or around.max() == around.min():
            continue
        if turns and turns[-1][1] == kind:
            better = (
                values[t] > values[turns[-1][0]]
                if kind == "pico"
                else values[t] < values[turns[-1][0]]
            )
            if better:
                turns[-1] = (t, kind)
        elif not turns or t - turns[-1][0] >= min_phase:
            turns.append((t, kind))
    if not turns:
        return None
    place, kind = turns[-1]
    return kind, y.index[place]
