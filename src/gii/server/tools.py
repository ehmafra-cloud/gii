"""As ferramentas do servidor local. Leem só pacotes publicados; `responder` é a única que grava."""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from gii.core.errors import GiiError
from gii.data.state import State
from gii.package.documents import LEVEL_1, MODULES
from gii.package.publish import current_package, read_manifest, read_private
from gii.package.select import estimate_tokens
from gii.reply.inbox import receive

LIMIT = 6_000  # tokens estimados por resposta
PATHS = {3, 6, 12, 24}
GROUPS = {"acoes": "acoes_brasil", "acoes_eua": "acoes_eua", "fiis": "fiis", "titulos": "tesouro"}


@dataclass
class Library:
    """O último pacote, relido quando sai outro."""

    root: Path

    def folder(self) -> Path:
        found = current_package(self.root)
        if found is None:
            raise GiiError(
                "ainda não há pacote", "Use gii_atualizar, ou abra o GII e aceite as fontes antes."
            )
        return found

    def table(self, name: str) -> pd.DataFrame:
        path = self.folder() / "dados" / f"{name}.csv"
        if not path.is_file():
            raise GiiError(
                f"este pacote não tem {name}", "O motivo está em 05_contradicoes_e_lacunas.md."
            )
        return pd.read_csv(path)

    def head(self) -> str:
        folder = self.folder()
        return f"Pacote {folder.name}, conhecido até {read_manifest(folder)['conhecido_ate']}.\n\n"


def pages(text: str, part: int, again: str) -> str:
    """Corta em partes de até LIMIT tokens, sem quebrar linha, e diz como pedir a próxima."""
    parts, now, spent = [], [], 0
    for line in text.splitlines():
        cost = estimate_tokens(line + "\n")
        if now and spent + cost > LIMIT - 150:
            parts.append("\n".join(now))
            now, spent = [], 0
        now.append(line)
        spent += cost
    parts.append("\n".join(now))
    if not 1 <= part <= len(parts):
        raise GiiError(f"a parte {part} não existe", f"São {len(parts)} partes.")
    tail = f"\n\n[Parte {part} de {len(parts)}. Continue com {again} parte={part + 1}.]"
    return parts[part - 1] + (tail if part < len(parts) else "")


def as_table(frame: pd.DataFrame) -> str:
    """Tabela em Markdown, com ponto decimal e vazio para o que não existe."""

    def cell(value) -> str:
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            return ""
        if isinstance(value, (float, np.floating)):
            return f"{value:.4g}" if abs(value) < 10_000 else f"{value:.0f}"
        return str(value).replace("|", "/")

    lines = ["|" + "|".join(map(str, frame.columns)) + "|", "|" + "-|" * len(frame.columns)]
    lines += ["|" + "|".join(cell(v) for v in row) + "|" for row in frame.itertuples(index=False)]
    return "\n".join(lines)


# ------------------------------------------------------------------------------ leitura


def summary(lib: Library, name: str = "", part: int = 1) -> str:
    """Nível 1 inteiro, ou um arquivo ou módulo pelo nome."""
    folder = lib.folder()
    if name:
        clean = Path(name).name.removesuffix(".md")
        options = [f"{clean}.md", f"modulos/{clean}.md"]
        options += [f"{n}.md" for n in LEVEL_1 if n.startswith(clean) and clean]
        path = next((folder / o for o in options if (folder / o).is_file()), None)
        if path is None:
            listed = ", ".join(
                [*LEVEL_1, *(m for m in MODULES if (folder / f"modulos/{m}.md").is_file())]
            )
            raise GiiError(f"não há o arquivo {name}", f"Existem: {listed}.")
        return pages(path.read_text("utf-8"), part, f"gii_resumo arquivo={clean}")
    text = "\n\n".join((folder / f"{n}.md").read_text("utf-8") for n in LEVEL_1)
    return pages(text, part, "gii_resumo")


