"""Preços, classes de ativo, regime, risco e renda fixa: do cálculo ao trecho do pacote."""

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.core.clock import to_local
from gii.core.config import Indicator
from gii.core.logs import log_event
from gii.data.asof import asof_series
from gii.engine.study import Study
from gii.features.derived import MissingData
from gii.features.indicators import Item, measure
from gii.forecast.history import History, Monthly
from gii.forecast.targets import by_month
from gii.markets.dependence import absorption, correlation, groups, turbulence
from gii.markets.options import option_view
from gii.markets.regimes import (
    fit_hmm,
    fit_jump,
    jump_states,
    risk_features,
    stress_probability,
    vote,
)
from gii.markets.risk import falls, filtered_loss, har, trend_signal
from gii.package.facts import Column, Origin, Table
from gii.prices.assets import BONDS, Assets
from gii.prices.cache import cached_years, load_options, refresh
from gii.prices.market import Market, load_market
from gii.sources.price_files import find_files, price_folders

CORE = {"at_bolsa_br", "at_small_br", "at_fiis", "at_ipca_10a", "at_prefixado_5a", "at_bolsa_eua",
        "at_nasdaq", "at_mundo", "at_ouro", "at_bitcoin"}  # fmt: skip
B3 = "b3_cotahist"
JUMP_PENALTY = 50.0
WARM = 60
VOTES = {0: "calmo", 1: "atenção", 2: "estresse provável", 3: "estresse firme"}
OPTION_ROOTS = ("BOVA11", "PETR4", "VALE3", "ITUB4", "BBDC4", "BBAS3")


@dataclass
class Prices:
    """Tudo o que vem dos arquivos da B3 e das taxas do Tesouro. `asset` serve à conferência."""

    market: Market | None
    assets: Assets
    links: object | None = None
    companies: dict = field(default_factory=dict)

    def asset(self, name: str) -> pd.Series | None:
        return self.assets.series(name)


def load_prices(study: Study, tools) -> Prices:
    """Atualiza o cache, monta os papéis e põe as classes de ativo no painel e na história."""
    from gii.engine.companies import load_companies

    con, evaluator, config = tools.con, tools.evaluator, study.config
    files = find_files(price_folders(config, study.env))
    if files.b3:
        for year, why in refresh(study.root, files).problems.items():
            study.gap("Preços", f"arquivo da B3 de {year}", why)
    companies = load_companies(con, study)
    always = frozenset(t for a in config.assets.ativos for t in a.papeis)
    market = None
    if cached_years(study.root):
        market = load_market(study.root, study.known_at, companies.share_change, always)
    if market is None:
        study.gap("Preços", "ações, fundos imobiliários e ETFs", "nenhum arquivo da B3 encontrado")
    else:
        study.results["precos_ate"] = market.dates[-1]
    rates = {}
    for name in {b[0] for b in BONDS.values()} | {"br_ipca"}:
        try:
            rates[name] = evaluator.indicator(name)
        except MissingData:
            continue
    assets = Assets(market, config.assets, _nefin(con, study), rates)
    prices = Prices(market, assets, companies.links, {"dados": companies})
    _to_panel(study, tools.history, assets)
    return prices


def _nefin(con, study: Study) -> pd.Series | None:
    parts = []
    for name in ("Rm_minus_Rf", "Risk_Free"):
        frame = asof_series(con, f"nefin_factors:{name}", study.known_at)
        if frame.empty:
            return None
        parts.append(
            pd.Series(frame["value"].to_numpy(), index=pd.DatetimeIndex(frame["valid_end"]))
        )
    return (parts[0] + parts[1]).dropna()


def _to_panel(study: Study, history: History, assets: Assets) -> None:
    """Cada classe vira um indicador, com todas as medidas da seção 6. O nível nunca aparece."""
    for asset in study.config.assets.ativos:
        level = assets.series(asset.id)
        if level is None:
            study.panel.missing[asset.id] = "sem preço nos arquivos encontrados"
            continue
        approximate = bool(asset.papeis) and asset.papeis[0].endswith("39")
        spec = Indicator(
            id=asset.id,
            nome=asset.nome,
            serie=f"{B3}:{asset.papeis[0] if asset.papeis else asset.calculado}",
            bloco="mercados",
            un="índice",
            tipo="preco",
            freq="diaria",
            historico="mercado",
            imp=5 if asset.id in CORE else 3,
            nucleo=asset.id in CORE,
            saida="derivado",
            conferido=not approximate,
        )
        source = "tesouro_direto" if asset.calculado in BONDS else B3
        item = Item(spec, level, (source,))
        measure(item, study.stamp, _seen(study, asset.id))
        study.panel.items[asset.id] = item
        monthly = by_month(level, "diaria")
        daily = pd.Series(level.to_numpy("float64"), index=level.index + pd.Timedelta(days=1))
        history.extra[asset.id] = Monthly(monthly, monthly.index + pd.Timedelta(days=1), daily)


