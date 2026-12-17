#!/usr/bin/env python3
"""
Monitor de arbitragem Binance x Mercado Bitcoin (somente leitura).

Este programa APENAS consulta preços públicos. Ele não usa chave de API,
não faz login e NUNCA envia ordens de compra ou venda.

Para cada moeda, ele simula: "se eu comprasse R$ X numa corretora,
transferisse a moeda e vendesse na outra, quanto sobraria depois de
todas as taxas?" A simulação percorre o livro de ofertas, então leva em
conta a liquidez real e não só o melhor preço.

Uso:
    python monitor.py                       # roda a cada 30 s
    python monitor.py --uma-vez             # uma rodada só
    python monitor.py --capital 5000 --intervalo 60 --moedas BTC ETH USDT
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime

# ---------------------------------------------------------------------------
# CONFIGURAÇÃO: confira estes valores nas páginas de taxas das corretoras.
# As taxas mudam com o tempo e com o seu volume mensal.
# ---------------------------------------------------------------------------

# Taxa de negociação "taker" (ordem a mercado), em fração: 0.001 = 0,1%.
TAXA_NEGOCIACAO = {
    "Binance": 0.0010,
    "Mercado Bitcoin": 0.0070,
}

# Taxa de saque da moeda (em unidades da própria moeda), cobrada pela
# corretora DE ONDE a moeda sai. Valores aproximados: confira antes de usar.
TAXA_SAQUE = {
    "Binance": {
        "BTC": 0.00008,
        "ETH": 0.0012,
        "USDT": 1.0,   # rede TRC20 / similar
        "SOL": 0.008,
        "XRP": 0.2,
    },
    "Mercado Bitcoin": {
        "BTC": 0.0001,
        "ETH": 0.005,
        "USDT": 3.0,
        "SOL": 0.01,
        "XRP": 0.3,
    },
}

MOEDAS_PADRAO = ["BTC", "ETH", "USDT", "SOL", "XRP"]
CAPITAL_PADRAO = 10_000.0          # em reais
INTERVALO_PADRAO = 30              # segundos entre rodadas
PROFUNDIDADE_LIVRO = 100           # níveis do livro de ofertas
ARQUIVO_CSV = "oportunidades.csv"
TIMEOUT = 10

CORRETORAS = ("Binance", "Mercado Bitcoin")

# ---------------------------------------------------------------------------
# Busca de preços (somente endpoints públicos, somente GET)
# ---------------------------------------------------------------------------


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "monitor-arbitragem/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _normaliza_niveis(niveis) -> list[tuple[float, float]]:
    """Aceita [[preço, qtd], ...] ou [{"price":..,"quantity":..}, ...]."""
    saida = []
    for n in niveis or []:
        if isinstance(n, dict):
            preco = n.get("price") or n.get("p")
            qtd = n.get("quantity") or n.get("amount") or n.get("q")
        else:
            preco, qtd = n[0], n[1]
        saida.append((float(preco), float(qtd)))
    return saida


def livro_binance(moeda: str) -> dict:
    url = f"https://api.binance.com/api/v3/depth?symbol={moeda}BRL&limit={PROFUNDIDADE_LIVRO}"
    dados = _get_json(url)
    return {"asks": _normaliza_niveis(dados["asks"]), "bids": _normaliza_niveis(dados["bids"])}


def livro_mercado_bitcoin(moeda: str) -> dict:
    url = f"https://api.mercadobitcoin.net/api/v4/{moeda}-BRL/orderbook?limit={PROFUNDIDADE_LIVRO}"
    dados = _get_json(url)
    return {"asks": _normaliza_niveis(dados["asks"]), "bids": _normaliza_niveis(dados["bids"])}


BUSCADORES = {
    "Binance": livro_binance,
    "Mercado Bitcoin": livro_mercado_bitcoin,
}

# ---------------------------------------------------------------------------
# Cálculo (funções puras, testadas em test_monitor.py)
# ---------------------------------------------------------------------------


def comprar_com_reais(asks: list[tuple[float, float]], reais: float):
    """Percorre as ofertas de venda (asks, do menor preço para o maior)
    gastando `reais`. Devolve (quantidade_comprada, reais_gastos).
    Se o livro acabar antes, gasta só o que deu."""
    qtd_total = 0.0
    gasto = 0.0
    for preco, qtd in sorted(asks, key=lambda x: x[0]):
        restante = reais - gasto
        if restante <= 1e-12:
            break
        custo_nivel = preco * qtd
        if custo_nivel <= restante:
            qtd_total += qtd
            gasto += custo_nivel
        else:
            qtd_total += restante / preco
            gasto += restante
            break
    return qtd_total, gasto


def vender_quantidade(bids: list[tuple[float, float]], quantidade: float):
    """Percorre as ofertas de compra (bids, do maior preço para o menor)
    vendendo `quantidade`. Devolve (reais_recebidos, quantidade_vendida)."""
    recebido = 0.0
    vendido = 0.0
    for preco, qtd in sorted(bids, key=lambda x: -x[0]):
        restante = quantidade - vendido
        if restante <= 1e-15:
            break
        q = min(qtd, restante)
        recebido += q * preco
        vendido += q
    return recebido, vendido


@dataclass
class Resultado:
    moeda: str
    compra_em: str
    venda_em: str
    capital: float
    preco_medio_compra: float
    preco_medio_venda: float
    spread_bruto_pct: float     # diferença entre melhores preços, sem taxas
    lucro_liquido: float        # em reais, depois de todas as taxas
    lucro_pct: float
    liquidez_ok: bool           # o livro aguentou o capital inteiro?


def simular(moeda: str, compra_em: str, venda_em: str,
            livro_compra: dict, livro_venda: dict, capital: float,
            taxa_neg: dict | None = None, taxa_saque: dict | None = None) -> Resultado | None:
    """Compra `capital` reais de `moeda` em `compra_em`, saca para `venda_em`
    e vende lá. Devolve o resultado líquido, ou None se faltar dado."""
    taxa_neg = taxa_neg or TAXA_NEGOCIACAO
    taxa_saque = taxa_saque or TAXA_SAQUE
    asks, bids = livro_compra.get("asks"), livro_venda.get("bids")
    if not asks or not bids:
        return None

    melhor_ask = min(p for p, _ in asks)
    melhor_bid = max(p for p, _ in bids)
    spread_bruto = (melhor_bid - melhor_ask) / melhor_ask * 100

    qtd, gasto = comprar_com_reais(asks, capital)
    liquidez_ok = gasto >= capital * 0.999
    if qtd <= 0:
        return None
    preco_medio_compra = gasto / qtd

    # taxa de compra (descontada na moeda recebida)
    qtd *= 1 - taxa_neg[compra_em]
    # taxa de saque da corretora de origem
    qtd -= taxa_saque[compra_em].get(moeda, 0.0)
    if qtd <= 0:
        return Resultado(moeda, compra_em, venda_em, capital, preco_medio_compra,
                         0.0, spread_bruto, -gasto, -100.0, liquidez_ok)

    recebido, vendido = vender_quantidade(bids, qtd)
    if vendido < qtd * 0.999:
        liquidez_ok = False
    preco_medio_venda = recebido / vendido if vendido else 0.0
    # taxa de venda
    recebido *= 1 - taxa_neg[venda_em]

    lucro = recebido - gasto
    return Resultado(
        moeda=moeda,
        compra_em=compra_em,
        venda_em=venda_em,
        capital=gasto,
        preco_medio_compra=preco_medio_compra,
        preco_medio_venda=preco_medio_venda,
        spread_bruto_pct=spread_bruto,
        lucro_liquido=lucro,
        lucro_pct=lucro / gasto * 100 if gasto else 0.0,
        liquidez_ok=liquidez_ok,
    )


def avaliar_moeda(moeda: str, livros: dict, capital: float) -> list[Resultado]:
    """Testa os dois sentidos: comprar na A e vender na B, e o contrário."""
    resultados = []
    for a in CORRETORAS:
        for b in CORRETORAS:
            if a == b or a not in livros or b not in livros:
                continue
            r = simular(moeda, a, b, livros[a], livros[b], capital)
            if r:
                resultados.append(r)
    return resultados

# ---------------------------------------------------------------------------
# Saída
# ---------------------------------------------------------------------------

CAMPOS_CSV = ["data_hora", "moeda", "compra_em", "venda_em", "capital",
              "preco_medio_compra", "preco_medio_venda", "spread_bruto_pct",
              "lucro_liquido", "lucro_pct", "liquidez_ok"]


def salvar_csv(resultados: list[Resultado], caminho: str = ARQUIVO_CSV) -> None:
    novo = not os.path.exists(caminho)
    agora = datetime.now().isoformat(timespec="seconds")
    with open(caminho, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(CAMPOS_CSV)
        for r in resultados:
            w.writerow([agora, r.moeda, r.compra_em, r.venda_em, f"{r.capital:.2f}",
                        f"{r.preco_medio_compra:.8f}", f"{r.preco_medio_venda:.8f}",
                        f"{r.spread_bruto_pct:.4f}", f"{r.lucro_liquido:.2f}",
                        f"{r.lucro_pct:.4f}", int(r.liquidez_ok)])


def brl(v: float) -> str:
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def imprimir(resultados: list[Resultado], erros: list[str]) -> None:
    print(f"\n=== {datetime.now():%d/%m/%Y %H:%M:%S} ===")
    print(f"{'Moeda':<6} {'Compra em':<16} {'Vende em':<16} {'Spread':>8} {'Lucro líquido':>16} {'%':>8}")
    for r in sorted(resultados, key=lambda r: -r.lucro_pct):
        marca = ">>> LUCRO" if r.lucro_liquido > 0 else ""
        aviso = " (pouca liquidez)" if not r.liquidez_ok else ""
        print(f"{r.moeda:<6} {r.compra_em:<16} {r.venda_em:<16} {r.spread_bruto_pct:>7.2f}% "
              f"{brl(r.lucro_liquido):>16} {r.lucro_pct:>7.2f}% {marca}{aviso}")
    for e in erros:
        print(f"  aviso: {e}")


def rodada(moedas: list[str], capital: float, csv_path: str | None) -> list[Resultado]:
    resultados, erros = [], []
    for moeda in moedas:
        livros = {}
        for nome, buscar in BUSCADORES.items():
            try:
                livros[nome] = buscar(moeda)
            except Exception as e:  # rede, par inexistente, limite de requisições
                erros.append(f"{moeda} em {nome}: {e}")
        resultados.extend(avaliar_moeda(moeda, livros, capital))
    imprimir(resultados, erros)
    if csv_path and resultados:
        salvar_csv(resultados, csv_path)
    return resultados


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Monitor de arbitragem Binance x Mercado Bitcoin (somente leitura).")
    p.add_argument("--capital", type=float, default=CAPITAL_PADRAO, help="valor simulado em reais (padrão 10000)")
    p.add_argument("--intervalo", type=int, default=INTERVALO_PADRAO, help="segundos entre rodadas (padrão 30)")
    p.add_argument("--moedas", nargs="+", default=MOEDAS_PADRAO, help="moedas a comparar")
    p.add_argument("--csv", default=ARQUIVO_CSV, help="arquivo onde salvar o histórico")
    p.add_argument("--sem-csv", action="store_true", help="não salvar histórico")
    p.add_argument("--uma-vez", action="store_true", help="faz uma rodada e sai")
    args = p.parse_args(argv)

    moedas = [m.upper() for m in args.moedas]
    csv_path = None if args.sem_csv else args.csv
    print("Monitor de arbitragem (somente leitura: nenhuma ordem é enviada).")
    print(f"Capital simulado: {brl(args.capital)} | Moedas: {', '.join(moedas)}")
    try:
        while True:
            rodada(moedas, args.capital, csv_path)
            if args.uma_vez:
                break
            time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print("\nEncerrado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
