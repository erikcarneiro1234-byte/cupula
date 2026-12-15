# Ecossistema da Cúpula — tudo o que existe hoje (14/12/2026)

> Documento para outra IA entender o projeto. Sem senhas, tokens, chaves ou IPs, de propósito.
> O dono é o Erik. O Victor é colaborador com a mesma autorização. Unidade (u) = R$100 desde 07/12/2026.

---

## 1. Visão geral

A **Cúpula** é um grupo fechado de apostas esportivas no Telegram, organizado em **tópicos**: um tópico por tipster ou
grupo de tips. O Erik montou em volta dele um sistema que roda 24h num servidor:

1. **Lê** toda tip postada nos tópicos (texto e print da aposta, com OCR e IA).
2. **Entende** a aposta: esporte, jogo, mercado, linha, lado, odd, casa, unidades, horário.
3. **Registra** e **confere o resultado** sozinho em fontes públicas (365scores, Flashscore, ESPN, NHL…), postando
   green/red/devolvida num tópico de resultados.
4. **Avisa** quando outra casa paga igual ou mais pela mesma aposta (Ivibet, Cloudbet e outras), respondendo a tip.
5. **Planilha as apostas do Erik** no **Cúpula Track** (bot + painel web) a partir de 👍 nas tips e de prints.
6. **Caça superodds** (odds turbinadas) em várias casas, calcula a justa pela Pinnacle e posta as boas.
7. **Monitora EV+** no **OddsCup**, um painel no estilo OddsRadar/AutoTracker.
8. Mantém um **painel público** com o histórico, o ao vivo, a banca e os resultados por tipster e por casa.

**Princípios que o dono impôs:**
- **Aposta é sempre manual.** O bot nunca aposta sozinho. A aposta automática pela Cloudbet existe no código, mas está
  desligada desde 30/10.
- **Nada de contornar proteção de site.** Stake e 99play bloqueiam robô: com elas fica o OCR de print ou fontes de
  terceiros.
- **"Nada na mão":** o dono não quer corrigir coisa manualmente. O bot liquida e aprende sozinho; o Claude corrige o
  leitor em lote.
- **Na dúvida, não publica:** resultado tem que ser 100% certo. Leitura duvidosa vai para a lista de "não lidas".
- O bot não cria mensagem nova no grupo da Cúpula além do que já faz: resultados, avisos respondendo tips e superodds no
  Envios.

---

## 2. Infraestrutura

- **Servidor:** VPS Oracle Cloud Always Free (ARM A1, Ubuntu), na região de São Paulo. Fica no Brasil por causa de
  restrição de região de casas. Uma máquina antiga só repassa o endereço do painel (HTTPS via sslip.io) para a nova.
- **Pasta no ar:** `/opt/cupula` (Python com venv). **Pasta de desenvolvimento:** repositório git (branch main), no PC
  Windows do Erik e também no servidor.
- **Serviços systemd:**
  - `cupula`: leitor de tips (Telethon com a conta do Erik), resultados, vigias, avisos Ivibet/Cloudbet, lesões,
    backup.
  - `cupula-track`: bot do Telegram e painel web do Cúpula Track (`track_servidor.py`). É separado desde 10/12, com
    trava entre processos (flock).
  - `cupula-oddscup`: OddsCup (varredura EV+) e o AutoTracker (posta superodds no Envios).
  - `caddy`: servidor web do painel e do Track.
- **Banco de dados:** JSON com gravação atômica, protegido contra encolher (houve uma perda em 03/11 por gravação
  concorrente), mais SQLite (`banco.py`) para tips e Track. Regra: script que grava tips para o serviço antes.
- **Deploy:** script `atualizar_servidor.sh` (do PC) ou `atualizar.sh` (no servidor):
  - checa a sintaxe e detecta se alguém mudou o servidor por fora (md5);
  - roda a regressão: relê as cerca de 16.700 tips já registradas e mostra quais leituras mudariam (`--sim` só
    simula);
  - guarda a versão anterior em `/opt/cupula/versoes/`, reinicia os serviços e volta sozinho se aparecer Traceback no
    log;
  - faz o commit no git.
- **Backup:** diário às 04:00 (zip), enviado também no privado.
- **Alarme:** o mesmo erro 5 vezes em 10 minutos vira aviso "Erro repetido no bot" no privado AUTOMAÇÃO (1 por hora).
  Bloqueios de sites de fora (403/429/timeout) são ignorados.
