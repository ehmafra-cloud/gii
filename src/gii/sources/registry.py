"""Quais fontes do catálogo já têm conector. Fonte bloqueada nunca tem."""

from collections.abc import Callable

from gii.core.config import ActiveSource, Source, SourceCatalog
from gii.core.errors import GiiError
from gii.sources.base import Connector
from gii.sources.bcb import CopomConnector, FocusConnector, SgsConnector
from gii.sources.companies import (
    CompanyConnector,
    FiiConnector,
    FilingConnector,
    InsiderConnector,
    ListingConnector,
    SecConnector,
    StatementConnector,
)
from gii.sources.cvm import DailyReportConnector, RegistryConnector
from gii.sources.ibge import SidraConnector
from gii.sources.nefin import NefinConnector
from gii.sources.tesouro import TesouroConnector
from gii.sources.usa import (
    BeaConnector,
    BlsConnector,
    CftcConnector,
    FedBoardConnector,
    PhillyConnector,
)
from gii.sources.world import (
    BisConnector,
    EiaConnector,
    EpuConnector,
    GprConnector,
    NewYorkFedConnector,
    OecdConnector,
    OnsConnector,
    PinkSheetConnector,
    TreasuryConnector,
)

CONNECTORS: dict[str, Callable[[ActiveSource], Connector]] = {
    "bcb_sgs": SgsConnector,
    "bcb_focus": FocusConnector,
    "bcb_copom": CopomConnector,
    "ibge_sidra": SidraConnector,
    "tesouro_direto": TesouroConnector,
    "ons_carga": OnsConnector,
    "nefin_factors": NefinConnector,
    "cvm_informe_diario": DailyReportConnector,
    "cvm_cadastro": RegistryConnector,
    "cvm_dfp": StatementConnector,
    "cvm_itr": StatementConnector,
    "cvm_fca": ListingConnector,
    "cvm_cad": CompanyConnector,
    "cvm_ipe": FilingConnector,
    "cvm_vlmo": InsiderConnector,
    "cvm_fii": FiiConnector,
    "bls": BlsConnector,
    "bea_arquivos": BeaConnector,
    "fed_board": FedBoardConnector,
    "fed_ny": NewYorkFedConnector,
    "philly_rtdsm": PhillyConnector,
    "eia_precos": EiaConnector,
    "us_treasury": TreasuryConnector,
    "cftc_cot": CftcConnector,
    "sec_edgar": SecConnector,
    "ocde_cli": OecdConnector,
    "bis_dados": BisConnector,
    "bm_commodities": PinkSheetConnector,
    "gpr": GprConnector,
    "epu": EpuConnector,
}


def has_connector(source: Source) -> bool:
    return isinstance(source, ActiveSource) and source.id in CONNECTORS


def find_source(catalog: SourceCatalog, source_id: str) -> Source:
    for source in catalog.fontes:
        if source.id == source_id:
            return source
    raise GiiError(f"fonte desconhecida: {source_id}", "Veja os nomes com: gii terms list")
