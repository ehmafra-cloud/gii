"""Entrada da interface: streamlit run src/gii/ui/app.py"""

import streamlit as st

st.set_page_config(page_title="GII", page_icon=":material/insights:", layout="wide")

st.navigation(
    {
        "Informação": [
            st.Page("views/inicio.py", title="Início", icon=":material/home:", default=True),
            st.Page("views/boletins.py", title="Boletins", icon=":material/newspaper:"),
            st.Page(
                "views/carteira.py", title="Carteira", icon=":material/account_balance_wallet:"
            ),
            st.Page("views/explorador.py", title="Explorador", icon=":material/query_stats:"),
        ],
        "Mercados": [
            st.Page("views/juros.py", title="Juros do Brasil", icon=":material/percent:"),
            st.Page("views/fundos.py", title="Fundos", icon=":material/savings:"),
            st.Page("views/macro_eua.py", title="Macro EUA", icon=":material/public:"),
            st.Page("views/posicionamento.py", title="Posicionamento", icon=":material/balance:"),
        ],
        "Pesquisa": [
            st.Page("views/mudancas.py", title="O que mudou", icon=":material/notifications:"),
            st.Page("views/teses.py", title="Teses", icon=":material/lightbulb:"),
            st.Page("views/sinais.py", title="Sinais", icon=":material/sensors:"),
            st.Page("views/laboratorio.py", title="Laboratório", icon=":material/science:"),
        ],
        "Sistema": [
            st.Page("views/fontes.py", title="Fontes e termos", icon=":material/gavel:"),
            st.Page("views/saude.py", title="Saúde dos dados", icon=":material/monitor_heart:"),
            st.Page("views/ajuda.py", title="Ajuda e auditoria", icon=":material/help:"),
        ],
    }
).run()
