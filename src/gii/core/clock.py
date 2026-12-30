"""Relógio único. Nenhum outro módulo lê a hora do computador (teste T14)."""

import time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


class Clock:
    def now(self) -> datetime:
        """Instante atual, com fuso UTC."""
        return datetime.now(UTC)

    def monotonic(self) -> float:
        """Segundos para medir duração. Não muda se alguém acertar o relógio."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(max(0.0, seconds))


class FixedClock(Clock):
    """Relógio parado, para testes. Só anda quando alguém espera."""

    def __init__(self, instant: datetime) -> None:
        if instant.utcoffset() is None:
            raise ValueError("o instante precisa ter fuso")
        self._instant = instant.astimezone(UTC)

    def now(self) -> datetime:
        return self._instant

    def monotonic(self) -> float:
        return self._instant.timestamp()

    def sleep(self, seconds: float) -> None:
        self._instant += timedelta(seconds=max(0.0, seconds))


def to_local(instant: datetime, zone: ZoneInfo = SAO_PAULO) -> datetime:
    """Converte para o horário mostrado ao usuário."""
    if instant.utcoffset() is None:
        raise ValueError("o instante precisa ter fuso")
    return instant.astimezone(zone)
