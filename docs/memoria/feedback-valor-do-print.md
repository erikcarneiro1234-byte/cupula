---
name: feedback-valor-do-print
description: Print mandado ao Cúpula Track com o valor aparecendo -> planilhar com ESSE valor (nada de 5 contas x R$50 da 99play)
metadata:
  node_type: memory
  type: feedback
  originSessionId: cbccd223-8a30-4cf7-8e5d-fbb4d5f94c39
  modified: 2026-12-09T12:42:11.965Z
---

Quando o dono manda print com o valor da aposta aparecendo, o Track planilha com o valor do print. As "5 contas x R$ 50"
da 99play (track.CONTAS_99 / _contas_padrao) só valem para print SEM valor e para 👍 em tip.

**Why:** 09/12 print da 99play mostrava R$ 35 e o Track gravou 5x50 (ele tocou "1" e ficou R$ 50); ele reclamou.
**How to apply:** track_print marca "valor" em b["mao"] quando o print traz valor, e _contas_padrao respeita o "mao".
Relacionado: [[taxas-valor-exato]].

09/12 (dono, enfático): o padrão de 5 contas da 99play vale SÓ para as superodds/Golden Boost que o bot puxa do AutoTracker e posta no Envios Cúpula (tip com "superodd": True; track._e_superodd). Tip normal da 99play = valor que o tipster indicar (u × 100) ou o valor do print.
