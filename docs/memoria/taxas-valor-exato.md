---
name: taxas-valor-exato
description: "Usuário exige valores 100% exatos no painel — sempre contar taxas das casas (stake = dinheiro que saiu, odd real com taxa)"
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-10-02T20:10:58.527Z
---

Painel tem que bater centavo a centavo com o dinheiro real. Taxas das casas entram no valor apostado: stake = o que saiu da carteira (com taxa), `odd` = retorno/stake (odd real), `odd_casa` = preço da casa sem taxa (usado só para ligar à tip).

- Kalshi: fee_cost / fees_paid_dollars somados ao custo.
- Polymarket: cobra taxa (~3% em esportes) — o `usdcSize` da /activity e o `total_cost_usdc` já incluem; a tela da Poly mostra o custo SEM taxa ($5,00 vs $5,16 real em 02/10/2026).
- Predict: mercados têm feeRateBps 200; API pública de posições não mostra a taxa paga — não confirmado se o stake (cotas × preço médio) inclui.

**Why:** usuário notou $5,16 no painel vs $5,00 na Poly e pediu: "preste sempre atenção a essas taxas, eu quero sempre o valor 100% certo".
**How to apply:** ao mexer em qualquer casa, conferir se o custo inclui taxa e se a conta stake × odd = retorno fecha. Ver [[sistema-apostas]].
