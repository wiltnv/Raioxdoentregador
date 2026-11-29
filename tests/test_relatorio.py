import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import relatorio as R

CUSTOS = {"m1": 0.30, "m2": 0.50}


def turno(data="2026-11-10", moto="m1", km=100, bruto=200.0, extras=0.0, piloto="Zezinho",
          email="z@x.com", origens=None, dur=None, **kw):
    t = {"data": data, "moto_id": moto, "km": km, "bruto": bruto, "extras": extras,
         "piloto": piloto, "piloto_email": email,
         "ganho_app": 0.0, "ganho_estab": bruto, "estabelecimento": "X"}
    if origens is not None:
        t["origens"] = origens
    if dur:
        t["duracao_min"] = dur
    t.update(kw)
    return t


def org(id_, nome, valor):
    return {"local_id": id_, "local": nome, "valor": valor}


class TestPeriodo(unittest.TestCase):
    HOJE = date(2026, 11, 28)

    def test_intervalos(self):
        self.assertEqual(R.intervalo_periodo("Este mês", self.HOJE, "2026-11-21"), ("2026-11-01", "2026-11-28"))
        self.assertEqual(R.intervalo_periodo("Últimos 7 dias", self.HOJE, "x"), ("2026-11-22", "2026-11-28"))
        self.assertEqual(R.intervalo_periodo("Mês passado", self.HOJE, "x"), ("2026-10-01", "2026-10-31"))
        self.assertEqual(R.intervalo_periodo("Ciclo atual", self.HOJE, "2026-11-21"), ("2026-11-21", None))
        self.assertEqual(R.intervalo_periodo("Todos", self.HOJE, "x"), (None, None))

    def test_mes_passado_em_janeiro(self):
        self.assertEqual(R.intervalo_periodo("Mês passado", date(2027, 1, 15), "x"), ("2026-12-01", "2026-12-31"))


class TestCustos(unittest.TestCase):
    def test_despesa_e_liquido(self):
        t = turno(km=100, bruto=200.0, extras=10.0)
        self.assertAlmostEqual(R.despesa_turno(t, CUSTOS), 40.0)   # 100*0.30 + 10
        self.assertAlmostEqual(R.liquido_turno(t, CUSTOS), 160.0)

    def test_moto_desconhecida_usa_custo_padrao(self):
        t = turno(moto="apagada", km=10)
        self.assertAlmostEqual(R.despesa_turno(t, CUSTOS, custo_padrao=0.4), 4.0)


class TestFiltros(unittest.TestCase):
    def setUp(self):
        self.t = [
            turno("2026-11-01", "m1", piloto="Zezinho", email="z@x.com", origens=[org("a", "A", 100.0)]),
            turno("2026-11-10", "m2", piloto="Dito", email="d@x.com", origens=[org("b", "B", 100.0)]),
            turno("2026-11-20", "m1", piloto="Antigo", email=None, origens=None, ganho_estab=50.0, bruto=50.0),
        ]
        del self.t[2]["piloto_email"]

    def test_sem_filtro_devolve_tudo(self):
        self.assertEqual(len(R.filtrar_turnos(self.t)), 3)

    def test_por_data_moto_e_piloto(self):
        self.assertEqual(len(R.filtrar_turnos(self.t, data_ini="2026-11-05")), 2)
        self.assertEqual(len(R.filtrar_turnos(self.t, data_fim="2026-11-10")), 2)
        self.assertEqual(len(R.filtrar_turnos(self.t, moto_ids={"m2"})), 1)
        self.assertEqual(len(R.filtrar_turnos(self.t, pilotos={"d@x.com"})), 1)
        self.assertEqual(len(R.filtrar_turnos(self.t, pilotos={"nome:Antigo"})), 1)  # turno antigo, só com nome

    def test_por_cliente(self):
        self.assertEqual(len(R.filtrar_turnos(self.t, locais={"a"})), 1)
        self.assertEqual(len(R.filtrar_turnos(self.t, locais={"a", "b"})), 2)


class TestAgregacao(unittest.TestCase):
    def test_resumo(self):
        ts = [turno(km=100, bruto=200.0, extras=10.0), turno(moto="m2", km=50, bruto=100.0)]
        r = R.resumo(ts, CUSTOS)
        # despesa: 100*0.3+10 = 40 ; 50*0.5 = 25 -> 65
        self.assertEqual((r["turnos"], r["km"], r["bruto"], r["despesa"], r["liquido"]), (2, 150, 300.0, 65.0, 235.0))
        self.assertAlmostEqual(r["ganho_km"], 2.0)
        self.assertAlmostEqual(r["pct_despesa"], 21.7)

    def test_resumo_vazio_nao_quebra(self):
        r = R.resumo([], CUSTOS)
        self.assertEqual((r["turnos"], r["ganho_km"], r["pct_despesa"], r["liq_h"]), (0, None, None, None))

    def test_liquido_por_hora_ignora_turno_curto(self):
        ts = [turno(km=100, bruto=200.0, dur=120),   # liq 170 em 2h
              turno(km=1, bruto=50.0, dur=1)]       # 1 min: ignorado
        self.assertAlmostEqual(R.resumo(ts, CUSTOS)["liq_h"], 85.0)

    def test_por_moto_e_ordenacao(self):
        ts = [turno(moto="m1", bruto=100.0), turno(moto="m2", bruto=300.0), turno(moto="m1", bruto=50.0)]
        linhas = R.agrupar(ts, CUSTOS, lambda t: t["moto_id"], lambda t: t["moto_id"])
        self.assertEqual([l["grupo"] for l in linhas], ["m2", "m1"])
        self.assertEqual(linhas[1]["turnos"], 2)

    def test_pilotos_antigo_e_novo_ficam_separados(self):
        a = turno(piloto="Zé", email="ze@x.com")
        b = turno(piloto="Zé")
        del b["piloto_email"]
        linhas = R.agrupar([a, b], CUSTOS, R.chave_piloto, R.rotulo_piloto)
        self.assertEqual(len(linhas), 2)


