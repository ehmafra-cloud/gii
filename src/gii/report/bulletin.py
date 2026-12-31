"""Boletim semanal: o que o GII sabia no corte da semana. Depois de publicado, não muda."""

import hashlib
import json
import logging
import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from gii.calc.exposure import effective_number, hhi, values_by, weights
from gii.core.clock import to_local
from gii.core.config import ActiveSource, Config, EnvSettings, load_env
from gii.core.diagnostics import code_version
from gii.core.errors import GiiError
from gii.core.logs import log_event
from gii.core.paths import inside
from gii.core.redact import redact
from gii.core.text import fixed, needed_places, number, signed
from gii.data.asof import (
    asof_series,
    current_row,
    latest_by_prefix,
    list_series,
    revised_between,
    unread_captures,
)
from gii.data.db import database_path, open_db
from gii.data.state import State, moment
from gii.detect.changes import detect_changes
from gii.portfolio.loader import read_version, version_on
from gii.portfolio.valuation import value_portfolio
from gii.report.health import check_moments, lost_weeks, source_health
from gii.report.svg import line_chart
from gii.report.weeks import Week, closed_weeks, parse_week, previous_week, week_cutoff, week_name
from gii.sources.bcb import FOCUS_UNITS, slug
from gii.sources.registry import find_source, has_connector
from gii.sources.terms import latest_acks
from gii.thesis.store import list_theses
from gii.validation.decision import TEXTS as DECISIONS
from gii.validation.registry import build_report, list_experiments
from gii.validation.tracking import TEXTS as TRACKING

FOLDER = "resultados/boletins"
FILES = ("boletim.html", "boletim.md")
MANIFEST = "manifesto.json"
MAX_REVISIONS = 30
NO_DATA = "sem dado"
_TEMPLATES = Path(__file__).with_name("templates")


@dataclass(frozen=True)
class Indicator:
    key: str
    label: str
    source_id: str
    unit: str
    value: float | None
    text: str  # valor já formatado
    period: str
    change: str  # comparação com o corte da semana anterior
    captures: tuple[str, ...] = ()


@dataclass(frozen=True)
class Content:
    """Tudo o que o boletim mostra. Não contém a hora em que foi gerado."""

    week: str
    first_day: str
    last_day: str
    cutoff: str
    indicators: list[Indicator]
    charts: list[dict]
    revisions: list[dict]
    more_revisions: int
    has_previous: bool
    health: list[dict]
    lost: list[str]
    attributions: list[str]
    captures: list[str] = field(default_factory=list)
    portfolio: dict | None = None  # só percentuais, nunca valores
    detections: list[str] = field(default_factory=list)  # convites a investigar
    theses: list[dict] = field(default_factory=list)  # teses abertas ou vencidas
    signals: list[dict] = field(default_factory=list)  # experimentos e acompanhamento


# ------------------------------------------------------------------------ cálculo


class _Reader:
    """Lê cada série em dois instantes: o do corte e o da comparação."""

    def __init__(self, con, config: Config, now: datetime, before: datetime) -> None:
        self.con = con
        self.config = config
        self.now = now
        self.before = before
        self.places = config.app.interface.casas_decimais

    def series(self, series_id: str, known_at: datetime) -> pd.DataFrame:
        return asof_series(self.con, series_id, known_at)

    def simple(self, key: str, series_id: str, label: str, unit: str, level: bool) -> Indicator:
        """Valor atual nos dois cortes. `level`: variação em %; senão, em pontos percentuais."""
        source_id = series_id.partition(":")[0]
        now = current_row(self.series(series_id, self.now), self.now)
        old = current_row(self.series(series_id, self.before), self.before)
        return self.compare(key, label, source_id, unit, _pair(now), _pair(old), level)

    def compare(self, key, label, source_id, unit, now, old, level) -> Indicator:
        if now is None:
            return Indicator(key, label, source_id, unit, None, NO_DATA, "", "")
        value, period, captures = now
        if old is None:
            change = "sem comparação"
        elif value == old[0]:
            change = "igual" if period == old[1] else f"igual ao de {old[1]}"
        else:
            if level and old[0]:
                change = f"{signed((value / old[0] - 1) * 100)}%"
            elif unit.startswith("%"):
                change = f"{signed(value - old[0], needed_places(value, self.places))} p.p."
            else:
                change = signed(value - old[0], needed_places(value, self.places))
            change += f" (era {number(old[0], self.places)}"
            change += ")" if period == old[1] else f", {old[1]})"
        text = number(value, self.places)
        return Indicator(key, label, source_id, unit, value, text, period, change, captures)


