"""Cofre de capturas. Código de referência da seção 5.2 da especificação."""

import gzip
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

SIDECAR = ".captura.json"


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def save_capture(
    root: Path,
    source_id: str,
    resource: str,
    ext: str,
    content: bytes,
    captured_at: datetime,
    url: str,
    run_id: str,
) -> Path | None:
    """Grava o bruto e o metadado. Devolve None se o conteúdo é igual ao da ÚLTIMA captura."""
    if captured_at.utcoffset() is None or captured_at.utcoffset().total_seconds() != 0:
        raise ValueError("captured_at precisa estar em UTC")
    if not re.fullmatch(r"[a-z0-9_-]+", resource):
        raise ValueError(f"nome de recurso inválido: {resource}")
    folder = root / "dados" / "brutos" / source_id / resource
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(content).hexdigest()
    stamp = captured_at.strftime("%Y%m%dT%H%M%S%fZ")
    earlier = sorted(folder.glob("*" + SIDECAR))  # o nome começa pelo instante: ordem = tempo
    if earlier:
        if stamp <= earlier[-1].name[: len(stamp)]:
            raise ValueError("captura fora de ordem: confira o relógio do computador")
        if json.loads(earlier[-1].read_text("utf-8"))["sha256"] == digest:
            return None
    packed = ext.endswith("zip")
    raw = folder / f"{stamp}_{digest[:12]}.{ext}{'' if packed else '.gz'}"
    _write_atomic(raw, content if packed else gzip.compress(content, mtime=0))
    meta = {
        "capture_id": f"{source_id}/{resource}/{stamp}",
        "source_id": source_id,
        "resource": resource,
        "captured_at": captured_at.isoformat(timespec="microseconds"),
        "sha256": digest,
        "bytes": len(content),
        "file": raw.name,
        "url": url,
        "run_id": run_id,
    }
    # O metadado é gravado por último: bruto sem metadado é captura interrompida e é ignorado.
    _write_atomic(
        raw.with_name(f"{stamp}_{digest[:12]}{SIDECAR}"),
        json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"),
    )
    return raw


def read_capture(sidecar: Path) -> tuple[dict, bytes]:
    meta = json.loads(sidecar.read_text("utf-8"))
    data = sidecar.with_name(meta["file"]).read_bytes()
    content = gzip.decompress(data) if meta["file"].endswith(".gz") else data
    if hashlib.sha256(content).hexdigest() != meta["sha256"]:
        raise ValueError(f"bruto corrompido: {meta['capture_id']}")
    return meta, content


def find_capture(root: Path, capture_id: str) -> Path:
    """Metadado de uma captura, a partir do código `fonte/recurso/instante`."""
    if not re.fullmatch(r"[a-z0-9_]+/[a-z0-9_-]+/\d{8}T\d{12}Z", capture_id):
        raise ValueError(f"código de captura inválido: {capture_id}")
    source_id, resource, stamp = capture_id.split("/")
    folder = root / "dados" / "brutos" / source_id / resource
    found = sorted(folder.glob(f"{stamp}_*{SIDECAR}"))
    if not found:
        raise FileNotFoundError(f"captura não encontrada: {capture_id}")
    return found[0]
