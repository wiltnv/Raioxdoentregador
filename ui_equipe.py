import streamlit as st
from servicos_externos import get_supabase, save_state
from auth_manager import listar_pilotos_empresa
from equipe import remover_piloto, soltar_motos
from turnos import listar_turnos_abertos


def _cb_pedir(pid):
    st.session_state[f"rm_{pid}"] = True


def _cb_cancelar(pid):
    st.session_state.pop(f"rm_{pid}", None)


def _cb_confirmar(user_key, empresa_id, piloto):
    sb = get_supabase()
    st.session_state.pop(f"rm_{piloto['id']}", None)
    linha, erro = remover_piloto(sb, empresa_id, piloto["id"])
    if erro:
        st.session_state["_equipe_msg"] = ("erro", erro)
        return
    db = st.session_state.db
    if soltar_motos(db, piloto["email"]) > 0:
        save_state(user_key, db)
    st.session_state["_equipe_msg"] = ("ok", f"{piloto['nome']} foi removido da empresa.")


def render_equipe_gestor(empresa_info, db, user_key):
    sb = get_supabase()
    empresa_id = (empresa_info or {}).get("id")
    if not sb or not empresa_id:
        return
    pilotos = listar_pilotos_empresa(empresa_id)
    em_turno = {a["profile_id"] for a in listar_turnos_abertos(sb, user_key)}
    with st.expander(f"🧑‍🤝‍🧑 Equipe ({len(pilotos)})", expanded=False):
        msg = st.session_state.pop("_equipe_msg", None)
        if msg:
            (st.success if msg[0] == "ok" else st.error)(msg[1])
        if not pilotos:
            st.caption("Nenhum piloto ainda. Gere um convite em “Convites para pilotos”.")
        for p in pilotos:
            motos = [m["apelido"] for m in db["motos"] if m.get("piloto_email") == p["email"]]
            st.markdown(
                f"**{p['nome']}** • {p['email']}  \n🏍️ {', '.join(motos) or 'sem moto atribuída'}"
                + ("  • 🟢 em turno agora" if p["id"] in em_turno else "")
            )
            if st.session_state.get(f"rm_{p['id']}"):
                st.warning(
                    f"Remover **{p['nome']}**? A conta dele será **excluída** e ele perde o acesso na hora. "
                    "Os turnos que ele lançou continuam no histórico da empresa e as motos dele ficam sem responsável. "
                    "Para voltar a usar o app, ele precisa criar uma conta nova (como piloto, com um convite novo)."
                )
                c1, c2 = st.columns(2)
                c1.button("Sim, remover", key=f"rmok_{p['id']}", type="primary", use_container_width=True,
                          on_click=_cb_confirmar, args=(user_key, empresa_id, p))
                c2.button("Cancelar", key=f"rmno_{p['id']}", use_container_width=True, on_click=_cb_cancelar, args=(p["id"],))
            else:
                st.button("Remover da empresa", key=f"rmb_{p['id']}", on_click=_cb_pedir, args=(p["id"],))
