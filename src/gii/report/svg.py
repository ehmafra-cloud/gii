"""Gráfico de linha em SVG próprio: mesma entrada, mesmos bytes, sem depender de internet."""

from datetime import date
from html import escape

from gii.core.text import number

WIDTH, HEIGHT = 640, 220
LEFT, RIGHT, TOP, BOTTOM = 56, 12, 12, 26
Points = list[tuple[date, float]]


def line_chart(title: str, unit: str, points: Points, places: int = 2) -> str:
    """Devolve '' com menos de dois pontos: um ponto só não é um gráfico."""
    if len(points) < 2:
        return ""
    days = [day.toordinal() for day, _ in points]
    values = [value for _, value in points]
    low, high = min(values), max(values)
    margin = (high - low) * 0.05 or abs(high) * 0.05 or 1.0
    bottom, top = low - margin, high + margin

    def x(day: int) -> float:
        return LEFT + (day - days[0]) / (days[-1] - days[0] or 1) * (WIDTH - LEFT - RIGHT)

    def y(value: float) -> float:
        return TOP + (top - value) / (top - bottom) * (HEIGHT - TOP - BOTTOM)

    path = " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in zip(days, values, strict=True))
    ticks = [bottom + (top - bottom) * share for share in (0.05, 0.5, 0.95)]
    grid = "".join(
        f'<line class="grade" x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
        f'<text x="{LEFT - 6}" y="{y(t) + 4:.1f}" text-anchor="end">{number(t, places)}</text>'
        for t in ticks
    )
    first, last = points[0][0], points[-1][0]
    summary = (
        f"{title}, em {unit}: de {number(values[0], places)} em {first:%d/%m/%Y} "
        f"a {number(values[-1], places)} em {last:%d/%m/%Y}."
    )
    return (
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(summary)}">'
        f"{grid}"
        f'<text x="{LEFT}" y="{HEIGHT - 6}">{first:%d/%m/%Y}</text>'
        f'<text x="{WIDTH - RIGHT}" y="{HEIGHT - 6}" text-anchor="end">{last:%d/%m/%Y}</text>'
        f'<polyline class="linha" points="{path}"/></svg>'
    )
