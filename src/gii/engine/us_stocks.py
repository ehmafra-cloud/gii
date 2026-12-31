"""Ações dos EUA: ranking com preço do Stooq e do BDR, e balanço da SEC (G10)."""

import numpy as np
import pandas as pd

from gii.companies.features import Companies, Cross
from gii.companies.link import Links, Shares
from gii.companies.sec import sec_balances
from gii.companies.ttm import Balances, add_history
from gii.data.asof import asof_table
from gii.engine.companies import GOOD, MARKS, TOP, UNITS
from gii.engine.study import Study
from gii.evidence.assess import literature_only
from gii.package.facts import Column, Origin, Table
from gii.prices.stooq import load_us, refresh_us
from gii.sources.price_files import find_files, price_folders
from gii.strategies.stocks import passes, score

BLOCK = "Ações dos EUA"
SHOWN = {k: v for k, v in MARKS.items() if k != "volume_mi"}


def run_us(study: Study, tools) -> None:
    files = find_files(price_folders(study.config, study.env))
    if not refresh_us(study.root, files.us):
        study.gap(BLOCK, "preços", "o arquivo do Stooq não foi encontrado; ele é opcional")
        return
    local = tools.prices.market if tools.prices else None
    found = load_us(study.root, study.known_at, local, study.panel.get("br_dolar"))
    if found is None:
        study.gap(BLOCK, "preços", "nenhum preço conhecido até esta data")
        return
    market, pairs = found
    companies = _companies(study, tools.con)
    cross = Cross(market, companies, None)
    row = len(market.dates) - 1
    table = cross.at(row, "us")
    if table.empty:
        study.gap(BLOCK, "ranking", "nenhuma ação com preço recente: falta BDR negociado")
        return
    table = table.assign(bdr=[pairs.get(t, "") for t in table.index])
    _write(study, cross, table, pairs, companies)


def _companies(study: Study, con) -> Companies:
    """Sem o e-mail de contato no .env, a SEC fica desligada e só as medidas de preço existem."""
    facts, names = (
        asof_table(con, "us_statements", study.known_at),
        asof_table(con, "us_tickers", study.known_at),
    )
    if facts.empty or names.empty:
        study.gap(BLOCK, "balanços da SEC", "desligados: exigem um e-mail de contato no .env")
        return Companies()
    documents, shares = sec_balances(facts)
    listings = pd.DataFrame({
        "ticker": names["ticker"], "cnpj": names["cik"].astype(str), "ref_date": study.stamp,
    })  # fmt: skip
    return Companies(
        links=_UsLinks(listings),
        balances=Balances(add_history(documents)),
        shares=Shares(shares) if len(shares) else None,
        names=dict(zip(names["cik"].astype(str), names["name"], strict=True)),
    )


class _UsLinks(Links):
    def cnpj(self, ticker: str) -> str | None:
        return self._exact.get(ticker)  # nos EUA, quatro letras iguais não querem dizer nada


def _write(
    study: Study, cross: Cross, table: pd.DataFrame, pairs: dict, companies: Companies
) -> None:
    weight, count, lines = pd.Series(0.0, table.index), pd.Series(0, table.index), []
    listed = []
    for s in study.config.strategies.estrategias:
        if s.tipo != "acoes" or s.l_eua < 0:
            continue
        verdict = literature_only(s.l_eua)
        mark = score(table, s.sinal).where(passes(table, s)).dropna()
        if len(mark) < 30:
            continue
        order = mark.sort_index().sort_values(ascending=False, kind="stable").index[:TOP]
        listed += [(s.id, n + 1, t, round(float(mark[t]), 1)) for n, t in enumerate(order)]
        if verdict.grade in GOOD:
            weight[order] += verdict.chance
            count[order] += 1
            lines.append(f"- {s.id} {s.nome} ({TOP} de {len(mark)}): {', '.join(order)}")
    columns = [Column("bdr"), Column("listas", "", 0)]
    columns += [Column(k, UNITS[k], p) for k, p in SHOWN.items() if k in table]
    made = Table(study.book, columns)
    ranked = weight[weight > 0].sort_index().sort_values(ascending=False, kind="stable")
    big = table["volume"].sort_index().sort_values(ascending=False, kind="stable").index[:40]
    day = f"{cross.market.dates[-1]:%Y-%m-%d}"
    grade = Origin(day, "stooq + b3_cotahist + sec_edgar", "aproximado", "C", "pseudo")
    rows = {}
    for name in dict.fromkeys([*ranked.index[: 2 * TOP], *big]):
        cells = {k: float(table[k][name]) for k in SHOWN if k in table}
        cells |= {"bdr": table["bdr"][name], "listas": float(count[name])}
        code = "us_" + "".join(c if c.isalnum() else "_" for c in name.lower())
        made.add(code, cells, grade)
        rows[name] = made.lines[-1]
    covered = f"{len(table)} ações com preço recente; {len(pairs)} têm BDR na B3"
    note = (
        f"{covered}. Preço do Stooq até o fim do arquivo e, depois, o do BDR dividido pelo dólar: "
        "aproximado, confiabilidade C. A nota de cada estratégia nos EUA vem só da literatura: o "
        "arquivo não traz as empresas que saíram da bolsa, e um teste com ele pareceria melhor do que "
        "é. Lista para estudar, e não recomendação."
    )
    text = made.header() + "\n" + "\n".join(rows.values())
    study.section(
        "acoes_eua", 0, "Ações em várias listas e as mais negociadas", f"{note}\n\n{text}"
    )
    study.section("acoes_eua", 10, "Listas de nota A ou B", "\n".join(lines))
    if len(ranked):
        top = "\n".join([made.header(), *(rows[n] for n in ranked.index[:8])])
        study.section(
            "04_oportunidades", 50, "Ações dos EUA em várias listas", f"{covered}.\n\n{top}"
        )
    study.data["candidatos_eua"] = pd.DataFrame(
        listed, columns=["estrategia", "ordem", "papel", "nota"]
    )
    drop = [c for c in ("volume", "spread", "impacto", "setor", "tamanho") if c in table]
    out = table.drop(columns=drop)
    numeric = out.select_dtypes("number").columns
    out[numeric] = out[numeric].round(2)
    if companies.links is not None:
        names = [companies.names.get(companies.links.cnpj(t) or "", "") for t in out.index]
        out.insert(0, "empresa", names)
    study.data["acoes_eua"] = (
        out.replace([np.inf, -np.inf], np.nan).rename_axis("papel").reset_index()
    )
