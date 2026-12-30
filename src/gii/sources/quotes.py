"""Último preço da B3, consultado na hora. Fica só na memória: nada daqui é gravado.

Pede a lista inteira e separa os ativos aqui: a fonte não fica sabendo o que o usuário tem.
"""

import json
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from gii.core.clock import Clock
from gii.core.config import ActiveSource
from gii.core.errors import GiiError
from gii.core.logs import log_event
from gii.sources.base import FetchTask
from gii.sources.http import Downloader, InvalidContent, check_content

PAGE_SIZE = 2000
MAX_PAGES = 5


@dataclass(frozen=True)
class Quotes:
    fetched_at: datetime
    asked: frozenset[str]
    prices: dict[str, float] = field(repr=False)  # só os ativos pedidos


def fetch_quotes(
    client: httpx.Client, clock: Clock, source: ActiveSource, tickers: set[str]
) -> Quotes:
    """Levanta GiiError com uma explicação se a consulta não der certo."""
    # Há alguém esperando na tela: desiste logo.
    downloader = Downloader(client, clock, attempts=2, longest_wait_s=5)
    prices: dict[str, float] = {}
    for page in range(1, MAX_PAGES + 1):
        task = FetchTask(
            source.id,
            "lista",
            "json",
            source.acesso,
            {"limit": str(PAGE_SIZE), "page": str(page)},
            {},
            "once",
        )
        result = downloader.get(task, source.intervalo_minimo_s)
        if result.response is None or not result.response.is_success:
            status = result.response.status_code if result.response else None
            log_event(
                logging.ERROR,
                "consulta de preços falhou",
                result.error,
                source_id=source.id,
                url=result.url,
                http_status=status,
            )
            detail = f"respondeu com erro {status}" if status else "não respondeu"
            raise GiiError(f"{source.nome} {detail}", "Tente de novo em alguns minutos.")
        try:
            check_content("json", result.response.content)
            body = json.loads(result.response.content)
            rows = body["stocks"]
            for row in rows:
                price = row.get("close")
                if row["stock"] in tickers and isinstance(price, int | float):
                    if math.isfinite(price) and price > 0:
                        prices[row["stock"]] = float(price)
        except (InvalidContent, KeyError, TypeError, AttributeError) as exc:
            log_event(logging.ERROR, "lista de preços fora do formato", exc, source_id=source.id)
            raise GiiError(
                f"{source.nome} respondeu num formato inesperado", "A fonte pode ter mudado."
            ) from exc
        if not body.get("hasNextPage"):
            break
    log_event(logging.INFO, "preços consultados, sem gravar", source_id=source.id)
    return Quotes(clock.now(), frozenset(tickers), prices)
