"""Relógio único. Nenhum outro módulo lê a hora do computador (teste T14)."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


class Clock:
    def now(self) -> datetime:
        """Instante atual, com fuso UTC."""
        return datetime.now(UTC)


class FixedClock(Clock):
    """Relógio parado, para testes."""

    def __init__(self, instant: datetime) -> None:
        if instant.utcoffset() is None:
            raise ValueError("o instante precisa ter fuso")
        self._instant = instant.astimezone(UTC)

    def now(self) -> datetime:
        return self._instant


def to_local(instant: datetime, zone: ZoneInfo = SAO_PAULO) -> datetime:
    """Converte para o horário mostrado ao usuário."""
    if instant.utcoffset() is None:
        raise ValueError("o instante precisa ter fuso")
    return instant.astimezone(zone)
