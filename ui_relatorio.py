from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from calculos_moto import calc_custos_moto, DATA_INICIO_CICLO
from origens import origens_do_turno
from turnos import FUSO
from relatorio import (
    intervalo_periodo, filtrar_turnos, resumo, agrupar, agrupar_por_cliente, destaques,
    linhas_detalhe, criar_chave_piloto, rotulo_piloto,
)

PERIODOS = ["Este mês", "Últimos 7 dias", "Mês passado", "Ciclo atual", "Todos", "Personalizado"]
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


def render_relatorio_gerencial(db, motos_dict, moto_ativa):
    st.subheader("📈 Fechamento Gestão")
    turnos = db["turnos"]
    if not turnos:
        st.info("Ainda não há turnos lançados. Quando os pilotos começarem a registrar, o comparativo aparece aqui.")
        return

    custos_km = {mid: calc_custos_moto(m)[2] for mid, m in motos_dict.items()}
    custo_padrao = calc_custos_moto(moto_ativa)[2]
    nomes_motos = {mid: m["apelido"] for mid, m in motos_dict.items()}
    nomes_locais = {l["id"]: l["nome"] for l in db.get("locais", [])}
    hoje = datetime.now(FUSO).date()
    chave_p = criar_chave_piloto(turnos)

    # ---------- filtros ----------
    periodo = st.selectbox("Período", PERIODOS, index=0, key="rel_periodo")
    if periodo == "Personalizado":
        faixa = st.date_input("De / até", value=(hoje - timedelta(days=30), hoje), key="rel_datas")
        if not (isinstance(faixa, (tuple, list)) and len(faixa) == 2):
            st.info("Escolha também a data final.")
            return
        data_ini, data_fim = str(faixa[0]), str(faixa[1])
    else:
        data_ini, data_fim = intervalo_periodo(periodo, hoje, DATA_INICIO_CICLO)

    pilotos_op, clientes_op = {}, {}
    for t in turnos:
        pilotos_op[chave_p(t)] = rotulo_piloto(t)
        for o in origens_do_turno(t):
            k = o.get("local_id") or f"nome:{o['local']}"
            clientes_op[k] = nomes_locais.get(o.get("local_id"), o["local"])
    with st.expander("🔎 Filtrar motos, pilotos e clientes", expanded=False):
        sel_motos = _selecao("Motos", nomes_motos)
        sel_pilotos = _selecao("Pilotos", pilotos_op)
        sel_clientes = _selecao("Clientes", clientes_op)
        st.caption("Filtrar por cliente mantém os turnos em que o cliente aparece.")

    filtrados = filtrar_turnos(turnos, data_ini, data_fim, sel_motos, sel_pilotos, sel_clientes, chave_p)
    if not filtrados:
        st.warning("Nenhum turno com esses filtros.")
        return

    # ---------- resumo ----------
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

    # ---------- quadros ----------
    por_moto = agrupar(filtrados, custos_km, lambda t: t.get("moto_id"), lambda t: nomes_motos.get(t.get("moto_id"), "Moto removida"), custo_padrao)
    por_piloto = agrupar(filtrados, custos_km, chave_p, rotulo_piloto, custo_padrao)
    por_cliente = agrupar_por_cliente(filtrados, custos_km, nomes_locais, custo_padrao)

    for tipo, texto in destaques(por_moto, por_piloto, por_cliente):
        (st.warning if tipo == "alerta" else st.info)(texto)

    tab_m, tab_p, tab_c, tab_t = st.tabs(["🏍️ Motos", "🧑 Pilotos", "🏢 Clientes", "📋 Turnos"])
    with tab_m:
        st.dataframe(_df(por_moto, "Moto"), use_container_width=True, hide_index=True)
        st.caption("Custo/km moto = combustível, peças e custos fixos. Despesa inclui também os gastos extras lançados nos turnos.")
    with tab_p:
        st.dataframe(_df(por_piloto, "Piloto"), use_container_width=True, hide_index=True)
    with tab_c:
        st.dataframe(_df(por_cliente, "Cliente"), use_container_width=True, hide_index=True)
        st.caption(
            "Km e despesa de cada turno são divididos entre as origens na proporção do valor de cada uma "
            "(exato com uma origem só; estimativa com várias). “Apps” é o ganho de iFood/Bee. "
            "“Outro” é o que o piloto não achou na lista: cadastre o cliente em 📍 Meus locais."
        )
    detalhe = linhas_detalhe(filtrados, custos_km, nomes_motos, custo_padrao)
    with tab_t:
        st.dataframe(pd.DataFrame(detalhe).rename(columns={
            "data": "Data", "moto": "Moto", "piloto": "Piloto", "origem": "Origem", "km": "Km", "duracao_min": "Min",
            "bruto": "Bruto (R$)", "gastos": "Gastos (R$)", "despesa_total": "Despesa (R$)", "liquido": "Líquido (R$)",
            "observacao": "Obs."}), use_container_width=True, hide_index=True)

    # ---------- exportar ----------
    with st.expander("⬇️ Exportar para Excel (CSV)"):
        sufixo = f"{data_ini or 'inicio'}_{data_fim or 'hoje'}"
        for chave, rotulo, linhas, grupo in (
            ("motos", "Por moto", por_moto, "Moto"),
            ("pilotos", "Por piloto", por_piloto, "Piloto"),
            ("clientes", "Por cliente", por_cliente, "Cliente"),
        ):
            st.download_button(rotulo, _csv(_df(linhas, grupo, True)), file_name=f"raiox_{chave}_{sufixo}.csv",
                               mime="text/csv", key=f"dl_{chave}", use_container_width=True)
        st.download_button("Turnos (detalhe)", _csv(pd.DataFrame(detalhe)), file_name=f"raiox_turnos_{sufixo}.csv",
                           mime="text/csv", key="dl_turnos", use_container_width=True)
