"""Roda o raiox_app.py inteiro no Streamlit simulado, por perfil, para pegar erro de ligação (nome, argumento, import)."""
import copy
import os
import runpy
import sys
import unittest
from unittest.mock import MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
sys.path.insert(0, RAIZ)
sys.path.insert(0, HERE)

import fake_streamlit as F
from calculos_moto import congelar_custos, migrate_data
from ids import garantir_ids


def estado_completo():
    m = {
        "id": "m1", "apelido": "Bros", "modelo": "Honda CG 160 (Titan / Fan / Start)", "hodometro": 1000, "preco_gasolina": 6.0,
        "consumo_kml": 30.0, "seguro_anual": 1000.0, "seguro_mensal": 0.0, "licenciamento_anual": 200.0, "aluguel_semanal": 0.0,
        "franquia_km_semanal": 0.0, "km_excedente_valor": 0.0, "projecao_anual_km": 10000.0, "tipo_posse": "propria",
        "piloto_email": "piloto@x.com", "empresa_id": "emp1",
        "pecas": [{"nome": "Troca de Óleo", "custo": 30.0, "intervalo": 1000, "ultima_troca": 900},
                  {"nome": "Par de Pneus", "custo": 300.0, "intervalo": 30000, "ultima_troca": 0}],
    }
    turnos = []
    for i, (dia, bruto, origens) in enumerate((
            ("2026-11-28", 190.0, [{"local_id": "loc_a", "local": "Golden", "valor": 190.0}]),
            ("2026-11-29", 238.0, [{"local_id": "loc_a", "local": "Golden", "valor": 138.0}, {"local_id": "loc_b", "local": "Padaria", "valor": 100.0}]))):
        t = {"data": dia, "moto_id": "m1", "km_ini": 800 + i * 70, "km_fim": 870 + i * 70, "km": 70, "bruto": bruto, "extras": 0.0,
             "ganho_app": 0.0, "ganho_estab": bruto, "estabelecimento": "Golden", "origens": origens, "observacao": "",
             "duracao_min": 180, "piloto": "William", "piloto_email": "wil@x.com"}
        t.update(congelar_custos(m))
        turnos.append(t)
    return garantir_ids({
        "motos": [m], "moto_ativa_id": "m1", "turnos": turnos,
        "locais": [{"id": "loc_a", "nome": "Golden", "ativo": True}, {"id": "loc_b", "nome": "Padaria", "ativo": True}],
        "abastecimentos": [{"data": "2026-11-29", "posto": "B", "litros": 10.0, "moto_id": "m1", "hodometro": 950, "valor_pago": 60.0, "preco_litro": 6.0}],
        "manutencoes": [{"data": "2026-11-01", "moto_id": "m1", "hodometro": 900, "componente": "Troca de Óleo", "oficina": "Y",
                         "valor_peca": 30.0, "valor_total": 30.0, "obs": ""}],
        "config_empresa": {"valor_km_cobrar": 2.0, "taxa_minima": 8.0},
    })


