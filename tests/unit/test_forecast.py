"""Previsões em tempo simulado: réguas, faixas e o canário de vazamento (N21, N26, N28)."""

from dataclasses import dataclass, field
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fixtures import at

from gii.core.config import Target
from gii.forecast.bands import adaptive_half_width
from gii.forecast.engine import Forecaster, combination_weights, diebold_mariano, walk_combination
from gii.forecast.history import History, Monthly, Surveys, next_monday
from gii.forecast.targets import shift_back
from gii.macro import direct

TODAY = pd.Timestamp("2026-12-15")
MONTHS = pd.date_range("2002-01-31", "2026-11-30", freq="ME")


@dataclass
class FakePanel:
    items: dict = field(default_factory=dict)
    known_at: object = at(2026, 12, 15, 15)


def history(**series) -> History:
    """Séries mensais que não passam pelo banco: {nome: (valores, atraso em dias)}."""
    found = {}
    panel = FakePanel()
    for name, (values, lag) in series.items():
        data = pd.Series(values, index=MONTHS)
        found[name] = Monthly(data, data.index + pd.Timedelta(days=lag))
        panel.items[name] = SimpleNamespace(spec=SimpleNamespace(freq="mensal", historico="pseudo"))
    return History(panel, None, TODAY.day, extra=found)


def target(**changes) -> Target:
    base = {"id": "alvo", "nome": "x", "indicador": "alvo", "horizontes": [1], "regua": "ultimo"}
    return Target(**(base | changes))


def test_n21_survey_counts_from_the_next_monday():
    friday, monday = pd.Timestamp("2026-12-11"), pd.Timestamp("2026-12-14")
    assert next_monday(friday) == monday and next_monday(monday) == pd.Timestamp("2026-12-21")
    table = Surveys(pd.DatetimeIndex([next_monday(friday)]), ["2027"], np.array([[4.1]]))
    assert table.row(pd.Timestamp("2026-12-13")) == {}
    assert table.row(monday) == {"2027": 4.1}


@pytest.mark.parametrize("day", [1, 15, 28, 31])
def test_simulated_dates_stay_on_the_same_day_of_the_month(day):
    today = pd.Timestamp(2026, 12, day)
    dates = [shift_back(today, n, day) for n in range(1, 30)]
    assert all(d.day == min(day, d.days_in_month) for d in dates)
    assert shift_back(shift_back(today, 5, day), 7, day) == shift_back(today, 12, day)


def test_n26_bands_cover_what_they_promise():
    rng = np.random.default_rng(0)
    inside = []
    for _ in range(40):
        errors = rng.normal(0, 1, 400)
        half = adaptive_half_width(errors, warm=24)
        inside.append(np.abs(errors[24:]) <= half[24:-1])
    assert 0.78 <= np.mean(inside) <= 0.82


def test_n26_band_does_not_see_the_error_it_covers():
    rng = np.random.default_rng(1)
    errors = rng.normal(0, 1, 100)
    half = adaptive_half_width(errors, warm=24)
    changed = errors.copy()
    changed[60:] = 50.0
    assert adaptive_half_width(changed, warm=24)[:61] == pytest.approx(half[:61], nan_ok=True)


def test_combination_uses_only_older_errors():
    rng = np.random.default_rng(0)
    frame = pd.DataFrame(rng.normal(size=(80, 3)), columns=list("abc"))
    whole = walk_combination(frame)
    changed = frame.copy()
    changed.iloc[50:] = 9.0
    assert walk_combination(changed)[:50].equals(whole[:50])
    weights = combination_weights(np.column_stack([np.ones(60), 3 * np.ones(60)]))
    assert weights.tolist() == [1.0, 0.0]


def test_diebold_mariano_sees_a_real_gain_and_not_noise():
    rng = np.random.default_rng(0)
    good, bad = rng.normal(0, 1, 200), rng.normal(0, 1.6, 200)
    assert diebold_mariano(bad, good, 1) < 0.01 < 0.9 < diebold_mariano(good, bad, 1)
    assert diebold_mariano(good, good, 1) == 1.0


def leaky_world(lag_of_leak: int):
    """`isca` é o alvo do mês seguinte. Só o atraso diz se ela é futuro ou presente."""
    rng = np.random.default_rng(3)
    goal = rng.normal(0, 1, len(MONTHS))
    bait = np.append(goal[1:], 0.0)
    return history(alvo=(goal, 10), isca=(bait, lag_of_leak))


def test_n28_canary_future_data_gives_no_gain(monkeypatch):
    """Uma série igual ao alvo do mês seguinte, publicada só depois dele, não pode ajudar."""
    monkeypatch.setitem(direct.FEATURES, "alvo", (("isca", "n"),))
    aim = target(horizontes=[0])
    late = leaky_world(45)  # sai quando o alvo do mês seguinte já saiu
    found = Forecaster(late, TODAY, {"direta": direct.DirectModel(late).predict}).run(aim)[0]
    useful = Forecaster(late, TODAY, {}).run(aim)[0]
    # Contra a régua do último valor, a média já ganha: o que não pode é chegar perto do acerto.
    assert found.tests >= 36 and found.gain < 0.4 and useful.model == "regua"
    early = leaky_world(1)  # a mesma série, conhecida antes: aqui o ganho é enorme
    cheated = Forecaster(early, TODAY, {"direta": direct.DirectModel(early).predict}).run(aim)[0]
    assert cheated.gain > 0.6 and cheated.wins


def test_model_that_loses_stays_out():
    rng = np.random.default_rng(0)
    walk = history(alvo=(rng.normal(0, 1, len(MONTHS)).cumsum(), 5))

    def bad(h, t, day, goal):
        return 1000.0

    found = Forecaster(walk, TODAY, {"ruim": bad}).run(target())[0]
    assert not found.wins and found.p50 == pytest.approx(found.baseline) and found.gain <= 0
    assert found.p10 < found.p50 < found.p90 and 70 < 100 * found.covered < 90
