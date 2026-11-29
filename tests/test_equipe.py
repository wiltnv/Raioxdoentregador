import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import equipe as E


class _Res:
    def __init__(self, data):
        self.data = data


class _Q:
    def __init__(self, sb, nome):
        self.sb, self.nome, self.op, self.payload, self.filtros = sb, nome, None, None, []

    def select(self, cols):
        self.op = "select"
        return self

    def update(self, vals):
        self.op, self.payload = "update", vals
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, c, v):
        self.filtros.append((c, "eq", v))
        return self

    def is_(self, c, v):
        self.filtros.append((c, "is", v))
        return self

    def _casa(self, r):
        for c, tipo, v in self.filtros:
            if tipo == "eq" and r.get(c) != v:
                return False
            if tipo == "is" and v == "null" and r.get(c) is not None:
                return False
        return True

    def execute(self):
        if self.sb.falhar:
            raise RuntimeError("falha de rede")
        rows = self.sb.tabelas[self.nome]
        alvo = [r for r in rows if self._casa(r)]
        if self.op == "update":
            for r in alvo:
                r.update(self.payload)
        elif self.op == "delete":
            for r in alvo:
                rows.remove(r)
        return _Res(copy.deepcopy(alvo))


class FakeSB:
    def __init__(self):
        self.falhar = False
        self.tabelas = {
            "profiles": [
                {"id": "g1", "email": "will@x.com", "nome": "William", "papel": "gestor", "empresa_id": "emp1", "state_key": "empresa_emp1"},
                {"id": "p1", "email": "Zezinho@Gmail.com", "nome": "Zezinho", "papel": "piloto", "empresa_id": "emp1", "state_key": "empresa_emp1"},
                {"id": "p2", "email": "dito@x.com", "nome": "Dito", "papel": "piloto", "empresa_id": "emp2", "state_key": "empresa_emp2"},
            ],
            "turnos_abertos": [
                {"id": "t1", "profile_id": "p1", "encerrado_em": None},
                {"id": "t2", "profile_id": "p2", "encerrado_em": None},
            ],
        }

    def table(self, nome):
        return _Q(self, nome)

    def perfil(self, pid):
        return next(r for r in self.tabelas["profiles"] if r["id"] == pid)


class TestRemover(unittest.TestCase):
    def setUp(self):
        self.sb = FakeSB()

    def ids_perfis(self):
        return [p["id"] for p in self.sb.tabelas["profiles"]]

    def test_state_key_pessoal_igual_ao_do_cadastro(self):
        self.assertEqual(E.state_key_pessoal(" Fulano@Gmail.com "), "user_fulano_gmail_com")

    def test_remove_e_exclui_a_conta(self):
        linha, erro = E.remover_piloto(self.sb, "emp1", "p1")
        self.assertIsNone(erro)
        self.assertEqual(linha["nome"], "Zezinho")
        self.assertEqual(self.ids_perfis(), ["g1", "p2"])

    def test_email_fica_livre_para_novo_cadastro(self):
        E.remover_piloto(self.sb, "emp1", "p1")
        self.assertFalse(any(p["email"].lower() == "zezinho@gmail.com" for p in self.sb.tabelas["profiles"]))

    def test_turno_aberto_do_piloto_some(self):
        E.remover_piloto(self.sb, "emp1", "p1")
        self.assertEqual([t["id"] for t in self.sb.tabelas["turnos_abertos"]], ["t2"])  # o de outro piloto continua

    def test_nao_mexe_em_piloto_de_outra_empresa(self):
        linha, erro = E.remover_piloto(self.sb, "emp1", "p2")
        self.assertIsNone(linha)
        self.assertIn("não encontrado", erro)
        self.assertIn("p2", self.ids_perfis())
        self.assertEqual(len(self.sb.tabelas["turnos_abertos"]), 2)

    def test_nao_remove_gestor(self):
        linha, erro = E.remover_piloto(self.sb, "emp1", "g1")
        self.assertIsNone(linha)
        self.assertIn("g1", self.ids_perfis())

    def test_falha_de_rede_devolve_erro_e_nao_apaga(self):
        self.sb.falhar = True
        linha, erro = E.remover_piloto(self.sb, "emp1", "p1")
        self.assertIsNone(linha)
        self.assertIn("Não consegui", erro)
        self.assertIn("p1", self.ids_perfis())


class TestSoltarMotos(unittest.TestCase):
    def test_solta_so_as_motos_do_piloto(self):
        db = {"motos": [{"id": "a", "piloto_email": "z@x.com"}, {"id": "b", "piloto_email": "d@x.com"}, {"id": "c"}]}
        self.assertEqual(E.soltar_motos(db, "z@x.com"), 1)
        self.assertEqual([m.get("piloto_email") for m in db["motos"]], ["", "d@x.com", None])


class TestAcessoVigente(unittest.TestCase):
    def setUp(self):
        self.sb = FakeSB()
        self.perfil = {"id": "p1", "papel": "piloto", "empresa_id": "emp1"}

    def test_acesso_normal(self):
        self.assertTrue(E.acesso_vigente(self.sb, self.perfil))

    def test_depois_de_removido_perde_o_acesso(self):
        E.remover_piloto(self.sb, "emp1", "p1")
        self.assertFalse(E.acesso_vigente(self.sb, self.perfil))

    def test_perfil_inexistente(self):
        self.assertFalse(E.acesso_vigente(self.sb, {"id": "zz", "papel": "piloto", "empresa_id": "emp1"}))

    def test_erro_de_rede_nao_derruba_ninguem(self):
        self.sb.falhar = True
        self.assertTrue(E.acesso_vigente(self.sb, self.perfil))


if __name__ == "__main__":
    unittest.main()
