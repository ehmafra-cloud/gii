"""Volatilidade, perda possível e quedas grandes (seção 10.3). Séries diárias, retorno em log."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

YEAR = 252
MIN_DAYS = 260


def yang_zhang(open_, high, low, close, window: int = 21) -> pd.Series:
    """Volatilidade anual que usa o dia inteiro: abertura, máxima, mínima e fechamento."""
    o, h, l, c = (np.log(pd.Series(x, dtype="float64")) for x in (open_, high, low, close))  # noqa: E741
    night, day = o - c.shift(1), c - o
    inside = (h - c) * (h - o) + (l - c) * (l - o)
    k = 0.34 / (1.34 + (window + 1) / (window - 1))
    variance = (
        night.rolling(window).var() + k * day.rolling(window).var()
        + (1 - k) * inside.rolling(window).mean()
    )  # fmt: skip
    return 100 * np.sqrt(variance.clip(lower=0) * YEAR)


@dataclass(frozen=True)
class VolForecast:
    days: int
    now: float  # % ao ano, últimos 21 dias
    ahead: float  # previsão, % ao ano
    gain: float  # 1 - erro / erro da régua (repetir os últimos 21 dias)


def har(returns: pd.Series, days: int) -> VolForecast | None:
    """HAR em logaritmo: a volatilidade futura contra a do dia, da semana, do mês e do trimestre."""
    squared = returns**2
    floor = squared.rolling(250, min_periods=60).median().clip(lower=1e-8)
    spans = (1, 5, 21, 63)
    least = (0.05 * floor).fillna(1e-10)
    x = pd.DataFrame({s: np.log(squared.rolling(s).mean().clip(lower=least)) for s in spans})
    y = np.log(squared.rolling(days).mean().shift(-days).clip(lower=1e-10))
    both = x.join(y.rename("y")).dropna()
    if len(both) < 750:
        return None
    # Teste só com o passado: a cada ano, coeficientes estimados até um prazo antes.
    errors, base = [], []
    values, target = np.column_stack([np.ones(len(both)), both[list(spans)]]), both["y"].to_numpy()
    for start in range(500, len(both) - 1, YEAR):
        past = slice(0, max(start - days, 1))
        beta = np.linalg.lstsq(values[past], target[past], rcond=None)[0]
        stop = min(start + YEAR, len(both))
        errors.append(target[start:stop] - values[start:stop] @ beta)
        base.append(target[start:stop] - values[start:stop, 3])
    e, b = np.concatenate(errors), np.concatenate(base)
    gain = 1 - float(np.sqrt(np.mean(e**2)) / np.sqrt(np.mean(b**2)))
    beta = np.linalg.lstsq(values, target, rcond=None)[0]
    last = x.iloc[-1].to_numpy()
    spread = float(np.var(target - values @ beta))
    ahead = float(np.exp((np.r_[1.0, last] @ beta) / 2 + spread / 8))
    now = float(np.sqrt(squared.tail(21).mean()))
    scale = 100 * np.sqrt(YEAR)
    return VolForecast(days, now * scale, (ahead if gain > 0 else now) * scale, gain)


def filtered_loss(returns: pd.Series, level: float, days: int, seed: int = 0, draws: int = 4000):
    """Perda possível em % (VaR e média além dele): sorteia dias do passado na escala de hoje."""
    vol = np.sqrt((returns**2).ewm(halflife=25).mean())
    z = (returns / vol.shift(1)).iloc[60:].dropna().to_numpy()
    if len(z) < MIN_DAYS:
        return None
    rng = np.random.default_rng(seed)
    variance = np.full(draws, float(vol.iloc[-1]) ** 2)
    keep, total = 0.5 ** (1 / 25), np.zeros(draws)
    for _ in range(days):
        move = rng.choice(z, draws) * np.sqrt(variance)
        total += move
        variance = keep * variance + (1 - keep) * move**2
    loss = -100 * np.expm1(total)
    edge = float(np.quantile(loss, level))
    return max(edge, 0.0), max(float(loss[loss >= edge].mean()), 0.0)


@dataclass(frozen=True)
class Falls:
    now: float  # % abaixo do pico de hoje
    worst: float
    count: dict[int, int]  # tamanho da queda: quantas vezes desde o começo
    chance: dict[int, float]  # chance de cair isso em algum momento de 12 meses, em %
    under: int  # dias abaixo do pico


def falls(level: pd.Series, sizes: tuple[int, ...] = (10, 20, 30)) -> Falls:
    values = level.to_numpy("float64")
    top = np.maximum.accumulate(values)
    drop = 100 * (values / top - 1)
    count = {}
    for size in sizes:
        inside, found = False, 0
        for d in drop:
            if not inside and d <= -size:
                inside, found = True, found + 1
            elif inside and d > -0.5:
                inside = False  # voltou ao pico: a próxima conta de novo
        count[size] = found
    chance = {}
    window = pd.Series(values)[::-1].rolling(YEAR).min()[::-1].shift(-1).to_numpy()
    usable = np.isfinite(window)
    for size in sizes:
        hits = window[usable] <= values[usable] * (1 - size / 100)
        independent = max(usable.sum() / YEAR, 1)
        rate = (hits.mean() * independent + 0.5) / (independent + 1) if usable.any() else np.nan
        chance[size] = 100 * float(rate)
    under = int(len(values) - 1 - np.flatnonzero(values >= top)[-1])
    return Falls(float(drop[-1]), float(drop.min()), count, chance, under)


def trend_signal(level: pd.Series) -> float | None:
    """Média do sinal de 1, 3 e 12 meses, cada um dividido pela volatilidade. Limitado a ±2."""
    returns = np.log(level).diff().dropna()
    if len(returns) < YEAR:
        return None
    vol = float(returns.tail(63).std())
    if not vol > 0:
        return None
    parts = [float(returns.tail(d).sum()) / (vol * np.sqrt(d)) for d in (21, 63, 252)]
    return float(np.clip(np.mean(parts), -2, 2))
