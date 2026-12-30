---
name: bot-superodds-pc
description: Bot de superodds no PC do dono (C:\bot_superodds_amigo), instalado 21/12/2026 em modo TESTE; várias contas ligadas ao Track; quem liga o real é o dono
metadata:
  type: project
---

Bot (Telethon + Playwright) que lê as superodds do grupo Cúpula e monta o bilhete nas 6 casas da plataforma evox. Instalado em 21/12/2026, fora do repositório.
Mudanças nossas (originais guardados em `*.original`): só casa o card com mesma linha + mesmo jogador + mesma estatística (o original escolhia só pela odd); pula múltipla; usa o Chrome do PC (`channel="chrome"`), porque o Chromium do Playwright não abria; visual novo da Velvet (layout E); troca o domínio do link pelo que está logado (velvetspin.fun).
**Why:** o dono pediu o passo a passo; nas 6 casas o bilhete de teste montou certo.
**How to apply:** passar MODO para "real" é decisão e clique dele, nunca nosso. Chave no .env dele: não ler nem mostrar. Ver [[sem-aposta-automatica]] e [[contas-casas]].

21/12, 2ª parte (pedido do dono): ligado ao Track só para LEITURA (`track_link.py`, por ssh). Contas por superodd = Vale% x R$100 em contas cheias de R$50, menos o que já foi pego da mesma aposta (Track + bot); nunca passa da %, a sobra fica com ele. Pula conta sem saldo/sem login. Navegador "principal" = contas ★ do Track; os outros por pessoa (`logar_contas.bat`, ele digita as senhas). No real, marca as contas no Track pela fila robo_fila/ (track_robo.py no cupula-track, 21/12); em teste não grava nada.
Regras do dono (21/12): superodd SEM justa no post = não aposta, só avisa. Depois de pegar: 👍 no post do Envios, mas só DEPOIS do Track confirmar a marcação (o 👍 sozinho cria a aposta com todas as contas da casa); sem confirmação, sem 👍.
21/12 noite: MODO real ligado pelo dono (as 6 casas). Superodds em paralelo (trava por conta/casa e por aposta jogo+linha). Navegadores com janela FORA da tela (-32000): headless quebra o bilhete da 99play; não disfarçar o navegador. Completar contas que faltaram = o dono manda /ultimas N (não disparamos aposta por ele).
Saldos (21/12): 1 min após rodada com aposta real (ou /saldos) lê o saldo das contas no site, manda o resumo e grava no Track (fila robo_fila com "saldos" -> mov_banca saldo por conta; aposta aberta antes não é descontada de novo).
21/12 noite: superodd que some da página do jogo pode voltar na página INICIAL (Golden Boost 99play): bot procura lá também. Tip "descartada" pelo 👎 (odd sumiu) é enxergada pela consulta do bot (track_link CONSULTA), o 👍 do bot a traz de volta.
REGRA DO DONO (21/12): odd da casa ABAIXO da justa do AutoTracker = NUNCA pega, jamais. Projeto seguinte: pegar da aba "Apostas EV+" do AutoTracker (feed oportunidades) em Futamina, Ivibet (sem EMPATE), Bota Ficha, Betou (só principal Erik); 1% = R$50 (stake u do AutoTracker = ¼ Kelly); avisar nas Mensagens Salvas e planilhar no Cúpula Track.
EV+ (21/12, ev_autotracker.py no bot do PC): lê /oportunidades + /oportunidades/config pelo navegador PRINCIPAL logado no AutoTracker (token do localStorage) e aplica os filtros da conta dele (bate o "Vendo N"). Betou aposta pelo link public/bilhete (reservationCode põe a seleção no bilhete); Futamina/Ivibet/Bota Ficha só avisam por enquanto. Futamina tem Cloudflare: o dono passa a verificação 1x/dia no logar_contas principal (não contornamos). Track: robo_fila {"nova":...,"ev_id"} -> aposta nova (origem/tipster "AutoTracker EV+"). config EV_MODO "teste" até o dono trocar.
Limite da casa (21/12, Golden Boost Doncic R$30): "O valor de sua aposta..." = recusa, NÃO conta como feita; bot reaposta com o máximo (Ganha ÷ odd). Dono: pode apostar Golden Boost de limite R$30 (R$30 por conta).
Ivibet (casas/ivibet.py, 21/12): só jogo inteiro, mercados 1x2 / Vencedor* / Total (.5) / Asian Handicap (linha fracionada); confere "Mercado : Seleção" no bilhete; campo de valor vem com R$130 (troca e confere Ganho potencial); limpar = lixeira do cabeçalho + "Sim" (texto em CSS maiúsculo). Limite da casa: pedido robo_fila leva valor_novas; Track guarda robo_desconto. Nome de casa com espaço quebrava o arquivo da fila (corrigido).
EV+ 21/12 noite: dono ligou real (/ev real; arquivo ev_modo.txt). Ivibet aprendeu quartos/tempos (basquete "N.º trimestre", fut. americano "Quartos", "1.º tempo"; mercados "N.º quarto - total/handicap(,5)/1x2/<time> total", "1ª parte - ..."). Futamina: navegador do bot cai no "Confirme que é humano" da Cloudflare mesmo no perfil principal -> NÃO clicar (captcha); segue só aviso "pegue na mão". Resultados do EV+ em C:\bot_superodds_amigo\ev_log.txt.
ERRO 21/12: Ivibet não mostra aviso de "aposta aceita" -> bot achou que não entrou; eu liberava o ev_estado ao religar e a mesma aposta saiu 3x (Nuggets). NUNCA liberar ev_estado de casa que aposta de verdade. Agora: confirma por AS MINHAS APOSTAS (ID novo) e trava ja_apostei (mesma seleção hoje = não repete); texto tem \xa0. Planilhadas à mão 13211-13215. Ivibet ,5 handicap jogo inteiro = "Handicap (incluindo prolongamento)". EV+ só jogo de hoje/amanhã (BRT).
EV+ 21/12: mesma aposta (jogo+mercado+linha+lado) nunca em 2 casas: ev_feitas.json (chave_aposta). Chiefs 2Q +10.5 saiu na Betou e Ivibet antes da trava.

