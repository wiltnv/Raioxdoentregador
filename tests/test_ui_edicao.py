import copy
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fake_streamlit as F
from calculos_moto import congelar_custos
from ids import garantir_ids


def estado():
    m = {
        "id": "m1", "apelido": "Bros", "modelo": "x", "hodometro": 1000, "preco_gasolina": 6.0, "consumo_kml": 30.0,
        "seguro_anual": 0.0, "seguro_mensal": 0.0, "licenciamento_anual": 0.0, "aluguel_semanal": 0.0,
        "franquia_km_semanal": 0.0, "km_excedente_valor": 0.0, "projecao_anual_km": 10000.0, "tipo_posse": "propria",
        "pecas": [{"nome": "Troca de Óleo", "custo": 30.0, "intervalo": 1000, "ultima_troca": 900}],
    }
    t = {"data": "2026-11-10", "moto_id": "m1", "km_ini": 800, "km_fim": 900, "km": 100, "bruto": 200.0, "extras": 5.0,
         "ganho_app": 0.0, "ganho_estab": 200.0, "estabelecimento": "Golden", "observacao": "",
         "origens": [{"local_id": "loc_a", "local": "Golden", "valor": 200.0}]}
    t.update(congelar_custos(m))
    legado = {"data": "2026-11-01", "moto_id": "m1", "km_ini": 700, "km_fim": 760, "km": 60, "bruto": 90.0, "extras": 0.0,
              "ganho_app": 10.0, "ganho_estab": 80.0, "estabelecimento": "Apps + Sta. Efigênia"}
    legado.update(congelar_custos(m))
    return garantir_ids({
        "motos": [m], "moto_ativa_id": "m1", "turnos": [legado, t],
        "locais": [{"id": "loc_a", "nome": "Golden", "ativo": True}, {"id": "loc_b", "nome": "Padaria", "ativo": True},
                   {"id": "loc_old", "nome": "Antigo Arquivado", "ativo": False}],
        "abastecimentos": [{"data": "2026-11-09", "posto": "B", "litros": 10.0, "moto_id": "m1", "hodometro": 950, "valor_pago": 60.0, "preco_litro": 6.0}],
        "manutencoes": [{"data": "2026-11-01", "moto_id": "m1", "hodometro": 900, "componente": "Troca de Óleo", "oficina": "Y",
                         "valor_peca": 30.0, "valor_total": 30.0, "obs": ""}],
    })


