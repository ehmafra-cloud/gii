"""T14, parte do relógio: só core/clock.py lê a hora do computador."""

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
