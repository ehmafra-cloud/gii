"""Arquivos de preço baixados pelo usuário: B3 e Stooq."""

import os
from datetime import date

import pytest
from market import b3_line, save_b3, save_us

from gii.core.errors import GiiError
from gii.sources.price_files import find_files, load_history, read_b3

D1, D2, D3 = date(2026, 12, 28), date(2026, 12, 29), date(2027, 1, 4)


def test_b3_reads_only_the_spot_close(tmp_path):
    lines = [
        b3_line("PETR4", D1, 31.25),
        b3_line("PETR4", D2, 31.99, market="020"),  # fracionário
        b3_line("PETR4F", D2, 5),
        b3_line("PETR4T", D2, 7, market="030"),
        b3_line("LOTE3", D1, 1500, lot=1000),
        b3_line("VALE3", D2, 60.1),
    ]
    path = save_b3(tmp_path, 2026, lines)
    found = read_b3(path, {"PETR4", "LOTE3", "NADA3"})
    assert found == {"PETR4": {D1: 31.25}, "LOTE3": {D1: 1.5}, "NADA3": {}}


def test_years_are_joined_and_the_newest_copy_wins(tmp_path):
    old = save_b3(tmp_path / "a", 2026, [b3_line("PETR4", D1, 30)])
    new = save_b3(tmp_path / "b", 2026, [b3_line("PETR4", D1, 31)], name="COTAHIST_A2026 (1).ZIP")
    os.utime(old, (1, 1))
    save_b3(tmp_path / "a", 2027, [b3_line("PETR4", D3, 32)])
    (tmp_path / "a" / "COTAHIST_A2026_minhas_notas.ZIP").write_text("não abrir")
    files = find_files([tmp_path / "a", tmp_path / "b", tmp_path / "não existe"])
    assert files.b3[2026] == new and sorted(files.b3) == [2026, 2027] and files.us is None
    history = load_history(files, {"PETR4.SA", "SPY.US"})
    assert list(history.series["PETR4.SA"]) == [31, 32] and not history.problems
    assert "SPY.US" not in history.series


def test_us_file(tmp_path):
    save_us(tmp_path, {"SPY": {D1: 600.5, D2: 601}, "BRK-B": {D1: 400}, "XSPY": {D1: 1}})
    history = load_history(find_files([tmp_path]), {"SPY.US", "BRK.B.US", "VAZIO.US"})
    assert list(history.series["SPY.US"]) == [600.5, 601]
    assert list(history.series["BRK.B.US"]) == [400] and len(history.series) == 2


def test_broken_files_become_warnings(tmp_path):
    good = save_b3(tmp_path, 2025, [b3_line("PETR4", date(2025, 5, 5), 20)])
    whole = save_b3(tmp_path, 2026, [b3_line("PETR4", D1, 30)]).read_bytes()
    (tmp_path / "COTAHIST_A2026.ZIP").write_bytes(whole[: len(whole) // 2])
    save_b3(tmp_path, 2024, [b3_line("PETR4", date(2024, 5, 6), 9)], trailer=False)
    (tmp_path / "d_us_txt.zip").write_text("<html>")
    history = load_history(find_files([tmp_path]), {"PETR4.SA", "SPY.US"})
    assert list(history.series["PETR4.SA"]) == [20] and good.exists()
    assert len(history.problems) == 3
    assert all("baixe de novo" in problem for problem in history.problems)
    with pytest.raises(GiiError, match="falta o final"):
        read_b3(tmp_path / "COTAHIST_A2024.ZIP", {"PETR4"})
