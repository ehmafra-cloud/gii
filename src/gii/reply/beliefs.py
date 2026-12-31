"""A última análise aceita e o que aconteceu com cada tese dela (seção 15.5)."""

import json
import operator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from gii.reply.check import REPLIES
from gii.reply.schema import Reply, Thesis

_COMPARE = {">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le}


@dataclass(frozen=True)
class Belief:
    thesis: Thesis
    state: str  # "de pé", "invalidada", "vencida" ou "sem dado"
    now: float | None


def list_replies(root: Path) -> list[Path]:
    """Respostas aceitas, da mais antiga à mais nova."""
    folder = root / REPLIES
    return sorted(folder.glob("GII_*.json"), key=lambda p: p.stem.rpartition("_")[2])


def last_reply(root: Path, before: datetime | None = None) -> tuple[Reply, datetime] | None:
    for path in reversed(list_replies(root)):
        saved = json.loads(path.read_text("utf-8"))
        when = datetime.fromisoformat(saved["recebida_em"])
        if before is None or when < before:
            return Reply.model_validate(saved["resposta"]), when
    return None


def judge(reply: Reply, received: datetime, facts: dict[str, float], now: datetime) -> list[Belief]:
    """Confere a condição que derruba cada tese com os números de agora."""
    found = []
    for thesis in reply.teses:
        value = facts.get(thesis.invalida_se.fato)
        months = (now.year - received.year) * 12 + now.month - received.month
        if value is None:
            state = "sem dado"
        elif _COMPARE[thesis.invalida_se.operador](value, thesis.invalida_se.valor):
            state = "invalidada"
        else:
            state = "vencida" if months >= thesis.horizonte_meses else "de pé"
        found.append(Belief(thesis, state, value))
    return found
