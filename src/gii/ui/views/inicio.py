"""Tela Início: lista de primeiros passos."""

import streamlit as st

from gii.data.backup import last_backup
from gii.portfolio.loader import list_versions
from gii.sources.registry import has_connector
from gii.sources.terms import SourceStatus, current_acks, source_status
from gii.ui.components import Context, explain_box, open_context, run_view, status_badge

STEPS = (
    (
        "Ler e aceitar os termos das fontes",
        "Nada é capturado sem o seu aceite. A tela **Fontes e termos** mostra o endereço de cada "
        "página e faz as perguntas. Só você pode responder.",
    ),
    (
        "Fazer a primeira atualização",
        "Com ao menos uma fonte liberada, clique em **Atualizar agora**, na tela "
        "**Saúde dos dados**. O seu histórico começa nesse dia.",
    ),
    (
        "Escolher a pasta de backup",
        "Escolha uma pasta fora do GII, como um HD externo ou o OneDrive, e escreva o caminho em "
        "`GII_BACKUP_DIR`, no arquivo `.env`. Depois, a cópia é feita sozinha uma vez por dia, "
        "ao fim da atualização.",
    ),
    (
        "Preencher as chaves de acesso",
        "Por enquanto, nenhuma fonte em uso pede chave. O preço da B3 é consultado sem cadastro, e "
        "o histórico vem de arquivos que você baixa pela tela **Carteira**.",
    ),
    (
        "Enviar a sua carteira",
        "Na tela **Carteira**, aba **Editar ou enviar**, preencha a tabela com ativo, quantidade, "
        "moeda e classe, ou envie um arquivo CSV. Tudo fica no seu computador.",
    ),
)


PAGES = {1: "views/fontes.py", 2: "views/saude.py", 3: "views/saude.py", 5: "views/carteira.py"}


def finished_steps(context: Context) -> set[int]:
    """Passos conferidos nos registros."""
    acks = current_acks(context.state)
    usable = (SourceStatus.RELEASED, SourceStatus.MANUAL)
    done = set()
    if any(
        source_status(source, acks.get(source.id), context.env) in usable
        for source in context.config.sources.ativas
        if has_connector(source)
    ):
        done.add(1)
    if any(a.get("outcome") == "new" for a in context.state.read("tentativas")):
        done.add(2)
    if context.env.backup_dir and last_backup(context.state.read("backups")):
        done.add(3)
    if list_versions(context.root):
        done.add(5)
    return done


def render() -> None:
    st.title("GII")
    st.markdown("O que se sabia em cada data, o resumo da semana e os riscos da sua carteira.")
    done = finished_steps(open_context())

    st.header("Primeiros passos")
    st.caption(
        "O programa está na etapa E6: mostra os dados no **Explorador**, resume cada semana "
        "encerrada em **Boletins** e calcula valor e concentração da sua **Carteira**."
    )
    for number, (title, guidance) in enumerate(STEPS, start=1):
        with st.container(border=True):
            name, state, action = st.columns([5, 3, 2], vertical_alignment="center")
            name.markdown(f"**{number}. {title}**")
            with state:
                if number in done:
                    status_badge("concluido")
                elif number in PAGES:
                    status_badge("pendente")
                else:
                    status_badge("informacao", "Não é preciso por enquanto")
            if number in PAGES:
                action.page_link(PAGES[number], label="Abrir", icon=":material/arrow_forward:")
            with action.popover("Como fazer", key=f"passo_{number}", width="stretch"):
                st.markdown(guidance)

    explain_box(
        "A lista do que falta para o GII funcionar no seu computador.",
        "O passo 1 fica concluído com uma fonte aceita; o 2, com a primeira captura; "
        "o 3, com o primeiro backup; o 5, com a primeira carteira gravada.",
        "Os registros em dados/estado/ e as carteiras em dados/carteira/.",
        "Um passo concluído não garante que os dados estejam em dia: veja Saúde dos dados.",
    )


run_view("Início", render)
