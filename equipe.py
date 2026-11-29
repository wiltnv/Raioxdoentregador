"""Equipe da empresa: desvincular piloto e checar se o acesso continua valendo (sem Streamlit)."""


def state_key_pessoal(email):
    return f"user_{email.strip().lower().replace('@', '_').replace('.', '_')}"


def desvincular_piloto(sb, empresa_id, profile_id):
    """Tira o piloto da empresa. Retorna (linha_do_piloto, erro).

    Regra: ele perde o acesso aos dados da empresa e vira uma conta de autônomo com dados próprios
    (vazios). Os turnos que lançou continuam no histórico da empresa. Só age em piloto DESTA empresa.
    """
    try:
        res = (sb.table("profiles").select("id, email, nome")
               .eq("id", profile_id).eq("empresa_id", empresa_id).eq("papel", "piloto").execute())
        linha = next(iter(res.data or []), None)
        if not linha:
            return None, "Piloto não encontrado nesta empresa."
        sb.table("profiles").update({
            "empresa_id": None,
            "papel": "autonomo",
            "state_key": state_key_pessoal(linha["email"]),
        }).eq("id", profile_id).eq("empresa_id", empresa_id).execute()
        # turno que ficou aberto deixa de contar como "em turno agora"
        sb.table("turnos_abertos").delete().eq("profile_id", profile_id).is_("encerrado_em", "null").execute()
        return linha, None
    except Exception as e:
        return None, f"Não consegui remover o piloto: {e}"


def soltar_motos(db, email):
    """Motos atribuídas a esse e-mail ficam sem responsável. Retorna quantas foram soltas."""
    soltas = 0
    for m in db["motos"]:
        if m.get("piloto_email") == email:
            m["piloto_email"] = ""
            soltas += 1
    return soltas


def acesso_vigente(sb, perfil):
    """False se o perfil deixou de ser piloto desta empresa (ex.: o gestor removeu).

    Erro de rede não derruba ninguém: nesse caso devolve True.
    """
    try:
        res = sb.table("profiles").select("empresa_id, papel").eq("id", perfil["id"]).execute()
        linha = next(iter(res.data or []), None)
        if not linha:
            return False
        return linha.get("papel") == perfil.get("papel") and linha.get("empresa_id") == perfil.get("empresa_id")
    except Exception:
        return True
