"""Roda `gii update` em outro processo, para a tela não prender a captura."""

import subprocess
import sys
from pathlib import Path


def start_update(root: Path) -> subprocess.Popen:
    """A captura continua mesmo se você fechar ou trocar de tela."""
    return subprocess.Popen(
        [sys.executable, "-m", "gii.cli", "update"],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,  # o andamento e os erros são lidos dos registros
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
