"""Banco Central: séries temporais (SGS), expectativas de mercado (Focus) e comunicados do Copom."""

import json
import re
import unicodedata
from datetime import date, datetime, timedelta

import pandas as pd

from gii.core.clock import to_local
from gii.core.config import ActiveSource
from gii.sources.base import (
    OBSERVATION_COLUMNS,
    SERIES_COLUMNS,
    FetchTask,
    ParsedCapture,
    only_tables,
)
from gii.sources.brazil import br_day, days, month_end, numbers, query_value, series_slug
from gii.sources.texts import TEXT_COLUMNS, page_text

WINDOW_YEARS = 10  # limite do Banco Central por consulta
SGS_RECENT_DAYS = 120
FOCUS_RECENT_DAYS = 60
FOCUS_UNITS = {
    "ipca": "%",
    "pib-total": "%",
    "selic": "% ao ano",
    "cambio": "R$ por US$",
    "resultado-primario": "% do PIB",
    "divida-bruta-do-governo-geral": "% do PIB",
    "taxa-de-desocupacao": "%",
    "conta-corrente": "US$ bilhões",
}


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


def period_end(starts: pd.Series, frequency: str) -> pd.Series:
    if frequency == "mensal":
        return month_end(starts)
    if frequency == "trimestral":  # o SGS data o trimestre pelo primeiro dia
        return starts + pd.offsets.QuarterEnd(0)
    return starts


class SgsConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._source = source

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        today = to_local(now).date()
        tasks = []
        for series in self._source.series:
            name = f"sgs_{series.codigo}"
            recent = today - timedelta(days=SGS_RECENT_DAYS)
            tasks.append(self._task(series.codigo, f"{name}_recente", recent, today, "day"))
            for first, last, begin, end in sgs_windows(self._source.inicio_carga, today):
                every = "month" if last >= today.year else "quarter"  # década antiga muda pouco
                older = last < today.year  # série que começou depois dá 404 nas décadas antigas
                resource = f"{name}_{first}_{last}"
                tasks.append(self._task(series.codigo, resource, begin, end, every, older))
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
                "valid_end": period_end(starts, series.frequencia),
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

    def _task(
        self,
        code: int,
        resource: str,
        begin: date,
        end: date,
        every: str,
        may_be_missing: bool = False,
    ) -> FetchTask:
        return FetchTask(
            source_id=self.source_id,
            resource=resource,
            ext="json",
            may_be_missing=may_be_missing,
            url=self._source.acesso.partition("?")[0].replace("{codigo}", str(code)),
            params={
                "formato": "json",
                "dataInicial": f"{begin:%d/%m/%Y}",
                "dataFinal": f"{end:%d/%m/%Y}",
            },
            headers={},
            every=every,
        )


FOCUS_FIELDS = {"Mediana": "mediana", "DesvioPadrao": "dp"}
FOCUS_EXTRA = {  # nome do recurso: (serviço, indicadores, campo do alvo, marca, filtro a mais)
    "doze": ("ExpectativasMercadoInflacao12Meses", ("IPCA",), "", "12m", " and Suavizada eq 'S'"),
    "mensais": ("ExpectativaMercadoMensais", ("IPCA", "Câmbio"), "DataReferencia", "m", ""),
    "trimestrais": ("ExpectativasMercadoTrimestrais", ("PIB Total",), "DataReferencia", "t", ""),
    "reunioes": ("ExpectativasMercadoSelic", ("Selic",), "Reuniao", "r", ""),
}


