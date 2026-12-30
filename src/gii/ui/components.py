"""Componentes comuns das telas (seção 7.2).

`trace_panel` e `time_travel_bar` entram nas etapas que criam os dados que eles mostram.
"""

import logging
import traceback
from collections.abc import Callable
from typing import Literal

import streamlit as st

from gii.core.clock import Clock
from gii.core.config import load_env
from gii.core.errors import ConfigError, GiiError
from gii.core.logs import log_event, start_logging
from gii.core.paths import project_root
from gii.core.redact import redact

Status = Literal["pendente", "concluido", "atencao", "erro", "informacao"]

_STATUS = {
    "pendente": ("Pendente", ":material/schedule:", "orange"),
    "concluido": ("Concluído", ":material/check_circle:", "green"),
    "atencao": ("Atenção", ":material/warning:", "orange"),
    "erro": ("Erro", ":material/error:", "red"),
    "informacao": ("Informação", ":material/info:", "blue"),
}


def kpi_card(titulo: str, valor: str, variacao: str | None = None, ajuda: str = "") -> None:
    """Indicador com explicação curta."""
    st.metric(titulo, valor, delta=variacao, help=ajuda or None, border=True)


def status_badge(estado: Status, texto: str = "") -> None:
    """Estado com ícone e texto, nunca só cor."""
    label, icon, color = _STATUS[estado]
    st.badge(texto or label, icon=icon, color=color)


def explain_box(o_que: str, metodo: str, dados: str, limites: str) -> None:
    """Obrigatório em toda tela."""
    with st.expander("Como isto foi calculado", icon=":material/help:"):
        st.markdown(
            f"**O que é:** {o_que}\n\n**Método:** {metodo}\n\n"
            f"**Dados:** {dados}\n\n**Limites:** {limites}"
        )


def empty_state(mensagem: str, acao: str) -> None:
    """Tela ou seção vazia, com a próxima ação."""
    with st.container(border=True):
        st.markdown(f":material/inbox: {mensagem}")
        st.caption(acao)


def error_box(erro: Exception, secrets: tuple[str, ...] = ()) -> None:
    """Mensagem amigável, detalhes e texto para copiar. Nunca mostra chave."""
    if isinstance(erro, GiiError):
        message, hint = str(erro), erro.hint
    else:
        message = "Algo deu errado nesta tela. O erro foi registrado no log."
        hint = "Abra Ajuda e auditoria e gere um diagnóstico."
    st.error(redact(message, secrets), icon=":material/error:")
    if hint:
        st.markdown(f"**O que fazer:** {redact(hint, secrets)}")
    details = redact("".join(traceback.format_exception(erro)), secrets)
    with st.expander("Ver detalhes"):
        st.caption("Copiar diagnóstico: use o botão no canto do quadro.")
        st.code(details, language="text", wrap_lines=True)


def run_view(nome: str, desenhar: Callable[[], None]) -> None:
    """Desenha uma tela. Qualquer erro vai para o log e aparece com explicação (regra R4)."""
    secrets: tuple[str, ...] = ()
    try:
        root = project_root()
        start_logging(root, "interface", Clock())
        secrets = load_env(root).secrets
        start_logging(root, "interface", Clock(), secrets)
        desenhar()
    except Exception as exc:
        # Erro de configuração se repete a cada clique: uma linha por mensagem em cada sessão.
        key = f"erro:{nome}:{exc}"
        if not (isinstance(exc, ConfigError) and st.session_state.get("ultimo_erro") == key):
            log_event(logging.ERROR, f"falha na tela {nome}", exc)
        st.session_state["ultimo_erro"] = key
        error_box(exc, secrets)
