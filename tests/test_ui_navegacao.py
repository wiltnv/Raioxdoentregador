"""A navegação por telas no app inteiro: cada tela roda, só a escolhida executa e os atalhos funcionam."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_app_smoke import TestAppInteiro

SUBS = ("turno", "abastecimento", "manutencao", "voz")
# texto que só aparece na tela correspondente
MARCA = {
    "hoje": "🏁 Turno",
    "abastecimento": "Registrar Abastecimento",
    "manutencao": "Registrar Serviço / Troca de Peça",
    "paineis": "Meus números",
    "moto": "Painel de Desgaste",
    "orcar": "Custo Moto",
}


class TestNavegacaoNoApp(unittest.TestCase):
    preparar = TestAppInteiro.preparar
    rodar = TestAppInteiro.rodar
    erros = TestAppInteiro.erros

    def textos(self):
        return " | ".join(x for _, x in self.st.mensagens)

    def ir(self, ss, tela, sub=None):
        ss["tela_atual"] = tela
        if sub:
            ss["lancar_sub"] = sub
        return self.rodar()

    def libera_piloto(self):
        import equipe
        antigo = equipe.acesso_vigente
        equipe.acesso_vigente = lambda sb, perfil: True
        self.addCleanup(lambda: setattr(equipe, "acesso_vigente", antigo))

    def percorrer(self, papel, telas):
        ss = self.preparar(papel)
        if papel == "piloto":
            self.libera_piloto()
        for tela in telas:
            for sub in (SUBS if tela == "lancar" else (None,)):
                self.assertIn(self.ir(ss, tela, sub), ("fim", "rerun"), f"{papel}/{tela}/{sub}")
                self.assertEqual(self.erros(), [], f"{papel}/{tela}/{sub}")

    def test_autonomo_todas_as_telas(self):
        self.percorrer("autonomo", ("hoje", "lancar", "orcar", "paineis", "moto"))

    def test_gestor_todas_as_telas(self):
        self.percorrer("gestor", ("hoje", "lancar", "orcar", "paineis", "moto"))

    def test_piloto_todas_as_telas(self):
        self.percorrer("piloto", ("hoje", "lancar", "orcar", "moto"))

    def test_so_a_tela_escolhida_executa(self):
        ss = self.preparar("autonomo")
        casos = (("hoje", None, "hoje"), ("lancar", "abastecimento", "abastecimento"), ("lancar", "manutencao", "manutencao"),
                 ("paineis", None, "paineis"), ("moto", None, "moto"), ("orcar", None, "orcar"))
        for tela, sub, esperada in casos:
            self.ir(ss, tela, sub)
            texto = self.textos()
            for nome, marca in MARCA.items():
                if nome == esperada:
                    self.assertIn(marca, texto, f"{tela}/{sub}: deveria mostrar {nome}")
                else:
                    self.assertNotIn(marca, texto, f"{tela}/{sub}: não deveria mostrar {nome}")

    def test_cartao_de_turno_vem_antes_dos_numeros_na_tela_hoje(self):
        ss = self.preparar("autonomo")
        self.ir(ss, "hoje")
        textos = [x for _, x in self.st.mensagens]
        pos_turno = next(i for i, x in enumerate(textos) if "🏁 Turno" in x)
        pos_numeros = next(i for i, x in enumerate(textos) if "Lucro Líquido Real" in x)
        self.assertLess(pos_turno, pos_numeros)

    def test_atalhos_da_tela_hoje(self):
        ss = self.preparar("autonomo")
        for botao, tela, sub in (("at_abastecer", "lancar", "abastecimento"), ("at_oficina", "lancar", "manutencao"),
                                 ("at_voz", "lancar", "voz"), ("at_orcar", "orcar", None)):
            self.ir(ss, "hoje")
            self.st.cliques.add(botao)
            self.rodar()
            self.assertEqual(ss["tela_atual"], tela, botao)
            if sub:
                self.assertEqual(ss["lancar_sub"], sub, botao)

    def test_atalho_abastecer_mostra_o_formulario_de_abastecimento(self):
        ss = self.preparar("autonomo")
        self.ir(ss, "hoje")
        self.st.cliques.add("at_abastecer")
        self.rodar()
        self.assertIn("Registrar Abastecimento", self.textos())
        self.assertNotIn("🏁 Turno", self.textos())

    def test_alerta_de_pecas_e_atalho_para_a_moto(self):
        ss = self.preparar("autonomo")
        self.ir(ss, "hoje")
        self.assertNotIn("Peças em atenção", self.textos())                 # óleo em 10%
        ss["db"]["motos"][0]["pecas"][0]["ultima_troca"] = 0                # óleo em 100%
        self.ir(ss, "hoje")
        self.assertIn("Peças em atenção: Troca de Óleo (100%)", self.textos())
        self.st.cliques.add("at_ver_pecas")
        self.rodar()
        self.assertEqual(ss["tela_atual"], "moto")
        self.assertIn("Painel de Desgaste", self.textos())

    def test_piloto_nao_chega_nos_paineis(self):
        ss = self.preparar("piloto")
        self.libera_piloto()
        self.ir(ss, "paineis")
        self.assertEqual(ss["tela_atual"], "hoje")
        self.assertNotIn("Meus números", self.textos())

    def test_tela_invalida_volta_para_hoje(self):
        ss = self.preparar("autonomo")
        self.ir(ss, "nao_existe")
        self.assertEqual(ss["tela_atual"], "hoje")
        self.assertIn("🏁 Turno", self.textos())

    def test_tela_inicial_padrao_e_hoje(self):
        ss = self.preparar("autonomo")
        self.rodar()
        self.assertEqual(ss["tela_atual"], "hoje")
        self.assertEqual(ss["lancar_sub"] if "lancar_sub" in ss else "turno", "turno")


class TestSairEVoltar(unittest.TestCase):
    """No Streamlit real o estado dos campos de uma tela some quando ela não é desenhada: voltar não pode zerar nada."""
    preparar = TestAppInteiro.preparar
    rodar = TestAppInteiro.rodar
    erros = TestAppInteiro.erros

    def ir(self, ss, tela, sub=None):
        ss["tela_atual"] = tela
        if sub:
            ss["lancar_sub"] = sub
        return self.rodar()

    def test_formulario_de_edicao_continua_preenchido_ao_voltar(self):
        ss = self.preparar("autonomo")
        turno = ss["db"]["turnos"][-1]
        self.ir(ss, "lancar", "turno")
        ss["ed_turnos_sel"] = turno["id"]
        self.ir(ss, "lancar", "turno")
        self.st.cliques.add("ed_turnos_bed")
        self.rodar()
        self.assertEqual(ss["edtur_kmf"], turno["km_fim"])
        self.ir(ss, "hoje")                                    # sai da tela
        self.ir(ss, "lancar", "turno")                         # volta
        self.assertEqual(ss.get("edtur_kmf"), turno["km_fim"], "o formulário deveria ser preenchido de novo")
        self.assertEqual(ss.get("edtur_kmi"), turno["km_ini"])
        self.assertEqual(self.erros(), [])

    def test_voz_continua_preenchida_ao_voltar(self):
        ss = self.preparar("autonomo")
        ss["voz_resultado"] = {"tipo": "turno", "hodometro": 1100, "estabelecimento": "golden", "ganho_estab": 150.0, "ganho_app": 20.0}
        self.ir(ss, "lancar", "voz")
        self.assertEqual((ss["voz_o_app"], ss["voz_o_val_0"], ss["voz_o_loc_0"]), (20.0, 150.0, "Golden"))
        self.ir(ss, "hoje")
        self.ir(ss, "lancar", "voz")
        self.assertEqual((ss.get("voz_o_app"), ss.get("voz_o_val_0"), ss.get("voz_o_loc_0")), (20.0, 150.0, "Golden"))

    def test_tipo_de_lancamento_e_lembrado_ao_voltar(self):
        ss = self.preparar("autonomo")
        self.ir(ss, "lancar", "manutencao")
        self.ir(ss, "hoje")
        self.ir(ss, "lancar")
        self.assertEqual(ss["lancar_sub"], "manutencao")

    def test_confirmacao_de_exclusao_pendente_sobrevive(self):
        ss = self.preparar("autonomo")
        turno = ss["db"]["turnos"][-1]
        self.ir(ss, "lancar", "turno")
        ss["ed_turnos_sel"] = turno["id"]
        self.ir(ss, "lancar", "turno")
        self.st.cliques.add("ed_turnos_bex")
        self.rodar()
        self.assertEqual(ss["ed_turnos_excluir"], turno["id"])
        self.ir(ss, "hoje")
        self.ir(ss, "lancar", "turno")
        self.assertEqual(ss.get("ed_turnos_excluir"), turno["id"])
        self.assertEqual(len(ss["db"]["turnos"]), 2)               # nada foi excluído sem confirmar


class TestEditorIndependenteDoPeriodo(unittest.TestCase):
    preparar = TestAppInteiro.preparar
    rodar = TestAppInteiro.rodar

    def test_editor_de_turnos_aparece_mesmo_sem_turnos_no_periodo_do_historico(self):
        ss = self.preparar("autonomo")
        ss["tela_atual"], ss["lancar_sub"] = "lancar", "turno"
        ss["lanc_periodo"] = "Personalizado"
        import datetime
        ss["lanc_datas"] = (datetime.date(2030, 1, 1), datetime.date(2030, 1, 2))      # nenhum turno nesse período
        self.rodar()
        self.assertIn("ed_turnos_sel", ss)                                                 # o editor está lá
        self.assertTrue(ss["ed_turnos_sel"])


if __name__ == "__main__":
    unittest.main()
