"""PIB em tempo real (N24)."""

import numpy as np
import pandas as pd
import pytest

from gii.macro.nowcast import _smooth_factor, fit, growth_path, news, smooth

MONTHS = pd.date_range("2008-01-31", periods=216, freq="ME")


def economy(seed=3):
    """Um fator verdadeiro, oito séries que o seguem e o PIB que sai dele."""
    rng = np.random.default_rng(seed)
    factor = np.zeros(len(MONTHS))
    for t in range(1, len(factor)):
        factor[t] = 0.8 * factor[t - 1] + rng.normal(0, 0.6)
    load = rng.uniform(0.6, 1.4, 8)
    data = factor[:, None] * load + rng.normal(0, 0.5, (len(factor), 8))
    table = pd.DataFrame(data, index=MONTHS, columns=[f"s{i}" for i in range(8)])
    quarter = pd.Series(factor, index=MONTHS).resample("QE").mean()
    gdp = 0.5 + 0.8 * quarter + rng.normal(0, 0.1, len(quarter))
    return table, gdp


def matrix_smoother(a, b, q, information, signal):
    """A mesma conta com matrizes, para conferir a versão em números simples."""
    t, noise = np.array([[a, b], [1.0, 0.0]]), np.diag([q, 0.0])
    state, cov, seen = np.zeros(2), np.eye(2) * 4, []
    for n, (info, total) in enumerate(zip(information, signal, strict=True)):
        if n:
            state, cov = t @ state, t @ cov @ t.T + noise
        ahead = state, cov
        gain = cov[:, 0] / (1 + cov[0, 0] * info)
        state = state + gain * (total - info * state[0])
        cov = cov - np.outer(gain, cov[0]) * info
        seen.append((ahead, (state, cov)))
    out = [seen[-1][1][0]]
    for n in range(len(seen) - 2, -1, -1):
        (ahead_s, ahead_p), (kept_s, kept_p) = seen[n + 1][0], seen[n][1]
        out.append(kept_s + kept_p @ t.T @ np.linalg.pinv(ahead_p) @ (out[-1] - ahead_s))
    return [v[0] for v in out[::-1]]


def test_plain_kalman_matches_the_matrix_version():
    rng = np.random.default_rng(0)
    information = np.where(rng.random(60) < 0.3, 0.0, rng.uniform(0.5, 5, 60))
    signal = information * rng.normal(0, 1, 60)
    mine = _smooth_factor(0.7, 0.1, 0.4, information.tolist(), signal.tolist())
    assert mine == pytest.approx(matrix_smoother(0.7, 0.1, 0.4, information, signal), abs=1e-8)


def test_n24_ragged_edge_and_news_add_up():
    table, gdp = economy()
    target = pd.Timestamp("2025-12-31")
    new = table.copy()
    new.iloc[-1, 3:] = np.nan  # último mês: só três séries saíram
    old = table.copy()
    old.iloc[-2:] = np.nan
    old.iloc[-2, :2] = table.iloc[-2, :2]
    model = fit(new, gdp[gdp.index < target])
    assert model is not None
    change = news(model, old, new, target)
    assert change.after - change.before == pytest.approx(sum(change.parts.values()), abs=1e-9)
    assert change.before == pytest.approx(growth_path(model, old, target)[target], abs=1e-9)
    assert change.after == pytest.approx(growth_path(model, new, target)[target], abs=1e-9)
    assert news(model, new, new, target).parts == {}
    whole = growth_path(model, table, target)[target]
    assert abs(whole - gdp[target]) < 0.6


def test_nowcast_beats_the_mean_and_survives_2020():
    table, gdp = economy(5)
    shock = (MONTHS >= "2020-03-31") & (MONTHS <= "2020-06-30")
    table[shock] -= 40
    gdp["2020-06-30"] -= 12
    cut = pd.Timestamp("2022-12-31")
    model = fit(table[table.index <= cut], gdp[gdp.index < cut])
    path = growth_path(model, table, gdp.index[-1])
    later = gdp.index > cut
    mine = np.sqrt(np.mean((path.reindex(gdp.index)[later] - gdp[later]) ** 2))
    mean = np.sqrt(np.mean((gdp[later] - gdp[~later].mean()) ** 2))
    assert mine < 0.6 * mean
    assert np.isfinite(smooth(model, table, 6)).all()


def test_too_little_data_gives_no_model():
    table, gdp = economy()
    assert fit(table.iloc[-40:], gdp) is None
    assert fit(table.iloc[:, :3], gdp) is None
