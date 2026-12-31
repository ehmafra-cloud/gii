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
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from gii.core.errors import ConfigError

BACKUP_VARIABLE = "GII_BACKUP_DIR"
PRICES_VARIABLE = "GII_PRICES_DIR"
FOLDER_VARIABLES = (BACKUP_VARIABLE, PRICES_VARIABLE)
CONTACT_VARIABLE = "CONTATO_SEC"
KEY_VARIABLES = (CONTACT_VARIABLE,)
# Da versão 0.2.0. Continuam aceitas no .env e escondidas, mas não servem para mais nada.
OLD_VARIABLES = ("MASSIVE_API_KEY", "BRAPI_TOKEN", "BLS_API_KEY", "BEA_API_KEY")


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


class Arquivos(_Strict):
    pasta: str = Field(min_length=1)


class Pacote(_Strict):
    tokens_nivel_1: int = Field(default=30_000, ge=5_000)
    tokens_modulo: int = Field(default=12_000, ge=2_000)
    guardar: int = Field(default=12, ge=2)  # quantos pacotes ficam na pasta


LEGACY = ("boletim", "carteira", "precos")  # campos do app.yaml da 0.2.0, que o instalador mantém


class AppConfig(_Strict):
    interface: Interface
    captura: Captura
    backup: Backup
    arquivos: Arquivos
    pacote: Pacote = Pacote()

    @model_validator(mode="before")
    @classmethod
    def _drop_legacy(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        return {key: value for key, value in data.items() if key not in LEGACY}


# ------------------------------------------------------------- configs/fontes.yaml


class SgsSeries(_Strict):
    codigo: int
    nome: str
    unidade: str
    moeda: str | None
    frequencia: Literal["diaria", "mensal", "trimestral"]
    conferido: bool


class ActiveSource(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    dados: str
    situacao: Literal["ativa", "opcional"]
    grupo: Literal["aberta", "propria"]  # aberta: licença livre, aceita junto com as outras
    frequencia: Literal["diaria", "semanal", "mensal", "trimestral"]
    acesso: str = Field(pattern=r"^https://")
    recursos: dict[str, str] = {}  # outros endereços da mesma fonte
    limites: str
    tamanho: str
    intervalo_minimo_s: float = Field(ge=0)
    chave: str | None = None
    termos_url: str = Field(pattern=r"^https://")
    leitura_dos_termos: str
    atribuicao: str = Field(min_length=1)
    saida: Literal["livre", "derivado", "nao"]
    historico: Literal["mercado", "vintages", "entrega", "pesquisa", "pseudo", "nenhum"]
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


# --------------------------------------------------------- configs/indicadores.yaml

Kind = Literal["nivel", "indice", "taxa", "taxa_mensal", "fluxo", "preco", "percentual"]
Frequency = Literal["diaria", "semanal", "mensal", "trimestral"]
History = Literal["mercado", "vintages", "entrega", "pesquisa", "pseudo", "nenhum"]
Output = Literal["livre", "derivado", "nao"]


class Block(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    modulo: str


class Indicator(_Strict):
    """O que o GII analisa. A série é o que a fonte entrega."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    serie: str = ""  # "bcb_sgs:433"
    conta: str = ""  # função de features/derived.py, como "curva(ipca, 5)"
    bloco: str
    un: str
    tipo: Kind
    freq: Frequency
    saz: Literal["pronto", "fazer", "nao_precisa"] = "nao_precisa"
    atraso: int = Field(default=0, ge=0)  # dias entre o fim do período e a publicação
    historico: History = "pseudo"
    sentido: str = ""
    imp: int = Field(default=3, ge=1, le=5)
    nucleo: bool = False
    ciclico: bool = False
    atividade: bool = False  # sem os meses de 2020 no cálculo dos desvios
    saida: Output = "livre"
    conferido: bool = False
    confere: str = ""  # a mesma medida em outra fonte: divergir rebaixa a confiabilidade
    folga: float = Field(default=0.05, gt=0)  # diferença aceita, na unidade do indicador

    @model_validator(mode="after")
    def _one_origin(self) -> "Indicator":
        if bool(self.serie) == bool(self.conta):
            raise ValueError("informe 'serie' ou 'conta', e não os dois")
        return self


class IndicatorCatalog(_Strict):
    versao: int
    blocos: list[Block]
    indicadores: list[Indicator]

    @model_validator(mode="after")
    def _consistent(self) -> "IndicatorCatalog":
        _unique([b.id for b in self.blocos], "bloco repetido")
        ids = [i.id for i in self.indicadores]
        _unique(ids, "indicador repetido")
        unknown = {i.bloco for i in self.indicadores} - {b.id for b in self.blocos}
        if unknown:
            raise ValueError(f"bloco desconhecido: {', '.join(sorted(unknown))}")
        return self


# -------------------------------------------------------------- configs/alvos.yaml

Measure = Literal["valor", "variacao", "variacao_anual"]


class Target(_Strict):
    """Uma previsão que pode ser conferida depois."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    indicador: str
    horizontes: list[int]
    regua: Literal[
        "ultimo",
        "media",
        "autorregressao",
        "focus_mensal",
        "focus_ipca",
        "focus_selic",
        "curva_eua",
    ]
    medida: Measure = "valor"
    mercado: bool = False


class Event(_Strict):
    id: str = Field(pattern=r"^ev_[a-z0-9_]+$")
    nome: str
    indicador: str
    meses: int = Field(ge=1, le=24)
    regra: Literal["acima", "abaixo", "sobe", "cai", "sobe_pct", "cai_pct", "sahm"]
    limite: float
    quando: Literal["fim", "algum"]
    medida: Measure = "valor"


class TargetCatalog(_Strict):
    versao: int
    alvos: list[Target]
    eventos: list[Event]

    @model_validator(mode="after")
    def _consistent(self) -> "TargetCatalog":
        _unique([i.id for i in (*self.alvos, *self.eventos)], "alvo repetido")
        return self


# ----------------------------------------------------------- configs/cenarios.yaml


class Country(_Strict):
    meta_inflacao: float
    teto_inflacao: float
    folga_limite: float
    crescimento_padrao: float
    juro_neutro: tuple[float, float]

    @property
    def limite(self) -> float:
        """Acima disto, a inflação é um problema nos cenários."""
        return self.meta_inflacao + self.folga_limite


class Shock(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    nome: str
    variavel: str
    pontos: float | None = None
    pct: float | None = None

    @model_validator(mode="after")
    def _one_size(self) -> "Shock":
        if (self.pontos is None) == (self.pct is None):
            raise ValueError("informe 'pontos' ou 'pct', e não os dois")
        return self


CONDITION = r"(?P<fato>[a-z0-9_]+(?:\.[a-z0-9_]+)+) (?P<sinal><=|>=|<|>) (?P<valor>-?\d+(?:\.\d+)?)"


class Contradiction(_Strict):
    """Dois sinais que costumam andar juntos e hoje discordam. O programa não escolhe um lado."""

    id: str = Field(pattern=r"^c\d\d$")
    nome: str
    quando: list[str] = Field(min_length=2)  # "br_dolar.d3m > 2", todas ao mesmo tempo
    explicacoes: str
    separaria: str  # o dado que resolveria a dúvida

    @field_validator("quando")
    @classmethod
    def _readable(cls, value: list[str]) -> list[str]:
        wrong = [v for v in value if not re.fullmatch(CONDITION, v)]
        if wrong:
            raise ValueError(f"condição não reconhecida: {wrong[0]}")
        return value


class ContradictionList(_Strict):
    versao: int
    contradicoes: list[Contradiction]

    @model_validator(mode="after")
    def _consistent(self) -> "ContradictionList":
        _unique([c.id for c in self.contradicoes], "contradição repetida")
        return self


class ScenarioConfig(_Strict):
    versao: int
    brasil: Country
    eua: Country
    fonte: str
    vigencia: date
    choques: list[Shock]


def _unique(ids: list[str], message: str) -> None:
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise ValueError(f"{message}: {', '.join(repeated)}")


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

    known = (*FOLDER_VARIABLES, *KEY_VARIABLES, *OLD_VARIABLES)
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


# -------------------------------------------------------------- configs/ativos.yaml


class MarketAsset(_Strict):
    id: str = Field(pattern=r"^at_[a-z0-9_]+$")
    nome: str
    grupo: Literal["bolsa_br", "imoveis", "renda_fixa", "exterior", "materias", "cripto"]
    papeis: list[str]
    fator: Literal["", "nefin"] = ""  # série que estica o passado
    calculado: Literal["", "fiis", "selic", "pre_2a", "pre_5a", "ipca_5a", "ipca_10a"] = ""


class AssetMap(_Strict):
    versao: int
    ativos: list[MarketAsset]

    @model_validator(mode="after")
    def _consistent(self) -> "AssetMap":
        _unique([a.id for a in self.ativos], "ativo repetido")
        return self


# ------------------------------------- configs/estrategias.yaml e configs/custos.yaml

Signal = dict[str, float]


class Strategy(_Strict):
    id: str = Field(pattern=r"^e\d\d$")
    nome: str
    tipo: Literal["acoes", "fiis", "ativos", "texto"]
    l_br: int = Field(ge=-1, le=3)
    l_eua: int = Field(ge=-1, le=3)
    custo: Literal["baixo", "medio", "alto", "filtro"]
    ideia: str
    falha: str
    sinal: Signal = Field(default_factory=dict)
    filtro: dict[str, float] = Field(default_factory=dict)  # medida: posição mínima, 0 a 100
    variantes: list[Signal] = Field(default_factory=list, max_length=5)
    regra: str = ""
    versao_regra: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _complete(self) -> "Strategy":
        if self.tipo in ("acoes", "fiis") and not self.sinal:
            raise ValueError(f"{self.id}: falta o sinal")
        if self.tipo == "ativos" and not self.regra:
            raise ValueError(f"{self.id}: falta a regra")
        return self


class StrategyList(_Strict):
    versao: int
    estrategias: list[Strategy]

    @model_validator(mode="after")
    def _consistent(self) -> "StrategyList":
        _unique([e.id for e in self.estrategias], "estratégia repetida")
        return self


class TaxStep(_Strict):
    ate_dias: int = Field(gt=0)
    pct: float = Field(ge=0, le=100)


class ShareCosts(_Strict):
    imposto_pct: float
    isencao_vendas_mes: float = 0.0
    taxa_bolsa_pct: float


class Costs(_Strict):
    versao: int
    vigencia: date
    fonte: str
    renda_fixa: list[TaxStep]
    custodia_tesouro_pct: float
    acoes: ShareCosts
    fiis: ShareCosts
    spread_minimo_pct: float

    def bond_tax(self, days: int) -> float:
        return next(s.pct for s in self.renda_fixa if days <= s.ate_dias)


@dataclass(frozen=True)
class Config:
    app: AppConfig
    sources: SourceCatalog
    indicators: IndicatorCatalog
    targets: TargetCatalog
    scenarios: ScenarioConfig
    contradictions: ContradictionList
    assets: AssetMap
    strategies: StrategyList
    costs: Costs


def load_config(root: Path) -> Config:
    return Config(
        app=load_yaml(root, "app.yaml", AppConfig),
        sources=load_yaml(root, "fontes.yaml", SourceCatalog),
        indicators=load_yaml(root, "indicadores.yaml", IndicatorCatalog),
        targets=load_yaml(root, "alvos.yaml", TargetCatalog),
        scenarios=load_yaml(root, "cenarios.yaml", ScenarioConfig),
        contradictions=load_yaml(root, "contradicoes.yaml", ContradictionList),
        assets=load_yaml(root, "ativos.yaml", AssetMap),
        strategies=load_yaml(root, "estrategias.yaml", StrategyList),
        costs=load_yaml(root, "custos.yaml", Costs),
    )


def load_yaml[T: BaseModel](root: Path, name: str, model: type[T]) -> T:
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
