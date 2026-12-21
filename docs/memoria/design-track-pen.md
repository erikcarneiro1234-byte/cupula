---
name: design-track-pen
description: Visual novo do Track (Modelo 1 + linha do dia + logos das casas) NO AR desde 21/12/2026
metadata:
  type: project
---
O dono escolheu "tudo do 1, e a linha do tempo do 3" com as logos das casas (vindas do autotracker), testou a cópia e aprovou: no ar desde 21/12/2026. "depois podemos ir atualizando se quisermos".
Agora se edita direto o `track_modelo.html` (o `docs/design/novo/aplicar.py` só serve por cima da página ANTIGA). Página antiga: commit 961b5bf ou `/opt/cupula/versoes/2026-12-21_003909`. Desenhos em `docs/design/`.
**Why:** ele gosta de mexer num teste antes de subir mudança visual.
**How to apply:** para mudança visual, mostrar primeiro com dados inventados (base: `docs/design/novo/prova.py`). Casa sem logo mostra as iniciais; logo nova entra em LOGOS (webp 60px em base64) e apelido em LOGO_AP. Odd antiga ("era 1,38") só aparece se o servidor mandar `era` em so_novas. O .pen só abre pelo MCP do pen.dev.

- 21/12/2026: superodds da Central/Resumo mostram o "Vale X%" do post (gravado em `superodd_links.json` por `guardar_link`). Stake padrão do dono **nas superodds = R$ 100** (`SO_UNIDADE` em track.py), só para o R$ ao lado do %; o valor planilhado continua contas x limite. Justa de prop da NBA estimada por outra linha: desvios recalibrados com jogos reais (`_PROP_DP` no autotracker.py).
