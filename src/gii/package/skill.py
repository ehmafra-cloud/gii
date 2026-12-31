"""Empacota a Skill `gii-analista`, que o usuário envia uma vez ao Claude."""

import io
import re
import zipfile
from pathlib import Path

from gii.core.errors import GiiError
from gii.package.publish import ZIP_TIME

NAME = "gii-analista"
FILE = f"{NAME}.skill"


def build_skill(root: Path) -> bytes:
    """ZIP com a pasta da Skill. O conteúdo é sempre o mesmo para a mesma versão."""
    folder = root / "skill" / NAME
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    if not (folder / "SKILL.md").is_file():
        raise GiiError("a pasta da Skill não está na instalação", "Reinstale o GII.")
    check_skill((folder / "SKILL.md").read_text("utf-8"))
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            info = zipfile.ZipInfo(f"{NAME}/{path.relative_to(folder).as_posix()}", ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes().replace(b"\r\n", b"\n"))
    return target.getvalue()


def check_skill(text: str) -> None:
    """Limites do formato: nome curto, sem a marca do Claude, e descrição de até 1.024 letras."""
    head = re.match(r"---\r?\nname: (\S+)\r?\ndescription: (.+?)\r?\n---\r?\n", text)
    if not head:
        raise GiiError("a Skill não começa com nome e descrição")
    name, description = head[1], head[2]
    if not re.fullmatch(r"[a-z0-9-]{1,64}", name) or "claude" in name or "anthropic" in name:
        raise GiiError(f"nome inválido para a Skill: {name}")
    if len(description) > 1024 or "<" in description:
        raise GiiError("a descrição da Skill está fora do formato")
