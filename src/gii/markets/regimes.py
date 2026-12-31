"""Regime de mercado: três métodos votam (A.7). Tudo usa só o passado de cada dia."""

import numpy as np
import pandas as pd


def risk_features(returns, spans=(5, 20, 60)):
    """Queda típica (log) e retorno sobre queda, com memória de 5, 20 e 60 dias."""
    r = pd.Series(np.asarray(returns, float))
    cols = []
    for h in spans:
        down = np.sqrt((r.clip(upper=0) ** 2).ewm(halflife=h).mean()) + 1e-8
        cols += [np.log(down), r.ewm(halflife=h).mean() / down]
    return pd.concat(cols, axis=1).to_numpy()


def _path(cost, penalty):
    """Programação dinâmica: menor custo pagando `penalty` por troca de estado. Dois estados."""
    a, b = float(cost[0, 0]), float(cost[0, 1])
    values, back = [(a, b)], [(0, 1)]
    for x, y in cost[1:].tolist():
        from_a, from_b = 0, 1
        if b + penalty < a:
            base_a, from_a = b + penalty, 1
        else:
            base_a = a
        if a + penalty < b:
            base_b, from_b = a + penalty, 0
        else:
            base_b = b
        a, b = base_a + x, base_b + y
        values.append((a, b))
        back.append((from_a, from_b))
    value = np.array(values)
    states = np.empty(len(cost), int)
    state = int(b < a)
    for t in range(len(cost) - 1, -1, -1):
        states[t] = state
        state = back[t][state]
    return states, value


def _cost(z, centers):
    return 0.5 * ((z[:, None] - centers[None]) ** 2).sum(2)


def fit_jump(z, penalty, starts=8, seed=0):
    """Centros do modelo de saltos. O estado 0 é sempre o de menor queda típica."""
    k = 2
    rng, best = np.random.default_rng(seed), (np.inf, None)
    for _ in range(starts):
        c = [z[rng.integers(len(z))]]
        for _ in range(k - 1):
            d = np.min([((z - m) ** 2).sum(1) for m in c], 0)
            c.append(z[rng.choice(len(z), p=d / d.sum())])
        c, states = np.array(c), None
        for _ in range(50):
            new, value = _path(_cost(z, c), penalty)
            if states is not None and (new == states).all():
                break
            states = new
            c = np.array(
                [z[states == j].mean(0) if (states == j).any() else c[j] for j in range(k)]
            )
        if value[-1].min() < best[0]:
            best = (value[-1].min(), c)
    return best[1][np.argsort(best[1][:, 0])]


def jump_states(z, centers, penalty):
    """Estado de cada dia usando só os dados até aquele dia."""
    return _path(_cost(z, centers), penalty)[1].argmin(1)


def fit_hmm(r, iters=100):
    """HMM gaussiano de dois estados (Baum-Welch). O estado 1 é o de maior variância."""
    r = np.asarray(r, float)
    mu, var = np.array([r.mean(), r.mean()]), np.array([0.5, 2.0]) * r.var()
    p, start = np.array([[0.98, 0.02], [0.05, 0.95]]), np.array([0.7, 0.3])
    before = -np.inf
    for _ in range(iters):
        alpha, like, scale = _forward(r, mu, var, p, start)
        fit = np.log(scale).sum()
        if fit - before < 1e-5 * len(r):
            break  # não melhora mais
        before = fit
        beta = np.ones_like(alpha)
        for t in range(len(r) - 2, -1, -1):
            beta[t] = p @ (like[t + 1] * beta[t + 1]) / scale[t + 1]
        g = alpha * beta
        g /= g.sum(1, keepdims=True)
        joint = (alpha[:-1, :, None] * p * (like[1:] * beta[1:] / scale[1:, None])[:, None]).sum(0)
        p, start = joint / joint.sum(1, keepdims=True), g[0]
        mu = (g * r[:, None]).sum(0) / g.sum(0)
        var = np.maximum((g * (r[:, None] - mu) ** 2).sum(0) / g.sum(0), 1e-10)
    order = np.argsort(var)
    return mu[order], var[order], p[np.ix_(order, order)], start[order]


def _forward(r, mu, var, p, start):
    like = np.exp(-0.5 * (r[:, None] - mu) ** 2 / var) / np.sqrt(2 * np.pi * var) + 1e-300
    (p00, p01), (p10, p11) = p.tolist()
    a, b = (float(v) for v in start)
    alpha, scale = [], []
    for t, (x, y) in enumerate(like.tolist()):
        if t:
            a, b = a * p00 + b * p10, a * p01 + b * p11
        a, b = a * x, b * y
        total = a + b
        a, b = a / total, b / total
        alpha.append((a, b))
        scale.append(total)
    alpha, scale = np.array(alpha), np.array(scale)
    return alpha, like, scale


def stress_probability(r, params):
    """Probabilidade do estado agitado em cada dia, só com o passado."""
    return _forward(np.asarray(r, float), *params)[0][:, 1]


def hysteresis(prob, enter=0.8, leave=0.2):
    on, out = False, np.zeros(len(prob), bool)
    for t, x in enumerate(prob):
        on = True if x > enter else False if x < leave else on
        out[t] = on
    return out


def vote(price, prob, jump_state):
    """Regime do dia: quantos dos três métodos veem estresse (0 a 3)."""
    p = pd.Series(np.asarray(price, float))
    vol = np.log(p).diff().rolling(21).std()
    rule = (p < p.rolling(200).mean()) & (vol > vol.expanding(250).median())
    return (
        rule.to_numpy().astype(int) + hysteresis(prob).astype(int) + (jump_state == 1).astype(int)
    )
