---
name: contas-casas
description: Contas do dono por perfil do navegador (15/12/2026) e quantas contas por casa o Track usa nas superodds
metadata:
  type: project
---

Desde 15/12/2026 (dono):
- perfil Erik: contas dele — 99play, Betou, Betaro
- perfil Bianca: nome da Bianca — Velvet, Betou, Betaro, 99play
- perfil nexell: nome da Débora — "99", Velvet, Betaro, 99play
- perfil pedro: nome da Débora (como ele escreveu) — "99", Velvet, Betaro, 99play
- navegador Edge: nome do Rafael — "99", Velvet ("velbet"), Betaro, 99play

Contagem no Track (track.CONTAS_CASAS, R$50 por conta, superodd = contas × 50): 99play 4 (desde 17/12; era 5), Velvet 4, Betaro 5,
Betou 2; Br365 saiu (era 3). Antes (14/12): 99play 5, Velvet 1, Betaro 2, Br365 3.
- 17/12 (dono: "tenho 4 trunfobet"): Trunfobet 5 contas (era 4 de manhã; superodds Golden Boost da Trunfobet desde 17/12 12h; track.CONTAS_CASAS).
"99" = sempre 99play (dono, 15/12: "99 é sempre 99play"); a lista repetia a 99play. 99play = 5 contas (uma por perfil).
Relacionado: [[feedback-valor-do-print]], [[sistema-apostas]].

## Central de apostas (20/12/2026)
Aba "🎯 Central" no painel do Track + botões por conta no recibo do bot (callback "cc:<aposta>:<índice da conta ativa>"):
aposta aberta em casa com 2+ contas ativas mostra uma conta por botão; marcar/desmarcar grava `conta_lista` e, nas casas
de track.CONTAS_CASAS, valor = contas marcadas x R$50 (`track.marcar_contas`, `track.ids_da_aposta`). O saldo de cada
conta no painel segue a lista. Substitui o protótipo local despachante/ (painel 127.0.0.1:8787 da outra IA).

21/12/2026: bot de superodds no PC do dono (C:\bot_superodds_amigo, fora do git) divide a superodd entre as contas do Track
("Vale X%" x R$100, contas cheias de R$50, nunca acima) e marca as contas em que pegou pela fila robo_fila/ (track_robo.py,
roda dentro do cupula-track). Aposta marcada pelo bot tem b["robo"] = contas que ele marcou.
- 26/12: dono PAROU de usar a LuckVolt na conta dele -> /opt/robo/luck_modo.txt = "desligado" (regras_do_dono recusa). Para
  os clientes ela continua no painel (clientes/painel.py CASAS) e no robô deles.
- 27/12: dono PAROU de usar a Bet25 -> fora de todos os avisos: autotracker.CASAS_PARADAS {"bet25","luckvolt"} (outras casas),
  ivibet.py sem fila "pegue na mão" do Chasing na Bet25 (a tip segue o caminho normal), robô CASAS.pop("bet25").
