# AutoTracker — API de superodds (02/12/2026)

O AutoTracker (autotracker.app.br) é um painel parecido com o nosso OddsCup, só que mais completo:
manda superodds (odds turbinadas, aposta limitada ~R$50) de várias casas, inclusive a **99play**, que a
gente não consegue puxar direto (a 99play roda na Altenar, atrás de Cloudflare — bloqueia robô).

## Endpoint
- `GET https://api.autotracker.app.br/oportunidades/superodds`
- Header: `authorization: Bearer <AUTOTRACKER_TOKEN>` (+ origin/referer `https://www.autotracker.app.br`).
- Resposta (~540 KB): `{"disponivel": true, "ofertas": [ ... ]}`.
- Campos de cada oferta: `casa, tipo (simples|combo), odd, normal (odd normal), aumento (fração),
  ate, jogo, liga, esporte (futebol|basquete|hoquei), inicio, url, pernas[{texto, odd, justa}],
  justa, ev, modo, aviso, motivo, justa_produto, ev_produto`.
- Casas vistas: betbluff, campeonbet, froggybet, **99play**, oddsturbo, bingoemcasa (~848 ofertas no ar).
- O EV e a justa são cálculo DELES (não os nossos contra a Pinnacle).

## O token (JWT, vence a cada 24h)
- É a conta do Erik, criada com outro e-mail (ele confirmou em 02/12 que a conta é dele).
- Guardado em `/opt/cupula/.env` como `AUTOTRACKER_TOKEN`. Vence ~24h depois de pego.
- **Como pegar (foi MUITO difícil achar o jeito):** o Chrome e o terminal escondem/corrompem o token.
  Só funcionou assim:
  1. No Chrome logado no AutoTracker: F12 → Network → filtro Fetch/XHR → digitar `superodds` →
     botão direito na linha `superodds` → Copy → **Copy as cURL (bash)**.
  2. Colar no Bloco de Notas, salvar `token.txt`, e mandar por **scp** (não por cano do PowerShell, que
     corrompe a codificação; não colar no terminal, que também quebra):
     `scp -i ~/.ssh/vps_bot "...\token.txt" ubuntu@163.176.75.30:/tmp/token.txt`
  3. No servidor, pescar o JWT de dentro do curl e gravar:
     `JWT=$(tr -d "\000\r" < /tmp/token.txt | grep -oE "eyJ[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.][A-Za-z0-9_-]+" | head -1)`
     e `./poe_token.sh AUTOTRACKER_TOKEN` (script em `~/poe_token.sh` que lê da entrada e pesca o JWT).
- NÃO adianta "Copy as cURL" do jeito que o Chrome mascara o header, nem copiar o `eyJhBGci••••` que
  aparece no chat/terminal (bolinhas = token escondido, bytes e2 80 a2).
- Quando vencer (401), o leitor deve avisar no privado para o Erik mandar um token novo pelo mesmo caminho.

## O que vai pra onde (02/12)
- **Telegram (tópico "Envios Cúpula", todos os membros):** só as superodds da **99play** de **odd baixa** (`ODD_MAX = 2.0`
  em `autotracker.py`) — são as boas (ex.: 1,50 turbinada de 1,18). Combo de odd alta (3+, tipo 13,00) NÃO vai (o Erik
  reclamou que "não se enquadra"). 1ª execução semeia as atuais como vistas sem postar; depois só posta as novas de
  jogo que ainda não começou. A mensagem mostra: aposta, odd (normal → turbinada, +%%), **"Vale 1u (R$50)"** (limite 50
  = 1u) e, se a mesma aposta já saiu num grupo da Cúpula na janela de repetida, **"🔁 Já saiu em outro grupo: <tipster>"**
  (usa `resultados.entender` + `_mesma_aposta` + `_na_janela_repetida`; se o leitor não entende o mercado, não avisa).
  O Lemos repassa muita superodd da 99play, então coincide bastante — por isso o aviso.
