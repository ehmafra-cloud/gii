"""Perguntas de controle: medem se a IA leu e entendeu o pacote (seções 14.5 e 15.6)."""

import csv
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from gii.engine.study import Study
from gii.features.indicators import Item

SIZE = 40


@dataclass(frozen=True)
class Question:
    text: str
    answer: str | float
    tolerance: float = 0.0

    def right(self, given: str | float) -> bool:
        if isinstance(self.answer, str):
            return str(given).strip().lower() == self.answer.lower()
        try:
            value = float(str(given).replace(",", "."))
        except ValueError:
            return False
        return abs(value - self.answer) <= self.tolerance + 1e-9


def control_questions(study: Study) -> dict[str, tuple[str, str | float]]:
    """Três perguntas curtas, com as respostas guardadas fora do ZIP."""
    found: dict[str, tuple[str, str | float]] = {}
    top: Item | None = study.get("mais_bits")
    if top is not None:
        found["C1"] = ("Qual indicador tem mais bits em 02?", top.spec.id)
    shown = sorted(study.get("painel", ()))
    if shown:
        pick = shown[int(sha256(study.name.encode()).hexdigest(), 16) % len(shown)]
        item = study.panel.items[pick]
        found["C2"] = (f"Qual a referência (ref) de {pick}?", item.ref_text)
    active = float(len(study.get("contradicoes", ())))
    found["C3"] = ("Quantas contradições ativas há em 05?", active)
    return found


def build_quiz(folder: Path) -> list[Question]:
    """Quarenta perguntas com resposta conhecida, tiradas do próprio pacote. Sempre as mesmas."""
    with (folder / "dados" / "indicadores.csv").open(encoding="utf-8", newline="") as file:
        rows = [r for r in csv.DictReader(file)]
    shown = _panel_ids(folder)
    rows = [r for r in rows if r["id"] in shown]
    questions: list[Question] = []

    def ask(field: str, what: str, tolerance: float) -> None:
        for row in rows:
            if row.get(field):
                text = f"{what} de {row['id']}?"
                questions.append(Question(text, float(row[field]), tolerance))

    ask("pct", "Qual o percentil (pct)", 1.0)
    ask("valor", "Qual o valor", 0.0)
    for row in rows:
        questions.append(Question(f"Qual a referência de {row['id']}?", row["ref"]))
        questions.append(Question(f"Qual a confiabilidade de {row['id']}?", row["confiabilidade"]))
    questions = [q if q.tolerance or isinstance(q.answer, str) else _rounded(q) for q in questions]
    questions.sort(key=lambda q: sha256(q.text.encode()).hexdigest())
    control = json.loads((folder / "interno" / "controle.json").read_text("utf-8"))
    first = [Question(q, a) for q, a in control.values()]
    return [*first, *questions][:SIZE]


def _rounded(question: Question) -> Question:
    """Aceita o arredondamento mostrado na tabela."""
    size = abs(float(question.answer))
    step = 1.0 if size >= 1000 else 0.1 if size >= 100 else 0.01 if size >= 1 else 0.001
    return Question(question.text, question.answer, step)


def _panel_ids(folder: Path) -> set[str]:
    lines = (folder / "01_painel.md").read_text("utf-8").splitlines()
    return {line.split("|")[1] for line in lines if line.startswith("|") and line.count("|") > 5}
