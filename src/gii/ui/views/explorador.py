"""Tela Explorador: uma série, a viagem no tempo, as versões de um período e a origem."""

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from gii.core.text import number
from gii.data.asof import (
    asof_series,
    captures_stamp,
    current_row,
    first_known,
    list_revised,
    list_series,
    list_vintages,
    list_warnings,
)
from gii.data.db import database_path, from_db, open_db
from gii.sources.registry import find_source
from gii.ui.components import (
    Context,
    empty_state,
    explain_box,
    kpi_card,
    open_context,
    run_view,
    time_travel_bar,
    trace_panel,
)
from gii.ui.theme import PALETTES, current_theme, plotly_template
from gii.ui.updater import start_command
from gii.validation.registry import reserved_period_opened

FAVORITE = "bcb_sgs:432"
WARNINGS = {
    "periodo_ausente": "Período que sumiu",
    "salto": "Salto fora do padrão",
    "duplicado": "Valor repetido",
    "lista_vazia": "Lista vazia",
}


@st.cache_data(max_entries=50, show_spinner=False)
def read_series(path: str, series_id: str, known_at: datetime, stamp: str) -> pd.DataFrame:
    """`stamp` muda quando o banco lê algo novo, e o cache se refaz."""
    with open_db(Path(path)) as con:
        return asof_series(con, series_id, known_at)


def show_missing_database(context: Context) -> None:
    empty_state(
        "O banco ainda não foi montado.",
        "Ele é feito a partir das capturas que já estão guardadas. Leva um ou dois minutos.",
    )
    if st.button("Montar o banco agora", icon=":material/database:"):
        with st.spinner("Lendo as capturas guardadas."):
            code = start_command(context.root, "rebuild").wait()
        if code == 0:
            st.rerun()
        st.error("O banco não foi montado por inteiro. Veja Ajuda e auditoria.")


def draw(known: pd.DataFrame, today: pd.DataFrame | None, unit: str) -> None:
    import plotly.graph_objects as go

    theme = current_theme()
    figure = go.Figure()
    if today is not None:
        figure.add_scatter(
            x=today["valid_start"],
            y=today["value"],
            name="O que se sabe hoje",
            line={"color": PALETTES[theme]["alert"], "dash": "dot"},
        )
    figure.add_scatter(
        x=known["valid_start"],
        y=known["value"],
        name="O que o GII sabia na data",
        line={"color": PALETTES[theme]["accent"]},
        mode="lines+markers" if len(known) < 60 else "lines",
    )
    figure.update_layout(
        template=plotly_template(theme),
        separators=",.",
        yaxis_title=unit,
        margin={"l": 10, "r": 10, "t": 30, "b": 10},
        legend={"orientation": "h", "y": 1.1},
        showlegend=today is not None,
    )
    figure.update_xaxes(tickformat="%d/%m/%Y")
    st.plotly_chart(figure, theme=None)


def show_vintages(context: Context, series_id: str, known: pd.DataFrame) -> None:
    st.header("Versões de um período")
    first, last = known["valid_start"].iloc[0].date(), known["valid_end"].iloc[-1].date()
    chosen = st.date_input(
        "Uma data dentro do período",
        value=known["valid_start"].iloc[-1].date(),
        min_value=first,
        max_value=last,
        format="DD/MM/YYYY",
        key=f"periodo_{series_id}",
    )
    day = pd.Timestamp(chosen)
    inside = known[(known["valid_start"] <= day) & (known["valid_end"] >= day)]
    if inside.empty:
        st.caption("A fonte não traz valor para essa data. Pode ser fim de semana ou feriado.")
        return
    start, end = inside["valid_start"].iloc[-1].date(), inside["valid_end"].iloc[-1].date()
    with open_db(database_path(context.root)) as con:
        versions = list_vintages(con, series_id, start, end)
    period = f"{start:%d/%m/%Y}" if start == end else f"{start:%d/%m/%Y} a {end:%d/%m/%Y}"
    st.caption(f"Período de {period}: {len(versions)} versão(ões), até hoje.")
    st.dataframe(
        [
            {
                "Conhecido em": context.when(from_db(row.available_at.to_pydatetime())),
                "Valor": number(row.value, context.config.app.interface.casas_decimais),
                "Captura": row.capture_id,
            }
            for row in versions.itertuples()
        ],
        hide_index=True,
    )


def render() -> None:
    st.title("Explorador")
    st.markdown("Escolha uma série e veja o que o GII sabia dela em cada data.")
    show_content(open_context())
    explain_box(
        "Os valores de uma série, como o GII os conhecia na data escolhida.",
        "Para cada período, vale a última versão capturada até a data. O valor atual é o do "
        "último período que já começou.",
        "Capturas guardadas em dados/brutos/, lidas para o banco local.",
        "O GII só conhece o que capturou. Antes da primeira captura não há resposta, mesmo que "
        "o número já fosse público. Séries do NEFIN não aparecem aqui até o teste da fase 2.",
    )


