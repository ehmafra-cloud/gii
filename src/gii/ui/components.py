"""Componentes comuns das telas (seção 7.2)."""

import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import streamlit as st

from gii.core.clock import Clock, to_local
from gii.core.config import Config, EnvSettings, load_config, load_env
from gii.core.errors import ConfigError, GiiError
from gii.core.logs import log_event, start_logging
from gii.core.paths import project_root
from gii.core.redact import redact
from gii.data.backup import used_bytes
from gii.data.db import BUSY_MESSAGE, DatabaseBusy
from gii.data.state import State
from gii.report.health import build_alerts

Status = Literal["pendente", "concluido", "atencao", "erro", "informacao"]

_STATUS = {
    "pendente": ("Pendente", ":material/schedule:", "orange"),
    "concluido": ("Concluído", ":material/check_circle:", "green"),
    "atencao": ("Atenção", ":material/warning:", "orange"),
    "erro": ("Erro", ":material/error:", "red"),
    "informacao": ("Informação", ":material/info:", "blue"),
}


@dataclass(frozen=True)
class Context:
    root: Path
    config: Config
    env: EnvSettings
    state: State
    clock: Clock

    def when(self, instant: datetime | None) -> str:
        """Data e hora no fuso escolhido em configs/app.yaml."""
        if instant is None:
            return "nunca"
        zone = ZoneInfo(self.config.app.interface.fuso)
        return f"{to_local(instant, zone):%d/%m/%Y %H:%M}"


def open_context() -> Context:
    """O que as telas usam: configuração, chaves e registros."""
    root, clock = project_root(), Clock()
    env = load_env(root)
    session = start_logging(root, "interface", clock, env.secrets)
    state = State(root, clock, session.run_id, env.secrets)
    return Context(root, load_config(root), env, state, clock)


def status_badge(estado: Status, texto: str = "") -> None:
    """Estado com ícone e texto, nunca só cor."""
    label, icon, color = _STATUS[estado]
    st.badge(texto or label, icon=icon, color=color)


def empty_state(mensagem: str, acao: str) -> None:
    """Tela ou seção vazia, com a próxima ação."""
    with st.container(border=True):
        st.markdown(f":material/inbox: {mensagem}")
        st.caption(acao)


def error_box(erro: Exception, secrets: tuple[str, ...] = ()) -> None:
    """Mensagem amigável, detalhes e texto para copiar. Nunca mostra chave."""
    if isinstance(erro, DatabaseBusy):
        message, hint = BUSY_MESSAGE, "Recarregue a página (F5) daqui a pouco."
    elif isinstance(erro, GiiError):
        message, hint = str(erro), erro.hint
    else:
        message = "Algo deu errado nesta tela. O erro foi registrado no log."
        hint = "Abra Saúde e gere um diagnóstico."
    st.error(redact(message, secrets), icon=":material/error:")
    if hint:
        st.markdown(f"**O que fazer:** {redact(hint, secrets)}")
    details = redact("".join(traceback.format_exception(erro)), secrets)
    with st.expander("Ver detalhes"):
        st.caption("Copiar diagnóstico: use o botão no canto do quadro.")
        st.code(details, language="text", wrap_lines=True)


@st.cache_data(ttl=60, show_spinner=False)
def disk_usage(root: str) -> int:
    """Espaço usado pelo GII, recontado no máximo a cada minuto."""
    return used_bytes(Path(root))


def alert_banner() -> None:
    """Faixa de avisos no topo de todas as telas."""
    try:
        context = open_context()
    except ConfigError as exc:
        st.warning(f"Avisos indisponíveis. {exc}", icon=":material/warning:")
        return
    now = context.clock.now()
    used = disk_usage(str(context.root))
    alerts = build_alerts(context.config, context.env, context.state, used, now)
    if alerts:
        lines = "\n".join(f"- {text}" for text in alerts)
        st.warning(f"**Precisa da sua atenção**\n{lines}", icon=":material/warning:")


def run_view(nome: str, desenhar: Callable[[], None]) -> None:
    """Desenha uma tela. Qualquer erro vai para o log e aparece com explicação (regra R4)."""
    secrets: tuple[str, ...] = ()
    try:
        root = project_root()
        start_logging(root, "interface", Clock())
        secrets = load_env(root).secrets
        start_logging(root, "interface", Clock(), secrets)
        alert_banner()
        desenhar()
    except Exception as exc:
        # Erro de configuração se repete a cada clique: uma linha por mensagem em cada sessão.
        key = f"erro:{nome}:{exc}"
        if not (isinstance(exc, ConfigError) and st.session_state.get("ultimo_erro") == key):
            log_event(logging.ERROR, f"falha na tela {nome}", exc)
        st.session_state["ultimo_erro"] = key
        error_box(exc, secrets)