def _seen(study: Study, name: str) -> str | None:
    return study.previous.refs.get(name) if study.previous else None


# ------------------------------------------------------------------------ regime e risco


def run_market_risk(study: Study, prices: Prices | None) -> None:
    level = prices.asset("at_bolsa_br") if prices else None
    if level is None or len(level) < 750:
        study.gap("Mercados", "regime e risco da bolsa", "menos de 3 anos de preços da bolsa")
        return
    returns = np.log(level).diff().dropna()
    votes, chance = _regime(returns, level)
    study.results["votos"] = votes
    rows: list[tuple] = [
        ("regime", "Votos de estresse na bolsa do Brasil", float(votes.iloc[-1]), "de 3",
         VOTES[int(votes.iloc[-1])]),
        ("regime_prob", "Chance de estresse pelo modelo de Markov", 100 * chance, "%", ""),
    ]  # fmt: skip
    before = votes.iloc[-22] if len(votes) > 22 else votes.iloc[-1]
    if before != votes.iloc[-1]:
        rows[0] = (*rows[0][:4], f"{VOTES[int(votes.iloc[-1])]}; há um mês, {VOTES[int(before)]}")
    for days, label in ((5, "1s"), (21, "1m"), (63, "3m")):
        found = har(returns, days)
        if found:
            text = f"erra {100 * found.gain:.0f}% menos que repetir o último mês" if found.gain > 0 \
                else "sem ganho sobre repetir o último mês"  # fmt: skip
            rows.append((f"vol_{label}", f"Volatilidade prevista da bolsa, {label}", found.ahead,
                         "% ao ano", f"hoje {found.now:.0f}%; {text}"))  # fmt: skip
    for days, label in ((1, "1 dia"), (21, "1 mês")):
        for share in (0.95, 0.99):
            found = filtered_loss(returns, share, days, seed=days)
            if found:
                rows.append((f"perda_{round(100 * share)}_{days}d",
                             f"Perda que só 1 em {round(1 / (1 - share))} passa, em {label}",
                             found[0], "%", f"quando passa, a média é {found[1]:.1f}%"))  # fmt: skip
    drop = falls(level)
    rows.append(("queda_hoje", "Bolsa do Brasil abaixo do pico", drop.now, "%",
                 f"há {drop.under} pregões; pior da história {drop.worst:.0f}%"))  # fmt: skip
    for size, value in drop.chance.items():
        rows.append((f"queda_{size}_12m", f"Chance histórica de cair {size}% em algum momento de 12 meses",
                     value, "%", f"aconteceu {drop.count[size]} vezes desde {level.index[0].year}"))  # fmt: skip
    rows += _options(study, prices)
    table = Table(
        study.book, [Column("o_que"), Column("valor", "", None), Column("un"), Column("leitura")]
    )
    for name, what, value, unit, text in rows:
        origin = Origin(f"{level.index[-1]:%Y-%m-%d}", B3, what, "B", "mercado")
        cells = {"o_que": what, "valor": value, "un": unit, "leitura": text}
        table.add(f"mk_{name}", cells, origin, unit)
    body = (
        "Regime: três métodos votam, só com o passado de cada dia. Perda e queda são da bolsa do "
        f"Brasil, em reais.\n\n{table.text()}"
    )
    study.section("mercados", 0, "Regime e risco da bolsa", body)
    keep = (
        "mk_regime|",
        "mk_vol_1m|",
        "mk_perda_95_21d|",
        "mk_queda_hoje|",
        "mk_queda_20_12m|",
        "mk_iv_bova11|",
    )
    short = [line for line in table.lines if line.startswith(tuple(f"|{k}" for k in keep))]
    study.section("04_oportunidades", 0, "Mercado hoje", "\n".join([table.header(), *short]))
    _dependence(study, prices)
    _trends(study, prices)


def _regime(returns: pd.Series, level: pd.Series) -> tuple[pd.Series, float]:
    x = returns.to_numpy()
    params = fit_hmm(x)
    prob = stress_probability(x, params)
    z = risk_features(x)[WARM:]
    z = (z - z.mean(0)) / z.std(0)
    state = np.zeros(len(x), int)
    state[WARM:] = jump_states(z, fit_jump(z, JUMP_PENALTY), JUMP_PENALTY)
    votes = vote(level.reindex(returns.index), prob, state)
    return pd.Series(votes, index=returns.index), float(prob[-1])


