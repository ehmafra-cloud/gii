"""N09: as medidas contra uma segunda implementação, em Python puro."""

import math
import statistics

import numpy as np
import pandas as pd
import pytest

from gii.features.cycles import deseasonalize, hamilton_cycle, last_turn
from gii.features.scales import align_last, scale_code, scale_measures

SCALES = {"1m": 1, "3m": 3, "12m": 12}


def plain_spread(values: list[float]) -> float:
    middle = statistics.median(values)
    robust = 1.4826 * statistics.median([abs(v - middle) for v in values])
    chosen = robust if robust > 1e-12 else statistics.pstdev(values)
    return chosen if chosen > 1e-12 else math.nan


def clamp(value: float) -> float:
    return value if math.isnan(value) else max(-8.0, min(8.0, value))


def plain_measures(series: list[float], least: int) -> dict[str, float]:
    """A mesma conta, uma série de cada vez, sem numpy."""
    known = [v for v in series if not math.isnan(v)]
    found = {}
    for name, step in SCALES.items():
        pairs = zip(series[step:], series[:-step], strict=True)
        changes = [a - b for a, b in pairs if not math.isnan(a) and not math.isnan(b)]
        last = series[-1] - series[-1 - step]
        found[f"d_{name}"] = last
        if len(changes) < least or math.isnan(last):
            found[f"m_{name}"] = found[f"bits_{name}"] = math.nan
            continue
        size = plain_spread(changes)
        found[f"m_{name}"] = clamp(last / size)
        rarer = sum(abs(c) >= abs(last) - 1e-12 for c in changes)
        found[f"bits_{name}"] = -math.log2(rarer / len(changes))
    middle = statistics.median(known)
    found["z"] = clamp((series[-1] - middle) / plain_spread(known))
    found["pct"] = 100 * sum(v <= series[-1] for v in known) / len(known)
    return found


def cases() -> dict[str, list[float]]:
    rng = np.random.default_rng(3)
    walk = np.cumsum(rng.normal(0, 1, 180))
    holes = walk.copy()
    holes[[20, 21, 50, 90]] = np.nan
    return {
        "aleatória": list(rng.normal(0, 1, 180)),
        "caminho": list(walk),
        "constante": [7.0] * 180,
        "juro fixado": list(np.repeat([10.0, 10.5, 11.0, 10.75], 45)),
        "com buracos": list(holes),
        "curta": list(walk[:30]),
    }


@pytest.mark.parametrize("name", list(cases()))
def test_measures_match_the_plain_version(name):
    series = cases()[name]
    matrix = np.array(series, dtype=float)[:, None]
    got = {k: float(v[0]) for k, v in scale_measures(matrix, SCALES, 36).items()}
    expected = plain_measures(series, 36)
    if name == "curta":  # sem história, nada além da variação
        expected["z"] = expected["pct"] = math.nan
    for key, value in expected.items():
        assert got[key] == pytest.approx(value, nan_ok=True, abs=1e-9), key


def test_reference_cases_of_the_specification():
    rng, size = np.random.default_rng(0), 300
    x = np.cumsum(rng.normal(0, 1, (size, 4)), 0)
    x[:, 2] = np.repeat([10.0, 10.5, 11.0, 10.75], 75)
    x[:, 3] = 7.0
    x[250:, 1] = np.nan
    a = align_last(x)
    assert a[-1, 1] == x[249, 1] and np.isnan(a[0, 1]) and np.isfinite(a[50, 1])
    r = scale_measures(a, {"1m": 1, "12m": 12, "10a": 400}, 36)
    assert "d_10a" not in r and r["d_12m"][0] == pytest.approx(x[-1, 0] - x[-13, 0])
    assert np.isfinite(r["m_1m"][2]) and np.isnan(r["m_1m"][3]) and np.isnan(r["z"][3])
    big = a.copy()
    big[-1, 0] = big[-2, 0] + 50
    jump = scale_measures(big, {"1m": 1}, 36)
    assert jump["bits_1m"][0] == pytest.approx(np.log2(size - 1)) and jump["m_1m"][0] == 8
    future = np.vstack([a, a[-1] + 99])
    assert scale_measures(future[:-1], {"1m": 1}, 36)["z"][0] == r["z"][0]
    assert [scale_code(v) for v in (1, -1, 0.2, np.nan)] == ["+", "-", "0", "?"]


def test_pandemic_months_do_not_inflate_the_spread():
    rng = np.random.default_rng(1)
    calm = rng.normal(0, 1, 200).cumsum()
    shock = calm.copy()
    shock[100:106] += 60
    skip = np.zeros((200, 1), bool)
    skip[100:106] = True
    with_shock = scale_measures(shock[:, None], {"1m": 1}, 36, skip)
    clean = scale_measures(calm[:, None], {"1m": 1}, 36, skip)
    assert with_shock["m_1m"][0] == pytest.approx(clean["m_1m"][0])


def test_seasonal_cycle_and_turns():
    months = pd.date_range("2005-01-31", periods=240, freq="ME")
    season = np.tile(np.sin(np.arange(12) * np.pi / 6), 20)
    trend = np.linspace(100, 160, 240)
    clean = deseasonalize(pd.Series(trend + 5 * season, index=months), 12, log=False)
    assert np.abs(clean.to_numpy() - trend).max() < 0.5
    short = pd.Series(trend[:30], index=months[:30])
    assert deseasonalize(short, 12, log=True) is short
    wave = pd.Series(np.sin(np.arange(240) * 2 * np.pi / 60), index=months)
    kind, day = last_turn(wave)
    assert kind == "vale" and abs((day - months[225]).days) < 40
    assert last_turn(pd.Series(1.0, index=months)) is None
    assert abs(hamilton_cycle(trend)) < 1e-6 and math.isnan(hamilton_cycle(trend[:50]))
