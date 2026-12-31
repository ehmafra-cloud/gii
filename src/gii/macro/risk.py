"""O tamanho do risco, e não só a previsão central: regressão quantílica (A.6)."""

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import linprog

TAUS = np.array([0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95])


def quantile_fit(x, y, tau):
    n, k = x.shape
    cost = np.r_[np.zeros(2 * k), np.full(n, tau), np.full(n, 1 - tau)]
    equal = np.hstack([x, -x, np.eye(n), -np.eye(n)])
    solution = linprog(cost, A_eq=equal, b_eq=y, bounds=(0, None), method="highs").x
    return solution[:k] - solution[k : 2 * k]


def predictive_quantiles(x, y, x_new):
    """Quantis de y para a linha x_new. A ordenação impede que dois quantis se cruzem."""
    return np.sort([quantile_fit(x, y, t) @ x_new for t in TAUS])


def cdf(q, v):
    """P(y <= v) a partir dos sete quantis: interpolação por dentro, cauda exponencial por fora."""
    q = np.asarray(q, float) + np.arange(len(q)) * 1e-9
    if v < q[0]:
        rate = max((q[1] - q[0]) / np.log(TAUS[1] / TAUS[0]), 1e-9)
        return float(TAUS[0] * np.exp((v - q[0]) / rate))
    if v > q[-1]:
        rate = max((q[-1] - q[-2]) / np.log((1 - TAUS[-2]) / (1 - TAUS[-1])), 1e-9)
        return float(1 - (1 - TAUS[-1]) * np.exp(-(v - q[-1]) / rate))
    return float(PchipInterpolator(q, TAUS)(v))
