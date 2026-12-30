"""Tesouro Direto: um só arquivo com o histórico completo de preços e taxas."""

import io
from datetime import datetime

import pandas as pd

from gii.core.config import ActiveSource
from gii.sources.base import OBSERVATION_COLUMNS, SERIES_COLUMNS, FetchTask, ParsedCapture
from gii.sources.brazil import days, numbers, series_slug

FIELDS = {  # coluna do arquivo: (campo, nome, unidade, moeda)
    "Taxa Compra Manha": ("taxa_compra", "taxa de compra", "% ao ano", None),
    "Taxa Venda Manha": ("taxa_venda", "taxa de venda", "% ao ano", None),
    "PU Compra Manha": ("pu_compra", "preço de compra", "R$", "BRL"),
    "PU Venda Manha": ("pu_venda", "preço de venda", "R$", "BRL"),
    "PU Base Manha": ("pu_base", "preço base", "R$", "BRL"),
}
KEYS = ["Tipo Titulo", "Data Vencimento", "Data Base"]


class TesouroConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [FetchTask(self.source_id, "precos_e_taxas", "csv", self._url, {}, {}, "day")]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1252")  # acentos no padrão antigo do Windows
        data = pd.read_csv(io.StringIO(text), sep=";", dtype="str", keep_default_na=False)
        data.columns = [str(name).strip() for name in data.columns]
        missing = [name for name in (*KEYS, *FIELDS) if name not in data]
        if missing:
            raise ValueError(f"faltam colunas no arquivo do Tesouro: {', '.join(missing)}")
        if data.empty:
            raise ValueError("o arquivo do Tesouro veio sem nenhuma linha")

        bond = data["Tipo Titulo"].str.strip() + ";" + data["Data Vencimento"].str.strip()
        codes, bonds = pd.factorize(bond)
        names = [text.partition(";") for text in bonds]
        maturities = days(pd.Series([maturity for _, _, maturity in names]))
        prefixes = [
            f"{self.source_id}:{series_slug(title)}:{maturity:%Y-%m-%d}"
            for (title, _, _), maturity in zip(names, maturities, strict=True)
        ]
        dates = days(data["Data Base"])
        observations, described = [], []
        for column, (field, label, unit, currency) in FIELDS.items():
            ids = pd.Series([f"{prefix}:{field}" for prefix in prefixes], dtype="str")
            part = pd.DataFrame(
                {
                    "series_id": ids.take(codes).to_numpy(),
                    "valid_start": dates,
                    "valid_end": dates,
                    "value": numbers(data[column]),
                    "published_at": pd.NaT,
                }
            )
            observations.append(part.dropna(subset=["value"]))
            for series_id, (title, _, maturity) in zip(ids, names, strict=True):
                described.append((series_id, f"{title} {maturity}, {label}", unit, currency))
        return ParsedCapture(
            scope=self.source_id,
            covers=(dates.min().date(), dates.max().date()),
            series=pd.DataFrame([(*row, "diaria") for row in described], columns=SERIES_COLUMNS),
            observations=pd.concat(observations, ignore_index=True)[OBSERVATION_COLUMNS],
        )
