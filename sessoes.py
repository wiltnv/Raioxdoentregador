"""Sessão persistente ("Manter conectado"): token aleatório no aparelho, só o hash no banco (sem Streamlit)."""
import hashlib
import secrets
from datetime import timedelta

from turnos import agora_utc, parse_iso

DIAS_VALIDADE = 30
RENOVAR_APOS_HORAS = 24


def gerar_token():
    return secrets.token_urlsafe(32)


def hash_token(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def criar_sessao(sb, profile_id, dias=DIAS_VALIDADE):
    """Retorna (token, erro). O token só existe aqui e no aparelho; o banco guarda apenas o hash."""
    token = gerar_token()
    try:
        sb.table("sessoes").insert({
            "profile_id": profile_id,
            "token_hash": hash_token(token),
            "expira_em": (agora_utc() + timedelta(days=dias)).isoformat(),
        }).execute()
        return token, None
    except Exception as e:
        return None, f"Não consegui manter a sessão: {e}"


def validar_sessao(sb, token, agora=None):
    """Retorna a linha da sessão (com profile_id) ou None se não existir ou tiver vencido."""
    if not token or len(str(token)) < 20:
        return None
    agora = agora or agora_utc()
    try:
        res = sb.table("sessoes").select("*").eq("token_hash", hash_token(token)).execute()
        linha = next(iter(res.data or []), None)
        if linha is None:
            return None
        if parse_iso(linha["expira_em"]) <= agora:
            sb.table("sessoes").delete().eq("id", linha["id"]).execute()
            return None
        return linha
    except Exception:
        return None


def renovar_se_preciso(sb, linha, dias=DIAS_VALIDADE, agora=None):
    """Renova a validade a cada uso (no máximo uma vez por dia)."""
    agora = agora or agora_utc()
    try:
        ultimo = parse_iso(linha.get("ultimo_uso") or linha.get("criado_em") or agora)
        if agora - ultimo >= timedelta(hours=RENOVAR_APOS_HORAS):
            sb.table("sessoes").update({
                "ultimo_uso": agora.isoformat(),
                "expira_em": (agora + timedelta(days=dias)).isoformat(),
            }).eq("id", linha["id"]).execute()
            return True
    except Exception:
        pass
    return False


def revogar_sessao(sb, token):
    try:
        sb.table("sessoes").delete().eq("token_hash", hash_token(token)).execute()
        return True
    except Exception:
        return False


def revogar_todas(sb, profile_id):
    try:
        sb.table("sessoes").delete().eq("profile_id", profile_id).execute()
        return True
    except Exception:
        return False
