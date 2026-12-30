import shutil
import subprocess
import sys
import threading
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest
from filelock import FileLock
from fixtures import at, known, read, save_sgs, save_tesouro, table
from helpers import accept, clock_at
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from typer.testing import CliRunner

import gii.data.normalize as normalize_module
from gii.cli import app
from gii.core.config import load_config
from gii.data.asof import current_row, first_known, list_vintages
from gii.data.db import DatabaseBusy, database_path, open_db
from gii.data.normalize import normalize, rebuild
from gii.data.vault import save_capture
from gii.sources.base import OBSERVATION_COLUMNS, SERIES_COLUMNS, ParsedCapture
from gii.sources.bcb import SgsConnector

pytestmark = pytest.mark.integration
IPCA = "bcb_sgs:433"
NOV = (date(2026, 11, 1), date(2026, 11, 30))


# ------------------------------------------------- propriedades: T1, T2, T4, T5 e T7


class FreeConnector:
    """Lê linhas 'início,fim,valor' com períodos de qualquer tamanho."""

    parser_version = 1

    def __init__(self, source) -> None:
        self.source_id = source.id

    def parse(self, meta, content):
        rows = [line.split(",") for line in content.decode().split()]
        frame = pd.DataFrame(rows, columns=["a", "b", "value"])
        base = pd.Timestamp("2026-01-01")
        return ParsedCapture(
            scope="bcb_sgs:1",
            covers=None,
            series=pd.DataFrame([("bcb_sgs:1", "x", "x", None, "diaria")], columns=SERIES_COLUMNS),
            observations=pd.DataFrame(
                {
                    "series_id": "bcb_sgs:1",
                    "valid_start": base + pd.to_timedelta(frame["a"].astype(int), unit="D"),
                    "valid_end": base + pd.to_timedelta(frame["b"].astype(int), unit="D"),
                    "value": frame["value"].astype(float),
                    "published_at": pd.NaT,
                }
            )[OBSERVATION_COLUMNS],
        )


FREE = {"bcb_sgs": FreeConnector}
periods = st.tuples(st.integers(0, 2), st.integers(0, 2)).map(lambda p: (p[0], p[0] + p[1]))
captures = st.lists(
    st.dictionaries(periods, st.integers(0, 3), min_size=1, max_size=5), min_size=1, max_size=6
)


def simple_answer(history, cut: int) -> dict:
    """Segunda implementação, em Python puro: a última captura até `cut` vence, por período."""
    answer = {}
    for position, capture in enumerate(history):
        if position <= cut:
            answer.update(capture)
    base = date(2026, 1, 1)
    return {
        (base + timedelta(days=a), base + timedelta(days=b)): float(v)
        for (a, b), v in answer.items()
    }


