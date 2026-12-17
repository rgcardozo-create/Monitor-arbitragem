"""Testes do cálculo. Rode com: python -m unittest test_monitor.py"""

import os
import tempfile
import unittest
from unittest import mock

import monitor
import relatorio

TAXA_ZERO = {"Binance": 0.0, "Mercado Bitcoin": 0.0}
SAQUE_ZERO = {"Binance": {}, "Mercado Bitcoin": {}}


class TestLivro(unittest.TestCase):
    def test_compra_percorre_niveis(self):
        asks = [(101.0, 1.0), (100.0, 1.0)]  # fora de ordem de propósito
        qtd, gasto = monitor.comprar_com_reais(asks, 150.0)
        self.assertAlmostEqual(gasto, 150.0)
        self.assertAlmostEqual(qtd, 1.0 + 50.0 / 101.0)

    def test_compra_livro_insuficiente(self):
        qtd, gasto = monitor.comprar_com_reais([(100.0, 1.0)], 500.0)
        self.assertAlmostEqual(qtd, 1.0)
        self.assertAlmostEqual(gasto, 100.0)

    def test_venda_percorre_niveis(self):
        bids = [(99.0, 1.0), (100.0, 0.5)]
        recebido, vendido = monitor.vender_quantidade(bids, 1.0)
        self.assertAlmostEqual(recebido, 50.0 + 49.5)
        self.assertAlmostEqual(vendido, 1.0)

    def test_normaliza_formatos(self):
        self.assertEqual(monitor._normaliza_niveis([["1.5", "2"]]), [(1.5, 2.0)])
        self.assertEqual(monitor._normaliza_niveis([{"price": "3", "quantity": "4"}]), [(3.0, 4.0)])


class TestSimulacao(unittest.TestCase):
    def test_sem_taxas_lucro_igual_spread(self):
        a = {"asks": [(100.0, 1000.0)], "bids": [(99.0, 1000.0)]}
        b = {"asks": [(103.0, 1000.0)], "bids": [(102.0, 1000.0)]}
        r = monitor.simular("BTC", "Binance", "Mercado Bitcoin", a, b, 1000.0, TAXA_ZERO, SAQUE_ZERO)
        self.assertAlmostEqual(r.lucro_liquido, 20.0)
        self.assertAlmostEqual(r.lucro_pct, 2.0)
        self.assertAlmostEqual(r.spread_bruto_pct, 2.0)
        self.assertTrue(r.liquidez_ok)

    def test_taxas_comem_spread_pequeno(self):
        a = {"asks": [(100.0, 1000.0)], "bids": []}
        b = {"asks": [], "bids": [(100.3, 1000.0)]}  # spread de 0,3%
        taxas = {"Binance": 0.001, "Mercado Bitcoin": 0.007}
        r = monitor.simular("BTC", "Binance", "Mercado Bitcoin", a, b, 10_000.0, taxas, SAQUE_ZERO)
        self.assertLess(r.lucro_liquido, 0)

    def test_taxa_de_saque_desconta_moeda(self):
        a = {"asks": [(100.0, 1000.0)], "bids": []}
        b = {"asks": [], "bids": [(100.0, 1000.0)]}
        saque = {"Binance": {"BTC": 0.5}, "Mercado Bitcoin": {}}
        r = monitor.simular("BTC", "Binance", "Mercado Bitcoin", a, b, 1000.0, TAXA_ZERO, saque)
        self.assertAlmostEqual(r.lucro_liquido, -50.0)  # 0,5 moeda x R$ 100

    def test_pouca_liquidez_e_marcada(self):
        a = {"asks": [(100.0, 1.0)], "bids": []}
        b = {"asks": [], "bids": [(110.0, 1000.0)]}
        r = monitor.simular("BTC", "Binance", "Mercado Bitcoin", a, b, 10_000.0, TAXA_ZERO, SAQUE_ZERO)
        self.assertFalse(r.liquidez_ok)

    def test_livro_vazio_retorna_none(self):
        self.assertIsNone(monitor.simular("BTC", "Binance", "Mercado Bitcoin",
                                          {"asks": []}, {"bids": []}, 100.0))

    def test_avalia_os_dois_sentidos(self):
        livros = {
            "Binance": {"asks": [(100.0, 1e6)], "bids": [(99.0, 1e6)]},
            "Mercado Bitcoin": {"asks": [(101.0, 1e6)], "bids": [(100.5, 1e6)]},
        }
        rs = monitor.avaliar_moeda("ETH", livros, 1000.0)
        self.assertEqual({(r.compra_em, r.venda_em) for r in rs},
                         {("Binance", "Mercado Bitcoin"), ("Mercado Bitcoin", "Binance")})


class TestSomenteLeitura(unittest.TestCase):
    def test_so_usa_get_sem_chave(self):
        """O monitor nunca deve enviar ordens: só faz GET em endpoints públicos."""
        chamadas = []

        def falso_get(url):
            chamadas.append(url)
            return {"asks": [["100", "10"]], "bids": [["99", "10"]]}

        with mock.patch.object(monitor, "_get_json", side_effect=falso_get):
            with tempfile.TemporaryDirectory() as d:
                monitor.rodada(["BTC"], 100.0, os.path.join(d, "x.csv"))
        self.assertEqual(len(chamadas), 2)
        for url in chamadas:
            self.assertNotIn("order?", url.lower())
            self.assertTrue("depth" in url or "orderbook" in url)
        with open(monitor.__file__, encoding="utf-8") as f:
            codigo = f.read()
        self.assertNotIn("POST", codigo)
        self.assertNotIn("api_key", codigo.lower())


class TestRelatorio(unittest.TestCase):
    def test_csv_e_resumo(self):
        a = {"asks": [(100.0, 1e6)], "bids": [(99.0, 1e6)]}
        b = {"asks": [(103.0, 1e6)], "bids": [(102.0, 1e6)]}
        r1 = monitor.simular("BTC", "Binance", "Mercado Bitcoin", a, b, 1000.0, TAXA_ZERO, SAQUE_ZERO)
        r2 = monitor.simular("BTC", "Mercado Bitcoin", "Binance", b, a, 1000.0, TAXA_ZERO, SAQUE_ZERO)
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "h.csv")
            monitor.salvar_csv([r1, r2], caminho)
            monitor.salvar_csv([r1], caminho)
            linhas = relatorio.carregar(caminho)
        self.assertEqual(len(linhas), 3)
        resumo = {(x["compra_em"], x["venda_em"]): x for x in relatorio.resumir(linhas)}
        ida = resumo[("Binance", "Mercado Bitcoin")]
        self.assertEqual(ida["observacoes"], 2)
        self.assertEqual(ida["com_lucro"], 2)
        self.assertAlmostEqual(ida["lucro_somado"], 40.0)
        self.assertEqual(resumo[("Mercado Bitcoin", "Binance")]["com_lucro"], 0)


if __name__ == "__main__":
    unittest.main()
