"""Saúde dos dados, calculada só a partir dos registros e de um `known_at` informado."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from gii.core.config import Config, EnvSettings
from gii.data.backup import last_backup
from gii.data.state import State, after_purges, moment
from gii.report.weeks import Week, closed_weeks
from gii.sources.registry import has_connector
from gii.sources.terms import SourceStatus, current_acks, source_status

LATE_AFTER_DAYS = {"diaria": 4, "semanal": 10, "mensal": 40}
RUN_STATUS = {
    "ok": "Concluída",
    "partial": "Com falhas",
    "failed": "Falhou",
    "busy": "Não iniciada: já havia outra",
    "interrompida": "Interrompida ou em andamento",
}
FAILURES_TO_WARN = 3
CHECKED = ("new", "unchanged")


@dataclass(frozen=True)
class SourceHealth:
    last_check: datetime | None  # última verificação que deu certo
    last_news: datetime | None  # última vez que veio conteúdo novo
    last_capture_id: str | None
    failures_in_a_row: int  # execuções seguidas, até a mais recente, com alguma falha na fonte
    last_failure: str | None  # mensagem, se a execução mais recente falhou
    late: bool


def source_health(
    attempts: list[dict], source_id: str, frequency: str, known_at: datetime
) -> SourceHealth:
    mine = [a for a in attempts if a.get("source_id") == source_id and moment(a) <= known_at]
    checks = [moment(a) for a in mine if a.get("outcome") in CHECKED]
    news = [a for a in mine if a.get("outcome") == "new"]

    failed_runs: dict[str, str | None] = {}  # execução -> última mensagem de falha
    for attempt in mine:
        run = attempt["run_id"]
        failed_runs.setdefault(run, None)
        if attempt.get("outcome") in ("failed", "quota"):
            failed_runs[run] = f"{attempt.get('resource')}: {attempt.get('message')}"
    messages = list(failed_runs.values())
    in_a_row = 0
    for message in reversed(messages):
        if message is None:
            break
        in_a_row += 1

    last_check = max(checks, default=None)
    limit = timedelta(days=LATE_AFTER_DAYS[frequency])
    return SourceHealth(
        last_check=last_check,
        last_news=moment(news[-1]) if news else None,
        last_capture_id=news[-1].get("capture_id") if news else None,
        failures_in_a_row=in_a_row,
        last_failure=messages[-1] if messages else None,
        late=last_check is not None and known_at - last_check > limit,
    )


def current_attempts(state: State) -> list[dict]:
    """Tentativas em vigor: as anteriores a um expurgo da fonte não contam."""
    return after_purges(state.read("tentativas"), state.read("expurgos"))


def check_moments(attempts: list[dict]) -> list[datetime]:
    """Instantes das verificações que deram certo, em qualquer fonte."""
    return [moment(a) for a in attempts if a.get("outcome") in CHECKED]


def lost_weeks(attempts: list[dict], known_at: datetime) -> list[Week]:
    """Semanas encerradas sem nenhuma verificação: o que mudou nelas pode ter se perdido."""
    known = [instant for instant in check_moments(attempts) if instant <= known_at]
    return closed_weeks(known, known_at)[1]


def disk_share(config: Config, used: int) -> float:
    """Parte do limite de disco já usada: 1.0 é o limite."""
    return used / (config.app.captura.limite_disco_gb * 1024**3)


def build_alerts(
    config: Config, env: EnvSettings, state: State, used: int, known_at: datetime
) -> list[str]:
    """Avisos que aparecem no topo de todas as telas."""
    alerts = []
    acks, attempts = current_acks(state), current_attempts(state)
    for source in config.sources.fontes:
        usable = source_status(source, acks.get(source.id), env) in (
            SourceStatus.RELEASED,
            SourceStatus.MANUAL,
        )
        if not (usable and has_connector(source)):
            continue
        health = source_health(attempts, source.id, source.frequencia, known_at)
        if health.late:
            alerts.append(f"{source.nome}: atrasada, sem verificação há dias.")
        if health.failures_in_a_row >= FAILURES_TO_WARN:
            alerts.append(f"{source.nome}: {health.failures_in_a_row} falhas seguidas.")

    if not env.backup_dir:
        alerts.append("Backup não configurado: seus dados só existem neste computador.")
    else:
        last = last_backup(state.read("backups"))
        limit = config.app.backup.avisar_apos_dias
        if last is None:
            alerts.append("Nenhum backup foi feito até agora.")
        elif known_at - moment(last) > timedelta(days=limit):
            alerts.append(f"O último backup tem mais de {limit} dias.")

    share = disk_share(config, used)
    if share >= 1:
        alerts.append("Limite de disco atingido: a captura está parada. Nada foi apagado.")
    elif share * 100 >= config.app.captura.avisar_em_pct:
        alerts.append(f"Os dados já usam {share:.0%} do limite de disco.")
    return alerts


@dataclass(frozen=True)
class Execution:
    run_id: str
    kind: str
    started: datetime
    ended: datetime | None
    status: str  # ok, partial, failed, busy ou interrompida
    summary: dict


def executions(records: list[dict], known_at: datetime) -> list[Execution]:
    """Da mais recente para a mais antiga. Início sem fim aparece como interrompida."""
    known = [r for r in records if moment(r) <= known_at]
    ends = {r["run_id"]: r for r in known if r.get("event") == "end"}
    found = []
    for start in (r for r in known if r.get("event") == "start"):
        end = ends.get(start["run_id"])
        found.append(
            Execution(
                run_id=start["run_id"],
                kind=start.get("kind", ""),
                started=moment(start),
                ended=moment(end) if end else None,
                status=end.get("status", "") if end else "interrompida",
                summary=end.get("summary") or {} if end else {},
            )
        )
    return sorted(found, key=lambda e: e.started, reverse=True)
