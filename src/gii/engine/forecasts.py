"""Passo das previsões: calcula, escreve os trechos do pacote e prepara o registro."""

import pandas as pd

from gii.data.state import State
from gii.engine.study import Study
from gii.forecast.engine import Forecast, Forecaster
from gii.forecast.events import EventChance, event_chances
from gii.forecast.ledger import Prediction, read_outcomes, read_predictions
from gii.forecast.scoring import scoreboard
from gii.package.facts import Column, Origin, Table

FORECAST_COLUMNS = [
    Column("un"),
    Column("p10"),
    Column("p50"),
    Column("p90"),
    Column("regua"),
    Column("ganho", "% do erro da régua", 0, True),
    Column("acerto80", "% das faixas passadas", 0),
    Column("hist"),
    Column("conf"),
]
UNITS = {"variacao": "% até a data", "variacao_anual": "% em 4 trimestres"}


def run_forecasts(study: Study, forecaster: Forecaster) -> None:
    """Uma previsão por alvo e horizonte. Alvo sem história vira lacuna."""
    found: list[Forecast] = []
    for target in study.config.targets.alvos:
        mine = forecaster.run(target)
        if not mine:
            study.gap("Previsões", target.nome, "sem história suficiente do indicador")
        found.extend(mine)
    study.results["previsoes"] = found
    study.results["eventos"] = event_chances(
        forecaster.history, study.config.targets.eventos, study.stamp
    )


def write_forecasts(study: Study) -> None:
    found: list[Forecast] = study.get("previsoes", [])
    if found:
        table = Table(study.book, FORECAST_COLUMNS)
        rows = []
        for f in found:
            item = study.panel.items.get(f.target.indicador)
            unit = UNITS.get(f.target.medida, item.spec.un if item else "")
            source = " + ".join(item.sources) if item else "b3_cotahist"
            origin = Origin(f.date, source, f"previsão: {f.model}", f.grade, f.history)
            gain = "sem ganho" if not f.wins else 100 * f.gain
            cells = {
                "alvo": f.target.id,
                "data": f.date,
                "un": unit,
                "p10": f.p10,
                "p50": f.p50,
                "p90": f.p90,
                "regua": f.baseline if f.wins else None,
                "ganho": gain,
                "n": float(f.tests),
                "acerto80": 100 * f.covered if f.covered is not None else None,
                "hist": f.history,
                "modelo": f.model,
                "conf": f.grade,
            }
            table.add(f.id, cells, origin, unit)
            rows.append({"id": f.id, **{k: v for k, v in cells.items()}, "p_valor": f.p_value})
        body = (
            "O fim do código é o mês previsto. Faixa de 80%: p10 a p90. `sem ganho`: vale a régua, "
            "a regra simples. `acerto80`: quantas faixas passadas contiveram o valor. `hist`: tipo "
            f"de história do teste (pseudo é otimista).\n\n{table.text()}"
        )
        study.section("03_previsoes_e_cenarios", 0, "Previsões", body, essential=True)
        study.data["previsoes"] = pd.DataFrame(rows)
    chances: list[EventChance] = study.get("eventos", [])
    if chances:
        columns = [
            Column("data"),
            Column("usada", "%", 0),
            Column("historia", "%", 0),
            Column("modelo", "%", 0),
        ]
        table = Table(study.book, columns)
        for c in chances:
            cells = {
                "data": c.date,
                "usada": 100 * c.used,
                "historia": 100 * c.base,
                "modelo": None if c.model is None else 100 * c.model,
            }
            table.add(c.event.id, cells, Origin(c.date, "", c.method, "C", "pseudo"), "%")
        body = (
            "Chance em %. Não somam 100: podem acontecer juntos. `historia`: em quantas janelas "
            f"passadas do mesmo tamanho aconteceu.\n\n{table.text()}"
        )
        study.section("03_previsoes_e_cenarios", 20, "Eventos de risco", body, essential=True)


