from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gii.core.clock import Clock, FixedClock, to_local
from gii.core.errors import GiiError, PathOutsideRoot
from gii.core.paths import ROOT_VARIABLE, inside, project_root, without_long_prefix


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


def test_long_path_prefix_of_windows_is_the_same_folder(tmp_path, monkeypatch):
    r"""No Windows, se outra tarefa cria o arquivo naquele instante, resolve() devolve \\?\C:\..."""
    root = tmp_path / "gii"
    root.mkdir()
    expected = root.resolve() / "dados" / "x.jsonl"
    original = Path.resolve

    def with_prefix(self, strict=False):
        found = original(self, strict)
        return found if found == original(root) else Path("\\\\?\\" + str(found))

    monkeypatch.setattr(Path, "resolve", with_prefix)
    assert inside(root, "dados/x.jsonl") == expected
    with pytest.raises(PathOutsideRoot):
        inside(root, "../fora")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (r"\\?\C:\dev\gii\dados", r"C:\dev\gii\dados"),
        (r"\\?\UNC\servidor\pasta", r"\\servidor\pasta"),
        (r"C:\dev\gii", r"C:\dev\gii"),
        ("/home/gii", "/home/gii"),
    ],
)
def test_prefix_is_removed_only_when_present(text, expected):
    assert without_long_prefix(text) == expected
