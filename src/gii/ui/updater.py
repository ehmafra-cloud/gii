"""Roda comandos longos em outro processo, para a tela não prender a captura."""

import subprocess
import sys
from pathlib import Path


def start_command(root: Path, name: str) -> subprocess.Popen:
    """`update` ou `backup`. O trabalho continua mesmo se você fechar ou trocar de tela."""
    return subprocess.Popen(
        [sys.executable, "-m", "gii.cli", name],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,  # o andamento e os erros são lidos dos registros
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
