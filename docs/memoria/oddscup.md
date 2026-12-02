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

30/11 (tarde) — "tudo redondo, atraso zero, sem EV falso":
- Serviço próprio `cupula-oddscup` (oddscup_servico.py); volta ~7-10 s (fontes em paralelo, cruzamento 1x por jogo);
  painel busca a cada 10 s e esconde tudo se a leitura tiver >2 min. Deploy reinicia os dois serviços (try-restart).
- Pinnacle antes do jogo = idêntica à Pinnacle da Golazo (16/16), o atraso é só ao vivo.
- Votação de justas (Golazo/Polymarket/Kalshi sem margem); "suspeita" se divergem da Pinnacle (>2 pp ou >10%) ou EV>15%.
- Nunca liga time principal com reserva/sub/feminino (Crusaders x Carrick Reserve League deu EV falso de 18%).
- Some jogo a <5 min do início; filtros: liquidez mín. US$30 (só quem informa), limite Pinnacle mín. US$500.
- Livro de ofertas (Golazo/Polymarket/Kalshi) com EV por degrau ao clicar; "vale até" = justa. Link da Pinnacle na justa.
- Avisos privados da Golazo só passam se o OddsCup estiver fresco e a linha não for suspeita.
- Casas novas: CopaWin (api/events + api/odds/batch: só 1x2; data às vezes +1 dia), br365 (/sports-native-api, Altenar
  por trás; championships + events?championshipId&pageSize<=40, typeId 1). Pendentes: Futamina, 1win (dados por conexão
  em tempo real), ivibet, Gamdom, VelvetSpin (Supabase), Finta (plataforma própria) — precisam de investigação/API.
- Super odds da CopaWin: api/odds/boosted/, hot-simple, turbocards (vazios em 30/11).
- 30/11 noite: + ivibet (platform.ivibet4.com/api/event/list, mercados Betradar iguais à Bingo, cache 30 s; boosted-odds
  em api/v4/boosted-odds) e + Finta (finta.win/rs/finta/public/lobby = mercado principal; /public/match/<id> = todos;
  /public/props.js = props). Fora: Futamina (esportes atrás do desafio Cloudflare), Gamdom (OneBitTech: a API bloqueia
  um tipo de cliente = proteção, não contornar), 1win (tempo real interno), VelvetSpin (iframe terceirizado
  sport-iframe.x7q9f3.click, só carrega dentro do site). Caminho para elas: pedir API à casa.
- 30/11 18h: a CopaWin BLOQUEOU o IP do servidor (403 no site todo) por consultas a cada 10 s. Agora: CopaWin 1 leitura a
  cada 10 min, sem rajada, e 2 h de pausa se recusar; br365 2 min, ivibet 1 min, Finta completo 2 min. Regra: casa
  sem API "oficial" = consultar devagar; recusou = pausa, nunca forçar. Atenção: winnil.py (planilha 21h) também usa a
  CopaWin.
- Super Odds da Finta (promos.js: supers + day) na aba Super Odds: justa = produto das justas Pinnacle das pernas
  (DC/DNB derivados do 1x2); pernas do mesmo jogo = "aproximada" (suspeita). Finta completo: Spread/Total futebol,
  basquete só "Extra: Total {Full time with overtimes}".
- Extensão do Carlin erra em grade de linhas asiáticas (mostrou ~2,000 nos dois lados de 2.25/2.5/2.75 no San Jose x
  Houston); o OddsCup pega os pares direto da API (Menos 2.5: 1,757/2,090 -> justa 2,203, conferido).
- 30/11 noite: ivibet turbinadas = odd normal x 1,04 arredondada p/ cima (conferido na tela) -> aba Super Odds. br365 detalhes (/events/<id>?integration=24games2: typeId 16 handicap, 18 total; linha no rótulo) em thread de fundo, 1 jogo/2 s, próximas 24 h, a cada 10 min. Pausas em oddscup_pausas.json. 4C Odds (4codds.com, da Golazo): odds screen com props e FanDuel, exige login + Cloudflare -> pedir API à Golazo (chave FOURC_API_KEY via ~/poe_chave.sh). A justa "verde" na Pinnacle é da extensão do Carlin e repete a justa da linha principal nas linhas alternativas (erro dela).
- 01/12: Golden Boost da Finta (time ML + pontos de jogador, promos.js supers kind=golden) -> aba Super Odds "sem justa" (opção B do usuário: só odd turbinada e aumento, ev/justa/kelly = None, `_super_sem_justa`). Prop continua sem justa até ter FanDuel.
- 02/12: ordem "mais recentes" (select fOrdem: maior EV / mais recentes / começa antes; lembrada no aparelho). Cada linha tem "desde" = 1ª vez na lista (memória do serviço: reinício zera, aposta que some e volta conta de novo); célula Preço mostra "nova há X".
