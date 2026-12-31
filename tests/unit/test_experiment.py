"""Sinal, estatística, portões e acompanhamento: testes obrigatórios da E8, E9 e E13."""

import itertools
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from phase2 import fake_factors
from scipy.stats import norm

from gii.calc.a0 import managed_weights, net_returns
from gii.core.config import load_config
from gii.validation.decision import GATES, decide
from gii.validation.gates import evaluate_gates, weights_ignore_the_future
from gii.validation.stats import (
    deflated_sharpe,
    study,
    weekly,
    without_best_block,
)
from gii.validation.tracking import judge, lower_bound, new_weeks

SEEDS = range(20)


@pytest.fixture
def config(root):
    return load_config(root).experiment


def wml(values) -> pd.Series:
    return pd.Series(values, index=pd.bdate_range("2020-01-01", periods=len(values)))


# ------------------------------------------------------------------------- E8


@settings(max_examples=30, deadline=None)
@given(st.integers(130, 399), st.floats(-0.3, 0.3))
def test_e8_1_future_returns_never_change_past_weights(cut, shock):
    values = np.random.default_rng(3).normal(0, 0.01, 400)
    full = managed_weights(wml(values), 0.12, 126, 2.0)
    values[cut:] = shock
    changed = managed_weights(wml(values), 0.12, 126, 2.0)
    pd.testing.assert_series_equal(full.iloc[: cut + 1], changed.iloc[: cut + 1])


def test_e8_2_weight_of_a_constant_series():
    steady = managed_weights(wml([0.01] * 300), 0.12, 126, 2.0)
    assert steady.iloc[-1] == pytest.approx(0.12 / (0.01 * 252**0.5))
    assert managed_weights(wml([0.0001] * 300), 0.12, 126, 2.0).iloc[-1] == 2


def test_e8_3_double_costs_take_exactly_twice():
    values = wml(np.random.default_rng(1).normal(0, 0.01, 400))
    weight = managed_weights(values, 0.12, 126, 2.0)
    free, once, twice = (net_returns(values, weight, 0.002, 0.4, 0.02, s) for s in (0, 1, 2))
    np.testing.assert_allclose(free - twice, 2 * (free - once))
    assert (free - once).sum() > 0


# ------------------------------------------------------------------------- E9


def test_e9_2_dsr_with_one_trial_is_the_probabilistic_sharpe():
    returns = np.random.default_rng(5).normal(0.002, 0.02, 800)
    sharpe = returns.mean() / returns.std(ddof=1)
    # Quase normal: a fórmula se aproxima de Phi(SR * raiz(n - 1)).
    assert deflated_sharpe(returns, [sharpe]) == pytest.approx(
        norm.cdf(sharpe * 799**0.5), abs=0.01
    )
    two = deflated_sharpe(returns, [sharpe, 0.0])
    many = deflated_sharpe(returns, [sharpe, 0.0, -0.05, 0.1, 0.02])
    assert many < two < deflated_sharpe(returns, [sharpe])


def test_e9_3_decision_has_one_answer_for_every_combination():
    states = ("passou", "falhou", "pendente", "nao_se_aplica")
    results = set()
    for combination in itertools.product(states, repeat=len(GATES)):
        gates = dict(zip(GATES, combination, strict=True))
        results.add(decide(gates, "coerente", False))
    assert results == {"descartado", "em_validacao", "aprovado_em_acompanhamento"}
    good = dict.fromkeys(GATES, "passou")
    assert decide(good | {"termos": "falhou", "robustez": "falhou"}, "coerente", True) == (
        "descartado"
    )
    assert decide(good | {"robustez": "falhou"}, "coerente", True) == "contexto"
    assert decide(good, "contrariado", False) == "contrariado"
    with pytest.raises(ValueError):
        decide({"dados": "passou"}, "coerente", False)