class TestPorCliente(unittest.TestCase):
    def test_uma_origem_e_exato(self):
        t = turno(km=100, bruto=200.0, extras=10.0, origens=[org("a", "A", 200.0)])
        l = R.agrupar_por_cliente([t], CUSTOS)[0]
        self.assertEqual((l["grupo"], l["km"], l["bruto"], l["despesa"], l["liquido"]), ("A", 100.0, 200.0, 40.0, 160.0))

    def test_varias_origens_dividem_km_e_despesa_pelo_valor(self):
        t = turno(km=100, bruto=100.0, origens=[org("a", "A", 75.0), org("b", "B", 25.0)])
        linhas = {l["grupo"]: l for l in R.agrupar_por_cliente([t], CUSTOS)}
        self.assertEqual((linhas["A"]["km"], linhas["B"]["km"]), (75.0, 25.0))
        self.assertAlmostEqual(linhas["A"]["despesa"], 22.5)   # 30 * 0.75
        self.assertAlmostEqual(linhas["B"]["despesa"], 7.5)
        # a soma dos clientes fecha com o total
        self.assertAlmostEqual(sum(l["liquido"] for l in linhas.values()), R.resumo([t], CUSTOS)["liquido"])

    def test_turno_antigo_entra_pelo_nome(self):
        t = turno(km=10, bruto=50.0, ganho_app=0.0, ganho_estab=50.0, estabelecimento="Golden Sushi")
        l = R.agrupar_por_cliente([t], CUSTOS)[0]
        self.assertEqual((l["grupo"], l["bruto"]), ("Golden Sushi", 50.0))

    def test_nome_atual_substitui_o_nome_gravado(self):
        t = turno(origens=[org("a", "Golden", 100.0)])
        l = R.agrupar_por_cliente([t], CUSTOS, nomes_atuais={"a": "Golden Sushi Bar"})[0]
        self.assertEqual(l["grupo"], "Golden Sushi Bar")

    def test_turno_sem_valor_nao_gera_cliente(self):
        self.assertEqual(R.agrupar_por_cliente([turno(bruto=0.0, ganho_estab=0.0)], CUSTOS), [])


class TestDestaques(unittest.TestCase):
    def test_moto_pilotos_e_clientes(self):
        ts = [
            turno(moto="m1", km=100, bruto=300.0, piloto="Zé", email="ze", dur=120, origens=[org("a", "A", 300.0)]),
            turno(moto="m2", km=100, bruto=20.0, piloto="Dito", email="d", dur=120, origens=[org("b", "B", 20.0)]),
        ]
        moto = R.agrupar(ts, CUSTOS, lambda t: t["moto_id"], lambda t: t["moto_id"])
        pil = R.agrupar(ts, CUSTOS, R.chave_piloto, R.rotulo_piloto)
        cli = R.agrupar_por_cliente(ts, CUSTOS)
        achados = R.destaques(moto, pil, cli)
        textos = " ".join(t for _, t in achados)
        self.assertIn("m2", textos)          # moto mais cara por km (0,50 contra 0,30)
        self.assertIn("Zé", textos)          # melhor líquido por hora
        self.assertIn("B", textos)           # cliente B: bruto 20, despesa 50
        self.assertIn("alerta", [tipo for tipo, _ in achados])

    def test_uma_moto_so_nao_gera_comparacao(self):
        ts = [turno()]
        moto = R.agrupar(ts, CUSTOS, lambda t: t["moto_id"], lambda t: t["moto_id"])
        self.assertEqual([t for t, x in R.destaques(moto, [], []) if "Moto mais cara" in x], [])


class TestDetalhe(unittest.TestCase):
    def test_linhas_ordenadas_e_com_nome_da_moto(self):
        ts = [turno("2026-11-12", km=10, bruto=30.0), turno("2026-11-11", km=20, bruto=60.0, observacao="chuva")]
        d = R.linhas_detalhe(ts, CUSTOS, {"m1": "Bros"})
        self.assertEqual([x["data"] for x in d], ["2026-11-11", "2026-11-12"])
        self.assertEqual(d[0]["moto"], "Bros")
        self.assertEqual(d[0]["observacao"], "chuva")
        self.assertEqual(d[0]["liquido"], 54.0)


