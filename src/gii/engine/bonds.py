"""Renda fixa do Brasil: o que cada título do Tesouro paga e quanto aguenta (seção 11)."""

import numpy as np
import pandas as pd

from gii.engine.study import Study
from gii.features.derived import MissingData
from gii.package.facts import Column, Origin, Table
from gii.scenarios.assets import DURATION
from gii.scenarios.partition import NAMES

KINDS = {"prefixado": ("pre", "Prefixado"), "ipca": ("ipca", "IPCA+")}
FRESH = 12  # dias: título sem taxa há mais tempo não está à venda
MOVES = (1.0, -1.0, 2.0, -2.0)
SHOWN = ("recessao", "expansao_pressao", "expansao_alivio")
RATE_OF = {"prefixado": ("prefixado_5a", 5.0), "ipca": ("ipca_10a", 10.0)}


def year_return(rate: float, later: float, years: float) -> float:
    """Retorno em 12 meses de um título sem cupom comprado a `rate` e reavaliado a `later`, em %."""
    left = max(years - 1, 0.0)
    if years <= 1:
        return 100 * ((1 + rate / 100) ** years - 1)
    return 100 * ((1 + rate / 100) ** years / (1 + later / 100) ** left - 1)


def cushion(carry: float, cash: float, years: float) -> float | None:
    """Quanto a taxa pode subir em 12 meses antes de o título perder do Tesouro Selic, em pontos."""
    left = years - 1
    return (carry - cash) / left if left >= 0.5 else None


def expected_cash(study: Study) -> float | None:
    """Selic média esperada para 12 meses, pelas previsões do GII."""
    now = study.value("br_selic")
    if now is None:
        return None
    points = {0: now}
    for f in study.get("previsoes", []):
        if f.target.id == "br_selic" and f.months <= 12:
            points[f.months] = f.p50
    x, y = zip(*sorted(points.items()), strict=True)
    return float(np.interp(np.arange(1, 13), x, y).mean())


def write_bonds(study: Study, tools) -> None:
    ev, today = tools.evaluator, study.stamp
    cash, inflation = expected_cash(study), study.value("br_focus_ipca_12m")
    if cash is None:
        study.gap("Renda fixa", "comparação com o Tesouro Selic", "sem a meta Selic")
        return
    supposed = "a do Focus"
    if inflation is None:
        inflation, supposed = (
            study.config.scenarios.brasil.meta_inflacao,
            "a meta, por falta do Focus",
        )
    columns = [
        Column("taxa", "% ao ano", 2), Column("pct", "0 a 100", 0), Column("parada", "% em 12 meses", 1),
        Column("folga", "pontos", 2, True), Column("mais1", "% em 12 meses", 1),
        Column("menos1", "% em 12 meses", 1),
        *(Column(n, "% em 12 meses", 1) for n in SHOWN), Column("liquido", "% em 12 meses", 1),
    ]  # fmt: skip
    table, rows = Table(study.book, columns), []
    tax = study.config.costs.bond_tax(365) / 100
    custody = study.config.costs.custodia_tesouro_pct
    for kind, (short, _) in KINDS.items():
        try:
            curve = ev.curve(kind)
        except MissingData as exc:
            study.gap("Renda fixa", f"títulos {kind}", str(exc))
            continue
        last = curve.index[-1]
        if (today - last).days > FRESH:
            study.gap("Renda fixa", f"títulos {kind}", f"a última taxa é de {last:%Y-%m-%d}")
            continue
        now = curve.iloc[-1].dropna()
        years = np.array([(m - last).days / 365.25 for m in now.index])
        rates = now.to_numpy("float64")
        shifts = _scenario_moves(study, kind)
        extra = inflation if kind == "ipca" else 0.0
        for maturity, term, rate in zip(now.index, years, rates, strict=True):
            if term < 1.0:
                continue
            later = float(np.interp(term - 1, years, rates))

            def gross(move: float, term=term, rate=rate, later=later, extra=extra) -> float:
                real = year_return(rate, later + move, term)
                return 100 * ((1 + real / 100) * (1 + extra / 100) - 1)

            carry = gross(0.0)
            history = _history(study, kind, term)
            place = None if history is None else 100 * float((history <= rate).mean())
            cells = {
                "taxa": rate,
                "pct": place,
                "parada": carry,
                "folga": cushion(carry, cash, term),
                "mais1": gross(1.0),
                "menos1": gross(-1.0),
                "liquido": carry * (1 - tax) - custody,
            }
            cells |= {n: gross(shifts[n]) for n in NAMES if n in shifts}
            name = f"tes_{short}_{maturity.year}"
            if name in {r["id"] for r in rows}:
                name = f"{name}_{maturity.month:02d}"
            origin = Origin(
                f"{last:%Y-%m-%d}", "tesouro_direto", "título sem cupom", "B", "mercado"
            )
            table.add(name, cells, origin)
            rows.append({"id": name, "vencimento": f"{maturity:%Y-%m-%d}", **cells,
                         "mais2": gross(2.0), "menos2": gross(-2.0)})  # fmt: skip
    if not rows:
        return
    study.data["tesouro"] = pd.DataFrame(rows)
    note = (
        f"Títulos sem cupom do Tesouro Direto, em 12 meses e antes do imposto. Referência: Tesouro "
        f"Selic a {cash:.1f}% no período. Nos IPCA+, a inflação suposta é {supposed}: {inflation:.1f}%. "
        "`parada`: a curva não muda. `folga`: quanto a taxa pode subir antes de perder do Tesouro "
        "Selic. `mais1` e `menos1`: a curva anda 1 ponto. `liquido`: `parada` depois do imposto de "
        f"{100 * tax:.1f}% e da custódia. Quem leva até o vencimento recebe a taxa contratada, "
        "aconteça o que acontecer no caminho."
    )
    body = f"{note}\n\n{table.text()}"
    study.section("juros_brasil", 0, "Títulos do Tesouro", body)
    study.section("04_oportunidades", 10, "Renda fixa: Tesouro", body, essential=True)


def _history(study: Study, kind: str, term: float) -> pd.Series | None:
    """Taxas passadas do prazo fixo mais próximo, para dizer se a de hoje é alta."""
    tenors = {"prefixado": {1: "1a", 2: "2a", 5: "5a"}, "ipca": {5: "5a", 10: "10a", 20: "20a"}}[
        kind
    ]
    near = min(tenors, key=lambda t: abs(np.log(t / term)))
    name = f"br_juro_{'pre' if kind == 'prefixado' else 'real'}_{tenors[near]}"
    values = study.panel.get(name)
    return values if values is not None and len(values) > 500 else None


def _scenario_moves(study: Study, kind: str) -> dict[str, float]:
    """Mudança da taxa em cada cenário, tirada do retorno que o cenário deu ao título de referência."""
    asset, _ = RATE_OF[kind]
    impact = next((i for i in study.get("impactos", []) if i.asset.id == asset), None)
    if impact is None or impact.draws is None:
        return {}
    middle = float(np.median(impact.draws))
    found = {}
    for n, name in enumerate(NAMES):
        value = impact.cell(n)
        if isinstance(value, float):
            found[name] = float(np.clip((middle - value) / DURATION[asset], -4, 4))
    return found