def goals_file(study: Study) -> dict:
    """O que a IA pode prever, com o ponto de partida. É a base da conferência e do registro."""
    goals = [
        {
            "alvo": f.target.id,
            "data_alvo": f.date,
            "tipo": "faixa",
            "inicio": f.start,
            "p10": f.p10,
            "p50": f.p50,
            "p90": f.p90,
            "regua": [f.baseline_p10, f.baseline, f.baseline_p90],
        }
        for f in study.get("previsoes", [])
    ]
    goals += [
        {
            "alvo": c.event.id,
            "data_alvo": c.date,
            "tipo": "evento",
            "inicio": c.start,
            "prob": c.used,
            "regua": c.base,
        }
        for c in study.get("eventos", [])
    ]
    return {"alvos": goals}


def machine_predictions(study: Study) -> list[Prediction]:
    """Régua e máquina, para o registro."""
    common = {"pacote": study.name, "origem": study.known_at.isoformat(timespec="seconds")}
    found = []
    for goal in goals_file(study)["alvos"]:
        base = {
            "alvo": goal["alvo"],
            "data_alvo": goal["data_alvo"],
            "inicio": _short(goal["inicio"]),
            **common,
        }
        if goal["tipo"] == "evento":
            found.append(Prediction(**base, autor="regua", prob=_short(goal["regua"])))
            found.append(Prediction(**base, autor="maquina", prob=_short(goal["prob"])))
            continue
        low, middle, high = (_short(v) for v in goal["regua"])
        found.append(Prediction(**base, autor="regua", p10=low, p50=middle, p90=high))
        band = {k: _short(goal[k]) for k in ("p10", "p50", "p90")}
        found.append(Prediction(**base, autor="maquina", **band))
    return found


def _short(value: float) -> float:
    return round(float(value), 6)


def reply_guide(study: Study) -> str:
    """resposta/modelo.md: os alvos aceitos e como preencher o bloco."""
    lines = []
    for goal in goals_file(study)["alvos"]:
        if goal["tipo"] == "evento":
            lines.append(f"- {goal['alvo']} (prob, de 0 a 1; data_alvo {goal['data_alvo']})")
        else:
            now = f"hoje {goal['inicio']:.4g}"
            lines.append(f"- {goal['alvo']} (p10, p50, p90; data_alvo {goal['data_alvo']}; {now})")
    names = {t.id: t.nome for t in study.config.targets.alvos}
    names |= {e.id: e.nome for e in study.config.targets.eventos}
    used = sorted({g["alvo"] for g in goals_file(study)["alvos"]})
    about = "\n".join(f"- {name}: {names[name]}" for name in used if name in names)
    goals = "\n".join(lines)
    return GUIDE.format(package=study.name, about=about, goals=goals)


GUIDE = """# Bloco técnico da resposta

Escreva a análise para o usuário e, no fim, um único bloco JSON como este. O GII lê só o bloco.

```json
{{
  "esquema": "gii-resposta/1",
  "pacote": "{package}",
  "modelo": "nome do modelo de IA",
  "codigos_lidos": {{"00": "XXXX", "01": "XXXX", "02": "XXXX", "03": "XXXX", "04": "XXXX",
                    "05": "XXXX", "07": "XXXX"}},
  "controle": {{"C1": "", "C2": "", "C3": 0}},
  "citados": {{"br_ipca_12m.valor": 0.0}},
  "cenarios": {{"br": {{"recessao": 0.0, "estagnacao_inflacao": 0.0, "desaceleracao_alivio": 0.0,
                     "expansao_pressao": 0.0, "expansao_alivio": 0.0}}}},
  "previsoes": [
    {{"alvo": "br_ipca_12m", "data_alvo": "AAAA-MM", "p10": 0.0, "p50": 0.0, "p90": 0.0,
      "motivo": "em uma frase"}},
    {{"alvo": "ev_ipca_acima_teto_12m", "prob": 0.0, "motivo": "em uma frase"}}
  ],
  "teses": [
    {{"id": "t1", "tema": "o que você defende", "direcao": "favorece", "horizonte_meses": 12,
      "confianca": 0.6, "a_favor": ["codigo.do_fato"], "contra": ["codigo.do_fato"],
      "invalida_se": {{"fato": "codigo.do_fato", "operador": ">", "valor": 0.0}}}}
  ],
  "lacunas": ["o que faltou"]
}}
```

Regras: cenários de cada país somam 1. `citados` leva todos os números usados na resposta, como
estão no pacote. De 20 a 30 previsões, só com alvos e datas da lista abaixo. `invalida_se` usa um
código que existe em dados/fatos.csv.

## O que é cada alvo

{about}

## Alvos e datas aceitos

{goals}
"""