- 21/12 (dono): EV+ do AutoTracker só com odd >= 1.60 (ODD_MIN em ev_autotracker.py; vale na lista e no bilhete).

- 22/12: Ivibet aprendeu todos os mercados da página (casas/ivibet.py, backup .bak_todos): handicap/total asiático (0, ¼, ¾, inteiro), total por time, 1º/2º tempo do futebol, períodos do hóquei (só tempo normal), ambas marcam, props do basquete (pontos, rebotes=ressaltos, assist., 3PT, tocos=bloqueios, roubos). Abas tentadas em ordem. Teste precisa da janela 1920x1080 (com 1280 o bilhete some). Betou: "cotações mudaram" agora = não apostou (plataforma.py).

- 22/12: **ponte NBA → robô** (`C:\bot_superodds_amigo\nba_ponte.py`): lê `alertas.jsonl` do servidor por ssh a cada 30 s; aviso de jogo da Ivibet (g "i...") com menos de 15 min vira aposta na Ivibet principal com as travas do EV+. MODO TESTE (`nba_modo.txt`); o dono liga com `/nba real` — "espera meu sinal": não ligar. `nba_estado.json` nunca liberar. Ivibet "Mostrar tudo" = `button[data-test=marketRowsToggle]`.

- 22/12 (dono): **máx. 2 apostas por jogo e lado** (`MAX_POR_LADO`, `grupo()` em ev_autotracker.py; vale no EV+ e na ponte NBA). Lado = time apostado (qualquer linha/tempo); em mais/menos = mercado + direção; props = jogador + direção. Ivibet: saldo lido no bilhete, "SALDO INSUFICIENTE" claro.

- 22/12 (dono): **teto de 3u (3%, R$150) por aposta** do robô: `MAX_U = 3.0` em `ev_autotracker.unidades` (vale para EV+, ponte NBA e live). Superodds seguem a % da tip.

- 22/12: **Ivibet AO VIVO aceita ou RECUSA segundos depois**: o ID aparece em AS MINHAS APOSTAS e some se recusada (Grimes 18222810, saldo não mexeu). `apostar` com /live/ agora reconfere por até 24 s. Também: `planilhar` mandava a hora UTC do AutoTracker e o Track gravava como BRT (+3 h): `_ini_brt` corrige; 18 apostas ajustadas no Track (backup /tmp/s/cupula_track.bak_hora_*), 13249 (não existiu) removida.

