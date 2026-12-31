"""Estatísticas de uma série mensal de retornos."""

import math

import numpy as np
from scipy.stats import norm

EULER = 0.5772156649
FORMS = 6  # o número com que a tabela de notas foi calibrada. Menos formas: fica mais exigente


def newey_west_t(x: np.ndarray) -> float:
    """Estatística t da média, com erros que podem depender dos meses vizinhos."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 12:
        return 0.0
    lags = int(4 * (n / 100) ** (2 / 9))
    e = x - x.mean()
    variance = e @ e / n
    for k in range(1, lags + 1):
        variance += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(variance / n)) if variance > 1e-18 else 0.0


def sharpe(x: np.ndarray) -> float:
    size = float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    return float(np.mean(x) / size * math.sqrt(12)) if size > 1e-12 else 0.0


def deflated_sharpe(x: np.ndarray, forms: int = FORMS) -> float:
    """Chance de o Sharpe ser maior que o melhor que a sorte daria entre `forms` tentativas."""
    x = np.asarray(x, float)
    n, size = len(x), x.std()
    if n < 24 or size < 1e-12:
        return 0.0
    luck = 0.0
    if forms > 1:
        luck = math.sqrt(1 / (n - 1)) * (
            (1 - EULER) * norm.ppf(1 - 1 / forms) + EULER * norm.ppf(1 - 1 / (forms * math.e))
        )
    own = float(x.mean() / size)
    z = (x - x.mean()) / size
    skew, tails = float(np.mean(z**3)), float(np.mean(z**4))
    error = math.sqrt(max(1 - skew * own + (tails - 1) / 4 * own**2, 1e-9))
    return float(norm.cdf((own - luck) * math.sqrt(n - 1) / error))


def worst_fall(x: np.ndarray) -> tuple[float, int]:
    """Maior queda acumulada, em %, e o maior tempo abaixo do pico, em meses."""
    level = np.cumprod(1 + np.asarray(x, float) / 100)
    top = np.maximum.accumulate(np.r_[1.0, level])[1:]
    under = longest = 0
    for now, peak in zip(level, top, strict=True):
        under = 0 if now >= peak else under + 1
        longest = max(longest, under)
    return float(100 * (level / top - 1).min()), longest
