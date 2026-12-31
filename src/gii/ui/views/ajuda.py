"""Tela Ajuda e auditoria: glossário, versões, execuções, erros e diagnóstico."""

import logging

import streamlit as st

from gii.core.clock import Clock, to_local
from gii.core.config import load_config, load_env
from gii.core.diagnostics import code_version, describe_error, versions, write_diagnostic
from gii.core.logs import log_event, recent_errors
from gii.core.paths import project_root
from gii.core.redact import redact
from gii.data.state import State
from gii.report.health import RUN_STATUS, executions
from gii.report.verify import run_checks
from gii.ui.components import empty_state, explain_box, kpi_card, run_view

GLOSSARY = {
    "Aceite dos termos": "Sua confirmação, por fonte, de que leu as regras de uso. "
    "Sem ela, nada é capturado.",
    "Base de ajuste": "Diz se um preço já desconta desdobramentos e proventos. "
    "Sem saber a base, não dá para calcular retorno.",
    "Boletim": "Resumo da semana encerrada. Depois de publicado, não muda.",
    "Bruto": "O arquivo exatamente como a fonte entregou. Nunca é alterado.",
    "Captura": "Cada vez que o GII baixa e guarda um arquivo de uma fonte.",
    "Concentração (HHI)": "Soma dos quadrados dos pesos da carteira. Vale 1 com tudo num ativo só.",
    "Correlação": "De -1 a 1, o quanto dois ativos costumam andar juntos.",
    "Corte": "O último instante considerado num boletim: o fim do domingo, em São Paulo.",
    "Diagnóstico": "Arquivo de texto, sem chaves, para colar quando você pedir ajuda.",
    "Fonte": "Quem publica o dado, como o Banco Central ou a CVM.",
    "Revisão": "Mudança que a fonte faz num número já publicado.",
    "Curva de juros": "As taxas dos títulos conforme o prazo até o vencimento.",
    "DSR": "Chance de o resultado de um teste ser real, descontadas as tentativas feitas.",
    "Dossiê": "Texto que você leva a uma IA. O GII não envia nada.",
    "Fator": "Retorno de uma carteira teórica que isola uma característica, como momentum.",
    "Período reservado": "Parte do histórico que fica oculta até o teste final, para não viciar.",
    "Portão": "Exigência que um experimento precisa cumprir antes de ser aprovado.",
    "Tese": "Hipótese escrita antes, com prazo e critério para desistir.",
    "Volatilidade": "O quanto o preço costuma oscilar, em base anual.",
    "Viagem no tempo": "Consulta que mostra só o que o GII já conhecia numa data escolhida.",
}


def render() -> None:
    root = project_root()
    secrets = load_env(root).secrets
    state = State(root, Clock(), run_id="", secrets=secrets)
    st.title("Ajuda e auditoria")

    st.header("Diagnóstico")
    st.markdown("Se algo falhar, gere este arquivo e cole o conteúdo quando pedir ajuda.")
    if st.button("Gerar diagnóstico", icon=":material/description:"):
        path = write_diagnostic(root, Clock())
        log_event(logging.INFO, "diagnóstico gerado")
        text = path.read_text("utf-8")
        st.success(f"Gravado em logs/{path.name}", icon=":material/check_circle:")
        with st.expander("Ver o conteúdo"):
            st.code(text, language="markdown", wrap_lines=True)

    st.header("Conferência geral")
    st.markdown(
        "Confere cada etapa com os **seus** dados e grava um relatório em logs/. Nada é baixado "
        "nem alterado."
    )
    if st.button("Conferir tudo", icon=":material/checklist:"):
        with st.spinner("Conferindo. Pode levar um minuto."):
            report = run_checks(state, load_config(root), load_env(root))
        st.markdown(f"**{report.summary()}** Gravado em logs/{report.path.name}")
        st.dataframe(
            [
                {"Etapa": c.stage, "Item": c.name, "Resultado": c.state, "Detalhe": c.detail}
                for c in report.checks
            ],
            hide_index=True,
        )

    st.header("Erros recentes")
    history = recent_errors(root, limit=5)
    if not history.errors:
        empty_state("Nenhum erro registrado.", "Quando houver um erro, ele aparece aqui.")
    for error in history.errors:
        title = redact(f"{error['at'][:19]} UTC: {error.get('event', '')}", secrets)
        with st.expander(title, icon=":material/error:"):
            st.code(redact(describe_error(error), secrets), language="text", wrap_lines=True)
    if history.unreadable:
        st.warning(
            f"{history.unreadable} linha(s) de log não puderam ser lidas.",
            icon=":material/warning:",
        )

    st.header("Execuções")
    runs = executions(state.read("execucoes"), Clock().now())[:10]
    if not runs:
        empty_state("Nenhuma execução registrada.", "A primeira atualização aparece aqui.")
    else:
        st.dataframe(
            [
                {
                    "Início": f"{to_local(run.started):%d/%m/%Y %H:%M:%S}",
                    "Comando": run.kind,
                    "Resultado": RUN_STATUS.get(run.status, run.status),
                    "Código": run.run_id,
                }
                for run in runs
            ],
            hide_index=True,
        )

    st.header("Versões")
    kpi_card("Versão do GII", code_version(root), ajuda="Número da versão e código do commit.")
    with st.expander("Ver todas as versões"):
        st.table({"Versão": versions(root)})

    st.header("Glossário")
    for term, meaning in GLOSSARY.items():
        st.markdown(f"**{term}.** {meaning}")

    explain_box(
        "Informações sobre o próprio programa: versões, erros e o texto de diagnóstico.",
        "Leitura dos arquivos da pasta logs/ e das versões instaladas. As chaves são removidas "
        "antes de mostrar ou gravar.",
        "Registros criados pelo GII neste computador.",
        "Arquivos de log com mais de 90 dias são apagados, e os erros mais antigos somem daqui.",
    )


run_view("Ajuda e auditoria", render)