- **Batimento:** o serviço de resultados grava um "batimento"; se ficar parado mais de 10 minutos, vem alarme.
- **No PC do Erik:**
  - bot pessoal antigo (`bot_telegram.py`), que lê o privado AUTOMAÇÃO e os botões;
  - planilha "Saldo da Gringa" (histórico das casas cripto);
  - tarefas agendadas que abrem os programas ao ligar o Windows;
  - Claude Code (este assistente), usado para manutenção.
- **IA usada dentro do sistema:** API da Anthropic (Claude Haiku, Sonnet e Opus) para:
  - a segunda leitura das tips;
  - ler prints (visão);
  - o "corretor" por frase no privado.

---

## 3. Telegram: grupos, tópicos e bots

### Grupo da Cúpula (fórum com tópicos)
- **Tópicos de tipsters**, lidos dinamicamente (tópico novo entra sozinho). Entre eles: Lucxs, Lucxs PROPS, Lemos, 2%
  (Alts), Envios Cúpula (membros mandam tips ali), Oca do Índio, Cobaias do Chimpa, Chimpa Chasing, SolciaNBA e Padovan
  NBA/NFL.
- **📊 Resultados:** o bot posta só green, red e devolvida de cada tip, identificando o grupo, o jogo, o placar e a
  fonte. Não posta andamento.
- **Chat:** conversa, que não é lida.
- A leitura usa a **conta do Erik** (Telethon). Ela também põe reações: o 👾 nas tips do bot "2%", só depois que o Erik
  lê o tópico, para não marcar como lido. Quando um 👍 é dado numa cópia, o bot espelha esse 👍 na mensagem original.

### Bots
- **@CupulaTips_Bot:** bot da Cúpula. Posta resultados, avisos de "🔁 Aposta repetida", avisos de casa melhor
  (Ivibet/Cloudbet) e superodds no Envios Cúpula.
- **@CupulaTrack_bot:** bot do Cúpula Track (planilha de apostas pessoais); recebe os prints. É admin no grupo
  "🔔 Avisos de odd".
- **AUTOMAÇÃO (bot do relatório do Erik):** privado do dono. Recebe:
  - ❓ tips não entendidas e ⏳ pendências;
  - alarmes, backup e relatórios (raio-x diário, relatório do Método HT);
  - o corretor por frase.
- **🔔 Avisos de odd:** grupo pessoal do Erik. Recebe cópias de todos os avisos "odd igual ou maior" (Cúpula, Peixe Águas,
  Peixe Girino, Caçador Futebol, Caçador American Dream). Um 👍 na cópia vale como 👍 no original e planilha no Track. As
  cópias são editadas quando a odd muda, e cada uma tem o botão "👉 Abrir no grupo".

### Canais externos de tips (fora da Cúpula)
- Peixe Nômade / Peixe Esperto (Águas profundas, Girino) e Peixe Caçador (Futebol, American Dream). O 👍 do dono nesses
  canais vira aposta no Track; para outro emoji, ver o significado das reações abaixo.
- Avisos de Ivibet para as tips desses canais também (`ivibet_peixe.py`).

### Significado das reações do dono
- 👍 = peguei a aposta (vira aposta no Track);
- 👎 = não peguei porque a odd caiu;
- outro emoji = não quis;
- sem reação = não peguei.

---

## 4. Leitura das tips (o coração do sistema)

Arquivos principais: `cupula.py` (laço Telethon) e `resultados.py` (leitor e liquidador, com mais de 9.000 linhas).

**Caminho de uma mensagem:**
1. **Filtro:** a mensagem tem que vir encaminhada de um canal de tipster, de um bot ou da conta do Erik nos tópicos
   dele. Mensagem de membro (conversa, print pessoal) não é tip. Resposta a outra mensagem no Envios também não.
2. **Texto + imagem:** a imagem passa por OCR (Tesseract com duas passadas no servidor) e, quando precisa, por visão
   com o Claude.
3. **Leitor de regras** (`_entender`): centenas de regras por casa e por layout de print. Detalhes:
   - Casas com leitor próprio: 1win, Stake, Cloudbet, CopaWin, 99play, LuckVolt, Trunfopt, Betaro, Velvet, Br365,
     Kalshi, Polymarket, Golazo, Ivibet, Froggybet, Campeonbet, ChuteDaSorte, Shuffle, Futamina, entre outras.
   - Mercados: vencedor/1x2, empate, dupla chance, empate anula, handicap (asiático e europeu), totais (jogo, time,
     1º tempo, quarto, set), ambas marcam, primeiro a marcar, escanteios, cartões, multi-gols, placar exato,
     classificar.
   - Props de jogador: pontos, rebotes, assistências, 3PM, roubos, tocos, PRA, duplo-duplo e triplo-duplo; no futebol,
     gols, chutes, chutes no gol e assistências; no hóquei, gols, assistências, pontos, chutes e defesas; também NFL.
   - Múltiplas: a odd é sempre o produto das seleções.
   - Tênis (games, sets), vôlei, hóquei, NFL e NCAA, eSports, beisebol (innings 1 a 5) e handebol.
   - Casa pelo layout do print: cada casa tem uma frase exclusiva no bilhete.
   - Unidades: "limite R$X" vira X/100 u; superodd com limite de R$50 vira 0,5u.
   - "Botão azul" do print = odd da aposta.
