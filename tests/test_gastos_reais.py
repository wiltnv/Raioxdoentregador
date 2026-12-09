import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gastos_reais as G
import relatorio as R


def custos(t):
    return (t.get("custo_gas_km", 0.2), t.get("custo_reserva_km", 0.1), t.get("custo_km", 0.3))


def turno(data="2026-11-10", moto="m1", km=100, bruto=200.0, extras=0.0, **kw):
    t = {"data": data, "moto_id": moto, "km": km, "bruto": bruto, "extras": extras,
         "custo_gas_km": 0.2, "custo_reserva_km": 0.1, "custo_km": 0.3}
    t.update(kw)
    return t


def abast(data, hod, litros, valor=None, moto="m1"):
    return {"data": data, "hodometro": hod, "litros": litros, "valor_pago": valor if valor is not None else litros * 6.0, "moto_id": moto}


def manut(data, hod, comp, total, peca=None, oficina="X", moto="m1"):
    return {"data": data, "hodometro": hod, "componente": comp, "valor_total": total,
            "valor_peca": total if peca is None else peca, "oficina": oficina, "moto_id": moto}


MOTOS = [{"id": "m1", "apelido": "Bros", "consumo_kml": 30.0}, {"id": "m2", "apelido": "Fazer", "consumo_kml": 35.0}]


class TestConsumoReal(unittest.TestCase):
    def lista(self):
        return [abast("2026-11-01", 1000, 10), abast("2026-11-05", 1250, 10),
                abast("2026-11-10", 1500, 10), abast("2026-11-20", 1600, 5)]

    def test_media_de_todos_os_intervalos(self):
        km, litros, kml, desc = G.consumo_real(self.lista())
        self.assertEqual((km, litros, desc), (600, 25, 0))
        self.assertAlmostEqual(kml, 24.0)

    def test_so_entram_intervalos_que_terminam_no_periodo(self):
        km, litros, kml, _ = G.consumo_real(self.lista(), data_ini="2026-11-10")
        self.assertEqual((km, litros), (350, 15))
        self.assertAlmostEqual(kml, 350 / 15)

    def test_ordem_da_lista_nao_importa(self):
        invertida = list(reversed(self.lista()))
        self.assertEqual(G.consumo_real(invertida)[:3], G.consumo_real(self.lista())[:3])

    def test_um_abastecimento_so_nao_da_media(self):
        self.assertEqual(G.consumo_real([abast("2026-11-01", 1000, 10)])[2], None)
        self.assertEqual(G.consumo_real([])[2], None)

    def test_dados_impossiveis_sao_descartados(self):
        lista = [abast("2026-11-01", 1000, 10), abast("2026-11-02", 1000, 10),     # km zero
                 abast("2026-11-03", 3000, 5),                                       # 400 km/L
                 abast("2026-11-04", 3250, 10)]                                      # 25 km/L: vale
        km, litros, kml, desc = G.consumo_real(lista)
        self.assertEqual(desc, 2)
        self.assertAlmostEqual(kml, 25.0)


class TestCombustivel(unittest.TestCase):
    def setUp(self):
        self.ab = [abast("2026-11-01", 1000, 10, 58.0), abast("2026-11-05", 1250, 10, 60.0), abast("2026-11-06", 500, 8, 50.0, "m2")]
        self.ts = [turno(km=100), turno("2026-11-08", km=50, moto="m2")]

    def test_linhas_por_moto_e_total(self):
        linhas, total = G.combustivel(self.ab, self.ts, MOTOS, custos_fn=custos)
        bros = linhas[0]
        self.assertEqual((bros["moto"], bros["abastecimentos"], bros["litros"], bros["gasto"]), ("Bros", 2, 20.0, 118.0))
        self.assertAlmostEqual(bros["preco_litro"], 5.9)
        self.assertAlmostEqual(bros["kml_real"], 25.0)
        self.assertEqual((bros["estimado"], bros["diferenca"]), (20.0, 98.0))
        self.assertEqual((total["abastecimentos"], total["gasto"], total["litros"]), (3, 168.0, 28.0))
        self.assertEqual(total["estimado"], 30.0)

    def test_filtro_de_moto_e_periodo(self):
        linhas, total = G.combustivel(self.ab, self.ts, MOTOS, "2026-11-05", "2026-11-30", {"m1"}, custos)
        self.assertEqual([l["moto"] for l in linhas], ["Bros"])
        self.assertEqual((total["abastecimentos"], total["gasto"]), (1, 60.0))

    def test_sem_abastecimento_nao_quebra(self):
        linhas, total = G.combustivel([], self.ts, MOTOS, custos_fn=custos)
        self.assertEqual((total["gasto"], total["preco_litro"], total["kml_real"]), (0.0, None, None))


