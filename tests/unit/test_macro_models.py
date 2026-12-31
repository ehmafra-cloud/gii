"""Modelo conjunto, quantis, estresse e cenários (N25, N27, N29, N30, N31)."""

import numpy as np
import pandas as pd
import pytest

from gii.macro.bvar import (
    block_posterior,
    choose_tightness,
    conditional_mean,
    connectedness,
    posterior,
    simulate,
)
from gii.macro.credit import common_factor, stress_index
from gii.macro.diagnosis import local_level
from gii.macro.risk import TAUS, cdf, predictive_quantiles
from gii.scenarios.partition import classify, partition, whole_percent
from gii.scenarios.pooling import analogs, cluster_paths, entropy_pool


def small_world(months=300, seed=1):
    """Duas variáveis do mundo e duas do Brasil, que só recebem."""
    rng = np.random.default_rng(seed)
    a = np.array([[0.95, 0.0, 0, 0], [0.05, 0.9, 0, 0], [0.2, 0.0, 0.9, 0], [0.0, 0.1, 0.05, 0.92]])
    y = np.zeros((months, 4))
    for t in range(1, months):
        y[t] = a @ y[t - 1] + rng.normal(0, 0.3, 4)
    return y


def test_n25_condition_is_met_and_the_free_mean_matches_the_draws():
    y = small_world()
    b, sigma, _ = posterior(y, 2, 0.2)
    imposed = np.full((12, 4), np.nan)
    imposed[:4, 0] = 2.0
    paths = simulate(y, b, sigma, 2, 12, imposed, draws=4000)
    assert np.allclose(paths[:, :4, 0], 2.0, atol=1e-6)
    mean = conditional_mean(y, b, sigma, 2, 12, imposed)
    assert np.allclose(mean[:4, 0], 2.0, atol=1e-8)
    assert np.allclose(paths.mean(0), mean, atol=0.06)
    assert np.allclose(
        conditional_mean(y, b, sigma, 2, 12, None),
        simulate(y, b, sigma, 2, 12, draws=4000).mean(0),
        atol=0.06,
    )


def test_n25_brazil_does_not_move_the_world():
    y = small_world()
    b, sigma = block_posterior(y, 2, 0.2, outside=2)
    assert b[2:4, :2] == pytest.approx(np.zeros((2, 2))) and b[6:8, :2] == pytest.approx(0)
    alone, _, _ = posterior(y[:, :2], 2, 0.2)
    assert b[:2, :2] == pytest.approx(alone[:2]) and b[-1, :2] == pytest.approx(alone[-1])
    assert np.linalg.eigvalsh(sigma).min() > 0


def test_n25_the_2020_months_do_not_rule_the_estimate():
    y = small_world(seed=4)
    clean, _, _ = posterior(y, 2, 0.2)
    hit = y.copy()
    hit[200:206] += np.array([-30, 20, -25, 15])
    weights = np.ones(len(y))
    raw, _, _ = posterior(hit, 2, 0.2)
    weights[200:208] = 0.02
    guarded, _, _ = posterior(hit, 2, 0.2, weights=weights)
    assert np.abs(guarded - clean).mean() < 0.75 * np.abs(raw - clean).mean()


def test_tightness_is_chosen_inside_the_limits():
    assert 0.02 <= choose_tightness(small_world(150), 2) <= 2.0


def test_connectedness_is_a_share():
    y = small_world()
    b, sigma, _ = posterior(y, 2, 0.2)
    share = connectedness(b, sigma, 2)
    assert share.sum(1) == pytest.approx(np.ones(4)) and (share >= 0).all()


def test_n27_quantiles_never_cross_and_chance_rises():
    rng = np.random.default_rng(2)
    x = np.column_stack([np.ones(120), rng.normal(size=(120, 2))])
    y = x @ [1, 0.5, -0.4] + rng.standard_t(4, 120) * (1 + 0.5 * np.abs(x[:, 1]))
    for row in ([1, 0, 0], [1, 3, 3], [1, -4, 2]):
        q = predictive_quantiles(x, y, np.array(row, float))
        assert (np.diff(q) >= 0).all()
        grid = np.linspace(q[0] - 5, q[-1] + 5, 200)
        chances = np.array([cdf(q, v) for v in grid])
        assert (np.diff(chances) >= -1e-12).all() and 0 <= chances[0] < chances[-1] <= 1
        assert cdf(q, q[3]) == pytest.approx(TAUS[3], abs=1e-6)


