---
name: feedback-investigar-erros
description: "Todo ❌ erro do robô (EV+, NBA, superodds, Cocobet) → investigar e corrigir sozinho, sem o dono pedir"
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-23T17:05:42.389Z
---

23/12/2026, dono: "sempre que der erro, você precisa investigar sem eu precisar pedir e corrigir!" (print de "valor não entrou certo" da Ivibet).

**Why:** ele acompanha pelo celular e não quer ser o detector de bugs; erro repetido custa apostas boas.
**How to apply:** em toda sessão com o robô no ar, olhar o ev_log.txt e os avisos ❌ do AUTOMAÇÃO (tg_busca relatorio_erik_bot) e, para cada erro novo de código (não para regra do dono como "sem justa", "teto 4u", "odd abaixo da justa"), reproduzir sem apostar, corrigir, subir com o reinício "só quando parado" e contar a ele em 1-2 linhas. Ver [[bot-superodds-pc]] e [[feedback-nada-na-mao]].

Cúpula Auto (dono, 30/12): "todos esses problemas... já tem que deixar tudo 100% pros próximos clientes; o Soler é o testador".
Cada problema de um cliente de teste = corrigir de forma GERAL (todas as casas, todo cliente, com e sem proxy), não só no caso dele.
Feito em 30/12: janela de conectar em Chrome comum em todas as casas (menos CocoBet/Bota Ficha, "pw":1), ponte local para proxy
com senha, casa que exige proxy ("proxy":1, CopaWin) avisa em vez de abrir o 403, e o Terminei confere o login antes de conectar.
