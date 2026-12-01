"""Equipe da empresa: remover piloto e checar se o acesso continua valendo (sem Streamlit)."""


def state_key_pessoal(email):
    return f"user_{email.strip().lower().replace('@', '_').replace('.', '_')}"


def remover_piloto(sb, empresa_id, profile_id):
    """Exclui a conta do piloto. Retorna (linha_do_piloto, erro).

    Regra: sem acesso e sem conta ativa. Se ele quiser voltar a usar o app, cria uma conta nova
    (o e-mail fica livre; como piloto, precisa de um convite novo). Os turnos que ele lançou ficam
    no histórico da empresa com o nome e o e-mail da época. Só age em piloto DESTA empresa.
    """
    try:
        res = (sb.table("profiles").select("id, email, nome")
               .eq("id", profile_id).eq("empresa_id", empresa_id).eq("papel", "piloto").execute())
        linha = next(iter(res.data or []), None)
        if not linha:
            return None, "Piloto não encontrado nesta empresa."
        # turno que ficou aberto deixa de contar como "em turno agora"
        sb.table("turnos_abertos").delete().eq("profile_id", profile_id).is_("encerrado_em", "null").execute()
        (sb.table("profiles").delete()
         .eq("id", profile_id).eq("empresa_id", empresa_id).eq("papel", "piloto").execute())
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
