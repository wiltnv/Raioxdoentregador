import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from calculos_moto import (
    calc_custos_moto, congelar_custos, custos_do_turno, migrate_data, get_default_data,
)
import relatorio as R


def moto(**kw):
    m = {
        "id": "m1", "apelido": "Bros", "modelo": "x", "hodometro": 1000, "preco_gasolina": 6.0, "consumo_kml": 30.0,
        "seguro_anual": 0.0, "seguro_mensal": 0.0, "licenciamento_anual": 0.0, "aluguel_semanal": 0.0,
        "franquia_km_semanal": 0.0, "km_excedente_valor": 0.0, "projecao_anual_km": 10000.0,
        "pecas": [{"nome": "Pneu", "custo": 500.0, "intervalo": 10000, "ultima_troca": 0}],
    }
    m.update(kw)
    return m


def estado(turnos, m=None):
    return {"motos": [m or moto()], "moto_ativa_id": "m1", "turnos": turnos, "manutencoes": [], "abastecimentos": []}


def turno_novo(m, km=100, bruto=300.0, extras=0.0):
    t = {"data": "2026-12-02", "moto_id": m["id"], "km": km, "bruto": bruto, "extras": extras,
         "ganho_app": 0.0, "ganho_estab": bruto, "estabelecimento": "X"}
    t.update(congelar_custos(m))
    return t


class TestCongelar(unittest.TestCase):
    def test_congelar_guarda_gasolina_reserva_e_total(self):
        c = congelar_custos(moto())
        self.assertAlmostEqual(c["custo_gas_km"], 0.2)        # 6,00 / 30
        self.assertAlmostEqual(c["custo_reserva_km"], 0.05)   # 500 / 10000
        self.assertAlmostEqual(c["custo_km"], 0.25)

    def test_mudar_preco_nao_altera_turno_antigo(self):
        m = moto()
        t = turno_novo(m, km=100, bruto=300.0)
        antes = custos_do_turno(t, {"m1": m}, m)
        m["preco_gasolina"] = 9.0                     # gasolina sobe depois do lançamento
        m["pecas"][0]["custo"] = 2000.0               # peça fica mais cara
        m["seguro_anual"] = 5000.0
        depois = custos_do_turno(t, {"m1": m}, m)
        self.assertEqual(antes, depois)
        self.assertAlmostEqual(depois[2], 0.25)
        # um turno lançado depois já usa os valores novos
        t2 = turno_novo(m)
        self.assertGreater(t2["custo_km"], 0.25)

    def test_resultado_dos_relatorios_nao_muda_com_o_preco(self):
        m = moto()
        ts = [turno_novo(m, km=100, bruto=300.0, extras=10.0)]
        antes = R.resumo(ts, {"m1": calc_custos_moto(m)[2]})
        m["preco_gasolina"] = 12.0
        depois = R.resumo(ts, {"m1": calc_custos_moto(m)[2]})   # o custo ATUAL da moto mudou
        self.assertEqual(antes["liquido"], depois["liquido"])
        self.assertEqual(antes["despesa"], depois["despesa"])

    def test_turno_sem_registro_usa_a_moto_atual(self):
        m = moto()
        t = {"km": 100, "moto_id": "m1", "bruto": 0}
        self.assertAlmostEqual(custos_do_turno(t, {"m1": m}, m)[2], 0.25)

    def test_turno_com_total_mas_sem_divisao_cai_no_calculo_atual(self):
        m = moto()
        t = {"km": 10, "moto_id": "m1", "custo_km": 0.9}
        self.assertAlmostEqual(custos_do_turno(t, {"m1": m}, m)[2], 0.25)


