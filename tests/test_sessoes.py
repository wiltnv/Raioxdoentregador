import copy
import os
import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sessoes as S


class _Res:
    def __init__(self, data):
        self.data = data


class _Q:
    def __init__(self, sb):
        self.sb, self.op, self.payload, self.filtros = sb, None, None, []

    def select(self, c):
        self.op = "select"
        return self

    def insert(self, row):
        self.op, self.payload = "insert", row
        return self

    def update(self, v):
        self.op, self.payload = "update", v
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, c, v):
        self.filtros.append((c, v))
        return self

    def execute(self):
        sb = self.sb
        if sb.falhar:
            raise RuntimeError("falha de rede")
        if self.op == "insert":
            if any(r["token_hash"] == self.payload["token_hash"] for r in sb.rows):
                raise Exception("duplicate key (23505)")
            nova = {"id": str(uuid.uuid4()), "criado_em": datetime.now(timezone.utc).isoformat(), "ultimo_uso": None}
            nova.update(self.payload)
            sb.rows.append(nova)
            return _Res([copy.deepcopy(nova)])
        alvo = [r for r in sb.rows if all(r.get(c) == v for c, v in self.filtros)]
        if self.op == "update":
            for r in alvo:
                r.update(self.payload)
        elif self.op == "delete":
            for r in alvo:
                sb.rows.remove(r)
        return _Res(copy.deepcopy(alvo))


class FakeSB:
    def __init__(self):
        self.rows, self.falhar = [], False

    def table(self, nome):
        assert nome == "sessoes"
        return _Q(self)


class TestSessoes(unittest.TestCase):
    def setUp(self):
        self.sb = FakeSB()

    def test_criar_guarda_so_o_hash(self):
        token, erro = S.criar_sessao(self.sb, "p1")
        self.assertIsNone(erro)
        self.assertGreaterEqual(len(token), 40)
        linha = self.sb.rows[0]
        self.assertEqual(linha["token_hash"], S.hash_token(token))
        self.assertNotIn(token, str(linha))

    def test_tokens_diferentes_a_cada_sessao(self):
        self.assertEqual(len({S.criar_sessao(self.sb, "p1")[0] for _ in range(20)}), 20)

    def test_validar_devolve_o_perfil_certo(self):
        token, _ = S.criar_sessao(self.sb, "p1")
        self.assertEqual(S.validar_sessao(self.sb, token)["profile_id"], "p1")

    def test_token_errado_ou_curto_nao_vale(self):
        S.criar_sessao(self.sb, "p1")
        self.assertIsNone(S.validar_sessao(self.sb, "x" * 50))
        self.assertIsNone(S.validar_sessao(self.sb, "curto"))
        self.assertIsNone(S.validar_sessao(self.sb, ""))
        self.assertIsNone(S.validar_sessao(self.sb, None))

    def test_sessao_vencida_nao_vale_e_e_apagada(self):
        token, _ = S.criar_sessao(self.sb, "p1")
        depois = datetime.now(timezone.utc) + timedelta(days=S.DIAS_VALIDADE + 1)
        self.assertIsNone(S.validar_sessao(self.sb, token, agora=depois))
        self.assertEqual(self.sb.rows, [])

    def test_renova_depois_de_um_dia_de_uso(self):
        token, _ = S.criar_sessao(self.sb, "p1")
        linha = S.validar_sessao(self.sb, token)
        self.assertFalse(S.renovar_se_preciso(self.sb, linha))     # acabou de criar: não renova
        amanha = datetime.now(timezone.utc) + timedelta(hours=S.RENOVAR_APOS_HORAS + 1)
        antes = self.sb.rows[0]["expira_em"]
        self.assertTrue(S.renovar_se_preciso(self.sb, linha, agora=amanha))
        self.assertGreater(S.parse_iso(self.sb.rows[0]["expira_em"]), S.parse_iso(antes))

    def test_revogar_uma_e_todas(self):
        t1, _ = S.criar_sessao(self.sb, "p1")
        t2, _ = S.criar_sessao(self.sb, "p1")
        t3, _ = S.criar_sessao(self.sb, "p2")
        S.revogar_sessao(self.sb, t1)
        self.assertIsNone(S.validar_sessao(self.sb, t1))
        self.assertIsNotNone(S.validar_sessao(self.sb, t2))
        S.revogar_todas(self.sb, "p1")
        self.assertIsNone(S.validar_sessao(self.sb, t2))
        self.assertIsNotNone(S.validar_sessao(self.sb, t3))

    def test_falha_de_rede_nao_quebra(self):
        self.sb.falhar = True
        token, erro = S.criar_sessao(self.sb, "p1")
        self.assertIsNone(token)
        self.assertIn("Não consegui", erro)
        self.assertIsNone(S.validar_sessao(self.sb, "x" * 50))
        self.assertFalse(S.revogar_sessao(self.sb, "x" * 50))


if __name__ == "__main__":
    unittest.main()
