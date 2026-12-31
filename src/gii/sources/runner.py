"""Rotina de captura: o que está na hora, o que baixar e o que registrar."""

import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import httpx

from gii.core.clock import Clock, to_local
from gii.core.config import ActiveSource, Config, EnvSettings
from gii.core.errors import GiiError
from gii.core.logs import log_event
from gii.core.redact import redact
from gii.data.backup import backed_up_today, make_backup, used_bytes
from gii.data.db import BUSY_MESSAGE, DatabaseBusy
from gii.data.normalize import normalize
from gii.data.runs import RunResult, locked_run
from gii.data.state import State, after_purges, moment
from gii.data.vault import save_capture
from gii.report.bulletin import publish_pending
from gii.sources.base import Connector, FetchTask
from gii.sources.http import Downloader, InvalidContent, check_content, new_client
from gii.sources.registry import CONNECTORS, find_source
from gii.sources.terms import SourceStatus, current_acks, reason, source_status

CHECKED = ("new", "unchanged")
BAD = ("failed", "quota")
QUOTA_SHARE = 0.9


def period(every: str, instant: datetime) -> object:
    """Período de São Paulo a que o instante pertence, conforme a periodicidade."""
    day = to_local(instant).date()
    if every == "once":
        return "sempre"
    if every == "day":
        return day
    if every == "week":
        return day.isocalendar()[:2]
    if every == "month":
        return day.year, day.month
    raise ValueError(f"periodicidade desconhecida: {every}")


def is_due(task: FetchTask, attempts: list[dict], now: datetime) -> bool:
    """A regra vale por recurso: o que falhou volta, o que deu certo espera o próximo período."""
    current = period(task.every, now)
    return not any(
        a.get("source_id") == task.source_id
        and a.get("resource") == task.resource
        and a.get("outcome") in CHECKED
        and period(task.every, moment(a)) == current
        for a in attempts
    )


def run_status(outcomes: Counter) -> str:
    if not any(outcomes[name] for name in BAD):
        return "ok"
    return "partial" if any(n for name, n in outcomes.items() if name not in BAD) else "failed"


