---
name: reacoes-nas-tips
description: "Significado das reações do usuário nas tips dos canais Peixe (👍 peguei, 👎 odd caiu, outro emoji = não quis, sem reação = não peguei)"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-10-01T19:48:43.833Z
---

Nas tips dos canais Peixe Nômade, Peixe Caçador - FUTEBOL e Peixe Caçador - AMERICAN DREAM, a reação do próprio usuário diz se ele pegou a aposta:
- 👍 = peguei a aposta
- 👎 = não peguei porque a odd caiu
- qualquer outro emoji (❤, 🕊, 😁…) = não peguei porque não quis
- sem reação = não peguei

**Why:** o usuário pediu para o sistema usar esse padrão (01/10/2026) — ele não clica like em tip que não pegou.
**How to apply:** no cruzamento aposta↔tip ([[tipsters-cruzamento]]), tip com 👎/outro emoji nunca é ligada a aposta; 👍 tem prioridade. Na aba Tipsters do painel, mostrar tips enviadas x pegas x odd caiu x não quis. A reação é lida com a conta do usuário (sessao_tips) via chosen_order das reações.

**16/11/2026:** o 👾 nas tips de OUTRO bot (2%) sai pela conta do usuário só depois que ele lê o tópico (senão o tópico
vira lido e some a notificação). A conferência era 1x/min (usuário abria e não via nada) -> agora a cada ~4 s
(`reacoes_pendentes`, laço do cupula). Registro feito por SCRIPT à mão perde o 👾 (a thread morre com o script): enfileirar
com `cupula.reagir_no_grupo(msg_id, "👾", topico)` — o serviço lê a fila (cupula_reacoes.json).
