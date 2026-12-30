"""Banco Central: séries temporais (SGS) e expectativas de mercado (Focus)."""

import json
import re
import unicodedata
from datetime import date, datetime, timedelta

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import SERIES_COLUMNS, FetchTask, ParsedCapture
from gii.sources.brazil import br_day, days, month_end, numbers, query_value, series_slug

WINDOW_YEARS = 10  # limite do Banco Central por consulta
SGS_RECENT_DAYS = 120
FOCUS_RECENT_DAYS = 60
FOCUS_UNITS = {"ipca": "%", "pib-total": "%", "selic": "% ao ano", "cambio": "R$ por US$"}


def slug(text: str) -> str:
    """'PIB Total' vira 'pib-total'."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def sgs_windows(start: date, today: date) -> list[tuple[int, int, date, date]]:
    """Janelas de até 10 anos: (ano inicial, ano final, de, até), sem buraco nem sobreposição."""
    windows = []
    for first in range(start.year, today.year + 1, WINDOW_YEARS):
        last = first + WINDOW_YEARS - 1
        windows.append((first, last, max(start, date(first, 1, 1)), min(today, date(last, 12, 31))))
    return windows


class SgsConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._source = source

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        today = to_local(now).date()
        tasks = []
        for series in self._source.series:
            name = f"sgs_{series.codigo}"
            recent = today - timedelta(days=SGS_RECENT_DAYS)
            tasks.append(self._task(series.codigo, f"{name}_recente", recent, today, "day"))
            for first, last, begin, end in sgs_windows(self._source.inicio_carga, today):
                tasks.append(
                    self._task(series.codigo, f"{name}_{first}_{last}", begin, end, "month")
                )
        return tasks

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        code = int(meta["resource"].split("_")[1])
        series = next((s for s in self._source.series if s.codigo == code), None)
        if series is None:
            raise ValueError(f"a série {code} não está em configs/fontes.yaml")
        rows = json.loads(content.decode("utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError("a resposta do SGS não é uma lista")
        data = pd.DataFrame(rows, columns=["data", "valor"])
        starts = days(data["data"])
        series_id = f"{self.source_id}:{code}"
        observations = pd.DataFrame(
            {
                "series_id": series_id,
                "valid_start": starts,
                "valid_end": month_end(starts) if series.frequencia == "mensal" else starts,
                "value": numbers(data["valor"]),
                "published_at": pd.NaT,
            }
        ).dropna(subset=["value"])
        described = pd.DataFrame(
            [
                {
                    "series_id": series_id,
                    "name": series.nome,
                    "unit": series.unidade,
                    "currency": series.moeda,
                    "frequency": series.frequencia,
                }
            ]
        )
        covers = tuple(br_day(query_value(meta["url"], n)) for n in ("dataInicial", "dataFinal"))
        return ParsedCapture(series_id, covers, described, observations)

    def _task(self, code: int, resource: str, begin: date, end: date, every: str) -> FetchTask:
        return FetchTask(
            source_id=self.source_id,
            resource=resource,
            ext="json",
            url=self._source.acesso.partition("?")[0].replace("{codigo}", str(code)),
            params={
                "formato": "json",
                "dataInicial": f"{begin:%d/%m/%Y}",
                "dataFinal": f"{end:%d/%m/%Y}",
            },
            headers={},
            every=every,
        )


class FocusConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._source = source

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        today = to_local(now).date()
        tasks = []
        for indicator in self._source.indicadores:
            name = f"anuais_{slug(indicator)}"
            recent = today - timedelta(days=FOCUS_RECENT_DAYS)
            tasks.append(self._task(indicator, f"{name}_recente", recent, today, "day"))
            for year in range(self._source.inicio_carga.year, today.year + 1):
                every = "month" if year >= today.year - 1 else "once"
                begin, end = date(year, 1, 1), date(year, 12, 31)
                tasks.append(self._task(indicator, f"{name}_{year}", begin, end, every))
        return tasks

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        """Cada ano-alvo é uma série; o período é a data da pesquisa. Só `baseCalculo` igual a 0."""
        indicator = meta["resource"].split("_")[1]
        rows = json.loads(content.decode("utf-8-sig"))["value"]
        needed = ["Indicador", "Data", "DataReferencia", "Mediana", "baseCalculo"]
        data = pd.DataFrame(rows, columns=None if rows else needed)
        missing = [name for name in needed if name not in data]
        if missing:
            raise ValueError(f"faltam campos na resposta do Focus: {', '.join(missing)}")
        if "IndicadorDetalhe" not in data:
            data["IndicadorDetalhe"] = None
        data = data[data["baseCalculo"].astype("int64") == 0].dropna(subset=["Mediana"])
        if {slug(name) for name in data["Indicador"].unique()} - {indicator}:
            raise ValueError("a resposta traz um indicador diferente do pedido")

        prefix = f"{self.source_id}:{indicator}"
        described, ids = [], {}
        columns = ["Indicador", "IndicadorDetalhe", "DataReferencia"]
        for name, detail, year in data[columns].drop_duplicates().itertuples(index=False):
            detail = detail if isinstance(detail, str) and detail.strip() else ""
            part = f"{series_slug(detail)}:" if detail else ""
            ids[detail, str(year)] = f"{prefix}:{part}{year}:mediana"
            described.append(
                {
                    "series_id": f"{prefix}:{part}{year}:mediana",
                    "name": f"{name}{f' ({detail})' if detail else ''} para {year}, mediana",
                    "unit": FOCUS_UNITS.get(indicator, "não informada"),
                    "currency": None,
                    "frequency": "diaria",
                }
            )
        details = data["IndicadorDetalhe"].map(lambda d: d if isinstance(d, str) else "")
        keys = zip(details, data["DataReferencia"].astype("str"), strict=True)
        dates = pd.to_datetime(data["Data"].astype("str").str[:10], format="%Y-%m-%d")
        observations = pd.DataFrame(
            {
                "series_id": pd.Series([ids[k] for k in keys], index=data.index, dtype="str"),
                "valid_start": dates,
                "valid_end": dates,
                "value": numbers(data["Mediana"]),
                "published_at": pd.NaT,
            }
        )
        asked = re.findall(r"Data [gl]e '(\d{4}-\d{2}-\d{2})'", query_value(meta["url"], "$filter"))
        begin, end = (date.fromisoformat(text) for text in asked)
        frame = pd.DataFrame(described, columns=SERIES_COLUMNS)
        return ParsedCapture(prefix, (begin, end), frame, observations)

    def _task(self, indicator: str, resource: str, begin: date, end: date, every: str) -> FetchTask:
        return FetchTask(
            source_id=self.source_id,
            resource=resource,
            ext="json",
            url=self._source.acesso,
            params={
                "$format": "json",
                "$filter": f"Indicador eq '{indicator}' and Data ge '{begin}' and Data le '{end}'",
                # Ordem fixa: sem ela, a mesma resposta em outra ordem pareceria novidade.
                "$orderby": "Data asc,DataReferencia asc,baseCalculo asc",
            },
            headers={},
            every=every,
        )
