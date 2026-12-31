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


def dossier_panel(context: Context, key: str, valuation=None) -> None:
    """Botão do dossiê, igual em Boletins e em Carteira. `valuation`: a que a tela já calculou."""
    from gii.report.dossier import REMINDER, build_dossier

    with st.expander("Gerar um dossiê para levar a uma IA", icon=":material/description:"):
        st.markdown(
            "Um texto com os indicadores, a carteira em percentuais e as lacunas. O GII não envia "
            "nada: você abre, lê e cola onde quiser."
        )
        question = st.text_area("Sua pergunta (opcional)", key=f"pergunta_{key}")
        values = st.checkbox(
            "Incluir o valor em reais, só do total, por classe e por moeda", key=f"valores_{key}"
        )
        if st.button("Gerar dossiê", icon=":material/description:", key=f"dossie_{key}"):
            path = build_dossier(
                context.state,
                context.config,
                context.env,
                with_values=values,
                question=question,
                valuation=valuation,
            )
            st.session_state[f"arquivo_{key}"] = str(path)
        saved = st.session_state.get(f"arquivo_{key}")
        if saved and Path(saved).is_file():
            text = Path(saved).read_text("utf-8")
            st.success(f"Gravado em resultados/dossies/{Path(saved).name}")
            st.warning(REMINDER, icon=":material/warning:")
            st.download_button(
                "Baixar o dossiê", text, Path(saved).name, "text/markdown", key=f"baixar_{key}"
            )
            st.code(text, language="markdown", wrap_lines=True, height=400)


def kpi_grid() -> list:
    """Quatro lugares, dois por linha: em quatro colunas, os valores saem cortados."""
    return [*st.columns(2), *st.columns(2)]


def line_figure(series: dict, unit: str, height: int = 340, dates: str = "%m/%Y"):
    """Gráfico de linhas no tema da tela. series: nome -> pd.Series."""
    import plotly.graph_objects as go

    from gii.ui.theme import current_theme, plotly_template

    figure = go.Figure()
    for name, values in series.items():
        figure.add_scatter(x=values.index, y=values, name=name, mode="lines")
    figure.update_layout(
        template=plotly_template(current_theme()),
        separators=",.",
        yaxis_title=unit,
        height=height,
        margin={"l": 10, "r": 10, "t": 30, "b": 10},
        legend={"orientation": "h", "y": 1.12},
        showlegend=len(series) > 1,
    )
    if dates:
        figure.update_xaxes(tickformat=dates)
    return figure


def series_points(con, series_id: str, known_at: datetime):
    """Série conhecida em `known_at`, com a data de início do período como índice."""
    import pandas as pd

    from gii.data.asof import asof_series

    data = asof_series(con, series_id, known_at)
    data = data[data["valid_start"] <= pd.Timestamp(to_local(known_at).date())]
    return pd.Series(data["value"].to_numpy(), index=pd.DatetimeIndex(data["valid_start"]))


def database_or_notice(context: Context, source_ids: list[str]) -> Path | None:
    """Caminho do banco, ou uma explicação do que falta para a tela ter dados."""
    from gii.data.db import database_path
    from gii.sources.registry import find_source

    path = database_path(context.root)
    names = " e ".join(find_source(context.config.sources, s).nome for s in source_ids)
    if not path.exists():
        empty_state(
            "O banco ainda não existe.",
            f"Aceite os termos ({names}) e clique em Atualizar agora, em Saúde dos dados.",
        )
        return None
    return path


def missing_data(context: Context, source_id: str) -> None:
    from gii.sources.registry import find_source

    source = find_source(context.config.sources, source_id)
    empty_state(
        f"Sem dados de {source.nome} nesta data.",
        "Leia e responda os termos em Fontes e termos e clique em Atualizar agora, em Saúde dos "
        "dados. O histórico só é conhecido a partir da primeira captura.",
    )


def credit(context: Context, *source_ids: str) -> None:
    from gii.sources.registry import find_source

    credits = [find_source(context.config.sources, s).atribuicao for s in source_ids]
    st.caption(". ".join(dict.fromkeys(credits)))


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
