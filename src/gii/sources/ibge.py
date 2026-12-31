"""IBGE: tabelas do SIDRA pela API de agregados. Códigos conferidos em 31/12/2026."""

import json
import re
from datetime import datetime

import pandas as pd

from gii.core.config import ActiveSource
from gii.sources.base import FetchTask, ParsedCapture, series_capture

# recurso: (tabela, variável, classificação, {categoria: nome no GII}, frequência)
_ALL = ""
_GROUPS = {
    "7169": "ipca_geral",
    "7170": "ipca_alimentacao",
    "7445": "ipca_habitacao",
    "7486": "ipca_artigos",
    "7558": "ipca_vestuario",
    "7625": "ipca_transportes",
    "7660": "ipca_saude",
    "7712": "ipca_despesas",
    "7766": "ipca_educacao",
    "7786": "ipca_comunicacao",
}
TABLES = {
    "desocupacao": ("6381", "4099", _ALL, {_ALL: "desocupacao"}, "mensal"),
    "rendimento": ("6390", "5933", _ALL, {_ALL: "rendimento_real"}, "mensal"),
    "industria": ("8888", "12607", "544[129314]", {_ALL: "industria_sa"}, "mensal"),
    "pib": ("1621", "584", "11255[90707]", {_ALL: "pib_sa"}, "trimestral"),
    "varejo": ("8880", "7170", "11046[56734]", {_ALL: "varejo_sa"}, "mensal"),
    "servicos": ("8688", "7168", "11046[56726]|12355[107071]", {_ALL: "servicos_sa"}, "mensal"),
    "ipca_variacao": ("7060", "63", f"315[{','.join(_GROUPS)}]", _GROUPS, "mensal"),
    "ipca_peso": (
        "7060",
        "66",
        f"315[{','.join(_GROUPS)}]",
        {code: f"{name}_peso" for code, name in _GROUPS.items()},
        "mensal",
    ),
}
PERIODS = 400  # pede mais do que existe: vem tudo


class SidraConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso

    def plan(self, now: datetime, since: int) -> list[FetchTask]:
        tasks = []
        for name, (table, variable, classes, _, _) in TABLES.items():
            params = {"localidades": "N1[all]"}
            if classes:
                params["classificacao"] = classes
            url = f"{self._url}{table}/periodos/-{PERIODS}/variaveis/{variable}"
            tasks.append(FetchTask(self.source_id, name, "json", url, params, {}, "week"))
        return tasks

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        *_, names, frequency = TABLES[meta["resource"]]
        answer = json.loads(content.decode("utf-8-sig"))
        if not answer:
            raise ValueError("o IBGE respondeu sem nenhuma variável")
        rows, described = [], []
        for result in answer[0]["resultados"]:
            code = next(
                (key for c in result["classificacoes"] for key in c["categoria"] if key in names),
                _ALL,
            )
            series_id = f"{self.source_id}:{names[code]}"
            label = " · ".join(v for c in result["classificacoes"] for v in c["categoria"].values())
            title = f"{answer[0]['variavel']}{f' ({label})' if label else ''}"
            described.append((series_id, title, answer[0]["unidade"], None, frequency))
            for period, text in result["series"][0]["serie"].items():
                if re.fullmatch(r"-?\d+(\.\d+)?", text or ""):  # '...', '-' e 'X' são sem valor
                    rows.append((series_id, *sidra_period(period, frequency), float(text)))
        return series_capture(f"{self.source_id}:{described[0][0]}", described, rows)


def sidra_period(code: str, frequency: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """'202611' é novembro de 2026; no trimestre, '202603' é o terceiro."""
    year, number = int(code[:4]), int(code[4:6])
    if frequency == "trimestral":
        start = pd.Timestamp(year, number * 3 - 2, 1)
        return start, start + pd.offsets.QuarterEnd(0)
    start = pd.Timestamp(year, number, 1)
    return start, start + pd.offsets.MonthEnd(0)