def test_stress_rises_when_everything_falls_together():
    rng = np.random.default_rng(0)
    calm = rng.normal(0, 1, (400, 4))
    calm[-12:] += 4
    index = stress_index(calm, np.full(4, 0.25))
    assert np.isnan(index[:104]).all() and 0 <= np.nanmin(index) and np.nanmax(index) <= 1
    assert index[-1] > 0.8 and np.nanmedian(index[104:-12]) < 0.5


def test_common_factor_follows_the_guide_series():
    rng = np.random.default_rng(0)
    base = rng.normal(size=200).cumsum()
    table = pd.DataFrame({"a": base, "b": -base + rng.normal(size=200), "c": base * 2})
    assert common_factor(table, "a").corr(table["a"]) > 0.95
    assert common_factor(table, "b").corr(table["b"]) > 0.95


def test_local_level_ignores_noise_and_follows_a_real_change():
    rng = np.random.default_rng(0)
    assert local_level(0.4 + rng.normal(0, 0.2, 180)) == pytest.approx(0.4, abs=0.06)
    moved = np.r_[np.full(90, 0.2), np.full(90, 0.8)] + rng.normal(0, 0.1, 180)
    assert local_level(moved) == pytest.approx(0.8, abs=0.1)


def test_n29_partition_covers_everything_once():
    rng = np.random.default_rng(0)
    g, p = rng.normal(1, 4, 100_000), rng.normal(4, 3, 100_000)
    cells = classify(g, p, 2.0, 4.0)
    rules = np.stack([
        g < 0,
        (g >= 0) & (g < 2) & (p > 4),
        (g >= 0) & (g < 2) & (p <= 4),
        (g >= 2) & (p > 4),
        (g >= 2) & (p <= 4),
    ])  # fmt: skip
    assert (rules.sum(0) == 1).all() and (rules.argmax(0) == cells).all()
    for _ in range(200):
        assert sum(whole_percent(rng.dirichlet(np.full(5, 0.3)))) == 100


def test_partition_mixes_history_and_model():
    past = np.full(40, 3.0), np.full(40, 5.0)
    future = np.full(100, 3.0), np.full(100, 2.0)
    found = partition(past, future, 2.0, 4.0)
    assert found.model.tolist() == [0, 0, 0, 0, 1] and found.history[3] > 0.7
    assert found.used == pytest.approx((found.history + found.model) / 2)
    assert found.used.sum() == pytest.approx(1)
    assert partition(None, future, 2.0, 4.0).history is None
    assert partition((past[0][:5], past[1][:5]), None, 2.0, 4.0) is None


def test_n30_entropy_pool_meets_the_conditions_or_fails():
    prior = np.full(1000, 1 / 1000)
    cell = (np.arange(1000) < 200).astype(float)
    p, effective = entropy_pool(prior, [cell], [0.5])
    assert p.sum() == pytest.approx(1) and p @ cell == pytest.approx(0.5, abs=1e-6)
    assert 0 < effective <= 1
    with pytest.raises(ValueError, match="nenhuma combinação"):
        entropy_pool(prior, [cell], [1.5])


def test_n31_alike_months_keep_their_distance():
    rng = np.random.default_rng(0)
    z = rng.normal(size=(300, 6)).cumsum(0) / 10
    chosen, distance = analogs(z, 12, 12, 6)
    assert len(chosen) == 12 and max(chosen) <= len(z) - 1 - 12
    gaps = np.diff(sorted(chosen))
    assert gaps.min() >= 6 and (np.diff(distance) >= 0).all()


def test_families_add_up():
    rng = np.random.default_rng(0)
    paths = np.concatenate([rng.normal(m, 0.3, (100, 4, 2)) for m in (-3, 0, 3)])
    label, chance, center = cluster_paths(paths, 3)
    assert chance == pytest.approx([1 / 3] * 3) and len(set(center)) == 3
    assert all(label[c] == n for n, c in enumerate(center))
