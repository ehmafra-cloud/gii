"""As classes de ativo, cada uma pelo papel que a acompanha na B3."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.core.config import AssetMap, MarketAsset
from gii.prices.market import Market

FII_WEIGHT = 0.05  # maior peso de um fundo no índice de fundos imobiliários
FII_LOOK = 60
MIN_HISTORY = 60
STILL_TRADED = 30  # dias
BONDS = {  # índice: (indicador da taxa, prazo em anos, corrigido pelo IPCA)
    "selic": ("br_selic", 0.0, False),
    "pre_2a": ("br_juro_pre_2a", 2.0, False),
    "pre_5a": ("br_juro_pre_5a", 5.0, False),
    "ipca_5a": ("br_juro_real_5a", 5.0, True),
    "ipca_10a": ("br_juro_real_10a", 10.0, True),
}


@dataclass
class Assets:
    """Séries diárias de nível. O valor em si nunca sai daqui para o pacote."""

    market: Market | None
    catalog: AssetMap
    factor: pd.Series | None = None  # retorno diário do mercado, do NEFIN
    rates: dict[str, pd.Series] = field(default_factory=dict)  # indicadores: juros e IPCA
    _done: dict[str, pd.Series | None] = field(default_factory=dict)

    def series(self, name: str) -> pd.Series | None:
        if name not in self._done:
            asset = next((a for a in self.catalog.ativos if a.id == name), None)
            self._done[name] = self._build(asset) if asset else None
        return self._done[name]

    def _build(self, asset: MarketAsset) -> pd.Series | None:
        level = bond_index(self.rates, asset.calculado) if asset.calculado in BONDS else None
        if self.market is not None:
            found = [self.market.series(t) for t in asset.papeis if t in self.market]
            limit = self.market.dates[-1] - pd.Timedelta(days=STILL_TRADED)
            # Papel que saiu da bolsa não acompanha mais nada: só estica o passado dos outros.
            for series in sorted(found, key=lambda x: x.index[-1] < limit):
                level = splice(level, series)
            if asset.calculado == "fiis" and (own := property_index(self.market)) is not None:
                level = splice(level, own)
        if asset.fator == "nefin" and self.factor is not None and len(self.factor):
            level = splice(level, 100 * (1 + self.factor).cumprod())
        return level if level is not None and len(level) >= MIN_HISTORY else None


def splice(new: pd.Series | None, old: pd.Series) -> pd.Series:
    """O preferido vale. O outro só estica o passado, na mesma escala do primeiro dia comum."""
    if new is None or new.empty:
        return old
    start = new.index[0]
    before = old[old.index <= start]
    if before.empty or len(before) < 2:
        return new
    scale = float(new.iloc[0] / before.iloc[-1])
    return pd.concat([before[before.index < start] * scale, new])


def property_index(market: Market) -> pd.Series | None:
    """Fundos imobiliários pesados pelo volume dos 60 dias anteriores, com teto por fundo."""
    columns = market.of_kind("fii")
    if len(columns) < 10:
        return None
    price = pd.DataFrame(market.adjusted[:, columns].astype("float64")).ffill(limit=5)
    broken = np.diff(market.broken[:, columns], axis=0, prepend=0) != 0
    change = np.log(price).diff().where(~broken).clip(-0.3, 0.3)
    size = pd.DataFrame(market.value[:, columns].astype("float64"))
    weight = size.rolling(FII_LOOK, min_periods=20).median().shift(1)
    weight = weight.where(change.notna())
    share = weight.div(weight.sum(axis=1), axis=0).clip(upper=FII_WEIGHT)
    share = share.div(share.sum(axis=1), axis=0)
    move = (change * share).sum(axis=1, min_count=10)
    level = 100 * np.exp(move.fillna(0.0).cumsum())
    first = move.first_valid_index()
    if first is None:
        return None
    return pd.Series(level.to_numpy()[first:], index=market.dates[first:])


def bond_index(rates: dict[str, pd.Series], kind: str) -> pd.Series | None:
    """Título de prazo constante: carrega a taxa do dia e perde a duração vezes a alta dela."""
    name, years, inflation = BONDS[kind]
    rate = rates.get(name)
    if rate is None or len(rate) < MIN_HISTORY:
        return None
    rate = rate.astype("float64")
    days = pd.Series(rate.index, index=rate.index).diff().dt.days.fillna(0.0)
    carry = np.log1p(rate.shift(1) / 100) * days / 365.25
    # Preço de um título sem cupom: exp(-prazo * log(1 + taxa)).
    move = -years * (np.log1p(rate / 100) - np.log1p(rate.shift(1) / 100))
    total = (carry + move).fillna(0.0)
    if inflation:
        prices = rates.get("br_ipca")
        if prices is None:
            return None
        # O IPCA do mês corre por igual nos dias dele. Mês ainda não publicado repete o último.
        month = rate.index + pd.offsets.MonthEnd(0)
        monthly = np.log1p(prices.astype("float64") / 100).reindex(month, method="ffill")
        total = total + monthly.fillna(0.0).to_numpy() * days / 30.44
    return 100 * np.exp(total.cumsum())
