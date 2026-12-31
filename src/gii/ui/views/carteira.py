"""Tela Carteira: valor, concentração, risco, simulação de aporte e envio do arquivo.

Preços consultados na hora e lidos dos seus arquivos ficam só na memória.
"""

from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from gii.calc.exposure import effective_number, hhi, values_by, weights
from gii.calc.risk import after_last_break, correlations, measure
from gii.core.clock import to_local
from gii.core.errors import GiiError
from gii.core.text import fixed, number, signed
from gii.data.db import database_path, open_db
from gii.portfolio.loader import (
    CLASSES,
    COLUMNS,
    EXAMPLE,
    PortfolioError,
    Position,
    Version,
    build_csv,
    list_versions,
    parse_portfolio,
    read_version,
    save_version,
    to_rows,
    version_on,
)
from gii.portfolio.simulate import simulate
from gii.portfolio.valuation import Valuation, value_portfolio
from gii.sources.http import new_client
from gii.sources.price_files import History, PriceFiles, find_files, load_history, price_folders
from gii.sources.quotes import Quotes, fetch_quotes
from gii.sources.registry import find_source
from gii.sources.terms import SourceStatus, current_acks, source_status
from gii.ui.components import (
    Context,
    dossier_panel,
    empty_state,
    error_box,
    explain_box,
    kpi_card,
    open_context,
    run_view,
    status_badge,
    time_travel_bar,
)
from gii.ui.theme import current_theme, plotly_template

LIVE = "brapi_lista"
QUOTES_LAST = timedelta(minutes=15)
YEARS = 5
NOT_ENOUGH = "histórico insuficiente"


def percent(share: float) -> str:
    return f"{fixed(share * 100, 1)}%"


def render() -> None:
    context = open_context()
    st.title("Carteira")
    st.markdown("Quanto você tem, onde está concentrado e o que muda com um aporte.")
    if message := st.session_state.pop("carteira_gravada", None):
        st.success(message, icon=":material/check_circle:")
    known_at = time_travel_bar(context)
    day = to_local(known_at).date()
    is_today = day == to_local(context.clock.now()).date()
    version = version_on(context.root, day)
    files = find_files(price_folders(context.config, context.env))

    summary, risk, simulation, prices, editing = st.tabs(
        ["Resumo", "Risco e histórico", "Simular aporte", "Arquivos de preço", "Editar ou enviar"]
    )
    with prices:
        show_files(context, files)
    with editing:
        edit(context, version)
    if version is None:
        for tab in (summary, risk, simulation):
            with tab:
                empty_state(
                    "Nenhuma carteira válida nesta data.",
                    "Abra a aba Editar ou enviar e preencha a tabela.",
                )
    else:
        positions = read_version(version)
        listed = {p.instrument_id for p in positions if p.instrument_id}
        with summary:
            quotes = live_quotes(context, positions) if is_today else None
            history = read_files(files, listed)
            valuation = evaluate(context, positions, known_at, history, quotes)
            if valuation:
                show_summary(context, version, valuation, quotes)
                dossier_panel(context, "carteira", valuation if is_today else None)
        with risk:
            show_risk(context, history, day)
        with simulation:
            if valuation:
                show_simulation(valuation)

    explain_box(
        "O valor da sua carteira em reais e como ele se divide.",
        "Cada posição usa a primeira opção que servir: o saldo em caixa; o valor que você "
        "informou; o preço de venda do Tesouro; o último preço da B3 consultado agora; o último "
        "fechamento dos arquivos que você baixou. Se nenhuma servir, aparece como sem preço, e "
        "nunca pelo custo. A concentração (HHI) é a soma dos quadrados dos pesos. O número "
        "efetivo é 1 dividido por ela.",
        "O seu arquivo, guardado em dados/carteira/; dólar e Tesouro capturados pelo GII; e "
        "preços que ficam só na memória e não são gravados.",
        "Os percentuais valem só para a parte com preço. A variação dos ativos não inclui "
        "dividendos, e o preço da B3 não desconta desdobramentos. Volatilidade, queda e "
        "correlação descrevem o passado. Esta tela não recomenda compra ou venda.",
    )


# ------------------------------------------------------------------------ preços


@st.cache_data(show_spinner="Lendo os seus arquivos de preço...", ttl="30m", max_entries=2)
def _cached_history(signature: tuple, instruments: tuple[str, ...], _files: PriceFiles) -> History:
    """Guardado só na memória do programa. Relê se um arquivo for trocado."""
    return load_history(_files, set(instruments))


