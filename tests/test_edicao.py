import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import edicao as E
from calculos_moto import calc_custos_moto, congelar_custos, custos_do_turno, migrate_data
from ids import garantir_ids
from origens import montar_origens
from sincronizacao import mesclar_estados


def moto():
    return {
        "id": "m1", "apelido": "Bros", "modelo": "x", "hodometro": 1000, "preco_gasolina": 6.0, "consumo_kml": 30.0,
        "seguro_anual": 0.0, "seguro_mensal": 0.0, "licenciamento_anual": 0.0, "aluguel_semanal": 0.0,
        "franquia_km_semanal": 0.0, "km_excedente_valor": 0.0, "projecao_anual_km": 10000.0, "tipo_posse": "propria",
        "pecas": [{"nome": "Troca de Óleo", "custo": 30.0, "intervalo": 1000, "ultima_troca": 900},
                  {"nome": "Par de Pneus", "custo": 300.0, "intervalo": 30000, "ultima_troca": 0}],
    }


def estado():
    m = moto()
    loc = {"id": "loc_a", "nome": "Golden", "ativo": True}
    turno = {"data": "2026-11-10", "moto_id": "m1", "km_ini": 800, "km_fim": 900, "km": 100, "bruto": 200.0,
             "extras": 5.0, "ganho_app": 0.0, "ganho_estab": 200.0, "estabelecimento": "Golden",
             "origens": [{"local_id": "loc_a", "local": "Golden", "valor": 200.0}], "observacao": "",
             "duracao_min": 120, "inicio": "2026-11-10T20:00:00+00:00", "fim": "2026-11-10T22:00:00+00:00"}
    turno.update(congelar_custos(m))
    db = {"motos": [m], "moto_ativa_id": "m1", "locais": [loc], "turnos": [turno],
          "abastecimentos": [
              {"data": "2026-11-05", "posto": "A", "litros": 10.0, "moto_id": "m1", "hodometro": 850, "valor_pago": 58.0, "preco_litro": 5.8},
              {"data": "2026-11-09", "posto": "B", "litros": 10.0, "moto_id": "m1", "hodometro": 950, "valor_pago": 60.0, "preco_litro": 6.0}],
          "manutencoes": [
              {"data": "2026-10-01", "moto_id": "m1", "hodometro": 500, "componente": "Troca de Óleo", "oficina": "X", "valor_peca": 25.0, "valor_total": 25.0, "obs": ""},
              {"data": "2026-11-01", "moto_id": "m1", "hodometro": 900, "componente": "Troca de Óleo", "oficina": "Y", "valor_peca": 30.0, "valor_total": 30.0, "obs": ""}]}
    return garantir_ids(db)


class TestIds(unittest.TestCase):
    def test_todo_registro_ganha_id_unico(self):
        db = estado()
        ids = [r["id"] for k in E.__dict__.get("LISTAS", ("turnos", "abastecimentos", "manutencoes")) for r in db[k]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(i for i in ids))

    def test_idempotente_e_respeita_ids_existentes(self):
        db = estado()
        antes = copy.deepcopy(db)
        garantir_ids(db)
        self.assertEqual(db, antes)
        db["turnos"][0]["id"] = "meu_id"
        garantir_ids(db)
        self.assertEqual(db["turnos"][0]["id"], "meu_id")

    def test_registros_identicos_recebem_ids_diferentes(self):
        a = {"data": "x", "litros": 1, "moto_id": "m1", "hodometro": 1, "valor_pago": 1}
        db = garantir_ids({"abastecimentos": [dict(a), dict(a), dict(a)]})
        self.assertEqual(len({r["id"] for r in db["abastecimentos"]}), 3)

    def test_duas_sessoes_chegam_aos_mesmos_ids(self):
        bruto = estado()
        for lista in ("turnos", "abastecimentos", "manutencoes"):
            for r in bruto[lista]:
                r.pop("id")
        a, b = migrate_data(copy.deepcopy(bruto)), migrate_data(copy.deepcopy(bruto))
        self.assertEqual([r["id"] for r in a["turnos"]], [r["id"] for r in b["turnos"]])

    def test_mesclagem_nao_duplica_registro_antigo(self):
        bruto = estado()
        for lista in ("turnos", "abastecimentos", "manutencoes"):
            for r in bruto[lista]:
                r.pop("id")
        base = migrate_data(copy.deepcopy(bruto))
        local = copy.deepcopy(base)
        local["abastecimentos"].append({"data": "2026-11-11", "posto": "C", "litros": 5, "moto_id": "m1",
                                        "hodometro": 990, "valor_pago": 30, "preco_litro": 6})
        servidor = migrate_data(copy.deepcopy(bruto))
        r = mesclar_estados(base, local, servidor)
        self.assertEqual(len(r["abastecimentos"]), 3)
        self.assertEqual(len(r["turnos"]), 1)


