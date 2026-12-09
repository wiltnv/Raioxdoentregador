"""Identificadores estáveis para os lançamentos (turnos, abastecimentos, manutenções). Sem dependências."""
import hashlib
import json

LISTAS_COM_ID = ("turnos", "abastecimentos", "manutencoes")
_PREFIXO = {"turnos": "t", "abastecimentos": "a", "manutencoes": "m"}


def _hash_do_conteudo(registro):
    base = json.dumps({k: v for k, v in registro.items() if k != "id"},
                      sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]


def garantir_ids(db):
    """Dá um `id` a cada registro que ainda não tem.

    O id vem do conteúdo (e de um contador, se houver registros idênticos), então duas sessões que
    carregam o mesmo estado chegam aos MESMOS ids, sem duplicar nada na mesclagem. Idempotente.
    """
    for chave in LISTAS_COM_ID:
        lista = db.get(chave)
        if not isinstance(lista, list):
            continue
        usados = {r["id"] for r in lista if isinstance(r, dict) and r.get("id")}
        vistos = {}
        for r in lista:
            if not isinstance(r, dict) or r.get("id"):
                continue
            h = _hash_do_conteudo(r)
            n = vistos.get(h, 0)
            vistos[h] = n + 1
            candidato = f"{_PREFIXO[chave]}_{h}" + (f"_{n}" if n else "")
            while candidato in usados:
                n += 1
                candidato = f"{_PREFIXO[chave]}_{h}_{n}"
            r["id"] = candidato
            usados.add(candidato)
    return db
