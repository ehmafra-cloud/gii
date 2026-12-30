"""Tela Início: lista de primeiros passos."""

import streamlit as st

from gii.core.config import load_config
from gii.core.paths import project_root
from gii.ui.components import explain_box, run_view, status_badge

STEPS = (
    (
        "Ler e aceitar os termos das fontes",
        "E1",
        "Nada é capturado sem o seu aceite. Na etapa E1, a tela **Fontes e termos** vai mostrar "
        "o endereço de cada página e fazer as perguntas. Só você pode responder.",
    ),
    (
        "Fazer a primeira atualização",
        "E1",
        "Com ao menos uma fonte liberada, o botão **Atualizar agora** vai baixar os dados. "
        "O seu histórico começa nesse dia.",
    ),
    (
        "Escolher a pasta de backup",
        "E2",
        "Escolha uma pasta fora do GII, como um HD externo ou o OneDrive, e escreva o caminho em "
        "`GII_BACKUP_DIR`, no arquivo `.env`. A cópia automática nasce na etapa E2.",
    ),
    (
        "Preencher as chaves de acesso",
        "E5",
        "As fontes de preço pedem uma chave gratuita, criada por você no site de cada uma. "
        "As chaves ficam só no arquivo `.env`, no seu computador.",
    ),
    (
        "Enviar a sua carteira",
        "E6",
        "Um arquivo CSV com ativo, quantidade, moeda e classe. O formato está na etapa E6 "
        "da especificação.",
    ),
)


def render() -> None:
    st.title("GII")
    st.markdown("O que se sabia em cada data, o resumo da semana e os riscos da sua carteira.")
    load_config(project_root())  # acusa logo um arquivo de configuração com problema

    st.header("Primeiros passos")
    st.caption(
        "O programa está na etapa E0: abre e se explica, mas ainda não captura dados. "
        "Cada passo diz em que etapa passa a funcionar."
    )
    for number, (title, stage, guidance) in enumerate(STEPS, start=1):
        with st.container(border=True):
            name, state, action = st.columns([5, 3, 2], vertical_alignment="center")
            name.markdown(f"**{number}. {title}**")
            with state:
                status_badge("pendente", f"Pendente, a partir da {stage}")
            with action.popover("Como fazer", key=f"passo_{number}", width="stretch"):
                st.markdown(guidance)

    explain_box(
        "A lista do que falta para o GII funcionar no seu computador.",
        "Nesta etapa todos os passos aparecem como pendentes; o programa ainda não os confere.",
        "Nenhum dado externo. Só os arquivos de configuração do próprio GII.",
        "Um passo que você já tenha feito, como escolher a pasta de backup, continua pendente "
        "até a etapa indicada.",
    )


run_view("Início", render)
