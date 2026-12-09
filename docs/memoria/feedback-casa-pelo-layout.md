---
name: feedback-casa-pelo-layout
description: Tip sem link/nome de casa: descobrir a casa pelo layout do print (resultados._casa_do_layout)
metadata:
  type: feedback
---
Quando a tip vem só com print (sem link nem nome da casa), a casa tem que sair pelo jeito do bilhete — o usuário espera que o bot "identifique o padrão das casas".
**Why:** 26/11 tip Atletico Colina (print CopaWin "Aposta: R$ 100,00 Retorno: R$ 195,00") ficou "falta" casa no Track; ele reclamou que dava pra saber pelo layout.
**How to apply:** só usar frases exclusivas de uma casa no histórico de tips (conferir em cupula_tips.json por casa antes). Hoje: CopaWin "Aposta: R$ … Retorno: R$" / "Retorno Potencial" / "Seleções combinadas"; 99play "Ganhos possíveis"; Cloudbet "Aposta máxima…Retornos" (_casa_do_print). Ambíguas (não decidem): "Pagamento" (Stake/Shuffle), "Ganho potencial" (Futamina/Bingo/BC.Game). Novo layout visto → acrescentar. Ver [[resultados-cupula]].

**05/12 (Erik e Victor):** 1win troca de domínio (1wiksm.life, 1wmsy.life…): todo link `1w*.xxx` e todo `betting?sharebet=` = 1win (`_LINK_1WIN`); bilhete branco "Quantia da aposta / Possível vitória" = 1win. Casa que o leitor não conhece: o nome do site do 1º link vira a casa (`_casa_do_link`, com lista `_NAO_CASA` de sites que não são casa) em vez de "falta a casa". `entender()` procura a casa quando um leitor especial (combo etc.) não achou.
Tópico **Chimpa Chasing** (24164): formato "Entrada: Xu @odd na <Casa> | link · Fair atual · Liquidez Pinnacle · Calculadora (luckstips/lucxstips) · Jogo: dd/mm/aaaa às HH:MM" — leitor `_chimpa_chasing` (texto guardado vem numa linha só: separa pelos emojis). Casa = link logo depois da Entrada ("Bet25 Margem Zero" = Bet25; margem zero é só a margem; linha "Alt:" são outras casas). "Liquidez Pinnacle", "Fair…Pinnacle" e "Calculadora de stake" NUNCA são a casa (viravam Pinnacle/Stake em 15 tips de 04/12).