class TestAppInteiro(unittest.TestCase):
    def preparar(self, papel):
        self.st, remover = F.instalar()
        self.addCleanup(remover)
        for nome in ("supabase", "streamlit_searchbox", "streamlit_js_eval"):
            sys.modules[nome] = MagicMock()
        sys.modules["pandas"] = MagicMock()
        self.addCleanup(lambda: [sys.modules.pop(n, None) for n in ("supabase", "streamlit_searchbox", "streamlit_js_eval", "pandas")])
        self.st.secrets.update({"APP_ENV": "prod", "SUPABASE_URL": "https://x.supabase.co", "SUPABASE_KEY": "k"})
        ss = self.st.session_state
        ss["perfil_logado"] = {"id": "p1", "email": "wil@x.com" if papel != "piloto" else "piloto@x.com", "nome": "William",
                               "papel": papel, "state_key": "user_x" if papel == "autonomo" else "empresa_emp1",
                               "empresa_id": None if papel == "autonomo" else "emp1",
                               "empresa": None if papel == "autonomo" else {"id": "emp1", "nome_empresa": "Tabajara"}}
        ss["db"] = migrate_data(estado_completo())
        ss["loaded_key"] = ss["perfil_logado"]["state_key"]
        ss["cloud_ok"] = True
        return ss

    def rodar(self):
        self.st.nova_execucao()
        try:
            runpy.run_path(os.path.join(RAIZ, "raiox_app.py"), run_name="__main__")
            return "fim"
        except F.Rerun:
            return "rerun"
        except F.Stop:
            return "stop"
        finally:
            self.st.fechar_execucao()

    def erros(self):
        return [m for m in self.st.mensagens if m[0] == "error"]

    def test_autonomo(self):
        self.preparar("autonomo")
        self.assertIn(self.rodar(), ("fim", "rerun"))
        self.assertEqual(self.erros(), [])
        self.assertTrue([m for m in self.st.mensagens if "Caixinha" in m[1]], "deve mostrar a Caixinha")

    def test_autonomo_em_cada_periodo(self):
        ss = self.preparar("autonomo")
        for periodo in ("Este mês", "Últimos 7 dias", "Mês passado", "Todos"):
            ss["hoje_periodo"] = periodo
            ss["rel_periodo"] = periodo
            self.assertIn(self.rodar(), ("fim", "rerun"), periodo)
            self.assertEqual(self.erros(), [], periodo)

    def test_gestor(self):
        self.preparar("gestor")
        self.assertIn(self.rodar(), ("fim", "rerun"))
        self.assertEqual(self.erros(), [])

    def test_piloto(self):
        self.preparar("piloto")
        import equipe
        antigo = equipe.acesso_vigente
        equipe.acesso_vigente = lambda sb, perfil: True        # o banco simulado não tem a tabela de perfis
        self.addCleanup(lambda: setattr(equipe, "acesso_vigente", antigo))
        self.assertEqual(self.rodar(), "fim")
        self.assertEqual(self.erros(), [])
        self.assertTrue([m for m in self.st.mensagens if "Moto:" in m[1]], "o piloto deve chegar até o cartão de turno")

    def test_piloto_removido_perde_o_acesso(self):
        ss = self.preparar("piloto")
        self.assertEqual(self.rodar(), "stop")                 # o banco simulado devolve perfil inexistente
        self.assertTrue([m for m in self.st.mensagens if "encerrado" in m[1]])
        self.assertNotIn("perfil_logado", ss)
        self.assertNotIn("db", ss)
    def test_voz_de_turno_preenche_a_origem(self):
        ss = self.preparar("autonomo")
        ss.update({"tela_atual": "lancar", "lancar_sub": "voz"})
        ss["voz_resultado"] = {"tipo": "turno", "hodometro": 1100, "estabelecimento": "golden", "ganho_estab": 150.0, "ganho_app": 20.0}
        self.assertEqual(self.rodar(), "fim")
        self.assertEqual(self.erros(), [])
        self.assertEqual((ss["voz_o_app"], ss["voz_o_loc_0"], ss["voz_o_val_0"]), (20.0, "Golden", 150.0))
        # confirmar: o turno sai com apps + cliente, e os campos são limpos
        ss["v_kmf"] = 1100
        self.st.cliques.add("✅ Confirmar Turno por Voz")
        self.assertEqual(self.rodar(), "rerun")
        t = ss["db"]["turnos"][-1]
        self.assertEqual((t["km"], t["bruto"], t["ganho_app"], t["estabelecimento"]), (100, 170.0, 20.0, "Apps + Golden"))
        self.assertEqual(t["origens"][0]["local_id"], "loc_a")
        self.assertGreater(t["custo_km"], 0)
        self.assertFalse([k for k in ss if str(k).startswith("voz_o_")])

    def test_voz_com_local_desconhecido_exige_escolher_a_origem(self):
        ss = self.preparar("autonomo")
        ss.update({"tela_atual": "lancar", "lancar_sub": "voz"})
        ss["voz_resultado"] = {"tipo": "turno", "hodometro": 1100, "estabelecimento": "Lanchonete Nova", "ganho_estab": 80.0, "ganho_app": 0.0}
        self.assertEqual(self.rodar(), "fim")
        self.assertEqual(ss["voz_o_val_0"], 80.0)
        ss["v_kmf"] = 1100
        self.st.cliques.add("✅ Confirmar Turno por Voz")
        antes = len(ss["db"]["turnos"])
        self.assertEqual(self.rodar(), "fim")                       # não salvou: pede a origem
        self.assertEqual(len(ss["db"]["turnos"]), antes)
        self.assertTrue([m for m in self.erros() if "origem" in m[1]])

    def test_sem_login_cai_na_tela_de_login(self):
        ss = self.preparar("autonomo")
        ss.pop("perfil_logado")
        self.assertEqual(self.rodar(), "stop")


if __name__ == "__main__":
    unittest.main()
