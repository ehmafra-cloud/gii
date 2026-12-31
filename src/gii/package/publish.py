"""Publicação: pasta imutável, montada fora do lugar e colocada de uma vez, mais o ZIP."""

import csv
import hashlib
import io
import json
import os
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from gii.core.errors import GiiError
from gii.core.paths import inside
from gii.core.redact import redact
from gii.engine.study import Previous
from gii.package.documents import Document

FOLDER = "pacotes"
POINTER = "atual.json"
PRIVATE = "interno"  # fica no computador: não entra no ZIP
MAX_ZIP = 25 * 1024**2
ZIP_TIME = (2000, 1, 1, 0, 0, 0)  # data fixa: mesmo conteúdo, mesmo ZIP


@dataclass(frozen=True)
class Contents:
    name: str
    known_at: datetime
    documents: list[Document]
    files: dict[str, bytes]  # dados/, dicionario.csv, resposta/
    private: dict[str, bytes]
    versions: dict


def csv_bytes(rows, header: tuple[str, ...]) -> bytes:
    target = io.StringIO()
    writer = csv.writer(target, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return target.getvalue().encode("utf-8")


def frame_bytes(frame: pd.DataFrame) -> bytes:
    """CSV com ponto decimal, sem índice e com precisão estável entre computadores."""
    return frame.to_csv(index=False, lineterminator="\n", float_format="%.10g").encode("utf-8")


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def publish(root: Path, contents: Contents, secrets: tuple[str, ...], keep: int) -> Path:
    """Grava tudo numa pasta temporária e troca o nome no fim. Falhou no meio: nada muda."""
    base = inside(root, FOLDER)
    base.mkdir(parents=True, exist_ok=True)
    target = base / contents.name
    if target.exists():
        raise GiiError(f"o pacote {contents.name} já existe", "Espere um minuto e gere de novo.")
    building = base / f".montando_{contents.name}"
    shutil.rmtree(building, ignore_errors=True)
    public = {d.path: d.text.encode("utf-8") for d in contents.documents} | contents.files
    public = {name: _clean(data, secrets) for name, data in public.items()}
    manifest = {
        "pacote": contents.name,
        "conhecido_ate": contents.known_at.isoformat(timespec="seconds"),
        **contents.versions,
        "arquivos": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            for name, data in sorted(public.items())
        },
    }
    public["manifesto.json"] = json_bytes(manifest)
    try:
        for name, data in (public | contents.private).items():
            path = building / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        zipped = building.with_suffix(".zip.tmp")
        _write_zip(zipped, contents.name, public)
        if zipped.stat().st_size > MAX_ZIP:
            zipped.unlink()
            raise GiiError("o pacote passou de 25 MB", "Avise na próxima conversa do projeto.")
        os.replace(building, target)
        os.replace(zipped, base / f"{contents.name}.zip")
    finally:
        shutil.rmtree(building, ignore_errors=True)
    _write_pointer(base, contents)
    _prune(base, keep)
    return target


def _clean(data: bytes, secrets: tuple[str, ...]) -> bytes:
    """Última barreira: chave e e-mail nunca saem, venha de onde vier (R11)."""
    if not any(s.encode("utf-8") in data for s in secrets if s):
        return data
    return redact(data.decode("utf-8"), secrets).encode("utf-8")


def _write_zip(path: Path, name: str, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for file, data in sorted(files.items()):
            info = zipfile.ZipInfo(f"{name}/{file}", ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)


def _write_pointer(base: Path, contents: Contents) -> None:
    pointer = {
        "pacote": contents.name,
        "conhecido_ate": contents.known_at.isoformat(timespec="seconds"),
    }
    temporary = base / f"{POINTER}.tmp"
    temporary.write_bytes(json_bytes(pointer))
    os.replace(temporary, base / POINTER)


def _prune(base: Path, keep: int) -> None:
    """Fica só com os mais recentes. O registro de previsões e as respostas ficam para sempre."""
    for old in list_packages(base.parent)[:-keep]:
        shutil.rmtree(old, ignore_errors=True)
        old.with_suffix(".zip").unlink(missing_ok=True)


# ------------------------------------------------------------------------- leitura


def list_packages(root: Path) -> list[Path]:
    """Pacotes publicados, do mais antigo ao mais novo."""
    base = root / FOLDER
    return sorted(p for p in base.glob("GII_*") if p.is_dir() and (p / "manifesto.json").is_file())


def current_package(root: Path) -> Path | None:
    pointer = root / FOLDER / POINTER
    if pointer.is_file():
        try:
            chosen = root / FOLDER / json.loads(pointer.read_text("utf-8"))["pacote"]
            if (chosen / "manifesto.json").is_file():
                return chosen
        except (ValueError, KeyError):
            pass  # ponteiro ilegível: vale o mais novo da pasta
    found = list_packages(root)
    return found[-1] if found else None


def read_manifest(folder: Path) -> dict:
    return json.loads((folder / "manifesto.json").read_text("utf-8"))


def read_facts(folder: Path) -> dict[str, float]:
    with (folder / "dados" / "fatos.csv").open(encoding="utf-8", newline="") as file:
        return {row["id"]: float(row["valor"]) for row in csv.DictReader(file)}


def read_refs(folder: Path) -> dict[str, str]:
    path = folder / "dados" / "indicadores.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as file:
        return {row["id"]: row["ref"] for row in csv.DictReader(file)}


def read_private(folder: Path, name: str) -> dict:
    path = folder / PRIVATE / name
    return json.loads(path.read_text("utf-8")) if path.is_file() else {}


def previous_package(root: Path, before: datetime) -> Previous | None:
    """Último pacote com dados anteriores a `before`."""
    for folder in reversed(list_packages(root)):
        known = datetime.fromisoformat(read_manifest(folder)["conhecido_ate"])
        if known < before:
            return Previous(folder.name, known, read_facts(folder), read_refs(folder))
    return None


def broken_files(folder: Path) -> list[str]:
    """Arquivos alterados ou apagados depois da publicação."""
    wrong = []
    for name, about in read_manifest(folder)["arquivos"].items():
        path = folder / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != about["sha256"]:
            wrong.append(name)
    return wrong
