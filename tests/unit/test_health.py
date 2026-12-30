from datetime import UTC, datetime, timedelta

import pytest

from gii.report.health import executions, source_health

NOW = datetime(2027, 2, 1, 12, tzinfo=UTC)


def attempt(days_ago: float, outcome: str, run: str) -> dict:
    at = (NOW - timedelta(days=days_ago)).isoformat()
    return {"at": at, "run_id": run, "source_id": "x", "resource": "r", "outcome": outcome}


@pytest.mark.parametrize(("frequency", "limit"), [("diaria", 4), ("semanal", 10), ("mensal", 40)])
def test_late_after_the_limit(frequency, limit):
    on_time = source_health([attempt(limit, "unchanged", "a")], "x", frequency, NOW)
    late = source_health([attempt(limit + 0.01, "unchanged", "a")], "x", frequency, NOW)
    assert (on_time.late, late.late) == (False, True)


def test_news_checks_and_failures_in_a_row():
    records = [
        attempt(5, "new", "a"),
        attempt(4, "failed", "b"),
        attempt(3, "unchanged", "c"),
        attempt(2, "unchanged", "d"),
        attempt(2, "failed", "d"),
        attempt(1, "failed", "e"),
        attempt(0, "failed", "e"),
        attempt(-1, "new", "futuro"),
    ]
    health = source_health(records, "x", "diaria", NOW)
    assert health.last_news == NOW - timedelta(days=5)
    assert health.last_check == NOW - timedelta(days=2)
    assert health.failures_in_a_row == 2  # execuções d e e, não três tentativas
    before = source_health(records, "x", "diaria", NOW - timedelta(days=2, hours=1))
    assert before.failures_in_a_row == 0
    assert source_health([], "x", "diaria", NOW).last_check is None


def test_start_without_end_is_interrupted():
    at = NOW.isoformat()
    records = [
        {"at": at, "run_id": "a", "event": "start", "kind": "update"},
        {"at": at, "run_id": "b", "event": "start", "kind": "update"},
        {"at": at, "run_id": "b", "event": "end", "status": "ok"},
    ]
    assert {e.run_id: e.status for e in executions(records, NOW)} == {
        "a": "interrompida",
        "b": "ok",
    }
