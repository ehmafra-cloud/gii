"""N45: limites de tempo da seção 18, com dados sintéticos e folga de 2 vezes no CI."""

import time

import numpy as np
import pandas as pd
import pytest
from market import b3_row as line
from market import save_b3
from stocks import raw_prices
from world import build

from gii.companies.features import Companies, Cross
from gii.core.config import load_config
from gii.macro.bvar import choose_tightness, posterior, simulate
from gii.markets.regimes import fit_hmm, fit_jump, risk_features
from gii.prices.b3 import read_b3_year
from gii.prices.market import build_market
from gii.scenarios.pooling import cluster_paths
from gii.strategies.stocks import Backtest

pytestmark = pytest.mark.integration
SLACK = 2


@pytest.fixture
def limit():
    """Confere o tempo do bloco contra o limite, em segundos, com a folga."""
    from contextlib import contextmanager

    @contextmanager
    def check(seconds: float):
        start = time.perf_counter()
        yield
        spent = time.perf_counter() - start
        assert spent <= SLACK * seconds, f"levou {spent:.1f} s; o limite é {SLACK * seconds:.0f} s"

    return check


def test_n45_one_year_of_the_exchange(tmp_path, limit):
    rows = [line(f"AB{n % 9000:04d}", day=f"2026{1 + n % 12:02d}15") for n in range(200_000)]
    path = save_b3(tmp_path, 2026, rows)
    with limit(4):  # um doze avos de um arquivo real de 2,4 milhões de linhas: 40 s
        assert len(read_b3_year(path)) == 200_000


def test_n45_regimes_scenarios_and_joint_model(limit):
    rng = np.random.default_rng(0)
    returns = rng.normal(0, 0.01, 6500) * np.where(np.arange(6500) % 900 < 150, 2.5, 1.0)
    with limit(90):
        fit_hmm(returns)
        z = risk_features(returns)[60:]
        fit_jump((z - z.mean(0)) / z.std(0), 50.0)
    y = np.cumsum(rng.normal(0, 0.3, (300, 11)), axis=0)
    with limit(20):
        b, sigma, _ = posterior(y, 6, choose_tightness(y, 6))
        paths = simulate(y, b, sigma, 6, 24, draws=5000)
    with limit(60):
        cluster_paths(paths[:, ::3, :8] / paths.std())


def test_n45_twelve_years_of_strategies(root, limit):
    config = load_config(root)
    data = raw_prices(years=12, stocks=200, funds=0)
    with limit(60):
        cross = Cross(build_market(data), Companies(), None)
        test = Backtest(cross, config.costs)
        for strategy in config.strategies.estrategias:
            if strategy.tipo == "acoes":
                test.walk(strategy.sinal, strategy)
    assert len(test.rows) > 120


def test_n45_whole_package(ready, limit):
    with limit(120):  # com 40 meses de teste; com 180, cerca de duas vezes mais
        folder = build(ready)
    assert pd.read_csv(folder / "dados/fatos.csv").shape[0] > 4000