## OddsCup virou um CLONE do AutoTracker (02/12)
O Erik pediu pra recriar a tela "Oportunidades" do AutoTracker no nosso OddsCup, puxando **só** de lá (parou de puxar
das APIs e comparar com a Pinnacle por conta própria).
- **Fonte dos dados:** `GET https://api.autotracker.app.br/oportunidades` (feed completo de EV+, ~20 MB, ~5 mil itens,
  `{versao, gerado, itens:[...]}`). Cada item: `casa, url, jogo, liga, esporte, inicio, mercado, aposta_top/sel, odd,
  justa, ev, kelly_1_4, n_sharps, sharps:[{nome,odd,justa,limite,alt}], tendencia{dp,min}, confianca(0-3), suspeito,
  desde, t_soft, retencao{clv}`. O `m7/i/v0/e/` é só telemetria, NÃO os dados.
- `autotracker.py`: `oportunidades()` (cache 12 s) + `linhas_painel()` (mapeia pro schema do painel; **stake(u) =
  kelly_1_4 × 100**, 1u = 1% da banca; tira jogo que já começou).
- `oddscup.py`: flag **`FONTE = "autotracker"`**. `_varrer_autotracker()` monta o `oddscup_dados.json` só do AutoTracker
  (nenhuma leitura própria). Laço espaça pra ~15 s (feed grande). **Pra voltar ao painel antigo: `FONTE = "proprio"`**
  (volta `varrer()` + Pinnacle + modelo antigo).
- **Logos das casas e dos sharps:** `https://www.autotracker.app.br/casas/<slug>.png` (hotlink; vale p/ pinnacle,
  fanduel, etc. também). Lista de casas: `GET /oportunidades/casas` (56 slugs).
- **Frontend:** `oddscup_modelo.html` = clone (colunas EV · Evento · Aposta · Casa[logo+odd clicável] · Sharps[logos+
  odds+máx] · Começa em · Justa[tendência+barras de confiança+frescor] · Stake(u); painel de casas com logos pra
  filtrar). O modelo antigo ficou em **`oddscup_modelo_proprio.html`**. `track_web.ligar()` serve um ou outro conforme
  `oddscup.FONTE`.
- **OddsCup modo antigo (aba "super"):** TODAS as superodds das 6 casas via `_supers_autotracker` — só roda no `varrer()`
  (modo "proprio"). No modo "autotracker" a 99play já aparece no feed normal.

Ligado a [[oddscup]] e [[sistema-apostas]]. Props de futebol: já vêm no feed do AutoTracker (não precisa mais do Oddschecker).

## Preset "Confiável" no OddsCup (02/12) — apostar sem conferir
O Erik não quer conferir tip por tip; o painel agora marca o que dá pra apostar no escuro. Cálculo em
`autotracker.py:linhas_painel()` (constantes no topo: EV_MAX=0.10, SHARPS_MIN=2, CONF_MIN=1, FRESCOR_H=6,
STAKE_MAX=2.0, PREVISAO). Cada linha ganha `confiavel` (bool) + `motivos` (por que NÃO). **Confiável = todos:**
Pinnacle presente (`tem_pinnacle` ou sharp "pinnacle"); ≥2 sharps DE VERDADE (fora mercado de previsão);
odd não "caindo" (`tendencia`); confiança ≠ 0; EV entre 0 e 10% (EV acima disso quase sempre é linha errada/
limite baixo, não valor); oferta vista há ≤6 h (`t_soft`/`desde`); não suspeita.
- **Mercado de previsão** (Polymarket/Kalshi/Prophet/Novig): marcado `prev` em cada sharp, não conta como sharp
  forte (linha fina infla o EV), aparece 🟡 no painel.
- **Teto de stake:** `stake_u = min(¼Kelly×100, 2u)`; `stake_calc` guarda o bruto (painel mostra "teto" quando corta).
- **Painel** (`oddscup_modelo.html`): checkbox "só confiáveis" LIGADO por padrão (localStorage `oddscup-fConf`);
  selo ✅ confiável / ⚠ motivos em cada linha; linha não-confiável fica esmaecida (`.fraca`). No feed típico ~18%
  ficam confiáveis (ex.: 188 de 1066).

