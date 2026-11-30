---
name: oddscup
description: OddsCup — painel EV+ de várias casas (no estilo do OddsRadar do ex-chefe do usuário); foco principal desde 30/11
metadata:
  type: project
---
30/11/2026: o usuário decidiu que "todo nosso foco será no OddsCup": um painel que monitora EV+ 24h em várias casas, o mais
parecido possível com o OddsRadar (do ex-chefe dele): abas Mercados de jogo / Props / Super Odds; filtros EV% (mín/máx),
odd (faixa), começa em até X h, liquidez mínima US$, casas (brasileiras/internacionais, todas/nenhuma), formato da odd;
tabela EV | jogo | aposta | casa | odd | justa (com "N de M justas" — Legado/Comparativa/Semi-sharp; Polymarket, Kalshi,
SX Bet, 4casters como referências) | preço (idade) | ¼ Kelly; ações por linha.
Ponto de partida: golazo_ev.py (Golazo x Pinnacle). Props de jogador DESLIGADAS (PROPS=False) até ter a FanDuel como sharp
das props — o usuário disse que props não podem ser comparadas direto com a Pinnacle. Casas que bloqueiam robô (Stake,
99play...) continuam fora: não contornar proteção.

Ver [[golazo-ev]].

Fase 1 no ar (30/11): `oddscup.py` (thread a cada ~2 min no cupula.py; varredura ~1-2 min) lê Golazo (4casters),
Bingo em Casa (Betby: mercados 1/18/16 futebol, 219/225/223 basquete e NFL, 18 hóquei), Polymarket (Gamma, sportsMarketType
moneyline/spreads/totals, bestAsk/bestBid) e Kalshi (KX*GAME, yes_ask + taxa 0,07·p·(1-p), início ≈ expiration - 3 h) ->
liga à Pinnacle (power) -> oddscup_dados.json (EV >= 0). Página: /track/oddscup/ (oddscup_modelo.html, copiada pelo
track_web.ligar), API POST /track/api/oddscup com o login do Track. Próximos: votação de justas (consenso das casas sharp,
tipo "3 de 4 justas" do OddsRadar) — quando todas as casas discordam da Pinnacle é sinal de Pinnacle atrasada; SX Bet;
FanDuel/props (precisa de serviço pago de odds); Super Odds.
