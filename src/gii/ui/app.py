"""Entrada da interface: streamlit run src/gii/ui/app.py"""

import streamlit as st

st.set_page_config(page_title="GII", page_icon=":material/insights:", layout="centered")

st.navigation(
    [
        st.Page("views/painel.py", title="Painel", icon=":material/home:", default=True),
        st.Page("views/fontes.py", title="Fontes e termos", icon=":material/gavel:"),
        st.Page("views/respostas.py", title="Respostas da IA", icon=":material/forum:"),
        st.Page("views/saude.py", title="Saúde", icon=":material/monitor_heart:"),
    ]
).run()
