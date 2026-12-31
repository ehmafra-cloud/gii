"""Detecções, amplitude, divergência e curva de juros: testes da E10 e da E12."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from gii.calc.curve_br import LABEL, curve_points, curve_table, implied_inflation, interpolate
from gii.detect.breadth import weekly_breadth
from gii.detect.changes import detect_changes
from gii.detect.divergence import detect_divergence


def prices(returns, start="2025-01-01") -> pd.Series:
    index = pd.bdate_range(start, periods=len(returns) + 1)
    return pd.Series(100 * np.exp(np.concatenate([[0], np.cumsum(returns)])), index=index)


def calm(seed=1, n=300, size=0.01) -> np.ndarray:
    return np.clip(np.random.default_rng(seed).normal(0, size, n), -2 * size, 2 * size)


def test_e12_1_shock_is_found_and_calm_series_is_not():
    returns = calm()
    assert detect_changes("X", prices(returns)) == []
    returns[-1] = np.log(1.10)
    found = detect_changes("X", prices(returns))
    assert [d.kind for d in found] == ["variacao"] and "+10,00%" in found[0].text
    assert detect_changes("X", prices(returns[-100:])) == []  # histórico curto


def test_volatility_change_in_both_directions():
    louder, quieter = calm(), calm()
    louder[-20:] *= 6
    quieter[-20:] *= 0.1
    assert (
        "maior" in next(d for d in detect_changes("X", prices(louder)) if d.kind != "variacao").text
    )
    assert "menor" in detect_changes("X", prices(quieter))[0].text


def test_rates_use_percentage_points():
    rate = pd.Series(
        4 + np.cumsum(calm(size=0.05)), index=pd.bdate_range("2025-01-01", periods=300)
    )
    rate.iloc[-1] = rate.iloc[-2] + 0.6
    assert "+0,60 p.p." in detect_changes("Juros", rate, is_rate=True)[0].text


def test_breadth_counts_who_rose_in_the_week():
    up, down = prices([0.01] * 20), prices([-0.01] * 20)
    stale = prices([0.01] * 20, start="2024-01-01")
    found = weekly_breadth({"A": up, "B": down, "C": up, "D": stale})
    assert (found.rising, found.total) == (2, 3)
    assert weekly_breadth({}).share == 0


def test_divergence_discounts_the_market():
    market = calm(2)
    own = 1.2 * market + calm(3, size=0.003)
    market[-5:], own[-5:] = 0.02, 0.024  # subiu junto com o mercado
    assert detect_divergence("PETR4.SA", prices(own), prices(market)) == []
    own[-5:] = -0.02  # caiu enquanto o mercado subia
    found = detect_divergence("PETR4.SA", prices(own), prices(market))
    assert found[0].kind == "residuo" and "BOVA11.SA" in found[0].text


def test_e10_4_curve_with_three_bonds():
    today = date(2027, 1, 1)
    latest = pd.DataFrame(
        {
            "series_id": [
                f"tesouro_direto:tesouro-prefixado:{y}-01-01:taxa_compra"
                for y in (2029, 2031, 2035)
            ]
            + ["tesouro_direto:tesouro-prefixado:2028-01-01:taxa_compra"],
            "valid_start": pd.to_datetime(["2026-12-30"] * 3 + ["2026-12-01"]),
            "value": [12.0, 13.0, 14.0, 99.0],
        }
    )
    points = curve_points(latest, today)
    assert [round(y) for y, _ in points] == [2, 4, 8]  # o de cotação antiga fica fora
    assert interpolate(points, 3) == pytest.approx(12.5, abs=0.01)
    assert interpolate(points, 6) == pytest.approx(13.5, abs=0.01)
    assert interpolate(points, 1) is None and interpolate(points, 10) is None
    rows = curve_table(points, [(2.0, 6.0), (8.0, 6.0)])
    assert [r["anos"] for r in rows] == [2, 3, 4, 5, 7]
    assert implied_inflation(12.36, 6.0) == pytest.approx(6.0)
    assert "não é a ETTJ" in LABEL