def read_files(files: PriceFiles, instruments: set[str]) -> History:
    if not instruments or not (files.b3 or files.us):
        return History({}, [])
    history = _cached_history(files.signature(), tuple(sorted(instruments)), files)
    for problem in history.problems:
        st.warning(problem, icon=":material/warning:")
    return history


def live_quotes(context: Context, positions: list[Position]) -> Quotes | None:
    """Consulta no máximo a cada 15 minutos. Uma falha não se repete sozinha."""
    tickers = {p.ticker for p in positions if p.instrument_id and p.currency == "BRL"}
    if not tickers:
        return None
    source = find_source(context.config.sources, LIVE)
    ack = current_acks(context.state).get(LIVE)
    if source_status(source, ack, context.env) != SourceStatus.RELEASED:
        st.session_state.pop("cotacoes", None)
        st.info(
            f"O último preço da B3 pode vir de {source.nome}, sem cadastro. "
            "Para ligar, leia e responda os termos.",
            icon=":material/info:",
        )
        st.page_link("views/fontes.py", label="Abrir Fontes e termos", icon=":material/gavel:")
        return None

    kept = st.session_state.get("cotacoes")
    now = context.clock.now()
    fresh = kept and kept["asked"] == tickers and now - kept["at"] < QUOTES_LAST
    again = st.button("Consultar preços de novo", icon=":material/refresh:")
    if again or not fresh:
        kept = {"asked": tickers, "at": now, "quotes": None, "error": None}
        with st.spinner("Consultando o último preço..."), new_client(20, 10) as client:
            try:
                kept["quotes"] = fetch_quotes(client, context.clock, source, tickers)
            except GiiError as exc:
                kept["error"] = f"{exc}. {exc.hint}"
        st.session_state["cotacoes"] = kept
    if kept["error"]:
        st.warning(
            f"Sem o preço de agora: {kept['error']} Enquanto isso, valem os seus arquivos.",
            icon=":material/warning:",
        )
    else:
        st.caption(
            f"Preços da B3 consultados em {context.when(kept['at'])}, sem gravar. A fonte não "
            f"informa a data de cada preço. {source.atribuicao}."
        )
    return kept["quotes"]


def show_files(context: Context, files: PriceFiles) -> None:
    folder = price_folders(context.config, context.env)[0]
    st.markdown(
        "O histórico vem de arquivos que **você** baixa nos sites oficiais. O botão abre o "
        "download no seu navegador. O GII não acessa esses sites: só lê o arquivo do seu "
        "computador, sem copiar nem alterar."
    )
    st.markdown(
        f"Deixe os arquivos na pasta **Downloads** ou em `{folder}`, sem descompactar e sem "
        "mudar o nome. Em Downloads, o GII procura só por estes nomes."
    )
    current = to_local(context.clock.now()).year
    for source in context.config.sources.manuais:
        with st.container(border=True):
            st.markdown(f"**{source.nome}.** {source.dados}.")
            st.caption(f"{source.leitura_dos_termos}. {source.ajuste}. {source.atribuicao}.")
            st.link_button(
                "1. Abrir a página oficial e ler os termos",
                source.pagina,
                icon=":material/gavel:",
            )
            if source.mercado == "brasil":
                st.markdown("2. Baixe um arquivo por ano, com cerca de 100 MB cada:")
                for year in range(current, current - YEARS, -1):
                    show_year(context, source.arquivo.replace("{AAAA}", str(year)), files, year)
                st.caption(
                    f"O arquivo de {current} muda a cada pregão: baixe de novo quando quiser "
                    "atualizar. No começo de janeiro, ele pode ainda não existir."
                )
            else:
                st.markdown(
                    "2. Nessa página, na linha **U.S.**, coluna **Daily**, clique em **ASCII**. "
                    "O arquivo `d_us_txt.zip` tem cerca de 600 MB."
                )
                show_found(context, files.us)


def show_year(context: Context, url: str, files: PriceFiles, year: int) -> None:
    button, state = st.columns([2, 5], vertical_alignment="center")
    button.link_button(f"Baixar {year}", url, icon=":material/download:", width="stretch")
    with state:
        show_found(context, files.b3.get(year))


def show_found(context: Context, path: Path | None) -> None:
    if path is None:
        status_badge("pendente", "Não encontrado")
    else:
        changed = context.when(modified_at(path))
        status_badge("concluido", f"Encontrado: {path.name}, de {changed}")


