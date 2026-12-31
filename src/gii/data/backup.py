"""Backup, restauração e expurgo (seção 5.9). O backup nunca apaga nada, salvo no expurgo."""

import hashlib
import json
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from filelock import FileLock

from gii.core.clock import to_local
from gii.core.errors import GiiError
from gii.core.logs import log_event
from gii.core.paths import inside, real_path
from gii.data.state import State, moment
from gii.data.vault import SIDECAR, read_capture

STATE_FOLDER = "dados/estado"
FOLDERS = ("dados/brutos", STATE_FOLDER, "dados/carteira", "resultados")
USED_FOLDERS = ("dados", "pacotes", "cache", "logs")
WEEKLY = "estado_semanal"
SKIPPED = (".lock", ".tmp")


@dataclass(frozen=True)
class CopyReport:
    copied: int  # arquivos que faltavam
    bytes: int
    records: int  # registros .jsonl atualizados

    def text(self) -> str:
        return (
            f"{self.copied} arquivo(s) novo(s), {self.bytes / 1024**2:.1f} MB; "
            f"{self.records} registro(s) atualizado(s)"
        )


def backup_folder(root: Path, configured: str) -> Path:
    """Confere a pasta escolhida no .env. Só cria o último nível, para acusar HD desligado."""
    if not configured:
        raise GiiError(
            "a pasta de backup não foi escolhida", "Escreva GII_BACKUP_DIR= e a pasta no .env."
        )
    folder = Path(configured).expanduser()
    if not folder.is_absolute():
        raise GiiError(
            f"a pasta de backup precisa do caminho completo: {configured}",
            "Exemplo: D:\\Backup_GII",
        )
    folder = real_path(folder)
    if folder.is_relative_to(real_path(root)):
        raise GiiError(
            "a pasta de backup está dentro da pasta do GII",
            "Escolha um HD externo ou uma pasta do OneDrive: se o GII se perder, a cópia fica.",
        )
    if not folder.parent.is_dir():
        raise GiiError(
            f"não encontrei onde criar a pasta de backup: {folder}",
            "Se for um HD externo, confira se está ligado. Senão, crie a pasta de cima.",
        )
    return folder


def make_backup(state: State, configured: str) -> CopyReport:
    """Copia o que falta. O chamador já tem a trava de execução."""
    root = state.root
    folder = backup_folder(root, configured)
    try:
        records = _checked_records(root, folder)  # antes de copiar qualquer coisa
        folder.mkdir(exist_ok=True)
        copied = size = 0
        for name in FOLDERS:
            if name == STATE_FOLDER:
                continue
            files, amount = _copy_missing(root / name, folder / name)
            copied, size = copied + files, size + amount
        week = to_local(state.clock.now()).date().isocalendar()
        weekly = folder / WEEKLY / f"{week.year}-S{week.week:02d}"
        updated = 0
        for name, content in records.items():
            target = folder / STATE_FOLDER / name
            if not target.is_file() or target.read_bytes() != content:
                _write_checked(target, content)
                updated += 1
            if not (weekly / name).exists():
                _write_checked(weekly / name, content)
    except Exception as exc:
        state.append("backups", {"kind": "backup", "status": "failed", "message": str(exc)})
        raise
    report = CopyReport(copied, size, updated)
    state.append(
        "backups",
        {"kind": "backup", "status": "ok", "files": copied, "bytes": size, "message": ""},
    )
    return report


