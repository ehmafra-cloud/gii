from datetime import UTC, datetime, timedelta

import pytest

from gii.core.clock import Clock, FixedClock, to_local
from gii.core.errors import GiiError, PathOutsideRoot
from gii.core.paths import ROOT_VARIABLE, inside, project_root


def test_inside_accepts_only_the_program_folder(tmp_path):
    root = tmp_path / "gii"
    root.mkdir()
    assert inside(root, "dados/x") == root.resolve() / "dados" / "x"
    for bad in ("../fora", tmp_path / "gii-vizinha" / "x", tmp_path):
        with pytest.raises(PathOutsideRoot):
            inside(root, bad)


def test_project_root_is_the_folder_with_pyproject(tmp_path, monkeypatch):
    monkeypatch.delenv(ROOT_VARIABLE, raising=False)
    (tmp_path / "pyproject.toml").touch()
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert project_root(deep) == tmp_path.resolve()
    assert (project_root() / "configs" / "app.yaml").is_file()
    (tmp_path / "pyproject.toml").unlink()
    with pytest.raises(GiiError):
        project_root(deep)


def test_clock_returns_utc_and_refuses_naive_instants():
    assert Clock().now().utcoffset() == timedelta(0)
    naive = datetime(2027, 1, 1)  # noqa: DTZ001
    with pytest.raises(ValueError):
        FixedClock(naive)
    with pytest.raises(ValueError):
        to_local(naive)
    fixed = FixedClock(datetime(2027, 1, 1, 1, tzinfo=UTC))
    assert to_local(fixed.now()).strftime("%d/%m/%Y %H:%M") == "31/12/2026 22:00"
