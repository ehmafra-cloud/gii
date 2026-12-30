"""Tela Início: lista de primeiros passos."""

import streamlit as st

from gii.data.backup import last_backup
from gii.sources.terms import SourceStatus, current_acks, source_status
from gii.ui.components import Context, explain_box, open_context, run_view, status_badge

STEPS = (
    (
        "Ler e aceitar os termos das fontes",
        "E1",
        "Nada é capturado sem o seu aceite. A tela **Fontes e termos** mostra o endereço de cada "
        "página e faz as perguntas. Só você pode responder.",
    ),
    (
        "Fazer a primeira atualização",
        "E1",
        "Com ao menos uma fonte liberada, clique em **Atualizar agora**, na tela "
        "**Saúde dos dados**. O seu histórico começa nesse dia.",
    ),
    (
        "Escolher a pasta de backup",
        "E2",
        "Escolha uma pasta fora do GII, como um HD externo ou o OneDrive, e escreva o caminho em "
        "`GII_BACKUP_DIR`, no arquivo `.env`. Depois, a cópia é feita sozinha uma vez por dia, "
        "ao fim da atualização.",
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


PAGES = {1: "views/fontes.py", 2: "views/saude.py", 3: "views/saude.py"}


def finished_steps(context: Context) -> set[int]:
    """Passos conferidos nos registros. Os das próximas etapas ainda não são conferidos."""
    acks = current_acks(context.state)
    usable = (SourceStatus.RELEASED, SourceStatus.MANUAL)
    done = set()
    if any(
        source_status(source, acks.get(source.id), context.env) in usable
        for source in context.config.sources.fontes
    ):
        done.add(1)
    if any(a.get("outcome") == "new" for a in context.state.read("tentativas")):
        done.add(2)
    if context.env.backup_dir and last_backup(context.state.read("backups")):
        done.add(3)
    return done


def render() -> None:
    st.title("GII")
    st.markdown("O que se sabia em cada data, o resumo da semana e os riscos da sua carteira.")
    done = finished_steps(open_context())

    st.header("Primeiros passos")
    st.caption(
        "O programa está na etapa E4: mostra os dados no **Explorador** e resume cada semana "
        "encerrada em **Boletins**. Os preços de ações e ETFs vêm na E5."
    )
    for number, (title, stage, guidance) in enumerate(STEPS, start=1):
        with st.container(border=True):
            name, state, action = st.columns([5, 3, 2], vertical_alignment="center")
            name.markdown(f"**{number}. {title}**")
            with state:
                if number in done:
                    status_badge("concluido")
                elif number in PAGES:
                    status_badge("pendente")
                else:
                    status_badge("pendente", f"Pendente, a partir da {stage}")
            if number in PAGES:
                action.page_link(PAGES[number], label="Abrir", icon=":material/arrow_forward:")
            with action.popover("Como fazer", key=f"passo_{number}", width="stretch"):
                st.markdown(guidance)

    explain_box(
        "A lista do que falta para o GII funcionar no seu computador.",
        "O passo 1 fica concluído com uma fonte aceita; o 2, com a primeira captura; "
        "o 3, com o primeiro backup. "
        "Os outros ainda não são conferidos.",
        "Os seus aceites e as tentativas de captura, guardados em dados/estado/.",
        "Um passo que você já tenha feito, como preencher uma chave, continua pendente "
        "até a etapa indicada.",
    )


run_view("Início", render)
