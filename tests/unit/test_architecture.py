"""T14: só core/clock.py lê a hora do computador, e só data/db.py abre o banco."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[2] / "src" / "gii"
CLOCK_NAMES = {"now", "utcnow", "today"}
CLOCK_MODULES = {"datetime", "pandas", "numpy"}


def clock_reads(code: str) -> list[int]:
    """Linhas que leem o relógio por time, datetime ou pandas."""
    tree = ast.parse(code)
    lines, watched = [], set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "time":
                    lines.append(node.lineno)
                if alias.name in CLOCK_MODULES:
                    watched.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "time":
                lines.append(node.lineno)
            if node.module in CLOCK_MODULES:
                watched.update(alias.asname or alias.name for alias in node.names)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in CLOCK_NAMES:
            origin = node.value
            while isinstance(origin, ast.Attribute):
                origin = origin.value
            if isinstance(origin, ast.Name) and origin.id in watched:
                lines.append(node.lineno)
    return lines


@pytest.mark.parametrize(
    "code",
    [
        "import time",
        "from time import time",
        "from datetime import datetime as d\nd.now()",
        "import datetime\ndatetime.date.today()",
        "import pandas as pd\npd.Timestamp.now()",
    ],
)
def test_checker_finds_clock_reads(code):
    assert clock_reads(code)


def test_only_the_clock_module_reads_the_clock():
    files = sorted(PACKAGE.rglob("*.py"))
    assert clock_reads((PACKAGE / "core" / "clock.py").read_text("utf-8"))
    for path in files:
        if path != PACKAGE / "core" / "clock.py":
            assert clock_reads(path.read_text("utf-8")) == [], path


def database_opens(code: str) -> list[int]:
    """Linhas que chamam duckdb.connect, com qualquer apelido."""
    tree = ast.parse(code)
    names, lines = {"duckdb"}, []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.asname for a in node.names if a.name == "duckdb" and a.asname)
        if isinstance(node, ast.ImportFrom) and node.module == "duckdb":
            lines += [node.lineno for a in node.names if a.name == "connect"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "connect":
            if isinstance(node.value, ast.Name) and node.value.id in names:
                lines.append(node.lineno)
    return lines


def test_only_the_database_module_opens_the_database():
    assert database_opens("import duckdb as d\nd.connect()")
    assert database_opens("from duckdb import connect")
    allowed = PACKAGE / "data" / "db.py"
    assert database_opens(allowed.read_text("utf-8"))
    for path in sorted(PACKAGE.rglob("*.py")):
        if path != allowed:
            assert database_opens(path.read_text("utf-8")) == [], path


def test_version_is_the_same_everywhere():
    """O instalador e a tela mostram a mesma versão."""
    import tomllib

    import gii

    project = tomllib.loads((PACKAGE.parents[1] / "pyproject.toml").read_text("utf-8"))["project"]
    assert project["version"] == gii.__version__
