"""As características de cada papel no fim de cada mês, só com o que se sabia (seção 12.2)."""

import warnings
from contextlib import contextmanager
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.companies.link import Links, Shares, market_value
from gii.companies.ttm import Balances
from gii.prices.market import Market

YEAR, MONTH, QUARTER = 252, 21, 63
MIN_VALUE = {"acao": 1e6, "fii": 3e5, "us": 5e6}  # por dia, na moeda do papel, mediana de 3 meses
MIN_TRADED = 0.95
MAX_MONTHLY_YIELD = 0.05  # acima disto, ou negativo, o rendimento do informe é erro
MIN_MONTHS_PAID = 9
BETA_PRIOR, BETA_WEIGHT = 1.0, 0.35


@dataclass
class Companies:
    """Tudo o que não é preço. Qualquer parte pode faltar."""

    links: Links | None = None
    balances: Balances | None = None
    shares: Shares | None = None
    insiders: pd.DataFrame | None = None  # cnpj, known, net
    sectors: dict[str, str] = field(default_factory=dict)  # cnpj -> setor
    names: dict[str, str] = field(default_factory=dict)  # cnpj -> nome
    in_trouble: set[str] = field(default_factory=set)  # cnpj em recuperação judicial ou falência
    funds: pd.DataFrame | None = None  # informe mensal dos fundos imobiliários
    deflator: pd.Series | None = None  # índice de preços, para o filtro de volume no passado


@contextmanager
def _quiet():
    """Papel sem nenhum dado na janela dá NaN, e isso é esperado."""
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)
        yield


