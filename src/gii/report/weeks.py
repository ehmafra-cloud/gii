"""Semana ISO e corte do boletim (seção E4)."""

import re
from datetime import UTC, date, datetime, time, timedelta

from gii.core.clock import SAO_PAULO, to_local

Week = tuple[int, int]  # ano ISO e semana ISO


def week_cutoff(iso_year: int, iso_week: int) -> datetime:
    """Último instante do domingo da semana ISO em São Paulo, convertido para UTC."""
    next_monday = date.fromisocalendar(iso_year, iso_week, 1) + timedelta(days=7)
    return datetime.combine(next_monday, time.min, SAO_PAULO).astimezone(UTC) - timedelta(
        microseconds=1
    )


def week_of(instant: datetime) -> Week:
    return to_local(instant).date().isocalendar()[:2]


def next_week(week: Week) -> Week:
    return (date.fromisocalendar(*week, 1) + timedelta(days=7)).isocalendar()[:2]


def previous_week(week: Week) -> Week:
    return (date.fromisocalendar(*week, 1) - timedelta(days=7)).isocalendar()[:2]


def week_name(week: Week) -> str:
    return f"{week[0]}-S{week[1]:02d}"


def parse_week(text: str) -> Week | None:
    """'2027-S03' vira (2027, 3). None se não for uma semana que existe."""
    match = re.fullmatch(r"(\d{4})-S(\d{2})", text)
    if not match:
        return None
    try:
        return date.fromisocalendar(int(match[1]), int(match[2]), 1).isocalendar()[:2]
    except ValueError:
        return None


def closed_weeks(checks: list[datetime], known_at: datetime) -> tuple[list[Week], list[Week]]:
    """Semanas já encerradas desde a primeira verificação: (com verificação, perdidas)."""
    if not checks:
        return [], []
    done = {week_of(instant) for instant in checks}
    week, found, lost = min(done), [], []
    while week_cutoff(*week) < known_at:
        (found if week in done else lost).append(week)
        week = next_week(week)
    return found, lost
