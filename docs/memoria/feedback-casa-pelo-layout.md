---
name: feedback-casa-pelo-layout
description: Tip sem link/nome de casa: descobrir a casa pelo layout do print (resultados._casa_do_layout)
metadata:
  type: feedback
---
Quando a tip vem só com print (sem link nem nome da casa), a casa tem que sair pelo jeito do bilhete — o usuário espera que o bot "identifique o padrão das casas".
**Why:** 26/11 tip Atletico Colina (print CopaWin "Aposta: R$ 100,00 Retorno: R$ 195,00") ficou "falta" casa no Track; ele reclamou que dava pra saber pelo layout.
**How to apply:** só usar frases exclusivas de uma casa no histórico de tips (conferir em cupula_tips.json por casa antes). Hoje: CopaWin "Aposta: R$ … Retorno: R$" / "Retorno Potencial" / "Seleções combinadas"; 99play "Ganhos possíveis"; Cloudbet "Aposta máxima…Retornos" (_casa_do_print). Ambíguas (não decidem): "Pagamento" (Stake/Shuffle), "Ganho potencial" (Futamina/Bingo/BC.Game). Novo layout visto → acrescentar. Ver [[resultados-cupula]].