class TestOficina(unittest.TestCase):
    def setUp(self):
        self.mn = [manut("2026-11-01", 900, "Troca de Óleo", 30.0, oficina="Amaral"),
                   manut("2026-10-01", 500, "Troca de Óleo", 25.0, oficina="Amaral"),
                   manut("2026-09-18", 800, "Par de Pneus", 308.0, peca=288.0, oficina="Poty"),
                   manut("2026-11-20", 950, "Outro Serviço", 160.0, peca=0.0, oficina=""),
                   manut("2026-11-21", 100, "Óleo", 40.0, moto="m2")]

    def test_totais_e_separacao_peca_mao_de_obra(self):
        r = G.oficina(self.mn, {"m1": "Bros", "m2": "Fazer"})
        self.assertEqual((r["total"], r["servicos"]), (563.0, 5))
        self.assertEqual(r["pecas"], 30 + 25 + 288 + 0 + 40)
        self.assertEqual(r["mao_de_obra"], 20.0 + 160.0)           # 308-288 e o serviço sem peça

    def test_por_componente_e_por_oficina(self):
        r = G.oficina(self.mn, {"m1": "Bros", "m2": "Fazer"}, moto_ids={"m1"})
        pneus = next(l for l in r["por_componente"] if l["componente"] == "Par de Pneus")
        self.assertEqual((pneus["servicos"], pneus["total"], pneus["ultimo_km"]), (1, 308.0, 800))
        oleo = next(l for l in r["por_componente"] if l["componente"] == "Troca de Óleo")
        self.assertEqual((oleo["servicos"], oleo["total"], oleo["media"], oleo["ultimo_km"], oleo["ultima_data"]), (2, 55.0, 27.5, 900, "2026-11-01"))
        self.assertEqual(r["por_componente"][0]["componente"], "Par de Pneus")          # ordenado por valor
        self.assertIn("Não informada", [o["oficina"] for o in r["por_oficina"]])

    def test_periodo_e_vazio(self):
        r = G.oficina(self.mn, {"m1": "Bros"}, "2026-11-01", "2026-11-30", {"m1"})
        self.assertEqual((r["servicos"], r["total"]), (2, 190.0))
        vazio = G.oficina([], {})
        self.assertEqual((vazio["total"], vazio["por_componente"]), (0.0, []))


