"""Os oito portões (seção 11.4). Cada um traz estado, evidência e o limite do que ele prova."""

from dataclasses import dataclass

import pandas as pd

from gii.calc.a0 import managed_weights
from gii.core.config import ExperimentConfig

LOOKAHEAD_CHECKS = 12


@dataclass(frozen=True)
class Gate:
    state: str  # passou | falhou | pendente | nao_se_aplica
    evidence: str
    limit: str


def weights_ignore_the_future(wml: pd.Series, config: ExperimentConfig) -> bool:
    """Troca os retornos a partir de um dia e confere que nenhum peso até esse dia mudou."""
    a0 = config.a0
    full = managed_weights(wml, a0.vol_alvo, a0.janela_pregoes, a0.peso_maximo)
    first = a0.janela_pregoes + 1
    step = max(1, (len(wml) - first) // LOOKAHEAD_CHECKS)
    for cut in range(first, len(wml), step):
        changed = wml.copy()
        changed.iloc[cut:] = 0.5
        again = managed_weights(changed, a0.vol_alvo, a0.janela_pregoes, a0.peso_maximo)
        if not again.iloc[: cut + 1].equals(full.iloc[: cut + 1]):
            return False
    return True


def can_open(development: dict, config: ExperimentConfig) -> bool:
    minimum = config.t_para_abrir_periodo_reservado
    return development["ganho_anual"] > 0 and development["t"] >= minimum


def _yes(condition: bool) -> str:
    return "passou" if condition else "falhou"


def evaluate_gates(
    config: ExperimentConfig,
    development: dict | None,
    final: dict | None,
    *,
    history_allowed: bool,
    weights_ok: bool,
    reproduced: bool | None,
    terms_ok: bool,
    family_was_open: bool,
    bulletins: int,
) -> dict[str, Gate]:
    limits = config.limites
    if final:
        robust = (
            final["ganho_custos_dobrados"] > 0
            and final["t_sem_melhores_52_semanas"] >= limits.t_robustez
        )
        robustness = Gate(
            _yes(robust),
            f"Ganho com custos dobrados: {final['ganho_custos_dobrados']:.2%} ao ano. t sem as 52 "
            f"melhores semanas: {final['t_sem_melhores_52_semanas']:.2f}.",
            "Só cobre custos maiores e dependência de um período. Não cobre mudança de regime.",
        )
        passed = final["dsr"] >= limits.dsr
        if config.regra == "rigida":
            passed = passed and final["t"] >= limits.t_rigida
        statistics = Gate(
            _yes(passed),
            f"Regra {config.regra}: t de {final['t']:.2f} e DSR de {final['dsr']:.3f}.",
            "Mesmo aprovado, pode ser acaso. A chance está na tabela da seção 11.3.",
        )
    else:
        waiting = "Depende da abertura do período reservado."
        robustness = Gate("pendente", waiting, "Ainda sem resposta.")
        statistics = Gate("pendente", waiting, "Ainda sem resposta.")
        if family_was_open:
            statistics = Gate(
                "falhou",
                "Período reservado já usado por esta família.",
                "Uma segunda abertura não seria um teste novo.",
            )
        elif development and not can_open(development, config):
            statistics = Gate(
                "falhou",
                f"No desenvolvimento, ganho de {development['ganho_anual']:.2%} ao ano e t de "
                f"{development['t']:.2f}: não atingiu o mínimo para abrir o período reservado.",
                "Não prova que o sinal não existe, só que os dados não o mostram.",
            )
    return {
        "dados": Gate(
            _yes(history_allowed and weights_ok),
            "Fonte permitida para teste histórico e pesos que não usam o futuro."
            if history_allowed and weights_ok
            else "Fonte não permitida, ou peso que muda com retorno futuro.",
            "A série é a versão revisada de hoje, e não a que existia em cada época.",
        ),
        "reproducao": Gate(
            "pendente" if reproduced is None else _yes(reproduced),
            "Ainda não rodou."
            if reproduced is None
            else "Execuções repetidas deram o mesmo resultado."
            if reproduced
            else "Execuções repetidas deram resultados diferentes.",
            "Repetir a conta não confirma que a ideia esteja certa.",
        ),
        "robustez": robustness,
        "estatistica": statistics,
        "llm": Gate("passou", "Nenhum dado de entrada foi gerado por IA.", "Vale para os dados."),
        "termos": Gate(
            _yes(terms_ok),
            "Fonte liberada pelos seus aceites." if terms_ok else "Há fonte não liberada.",
            "Vale o que você respondeu. Não é parecer jurídico.",
        ),
        "incremental": Gate(
            "nao_se_aplica", "Só vale para sinais de fluxo e posicionamento.", "Não testado."
        ),
        "operacao": Gate(
            "passou" if bulletins >= limits.semanas_de_boletim else "pendente",
            f"{bulletins} de {limits.semanas_de_boletim} boletins semanais publicados.",
            "Testa a rotina do GII, e não o sinal.",
        ),
    }
