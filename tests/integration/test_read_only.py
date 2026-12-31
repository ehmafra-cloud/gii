"""T13: o programa não muda configs/, docs/ nem src/. E só grava dentro da própria pasta."""

import hashlib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from typer.testing import CliRunner

from gii.cli import app

pytestmark = pytest.mark.integration
REPO = Path(__file__).resolve().parents[2]


def snapshot(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for name in ("configs", "docs", "src", "skill")
        for path in sorted((root / name).rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def test_commands_and_screens_do_not_change_the_repository(root):
    before = snapshot(root), snapshot(REPO)
    for command in (
        ["version"],
        ["diagnose"],
        ["logs", "--last-error"],
        ["terms", "list"],
        ["update"],
    ):
        assert CliRunner().invoke(app, command).exit_code == 0
    screen = AppTest.from_file(str(REPO / "src/gii/ui/app.py"), default_timeout=30).run()
    screen.switch_page("views/saude.py").run()
    next(b for b in screen.button if b.label == "Gerar diagnóstico").click().run()
    assert not screen.exception
    assert (snapshot(root), snapshot(REPO)) == before
    kept = {"configs", "docs", "src", "skill", "pyproject.toml"}
    created = {path.name for path in root.iterdir()} - kept
    assert created == {"logs", "dados"}
