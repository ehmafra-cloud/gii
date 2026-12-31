"""Pasta de exemplo para os testes: nenhum teste escreve na pasta real do programa."""

import shutil
from pathlib import Path

import pytest

from gii.core.config import FOLDER_VARIABLES, KEY_VARIABLES
from gii.core.logs import stop_logging
from gii.core.paths import ROOT_VARIABLE

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """Cópia do que o programa só lê, usada como raiz."""
    for name in ("configs", "docs", "src"):
        shutil.copytree(
            REPO / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info")
        )
    shutil.copy(REPO / "pyproject.toml", tmp_path)
    monkeypatch.setenv(ROOT_VARIABLE, str(tmp_path))
    for name in (*FOLDER_VARIABLES, *KEY_VARIABLES):
        monkeypatch.delenv(name, raising=False)
    for name in ("HOME", "USERPROFILE"):  # nenhum teste olha a pasta Downloads de verdade
        monkeypatch.setenv(name, str(tmp_path / "usuario"))
    stop_logging()
    yield tmp_path.resolve()
    stop_logging()  # no Windows, arquivo aberto não pode ser apagado
