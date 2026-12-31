"""Modelo conjunto do mundo, dos EUA e do Brasil: VAR bayesiano com prior de Minnesota (A.8)."""

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import multigammaln


def _lags(y, p):
    t = len(y)
    return np.hstack([y[p - i - 1 : t - i - 1] for i in range(p)] + [np.ones((t - p, 1))])


def _dummies(y, p, tight, delta):
    """Prior de Minnesota escrita como observações fictícias."""
    n = y.shape[1]
    sigma = np.array(
        [np.std(v[1:] - np.polyval(np.polyfit(v[:-1], v[1:], 1), v[:-1])) for v in y.T]
    )
    mean, k = y[:p].mean(0), n * p + 1
    yd = [np.vstack([np.diag(delta * sigma) / tight, np.zeros((n * (p - 1), n))]), np.diag(sigma)]
    xd = [
        np.hstack(
            [np.kron(np.diag(np.arange(1, p + 1)), np.diag(sigma)) / tight, np.zeros((n * p, 1))]
        ),
        np.zeros((n, k)),
    ]
    yd += [np.zeros((1, n)), np.diag(delta * mean), mean[None]]
    xd += [
        np.r_[np.zeros(n * p), 1e-4][None],
        np.hstack([np.tile(np.diag(delta * mean), p), np.zeros((n, 1))]),
        np.r_[np.tile(mean, p), 1.0][None],
    ]
    return np.vstack(yd), np.vstack(xd)


def posterior(y, p, tight, delta=None, weights=None):
    """weights < 1 reduz o peso dos meses atípicos de 2020. delta: 1 = nível, 0 = variação."""
    n = y.shape[1]
    delta = np.ones(n) if delta is None else np.asarray(delta, float)
    x, target = _lags(y, p), y[p:]
    w = np.ones(len(target)) if weights is None else np.asarray(weights, float)[p:]
    yd, xd = _dummies(y, p, tight, delta)
    ys, xs = np.vstack([target * w[:, None], yd]), np.vstack([x * w[:, None], xd])
    b = np.linalg.solve(xs.T @ xs, xs.T @ ys)
    b0 = np.linalg.solve(xd.T @ xd, xd.T @ yd)
    s, s0 = (ys - xs @ b).T @ (ys - xs @ b), (yd - xd @ b0).T @ (yd - xd @ b0)
    v, v0 = len(ys) - xs.shape[1], len(yd) - xs.shape[1]

    def logdet(m):
        return np.linalg.slogdet(m)[1]

    evidence = (
        multigammaln(v / 2, n) - multigammaln(v0 / 2, n)
        - n / 2 * (logdet(xs.T @ xs) - logdet(xd.T @ xd))
        - v / 2 * logdet(s) + v0 / 2 * logdet(s0) + n * np.log(w).sum()
    )  # fmt: skip
    return b, s / max(v - n - 1, 1), evidence


def choose_tightness(y, p, **options):
    """O aperto da prior sai da verossimilhança marginal (Giannone, Lenza e Primiceri)."""
    result = minimize_scalar(
        lambda t: -posterior(y, p, np.exp(t), **options)[2],
        bounds=(np.log(0.02), np.log(2.0)), method="bounded",
    )  # fmt: skip
    return float(np.exp(result.x))


def block_posterior(y, p, tight, outside, weights=None):
    """Como `posterior`, sem o Brasil afetar o mundo: as `outside` primeiras colunas são globais."""
    b, _, _ = posterior(y, p, tight, weights=weights)
    n = y.shape[1]
    alone, _, _ = posterior(y[:, :outside], p, tight, weights=weights)
    for lag in range(p):
        b[lag * n : lag * n + outside, :outside] = alone[lag * outside : (lag + 1) * outside]
        b[lag * n + outside : (lag + 1) * n, :outside] = 0.0
    b[-1, :outside] = alone[-1]
    residual = y[p:] - _lags(y, p) @ b
    if weights is not None:
        residual = residual * np.asarray(weights, float)[p:, None]
    return b, residual.T @ residual / max(len(residual) - n * p // 2, n + 2)


def center_and_impact(y, b, sigma, p, horizon):
    """Trajetória central e a matriz que leva os choques às variáveis."""
    n, chol = y.shape[1], np.linalg.cholesky(sigma)
    past, center = list(y[-p:][::-1]), []
    for _ in range(horizon):
        center.append(np.r_[np.concatenate(past[:p]), 1.0] @ b)
        past.insert(0, center[-1])
    center, lags = np.array(center), [b[i * n : (i + 1) * n].T for i in range(p)]
    response = [np.eye(n)]
    for i in range(1, horizon):
        response.append(sum(lags[j] @ response[i - 1 - j] for j in range(min(i, p))))
    impact = np.zeros((horizon * n, horizon * n))
    for i in range(horizon):
        for j in range(i + 1):
            impact[i * n : (i + 1) * n, j * n : (j + 1) * n] = response[i - j] @ chol
    return center, impact


def _pull(center, impact, imposed):
    """Choques mais prováveis que levam às condições pedidas."""
    fixed = np.isfinite(imposed.ravel())
    h, gap = impact[fixed], imposed.ravel()[fixed] - center.ravel()[fixed]
    return h, gap


def conditional_mean(y, b, sigma, p, horizon, imposed=None):
    """Trajetória média, com os valores já conhecidos impostos."""
    center, impact = center_and_impact(y, b, sigma, p, horizon)
    if imposed is None or not np.isfinite(imposed).any():
        return center
    h, gap = _pull(center, impact, imposed)
    shocks = h.T @ np.linalg.solve(h @ h.T, gap)
    return center + (impact @ shocks).reshape(horizon, -1)


def simulate(y, b, sigma, p, horizon, imposed=None, draws=5000, seed=0):
    """Trajetórias futuras (draws x horizon x n). imposed: valores fixados, com NaN no resto."""
    n = y.shape[1]
    center, impact = center_and_impact(y, b, sigma, p, horizon)
    shocks = np.random.default_rng(seed).standard_normal((draws, horizon * n))
    if imposed is not None and np.isfinite(imposed).any():
        h, gap = _pull(center, impact, imposed)
        shocks = shocks + (gap - shocks @ h.T) @ np.linalg.solve(h @ h.T, h)
    return center[None] + (shocks @ impact.T).reshape(draws, horizon, n)


def connectedness(b, sigma, p, horizon=12):
    """Diebold e Yilmaz: parcela do erro de cada variável (linha) que vem de cada uma (coluna)."""
    n = len(sigma)
    lags = [b[i * n : (i + 1) * n].T for i in range(p)]
    response = [np.eye(n)]
    for i in range(1, horizon):
        response.append(sum(lags[j] @ response[i - 1 - j] for j in range(min(i, p))))
    share = np.zeros((n, n))
    total = np.zeros(n)
    for a in response:
        moved = a @ sigma
        share += moved**2 / np.diag(sigma)
        total += np.diag(moved @ a.T)
    share = share / total[:, None]
    return share / share.sum(1, keepdims=True)