class TestTelaDeEdicao(unittest.TestCase):
    def setUp(self):
        self.st, self.remover = F.instalar()
        self.addCleanup(self.remover)
        import servicos_externos
        self.salvos = []
        servicos_externos.save_state = lambda chave, db: (self.salvos.append(copy.deepcopy(db)) or True)
        import ui_edicao
        ui_edicao.save_state = servicos_externos.save_state
        self.ui = ui_edicao
        self.db = estado()
        self.st.session_state["db"] = self.db
        self.motos = {"m1": self.db["motos"][0]}

    def render(self, secao, papel="autonomo"):
        self.st.nova_execucao()
        try:
            self.ui.render_edicao(self.db, "u1", papel, self.motos, "eu@x.com", secao)
            return None
        except F.Rerun:
            return "rerun"
        finally:
            self.st.fechar_execucao()

    def clicar(self, *chaves):
        self.st.cliques.update(chaves)

    def selecionar(self, secao, rid):
        """Trocar o item da lista reexecuta a tela, e os botões passam a valer para o item novo."""
        self.render(secao)
        self.st.session_state[f"ed_{secao}_sel"] = rid
        self.render(secao)

    def test_piloto_nao_ve_a_edicao(self):
        self.render("turnos", papel="piloto")
        self.assertEqual(self.st.mensagens, [])
        self.assertNotIn("ed_turnos_sel", self.st.session_state)

    def test_editar_turno_do_inicio_ao_fim(self):
        t = [x for x in self.db["turnos"] if x["estabelecimento"] == "Golden"][0]
        self.selecionar("turnos", t["id"])
        self.clicar("ed_turnos_bed")
        self.render("turnos")                      # clique em Editar: callback preenche os campos
        s = self.st.session_state
        self.assertEqual(s["ed_turnos_aberto"], t["id"])
        self.assertEqual((s["edtur_kmi"], s["edtur_kmf"], s["edtur_ext"]), (800, 900, 5.0))
        self.assertEqual(s["edtur_data"], date(2026, 11, 10))
        self.assertEqual((s["edtur_o_loc_0"], s["edtur_o_val_0"]), ("Golden", 200.0))
        # a pessoa corrige o km final, troca o cliente e acrescenta uma observação
        s["edtur_kmf"] = 950
        s["edtur_o_loc_0"] = "Padaria"
        s["edtur_o_val_0"] = 210.0
        s["edtur_obs"] = "chuva"
        self.clicar("ed_turnos_salvar")
        self.assertEqual(self.render("turnos"), "rerun")
        novo = [x for x in self.db["turnos"] if x["id"] == t["id"]][0]
        self.assertEqual((novo["km"], novo["bruto"], novo["estabelecimento"], novo["observacao"]), (150, 210.0, "Padaria", "chuva"))
        self.assertEqual(novo["origens"][0]["local_id"], "loc_b")
        self.assertEqual(novo["editado_por"], "eu@x.com")
        self.assertEqual(len(self.salvos), 1)
        self.assertNotIn("ed_turnos_aberto", s)
        self.assertFalse([k for k in s if str(k).startswith("edtur_")])     # campos limpos
        self.render("turnos")
        self.assertIn(("success", "Alterações salvas."), self.st.mensagens)

    def test_editar_turno_antigo_com_origem_so_em_texto(self):
        legado = [x for x in self.db["turnos"] if x["estabelecimento"].startswith("Apps")][0]
        self.selecionar("turnos", legado["id"])
        self.clicar("ed_turnos_bed")
        self.render("turnos")
        s = self.st.session_state
        self.assertEqual(s["edtur_o_app"], 10.0)
        self.assertEqual((s["edtur_o_loc_0"], s["edtur_o_val_0"]), ("Sta. Efigênia", 80.0))   # nome antigo vira opção
        s["edtur_kmf"] = 770
        self.clicar("ed_turnos_salvar")
        self.assertEqual(self.render("turnos"), "rerun")
        novo = [x for x in self.db["turnos"] if x["id"] == legado["id"]][0]
        self.assertEqual((novo["km"], novo["bruto"], novo["ganho_app"]), (70, 90.0, 10.0))

    def test_turno_com_local_arquivado_nao_quebra_o_formulario(self):
        t = self.db["turnos"][1]
        t["origens"] = [{"local_id": "loc_old", "local": "Antigo Arquivado", "valor": 200.0}]
        self.selecionar("turnos", t["id"])
        self.clicar("ed_turnos_bed")
        self.render("turnos")
        self.assertEqual(self.st.session_state["edtur_o_loc_0"], "Antigo Arquivado")
        self.clicar("ed_turnos_salvar")
        self.assertEqual(self.render("turnos"), "rerun")
        self.assertEqual(self.db["turnos"][1]["origens"][0]["local_id"], "loc_old")

    def test_erro_de_validacao_nao_salva(self):
        t = self.db["turnos"][1]
        self.selecionar("turnos", t["id"])
        self.clicar("ed_turnos_bed")
        self.render("turnos")
        self.st.session_state["edtur_kmf"] = 700           # menor que o inicial
        self.clicar("ed_turnos_salvar")
        self.assertIsNone(self.render("turnos"))
        self.assertTrue([m for m in self.st.mensagens if m[0] == "error"])
        self.assertEqual(self.db["turnos"][1]["km"], 100)
        self.assertEqual(self.salvos, [])

    def test_cancelar_fecha_sem_alterar(self):
        t = self.db["turnos"][1]
        self.selecionar("turnos", t["id"])
        self.clicar("ed_turnos_bed")
        self.render("turnos")
        self.clicar("ed_turnos_cancel")
        self.render("turnos")
        self.assertNotIn("ed_turnos_aberto", self.st.session_state)
        self.assertEqual(self.salvos, [])

    def test_excluir_pede_confirmacao(self):
        t = self.db["turnos"][1]
        self.selecionar("turnos", t["id"])
        self.clicar("ed_turnos_bex")
        self.render("turnos")
        self.assertEqual(len(self.db["turnos"]), 2)                         # ainda não excluiu
        self.assertTrue([m for m in self.st.mensagens if m[0] == "warning" and "Excluir" in m[1]])
        self.clicar("ed_turnos_sim")
        self.render("turnos")                      # o callback exclui antes da tela e a mensagem já aparece nesta execução
        self.assertEqual(len(self.db["turnos"]), 1)
        self.assertEqual(len(self.salvos), 1)
        self.assertIn(("success", "Lançamento excluído."), self.st.mensagens)

    def test_cancelar_exclusao(self):
        t = self.db["turnos"][1]
        self.selecionar("turnos", t["id"])
        self.clicar("ed_turnos_bex")
        self.render("turnos")
        self.clicar("ed_turnos_nao")
        self.render("turnos")
        self.assertEqual(len(self.db["turnos"]), 2)
        self.assertNotIn("ed_turnos_excluir", self.st.session_state)

    def test_editar_abastecimento_atualiza_o_preco_da_moto(self):
        a = self.db["abastecimentos"][0]
        self.selecionar("abastecimentos", a["id"])
        self.clicar("ed_abastecimentos_bed")
        self.render("abastecimentos")
        self.assertEqual((self.st.session_state["edabs_odo"], self.st.session_state["edabs_lit"]), (950, 10.0))
        self.st.session_state["edabs_val"] = 65.0
        self.clicar("ed_abastecimentos_salvar")
        self.assertEqual(self.render("abastecimentos"), "rerun")
        self.assertAlmostEqual(self.db["abastecimentos"][0]["preco_litro"], 6.5)
        self.assertAlmostEqual(self.db["motos"][0]["preco_gasolina"], 6.5)

    def test_editar_manutencao_recalcula_a_peca(self):
        m = self.db["manutencoes"][0]
        self.selecionar("manutencoes", m["id"])
        self.clicar("ed_manutencoes_bed")
        self.render("manutencoes")
        self.assertEqual(self.st.session_state["edman_comp"], "Troca de Óleo")
        self.st.session_state["edman_odo"] = 880
        self.clicar("ed_manutencoes_salvar")
        self.assertEqual(self.render("manutencoes"), "rerun")
        self.assertEqual(self.db["motos"][0]["pecas"][0]["ultima_troca"], 880)

    def test_excluir_manutencao_unica_mantem_a_peca(self):
        m = self.db["manutencoes"][0]
        self.selecionar("manutencoes", m["id"])
        self.clicar("ed_manutencoes_bex")
        self.render("manutencoes")
        self.clicar("ed_manutencoes_sim")
        self.render("manutencoes")
        self.assertEqual(self.db["manutencoes"], [])
        self.assertEqual(self.db["motos"][0]["pecas"][0]["ultima_troca"], 900)

    def test_lista_vazia(self):
        self.db["abastecimentos"] = []
        self.render("abastecimentos")
        self.assertIn(("caption", "Nenhum lançamento para editar."), self.st.mensagens)


if __name__ == "__main__":
    unittest.main()
