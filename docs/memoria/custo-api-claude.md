---
name: custo-api-claude
description: Créditos da API do Claude (console) estavam em US$3-4/dia; dono não sustenta. Evitar novas chamadas ao Sonnet
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-20T23:09:33.651Z
---

Em 20/12/2026 o dono mostrou o console: ~US$3-4/dia (quase tudo Sonnet 5.5, resto Haiku). "nao vou conseguir manter se for assim".
O contador interno do bot (autolidas `_api`) zera a cada reinício e subestima muito: confiar no console.
Maior gasto era a conferência dupla dos prints do Track (`track_print.CONFERENCIA_DUPLA`, ~240 Sonnet/dia): desligada a pedido dele.

**Why:** ele paga os créditos do próprio bolso; antes eu tinha prometido "US$20 dá para 2-3 meses".
**How to apply:** antes de pôr qualquer leitura nova pela API, estimar chamadas/dia × custo e preferir Haiku ou regras; nada de Sonnet/Opus em laço. Ver [[sistema-apostas]].
