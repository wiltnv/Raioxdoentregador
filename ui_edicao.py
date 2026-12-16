from datetime import date

import streamlit as st

from servicos_externos import save_state
from edicao import achar, descrever, editar_turno, editar_abastecimento, editar_manutencao, excluir, sobreposicoes
from ids import garantir_ids
from origens import origens_do_turno, locais_ativos, ID_PARTICULAR, ID_OUTRO, NOME_PARTICULAR, NOME_OUTRO
from ui_origens import render_origens, limpar_prefixo

TITULOS = {
    "turnos": "✏️ Editar ou excluir turnos",
    "abastecimentos": "✏️ Editar ou excluir abastecimentos",
    "manutencoes": "✏️ Editar ou excluir manutenções",
}
PREFIXO = {"turnos": "edtur", "abastecimentos": "edabs", "manutencoes": "edman"}
AVISO_EXCLUIR = {
    "turnos": "",
    "abastecimentos": " Se for o mais recente, o preço da gasolina da moto volta ao do abastecimento anterior (só vale para os próximos turnos).",
    "manutencoes": " A última troca da peça será recalculada a partir das outras manutenções.",
}
AVULSO = "Outro Serviço / Mão de Obra Avulsa"


def _data(texto):
    try:
        return date.fromisoformat(str(texto)[:10])
    except Exception:
        return date.today()


# ---------- callbacks ----------
def _prefill(secao, db, reg):
    p, ss = PREFIXO[secao], st.session_state
    limpar_prefixo(p)
    ss[f"{p}_data"] = _data(reg.get("data"))
    if secao == "turnos":
        ss[f"{p}_kmi"] = int(reg.get("km_ini") or 0)
        ss[f"{p}_kmf"] = int(reg.get("km_fim") or 0)
        ss[f"{p}_ext"] = float(reg.get("extras") or 0.0)
        ss[f"{p}_dur"] = int(reg.get("duracao_min") or 0)
        ss[f"{p}_obs"] = reg.get("observacao") or ""
        ss[f"{p}_rec"] = False
        ativos = {l["id"]: l["nome"] for l in locais_ativos(db["locais"])}
        linhas = [o for o in origens_do_turno(reg) if o.get("local_id") != "apps"]
        extras = {}
        ss[f"{p}_o_app"] = float(reg.get("ganho_app") or 0.0)
        ss[f"{p}_o_n"] = max(1, len(linhas))
        for i, o in enumerate(linhas):
            lid = o.get("local_id")
            if lid in ativos:
                nome = ativos[lid]
            elif lid == ID_PARTICULAR:
                nome = NOME_PARTICULAR
            elif lid == ID_OUTRO:
                nome = NOME_OUTRO
                extras[nome] = {"id": ID_OUTRO, "nome": NOME_OUTRO}
            else:                                   # local arquivado ou turno antigo (só o nome)
                nome = o["local"]
                extras[nome] = {"id": lid, "nome": o["local"]}
            ss[f"{p}_o_loc_{i}"] = nome
            ss[f"{p}_o_val_{i}"] = float(o["valor"])
        ss[f"{p}_extras"] = extras
    elif secao == "abastecimentos":
        ss[f"{p}_posto"] = reg.get("posto") or ""
        ss[f"{p}_odo"] = int(reg.get("hodometro") or 0)
        ss[f"{p}_lit"] = float(reg.get("litros") or 0.0)
        ss[f"{p}_val"] = float(reg.get("valor_pago") or 0.0)
    else:
        ss[f"{p}_odo"] = int(reg.get("hodometro") or 0)
        ss[f"{p}_comp"] = reg.get("componente") or AVULSO
        ss[f"{p}_ofi"] = reg.get("oficina") or ""
        ss[f"{p}_vpeca"] = float(reg.get("valor_peca") or 0.0)
        ss[f"{p}_vtot"] = float(reg.get("valor_total") or 0.0)
        ss[f"{p}_obs"] = reg.get("obs") or ""


def _cb_abrir(secao, rid):
    db = st.session_state.db
    reg = achar(db, secao, rid)
    st.session_state.pop(f"ed_{secao}_excluir", None)
    if reg is None:
        return
    st.session_state[f"ed_{secao}_aberto"] = rid
    _prefill(secao, db, reg)


def _cb_cancelar_edicao(secao):
    st.session_state.pop(f"ed_{secao}_aberto", None)
    limpar_prefixo(PREFIXO[secao])


