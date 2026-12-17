#!/usr/bin/env python3
"""
Resumo do histórico gravado pelo monitor (oportunidades.csv).

Uso:
    python relatorio.py
    python relatorio.py --csv outro_arquivo.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict


def carregar(caminho: str) -> list[dict]:
    with open(caminho, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def resumir(linhas: list[dict]) -> list[dict]:
    grupos = defaultdict(list)
    for l in linhas:
        grupos[(l["moeda"], l["compra_em"], l["venda_em"])].append(l)
    resumo = []
    for (moeda, compra, venda), ls in sorted(grupos.items()):
        lucros = [float(l["lucro_liquido"]) for l in ls]
        pcts = [float(l["lucro_pct"]) for l in ls]
        positivas = [l for l in ls if float(l["lucro_liquido"]) > 0 and l["liquidez_ok"] == "1"]
        resumo.append({
            "moeda": moeda,
            "compra_em": compra,
            "venda_em": venda,
            "observacoes": len(ls),
            "com_lucro": len(positivas),
            "pct_com_lucro": len(positivas) / len(ls) * 100,
            "melhor_lucro": max(lucros),
            "melhor_pct": max(pcts),
            "media_pct": sum(pcts) / len(pcts),
            "lucro_somado": sum(float(l["lucro_liquido"]) for l in positivas),
        })
    return resumo


def brl(v: float) -> str:
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def imprimir(linhas: list[dict], resumo: list[dict]) -> None:
    if not linhas:
        print("O arquivo está vazio. Rode o monitor por um tempo antes.")
        return
    print(f"Período: {linhas[0]['data_hora']} até {linhas[-1]['data_hora']}")
    print(f"Total de simulações: {len(linhas)}\n")
    print(f"{'Moeda':<6} {'Compra em':<16} {'Vende em':<16} {'Obs.':>6} {'C/ lucro':>9} "
          f"{'Média %':>8} {'Melhor %':>9} {'Melhor lucro':>15}")
    for r in resumo:
        print(f"{r['moeda']:<6} {r['compra_em']:<16} {r['venda_em']:<16} {r['observacoes']:>6} "
              f"{r['com_lucro']:>9} {r['media_pct']:>7.2f}% {r['melhor_pct']:>8.2f}% "
              f"{brl(r['melhor_lucro']):>15}")
    total_lucro = sum(r["com_lucro"] for r in resumo)
    print()
    if total_lucro == 0:
        print("Nenhuma oportunidade com lucro líquido e liquidez suficiente apareceu nesse período.")
    else:
        print(f"Momentos com lucro líquido e liquidez suficiente: {total_lucro}.")
        print("Lembre: o preço muda durante a transferência entre corretoras, que leva de")
        print("minutos a horas. Na prática, só daria para aproveitar tendo saldo nas duas ao mesmo tempo.")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Resumo do histórico do monitor de arbitragem.")
    p.add_argument("--csv", default="oportunidades.csv")
    args = p.parse_args(argv)
    try:
        linhas = carregar(args.csv)
    except FileNotFoundError:
        print(f"Arquivo {args.csv} não encontrado. Rode primeiro: python monitor.py")
        return 1
    imprimir(linhas, resumir(linhas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
