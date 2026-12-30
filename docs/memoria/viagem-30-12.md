---
name: viagem-30-12
description: "Dono viaja em 30/12/2026 e quer o modelo NBA/robô \"perfeito\" até lá, sem precisar pegar o telefone na praia"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-24T00:32:50.600Z
---

Em 23/12/2026 o dono disse: "Até eu ir viajar, no dia 30, isso precisa estar perfeito. não quero nem pegar o telefone lá na praia".
Ele liberou fazer todas as melhorias do modelo NBA ([[modelo-nba]]), na ordem que eu achar melhor:
1. CLV de todos os avisos (feito 23/12: site_nba.py guarda justa Pinnacle/FanDuel nos 12 min antes do jogo; justa a cada 3 min perto do jogo).
2. Calibração projeção x resultado por estatística/tipo de notícia (23/12, 38 avisos: overs projetaram 16,4, real 12,1, linha 13,4 — o modelo exagera o ganho do reserva; amostra pequena e concentrada).
3. Curva certa por estatística (REB/AST contagem baixa).
4. Justa com várias referências e pesos (Pinnacle/FanDuel/DraftKings).
5. Stake menor quando a notícia é boato (sem informe oficial).

**Why:** ele não quer intervir durante a viagem; erro do robô tem que se corrigir sozinho ([[feedback-investigar-erros]], [[feedback-nada-na-mao]]).
**How to apply:** priorizar robustez (nada que pare sozinho, avisos só do que importa), medir antes de mudar o método, e deixar tudo testado até 29/12.
