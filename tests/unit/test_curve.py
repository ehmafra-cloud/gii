"""Curva de juros aproximada."""

from datetime import date

import pandas as pd
import pytest

from gii.calc.curve_br import LABEL, curve_points, curve_table, implied_inflation, interpolate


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
