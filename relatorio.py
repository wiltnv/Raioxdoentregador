"""Visão gerencial: filtros, comparativos por moto / piloto / cliente e destaques (sem Streamlit)."""
from datetime import timedelta

from origens import origens_do_turno, normalizar_nome

MIN_DURACAO_LIQ_HORA = 10  # turnos mais curtos distorcem o líquido por hora
MIN_KM_COMPARACAO = 50     # menos km que isso não serve para comparar motos
DIFERENCA_MINIMA_MOTOS = 1.05  # só aponta a moto mais cara se custar 5% a mais


# ---------- período ----------
PERIODOS = ["Este mês", "Últimos 7 dias", "Mês passado", "Todos", "Personalizado"]


def intervalo_periodo(opcao, hoje):
    """Retorna (data_ini, data_fim) como 'AAAA-MM-DD' ou None para aberto. 'Personalizado' é tratado pela tela."""
    if opcao == "Últimos 7 dias":
        return (hoje - timedelta(days=6)).isoformat(), hoje.isoformat()
    if opcao == "Este mês":
        return hoje.replace(day=1).isoformat(), hoje.isoformat()
    if opcao == "Mês passado":
        fim = hoje.replace(day=1) - timedelta(days=1)
        return fim.replace(day=1).isoformat(), fim.isoformat()
    return None, None


# ---------- identidade e custo ----------
def chave_piloto(t):
    if t.get("piloto_email"):
        return t["piloto_email"]
    if t.get("piloto"):
        return f"nome:{t['piloto']}"
    return "sem_piloto"


def criar_chave_piloto(turnos):
    """Chave de piloto que une turnos antigos (só com nome) ao piloto de mesmo nome que tem e-mail.

    Só une quando o nome aponta para um único e-mail; se houver dois e-mails com o mesmo nome,
    os turnos antigos ficam separados, para não misturar duas pessoas.
    """
    por_nome = {}
    for t in turnos:
        if t.get("piloto_email") and t.get("piloto"):
            por_nome.setdefault(normalizar_nome(t["piloto"]), set()).add(t["piloto_email"])
    unico = {n: next(iter(e)) for n, e in por_nome.items() if len(e) == 1}

    def chave(t):
        if t.get("piloto_email"):
            return t["piloto_email"]
        return unico.get(normalizar_nome(t.get("piloto")), chave_piloto(t))
    return chave


def rotulo_piloto(t):
    return t.get("piloto") or "Sem piloto"


def _custo_km_do_turno(t, custos_km, custo_padrao):
    """Custo por km da ÉPOCA do lançamento. Só usa o da moto atual se o turno não tiver o registro."""
    if t.get("custo_km") is not None:
        return float(t["custo_km"])
    return custos_km.get(t.get("moto_id"), custo_padrao)


def despesa_turno(t, custos_km, custo_padrao=0.0):
    """Custo dos km (pelo custo por km gravado no turno) + gastos extras do dia."""
    return t["km"] * _custo_km_do_turno(t, custos_km, custo_padrao) + t.get("extras", 0.0)


def liquido_turno(t, custos_km, custo_padrao=0.0):
    return t["bruto"] - despesa_turno(t, custos_km, custo_padrao)


def _ids_origem(t):
    return {(o.get("local_id") or f"nome:{o['local']}") for o in origens_do_turno(t)}


# ---------- filtros ----------
def filtrar_turnos(turnos, data_ini=None, data_fim=None, moto_ids=None, pilotos=None, locais=None, chave_piloto_fn=None):
    """Cada filtro None = sem filtro. `pilotos` usa a chave de piloto; `locais` usa local_id (ou nome:...)."""
    chave_p = chave_piloto_fn or chave_piloto
    saida = []
    for t in turnos:
        if data_ini and t["data"] < data_ini:
            continue
        if data_fim and t["data"] > data_fim:
            continue
        if moto_ids is not None and t.get("moto_id") not in moto_ids:
            continue
        if pilotos is not None and chave_p(t) not in pilotos:
            continue
        if locais is not None and not (_ids_origem(t) & set(locais)):
            continue
        saida.append(t)
    return saida


# ---------- agregação ----------
def _linha(grupo, acum):
    km, bruto = acum["km"], acum["bruto"]
    desp = acum["km_custo"] + acum["extras"]
    liq = bruto - desp
    return {
        "grupo": grupo,
        "turnos": acum["turnos"],
        "km": km,
        "bruto": round(bruto, 2),
        "gastos": round(acum["extras"], 2),
        "despesa": round(desp, 2),
        "liquido": round(liq, 2),
        "ganho_km": round(bruto / km, 3) if km > 0 else None,
        "custo_km": round(acum["km_custo"] / km, 3) if km > 0 else None,  # só da moto, sem os gastos do dia
        "pct_despesa": round(desp / bruto * 100, 1) if bruto > 0 else None,
        "liq_h": round(acum["liq_h_valor"] / (acum["minutos"] / 60.0), 2) if acum["minutos"] > 0 else None,
    }


def _novo():
    return {"turnos": 0, "km": 0.0, "bruto": 0.0, "km_custo": 0.0, "extras": 0.0, "minutos": 0.0, "liq_h_valor": 0.0}


def _componentes(t, custos_km, custo_padrao):
    """(custo dos km pela moto, gastos extras do dia)."""
    return t["km"] * _custo_km_do_turno(t, custos_km, custo_padrao), t.get("extras", 0.0)


