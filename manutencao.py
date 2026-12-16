"""Troca de peça: atualiza a última troca sem nunca voltar atrás (sem Streamlit)."""
from origens import normalizar_nome


def achar_peca(moto, componente):
    """Peça da moto com esse nome (ignora maiúsculas e acentos). Se não for exato, só aceita parte do nome quando houver uma única."""
    alvo = normalizar_nome(componente)
    if not alvo:
        return None
    pecas = [p for p in moto.get("pecas", []) if isinstance(p, dict)]
    exatas = [p for p in pecas if normalizar_nome(p.get("nome")) == alvo]
    if len(exatas) == 1:
        return exatas[0]
    parecidas = [p for p in pecas
                 if alvo in normalizar_nome(p.get("nome")) or normalizar_nome(p.get("nome")) in alvo]
    return parecidas[0] if len(parecidas) == 1 else None


def registrar_troca(moto, componente, hodometro, valor_total=0.0, atualizar_custo=True):
    """Marca a peça como trocada neste km. Retorna a peça, ou None se o componente não for uma peça da moto.

    - A última troca só avança: lançar uma manutenção antiga não volta o desgaste.
    - O custo-base da peça só é atualizado se esta for a troca mais recente.
    """
    p = achar_peca(moto, componente)
    if p is None:
        return None
    anterior = int(p.get("ultima_troca") or 0)
    hodometro = int(hodometro)
    mais_recente = hodometro >= anterior
    p["ultima_troca"] = max(anterior, hodometro)
    if atualizar_custo and mais_recente and valor_total and float(valor_total) > 0:
        p["custo"] = float(valor_total)
    return p


def pecas_em_atencao(moto, limite=85.0):
    """[(nome, % de desgaste)] das peças no limite ou acima dele, da mais gasta para a menos gasta."""
    hodometro = int(moto.get("hodometro") or 0)
    saida = []
    for p in moto.get("pecas", []):
        intervalo = float(p.get("intervalo") or 0)
        if intervalo <= 0:
            continue
        pct = (hodometro - int(p.get("ultima_troca") or 0)) / intervalo * 100
        if pct >= limite:
            saida.append((p["nome"], pct))
    return sorted(saida, key=lambda x: -x[1])
