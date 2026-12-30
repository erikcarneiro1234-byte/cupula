---
name: liquidez-pinnacle
description: Regra do dono (29/12) — nunca pegar EV+ do AutoTracker com MAX da Pinnacle < US$500
metadata:
  type: feedback
---
29/12/2026 o dono: "IMPORTANTISSIMO DAQUI PRA FRENTE: jamais pegue apostas do autotracker que tiverem menos de 500$ de
liquidez na Pinnacle" (o "MAX $200" em vermelho do AutoTracker).
**Why:** pouca liquidez = risco de limitação da conta e valor da aposta duvidoso.
**How to apply:** no robô está em ev_autotracker.regras_do_dono (LIQ_MIN_PIN = 250, campo sharps[].limite da Pinnacle).
Depois baixou: "a partir de 1.500 REAIS... 250 dólares ou mais já está legal" -> US$250. Sem Pinnacle também bloqueia (dono: "sim, bloqueia também as sem Pinnacle"). Vale para qualquer casa nova do EV+ ([[jogada7]]).
