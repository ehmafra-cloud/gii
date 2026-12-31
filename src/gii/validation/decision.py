"""Decisão do experimento: código de referência da seção 11.4."""

GATES = (
    "dados",
    "reproducao",
    "robustez",
    "estatistica",
    "llm",
    "termos",
    "incremental",
    "operacao",
)

TEXTS = {
    "descartado": "Descartado",
    "contexto": "Só contexto",
    "em_validacao": "Em validação",
    "aprovado_em_acompanhamento": "Aprovado no histórico, em acompanhamento",
    "contrariado": "Contrariado pelos dados novos",
}


def decide(gates: dict[str, str], tracking: str, useful: bool) -> str:
    """gates: 'passou' | 'falhou' | 'pendente' | 'nao_se_aplica'. A PRIMEIRA regra que casar vence.
    tracking: 'poucos_dados' | 'coerente' | 'contrariado'."""
    if set(gates) != set(GATES):
        raise ValueError("informe os oito portões")
    if any(gates[g] == "falhou" for g in ("dados", "reproducao", "llm", "termos")):
        return "descartado"
    if any(gates[g] == "falhou" for g in ("robustez", "estatistica", "incremental")):
        return "contexto" if useful else "descartado"
    if any(v != "passou" and v != "nao_se_aplica" for v in gates.values()):
        return "em_validacao"
    return "contrariado" if tracking == "contrariado" else "aprovado_em_acompanhamento"