- 22/12: **vôlei na Ivibet** (volleyball no ESPORTE_URL): AutoTracker manda ml2, ml2_set1, total_sets; Ivibet: "Vencedor", "Handicap de sets", "Handicap pontos", "Total pontos", "Total sets", "<Time> total"; aba "N.º set": "N.º set - vencedor / handicap de pontos / total pontos / <Time> total points". Testados 5 tipos OK. Odd do bilhete agora lida DEPOIS do título (antes pegava o "1" de "1.º set").

- 22/12 (dono: "nada que apitar no autotracker com valor e dentro do escopo pode ficar de fora"): **tênis, tênis de mesa e e-sports na Ivibet**. URLs /tennis/, /table-tennis/, /counter-strike/, /dota-2/, /league-of-legends/, /esport-*/ etc. Tênis: "Vencedor", "Handicap de jogos", "Total jogos", "Handicap de sets" (nomes "Sobrenome, Nome" -> seleção "~nome|"). Tênis de mesa: "Vencedor", "Total pontos". E-sports: "Vencedor", "Handicap mapas", "Total mapas"; aba "N.º mapa": "N mapa - vencedor/handicap rondas/total rondas (incl. prolongamento)". AutoTracker: ml, ml2, ah_maps, ml2_map1, ah_rounds_map1. 9 bilhetes testados OK.

- 22/12 (dono, print Inter x Lazio 1,33%): contas arredondam PARA CIMA (track_link.quantas_contas usa ceil; 1,33% = 3 contas de R$50 = 1,5%, não 1%). Folga de R$1 (2,01% = 4 contas). Mensagem mostra "arredondei para cima (+R$ X)".

- 22/12 (dono): toda mensagem de aposta feita (EV+ e NBA) termina com "💰 Saldo: Ivibet R$ X · Betou R$ Y" (ev_autotracker.linha_saldos). Betou: ler_saldo na página da Betou; Ivibet: saldo lido no bilhete (IV.ULT_SALDO) menos o stake; valor com mais de 30 min mostra "(às HH:MM)".

- 22/12: UNIDADE das SUPERODDS = R$100 (config.UNIDADE do robô do PC; 3,76% = R$376). Não confundir com o EV+ do AutoTracker/NBA (1u = R$50). Post editado pelo servidor com "✏️ justa achada depois do post" (autotracker.rejustar, a cada 10 min) entra de novo na fila do robô (bot.mensagem_editada, 1 vez por post).

- 22/12 (dono): NUNCA pegar superodd de NHL (bot.processar pula liga NHL/🏒 e avisa). Arredondar para cima só quando a sobra é >= meia conta (R$25): 0,04% não vira conta (Penguins 13385 pegou R$50 por engano com o ceil).

- 22/12: "Erro em repetição de aposta" (99play) = a aposta NÃO entrou (conferido no histórico da Bianca) -> plataforma trata como recusa (não conta como feita). Para conferir histórico de uma conta: parar o robô, abrir perfis/<conta> com Playwright em https://99play.io/sports#/bethistory (cópia do perfil perde o login).

- 22/12: limpar bilhete da Ivibet: o SIM da pergunta "Deseja realmente eliminar todos os resultados?" é achado pela posição (SIM_ELIMINAR); antes clicava no 1º "Sim" da página (podia ser mercado). Se a lixeira falhar, apaga as chaves do bilhete no localStorage e recarrega.

- 22/12: avisos EV+ "pegue na mão" (Futamina etc.): reação do dono (qualquer emoji menos 👎, inclusive custom) = planilha no Track (ev_mao.json, mao_conferir a cada 30 s, responde o aviso com o nº). EV_MIN_BILHETE=0: odd do bilhete menor mas >= justa pega com valor recalculado (¼ Kelly = calculadora Lucxs k=4).

