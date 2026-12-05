# Superodds da br365 e da Velvet Spin + justa Pinnacle/FanDuel (04/12/2026)

Feito pelo Claude do Victor (pedido dele), no ar no `cupula-oddscup` desde 04/12 (v12 às 13:17; v14 em 05/12 ~00h). Tudo em `autotracker.py`.

## Fontes além da 99play (que segue vindo do AutoTracker)
- Casas **Altenar** com a lista pública de superodds, sem login: `ALTENAR_CASAS` (casa -> API, integração, link, prefixo do id).
  - br365: `https://www.br365.io/sports-native-api/api/v2/promotions?integration=24games2`
  - Velvet Spin: `https://velvetspin.fun/sports-native-api-apuesterapido4/api/v2/promotions?integration=apuesterapido4`
- Item: `id, badge` ("Golden Boost", "Odds Turbinadas"; boas-vindas "Novos jogadores" sai por `boostInfo.isWelcome`),
  `legs[{market,label,price}], price, basePrice, sportId` (66 futebol, 67 basquete; a Velvet manda `null` no item ->
  pega de `action.selections[].sport.id`).
- `superodds_altenar(casa)` devolve no MESMO formato das ofertas do AutoTracker (id `br365:<id>` / `velvet:<id>`).
- Posta também as que já estavam abertas (sem semear). Mesmo filtro da 99play: odd <= 2 e (aumento >= 11% ou selo
  Golden Boost), jogo a mais de 5 min.
- **Velvet: prop de jogador de FUTEBOL não vai** (Victor 04/12); basquete (inclusive props) e aposta normal vão.
  A br365 manda tudo.
- A nuvem do Claude é bloqueada nesses sites; o servidor lê normal.

## 05/12: TODOS os Golden Boost (v14)
- Erik no grupo: as "odds turbinadas" limitam a conta (igual na 99), os **Golden Boost não**. Victor: "foca nelas, mapeia tudo".
- A lista geral vem **cortada em 20** (a da Velvet só tinha turbinada de odd alta e nenhum Golden; o Golden Chelsea x
  Liverpool escanteios +9,5 1,69 -> 1,90 só aparecia dentro do jogo). Onde estão todos: `<api>/boosts?integration=X`
  (mapa id do jogo -> nº de boosts, ~117 jogos, é global) e `<api>?integration=X&eventId=<jogo>` (todas as promoções do
  jogo, com `badge` "Golden Boost"). `GOLDEN_SCAN` + `_golden_boosts(casa)`: 15 jogos por rodada (1/min), cada jogo
  reconsultado a cada 10 min (a 1ª varredura completa leva ~8 min).
- **Velvet: só Golden Boost** (`SO_GOLDEN`). Justa: a do AutoTracker da mesma aposta (o Victor pôs a Velvet no AutoTracker,
  casa `velvetspin`; `_justa_do_feed` pareia pelo id do jogo no link e pela odd); sem ela, Pinnacle; basquete, FanDuel.
- br365: a lista normal continua + os Golden de jogos que não couberam nela.
- Post ganha "🥇 Golden Boost" no cabeçalho. Golden passa no filtro mesmo com aumento < 11% (selo), mas continua odd <= 2
  e EV >= 0.
- A Altenar escreve "1/X/2" no lugar do time ("Primeiro gol: 1", "2 para vencer ambos os tempos"): `_altenar_perna` /
  `_altenar_texto` trocam pelo nome (assim a Pinnacle acha "team to score first").
- O widget da Altenar (`sb2frontend-altenar2.biahosted.com/api/widget/GetEvents`) dá **403 do servidor**: `BOOSTS_JOGOS = False`.

## Justa (regra do Victor, 04/12)
- **99play:** a justa do próprio AutoTracker.
- **Outras casas:** Pinnacle (API guest, devig power da extensão "Pinnacle EV Calculator 4.3.4 by Carlin", truncado
  3 casas): vencedor/empate/DNB/chance dupla/total/handicap .5; no futebol também os especiais em inglês
  ("both teams to score?", "team to score first"), o jogo-filho de escanteios (`units == "Corners"`) e total de time.
  Apelidos de time em `_APELIDO_TIME` (PSG, Man Utd...).
- **Basquete sem nenhuma das duas:** FanDuel (`sbapi.nj.sportsbook.fanduel.com/api`, `_ak` público; devig power
  ARREDONDADO 3 casas, como a extensão "FanDuel EV+ Calculator 2.1 by Carlin"). Linha ALT (só Over): o k vem da linha
  principal do jogador; combos (Pts+Reb etc.) só têm a escada ALT -> k da linha principal de PONTOS dele.
- **EV negativo não posta**: fica em `recusadas` no `autotracker_99play.json` e é reavaliada a cada 10 min.
  Sem justa: posta com "Vale 1% (padrão, sem justa)" + "⚠️ Justa: não achei (motivo)".
- Só marca como vista a superodd POSTADA (antes marcava tudo antes do filtro e a recusada nunca era reavaliada —
  caso do Wembanyama Pts+Reb 39,5).

## Mensagem (formato pedido pelo Victor)
`🔥 Super Odd · <casa>` / jogo / aposta / odd (normal, +%) / `💰 Vale X,XX%` (¼ Kelly em % da banca; a unidade é de
cada um) / `🔒 Limite R$ 50` / `📌 Justa 1,xxx` (+ "(FanDuel)").

## Leitor
`_tip_99play` foi reescrito (PT/EN, com/sem acento, "incluindo prorrogação", Mais/Acima/Over, ":" ou "-", 1º tempo,
ambas marcam, primeiro gol, escanteios, chance dupla, DNB). Lacunas: "1 para vencer ambos tempos" (a Altenar escreve
1/2 no lugar do time) não planilha; Trunfo (trunfopt.com) é o mesmo Altenar 24games2 mas sem lista pública.

## Deploy
Pelo Claude do Victor via Remote Control (patch + conferência de sha). Backups em `/opt/cupula/autotracker.py.antes_*`
(br365, pinna, ml, v8 ... v12, v14) e `autotracker_99play.json.antes_*`.
