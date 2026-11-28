---
name: odd-multipla
description: odd de múltipla = produto das odds das seleções (regra do usuário); usar para preencher odd faltando e conferir leitura
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-11-02T22:55:43.793Z
---

Odd de múltipla é SEMPRE o produto das odds individuais das apostas (usuário, 02/11/2026).

**Why:** a legenda do 2% às vezes traz "0.25% - Múltipla" sem a odd; o bot não registrou nada (2%:5765). O usuário pediu para lembrar sempre.

**How to apply:** quando a múltipla vier sem odd, calcular o produto das seleções (já feito em `_varias_cloudbet`). Quando vier com odd, o produto serve para conferir se as pernas foram lidas certo (a `_multipla_1win` já exige produto ≈ odd final, 2%). EXCEÇÃO (confirmada pelo usuário 02/11): múltipla do MESMO JOGO ("criar aposta"/bet builder — Stake, 99play, CopaWin) NÃO é produto: vale a odd que a casa mostra, sem contas. Ver [[resultados-cupula]].
