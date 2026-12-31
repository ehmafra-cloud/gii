"""Registro, execução e abertura de experimentos (seção 11.3).

O registro congela configuração, código, capturas e hora. Os resultados só crescem.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import Config, EnvSettings, ExperimentConfig
from gii.core.diagnostics import code_version
from gii.core.errors import GiiError
from gii.core.paths import inside
from gii.data.db import database_path, open_db, to_db
from gii.data.state import State, moment
from gii.sources.nefin import FACTORS
from gii.sources.registry import find_source
from gii.sources.terms import SourceStatus, latest_acks, source_status
from gii.validation.decision import decide
from gii.validation.gates import Gate, can_open, evaluate_gates, weights_ignore_the_future
from gii.validation.history import history_for_test
from gii.validation.stats import study
from gii.validation.tracking import Tracking, judge, new_weeks

FOLDER = "dados/estado/experimentos"
DEVELOPMENT, OPENING, USEFUL = "desenvolvimento", "abertura", "util"
_CODE = ("calc/a0.py", "validation/stats.py", "validation/history.py")


@dataclass(frozen=True)
class Experiment:
    id: str
    config: ExperimentConfig
    registered_at: datetime
    code_hash: str
    record: dict


@dataclass(frozen=True)
class Report:
    experiment: Experiment
    attempts: int  # configurações da família que já rodaram
    development: dict | None
    final: dict | None
    useful: str  # justificativa do usuário, ou vazio
    gates: dict[str, Gate]
    tracking: Tracking
    decision: str


def code_hash() -> str:
    """Muda se o código que calcula o experimento mudar."""
    package = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for name in _CODE:
        digest.update((package / name).read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def experiment_id(config: ExperimentConfig) -> str:
    text = json.dumps(config.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return f"{config.familia}-{hashlib.sha256(text.encode()).hexdigest()[:10]}"


# ----------------------------------------------------------------------- leitura


def list_experiments(root: Path, known_at: datetime | None = None) -> list[Experiment]:
    """Do mais antigo ao mais novo."""
    found = []
    for path in (root / FOLDER).glob("*.json"):
        record = json.loads(path.read_text("utf-8"))
        experiment = Experiment(
            record["id"],
            ExperimentConfig.model_validate(record["config"]),
            datetime.fromisoformat(record["registrado_em"]),
            record["codigo"],
            record,
        )
        if known_at is None or experiment.registered_at <= known_at:
            found.append(experiment)
    return sorted(found, key=lambda e: e.registered_at)


def find_experiment(root: Path, identifier: str) -> Experiment:
    for experiment in list_experiments(root):
        if experiment.id == identifier:
            return experiment
    raise GiiError(f"experimento desconhecido: {identifier}", "Veja a lista com: gii exp list")


def results(state: State, identifier: str, known_at: datetime | None = None) -> list[dict]:
    records = state.read(f"experimentos/{identifier}.resultados")
    return [r for r in records if known_at is None or moment(r) <= known_at]


def _last(records: list[dict], kind: str) -> dict | None:
    return next((r for r in reversed(records) if r["tipo"] == kind), None)


def reserved_period_opened(state: State) -> bool:
    """Depois da abertura, ver os fatores não estraga mais o teste."""
    return any(_last(results(state, e.id), OPENING) for e in list_experiments(state.root))


def load_factors(con, config: Config, until: date, captured_until: datetime) -> pd.DataFrame:
    """Uma coluna por fator, só nos dias em que todos existem, mais `first_seen`."""
    ids = [f"nefin_factors:{name}" for name in FACTORS]
    rows = history_for_test(con, config.sources, ids, until, captured_until)
    if rows.empty:
        raise GiiError(
            "o GII ainda não tem os fatores do NEFIN",
            "Aceite os termos do NEFIN e clique em Atualizar agora.",
        )
    rows["factor"] = rows["series_id"].str.partition(":")[2]
    table = rows.pivot(index="valid_start", columns="factor", values="value")[list(FACTORS)]
    table["first_seen"] = rows.groupby("valid_start")["first_seen"].max()
    return table.dropna().sort_index()


# ------------------------------------------------------------------------- ações


def register(state: State, config: Config, env: EnvSettings) -> Experiment:
    """Congela a configuração atual. A mesma configuração devolve o mesmo registro."""
    chosen = config.experiment
    if chosen.regra is None:
        raise GiiError(
            "a regra de aprovação ainda não foi escolhida",
            "Abra configs/experimento.yaml e troque 'regra: null' por rigida ou moderada.",
        )
    identifier = experiment_id(chosen)
    for experiment in list_experiments(state.root):
        if experiment.id == identifier:
            return experiment
    if not _terms_ok(config, env, state.read("termos")):
        raise GiiError("a fonte do experimento não está liberada", "Veja Fontes e termos.")
    now = state.clock.now()
    with open_db(database_path(state.root)) as con:
        captures = [
            row[0]
            for row in con.execute(
                "SELECT capture_id FROM captures WHERE source_id = $id AND error IS NULL "
                "AND captured_at <= $now ORDER BY captured_at",
                {"id": chosen.dados.fonte, "now": to_db(now)},
            ).fetchall()
        ]
    if not captures:
        raise GiiError(
            "o GII ainda não tem os fatores do NEFIN",
            "Aceite os termos do NEFIN e clique em Atualizar agora.",
        )
    record = {
        "id": identifier,
        "familia": chosen.familia,
        "registrado_em": now.isoformat(timespec="microseconds"),
        "config": chosen.model_dump(mode="json"),
        "capturas": captures,
        "codigo": code_hash(),
        "code_version": code_version(state.root),
        "run_id": state.run_id,
    }
    path = inside(state.root, f"{FOLDER}/{identifier}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    os.replace(temporary, path)
    return find_experiment(state.root, identifier)


def _family_results(state: State, family: str, kind: str, known_at=None) -> dict[str, dict]:
    """Último resultado do tipo pedido, por configuração da família."""
    found = {}
    for experiment in list_experiments(state.root):
        if experiment.config.familia == family:
            record = _last(results(state, experiment.id, known_at), kind)
            if record:
                found[experiment.id] = record
    return found


def _same(one: object, other: object) -> bool:
    return json.dumps(one, sort_keys=True) == json.dumps(other, sort_keys=True)


def _compute(state, config: Config, experiment: Experiment, until: date, trials: list[float]):
    """Faz a conta duas vezes, da leitura ao resultado, e confere os pesos."""
    outcomes = []
    for _ in range(2):
        with open_db(database_path(state.root)) as con:
            factors = load_factors(con, config, until, experiment.registered_at)
        outcomes.append(study(factors, experiment.config, trials).measures)
    earlier = [
        r for r in results(state, experiment.id) if r["tipo"] == DEVELOPMENT and "medidas" in r
    ]
    return outcomes, earlier, weights_ignore_the_future(factors["WML"], experiment.config)


def run_development(state: State, config: Config, identifier: str) -> dict:
    """Só o período de desenvolvimento. Conta como tentativa da família."""
    experiment = find_experiment(state.root, identifier)
    done = _family_results(state, experiment.config.familia, DEVELOPMENT)
    others = [r["medidas"]["sharpe_semanal"] for i, r in done.items() if i != identifier]
    until = experiment.config.desenvolvimento_ate + timedelta(days=1)
    first, earlier, weights_ok = _compute(state, config, experiment, until, [])
    trials = [*others, first[0]["sharpe_semanal"]]
    outcomes, _, _ = _compute(state, config, experiment, until, trials)
    now_code = code_hash()
    # O DSR depende de quantas configurações existem; o resto precisa se repetir sempre.
    core = [
        {k: v for k, v in m.items() if k not in ("dsr", "configuracoes_na_familia")}
        for m in (*first, *outcomes, *(r["medidas"] for r in earlier if r["codigo"] == now_code))
    ]
    return state.append(
        f"experimentos/{identifier}.resultados",
        {
            "tipo": DEVELOPMENT,
            "medidas": outcomes[0],
            "reproduzido": all(_same(core[0], other) for other in core[1:]),
            "pesos_ok": weights_ok,
            "codigo": now_code,
        },
    )


def open_reserved(state: State, config: Config, identifier: str, typed: str) -> dict:
    """Abre o período reservado, uma vez por família, com confirmação digitada."""
    experiment = find_experiment(state.root, identifier)
    family = experiment.config.familia
    if _family_results(state, family, OPENING):
        raise GiiError(
            f"o período reservado da família {family} já foi aberto",
            "Ele só vale uma vez. Uma segunda abertura não seria um teste novo.",
        )
    development = _last(results(state, identifier), DEVELOPMENT)
    if development is None:
        raise GiiError("rode o desenvolvimento antes de abrir o período reservado")
    if not can_open(development["medidas"], experiment.config):
        raise GiiError(
            "o desenvolvimento não atingiu o mínimo para abrir o período reservado",
            "A decisão já saiu: veja o Laboratório.",
        )
    if typed.strip() != identifier:
        raise GiiError("o nome digitado não confere", "Nada foi aberto.")
    done = _family_results(state, family, DEVELOPMENT)
    trials = [r["medidas"]["sharpe_semanal"] for r in done.values()]
    until = to_local(experiment.registered_at).date() + timedelta(days=1)
    outcomes, _, weights_ok = _compute(state, config, experiment, until, trials)
    return state.append(
        f"experimentos/{identifier}.resultados",
        {
            "tipo": OPENING,
            "medidas": outcomes[0],
            "reproduzido": _same(outcomes[0], outcomes[1]) and development["reproduzido"],
            "pesos_ok": weights_ok,
            "codigo": code_hash(),
        },
    )


def mark_useful(state: State, identifier: str, reason: str) -> dict:
    find_experiment(state.root, identifier)
    if not reason.strip():
        raise GiiError("escreva por que este resultado é útil", "Nada foi gravado.")
    return state.append(
        f"experimentos/{identifier}.resultados", {"tipo": USEFUL, "justificativa": reason.strip()}
    )


# ------------------------------------------------------------------------ decisão


def _terms_ok(config: Config, env: EnvSettings, terms: list[dict]) -> bool:
    source = find_source(config.sources, config.experiment.dados.fonte)
    status = source_status(source, latest_acks(terms).get(source.id), env)
    return status in (SourceStatus.RELEASED, SourceStatus.MANUAL)


def _tracking(con, config: Config, experiment: Experiment, final: dict, known_at) -> Tracking:
    chosen = experiment.config
    first = to_local(experiment.registered_at).date() + timedelta(days=1)
    frozen = load_factors(con, config, first, experiment.registered_at)
    history = study(frozen, chosen, []).fit.evaluated.to_numpy()
    now = load_factors(con, config, to_local(known_at).date() + timedelta(days=1), known_at)
    betas = final["medidas"]["exposicoes"]
    new = new_weeks(now, now["first_seen"], betas, experiment.registered_at, chosen)
    return judge(history, new.to_numpy(), chosen)


def build_report(
    con,
    state: State,
    config: Config,
    env: EnvSettings,
    experiment: Experiment,
    known_at: datetime,
    bulletins: int,
) -> Report:
    """Portões, acompanhamento e decisão, só com o que existia em `known_at`."""
    records = results(state, experiment.id, known_at)
    development, final = _last(records, DEVELOPMENT), _last(records, OPENING)
    useful = _last(records, USEFUL)
    family = experiment.config.familia
    opened = _family_results(state, family, OPENING, known_at)
    source = find_source(config.sources, experiment.config.dados.fonte)
    last = final or development
    gates = evaluate_gates(
        experiment.config,
        development["medidas"] if development else None,
        final["medidas"] if final else None,
        history_allowed=source.uso_historico != "nenhum",
        weights_ok=last["pesos_ok"] if last else True,
        reproduced=last["reproduzido"] if last else None,
        terms_ok=_terms_ok(config, env, [t for t in state.read("termos") if moment(t) <= known_at]),
        family_was_open=bool(opened) and final is None,
        bulletins=bulletins,
    )
    tracking = (
        _tracking(con, config, experiment, final, known_at)
        if final
        else Tracking("poucos_dados", 0, None, None)
    )
    return Report(
        experiment=experiment,
        attempts=len(_family_results(state, family, DEVELOPMENT, known_at)),
        development=development["medidas"] if development else None,
        final=final["medidas"] if final else None,
        useful=useful["justificativa"] if useful else "",
        gates=gates,
        tracking=tracking,
        decision=decide(
            {name: gate.state for name, gate in gates.items()}, tracking.state, bool(useful)
        ),
    )
