import streamlit as st

from navegacao import (
    telas_do_papel, rotulo_tela, normalizar_tela, normalizar_sub, rotulo_sub, SUBS_LANCAR, ir_para as _ir,
)
from manutencao import pecas_em_atencao


def ir_para(tela, sub=None):
    """Callback de botão: troca a tela (e, se for o caso, o tipo de lançamento)."""
    _ir(st.session_state, tela, sub)


def render_seletor(papel):
    """Seletor de telas no topo. Só a tela escolhida é executada."""
    st.session_state["tela_atual"] = normalizar_tela(st.session_state.get("tela_atual"), papel)
    st.radio("Navegação", telas_do_papel(papel), format_func=lambda t: rotulo_tela(t, papel),
             horizontal=True, key="tela_atual", label_visibility="collapsed")
    return st.session_state["tela_atual"]


def render_seletor_lancar():
    # o estado do campo some quando a tela não é desenhada; a cópia em "_lancar_sub" lembra a escolha
    st.session_state["lancar_sub"] = normalizar_sub(st.session_state.get("lancar_sub") or st.session_state.get("_lancar_sub"))
    st.radio("O que lançar?", list(SUBS_LANCAR), format_func=rotulo_sub, horizontal=True, key="lancar_sub")
    st.session_state["_lancar_sub"] = st.session_state["lancar_sub"]
    return st.session_state["lancar_sub"]


def render_atalhos():
    """Atalhos da tela Hoje para os lançamentos mais frequentes na rua."""
    c1, c2, c3, c4 = st.columns(4)
    c1.button("⛽ Abastecer", key="at_abastecer", on_click=ir_para, args=("lancar", "abastecimento"), use_container_width=True)
    c2.button("🔧 Oficina", key="at_oficina", on_click=ir_para, args=("lancar", "manutencao"), use_container_width=True)
    c3.button("🎙️ Voz", key="at_voz", on_click=ir_para, args=("lancar", "voz"), use_container_width=True)
    c4.button("🧮 Orçar", key="at_orcar", on_click=ir_para, args=("orcar",), use_container_width=True)


def render_alerta_pecas(moto):
    atencao = pecas_em_atencao(moto)
    if not atencao:
        return
    nomes = ", ".join(f"{nome} ({pct:.0f}%)" for nome, pct in atencao[:4])
    st.warning(f"🔧 Peças em atenção: {nomes}")
    st.button("Ver peças da moto", key="at_ver_pecas", on_click=ir_para, args=("moto",))