class TestCaixa(unittest.TestCase):
    def test_caixa_real_contra_lucro_estimado(self):
        ts = [turno(km=100, bruto=200.0, extras=10.0)]
        c = G.caixa(ts, [abast("2026-11-10", 950, 10, 55.0)], [manut("2026-11-12", 900, "Óleo", 30.0)], custos_fn=custos)
        self.assertEqual((c["entradas"], c["extras"], c["combustivel_real"], c["oficina_real"]), (200.0, 10.0, 55.0, 30.0))
        self.assertEqual((c["combustivel_estimado"], c["reserva_estimada"]), (20.0, 10.0))
        self.assertEqual((c["caixa_real"], c["lucro_estimado"], c["diferenca"]), (105.0, 160.0, -55.0))

    def test_lucro_estimado_fecha_com_o_relatorio(self):
        ts = [turno(km=100, bruto=200.0, extras=10.0), turno("2026-11-11", km=80, bruto=150.0, custo_km=0.3129)]
        c = G.caixa(ts, [], [], custos_fn=custos)
        self.assertAlmostEqual(c["lucro_estimado"], R.resumo(ts, {})["liquido"], places=2)

    def test_filtros_de_moto_e_periodo(self):
        ts = [turno(), turno("2026-12-02", moto="m2", bruto=500.0)]
        c = G.caixa(ts, [], [], "2026-11-01", "2026-11-30", {"m1"}, custos)
        self.assertEqual((c["turnos"], c["entradas"]), (1, 200.0))

    def test_sem_nada(self):
        c = G.caixa([], [], [], custos_fn=custos)
        self.assertEqual((c["entradas"], c["caixa_real"], c["lucro_estimado"]), (0.0, 0.0, 0.0))

    def test_gastos_de_antes_do_primeiro_turno_ficam_de_fora(self):
        ts = [turno("2026-11-10", km=100, bruto=200.0)]
        ab = [abast("2026-11-01", 900, 10, 70.0), abast("2026-11-10", 1000, 10, 55.0)]
        mn = [manut("2026-04-10", 500, "Bateria", 160.0), manut("2026-11-12", 1100, "Óleo", 30.0)]
        c = G.caixa(ts, ab, mn, custos_fn=custos)                       # período aberto ("Todos")
        self.assertEqual((c["combustivel_real"], c["oficina_real"], c["caixa_real"]), (55.0, 30.0, 115.0))
        self.assertTrue(c["recortado"])
        self.assertEqual(c["primeiro_turno"], "2026-11-10")

    def test_periodo_que_comeca_depois_do_primeiro_turno_nao_e_recortado(self):
        ts = [turno("2026-11-10"), turno("2026-11-20")]
        c = G.caixa(ts, [abast("2026-11-18", 1000, 10, 60.0)], [], "2026-11-15", "2026-11-30", custos_fn=custos)
        self.assertFalse(c["recortado"])
        self.assertEqual((c["turnos"], c["combustivel_real"]), (1, 60.0))

    def test_so_gasto_sem_turno_da_caixa_negativo(self):
        c = G.caixa([], [abast("2026-11-09", 950, 10, 55.0)], [], custos_fn=custos)
        self.assertEqual(c["caixa_real"], -55.0)


class TestSaldoCaixinha(unittest.TestCase):
    def setUp(self):
        self.ts = [turno("2026-11-10", km=100), turno("2026-11-20", km=200)]
        self.mn = [manut("2026-10-01", 400, "Pneus", 500.0),          # antes do primeiro turno: não conta
                   manut("2026-11-12", 900, "Óleo", 12.0),
                   manut("2026-11-25", 950, "Cabo", 8.0)]

    def test_saldo_desde_o_primeiro_turno(self):
        s = G.saldo_caixinha(self.ts, self.mn, custos_fn=custos)
        self.assertEqual(s["inicio"], "2026-11-10")
        self.assertEqual((s["reserva_total"], s["oficina_total"], s["saldo"]), (30.0, 20.0, 10.0))

    def test_movimento_do_periodo(self):
        s = G.saldo_caixinha(self.ts, self.mn, "2026-11-15", "2026-11-30", custos_fn=custos)
        self.assertEqual((s["reserva_periodo"], s["oficina_periodo"], s["variacao_periodo"]), (20.0, 8.0, 12.0))
        self.assertEqual(s["saldo"], 10.0)                                 # o saldo total não depende do período

    def test_saldo_negativo_quando_a_oficina_gasta_mais(self):
        s = G.saldo_caixinha(self.ts, self.mn + [manut("2026-11-26", 960, "Kit", 225.0)], custos_fn=custos)
        self.assertEqual(s["saldo"], 10.0 - 225.0)

    def test_sem_turnos_nao_ha_saldo(self):
        self.assertIsNone(G.saldo_caixinha([], self.mn, custos_fn=custos))

    def test_filtro_de_moto(self):
        ts = self.ts + [turno("2026-11-05", moto="m2", km=50)]
        s = G.saldo_caixinha(ts, self.mn, moto_ids={"m1"}, custos_fn=custos)
        self.assertEqual(s["inicio"], "2026-11-10")


if __name__ == "__main__":
    unittest.main()
