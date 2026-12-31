"""Tela Boletins: lista, leitura fiel e comparação entre dois. Não consulta o banco."""

from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components

from gii.report.bulletin import FILES, NO_DATA, Published, list_published
from gii.report.health import lost_weeks
from gii.report.weeks import week_name
from gii.ui.components import (
    Context,
    dossier_panel,
    empty_state,
    explain_box,
    open_context,
    run_view,
    status_badge,
)


def render() -> None:
    st.title("Boletins")
    st.markdown("O resumo de cada semana, como foi publicado. Boletim publicado não muda.")
    show_content(open_context())
    explain_box(
        "Um resumo dos indicadores no fim de cada semana encerrada.",
        "Cada número é o que o GII sabia no último instante do domingo, em São Paulo. A variação "
        "compara com o que ele sabia no domingo anterior.",
        "Os arquivos guardados em resultados/boletins/. Esta tela não consulta o banco.",
        "O boletim sai na primeira atualização depois do fim da semana. Ele não recomenda compra "
        "ou venda nem explica por que um número mudou.",
    )


def show_content(context: Context) -> None:
    dossier_panel(context, "boletins")
    lost = lost_weeks(context.state.read("tentativas"), context.clock.now())
    if lost:
        names = ", ".join(week_name(week) for week in lost[-10:])
        st.warning(
            f"Semanas perdidas, sem nenhuma verificação: {names}.", icon=":material/warning:"
        )
    published = list_published(context.root)
    if not published:
        empty_state(
            "Nenhum boletim publicado até agora.",
            "O primeiro sai na primeira atualização depois do domingo que encerra a semana.",
        )
        return
    reading, comparing = st.tabs(["Ler", "Comparar dois"])
    with reading:
        read_one(context, published)
    with comparing:
        compare_two(published)


def read_one(context: Context, published: list[Published]) -> None:
    names = {p.name: p for p in published}
    chosen = names[st.selectbox("Boletim", list(names), key="boletim")]
    if chosen.intact:
        status_badge("concluido", "Igual ao publicado")
    else:
        status_badge("erro", "Alterado depois de publicado, ou incompleto")
        st.error(
            "Os arquivos não conferem com o código SHA-256 da publicação. Não confie neste "
            "conteúdo: recupere a pasta do backup.",
            icon=":material/error:",
        )
    if not chosen.manifest:
        return
    generated = datetime.fromisoformat(chosen.manifest["gerado_em"])
    st.caption(
        f"Gerado em {context.when(generated)}, versão {chosen.manifest['code_version']}, "
        f"a partir de {len(chosen.manifest['capturas'])} captura(s)."
    )
    for name, column in zip(FILES, st.columns(2), strict=True):
        path = chosen.folder / name
        if path.is_file():
            column.download_button(
                f"Baixar {name.rpartition('.')[2].upper()}",
                path.read_bytes(),
                file_name=f"GII_{chosen.name}.{name.rpartition('.')[2]}",
                icon=":material/download:",
                key=f"baixar_{name}",
            )
    page = chosen.folder / FILES[0]
    if page.is_file():
        components.html(page.read_text("utf-8"), height=900, scrolling=True)


def compare_two(published: list[Published]) -> None:
    readable = {p.name: p for p in published if p.manifest}
    if len(readable) < 2:
        empty_state("Ainda não há dois boletins para comparar.", "Volte na próxima semana.")
        return
    names = list(readable)
    left, right = st.columns(2)
    newer = left.selectbox("Um", names, index=0, key="comparar_um")
    older = right.selectbox("Outro", names, index=1, key="comparar_outro")
    tables = [
        {i["key"]: i for i in readable[name].manifest["indicadores"]} for name in (newer, older)
    ]
    keys = list(dict.fromkeys([*tables[0], *tables[1]]))

    def cell(table: dict, key: str) -> str:
        item = table.get(key)
        if item is None:
            return "não consta"
        return item["text"] if item["text"] == NO_DATA else f"{item['text']} ({item['period']})"

    st.dataframe(
        [
            {
                "Indicador": (tables[0].get(key) or tables[1][key])["label"],
                "Unidade": (tables[0].get(key) or tables[1][key])["unit"],
                newer: cell(tables[0], key),
                f"{older} " if older == newer else older: cell(tables[1], key),
            }
            for key in keys
        ],
        hide_index=True,
    )
    st.caption("O título do Tesouro e o ano do Focus podem mudar de um boletim para outro.")


run_view("Boletins", render)
