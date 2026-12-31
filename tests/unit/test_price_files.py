"""Arquivos de preço baixados pelo usuário: só os nomes exatos, e o que falta baixar."""

import os
from datetime import UTC, date, datetime

from market import b3_line, save_b3, save_us

from gii.core.config import EnvSettings, load_config
from gii.sources.price_files import find_files, missing_years, wanted_years

D1 = date(2026, 12, 28)


def test_the_newest_copy_wins_and_other_files_are_ignored(tmp_path):
    old = save_b3(tmp_path / "a", 2026, [b3_line("PETR4", D1, 30)])
    new = save_b3(tmp_path / "b", 2026, [b3_line("PETR4", D1, 31)], name="COTAHIST_A2026 (1).ZIP")
    os.utime(old, (1, 1))
    save_b3(tmp_path / "a", 2025, [b3_line("PETR4", D1, 32)])
    (tmp_path / "a" / "COTAHIST_A2026_minhas_notas.ZIP").write_text("não abrir")
    files = find_files([tmp_path / "a", tmp_path / "b", tmp_path / "não existe"])
    assert files.b3[2026] == new and sorted(files.b3) == [2025, 2026] and files.us is None
    save_us(tmp_path / "b", {"SPY": {D1: 600.5}})
    assert find_files([tmp_path / "b"]).us is not None


def test_what_is_worth_downloading(root, tmp_path):
    config = load_config(root)
    env = EnvSettings(prices_dir=str(tmp_path / "precos"))
    now = datetime(2027, 3, 10, 12, tzinfo=UTC)
    assert missing_years(config, env, now) == [2027, 2026]
    assert missing_years(config, env, datetime(2027, 1, 3, 12, tzinfo=UTC)) == [2026]
    save_b3(tmp_path / "precos", 2026, [b3_line("PETR4", D1, 30)])
    path = save_b3(tmp_path / "precos", 2027, [b3_line("PETR4", date(2027, 3, 1), 30)])
    fresh = datetime(2027, 3, 5, tzinfo=UTC).timestamp()
    os.utime(path, (fresh, fresh))
    assert missing_years(config, env, now) == []
    assert missing_years(config, env, datetime(2027, 3, 20, tzinfo=UTC)) == [2027]
    assert wanted_years(now)[0] == 2027 and wanted_years(now)[-1] == 2008
