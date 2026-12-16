"""Sessão persistente de ponta a ponta: login que grava o código no aparelho, atualizar a página, sair."""
import copy
import json
import os
import re
import runpy
import sys
import types
import unittest
from unittest.mock import MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
sys.path.insert(0, RAIZ)
sys.path.insert(0, HERE)

import fake_streamlit as F
from fake_sb import FakeSB
from seguranca import hash_pin
from sessoes import hash_token, validar_sessao
from test_app_smoke import estado_completo
from calculos_moto import migrate_data

CHAVE = "raiox_sessao"


class Navegador:
    """localStorage simulado. A primeira chamada de cada componente devolve None (ainda carregando), como o real."""

    def __init__(self):
        self.ls = {}
        self.chamadas = {}
        self.expressoes = []

    def js(self, js_expressions, key=None, **kw):
        self.expressoes.append(js_expressions)
        n = self.chamadas.get(key, 0)
        self.chamadas[key] = n + 1
        if n == 0:
            return None
        if "getItem" in js_expressions:
            return self.ls.get(CHAVE, "")
        m = re.search(r'setItem\("raiox_sessao", (".*?")\)', js_expressions)
        if m:
            self.ls[CHAVE] = json.loads(m.group(1))
            return "ok"
        if "removeItem" in js_expressions:
            self.ls.pop(CHAVE, None)
            return "ok"
        return None


class Base(unittest.TestCase):
    def preparar(self, sessao_ligada=True):
        self.st, remover = F.instalar()
        self.addCleanup(remover)
        self.nav = Navegador()
        mod = types.ModuleType("streamlit_js_eval")
        mod.streamlit_js_eval = self.nav.js
        mod.get_geolocation = lambda *a, **k: None
        sys.modules["streamlit_js_eval"] = mod
        for nome in ("supabase", "streamlit_searchbox"):
            sys.modules[nome] = MagicMock()
        sys.modules["pandas"] = MagicMock()
        self.addCleanup(lambda: [sys.modules.pop(n, None) for n in ("streamlit_js_eval", "supabase", "streamlit_searchbox", "pandas")])
        self.st.secrets.update({"APP_ENV": "prod", "SUPABASE_URL": "https://x.supabase.co", "SUPABASE_KEY": "k"})
        if sessao_ligada:
            self.st.secrets["SESSAO_PERSISTENTE"] = "1"
        self.sb = FakeSB()
        self.sb.tabelas["empresas"] = []
        self.sb.tabelas["profiles"] = [{
            "id": "p1", "email": "wil@x.com", "nome": "William", "pin_hash": hash_pin("wil@x.com", "1234"), "papel": "autonomo",
            "empresa_id": None, "state_key": "user_wil_x_com", "tentativas_falhas": 0, "bloqueado_ate": None}]
        self.sb.tabelas["user_states"] = [{"user_key": "user_wil_x_com", "version": 1, "state_json": estado_completo()}]
        import servicos_externos
        servicos_externos.get_supabase = lambda: self.sb
        import ui_sessao
        import auth_manager
        self.ui_sessao, self.auth = ui_sessao, auth_manager
        return self.st.session_state


