import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from manutencao import achar_peca, registrar_troca


def moto():
    return {"pecas": [
        {"nome": "Troca de Óleo", "custo": 34.0, "intervalo": 1500, "ultima_troca": 80000},
        {"nome": "Par de Pneus", "custo": 308.0, "intervalo": 30000, "ultima_troca": 68824},
        {"nome": "Pastilha Freio Dianteiro (ESD)", "custo": 60.0, "intervalo": 12000, "ultima_troca": 74545},
        {"nome": "Lona Freio Traseiro", "custo": 60.0, "intervalo": 15000, "ultima_troca": 70050},
    ]}


class TestAcharPeca(unittest.TestCase):
    def test_nome_exato_sem_acento_ou_maiuscula(self):
        self.assertEqual(achar_peca(moto(), "troca de oleo")["nome"], "Troca de Óleo")

    def test_parte_do_nome_so_se_for_unica(self):
        self.assertEqual(achar_peca(moto(), "pneus")["nome"], "Par de Pneus")
        self.assertIsNone(achar_peca(moto(), "freio"))          # pastilha e lona: ambíguo
        self.assertEqual(achar_peca(moto(), "pastilha")["nome"], "Pastilha Freio Dianteiro (ESD)")

    def test_sem_correspondencia_ou_vazio(self):
        self.assertIsNone(achar_peca(moto(), "Outro Serviço / Mão de Obra Avulsa"))
        self.assertIsNone(achar_peca(moto(), ""))
        self.assertIsNone(achar_peca(moto(), None))


class TestRegistrarTroca(unittest.TestCase):
    def test_troca_nova_avanca_e_atualiza_o_custo(self):
        m = moto()
        p = registrar_troca(m, "Troca de Óleo", 81500, 40.0)
        self.assertEqual((p["ultima_troca"], p["custo"]), (81500, 40.0))

    def test_manutencao_antiga_nao_volta_o_desgaste_nem_muda_o_custo(self):
        m = moto()
        registrar_troca(m, "Troca de Óleo", 70000, 99.0)         # lançamento retroativo
        p = m["pecas"][0]
        self.assertEqual(p["ultima_troca"], 80000)
        self.assertEqual(p["custo"], 34.0)

    def test_piloto_nao_altera_o_custo_base(self):
        m = moto()
        registrar_troca(m, "Troca de Óleo", 81500, 40.0, atualizar_custo=False)
        self.assertEqual(m["pecas"][0]["ultima_troca"], 81500)
        self.assertEqual(m["pecas"][0]["custo"], 34.0)

    def test_valor_zero_nao_zera_o_custo(self):
        m = moto()
        registrar_troca(m, "Troca de Óleo", 81500, 0.0)
        self.assertEqual(m["pecas"][0]["custo"], 34.0)

    def test_componente_que_nao_e_peca_nao_faz_nada(self):
        m = moto()
        self.assertIsNone(registrar_troca(m, "Serviço Avulso", 81500, 160.0))
        self.assertEqual([p["ultima_troca"] for p in m["pecas"]], [80000, 68824, 74545, 70050])

    def test_voz_com_nome_parecido(self):
        m = moto()
        registrar_troca(m, "óleo", 81500, 35.0)
        self.assertEqual(m["pecas"][0]["ultima_troca"], 81500)


if __name__ == "__main__":
    unittest.main()
