import json
import threading
from datetime import UTC, datetime, timedelta, timezone

import pytest
from helpers import clock_at, open_state, raw_files

from gii.data.vault import SIDECAR, find_capture, read_capture, save_capture

START = datetime(2027, 1, 4, 12, tzinfo=UTC)


def save(root, content: bytes, at: datetime, ext: str = "json"):
    return save_capture(root, "bcb_sgs", "sgs_1_recente", ext, content, at, "https://x", "r1")


def test_t3_source_returns_to_an_old_value(root):
    for day, value in enumerate((b"10", b"99", b"10")):
        assert save(root, value, START + timedelta(days=day)) is not None
    folder = root / "dados/brutos/bcb_sgs/sgs_1_recente"
    assert [read_capture(p)[1] for p in sorted(folder.glob("*" + SIDECAR))] == [b"10", b"99", b"10"]
    assert save(root, b"10", START + timedelta(days=3)) is None


def test_t6_two_captures_on_the_same_day_are_kept_and_never_change(root):
    first = save(root, b"[1]", START)
    before = raw_files(root)
    second = save(root, b"[2]", START + timedelta(hours=1))
    assert first != second
    after = raw_files(root)
    assert len(after) == 4 and before.items() <= after.items()


def test_clock_behind_the_last_capture_is_refused(root):
    save(root, b"[1]", START)
    before = raw_files(root)
    with pytest.raises(ValueError, match="confira o relógio"):
        save(root, b"[2]", START - timedelta(minutes=1))
    assert raw_files(root) == before


def test_vault_refuses_bad_input_and_finds_corruption(root):
    with pytest.raises(ValueError):
        save(root, b"1", START.astimezone(timezone(timedelta(hours=-3))))
    with pytest.raises(ValueError):
        save_capture(root, "x", "../fora", "json", b"1", START, "u", "r")
    raw = save(root, b"PK123", START, "zip")
    assert raw.suffix == ".zip" and raw.read_bytes() == b"PK123"
    capture_id = f"bcb_sgs/sgs_1_recente/{START:%Y%m%dT%H%M%S%fZ}"
    sidecar = find_capture(root, capture_id)
    raw.write_bytes(b"PK999")
    with pytest.raises(ValueError, match="corrompido"):
        read_capture(sidecar)
    with pytest.raises(ValueError):
        find_capture(root, "../../etc")
    with pytest.raises(FileNotFoundError):
        find_capture(root, capture_id.replace("2027", "2028"))


def test_state_only_appends_and_survives_an_interrupted_line(root):
    state = open_state(root, clock_at(2027, 1, 4))
    state.append("tentativas", {"n": 1})
    path = state.path("tentativas")
    first = path.read_bytes()
    with path.open("ab") as file:
        file.write(b'{"at": "2027-01')  # gravação interrompida
    state.append("tentativas", {"n": 2})
    assert path.read_bytes().startswith(first)
    assert [record["n"] for record in state.read("tentativas")] == [1, 2]
    assert set(json.loads(first)) == {"at", "run_id", "n"}


def test_state_accepts_many_writers(root):
    state = open_state(root, clock_at(2027, 1, 4))

    def write():
        for number in range(25):
            state.append("tentativas", {"n": number})

    threads = [threading.Thread(target=write) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    records = state.read("tentativas")
    assert sorted(r["n"] for r in records) == sorted(list(range(25)) * 4)
