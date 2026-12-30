---
name: feedback-status-manual-vale
description: "Aposta do Track com status marcado à mão (\"status\" em mao) está certa — não corrigir pela fonte"
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-17T18:41:13.619Z
---

Aposta do Track com resultado marcado à mão (campo `mao` contém "status") está CERTA, mesmo se a fonte (ESPN/365)
disser outra coisa (ex.: jogador não jogou mas está green/red). Não corrigir nem perguntar.

**Why:** 17/12/2026 o dono: "se foi marcado a mão, está certa. eu marco só quando confiro corretamente ou quando a casa
pagou errado".

**How to apply:** ao rechecar resultados (ex.: caçar reds errados por correção de estatística), só mexer nas liquidadas
automaticamente (sem "status" em `mao`). Erros achados assim em 17/12: Derrick Jones Jr. (Track 10782) e AJ Dybantsa
(10181) — fonte marcou o número antes da correção. Ver [[resultados-cupula]].