class TestMigracaoDosTurnosAntigos(unittest.TestCase):
    def test_turno_sem_custo_e_fixado_uma_vez(self):
        m = moto()
        r = migrate_data(estado([{"data": "2026-11-01", "km": 50, "bruto": 100.0, "moto_id": "m1"}], m))
        t = r["turnos"][0]
        self.assertAlmostEqual(t["custo_km"], 0.25)
        self.assertAlmostEqual(t["custo_gas_km"] + t["custo_reserva_km"], t["custo_km"], places=4)
        # preço muda e o estado é carregado de novo: o turno já fixado não se mexe
        r["motos"][0]["preco_gasolina"] = 20.0
        r2 = migrate_data(copy.deepcopy(r))
        self.assertAlmostEqual(r2["turnos"][0]["custo_km"], 0.25)

    def test_turno_com_total_gravado_mantem_o_valor_e_ganha_a_divisao(self):
        m = moto()
        r = migrate_data(estado([{"data": "x", "km": 10, "bruto": 20.0, "moto_id": "m1", "custo_km": 0.2052}], m))
        t = r["turnos"][0]
        self.assertAlmostEqual(t["custo_km"], 0.2052)                       # valor gravado na época
        self.assertAlmostEqual(t["custo_gas_km"] + t["custo_reserva_km"], 0.2052, places=4)
        self.assertGreaterEqual(t["custo_reserva_km"], 0)

    def test_formato_da_v24_com_reserva_gravada(self):
        m = moto()
        r = migrate_data(estado([{"data": "x", "km": 10, "bruto": 20.0, "moto_id": "m1",
                                  "custo_km": 0.3266, "custo_reserva_km": 0.1201}], m))
        t = r["turnos"][0]
        self.assertAlmostEqual(t["custo_reserva_km"], 0.1201)
        self.assertAlmostEqual(t["custo_gas_km"], 0.2065, places=4)

    def test_turno_de_moto_que_nao_existe_usa_a_primeira(self):
        r = migrate_data(estado([{"data": "x", "km": 10, "bruto": 20.0, "moto_id": "apagada"}]))
        self.assertIsNotNone(r["turnos"][0].get("custo_km"))

    def test_migrar_duas_vezes_da_o_mesmo_resultado(self):
        r1 = migrate_data(estado([{"data": "x", "km": 10, "bruto": 20.0, "moto_id": "m1"}]))
        r2 = migrate_data(copy.deepcopy(r1))
        self.assertEqual(r1, r2)


class TestUltimaTroca(unittest.TestCase):
    def test_formato_antigo_ultima_km_vira_ultima_troca(self):
        m = moto(pecas=[{"nome": "Óleo", "custo": 30.0, "intervalo": 1500, "ultima_km": 80346}])
        p = migrate_data(estado([], m))["motos"][0]["pecas"][0]
        self.assertEqual(p["ultima_troca"], 80346)
        self.assertNotIn("ultima_km", p)

    def test_ultima_troca_existente_vence_sobre_ultima_km_antiga(self):
        # caso do backup: ultima_km = hodômetro inicial (lixo), ultima_troca = valor real
        m = moto(pecas=[{"nome": "Óleo", "custo": 30.0, "intervalo": 1500, "ultima_km": 81641, "ultima_troca": 80346}])
        p = migrate_data(estado([], m))["motos"][0]["pecas"][0]
        self.assertEqual(p["ultima_troca"], 80346)
        self.assertNotIn("ultima_km", p)

    def test_moto_do_catalogo_nasce_com_ultima_troca(self):
        from catalogo_motos import criar_moto_do_catalogo
        from calculos_moto import MODELO_INICIAL
        m = criar_moto_do_catalogo("m", "x", MODELO_INICIAL, 15000)
        for p in m["pecas"]:
            self.assertEqual(p["ultima_troca"], 15000)
            self.assertNotIn("ultima_km", p)

    def test_moto_criada_com_km_alto_nao_aparece_vencida(self):
        from catalogo_motos import criar_moto_do_catalogo
        from calculos_moto import MODELO_INICIAL
        m = criar_moto_do_catalogo("m", "x", MODELO_INICIAL, 81000)
        for p in m["pecas"]:
            self.assertLess((m["hodometro"] - p["ultima_troca"]) / p["intervalo"], 1.0)

    def test_estado_padrao_sem_resquicio_do_formato_antigo(self):
        for p in get_default_data()["motos"][0]["pecas"]:
            self.assertIn("ultima_troca", p)
            self.assertNotIn("ultima_km", p)


if __name__ == "__main__":
    unittest.main()
