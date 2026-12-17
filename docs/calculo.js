// Cálculo da arbitragem: mesma conta do monitor.py, em JavaScript.
// Funções puras, testadas em test_calculo.mjs. Nada aqui envia ordens.
(function (raiz) {
  const CORRETORAS = ["Binance", "Mercado Bitcoin"];

  const TAXA_NEGOCIACAO = { "Binance": 0.0010, "Mercado Bitcoin": 0.0070 };

  const TAXA_SAQUE = {
    "Binance": { BTC: 0.00008, ETH: 0.0012, USDT: 1.0, SOL: 0.008, XRP: 0.2 },
    "Mercado Bitcoin": { BTC: 0.0001, ETH: 0.005, USDT: 3.0, SOL: 0.01, XRP: 0.3 },
  };

  function normalizaNiveis(niveis) {
    return (niveis || []).map(n => Array.isArray(n)
      ? [Number(n[0]), Number(n[1])]
      : [Number(n.price ?? n.p), Number(n.quantity ?? n.amount ?? n.q)]);
  }

  function comprarComReais(asks, reais) {
    let qtd = 0, gasto = 0;
    for (const [preco, q] of [...asks].sort((a, b) => a[0] - b[0])) {
      const resta = reais - gasto;
      if (resta <= 1e-12) break;
      if (preco * q <= resta) { qtd += q; gasto += preco * q; }
      else { qtd += resta / preco; gasto += resta; break; }
    }
    return { qtd, gasto };
  }

  function venderQuantidade(bids, quantidade) {
    let recebido = 0, vendido = 0;
    for (const [preco, q] of [...bids].sort((a, b) => b[0] - a[0])) {
      const resta = quantidade - vendido;
      if (resta <= 1e-15) break;
      const x = Math.min(q, resta);
      recebido += x * preco; vendido += x;
    }
    return { recebido, vendido };
  }

  function simular(moeda, compraEm, vendaEm, livroCompra, livroVenda, capital,
                   taxaNeg = TAXA_NEGOCIACAO, taxaSaque = TAXA_SAQUE) {
    const asks = livroCompra && livroCompra.asks, bids = livroVenda && livroVenda.bids;
    if (!asks || !asks.length || !bids || !bids.length) return null;
    const melhorAsk = Math.min(...asks.map(n => n[0]));
    const melhorBid = Math.max(...bids.map(n => n[0]));
    const spread = (melhorBid - melhorAsk) / melhorAsk * 100;

    let { qtd, gasto } = comprarComReais(asks, capital);
    let liquidezOk = gasto >= capital * 0.999;
    if (qtd <= 0) return null;
    const precoCompra = gasto / qtd;

    qtd *= 1 - taxaNeg[compraEm];
    qtd -= (taxaSaque[compraEm] || {})[moeda] || 0;
    if (qtd <= 0) {
      return { moeda, compraEm, vendaEm, capital: gasto, precoCompra, precoVenda: 0,
               spread, lucro: -gasto, lucroPct: -100, liquidezOk };
    }
    let { recebido, vendido } = venderQuantidade(bids, qtd);
    if (vendido < qtd * 0.999) liquidezOk = false;
    const precoVenda = vendido ? recebido / vendido : 0;
    recebido *= 1 - taxaNeg[vendaEm];
    const lucro = recebido - gasto;
    return { moeda, compraEm, vendaEm, capital: gasto, precoCompra, precoVenda,
             spread, lucro, lucroPct: gasto ? lucro / gasto * 100 : 0, liquidezOk };
  }

  function avaliarMoeda(moeda, livros, capital, taxaNeg, taxaSaque) {
    const out = [];
    for (const a of CORRETORAS) for (const b of CORRETORAS) {
      if (a === b || !livros[a] || !livros[b]) continue;
      const r = simular(moeda, a, b, livros[a], livros[b], capital, taxaNeg, taxaSaque);
      if (r) out.push(r);
    }
    return out;
  }

  raiz.Calculo = { CORRETORAS, TAXA_NEGOCIACAO, TAXA_SAQUE, normalizaNiveis,
                   comprarComReais, venderQuantidade, simular, avaliarMoeda };
})(typeof window !== "undefined" ? window : globalThis);
