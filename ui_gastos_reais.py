import pandas as pd
import streamlit as st

from gastos_reais import combustivel, oficina, caixa, saldo_caixinha


def _brl(valor):
    return f"R$ {valor:.2f}"


def _data_br(iso):
    try:
        a, m, d = str(iso)[:10].split("-")
        return f"{d}/{m}/{a}"
    except Exception:
        return str(iso)


def _tabela(linhas, colunas):
    """colunas: {chave_interna: título}. Valores ausentes aparecem como '-'."""
    if not linhas:
        st.caption("Sem registros no período.")
        return
    df = pd.DataFrame(linhas)[list(colunas)].rename(columns=colunas)
    st.dataframe(df.astype(object).where(df.notna(), "-"), use_container_width=True, hide_index=True)


def render_combustivel(db, motos_lista, data_ini, data_fim, moto_ids, custos_fn):
    linhas, total = combustivel(db["abastecimentos"], db["turnos"], motos_lista, data_ini, data_fim, moto_ids, custos_fn)
    if total["abastecimentos"] == 0:
        st.info("Nenhum abastecimento no período. Lance em Garagem → Abastecer para ver o gasto real de combustível.")
        return
    a, b, c = st.columns(3)
    a.metric("Gasto real com combustível", _brl(total["gasto"]))
    b.metric("Litros", f"{total['litros']:.1f} L")
    c.metric("Preço médio do litro", _brl(total["preco_litro"]) if total["preco_litro"] else "-")
    d, e = st.columns(2)
    d.metric("Consumo real", f"{total['kml_real']:.1f} km/L" if total["kml_real"] else "precisa de 2 abastecimentos")
    e.metric("Estimado nos turnos", _brl(total["estimado"]))
    st.caption(f"Real − estimado: {total['diferenca']:+.2f} R$. O real cobre todos os km rodados (inclusive fora de turno); "
               "o estimado cobre só os km dos turnos, e abastecimento e turno podem cair em períodos diferentes.")
    _tabela(linhas, {"moto": "Moto", "abastecimentos": "Abast.", "litros": "Litros", "gasto": "Gasto (R$)", "preco_litro": "R$/L",
                     "kml_real": "km/L real", "kml_cadastrado": "km/L cadastrado", "estimado": "Estimado (R$)", "diferenca": "Real − estimado (R$)"})
    st.caption("km/L real = km entre um abastecimento e o seguinte ÷ litros do último (supõe tanque cheio a cada vez).")


def render_oficina(db, nomes_motos, data_ini, data_fim, moto_ids):
    r = oficina(db["manutencoes"], nomes_motos, data_ini, data_fim, moto_ids)
    if r["servicos"] == 0:
        st.info("Nenhuma manutenção no período.")
        return
    a, b, c, d = st.columns(4)
    a.metric("Gasto em oficina", _brl(r["total"]))
    b.metric("Serviços", f"{r['servicos']}")
    c.metric("Peças", _brl(r["pecas"]))
    d.metric("Mão de obra", _brl(r["mao_de_obra"]))
    st.markdown("**Por componente**")
    _tabela(r["por_componente"], {"componente": "Componente", "servicos": "Vezes", "total": "Total (R$)", "media": "Média (R$)",
                                  "ultimo_km": "Último km", "ultima_data": "Última data"})
    st.markdown("**Por oficina**")
    _tabela(r["por_oficina"], {"oficina": "Oficina", "servicos": "Serviços", "total": "Total (R$)", "media": "Média (R$)"})
    if len(nomes_motos) > 1:
        st.markdown("**Por moto**")
        _tabela(r["por_moto"], {"moto": "Moto", "servicos": "Serviços", "total": "Total (R$)", "media": "Média (R$)"})
    st.caption("Peças = valor da peça informado; mão de obra = total − peça. Serviços sem valor aparecem com R$ 0,00.")


def render_caixa(db, data_ini, data_fim, moto_ids, custos_fn, filtros_parciais):
    if filtros_parciais:
        st.info("Para ver o caixa real e o saldo da Caixinha, deixe os filtros de piloto e de cliente em “todos”: "
                "combustível e oficina pertencem à moto, não a um piloto ou cliente.")
        return
    c = caixa(db["turnos"], db["abastecimentos"], db["manutencoes"], data_ini, data_fim, moto_ids, custos_fn)
    if not (c["turnos"] or c["combustivel_real"] or c["oficina_real"]):
        st.info("Nada lançado no período.")
    else:
        a, b, d = st.columns(3)
        a.metric("Caixa real", _brl(c["caixa_real"]))
        b.metric("Lucro estimado", _brl(c["lucro_estimado"]))
        d.metric("Diferença", f"{c['diferenca']:+.2f}")
        _tabela([
            {"item": "Entradas (bruto)", "real": c["entradas"], "estimado": c["entradas"]},
            {"item": "Combustível", "real": c["combustivel_real"], "estimado": c["combustivel_estimado"]},
            {"item": "Oficina (real) × reserva de peças e fixos (estimado)", "real": c["oficina_real"], "estimado": c["reserva_estimada"]},
            {"item": "Gastos extras do dia", "real": c["extras"], "estimado": c["extras"]},
            {"item": "Resultado", "real": c["caixa_real"], "estimado": c["lucro_estimado"]},
        ], {"item": "Item", "real": "Real (R$)", "estimado": "Estimado (R$)"})
        st.caption("O caixa real desconta o que você pagou de verdade (abastecimentos e oficina lançados). O lucro estimado reserva "
                   "por km o desgaste das peças e os custos fixos. Seguro e licenciamento não entram no real porque não são lançados.")
        if c["recortado"]:
            st.caption(f"Combustível e oficina anteriores ao primeiro turno registrado ({_data_br(c['primeiro_turno'])}) ficam fora desta conta, "
                       "porque não há entradas para compará-los.")

    s = saldo_caixinha(db["turnos"], db["manutencoes"], data_ini, data_fim, moto_ids, custos_fn)
    st.markdown("#### 🪙 Saldo da Caixinha")
    if s is None:
        st.caption("O saldo aparece depois do primeiro turno registrado.")
        return
    a, b, d = st.columns(3)
    a.metric("Reserva acumulada", _brl(s["reserva_total"]))
    b.metric("Gasto em oficina", _brl(s["oficina_total"]))
    d.metric("Saldo", _brl(s["saldo"]))
    if s["saldo"] >= 0:
        st.success(f"A reserva está cobrindo a manutenção: sobram {_brl(s['saldo'])}.")
    else:
        st.warning(f"A oficina gastou {_brl(-s['saldo'])} a mais do que a reserva juntou desde o início dos registros.")
    st.caption(f"Contado desde o primeiro turno registrado ({_data_br(s['inicio'])}); manutenções anteriores ao app não entram. "
               "A reserva inclui seguro e licenciamento, que você paga fora do app e não são descontados aqui. "
               f"No período escolhido: reserva +{_brl(s['reserva_periodo'])}, oficina −{_brl(s['oficina_periodo'])}, "
               f"variação {s['variacao_periodo']:+.2f}.")