def _options(study: Study, prices: Prices) -> list[tuple]:
    options, market = load_options(study.root), prices.market
    if options is None or market is None:
        return []
    now = to_local(study.known_at)
    limit = pd.Timestamp(now.date()) - pd.Timedelta(days=0 if now.hour >= 19 else 1)
    options = options[options["date"] <= limit]
    rate = (study.value("br_juro_pre_1a") or study.value("br_selic") or 10.0) / 100
    rows = []
    for ticker in OPTION_ROOTS:
        if ticker not in market:
            continue
        spot = pd.Series(
            market.close[:, market.column(ticker)].astype("float64"), index=market.dates
        )
        try:
            view = option_view(options, ticker, spot.dropna(), float(np.log1p(rate)))
        except (ValueError, np.linalg.LinAlgError) as exc:
            log_event(logging.WARNING, "opções não puderam ser lidas", exc, resource=ticker)
            continue
        if view and (limit - view.day).days <= 10:
            text = (
                f"proteção contra queda de 10% custa {view.fear:+.1f} pontos a mais"
                if view.fear
                else ""
            )
            rows.append((f"iv_{ticker.lower()}", f"Volatilidade embutida nas opções, 30 dias, {ticker}",
                         view.middle, "% ao ano", text))  # fmt: skip
    return rows


def _weekly(study: Study, prices: Prices) -> pd.DataFrame:
    columns = {}
    for asset in study.config.assets.ativos:
        level = prices.asset(asset.id)
        if level is not None and asset.id != "at_selic" and len(level) > 400:
            columns[asset.id] = np.log(level.resample("W-FRI").last()).diff()
    table = pd.DataFrame(columns).tail(260)
    return table.dropna(axis=1, thresh=150).dropna()


def _dependence(study: Study, prices: Prices) -> None:
    weekly = _weekly(study, prices)
    if weekly.shape[1] < 6 or len(weekly) < 104:
        study.gap("Mercados", "dependência entre ativos", "menos de 6 classes com 2 anos em comum")
        return
    year, whole = weekly.tail(52), weekly
    now, before = absorption(year.to_numpy()), absorption(whole.to_numpy())
    lines = [f"Absorção: {100 * now:.0f}% do movimento das classes vem de poucos fatores no último "
             f"ano, contra {100 * before:.0f}% em toda a janela. Mais alto = diversificar protege "
             "menos."]  # fmt: skip
    odd = turbulence(weekly, min(156, len(weekly) - 30))
    if len(odd):
        rank = 100 * float((odd <= odd.iloc[-1]).mean())
        lines.append(f"Turbulência da última semana: maior que em {rank:.0f}% das semanas.")
    corr = pd.DataFrame(correlation(whole.tail(104).to_numpy()), whole.columns, whole.columns)
    if {"at_bolsa_br", "at_ipca_10a"} <= set(corr):
        value = float(corr.loc["at_bolsa_br", "at_ipca_10a"])
        side = "não protege" if value > 0.1 else "protege"
        lines.append(f"Correlação da bolsa com o IPCA+ de 10 anos: {value:+.2f}. O título {side} da "
                     "queda da bolsa.")  # fmt: skip
    found = [g for g in groups(corr).names if len(g) > 1]
    lines.append("Andam juntos: " + "; ".join(", ".join(g) for g in found) + ".")
    study.section(
        "mercados", 10, "Como as classes andam juntas", "\n".join(f"- {x}" for x in lines)
    )
    study.data["correlacoes"] = corr.round(2).rename_axis("ativo").reset_index()


def _trends(study: Study, prices: Prices) -> None:
    table = Table(
        study.book,
        [
            Column("tendencia", "desvios", 2, True),
            Column("acima_cdi_12m", "pontos", 1, True),
            Column("queda", "% abaixo do pico", 1),
            Column("pior", "%", 0),
        ],
    )
    cash = prices.asset("at_selic")
    for asset in study.config.assets.ativos:
        level = prices.asset(asset.id)
        if level is None or asset.id == "at_selic":
            continue
        signal, drop, extra = trend_signal(level), falls(level), None
        start = level.index[-1] - pd.DateOffset(years=1)
        if cash is not None and level.index[0] <= start:
            own = level.iloc[-1] / level[:start].iloc[-1]
            base = cash[: level.index[-1]].iloc[-1] / cash[:start].iloc[-1]
            extra = 100 * float(own - base)
        cells = {"tendencia": signal, "acima_cdi_12m": extra, "queda": drop.now, "pior": drop.worst}
        origin = Origin(f"{level.index[-1]:%Y-%m-%d}", B3, "tendência e quedas", "B", "mercado")
        table.add(f"td_{asset.id}", cells, origin)
    body = (
        "tendencia: média do sinal de 1, 3 e 12 meses, dividido pela volatilidade, de -2 a +2. "
        f"acima_cdi_12m: retorno em 12 meses menos o do Tesouro Selic.\n\n{table.text()}"
    )
    study.section("mercados", 20, "Tendência e quedas por classe", body)
