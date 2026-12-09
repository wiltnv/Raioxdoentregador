"""Manter conectado ao atualizar a página.

Um código aleatório fica no aparelho (localStorage) e o banco guarda só o hash dele. Fica desligado até o segredo
SESSAO_PERSISTENTE = "1" existir nos Secrets, e qualquer falha cai no login normal.
"""
import json

import streamlit as st

from servicos_externos import get_supabase
from sessoes import criar_sessao, validar_sessao, renovar_se_preciso, revogar_sessao

try:
    from streamlit_js_eval import streamlit_js_eval
except Exception:  # biblioteca ausente: tudo continua funcionando, só sem sessão persistente
    streamlit_js_eval = None

CHAVE_LS = "raiox_sessao"


def habilitada():
    try:
        ligado = str(st.secrets.get("SESSAO_PERSISTENTE", "0")).strip() == "1"
    except Exception:
        ligado = False
    return ligado and streamlit_js_eval is not None


def _js(expressao, chave):
    return streamlit_js_eval(js_expressions=expressao, key=chave)


def _pedir_limpeza():
    st.session_state["_token_limpar"] = int(st.session_state.get("_token_limpar") or 0) + 1


def processar_pendencias():
    """Grava ou apaga o código no navegador. Chamar no início de toda execução."""
    if not habilitada():
        return
    token = st.session_state.get("_token_gravar")
    if token:
        r = _js(f"localStorage.setItem({json.dumps(CHAVE_LS)}, {json.dumps(token)}) || 'ok'", f"sess_gravar_{token[:10]}")
        if r is not None:
            st.session_state.pop("_token_gravar", None)
    n = st.session_state.get("_token_limpar")
    if n:
        r = _js(f"localStorage.removeItem({json.dumps(CHAVE_LS)}) || 'ok'", f"sess_limpar_{n}")
        if r is not None:
            st.session_state.pop("_token_limpar", None)


def iniciar_sessao_persistente(perfil):
    """Chamar logo depois de um login ou cadastro bem-sucedido."""
    if not habilitada():
        return
    sb = get_supabase()
    if not sb or not perfil.get("id"):
        return
    token, _ = criar_sessao(sb, perfil["id"])
    if token:
        st.session_state["_token_gravar"] = token
        st.session_state["_token_atual"] = token


def tentar_restaurar(carregar_perfil):
    """'pendente' (ainda lendo o navegador), 'restaurado' ou 'nada'."""
    if not habilitada() or st.session_state.get("_sessao_tentada"):
        return "nada"
    valor = _js(f"localStorage.getItem({json.dumps(CHAVE_LS)}) || ''", "sess_ler")
    if valor is None:
        return "pendente"
    st.session_state["_sessao_tentada"] = True
    if not valor:
        return "nada"
    sb = get_supabase()
    linha = validar_sessao(sb, valor) if sb else None
    perfil = carregar_perfil(sb, linha["profile_id"]) if linha else None
    if perfil:
        renovar_se_preciso(sb, linha)
        st.session_state["perfil_logado"] = perfil
        st.session_state["_token_atual"] = valor
        return "restaurado"
    _pedir_limpeza()
    return "nada"


def sair_da_conta():
    """Encerra a sessão aqui e no aparelho."""
    token = st.session_state.pop("_token_atual", None)
    if token:
        sb = get_supabase()
        if sb:
            revogar_sessao(sb, token)
    if habilitada():
        _pedir_limpeza()
    st.session_state["_sessao_tentada"] = True
    st.session_state.pop("perfil_logado", None)
    st.session_state.pop("db", None)