@settings(
    max_examples=20, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(history=captures)
def test_time_travel_matches_the_simple_implementation(root, history):
    shutil.rmtree(root / "dados", ignore_errors=True)
    start = at(2027, 1, 1)
    catalog = load_config(root).sources
    answers = {}
    for position, capture in enumerate(history):
        text = "\n".join(f"{a},{b},{v}" for (a, b), v in capture.items())
        moment = start + timedelta(days=position)
        save_capture(root, "bcb_sgs", "r", "csv", text.encode(), moment, "https://x", "t")
        normalize(root, catalog, FREE)
        answers[position] = known(root, "bcb_sgs:1", moment)
    rows = table(root, "SELECT * FROM observations ORDER BY ALL")

    def check():
        for cut in range(len(history)):
            moment = start + timedelta(days=cut)
            assert known(root, "bcb_sgs:1", moment) == simple_answer(history, cut)  # T1 e T4
            assert known(root, "bcb_sgs:1", moment) == answers[cut]  # T2: o depois não muda o antes
        assert known(root, "bcb_sgs:1", start - timedelta(seconds=1)) == {}

    check()
    assert normalize(root, catalog, FREE).captures == 0  # T5
    assert table(root, "SELECT * FROM observations ORDER BY ALL") == rows
    database_path(root).unlink()  # T7
    rebuild(root, catalog, FREE)
    check()
    assert table(root, "SELECT * FROM observations ORDER BY ALL") == rows


# ------------------------------------------------------------- demais obrigatórios


def test_t3_source_corrects_and_goes_back(root):
    for day, value in ((1, "10"), (2, "99"), (3, "10")):
        save_sgs(root, at(2027, 1, day), [("01/11/2026", value)])
    read(root)
    assert [known(root, IPCA, at(2027, 1, d, 1))[NOV] for d in (1, 2, 3)] == [10, 99, 10]
    with open_db(database_path(root)) as con:
        assert list_vintages(con, IPCA, *NOV)["value"].tolist() == [10, 99, 10]


def test_t8_backup_loss_and_restore_give_the_same_answers(root, tmp_path_factory):
    folder = tmp_path_factory.mktemp("externo") / "copia"
    (root / ".env").write_text(f"GII_BACKUP_DIR={folder}\n", "utf-8")
    save_sgs(root, at(2027, 1, 1), [("01/11/2026", "0,45")])
    save_sgs(root, at(2027, 1, 2), [("01/11/2026", "0,46")])
    read(root)
    before = [known(root, IPCA, at(2027, 1, d, 1)) for d in (1, 2)]
    run = CliRunner()
    assert run.invoke(app, ["backup"]).exit_code == 0
    assert not list(folder.rglob("*.duckdb*"))
    shutil.rmtree(root / "dados")
    result = run.invoke(app, ["restore", str(folder)])
    assert result.exit_code == 0 and "2 captura(s) lida(s)" in result.output
    assert [known(root, IPCA, at(2027, 1, d, 1)) for d in (1, 2)] == before


def test_t9_capture_read_months_later_keeps_its_date(root):
    save_sgs(root, at(2027, 2, 10), [("01/11/2026", "0,45")])
    read(root)  # lida "em junho": o instante da leitura não entra em lugar nenhum
    assert known(root, IPCA, at(2027, 2, 11)) == {NOV: 0.45}
    assert known(root, IPCA, at(2027, 2, 9)) == {}
    with open_db(database_path(root)) as con:
        assert first_known(con, IPCA) == at(2027, 2, 10)


WRITER = """
import sys
from pathlib import Path
from gii.data.db import ensure_schema, open_db
for number in range(40):
    with open_db(Path(sys.argv[1])) as con:
        ensure_schema(con)
        con.execute(
            "INSERT INTO observations VALUES ($s, DATE '2026-01-01' + $n::INTEGER, "
            "DATE '2026-01-01' + $n::INTEGER, 1, TIMESTAMP '2027-01-01', NULL, 'x')",
            {"s": sys.argv[2], "n": number},
        )
"""


def test_t11_two_processes_and_many_screens_at_the_same_time(root):
    save_sgs(root, at(2027, 1, 1), [("01/11/2026", "0,45")])
    read(root)
    path = database_path(root)
    workers = [
        subprocess.Popen([sys.executable, "-c", WRITER, str(path), name], stderr=subprocess.PIPE)
        for name in ("a", "b")
    ]
    errors, reads = [], []

    def screen():
        while any(worker.poll() is None for worker in workers):
            try:
                reads.append(known(root, IPCA, at(2027, 1, 2)))
            except Exception as exc:
                errors.append(exc)
            time.sleep(0.01)

    screens = [threading.Thread(target=screen) for _ in range(4)]
    for thread in screens:
        thread.start()
    for thread in screens:
        thread.join()
    for worker in workers:
        assert worker.communicate(timeout=120)[1] == b"" and worker.returncode == 0
    assert errors == [] and reads and all(answer == {NOV: 0.45} for answer in reads)
    count = "SELECT series_id, count(*) FROM observations GROUP BY 1 ORDER BY 1"
    assert table(root, count) == [("a", 40), ("b", 40), (IPCA, 1)]


def test_busy_database_has_its_own_error(root):
    read(root)
    path = database_path(root)
    with FileLock(str(path) + ".lock"), pytest.raises(DatabaseBusy):
        with open_db(path, timeout=0.1):
            pass


def test_unreadable_capture_does_not_stop_the_next_and_is_read_again(root):
    good = [("01/10/2026", "0,40"), ("01/11/2026", "0,45")]
    save_sgs(root, at(2027, 1, 1), good[:1])
    save_sgs(root, at(2027, 1, 2), [("01/10/2026", "defeito"), ("01/11/2026", "0,44")])
    save_sgs(root, at(2027, 1, 3), good)

    class Tolerant(SgsConnector):
        def parse(self, meta, content):
            return super().parse(meta, content.replace(b"defeito", b"0,41"))

    first = read(root)
    assert (first.captures, first.errors) == (3, 1)
    failed = table(root, "SELECT error FROM captures WHERE error IS NOT NULL")
    assert len(failed) == 1 and "defeito" in failed[0][0]
    assert known(root, IPCA, at(2027, 1, 4))[NOV] == 0.45

    Tolerant.parser_version = 2
    fixed = read(root, {"bcb_sgs": Tolerant})
    assert (fixed.captures, fixed.errors) == (3, 0)
    after = table(root, "SELECT * FROM observations ORDER BY ALL")
    rebuild(root, load_config(root).sources, {"bcb_sgs": Tolerant})  # quem nunca falhou
    assert table(root, "SELECT * FROM observations ORDER BY ALL") == after
    assert known(root, IPCA, at(2027, 1, 2, 1))[NOV] == 0.44


def test_older_capture_that_shows_up_later_is_put_in_order(root, tmp_path_factory):
    save_sgs(root, at(2027, 1, 1), [("01/11/2026", "1")])
    aside = tmp_path_factory.mktemp("antiga") / "brutos"
    shutil.move(root / "dados/brutos", aside)
    save_sgs(root, at(2027, 1, 2), [("01/11/2026", "2")], resource="2020_2029")
    read(root)
    assert known(root, IPCA, at(2027, 1, 1, 1)) == {}
    shutil.copytree(aside, root / "dados/brutos", dirs_exist_ok=True)
    assert read(root).captures == 2
    assert known(root, IPCA, at(2027, 1, 1, 1)) == {NOV: 1}
    assert known(root, IPCA, at(2027, 1, 3)) == {NOV: 2}


def test_period_that_disappears_keeps_its_value_and_warns_once(root):
    window = ("01/09/2026", "31/12/2026")
    both = [("01/10/2026", "0,40"), ("01/11/2026", "0,45")]
    save_sgs(root, at(2027, 1, 1), both, window=window)
    save_sgs(root, at(2027, 1, 2), both[:1], window=window)
    save_sgs(root, at(2027, 1, 3), [("01/10/2026", "0,41")], window=window)
    save_sgs(root, at(2027, 1, 4), [("01/12/2026", "0,5")], window=("01/12/2026", "31/12/2026"))
    read(root)
    assert known(root, IPCA, at(2027, 1, 5))[NOV] == 0.45
    warnings = table(root, "SELECT kind, series_id, detail FROM warnings")
    assert len(warnings) == 1 and warnings[0][:2] == ("periodo_ausente", IPCA)


def test_duplicate_and_jump_warnings(root):
    day = date(2026, 1, 1)
    rows = [(f"{day + timedelta(days=n):%d/%m/%Y}", f"{5 + n % 2 * 0.1:.1f}") for n in range(260)]
    rows.append((rows[-1][0], "5.2"))  # mesmo dia, outro valor: fica o último
    save_sgs(root, at(2027, 1, 1), rows, code=1)
    read(root)
    last = day + timedelta(days=259)
    assert known(root, "bcb_sgs:1", at(2027, 1, 2))[last, last] == 5.2
    assert [w[0] for w in table(root, "SELECT kind FROM warnings")] == ["duplicado"]
    jump = f"{last + timedelta(days=1):%d/%m/%Y}"
    save_sgs(root, at(2027, 1, 2), [(jump, "50")], code=1)
    read(root)
    found = table(root, "SELECT kind, detail FROM warnings WHERE kind = 'salto'")
    assert len(found) == 1 and "para 50.0" in found[0][1]


def test_real_size_tesouro_file_writes_only_the_changed_line(root):
    lines = []
    for bond in range(125):
        for n in range(2000):
            day = date(2002, 1, 2) + timedelta(days=bond * 30 + n)
            values = ";".join(f"{(bond * 7 + n * k) % 997},{k}5" for k in range(1, 6))
            lines.append(f"Tesouro Teste {bond};15/05/2035;{day:%d/%m/%Y};{values}")
    save_tesouro(root, at(2027, 1, 1), lines)
    assert read(root).rows == 250_000 * 5
    lines[777] = lines[777].rsplit(";", 1)[0] + ";1234,56"
    save_tesouro(root, at(2027, 1, 2), lines)
    started = time.perf_counter()
    assert read(root).rows == 1
    assert time.perf_counter() - started < 15


def test_current_value_ignores_future_dates(root):
    rows = [("30/12/2026", "15"), ("31/12/2026", "15"), ("20/01/2027", "14.75")]
    save_sgs(root, at(2026, 12, 30, 12), rows, code=432)
    read(root)
    with open_db(database_path(root)) as con:
        from gii.data.asof import asof_series

        frame = asof_series(con, "bcb_sgs:432", at(2026, 12, 31, 2))
    # 02h de 31/12 em UTC ainda é dia 30 em São Paulo
    assert current_row(frame, at(2026, 12, 31, 2))["valid_start"].date() == date(2026, 12, 30)
    assert current_row(frame, at(2026, 1, 1)) is None


def test_failed_rebuild_keeps_the_current_database(root, monkeypatch):
    save_sgs(root, at(2027, 1, 1), [("01/11/2026", "0,45")])
    read(root)

    def broken(*_):
        raise RuntimeError("queda no meio")

    monkeypatch.setattr(normalize_module, "store", broken)
    with pytest.raises(RuntimeError):
        rebuild(root, load_config(root).sources)
    assert known(root, IPCA, at(2027, 1, 2)) == {NOV: 0.45}


@pytest.mark.parametrize("damage", ["versao", "corrompido"])
def test_old_or_damaged_database_is_rebuilt(root, damage):
    save_sgs(root, at(2027, 1, 1), [("01/11/2026", "0,45")])
    read(root)
    if damage == "versao":
        with open_db(database_path(root)) as con:
            con.execute("UPDATE meta SET value = '0'")
    else:
        database_path(root).write_bytes(b"isto nao e um banco" * 1000)
    assert read(root).captures == 1
    assert known(root, IPCA, at(2027, 1, 2)) == {NOV: 0.45}


def test_purge_removes_the_lines_and_rebuild_command_works(root):
    save_sgs(root, at(2026, 1, 1), [("01/11/2025", "0,45")])
    read(root)
    run = CliRunner()
    assert "1 captura(s) lida(s)" in run.invoke(app, ["rebuild"]).output
    accept(root, clock_at(2026, 1, 1), "bcb_sgs", storage="license_bound")
    assert run.invoke(app, ["purge", "bcb_sgs"], input="bcb_sgs\nfim\n").exit_code == 0
    for name in ("observations", "series", "captures"):
        assert table(root, f"SELECT count(*) FROM {name}") == [(0,)]


def test_leftover_files_are_removed(root):
    save_sgs(root, at(2027, 1, 1), [("01/11/2026", "0,45")])
    rebuild(root, load_config(root).sources)
    names = {p.name for p in Path(root / "dados").iterdir()}
    # O arquivo de trava some sozinho no Windows e fica no Linux: os dois estão certos.
    assert names - {"gii.duckdb.lock"} == {"brutos", "gii.duckdb"}