class FocusConnector:
    """Medianas e dispersão. Só `baseCalculo` igual a 0: respostas dos últimos 30 dias."""

    parser_version = 2

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._source = source

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        today = to_local(now).date()
        groups = [("anuais", "", self._source.indicadores, "DataReferencia", "")]
        groups += [(k, v[0], v[1], v[2], v[4]) for k, v in FOCUS_EXTRA.items()]
        tasks = []
        for kind, service, indicators, target, extra in groups:
            url = self._source.acesso
            if service:
                url = f"{url.rpartition('/')[0]}/{service}"
            for indicator in indicators:
                name = f"{kind}_{slug(indicator)}"
                recent = today - timedelta(days=FOCUS_RECENT_DAYS)
                spans = [(f"{name}_recente", recent, today, "day")]
                for year in range(self._source.inicio_carga.year, today.year + 1):
                    every = "month" if year >= today.year - 1 else "once"
                    spans.append((f"{name}_{year}", date(year, 1, 1), date(year, 12, 31), every))
                for resource, begin, end, every in spans:
                    tasks.append(
                        self._task(url, indicator, resource, begin, end, every, target, extra)
                    )
        return tasks

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        """Cada alvo é uma série; o período é a data da pesquisa."""
        kind, indicator = meta["resource"].split("_")[:2]
        target, mark = "DataReferencia", ""
        if kind != "anuais":
            _, _, target, mark, _ = FOCUS_EXTRA[kind]
        rows = json.loads(content.decode("utf-8-sig"))["value"]
        needed = ["Indicador", "Data", "Mediana", "baseCalculo", *([target] if target else [])]
        data = pd.DataFrame(rows, columns=None if rows else needed)
        missing = [name for name in needed if name not in data]
        if missing:
            raise ValueError(f"faltam campos na resposta do Focus: {', '.join(missing)}")
        data = data[data["baseCalculo"].astype("int64") == 0].dropna(subset=["Mediana"])
        if {slug(name) for name in data["Indicador"].unique()} - {indicator}:
            raise ValueError("a resposta traz um indicador diferente do pedido")

        prefix = f"{self.source_id}:{indicator}"
        detail = pd.Series("", index=data.index, dtype="str")
        if "IndicadorDetalhe" in data:
            detail = data["IndicadorDetalhe"].map(lambda d: d.strip() if isinstance(d, str) else "")
        goals = data[target].astype("str").map(focus_target) if target else detail.map(lambda _: "")
        dates = pd.to_datetime(data["Data"].astype("str").str[:10], format="%Y-%m-%d")
        described, observations = [], []
        for (extra, goal), index in data.groupby([detail, goals], sort=True).groups.items():
            parts = [series_slug(extra) if extra else "", mark, goal]
            stem = ":".join([prefix, *(p for p in parts if p)])
            names = data.loc[index, "Indicador"].iloc[0]
            label = f"{names}{f' ({extra})' if extra else ''} para {goal or '12 meses'}"
            for field, short in FOCUS_FIELDS.items():
                if field not in data:
                    continue
                values = numbers(data.loc[index, field])
                unit = FOCUS_UNITS.get(indicator, "não informada")
                described.append((f"{stem}:{short}", f"{label}, {short}", unit, None, "diaria"))
                observations.append(
                    pd.DataFrame(
                        {
                            "series_id": f"{stem}:{short}",
                            "valid_start": dates[index],
                            "valid_end": dates[index],
                            "value": values,
                            "published_at": pd.NaT,
                        }
                    ).dropna(subset=["value"])
                )
        asked = re.findall(r"Data [gl]e '(\d{4}-\d{2}-\d{2})'", query_value(meta["url"], "$filter"))
        begin, end = (date.fromisoformat(text) for text in asked)
        scope = f"{prefix}:{mark}" if mark else prefix
        empty = pd.DataFrame(columns=OBSERVATION_COLUMNS)
        return ParsedCapture(
            scope,
            (begin, end) if mark else None,  # os anuais dividem o prefixo com os outros
            pd.DataFrame(described, columns=SERIES_COLUMNS),
            pd.concat(observations, ignore_index=True) if observations else empty,
        )

    def _task(
        self,
        url: str,
        indicator: str,
        resource: str,
        begin: date,
        end: date,
        every: str,
        target: str,
        extra: str,
    ) -> FetchTask:
        where = f"Indicador eq '{indicator}' and Data ge '{begin}' and Data le '{end}'{extra}"
        order = ",".join(f"{name} asc" for name in ("Data", target, "baseCalculo") if name)
        # Ordem fixa: sem ela, a mesma resposta em outra ordem pareceria novidade.
        params = {"$format": "json", "$filter": where, "$orderby": order}
        return FetchTask(self.source_id, resource, "json", url, params, {}, every)


def focus_target(text: str) -> str:
    """'12/2028' vira '2028-12', '4/2026' vira '2026-4' e 'R8/2028' vira '2028-r8'."""
    first, _, year = text.strip().partition("/")
    return f"{year}-{first.lower()}" if year else first


COPOM_KEPT = 2  # o texto atual e o anterior, para comparar


class CopomConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        """A lista traz o número das reuniões, mas o plano não lê respostas: pede as prováveis.

        A reunião 283 foi em dezembro de 2026, e são oito por ano. Número que ainda não existe
        volta sem conteúdo.
        """
        today = to_local(now).date()
        latest = 283 + round((today - date(2026, 12, 9)).days / 365.25 * 8)
        return [
            FetchTask(
                self.source_id,
                f"comunicado_{number}",
                "json",
                f"{self._url}comunicados_detalhes",
                {"nro_reuniao": str(number)},
                {},
                "week",
            )
            for number in range(latest - COPOM_KEPT, latest + 2)
        ]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        found = json.loads(content.decode("utf-8-sig")).get("conteudo") or []
        rows = [
            (
                "copom",
                date.fromisoformat(item["dataReferencia"][:10]),
                (item.get("titulo") or "Comunicado do Copom").strip(),
                page_text(item["textoComunicado"]),
            )
            for item in found
            if item.get("textoComunicado")
        ]
        table = pd.DataFrame(rows, columns=TEXT_COLUMNS)
        return only_tables(f"{self.source_id}:{meta['resource']}", texts=table)