class TestEditarTurno(unittest.TestCase):
    def dados(self, db, **mudancas):
        t = db["turnos"][0]
        d = dict(data=t["data"], km_ini=800, km_fim=900, ganho_app=0.0,
                 origens=montar_origens([({"id": "loc_a", "nome": "Golden"}, 200.0)]),
                 extras=5.0, observacao="", editor_email="eu@x.com")
        d.update(mudancas)
        return d

    def test_altera_km_ganhos_e_recalcula_derivados(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        t, erro = E.editar_turno(db, rid, **self.dados(db, km_fim=950, ganho_app=20.0,
                                 origens=montar_origens([({"id": "loc_a", "nome": "Golden"}, 180.0)]), observacao=" chuva "))
        self.assertIsNone(erro)
        self.assertEqual((t["km"], t["bruto"], t["ganho_estab"], t["observacao"]), (150, 200.0, 180.0, "chuva"))
        self.assertEqual(t["estabelecimento"], "Apps + Golden")
        self.assertEqual((t["editado_por"], bool(t["editado_em"])), ("eu@x.com", True))

    def test_custo_da_epoca_nao_muda_ao_editar(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        antes = custos_do_turno(db["turnos"][0], {"m1": db["motos"][0]}, db["motos"][0])
        db["motos"][0]["preco_gasolina"] = 20.0
        E.editar_turno(db, rid, **self.dados(db, km_fim=950))
        self.assertEqual(custos_do_turno(db["turnos"][0], {"m1": db["motos"][0]}, db["motos"][0]), antes)

    def test_recalcular_custos_usa_os_valores_atuais(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        db["motos"][0]["preco_gasolina"] = 20.0
        t, _ = E.editar_turno(db, rid, **self.dados(db), recalcular_custos=True)
        self.assertAlmostEqual(t["custo_km"], calc_custos_moto(db["motos"][0])[2], places=4)

    def test_validacoes(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        self.assertIsNotNone(E.editar_turno(db, rid, **self.dados(db, km_fim=800))[1])
        self.assertIsNotNone(E.editar_turno(db, rid, **self.dados(db, km_fim=5000))[1])
        self.assertIsNotNone(E.editar_turno(db, rid, **self.dados(db, origens=[], ganho_app=0.0))[1])
        self.assertIsNotNone(E.editar_turno(db, "nao_existe", **self.dados(db))[1])
        self.assertEqual(db["turnos"][0]["km"], 100)   # nada foi alterado nas falhas

    def test_hodometro_da_moto_so_sobe(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        E.editar_turno(db, rid, **self.dados(db, km_ini=500, km_fim=600))
        self.assertEqual(db["motos"][0]["hodometro"], 1000)
        E.editar_turno(db, rid, **self.dados(db, km_ini=900, km_fim=1100))
        self.assertEqual(db["motos"][0]["hodometro"], 1100)

    def test_mudar_duracao_remove_horarios_exatos(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        t, _ = E.editar_turno(db, rid, **self.dados(db), duracao_min=90)
        self.assertEqual(t["duracao_min"], 90)
        self.assertNotIn("inicio", t)
        t, _ = E.editar_turno(db, rid, **self.dados(db), duracao_min=0)
        self.assertNotIn("duracao_min", t)

    def test_mesma_duracao_mantem_horarios(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        t, _ = E.editar_turno(db, rid, **self.dados(db), duracao_min=120)
        self.assertIn("inicio", t)

    def test_sobreposicao_de_km_gera_aviso(self):
        db = estado()
        outro = {"data": "2026-11-11", "moto_id": "m1", "km_ini": 850, "km_fim": 950, "km": 100, "bruto": 10.0}
        db["turnos"].append(outro)
        garantir_ids(db)
        self.assertEqual(len(E.sobreposicoes(db, db["turnos"][0])), 1)
        outro["km_ini"], outro["km_fim"] = 900, 1000     # encostam, não se cruzam
        self.assertEqual(E.sobreposicoes(db, db["turnos"][0]), [])


class TestAbastecimento(unittest.TestCase):
    def editar(self, db, idx, **kw):
        a = sorted(db["abastecimentos"], key=lambda r: r["data"])[idx]
        d = dict(data=a["data"], posto=a["posto"], hodometro=a["hodometro"], litros=a["litros"], valor_pago=a["valor_pago"])
        d.update(kw)
        return E.editar_abastecimento(db, a["id"], **d)

    def test_recalcula_preco_do_litro(self):
        db = estado()
        a, erro = self.editar(db, 1, valor_pago=65.0, litros=10.0)
        self.assertIsNone(erro)
        self.assertAlmostEqual(a["preco_litro"], 6.5)

    def test_editar_o_mais_recente_atualiza_o_preco_da_gasolina_da_moto(self):
        db = estado()
        self.editar(db, 1, valor_pago=65.0)
        self.assertAlmostEqual(db["motos"][0]["preco_gasolina"], 6.5)

    def test_editar_um_antigo_nao_mexe_no_preco_da_moto(self):
        db = estado()
        db["motos"][0]["preco_gasolina"] = 7.77
        self.editar(db, 0, valor_pago=50.0)
        self.assertAlmostEqual(db["motos"][0]["preco_gasolina"], 7.77)

    def test_excluir_o_mais_recente_volta_ao_preco_do_anterior(self):
        db = estado()
        recente = sorted(db["abastecimentos"], key=lambda r: r["data"])[1]
        E.excluir(db, "abastecimentos", recente["id"])
        self.assertEqual(len(db["abastecimentos"]), 1)
        self.assertAlmostEqual(db["motos"][0]["preco_gasolina"], 5.8)

    def test_excluir_o_unico_mantem_o_preco(self):
        db = estado()
        db["abastecimentos"] = db["abastecimentos"][:1]
        db["motos"][0]["preco_gasolina"] = 6.2
        E.excluir(db, "abastecimentos", db["abastecimentos"][0]["id"])
        self.assertAlmostEqual(db["motos"][0]["preco_gasolina"], 6.2)

    def test_validacao(self):
        db = estado()
        self.assertIsNotNone(self.editar(db, 0, litros=0)[1])
        self.assertIsNotNone(self.editar(db, 0, valor_pago=0)[1])


class TestManutencao(unittest.TestCase):
    def dados(self, m, **kw):
        d = dict(data=m["data"], hodometro=m["hodometro"], componente=m["componente"], oficina=m["oficina"],
                 valor_peca=m["valor_peca"], valor_total=m["valor_total"], obs=m["obs"])
        d.update(kw)
        return d

    def peca(self, db, nome="Troca de Óleo"):
        return next(p for p in db["motos"][0]["pecas"] if p["nome"] == nome)

    def test_corrigir_o_hodometro_da_troca_mais_recente_atualiza_a_peca(self):
        db = estado()
        m = db["manutencoes"][1]
        E.editar_manutencao(db, m["id"], **self.dados(m, hodometro=880))
        self.assertEqual(self.peca(db)["ultima_troca"], 880)

    def test_troca_nova_mais_adiante_avanca_a_peca(self):
        db = estado()
        m = db["manutencoes"][1]
        E.editar_manutencao(db, m["id"], **self.dados(m, hodometro=1200))
        self.assertEqual(self.peca(db)["ultima_troca"], 1200)

    def test_excluir_a_mais_recente_volta_para_a_anterior(self):
        db = estado()
        E.excluir(db, "manutencoes", db["manutencoes"][1]["id"])
        self.assertEqual(self.peca(db)["ultima_troca"], 500)

    def test_excluir_registro_antigo_nao_mexe_na_peca(self):
        db = estado()
        E.excluir(db, "manutencoes", db["manutencoes"][0]["id"])
        self.assertEqual(self.peca(db)["ultima_troca"], 900)

    def test_valor_manual_da_ultima_troca_nao_e_perdido(self):
        db = estado()
        self.peca(db)["ultima_troca"] = 950              # ajustado à mão em Configurar Moto, sem registro
        m = db["manutencoes"][0]                           # edita um registro antigo (500)
        E.editar_manutencao(db, m["id"], **self.dados(m, obs="só uma observação"))
        self.assertEqual(self.peca(db)["ultima_troca"], 950)

    def test_custo_da_peca_so_muda_se_for_a_troca_mais_recente_e_o_valor_mudou(self):
        db = estado()
        antigo = db["manutencoes"][0]
        E.editar_manutencao(db, antigo["id"], **self.dados(antigo, valor_total=99.0))
        self.assertEqual(self.peca(db)["custo"], 30.0)    # registro antigo: não altera o custo-base
        recente = db["manutencoes"][1]
        E.editar_manutencao(db, recente["id"], **self.dados(recente, valor_total=42.0))
        self.assertEqual(self.peca(db)["custo"], 42.0)
        E.editar_manutencao(db, recente["id"], **self.dados(recente, obs="só obs"))
        self.assertEqual(self.peca(db)["custo"], 42.0)

    def test_trocar_o_componente_tira_a_troca_da_peca_antiga(self):
        db = estado()
        m = db["manutencoes"][1]
        E.editar_manutencao(db, m["id"], **self.dados(m, componente="Par de Pneus"))
        self.assertEqual(self.peca(db, "Troca de Óleo")["ultima_troca"], 500)
        self.assertEqual(self.peca(db, "Par de Pneus")["ultima_troca"], 900)

    def test_servico_avulso_nao_quebra(self):
        db = estado()
        db["manutencoes"].append({"data": "2026-11-20", "moto_id": "m1", "hodometro": 960, "componente": "Outro Serviço / Mão de Obra Avulsa",
                                  "oficina": "", "valor_peca": 0.0, "valor_total": 160.0, "obs": ""})
        garantir_ids(db)
        m = db["manutencoes"][-1]
        r, erro = E.editar_manutencao(db, m["id"], **self.dados(m, valor_total=150.0))
        self.assertIsNone(erro)
        self.assertEqual([p["ultima_troca"] for p in db["motos"][0]["pecas"]], [900, 0])

    def test_validacao_e_hodometro_da_moto(self):
        db = estado()
        m = db["manutencoes"][1]
        self.assertIsNotNone(E.editar_manutencao(db, m["id"], **self.dados(m, hodometro=0))[1])
        E.editar_manutencao(db, m["id"], **self.dados(m, hodometro=1500))
        self.assertEqual(db["motos"][0]["hodometro"], 1500)


class TestExcluirTurnoEDescrever(unittest.TestCase):
    def test_excluir_turno(self):
        db = estado()
        rid = db["turnos"][0]["id"]
        self.assertIsNotNone(E.excluir(db, "turnos", rid))
        self.assertEqual(db["turnos"], [])
        self.assertIsNone(E.excluir(db, "turnos", rid))

    def test_descrever(self):
        db = estado()
        self.assertIn("Golden", E.descrever(db["turnos"][0], "turnos"))
        self.assertIn("10.0 L", E.descrever(db["abastecimentos"][0], "abastecimentos"))
        self.assertIn("Troca de Óleo", E.descrever(db["manutencoes"][0], "manutencoes"))


if __name__ == "__main__":
    unittest.main()
