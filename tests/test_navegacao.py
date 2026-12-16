import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import navegacao as N


class TestTelasPorPerfil(unittest.TestCase):
    def test_autonomo_e_gestor_tem_as_cinco_telas(self):
        for papel in ("autonomo", "gestor"):
            self.assertEqual(N.telas_do_papel(papel), ["hoje", "lancar", "orcar", "paineis", "moto"])

    def test_piloto_nao_tem_paineis(self):
        self.assertEqual(N.telas_do_papel("piloto"), ["hoje", "lancar", "orcar", "moto"])

    def test_rotulos(self):
        self.assertEqual(N.rotulo_tela("hoje", "autonomo"), "🏠 Hoje")
        self.assertEqual(N.rotulo_tela("moto", "autonomo"), "🏍️ Moto")
        self.assertEqual(N.rotulo_tela("moto", "gestor"), "🏍️ Frota")
        self.assertEqual(N.rotulo_tela("moto", "piloto"), "🏍️ Moto")
        rotulos = [N.rotulo_tela(t, "autonomo") for t in N.TELAS]
        self.assertEqual(len(set(rotulos)), len(rotulos))

    def test_tela_invalida_ou_proibida_volta_para_hoje(self):
        self.assertEqual(N.normalizar_tela(None, "autonomo"), "hoje")
        self.assertEqual(N.normalizar_tela("xyz", "gestor"), "hoje")
        self.assertEqual(N.normalizar_tela("paineis", "piloto"), "hoje")
        self.assertEqual(N.normalizar_tela("paineis", "autonomo"), "paineis")
        self.assertEqual(N.normalizar_tela("moto", "piloto"), "moto")

    def test_sub_de_lancar(self):
        self.assertEqual(N.normalizar_sub(None), "turno")
        self.assertEqual(N.normalizar_sub("qualquer"), "turno")
        for sub in N.SUBS_LANCAR:
            self.assertEqual(N.normalizar_sub(sub), sub)
            self.assertTrue(N.rotulo_sub(sub))


class TestIrPara(unittest.TestCase):
    def test_troca_a_tela_e_o_tipo_de_lancamento(self):
        estado = {}
        N.ir_para(estado, "lancar", "abastecimento")
        self.assertEqual(estado, {"tela_atual": "lancar", "lancar_sub": "abastecimento"})

    def test_sem_sub_nao_mexe_no_tipo_de_lancamento(self):
        estado = {"tela_atual": "hoje", "lancar_sub": "voz"}
        N.ir_para(estado, "orcar")
        self.assertEqual(estado, {"tela_atual": "orcar", "lancar_sub": "voz"})


if __name__ == "__main__":
    unittest.main()