def search(
    lib: Library, text: str = "", block: str = "", extremes: bool = False, news: bool = False
) -> str:
    """Indicadores por palavra, bloco, posição extrema ou novidade."""
    table = lib.table("indicadores")
    words = [w for w in text.lower().split() if w]
    where = (table["id"] + " " + table["nome"] + " " + table["bloco"]).str.lower()
    keep = pd.Series(True, index=table.index)
    for word in words:
        keep &= where.str.contains(word, regex=False)
    if block:
        keep &= table["bloco"].eq(block)
    if extremes:
        keep &= (table["pct"] <= 5) | (table["pct"] >= 95)
    if news:
        keep &= table["bits"].abs() >= 4
    found = table[keep]
    if found.empty:
        blocks = ", ".join(sorted(table["bloco"].unique()))
        return f"{lib.head()}Nada encontrado. Blocos: {blocks}."
    columns = ["id", "nome", "valor", "unidade", "ref", "d3m", "d12m", "pct", "z", "confiabilidade"]
    more = "" if len(found) <= 60 else f"\n\nMostrei 60 de {len(found)}: refine a busca."
    note = "Cite como id.medida, por exemplo br_selic.valor.\n\n"
    return pages(lib.head() + note + as_table(found[columns].head(60)) + more, 1, "gii_buscar")


def series(lib: Library, name: str, since: str = "", transform: str = "nivel") -> str:
    """História mensal de um indicador."""
    table = lib.table("historico_mensal")
    if name not in table:
        raise GiiError(f"não há história de {name}", "Procure o código com gii_buscar.")
    values = pd.Series(
        table[name].to_numpy("float64"), index=pd.to_datetime(table["data"])
    ).dropna()
    if transform == "variacao_12m":
        values = 100 * (values / values.shift(12) - 1) if (values > 0).all() else values.diff(12)
    elif transform == "variacao_mes":
        values = 100 * values.pct_change() if (values > 0).all() else values.diff()
    elif transform != "nivel":
        raise GiiError("transformação desconhecida", "Use nivel, variacao_mes ou variacao_12m.")
    values = values.dropna()
    if since:
        values = values[pd.Timestamp(since) :]
    out = pd.DataFrame({"mes": [f"{d:%Y-%m}" for d in values.index], name: values.to_numpy()})
    kept = out.tail(240)
    note = f"{name}, {transform}, {len(kept)} meses.\n\n"
    return pages(lib.head() + note + as_table(kept), 1, "gii_serie")


def forecasts(lib: Library, goal: str = "") -> str:
    table = lib.table("previsoes")
    if goal:
        table = table[table["alvo"] == goal]
        if table.empty:
            raise GiiError(
                f"não há previsão de {goal}", "Chame gii_previsoes sem alvo para ver a lista."
            )
    columns = [
        "id",
        "un",
        "p10",
        "p50",
        "p90",
        "regua",
        "ganho",
        "acerto80",
        "hist",
        "modelo",
        "conf",
    ]
    text = as_table(table[columns])
    private = read_private(lib.folder(), "alvos.json")["alvos"]
    events = [
        {"id": g["alvo"], "data": g["data_alvo"], "chance_%": 100 * g["prob"], "historia_%": 100 * g["regua"]}
        for g in private if g["tipo"] == "evento" and (not goal or g["alvo"] == goal)
    ]  # fmt: skip
    if events and not goal:
        text += "\n\n" + as_table(pd.DataFrame(events))
    note = "Faixa de 80%: p10 a p90. `sem ganho`: vale a régua. Diga sempre a faixa.\n\n"
    return pages(lib.head() + note + text, 1, "gii_previsoes")


# ------------------------------------------------------------------------------ cenários


