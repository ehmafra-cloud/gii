"""Faixa a partir dos erros já cometidos, com ajuste quando o modelo passa a errar mais (A.5)."""

import numpy as np


def conformal_quantile(scores, level):
    n = len(scores)
    k = int(np.ceil((n + 1) * level))
    return float(np.sort(scores)[k - 1]) if k <= n else float(np.max(scores) * 1.25)


def adaptive_half_width(errors, scale=None, level=0.80, gamma=0.03, window=120, warm=24):
    """Meia-largura da faixa em cada data, só com erros anteriores a ela.

    errors[t]: erro da previsão que venceu em t. scale[t]: volatilidade conhecida antes de t.
    """
    scale = np.ones(len(errors)) if scale is None else np.asarray(scale, float)
    scores = np.abs(errors) / scale
    target = alpha = 1 - level
    half = np.full(len(errors) + 1, np.nan)
    for t in range(warm, len(errors) + 1):
        past = scores[max(0, t - window) : t]
        q = conformal_quantile(past, 1 - np.clip(alpha, 0.01, 0.6))
        half[t] = q * (scale[t] if t < len(errors) else scale[-1])
        if t < len(errors):
            alpha += gamma * (target - (scores[t] > q))
    return half  # a última posição é a faixa da próxima previsão