class TestCorrecoesDoPrint(unittest.TestCase):
    """Cenário do teste no staging: duas motos com o mesmo custo por km, um turno curto com gastos extras."""
    CUSTOS_IGUAIS = {"zezinho": 0.2863, "dito": 0.2863}

    def cenario(self):
        return [
            turno("2026-11-28", "zezinho", km=167, bruto=364.0, extras=16.0, piloto="zezinho", email="z@x.com", dur=120),
            turno("2026-11-29", "dito", km=30, bruto=30.0, extras=15.0, piloto="Dito", email="d@x.com", dur=60),
        ]

    def test_gastos_extras_nao_tornam_a_moto_mais_cara(self):
        ts = self.cenario()
        moto = R.agrupar(ts, self.CUSTOS_IGUAIS, lambda t: t["moto_id"], lambda t: t["moto_id"])
        por_nome = {l["grupo"]: l for l in moto}
        self.assertAlmostEqual(por_nome["dito"]["custo_km"], 0.286, places=3)       # sem os R$ 15 do dia
        self.assertAlmostEqual(por_nome["dito"]["gastos"], 15.0)
        self.assertAlmostEqual(por_nome["dito"]["despesa"], 23.59, places=2)         # a despesa continua completa
        achados = R.destaques(moto, [], [])
        self.assertEqual([x for _, x in achados if "Moto mais cara" in x], [])

    def test_amostra_pequena_nao_entra_na_comparacao_de_motos(self):
        custos = {"a": 0.2, "b": 0.6}
        ts = [turno(moto="a", km=200), turno(moto="b", km=20)]   # b tem só 20 km
        moto = R.agrupar(ts, custos, lambda t: t["moto_id"], lambda t: t["moto_id"])
        self.assertEqual([x for _, x in R.destaques(moto, [], []) if "Moto mais cara" in x], [])

    def test_moto_realmente_mais_cara_e_apontada(self):
        custos = {"a": 0.2, "b": 0.6}
        ts = [turno(moto="a", km=200), turno(moto="b", km=100)]
        moto = R.agrupar(ts, custos, lambda t: t["moto_id"], lambda t: t["moto_id"])
        textos = [x for _, x in R.destaques(moto, [], []) if "Moto mais cara" in x]
        self.assertEqual(len(textos), 1)
        self.assertIn("b", textos[0])

    def test_melhor_liquido_por_hora_exige_dois_pilotos(self):
        ts = self.cenario()
        um = R.agrupar(ts[:1], self.CUSTOS_IGUAIS, R.chave_piloto, R.rotulo_piloto)
        self.assertEqual([x for _, x in R.destaques([], um, []) if "Melhor líquido" in x], [])
        dois = R.agrupar(ts, self.CUSTOS_IGUAIS, R.chave_piloto, R.rotulo_piloto)
        self.assertEqual(len([x for _, x in R.destaques([], dois, []) if "Melhor líquido" in x]), 1)

    def test_resumo_separa_gastos_do_custo_dos_km(self):
        r = R.resumo(self.cenario(), self.CUSTOS_IGUAIS)
        self.assertAlmostEqual(r["gastos"], 31.0)
        self.assertAlmostEqual(r["despesa"], 197 * 0.2863 + 31.0, places=2)   # 87,40 como no print
        self.assertAlmostEqual(r["custo_km"], 0.286, places=3)


class TestUnificarPilotos(unittest.TestCase):
    def test_turno_antigo_junta_com_o_piloto_de_mesmo_nome(self):
        novo = turno(piloto="zezinho", email="z@x.com")
        antigo = turno(piloto="Zezinho")
        del antigo["piloto_email"]
        chave = R.criar_chave_piloto([novo, antigo])
        self.assertEqual(chave(novo), chave(antigo))
        linhas = R.agrupar([novo, antigo], CUSTOS, chave, R.rotulo_piloto)
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0]["turnos"], 2)

    def test_filtro_por_piloto_inclui_os_antigos(self):
        novo = turno(piloto="zezinho", email="z@x.com")
        antigo = turno(piloto="Zezinho")
        del antigo["piloto_email"]
        chave = R.criar_chave_piloto([novo, antigo])
        self.assertEqual(len(R.filtrar_turnos([novo, antigo], pilotos={"z@x.com"}, chave_piloto_fn=chave)), 2)

    def test_nome_com_dois_emails_nao_junta(self):
        a = turno(piloto="Zé", email="ze1@x.com")
        b = turno(piloto="Zé", email="ze2@x.com")
        antigo = turno(piloto="Zé")
        del antigo["piloto_email"]
        chave = R.criar_chave_piloto([a, b, antigo])
        self.assertEqual(chave(antigo), "nome:Zé")
        self.assertNotEqual(chave(a), chave(b))

    def test_nome_sem_email_correspondente_continua_separado(self):
        antigo = turno(piloto="Fulano")
        del antigo["piloto_email"]
        chave = R.criar_chave_piloto([antigo, turno(piloto="Outro", email="o@x.com")])
        self.assertEqual(chave(antigo), "nome:Fulano")


if __name__ == "__main__":
    unittest.main()
