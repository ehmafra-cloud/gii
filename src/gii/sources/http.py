"""Baixar é comum a todas as fontes: prazos, novas tentativas e intervalo (seção 6.1)."""

import json
import logging
import re
from dataclasses import dataclass, replace
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlencode, urljoin

import httpx
from tenacity import RetryCallState, Retrying, stop_after_attempt

import gii
from gii.core.clock import Clock
from gii.core.logs import log_event
from gii.sources.base import FetchTask

ATTEMPTS = 4
LONGEST_WAIT_S = 300  # espera maior que isso fica para a próxima atualização
USER_AGENT = f"GII/{gii.__version__} (uso pessoal)"


class InvalidContent(ValueError):
    """A resposta veio com status 200, mas não é o arquivo esperado."""


@dataclass(frozen=True)
class FetchResult:
    url: str
    requests: int
    elapsed_ms: int
    response: httpx.Response | None  # None quando nem houve resposta
    error: Exception | None = None


def full_url(task: FetchTask) -> str:
    """Endereço final. Espaço vira %20: nem todo servidor aceita o sinal de mais."""
    if not task.params:
        return task.url
    return f"{task.url}?{urlencode(task.params, quote_via=quote, safe="$'/,")}"


def check_content(ext: str, content: bytes) -> None:
    """Página de erro com status 200 é comum: confere o tipo antes de guardar."""
    if not content.strip():
        raise InvalidContent("resposta vazia")
    if ext == "json":
        try:
            json.loads(content.decode("utf-8-sig"))
        except ValueError as exc:
            raise InvalidContent("a resposta não é um JSON válido") from exc
    elif ext in ("zip", "xlsx"):  # a planilha também é um ZIP
        if not content.startswith(b"PK"):
            raise InvalidContent("a resposta não é um arquivo ZIP")
    elif ext == "xls":  # formato antigo, ou uma planilha nova com o nome antigo
        if not content.startswith((b"\xd0\xcf\x11\xe0", b"PK")):
            raise InvalidContent("a resposta não é uma planilha")
    elif ext in ("csv", "txt"):
        if content.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
            raise InvalidContent("a resposta é uma página, não um arquivo de texto")
    elif ext == "html":
        if b"<" not in content[:2000]:
            raise InvalidContent("a resposta não é uma página")
    else:
        raise ValueError(f"tipo de arquivo desconhecido: {ext}")


def find_link(page: str, pattern: str, from_last: int, base: str) -> str:
    """Endereço completo do link da página que combina com `pattern`."""
    links = sorted({m for m in re.findall(r'href="([^"]+)"', page) if re.search(pattern, m)})
    if len(links) <= from_last:
        raise InvalidContent(f"não achei na página {base} o link do arquivo ({pattern})")
    return urljoin(base, links[-1 - from_last])


class Downloader:
    """Uma instância por execução: lembra a hora do último pedido de cada fonte."""

    def __init__(
        self,
        client: httpx.Client,
        clock: Clock,
        attempts: int = ATTEMPTS,
        longest_wait_s: float = LONGEST_WAIT_S,
    ) -> None:
        self._attempts = attempts
        self._longest_wait_s = longest_wait_s
        self._client = client
        self._clock = clock
        self._last_request: dict[str, float] = {}

    def get(self, task: FetchTask, min_interval_s: float) -> FetchResult:
        """Baixa o recurso. Se o endereço muda, abre a página e segue o link."""
        if not task.link:
            return self._get(task, min_interval_s)
        page = self._get(replace(task, link=""), min_interval_s)
        if page.response is None or not page.response.is_success:
            return page
        try:
            url = find_link(page.response.text, task.link, task.link_from_last, page.url)
        except InvalidContent as exc:
            return replace(page, response=None, error=exc)
        file = self._get(replace(task, link="", url=url, params={}), min_interval_s)
        total, elapsed = page.requests + file.requests, page.elapsed_ms + file.elapsed_ms
        return replace(file, requests=total, elapsed_ms=elapsed)

    def _get(self, task: FetchTask, min_interval_s: float) -> FetchResult:
        url = full_url(task)
        started = self._clock.monotonic()
        count = 0

        def once() -> httpx.Response:
            nonlocal count
            self._respect_interval(task.source_id, min_interval_s)
            count += 1
            return self._client.get(url, headers={"User-Agent": USER_AGENT, **task.headers})

        response, error = None, None
        try:
            response = Retrying(
                stop=stop_after_attempt(self._attempts),
                retry=self._should_retry,
                wait=self._wait,
                sleep=self._clock.sleep,
                before_sleep=lambda call: self._log_retry(task, url, call),
                retry_error_callback=lambda call: call.outcome.result(),
            )(once)
        except httpx.HTTPError as exc:
            error = exc  # quem chama registra a falha
        elapsed = round((self._clock.monotonic() - started) * 1000)
        return FetchResult(url, count, elapsed, response, error)

    def _respect_interval(self, source_id: str, min_interval_s: float) -> None:
        last = self._last_request.get(source_id)
        if last is not None:
            self._clock.sleep(last + min_interval_s - self._clock.monotonic())
        self._last_request[source_id] = self._clock.monotonic()

    def _should_retry(self, call: RetryCallState) -> bool:
        if call.outcome.failed:
            return isinstance(call.outcome.exception(), httpx.TransportError)
        status = call.outcome.result().status_code
        return (status == 429 or status >= 500) and self._wait(call) <= self._longest_wait_s

    def _wait(self, call: RetryCallState) -> float:
        growing = 2.0**call.attempt_number
        if call.outcome.failed:
            return growing
        asked = call.outcome.result().headers.get("Retry-After", "").strip()
        if asked.isdigit():
            return float(asked)
        if asked:
            try:
                return max(0.0, (parsedate_to_datetime(asked) - self._clock.now()).total_seconds())
            except (ValueError, TypeError):
                return growing  # cabeçalho fora do padrão: usa a espera comum
        return growing

    def _log_retry(self, task: FetchTask, url: str, call: RetryCallState) -> None:
        failed = call.outcome.failed
        log_event(
            logging.WARNING,
            "nova tentativa",
            source_id=task.source_id,
            resource=task.resource,
            url=url,
            attempt=call.attempt_number,
            http_status=None if failed else call.outcome.result().status_code,
            error_message=str(call.outcome.exception()) if failed else None,
        )


def new_client(timeout_s: float = 120, connect_s: float = 30) -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(timeout_s, connect=connect_s), follow_redirects=True)