def modified_at(path: Path) -> datetime:
    return pd.Timestamp(path.stat().st_mtime_ns, unit="ns", tz="UTC").to_pydatetime(warn=False)


# ------------------------------------------------------------------------ resumo


def evaluate(
    context: Context,
    positions: list[Position],
    known_at: datetime,
    history: History,
    quotes: Quotes | None,
) -> Valuation | None:
    path = database_path(context.root)
    if not path.exists():
        empty_state(
            "O banco ainda não existe.",
            "Aceite os termos do Banco Central e clique em Atualizar agora, em Saúde dos dados.",
        )
        return None
    with open_db(path) as con:
        return value_portfolio(con, positions, known_at, history, quotes)


def show_summary(
    context: Context, version: Version, valuation: Valuation, quotes: Quotes | None
) -> None:
    st.caption(
        f"Carteira válida desde {version.valid_from:%d/%m/%Y}, enviada em "
        f"{context.when(version.saved_at)}."
    )
    shares = weights(values_by(valuation, "ativo"))
    kpi_card("Total com preço", f"R$ {number(valuation.total)}")
    columns = st.columns(3)
    with columns[0]:
        kpi_card(
            "Concentração (HHI)",
            fixed(hhi(shares), 2) if shares else "sem dado",
            ajuda="Vai de quase 0, muito dividida, a 1, tudo num ativo só.",
        )
    with columns[1]:
        kpi_card(
            "Número efetivo de ativos",
            fixed(effective_number(shares), 2) if shares else "sem dado",
            ajuda="A quantos ativos de mesmo peso a sua carteira equivale.",
        )
    with columns[2]:
        kpi_card(
            "Cinco maiores",
            percent(sum(list(shares.values())[:5])) if shares else "sem dado",
            ajuda="Peso somado dos cinco maiores ativos.",
        )
    if valuation.dollar and any(i.position.currency == "USD" for i in valuation.items):
        st.caption(
            f"Dólar a R$ {number(valuation.dollar, 4)}, PTAX de {valuation.dollar_day:%d/%m/%Y}."
        )
    if valuation.unpriced:
        show_unpriced(valuation)

    st.subheader("Posições")
    st.dataframe(
        [
            {
                "Ativo": i.position.ticker,
                "Classe": i.position.asset_class,
                "Moeda": i.position.currency,
                "Quantidade": number(i.position.quantity),
                "Valor (R$)": number(i.value),
                "Peso": percent(i.value / valuation.total) if valuation.total else "",
                "De onde vem o valor": i.origin,
                "Data": f"{i.day:%d/%m/%Y}" if i.day else "",
            }
            for i in sorted(valuation.priced, key=lambda i: -i.value)
        ],
        hide_index=True,
    )
    st.subheader("Como se divide")
    for column, (group, title) in zip(
        st.columns(3), (("classe", "Classe"), ("moeda", "Moeda"), ("setor", "Setor")), strict=True
    ):
        divided = weights(values_by(valuation, group))
        column.dataframe(
            [{title: name, "Peso": percent(share)} for name, share in divided.items()],
            hide_index=True,
        )
    used = {i.source_id for i in valuation.priced if i.source_id}
    credits = [s.atribuicao for s in context.config.sources.fontes if s.id in used]
    if credits:
        st.caption(". ".join(credits) + ".")


def show_unpriced(valuation: Valuation) -> None:
    st.warning(
        f"{len(valuation.unpriced)} de {len(valuation.items)} posições estão sem preço. Os "
        "percentuais valem só para as outras.",
        icon=":material/warning:",
    )
    for item in valuation.unpriced:
        position = item.position
        text, link = st.columns([5, 2], vertical_alignment="center")
        text.markdown(f"**{position.ticker}**: {item.origin}.")
        if position.instrument_id:
            code = position.ticker.replace(".", "-") + (".SA" if position.currency == "BRL" else "")
            link.link_button(
                "Ver no Yahoo",
                f"https://finance.yahoo.com/quote/{code}",
                icon=":material/open_in_new:",
                help="Abre a página no seu navegador. O GII não lê nada de lá.",
            )
    st.caption(
        "Para incluir uma delas, abra Editar ou enviar e preencha Valor atual, com o valor "
        "total na moeda do ativo, e Data do valor."
    )


# ------------------------------------------------------------------------- risco


