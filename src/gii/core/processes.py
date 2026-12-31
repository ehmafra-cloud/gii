"""Roda comandos longos em outro processo, para a tela não prender o trabalho."""

import json
import os
import subprocess
import sys
from pathlib import Path


def start_command(root: Path, *command: str) -> subprocess.Popen:
    """`run`, `verify` ou `backup`. Continua mesmo se você fechar ou trocar de tela."""
    return subprocess.Popen(
        [sys.executable, "-m", "gii.cli", *command],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,  # o andamento e os erros são lidos dos registros
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def read_progress(root: Path) -> dict:
    """Passo atual do cálculo. Vazio se não houver ou se o arquivo estiver sendo trocado."""
    try:
        return json.loads((root / "logs" / "andamento.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def open_folder(path: Path) -> bool:
    """Abre a pasta no Explorador de Arquivos, com o arquivo escolhido em destaque."""
    if os.name != "nt":
        return False
    subprocess.Popen(["explorer", f"/select,{path}"] if path.is_file() else ["explorer", str(path)])
    return True
