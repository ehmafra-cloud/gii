"""Conferência geral, com os dados de verdade deste computador.

Os testes automáticos usam dados inventados. Aqui se vê o que as fontes reais trouxeram. Só lê:
nada é baixado, publicado ou corrigido.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from gii.calc.curve_br import BONDS, curve_points
from gii.core.clock import to_local
from gii.core.config import Config, EnvSettings
from gii.core.diagnostics import code_version
from gii.core.logs import log_event
from gii.core.redact import redact
from gii.core.text import number
from gii.data.asof import asof_series, current_row, latest_by_prefix, list_all_vintages
from gii.data.backup import last_backup
from gii.data.db import database_path, open_db, to_db
from gii.data.state import State, moment
from gii.data.vault import SIDECAR, read_capture
from gii.forecast.ledger import FILE, OUTCOMES, first_broken_line, read_predictions
from gii.package.documents import LEVEL_1, is_complete
from gii.package.publish import broken_files, current_package
from gii.package.select import estimate_tokens
from gii.package.skill import build_skill
from gii.report.health import current_attempts, source_health
from gii.sources.price_files import find_files, price_folders
from gii.sources.registry import has_connector
from gii.sources.terms import SourceStatus, current_acks, source_status

OK, FAILED, PENDING = "OK", "FALHOU", "PENDENTE"


@dataclass(frozen=True)
class Check:
    stage: str
    name: str
    state: str
    detail: str


@dataclass
class CheckReport:
    path: Path
    checks: list[Check] = field(default_factory=list)

    def count(self, state: str) -> int:
        return sum(c.state == state for c in self.checks)

    @property
    def failed(self) -> int:
        return self.count(FAILED)

    def summary(self) -> str:
        return f"{self.count(OK)} OK, {self.failed} com falha, {self.count(PENDING)} pendente(s)."


Result = tuple[str, str]


class _Checker:
    def __init__(self, con, state: State, config: Config, env: EnvSettings) -> None:
        self.con, self.state, self.config, self.env = con, state, config, env
        self.now = state.clock.now()
        self.acks = current_acks(state)
        self.attempts = current_attempts(state)

    def usable(self, source_id: str) -> str | None:
        """Motivo para não conferir, ou None se a fonte está liberada e já foi capturada."""
        source = next(s for s in self.config.sources.ativas if s.id == source_id)
        status = source_status(source, self.acks.get(source_id), self.env)
        if status not in (SourceStatus.RELEASED, SourceStatus.MANUAL):
            return f"{status}: veja Fontes e termos"
        if not any(self.captures(source_id)):
            return "sem captura: clique em Atualizar agora"
        return None

    def captures(self, source_id: str) -> list[Path]:
        return sorted((self.state.root / "dados/brutos" / source_id).rglob("*" + SIDECAR))

    def last_value(self, series_id: str) -> tuple[float, datetime] | None:
        row = current_row(asof_series(self.con, series_id, self.now), self.now)
        return None if row is None else (float(row["value"]), row["valid_start"])

    # ------------------------------------------------------------ conferências

    def sources(self) -> list[tuple[str, str, Callable[[], Result]]]:
        found = []
        for source in self.config.sources.ativas:
            if not has_connector(source):
                continue

            def check(source=source) -> Result:
                if reason := self.usable(source.id):
                    return PENDING, reason
                health = source_health(self.attempts, source.id, source.frequencia, self.now)
                if health.last_failure:
                    return FAILED, f"última atualização falhou: {health.last_failure}"
                unread = self.con.execute(
                    "SELECT resource, error FROM captures WHERE source_id = $id AND error IS NOT "
                    "NULL ORDER BY captured_at DESC LIMIT 1",
                    {"id": source.id},
                ).fetchall()
                if unread:
                    return FAILED, f"não consegui ler {unread[0][0]}: {unread[0][1]}"
                if health.late:
                    return FAILED, "atrasada: clique em Atualizar agora"
                return OK, f"{len(self.captures(source.id))} captura(s) guardada(s)"

            found.append(("Fontes", source.nome, check))
        return found

    def vault(self) -> Result:
        sidecars = sorted((self.state.root / "dados/brutos").rglob("*" + SIDECAR))
        if not sidecars:
            return PENDING, "nenhuma captura"
        for sidecar in sidecars[-200:]:
            read_capture(sidecar)  # levanta erro se o SHA-256 não conferir
        return OK, f"{min(200, len(sidecars))} de {len(sidecars)} capturas conferidas pelo SHA-256"

    def backup(self) -> Result:
        if not self.env.backup_dir:
            return PENDING, "GII_BACKUP_DIR está vazio no .env"
        last = last_backup(self.state.read("backups"))
        if last is None:
            return PENDING, "nenhum backup feito"
        days = (self.now - moment(last)).days
        limit = self.config.app.backup.avisar_apos_dias
        return (OK if days <= limit else FAILED), f"último backup há {days} dia(s)"

    def time_travel(self) -> Result:
        later = self.con.execute(
            "SELECT count(*) FROM observations WHERE available_at > $now", {"now": to_db(self.now)}
        ).fetchall()[0][0]
        if later:
            return FAILED, f"{later} valor(es) com captura no futuro"
        total = self.con.execute("SELECT count(*) FROM observations").fetchall()[0][0]
        return (OK, f"{total} valores no banco") if total else (PENDING, "banco vazio")

    def plausible(self, series_id: str, low: float, high: float, max_days: int) -> Result:
        if reason := self.usable(series_id.partition(":")[0]):
            return PENDING, reason
        found = self.last_value(series_id)
        if found is None:
            return FAILED, "a série não apareceu no banco"
        value, day = found
        text = f"{number(value)} em {day:%d/%m/%Y}"
        if not low <= value <= high:
            return FAILED, f"{text}: fora da faixa esperada, de {low:g} a {high:g}"
        if (to_local(self.now).date() - day.date()).days > max_days:
            return FAILED, f"{text}: dado antigo demais"
        return OK, text

    def ledger(self) -> Result:
        for name in (FILE, OUTCOMES):
            broken = first_broken_line(self.state.root / name)
            if broken:
                return FAILED, f"{name}: a linha {broken} foi alterada ou apagada"
        count = len(read_predictions(self.state.root))
        return (OK, f"{count} previsões, corrente íntegra") if count else (PENDING, "vazio")

    def package(self) -> Result:
        folder = current_package(self.state.root)
        if folder is None:
            return PENDING, "clique em Atualizar e gerar pacote"
        broken = broken_files(folder)
        if broken:
            return FAILED, f"{folder.name}: arquivos alterados: {', '.join(broken[:5])}"
        texts = {p: p.read_text("utf-8") for p in folder.rglob("*.md") if p.name != "modelo.md"}
        cut = [p.name for p, text in texts.items() if not is_complete(text)]
        if cut:
            return FAILED, f"arquivos cortados: {', '.join(cut)}"
        size = sum(estimate_tokens(t) for p, t in texts.items() if p.stem in LEVEL_1)
        limit = self.config.app.pacote.tokens_nivel_1
        text = f"{folder.name}: {size} tokens no nível 1, de até {limit}"
        return (OK if size <= limit else FAILED), text

    def skill(self) -> Result:
        return OK, f"{len(build_skill(self.state.root)) / 1024:.0f} KB, pronta para enviar"

    def price_files(self) -> Result:
        files = find_files(price_folders(self.config, self.env))
        if not files.b3:
            return PENDING, "nenhum arquivo da B3 encontrado: baixe pelos links em Fontes e termos"
        years = sorted(files.b3)
        us = "com o arquivo do Stooq" if files.us else "sem o arquivo do Stooq"
        return OK, f"B3 de {years[0]} a {years[-1]}, {len(years)} arquivo(s), {us}"

    def curve(self) -> Result:
        if reason := self.usable("tesouro_direto"):
            return PENDING, reason
        today = to_local(self.now).date()
        sizes = [
            len(
                curve_points(
                    latest_by_prefix(self.con, f"tesouro_direto:{slug}:", ":taxa_compra", self.now),
                    today,
                )
            )
            for slug in BONDS.values()
        ]
        text = f"{sizes[0]} títulos prefixados e {sizes[1]} IPCA+"
        return (OK if min(sizes) >= 2 else FAILED), text

    def vintages(self) -> Result:
        if reason := self.usable("philly_rtdsm"):
            return PENDING, reason
        counts = {
            name: list_all_vintages(self.con, f"philly_rtdsm:{name}", self.now)[
                "published_at"
            ].nunique()
            for name in ("routput", "pcpi")
        }
        text = ", ".join(f"{name}: {count} versões" for name, count in counts.items())
        return (OK if min(counts.values()) > 100 else FAILED), text

    def plan(self) -> list[tuple[str, str, Callable[[], Result]]]:
        def value(series_id, low, high, days):
            return lambda: self.plausible(series_id, low, high, days)

        return [
            *self.sources(),
            ("Dados", "Capturas íntegras", self.vault),
            ("Dados", "Backup", self.backup),
            ("Dados", "Viagem no tempo", self.time_travel),
            ("Dados", "Meta Selic (% ao ano)", value("bcb_sgs:432", 1, 50, 60)),
            ("Dados", "Dólar (R$)", value("bcb_sgs:1", 1, 30, 12)),
            ("Dados", "IPCA do mês (%)", value("bcb_sgs:433", -3, 5, 75)),
            ("Dados", "Juros dos EUA, 10 anos (%)", value("fed_board:RIFLGFCY10", 0.1, 20, 12)),
            ("Dados", "Curva de juros do Brasil", self.curve),
            ("Dados", "Versões do Fed da Filadélfia", self.vintages),
            ("Dados", "Arquivos de preço", self.price_files),
            ("Pacote", "Pacote atual", self.package),
            ("Pacote", "Registro de previsões", self.ledger),
            ("Pacote", "Skill para o Claude", self.skill),
        ]


def run_checks(state: State, config: Config, env: EnvSettings) -> CheckReport:
    """Uma conferência que quebra vira FALHOU e não impede as outras."""
    now = to_local(state.clock.now())
    folder = state.root / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    report = CheckReport(folder / f"verificacao_{now:%Y-%m-%d}.md")
    path = database_path(state.root)
    if not path.exists():
        report.checks.append(
            Check("Dados", "Banco", PENDING, "ainda não existe: aceite uma fonte e atualize")
        )
    else:
        with open_db(path) as con:
            for stage, name, check in _Checker(con, state, config, env).plan():
                try:
                    result, detail = check()
                except Exception as exc:
                    log_event(logging.ERROR, f"conferência falhou: {name}", exc)
                    result, detail = FAILED, f"{type(exc).__name__}: {exc}"
                report.checks.append(Check(stage, name, result, " ".join(detail.split())))
    lines = [
        f"# Conferência do GII, {now:%d/%m/%Y %H:%M}",
        "",
        f"Versão: {code_version(state.root)}. {report.summary()}",
        "",
        "| Parte | Item | Resultado | Detalhe |",
        "|---|---|---|---|",
        *(
            f"| {c.stage} | {c.name} | {c.state} | {c.detail.replace('|', '/')} |"
            for c in report.checks
        ),
        "",
    ]
    report.path.write_bytes(redact("\n".join(lines), state.secrets).encode("utf-8"))
    return report