4. **Segunda leitura com Claude** (`segunda_leitura.py`):
   - o Haiku lê sem ver a leitura das regras; se discordar, o Sonnet desempata;
   - se os dois discordarem das regras, a tip fica "divergente" e não gera avisos;
   - em casos simples, a leitura do Claude substitui a das regras;
   - as divergências viram trabalho para ensinar o leitor.
5. **Vínculo com o jogo:** acha o evento no 365scores e no Flashscore. A janela de horário é rígida: ±3h se a tip diz a
   hora. Os dois times têm que bater, e nunca entra jogo antigo.
6. **Repetida:** a mesma aposta (jogo, mercado, lado e linha) já enviada por outro tipster nas últimas 24h faz o bot
   responder "🔁 Aposta repetida — já enviada por X às HH:MM (@odd · casa)", com as casas alternativas.
7. **Não lidas:** o que o leitor não entende vai para uma lista. O Claude corrige o leitor em lote; o dono não precisa
   reescrever tips.
8. **Varredura de segurança:** a cada 15 minutos, as mensagens das últimas 6h que chegaram com o bot reiniciando são
   relidas.

---

## 5. Liquidação automática (resultados)

Roda em thread própria a cada 30 segundos, 24h por dia.

**Fontes:**
- **365scores:** principal para jogo e time em quase todos os esportes, mais escanteios, cartões e eventos (gols,
  substituições). Também dá estatística de jogador no futebol e no hóquei.
- **Flashscore:** segunda fonte e conferência. Se discordar do 365scores, o resultado não é publicado.
- **ESPN:** box score de jogador na NBA, NFL e NHL, e lesões.
- **API oficial da NHL:** props de hóquei (o dono liberou um User-Agent de navegador só para ela). Ela e o 365scores
  bateram em 179 de 179 props.
- **Outras:** bo3.gg (eSports, às vezes bloqueado). SofaScore bloqueia o IP do servidor.

**Regras:**
- Liquida **ao vivo** quando já é certo: Over que passou da linha, Under que estourou, ambas marcam, aposta de 1º tempo
  no intervalo (futebol e basquete, incluindo NCAA e Q1+Q2 da NBA) e set já fechado. O resto sai no fim do jogo.
- **Substituição segura** em casas que têm isso (Cloudbet, CopaWin, ChuteDaSorte): se o jogador sai, os números do
  substituto contam.
- Jogador que não entrou em campo → devolvida (com cuidado em ligas sem estatística).
- Liga sem estatística de jogador: os gols são contados pelos eventos do 365scores.
- **Pendências** (aberta há mais de 6h depois do jogo, "conferir", jogo não encontrado) vão para o privado AUTOMAÇÃO. O
  dono responde g/r/d ou com uma frase.
