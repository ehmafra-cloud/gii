"""Entropia, épocas parecidas e agrupamento de trajetórias (A.9)."""

import numpy as np
from scipy.optimize import minimize


def entropy_pool(prior, conditions, targets):
    """Probabilidades mais próximas de `prior` que cumprem conditions @ p = targets (Meucci)."""
    conditions = np.atleast_2d(np.asarray(conditions, float))
    size = np.maximum(np.abs(conditions).max(1), 1e-12)  # mesma escala, para o ajuste não estourar
    a = np.vstack([np.ones(len(prior)), conditions / size[:, None]])
    b, log_prior = np.r_[1.0, np.asarray(targets, float) / size], np.log(prior)

    def dual(m):
        p = np.exp(np.clip(log_prior - 1 - a.T @ m, -700, 50))
        return p.sum() + m @ b, b - a @ p

    m = minimize(dual, np.zeros(len(b)), jac=True, method="BFGS", options={"gtol": 1e-10}).x
    p = np.exp(np.clip(log_prior - 1 - a.T @ m, -700, 50))
    if not np.abs(a @ p - b).max() <= 1e-6:  # escrito assim para também pegar NaN
        raise ValueError("nenhuma combinação dos cenários simulados cumpre essas probabilidades")
    effective = np.exp(-(p * np.log(np.maximum(p, 1e-300))).sum()) / len(p)
    return p, float(effective)


def analogs(z, count=12, embargo=12, min_gap=6):
    """Linhas mais parecidas com a última. O embargo deixa ver o que veio depois de cada uma."""
    now, last = z[-1], len(z) - 1 - embargo
    use = np.isfinite(now)
    past = z[: last + 1][:, use]
    cov = np.cov(past[np.isfinite(past).all(1)].T)
    inverse = np.linalg.inv(0.5 * cov + 0.5 * np.diag(np.diag(cov)))
    gap = past - now[use]
    distance = np.sqrt(np.einsum("ij,jk,ik->i", gap, inverse, gap) / use.sum())
    chosen = []
    for t in np.argsort(np.where(np.isfinite(distance), distance, np.inf), kind="stable"):
        if len(chosen) == count or not np.isfinite(distance[t]):
            break
        if all(abs(t - c) >= min_gap for c in chosen):
            chosen.append(int(t))
    return chosen, distance[chosen]


def cluster_paths(paths, k=5, seed=0, starts=8):
    """Agrupa trajetórias padronizadas: rótulos, probabilidades e a trajetória mais central."""
    s = paths.reshape(len(paths), -1)
    rng, best = np.random.default_rng(seed), None
    for _ in range(starts):
        c = [s[rng.integers(len(s))]]
        for _ in range(k - 1):
            d = np.min([((s - m) ** 2).sum(1) for m in c], 0)
            c.append(s[rng.choice(len(s), p=d / d.sum())])
        c, label = np.array(c), None
        for _ in range(100):
            d = (s**2).sum(1)[:, None] - 2 * s @ c.T + (c**2).sum(1)
            new = d.argmin(1)
            if label is not None and (new == label).all():
                break
            label = new
            c = np.array([s[label == j].mean(0) if (label == j).any() else c[j] for j in range(k)])
        if best is None or d.min(1).sum() < best[0]:
            best = (d.min(1).sum(), label, c)
    _, label, c = best
    order = np.argsort(-np.bincount(label, minlength=k), kind="stable")
    label, c = np.argsort(order)[label], c[order]
    center = [
        int(np.flatnonzero(label == j)[((s[label == j] - c[j]) ** 2).sum(1).argmin()])
        for j in range(k)
    ]
    return label, np.bincount(label, minlength=k) / len(s), center