def _pair(row) -> tuple[float, str, tuple[str, ...]] | None:
    if row is None:
        return None
    return float(row["value"]), _period(row["valid_start"], row["valid_end"]), (row["capture_id"],)


def _period(start, end) -> str:
    return f"{start:%d/%m/%Y}" if start == end else f"{start:%m/%Y}"


def twelve_months(series: pd.DataFrame, known_at: datetime) -> list[tuple[date, float, tuple]]:
    """IPCA acumulado em 12 meses, em cada mês. Mês que falta quebra a conta: sem estimativa."""
    known = series[series["valid_start"] <= pd.Timestamp(to_local(known_at).date())]
    months = [d.year * 12 + d.month for d in known["valid_start"]]
    found = []
    for end in range(11, len(known)):
        if months[end] - months[end - 11] != 11:
            continue
        window = known.iloc[end - 11 : end + 1]
        total = ((1 + window["value"] / 100).prod() - 1) * 100
        day = window["valid_start"].iloc[-1].date()
        found.append((day, float(total), tuple(sorted(set(window["capture_id"])))))
    return found


def _ipca_year(reader: _Reader) -> Indicator:
    def last(known_at: datetime):
        values = twelve_months(reader.series("bcb_sgs:433", known_at), known_at)
        return (values[-1][1], f"{values[-1][0]:%m/%Y}", values[-1][2]) if values else None

    label = "IPCA em 12 meses (calculado)"
    now, old = last(reader.now), last(reader.before)
    return reader.compare("ipca_12m", label, "bcb_sgs", "%", now, old, False)


def _focus(reader: _Reader, series: pd.DataFrame) -> list[Indicator]:
    """Medianas para o ano do corte e o seguinte."""
    year = to_local(reader.now).year
    source = find_source(reader.config.sources, "bcb_focus")
    found = []
    for name in source.indicadores:
        code = slug(name)
        for target in (year, year + 1):
            plain = f"bcb_focus:{code}:{target}:mediana"
            ids = [plain] + [
                i
                for i in sorted(series["series_id"])
                if i != plain
                and i.startswith(f"bcb_focus:{code}:")
                and i.endswith(f":{target}:mediana")
            ]
            options = []
            for series_id in ids:
                detail = series_id.split(":")[2] if series_id != plain else ""
                extra = f" ({detail.replace('-', ' ')})" if detail else ""
                options.append(
                    reader.simple(
                        f"focus_{code}{f'_{detail}' if detail else ''}_{target - year}",
                        series_id,
                        f"Focus, {name}{extra} em {target}",
                        FOCUS_UNITS.get(code, "não informada"),
                        level=code == "cambio",
                    )
                )
            known = [o for o in options if o.value is not None]
            found += known or options[:1]
    return found


BONDS = (("prefixado", "Tesouro Prefixado", 3), ("ipca_bond", "Tesouro IPCA+", 10))


def _bonds(reader: _Reader) -> list[Indicator]:
    """Taxa de compra do título com vencimento mais perto do prazo, entre os cotados na data."""
    found = []
    today = to_local(reader.now).date()
    for key, title, years in BONDS:
        prefix = f"tesouro_direto:{title.lower().replace(' ', '-')}:"
        latest = latest_by_prefix(reader.con, prefix, ":taxa_compra", reader.now)
        label = f"{title}, cerca de {years} anos, taxa de compra"
        unit = "% ao ano" if key == "prefixado" else "% ao ano + IPCA"
        if latest.empty:
            empty = Indicator(key, label, "tesouro_direto", unit, None, NO_DATA, "", "")
            found.append(empty)
            continue
        quoted = latest[latest["valid_start"] == latest["valid_start"].max()]
        goal = date(today.year + years, today.month, min(today.day, 28))
        dated = [(date.fromisoformat(i.split(":")[2]), i) for i in quoted["series_id"]]
        maturity, series_id = min(dated, key=lambda d: (abs((d[0] - goal).days), d[0]))
        label = f"{title} {maturity:%d/%m/%Y}, taxa de compra"
        found.append(reader.simple(key, series_id, label, unit, level=False))
    return found


