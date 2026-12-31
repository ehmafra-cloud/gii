"""Acompanhamento ao vivo: cada estratégia registrada com a sua regra, sem retoque (seção 13.5)."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from gii.core.config import Strategy
from gii.core.paths import inside
from gii.evidence.stats import newey_west_t
from gii.forecast.ledger import append_record

FILE = "dados/estado/estrategias.jsonl"  # encadeado: linha antiga alterada é percebida


def read_rules(root: Path) -> list[dict]:
    path = inside(root, FILE)
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    return [json.loads(line) for line in lines if line.strip()]


def rule_code(strategy: Strategy) -> str:
    """Muda quando a regra muda. O nome e o texto podem mudar sem efeito."""
    rule = strategy.model_dump(include={"id", "tipo", "sinal", "filtro", "regra", "versao_regra"})
    return hashlib.sha256(json.dumps(rule, sort_keys=True).encode()).hexdigest()[:12]


def register_rules(
    root: Path, strategies: list[Strategy], known_at: datetime, existing: list[dict]
) -> int:
    """Registra só a regra que ainda não está no livro. A data é o começo da prova ao vivo."""
    path = inside(root, FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = {(r["estrategia"], r["regra"]) for r in existing}
    count = 0
    for s in strategies:
        if s.tipo != "texto" and (s.id, rule_code(s)) not in seen:
            entry = {"estrategia": s.id, "regra": rule_code(s), "versao": s.versao_regra,
                     "desde": known_at.isoformat(timespec="seconds")}  # fmt: skip
            append_record(path, entry)
            count += 1
    return count


def live_result(
    strategy: Strategy, existing: list[dict], months: pd.PeriodIndex, excess: np.ndarray
) -> tuple[float, float]:
    """(t, anos) só dos meses que começaram depois do registro desta regra."""
    code = rule_code(strategy)
    since = [r["desde"] for r in existing if r["estrategia"] == strategy.id and r["regra"] == code]
    if not since:
        return 0.0, 0.0
    start = pd.Timestamp(min(since)).tz_localize(None).to_period("M")
    mine = excess[np.asarray(months > start)]
    if len(mine) < 2:
        return 0.0, len(mine) / 12
    size = float(np.std(mine, ddof=1))
    simple = float(mine.mean() / size * np.sqrt(len(mine))) if size > 1e-12 else 0.0
    return (newey_west_t(mine) if len(mine) >= 12 else simple), len(mine) / 12
