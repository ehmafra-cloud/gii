"""Do banco ao pacote publicado. Falha num bloco vira lacuna, e o pacote sai (seção 18)."""

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from gii.core.config import Config, EnvSettings
from gii.core.errors import GiiError
from gii.core.logs import log_event
from gii.core.paths import inside
from gii.data.asof import last_captures, revised_between
from gii.data.db import database_path, open_db
from gii.data.runs import RunResult
from gii.data.state import State
from gii.engine.bonds import write_bonds
from gii.engine.companies import recent_filings, run_strategies
from gii.engine.forecasts import (
    goals_file,
    machine_predictions,
    reply_guide,
    run_forecasts,
    write_forecasts,
    write_scoreboard,
)
from gii.engine.markets import load_prices, run_market_risk
from gii.engine.scenarios import (
    run_analogs,
    run_contradictions,
    run_diagnosis,
    run_nowcast,
    run_scenarios,
    run_texts,
)
from gii.engine.study import Study
from gii.engine.us_stocks import run_us
from gii.evidence.live import read_rules, register_rules
from gii.features.derived import Evaluator
from gii.features.indicators import build_panel
from gii.forecast.engine import Forecaster
from gii.forecast.history import History
from gii.forecast.ledger import register
from gii.forecast.resolve import resolve_due
from gii.macro.direct import DirectModel
from gii.macro.joint import JointModel
from gii.macro.nowcast import Nowcast
from gii.package.documents import (
    EMPTY,
    FORMAT,
    LEVEL_1,
    MODULES,
    REFERENCE,
    SKILL,
    Document,
    assemble,
    build_front,
    build_sources,
    finish,
    package_version,
)
from gii.package.facts import COLUMNS
from gii.package.panel import (
    build_changes,
    build_panel_sections,
    build_series_files,
    register_all,
)
from gii.package.publish import (
    PRIVATE,
    Contents,
    csv_bytes,
    frame_bytes,
    json_bytes,
    previous_package,
    publish,
)
from gii.package.quiz import control_questions
from gii.reply.schema import json_schema

PROGRESS = "logs/andamento.json"


