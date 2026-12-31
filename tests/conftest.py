"""Pasta de exemplo para os testes: nenhum teste escreve na pasta real do programa."""

import shutil
from pathlib import Path

import pytest

from gii.core.config import FOLDER_VARIABLES, KEY_VARIABLES
from gii.core.logs import stop_logging
from gii.core.paths import ROOT_VARIABLE

REPO = Path(__file__).resolve().parents[1]
FEW_MONTHS = 40  # menos meses de teste em tempo simulado: mais rápido


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """Cópia do que o programa só lê, usada como raiz."""
    for name in ("configs", "docs", "src", "skill"):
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


def _program(target: Path) -> Path:
    for name in ("configs", "skill"):
        shutil.copytree(REPO / name, target / name)
    shutil.copy(REPO / "pyproject.toml", target)
    return target


@pytest.fixture(scope="session")
def shared_world(tmp_path_factory) -> Path:
    """Banco com todas as séries do catálogo, feito uma vez."""
    from stocks import fill_companies, raw_prices, save_cache
    from world import CAPTURE, fill, series_table

    base = _program(tmp_path_factory.mktemp("mundo"))
    fill(base, series_table(base), CAPTURE)
    prices = raw_prices()
    save_cache(base, prices)
    fill_companies(base, prices, CAPTURE)
    return base


@pytest.fixture(scope="session")
def shared_package(shared_world, tmp_path_factory) -> Path:
    """O mesmo banco, já com um pacote publicado."""
    from world import build

    import gii.forecast.engine as engine_module

    base = _program(tmp_path_factory.mktemp("pronto"))
    for name in ("dados", "cache"):
        shutil.copytree(shared_world / name, base / name)
    before, engine_module.BACK_MONTHS = engine_module.BACK_MONTHS, FEW_MONTHS
    try:
        build(base)
    finally:
        engine_module.BACK_MONTHS = before
    return base


@pytest.fixture
def ready(root, shared_world, monkeypatch) -> Path:
    """Pasta de exemplo com dados e sem pacote."""
    monkeypatch.setattr("gii.forecast.engine.BACK_MONTHS", FEW_MONTHS)
    for name in ("dados", "cache"):
        shutil.copytree(shared_world / name, root / name, dirs_exist_ok=True)
    return root


@pytest.fixture
def built(root, shared_package, monkeypatch) -> Path:
    """Pasta de exemplo com dados e um pacote."""
    monkeypatch.setattr("gii.forecast.engine.BACK_MONTHS", FEW_MONTHS)
    for name in ("dados", "pacotes", "cache"):
        shutil.copytree(shared_package / name, root / name, dirs_exist_ok=True)
    return root
