"""Componentes comuns das telas (seção 7.2)."""

import json
import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import streamlit as st

from gii.core.clock import Clock, to_local
from gii.core.config import ActiveSource, Config, EnvSettings, load_config, load_env
from gii.core.errors import ConfigError, GiiError
from gii.core.logs import log_event, start_logging
from gii.core.paths import project_root
from gii.core.redact import redact
from gii.data.backup import used_bytes
from gii.data.db import BUSY_MESSAGE, DatabaseBusy
from gii.data.state import State
from gii.data.vault import find_capture, read_capture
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


def time_travel_bar(context: Context) -> datetime:
    """Escolha de "o que o GII sabia em". Hoje vale até agora; outro dia, até o fim dele."""
    zone = ZoneInfo(context.config.app.interface.fuso)
    now = context.clock.now()
    today = to_local(now, zone).date()
    chosen = st.date_input(
        "O que o GII sabia em",
        value=today,
        min_value=date(2000, 1, 1),
        max_value=today,
        format="DD/MM/YYYY",
        help="O histórico só é conhecido a partir do dia da primeira captura.",
        key="sabia_em",
    )
    end = datetime.combine(chosen + timedelta(days=1), time.min, zone) - timedelta(microseconds=1)
    return min(end.astimezone(UTC), now)


def trace_panel(context: Context, source: ActiveSource, capture_id: str) -> None:
    """De onde veio um dado: fonte, captura, código SHA-256 e o arquivo original."""
    sidecar = find_capture(context.root, capture_id)
    meta = json.loads(sidecar.read_text("utf-8"))
    captured = context.when(datetime.fromisoformat(meta["captured_at"]))
    st.markdown(
        f"**Recurso:** `{meta['resource']}`\n\n**Capturado em:** {captured}\n\n"
        f"**Tamanho:** {meta['bytes'] / 1024:.1f} KB\n\n**SHA-256:** `{meta['sha256']}`\n\n"
        "**Publicado em:** a fonte não informa nesta captura"
    )
    st.caption(source.atribuicao)
    extension = meta["file"].removesuffix(".gz").rpartition(".")[2]
    st.download_button(
        "Baixar o bruto",
        lambda: read_capture(sidecar)[1],  # só abre o arquivo, que pode ser grande, ao clicar
        file_name=f"{source.id}_{meta['resource']}.{extension}",
        icon=":material/download:",
        key=f"bruto_{capture_id}",
    )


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
        hint = "Abra Ajuda e auditoria e gere um diagnóstico."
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