@dataclass
class Tools:
    """O que os passos usam e o pacote não leva."""

    con: object
    state: State
    evaluator: Evaluator
    history: History
    joint: JointModel | None = None
    nowcast: Nowcast | None = None
    prices: object | None = None  # cache local da B3 e do Stooq, quando existe
    private: dict[str, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class Step:
    label: str
    action: Callable[[Study, Tools], None]
    block: str = "Cálculos"


def _forecasts(study: Study, tools: Tools) -> None:
    direct, nowcast = DirectModel(tools.history), Nowcast(tools.history)
    models = {"direta": direct.predict, "pib_mensal": nowcast.predict}
    joint = JointModel(tools.history)
    if joint.ready:
        models["conjunto"] = joint.predict
    else:
        study.gap("Previsões", "modelo conjunto", "faltam séries do Brasil ou do mundo")
    tools.joint, tools.nowcast = joint, nowcast
    run_forecasts(study, Forecaster(tools.history, study.stamp, models))


def _prices(study: Study, tools: Tools) -> None:
    tools.prices = load_prices(study, tools)


def _stocks(study: Study, tools: Tools) -> None:
    recent_filings(tools.con, study)
    run_strategies(study, tools.prices)


def _revisions(study: Study, tools: Tools) -> None:
    if study.previous:
        study.results["revisoes"] = revised_between(
            tools.con, study.previous.known_at, study.known_at
        )


STEPS = (
    Step("Números revisados", _revisions),
    Step("Previsões", _forecasts),
    Step("PIB em tempo real", lambda s, t: run_nowcast(s, t.nowcast)),
    Step("Diagnósticos da economia", lambda s, t: run_diagnosis(s, t.history)),
    Step("Cenários", lambda s, t: run_scenarios(s, t)),
    Step("Textos das previsões", lambda s, t: write_forecasts(s)),
    Step("Épocas parecidas", lambda s, t: run_analogs(s, t.history)),
    Step("Regime e risco dos mercados", lambda s, t: run_market_risk(s, t.prices), "Mercados"),
    Step("Renda fixa", lambda s, t: write_bonds(s, t), "Renda fixa"),
    Step("Balanços, papéis e estratégias", _stocks, "Estratégias"),
    Step("Ações dos EUA", lambda s, t: run_us(s, t), "Ações dos EUA"),
    Step("Comunicados dos bancos centrais", lambda s, t: run_texts(s, t.con)),
    Step("Contradições", lambda s, t: run_contradictions(s)),
)


class Progress:
    """Andamento num arquivo pequeno, que a tela lê. Não entra no pacote."""

    def __init__(self, state: State, total: int) -> None:
        self._path = inside(state.root, PROGRESS)
        self._clock, self._total, self._done = state.clock, total, 0
        self._started = state.clock.monotonic()
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def step(self, label: str) -> None:
        self._write(label, self._done / max(self._total, 1))
        self._done += 1

    def _write(self, label: str, share: float) -> None:
        elapsed = round(self._clock.monotonic() - self._started, 1)
        temporary = self._path.with_suffix(".tmp")
        content = {"passo": label, "parte": round(share, 3), "segundos": elapsed}
        temporary.write_text(json.dumps(content, ensure_ascii=False), "utf-8")
        try:
            os.replace(temporary, self._path)
        except PermissionError:
            pass  # no Windows, a tela pode estar lendo: o próximo passo grava de novo


def build_package(
    state: State, config: Config, env: EnvSettings, known_at: datetime | None = None
) -> RunResult:
    """Monta e publica um pacote com o que se sabia em `known_at`. O chamador tem a trava."""
    path = database_path(state.root)
    if not path.exists():
        raise GiiError(
            "ainda não há dados para montar um pacote",
            "Aceite os termos em Fontes e termos e clique em Atualizar e gerar pacote.",
        )
    known_at = (known_at or state.clock.now()).replace(microsecond=0)
    progress = Progress(state, len(STEPS) + 6)
    with open_db(path) as con:
        progress.step("Lendo os dados")
        evaluator = Evaluator(con, config.indicators, known_at)
        previous = previous_package(state.root, known_at)
        panel = build_panel(con, config, known_at, previous.refs if previous else None)
        if not panel.items:
            raise GiiError(
                "nenhum indicador tem dados até agora",
                "Aceite os termos das fontes e atualize antes de gerar o pacote.",
            )
        study = Study(state.root, config, env, known_at, panel, previous)
        study.results["capturas"] = last_captures(con, known_at)
        tools = Tools(con, state, evaluator, History(panel, evaluator, study.today.day))
        progress.step("Lendo os preços")
        _guard(study, "Preços", lambda: _prices(study, tools))
        register_all(study)
        progress.step("Conferindo previsões vencidas")
        _guard(study, "Placar", lambda: _resolve(study, tools))
        for step in STEPS:
            progress.step(step.label)
            _guard(study, step.label, lambda step=step: step.action(study, tools), step.block)
    progress.step("Escrevendo o pacote")
    folder = _write(study, tools)
    progress.step("Registrando as previsões")
    count = register(state.root, machine_predictions(study))
    rules = config.strategies.estrategias
    register_rules(state.root, rules, known_at, read_rules(state.root))
    failed = [g.what for g in study.gaps if g.why.startswith("falhou")]
    message = f"Pacote {study.name} pronto, com {len(study.book.facts)} números. "
    message += f"{count} previsões registradas."
    if failed:
        message += f" Partes que falharam: {', '.join(failed)}."
    log_event(logging.INFO, "pacote publicado", resource=folder.name)
    return RunResult("partial" if failed else "ok", message=message)


def _guard(study: Study, label: str, action: Callable[[], None], block: str = "Cálculos") -> None:
    try:
        action()
    except Exception as exc:  # um cálculo com defeito não derruba os outros
        log_event(logging.ERROR, f"cálculo falhou: {label}", exc)
        study.gap(block, label, f"falhou: {type(exc).__name__}")


def _resolve(study: Study, tools: Tools) -> None:
    assets = tools.prices.asset if tools.prices is not None else lambda name: None
    resolve_due(tools.con, study.root, study.config, study.known_at, assets)


def _write(study: Study, tools: Tools) -> Path:
    build_panel_sections(study)
    build_changes(study)
    build_series_files(study)
    study.results["controle"] = {}
    write_scoreboard(study, tools.state)
    _source_gaps(study)
    _write_gaps(study)
    study.results["controle"] = control_questions(study)

    pack = study.config.app.pacote
    documents: list[Document] = []
    for name, (title, limit) in LEVEL_1.items():
        if name == "00_LEIA_PRIMEIRO":
            continue
        documents.append(finish(f"{name}.md", title, study, assemble(study, name, limit) or EMPTY))
    for name, title in MODULES.items():
        body = assemble(study, name, pack.tokens_modulo)
        if body.strip():
            documents.append(finish(f"modulos/{name}.md", title, study, body))
    name, (title, _) = next(iter(REFERENCE.items()))
    documents.append(finish(f"{name}.md", title, study, build_sources(study)))
    sizes = {d.path: d.tokens for d in sorted(documents, key=lambda d: d.path)}
    front = finish("00_LEIA_PRIMEIRO.md", "Leia primeiro", study, build_front(study, sizes))
    documents.insert(0, front)
    total = sum(d.tokens for d in documents if d.path.partition(".")[0] in LEVEL_1)
    if total > pack.tokens_nivel_1:
        log_event(logging.WARNING, f"nível 1 com {total} tokens: acima do limite")

    missing = [(name, why) for name, why in sorted(study.panel.missing.items())]
    missing += [(f"{g.block}: {g.what}", g.why) for g in study.gaps]
    files = {
        "dados/lacunas.csv": csv_bytes(missing, ("o_que", "motivo")),
        "dados/fatos.csv": csv_bytes(study.book.rows(), COLUMNS),
        "dicionario.csv": _dictionary(study),
        "resposta/modelo.md": reply_guide(study).encode("utf-8"),
        "resposta/esquema.json": json_bytes(json_schema()),
        **{f"dados/{key}.csv": frame_bytes(frame) for key, frame in study.data.items()},
    }
    codes = {d.path: d.code for d in documents if "/" not in d.path}
    control = {key: list(pair) for key, pair in study.results["controle"].items()}
    private = {
        f"{PRIVATE}/codigos.json": json_bytes(codes),
        f"{PRIVATE}/controle.json": json_bytes(control),
        f"{PRIVATE}/alvos.json": json_bytes(goals_file(study)),
        **{f"{PRIVATE}/{key}": data for key, data in tools.private.items()},
    }
    versions = {"formato": FORMAT, "skill_minima": SKILL, "programa": package_version()}
    contents = Contents(study.name, study.known_at, documents, files, private, versions)
    return publish(study.root, contents, tools.state.secrets, pack.guardar)


def _dictionary(study: Study) -> bytes:
    rows = []
    for item in sorted(study.panel.items.values(), key=lambda i: i.spec.id):
        spec = item.spec
        if spec.saida != "nao":
            source = " + ".join(item.sources)
            origin = spec.serie or spec.conta
            row = (
                spec.id,
                spec.nome,
                spec.bloco,
                spec.un,
                spec.freq,
                spec.sentido,
                source,
                origin,
                "sim" if spec.conferido else "não",
            )
            rows.append(row)
    header = (
        "id",
        "nome",
        "bloco",
        "unidade",
        "frequencia",
        "sentido",
        "fonte",
        "origem",
        "conferido",
    )
    return csv_bytes(rows, header)


def _source_gaps(study: Study) -> None:
    captured = study.get("capturas", {})
    for source in study.config.sources.ativas:
        if source.id not in captured:
            study.gap("Fontes", source.id, f"{source.nome}: sem captura lida")


def _write_gaps(study: Study) -> None:
    """Falta tem o mesmo espaço do que existe."""
    lines = []
    sources = [g.what for g in study.gaps if g.block == "Fontes"]
    if sources:
        lines.append(f"- Fontes sem dado: {', '.join(sorted(sources))}.")
    others: dict[str, list] = {}
    for gap in study.gaps:
        if gap.block != "Fontes":
            others.setdefault(gap.block, []).append(gap)
    for block, gaps in others.items():
        if len(gaps) <= 3:
            lines += [f"- {block}: {g.what}. Motivo: {g.why}." for g in gaps]
        else:
            listed = "; ".join(g.what for g in gaps)
            lines.append(f"- {block}, {len(gaps)} itens: {listed}. Motivos em dados/lacunas.csv.")
    missing = sorted(study.panel.missing)
    if missing:
        listed = ", ".join(missing[:25])
        more = "; lista inteira em dados/lacunas.csv" if len(missing) > 25 else ""
        lines.append(f"- Indicadores sem dado ({len(missing)}): {listed}{more}.")
    for item in study.panel.items.values():
        if item.conflict and not item.spec.id.endswith(("_12m", "_r3m")):
            lines.append(f"- Duas fontes divergem em {item.spec.id}: {item.conflict}.")
    unchecked = sum(not i.spec.conferido for i in study.panel.items.values())
    if unchecked:
        lines.append(
            f"- {unchecked} indicadores com nome ou unidade ainda não conferidos na página da fonte: "
            "confiabilidade até C (coluna `conferido` de dicionario.csv)."
        )
    text = "\n".join(lines) or "Nenhuma lacuna conhecida."
    study.section("05_contradicoes_e_lacunas", 20, "Lacunas", text, essential=True)
