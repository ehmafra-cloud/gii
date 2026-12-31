"""Contradições: compara os fatos do pacote com as regras de configs/contradicoes.yaml."""

import operator
import re

from gii.core.config import CONDITION, Contradiction
from gii.package.facts import Book, number

_COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def evaluate(rule: Contradiction, book: Book) -> list[str] | None:
    """Os números que confirmam a regra. None: não vale hoje, ou falta um dos dados."""
    seen = []
    for text in rule.quando:
        match = re.fullmatch(CONDITION, text)
        fact = book.facts.get(match["fato"])
        if fact is None or not _COMPARE[match["sinal"]](fact.value, float(match["valor"])):
            return None
        seen.append(f"{fact.id} = {number(fact.value, fact.places)}")
    return seen


def missing_facts(rules: list[Contradiction], book: Book) -> list[str]:
    """Regras que não puderam ser conferidas por falta de dado."""
    return [
        rule.id
        for rule in rules
        if any(re.fullmatch(CONDITION, t)["fato"] not in book.facts for t in rule.quando)
    ]
