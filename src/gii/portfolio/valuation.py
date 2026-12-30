"""Valor de cada posição em reais, com a origem e a data à vista. Nunca pelo custo."""

import re
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from gii.core.clock import to_local
from gii.data.asof import asof_series, current_row, latest_by_prefix
from gii.portfolio.loader import Position
from gii.sources.brazil import series_slug
from gii.sources.price_files import History
from gii.sources.quotes import Quotes

DOLLAR = "bcb_sgs:1"
MAX_AGE_DAYS = 10  # preço de arquivo mais velho que isso não vale como preço do dia
NO_PRICE = "sem preço"
_NEEDS_DATE = ("tesouro-renda+", "tesouro-educa+")  # o ano do nome não é o do vencimento


@dataclass(frozen=True)
class Valued:
    position: Position
    value: float | None  # em reais
    origin: str  # de onde veio o valor, ou por que não há
    day: date | None = None
    source_id: str | None = None
    capture_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Valuation:
    items: list[Valued]
    dollar: float | None
    dollar_day: date | None

    @property
    def priced(self) -> list[Valued]:
        return [i for i in self.items if i.value is not None]

    @property
    def unpriced(self) -> list[Valued]:
        return [i for i in self.items if i.value is None]

    @property
    def total(self) -> float:
        return sum(i.value for i in self.priced)


def find_bond(name: str, latest: pd.DataFrame, day: date) -> tuple[pd.Series | None, str]:
    """Título pelo nome e ano, ou pela data completa. Na dúvida, pergunta em vez de escolher."""
    match = re.fullmatch(r"(.+?)\s+(\d{4}|\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})", name.strip())
    if not match:
        return None, "escreva o nome e o vencimento, como Tesouro IPCA+ 2035"
    slug, when = series_slug(match[1]), match[2]
    if "/" in when:
        when = "-".join(reversed(when.split("/")))
    if len(when) == 4 and slug.startswith(_NEEDS_DATE):
        return None, "informe a data completa de vencimento: neste título, o ano do nome é outro"
    parts = latest["series_id"].str.split(":", expand=True)
    if parts.empty:
        return None, "o GII ainda não tem os preços do Tesouro nesta data"
    chosen = latest[(parts[1] == slug) & parts[2].str.startswith(when)]
    if chosen.empty:
        return None, "título não encontrado; confira o nome no Explorador"
    if len(chosen) > 1:
        dates = ", ".join(
            f"{date.fromisoformat(i.split(':')[2]):%d/%m/%Y}" for i in chosen["series_id"]
        )
        return None, f"há mais de um vencimento nesse ano ({dates}): informe a data completa"
    row = chosen.iloc[0]
    if date.fromisoformat(row["series_id"].split(":")[2]) < day:
        return None, "título já vencido"
    return row, ""


def value_portfolio(
    con,
    positions: list[Position],
    known_at: datetime,
    history: History | None = None,
    quotes: Quotes | None = None,
) -> Valuation:
    """`quotes` só deve ser informado quando a data é hoje."""
    day = to_local(known_at).date()
    row = current_row(asof_series(con, DOLLAR, known_at), known_at)
    dollar = float(row["value"]) if row is not None else None
    dollar_day = row["valid_start"].date() if row is not None else None
    dollar_capture = (row["capture_id"],) if row is not None else ()
    bonds = (
        latest_by_prefix(con, "tesouro_direto:", ":pu_venda", known_at)
        if any(p.asset_class == "tesouro" for p in positions)
        else pd.DataFrame({"series_id": pd.Series(dtype="str")})
    )

    def local(position: Position) -> Valued:
        """Valor na moeda da própria posição, na primeira opção que servir."""
        if position.asset_class == "caixa":
            return Valued(position, position.quantity, "o próprio saldo")
        if position.value is not None:
            if position.value_date > day:
                return Valued(
                    position, None, f"o valor informado é de {position.value_date:%d/%m/%Y}"
                )
            return Valued(position, position.value, "informado por você", position.value_date)
        if position.asset_class == "tesouro":
            bond, problem = find_bond(position.ticker, bonds, day)
            if bond is None:
                return Valued(position, None, problem)
            return Valued(
                position,
                position.quantity * float(bond["value"]),
                "Tesouro, preço de venda",
                bond["valid_start"].date(),
                "tesouro_direto",
                (bond["capture_id"],),
            )
        if position.instrument_id is None:
            return Valued(position, None, "informe valor_atual e data_valor")
        if quotes and position.currency == "BRL" and position.ticker in quotes.prices:
            price = quotes.prices[position.ticker]
            return Valued(
                position,
                position.quantity * price,
                "consultado agora",
                source_id="brapi_lista",  # sem data: a fonte não informa
            )
        series = history.series.get(position.instrument_id) if history else None
        until = series[series.index <= pd.Timestamp(day)] if series is not None else None
        if until is None or until.empty:
            return Valued(position, None, "sem preço nas fontes disponíveis")
        last = until.index[-1].date()
        if (day - last).days > MAX_AGE_DAYS:
            return Valued(position, None, f"o último preço do arquivo é de {last:%d/%m/%Y}")
        source_id = "b3_cotahist" if position.currency == "BRL" else "stooq_us"
        return Valued(
            position,
            position.quantity * float(until.iloc[-1]),
            "arquivo que você baixou",
            last,
            source_id,
        )

    items = []
    for position in positions:
        item = local(position)
        if item.value is not None and position.currency == "USD":
            if dollar is None:
                item = Valued(position, None, "falta a cotação do dólar nesta data")
            else:
                item = Valued(
                    position,
                    item.value * dollar,
                    item.origin,
                    item.day,
                    item.source_id,
                    item.capture_ids + dollar_capture,
                )
        items.append(item)
    return Valuation(items, dollar, dollar_day)
