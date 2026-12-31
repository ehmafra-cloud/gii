"""Teses: hipótese, evidências e prazo, em versões que nunca mudam (E12)."""

import json
import os
import re
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from pathlib import Path

from filelock import FileLock

from gii.core.errors import GiiError
from gii.core.paths import inside
from gii.data.state import State
from gii.sources.brazil import series_slug

FOLDER = "dados/estado/teses"
ANSWERS = {"sim": "Sim", "em_parte": "Em parte", "nao": "Não", "nao_da_para_saber": "Indeterminado"}
QUESTIONS = {
    "cenario": "O cenário ocorreu?",
    "preco": "O preço reagiu?",
    "ganho": "Houve ganho líquido?",
}
REQUIRED = {
    "titulo": "título",
    "hipotese": "hipótese principal",
    "concorrente": "hipótese concorrente",
    "invalidacao": "critério de invalidação",
    "referencia": "referência",
}


@dataclass(frozen=True)
class Thesis:
    titulo: str
    hipotese: str
    concorrente: str  # outra explicação para os mesmos fatos
    a_favor: str
    contra: str
    invalidacao: str
    vencimento: str  # AAAA-MM-DD
    referencia: str  # com o que comparar o resultado
    fontes: str
    avaliacao: dict | None = None
    id: str = ""
    versao: int = 0
    gravada_em: str = ""

    @property
    def due(self) -> date:
        return date.fromisoformat(self.vencimento)

    def state(self, today: date) -> str:
        if self.avaliacao:
            return "avaliada"
        return "vencida" if self.due <= today else "aberta"


def _check(thesis: Thesis) -> None:
    missing = [label for name, label in REQUIRED.items() if not getattr(thesis, name).strip()]
    if missing:
        raise GiiError(f"falta preencher: {', '.join(missing)}", "Nada foi gravado.")
    try:
        date.fromisoformat(thesis.vencimento)
    except ValueError as exc:
        raise GiiError("a data de vencimento é inválida") from exc
    if thesis.avaliacao is not None and (
        set(thesis.avaliacao) - {"comentario"} != set(QUESTIONS)
        or any(thesis.avaliacao[name] not in ANSWERS for name in QUESTIONS)
    ):
        raise GiiError("responda às três perguntas da avaliação", "Nada foi gravado.")


def save_thesis(state: State, thesis: Thesis) -> Thesis:
    """Sem `id`, cria a tese. Com `id`, acrescenta uma versão. Nada é sobrescrito."""
    _check(thesis)
    now = state.clock.now()
    base = inside(state.root, FOLDER)
    base.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{base / 'teses'}.lock"):
        identifier = thesis.id
        if not identifier:
            slug = re.sub(r"[^a-z0-9-]", "", series_slug(thesis.titulo))[:40].strip("-") or "tese"
            identifier = f"{now:%Y%m%dT%H%M%S}-{slug}"
        folder = inside(state.root, f"{FOLDER}/{identifier}")
        if bool(thesis.id) != folder.is_dir():
            raise GiiError("a tese já existe ou não foi encontrada", "Tente de novo.")
        folder.mkdir(exist_ok=True)
        number = len(list(folder.glob("v*.json"))) + 1
        saved = replace(
            thesis,
            id=identifier,
            versao=number,
            gravada_em=now.isoformat(timespec="microseconds"),
        )
        path = folder / f"v{number:04d}.json"
        temporary = path.with_name(path.name + ".tmp")
        text = json.dumps({**asdict(saved), "run_id": state.run_id}, ensure_ascii=False, indent=2)
        temporary.write_bytes(text.encode("utf-8"))
        os.replace(temporary, path)
    return saved


def list_versions(root: Path, identifier: str, known_at: datetime | None = None) -> list[Thesis]:
    found = []
    for path in sorted((root / FOLDER / identifier).glob("v*.json")):
        data = json.loads(path.read_text("utf-8"))
        data.pop("run_id", None)
        thesis = Thesis(**data)
        if known_at is None or datetime.fromisoformat(thesis.gravada_em) <= known_at:
            found.append(thesis)
    return found


def list_theses(root: Path, known_at: datetime | None = None) -> list[Thesis]:
    """Última versão de cada tese, por vencimento."""
    base = root / FOLDER
    folders = [p for p in base.iterdir() if p.is_dir()] if base.is_dir() else []
    versions = [list_versions(root, folder.name, known_at) for folder in folders]
    return sorted((v[-1] for v in versions if v), key=lambda t: (t.vencimento, t.id))