## Superodds da 99play agora PLANILHAM (03/12)
Pedido do Erik: as superodds que o bot posta no Envios Cúpula têm que virar tip no Cúpula Track (liquidar depois), não
só aviso. `autotracker.postar_99play()` captura o `message_id` do post e chama `_planilhar(o, mid, recebida)`.
- **Leitor próprio `_tip_99play(texto, jogo, esporte)`** (NÃO usa o `entender` genérico — ele lê errado total de time:
  "Anadolu Efes SK Pontos Totais 89.5" virava "jogador Anadolu Efes"). Usa o `jogo` do feed pra pegar os dois times certo.
  Entende: prop de jogador (`<Mercado> (incluindo Prorrogação): <Jogador> (ABB) mais/menos N` → stat via `_STAT_99`),
  total de time (`<Time> Pontos Totais/Total (Mais/Menos) (incluindo Prorrogação): Mais/Menos de N` → time_total) e
  total de 1º tempo de futebol. Mercado que não reconhece (ex.: "Tempo com mais pontos") → **pula** (não grava no escuro).
- Grava como **tipster "Envios Cúpula"**, msg_id = id do post, 1u (R$50), casa "99play", odd = a turbinada do feed, via
  `R.registrar(... tip_pronta=...)` (simples) ou `R._registrar_combo` (combo). `recebida` != None de propósito: NÃO dispara
  o aviso 🔁 do registrar (o 🔁 "já saiu em outro grupo" já vai no texto do post); mas `repetida_de` é gravado igual.
- O bot relê o próprio post (conta de usuário), mas a trava "super odd" do `registrar` faz essa releitura não duplicar
  (mesma chave `Envios Cúpula:<id>`). Testado ponta-a-ponta em cópia das tips: grava certo e cruza com Lemos.
- **Cuidado ao mexer:** o `desc`/texto passado ao `registrar` NÃO pode conter "super odd"/"superodd" nem "limite R$"
  (disparam travas que descartam/reduzem a aposta).
- **04/12 "tem que ler TODAS e registrar":** o leitor também entende "Vencedor do encontro: <Time>/Empate",
  "Total cartões: Mais/Menos de N" e "<Time> para marcar em ambos os tempos: Sim/Não" (tipo novo `marca_tempos`, liquida
  pelo placar de cada tempo do Flashscore, igual `vence_tempos`), além de handicap .5 e "<Time> para marcar: Sim/Não".
  Perna que ainda não entende → **aviso no privado AUTOMAÇÃO** ("Superodd postada mas NÃO planilhada", com texto e msg):
  ensinar o `_tip_99play` e planilhar à mão com `AT._planilhar(o, mid, recebida)` (serviço parado; o `o` vem de
  `AT.superodds()`; o mid sai do journal do `cupula`: "Envios Cúpula msg N" na hora do post).

## 03/12: só GOLDEN BOOST da 99play + stake sem teto
- O Erik NÃO quer as "Odds turbinadas" comuns (ex.: Dallas Stars Menos de 3.5, 1,66 -> 1,73); quer só os **Golden Boost**
  (1,14 -> 1,50; 1,18 -> 1,50). O feed não diz qual é qual: `GOLDEN_MIN = 0.20` em `autotracker.py` (aumento >= 20%).
  Com odd <= 2, as turbinadas sobem +2..10% e os Golden Boost +27..31%.
- **Teto de stake removido** (`STAKE_MAX = None`): o Erik quer ver o stake cheio. Odd bugada continua fora do
  "só confiáveis" pelo `EV_MAX`.

## 03/12 (tarde): SUPER ODD também
- `GOLDEN_MIN = 0.11`: o Erik quer as "SUPER ODD" da 99play (+11..14%: Fulham marca 1,53->1,70; Peñarol +0,5 1,32->1,50), além dos Golden Boost. Turbinada comum (+2..10%) segue fora; com odd justa no feed e odd < justa, não posta.
- `_tip_99play` lê também: "Handicap: Time (+0.5)" (linha .5; no futebol também linha inteira = ASIÁTICO, conferido 10/12 pela Pinnacle: 99play Monaco +2 normal 1,27 = asiático 1,277, europeu pagaria 1,59), "Time para marcar: Sim/Não" (= total do time over/under 0.5), "Pts-Reb-Ast"/"Pts-Reb"/"Pts-Ast"/"Reb-Ast" e "3pt conseguidos".
- Quem posta as superodds é o serviço **cupula-oddscup** (log dele, não do cupula).
- 12:05: o login do Claude no servidor VENCEU ("cannot be renewed. Run claude auth login"): `autolidas.login_estourou` trata isso como limite e usa a chave de API até refazerem o login.

