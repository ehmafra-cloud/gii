from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from gii.core.text import number, signed
from gii.report.bulletin import twelve_months
from gii.report.svg import line_chart
from gii.report.weeks import closed_weeks, next_week, parse_week, previous_week, week_cutoff


def test_week_cutoff():
    expected = datetime(2027, 1, 25, 2, 59, 59, 999999, tzinfo=UTC)
    assert week_cutoff(2027, 3) == expected
    assert week_cutoff(2026, 53) == datetime(2027, 1, 4, 2, 59, 59, 999999, tzinfo=UTC)
    assert next_week((2026, 53)) == (2027, 1) and previous_week((2027, 1)) == (2026, 53)
    assert parse_week("2026-S53") == (2026, 53)
    for wrong in ("2027-S53", "2027-3", "2027-S00", "x"):
        assert parse_week(wrong) is None


def test_closed_and_lost_weeks():
    first = datetime(2027, 1, 6, 12, tzinfo=UTC)  # semana 1
    checks = [first, first + timedelta(days=21)]  # semana 4
    done, lost = closed_weeks(checks, first + timedelta(days=22))
    assert (done, lost) == ([(2027, 1)], [(2027, 2), (2027, 3)])
    done, lost = closed_weeks(checks, week_cutoff(2027, 4) + timedelta(microseconds=1))
    assert (done, lost) == ([(2027, 1), (2027, 4)], [(2027, 2), (2027, 3)])
    assert closed_weeks([], first) == ([], [])


@pytest.mark.parametrize(
    ("value", "text"),
    [(1234.5, "1.234,50"), (0.054266, "0,054266"), (0.05, "0,05"), (-3, "-3,00"), (0, "0,00")],
)
def test_numbers(value, text):
    assert number(value) == text


def test_signed_numbers():
    assert (signed(0.5), signed(-0.25), signed(0)) == ("+0,50", "-0,25", "0,00")
    assert (signed(0.02), signed(-0.001), signed(0.0004, 6)) == ("+0,02", "0,00", "+0,000400")


def monthly(values, start="2026-01-01") -> pd.DataFrame:
    days = pd.date_range(start, periods=len(values), freq="MS")
    captures = [f"c{n}" for n in range(len(values))]
    return pd.DataFrame({"valid_start": days, "value": values, "capture_id": captures})


def test_twelve_months_is_compounded_and_never_guessed():
    data = monthly([1.0] * 13)
    now = datetime(2027, 6, 1, tzinfo=UTC)
    found = twelve_months(data, now)
    assert [round(v, 6) for _, v, _ in found] == [round((1.01**12 - 1) * 100, 6)] * 2
    assert found[0][0] == date(2026, 12, 1) and len(found[0][2]) == 12
    assert twelve_months(data.drop(index=5), now) == []
    assert twelve_months(data, datetime(2026, 11, 20, tzinfo=UTC)) == []


def test_chart_is_stable_and_described():
    points = [(date(2027, 1, d), v) for d, v in ((1, 5.0), (2, 5.5), (3, 5.25))]
    chart = line_chart("Dólar <teste>", "R$", points)
    assert chart == line_chart("Dólar <teste>", "R$", points)
    assert "Dólar &lt;teste&gt;, em R$: de 5,00 em 01/01/2027 a 5,25" in chart
    assert "nan" not in line_chart("x", "y", [(date(2027, 1, 1), 0.0), (date(2027, 1, 2), 0.0)])
    assert line_chart("x", "y", points[:1]) == ""
