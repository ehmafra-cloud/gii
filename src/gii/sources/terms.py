"""Aceite dos termos de uso e estado de cada fonte (seção 6.2).

O aceite é sempre do usuário. Nada neste programa grava um aceite por conta própria.
"""

from enum import StrEnum

from gii.core.config import ActiveSource, BlockedSource, EnvSettings, ManualSource, Source
from gii.core.errors import GiiError
from gii.data.state import State, after_purges

QUESTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "automation": (
        "Posso baixar por programa?",
        {"yes": "Sim", "no": "Não", "unknown": "Não sei"},
    ),
    "storage": (
        "Posso guardar os dados?",
        {
            "permanent": "Sim, sem prazo",
            "license_bound": "Só enquanto a licença durar",
            "forbidden": "Não",
            "unknown": "Não sei",
        },
    ),
    "ml_training": (
        "Posso treinar modelos?",
        {"yes": "Sim", "no": "Não", "unknown": "Não sei"},
    ),
}
ENABLE_QUESTION = ("Quer capturar esta fonte?", {"yes": "Sim", "no": "Não"})


class SourceStatus(StrEnum):
    BLOCKED = "Bloqueada"
    OFF = "Desligada"
    BY_HAND = "Você baixa"
    PENDING = "Pendente"
    FORBIDDEN = "Impedida pelos termos"
    MISSING_KEY = "Falta a chave"
    MANUAL = "Só manual"
    RELEASED = "Liberada"


REASONS = {
    SourceStatus.BLOCKED: "Os termos não permitem. Não há conector.",
    SourceStatus.BY_HAND: "Você baixa o arquivo no navegador, e o GII só lê o seu arquivo.",
    SourceStatus.OFF: "Fonte opcional que você não ligou.",
    SourceStatus.PENDING: "Falta o seu aceite, ou a página dos termos mudou de endereço.",
    SourceStatus.FORBIDDEN: "Você respondeu que não pode, ou não sabe se pode, guardar os dados.",
    SourceStatus.MISSING_KEY: "A chave desta fonte não está no arquivo .env.",
    SourceStatus.MANUAL: "Só captura quando você pede, com: gii fetch",
    SourceStatus.RELEASED: "Entra em toda atualização.",
}


def reason(source: Source, status: SourceStatus) -> str:
    if isinstance(source, ActiveSource) and source.consulta == "na_hora":
        if status == SourceStatus.RELEASED:
            return "Consultada só quando você abre a Carteira. Nada é gravado."
        if status == SourceStatus.FORBIDDEN:
            return "Você respondeu que o programa não pode consultar, ou não sabe se pode."
    return REASONS[status]


def refuse_unavailable(source: Source) -> None:
    if isinstance(source, BlockedSource):
        raise GiiError(f"{source.nome}: fonte bloqueada", source.motivo)
    if isinstance(source, ManualSource):
        raise GiiError(f"{source.nome}: não precisa de aceite aqui", f"Baixe em {source.pagina}")


def questions_for(source: ActiveSource) -> dict[str, tuple[str, dict[str, str]]]:
    if source.consulta == "na_hora":  # nada é guardado nem usado em treino
        return {"automation": QUESTIONS["automation"]}
    if source.situacao == "opcional":
        return {"enabled": ENABLE_QUESTION, **QUESTIONS}
    return QUESTIONS


def acknowledge(state: State, source: Source, answers: dict[str, str]) -> dict:
    """Grava as respostas do usuário como uma linha nova. Vale a última."""
    refuse_unavailable(source)
    questions = questions_for(source)
    if set(answers) != set(questions):
        raise GiiError("responda a todas as perguntas antes de confirmar")
    for name, value in answers.items():
        if value not in questions[name][1]:
            raise GiiError(f"resposta inválida em {name}: {value}")
    return state.append(
        "termos", {"source_id": source.id, "terms_url": source.termos_url, **answers}
    )


def latest_acks(records: list[dict]) -> dict[str, dict]:
    return {record["source_id"]: record for record in records if "source_id" in record}


def current_acks(state: State) -> dict[str, dict]:
    """Aceites em vigor. Um expurgo encerra o aceite anterior a ele."""
    return latest_acks(after_purges(state.read("termos"), state.read("expurgos")))


def source_status(source: Source, ack: dict | None, env: EnvSettings) -> SourceStatus:
    """Estado calculado, nunca digitado. A primeira condição que servir vale."""
    if isinstance(source, BlockedSource):
        return SourceStatus.BLOCKED
    if isinstance(source, ManualSource):
        return SourceStatus.BY_HAND
    if source.situacao == "opcional" and (ack or {}).get("enabled") != "yes":
        return SourceStatus.OFF
    if ack is None or ack.get("terms_url") != source.termos_url:
        return SourceStatus.PENDING
    if source.consulta == "na_hora":
        allowed = ack.get("automation") == "yes"
        return SourceStatus.RELEASED if allowed else SourceStatus.FORBIDDEN
    if ack.get("storage") not in ("permanent", "license_bound"):
        return SourceStatus.FORBIDDEN
    if source.chave and not env.has_key(source.chave):
        return SourceStatus.MISSING_KEY
    if ack.get("automation") != "yes":
        return SourceStatus.MANUAL
    return SourceStatus.RELEASED