def _cb_pedir_excluir(secao, rid):
    _cb_cancelar_edicao(secao)
    st.session_state[f"ed_{secao}_excluir"] = rid


def _cb_cancelar_exclusao(secao):
    st.session_state.pop(f"ed_{secao}_excluir", None)


def _cb_confirmar_exclusao(secao, rid, user_key):
    db = st.session_state.db
    st.session_state.pop(f"ed_{secao}_excluir", None)
    if excluir(db, secao, rid) is None:
        st.session_state[f"_edicao_msg_{secao}"] = "Lançamento não encontrado."
        return
    if save_state(user_key, db):
        st.session_state[f"_edicao_msg_{secao}"] = "Lançamento excluído."


# ---------- formulários ----------
def _form_turno(db, user_key, papel, t):
    p = PREFIXO["turnos"]
    c1, c2, c3 = st.columns(3)
    data = c1.date_input("Data", key=f"{p}_data")
    km_ini = c2.number_input("Km inicial", min_value=0, step=1, key=f"{p}_kmi")
    km_fim = c3.number_input("Km final", min_value=0, step=1, key=f"{p}_kmf")
    extras = st.number_input("Gastos extras no dia (R$)", min_value=0.0, step=5.0, key=f"{p}_ext")
    ganho_app, origens, erro_origem = render_origens(db, papel, user_key, f"{p}_o", extras=st.session_state.get(f"{p}_extras"))
    dur = st.number_input("Duração em minutos (0 = não informar)", min_value=0, step=5, key=f"{p}_dur")
    obs = st.text_input("Observação", key=f"{p}_obs")
    rec = st.checkbox(
        f"Recalcular o custo deste turno com os valores atuais da moto (gravado na época: R$ {float(t.get('custo_km') or 0):.3f}/km)",
        key=f"{p}_rec")
    for o in sobreposicoes(db, dict(t, km_ini=int(km_ini), km_fim=int(km_fim))):
        st.warning(f"Os km deste turno se cruzam com o de {o.get('data')} ({o.get('km_ini')} a {o.get('km_fim')} km). Confira se não é um lançamento repetido.")
    dados = dict(data=data, km_ini=int(km_ini), km_fim=int(km_fim), ganho_app=float(ganho_app), origens=origens,
                 extras=float(extras), observacao=obs, duracao_min=int(dur), recalcular_custos=bool(rec))
    return dados, erro_origem


def _form_abastecimento():
    p = PREFIXO["abastecimentos"]
    c1, c2, c3 = st.columns(3)
    data = c1.date_input("Data", key=f"{p}_data")
    odo = c2.number_input("Hodômetro no posto (km)", min_value=0, step=1, key=f"{p}_odo")
    litros = c3.number_input("Litros", min_value=0.0, step=0.5, key=f"{p}_lit")
    c4, c5 = st.columns(2)
    valor = c4.number_input("Valor pago (R$)", min_value=0.0, step=1.0, key=f"{p}_val")
    posto = c5.text_input("Posto / bandeira", key=f"{p}_posto")
    if litros > 0 and valor > 0:
        st.caption(f"Preço por litro: R$ {valor / litros:.2f}")
    return dict(data=data, posto=posto, hodometro=int(odo), litros=float(litros), valor_pago=float(valor)), None


def _form_manutencao(reg, motos_dict):
    p = PREFIXO["manutencoes"]
    moto = motos_dict.get(reg.get("moto_id"))
    opcoes = ([pe["nome"] for pe in moto.get("pecas", [])] if moto else []) + [AVULSO]
    if reg.get("componente") and reg["componente"] not in opcoes:
        opcoes.append(reg["componente"])
    if st.session_state.get(f"{p}_comp") not in opcoes:
        st.session_state[f"{p}_comp"] = opcoes[0]
    c1, c2 = st.columns(2)
    data = c1.date_input("Data", key=f"{p}_data")
    odo = c2.number_input("Hodômetro na troca (km)", min_value=0, step=1, key=f"{p}_odo")
    comp = st.selectbox("Componente", opcoes, key=f"{p}_comp")
    c3, c4, c5 = st.columns(3)
    oficina = c3.text_input("Oficina", key=f"{p}_ofi")
    v_peca = c4.number_input("Valor da peça (R$)", min_value=0.0, step=5.0, key=f"{p}_vpeca")
    v_total = c5.number_input("Valor total (R$)", min_value=0.0, step=5.0, key=f"{p}_vtot")
    obs = st.text_input("Observação", key=f"{p}_obs")
    return dict(data=data, hodometro=int(odo), componente=comp, oficina=oficina, valor_peca=float(v_peca),
                valor_total=float(v_total), obs=obs), None