def _indicators(reader: _Reader) -> list[Indicator]:
    return [
        reader.simple("selic", "bcb_sgs:432", "Meta Selic", "% ao ano", False),
        reader.simple("cdi", "bcb_sgs:12", "CDI", "% ao dia", False),
        reader.simple("dolar", "bcb_sgs:1", "Dólar PTAX, venda", "R$ por US$", True),
        reader.simple("ipca", "bcb_sgs:433", "IPCA do mês", "% ao mês", False),
        _ipca_year(reader),
        reader.simple("igpm", "bcb_sgs:189", "IGP-M do mês", "% ao mês", False),
        reader.simple("ibcbr", "bcb_sgs:24363", "IBC-Br, sem ajuste sazonal", "índice", True),
        *_focus(reader, list_series(reader.con)),
        *_bonds(reader),
    ]


def indicators_at(con, config: Config, now: datetime, before: datetime) -> list[Indicator]:
    """Os indicadores do boletim num instante qualquer, para o dossiê."""
    return _indicators(_Reader(con, config, now, before))


def _charts(reader: _Reader) -> list[dict]:
    today = pd.Timestamp(to_local(reader.now).date())

    def recent(series_id: str, days: int) -> list[tuple[date, float]]:
        data = reader.series(series_id, reader.now)
        kept = data[
            (data["valid_start"] <= today) & (data["valid_start"] > today - timedelta(days=days))
        ]
        return [
            (d.date(), float(v)) for d, v in zip(kept["valid_start"], kept["value"], strict=True)
        ]

    ipca = twelve_months(reader.series("bcb_sgs:433", reader.now), reader.now)
    year = to_local(reader.now).year
    plans = [
        ("Meta Selic, dois anos", "% ao ano", recent("bcb_sgs:432", 731)),
        ("Dólar PTAX de venda, um ano", "R$ por US$", recent("bcb_sgs:1", 366)),
        ("IPCA em 12 meses, cinco anos", "%", [(d, v) for d, v, _ in ipca[-60:]]),
        (
            f"Focus, mediana do IPCA de {year}, um ano",
            "%",
            recent(f"bcb_focus:ipca:{year}:mediana", 366),
        ),
    ]
    charts = [{"title": t, "unit": u, "svg": line_chart(t, u, p)} for t, u, p in plans]
    return [chart for chart in charts if chart["svg"]]


def _revisions(reader: _Reader) -> tuple[list[dict], int]:
    data = revised_between(reader.con, reader.before, reader.now)
    free = {s.id for s in reader.config.sources.ativas if s.redistribuicao == "livre"}
    data = data[data["source_id"].isin(free)]
    rows = [
        {
            "name": row.name_,
            "unit": row.unit,
            "period": _period(row.valid_start, row.valid_end),
            "old": number(row.old_value, reader.places),
            "new": number(row.new_value, reader.places),
            "source_id": row.source_id,
            "capture_id": row.capture_id,
        }
        for row in data.rename(columns={"name": "name_"}).head(MAX_REVISIONS).itertuples()
    ]
    return rows, max(0, len(data) - MAX_REVISIONS)


def _health(
    sources: list[ActiveSource], attempts: list[dict], unread: dict[str, int], cutoff: datetime
) -> list[dict]:
    rows = []
    for source in sources:
        health = source_health(attempts, source.id, source.frequencia, cutoff)
        notes = []
        if health.late:
            notes.append("atrasada")
        if health.failures_in_a_row:
            notes.append(f"{health.failures_in_a_row} falha(s) seguida(s)")
        if unread.get(source.id):
            notes.append(f"{unread[source.id]} captura(s) que não puderam ser lidas")
        last = health.last_check
        rows.append(
            {
                "name": source.nome,
                "last_check": f"{to_local(last):%d/%m/%Y}" if last else "nunca",
                "status": "; ".join(notes) or ("em dia" if last else "ainda não verificada"),
                "ok": not notes and last is not None,
            }
        )
    return rows


def _portfolio(con, root: Path, cutoff: datetime) -> dict | None:
    """Percentuais da carteira enviada até o corte.

    Só entra o que o GII sabe repetir depois: caixa, valor informado, Tesouro e dólar. Preço
    consultado na hora ou lido de arquivo do usuário não é guardado e fica de fora.
    """
    version = version_on(root, to_local(cutoff).date(), saved_until=cutoff)
    if version is None:
        return None
    valuation = value_portfolio(con, read_version(version), cutoff)
    shares = weights(values_by(valuation, "ativo"))
    sources = {i.source_id for i in valuation.priced if i.source_id}
    if any(i.position.currency == "USD" for i in valuation.priced):
        sources.add("bcb_sgs")
    return {
        "since": f"{version.valid_from:%d/%m/%Y}",
        "total": len(valuation.items),
        "priced": len(valuation.priced),
        "groups": [
            {
                "title": title,
                "rows": [
                    {"name": name, "share": f"{fixed(share * 100, 1)}%"}
                    for name, share in weights(values_by(valuation, group)).items()
                ],
            }
            for group, title in (("classe", "Classe"), ("moeda", "Moeda"))
        ],
        "hhi": fixed(hhi(shares), 2) if shares else NO_DATA,
        "number": fixed(effective_number(shares), 2) if shares else NO_DATA,
        "sources": sorted(sources),
        "captures": sorted({c for i in valuation.priced for c in i.capture_ids}),
    }


