"""Painel de indicadores: o arquivo 01, as tabelas dos módulos e o arquivo do que mudou."""

import numpy as np
import pandas as pd

from gii.core.config import Block
from gii.engine.study import Study
from gii.features.indicators import Item
from gii.package.facts import Column, Origin, Table
from gii.package.select import RELIABILITY, choose_rows, estimate_tokens

SHORT = [
    Column("valor"),
    Column("un"),
    Column("ref"),
    Column("d3m", signed=True),
    Column("d12m", signed=True),
    Column("pct", "0 a 100", 0),
    Column("esc"),
    Column("conf"),
    Column("bits", "bits", 1),
]
LONG = [
    Column("nome"),
    *SHORT[:3],
    Column("d1m", signed=True),
    *SHORT[3:5],
    Column("d5a", signed=True),
    Column("z", "desvios", 1),
    SHORT[5],
    Column("m3m", "desvios", 1, True),
    Column("m12m", "desvios", 1, True),
    *SHORT[6:],
]
EXTREME, STRONG, NEW = (5, 95), 1.5, 4.0
PANEL_BUDGET = 8_300  # o resto do limite do arquivo 01 fica para o quadro de horizontes
CHANGES = 25
PER_CENT = ("indice", "preco")


def origin_of(item: Item, names: dict[str, str]) -> Origin:
    spec = item.spec
    method = "medida da série"
    if spec.tipo in PER_CENT:
        method = "variação em %; z e pct sobre a variação em 12 meses"
    if item.adjusted:
        method += "; ajuste sazonal do GII"
    return Origin(
        ref=item.ref_text,
        source=" + ".join(item.sources),
        method=method,
        grade=item.grade,
        history=spec.historico,
        inputs=spec.serie or spec.conta,
    )


def cells_of(item: Item) -> dict:
    spec, found = item.spec, dict(item.measures)
    if "bits" in found:
        found["bits"] = abs(found["bits"])
    return {
        "nome": spec.nome,
        "valor": item.last if spec.saida == "livre" else None,
        "un": spec.un,
        "ref": item.ref_text,
        "esc": item.code,
        "conf": item.grade,
        **found,
    }


def register_all(study: Study) -> None:
    """Todas as medidas de todos os indicadores viram fatos, mesmo as que não cabem na leitura."""
    everything = Table(
        study.book,
        [
            Column("valor"),
            *(Column(f"d{s}", signed=True) for s in _SCALES),
            *(Column(f"m{s}", "desvios", 1, True) for s in _SCALES),
            Column("z", "desvios", 1),
            Column("pct", "0 a 100", 0),
            Column("acel", "desvios", 1, True),
            Column("bits", "bits", 1),
            Column("ciclo", signed=True),
            Column("vol", "% ao ano", 1),
            Column("volpct", "0 a 100", 0),
        ],
    )
    for item in study.panel.items.values():
        if item.spec.saida != "nao":
            everything.add(item.spec.id, cells_of(item), origin_of(item, {}), unit_of(item))


_SCALES = ("1d", "1s", "1m", "3m", "6m", "12m", "3a", "5a", "10a")


def unit_of(item: Item) -> str:
    return item.spec.un


def blocks(study: Study) -> list[tuple[Block, list[Item]]]:
    found = []
    for block in study.config.indicators.blocos:
        mine = [
            i
            for i in study.panel.items.values()
            if i.spec.bloco == block.id and i.spec.saida != "nao"
        ]
        found.append((block, mine))
    return found


