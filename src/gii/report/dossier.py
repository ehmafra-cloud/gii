"""Dossiê: um texto que VOCÊ leva à IA que quiser. O programa não envia nada (E7)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from gii.calc.exposure import effective_number, hhi, values_by, weights
from gii.core.clock import to_local
from gii.core.config import Config, EnvSettings
from gii.core.paths import inside
from gii.core.redact import redact
from gii.core.text import fixed, number
from gii.data.db import database_path, open_db
from gii.data.state import State
from gii.portfolio.loader import read_version, version_on
from gii.portfolio.valuation import Valuation, value_portfolio
from gii.report.bulletin import NO_DATA, indicators_at, list_published
from gii.report.health import current_attempts, lost_weeks
from gii.report.weeks import week_name
from gii.sources.price_files import find_files, load_history, price_folders
from gii.sources.registry import find_source, has_connector
from gii.sources.terms import SourceStatus, current_acks, source_status

FOLDER = "resultados/dossies"
REMINDER = (
    "O conteúdo sai do seu computador quando você o cola em outro serviço. Leia tudo antes de "
    "colar."
)
INSTRUCTIONS = """## Instruções para a IA

1. Use só os números deste arquivo. Não complete com números de memória.
2. Separe com clareza: **fato** (está no arquivo), **inferência** (decorre dele) e **hipótese**.
3. Para cada conclusão, apresente também a evidência contrária.
4. Diga quando faltar dado, em vez de estimar.
5. Não recomende compra ou venda nem atribua causa sem evidência no arquivo."""


@dataclass(frozen=True)
class _Row:
    source_id: str
    label: str
    text: str
    unit: str
    period: str
    change: str


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def current_valuation(con, state: State, config: Config, env: EnvSettings) -> Valuation | None:
    """Carteira de hoje, com os arquivos de preço. Sem consulta na hora."""
    now = state.clock.now()
    version = version_on(state.root, to_local(now).date())
    if version is None:
        return None
    positions = read_version(version)
    listed = {p.instrument_id for p in positions if p.instrument_id}
    history = load_history(find_files(price_folders(config, env)), listed) if listed else None
    return value_portfolio(con, positions, now, history)


def _indicators(con, state: State, config: Config) -> tuple[str, list[_Row]]:
    """Do último boletim. Se ainda não há nenhum, o que o GII sabe agora."""
    published = [p for p in list_published(state.root) if p.manifest and p.intact]
    if published:
        items = published[0].manifest["indicadores"]
        rows = [
            _Row(i["source_id"], i["label"], i["text"], i["unit"], i["period"], i["change"])
            for i in items
        ]
        cut = to_local(datetime.fromisoformat(published[0].manifest["corte"]))
        title = f"Boletim {published[0].name}, com o que se sabia até {cut:%d/%m/%Y às %H:%M}"
    else:
        now = state.clock.now()
        found = indicators_at(con, config, now, now - timedelta(days=7)) if con else []
        rows = [_Row(i.source_id, i.label, i.text, i.unit, i.period, i.change) for i in found]
        title = (
            f"Ainda não há boletim: vale o que o GII sabe em {to_local(now):%d/%m/%Y às %H:%M}. A "
            "variação compara com sete dias antes"
        )
    free = {s.id for s in config.sources.ativas if s.redistribuicao == "livre"}
    return title, [row for row in rows if row.source_id in free]


def _portfolio_lines(valuation: Valuation | None, with_values: bool) -> list[str]:
    if valuation is None:
        return ["Nenhuma carteira enviada."]
    lines = [
        f"Entram {len(valuation.priced)} de {len(valuation.items)} posições: as outras estão sem "
        "preço. Os percentuais valem só para as que entram."
    ]
    if with_values:
        lines.append(f"Valor total da parte com preço: R$ {fixed(valuation.total, 0)}.")
    for group, title in (
        ("ativo", "Ativo"),
        ("classe", "Classe"),
        ("moeda", "Moeda"),
        ("setor", "Setor"),
    ):
        values = values_by(valuation, group)
        # Valor em reais só por classe e moeda: por ativo, daria para deduzir o preço.
        show = with_values and group in ("classe", "moeda")
        lines += ["", f"| {title} | Peso |" + (" Valor (R$) |" if show else "")]
        lines.append("|---|---|" + ("---|" if show else ""))
        for name, share in weights(values).items():
            row = f"| {_cell(name)} | {fixed(share * 100, 1)}% |"
            lines.append(row + (f" {fixed(values[name], 0)} |" if show else ""))
    shares = weights(values_by(valuation, "ativo"))
    if shares:
        lines += [
            "",
            f"Concentração (HHI): {number(hhi(shares))}. Número efetivo de ativos: "
            f"{number(effective_number(shares))}.",
        ]
    return lines


def _gaps(
    state: State, config: Config, env: EnvSettings, rows: list[_Row], valuation: Valuation | None
) -> list[str]:
    acks = current_acks(state)
    gaps = [
        f"{s.nome}: {source_status(s, acks.get(s.id), env)}. Sem estes dados: {s.dados}."
        for s in config.sources.ativas
        if has_connector(s)
        and source_status(s, acks.get(s.id), env) in (SourceStatus.PENDING, SourceStatus.FORBIDDEN)
    ]
    missing = [row.label for row in rows if row.text == NO_DATA]
    if missing:
        gaps.append(f"Indicadores sem dado: {'; '.join(missing)}.")
    if valuation:
        gaps += [f"{i.position.ticker}: {i.origin}." for i in valuation.unpriced]
    lost = lost_weeks(current_attempts(state), state.clock.now())
    if lost:
        gaps.append(f"Semanas sem nenhuma captura: {', '.join(week_name(w) for w in lost)}.")
    gaps += [
        "O GII só conhece o que capturou desde a primeira captura.",
        "Não há fonte permitida para consenso de mercado histórico, fluxo por ETF e proventos.",
        "Preços de ações, ETFs e FIIs não estão neste arquivo, porque as fontes vedam repassar.",
    ]
    return gaps


def build_dossier(
    state: State,
    config: Config,
    env: EnvSettings,
    *,
    with_values: bool = False,
    question: str = "",
    valuation: Valuation | None = None,
) -> Path:
    """Grava um arquivo novo. `valuation`: a da tela, se já calculada."""
    path = database_path(state.root)
    if path.exists():
        with open_db(path) as con:
            title, rows = _indicators(con, state, config)
            valuation = valuation or current_valuation(con, state, config, env)
    else:
        title, rows = _indicators(None, state, config)
    now = to_local(state.clock.now())
    lines = [
        f"# Dossiê GII, {now:%d/%m/%Y}",
        "",
        INSTRUCTIONS,
        "",
        "## Indicadores",
        "",
        f"{title}.",
        "",
        "| Indicador | Valor | Unidade | Data | Variação | Fonte |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        cells = (r.label, r.text, r.unit, r.period, r.change, r.source_id)
        lines.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    lines += ["", "## Carteira", "", *_portfolio_lines(valuation, with_values)]
    gaps = _gaps(state, config, env, rows, valuation)
    lines += ["", "## Lacunas conhecidas", "", *(f"- {_cell(gap)}" for gap in gaps)]
    credits = {r.source_id for r in rows}
    lines += ["", "## Fontes", ""]
    lines += [f"- {find_source(config.sources, s).atribuicao}" for s in sorted(credits)]
    lines += ["", "## Minha pergunta", "", question.strip() or "(escreva aqui)", ""]

    folder = inside(state.root, FOLDER)
    folder.mkdir(parents=True, exist_ok=True)
    target, edition = folder / f"{now:%Y-%m-%d}_dossie.md", 2
    while target.exists():
        target, edition = folder / f"{now:%Y-%m-%d}_dossie-{edition}.md", edition + 1
    target.write_bytes(redact("\n".join(lines), state.secrets).encode("utf-8"))
    return target