- **Corretor por frase** (`corretor.py`): no privado, o dono escreve qualquer correção ("isso foi red", "a casa era
  froggy", "odd 2.1"). O Claude, com ferramentas de buscar, simular e propor, monta uma "✏️ Correção". Quando o dono
  responde "sim", ela é aplicada: a tip é reconferida e o resultado postado é editado ou apagado. O que precisa de código
  fica anotado para o Claude Code.
- **Painel público da Cúpula:** site gerado a cada 60 segundos com resultados por tipster, ROI, histórico e a aba "Ao
  vivo". O ao vivo é agrupado por partida, com placar, relógio e período (quarto, tempo, set) e barra de progresso da
  linha.

---

## 6. Avisos de casa melhor (valor)

- **Ivibet** (`ivibet.py`): para cada tip nova, procura a mesma linha na Ivibet. Formatos de resposta à tip:
  - "📈 Odd maior na Ivibet" quando paga mais;
  - "🟰 Mesma odd" quando paga igual;
  - "🟡 Mesma linha (odd menor, ainda com valor)" só quando a tip traz a calculadora do Lucxs com a odd justa, e a
    odd da Ivibet ainda fica acima dela. Desde 14/12 não se aceita odd menor sem saber a justa.

  Mostra a stake (pela calculadora de Kelly do Lucxs, quando existe), o nome do mercado na Ivibet e o link. Uma vigia,
  a cada 5 minutos até o jogo começar, edita o aviso se a odd cai ("⚠️ ODD CAIU") ou se a linha some. Não avisa:
  - tip que já é da Ivibet (Ivi-betwins é a mesma casa);
  - a mesma aposta vinda de outro tipster, que ganha só "🔁 já avisada, não pegue de novo".
- **Cloudbet** (`cloudbet.py`): oferta "📈 Odd maior na Cloudbet" com a stake calculada. A aposta pela API existe, mas está
  desligada; só há uma conta.
- **Cartão único por tip** (`cartao.py`): os avisos de Ivibet e de outras casas da mesma tip ficam numa só mensagem. O 👍
  nele planilha na casa e na odd da tip; há botões para outras casas.
- **Lesões/titulares NBA** (`lesoes.py`, `vigia_poly.py`): avisos de lesão e quinteto inicial. Para o Victor, vão com a
  odd da Polymarket.

---

## 7. Cúpula Track (planilha pessoal de apostas)

`track.py`, `track_web.py`, `track_print.py`, `track_servidor.py`, `track_modelo.html`. É um bot no Telegram
(@CupulaTrack_bot) mais um painel web com login. Pode ter vários usuários; o principal é o Erik.

**Como uma aposta entra:**
- **👍 do dono numa tip** da Cúpula, do Peixe/Caçador ou numa cópia do grupo de avisos: vira aposta com a casa, a odd,
  o jogo e o mercado da tip. Se o 👍 vem antes de a tip ser lida, fica numa fila de espera.
- **Print do bilhete** enviado ao bot: OCR + Claude leem casa, odd, valor e mercado. A "conferência dupla" compara com a
  tip. O valor do print vale.
- **Superodds postadas pelo AutoTracker** são planilhadas automaticamente.
- **Manual,** pelo painel ou pelo bot.

**Contas por casa:**
- O Erik tem 5 contas na 99play, 1 na Velvet, 2 na Betaro e 3 na Br365.
- O valor padrão = número de contas × limite (ex.: Br365 = 3 × R$50 = R$150). Ao trocar a casa, o valor é recalculado.
- Dá para ajustar o número de contas pelo bot ou pelo painel.

**Liquidação:** acompanha o resultado da tip ligada; aposta de print sem tip é conferida pelo mesmo liquidador. Aceita
green, red, devolvida, meio green e meio red.

**Painel do Track:**
- abertas, liquidadas, saldo por casa e resultado do mês por casa (com gráfico dia a dia);
- ROI e lucro em u e em R$, e ajustes manuais;
- integração com a planilha pessoal **SharkTrack** do dono, comparada para achar tips não lidas;
- saldos de casas com API (Kalshi, Golazo/4casters, Polymarket);
- ao vivo de cada aposta (placar, período, valor atual da estatística).

**Nomes de casa:** apelidos normalizados (ex.: "brchutedasorte" → ChuteDaSorte, "ivibetwins" → Ivibet).

---

## 8. Superodds (odds turbinadas)

**Fontes:**
- **API do AutoTracker** (`autotracker.py`), um serviço de terceiros do qual o Erik é assinante. O token vence a cada
  24h e o dono renova. Traz superodds de 99play, Campeonbet, Froggybet, Betbluff, Oddsturbo e Bingo em Casa.
- **APIs públicas Altenar** (sem login): Br365, Velvet Spin, Betou, Betaro. Inclui os "Golden Boost" jogo a jogo:
  - o mapa de boosts é checado a cada 30 segundos;
  - jogo com boost novo é consultado na hora;
  - os demais são reconsultados a cada 10 minutos.
- **CopaWin, Ivibet:** listas de boosted odds.

**Justa:**
- Calculada pela **Pinnacle**, com devig "power" (igual à extensão do Carlin), em futebol, basquete e, desde 14/12, NFL.
- Mercados cobertos:
  - de jogo: 1x2, ML, handicap, totais, DNB, dupla chance;
  - especiais: ambas marcam, primeiro a marcar, escanteios, total de time, multi-gols (com Poisson na ponta);
  - progressão de linha quando a Pinnacle não tem a linha exata.

**Post no Envios Cúpula:**
- conteúdo: casa, selo (Golden Boost), jogo, aposta, odd (normal → turbinada, +%), "Vale X%" pelo EV, limite, justa e
  link;
- **"🔁 Já saiu em outro grupo: Lemos (99play @1.5)"**, mais "⚠️ Lá foi em outra casa" quando é o caso, e botões
  "📌 Ver no {grupo}";
- EV negativo pela Pinnacle não é postado;
- na primeira rodada após reiniciar, as superodds atuais são marcadas como vistas, sem postar.

---

## 9. OddsCup (painel EV+)

`oddscup.py`, `oddscup_servico.py`, `oddscup_modelo.html`, em serviço próprio. Painel no estilo OddsRadar e AutoTracker:
- **Abas:** Mercados de jogo, Props, Super Odds.
- **Filtros:** EV%, faixa de odd, começa em até X horas, liquidez mínima, casas e formato da odd.
- **Tabela:** EV, jogo, aposta, casa, odd, justa (com "N de M justas"), idade do preço, ¼ Kelly.
- **Casas lidas:** Golazo (4casters), Bingo em Casa (Betby), Polymarket, Kalshi, CopaWin, Br365, Ivibet, Finta e outras.
- **Justa:** Pinnacle, mais a "votação" entre Golazo, Polymarket e Kalshi. A linha fica "suspeita" quando elas divergem
  da Pinnacle.
- **Travas:** nunca liga o time principal com reserva ou feminino; esconde jogo a menos de 5 minutos do início.
- Props só com FanDuel como referência; por isso estão desligadas.
- Hoje também funciona como clone da tela de oportunidades do AutoTracker.
- **Scanner Golazo** (`golazo_ev.py`): Golazo contra a justa da Pinnacle, com EV a partir de 2,5% e liquidez a partir de
  US$30. Mede o CLV. Os avisos no privado estão desligados.

---

## 10. Outras automações

- **Método HT / Win To Nil 1º tempo** (`winnil.py`, `jogos_dia.py`, `ht_relatorio.py`):
  - planilha Google Sheets montada às 21h, com a justa 25 minutos antes de cada jogo;
  - Apps Script puxa os dados;
  - relatório no privado a cada horário fechado;
  - vigia de gol 1x0 que responde a tip no Envios.
- **Raio-x diário** (`raiox.py`): relatório do dia no privado.
- **Prévias, lesões, vigias externos** (`previas.py`, `lesoes.py`, `vigia_externo.py`).
- **Casas cripto/prediction:** Polymarket, Kalshi, Overtime (on-chain), 4casters, SX. Ficam na planilha "Saldo da
  Gringa", com o histórico do PC.
- **Bingo/Betby, Finta, Velvet (Supabase):** leitores de odds para o OddsCup.

---

## 11. Regras de negócio importantes

- 1u = R$100 (de 07/11 a 06/12 era R$50). "Limite R$X" = X/100 u. Superodd com limite R$50 = 0,5u.
- A odd de múltipla é sempre o produto das seleções.
- O painel tem que bater centavo a centavo, considerando taxa da casa e odd real.
- Repetida = mesmo jogo, mercado, lado e linha (set e quarto diferenciam) em até 24h.
- Bilhete só com print: a casa é identificada pela frase exclusiva do layout.
- Mercado ou esporte novo: o sistema deve perceber sozinho e buscar uma fonte para liquidar.
- Não registrar o que não tem certeza.

---

## 12. Limites deliberados

- **Sem aposta automática:** decisão do dono em 30/10. O código da Cloudbet existe, mas está desligado.
- **Sem contornar bloqueio:** Stake, 99play e SofaScore ficam como estão (OCR, API de terceiros ou outra fonte).
- **Sem segunda conta na Cloudbet.**
- **Sem mensagens novas no grupo** além das que já existem.
- O assistente (Claude Code) mantém e evolui tudo, mas não faz apostas.

---

## 13. Pontos fracos e próximos passos conhecidos

- **Reinícios:** cada atualização reinicia o bot, e tips que chegam nessa hora só são lidas pela varredura (até 15
  minutos depois). Ideal: subir menos vezes ou ler o "atraso" na hora de ligar.
- **Superodds de concorrentes:** às vezes eles postam a mesma superodd ~1 minuto antes. A varredura já ficou mais
  rápida (30 segundos, jogo novo na hora).
- **Fontes que bloqueiam:** ESPN às vezes dá 403/429, e o bo3.gg também.
- **Bilhete montado por link:**
  - nas casas Altenar, o `shareCode` só existe para aposta já feita;
  - o `reservationCode` (Betslip/reserveBet) pode funcionar, mas ainda não foi testado casa a casa.
- **Velvet:** decidir se mostra só a página de Super Odds ou também os boosts por jogo.
- **Props no OddsCup:** dependem de uma referência sharp de props (FanDuel, paga).