def _somar(acum, t, custos_km, custo_padrao):
    custo_km, extras = _componentes(t, custos_km, custo_padrao)
    acum["turnos"] += 1
    acum["km"] += t["km"]
    acum["bruto"] += t["bruto"]
    acum["km_custo"] += custo_km
    acum["extras"] += extras
    dur = t.get("duracao_min") or 0
    if dur >= MIN_DURACAO_LIQ_HORA:
        acum["minutos"] += dur
        acum["liq_h_valor"] += t["bruto"] - (custo_km + extras)


def resumo(turnos, custos_km, custo_padrao=0.0):
    acum = _novo()
    for t in turnos:
        _somar(acum, t, custos_km, custo_padrao)
    return _linha("Total", acum)


def agrupar(turnos, custos_km, chave_fn, rotulo_fn, custo_padrao=0.0):
    grupos, rotulos = {}, {}
    for t in turnos:
        k = chave_fn(t)
        grupos.setdefault(k, _novo())
        rotulos[k] = rotulo_fn(t)
        _somar(grupos[k], t, custos_km, custo_padrao)
    linhas = [_linha(rotulos[k], a) for k, a in grupos.items()]
    return sorted(linhas, key=lambda r: r["bruto"], reverse=True)


def agrupar_por_cliente(turnos, custos_km, nomes_atuais=None, custo_padrao=0.0):
    """Divide km e despesa de cada turno entre as origens, proporcionalmente ao valor de cada uma.

    Com uma só origem no turno o resultado é exato; com várias é uma estimativa.
    `nomes_atuais`: {local_id: nome atual}. Sem ele, usa o nome gravado no turno.
    """
    nomes_atuais = nomes_atuais or {}
    grupos, rotulos = {}, {}
    for t in turnos:
        origens = origens_do_turno(t)
        total = sum(o["valor"] for o in origens)
        if total <= 0:
            continue
        custo_km, extras = _componentes(t, custos_km, custo_padrao)
        for o in origens:
            k = o.get("local_id") or f"nome:{o['local']}"
            share = o["valor"] / total
            a = grupos.setdefault(k, _novo())
            rotulos[k] = nomes_atuais.get(o.get("local_id"), o["local"])
            a["turnos"] += 1
            a["km"] += t["km"] * share
            a["bruto"] += o["valor"]
            a["km_custo"] += custo_km * share
            a["extras"] += extras * share
    linhas = [_linha(rotulos[k], a) for k, a in grupos.items()]
    for l in linhas:
        l["km"] = round(l["km"], 1)
        l["liq_h"] = None  # sem sentido por cliente
    return sorted(linhas, key=lambda r: r["bruto"], reverse=True)


# ---------- destaques ----------
def destaques(linhas_moto, linhas_piloto, linhas_cliente):
    """Lista de (tipo, texto): tipo 'info' ou 'alerta'. Só aponta o que tem base para comparar."""
    achados = []
    motos = [l for l in linhas_moto if l["custo_km"] is not None and l["km"] >= MIN_KM_COMPARACAO]
    if len(motos) >= 2:
        pior = max(motos, key=lambda l: l["custo_km"])
        melhor = min(motos, key=lambda l: l["custo_km"])
        if pior["custo_km"] > melhor["custo_km"] * DIFERENCA_MINIMA_MOTOS:
            achados.append(("info", f"🏍️ Moto mais cara por km: **{pior['grupo']}** (R$ {pior['custo_km']:.3f}/km "
                                    f"contra R$ {melhor['custo_km']:.3f}/km de {melhor['grupo']}; combustível, peças e custos fixos)."))
    pilotos = [l for l in linhas_piloto if l["liq_h"] is not None]
    if len(pilotos) >= 2:
        melhor = max(pilotos, key=lambda l: l["liq_h"])
        achados.append(("info", f"⏱️ Melhor líquido por hora: **{melhor['grupo']}** (R$ {melhor['liq_h']:.2f}/h, só turnos com Iniciar/Encerrar)."))
    prejuizo = [l for l in linhas_cliente if l["bruto"] > 0 and l["liquido"] < 0]
    if prejuizo:
        nomes = ", ".join(f"**{l['grupo']}**" for l in prejuizo)
        achados.append(("alerta", f"⚠️ Ganho por km abaixo do custo (líquido negativo): {nomes}. Vale rever o valor cobrado."))
    return achados


# ---------- detalhe para exportar ----------
def linhas_detalhe(turnos, custos_km, nomes_motos, custo_padrao=0.0):
    saida = []
    for t in sorted(turnos, key=lambda x: (x["data"], x.get("inicio") or "")):
        desp = despesa_turno(t, custos_km, custo_padrao)
        saida.append({
            "data": t["data"],
            "moto": nomes_motos.get(t.get("moto_id"), "-"),
            "piloto": rotulo_piloto(t),
            "origem": t.get("estabelecimento", ""),
            "km": t["km"],
            "duracao_min": t.get("duracao_min") or "",
            "bruto": round(t["bruto"], 2),
            "gastos": round(t.get("extras", 0.0), 2),
            "despesa_total": round(desp, 2),
            "liquido": round(t["bruto"] - desp, 2),
            "observacao": t.get("observacao", "") or "",
        })
    return saida
