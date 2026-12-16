---
name: aposta-auto-chimpa
description: "Aposta automática 15/12: tips do Chimpa (Chasing/Cobaias) na Cloudbet e Golazo pela API; 1u=R$50; começa em SIMULAÇÃO, só o dono liga o real"
metadata:
  type: project
---

Pedido do dono em 15/12/2026: as tips de **Chimpa Chasing** e **Cobaias do Chimpa** cuja casa é a **Cloudbet** ou a **Golazo**
(4casters) devem virar aposta sozinha, na própria casa, pelas APIs oficiais. A Kalshi fica de fora por enquanto. A Polymarket
não entra porque precisa de VPN.

- Módulo `aposta_auto.py`, chamado em `cupula._conferir_e_avisar` (depois da 2ª leitura; tip `divergente` é pulada).
- **1u = R$50** só para estas apostas. Desde 16/12 a unidade geral (`cupula.UNIDADE_BRL`) também é R$50.
- Sem valor máximo ("pega todas que der, enquanto tiver saldo"). Odd da casa agora ≥ odd da tip. Só antes do jogo.
- Tip com mais de 30 min é ignorada. A mesma seleção nos dois tópicos não duplica.
- Modo em `aposta_auto_estado.json`; o padrão é **simulação**, com aviso "apostaria…" no privado.
  - Comandos no privado do AUTOMAÇÃO: `apostas`, `apostas teste`, `apostas on`, `apostas off`.
  - **Só o dono liga o real** (`apostas on`). O Claude nunca liga.
- Registro de tudo em `aposta_auto.json`, base da futura planilha separada no Track, pedida pelo dono.

Mapeamento:
- Cloudbet: props `<esporte>.player_props_<stat>_player_ou_incl_ot`, `moneyline`/`winner`, `handicap` (params = handicap do
  mandante), `totals`. No `_detalhe` o esporte vem "ice-hockey", com hífen.
- Golazo: props são `propGames` com nome tipo "NOME (GOALS)", "(SHOTS ON GOAL)", "(P+R+A)", "(3 POINT FG)".
  - Ordem `fillAndKill` com a odd mínima em americana.
  - `sumUntaken` = ganho disponível.
- Ainda não cobertos: períodos (1T/HT), 1x2 de futebol na Golazo, dnb fora do futebol.

Ver também [[sem-aposta-automatica]] (combinado antigo da Cloudbet) e [[golazo-ev]].
