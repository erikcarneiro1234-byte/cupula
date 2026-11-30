---
name: golazo-ev
description: Scanner EV+ Golazo (4casters) x fair da Pinnacle — golazo_ev.py, avisos no privado, regras do usuário
metadata:
  type: project
---
Desde 30/11/2026 `golazo_ev.py` (thread a cada ~1 min no cupula.py) compara as ofertas da Golazo44 (exchange da 4casters,
API https://api.4casters.io com header Authorization = GOLAZO_API_KEY do .env, gravada pelo usuário com ~/poe_chave.sh) com a
fair da Pinnacle (método power do Carlin, winnil.fair_power) e avisa no privado do AUTOMAÇÃO (uma mensagem por varredura,
10 melhores).

Props DESLIGADAS desde 30/11 (PROPS=False) até ter FanDuel. Regras do usuário: EV mínimo 2,5%; oferta com pelo menos US$ 30 disponíveis (sumUntaken); todos os mercados com valor
(vencedor/1x2, handicap, total, props de jogador NBA/NHL/NFL); só antes do jogo. Props: ele pediu comparar também com a
FanDuel — não dá (só EUA; o acesso foi recusado), então só Pinnacle. Só AVISO, nunca aposta automática.

Endpoints: /exchange/getOrderbookPaginated?leagueRequested&sportRequested&limit=500 (homeMoneylines/awayMoneylines,
*Moneylines1x2 + draw1x2 no futebol, homeSpreads/awaySpreads/over/under = dict linha -> ofertas com odds americanas);
/exchange/getBestOdds (melhores ofertas, já com pinnacleOdds). Link do jogo: golazo44.com/exchange-single/<id>.
golazo_ev.json guarda cada aviso + fair_fech/clv (fair a <10 min do início) para medir o método.
Pendente: confirmar se a 4casters cobra comissão (não descontada no EV).

Ver [[planilha-winnil]].