def build_panel_sections(study: Study) -> None:
    """Arquivo 01 e a tabela completa de cada bloco no seu módulo."""
    table = Table(study.book, SHORT)
    rows, texts = [], {}
    for _, items in blocks(study):
        for item in items:
            text = table.row(item.spec.id, cells_of(item), origin_of(item, {}), unit_of(item))
            texts[item.spec.id] = text
            rows.append(
                {
                    "id": item.spec.id,
                    "core": item.spec.nucleo,
                    "importance": item.spec.imp,
                    "reliability": RELIABILITY[item.grade],
                    "bits": abs(item.measures.get("bits", 0.0)),
                    "twin": item.twin,
                    "tokens": estimate_tokens(text + "\n"),
                }
            )
    shown = [b for b, items in blocks(study) if items]
    overhead = len(shown) * estimate_tokens(table.header() + "\n") + len(shown) * 75
    chosen, _ = choose_rows(rows, PANEL_BUDGET - overhead)
    study.results["painel"] = chosen
    for order, (block, items) in enumerate(blocks(study)):
        if not items:
            if block.id != "mercados":
                study.gap(block.nome, "bloco inteiro", _why_empty(study, block.id))
            continue
        lines = [texts[i.spec.id] for i in items if i.spec.id in chosen]
        left_out = [i.spec.id for i in items if i.spec.id not in chosen]
        reading = reading_by_rule(items)
        if left_out:
            reading += f" Fora do painel: {len(left_out)} (ver modulos/{block.modulo}.md)."
        body = "\n".join([table.header(), *lines, "", reading])
        study.section("01_painel", order, block.nome, body, essential=True)
        study.section(block.modulo, 10 + order, f"{block.nome}: tudo", _full(study, items))
        study.section(block.modulo, 60 + order, f"{block.nome}: história", history(items))


def _why_empty(study: Study, block: str) -> str:
    reasons = [
        why
        for name, why in study.panel.missing.items()
        if any(s.id == name and s.bloco == block for s in study.config.indicators.indicadores)
    ]
    return reasons[0] if reasons else "nenhum indicador com dado"


def _full(study: Study, items: list[Item]) -> str:
    table = Table(study.book, LONG)
    for item in items:
        table.add(item.spec.id, cells_of(item), origin_of(item, {}), unit_of(item))
    turns = [f"{i.spec.id}: {i.turn[0]} em {i.turn[1]:%Y-%m}" for i in items if i.turn is not None]
    note = f"\n\nÚltima virada reconhecida: {'; '.join(turns)}." if turns else ""
    return table.text() + note


def reading_by_rule(items: list[Item]) -> str:
    """Frase calculada, sem interpretação."""
    moves = [i.measures.get("m3m") for i in items if "m3m" in i.measures]
    up, down = sum(m > 0.5 for m in moves), sum(m < -0.5 for m in moves)
    extreme = [i.spec.id for i in items if _is_extreme(i)]
    new = [i.spec.id for i in items if i.measures.get("bits", 0) >= NEW]
    text = f"Leitura por regra: em 3 meses, {up} de {len(moves)} sobem com força e {down} caem."
    return f"{text} Extremos: {_some(extreme)}. Novos: {_some(new)}."


def _some(names: list[str], limit: int = 5) -> str:
    if not names:
        return "nenhum"
    more = f" e mais {len(names) - limit}" if len(names) > limit else ""
    return ", ".join(names[:limit]) + more


def _is_extreme(item: Item) -> bool:
    pct = item.measures.get("pct")
    return pct is not None and (pct < EXTREME[0] or pct > EXTREME[1])


def history(items: list[Item]) -> str:
    """12 últimos meses e médias de cada ano. Os números não são fatos citáveis: estão em dados/."""
    lines = []
    for item in items:
        if item.spec.saida != "livre":
            continue
        monthly = item.values.resample("ME").last().dropna()
        yearly = item.values.groupby(item.values.index.year).mean()
        recent = " ".join(f"{v:.4g}" for v in monthly.tail(12))
        years = " ".join(f"{y}={v:.4g}" for y, v in yearly.tail(11).iloc[:-1].items())
        lines.append(
            f"- {item.spec.id}, até {monthly.index[-1]:%Y-%m}: {recent} · médias: {years}"
            if years
            else f"- {item.spec.id}, até {monthly.index[-1]:%Y-%m}: {recent}"
        )
    return "\n".join(lines)


# ------------------------------------------------------------------ o que mudou (02)