def write_scoreboard(study: Study, state: State) -> None:
    """Arquivo 07: placar dos autores e o que houve com as teses da última análise."""
    from gii.engine.scenarios import write_ai_scenarios
    from gii.reply.beliefs import judge, last_reply

    scores, weight = scoreboard(read_predictions(state.root), read_outcomes(state.root))
    if scores:
        columns = [
            Column("vencidas", "previsões", 0),
            Column("acerto80", "% das faixas", 0),
            Column("brier", "", 3),
            Column("dif_regua", "% da perda da régua", 0, True),
            Column("de", "%", 0, True),
            Column("ate", "%", 0, True),
            Column("leitura"),
        ]
        table = Table(study.book, columns, first="autor")
        for s in scores:
            cells = {
                "vencidas": float(s.due),
                "acerto80": 100 * s.covered if s.covered is not None else None,
                "brier": s.brier,
                "dif_regua": 100 * s.gap if s.gap is not None else None,
                "de": 100 * s.low if s.low is not None else None,
                "ate": 100 * s.high if s.high is not None else None,
                "leitura": "" if s.author == "regua" else s.verdict,
            }
            origin = Origin(method="placar das previsões vencidas")
            table.add(f"placar_{s.author}", cells, origin)
        body = (
            "Diferença negativa = erra menos que a régua. Intervalo de 90%.\n\n"
            f"{table.text()}\n\nPeso atual da IA na previsão combinada: {100 * weight:.0f}%."
        )
        study.section("07_crencas_e_placar", 0, "Placar", body, essential=True)
    else:
        text = "Nenhuma previsão venceu até agora. Parta das taxas de base e da régua."
        study.section("07_crencas_e_placar", 0, "Placar", text, essential=True)
    last = last_reply(state.root, study.known_at)
    if last is None:
        text = "Ainda não há análise anterior registrada."
        study.section("07_crencas_e_placar", 10, "Última análise", text)
        return
    reply, received = last
    facts = {name: fact.value for name, fact in study.book.facts.items()}
    lines = [f"Análise de {received:%Y-%m-%d}, sobre {reply.pacote}."]
    for belief in judge(reply, received, facts, study.known_at):
        breaker = belief.thesis.invalida_se
        now = f"hoje {belief.now:.4g}" if belief.now is not None else "sem dado hoje"
        lines.append(
            f"- {belief.thesis.id} ({belief.thesis.tema}): {belief.state}. Cai se "
            f"{breaker.fato} {breaker.operador} {breaker.valor:g}; {now}."
        )
    for country, chances in sorted(reply.cenarios.items()):
        parts = ", ".join(f"{name} {100 * p:.0f}%" for name, p in chances.items())
        lines.append(f"- Cenários de {country} naquela análise: {parts}.")
    study.section("07_crencas_e_placar", 10, "Última análise", "\n".join(lines))
    if "br" in reply.cenarios:
        write_ai_scenarios(study, reply.cenarios["br"], f"{received:%Y-%m-%d}")