def show_content(context: Context) -> None:
    path = database_path(context.root)
    if not path.exists():
        show_missing_database(context)
        return
    with open_db(path) as con:
        catalog, stamp = list_series(con), captures_stamp(con)
    if not reserved_period_opened(context.state):  # ver o gráfico já seria olhar o resultado
        catalog = catalog[catalog["source_id"] != "nefin_factors"]
    if catalog.empty:
        empty_state(
            "Nenhuma série para mostrar.",
            "Aceite os termos do Banco Central ou do Tesouro e clique em Atualizar agora.",
        )
        return

    names = {source.id: source for source in context.config.sources.fontes}
    source_ids = [i for i in names if i in set(catalog["source_id"])]
    left, right = st.columns([2, 3])
    source_id = left.selectbox("Fonte", source_ids, format_func=lambda i: names[i].nome)
    options = catalog[catalog["source_id"] == source_id].set_index("series_id")
    ids = list(options.index)
    series_id = right.selectbox(
        "Série",
        ids,
        index=ids.index(FAVORITE) if FAVORITE in ids else 0,
        format_func=options["name"].get,
        help="Digite para procurar.",
    )
    chosen = options.loc[series_id]
    known_at = time_travel_bar(context)

    known = read_series(str(path), series_id, known_at, stamp)
    with open_db(path) as con:
        since = first_known(con, series_id)
        revised = list_revised(con, series_id, known_at)
        warnings = list_warnings(con, series_id, known_at)
    if known.empty:
        empty_state(
            "O GII ainda não capturava esta série.",
            f"A primeira captura foi em {context.when(since)}. Escolha uma data a partir dela.",
        )
    else:
        show_series(context, series_id, chosen, known, known_at, stamp)
        if not revised.empty:
            st.header("Números revisados")
            places = context.config.app.interface.casas_decimais
            st.dataframe(
                [
                    {
                        "Período": f"{row.valid_start:%d/%m/%Y}",
                        "Versões": row.versions,
                        "Primeiro valor": number(row.first_value, places),
                        "Último valor": number(row.last_value, places),
                    }
                    for row in revised.head(200).itertuples()
                ],
                hide_index=True,
            )
        if not warnings.empty:
            st.header("Avisos de qualidade")
            for row in warnings.head(20).itertuples():
                when = context.when(from_db(row.captured_at.to_pydatetime()))
                st.markdown(f":material/warning: **{WARNINGS.get(row.kind, row.kind)}**, {when}")
                st.text(row.detail)
        show_vintages(context, series_id, known)
        show_origin(context, source_id, known, known_at)


def show_series(context, series_id, chosen, known, known_at, stamp) -> None:
    places = context.config.app.interface.casas_decimais
    path = str(database_path(context.root))
    today = read_series(path, series_id, datetime.max.replace(tzinfo=known_at.tzinfo), stamp)
    columns = ["valid_start", "valid_end", "value"]
    same = known[columns].equals(today[columns])
    row = current_row(known, known_at)
    left, middle, right = st.columns(3)
    with left:
        value = number(row["value"], places) if row is not None else "sem dado"
        kpi_card("Valor na data", value, ajuda=chosen["unit"])
    with middle:
        kpi_card("Período", f"{row['valid_start']:%d/%m/%Y}" if row is not None else "sem dado")
    with right:
        kpi_card("Valores conhecidos", f"{len(known):,}".replace(",", "."))
    st.caption(f"{chosen['name']}. Unidade: {chosen['unit']}.")
    if series_id.startswith("bcb_sgs:"):
        code = int(series_id.partition(":")[2])
        source = find_source(context.config.sources, "bcb_sgs")
        if not all(s.conferido for s in source.series if s.codigo == code):
            st.caption("Nome e unidade ainda não conferidos na página oficial da série.")
    draw(known, None if same else today, chosen["unit"])
    if not same:
        st.caption("A linha pontilhada mostra o que se sabe hoje.")
    with st.expander("Ver a tabela"):
        table = known[columns].sort_values("valid_start", ascending=False)
        st.dataframe(
            table.rename(columns={"valid_start": "Início", "valid_end": "Fim", "value": "Valor"}),
            hide_index=True,
            column_config={
                "Início": st.column_config.DateColumn(format="DD/MM/YYYY"),
                "Fim": st.column_config.DateColumn(format="DD/MM/YYYY"),
            },
        )


def show_origin(context, source_id, known, known_at) -> None:
    st.header("Origem")
    source = find_source(context.config.sources, source_id)
    row = current_row(known, known_at)
    if row is not None and st.toggle("Ver de onde veio o valor mostrado", key="ver_origem"):
        trace_panel(context, source, row["capture_id"])
    else:
        st.caption(source.atribuicao)


run_view("Explorador", render)
