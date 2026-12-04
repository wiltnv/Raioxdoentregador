from datetime import datetime, timedelta

import streamlit as st

from turnos import FUSO
from relatorio import PERIODOS, intervalo_periodo


def seletor_periodo(chave, container=None, padrao="Este mês"):
    """Seletor de período sem data fixa. Retorna (data_ini, data_fim) como 'AAAA-MM-DD' ou None (aberto)."""
    alvo = container or st
    hoje = datetime.now(FUSO).date()
    opcao = alvo.selectbox("Período", PERIODOS, index=PERIODOS.index(padrao) if padrao in PERIODOS else 0, key=f"{chave}_periodo")
    if opcao == "Personalizado":
        faixa = st.date_input("De / até", value=(hoje - timedelta(days=30), hoje), key=f"{chave}_datas")
        if not (isinstance(faixa, (tuple, list)) and len(faixa) == 2):
            st.info("Escolha também a data final. Enquanto isso, mostrando todos os registros.")
            return None, None
        return str(faixa[0]), str(faixa[1])
    return intervalo_periodo(opcao, hoje)