def show_risk(context: Context, history: History, day: date) -> None:
    cut = pd.Timestamp(day)
    series = {i: s[s.index <= cut] for i, s in history.series.items()}
    series = {i: s for i, s in series.items() if len(s) > 1}
    if not series:
        empty_state(
            "Nenhum histórico para os ativos da carteira nesta data.",
            "Baixe os arquivos pela aba Arquivos de preço.",
        )
        return
    st.markdown("Calculado com os arquivos que você baixou. Só preço, sem dividendos.")
    rows, breaks = [], []
    for name, prices in sorted(series.items()):
        risk = measure(prices)
        rows.append(
            {
                "Ativo": name,
                "De": f"{risk.first_day:%d/%m/%Y}",
                "Até": f"{risk.last_day:%d/%m/%Y}",
                "Em 1 mês": _change(risk.change_month),
                "Em 12 meses": _change(risk.change_year),
                "Volatilidade anual": (
                    "histórico insuficiente"
                    if risk.volatility is None
                    else percent(risk.volatility)
                ),
                "Maior queda": f"{percent(risk.drawdown)}, em {risk.drawdown_day:%d/%m/%Y}",
            }
        )
        if risk.break_day:
            breaks.append(f"{name} em {risk.break_day:%d/%m/%Y}")
    st.dataframe(rows, hide_index=True)
    if breaks:
        st.warning(
            f"Possível desdobramento, grupamento ou falta de dados: {'; '.join(breaks)}. As contas "
            "destes ativos começam nesse dia.",
            icon=":material/warning:",
        )

    chosen = st.selectbox("Ver o gráfico de", sorted(series), key="ativo_grafico")
    clean, _ = after_last_break(series[chosen])
    currency = "R$" if chosen.endswith(".SA") else "US$"
    figure = go.Figure(go.Scatter(x=clean.index, y=clean, mode="lines", name=chosen))
    figure.update_layout(
        template=plotly_template(current_theme()),
        title=f"{chosen}, fechamento ({currency})",
        separators=",.",
        xaxis_tickformat="%m/%Y",
        margin={"t": 50, "b": 30},
        height=360,
    )
    st.plotly_chart(figure, theme=None)

    st.subheader("Correlação")
    minimum = context.config.app.carteira.minimo_pregoes_correlacao
    pairs = correlations(series, minimum)
    if not pairs:
        st.caption("Precisa de ao menos dois ativos com histórico.")
        return
    st.caption(
        "Perto de 1, os dois costumam subir e cair juntos. Perto de 0, não há relação. Perto de "
        f"-1, andam ao contrário. Exige {minimum} pregões em comum."
    )
    st.dataframe(
        [
            {
                "Ativo": left,
                "Com": right,
                "Correlação": NOT_ENOUGH if value is None else fixed(value, 2),
            }
            for (left, right), value in pairs.items()
        ],
        hide_index=True,
    )


def _change(value: float | None) -> str:
    return NOT_ENOUGH if value is None else f"{signed(value * 100, 1)}%"


# --------------------------------------------------------------------- simulação


def show_simulation(valuation: Valuation) -> None:
    values = values_by(valuation, "ativo")
    if not values:
        empty_state("Nenhuma posição com preço.", "A simulação precisa de ao menos uma.")
        return
    st.markdown("Veja como os pesos mudariam. Nada é gravado, e o GII não sugere o que comprar.")
    amount = st.number_input(
        "Valor do aporte (R$)", min_value=0.0, value=1000.0, step=100.0, key="aporte"
    )
    new = st.text_input("Incluir um ativo que você ainda não tem (opcional)", key="ativo_novo")
    options = list(weights(values))
    if new.strip() and new.strip().upper() not in {o.upper() for o in options}:
        options.append(new.strip())
    chosen = st.multiselect("Onde aplicar", options, key="onde")
    if not chosen:
        st.caption("Escolha ao menos um ativo.")
        return
    split = {
        name: st.number_input(
            f"% do aporte em {name}",
            min_value=0.0,
            max_value=100.0,
            value=100.0 if len(chosen) == 1 else round(100 / len(chosen), 2),
            key=f"parte_{len(chosen)}_{name}",
        )
        for name in chosen
    }
    try:
        result = simulate(values, amount, split)
    except GiiError as exc:
        st.warning(f"Não dá para simular: {exc}.", icon=":material/warning:")
        return
    left, right = st.columns(2)
    with left:
        kpi_card(
            "Concentração (HHI)",
            f"{fixed(result.hhi_before, 3)} → {fixed(result.hhi_after, 3)}",
        )
    with right:
        kpi_card(
            "Número efetivo de ativos",
            f"{fixed(result.number_before, 2)} → {fixed(result.number_after, 2)}",
        )
    st.dataframe(
        [
            {
                "Ativo": name,
                "Antes": percent(result.before.get(name, 0.0)),
                "Depois": percent(share),
                "Mudança": f"{signed((share - result.before.get(name, 0.0)) * 100, 1)} p.p.",
            }
            for name, share in result.after.items()
        ],
        hide_index=True,
    )