## 03/12 noite: token pelo FAVORITO do Chrome
- O token venceu 12:06 e ninguém viu até 20h (superodds paradas). Não há rota de refresh no AutoTracker (só /auth/login com senha) e a extensão do Chrome bloqueia o Claude de ler o JWT: NÃO contornar.
- Agora: favorito "Token AutoTracker" (bookmarklet; texto em `favorito_autotracker.txt` no PC, fora do git) abre `/track/autotracker-token.html#<senha>.<token>` (fragmento não vai a servidor); a página manda para `track_web` `/track/api/autotracker-token`, que confere a senha (`/opt/cupula/autotracker_chave.txt`), testa o token e grava em `/opt/cupula/autotracker_token.txt` (600). `autotracker._token()` lê esse arquivo antes do .env.
- Avisos no privado: 1 h antes de vencer (pelo exp do JWT) e, vencido, a cada 1 h.

## 06/12: PROGRESSÃO DE LINHA na justa (regra do Erik)
"Quando a odd não tem a linha exata, faça progressão de linha e deduza a fair, com a linha que achar na FanDuel e/ou na
Pinna" (caso: Velvet, Jokic Assistências Mais 7.5 saiu "Justa: não achei"). `_progressao(pontos, linha, contagem, dp)`:
- pontos = P(Over) justa (sem margem) de cada linha que a casa TEM; entre duas linhas: interpola em logit; fora: estende
  1 degrau pela inclinação das 2 mais próximas; 1 linha só: Poisson (contagem) ou Normal (basquete jogo, `PROG_DP`
  total 13 / handicap 12). Longe demais = None (continua "não achei").
- FanDuel props: além da principal e das ALT, usa a **escada "8+ Assists"/"20+ Points"** (`TO_RECORD_N+_ASSISTS`,
  `TO_SCORE_N+_POINTS`: N+ = Over N-0,5), margem tirada com o k da principal. Jokic 7.5 -> 8+ = justa 1,419.
- Pinnacle: total, handicap, escanteios e total de time usam todas as linhas do jogo (só .5; inteira/quarto não entra).
- Justa estimada aparece "(estimada por progressão de linha)" no post (`o["justa_prog"]`).

## MyStake/Cocobet "Mais escanteios" (12/12/2026)
- "Mais escanteios" com escolha "1"/"2" embaixo = 1X2 de escanteios (time 1/2 com MAIS escanteios), NÃO "mais de 2".
  "Handicap de escanteios 1 (-0.5)" = time 1 com -0.5. O leitor errou em 10 apostas do Bika (corrigidas; 8917 e 9520
  viraram red). Instrução no INSTRUCOES de track_print.py + trava em _leitura (escanteios over 1/2 sem time -> 1X2).
- Escanteios/cartões/estat_time não esperam mais os 20 min do Flashscore (SEM_FS em resultados.py): ele nunca tem.

## 14/12/2026
- Golden Boost da **Betou** (betou.fun, apuesterapido5) e da **Betaro** (betarobet.com; a API ignora a integração) entraram em
  GOLDEN_SCAN + SO_GOLDEN (só Golden Boost; "Odds Turbinadas" limitam a conta). Mesma API Altenar da br365/Velvet.
- Superodd "Time - Total de escanteios/cartões: Mais de X" agora vira escanteios/cartoes com time (antes não planilhava).
- Pinnacle em manutenção (503) => post diz "Pinnacle em manutenção" (não "jogo não está na Pinnacle"); justa reserva pelo
  feed EV+ do AutoTracker (_justa_feed_ev), só se a aposta estiver lá.
- Grupo do dono "🔔 Avisos de odd" (-1005679784116, bot CupulaTips_Bot admin): cartao.publicar copia cada aviso NOVO
  (Ivibet / outras casas) para lá, com link pro cartão (👍 continua no grupo). Som próprio no celular dele.
- Track print: conferência dupla (track_print._conferir_dupla) em prints difíceis; divergências em track_print_divergencias.json.
- autolidas conhece marca_tempos ("Benfica para marcar em ambos os tempos").

