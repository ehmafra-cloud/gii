"""Registro de previsões em corrente: alterar ou apagar uma linha antiga aparece (Anexo A.11)."""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from filelock import FileLock

from gii.core.paths import inside

FILE = "dados/estado/previsoes.jsonl"
OUTCOMES = "dados/estado/resultados_previsoes.jsonl"
AUTHORS = ("regua", "maquina", "ia")


@dataclass(frozen=True)
class Prediction:
    """Faixa (p10, p50, p90) ou probabilidade de um evento."""

    alvo: str
    data_alvo: str  # AAAA-MM
    autor: str
    pacote: str
    origem: str  # instante conhecido pelo pacote
    inicio: float | None = None  # valor na origem: os eventos de alta e queda partem dele
    p10: float | None = None
    p50: float | None = None
    p90: float | None = None
    prob: float | None = None
    motivo: str = ""

    @property
    def key(self) -> tuple[str, str, str, str]:
        return self.pacote, self.autor, self.alvo, self.data_alvo


def append_record(path: Path, record: dict) -> None:
    """Uma linha por registro. Cada linha guarda o código da anterior."""
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    record = {**record, "anterior": json.loads(lines[-1])["codigo"] if lines else "inicio"}
    body = json.dumps(record, ensure_ascii=False, sort_keys=True)
    record["codigo"] = hashlib.sha256(body.encode()).hexdigest()
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def first_broken_line(path: Path) -> int | None:
    """Número da primeira linha alterada, ou None se o registro está íntegro."""
    if not path.exists():
        return None
    previous = "inicio"
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        try:
            record = json.loads(line)
            code = record.pop("codigo", None)
        except (ValueError, AttributeError):
            return number
        body = json.dumps(record, ensure_ascii=False, sort_keys=True)
        if record.get("anterior") != previous or hashlib.sha256(body.encode()).hexdigest() != code:
            return number
        previous = code
    return None


def _records(root: Path, name: str) -> list[dict]:
    path = inside(root, name)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def read_predictions(root: Path) -> list[Prediction]:
    names = Prediction.__dataclass_fields__
    return [
        Prediction(**{k: v for k, v in record.items() if k in names})
        for record in _records(root, FILE)
    ]


def register(root: Path, predictions: list[Prediction]) -> int:
    """Acrescenta as que ainda não estão lá. A mesma previsão não entra duas vezes."""
    path = inside(root, FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{path}.lock"):
        known = {p.key for p in read_predictions(root)}
        added = 0
        for prediction in predictions:
            if prediction.key in known:
                continue
            values = {k: v for k, v in asdict(prediction).items() if v is not None}
            append_record(path, values)
            known.add(prediction.key)
            added += 1
    return added


def read_outcomes(root: Path) -> dict[tuple[str, str, str], float]:
    """(alvo, data-alvo, pacote) -> valor. O pacote conta porque alta e queda partem da origem."""
    return {(r["alvo"], r["data_alvo"], r["pacote"]): r["valor"] for r in _records(root, OUTCOMES)}


def record_outcomes(root: Path, found: list[dict]) -> int:
    """found: alvo, data_alvo, pacote, valor e conhecido_em. O primeiro resultado é definitivo."""
    path = inside(root, OUTCOMES)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{path}.lock"):
        known = set(read_outcomes(root))
        added = 0
        for entry in found:
            key = entry["alvo"], entry["data_alvo"], entry["pacote"]
            if key not in known:
                append_record(path, entry)
                known.add(key)
                added += 1
    return added
