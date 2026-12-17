# Monitor de arbitragem: Binance x Mercado Bitcoin

Programa em Python que compara os preços de BTC, ETH, USDT, SOL e XRP (em reais)
na Binance e no Mercado Bitcoin e calcula se haveria **lucro líquido** comprando
numa corretora e vendendo na outra, já descontando:

- a taxa de compra e a taxa de venda (ordens a mercado, "taker");
- a taxa de saque da moeda da corretora de origem para a de destino;
- o efeito da liquidez: a simulação percorre o livro de ofertas, então se o
  capital simulado "come" vários níveis de preço, isso aparece no resultado.

## Ele não mexe no seu dinheiro

O monitor **só lê preços públicos**. Não pede chave de API, não faz login e
**nunca envia ordens** de compra ou venda. Há um teste (`TestSomenteLeitura`)
que garante isso.

## Como instalar

Precisa só do Python 3.9 ou mais novo. Não há bibliotecas para instalar.

```bash
git clone https://github.com/rgcardozo-create/monitor-arbitragem.git
cd monitor-arbitragem
python monitor.py --uma-vez
```

No Windows, use `py` no lugar de `python` se o comando não for encontrado.

## Como usar

```bash
python monitor.py                                  # roda a cada 30 segundos
python monitor.py --uma-vez                        # uma rodada e sai
python monitor.py --capital 5000                   # simula com R$ 5.000
python monitor.py --intervalo 60                   # uma rodada por minuto
python monitor.py --moedas BTC ETH USDT            # só essas moedas
python monitor.py --sem-csv                        # não grava histórico
```

Cada rodada mostra uma linha por moeda e por sentido (comprar na Binance e
vender no Mercado Bitcoin, e o contrário):

```
Moeda  Compra em        Vende em           Spread    Lucro líquido        %
BTC    Binance          Mercado Bitcoin     0.21%       R$ -95,40   -0.95%
```

- **Spread**: diferença entre o melhor preço de venda numa e o melhor preço de
  compra na outra, sem taxas.
- **Lucro líquido**: quanto sobraria (ou faltaria) depois de todas as taxas.
- `>>> LUCRO` aparece quando o resultado é positivo.
- `(pouca liquidez)` aparece quando o livro de ofertas não aguenta o capital
  inteiro; nesse caso o lucro mostrado não é realista.

Pare com `Ctrl+C`. O histórico fica em `oportunidades.csv`.

## Relatório

Depois de deixar o monitor rodando por alguns dias:

```bash
python relatorio.py
```

Mostra, para cada moeda e sentido, quantas vezes houve lucro líquido com
liquidez suficiente, a média e o melhor resultado.

## Ver no celular

A pasta `docs/` tem uma versão em página web com a mesma conta, que roda no
navegador do celular. Com o GitHub Pages ligado (Settings > Pages > Branch
`main`, pasta `/docs`), ela fica em:

**https://rgcardozo-create.github.io/monitor-arbitragem/**

No iPhone, abra o link no Safari e use *Compartilhar > Adicionar à Tela de
Início* para ter um ícone. Dá para mudar o capital, escolher as moedas e
ajustar as taxas (ficam salvas no próprio aparelho). A página também só lê
preços públicos e nunca envia ordens.

Testes do cálculo em JavaScript: `node --test docs/test_calculo.mjs`.

## Ajuste as taxas antes de confiar nos números

As taxas ficam no topo do `monitor.py` (`TAXA_NEGOCIACAO` e `TAXA_SAQUE`).
Os valores que vêm no arquivo são **estimativas**. Confira nas páginas de
taxas da Binance e do Mercado Bitcoin, porque elas mudam com o tempo, com o
seu volume mensal e com a rede usada no saque (por exemplo, USDT na rede TRON
costuma ser bem mais barato que na Ethereum).

## Limitações

- A transferência entre corretoras leva de minutos a horas, e o preço muda
  nesse tempo. O monitor mostra o resultado **se tudo acontecesse no mesmo
  instante**. Na prática, só daria para aproveitar tendo saldo nas duas
  corretoras ao mesmo tempo.
- Não considera taxa de depósito ou saque em reais (Pix/TED), nem imposto.
- Uma diferença grande costuma ter um motivo: saques suspensos numa das
  corretoras, pouca liquidez ou risco da corretora. Confira antes de agir.
- As consultas usam as APIs públicas
  `api.binance.com/api/v3/depth` e `api.mercadobitcoin.net/api/v4/{par}/orderbook`.
  Se alguma delas mudar de formato, o monitor mostra um aviso para aquela moeda
  e continua com as outras.

## Testes

```bash
python -m unittest test_monitor.py
```
