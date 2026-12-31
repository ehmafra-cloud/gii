"""NEFIN: fatores de risco do Brasil, versão ponderada por valor. Retornos em fração."""

import io
import re
from datetime import datetime

import pandas as pd

from gii.core.config import ActiveSource
from gii.sources.base import OBSERVATION_COLUMNS, SERIES_COLUMNS, FetchTask, ParsedCapture

SOURCE_ID = "nefin_factors"
FACTORS = {  # nome no GII: descrição
    "Rm_minus_Rf": "mercado menos taxa livre de risco",
    "SMB": "tamanho (SMB)",
    "HML": "valor (HML)",
    "WML": "momentum (WML)",
    "IML": "iliquidez (IML)",
    "Risk_Free": "taxa livre de risco",
}


def _plain(name: object) -> str:
    return re.sub(r"[^a-z]", "", str(name).lower().replace("minus", ""))


class NefinConnector:
    parser_version = 1

    def __init__(self, source: ActiveSource) -> None:
        self.source_id = source.id
        self._url = source.acesso

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]:
        return [FetchTask(self.source_id, "fatores_diarios", "csv", self._url, {}, {}, "week")]

    def parse(self, meta: dict, content: bytes) -> ParsedCapture:
        """Aceita 'Rm_minus_Rf', 'Rm-Rf' e 'rm_minus_rf': a página não documenta os nomes."""
        data = pd.read_csv(io.BytesIO(content), encoding="utf-8-sig", sep=None, engine="python")
        found = {_plain(name): name for name in data.columns}
        missing = [name for name in FACTORS if _plain(name) not in found]
        if missing:
            raise ValueError(f"faltam colunas no arquivo do NEFIN: {', '.join(missing)}")
        if "date" in found:
            dates = pd.to_datetime(data[found["date"]], format="ISO8601")
        elif {"year", "month", "day"} <= set(found):
            dates = pd.to_datetime(data[[found[n] for n in ("year", "month", "day")]])
        else:
            raise ValueError("o arquivo do NEFIN não tem coluna de data")
        if data.empty or dates.duplicated().any():
            raise ValueError("o arquivo do NEFIN está vazio ou repete datas")
        parts = [
            pd.DataFrame(
                {
                    "series_id": f"{self.source_id}:{name}",
                    "valid_start": dates,
                    "valid_end": dates,
                    "value": pd.to_numeric(data[found[_plain(name)]], errors="raise"),
                    "published_at": pd.NaT,
                }
            )
            for name in FACTORS
        ]
        observations = pd.concat(parts, ignore_index=True).dropna(subset=["value"])
        if observations["value"].abs().max() > 1:
            raise ValueError("retorno acima de 100% num dia: a unidade do arquivo pode ter mudado")
        return ParsedCapture(
            scope=self.source_id,
            covers=(dates.min().date(), dates.max().date()),
            series=pd.DataFrame(
                [
                    (f"{self.source_id}:{name}", f"NEFIN, {label}", "fração", None, "diaria")
                    for name, label in FACTORS.items()
                ],
                columns=SERIES_COLUMNS,
            ),
            observations=observations[OBSERVATION_COLUMNS],
        )
