"""E se? O que costuma acompanhar um choque, pelo modelo conjunto (seção 9.5)."""

import numpy as np
import pandas as pd

from gii.core.config import Shock
from gii.macro.bvar import conditional_mean
from gii.macro.joint import LAGS, JointModel

HOLD = 6  # meses em que o choque é mantido. Depois disso, o modelo decide
HORIZONS = (3, 6, 12, 24)


def shock_effects(joint: JointModel, day: pd.Timestamp, shocks: list[Shock]) -> pd.DataFrame:
    """Diferença entre a trajetória com o choque e a trajetória sem ele."""
    fit = joint.fit(day)
    columns = ["choque", "meses", "variavel", "efeito", "unidade"]
    if fit is None:
        return pd.DataFrame(columns=columns)
    months = max(HORIZONS) + len(fit.edge)
    free = fit.imposed(months)
    base = conditional_mean(fit.data, fit.b, fit.sigma, LAGS, months, free)
    logs = [v.log for v in joint.used]
    start, rows = len(fit.edge), []
    for shock in shocks:
        if shock.variavel not in fit.names:
            continue
        n = fit.names.index(shock.variavel)
        size = shock.pontos if shock.pct is None else 100 * np.log(1 + shock.pct / 100)
        wanted = free.copy()
        wanted[start : start + HOLD, n] = base[start : start + HOLD, n] + size
        path = conditional_mean(fit.data, fit.b, fit.sigma, LAGS, months, wanted) - base
        for horizon in HORIZONS:
            for m, name in enumerate(fit.names):
                effect = float(path[start + horizon - 1, m])
                if logs[m]:
                    effect = 100 * (np.exp(effect / 100) - 1)
                rows.append((shock.id, horizon, name, effect, "%" if logs[m] else "pontos"))
    return pd.DataFrame(rows, columns=columns)
