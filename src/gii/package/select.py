"""Orçamento de atenção: estima tokens e escolhe o que entra (Anexo A.11)."""

import math

RELIABILITY = {"A": 1.0, "B": 0.8, "C": 0.5, "D": 0.2}


def estimate_tokens(text):
    """Conta conservadora: 1,1 caractere por token em tabela e 2,2 em prosa."""
    table = sum(len(line) + 1 for line in text.splitlines() if line.startswith("|"))
    return math.ceil(table / 1.1 + (len(text) - table) / 2.2)


def choose_rows(rows, budget):
    """rows: id, core, importance (1 a 5), reliability (0 a 1), bits, twin (id parecido), tokens."""
    chosen = {r["id"] for r in rows if r["core"]}
    spent = sum(r["tokens"] for r in rows if r["core"])
    if spent > budget:
        raise ValueError("o núcleo obrigatório não cabe no orçamento")
    left = [r for r in rows if not r["core"]]
    while left:

        def worth(r):
            repeated = 0.3 if r.get("twin") in chosen else 1.0
            return r["importance"] * r["reliability"] * (1 + r["bits"] / 4) * repeated / r["tokens"]

        best = min(left, key=lambda r: (-worth(r), r["id"]))
        left.remove(best)
        if spent + best["tokens"] <= budget:
            chosen.add(best["id"])
            spent += best["tokens"]
    return chosen, spent