## 16/12/2026 — superodds que não planilhavam ("muita aposta dos envios não leu")
- Leitor (`_tip_99play`/`_tip_geral`) agora entende: "Marcador - Nome (ABB): Qualq. Altura" (= gol a qualquer momento, G over 0.5),
  "Multi-gols: 1-4" (tipo NOVO `faixa_gols` com gols_min/gols_max, liquidado pelo placar em `_liquidar_placar`/`_resultado_bruto`),
  "Total (mais/menos) Chutes 2 (incluindo Prorrogação): Mais de X" (chutes do time 2) e handicap de quarto de linha no futebol (-2,25).
- 17/12: "Ajax multi-gols: 1-3" = `faixa_gols` com `time` (gols SÓ do Ajax entre 1 e 3); o nome antes de "multi-gols" tem
  que bater com um time só do jogo. A justa da faixa (Pinnacle) só vale para "Multi-gols" do jogo (texto começa com "multi").
  O AutoTracker roda no serviço `cupula-oddscup` (o atualizar_servidor.sh faz try-restart dele).
- Planilhadas à mão (11:15): 37702 (Dembélé), 37999 (multi-gols), 38015 (Atlético -2,25), 38098 (Intervalo/final 1/1 = combo
  1º tempo + final, `_tip_htft`); 37998/38013 viraram cópia da 38099 (CR7 Betou) e 38002/38004 da 38105.
- ⚠️ ERRO MEU 16/12: o 1º "planilhei" gravou num banco de TESTE — o script estava em /tmp/s/at, que tem cópias de
  resultados.py/autotracker.py, e o Python importa da pasta do script (o cupula_tips.db foi criado lá). Script que GRAVA:
  pasta só com ele (ex. /tmp/s/plan) e confira `R._banco().db == /opt/cupula/cupula_tips.db` antes.
- autolidas (Claude das não lidas) também lê HT/FT ("Intervalo/final do jogo: 1/1", "PSG HT e FT") = combo vencedor 1t +
  final; Lemos 38106 registrada (rotina ensinar-mercados, 16/12 noite). Lemos "X ind vale Nu" segue fora (regra antiga).
- Múltipla da superodd (`_registrar_combo`) saía sem casa: agora o _planilhar põe a casa da superodd.
- Como achar o nº do post de uma superodd: o post sai pelo BOT (cupula._api); para ler um post antigo, `forwardMessage` para o
  grupo do dono "🔔 Avisos de odd" (-1005679784116) com disable_notification e `deleteMessage` logo em seguida (script /tmp/s/at/fw.py).

## Trunfobet no PC (17/12/2026)
Abas Cúpula 1.1.3 reconhece trunfopt.com como Trunfobet. Os links curtos e completos do mesmo evento contam como uma aba. O filtro exige a mesma casa e evento no Envios Cúpula, pois a BR365 pode usar o mesmo número. Testado do Erik para Bianca, Nexell, Pedro e Edge. Apenas navegação.

## Destaque local 1.2.0 (17/12/2026)
Trunfobet, Betaro, Velvet Spin, Betou e BR365 usam o destaque visual do Erik. A chave distingue casa e número do evento. Mantida compatibilidade com as marcas antigas da 99Play. Só destaca seleção reconhecida no cartão, sem clicar nem preencher bilhetes. Versão carregada nos cinco perfis, quatro receptores ativos. Testado em simulação, falta conferir seleção real por casa.

## 29/12/2026 — "1X2 Totais chutes: <time>" (superodd Trunfobet, Envios 53243)
- `resultados._estat_do_time` pegava o 1º time do JOGO quando o texto era "A x B 1x2 chutes: B" (a trava do `_tip_geral` segurou
  a gravação). Agora, se antes do mercado vem o jogo, vale o time escrito depois. A posição também saía torta com emoji no texto.
- autolidas: "Lim 50" sem unidade escrita = X/50 u (regra do dono: limite em reais). Antes virava "duvida".
- Jogano "Odd turbinada 1,62 riscada → 20,00" (Haaland, Envios 53242): NÃO registrada, 1 min depois avisaram "Odd foi pra 2".