# ------------------------------------------------------------------------ edição


def edit(context: Context, version: Version | None) -> None:
    today = to_local(context.clock.now()).date()
    st.markdown(
        "Preencha a tabela ou envie um arquivo. Cada gravação cria uma versão nova, e as "
        "antigas continuam guardadas no seu computador."
    )
    valid_from = st.date_input(
        "Vale a partir de", value=today, max_value=today, format="DD/MM/YYYY", key="vale_desde"
    )
    st.subheader("Preencher aqui")
    rows = to_rows(read_version(version)) if version else []
    table = pd.DataFrame(rows, columns=list(COLUMNS))
    for name in ("quantidade", "custo_medio", "valor_atual"):
        table[name] = table[name].astype("float64")
    for name in ("ticker", "moeda", "classe", "setor", "corretora"):
        table[name] = table[name].astype("str")
    table["data_valor"] = pd.to_datetime(table["data_valor"])
    edited = st.data_editor(
        table,
        num_rows="dynamic",
        hide_index=True,
        key=f"tabela_{version.name if version else 'nova'}",
        column_config={
            "ticker": st.column_config.TextColumn("Ativo", help="PETR4, SPY, Tesouro IPCA+ 2035"),
            "quantidade": st.column_config.NumberColumn("Quantidade", min_value=0.0),
            "moeda": st.column_config.SelectboxColumn("Moeda", options=["BRL", "USD"]),
            "classe": st.column_config.SelectboxColumn("Classe", options=list(CLASSES)),
            "setor": st.column_config.TextColumn("Setor"),
            "custo_medio": st.column_config.NumberColumn("Custo médio"),
            "corretora": st.column_config.TextColumn("Corretora"),
            "valor_atual": st.column_config.NumberColumn(
                "Valor atual", help="Valor total da posição, na moeda dela. Exige a data."
            ),
            "data_valor": st.column_config.DateColumn("Data do valor", format="DD/MM/YYYY"),
        },
    )
    st.caption("Caixa: escreva o saldo em Quantidade. CDB e fundos: Valor atual e Data do valor.")
    if st.button("Gravar a tabela", icon=":material/save:", type="primary"):
        store(context, build_csv(table_rows(edited)), valid_from, today)

    st.subheader("Ou enviar um arquivo CSV")
    st.download_button(
        "Baixar um modelo", EXAMPLE, "modelo_carteira.csv", "text/csv", icon=":material/download:"
    )
    uploaded = st.file_uploader("Arquivo CSV", type="csv", key="envio")
    if uploaded and st.button("Gravar o arquivo", icon=":material/save:"):
        store(context, uploaded.getvalue(), valid_from, today)

    versions = list_versions(context.root)
    if versions:
        st.subheader("Versões guardadas")
        st.dataframe(
            [
                {
                    "Vale desde": f"{v.valid_from:%d/%m/%Y}",
                    "Enviada em": context.when(v.saved_at),
                    "Posições": len(read_version(v)),
                }
                for v in reversed(versions)
            ],
            hide_index=True,
        )


def table_rows(edited: pd.DataFrame) -> list[dict]:
    """Célula vazia vira None, e a data perde a hora."""
    rows = []
    for record in edited.to_dict("records"):
        row = {name: None if pd.isna(value) else value for name, value in record.items()}
        if row["data_valor"] is not None:
            row["data_valor"] = pd.Timestamp(row["data_valor"]).date()
        rows.append(row)
    return rows


def store(context: Context, content: bytes, valid_from: date, today: date) -> None:
    try:
        saved = parse_portfolio(content, today)
        save_version(context.state, content, valid_from, today)
    except PortfolioError as exc:
        lines = "\n".join(f"- {problem}" for problem in exc.problems)
        st.error(
            f"Nada foi gravado. Corrija (a linha 1 é o cabeçalho):\n{lines}",
            icon=":material/error:",
        )
        return
    except GiiError as exc:
        error_box(exc, context.env.secrets)
        return
    st.session_state["carteira_gravada"] = (
        f"Carteira gravada: {len(saved)} posições, válida desde {valid_from:%d/%m/%Y}."
    )
    st.rerun()


run_view("Carteira", render)
