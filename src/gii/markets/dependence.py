"""Como os ativos andam juntos (seção 10.4)."""

from dataclasses import dataclass

import numpy as np
import pandas as pd


def shrunk_covariance(x: np.ndarray) -> np.ndarray:
    """Ledoit e Wolf: puxa a covariância da amostra para uma de correlação igual entre todos."""
    x = x - x.mean(0)
    t, n = x.shape
    sample = x.T @ x / t
    size = np.sqrt(np.diag(sample))
    outer = np.outer(size, size)
    mean = ((sample / outer).sum() - n) / (n * (n - 1))
    target = mean * outer
    np.fill_diagonal(target, np.diag(sample))
    squared = x**2
    phi = squared.T @ squared / t - sample**2
    cubes = (x**3).T @ x / t - np.diag(sample)[:, None] * sample
    np.fill_diagonal(cubes, 0.0)
    ratio = np.outer(1 / size, size)
    rho = np.diag(phi).sum() + mean * (ratio * cubes).sum()
    gamma = ((target - sample) ** 2).sum()
    weight = np.clip((phi.sum() - rho) / max(gamma, 1e-18) / t, 0.0, 1.0)
    return weight * target + (1 - weight) * sample


def correlation(x: np.ndarray) -> np.ndarray:
    cov = shrunk_covariance(x)
    size = np.sqrt(np.diag(cov))
    return cov / np.outer(size, size)


def absorption(x: np.ndarray, share: float = 0.2) -> float:
    """Parcela do movimento total que vem dos primeiros fatores (um quinto deles)."""
    values = np.linalg.eigvalsh(correlation(x))[::-1]
    return float(values[: max(round(share * len(values)), 1)].sum() / values.sum())


def turbulence(weekly: pd.DataFrame, look: int = 156) -> pd.Series:
    """O quanto a semana fugiu do padrão conjunto das anteriores (distância de Mahalanobis)."""
    values, out = weekly.to_numpy("float64"), np.full(len(weekly), np.nan)
    for t in range(look, len(values)):
        past = values[t - look : t]
        gap = values[t] - past.mean(0)
        out[t] = gap @ np.linalg.solve(shrunk_covariance(past), gap) / values.shape[1]
    return pd.Series(out, index=weekly.index).dropna()


@dataclass(frozen=True)
class Groups:
    names: list[list[str]]


def groups(corr: pd.DataFrame, cut: float = 0.7) -> Groups:
    """Ativos parecidos, em árvore: junta enquanto a distância média ficar abaixo do corte."""
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform

    distance = np.sqrt(np.clip((1 - corr.to_numpy()) / 2, 0, 1))
    np.fill_diagonal(distance, 0.0)
    distance = (distance + distance.T) / 2
    label = fcluster(linkage(squareform(distance), "average"), cut * distance.max(), "distance")
    found = [
        [n for n, k in zip(corr.columns, label, strict=True) if k == g] for g in np.unique(label)
    ]
    return Groups(sorted(found, key=lambda g: (-len(g), g[0])))
