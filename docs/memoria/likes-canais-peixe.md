---
name: likes-canais-peixe
description: 👍 do dono nos canais Águas Profundas e Caçador vira aposta no Track (aguas_like.py), só para o dono
metadata:
  type: project
---
Desde 09/12/2026: o cupula.py lê pela conta do dono, a cada 15 s, os últimos posts do Águas Profundas e dos 2 canais do Caçador.
Usa GetMessagesReactions; chosen_order = reação da conta. Um 👍 novo vira aposta no Track do dono (aguas_like.py):
- stake = "🛑 x%" (Águas) ou "💰 xu" (Caçador);
- Caçador: abre o ABRIR TIP pela conta do dono;
- nomes: "Peixe" e "Cac fut" (mapa us["nomes"]).

Tirar o 👍 exclui a aposta, só depois de 2 leituras seguidas sem ele (o Telegram às vezes manda reação "min"). Estado em aguas_curtidas.json.

**Why:** pedido do dono. Os canais do Peixe são bloqueados (não dá para encaminhar) e canal não mostra quem reagiu.
**How to apply:** só vale para o dono. Não oferecer de novo para os outros membros (ele recusou em 09/12). Ligado a [[ivibet]].