- 22/12: robô Golazo do servidor (aposta_auto_at.py) com os filtros do OddsHub do amigo do dono (arquivo filtros_oddshub_golazo.py): EV 3,5% (NCAA 5%), EV<=15%, odd 1,60-5,00 (odd mínima do dono mantida), Pinnacle MAX>=80, props até 72h, ¼ Kelly degraus 0,25u (0,25-2u), teto 4u/jogo (NCAA 1u), veto FanDuel em tudo, ordem>=US$5, para com saldo<US$10; unidade continua R$50. Robô segue DESLIGADO (dono liga). CLV das apostas do robô do PC: _fechamento_pc -> /opt/cupula/aposta_pc_clv.json (resumo_pc no autotracker status).

- 22/12: MUDANÇA DO ROBÔ PARA O SERVIDOR (pedido do dono). /opt/robo (código igual ao do PC; venv com telethon/playwright; Chromium arm64).
  Tela virtual: serviço robo-tela (Xvfb :99 + openbox + x11vnc + websockify:6080); caddy /tela/* com basicauth (usuário dono,
  senha em /opt/robo/.senha_tela) -> https://150-230-229-46.sslip.io/tela/vnc.html?path=tela/websockify&autoconnect=1&resize=scale
  Logins: /opt/robo/logins.sh abre principal, bianca, debora, pedro, rafael, viviane (fechou a janela -> próxima; log em logins.log).
  config.TRACK_SERVIDOR = ubuntu@127.0.0.1 no Linux (chave ~/.ssh/vps_bot do próprio servidor). FALTA: .env e sessão do Telegram
  (não copiei: regra do .env -> dono autoriza na troca), serviço systemd do robô, troca (parar PC, copiar estados).

**22/12 23:22 — robô MUDOU PARA O SERVIDOR** (/opt/robo, systemd `robo`, DISPLAY=:99 do `robo-tela`; tela noVNC
https://150-230-229-46.sslip.io/tela/vnc.html?path=tela/websockify&autoconnect=1&resize=scale — basicauth dono + senha em /opt/robo/.senha_tela; senha do VNC = 8 primeiras letras).
PC: tarefa "Cupula - Robo de apostas" DESABILITADA (não religar o do PC: a sessão do Telegram é a mesma). Logins foram levados do PC por
storage_state (exportar_sessoes.py no PC / importar_sessoes.py no servidor; cópias apagadas). Subiu em TESTE (config MODO + *_modo.txt);
dono liga com /super real (novo, grava super_modo.txt), /ev real, /nba real, /live real nas Mensagens Salvas. Login do AutoTracker vence a
cada 24h: dono entra pela tela (ev_autotracker tenta o token do perfil do servidor via at_token_srv.py). Editar código: em /opt/robo e
`sudo systemctl restart robo` (o C:\bot_superodds_amigo do PC virou só cópia).

CocoBet (23/12/2026): coco_ponte.py + casas/cocobet.py em /opt/robo. Tips CocoBet do Águas (-1002455542600) e Caçador Futebol (-1003680547854), só conta principal, link ?peixe=j<jogo>-<odd> monta o bilhete via ?selectedOdds= uma a uma. Valor = o do grupo (1u=R$50, conta em REAL); APORTE = só a diferença (Caçador: 💰 em u; Águas: "valeria X" - "já temos Y"). Logado, o bilhete fica no iframe sportsbookv4 (.sb-right-content). Modo em coco_modo.txt; dono liga com /coco real. Diagnóstico: escrever coco_checar.json (lista de seleções = monta sem apostar; {"js":...}; {"tirar":[...]}) -> coco_checar_res.json.
BotaFicha (23/12/2026): casas/botaficha.py, mesma ponte coco_ponte.py; link "#peixe=f.<base64 [{s:[selection],e:evento,o}]>", página /esportes/odds/jogo/<evento>, clica button[data-selection-id]; bilhete no localStorage sbo_cupom_v1_bota_ficha; modo bota_modo.txt (/bota real|teste). Tip da MyStake (clone, mesmos IDs) vai na CocoBet. Trunfobet DESATIVADA pelo dono em 23/12 (config.CASAS ativa False).

**23/12 (tarde):** avisos do robô (/opt/robo) saem no privado do AUTOMAÇÃO, não mais nas Mensagens Salvas: bot.avisar grava em
/opt/cupula/fila_robo/*.json e o cupula (avisos_robo.py) manda com "🤖"; comandos /super /ev /coco /bota /nba /live /saldos
escritos no AUTOMAÇÃO vão por /opt/robo/comandos_fila/. Superodds só de futebol enquanto existir /opt/robo/super_so_futebol.txt.
BotaFicha: link com "so" = SUPER ODD da casa -> clicar button[data-super-odd-id] em /esportes/odds (o botão do jogo dá a odd comum).
Toda mensagem de aposta mostra o saldo da casa. Eu (Claude) não disparo aposta (nem "refazer" tip): só o robô sozinho ou o dono.

23/12 manhã (correções no robô /opt/robo): travou na aposta -> confere pelo saldo (_saldo_livre) e tenta 1x de novo; BR365 tem 240 s.
Ivibet: aceita nome com erro de grafia da casa ("Southerastern") com os mesmos números. Betou: link do AutoTracker
(reservationCode) falhou -> clica a linha na página (aba Todos, só basquete jogo inteiro). Modelo NBA: sem mudança de
minutos não aposta; projeção do outro lado da linha ou justa "estimada" também não. Aporte do Peixe: só a diferença se a
tip original foi pega, senão valor cheio. Gancho de diagnóstico só leitura: {"pagina_js":{url,js}} em coco_checar.json.
Dono (23/12): "não posso ficar cuidando de você" -> corrigir sozinho, sem pedir para ele lembrar.
REINICIAR O ROBÔ (23/12, erro meu): restart no meio de uma aposta matou a tip da Cocobet (Galatasaray, Águas 74590).
Antes de `systemctl restart robo`, esperar o journal ficar 20 s sem "abrindo/[betou]/[ivibet]" e coco_estado.json sem
mudança recente. Stake 0 no EV+: odd acima da justa mas ¼ Kelly < 0,25u -> agora usa 0,25u (unidades_bilhete).
23/12 tarde: BETAKO ligada no EV+ (apostar_betako em ev_autotracker; mesmas odds da Futamina, que bloqueia o servidor; Futamina não
avisa linha que a Betako tem). Teste sem apostar: /opt/robo/ev_teste.json {"n":N} -> ev_teste_res.json. COOKIES: CocoBet/Bota
perdiam o login a cada restart (cookie de sessão) -> bot.guardar_cookies salva /opt/robo/cookies_<conta>.json a cada 60 s e
abrir_navegador devolve. Betou às vezes limita R$10 no jogo ("valor no bilhete 10.0 diferente"): perguntei ao dono se aposta o máx.
Golazo: PROP_ANTES_H voltou a 2 (dono 23/12). OddsTurbo: link do Peixe "#peixe=t.<base64>" = [{"s":[evento_tipo_selecao…],
"b":{evento:token},"o":odd}]; o site não monta sozinho (é a extensão do Peixe) -> falta estudar a página do jogo (logada no robô).

- 23/12: Claude também roda NO SERVIDOR (serviço systemd `claude-remoto` = tmux "claude" com `claude remote-control --name "Cúpula (servidor)"`, sobe sozinho no boot; dono fala pelo app, aba Code). Lá ele edita /opt/robo direto. **Antes de editar no PC, puxe os arquivos de /opt/robo para C:\bot_superodds_amigo** (o servidor pode ter mudado enquanto o PC estava desligado).

- 23/12: reinício do `robo` matou uma aposta da Betako no meio (Kalkbrenner, aviso lido 32 s antes; a Betako não escreve
  nada no journal). No laço de "parado" conferir também `nba_estado.json`, `ev_feitas.json` e `coco_posts.json`
  (find -newermt "-120 seconds"), não só ev_log/coco_estado/estado.

**Trava de duplicada (28/12, pedido do dono):** `dupla.py` no robô. Antes de apostar, AutoTracker (`trava_dupla` no ev_autotracker), Caçador/Peixe (coco_ponte) e 1win (onewin_ponte) olham o Track (30 h): mesmo jogo+mercado+período+lado e mesma linha = só completa até o valor da nova; outra linha do mesmo lado = não aposta. APORTE fica de fora. Motivo: dia 28/12 Caçador + AutoTracker pegaram as mesmas linhas na Bota Ficha (−R$ 900 só nas duplicadas).
