---
name: planilha-winnil
description: "Planilha Google \"Win To Nil 1º Tempo\" automática (servidor winnil.py + Apps Script), fair power do Carlin, ¼ Kelly"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-11-30T01:58:38.174Z
---

Desde 29/11/2026 o servidor monta sozinho (sem PC nem Claude) a planilha do Win To Nil 1º tempo:
- `winnil.py` (no loop do cupula.py, ~1 min): às 21h BRT pega os jogos pendentes da CopaWin (https://wncopa.com/api/events,
  a data dela às vezes vem +1 dia; vale a hora), cruza com a Pinnacle (guest API), mantém só o FAVORITO (menor odd 1X2) que
  tenha "<time> To Win To Nil 1st Half". Jogos de amanhã + os de hoje que ainda não começaram.
- 25 min antes de cada jogo: refaz odd/fair de todos os que faltam (e inclui jogo que ganhou o mercado depois).
- Fair = método power Sim/Não, truncada em 3 casas (igual à extensão "Pinnacle EV Calculator 4.3.4 by Carlin").
- Sai em site/winnil/dados.json (https://150-230-229-46.sslip.io/winnil/dados.json); estado em /opt/cupula/winnil_estado.json.
- Planilha: "Win To Nil 1º Tempo", id 1QTwgyi0zyrAKPtSzDodEFSF11v56JrpLAXuqRUIj0bA (qualquer um com o link edita).
  O Apps Script `winnil_planilha.gs` (colado pelo usuário em Extensões > Apps Script, função instalar) puxa a cada 5 min e
  guarda a "Odd Builder" (amarela) pelo nome do jogo. Stake = ¼ Kelly com a fair, 0% sem valor.
- Padrão (30/11, modelo do usuário): Hora | Jogo | Favorito (WTN 1ºT) | Liga | Fair | Atualizada | Odd Builder | 1/4 Kelly | Pinnacle.
  Jogo sem o mercado só entra se o ML do favorito for até 2.00 (ML_SEM_MERCADO): "<favorito> (sem WTN na Pinna · ML 1.98)", fair vazia. Cabeçalho cinza #a6a6a6 com letra
  branca, linhas alternadas branco/#f3f3f3, Odd Builder amarela #fff9c4, Liga cinza, Hora e Favorito em negrito, link "abrir".
  Hora só HH:MM para o dia da lista; os de hoje que sobraram levam "dd/mm HH:MM".
- Planilha em pt_BR: fórmulas pela API precisam de ";" (com "," dá #ERROR!).
- Nomes: "Maccabi"/"Hapoel"/"Real" etc. sozinhos não ligam jogos (GENERICOS, também no conferir_nil.py).

Ver [[planilha-jogos-do-dia]].
- 30/11: CopaWin bloqueou o IP do servidor (consultas do OddsCup). winnil guarda a última lista boa em copawin_eventos.json (também gravada pelo OddsCup) e usa ela por até 36 h se a CopaWin recusar. Não buscar por outro IP/caminho (seria contornar bloqueio).
- 01/12/2026 MÉTODO NOVO (pedido do usuário 30/11): a planilha deixou de ser "favorito Win To Nil 1º tempo" e passou a ser "ZEBRA NÃO MARCA" = Menos de 0.5 gols do time zebra (maior odd no 1X2 da Pinnacle) no jogo todo (team_total period 0 da Pinnacle, side home/away, points 0.5); justa power do par Menos/Mais. Sem o mercado: só com favorito ML <= 2.00, texto "(sem o mercado na Pinna · ML <zebra>)". Coluna C "Zebra (não marca)"; o cabeçalho vai no dados.json ("cabecalho") e o .gs novo usa.
- 30/11 22h: CopaWin fora do OddsCup (era ele que causava o bloqueio). winnil tenta a CopaWin 1x por montagem/atualização; se recusar, a lista vem da Pinnacle (jogos de futebol, time principal, só com o mercado). Volta sozinha quando a CopaWin responder.
- 01/12/2026: a conta CopaWin do usuário tem cadeado na maioria dos jogos. Regra do site (js/travas.js + /api/grupo/travas): travado se o id está em "jogos", ou se "dia"=true e o id NÃO está em "grandes" (só ligas grandes liberadas). Tarefa agendada do Claude desktop "copawin-jogos-liberados" (9h e 20h) lê pelo Chrome logado, grava copawin_liberados.tsv e roda enviar_liberados.py -> /opt/cupula/copawin_liberados.json. winnil usa SÓ esses jogos se o arquivo tiver < 36 h e refaz a planilha quando chega lista nova. Depende do PC ligado com o app aberto e Chrome logado.
- 01/12/2026 tarde: MÉTODO TROCADO para EMPATE 0x0 NO 1º TEMPO (nenhum gol HT). `_odd_ht00`: se a Pinnacle tem Under 0.5 do 1º tempo (total period 1), justa power dele; senão cruza linhas (cada par com a justa power do Carlin): P2=1-1/j(U1.5); U1: P0=P2/(j-1); U0.75: P0=(1+P2)/(2j-1); U1.25: P0=2P2/(j-1)-(1-P2); justa=1/média. Testado em 251 jogos que têm o U0.5 direto: cruzado sai ~0,5% acima do direto. Coluna C "0x0 no 1º tempo" mostra como foi calculado. A linha verde de alt lines da extensão continua errada (não usar).
- 01/12/2026: DOIS MERCADOS na mesma planilha (coluna C virou "Mercado"): 0x0 HT + HANDICAP DE ESCANTEIOS do favorito nos escanteios, linha -1.5 (o combo do builder "-1 europeu + -1 asiático" = vencer por 2+ = -1.5). Linha própria com jogo "<casa> x <fora> · escanteios" (a Odd Builder é guardada pelo nome do jogo). `_odd_esc`: jogo filho da Pinnacle units="Corners" (parentId), spread period 0; favorito = lado negativo da linha principal (0 -> menor odd); justa power do par -1.5; sem -1.5 cruza -0.5 e -1 (P2=(1-1/j(-0.5))/(j(-1)-1)); testado em 44 jogos: ±0,5%. A Pinnacle põe escanteios mais perto do jogo: a revisão 25 min antes acrescenta a linha.
- 01/12: lista de liberados que chega a partir das 18h já refaz com o dia seguinte (antes a das 20h deixou a planilha vazia até as 21h); na troca por liberados, jogo já começado fica na lista (a montagem das 21h tira os de hoje, como o usuário quer).
- 01/12 noite: usuário desistiu do 0x0 HT e dos escanteios -1.5 -> VOLTOU a zebra não marca (team total Under 0.5 da zebra). Os dois métodos ficam no código (_odd_ht00/_odd_esc) desligados por MERCADO_HT00/MERCADO_ESC = False. Continua só com os jogos liberados (sem cadeado) da CopaWin.
- 03/12/2026: zebra SEM a linha 0.5 do jogo todo na Pinnacle (ex.: Emmen só com 1.5; Jaén só com o 1º tempo): `_odd_zebra` ESTIMA a justa (odd vazia, texto "(justa estimada pela linha L do jogo)" ou "(justa estimada pelo 1º tempo)"): Poisson pela justa do Menos L do time (λ com P(<=floor L) -> P(0)=e^-λ) ou λ_1T/0,45 pelo Menos 0.5 do 1º tempo. Conferido no Emmen: as duas dão ~3,2. Erik: "tem mercado sim, procure bem" — olhar todas as linhas de team_total antes de dizer que não tem.
