import json
import os
import subprocess
import sys

import pytest
from typer.testing import CliRunner

import gii.cli
from gii.cli import app

pytestmark = pytest.mark.integration
KEY = "chave-falsa-0123456789"
runner = CliRunner()


def everything_written(root) -> str:
    return "\n".join(p.read_text("utf-8") for p in (root / "logs").iterdir())


def test_version(root):
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.output.startswith("GII 2.") and "sem-git" in result.output


def test_module_call_used_by_the_bat_file(root):
    done = subprocess.run(
        [sys.executable, "-m", "gii.cli", "version"],
        capture_output=True,
        env=os.environ | {"PYTHONIOENCODING": "cp1252"},  # console antigo do Windows
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(b"GII ")


@pytest.mark.parametrize("place", ["ambiente", "arquivo"])
def test_diagnose_never_shows_the_key(root, monkeypatch, place):
    if place == "ambiente":
        monkeypatch.setenv("CONTATO_SEC", KEY)
    else:
        (root / ".env").write_text(f"CONTATO_SEC={KEY}\n", "utf-8")
    result = runner.invoke(app, ["diagnose"])
    assert result.exit_code == 0
    report = next((root / "logs").glob("diagnostico_*.md")).read_text("utf-8")
    assert "CONTATO_SEC: preenchida" in report
    assert KEY not in result.output + everything_written(root)


def test_diagnose_works_with_broken_configuration(root):
    (root / "configs/app.yaml").write_text("interfase: {}\n", "utf-8")
    assert runner.invoke(app, ["diagnose"]).exit_code == 0
    report = next((root / "logs").glob("diagnostico_*.md")).read_text("utf-8")
    assert "configs/app.yaml" in report and "interfase" in report


def test_failure_reaches_screen_log_and_last_error(root, monkeypatch):
    (root / ".env").write_text(f"CONTATO_SEC={KEY}\n", "utf-8")

    def broken(*_):
        raise RuntimeError(f"falha provocada {KEY}")

    monkeypatch.setattr(gii.cli, "write_diagnostic", broken)
    result = runner.invoke(app, ["diagnose"])
    assert result.exit_code == 1
    assert "ERRO: falha provocada ***" in result.output
    written = everything_written(root)
    assert "falha no comando diagnose" in written and KEY not in written

    last = runner.invoke(app, ["logs", "--last-error"])
    assert last.exit_code == 0
    assert "falha provocada ***" in last.output and "Traceback" in last.output


def test_logs_without_errors_and_wrong_command(root):
    assert "Nenhum erro" in runner.invoke(app, ["logs", "--last-error"]).output
    assert "gii logs --last-error" in runner.invoke(app, ["logs"]).output
    assert runner.invoke(app, ["inexistente"]).exit_code == 2
    entries = [
        json.loads(line)
        for path in (root / "logs").glob("*.jsonl")
        for line in path.read_text("utf-8").splitlines()
    ]
    assert not [entry for entry in entries if entry["level"] == "ERROR"]
