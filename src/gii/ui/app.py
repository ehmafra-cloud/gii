"""Entrada da interface: streamlit run src/gii/ui/app.py"""

import streamlit as st

st.set_page_config(page_title="GII", page_icon=":material/insights:", layout="wide")

st.navigation(
    [
        st.Page("views/inicio.py", title="Início", icon=":material/home:", default=True),
        st.Page("views/fontes.py", title="Fontes e termos", icon=":material/gavel:"),
        st.Page("views/saude.py", title="Saúde dos dados", icon=":material/monitor_heart:"),
        st.Page("views/explorador.py", title="Explorador", icon=":material/query_stats:"),
        st.Page("views/boletins.py", title="Boletins", icon=":material/newspaper:"),
        st.Page("views/carteira.py", title="Carteira", icon=":material/account_balance_wallet:"),
        st.Page("views/ajuda.py", title="Ajuda e auditoria", icon=":material/help:"),
    ]
).run()
