"""Formato do bloco técnico. É a única parte da resposta que o programa lê (N15)."""

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from gii.core.errors import GiiError
from gii.package.facts import FACT_ID

SCHEMA = "gii-resposta/1"
SCENARIOS = (
    "recessao",
    "estagnacao_inflacao",
    "desaceleracao_alivio",
    "expansao_pressao",
    "expansao_alivio",
)
TOLERANCE = 0.01


class _Part(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class ReplyForecast(_Part):
    alvo: str = Field(max_length=80)
    data_alvo: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    p10: float | None = None
    p50: float | None = None
    p90: float | None = None
    prob: float | None = Field(default=None, ge=0, le=1)
    motivo: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def _one_kind(self) -> "ReplyForecast":
        band = (self.p10, self.p50, self.p90)
        if self.prob is not None:
            if any(v is not None for v in band):
                raise ValueError("use 'prob' ou a faixa p10, p50 e p90, e não os dois")
            return self
        if any(v is None for v in band):
            raise ValueError("faltam p10, p50 e p90, ou 'prob'")
        if not self.p10 <= self.p50 <= self.p90:
            raise ValueError("p10, p50 e p90 precisam estar em ordem crescente")
        return self


class Breaker(_Part):
    fato: str
    operador: Literal[">", "<", ">=", "<="]
    valor: float


class Thesis(_Part):
    id: str = Field(max_length=40)
    tema: str = Field(max_length=300)
    direcao: str = Field(default="", max_length=60)
    horizonte_meses: int = Field(ge=1, le=120)
    confianca: float = Field(ge=0, le=1)
    a_favor: list[str] = []
    contra: list[str] = []
    invalida_se: Breaker


class Reply(_Part):
    esquema: Literal["gii-resposta/1"]
    pacote: str = Field(pattern=r"^GII_\d{8}_\d{4}$")
    modelo: str = Field(default="", max_length=80)
    codigos_lidos: dict[str, str] = {}
    controle: dict[str, str | float | int] = {}
    citados: dict[str, float] = {}
    cenarios: dict[str, dict[str, float]] = {}
    previsoes: list[ReplyForecast] = Field(default=[], max_length=80)
    teses: list[Thesis] = Field(default=[], max_length=10)
    lacunas: list[str] = Field(default=[], max_length=40)


_FENCED = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def find_block(text: str) -> tuple[dict, str]:
    """O bloco técnico e o resto do texto. Nada fora do bloco vira comando."""
    for candidate in reversed(_FENCED.findall(text)):
        if SCHEMA in candidate:
            return _load(candidate), text.replace(candidate, "")
    place = text.find(f'"{SCHEMA}"')
    start = text.rfind("{", 0, place) if place >= 0 else -1
    if start < 0:
        raise GiiError(
            "não encontrei o bloco técnico na resposta",
            f'Peça ao Claude: "gere o bloco técnico no formato {SCHEMA}" e cole de novo.',
        )
    try:
        value, end = json.JSONDecoder().raw_decode(text[start:])
    except ValueError as exc:
        raise _broken(exc) from exc
    return value, text[:start] + text[start + end :]


def _load(text: str) -> dict:
    try:
        return json.loads(text)
    except ValueError as exc:
        raise _broken(exc) from exc


def _broken(exc: ValueError) -> GiiError:
    return GiiError(
        f"o bloco técnico está incompleto ou quebrado ({exc})",
        "Copie o bloco inteiro, da primeira à última chave, e cole de novo.",
    )


def parse_reply(block: dict) -> Reply:
    try:
        return Reply.model_validate(block)
    except ValidationError as exc:
        details = []
        for error in exc.errors()[:8]:
            where = ".".join(str(p) for p in error["loc"]) or "bloco"
            details.append(f"{where}: {_reason(error)}")
        raise GiiError(
            "o bloco técnico tem campos fora do formato: " + "; ".join(details),
            "Cole esta mensagem para o Claude e peça o bloco corrigido.",
        ) from exc


def _reason(error: dict) -> str:
    texts = {
        "missing": "falta o campo",
        "literal_error": "valor não aceito",
        "string_pattern_mismatch": "formato errado",
        "less_than_equal": "acima do máximo",
        "greater_than_equal": "abaixo do mínimo",
    }
    if error["type"] == "value_error":
        return str(error.get("ctx", {}).get("error", "valor inválido"))
    return texts.get(error["type"], "valor inválido")


def valid_fact(name: str) -> bool:
    return bool(FACT_ID.fullmatch(name))


def json_schema() -> dict:
    return Reply.model_json_schema()
