"""As réguas: previsões simples que qualquer modelo precisa vencer."""

import numpy as np
import pandas as pd

from gii.core.config import Target
from gii.forecast.history import History
from gii.forecast.targets import measured

MEETING_MONTHS = {1: 1, 2: 3, 3: 4, 4: 6, 5: 8, 6: 9, 7: 11, 8: 12}  # mês aproximado de cada Copom
SHRINK = 0.5  # a média histórica da bolsa é incerta: usa metade dela


def predict(history: History, target: Target, day: pd.Timestamp, goal: pd.Timestamp) -> float:
    """Previsão da régua feita em `day` para o mês `goal`. NaN se não houver base."""
    data = history.monthly(target.indicador)
    if data is None:
        return np.nan
    known = data.at(day)
    if known.empty:
        return np.nan
    if target.medida == "variacao":
        return _drift(known, goal) if target.regua == "media" else 0.0
    known = measured(known, target.medida)
    if known.empty:
        return np.nan
    if goal <= known.index[-1]:
        return float(known.iloc[-1])
    if target.regua == "focus_mensal":
        return _monthly_survey(history, day, goal)
    if target.regua == "focus_ipca":
        return year_inflation(history, day, goal)
    if target.regua == "focus_selic":
        return policy_path(history, day, goal, float(known.iloc[-1]))
    if target.regua == "curva_eua":
        return _forward_rate(history, day, goal)
    if target.regua == "autorregressao":
        return autoregression(known, goal)
    return float(known.iloc[-1])


def _drift(known: pd.Series, goal: pd.Timestamp) -> float:
    months = months_between(known.index[-1], goal)
    monthly = np.log(known).diff().dropna()
    if len(monthly) < 36 or months < 1:
        return 0.0
    return float(100 * (np.exp(SHRINK * monthly.mean() * months) - 1))


def months_between(start: pd.Timestamp, end: pd.Timestamp) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def _monthly_survey(history: History, day: pd.Timestamp, goal: pd.Timestamp) -> float:
    surveys = history.surveys("ipca", "m")
    row = surveys.row(day) if surveys else {}
    return row.get(f"{goal:%Y-%m}", _seasonal(history, day, goal))


def _seasonal(history: History, day: pd.Timestamp, goal: pd.Timestamp) -> float:
    """Sem pesquisa para o mês: mediana do mesmo mês nos últimos cinco anos."""
    data = history.monthly("br_ipca")
    known = data.at(day) if data else pd.Series(dtype="float64")
    same = known[known.index.month == goal.month].tail(5) if len(known) else known
    return float(same.median()) if len(same) >= 3 else np.nan


def year_inflation(history: History, day: pd.Timestamp, goal: pd.Timestamp) -> float:
    """IPCA em 12 meses no mês `goal`: meses conhecidos mais as expectativas de cada mês."""
    data = history.monthly("br_ipca")
    if data is None:
        return np.nan
    known, surveys = data.at(day), history.surveys("ipca", "m")
    row = surveys.row(day) if surveys else {}
    growth = 1.0
    if len(known) == 0:
        return np.nan
    last, values = known.index[-1], known.to_numpy()
    for back in range(11, -1, -1):
        number = goal.year * 12 + goal.month - 1 - back
        year, month = number // 12, number % 12 + 1
        age = (last.year - year) * 12 + last.month - month
        if 0 <= age < len(values):
            growth *= 1 + values[-1 - age] / 100
        elif (value := row.get(f"{year}-{month:02d}")) is not None:
            growth *= 1 + value / 100
        else:
            return _between_years(history, "ipca", day, goal, _last_year_inflation(known))
    return 100 * (growth - 1)


def _last_year_inflation(known: pd.Series) -> float:
    if len(known) < 12:
        return np.nan
    return float(100 * (np.prod(1 + known.tail(12) / 100) - 1))


def _between_years(
    history: History, indicator: str, day: pd.Timestamp, goal: pd.Timestamp, now: float
) -> float:
    """Reta entre o valor de hoje e as expectativas para o fim de cada ano."""
    surveys = history.surveys(indicator, "")
    row = surveys.row(day) if surveys else {}
    points = [(0.0, now)] if np.isfinite(now) else []
    for year, value in sorted(row.items()):
        if len(year) == 4 and int(year) >= day.year:
            points.append(((int(year) - day.year) * 12 + 12 - day.month, value))
    if len(points) < 2:
        return np.nan
    x, y = zip(*sorted(points), strict=True)
    return float(np.interp(months_between(day, goal), x, y))


def policy_path(history: History, day: pd.Timestamp, goal: pd.Timestamp, now: float) -> float:
    """Selic no mês `goal`, pela pesquisa por reunião. Além dela, pela pesquisa por ano."""
    surveys = history.surveys("selic", "r")
    row = surveys.row(day) if surveys else {}
    points = []
    for name, value in row.items():
        year, _, meeting = name.partition("-r")
        if not meeting.isdigit() or int(meeting) not in MEETING_MONTHS:
            continue
        month = pd.Timestamp(int(year), MEETING_MONTHS[int(meeting)], 1) + pd.offsets.MonthEnd(0)
        if month >= day:
            points.append((month, value))
    before = [value for month, value in sorted(points) if month <= goal]
    if points and max(month for month, _ in points) >= goal:
        return float(before[-1]) if before else now
    return _between_years(history, "selic", day, goal, now)


def _forward_rate(history: History, day: pd.Timestamp, goal: pd.Timestamp) -> float:
    """Juro de 3 meses embutido na curva para o mês `goal`."""
    points = []
    for name, years in (("us_juro_3m", 0.25), ("us_juro_1a", 1), ("us_juro_2a", 2)):
        data = history.monthly(name)
        known = data.at(day) if data else pd.Series(dtype="float64")
        if len(known):
            points.append((years, float(known.iloc[-1])))
    ten = history.monthly("us_juro_10a")
    if ten is not None and len(ten.at(day)):
        points.append((10, float(ten.at(day).iloc[-1])))
    if len(points) < 3:
        return points[0][1] if points else np.nan
    x, y = zip(*points, strict=True)
    start = max(months_between(day, goal), 0) / 12
    near, far = max(start, 0.25), start + 0.25
    if start < 0.25:
        return float(y[0])
    low, high = np.interp(near, x, y), np.interp(far, x, y)
    return float((high * far - low * near) / (far - near))


def autoregression(
    known: pd.Series, goal: pd.Timestamp, lags: tuple[int, ...] = (0, 1, 3)
) -> float:
    """Regressão direta do valor no prazo contra os últimos valores. Trimestre anda de 3 em 3."""
    quarterly = len(known) > 1 and months_between(known.index[-2], known.index[-1]) == 3
    step = max(months_between(known.index[-1], goal) // (3 if quarterly else 1), 1)
    values = known.to_numpy("float64")
    first = max(lags)
    rows = len(values) - step - first
    if rows < 24:
        return float(values[-1])
    x = np.column_stack(
        [np.ones(rows)] + [values[first - lag : first - lag + rows] for lag in lags]
    )
    y = values[first + step :]
    keep = np.abs(y - np.median(y)) <= 8 * 1.4826 * np.median(np.abs(y - np.median(y))) + 1e-9
    beta, *_ = np.linalg.lstsq(x[keep], y[keep], rcond=None)
    last = np.array([1.0, *(values[-1 - lag] for lag in lags)])
    guess = float(last @ beta)
    low, high = values.min(), values.max()
    return float(np.clip(guess, low - 0.2 * (high - low), high + 0.2 * (high - low)))