class TestSessaoPersistente(Base):
    def test_desligada_por_padrao(self):
        self.preparar(sessao_ligada=False)
        self.assertFalse(self.ui_sessao.habilitada())
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")
        self.ui_sessao.processar_pendencias()
        self.assertEqual(self.nav.expressoes, [])                       # nem toca no navegador

    def test_sem_a_biblioteca_do_navegador_continua_funcionando(self):
        self.preparar()
        self.ui_sessao.streamlit_js_eval = None
        self.assertFalse(self.ui_sessao.habilitada())
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")

    def test_login_grava_o_codigo_no_aparelho_e_so_o_hash_no_banco(self):
        ss = self.preparar()
        self.st.entradas.update({"E-mail:": "wil@x.com", "PIN de Acesso (4 a 6 números):": "1234"})
        self.st.cliques.add("Entrar")
        self.st.nova_execucao()
        with self.assertRaises(F.Rerun):
            self.auth.render_tela_login()
        self.assertEqual(ss["perfil_logado"]["email"], "wil@x.com")
        self.assertNotIn("pin_hash", ss["perfil_logado"])
        token = ss["_token_gravar"]
        linha = self.sb.tabelas["sessoes"][0]
        self.assertEqual(linha["token_hash"], hash_token(token))
        self.assertNotIn(token, json.dumps(linha, default=str))
        # a execução seguinte (já logado) grava o código no aparelho; a primeira chamada ainda "carrega"
        self.ui_sessao.processar_pendencias()
        self.assertIn("_token_gravar", ss)
        self.ui_sessao.processar_pendencias()
        self.assertNotIn("_token_gravar", ss)
        self.assertEqual(self.nav.ls[CHAVE], token)

    def test_login_sem_marcar_manter_conectado_nao_cria_sessao(self):
        ss = self.preparar()
        self.st.entradas.update({"E-mail:": "wil@x.com", "PIN de Acesso (4 a 6 números):": "1234",
                                 "Manter conectado neste aparelho": False})
        self.st.cliques.add("Entrar")
        self.st.nova_execucao()
        with self.assertRaises(F.Rerun):
            self.auth.render_tela_login()
        self.assertNotIn("_token_gravar", ss)
        self.assertEqual(self.sb.tabelas.get("sessoes", []), [])

    def test_pin_errado_nao_cria_sessao(self):
        ss = self.preparar()
        self.st.entradas.update({"E-mail:": "wil@x.com", "PIN de Acesso (4 a 6 números):": "9999"})
        self.st.cliques.add("Entrar")
        self.st.nova_execucao()
        self.auth.render_tela_login()
        self.assertNotIn("perfil_logado", ss)
        self.assertEqual(self.sb.tabelas.get("sessoes", []), [])
        self.assertTrue([m for m in self.st.mensagens if m[0] == "error"])

    def _sessao_valida(self):
        from sessoes import criar_sessao
        token, _ = criar_sessao(self.sb, "p1")
        return token

    def test_atualizar_a_pagina_restaura_a_conta(self):
        ss = self.preparar()
        self.nav.ls[CHAVE] = self._sessao_valida()
        restaurar = lambda: self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id)
        self.assertEqual(restaurar(), "pendente")                      # lendo o aparelho
        self.assertEqual(restaurar(), "restaurado")
        self.assertEqual((ss["perfil_logado"]["email"], ss["perfil_logado"]["papel"], ss["perfil_logado"]["state_key"]),
                         ("wil@x.com", "autonomo", "user_wil_x_com"))
        self.assertNotIn("pin_hash", ss["perfil_logado"])
        self.assertEqual(ss["_token_atual"], self.nav.ls[CHAVE])

    def test_aparelho_sem_codigo_mostra_o_login(self):
        ss = self.preparar()
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "pendente")
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")
        self.assertNotIn("perfil_logado", ss)
        self.assertNotIn("_token_limpar", ss)

    def test_codigo_invalido_e_apagado_do_aparelho(self):
        ss = self.preparar()
        self.nav.ls[CHAVE] = "x" * 50
        self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id)
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")
        self.assertNotIn("perfil_logado", ss)
        self.assertEqual(ss["_token_limpar"], 1)
        self.ui_sessao.processar_pendencias()
        self.ui_sessao.processar_pendencias()
        self.assertNotIn(CHAVE, self.nav.ls)

    def test_conta_excluida_nao_restaura(self):
        ss = self.preparar()
        self.nav.ls[CHAVE] = self._sessao_valida()
        self.sb.tabelas["profiles"] = []                                 # o gestor removeu a conta
        self.sb.tabelas["sessoes"] = []                                  # (o banco apaga as sessões junto)
        self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id)
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")
        self.assertNotIn("perfil_logado", ss)

    def test_sessao_vencida_nao_restaura(self):
        ss = self.preparar()
        token = self._sessao_valida()
        self.sb.tabelas["sessoes"][0]["expira_em"] = "2020-01-01T00:00:00+00:00"
        self.nav.ls[CHAVE] = token
        self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id)
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")
        self.assertNotIn("perfil_logado", ss)

    def test_sair_apaga_no_banco_e_no_aparelho(self):
        ss = self.preparar()
        token = self._sessao_valida()
        self.nav.ls[CHAVE] = token
        ss.update({"perfil_logado": {"id": "p1"}, "db": {}, "_token_atual": token})
        self.ui_sessao.sair_da_conta()
        self.assertNotIn("perfil_logado", ss)
        self.assertNotIn("db", ss)
        self.assertIsNone(validar_sessao(self.sb, token))               # o código deixou de valer no banco
        self.ui_sessao.processar_pendencias()
        self.ui_sessao.processar_pendencias()
        self.assertNotIn(CHAVE, self.nav.ls)                            # e saiu do aparelho
        self.assertEqual(self.ui_sessao.tentar_restaurar(self.auth.carregar_perfil_por_id), "nada")   # sem reentrar sozinho

    def test_app_inteiro_atualizar_a_pagina_continua_logado(self):
        ss = self.preparar()
        self.nav.ls[CHAVE] = self._sessao_valida()

        def rodar():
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

        self.assertEqual(rodar(), "stop")                               # 1ª: lendo o aparelho ("Carregando…")
        self.assertTrue([m for m in self.st.mensagens if "Carregando" in m[1]])
        self.assertEqual(rodar(), "rerun")                              # 2ª: encontrou o código e restaurou
        self.assertIn("perfil_logado", ss)
        self.assertEqual(rodar(), "fim")                                # 3ª: app normal, dados da nuvem carregados
        self.assertEqual([m for m in self.st.mensagens if m[0] == "error"], [])
        self.assertTrue([m for m in self.st.mensagens if "Caixinha" in m[1]])

    def test_app_sem_sessao_mostra_o_login(self):
        self.preparar()

        def rodar():
            self.st.nova_execucao()
            try:
                runpy.run_path(os.path.join(RAIZ, "raiox_app.py"), run_name="__main__")
            except F.Stop:
                return "stop"
            finally:
                self.st.fechar_execucao()
            return "fim"

        rodar()
        self.assertEqual(rodar(), "stop")
        self.assertTrue([m for m in self.st.mensagens if m[0] == "subheader" and "Entrar" in m[1]])


if __name__ == "__main__":
    unittest.main()
