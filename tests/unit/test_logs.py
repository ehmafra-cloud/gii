import json
import logging
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from gii.core.clock import Clock, FixedClock
from gii.core.logs import FIELDS, log_event, recent_errors, start_logging, stop_logging
from gii.core.redact import redact

LINES = 200


# Programa à parte: cada processo avisa que está pronto e espera a largada para gravar junto.
WRITER = f"""
import logging, sys
from pathlib import Path
from gii.core.clock import Clock
from gii.core.logs import log_event, start_logging, stop_logging
start_logging(Path(sys.argv[1]), "comando", Clock())
print("pronto", flush=True)
sys.stdin.readline()
for number in range({LINES}):
    log_event(logging.INFO, f"linha {{number}}")
stop_logging()
"""


def test_two_processes_write_two_complete_files(root):
    command = [sys.executable, "-c", WRITER, str(root)]
    pipe = subprocess.PIPE
    workers = [subprocess.Popen(command, stdin=pipe, stdout=pipe, text=True) for _ in range(2)]
    for worker in workers:
        assert worker.stdout.readline().strip() == "pronto"
    for worker in workers:
        worker.stdin.write("ja\n")
        worker.stdin.flush()
    for worker in workers:
        worker.communicate(timeout=60)
        assert worker.returncode == 0
    files = sorted((root / "logs").glob("*.jsonl"))
    assert len(files) == 2
    for path in files:
        entries = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
        assert [entry["event"] for entry in entries] == [f"linha {n}" for n in range(LINES)]
        assert len({entry["run_id"] for entry in entries}) == 1


def test_entry_has_every_field_and_hides_keys(root):
    secret = 'abc"def/123'  # aspas mudam de forma no JSON
    session = start_logging(root, "comando", Clock(), (secret,))
    try:
        raise RuntimeError(f"falhou com {secret}")
    except RuntimeError as exc:
        url = f"https://x.br/a?token={secret}"
        log_event(logging.ERROR, f"erro {secret}", exc, url=url, http_status=500)
    stop_logging()
    text = session.path.read_text("utf-8") + session.path.with_suffix(".log").read_text("utf-8")
    assert "def/123" not in text
    entry = json.loads(session.path.read_text("utf-8"))
    assert set(entry) == {"at", "level", "run_id", "event", *FIELDS}
    assert entry["error_type"] == "RuntimeError" and entry["http_status"] == 500
    assert "Traceback" in entry["traceback"]


def test_repeating_start_does_not_duplicate_lines_and_adds_new_keys(root):
    session = start_logging(root, "interface", Clock())
    assert start_logging(root, "interface", Clock(), ("chave-nova",)) is session
    log_event(logging.WARNING, "usando chave-nova")
    lines = session.path.read_text("utf-8").splitlines()
    assert len(lines) == 1 and "chave-nova" not in lines[0]


def test_libraries_only_log_warnings(root):
    session = start_logging(root, "comando", Clock())
    logging.getLogger("httpx").info("GET https://x.br/?token=abc")
    logging.getLogger("outra").warning("aviso")
    assert [json.loads(x)["event"] for x in session.path.read_text("utf-8").splitlines()] == [
        "aviso"
    ]


def test_only_old_log_files_are_removed(root):
    folder = root / "logs"
    folder.mkdir()
    old = folder / "2026-09-01_comando_1.jsonl"
    limit = folder / "2026-10-01_comando_1.log"  # 90 dias exatos
    mine = folder / "2020-01-01_minhas_notas.txt"
    for path in (old, limit, mine):
        path.touch()
    start_logging(root, "comando", FixedClock(datetime(2026, 12, 30, 12, tzinfo=UTC)))
    assert not old.exists() and limit.exists() and mine.exists()


def test_recent_errors_come_newest_first_and_count_broken_lines(root):
    assert recent_errors(root).errors == []
    folder = root / "logs"
    folder.mkdir()
    for pid, day in ((1, "02"), (2, "03"), (3, "01")):
        entry = {"at": f"2027-01-{day}T00:00:00+00:00", "level": "ERROR", "event": day}
        (folder / f"2027-01-{day}_comando_{pid}.jsonl").write_text(json.dumps(entry) + "\n{meia")
    history = recent_errors(root, limit=2)
    assert [error["event"] for error in history.errors] == ["03", "02"]
    assert history.unreadable == 3


def test_unknown_log_field_is_refused():
    with pytest.raises(ValueError):
        log_event(logging.INFO, "x", fonte="bcb")


def test_redact_hides_keys_and_query_parameters():
    text = redact("https://x/?a=1&api_key=zzz&b=2 longa-chave-1 longa-chave", ("longa-chave",))
    assert text == "https://x/?a=1&api_key=***&b=2 ***-1 ***"
