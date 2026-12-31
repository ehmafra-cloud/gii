"""Condições financeiras e estresse: o mercado está fácil, apertado ou em pânico?"""

import numpy as np
import pandas as pd


def stress_index(segments, weights, decay=0.93, min_obs=104):
    """Índice de estresse no estilo do CISS (Holló, Kremer e Lo Duca), entre 0 e 1.

    segments: T x K, uma medida de estresse por segmento (mais alto = pior), semanal.
    Cada medida vira a sua posição no próprio passado; depois a média pesa também a correlação.
    """
    t, k = segments.shape
    rank = np.full((t, k), np.nan)
    for i in range(min_obs, t):
        rank[i] = np.nanmean(segments[: i + 1] <= segments[i], 0)
    w, cov, out = np.asarray(weights, float), np.eye(k) / 12, np.full(t, np.nan)
    for i in range(min_obs, t):
        gap = np.nan_to_num(rank[i] - 0.5)
        cov = decay * cov + (1 - decay) * np.outer(gap, gap)
        d = np.sqrt(np.diag(cov))
        corr = cov / np.outer(d, d)
        s = w * np.nan_to_num(rank[i], nan=0.5)
        out[i] = np.sqrt(max(s @ corr @ s, 0.0))
    return out


def common_factor(table: pd.DataFrame, positive: str) -> pd.Series:
    """Primeiro componente principal, em desvios. `positive`: coluna que ele acompanha."""
    clean = table.dropna()
    z = (clean - clean.mean()) / clean.std()
    _, _, vectors = np.linalg.svd(z.to_numpy(), full_matrices=False)
    weight = vectors[0] * np.sign(vectors[0][list(clean.columns).index(positive)] or 1.0)
    factor = z.to_numpy() @ weight
    return pd.Series((factor - factor.mean()) / factor.std(), index=clean.index)
