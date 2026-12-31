"""Leitura de configs/*.yaml e do .env. O programa nunca escreve nesses arquivos (R14)."""

import difflib
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from io import StringIO
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from gii.core.errors import ConfigError

BACKUP_VARIABLE = "GII_BACKUP_DIR"
PRICES_VARIABLE = "GII_PRICES_DIR"
FOLDER_VARIABLES = (BACKUP_VARIABLE, PRICES_VARIABLE)
KEY_VARIABLES = ("MASSIVE_API_KEY", "BRAPI_TOKEN", "BLS_API_KEY", "BEA_API_KEY")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- configs/app.yaml


class Interface(_Strict):
    fuso: str
    casas_decimais: int = Field(ge=0, le=8)

    @field_validator("fuso")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (OSError, ValueError) as exc:  # ZoneInfoNotFoundError é KeyError
            raise ValueError("fuso horário inválido") from exc
        except KeyError as exc:
            raise ValueError("fuso horário desconhecido") from exc
        return value


class Captura(_Strict):
    limite_disco_gb: float = Field(gt=0)
    avisar_em_pct: float = Field(gt=0, le=100)


class Backup(_Strict):
    avisar_apos_dias: int = Field(ge=1)


class Boletim(_Strict):
    incluir_carteira: bool


class Precos(_Strict):
    acompanhar: list[str]
    dias_por_rotina: int = Field(ge=1)


class Carteira(_Strict):
    minimo_pregoes_correlacao: int = Field(ge=2)


class Arquivos(_Strict):
    pasta: str = Field(min_length=1)


class AppConfig(_Strict):
    interface: Interface
    captura: Captura
    backup: Backup
    boletim: Boletim
    precos: Precos
    carteira: Carteira
    arquivos: Arquivos


# ------------------------------------------------------------- configs/fontes.yaml


class SgsSeries(_Strict):
    codigo: int
    nome: str
    unidade: str
    moeda: str | None
    frequencia: Literal["diaria", "mensal"]
    conferido: bool