def _salvar(secao, db, rid, dados, email):
    if secao == "turnos":
        return editar_turno(db, rid, editor_email=email, **dados)
    if secao == "abastecimentos":
        return editar_abastecimento(db, rid, editor_email=email, **dados)
    return editar_manutencao(db, rid, editor_email=email, **dados)


def _finalizar(db, user_key, secao):
    ok = save_state(user_key, db)
    limpar_prefixo(PREFIXO[secao])
    st.session_state.pop(f"ed_{secao}_aberto", None)
    if ok:
        st.session_state[f"_edicao_msg_{secao}"] = "Alterações salvas."
    st.rerun()


# ---------- tela ----------
def render_edicao(db, user_key, papel, motos_dict, email_usuario, secao):
    """Editar ou excluir lançamentos. Só autônomo e gestor (o piloto não edita)."""
    if papel == "piloto":
        return
    garantir_ids(db)
    k = f"ed_{secao}"
    regs = [r for r in db.get(secao, []) if r.get("moto_id") in motos_dict]
    regs.sort(key=lambda r: (r.get("data", ""), int(r.get("hodometro", r.get("km_fim", 0)) or 0)), reverse=True)
    regs = regs[:60]
    aberto = st.session_state.get(f"{k}_aberto")
    pendente = st.session_state.get(f"{k}_excluir")

    with st.expander(TITULOS[secao], expanded=bool(aberto or pendente)):
        msg = st.session_state.pop(f"_edicao_msg_{secao}", None)
        if msg:
            st.success(msg)
        if not regs:
            st.caption("Nenhum lançamento para editar.")
            return
        ids = [r["id"] for r in regs]
        por_id = {r["id"]: r for r in regs}
        if st.session_state.get(f"{k}_sel") not in ids:
            st.session_state.pop(f"{k}_sel", None)
        sel = st.selectbox("Lançamento (do mais recente para o mais antigo)", ids,
                           format_func=lambda i: descrever(por_id[i], secao), key=f"{k}_sel")
        c1, c2 = st.columns(2)
        c1.button("✏️ Editar", key=f"{k}_bed", on_click=_cb_abrir, args=(secao, sel), use_container_width=True)
        c2.button("🗑️ Excluir", key=f"{k}_bex", on_click=_cb_pedir_excluir, args=(secao, sel), use_container_width=True)

        if pendente:
            alvo = achar(db, secao, pendente)
            if alvo is None:
                st.session_state.pop(f"{k}_excluir", None)
            else:
                st.warning(f"Excluir **{descrever(alvo, secao)}**? Isso não pode ser desfeito.{AVISO_EXCLUIR[secao]}")
                d1, d2 = st.columns(2)
                d1.button("Sim, excluir", key=f"{k}_sim", type="primary", on_click=_cb_confirmar_exclusao,
                          args=(secao, pendente, user_key), use_container_width=True)
                d2.button("Cancelar", key=f"{k}_nao", on_click=_cb_cancelar_exclusao, args=(secao,), use_container_width=True)

        reg = achar(db, secao, aberto) if aberto else None
        if aberto and reg is None:
            st.session_state.pop(f"{k}_aberto", None)
        elif reg is not None:
            if f"{PREFIXO[secao]}_data" not in st.session_state:      # campos descartados ao sair da tela: preenche de novo
                _prefill(secao, db, reg)
            st.markdown("**Editando:** " + descrever(reg, secao))
            if secao == "turnos":
                dados, erro_previo = _form_turno(db, user_key, papel, reg)
            elif secao == "abastecimentos":
                dados, erro_previo = _form_abastecimento()
            else:
                dados, erro_previo = _form_manutencao(reg, motos_dict)
            b1, b2 = st.columns(2)
            salvar = b1.button("💾 Salvar alterações", key=f"{k}_salvar", type="primary", use_container_width=True)
            b2.button("Cancelar", key=f"{k}_cancel", on_click=_cb_cancelar_edicao, args=(secao,), use_container_width=True)
            if salvar:
                if erro_previo:
                    st.error(erro_previo)
                else:
                    _, erro = _salvar(secao, db, aberto, dados, email_usuario)
                    if erro:
                        st.error(erro)
                    else:
                        _finalizar(db, user_key, secao)
