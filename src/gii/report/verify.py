"""Conferência geral: cada etapa, com os dados de verdade deste computador.

Os testes automáticos usam dados inventados. Aqui se vê o que as fontes reais trouxeram. Só lê:
nada é baixado, publicado ou corrigido.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from gii.calc.curve_br import BONDS, curve_points
from gii.calc.funds import split_flows
from gii.core.clock import to_local
from gii.core.config import Config, EnvSettings
from gii.core.diagnostics import code_version
from gii.core.logs import log_event
from gii.core.redact import redact
from gii.core.text import fixed, number
from gii.data.asof import (
    asof_fund_flows,
    asof_series,
    current_row,
    latest_by_prefix,
    list_all_vintages,
)
from gii.data.backup import last_backup
from gii.data.db import database_path, open_db, to_db
from gii.data.state import State, moment
from gii.data.vault import SIDECAR, read_capture
from gii.portfolio.loader import list_versions, read_version
from gii.report.bulletin import list_published
from gii.report.health import current_attempts, source_health
from gii.sources.nefin import FACTORS
from gii.sources.price_files import find_files, load_history, price_folders
from gii.sources.registry import has_connector
from gii.sources.terms import SourceStatus, current_acks, source_status
from gii.sources.usa import BLS_SERIES, COT_MARKETS
from gii.thesis.store import list_theses
from gii.validation.registry import list_experiments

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
            if not has_connector(source) or source.situacao == "opcional":
                continue
            stage = source.captura_na_etapa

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

            found.append((stage, source.nome, check))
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

    def bulletins(self) -> Result:
        published = list_published(self.state.root)
        if not published:
            return PENDING, "sai na primeira atualização depois de um domingo"
        broken = [p.name for p in published if not p.intact]
        if broken:
            return FAILED, f"alterado depois de publicado: {', '.join(broken)}"
        return OK, f"{len(published)} publicado(s), todos iguais ao original"

    def portfolio(self) -> Result:
        versions = list_versions(self.state.root)
        if not versions:
            return PENDING, "preencha em Carteira"
        return OK, f"{len(read_version(versions[-1]))} posições na versão mais recente"

    def price_files(self) -> Result:
        files = find_files(price_folders(self.config, self.env))
        if not files.b3 and not files.us:
            return PENDING, "nenhum arquivo da B3 ou do Stooq encontrado"
        asked = ({"PETR4.SA", "BOVA11.SA"} if files.b3 else set()) | (
            {"SPY.US"} if files.us else set()
        )
        history = load_history(files, asked)
        if history.problems:
            return FAILED, " ".join(history.problems)
        missing = asked - set(history.series)
        if missing:
            return FAILED, f"não achei nos arquivos: {', '.join(sorted(missing))}"
        ends = ", ".join(f"{n} até {s.index[-1]:%d/%m/%Y}" for n, s in history.series.items())
        return OK, ends

    def dossiers(self) -> Result:
        count = len(list((self.state.root / "resultados/dossies").glob("*_dossie*.md")))
        return (OK, f"{count} gravado(s)") if count else (PENDING, "gere um em Boletins")

    def nefin(self) -> Result:
        """Sem nenhum número de desempenho: só se os seis fatores chegaram."""
        if reason := self.usable("nefin_factors"):
            return PENDING, reason
        missing = [f for f in FACTORS if self.last_value(f"nefin_factors:{f}") is None]
        if missing:
            return FAILED, f"faltam fatores: {', '.join(missing)}"
        day = self.last_value("nefin_factors:WML")[1]
        return OK, f"seis fatores, até {day:%d/%m/%Y}"

    def experiments(self) -> Result:
        found = list_experiments(self.state.root)
        if found:
            return OK, f"{len(found)} registrado(s)"
        if self.config.experiment.regra is None:
            return PENDING, "escolha a regra em configs/experimento.yaml"
        return PENDING, "registre no Laboratório"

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

    def funds(self) -> Result:
        for source_id in ("cvm_informe_diario", "cvm_cadastro"):
            if reason := self.usable(source_id):
                return PENDING, reason
        since = to_local(self.now).date() - timedelta(days=45)
        flows, coverage = split_flows(asof_fund_flows(self.con, since, self.now))
        if flows.empty:
            return FAILED, "nenhum fundo classificado nos últimos 45 dias"
        text = (
            f"{flows['fund_class'].nunique()} classes; sem classificação: "
            f"{fixed(coverage['sem_classe'] * 100, 1)}% do patrimônio"
        )
        return (OK if coverage["sem_classe"] < 0.5 else FAILED), text

    def bls(self) -> Result:
        if reason := self.usable("bls"):
            return PENDING, reason
        missing = [code for code in BLS_SERIES if self.last_value(f"bls:{code}") is None]
        return (FAILED, f"faltam séries: {', '.join(missing)}") if missing else (OK, "4 séries")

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

    def positioning(self) -> Result:
        if reason := self.usable("cftc_cot"):
            return PENDING, reason
        missing = [
            name
            for code, name in COT_MARKETS.items()
            if self.last_value(f"cftc_cot:{code.lower()}:alavancados") is None
        ]
        if missing:
            return FAILED, f"contratos sem dado: {', '.join(missing)}"
        return OK, f"{len(COT_MARKETS)} contratos"

    def theses(self) -> Result:
        found = list_theses(self.state.root)
        return (OK, f"{len(found)} registrada(s)") if found else (PENDING, "opcional: tela Teses")

    def plan(self) -> list[tuple[str, str, Callable[[], Result]]]:
        def value(series_id, low, high, days):
            return lambda: self.plausible(series_id, low, high, days)

        return [
            *self.sources(),
            ("E1", "Capturas íntegras", self.vault),
            ("E2", "Backup", self.backup),
            ("E3", "Viagem no tempo", self.time_travel),
            ("E3", "Meta Selic (% ao ano)", value("bcb_sgs:432", 1, 50, 60)),
            ("E3", "Dólar (R$)", value("bcb_sgs:1", 1, 30, 12)),
            ("E3", "IPCA do mês (%)", value("bcb_sgs:433", -3, 5, 75)),
            ("E4", "Boletins", self.bulletins),
            ("E6", "Carteira", self.portfolio),
            ("E6", "Arquivos de preço", self.price_files),
            ("E7", "Dossiê", self.dossiers),
            ("E8", "Fatores do NEFIN", self.nefin),
            ("E9", "Experimentos", self.experiments),
            ("E10", "Curva de juros", self.curve),
            ("E10", "Fundos por classe", self.funds),
            ("E11", "BLS: inflação e emprego", self.bls),
            ("E11", "Juros dos EUA, 10 anos (%)", value("fed_board:RIFLGFCY10", 0.1, 20, 12)),
            ("E11", "Versões do Fed da Filadélfia", self.vintages),
            ("E11", "Posicionamento", self.positioning),
            ("E12", "Teses", self.theses),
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
            Check("E3", "Banco", PENDING, "ainda não existe: aceite uma fonte e atualize")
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
        report.checks.sort(key=lambda c: int(c.stage[1:]))
    lines = [
        f"# Conferência do GII, {now:%d/%m/%Y %H:%M}",
        "",
        f"Versão: {code_version(state.root)}. {report.summary()}",
        "",
        "| Etapa | Item | Resultado | Detalhe |",
        "|---|---|---|---|",
        *(
            f"| {c.stage} | {c.name} | {c.state} | {c.detail.replace('|', '/')} |"
            for c in report.checks
        ),
        "",
    ]
    report.path.write_bytes(redact("\n".join(lines), state.secrets).encode("utf-8"))
    return report
