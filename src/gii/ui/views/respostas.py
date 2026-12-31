"""Respostas da IA: colar ou escolher o arquivo, conferência e placar em uma frase."""

import json
from datetime import datetime

import streamlit as st

from gii.forecast.ledger import read_outcomes, read_predictions
from gii.forecast.scoring import scoreboard
from gii.reply.beliefs import list_replies
from gii.reply.inbox import receive
from gii.ui.components import Context, open_context, run_view

NAMES = {"maquina": "o modelo do GII", "ia": "a IA", "combinada": "a mistura dos dois"}


def show_result(result) -> None:
    if result.accepted:
        st.success(result.summary(), icon=":material/check_circle:")
    else:
        st.error(result.summary(), icon=":material/error:")
    correction = result.correction()
    if correction:
        st.markdown("Se quiser corrigir, cole isto na conversa com o Claude:")
        st.code(correction, language=None, wrap_lines=True)


def score_sentence(context: Context) -> str:
    predictions = read_predictions(context.root)
    scores, _ = scoreboard(predictions, read_outcomes(context.root))
    if not scores:
        waiting = len({(p.alvo, p.data_alvo) for p in predictions})
        return f"Nenhuma previsão venceu até agora. {waiting} aguardam a data."
    parts = [
        f"{NAMES[s.author]}: {s.verdict} ({s.due} previsões vencidas)"
        for s in scores
        if s.author != "regua"
    ]
    return "Comparação com uma regra simples: " + "; ".join(parts) + "."


def render() -> None:
    context = open_context()
    st.title("Respostas da IA")
    st.markdown(
        "Cole aqui a resposta do Claude, com o bloco técnico do fim. O GII confere os números e "
        "guarda as previsões, para medir depois quem acerta."
    )
    with st.form("resposta", clear_on_submit=False):
        text = st.text_area("Resposta do Claude", height=220, key="texto_resposta")
        upload = st.file_uploader("Ou escolha o arquivo", type=["md", "json", "txt"])
        sent = st.form_submit_button("Conferir e registrar", type="primary")
    if sent:
        content = upload.getvalue().decode("utf-8-sig") if upload else text
        if content.strip():
            show_result(receive(context.state, content, upload.name if upload else "colada"))
        else:
            st.warning("Cole a resposta ou escolha um arquivo.", icon=":material/warning:")
    st.subheader("Placar")
    st.markdown(score_sentence(context))
    replies = list_replies(context.root)
    if replies:
        st.subheader("Histórico")
        rows = []
        for path in reversed(replies[-20:]):
            saved = json.loads(path.read_text("utf-8"))
            check = saved["conferencia"]
            rows.append(
                {
                    "Recebida": context.when(datetime.fromisoformat(saved["recebida_em"])),
                    "Pacote": saved["resposta"]["pacote"],
                    "Números certos": f"{check['certos']} de {check['citados']}",
                    "Previsões": len(saved["resposta"]["previsoes"]),
                }
            )
        st.dataframe(rows, hide_index=True)


run_view("Respostas da IA", render)
