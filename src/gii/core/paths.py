"""Pasta do programa e verificação de caminhos (regra R7)."""

import os
from pathlib import Path

from gii.core.errors import GiiError, PathOutsideRoot

ROOT_VARIABLE = "GII_ROOT"  # usada só pelos testes, para trabalhar numa pasta de exemplo


def without_long_prefix(text: str) -> str:
    r"""`\\?\C:\dev` vira `C:\dev`: no Windows, são duas formas de escrever a mesma pasta."""
    if text.startswith("\\\\?\\UNC\\"):
        return "\\\\" + text.removeprefix("\\\\?\\UNC\\")
    return text.removeprefix("\\\\?\\")


def real_path(path: Path) -> Path:
    """Caminho resolvido. Usar sempre no lugar de `resolve()`.

    No Windows, `resolve()` às vezes mantém o prefixo longo quando outro processo cria ou usa o
    mesmo arquivo naquele instante, e a comparação entre pastas dá errado.
    """
    return Path(without_long_prefix(str(path.resolve())))


def project_root(start: Path | None = None) -> Path:
    """Sobe a partir de `start` até a pasta que contém pyproject.toml."""
    informed = os.environ.get(ROOT_VARIABLE)
    if start is None and informed:
        return real_path(Path(informed))
    here = real_path(start or Path(__file__))
    for folder in (here, *here.parents):
        if (folder / "pyproject.toml").is_file():
            return folder
    raise GiiError(
        f"não encontrei a pasta do GII a partir de {here}",
        'Reinstale com: .venv\\Scripts\\python -m pip install -e ".[dev]" -c requirements.lock',
    )


def inside(root: Path, path: str | Path) -> Path:
    """Devolve o caminho resolvido, ou levanta PathOutsideRoot se ele sair da pasta do programa."""
    base = real_path(root)
    resolved = real_path(base / path)
    if not resolved.is_relative_to(base):
        raise PathOutsideRoot(
            f"caminho fora da pasta do GII: {path}",
            "O GII só grava dentro da própria pasta. Só o backup pode ficar fora.",
        )
    return resolved
