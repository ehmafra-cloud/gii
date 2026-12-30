"""Entrada da interface: streamlit run src/gii/ui/app.py"""

import streamlit as st

st.set_page_config(page_title="GII", page_icon=":material/insights:", layout="wide")

st.navigation(
    [
        st.Page("views/inicio.py", title="Início", icon=":material/home:", default=True),
        st.Page("views/ajuda.py", title="Ajuda e auditoria", icon=":material/help:"),
    ]
).run()