def build_changes(study: Study) -> None:
    """Mudanças em ordem de surpresa, contra o último pacote."""
    previous = study.previous
    ranked = sorted(
        (i for i in study.panel.items.values() if i.measures.get("bits", 0) > 0.5),
        key=lambda i: (-i.measures["bits"] * (0.5 + i.spec.imp / 10), i.spec.id),
    )
    columns = [
        Column("antes"),
        Column("valor"),
        Column("un"),
        Column("ref"),
        Column("bits", "bits", 1),
        Column("m3m", "desvios", 1, True),
        Column("esc"),
        Column("frase"),
    ]
    table = Table(study.book, columns)
    seen: set[str] = set()
    for item in ranked:
        if item.twin in seen or item.spec.saida == "nao" or len(seen) >= CHANGES:
            continue
        seen.add(item.spec.id)
        cells = cells_of(item)
        before = previous.facts.get(f"{item.spec.id}.valor") if previous else None
        chance = 2 ** abs(item.measures["bits"])
        cells["antes"] = before if item.spec.saida == "livre" else None
        cells["frase"] = f"tamanho raro: 1 vez em {chance:.0f}" if chance >= 4 else ""
        table.add(item.spec.id, cells, origin_of(item, {}), unit_of(item))
    since = (
        f"Desde {previous.name}."
        if previous
        else "Primeiro pacote: a comparação é com um mês atrás."
    )
    if table.lines:
        study.section("02_o_que_mudou", 0, "Maiores surpresas", f"{since}\n\n{table.text()}", True)
        study.results["mais_bits"] = max(ranked, key=lambda i: (i.measures["bits"], i.spec.id))
    else:
        study.section("02_o_que_mudou", 0, "Maiores surpresas", f"{since} Nada novo.", True)
    _revisions(study)


def _revisions(study: Study) -> None:
    revised = study.get("revisoes")
    if revised is None or revised.empty:
        return
    by_series = {i.serie: i for i in study.config.indicators.indicadores if i.serie}
    lines = []
    for row in revised.itertuples():
        spec = by_series.get(row.series_id)
        if spec is None or spec.saida != "livre" or len(lines) >= 12:
            continue
        lines.append(
            f"- {spec.id}, {row.valid_end:%Y-%m}: de {row.old_value:.4g} para {row.new_value:.4g}"
        )
    if lines:
        study.section("02_o_que_mudou", 40, "Números antigos revisados", "\n".join(lines))


# ------------------------------------------------------------------- dados/ (CSV)


def build_series_files(study: Study) -> None:
    """Séries para calcular: só `saida: livre`. A IA lê por código, e não por extenso."""
    monthly, daily = {}, {}
    for name, item in study.panel.items.items():
        if item.spec.saida != "livre":
            continue
        monthly[name] = item.values.resample("ME").last()
        if item.spec.freq == "diaria":
            daily[name] = item.values[item.values.index >= study.stamp - pd.DateOffset(years=3)]
    for key, columns in (("historico_mensal", monthly), ("historico_diario", daily)):
        if columns:
            frame = pd.DataFrame(columns).sort_index().dropna(how="all")
            frame.insert(0, "data", frame.index.strftime("%Y-%m-%d"))
            study.data[key] = frame.reset_index(drop=True)
    rows = []
    for name, item in study.panel.items.items():
        spec = item.spec
        if spec.saida == "nao":
            continue
        row = {
            "id": name,
            "nome": spec.nome,
            "bloco": spec.bloco,
            "unidade": spec.un,
            "ref": item.ref_text,
            "confiabilidade": item.grade,
            "esc": item.code,
            "atraso_dias": item.late_days,
            "virada": f"{item.turn[0]} {item.turn[1]:%Y-%m}" if item.turn else "",
            "parecido_com": item.twin or "",
        }
        row["valor"] = item.last if spec.saida == "livre" else np.nan
        row.update({k: abs(v) if k == "bits" else v for k, v in item.measures.items()})
        rows.append(row)
    study.data["indicadores"] = pd.DataFrame(rows).sort_values("id", ignore_index=True)
