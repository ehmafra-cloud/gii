"""Regime, volatilidade, quedas, opções e dependência (N32)."""

import numpy as np
import pandas as pd
import pytest

from gii.markets.dependence import absorption, correlation, groups, shrunk_covariance, turbulence
from gii.markets.options import black_scholes, implied_vol, option_view
from gii.markets.regimes import (
    fit_hmm,
    fit_jump,
    hysteresis,
    jump_states,
    risk_features,
    stress_probability,
    vote,
)
from gii.markets.risk import falls, filtered_loss, har, trend_signal, yang_zhang


def two_regimes(days=3000, seed=0):
    rng = np.random.default_rng(seed)
    state = np.zeros(days, int)
    for t in range(1, days):
        state[t] = rng.random() < 0.004 if state[t - 1] == 0 else rng.random() >= 0.012
    move = np.array([0.0006, -0.0012])[state]
    size = np.array([0.0075, 0.019])[state]
    return move + size * rng.standard_t(6, days) / np.sqrt(1.5), state


def test_n32_regime_of_a_day_does_not_change_when_new_days_come():
    returns, state = two_regimes()
    params = fit_hmm(returns[:2000])
    z = risk_features(returns)[60:]
    z = (z - z[:1900].mean(0)) / z[:1900].std(0)
    centers = fit_jump(z[:1900], 20.0)
    whole, early = stress_probability(returns, params), stress_probability(returns[:2500], params)
    assert early == pytest.approx(whole[:2500])
    assert (jump_states(z[:2400], centers, 20.0) == jump_states(z, centers, 20.0)[:2400]).all()
    price = np.exp(np.cumsum(returns))
    jump = np.r_[np.zeros(60, int), jump_states(z, centers, 20.0)]
    votes = vote(price, whole, jump)
    assert (vote(price[:2500], whole[:2500], jump[:2500]) == votes[:2500]).all()
    late = np.arange(len(state)) > 2000
    assert votes[late & (state == 1)].mean() > votes[late & (state == 0)].mean() + 0.8


def test_hysteresis_needs_a_strong_signal_to_change():
    assert hysteresis(np.array([0.5, 0.9, 0.5, 0.3, 0.1, 0.5])).tolist() == [0, 1, 1, 1, 0, 0]


def test_volatility_measures():
    rng = np.random.default_rng(0)
    steps = rng.normal(0, 0.01, (400, 600))
    path = np.exp(np.cumsum(steps.ravel() / np.sqrt(600))).reshape(400, 600)
    vol = yang_zhang(path[:, 0], path.max(1), path.min(1), path[:, -1])
    assert vol.iloc[-300:].mean() == pytest.approx(100 * 0.01 * np.sqrt(252), rel=0.08)
    returns = pd.Series(two_regimes(4000)[0])
    found = har(returns, 21)
    assert found.gain > 0 and 5 < found.ahead < 60
    assert har(returns[:300], 21) is None


def test_possible_loss_grows_with_the_term_and_the_level():
    returns = pd.Series(two_regimes(2000)[0])
    day, month = filtered_loss(returns, 0.95, 1), filtered_loss(returns, 0.95, 21)
    rare = filtered_loss(returns, 0.99, 1)
    assert 0 < day[0] < month[0] and day[0] < rare[0] and day[1] > day[0]
    assert filtered_loss(returns, 0.95, 1) == day  # o mesmo sorteio sempre
    assert filtered_loss(returns[:100], 0.95, 1) is None


def test_falls_and_trend():
    level = pd.Series(
        np.r_[np.linspace(100, 200, 300), np.linspace(200, 150, 100), np.linspace(150, 210, 300)]
    )
    found = falls(level)
    assert found.worst == pytest.approx(-25) and found.now == 0 and found.under == 0
    assert found.count == {10: 1, 20: 1, 30: 0} and found.chance[10] > found.chance[30]
    noise = np.random.default_rng(0).normal(0, 0.002, 700).cumsum()
    assert trend_signal(level * np.exp(noise)) > 0.5 and trend_signal(level[:100]) is None


def test_options_give_back_the_volatility_used():
    price = black_scholes(100, 95, 0.1, 0.13, 0.32, False)
    assert implied_vol(price, 100, 95, 0.1, 0.13, False) == pytest.approx(0.32, abs=1e-5)
    assert implied_vol(0.0, 100, 95, 0.1, 0.13, False) is None
    days = pd.bdate_range("2026-12-21", "2026-12-30")
    spot, rows = pd.Series(100.0, index=days), []
    for day in days:
        for strike in range(80, 121, 4):
            call = strike >= 100
            vol = 0.30 - 0.25 * np.log(strike / 100)
            value = black_scholes(100, strike, 30 / 365.25, 0.13, vol, call)
            rows.append(
                (f"XYZW{strike}", day, day + pd.Timedelta(days=30), float(strike), value, 50, call)
            )
    table = pd.DataFrame(
        rows, columns=["ticker", "date", "expiry", "strike", "avg", "trades", "call"]
    )
    view = option_view(table, "XYZW3", spot, 0.13)
    assert view.middle == pytest.approx(30, abs=0.5)
    assert view.fear == pytest.approx(-25 * np.log(0.9), abs=0.6)
    assert option_view(table[:3], "XYZW3", spot, 0.13) is None


def test_dependence_between_assets():
    rng = np.random.default_rng(0)
    common = rng.normal(size=(300, 1))
    together = common + 0.3 * rng.normal(size=(300, 8))
    apart = rng.normal(size=(300, 8))
    assert absorption(together) > absorption(apart) + 0.3
    cov = shrunk_covariance(apart[:20])
    assert np.linalg.eigvalsh(cov).min() > 0 and np.diag(correlation(apart)) == pytest.approx(1)
    table = pd.DataFrame(np.hstack([together[:, :3], -apart[:, :2]]), columns=list("abcde"))
    corr = pd.DataFrame(correlation(table.to_numpy()), table.columns, table.columns)
    assert ["a", "b", "c"] in groups(corr).names
    odd = pd.DataFrame(np.vstack([apart, np.full((1, 8), 6.0)]))
    assert turbulence(odd, 100).iloc[-1] > 3 * turbulence(odd, 100).iloc[:-1].median()
