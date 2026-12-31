"""Curva aproximada de juros, a partir do Tesouro Direto (E10)."""

from datetime import date

import pandas as pd

LABEL = "Curva aproximada do Tesouro Direto; não é a ETTJ da ANBIMA"
BONDS = {"prefixado": "tesouro-prefixado", "ipca": "tesouro-ipca+"}
MIN_YEARS = 0.1  # título quase vencido tem taxa sem sentido


def curve_points(latest: pd.DataFrame, today: date) -> list[tuple[float, float]]:
    """(anos até o vencimento, taxa) dos títulos cotados na data-base mais recente."""
    if latest.empty:
        return []
    quoted = latest[latest["valid_start"] == latest["valid_start"].max()]
    points = []
    for row in quoted.itertuples():
        years = (date.fromisoformat(row.series_id.split(":")[2]) - today).days / 365.25
        if years >= MIN_YEARS:
            points.append((years, float(row.value)))
    return sorted(points)


def interpolate(points: list[tuple[float, float]], years: float) -> float | None:
    """Reta entre os dois vencimentos vizinhos. Fora do intervalo não há estimativa."""
    for (left, low), (right, high) in zip(points, points[1:], strict=False):
        if left <= years <= right:
            return low + (high - low) * (years - left) / (right - left)
    return None


def implied_inflation(nominal: float, real: float) -> float:
    """Inflação que iguala os dois títulos, em % ao ano. Inclui prêmio de risco."""
    return ((1 + nominal / 100) / (1 + real / 100) - 1) * 100


def curve_table(nominal, real, years=(1, 2, 3, 4, 5, 7, 10, 15, 20, 30)) -> list[dict]:
    rows = []
    for year in years:
        fixed, indexed = interpolate(nominal, year), interpolate(real, year)
        if fixed is None and indexed is None:
            continue
        both = fixed is not None and indexed is not None
        implied = implied_inflation(fixed, indexed) if both else None
        rows.append({"anos": year, "prefixado": fixed, "ipca": indexed, "implicita": implied})
    return rows