class ActiveSource(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    dados: str
    situacao: Literal["ativa", "opcional"]
    consulta: Literal["guarda", "na_hora"] = "guarda"
    captura_na_etapa: str
    leitura_na_etapa: str | None
    frequencia: Literal["diaria", "semanal", "mensal"]
    acesso: str
    limites: str
    tamanho: str
    intervalo_minimo_s: float = Field(ge=0)
    cota_mensal: int | None = Field(default=None, ge=1)
    chave: str | None
    base_ajuste: (
        Literal["sem_ajuste", "ajustada_desdobramento", "ajustada_total", "desconhecida"] | None
    ) = None
    termos_url: str = Field(pattern=r"^https://")
    leitura_dos_termos: str
    atribuicao: str = Field(min_length=1)
    redistribuicao: Literal["livre", "proibida", "nao_informada"]
    uso_historico: Literal["nenhum", "mercado", "vintages"]
    inicio_carga: date | None = None
    series: list[SgsSeries] = []
    indicadores: list[str] = []


class BlockedSource(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    dados: str
    situacao: Literal["bloqueada"]
    termos_url: str = Field(pattern=r"^https://")
    motivo: str = Field(min_length=1)


class ManualSource(_Strict):
    """O usuário baixa o arquivo no navegador. O programa nunca acessa o site."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    dados: str
    situacao: Literal["manual"]
    mercado: Literal["brasil", "eua"]
    pagina: str = Field(pattern=r"^https://")
    arquivo: str | None
    termos_url: str = Field(pattern=r"^https://")
    leitura_dos_termos: str
    ajuste: str
    atribuicao: str = Field(min_length=1)


class OutOfScope(_Strict):
    id: str
    motivo: str


Source = Annotated[ActiveSource | BlockedSource | ManualSource, Field(discriminator="situacao")]


class SourceCatalog(_Strict):
    versao: int
    fontes: list[Source]
    fora_do_escopo: list[OutOfScope]

    @property
    def ativas(self) -> list[ActiveSource]:
        return [s for s in self.fontes if isinstance(s, ActiveSource)]

    @property
    def manuais(self) -> list[ManualSource]:
        return [s for s in self.fontes if isinstance(s, ManualSource)]

    @field_validator("fontes")
    @classmethod
    def _unique_ids(cls, value: list) -> list:
        ids = [source.id for source in value]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"fonte repetida: {', '.join(repeated)}")
        return value


# -------------------------------------------------------- configs/experimento.yaml


class ExperimentData(_Strict):
    fonte: str
    versao: str
    inicio: date


class A0(_Strict):
    vol_alvo: float = Field(gt=0)
    janela_pregoes: int = Field(ge=2)
    peso_maximo: float = Field(gt=0)


class Costs(_Strict):
    por_lado: float = Field(ge=0)
    giro_mensal_por_ponta: float = Field(ge=0)
    aluguel_ao_ano: float = Field(ge=0)


class Limits(_Strict):
    t_rigida: float
    dsr: float
    t_robustez: float
    semanas_de_boletim: int


class Tracking(_Strict):
    semanas_minimas: int
    bloco_bootstrap: int
    sorteios: int
    semente: int


class ExperimentConfig(_Strict):
    familia: str
    regra: Literal["rigida", "moderada"] | None
    dados: ExperimentData
    a0: A0
    custos: Costs
    controles: list[str]
    desenvolvimento_ate: date
    newey_west_defasagens: int = Field(ge=0)
    t_para_abrir_periodo_reservado: float
    limites: Limits
    acompanhamento: Tracking


# --------------------------------------------------------------------------- .env


@dataclass(frozen=True)
class EnvSettings:
    """Valores do computador do usuário. As chaves não aparecem no repr."""

    backup_dir: str = ""
    keys: Mapping[str, str] = field(default_factory=dict, repr=False)
    secrets: tuple[str, ...] = field(default=(), repr=False)  # tudo o que `redact` deve esconder
    problems: tuple[str, ...] = ()
    prices_dir: str = ""

    def has_key(self, name: str) -> bool:
        return bool(self.keys.get(name))


def load_env(root: Path) -> EnvSettings:
    """Lê o .env. Chave ausente não é erro: só desliga a fonte que precisa dela.

    Uma chave que esteja no ambiente do sistema também vale, se faltar no .env.
    """
    path = root / ".env"
    values: dict[str, str | None] = {}
    problems: list[str] = []
    if path.is_file():
        try:
            text = path.read_text("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ConfigError(
                ".env: o arquivo não está em UTF-8",
                "Abra o .env no VS Code e use 'Save with Encoding' com UTF-8.",
            ) from exc
        values = dict(dotenv_values(stream=StringIO(text), interpolate=False))

        for folder in FOLDER_VARIABLES:  # à parte: entre aspas, o \t de D:\teste viraria tabulação
            paths = re.findall(rf"(?m)^\s*{folder}\s*=[ \t]*(.*?)\s*$", text)
            if paths:
                values[folder] = paths[-1].strip("\"' ")

    known = (*FOLDER_VARIABLES, *KEY_VARIABLES)
    secrets: set[str] = set()
    for name, value in values.items():
        if name in known:
            if value and name not in FOLDER_VARIABLES:
                secrets.add(value)
            continue
        # Pode ser uma chave colada no lugar errado: não repetir o conteúdo e tratar como segredo.
        secrets.update(text for text in (name, value) if text)
        problems.append(".env: há uma linha com nome não reconhecido; compare com o .env.example")

    keys = {}
    for name in KEY_VARIABLES:
        from_system = os.environ.get(name, "").strip()
        if from_system:
            secrets.add(from_system)
        chosen = (values.get(name) or "").strip() or from_system
        if chosen:
            keys[name] = chosen
            secrets.add(chosen)
    return EnvSettings(
        backup_dir=(values.get(BACKUP_VARIABLE) or os.environ.get(BACKUP_VARIABLE, "")).strip(),
        keys=keys,
        secrets=tuple(sorted(secrets)),
        problems=tuple(dict.fromkeys(problems)),
        prices_dir=(values.get(PRICES_VARIABLE) or os.environ.get(PRICES_VARIABLE, "")).strip(),
    )


# ------------------------------------------------------------------------ leitura


@dataclass(frozen=True)
class Config:
    app: AppConfig
    sources: SourceCatalog
    experiment: ExperimentConfig


def load_config(root: Path) -> Config:
    return Config(
        app=_load_yaml(root, "app.yaml", AppConfig),
        sources=_load_yaml(root, "fontes.yaml", SourceCatalog),
        experiment=_load_yaml(root, "experimento.yaml", ExperimentConfig),
    )


def _load_yaml[T: BaseModel](root: Path, name: str, model: type[T]) -> T:
    label = f"configs/{name}"
    path = root / "configs" / name
    try:
        data = yaml.safe_load(path.read_text("utf-8-sig"))
    except FileNotFoundError as exc:
        raise ConfigError(
            f"{label}: arquivo não encontrado", "Traga o arquivo de volta do repositório."
        ) from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{label}: o arquivo não está em UTF-8", "Salve de novo em UTF-8.") from (
            exc
        )
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f", linha {mark.line + 1}" if mark else ""
        raise ConfigError(
            f"{label}{where}: o formato YAML está quebrado",
            "Confira recuos, dois-pontos e aspas nessa linha.",
        ) from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{label}: o arquivo está vazio ou não tem campos")
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        problems = [_explain(error, data) for error in exc.errors()]
        raise ConfigError(
            f"{label}: " + "; ".join(problems), f"Corrija {label} e tente de novo."
        ) from exc


def _explain(error: dict, data: dict) -> str:
    """Traduz um erro do Pydantic, com o caminho do campo."""
    where = _field_path(error["loc"], data)
    kind = error["type"]
    context = error.get("ctx", {})
    if kind == "extra_forbidden":
        return f"campo desconhecido '{where}'"
    if kind == "missing":
        return f"falta o campo '{where}'{_similar(error)}"
    if kind == "union_tag_not_found":
        return f"falta o campo '{where}.situacao'"
    if kind == "union_tag_invalid":
        return f"valor inválido em '{where}.situacao' (use ativa, opcional, manual ou bloqueada)"
    if kind == "literal_error":
        options = re.sub(r"\bor\b", "ou", str(context.get("expected", "")))
        return f"valor inválido em '{where}' (use {options})"
    if kind == "value_error":
        return f"valor inválido em '{where}': {context.get('error', '')}"
    limits = {"gt": "maior que", "ge": "no mínimo", "lt": "menor que", "le": "no máximo"}
    for key, text in limits.items():
        if key in context:
            return f"valor inválido em '{where}': precisa ser {text} {context[key]}"
    return f"valor inválido em '{where}'"


def _similar(error: dict) -> str:
    """Se há um campo parecido escrito no lugar, aponta qual é."""
    present = error.get("input")
    if not isinstance(present, dict):
        return ""
    close = difflib.get_close_matches(str(error["loc"][-1]), [str(k) for k in present], n=1)
    return f" (você escreveu '{close[0]}'?)" if close else ""


def _field_path(loc: tuple, data: dict) -> str:
    """('fontes', 0, 'ativa', 'nome') vira 'fontes[bcb_sgs].nome'."""
    text = ""
    current: object = data
    for part in loc:
        if isinstance(part, int):
            current = current[part] if isinstance(current, list) and part < len(current) else None
            label = current.get("id", part + 1) if isinstance(current, dict) else part + 1
            text += f"[{label}]"
            continue
        if isinstance(current, dict) and part not in current and current.get("situacao") == part:
            continue  # marca interna do Pydantic para o tipo da fonte
        text += f".{part}" if text else str(part)
        current = current.get(part) if isinstance(current, dict) else None
    return text
