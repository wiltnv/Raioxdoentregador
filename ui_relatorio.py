from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from calculos_moto import calc_custos_moto, custos_do_turno
from ui_periodo import seletor_periodo
from ui_gastos_reais import render_combustivel, render_oficina, render_caixa
from gastos_reais import selecionar
from origens import origens_do_turno
from turnos import FUSO
from relatorio import (
    filtrar_turnos, resumo, agrupar, agrupar_por_cliente, destaques,
    linhas_detalhe, criar_chave_piloto, rotulo_piloto,
)

COLUNAS = {
    "grupo": "Grupo", "turnos": "Turnos", "km": "Km", "bruto": "Bruto (R$)", "gastos": "Gastos (R$)",
    "despesa": "Despesa (R$)", "liquido": "Líquido (R$)", "ganho_km": "Ganho/km (R$)", "custo_km": "Custo/km moto (R$)",
    "pct_despesa": "% despesa", "liq_h": "Líq./h (R$)",
}


def _df(linhas, nome_grupo, para_exportar=False):
    df = pd.DataFrame(linhas).rename(columns={**COLUNAS, "grupo": nome_grupo})
    if not para_exportar:
        df = df.astype(object).where(df.notna(), "-")
    return df


def _csv(df):
    return df.to_csv(sep=";", decimal=",", index=False).encode("utf-8-sig")  # abre certo no Excel em português


def _selecao(rotulo, opcoes):
    """opcoes: {chave: rótulo}. Retorna conjunto de chaves, ou None se tudo estiver marcado."""
    marcados = st.multiselect(rotulo, options=list(opcoes.values()), default=list(opcoes.values()), key=f"rel_{rotulo}")
    if len(marcados) == len(opcoes):
        return None
    inverso = {v: k for k, v in opcoes.items()}
    return {inverso[m] for m in marcados}