def scenarios(lib: Library, chances: dict[str, float] | None = None) -> str:
    """Partição e efeitos. Com as chances da IA, refaz a tabela de retorno (seção 9.8)."""
    folder = lib.folder()
    facts = pd.read_csv(folder / "dados" / "fatos.csv")
    mine = facts[facts["id"].str.startswith("cen_")]
    parts = mine["id"].str.rsplit(".", n=1, expand=True)
    table = pd.DataFrame({"cenario": parts[0], "medida": parts[1], "v": mine["valor"]})
    text = as_table(table.pivot(index="cenario", columns="medida", values="v").reset_index())
    effects = facts[facts["id"].str.startswith("imp_")]
    if len(effects):
        parts = effects["id"].str.rsplit(".", n=1, expand=True)
        table = pd.DataFrame({"classe": parts[0], "c": parts[1], "v": effects["valor"]})
        text += "\n\nRetorno central em 12 meses por cenário do Brasil, em %:\n\n"
        text += as_table(table.pivot(index="classe", columns="c", values="v").reset_index())
    if chances:
        text += "\n\n" + _reweighted(folder, chances)
    return pages(lib.head() + text, 1, "gii_cenarios")


def _reweighted(folder: Path, chances: dict[str, float]) -> str:
    try:
        data = read_private(folder, "impactos.json")
    except OSError:
        return "Este pacote não tem as trajetórias para refazer a tabela."
    names, unknown = data["cenarios"], set(chances) - set(data["cenarios"])
    if unknown:
        raise GiiError(
            f"cenário desconhecido: {', '.join(sorted(unknown))}", f"Use: {', '.join(names)}."
        )
    weight = np.array([float(chances.get(n, 0.0)) for n in names])
    if (weight < 0).any() or not 0.98 <= weight.sum() <= 1.02:
        raise GiiError(
            "as chances precisam somar 1", "Dê um número de 0 a 1 para cada um dos cinco cenários."
        )
    rows = []
    for asset, cells in data["quantis"].items():
        values, sizes = [], []
        for name, w in zip(names, weight, strict=True):
            if cells.get(name) and w > 0:
                values += cells[name]
                sizes += [w / len(cells[name])] * len(cells[name])
        if not values:
            continue
        order = np.argsort(values, kind="stable")
        steps = np.cumsum(np.array(sizes)[order]) / np.sum(sizes)
        found = np.array(values)[order]
        rows.append({"classe": asset, **{
            f"p{q}": float(found[min(np.searchsorted(steps, q / 100), len(found) - 1)]) for q in (10, 50, 90)
        }})  # fmt: skip
    note = "Com as suas chances, o retorno em 12 meses fica assim, em %:\n\n"
    return note + as_table(pd.DataFrame(rows))


def what_if(lib: Library, shock: str = "", scale: float = 1.0) -> str:
    """Um dos choques prontos. `scale` 0.5 é metade do tamanho: o modelo é proporcional."""
    table = lib.table("e_se")
    known = list(dict.fromkeys(table["choque"]))
    if not shock:
        return f"{lib.head()}Choques prontos: {', '.join(known)}. Peça um deles com gii_e_se choque=..."
    if shock not in known:
        raise GiiError(f"não há o choque {shock}", f"Use um destes: {', '.join(known)}.")
    if not -5 <= scale <= 5:
        raise GiiError("tamanho fora do limite", "Use de -5 a 5. 1 é o tamanho pronto.")
    mine = table[table["choque"] == shock]
    wide = (scale * mine.set_index(["variavel", "meses"])["efeito"]).unstack("meses")
    units = mine.drop_duplicates("variavel").set_index("variavel")["unidade"]
    out = wide.rename(columns=lambda m: f"{m} meses").reset_index()
    out.insert(1, "unidade", out["variavel"].map(units))
    note = (
        f"Choque {shock}, tamanho {scale:g} vez(es). Diferença em relação à trajetória sem ele. É o que "
        "costuma acompanhar o choque, e não a prova de uma causa.\n\n"
    )
    return pages(lib.head() + note + as_table(out), 1, "gii_e_se")


# ------------------------------------------------------------------- ativos e estratégias


