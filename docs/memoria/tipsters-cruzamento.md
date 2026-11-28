---
name: tipsters-cruzamento
description: Como as apostas são ligadas às tips dos grupos (tipsters.py) e armadilhas já corrigidas
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-10-02T03:09:59.085Z
---

`tipsters.py` liga cada aposta a uma tip por: mesma casa + times (PT↔EN, palavras longas cortadas em 5 letras) + data do jogo; tip precisa ser postada ANTES da compra (horário real da compra vem de compras.py / trades da Sx). Desempate e conferência pelo mini-app (`leitor_tips.abrir_detalhes`): link com código do mercado (certeza), mesma odd (±2%), tipo de mercado e linha. Mercado diferente → "Própria".

Tolerância "tip postada depois da aposta": 1 min (era 5; com 5, aposta das 12:12 pegou tip do Nômade postada 12:15 em vez da do American Dream de 12:00). Usuário às vezes pega a MESMA tip duas vezes (um grupo e depois o outro) — duas compras separadas são legítimas.

**Why:** o usuário corrigiu vários casos manualmente (UPB, props de jogador, Azerbaijan, Benin, duas compras no mesmo mercado de grupos diferentes); cada correção virou regra.
**How to apply:** quando ele apontar tipster errado, investigar a tip real no canal (telethon, sessao_tips) e generalizar a regra, conferindo o efeito em todas as apostas (diff antes/depois). Ver também [[reacoes-nas-tips]].