class Cross:
    """Tabelas de papel por característica, uma por fim de mês."""

    def __init__(self, market: Market, companies: Companies, index: pd.Series | None) -> None:
        self.market, self.companies = market, companies
        price = pd.DataFrame(market.adjusted.astype("float64"))
        with np.errstate(divide="ignore"):
            self.log = np.log(price.ffill(limit=5)).to_numpy()
        change = np.diff(self.log, axis=0, prepend=np.nan)
        jump = np.diff(market.broken.astype("int32"), axis=0, prepend=0) != 0
        self.change = np.where(jump, np.nan, change)
        self.index = self._market_return(index)
        with np.errstate(divide="ignore", invalid="ignore"):
            previous = np.vstack([np.full((1, len(market.ids)), np.nan), self.log[:-1]])
            self.night = np.where(jump, np.nan, np.log(market.open.astype("float64")) - previous)
        dates = pd.Series(np.arange(len(market.dates)), index=market.dates)
        self.month_ends = dates.groupby(market.dates.to_period("M")).last().to_numpy()
        self._done: dict[tuple[int, str], pd.DataFrame] = {}
        self._sector = self._sectors()

    def _market_return(self, index: pd.Series | None) -> np.ndarray:
        if index is not None:
            level = np.log(index.reindex(self.market.dates).astype("float64").ffill(limit=5))
            found = level.diff().to_numpy()
            if np.isfinite(found).mean() > 0.9:
                return found
        stocks = self.change[:, self.market.of_kind("acao", "us")]
        with _quiet():
            return np.nanmean(np.clip(stocks, -0.3, 0.3), axis=1)

    def _sectors(self) -> list[str]:
        links = self.companies.links
        if links is None:
            return [""] * len(self.market.ids)
        return [self.companies.sectors.get(links.cnpj(t) or "", "") for t in self.market.ids]

    # ----------------------------------------------------------------------- universo

    def universe(self, row: int, kind: str = "acao") -> np.ndarray:
        """Colunas negociáveis: volume, dias de negócio, preço, história e uma classe por empresa."""
        m = self.market
        if row < YEAR:
            return np.array([], int)
        columns = m.of_kind(kind)
        window = m.value[row - QUARTER + 1 : row + 1, columns]
        middle, traded = np.median(window, axis=0), (window > 0).mean(axis=0)
        limit = MIN_VALUE[kind] * self._deflator(row)
        raw = pd.DataFrame(m.close[row - 4 : row + 1, columns]).ffill().iloc[-1].to_numpy()
        old = np.isfinite(self.log[row - YEAR, columns])
        good = (middle >= limit) & (traded >= MIN_TRADED) & (raw >= 1) & old
        chosen = columns[good]
        if kind in ("fii", "us"):
            return chosen
        best: dict[str, tuple[float, int]] = {}
        for n, size in zip(chosen, middle[good], strict=True):
            ticker = m.ids[n]
            cnpj = self.companies.links.cnpj(ticker) if self.companies.links else None
            key = cnpj or ticker[:4]
            if key not in best or size > best[key][0]:
                best[key] = (float(size), int(n))
        return np.array(sorted(n for _, n in best.values()), int)

    def _deflator(self, row: int) -> float:
        prices = self.companies.deflator
        if prices is None or prices.empty:
            return 1.0
        now = prices[: self.market.dates[row]]
        return float(now.iloc[-1] / prices.iloc[-1]) if len(now) else 0.5

    # ----------------------------------------------------------------- características

    def at(self, row: int, kind: str = "acao") -> pd.DataFrame:
        key = int(row), kind
        if key not in self._done:
            columns = self.universe(row, kind)
            table = self._prices(row, columns)
            if len(columns):
                table = table.join(
                    self._funds(row, columns) if kind == "fii" else self._balance(row, columns)
                )
            self._done[key] = table
        return self._done[key]

    def _prices(self, row: int, columns: np.ndarray) -> pd.DataFrame:
        m = self.market
        names = [m.ids[n] for n in columns]
        if not len(columns):
            return pd.DataFrame(index=pd.Index(names, name="papel"))
        log, change = self.log[:, columns], self.change[:, columns]
        whole = m.broken[row, columns] == m.broken[row - YEAR, columns]
        half = m.broken[row, columns] == m.broken[row - YEAR // 2, columns]
        last = m.broken[row, columns] == m.broken[row - MONTH, columns]
        year = change[row - YEAR + 1 : row + 1]
        base = self.index[row - YEAR + 1 : row + 1]
        ok = np.isfinite(year) & np.isfinite(base)[:, None]
        r, b = np.where(ok, year, np.nan), np.where(ok, base[:, None], np.nan)
        with _quiet():
            mean_r, mean_b = np.nanmean(r, 0), np.nanmean(b, 0)
            slope = np.nanmean((r - mean_r) * (b - mean_b), 0) / np.nanvar(b, 0)
            rest = r - mean_r - slope * (b - mean_b)
            own = np.nanstd(rest, 0) * np.sqrt(YEAR)
            # Momentum residual: alfa dos meses 12 a 2 sobre o risco próprio.
            early = (r - slope * b)[:-MONTH]
            residual = np.nansum(early, 0) / (own / np.sqrt(YEAR) * np.sqrt(len(early)))
            month = np.sort(np.where(np.isfinite(change[row - MONTH + 1 : row + 1]),
                                     change[row - MONTH + 1 : row + 1], -9.0), axis=0)  # fmt: skip
            top = np.nanmax(log[row - YEAR + 1 : row + 1], axis=0)
            long = log[max(row - 3 * YEAR, 0) : row + 1]
            drop = np.nanmin(long - np.fmax.accumulate(long, axis=0), axis=0)
            value = np.median(m.value[row - QUARTER + 1 : row + 1, columns], axis=0)
            impact = np.nanmean(
                np.abs(change[row - YEAR + 1 : row + 1])
                / np.maximum(m.value[row - YEAR + 1 : row + 1, columns], 1.0), axis=0)  # fmt: skip
            spread = np.nanmedian(m.spread[row - QUARTER + 1 : row + 1, columns], axis=0)
            night = np.nanstd(self.night[row - YEAR + 1 : row + 1][:, columns], axis=0)
            vol = np.nanstd(year, axis=0) * np.sqrt(YEAR)
        found = {
            "momento_12m": np.where(whole, log[row - MONTH] - log[row - YEAR], np.nan) * 100,
            "momento_6m": np.where(half, log[row - MONTH] - log[row - YEAR // 2], np.nan) * 100,
            "retorno_1m": np.where(last, log[row] - log[row - MONTH], np.nan) * 100,
            "momento_residual": np.where(whole, residual, np.nan),
            "perto_maxima": np.where(whole, log[row] - top, np.nan) * 100,
            "volatilidade": vol * 100,
            "beta": BETA_WEIGHT * BETA_PRIOR + (1 - BETA_WEIGHT) * slope,
            "vol_propria": own * 100,
            "saltos": 100 * np.where(month[-5:] > -9, month[-5:], np.nan).mean(0),
            "vol_noturna": night * np.sqrt(YEAR) * 100,
            "maior_queda_3a": 100 * np.expm1(drop),
            "volume": value,
            "spread": spread * 100,
            "impacto": impact * 1e9,
        }
        table = pd.DataFrame(found, index=pd.Index(names, name="papel"))
        sectors = pd.Series([self._sector[n] for n in columns], index=table.index)
        table["setor"] = sectors
        if (sectors != "").any():
            known = table[sectors != ""]
            move = known.groupby("setor")["momento_12m"].transform("mean")
            many = known.groupby("setor")["momento_12m"].transform("count") >= 3
            table["momento_setor"] = move.where(many).reindex(table.index)
        return table

    def _scale(self, day: pd.Timestamp, column: int) -> float:
        """Preço ajustado sobre o negociado: quanto cada ação daquele dia vale na base de hoje."""
        row = int(self.market.dates.searchsorted(day, side="right")) - 1
        for back in range(10):
            if row - back < 0:
                break
            raw = self.market.close[row - back, column]
            if np.isfinite(raw) and raw > 0:
                return float(self.market.adjusted[row - back, column] / raw)
        return np.nan

    def _balance(self, row: int, columns: np.ndarray) -> pd.DataFrame:
        c, m = self.companies, self.market
        names = pd.Index([m.ids[n] for n in columns], name="papel")
        if c.links is None or c.balances is None:
            return pd.DataFrame(index=names)
        day = m.dates[row]
        cnpj = [c.links.cnpj(t) for t in names]
        book = c.balances.at(day).reindex([x or "" for x in cnpj])
        book.index = names
        raw = pd.DataFrame(m.close[row - 4 : row + 1, columns]).ffill().iloc[-1].to_numpy("float64")
        count, growth = np.full(len(names), np.nan), np.full(len(names), np.nan)
        if c.shares is not None:
            for n, (company, column) in enumerate(zip(cnpj, columns, strict=True)):
                now = c.shares.at(company, day) if company else None
                if now is None:
                    continue
                scale = self._scale(day, column)
                count[n] = now[0] * scale / self._scale(now[1], column)
                old = c.shares.at(company, day - pd.DateOffset(years=1))
                if old is not None:
                    before = old[0] * scale / self._scale(old[1], column)
                    ratio = count[n] / before if before > 0 else np.nan
                    growth[n] = 100 * np.log(ratio) if 0.2 < ratio < 5 else np.nan
        value = market_value(raw, count, book["patrimonio"].to_numpy("float64"))
        return self._ratios(book, pd.Series(value, index=names), growth, cnpj, day)

    def _ratios(self, book, value, growth, cnpj, day) -> pd.DataFrame:
        zero = book["ativo"].notna()
        debt = book["divida_curta"].fillna(0) + book["divida_longa"].fillna(0)
        cash = book["caixa"].fillna(0) + book["aplicacoes"].fillna(0)
        net = (debt - cash).where(zero)
        operating = book["lucro_operacional"]
        firm = value + net.clip(lower=0)
        profit = book["lucro_controladores"].fillna(book["lucro"])
        paid = (book["dividendos"].fillna(0) + book["jcp"].fillna(0)).where(zero)
        equity, assets = book["patrimonio"].where(book["patrimonio"] > 0), book["ativo"]
        table = pd.DataFrame(
            {
                "valor_mercado": value / 1e6,
                "tamanho": np.log(value),
                "lucro_preco": 100 * profit / value,
                "patrimonio_preco": 100 * book["patrimonio"] / value,
                "caixa_preco": 100 * book["caixa_operacional"] / value,
                "receita_preco": 100 * book["receita"] / value,
                "ebit_empresa": 100 * operating / firm,
                "proventos": 100 * paid / value,
                "lucro_bruto_ativo": 100 * book["lucro_bruto"] / assets,
                "retorno_patrimonio": 100 * profit / equity,
                "lucro_em_caixa": 100 * (book["caixa_operacional"] - book["lucro"]) / assets,
                "divida_lucro": (net / operating.where(operating > 0)).clip(-5, 30),
                "cobertura_juros": operating / book["despesa_financeira"].abs(),
                "crescimento_receita": 100 * (book["receita"] / book["receita_antes"] - 1),
                "crescimento_lucro": 100
                * (book["lucro"] - book["lucro_antes"])
                / book["lucro_antes"].abs(),
                "crescimento_ativo": 100 * (assets / book["ativo_antes"] - 1),
                "crescimento_acoes": growth,
                "surpresa": book["surpresa"],
                "nota_f": f_score(book, growth),
                "idade_balanco": (day - book["ref_date"]).dt.days,
            }
        )
        # Banco não tem caixa livre nem dívida no sentido comum: a conta não se aplica.
        bank = book["receita"].isna() & book["lucro"].notna()
        for name in ("caixa_preco", "lucro_em_caixa", "divida_lucro", "ebit_empresa"):
            table[name] = table[name].where(~bank)
        table["administradores"] = self._insiders(cnpj, value, day)
        return table.replace([np.inf, -np.inf], np.nan)

    def _insiders(self, cnpj, value, day) -> np.ndarray:
        """Compras menos vendas de administradores em 6 meses, sobre o valor de mercado."""
        data = self.companies.insiders
        if data is None or data.empty:
            return np.full(len(cnpj), np.nan)
        recent = data[(data["known"] <= day) & (data["known"] > day - pd.Timedelta(days=182))]
        total = recent.groupby("cnpj")["net"].sum()
        found = np.array([total.get(c, 0.0) if c else np.nan for c in cnpj], float)
        return 1e4 * found / value.to_numpy("float64")

    def _funds(self, row: int, columns: np.ndarray) -> pd.DataFrame:
        """Fundos imobiliários: preço sobre patrimônio e rendimento dos últimos 12 meses."""
        m, data = self.market, self.companies.funds
        names = pd.Index([m.ids[n] for n in columns], name="papel")
        table = pd.DataFrame(index=names)
        if data is None or data.empty:
            return table
        day = m.dates[row]
        seen = data[(data["known"] <= day) & (data["ref_date"] > day - pd.Timedelta(days=430))]
        isin = m.info["isin"].to_numpy()[columns]
        raw = pd.DataFrame(m.close[row - 4 : row + 1, columns]).ffill().iloc[-1].to_numpy("float64")
        groups = dict(tuple(seen.groupby("isin")))
        rows = []
        for code, price in zip(isin, raw, strict=True):
            mine = groups.get(code)
            if mine is None:
                rows.append({})
                continue
            mine = _own_reports(mine, price)
            if mine.empty:
                rows.append({})
                continue
            last = mine.iloc[-1]
            paid = mine["dividend_yield"].tail(12)
            paid = paid[paid.between(0, MAX_MONTHLY_YIELD)]
            quota = float(last["book_quota"])
            rows.append(
                {
                    "fii_patrimonio_preco": 100 * quota / price if quota > 0 else np.nan,
                    # O rendimento do informe é sobre o patrimônio; aqui, sobre o preço de hoje.
                    "fii_rendimento": 100 * 12 * float(paid.mean()) * quota / price
                    if len(paid) >= MIN_MONTHS_PAID
                    else np.nan,
                    "fii_segmento": last["segment"] or "",
                    "fii_patrimonio": float(last["net_worth"]) / 1e6,
                    "fii_cotistas": float(last["holders"]),
                }
            )
        return pd.DataFrame(rows, index=names)


def _own_reports(reports: pd.DataFrame, price: float) -> pd.DataFrame:
    """Um informe por mês. Há fundo que informa o ISIN de outro, ou a cota na escala errada."""
    owner = reports.groupby("cnpj")["holders"].max().fillna(0).idxmax()
    mine = reports[reports["cnpj"] == owner]
    mine = mine[(mine["book_quota"] / price).between(0.1, 10)]
    return mine.sort_values(["ref_date", "version"]).drop_duplicates("ref_date", keep="last")


def f_score(book: pd.DataFrame, growth: np.ndarray) -> pd.Series:
    """Os nove sinais de Piotroski. Falta mais de dois: sem nota."""
    assets, before = book["ativo"], book["ativo_antes"]

    def ratio(a: str, b: str, old: bool = False) -> pd.Series:
        end = "_antes" if old else ""
        return book[f"{a}{end}"] / book[f"{b}{end}"]

    roa, old_roa = book["lucro"] / assets, book["lucro_antes"] / before
    marks = [
        (roa, roa > 0),
        (book["caixa_operacional"], book["caixa_operacional"] > 0),
        (old_roa, roa > old_roa),
        (book["caixa_operacional"], book["caixa_operacional"] > book["lucro"]),
        (ratio("divida_longa", "ativo", True),
         ratio("divida_longa", "ativo") <= ratio("divida_longa", "ativo", True)),
        (ratio("ativo_circulante", "passivo_circulante", True),
         ratio("ativo_circulante", "passivo_circulante")
         > ratio("ativo_circulante", "passivo_circulante", True)),
        (pd.Series(growth, index=book.index), pd.Series(growth, index=book.index) <= 0.5),
        (ratio("lucro_bruto", "receita", True),
         ratio("lucro_bruto", "receita") > ratio("lucro_bruto", "receita", True)),
        (book["receita_antes"], book["receita"] / assets > book["receita_antes"] / before),
    ]  # fmt: skip
    known = sum(base.notna().astype(int) for base, _ in marks)
    points = sum((test & base.notna()).astype(float) for base, test in marks)
    return (9 * points / known.where(known >= 7)).round(1)