WATCHED = (  # série livre e diária: (código, nome, é taxa?)
    ("bcb_sgs:1", "Dólar PTAX", False),
    ("fed_board:RIFLGFCY10", "Título dos EUA de 10 anos", True),
)


def _detections(reader: _Reader) -> list[str]:
    """Só séries guardadas pelo GII, com novidade na semana."""
    found = []
    since = to_local(reader.now).date() - timedelta(days=6)
    for series_id, name, is_rate in WATCHED:
        data = reader.series(series_id, reader.now)
        data = data[data["valid_start"] <= pd.Timestamp(to_local(reader.now).date())]
        values = pd.Series(data["value"].to_numpy(), index=pd.DatetimeIndex(data["valid_start"]))
        found += [
            f"{d.name}: {d.text}" for d in detect_changes(name, values, is_rate) if d.day >= since
        ]
    return found


def _theses(root: Path, cutoff: datetime) -> list[dict]:
    today = to_local(cutoff).date()
    return [
        {"title": t.titulo, "due": f"{t.due:%d/%m/%Y}", "state": t.state(today)}
        for t in list_theses(root, cutoff)
        if t.state(today) != "avaliada"
    ]


def count_bulletins(root: Path, before: str = "9999") -> int:
    """Semanas já publicadas, sem contar edições repetidas."""
    base = root / FOLDER
    names = [p.name for p in base.iterdir()] if base.is_dir() else []
    return sum(bool(re.fullmatch(r"\d{4}-S\d{2}", n)) and n < before for n in names)


def _signals(con, state: State, config: Config, env: EnvSettings, week: Week) -> list[dict]:
    """Só o estado de cada experimento, sem nenhum número de desempenho."""
    cutoff, done = week_cutoff(*week), count_bulletins(state.root, week_name(week))
    rows = []
    for experiment in list_experiments(state.root, cutoff):
        report = build_report(con, state, config, env, experiment, cutoff, done)
        approved = report.decision in ("aprovado_em_acompanhamento", "contrariado")
        rows.append(
            {
                "name": experiment.id,
                "decision": DECISIONS[report.decision],
                "tracking": f"{TRACKING[report.tracking.state]}, {report.tracking.weeks} semana(s)"
                if approved
                else "",
            }
        )
    return rows


def build_content(con, state: State, config: Config, env: EnvSettings, week: Week) -> Content:
    """Monta o boletim só com o que era conhecido no corte (R1 e T15)."""
    cutoff = week_cutoff(*week)
    reader = _Reader(con, config, cutoff, week_cutoff(*previous_week(week)))
    attempts = [a for a in state.read("tentativas") if moment(a) <= cutoff]
    accepted = set(latest_acks([t for t in state.read("termos") if moment(t) <= cutoff]))

    indicators = _indicators(reader)
    revisions, more = _revisions(reader)
    sources = [s for s in config.sources.ativas if s.id in accepted and has_connector(s)]
    portfolio = _portfolio(con, state.root, cutoff) if config.app.boletim.incluir_carteira else None
    used = {i.source_id for i in indicators} | {r["source_id"] for r in revisions}
    used |= set(portfolio["sources"]) if portfolio else set()
    for source_id in sorted(used):  # dado restrito nunca entra como valor
        if find_source(config.sources, source_id).redistribuicao == "proibida":
            raise GiiError(f"o boletim não pode mostrar valores de {source_id}")
    monday = date.fromisocalendar(*week, 1)
    captures = {c for i in indicators for c in i.captures} | {r["capture_id"] for r in revisions}
    captures |= set(portfolio["captures"]) if portfolio else set()
    return Content(
        week=week_name(week),
        first_day=f"{monday:%d/%m/%Y}",
        last_day=f"{monday + timedelta(days=6):%d/%m/%Y}",
        cutoff=f"{to_local(cutoff):%d/%m/%Y às %H:%M:%S}",
        indicators=indicators,
        charts=_charts(reader),
        revisions=revisions,
        more_revisions=more,
        has_previous=any(moment(a) <= reader.before for a in attempts),
        health=_health(sources, attempts, unread_captures(con, cutoff), cutoff),
        lost=[week_name(w) for w in lost_weeks(attempts, cutoff)],
        attributions=[find_source(config.sources, s).atribuicao for s in sorted(used)],
        captures=sorted(captures),
        portfolio=portfolio,
        detections=_detections(reader),
        theses=_theses(state.root, cutoff),
        signals=_signals(con, state, config, env, week),
    )


