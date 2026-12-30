"""Saúde dos dados, calculada só a partir dos registros e de um `known_at` informado."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from gii.data.state import moment

LATE_AFTER_DAYS = {"diaria": 4, "semanal": 10, "mensal": 40}
RUN_STATUS = {
    "ok": "Concluída",
    "partial": "Com falhas",
    "failed": "Falhou",
    "busy": "Não iniciada: já havia outra",
    "interrompida": "Interrompida ou em andamento",
}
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
