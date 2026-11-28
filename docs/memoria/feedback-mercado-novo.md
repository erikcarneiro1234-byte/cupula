---
name: feedback-mercado-novo
description: "Mercado ou esporte novo nas tips → identificar sozinho e já buscar fonte para o bot liquidar, sem esperar o usuário"
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-11-13T12:09:58.299Z
---

Sempre que aparecer um mercado novo ou um esporte novo nas tips (toda semana chega), Claude deve PERCEBER que é novo
e já procurar/testar uma fonte (do servidor, sem contornar proteção) e colocar no bot para liquidar sozinho. Não esperar
o usuário reclamar que ficou em aberto.

**Why:** 13/11/2026 o usuário teve que apontar tips de CS2 em aberto (HLTV bloqueia o servidor); pediu "seja mais
independente".

**How to apply:** ao registrar/ler tips ou ver não-lidas/pendências, comparar tipo/esporte com o que o bot já
liquida; se não liquida, buscar fonte (ex.: bo3.gg para CS2/Dota/Valorant/LoL desde 13/11), testar do servidor e
implementar. Ver [[resultados-cupula]], [[feedback-nao-escrever-tips]].
