"""Quais fontes do catálogo já têm conector. Fonte bloqueada nunca tem."""

from collections.abc import Callable

from gii.core.config import ActiveSource, Source, SourceCatalog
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
from gii.sources.usa import (
    BeaConnector,
    BlsConnector,
    CftcConnector,
    FedBoardConnector,
    PhillyConnector,
)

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
    "bls": BlsConnector,
    "bea": BeaConnector,
    "fed_board": FedBoardConnector,
    "philly_rtdsm": PhillyConnector,
    "cftc_cot": CftcConnector,
}


def has_connector(source: Source) -> bool:
    return isinstance(source, ActiveSource) and source.id in CONNECTORS


def find_source(catalog: SourceCatalog, source_id: str) -> Source:
    for source in catalog.fontes:
        if source.id == source_id:
            return source
    raise GiiError(f"fonte desconhecida: {source_id}", "Veja os nomes com: gii terms list")