def assets(
    lib: Library,
    kind: str,
    order: str = "",
    rising: bool = False,
    count: int = 20,
    sector: str = "",
) -> str:
    if kind not in GROUPS:
        raise GiiError(f"tipo desconhecido: {kind}", f"Use: {', '.join(GROUPS)}.")
    table = lib.table(GROUPS[kind])
    if sector and "setor" in table:
        table = table[table["setor"].fillna("").str.contains(sector, case=False, regex=False)]
    order = order or ("volume_mi" if "volume_mi" in table else table.columns[2])
    if order not in table:
        names = [c for c in table.columns if not c.startswith("pct_")]
        raise GiiError(f"não há a medida {order}", f"Existem: {', '.join(names)}.")
    table = table.sort_values(order, ascending=rising, kind="stable").head(min(max(count, 1), 50))
    shown = [c for c in table.columns if not c.startswith("pct_")]
    first = [c for c in ("papel", "id", "empresa", "setor", order) if c in shown]
    shown = list(dict.fromkeys([*first, *shown]))[:14]
    note = f"{kind}, por {order}. Lista para estudar, e não recomendação.\n\n"
    return pages(lib.head() + note + as_table(table[shown]), 1, "gii_ativos")


def card(lib: Library, ticker: str) -> str:
    """Tudo o que o pacote sabe de um papel."""
    ticker = ticker.strip().upper()
    for name in ("acoes_brasil", "acoes_eua", "fiis"):
        try:
            table = lib.table(name)
        except GiiError:
            continue
        mine = table[table["papel"] == ticker]
        if mine.empty:
            continue
        row = mine.iloc[0]
        lines = [f"{ticker}, em dados/{name}.csv. Posição: 0 a 100 no universo."]
        for column in [c for c in table.columns if not c.startswith("pct_") and c != "papel"]:
            value = row[column]
            if isinstance(value, float) and not math.isfinite(value):
                continue
            text = f"{value:.4g}" if isinstance(value, (float, np.floating)) else str(value)
            place = row.get(f"pct_{column}")
            lines.append(
                f"- {column}: {text}" + (f" (posição {place:.0f})" if pd.notna(place) else "")
            )
        lines += _where_listed(lib, ticker)
        return pages(lib.head() + "\n".join(lines), 1, "gii_ficha")
    raise GiiError(
        f"{ticker} não está no universo do pacote",
        "Só entram papéis com volume e 12 meses de história.",
    )


def _where_listed(lib: Library, ticker: str) -> list[str]:
    found = []
    for name in ("candidatos", "candidatos_eua"):
        try:
            table = lib.table(name)
        except GiiError:
            continue
        for r in table[table["papel"] == ticker].itertuples():
            found.append(
                f"- {r.estrategia}: {getattr(r, 'lado', 'topo')}, {r.ordem}º lugar, nota {r.nota}"
            )
    return ["", "Nas listas das estratégias:", *found] if found else []


def strategy(lib: Library, name: str = "") -> str:
    table = lib.table("estrategias")
    if not name:
        columns = ["id", "nome", "nota", "real", "lt", "excesso", "queda", "vence", "hoje"]
        return pages(lib.head() + as_table(table[columns]), 1, "gii_estrategia")
    mine = table[table["id"] == name.lower()]
    if mine.empty:
        raise GiiError(f"não há a estratégia {name}", "Use de e01 a e36.")
    row = mine.iloc[0]
    lines = [f"- {c}: {row[c]:.4g}" if isinstance(row[c], (float, np.floating)) else f"- {c}: {row[c]}"
             for c in table.columns if pd.notna(row[c])]  # fmt: skip
    try:
        listed = lib.table("candidatos")
        listed = listed[listed["estrategia"] == row["id"]]
        for side in ("topo", "base"):
            names = [
                f"{r.papel} ({r.nota:.0f})" for r in listed[listed["lado"] == side].itertuples()
            ]
            if names:
                lines.append(f"- {side}: {', '.join(names)}")
    except GiiError:
        pass
    return pages(lib.head() + "\n".join(lines), 1, "gii_estrategia")


# ------------------------------------------------------------------------------- escrita


def answer(state: State, text: str) -> str:
    """Confere o bloco técnico e registra as previsões da IA."""
    if "```" not in text:
        text = f"```json\n{text.strip()}\n```"
    result = receive(state, text, "servidor local")
    out = result.summary()
    if correction := result.correction():
        out += f"\n\nCorrija e mande de novo:\n\n{correction}"
    return out
