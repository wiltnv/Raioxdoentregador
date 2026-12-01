import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from catalogo_motos import CATALOGO_MOTOS, criar_moto_do_catalogo
from calculos_moto import get_default_data, migrate_data, calc_custos_moto, MODELO_INICIAL


class TestContaNovaComecaLimpa(unittest.TestCase):
    def test_estado_inicial_sem_historico_nem_locais(self):
        d = get_default_data()
        for chave in ("turnos", "manutencoes", "abastecimentos", "locais"):
            self.assertEqual(d[chave], [], chave)

    def test_moto_inicial_generica_do_catalogo(self):
        m = get_default_data()["motos"][0]
        self.assertEqual(m["id"], "moto_1")
        self.assertEqual(m["modelo"], MODELO_INICIAL)
        self.assertEqual(m["hodometro"], 0)
        self.assertEqual(get_default_data()["moto_ativa_id"], "moto_1")

    def test_pecas_comecam_zeradas_e_sem_desgaste_negativo(self):
        m = get_default_data()["motos"][0]
        self.assertEqual({p["ultima_troca"] for p in m["pecas"]}, {0})
        for p in m["pecas"]:
            self.assertGreaterEqual(m["hodometro"] - p["ultima_troca"], 0)

    def test_custo_inicial_calculavel(self):
        gas, reserva, total = calc_custos_moto(get_default_data()["motos"][0])
        self.assertGreater(total, 0)
        self.assertAlmostEqual(total, gas + reserva)

    def test_nenhum_modelo_do_catalogo_carrega_quilometragem(self):
        for nome, tpl in CATALOGO_MOTOS.items():
            for p in tpl.get("pecas", []):
                self.assertEqual(p["ultima_troca"], 0, f"{nome}: {p['nome']}")

    def test_moto_criada_do_catalogo_usa_o_hodometro_informado(self):
        m = criar_moto_do_catalogo("moto_x", "", MODELO_INICIAL, 12345)
        self.assertEqual({p["ultima_troca"] for p in m["pecas"]}, {12345})

    def test_sem_dados_pessoais_no_estado_inicial(self):
        texto = json.dumps(get_default_data(), ensure_ascii=False)
        for termo in ("Poty", "Amaral", "Mineiro", "Retroativo", "Araras"):
            self.assertNotIn(termo, texto)

    def test_estado_antigo_sem_manutencoes_nao_ganha_historico_de_ninguem(self):
        r = migrate_data({"motos": [{"id": "m1"}], "moto_ativa_id": "m1", "turnos": [], "abastecimentos": []})
        self.assertEqual(r["manutencoes"], [])

    def test_estado_invalido_cai_na_base_limpa(self):
        for lixo in (None, "{nao eh json", 42):
            r = migrate_data(lixo)
            self.assertEqual((r["turnos"], r["manutencoes"]), ([], []))


if __name__ == "__main__":
    unittest.main()
