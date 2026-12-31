"""Retorno que sobra depois de descontar o índice do mercado."""

import numpy as np
import pandas as pd

from gii.core.text import signed
from gii.detect.changes import OUTLIER, WINDOW, Detection, moves

WEEK = 5
MARKETS = {".SA": "BOVA11.SA", ".US": "SPY.US"}


def detect_divergence(name: str, prices: pd.Series, market: pd.Series) -> list[Detection]:
    """Compara a última semana com o que o ativo costuma fazer quando o mercado anda igual."""
    pair = pd.concat([prices.rename("ativo"), market.rename("mercado")], axis=1, join="inner")
    own = moves(pair["ativo"], False)
    index = moves(pair["mercado"], False)
    if len(own) < WINDOW + WEEK:
        return []
    past, reference = own.iloc[-WINDOW - WEEK : -WEEK], index.iloc[-WINDOW - WEEK : -WEEK]
    if reference.var(ddof=1) <= 0:
        return []
    beta = float(past.cov(reference) / reference.var(ddof=1))
    base = float(past.mean() - beta * reference.mean())
    residual = past - base - beta * reference
    left = float((own.iloc[-WEEK:] - base - beta * index.iloc[-WEEK:]).sum())
    limit = OUTLIER * float(residual.std(ddof=1)) * np.sqrt(WEEK)
    if limit <= 0 or abs(left) <= limit:
        return []
    day = own.index[-1].date()
    return [
        Detection(
            name,
            "residuo",
            day,
            f"na última semana, andou {signed((np.exp(left) - 1) * 100)}% além do que o mercado "
            f"explicaria ({MARKETS.get(name[-3:], 'índice')})",
        )
    ]
