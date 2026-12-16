import copy
import os
import sys
import unittest
from datetime import date
from unittest.mock import MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import fake_streamlit as F
import gastos_reais as G
from calculos_moto import custos_do_turno, migrate_data
from ids import garantir_ids
from test_app_smoke import estado_completo


def dados():
    db = estado_completo()
    db["abastecimentos"] = [
        {"data": "2026-11-20", "posto": "A", "litros": 8.0, "moto_id": "m1", "hodometro": 700, "valor_pago": 48.0, "preco_litro": 6.0},
        {"data": "2026-11-29", "posto": "B", "litros": 10.0, "moto_id": "m1", "hodometro": 950, "valor_pago": 60.0, "preco_litro": 6.0},
    ]
    db["manutencoes"] = [
        {"data": "2026-10-01", "moto_id": "m1", "hodometro": 400, "componente": "Par de Pneus", "oficina": "Poty", "valor_peca": 280.0, "valor_total": 300.0, "obs": ""},
        {"data": "2026-11-29", "moto_id": "m1", "hodometro": 900, "componente": "Troca de Óleo", "oficina": "Amaral", "valor_peca": 30.0, "valor_total": 30.0, "obs": ""},
    ]
    return garantir_ids(migrate_data(db))


class TestRelatorioComGastosReais(unittest.TestCase):
    def setUp(self):
        self.st, remover = F.instalar()
        self.addCleanup(remover)
        sys.modules["pandas"] = MagicMock()
        self.addCleanup(lambda: sys.modules.pop("pandas", None))
        import ui_relatorio
        self.ui = ui_relatorio
        self.db = dados()
        self.moto = self.db["motos"][0]
        self.motos = {"m1": self.moto}
        self.custos_fn = lambda t: custos_do_turno(t, self.motos, self.moto)
        self.st.session_state["rel_periodo"] = "Personalizado"
        self.st.session_state["rel_datas"] = (date(2026, 11, 1), date(2026, 11, 30))

    def render(self, papel="autonomo"):
        self.st.nova_execucao()
        try:
            self.ui.render_relatorio_gerencial(self.db, self.motos, self.moto, papel=papel)
        finally:
            self.st.fechar_execucao()
        return {m[1].split(":")[0]: m[1].split(": ", 1)[1] for m in self.st.mensagens if m[0] == "metric"}

    def test_valores_na_tela_batem_com_o_calculo(self):
        metricas = self.render()
        c = G.caixa(self.db["turnos"], self.db["abastecimentos"], self.db["manutencoes"], "2026-11-01", "2026-11-30", None, self.custos_fn)
        self.assertEqual(metricas["Caixa real"], f"R$ {c['caixa_real']:.2f}")
        self.assertEqual(metricas["Lucro estimado"], f"R$ {c['lucro_estimado']:.2f}")
        self.assertEqual(metricas["Gasto real com combustível"], "R$ 108.00")
        self.assertEqual(metricas["Gasto em oficina"], "R$ 30.00")          # os R$ 300 de outubro ficam fora do período
        # o lucro estimado daqui é o mesmo "Lucro Líquido" do topo do relatório
        self.assertEqual(metricas["Lucro Líquido"], metricas["Lucro estimado"])

    def test_caixa_real_ignora_gasto_de_antes_do_primeiro_turno(self):
        metricas = self.render()
        c = G.caixa(self.db["turnos"], self.db["abastecimentos"], self.db["manutencoes"], "2026-11-01", "2026-11-30", None, self.custos_fn)
        self.assertEqual(c["combustivel_real"], 60.0)                       # o abastecimento de 20/11 é anterior ao 1º turno (28/11)
        self.assertEqual(metricas["Gasto real com combustível"], "R$ 108.00")   # mas a aba Combustível mostra o gasto do período todo
        self.assertEqual(metricas["Caixa real"], f"R$ {c['caixa_real']:.2f}")
        self.assertTrue([m for m in self.st.mensagens if m[0] == "caption" and "anteriores ao primeiro turno" in m[1]])

    def test_saldo_da_caixinha_ignora_manutencao_de_antes_do_primeiro_turno(self):
        metricas = self.render()
        s = G.saldo_caixinha(self.db["turnos"], self.db["manutencoes"], "2026-11-01", "2026-11-30", None, self.custos_fn)
        self.assertEqual(metricas["Gasto em oficina"], "R$ 30.00")
        self.assertEqual(metricas["Saldo"], f"R$ {s['saldo']:.2f}")
        self.assertEqual(s["oficina_total"], 30.0)                          # os R$ 300 de 01/10 não contam
        self.assertTrue([m for m in self.st.mensagens if m[0] in ("success", "warning") and "reserva" in m[1].lower()])

    def test_filtro_de_cliente_esconde_caixa_e_saldo(self):
        self.st.session_state["rel_Clientes"] = ["Golden"]
        metricas = self.render()
        self.assertNotIn("Caixa real", metricas)
        self.assertNotIn("Saldo", metricas)
        self.assertTrue([m for m in self.st.mensagens if m[0] == "info" and "deixe os filtros" in m[1]])
        self.assertIn("Gasto real com combustível", metricas)               # combustível e oficina continuam

    def test_periodo_sem_turnos_ainda_mostra_gastos_reais(self):
        self.st.session_state["rel_datas"] = (date(2026, 11, 20), date(2026, 11, 20))
        metricas = self.render()
        self.assertTrue([m for m in self.st.mensagens if m[0] == "warning" and "Nenhum turno" in m[1]])
        self.assertEqual(metricas["Gasto real com combustível"], "R$ 48.00")
        self.assertNotIn("Faturamento Bruto", metricas)

    def test_gestor_com_varias_motos(self):
        outra = copy.deepcopy(self.moto)
        outra["id"], outra["apelido"] = "m2", "Fazer"
        self.motos["m2"] = outra
        self.db["motos"].append(outra)
        self.db["abastecimentos"].append({"data": "2026-11-25", "posto": "C", "litros": 5.0, "moto_id": "m2", "hodometro": 100,
                                          "valor_pago": 30.0, "preco_litro": 6.0, "id": "a_extra"})
        metricas = self.render(papel="gestor")
        self.assertEqual(metricas["Gasto real com combustível"], "R$ 138.00")
        self.st.session_state["rel_Motos"] = ["Bros"]                       # filtra uma moto
        metricas = self.render(papel="gestor")
        self.assertEqual(metricas["Gasto real com combustível"], "R$ 108.00")

    def test_sem_nenhum_lancamento(self):
        self.db.update({"turnos": [], "abastecimentos": [], "manutencoes": []})
        self.render()
        self.assertTrue([m for m in self.st.mensagens if m[0] == "info" and "Ainda não há lançamentos" in m[1]])

    def test_so_abastecimento_sem_turnos_nao_quebra(self):
        self.db["turnos"] = []
        metricas = self.render()
        self.assertEqual(metricas["Gasto real com combustível"], "R$ 108.00")
        self.assertTrue([m for m in self.st.mensagens if "primeiro turno" in m[1]])

    def test_consumo_real_aparece(self):
        metricas = self.render()
        self.assertEqual(metricas["Consumo real"], "25.0 km/L")             # 250 km com 10 L


if __name__ == "__main__":
    unittest.main()
