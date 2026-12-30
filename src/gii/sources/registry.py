"""Quais fontes do catálogo já têm conector. Fonte bloqueada nunca tem."""

from collections.abc import Callable

from gii.core.config import ActiveSource, BlockedSource, SourceCatalog
from gii.core.errors import GiiError
from gii.sources.base import Connector
from gii.sources.bcb import FocusConnector, SgsConnector
from gii.sources.cvm import (
    DailyReportConnector,
    PortfolioConnector,
    RegistryConnector,
    YearlyConnector,
)
from gii.sources.nefin import NefinConnector
from gii.sources.tesouro import TesouroConnector

CONNECTORS: dict[str, Callable[[ActiveSource], Connector]] = {
    "bcb_sgs": SgsConnector,
    "bcb_focus": FocusConnector,
    "tesouro_direto": TesouroConnector,
    "nefin_factors": NefinConnector,
    "cvm_informe_diario": DailyReportConnector,
    "cvm_cadastro": RegistryConnector,
    "cvm_dfp": YearlyConnector,
    "cvm_itr": YearlyConnector,
    "cvm_cda": PortfolioConnector,
}


def has_connector(source: ActiveSource | BlockedSource) -> bool:
    return source.situacao != "bloqueada" and source.id in CONNECTORS


def find_source(catalog: SourceCatalog, source_id: str) -> ActiveSource | BlockedSource:
    for source in catalog.fontes:
        if source.id == source_id:
            return source
    raise GiiError(f"fonte desconhecida: {source_id}", "Veja os nomes com: gii terms list")
