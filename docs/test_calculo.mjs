// Rode com: node --test docs/test_calculo.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
// o cálculo fica embutido no index.html (arquivo único); extrai o trecho e executa
const html = readFileSync(new URL("./index.html", import.meta.url), "utf8");
const trecho = html.split("/* CALCULO-INICIO */")[1].split("/* CALCULO-FIM */")[0];
new Function(trecho)();
const C = globalThis.Calculo;
const ZERO = { "Binance": 0, "Mercado Bitcoin": 0 };
const SEM_SAQUE = { "Binance": {}, "Mercado Bitcoin": {} };
const perto = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

test("compra percorre níveis", () => {
  const { qtd, gasto } = C.comprarComReais([[101, 1], [100, 1]], 150);
  perto(gasto, 150); perto(qtd, 1 + 50 / 101);
});
test("venda percorre níveis", () => {
  const { recebido, vendido } = C.venderQuantidade([[99, 1], [100, 0.5]], 1);
  perto(recebido, 99.5); perto(vendido, 1);
});
test("formatos do livro", () => {
  assert.deepEqual(C.normalizaNiveis([["1.5", "2"]]), [[1.5, 2]]);
  assert.deepEqual(C.normalizaNiveis([{ price: "3", quantity: "4" }]), [[3, 4]]);
});
test("sem taxas, lucro igual ao spread", () => {
  const r = C.simular("BTC", "Binance", "Mercado Bitcoin",
    { asks: [[100, 1000]] }, { bids: [[102, 1000]] }, 1000, ZERO, SEM_SAQUE);
  perto(r.lucro, 20); perto(r.lucroPct, 2); assert.ok(r.liquidezOk);
});
test("taxas comem spread pequeno", () => {
  const r = C.simular("BTC", "Binance", "Mercado Bitcoin",
    { asks: [[100, 1000]] }, { bids: [[100.3, 1000]] }, 10000,
    { "Binance": 0.001, "Mercado Bitcoin": 0.007 }, SEM_SAQUE);
  assert.ok(r.lucro < 0);
});
test("taxa de saque", () => {
  const r = C.simular("BTC", "Binance", "Mercado Bitcoin",
    { asks: [[100, 1000]] }, { bids: [[100, 1000]] }, 1000, ZERO,
    { "Binance": { BTC: 0.5 }, "Mercado Bitcoin": {} });
  perto(r.lucro, -50);
});
test("pouca liquidez", () => {
  const r = C.simular("BTC", "Binance", "Mercado Bitcoin",
    { asks: [[100, 1]] }, { bids: [[110, 1000]] }, 10000, ZERO, SEM_SAQUE);
  assert.equal(r.liquidezOk, false);
});
test("dois sentidos", () => {
  const livros = { "Binance": { asks: [[100, 1e6]], bids: [[99, 1e6]] },
                   "Mercado Bitcoin": { asks: [[101, 1e6]], bids: [[100.5, 1e6]] } };
  assert.equal(C.avaliarMoeda("ETH", livros, 1000).length, 2);
});
test("mesmo resultado do Python (caso com taxas padrão)", () => {
  // monitor.simular (Python) dá -20,8465 neste mesmo livro
  const r = C.simular("BTC", "Binance", "Mercado Bitcoin",
    { asks: [[500000, 1], [500100, 2]] }, { bids: [[505000, 0.5], [504000, 1]] }, 10000);
  assert.ok(Math.abs(r.lucro - (-20.8465)) < 1e-4, String(r.lucro));
});
