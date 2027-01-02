---
name: casas-1win-bullsw
description: 1win e Bullsw automatizadas no robô (26/12) — parceria 1win liberada, proxy do dono, cookies, USDC, modo teste
metadata:
  type: project
---
26/12/2026: o dono pediu 1win e Bullsw automáticas para tips do Águas Profundas e do Caçador Futebol. Ele disse que tem
parceria direta com a 1win ("a direção liberou essa automação"), assim como com a Cloudbet.
- **1win**: conta ID 394733487 (IdleVeritate7538), só pelo proxy do Multilogin dele (CLOUDBET_PROXY no .env da Cúpula,
  formato host:porta:usuário:senha). Navegador próprio "1win" no robô (perfis/1win, bot.proxy_1win); login = cookies
  exportados do perfil (cookies_1win.json). Link do post traz `?sharebet=CODIGO` -> abre o cupom pronto
  (casas/onewin.py; espelhos r1weurp.com etc. viram 1win.com/pt). A carteira é USDC (o R$ do topo é a mesma carteira em
  reais): aposta em US$ = R$ do grupo / dólar do dia (dono: "pode apostar em dólar ... pela cotação do dia"). Ponte em
  onewin_ponte.py; modo onewin_modo.txt, começa TESTE; `/1win real|teste`. Mesmas regras da CocoBet (justa, 1,60, APORTE).
  Para abrir o ABRIR TIP do Caçador das tips da 1win, ivibet_peixe.abrir_tip aceita 1win (repo).
- **Bullsw** (bullsw.com): login por cookie bulls_session (cookies_bullsw.json, navegador "bullsw"). Automatizada 26/12
  em bullsw_ponte.py + casas/bullsw.py (modo bullsw_modo.txt, começa TESTE; `/bulls real|teste`). Link do post
  `?peixe=w.<base64 [{"c":"5538"}]>`: c = cartão `.combined-card[data-selection="custom_<c>"]` (data-odds); a seção das
  turbinadas vem `inert` (clicar no título "ODDS TURBINADAS"); "Apostar" (.tcard-cta) põe no bilhete (#stakeInput,
  #placeBetBtn, #clearSlipBtn com clique forçado). Conta em R$. Leitura da tip = onewin_ponte.ler(texto, casa_re, B.cartao).
- **CopaWin** (wncopa.com): dá 403 para o IP do servidor; o dono disse (26/12) que tem contato direto com o diretor e foi
  AUTORIZADO -> vai pelo proxy dele (bot.proxy_1win, como a 1win). Mesma plataforma da Bullsw: casas/copawin.py (cópia do
  bullsw.py; o cartão não tem .tcard-cta, clica no próprio .combined-card; "Confirmar Entrada" = #placeBetBtn), ponte
  copawin_ponte.py, navegador "copawin", cookies_copawin.json (copawin_session), modo copawin_modo.txt TESTE; `/copa real|teste`.
  Gancho sem apostar: coco_checar.json {"copa_teste": {url, valor}} (abre, põe valor e limpa). Ref dedup "copa:".
- Aviso de saldos (bot._saldos) agora inclui Golazo e Cloudbet (pela API da Cúpula), 1win e Bullsw. Bet25 não (Cloudflare). CopaWin também.
Ligado a [[aposta-auto-chimpa]] e [[bot-superodds-pc]].
- 31/12 (Crewe (0) HT do Bika, "não achei home"): o link da Bullsw/CopaWin (`?peixe=w.`) omite o "l" quando a linha do Handicap Asiático é 0
  (os outros 7 traziam). `_linha_zero` no apostador dos clientes usa uma cópia do módulo (o robô do dono fica igual): completa `home_0`/`away_0`, o botão aceita home_0/home_0.0/home_-0/"home" com 0
  escrito, e o robô dos clientes só segue se a tip também diz "(0)". O nome real do botão de linha 0 ainda não foi visto (só com conta logada):
  se falhar, o registro mostra em "tem" as seleções que a página tinha.

## Aposta em dúvida (clientes, 31/12/2026)
- Victor: "qdo for dnv, da vc o ok e avisa o cliente" -> o robô confere sozinho (robo_cli `_conferir_depois`, 15 s a ~9 min) e responde o aviso:
  entrou (feita + Track + 👍), não entrou (👎) ou, só se não deu para saber, "olhe na casa". Nunca aposta de novo. Fica na tabela `conferindo` (retoma ao reiniciar).
- Thunderpick: a prova é a resposta do POST `v2/wagers` ao clique (`responses[].status` Ok/Error, `errors[].errorCode`); sem ela, a lista
  `wagers/v2/pending` (createTime, selectionId, odds). Pedir a lista direto dá 403 (o site põe a sessão no cabeçalho): abrir `/profile/open-bets` e ouvir.
- "Odds have changed / Accept new odds" (`bet-slip-summary-conflict`): aceita só se a odd de agora serve; `_tp_aceitar`.
- Demais casas: apostas em aberto (Jogou, Chute da Sorte) ou saldo antes x depois. O print do cliente pode já ter posto no Track: `_ja_no_track`.
- Jogou, "odd turbinada" (01/01/2027): a mesma seleção tem dois botões no jogo: `button.sbo-odd[data-selection-id]` (odd normal, a riscada) e
  `button[data-super-odd-id][data-selecao-id]` (a que vale; `data-teto` = máximo). No bilhete a riscada vem num `<del>` antes da que vale.
- Odd mínima: casa sem filtro do cliente usa a mínima que ele salvou nas outras casas, se for menor que 1,60 (`filtros.odd_min`).

## 01/01/2027 — múltiplas da Thunderpick (Bika e Victor: 3 duplas perdidas num dia)
- Link da tip: o mesmo `peixe=h.BASE64`, com uma seleção por jogo, cada uma com o seu `e` (jogo). `_tp_pernas` confere com o texto (🆚 e 📌 separados por " / "); não bateu, não aposta. No handicap vale a linha do texto.
- No site: a seleção fica no bilhete ao trocar de jogo, mas com 2 o bilhete continua em Single (o valor iria em CADA uma). `_tp_multipla` só aposta com `combo-tab` ligada e um campo de valor só. Recarregar volta para Single.
- Em Combo: valor dentro de `bet-slip-summary`, odd total = produto cortado (não arredondado) em 2 casas, ganho em `bet-slip-total-payout`. Duas do mesmo jogo = aviso em `bet-slip-summary-conflict` (o robô não faz). Mercado com `hasCombo: false` não entra.
- O clique vai pelo mesmo POST `v2/wagers` (uma aposta com `subWagers`). Recusas de múltipla: 3003-3008, 3025-3027 e 3034. Teste: testes/clientes_thunderpick_multipla.py; ensaio no site: testes/ensaio_thunderpick_multipla.py.
