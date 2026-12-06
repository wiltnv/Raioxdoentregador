"""Gastos reais (combustível e oficina), caixa real e saldo da Caixinha. Regras puras, sem Streamlit.

Convenções
- `custos_fn(turno)` devolve (gasolina/km, reserva/km, total/km) JÁ GRAVADOS no turno (ver custos_do_turno).
- A reserva é derivada como total - gasolina, para o lucro estimado daqui fechar com o "Lucro Líquido" do relatório.
- moto_ids=None significa todas as motos.
"""

KML_MINIMO, KML_MAXIMO = 5.0, 80.0     # fora disso o par de abastecimentos é tratado como dado errado


def _no_periodo(reg, data_ini, data_fim):
    d = str(reg.get("data") or "")
    return (not data_ini or d >= data_ini) and (not data_fim or d <= data_fim)


def _da_moto(reg, moto_ids):
    return moto_ids is None or reg.get("moto_id") in moto_ids


def selecionar(registros, data_ini=None, data_fim=None, moto_ids=None):
    return [r for r in registros if _da_moto(r, moto_ids) and _no_periodo(r, data_ini, data_fim)]


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


# ------------------------------------------------------------------ combustível
def consumo_real(abastecimentos, data_ini=None, data_fim=None):
    """km/L medido entre abastecimentos consecutivos de UMA moto (supõe tanque cheio em cada um).

    Só entram os intervalos cujo abastecimento final cai no período. Retorna (km, litros, kml_ou_None, descartados).
    """
    ordenados = sorted(abastecimentos, key=lambda a: (str(a.get("data") or ""), int(_num(a.get("hodometro")))))
    km_tot = litros_tot = 0.0
    descartados = 0
    for anterior, atual in zip(ordenados, ordenados[1:]):
        if not _no_periodo(atual, data_ini, data_fim):
            continue
        km = int(_num(atual.get("hodometro"))) - int(_num(anterior.get("hodometro")))
        litros = _num(atual.get("litros"))
        if km <= 0 or litros <= 0 or not (KML_MINIMO <= km / litros <= KML_MAXIMO):
            descartados += 1
            continue
        km_tot += km
        litros_tot += litros
    return km_tot, litros_tot, (km_tot / litros_tot if litros_tot > 0 else None), descartados


def combustivel(abastecimentos, turnos, motos, data_ini=None, data_fim=None, moto_ids=None, custos_fn=None):
    """Retorna (linhas_por_moto, total). O estimado vem dos km dos turnos × gasolina/km gravada neles."""
    linhas, km_i_total, l_i_total = [], 0.0, 0.0
    for m in motos:
        if moto_ids is not None and m["id"] not in moto_ids:
            continue
        da_moto = [a for a in abastecimentos if a.get("moto_id") == m["id"]]
        no_periodo = selecionar(da_moto, data_ini, data_fim)
        gasto = sum(_num(a.get("valor_pago")) for a in no_periodo)
        litros = sum(_num(a.get("litros")) for a in no_periodo)
        km_i, l_i, kml, _ = consumo_real(da_moto, data_ini, data_fim)
        km_i_total += km_i
        l_i_total += l_i
        estimado = sum(t["km"] * custos_fn(t)[0] for t in selecionar(turnos, data_ini, data_fim, {m["id"]}))
        linhas.append({
            "moto": m.get("apelido", m["id"]), "abastecimentos": len(no_periodo), "litros": round(litros, 2),
            "gasto": round(gasto, 2), "preco_litro": round(gasto / litros, 3) if litros > 0 else None,
            "kml_real": round(kml, 1) if kml else None, "kml_cadastrado": m.get("consumo_kml"),
            "estimado": round(estimado, 2), "diferenca": round(gasto - estimado, 2),
        })
    todos = selecionar(abastecimentos, data_ini, data_fim, moto_ids)
    gasto_t = sum(_num(a.get("valor_pago")) for a in todos)
    litros_t = sum(_num(a.get("litros")) for a in todos)
    estimado_t = sum(t["km"] * custos_fn(t)[0] for t in selecionar(turnos, data_ini, data_fim, moto_ids))
    total = {
        "abastecimentos": len(todos), "litros": round(litros_t, 2), "gasto": round(gasto_t, 2),
        "preco_litro": round(gasto_t / litros_t, 3) if litros_t > 0 else None,
        "kml_real": round(km_i_total / l_i_total, 1) if l_i_total > 0 else None,
        "estimado": round(estimado_t, 2), "diferenca": round(gasto_t - estimado_t, 2),
    }
    return linhas, total


# ------------------------------------------------------------------ oficina
def _agrupar_oficina(regs, chave_fn):
    grupos = {}
    for r in regs:
        g = grupos.setdefault(chave_fn(r), {"servicos": 0, "total": 0.0, "hodometro": 0, "data": ""})
        g["servicos"] += 1
        g["total"] += _num(r.get("valor_total"))
        g["hodometro"] = max(g["hodometro"], int(_num(r.get("hodometro"))))
        g["data"] = max(g["data"], str(r.get("data") or ""))
    return grupos


