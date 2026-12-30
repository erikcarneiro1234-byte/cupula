---
name: feedback-robo-baixar-antes
description: "Antes de subir arquivo do robô (/opt/robo), baixar a versão do servidor — outra sessão mexe lá direto"
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-26T13:59:20.567Z
---

Antes de copiar qualquer .py para /opt/robo, comparar com o que está no servidor (md5 sem \r) e partir da versão do servidor se ela mudou.

**Why:** 26/12 subi um ev_autotracker.py antigo do PC às 10:21 por cima da mudança de outra sessão (09:11, unidade R$100 / props R$50, função EV.unidade). Quebrou Bullsw/Coco/Chasing (AttributeError 'unidade') e ~40 min de apostas saíram com metade do valor. O dono: "a unidade é 100 agora lembra?".

**How to apply:** para cada arquivo: `diff <(tr -d '\r' < /opt/robo/X) <(tr -d '\r' < /tmp/s/<backup>)`; se o servidor difere do backup/PC, baixar, reaplicar o patch e só então subir. Unidade do robô desde 26/12: R$100, props de jogador R$50 (EV.unidade). Ver [[bot-superodds-pc]].
