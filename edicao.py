"""Editar e excluir lançamentos (turnos, abastecimentos, manutenções): regras puras, sem Streamlit.

Princípios
- O custo por km gravado no turno (a "foto" da época) NÃO muda ao editar, a menos que a pessoa peça.
- O hodômetro da moto só sobe; nunca é reduzido sozinho.
- A última troca de uma peça só é recalculada quando o registro editado era a origem dela.
"""
from datetime import datetime, timezone

from calculos_moto import congelar_custos
from ids import garantir_ids
from manutencao import achar_peca
from origens import campos_de_ganho, normalizar_nome
from turnos import validar_encerramento


def agora_iso():
    return datetime.now(timezone.utc).isoformat()


def achar(db, chave, rid):
    return next((r for r in db.get(chave, []) if r.get("id") == rid), None)


def _marcar(registro, editor_email):
    registro["editado_em"] = agora_iso()
    if editor_email:
        registro["editado_por"] = editor_email


def _moto(db, moto_id):
    return next((m for m in db.get("motos", []) if m.get("id") == moto_id), None)


def _subir_hodometro(db, moto_id, valor):
    m = _moto(db, moto_id)
    if m is not None and int(valor) > int(m.get("hodometro", 0) or 0):
        m["hodometro"] = int(valor)


# ---------------------------------------------------------------- descrição
def descrever(registro, chave):
    if chave == "turnos":
        return f"{registro.get('data', '?')} • {registro.get('estabelecimento', '-')} • {registro.get('km', 0)} km • R$ {registro.get('bruto', 0):.2f}"
    if chave == "abastecimentos":
        return f"{registro.get('data', '?')} • {registro.get('posto') or 'posto'} • {registro.get('litros', 0)} L • R$ {registro.get('valor_pago', 0):.2f}"
    return f"{registro.get('data', '?')} • {registro.get('componente', '-')} • {registro.get('hodometro', 0)} km • R$ {registro.get('valor_total', 0):.2f}"


# ---------------------------------------------------------------- turnos
def sobreposicoes(db, turno):
    """Outros turnos da mesma moto cujo intervalo de km se cruza com o deste (aviso, não bloqueia)."""
    ini, fim = turno.get("km_ini"), turno.get("km_fim")
    if ini is None or fim is None:
        return []
    achados = []
    for o in db.get("turnos", []):
        if o is turno or o.get("id") == turno.get("id") or o.get("moto_id") != turno.get("moto_id"):
            continue
        if o.get("km_ini") is None or o.get("km_fim") is None:
            continue
        if max(ini, o["km_ini"]) < min(fim, o["km_fim"]):
            achados.append(o)
    return achados


def editar_turno(db, rid, *, data, km_ini, km_fim, ganho_app, origens, extras, observacao,
                 duracao_min=None, recalcular_custos=False, editor_email=""):
    """Retorna (turno, erro). O custo da época é mantido, salvo `recalcular_custos`."""
    t = achar(db, "turnos", rid)
    if t is None:
        return None, "Turno não encontrado."
    erro = validar_encerramento(km_ini, km_fim)
    if erro:
        return None, erro
    if float(ganho_app or 0) + sum(o["valor"] for o in origens) <= 0:
        return None, "Informe pelo menos um ganho (apps ou uma origem com valor)."
    t.update({
        "data": str(data), "km_ini": int(km_ini), "km_fim": int(km_fim), "km": int(km_fim) - int(km_ini),
        "extras": float(extras or 0), "observacao": (observacao or "").strip(),
    })
    t.update(campos_de_ganho(ganho_app, origens))
    if duracao_min is not None and int(duracao_min) != int(t.get("duracao_min") or 0):
        if int(duracao_min) > 0:
            t["duracao_min"] = int(duracao_min)
        else:
            t.pop("duracao_min", None)
        t.pop("inicio", None)   # horários exatos deixam de valer se a duração foi alterada à mão
        t.pop("fim", None)
    if recalcular_custos:
        moto = _moto(db, t.get("moto_id")) or (db["motos"][0] if db.get("motos") else None)
        if moto is not None:
            t.update(congelar_custos(moto))
    _subir_hodometro(db, t.get("moto_id"), km_fim)
    _marcar(t, editor_email)
    return t, None


# ---------------------------------------------------------------- abastecimentos
def _mais_recente(db, moto_id):
    regs = [r for r in db.get("abastecimentos", []) if r.get("moto_id") == moto_id]
    return max(regs, key=lambda r: (r.get("data", ""), r.get("hodometro", 0)), default=None)


def _sincronizar_preco_gasolina(db, moto_id, afetou_o_ultimo):
    """Se o abastecimento mais recente mudou, o preço da gasolina da moto acompanha (vale só para os próximos turnos)."""
    if not afetou_o_ultimo:
        return
    ultimo = _mais_recente(db, moto_id)
    moto = _moto(db, moto_id)
    if ultimo is not None and moto is not None and float(ultimo.get("preco_litro") or 0) > 0:
        moto["preco_gasolina"] = float(ultimo["preco_litro"])


