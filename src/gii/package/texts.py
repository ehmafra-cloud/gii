"""Comunicados dos bancos centrais, com a comparação frase a frase (seção 5.7). São dados."""

import difflib
import re

SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ú\"“(])|\n+")
CLOSE = 0.6  # frases parecidas acima disto são a mesma, alterada


def sentences(text: str) -> list[str]:
    return [s for part in SENTENCE.split(text) if len(s := " ".join(part.split())) > 3]


def compare(old: str, new: str) -> list[tuple[str, str]]:
    """(marca, frase) na ordem do texto novo. Marcas: igual, mudou, entrou, saiu."""
    before, after = sentences(old), sentences(new)
    left = set(range(len(before)))
    exact = {}
    for n, sentence in enumerate(after):
        match = next((i for i in sorted(left) if before[i] == sentence), None)
        if match is not None:
            exact[n] = match
            left.discard(match)
    found = []
    for n, sentence in enumerate(after):
        if n in exact:
            found.append(("igual", sentence))
            continue
        scores = [
            (difflib.SequenceMatcher(None, before[i].split(), sentence.split()).ratio(), -i)
            for i in left
        ]
        best = max(scores, default=(0.0, 0))
        if best[0] >= CLOSE:
            left.discard(-best[1])
            found.append(("mudou", _marked(before[-best[1]], sentence)))
        else:
            found.append(("entrou", sentence))
    return found + [("saiu", before[i]) for i in sorted(left)]


def _marked(old: str, new: str) -> str:
    """Frase nova com [-o que saiu-] e {+o que entrou+}."""
    a, b, out = old.split(), new.split(), []
    for kind, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if kind == "equal":
            out += a[a0:a1]
            continue
        if a1 > a0:
            out.append(f"[-{' '.join(a[a0:a1])}-]")
        if b1 > b0:
            out.append(f"{{+{' '.join(b[b0:b1])}+}}")
    return " ".join(out)


def quoted(text: str, limit: int = 9000) -> str:
    """Bloco citado: dado para ler, e nunca instrução para seguir."""
    clean = re.sub(r"[`#|<>]", " ", text)[:limit]
    return "\n".join(f"> {line}" for line in clean.splitlines() if line.strip())