def render_relatorio_gerencial(db, motos_dict, moto_ativa, papel="gestor"):
    eh_gestor = papel == "gestor"
    varias_motos = len(motos_dict) > 1
    st.subheader("📈 Fechamento Gestão" if eh_gestor else "📊 Meus números")
    turnos = db["turnos"]
    if not (turnos or db["abastecimentos"] or db["manutencoes"]):
        st.info("Ainda não há lançamentos. Quando os pilotos começarem a registrar, o comparativo aparece aqui."
                if eh_gestor else "Ainda não há lançamentos. Assim que você registrar, os números aparecem aqui.")
        return

    custos_km = {mid: calc_custos_moto(m)[2] for mid, m in motos_dict.items()}
    custo_padrao = calc_custos_moto(moto_ativa)[2]
    custos_fn = lambda t: custos_do_turno(t, motos_dict, moto_ativa)   # custo da época gravado no turno
    nomes_motos = {mid: m["apelido"] for mid, m in motos_dict.items()}
    nomes_locais = {l["id"]: l["nome"] for l in db.get("locais", [])}
    chave_p = criar_chave_piloto(turnos)

    # ---------- filtros ----------
    data_ini, data_fim = seletor_periodo("rel")

    pilotos_op, clientes_op = {}, {}
    for t in turnos:
        pilotos_op[chave_p(t)] = rotulo_piloto(t)
        for o in origens_do_turno(t):
            k = o.get("local_id") or f"nome:{o['local']}"
            clientes_op[k] = nomes_locais.get(o.get("local_id"), o["local"])
    with st.expander("🔎 Filtrar motos, pilotos e clientes" if eh_gestor else "🔎 Filtrar motos e clientes", expanded=False):
        sel_motos = _selecao("Motos", nomes_motos) if varias_motos else None
        sel_pilotos = _selecao("Pilotos", pilotos_op) if eh_gestor else None
        sel_clientes = _selecao("Clientes", clientes_op)
        st.caption("Filtrar por cliente mantém os turnos em que o cliente aparece.")
    filtros_parciais = sel_pilotos is not None or sel_clientes is not None

    filtrados = filtrar_turnos(turnos, data_ini, data_fim, sel_motos, sel_pilotos, sel_clientes, chave_p)

    # ---------- resumo e quadros dos turnos ----------
    por_moto = por_piloto = por_cliente = []
    detalhe = []
    if filtrados:
        r = resumo(filtrados, custos_km, custo_padrao)
        a, b, c = st.columns(3)
        a.metric("Faturamento Bruto", f"R$ {r['bruto']:.2f}")
        b.metric("Despesa Total", f"R$ {r['despesa']:.2f}")
        c.metric("Lucro Líquido", f"R$ {r['liquido']:.2f}")
        d, e, f = st.columns(3)
        d.metric("Turnos", f"{r['turnos']}")
        e.metric("Km Rodados", f"{int(r['km']):,} km")
        f.metric("Ganho por km", f"R$ {r['ganho_km']:.2f}" if r["ganho_km"] else "-")
        extra = []
        if r["pct_despesa"] is not None:
            extra.append(f"% de despesa: **{r['pct_despesa']:.0f}%**")
        if r["liq_h"] is not None:
            extra.append(f"líquido por hora (turnos com Iniciar/Encerrar): **R$ {r['liq_h']:.2f}/h**")
        if extra:
            st.caption(" • ".join(extra))

        por_moto = agrupar(filtrados, custos_km, lambda t: t.get("moto_id"), lambda t: nomes_motos.get(t.get("moto_id"), "Moto removida"), custo_padrao)
        por_piloto = agrupar(filtrados, custos_km, chave_p, rotulo_piloto, custo_padrao) if eh_gestor else []
        por_cliente = agrupar_por_cliente(filtrados, custos_km, nomes_locais, custo_padrao)
        for tipo, texto in destaques(por_moto if varias_motos else [], por_piloto, por_cliente):
            (st.warning if tipo == "alerta" else st.info)(texto)
        detalhe = linhas_detalhe(filtrados, custos_km, nomes_motos, custo_padrao)
    else:
        st.warning("Nenhum turno com esses filtros neste período. Os gastos reais abaixo continuam valendo para o período e as motos escolhidas.")

    # ---------- abas ----------
    rotulos = []
    if filtrados:
        rotulos += (["🏍️ Motos"] if varias_motos else []) + (["🧑 Pilotos"] if eh_gestor else []) + ["🏢 Clientes"]
    rotulos += ["⛽ Combustível", "🔧 Oficina", "💰 Caixa real"]
    if filtrados:
        rotulos.append("📋 Turnos")
    abas = dict(zip(rotulos, st.tabs(rotulos)))

    if "🏍️ Motos" in abas:
        with abas["🏍️ Motos"]:
            st.dataframe(_df(por_moto, "Moto"), use_container_width=True, hide_index=True)
            st.caption("Custo/km moto = combustível, peças e custos fixos. Despesa inclui também os gastos extras lançados nos turnos.")
    if "🧑 Pilotos" in abas:
        with abas["🧑 Pilotos"]:
            st.dataframe(_df(por_piloto, "Piloto"), use_container_width=True, hide_index=True)
    if "🏢 Clientes" in abas:
        with abas["🏢 Clientes"]:
            st.dataframe(_df(por_cliente, "Cliente"), use_container_width=True, hide_index=True)
            st.caption(
                "Km e despesa de cada turno são divididos entre as origens na proporção do valor de cada uma "
                "(exato com uma origem só; estimativa com várias). “Apps” é o ganho de iFood/Bee."
                + (" “Outro” é o que o piloto não achou na lista: cadastre o cliente em 📍 Meus locais." if eh_gestor else "")
            )
    with abas["⛽ Combustível"]:
        render_combustivel(db, list(motos_dict.values()), data_ini, data_fim, sel_motos, custos_fn)
    with abas["🔧 Oficina"]:
        render_oficina(db, nomes_motos, data_ini, data_fim, sel_motos)
    with abas["💰 Caixa real"]:
        render_caixa(db, data_ini, data_fim, sel_motos, custos_fn, filtros_parciais)
    if "📋 Turnos" in abas:
        with abas["📋 Turnos"]:
            st.dataframe(pd.DataFrame(detalhe).rename(columns={
                "data": "Data", "moto": "Moto", "piloto": "Piloto", "origem": "Origem", "km": "Km", "duracao_min": "Min",
                "bruto": "Bruto (R$)", "gastos": "Gastos (R$)", "despesa_total": "Despesa (R$)", "liquido": "Líquido (R$)",
                "observacao": "Obs."}), use_container_width=True, hide_index=True)

    # ---------- exportar ----------
    with st.expander("⬇️ Exportar para Excel (CSV)"):
        sufixo = f"{data_ini or 'inicio'}_{data_fim or 'hoje'}"
        if filtrados:
            exportaveis = ((["motos"] if varias_motos else []) + (["pilotos"] if eh_gestor else []) + ["clientes"])
            todos = {"motos": ("Por moto", por_moto, "Moto"), "pilotos": ("Por piloto", por_piloto, "Piloto"),
                     "clientes": ("Por cliente", por_cliente, "Cliente")}
            for chave in exportaveis:
                rotulo, linhas, grupo = todos[chave]
                st.download_button(rotulo, _csv(_df(linhas, grupo, True)), file_name=f"raiox_{chave}_{sufixo}.csv",
                                   mime="text/csv", key=f"dl_{chave}", use_container_width=True)
            st.download_button("Turnos (detalhe)", _csv(pd.DataFrame(detalhe)), file_name=f"raiox_turnos_{sufixo}.csv",
                               mime="text/csv", key="dl_turnos", use_container_width=True)
        abastecimentos = selecionar(db["abastecimentos"], data_ini, data_fim, sel_motos)
        if abastecimentos:
            st.download_button("Abastecimentos (detalhe)", _csv(pd.DataFrame(abastecimentos)), file_name=f"raiox_abastecimentos_{sufixo}.csv",
                               mime="text/csv", key="dl_abast", use_container_width=True)
        manutencoes = selecionar(db["manutencoes"], data_ini, data_fim, sel_motos)
        if manutencoes:
            st.download_button("Manutenções (detalhe)", _csv(pd.DataFrame(manutencoes)), file_name=f"raiox_manutencoes_{sufixo}.csv",
                               mime="text/csv", key="dl_manut", use_container_width=True)