def approved(config, factors, rule) -> bool:
    chosen = config.model_copy(update={"regra": rule})
    measures = study(factors, chosen, []).measures
    gates = evaluate_gates(
        chosen,
        measures,
        measures,
        history_allowed=True,
        weights_ok=True,
        reproduced=True,
        terms_ok=True,
        family_was_open=False,
        bulletins=8,
    )
    states = {name: gate.state for name, gate in gates.items()}
    return decide(states, "poucos_dados", False) == "aprovado_em_acompanhamento"


def test_e9_4_pure_noise_is_never_approved_by_the_strict_rule(config):
    assert not any(approved(config, fake_factors(25, 0.0, seed), "rigida") for seed in SEEDS)


def test_e9_5_strong_signal_is_approved_by_both_rules(config):
    for seed in SEEDS:
        factors = fake_factors(25, 1.5, seed)
        assert approved(config, factors, "rigida") and approved(config, factors, "moderada"), seed


def test_weekly_returns_are_compounded_inside_the_iso_week():
    days = pd.DatetimeIndex(["2026-12-31", "2027-01-01", "2027-01-04"])
    table = weekly(pd.Series([0.1, 0.1, 0.5], index=days))
    assert table.round(6).to_dict() == {
        pd.Timestamp("2026-12-28"): 0.21,
        pd.Timestamp("2027-01-04"): 0.5,
    }


def test_best_block_is_removed():
    values = pd.Series(np.zeros(200))
    values[60:112] = 1.0
    left = without_best_block(values)
    assert len(left) == 148 and left.sum() == 0


def test_measures_are_complete(config):
    m = study(fake_factors(10, 0.5), config, []).measures
    assert len(m["subperiodos"]) == 6 and set(m["exposicoes"]) == set(config.controles)
    assert "WML" not in m["exposicoes"]  # controlar momentum por momentum anularia o teste
    assert m["maior_queda"] <= 0 < m["custo_anual"] and m["giro_anual"] > 0
    assert m["ganho_custos_dobrados"] < m["ganho_anual"]


def test_gate_finds_weights_that_look_ahead(config, monkeypatch):
    series = fake_factors(3)["WML"]
    assert weights_ignore_the_future(series, config)
    cheating = lambda w, *rest: managed_weights(w, *rest).shift(-30)  # noqa: E731
    monkeypatch.setattr("gii.validation.gates.managed_weights", cheating)
    assert not weights_ignore_the_future(series, config)


# ------------------------------------------------------------------------ E13


def registered(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 15, tzinfo=UTC)


def test_e13_1_only_weeks_after_the_registration_and_captured_later(config):
    factors = fake_factors(3)
    betas = dict.fromkeys(config.controles, 0.0)
    day = factors.index[-60].date()  # registro no meio de uma semana
    later = pd.Series(pd.Timestamp("2099-01-01"), index=factors.index)
    weeks = new_weeks(factors, later, betas, registered(day), config)
    monday = pd.Timestamp(day + timedelta(days=7 - day.weekday()))
    assert weeks.index[0] == monday and 10 <= len(weeks) <= 12
    seen = later.copy()  # as três primeiras semanas novas já estavam capturadas no registro
    seen[seen.index < monday + pd.Timedelta(days=21)] = pd.Timestamp("2001-01-01")
    fewer = new_weeks(factors, seen, betas, registered(day), config)
    assert fewer.index[0] == monday + pd.Timedelta(days=21)


def test_e13_2_needs_twenty_six_weeks(config):
    history = np.random.default_rng(2).normal(0.001, 0.02, 1000)
    assert judge(history, history[:25], config).state == "poucos_dados"
    assert judge(history, np.full(26, 0.001), config).state == "coerente"


def test_e13_3_strong_fall_contradicts(config):
    history = np.random.default_rng(2).normal(0.001, 0.02, 1000)
    found = judge(history, np.full(26, -0.03), config)
    assert found.state == "contrariado" and found.mean < found.bound


def test_e13_4_same_seed_same_bound():
    history = np.random.default_rng(2).normal(0.001, 0.02, 500)
    assert lower_bound(history, 26) == lower_bound(history, 26)
    assert lower_bound(history, 26) != lower_bound(history, 26, seed=1)
