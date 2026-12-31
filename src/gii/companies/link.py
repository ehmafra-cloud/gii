"""Que empresa está por trás de cada papel, e quantas ações ela tem."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

NEAR_DAYS = 200


@dataclass
class Links:
    """Pelo formulário cadastral da CVM. Plano B: outro papel com as mesmas quatro letras."""

    listings: pd.DataFrame
    _exact: dict[str, str] = field(default_factory=dict)
    _root: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for row in self.listings.sort_values("ref_date").itertuples():
            self._exact[row.ticker] = row.cnpj
        roots: dict[str, set[str]] = {}
        for ticker, cnpj in self._exact.items():
            roots.setdefault(ticker[:4], set()).add(cnpj)
        self._root = {root: next(iter(c)) for root, c in roots.items() if len(c) == 1}

    def cnpj(self, ticker: str) -> str | None:
        return self._exact.get(ticker) or self._root.get(ticker[:4])


@dataclass
class Shares:
    """Quantidade de ações por data de entrega. A CVM aceita unidades e milhares, sem avisar."""

    table: pd.DataFrame  # cnpj, ref_date, version, common, preferred, treasury, received
    _by: dict[str, pd.DataFrame] = field(default_factory=dict)
    _list: dict[str, list[tuple]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        data = self.table.copy()
        data["ref_date"] = pd.to_datetime(data["ref_date"])
        data["known"] = pd.to_datetime(data["received"]) + pd.Timedelta(days=1)
        data["count"] = data["common"].fillna(0) + data["preferred"].fillna(0)
        data = data[data["count"] > 0].sort_values(["ref_date", "version"])
        self._by = dict(tuple(data.groupby("cnpj")))
        outside = data["count"] - data["treasury"].fillna(0)
        lines = zip(data["cnpj"], data["known"], outside, data["ref_date"], strict=True)
        for cnpj, known, count, ref in lines:  # da mais antiga à mais nova
            self._list.setdefault(cnpj, []).append((known, float(count), ref))

    def at(self, cnpj: str, day: pd.Timestamp) -> tuple[float, pd.Timestamp] | None:
        """(ações fora da tesouraria, data de referência) conhecidas em `day`."""
        for known, count, ref in reversed(self._list.get(cnpj, ())):
            if known <= day:
                return count, ref
        return None

    def change(self, cnpj: str | None, day: pd.Timestamp, gap: float) -> float | None:
        """Quantidade oficial depois do evento sobre a de antes. Só para achar desdobramentos.

        A empresa às vezes já informa a quantidade nova dias antes da data na bolsa. Entre os dois
        documentos de cada lado, vale o par que melhor explica o salto do preço.
        """
        rows = self._by.get(cnpj) if cnpj else None
        if rows is None:
            return None
        near = (rows["ref_date"] - day).abs() <= pd.Timedelta(days=NEAR_DAYS)
        after = rows[near & (rows["ref_date"] >= day)]["count"].head(2)
        before = rows[near & (rows["ref_date"] < day)]["count"].tail(2)
        if len(before) == 2 and after.empty:
            before, after = before.head(1), before.tail(1)
        ratios = [a / b for a in after for b in before]
        if len(before) == 2:
            ratios.append(before.iloc[1] / before.iloc[0])
        clean = []
        for ratio in ratios:
            if not 0.005 < ratio < 200:  # trocou de unidade para milhares, ou o contrário
                ratio = ratio * 1000 if ratio < 1 else ratio / 1000
            if 0.0005 < ratio < 200:
                clean.append(float(ratio))
        return min(clean, key=lambda r: abs(gap + np.log(r)), default=None)


def market_value(price: np.ndarray, count: np.ndarray, book: np.ndarray) -> np.ndarray:
    """Valor de mercado em R$. A escala da quantidade é a que dá preço sobre patrimônio normal."""
    plain, thousand = price * count, price * count * 1000
    with np.errstate(divide="ignore", invalid="ignore"):
        far = [np.abs(np.log(v / book / 1.5)) for v in (plain, thousand)]
        chosen = np.where(far[1] < far[0], thousand, plain)
        ratio = chosen / book
    usable = (book > 0) & (ratio > 0.01) & (ratio < 200)
    # Patrimônio negativo: só dá para usar a quantidade se ela já parecer estar em unidades.
    fallback = np.where((book <= 0) & (count > 5e6), plain, np.nan)
    return np.where(usable, chosen, fallback)