class Runner:
    def __init__(
        self,
        root: Path,
        config: Config,
        env: EnvSettings,
        state: State,
        clock: Clock,
        client: httpx.Client | None = None,
        connectors: dict[str, Callable[[ActiveSource], Connector]] | None = None,
    ) -> None:
        self.root = root
        self.config = config
        self.env = env
        self.state = state
        self.clock = clock
        self._client = client
        self._used = 0
        self._database_ok = False
        self._connectors = CONNECTORS if connectors is None else connectors

    def update(self) -> RunResult:
        """Todas as fontes liberadas, só o que está na hora."""
        acks = current_acks(self.state)
        released = [
            source
            for source in self.config.sources.fontes
            if source.id in self._connectors
            and source_status(source, acks.get(source.id), self.env) == SourceStatus.RELEASED
        ]
        return self._execute("update", released, only_due=True)

    def fetch(self, source_id: str) -> RunResult:
        """Uma fonte, sem olhar a periodicidade. Termos, intervalo e cota continuam valendo."""
        source = find_source(self.config.sources, source_id)
        ack = current_acks(self.state).get(source.id)
        status = source_status(source, ack, self.env)
        if status not in (SourceStatus.RELEASED, SourceStatus.MANUAL):
            hint = reason(source, status)
            if status == SourceStatus.PENDING:
                hint += f" Rode: gii terms ack {source.id}"
            raise GiiError(f"{source.nome}: {status}", hint)
        if source.id not in self._connectors:
            if source.consulta == "na_hora":
                raise GiiError(f"{source.nome}: só é consultada na tela Carteira")
            raise GiiError(
                f"{source.nome}: a captura ainda não foi criada",
                f"Ela nasce na etapa {source.captura_na_etapa}.",
            )
        return self._execute("fetch", [source], only_due=False)

    # ------------------------------------------------------------------ execução

    def _execute(self, kind: str, sources: list[ActiveSource], only_due: bool) -> RunResult:
        def action() -> RunResult:
            result = self._read_into_database(self._capture(sources, only_due))
            return self._daily_backup(self._bulletins(result)) if kind == "update" else result

        return locked_run(self.state, kind, action)

    def _read_into_database(self, result: RunResult) -> RunResult:
        """Os brutos já estão guardados: falha aqui não perde nada."""
        self._database_ok = False
        try:
            report = normalize(self.root, self.config.sources, self._connectors)
            self._database_ok = True
            failed = report.errors > 0
            note = report.text() if report.captures else ""
        except DatabaseBusy as exc:
            log_event(logging.ERROR, "banco em uso por outra tarefa", exc, hint=BUSY_MESSAGE)
            failed, note = True, "O banco estava em uso: a leitura fica para a próxima."
        except Exception as exc:
            log_event(logging.ERROR, "falha ao atualizar o banco", exc)
            failed, note = True, f"O banco não foi atualizado: {exc}."
        status = "partial" if failed and result.status == "ok" else result.status
        return replace(result, status=status, message=f"{result.message} {note}".strip())

    def _bulletins(self, result: RunResult) -> RunResult:
        """Semanas encerradas que ainda não têm boletim. Banco desatualizado não vira boletim."""
        if not self._database_ok:
            return result
        try:
            done = publish_pending(self.state, self.config)
        except Exception as exc:
            log_event(logging.ERROR, "falha ao gerar o boletim", exc)
            status = "partial" if result.status == "ok" else result.status
            note = f"O boletim NÃO foi gerado: {exc}."
            return replace(result, status=status, message=f"{result.message} {note}".strip())
        note = f"Boletim publicado: {', '.join(done)}." if done else ""
        return replace(result, message=f"{result.message} {note}".strip())

    def _daily_backup(self, result: RunResult) -> RunResult:
        """Uma vez por dia, se houver pasta escolhida. Falha aqui não desfaz a captura."""
        if not self.env.backup_dir or backed_up_today(self.state):
            return result
        try:
            report = make_backup(self.state, self.env.backup_dir)
            note = f"Backup feito: {report.text()}."
            status = result.status
        except Exception as exc:
            log_event(logging.ERROR, "falha no backup", exc)
            note = f"O backup FALHOU: {exc}."
            status = "partial" if result.status == "ok" else result.status
        return replace(result, status=status, message=f"{result.message} {note}".strip())

    def _capture(self, sources: list[ActiveSource], only_due: bool) -> RunResult:
        if not sources:
            message = "Nenhuma fonte liberada. Leia e aceite os termos em Fontes e termos."
            log_event(logging.WARNING, "nenhuma fonte liberada")
            return RunResult("ok", message=message)
        outcomes: Counter = Counter()
        self._used = used_bytes(self.root)
        client = self._client or new_client()
        try:
            downloader = Downloader(client, self.clock)
            for source in sources:
                self._capture_source(source, only_due, downloader, outcomes)
        finally:
            if self._client is None:
                client.close()
        if self._disk_is_full():
            limit = self.config.app.captura.limite_disco_gb
            message = (
                f"A captura parou: os dados chegaram ao limite de {limit:g} GB. Nada foi apagado. "
                "Aumente limite_disco_gb em configs/app.yaml ou libere espaço."
            )
            log_event(logging.ERROR, "limite de disco atingido", hint=message)
            return RunResult("partial" if outcomes else "failed", dict(outcomes), message)
        checked = sum(outcomes.values())
        message = "" if checked else "Tudo já estava em dia: nada foi baixado."
        return RunResult(run_status(outcomes), dict(outcomes), message)

    def _disk_is_full(self) -> bool:
        return self._used >= self.config.app.captura.limite_disco_gb * 1024**3

    def _capture_source(
        self, source: ActiveSource, only_due: bool, downloader: Downloader, outcomes: Counter
    ) -> None:
        if self._disk_is_full():
            return  # quem chama avisa
        now = self.clock.now()
        try:
            tasks = self._connectors[source.id](source).plan(now, self.config.app.precos.acompanhar)
        except Exception as exc:  # um conector com defeito não pode parar os outros
            self._record(source.id, "plano", "failed", outcomes, error=exc)
            return
        attempts = [a for a in self.state.read("tentativas") if a.get("source_id") == source.id]
        used = sum(
            a.get("requests") or 0
            for a in attempts
            if period("month", moment(a)) == period("month", now)
        )
        recent = after_purges(attempts, self.state.read("expurgos"))
        for task in tasks:
            if self._disk_is_full():
                return
            if only_due and not is_due(task, recent, now):
                continue
            if source.cota_mensal and used >= QUOTA_SHARE * source.cota_mensal:
                error = GiiError(
                    f"cota do mês quase no fim: {used} de {source.cota_mensal} pedidos",
                    "A fonte volta sozinha no próximo mês.",
                )
                self._record(source.id, task.resource, "quota", outcomes, error=error)
                return
            if task.key_param:
                key = self.env.keys.get(source.chave or "", "")
                task = replace(task, params={**task.params, task.key_param: key})
            used += self._capture_task(task, source.intervalo_minimo_s, downloader, outcomes)

    def _capture_task(
        self, task: FetchTask, min_interval_s: float, downloader: Downloader, outcomes: Counter
    ) -> int:
        """Baixa e guarda um recurso. Devolve quantos pedidos fez."""
        result = None
        try:
            result = downloader.get(task, min_interval_s)
            details = {
                "url": result.url,
                "requests": result.requests,
                "elapsed_ms": result.elapsed_ms,
            }
            if result.response is None:
                self._record(
                    task.source_id, task.resource, "failed", outcomes, error=result.error, **details
                )
                return result.requests
            response = result.response
            details["http_status"] = response.status_code
            if response.status_code == 404 and task.may_be_missing:
                self._record(task.source_id, task.resource, "not_published", outcomes, **details)
                return result.requests
            if not response.is_success:
                error = GiiError(f"a fonte respondeu com erro {response.status_code}")
                self._record(
                    task.source_id, task.resource, "failed", outcomes, error=error, **details
                )
                return result.requests
            details["bytes"] = len(response.content)
            try:
                check_content(task.ext, response.content)
                if task.must_contain and task.must_contain.encode() not in response.content:
                    raise InvalidContent("a fonte respondeu com uma mensagem de erro")
                saved = save_capture(
                    self.root,
                    task.source_id,
                    task.resource,
                    task.ext,
                    response.content,
                    self.clock.now(),
                    redact(result.url, self.env.secrets),
                    self.state.run_id,
                )
            except InvalidContent as exc:
                start = response.content[:300].decode("utf-8", "replace")
                error = InvalidContent(f"{exc}. Início da resposta: {start}")
                self._record(
                    task.source_id, task.resource, "failed", outcomes, error=error, **details
                )
                return result.requests
            if saved is None:
                self._record(task.source_id, task.resource, "unchanged", outcomes, **details)
            else:
                self._used += saved.stat().st_size
                stamp = saved.name.partition("_")[0]
                details["capture_id"] = f"{task.source_id}/{task.resource}/{stamp}"
                self._record(task.source_id, task.resource, "new", outcomes, **details)
        except Exception as exc:  # falha em um recurso não interrompe os outros
            self._record(
                task.source_id,
                task.resource,
                "failed",
                outcomes,
                error=exc,
                requests=result.requests if result else 0,
            )
        return result.requests if result else 0

    def _record(
        self,
        source_id: str,
        resource: str,
        outcome: str,
        outcomes: Counter,
        error: Exception | None = None,
        url: str | None = None,
        **details,
    ) -> None:
        """Toda tentativa vai para o registro e para o log."""
        outcomes[outcome] += 1
        names = ("http_status", "elapsed_ms", "bytes", "requests", "capture_id")
        self.state.append(
            "tentativas",
            {
                "source_id": source_id,
                "resource": resource,
                "outcome": outcome,
                **{name: details.get(name) for name in names},
                "error_type": type(error).__name__ if error else None,
                "message": str(error) if error else None,
            },
        )
        log_event(
            logging.ERROR if outcome in BAD else logging.INFO,
            f"captura: {outcome}",
            error,
            source_id=source_id,
            resource=resource,
            url=url,
            http_status=details.get("http_status"),
            attempt=details.get("requests"),
            elapsed_ms=details.get("elapsed_ms"),
        )