def oficina(manutencoes, nomes_motos, data_ini=None, data_fim=None, moto_ids=None):
    regs = selecionar(manutencoes, data_ini, data_fim, moto_ids)
    total = sum(_num(r.get("valor_total")) for r in regs)
    pecas = sum(_num(r.get("valor_peca")) for r in regs)
    mao_de_obra = sum(max(_num(r.get("valor_total")) - _num(r.get("valor_peca")), 0.0) for r in regs)

    def linhas(chave_fn, rotulo, extras=False):
        saida = []
        for nome, g in _agrupar_oficina(regs, chave_fn).items():
            linha = {rotulo: nome, "servicos": g["servicos"], "total": round(g["total"], 2),
                     "media": round(g["total"] / g["servicos"], 2)}
            if extras:
                linha.update({"ultimo_km": g["hodometro"], "ultima_data": g["data"]})
            saida.append(linha)
        return sorted(saida, key=lambda l: l["total"], reverse=True)

    return {
        "total": round(total, 2), "servicos": len(regs), "pecas": round(pecas, 2), "mao_de_obra": round(mao_de_obra, 2),
        "por_componente": linhas(lambda r: (r.get("componente") or "Não informado").strip(), "componente", extras=True),
        "por_oficina": linhas(lambda r: (r.get("oficina") or "").strip() or "Não informada", "oficina"),
        "por_moto": linhas(lambda r: nomes_motos.get(r.get("moto_id"), "Moto removida"), "moto"),
    }


# ------------------------------------------------------------------ caixa real × lucro estimado
def caixa(turnos, abastecimentos, manutencoes, data_ini=None, data_fim=None, moto_ids=None, custos_fn=None):
    """Caixa real (o que entrou menos o que foi pago de verdade) × lucro estimado.

    Gastos anteriores ao primeiro turno registrado ficam de fora: não há entradas para compará-los
    (senão o histórico de oficina de antes do app deixaria o caixa negativo sem sentido).
    """
    ts = selecionar(turnos, data_ini, data_fim, moto_ids)
    do_escopo = [t for t in turnos if _da_moto(t, moto_ids)]
    primeiro_turno = min((str(t.get("data") or "9999-12-31") for t in do_escopo), default=None)
    recortado = bool(primeiro_turno and (not data_ini or data_ini < primeiro_turno))
    inicio_efetivo = max(x for x in (data_ini, primeiro_turno) if x) if (data_ini or primeiro_turno) else None

    entradas = sum(_num(t.get("bruto")) for t in ts)
    extras = sum(_num(t.get("extras")) for t in ts)
    comb_est = sum(t["km"] * custos_fn(t)[0] for t in ts)
    custo_est = sum(t["km"] * custos_fn(t)[2] for t in ts)
    comb_real = sum(_num(a.get("valor_pago")) for a in selecionar(abastecimentos, inicio_efetivo, data_fim, moto_ids))
    oficina_real = sum(_num(m.get("valor_total")) for m in selecionar(manutencoes, inicio_efetivo, data_fim, moto_ids))
    caixa_real = entradas - comb_real - oficina_real - extras
    lucro_est = entradas - custo_est - extras
    return {
        "turnos": len(ts), "entradas": round(entradas, 2), "extras": round(extras, 2),
        "combustivel_real": round(comb_real, 2), "combustivel_estimado": round(comb_est, 2),
        "oficina_real": round(oficina_real, 2), "reserva_estimada": round(custo_est - comb_est, 2),
        "caixa_real": round(caixa_real, 2), "lucro_estimado": round(lucro_est, 2),
        "diferenca": round(caixa_real - lucro_est, 2),
        "recortado": recortado, "primeiro_turno": primeiro_turno,
    }


# ------------------------------------------------------------------ saldo da Caixinha
def saldo_caixinha(turnos, manutencoes, data_ini=None, data_fim=None, moto_ids=None, custos_fn=None):
    """Reserva acumulada (peças e fixos) menos o que a oficina custou, desde o primeiro turno registrado.

    Só conta manutenção a partir do primeiro turno do app, senão o histórico de antes do app esvaziaria o saldo.
    Retorna None se ainda não há turnos.
    """
    ts = [t for t in turnos if _da_moto(t, moto_ids)]
    if not ts:
        return None
    inicio = min(str(t.get("data") or "9999-12-31") for t in ts)

    def reserva(lista):
        return sum(t["km"] * (custos_fn(t)[2] - custos_fn(t)[0]) for t in lista)

    mn = [m for m in manutencoes if _da_moto(m, moto_ids) and str(m.get("data") or "") >= inicio]
    reserva_total = reserva(ts)
    oficina_total = sum(_num(m.get("valor_total")) for m in mn)
    reserva_periodo = reserva(selecionar(ts, data_ini, data_fim))
    oficina_periodo = sum(_num(m.get("valor_total")) for m in selecionar(mn, data_ini, data_fim))
    return {
        "inicio": inicio, "reserva_total": round(reserva_total, 2), "oficina_total": round(oficina_total, 2),
        "saldo": round(reserva_total - oficina_total, 2),
        "reserva_periodo": round(reserva_periodo, 2), "oficina_periodo": round(oficina_periodo, 2),
        "variacao_periodo": round(reserva_periodo - oficina_periodo, 2),
    }