def editar_abastecimento(db, rid, *, data, posto, hodometro, litros, valor_pago, editor_email=""):
    a = achar(db, "abastecimentos", rid)
    if a is None:
        return None, "Abastecimento não encontrado."
    if float(litros) <= 0 or float(valor_pago) <= 0 or int(hodometro) <= 0:
        return None, "Informe hodômetro, litros e valor maiores que zero."
    era_ultimo = _mais_recente(db, a.get("moto_id")) is a
    a.update({"data": str(data), "posto": (posto or "").strip(), "hodometro": int(hodometro),
              "litros": float(litros), "valor_pago": round(float(valor_pago), 2),
              "preco_litro": round(float(valor_pago) / float(litros), 4)})
    _subir_hodometro(db, a.get("moto_id"), hodometro)
    _sincronizar_preco_gasolina(db, a.get("moto_id"), era_ultimo or _mais_recente(db, a.get("moto_id")) is a)
    _marcar(a, editor_email)
    return a, None


# ---------------------------------------------------------------- manutenções
def _registros_do_componente(db, moto_id, componente):
    alvo = normalizar_nome(componente)
    return [m for m in db.get("manutencoes", [])
            if m.get("moto_id") == moto_id and normalizar_nome(m.get("componente")) == alvo]


def _sincronizar_peca(db, moto_id, componente, hodometro_afetado, novo_hodometro=None):
    """Recalcula a última troca da peça só se o registro alterado era a origem dela (ou se virou o mais novo)."""
    moto = _moto(db, moto_id)
    peca = achar_peca(moto, componente) if moto else None
    if peca is None:
        return
    atual = int(peca.get("ultima_troca") or 0)
    era_origem = hodometro_afetado is not None and int(hodometro_afetado) == atual
    virou_novo = novo_hodometro is not None and int(novo_hodometro) > atual
    if era_origem or virou_novo:
        regs = _registros_do_componente(db, moto_id, componente)
        if regs:
            peca["ultima_troca"] = max(int(r.get("hodometro") or 0) for r in regs)


def editar_manutencao(db, rid, *, data, hodometro, componente, oficina, valor_peca, valor_total, obs, editor_email=""):
    m = achar(db, "manutencoes", rid)
    if m is None:
        return None, "Manutenção não encontrada."
    if int(hodometro) <= 0 or not str(componente or "").strip():
        return None, "Informe o hodômetro e o componente."
    ant_comp, ant_hod, ant_total = m.get("componente"), m.get("hodometro"), float(m.get("valor_total") or 0)
    m.update({"data": str(data), "hodometro": int(hodometro), "componente": componente.strip(),
              "oficina": (oficina or "").strip(), "valor_peca": float(valor_peca or 0),
              "valor_total": float(valor_total or 0), "obs": (obs or "").strip()})
    if normalizar_nome(ant_comp) != normalizar_nome(componente):
        _sincronizar_peca(db, m.get("moto_id"), ant_comp, ant_hod)          # a peça antiga perde esta troca
    _sincronizar_peca(db, m.get("moto_id"), componente, ant_hod if normalizar_nome(ant_comp) == normalizar_nome(componente) else None, hodometro)
    # o custo-base da peça acompanha apenas se esta é a troca mais recente e o valor mudou
    moto = _moto(db, m.get("moto_id"))
    peca = achar_peca(moto, componente) if moto else None
    if peca is not None and float(valor_total or 0) > 0 and float(valor_total) != ant_total:
        regs = _registros_do_componente(db, m.get("moto_id"), componente)
        if all(int(r.get("hodometro") or 0) <= int(hodometro) for r in regs):
            peca["custo"] = float(valor_total)
    _subir_hodometro(db, m.get("moto_id"), hodometro)
    _marcar(m, editor_email)
    return m, None


# ---------------------------------------------------------------- exclusão
def excluir(db, chave, rid):
    """Remove o registro e ajusta os efeitos colaterais. Retorna o registro removido ou None."""
    r = achar(db, chave, rid)
    if r is None:
        return None
    if chave == "abastecimentos":
        era_ultimo = _mais_recente(db, r.get("moto_id")) is r
        db[chave] = [x for x in db[chave] if x is not r]
        _sincronizar_preco_gasolina(db, r.get("moto_id"), era_ultimo)
    elif chave == "manutencoes":
        db[chave] = [x for x in db[chave] if x is not r]
        _sincronizar_peca(db, r.get("moto_id"), r.get("componente"), r.get("hodometro"))
    else:
        db[chave] = [x for x in db[chave] if x is not r]
    return r