def restore_backup(state: State, source: Path) -> CopyReport:
    """Traz tudo de volta, só para uma instalação sem capturas."""
    root = state.root
    if not (source / "dados").is_dir():
        raise GiiError(
            f"esta pasta não parece um backup do GII: {source}",
            "Informe a pasta que contém as pastas dados e estado_semanal.",
        )
    if any(p.is_file() for p in (root / "dados" / "brutos").rglob("*")):
        raise GiiError(
            "a restauração só funciona com a pasta dados/brutos vazia",
            "Isto protege as capturas que já existem aqui. Nada foi alterado.",
        )
    copied = size = updated = 0
    for name in FOLDERS:
        if name != STATE_FOLDER:
            files, amount = _copy_missing(source / name, inside(root, name))
            copied, size = copied + files, size + amount
    for path in _files(source / STATE_FOLDER):
        name = path.relative_to(source / STATE_FOLDER).as_posix()
        target = inside(root, f"{STATE_FOLDER}/{name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(f"{target}.lock"):
            old, new = path.read_bytes(), target.read_bytes() if target.is_file() else b""
            # Só o .jsonl cresce. Os outros registros são gravados uma vez e não mudam.
            merged = merge_records(old, new) if path.suffix == ".jsonl" else old
            if merged != new:
                _write_checked(target, merged)
                updated += 1
    state.append("backups", {"kind": "restore", "status": "ok", "files": copied, "bytes": size})
    return CopyReport(copied, size, updated)


def merge_records(old: bytes, new: bytes) -> bytes:
    """Linhas do backup, seguidas das que só existem aqui. Nenhuma se perde."""
    if new.startswith(old):
        return new
    known = set(old.splitlines())
    extra = [line for line in new.splitlines() if line.strip() and line not in known]
    if not extra:
        return old
    start = old if old.endswith(b"\n") or not old else old + b"\n"
    return start + b"\n".join(extra) + b"\n"


def purge_source(state: State, source_id: str, typed: str, reason: str, configured: str) -> int:
    """Apaga os brutos de uma fonte, aqui e no backup. Devolve quantas capturas saíram."""
    if typed != source_id:
        raise GiiError("o nome digitado não confere", "Nada foi apagado.")
    if not reason.strip():
        raise GiiError("informe o motivo do expurgo", "Nada foi apagado.")
    places = [inside(state.root, f"dados/brutos/{source_id}")]
    if configured:
        folder = backup_folder(state.root, configured)
        if not folder.is_dir():
            raise GiiError(
                f"a pasta de backup não está acessível: {folder}",
                "O expurgo precisa alcançar as duas cópias. Nada foi apagado.",
            )
        places.append(folder / "dados" / "brutos" / source_id)
    hashes = {
        json.loads(path.read_text("utf-8"))["sha256"]
        for place in places
        for path in place.rglob("*" + SIDECAR)
    }
    # Gravado antes: se a exclusão parar no meio, fica o registro do que devia sair.
    entry = {"source_id": source_id, "reason": reason.strip(), "sha256": sorted(hashes)}
    state.append("expurgos", {"event": "start", **entry})
    for place in places:
        if place.exists():
            shutil.rmtree(place)
    state.append("expurgos", {"event": "end", "source_id": source_id})
    log_event(logging.WARNING, "expurgo concluído", source_id=source_id)
    return len(hashes)


def last_backup(records: list[dict]) -> dict | None:
    done = [r for r in records if r.get("kind") == "backup" and r.get("status") == "ok"]
    return done[-1] if done else None


def backed_up_today(state: State) -> bool:
    last = last_backup(state.read("backups"))
    today = to_local(state.clock.now()).date()
    return last is not None and to_local(moment(last)).date() == today


def used_bytes(root: Path) -> int:
    """Espaço ocupado pelos dados, pacotes, preços guardados e logs do GII."""
    total = 0
    for name in USED_FOLDERS:
        for path in (root / name).rglob("*"):
            try:
                if path.is_file():
                    total += path.stat().st_size
            except FileNotFoundError:
                continue  # arquivo temporário que sumiu durante a contagem
    return total


# ------------------------------------------------------------------------ cópia


def _files(folder: Path) -> list[Path]:
    """Arquivos a copiar. O metadado vem por último: sem ele, a captura não conta."""
    found = [
        p
        for p in folder.rglob("*")
        if p.is_file() and not any(part.endswith(SKIPPED) for part in p.relative_to(folder).parts)
    ]
    return sorted(found, key=lambda p: (p.name.endswith(SIDECAR), p.as_posix()))


def _copy_missing(source: Path, target: Path) -> tuple[int, int]:
    count = size = 0
    for path in _files(source):
        copy = target / path.relative_to(source)
        if copy.is_file():
            if copy.stat().st_size != path.stat().st_size:
                raise GiiError(
                    f"o mesmo arquivo está diferente nas duas pastas: {path.name}",
                    "Um arquivo guardado não deveria mudar. Nenhum dos dois foi alterado.",
                )
            continue
        content = path.read_bytes()
        _write_checked(copy, content)
        if copy.name.endswith(SIDECAR):
            read_capture(copy)  # confere o bruto copiado contra o SHA-256 da captura
        count, size = count + 1, size + len(content)
    return count, size


def _write_checked(target: Path, content: bytes) -> None:
    """Grava, relê e compara o SHA-256 antes de dar o nome definitivo."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    with temporary.open("wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    if _digest(temporary.read_bytes()) != _digest(content):
        temporary.unlink()
        raise GiiError(
            f"a cópia saiu diferente do original: {target.name}",
            "O disco de destino pode estar com defeito. Tente outra pasta.",
        )
    os.replace(temporary, target)


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _checked_records(root: Path, folder: Path) -> dict[str, bytes]:
    """Lê os registros e confere que cada um só cresceu desde o último backup."""
    local = {}
    for path in _files(root / STATE_FOLDER):
        with FileLock(f"{path}.lock"):
            local[path.relative_to(root / STATE_FOLDER).as_posix()] = path.read_bytes()
    for path in _files(folder / STATE_FOLDER):
        saved = path.read_bytes()
        name = path.relative_to(folder / STATE_FOLDER).as_posix()
        if not local.get(name, b"").startswith(saved):
            raise GiiError(
                f"o registro {path.name} daqui está menor ou diferente do que está no backup",
                "Registro nunca encolhe. O backup não foi tocado. Se você perdeu dados, "
                "use gii restore.",
            )
    return local
