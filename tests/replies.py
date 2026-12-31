"""Uma resposta de IA em ordem, para os testes."""

import json

from gii.package.publish import read_facts, read_private
from gii.reply.check import goal_table

EVEN = {
    "recessao": 0.1,
    "estagnacao_inflacao": 0.2,
    "desaceleracao_alivio": 0.3,
    "expansao_pressao": 0.2,
    "expansao_alivio": 0.2,
}


def good_block(folder) -> dict:
    codes = read_private(folder, "codigos.json")
    control = read_private(folder, "controle.json")
    facts = read_facts(folder)
    goals = goal_table(folder)
    limit = round(facts["br_dolar.valor"] * 1.5, 1)
    ipca = next(date for name, date in sorted(goals) if name == "br_ipca_12m")
    return {
        "esquema": "gii-resposta/1",
        "pacote": folder.name,
        "modelo": "teste",
        "codigos_lidos": {name[:2]: code for name, code in codes.items()},
        "controle": {name: answer for name, (_, answer) in control.items()},
        "citados": {"br_ipca_12m.valor": round(facts["br_ipca_12m.valor"], 2)},
        "cenarios": {"br": dict(EVEN)},
        "previsoes": [
            {"alvo": "br_ipca_12m", "data_alvo": ipca, "p10": 3, "p50": 4, "p90": 5},
            {"alvo": "ev_selic_cai_3m", "prob": 0.4, "motivo": "x"},
        ],
        "teses": [
            {
                "id": "t1",
                "tema": "Selic cai",
                "horizonte_meses": 12,
                "confianca": 0.6,
                "invalida_se": {
                    "fato": "br_dolar.valor",
                    "operador": ">",
                    "valor": limit,
                },
            }
        ],
    }


def answer(block: dict, prose: str = "Análise.") -> str:
    return f"{prose}\n\n```json\n{json.dumps(block, ensure_ascii=False)}\n```\n"