# ---------------------------------------------------------------------- arquivos


def _markdown_cell(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).replace("|", "\\|")


def render(content: Content) -> dict[str, str]:
    """HTML e Markdown. O mesmo conteúdo gera sempre os mesmos bytes."""
    texts = {}
    for name in FILES:
        environment = Environment(
            loader=FileSystemLoader(_TEMPLATES, encoding="utf-8"),
            autoescape=name.endswith(".html"),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )
        environment.filters["celula"] = _markdown_cell
        texts[name] = environment.get_template(name).render(b=content)
    return texts


def publish(state: State, config: Config, week: Week, folder_name: str) -> Path:
    """Grava os três arquivos de uma vez: a pasta só ganha o nome final quando está completa."""
    with open_db(database_path(state.root)) as con:
        content = build_content(con, state, config, load_env(state.root), week)
    target = inside(state.root, f"{FOLDER}/{folder_name}")
    if target.exists():
        raise GiiError(f"o boletim {folder_name} já existe e não pode ser trocado")
    temporary = target.with_name(f"{folder_name}.tmp")
    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir(parents=True)
    texts = {name: redact(text, state.secrets) for name, text in render(content).items()}
    for name, text in texts.items():
        (temporary / name).write_bytes(text.encode("utf-8"))
    manifest = {
        "boletim": folder_name,
        "semana": content.week,
        "corte": week_cutoff(*week).isoformat(timespec="microseconds"),
        "sha256": {n: hashlib.sha256(t.encode("utf-8")).hexdigest() for n, t in texts.items()},
        "code_version": code_version(state.root),
        "gerado_em": state.clock.now().isoformat(timespec="microseconds"),
        "capturas": content.captures,
        "indicadores": [asdict(indicator) for indicator in content.indicators],
    }
    text = json.dumps(manifest, ensure_ascii=False, indent=2)
    (temporary / MANIFEST).write_bytes(redact(text, state.secrets).encode("utf-8"))
    os.replace(temporary, target)
    log_event(logging.INFO, f"boletim publicado: {folder_name}")
    return target


def publish_pending(state: State, config: Config) -> list[str]:
    """Um boletim por semana encerrada que teve verificação e ainda não tem o seu."""
    if not database_path(state.root).exists():
        return []
    checks = check_moments(state.read("tentativas"))
    weeks, _ = closed_weeks(checks, state.clock.now())
    done = []
    for week in weeks:
        name = week_name(week)
        if not inside(state.root, f"{FOLDER}/{name}").exists():
            publish(state, config, week, name)
            done.append(name)
    return done


def republish(state: State, config: Config, name: str) -> str:
    """Nova edição ao lado da original, com o mesmo corte. A original não muda."""
    week = parse_week(name)
    if week is None:
        raise GiiError(f"semana inválida: {name}", "Use o formato 2027-S03.")
    if not inside(state.root, f"{FOLDER}/{name}").exists():
        raise GiiError(f"não existe boletim da semana {name}", "Veja a lista na tela Boletins.")
    edition = 2
    while inside(state.root, f"{FOLDER}/{name}-r{edition}").exists():
        edition += 1
    publish(state, config, week, f"{name}-r{edition}")
    return f"{name}-r{edition}"


@dataclass(frozen=True)
class Published:
    name: str
    folder: Path
    manifest: dict
    intact: bool  # os arquivos conferem com o SHA-256 da publicação


def list_published(root: Path) -> list[Published]:
    """Do mais recente ao mais antigo. Lê só os arquivos: não consulta o banco."""
    base = root / FOLDER
    found = []
    for folder in sorted(base.iterdir(), reverse=True) if base.is_dir() else []:
        if not re.fullmatch(r"\d{4}-S\d{2}(-r\d+)?", folder.name):
            continue
        try:
            manifest = json.loads((folder / MANIFEST).read_text("utf-8"))
            intact = all(
                hashlib.sha256((folder / name).read_bytes()).hexdigest() == manifest["sha256"][name]
                for name in FILES
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log_event(logging.ERROR, f"boletim {folder.name} incompleto ou ilegível", exc)
            manifest, intact = {}, False
        found.append(Published(folder.name, folder, manifest, intact))
    return found
