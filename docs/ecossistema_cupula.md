# Ecossistema da Cúpula — tudo o que existe hoje (20/12/2026)

> Documento para outra IA entender o projeto. Sem senhas, tokens, chaves ou IPs, de propósito.
> O dono é o Erik. O Victor é colaborador com a mesma autorização. **Unidade (u) = R$50 desde 16/12/2026**
> (R$100 de 07/12 a 15/12; R$50 de 07/11 a 06/12).
> Versão anterior deste documento: 14/12/2026. O que mudou desde então está marcado com **[NOVO]**.

---

## 1. Visão geral

A **Cúpula** é um grupo fechado de apostas esportivas no Telegram, organizado em **tópicos**: um tópico por tipster ou
grupo de tips. O Erik montou em volta dele um sistema que roda 24h num servidor:

1. **Lê** toda tip postada nos tópicos (texto e print da aposta, com OCR e IA).
2. **Entende** a aposta: esporte, jogo, mercado, linha, lado, odd, casa, unidades, horário.
3. **Registra** e **confere o resultado** sozinho em fontes públicas (365scores, Flashscore, ESPN, NHL…), postando
   green/red/devolvida num tópico de resultados.
4. **Avisa** quando outra casa paga igual ou mais pela mesma aposta (Ivibet, Cloudbet e outras), respondendo a tip.
5. **Planilha as apostas do Erik** no **Cúpula Track** (bot + painel web) a partir de 👍 nas tips, nos canais do Peixe e
   de prints.
6. **Caça superodds** (odds turbinadas) em várias casas, calcula a justa pela Pinnacle e posta as boas.
7. **Monitora EV+** no **OddsCup**, um painel no estilo OddsRadar/AutoTracker.
8. **[NOVO] Aposta sozinho na Golazo (4casters)** com dois robôs, ambos em modo REAL, ligados pelo próprio dono:
   - robô das tips do Chimpa/Lucxs/Lemos/Padovan (desde 15/12);
   - robô das oportunidades EV+ do AutoTracker (desde 17/12).
9. Mantém um **painel público** com o histórico, o ao vivo, a banca e os resultados por tipster e por casa.

**Princípios que o dono impôs:**
- **Aposta automática só pela API oficial e só onde ele mandou:** Golazo. Desde 17/12 a Cloudbet está desligada nos
  robôs. Stake, 99play e Polymarket nunca são automatizadas (sem API, bloqueio de robô ou de região).
- **Quem liga o modo real é o dono** (`apostas on`, `autotracker on`). O assistente nunca liga e nunca aposta.
- **Nada de contornar proteção de site.** Stake e 99play bloqueiam robô: com elas fica o OCR de print ou fontes de
  terceiros.
- **"Nada na mão":** o dono não quer corrigir coisa manualmente. O bot liquida e aprende sozinho; o Claude corrige o
  leitor em lote.
- **Na dúvida, não publica:** resultado tem que ser 100% certo. Leitura duvidosa vai para a lista de "não lidas".
- O bot não cria mensagem nova no grupo da Cúpula além do que já faz: resultados, avisos respondendo tips e superodds no
  Envios. Correção de resultado = **editar** a mensagem que já existe.
- **Velocidade:** "não pode demorar, nunca". Planilhar, mudar o painel e o robô apostar têm que ser instantâneos.

---

## 2. Infraestrutura

- **Servidor:** VPS Oracle Cloud Always Free (ARM A1, 4 núcleos, Ubuntu), na região de São Paulo. Fica no Brasil por
  causa de restrição de região de casas. Uma máquina antiga só repassa o endereço do painel (HTTPS via sslip.io).
- **Pasta no ar:** `/opt/cupula` (Python com venv). **Desenvolvimento:** repositório git (branch main), no PC Windows do
  Erik e também no servidor.
- **Serviços systemd:**
  - `cupula`: leitor de tips (Telethon com a conta do Erik), avisos Ivibet/Cloudbet, lesões, vigias, robô do Chimpa,
    likes dos canais do Peixe, backup.
  - **[NOVO] `cupula-resultados`** (`resultados_servidor.py`, desde 19/12): conferência e postagem dos resultados,
    relatório noturno, aba Ao vivo e painel público. Saiu do `cupula` porque o processo único ficava com o processador
    em ~100% (o Python só roda uma coisa por vez) e o robô demorava 5–8 s para apostar. Depois da separação, o `cupula`
    caiu para ~30%.
    - Os dois processos usam a mesma trava entre processos (flock em `cupula.lock`) para gravar tips.
    - Só um processo posta resultado por vez (flock em `postar.lock`): nunca o mesmo resultado 2× no grupo.
    - "Ponte" local (porta só em 127.0.0.1): o `cupula-resultados` pede ao `cupula` para responder/editar no grupo pela
      conta do Erik (a sessão do Telegram é uma só).
  - `cupula-track`: bot do Telegram e painel web do Cúpula Track (`track_servidor.py`), separado desde 10/12.
  - `cupula-oddscup`: OddsCup (varredura EV+), o AutoTracker (superodds no Envios) e o **robô AutoTracker → Golazo**.
    O script de deploy não reinicia esse serviço: depois de mexer em `aposta_auto_at.py`/`oddscup.py`, reiniciar à mão.
  - `caddy`: servidor web do painel e do Track.
- **Banco de dados:** SQLite (`banco.py`) para tips e Track, com cache por versão. Cada gravação regrava só o que mudou.
  JSON com gravação atômica nos arquivos de estado. Regra: script que grava tips para `cupula` e `cupula-resultados`
  antes; se grava o Track, para também o `cupula-track`.
- **Deploy:** script `atualizar_servidor.sh` (do PC) ou `atualizar.sh` (no servidor):
  - checa a sintaxe e detecta se alguém mudou o servidor por fora (md5);
  - roda a regressão: relê as ~19.700 leituras de tips e mostra quais mudariam (`--sim` só simula);
  - guarda a versão anterior em `/opt/cupula/versoes/`, reinicia `cupula`, `cupula-resultados` e `cupula-track` e volta
    sozinho se aparecer Traceback no log;
  - faz o commit no git.
- **Backup:** diário às 04:00 (zip), enviado também no privado.
- **Alarmes:**
  - o mesmo erro 5 vezes em 10 minutos vira aviso no privado AUTOMAÇÃO (1 por hora);
  - "batimento" de cada serviço: parado mais de 5–10 minutos, o serviço reinicia sozinho e avisa o motivo.
- **No PC do Erik:**
  - bot pessoal antigo (`bot_telegram.py`), que lê o privado AUTOMAÇÃO e vigia se o servidor está de pé;
  - planilha "Saldo da Gringa" (histórico das casas cripto);
  - tarefas agendadas que abrem os programas ao ligar o Windows (Edge, Mimic etc.);
  - **[NOVO]** roteador de links: link da Stake/1win abre no navegador Mimic (perfil aberto), o resto no Chrome;
  - Claude Code (este assistente), usado para manutenção, e um Codex local que coopera pelo `equipe/`.
- **IA usada dentro do sistema:** API da Anthropic (Claude Haiku, Sonnet e Opus) para a segunda leitura das tips, para
  ler prints (visão) e para o "corretor" por frase no privado.

---

## 3. Telegram: grupos, tópicos e bots

### Grupo da Cúpula (fórum com tópicos)
- **Tópicos de tipsters**, lidos dinamicamente (tópico novo entra sozinho; a lista fica salva em `cupula_topicos.json`).
  Entre eles: Lucxs, Lucxs PROPS, Lemos, Envios Cúpula (membros mandam tips ali), Oca do Índio, Cobaias do Chimpa,
  Chimpa Chasing, SolciaNBA, Padovan NBA/NFL e Padovan All Sports. O 2% saiu da Cúpula em 25/11 (as tips dele ainda
  liquidam, mas o resultado não vai para o grupo).
- **📊 Resultados:** o bot posta só green, red e devolvida de cada tip, com o grupo, o jogo, o placar, a fonte e o botão
  "📌 Ver a tip". Não posta andamento.
- **Chat:** conversa, que não é lida.
- A leitura usa a **conta do Erik** (Telethon). Ela também põe reações (👾 nas tips do 2% e nas repetidas). Quando um 👍
  é dado numa cópia, o bot espelha esse 👍 na mensagem original.

### Bots
- **@CupulaTips_Bot:** bot da Cúpula. Posta resultados, "🔁 Aposta repetida", avisos de casa melhor e superodds no
  Envios Cúpula.
- **@CupulaTrack_bot:** bot do Cúpula Track; recebe os prints. É admin no grupo "🔔 Avisos de odd".
- **AUTOMAÇÃO:** privado do dono. Recebe:
  - ❓ tips não entendidas e ⏳ pendências;
  - alarmes, backup e relatórios (raio-x diário, relatório do Método HT);
  - o corretor por frase;
  - **[NOVO]** avisos dos dois robôs (aposta feita, pulada e por quê, saldo que sobrou na Golazo), no padrão
    "🏠 casa · 🤖 origem / 🆚 jogo / esporte / 📌 mercado / 📈 odd / ✅ apostado / 💰 saldo / 📆 data e hora do jogo";
  - comandos: `apostas`, `apostas on/off/teste` (robô do Chimpa), `autotracker`, `autotracker on/off/teste/status`.
- **🔔 Avisos de odd:** grupo pessoal do Erik com cópias de todos os avisos "odd igual ou maior" (Cúpula, Peixe Águas,
  Peixe Girino, Caçador Futebol, Caçador American Dream). Um 👍 na cópia vale como 👍 no original.

### Canais externos de tips (fora da Cúpula)
- Peixe Esperto (Águas Profundas, Girino) e Peixe Caçador (Futebol, American Dream).
- O 👍 do dono nesses canais vira aposta no Track (`aguas_like.py`), olhando os **100 posts mais novos** a cada 15 s
  (eram 30–40 até 19/12: o Caçador posta mais de 40 por dia e likes em posts antigos se perdiam).
  - Caçador: o bot abre o "ABRIR TIP" pela conta do dono para ler o mercado.
  - Tirar o 👍 exclui a aposta (só depois de 2 leituras seguidas sem ele).
- **Atenção (19/12, 20:12):** o Telegram passou a dizer que a conta do Erik não tem mais acesso ao canal **Águas
  Profundas** (privado/removido). Enquanto ele não voltar ao canal, nada do Águas é lido. Um canal sem acesso não derruba
  mais os outros.
- Avisos de Ivibet para as tips desses canais também (`ivibet_peixe.py`).

### Significado das reações do dono
- 👍 = peguei a aposta (vira aposta no Track);
- 👎 = não peguei porque a odd caiu;
- outro emoji = não quis;
- sem reação = não peguei.

---

## 4. Leitura das tips (o coração do sistema)

Arquivos principais: `cupula.py` (laço Telethon) e `resultados.py` (leitor e liquidador, ~9.700 linhas).

**Caminho de uma mensagem:**
1. **Filtro:** a mensagem tem que vir de um canal de tipster, de um bot ou da conta do Erik nos tópicos dele. Conversa
   de membro não é tip.
2. **Texto + imagem:** a imagem passa por OCR (Tesseract, duas passadas) e, quando precisa, por visão com o Claude.
3. **Leitor de regras** (`_entender`): centenas de regras por casa e por layout de print.
   - Casas com leitor próprio: 1win, Stake, Cloudbet, CopaWin, 99play, LuckVolt, Trunfobet, Betaro, Velvet, Br365,
     Kalshi, Polymarket, Golazo, Ivibet, Froggybet, Campeonbet, ChuteDaSorte, Shuffle, Futamina, MyStake, CocoBet,
     Betazo e outras.
   - Mercados: vencedor/1x2, empate, dupla chance, empate anula, handicap (asiático e europeu), totais (jogo, time,
     1º tempo, quarto, set), ambas marcam, primeiro a marcar, escanteios (incl. 1x2, handicap e corrida aos N),
     cartões, multi-gols, placar exato (incl. vários placares e "número exato de gols"), intervalo/final, classificar.
   - Props de jogador: pontos, rebotes, assistências, 3PM, roubos, tocos, PRA e combinações, duplo/triplo-duplo,
     faltas, **[NOVO]** arremessos tentados (FGA, 3PA, 2PA, 2PM); no futebol, gols, chutes, chutes no gol, assistências,
     faltas; no hóquei, gols, assistências, pontos, chutes e defesas; NFL (touchdown, jardas, recepções, passes p/ TD).
   - Múltiplas: a odd é sempre o produto das seleções.
   - Tênis, vôlei, hóquei, NFL e NCAA, eSports, beisebol e handebol (**[NOVO]** handebol com legenda "Futebol" é
     reconhecido pela linha de gols impossível no futebol).
   - Casa pelo layout do print: cada casa tem uma frase exclusiva no bilhete.
   - Unidades: "limite R$X" vira X/50 u; superodd com limite de R$50 = 1u.
   - "Botão azul" do print = odd da aposta.
4. **Segunda leitura com Claude** (`segunda_leitura.py`): o Haiku lê sem ver a leitura das regras; se discordar, o
   Sonnet desempata. Se os dois discordarem das regras, a tip fica "divergente" e não gera avisos nem aposta.
5. **Vínculo com o jogo:** acha o evento no 365scores e no Flashscore. Janela de horário rígida (±3h se a tip diz a
   hora), os dois times têm que bater e nunca entra jogo antigo.
6. **Repetida:** a mesma aposta (jogo, mercado, lado e linha) já enviada por outro tipster nas últimas 24h faz o bot
   responder "🔁 Aposta repetida — já enviada por X às HH:MM (@odd · casa)".
7. **Não lidas:** o que o leitor não entende vai para uma lista. O Claude corrige o leitor em lote.
8. **Varredura de segurança:** a cada 15 minutos, as mensagens das últimas 6h que chegaram com o bot reiniciando são
   relidas. Tips "autolidas" (`autolidas.py`) também passam pela aposta automática.

---

## 5. Liquidação automática (resultados)

Roda no serviço `cupula-resultados`, a cada 30 segundos, 24h por dia.

**Fontes:**
- **365scores:** principal para jogo e time em quase todos os esportes, mais escanteios, cartões e eventos. Também dá
  estatística de jogador no futebol, no hóquei e no basquete.
- **Flashscore:** segunda fonte e conferência. Se discordar do 365scores, o resultado não é publicado.
- **ESPN:** box score de jogador na NBA, NFL e NHL, narração (escanteios por minuto) e lesões.
- **API oficial da NHL:** props de hóquei.
- **[NOVO] Basketball Monster** (`bmonster.py`, desde 17/12): fonte reserva das props da NBA e 2ª opinião contra a ESPN;
  se discordam, o 365scores desempata, e sem desempate espera.
  - **Bug de 19/12:** ele pegava o jogo da **véspera** do mesmo time e liquidou 16 tips de Magic x Hawks e
    Blazers x Hornets no começo do jogo, com números de ontem. Corrigido: agora só o dia do jogo e os **dois** times da
    tip. As 16 foram reabertas e as mensagens do grupo editadas.
- **Outras:** bo3.gg (eSports, às vezes bloqueado). SofaScore bloqueia o IP do servidor.

**Regras:**
- Liquida **ao vivo** quando já é certo: Over que passou da linha, Under que estourou (com folga de 1 nas props), ambas
  marcam, 1º tempo no intervalo, set fechado. O resto sai no fim do jogo. Tudo que foi decidido ao vivo é reconferido no
  final e, se mudar, a mensagem do grupo é **editada**.
- **[NOVO] Reabrir resultado errado sem mensagem nova:** a tip volta a "aberta" e guarda `msg_reaberta` (id da mensagem
  antiga). Quando liquidar de novo, o bot edita essa mensagem em vez de postar outra.
- **Substituição segura** (Cloudbet, CopaWin, ChuteDaSorte): se o jogador sai, os números do substituto contam.
- Jogador que não entrou → devolvida.
- **Pendências** vão para o privado AUTOMAÇÃO. O dono responde g/r/d ou com uma frase.
- **Corretor por frase** (`corretor.py`): no privado, o dono escreve a correção ("isso foi red", "a casa era froggy");
  o Claude monta uma "✏️ Correção" e aplica quando ele responde "sim".
- **Painel público da Cúpula:** gerado a cada 60 s, com resultados por tipster, ROI, histórico e a aba "Ao vivo".

---

## 6. Avisos de casa melhor (valor)

- **Ivibet** (`ivibet.py`): procura a mesma linha na Ivibet para cada tip nova. "📈 Odd maior", "🟰 Mesma odd" ou
  "🟡 Mesma linha (odd menor, ainda com valor)" — este último só quando a tip traz a calculadora do Lucxs com a justa.
  Mostra a stake (Kelly do Lucxs quando existe), o valor em R$ da unidade e o link. Uma vigia edita o aviso se a odd cai.
- **Cloudbet** (`cloudbet.py`): oferta "📈 Odd maior na Cloudbet" (só aviso).
- **Outras casas:** "Outras casas … N casas" respondendo a tip; o cartão único por tip (`cartao.py`) junta tudo.
- **Lesões/titulares NBA** (`lesoes.py`, `vigia_poly.py`): avisos de lesão e quinteto. Para o Victor, com a odd da
  Polymarket.

---

## 7. Cúpula Track (planilha pessoal de apostas)

`track.py`, `track_web.py`, `track_print.py`, `track_servidor.py`, `track_modelo.html`. Bot no Telegram + painel web com
login. 6 usuários; o principal é o Erik. ~12.450 apostas.

**Como uma aposta entra:**
- **👍 do dono numa tip** da Cúpula, do Peixe/Caçador ou numa cópia do grupo de avisos.
- **Print do bilhete** enviado ao bot: OCR + Claude (Sonnet só quando falta a odd). O valor do print vale.
- **Superodds postadas pelo AutoTracker** são planilhadas automaticamente; superodd repetida em OUTRA casa vira aposta
  nova (o dono completa a stake em várias casas de R$50).
- **[NOVO] Apostas dos robôs:** entram sozinhas, com 🤖 (aba "🤖 Robô"), tipster "AutoTracker" ou o do Chimpa/Lucxs etc.
- **Manual,** pelo painel ou pelo bot.

**Contas por casa (R$50 por conta, superodd = contas × R$50):** 99play 4, Velvet 4, Betaro 5, Betou 2, Trunfobet 5,
Br365 3 (a contagem muda; está em `track.CONTAS_CASAS` e nas bancas do painel). Cada conta é um perfil do navegador
com o nome de uma pessoa da família.

**[NOVO] Bancas por conta:** cada casa pode ter várias contas com saldo próprio. Quando todas as contas têm saldo mais
novo que o da casa, o card da casa mostra a **soma das contas** ("Saldo inicial (soma das contas)").

**[NOVO] Dashboard:** inclui as apostas dos robôs junto com as manuais ("🤖 Robô" no lucro e no resumo por tipster).
A aba Análise continua só com as manuais.

**Liquidação:** acompanha o resultado da tip ligada (tip reaberta volta a "pendente"); status marcado à mão pelo dono
vale e não é corrigido pela fonte.

**Painel:** abertas, liquidadas, "Últimas liquidadas", saldo por casa e por conta, resultado do mês por casa, ROI e
lucro em u e R$, ajustes, integração com a planilha **SharkTrack** do dono, saldos de casas com API (Kalshi, Golazo,
Polymarket) e ao vivo de cada aposta. Edição otimista (a tela muda na hora e grava por trás).

---

## 8. Superodds (odds turbinadas)

**Fontes:**
- **API do AutoTracker** (`autotracker.py`), serviço de terceiros do qual o Erik é assinante (token vence a cada 24h).
  Traz superodds de 99play, Campeonbet, Froggybet, Betbluff, Oddsturbo e Bingo em Casa.
- **APIs públicas Altenar** (sem login): Br365, Velvet Spin, Betou, Betaro e **[NOVO] Trunfobet** (Golden Boost jogo a
  jogo, checados a cada 30 s).
- **CopaWin, Ivibet:** listas de boosted odds.

**Justa:** pela **Pinnacle**, com devig "power", em futebol, basquete, NFL e **[NOVO]** hóquei e props da NBA.
- De jogo: 1x2, ML, handicap, totais, DNB, dupla chance.
- Especiais: ambas marcam, primeiro a marcar, escanteios (jogo e **[NOVO]** do time, pelo evento de escanteios da
  Pinnacle), total de time, multi-gols (Poisson), props de jogador.
- **Progressão de linha** quando a Pinnacle não tem a linha exata (ex.: superodd Reaves Mais 24,5 com a Pinnacle só em
  28,5 → justa estimada 1,48).

**Post no Envios Cúpula:** casa, selo (Golden Boost), jogo, aposta, odd (normal → turbinada, +%), "Vale X%", limite,
justa e link; "🔁 Já saiu em outro grupo" e "⚠️ Lá foi em outra casa". EV negativo não é postado. Sem justa, avisa no
AUTOMAÇÃO ("sem valor").

---

## 9. OddsCup (painel EV+)

`oddscup.py`, `oddscup_servico.py`, `oddscup_modelo.html`, no serviço `cupula-oddscup`:
- Abas Mercados de jogo, Props, Super Odds; filtros de EV, odd, horário, liquidez, casas.
- Casas: Golazo (4casters), Bingo em Casa (Betby), Polymarket, Kalshi, CopaWin, Br365, Ivibet, Finta e outras.
- Justa: Pinnacle + "votação" Golazo/Polymarket/Kalshi; linha "suspeita" quando divergem.
- Também é clone da tela de oportunidades do AutoTracker (o feed que o robô usa).
- Scanner Golazo (`golazo_ev.py`): mede o CLV; avisos no privado desligados.

---

## 10. **[NOVO]** Robôs de aposta na Golazo (4casters)

A Golazo é uma exchange: o robô manda ordem **fillAndKill** (casa na hora ao preço mínimo ou desiste), com **1% de
comissão** sobre o ganho. Odd "bruta" = a da tela; odd "líquida/real" = sem a comissão. 1u = R$50. Valor convertido
para dólar pela cotação do dia.

### 10.1 Robô das tips (`aposta_auto.py`, real desde 15/12)
- Tipsters: Chimpa Chasing, Cobaias do Chimpa, Lucxs, e só nas tips da Golazo também Lemos, Padovan All Sports e
  Padovan NBANFL.
- Aposta na hora em que a tip é lida (depois da segunda leitura; tip divergente é pulada).
- **Odd:** com a **calculadora do Lucxs** na tip (link com a justa e o Kelly), aposta enquanto a odd real ainda tem valor
  contra a justa e recalcula as unidades nessa odd. Sem calculadora: odd da casa ≥ odd da tip. "Min: @X" = odd mínima.
- Só odd ≥ 1,60; pula jogador Fora/Dúvida no relatório de lesões; não repete aposta de outro grupo nem uma que o robô
  AutoTracker já fez; tip com mais de 30 min é ignorada.
- Tip pulada (odd baixa, sem oferta, sem par) é tentada de novo a cada 5 min até o jogo.
- Registro em `aposta_auto.json` (138 registros, 61 apostas feitas até 20/12).

### 10.2 Robô AutoTracker (`aposta_auto_at.py`, real desde 17/12)
- Lê o feed de oportunidades EV+ do AutoTracker na casa Golazo, a cada 3 s (laço próprio).
- Filtros: ≥2 sharps de verdade; odd não caindo; confiança mínima; linha não suspeita; Pinnacle com limite ≥ US$500
  (MAX em vermelho = pula); EV do feed ≤ 10%; jogo a ≥ 3 min; props só nas últimas 4 h antes do jogo; espera 30 min
  depois de notícia de lesão na NBA.
- **EV mínimo na odd líquida:** 2% nas props, **4% nas linhas de jogo** (subiu em 19/12, porque o CLV das linhas
  estava negativo). Usa a "justa esperada" do AutoTracker (desconta o valor que costuma sumir até o jogo).
- **Odd mínima = justa × (1 + EV mínimo)**: aceita odd menor que a do aviso se ainda tiver o valor (já funciona como a
  calculadora do Lucxs) e recalcula a stake por **¼ Kelly**, arredondada a 0,05u.
- Até 2 apostas por mercado do jogo; recusa "fill and kill sem par" é tentada de novo depois de 5 min.
- Mercados: vencedor, handicap, totais, total do time, ambas marcam, 1º tempo e props de basquete/hóquei (as que o
  Track confere sozinho).
- **CLV no fechamento** (Pinnacle nos 10 min antes do jogo) para cada aposta, e **medição "sombra"**: CLV das linhas que
  o robô NÃO pegou, para decidir se afrouxa o filtro (`aposta_auto_at_sombra.json`; resumo no `autotracker status`).
- Registro em `aposta_auto_at.json` (211 registros, 183 apostas feitas até 20/12).
- **Fotografia de 18/12:** 21 apostas, 5G/14R/2D, ~−R$131; CLV das linhas −1,1%, CLV das props +7,0%.
- Problema conhecido: odd que "dropa" entre o aviso e a aposta. Ideia ainda não feita: deixar ordem esperando na odd da
  tip (precisa da API de ordem limitada e de cancelamento da 4casters, que ainda não usamos).

---

## 11. Outras automações

- **Método HT / Win To Nil 1º tempo** (`winnil.py`, `jogos_dia.py`, `ht_relatorio.py`): planilha Google Sheets às 21h,
  justa 25 min antes, relatório no privado e vigia de gol 1x0.
- **Raio-x diário** (`raiox.py`), **prévias, lesões, vigias externos**.
- **Casas cripto/prediction:** Polymarket, Kalshi, Overtime, 4casters, SX ("Saldo da Gringa").
- Leitores de odds para o OddsCup: Bingo/Betby, Finta, Velvet.

---

## 12. Regras de negócio importantes

- **1u = R$50** (desde 16/12). "Limite R$X" = X/50 u. Superodd com limite R$50 = 1u.
- Odd de múltipla = produto das seleções.
- O painel tem que bater centavo a centavo (taxa da casa, odd real, comissão da Golazo).
- Repetida = mesmo jogo, mercado, lado e linha em até 24h.
- Bilhete só com print: casa pela frase exclusiva do layout.
- Mercado ou esporte novo: perceber sozinho e buscar fonte para liquidar.
- Não registrar o que não tem certeza. Status marcado à mão no Track vale.

---

## 13. Limites deliberados

- Robôs só na Golazo; Cloudbet desligada nos robôs (17/12); sem segunda conta na Cloudbet.
- Sem contornar bloqueio (Stake, 99play, SofaScore).
- Sem mensagens novas no grupo além das que já existem.
- O assistente mantém e evolui tudo, mas não aposta, não liga o modo real, não mexe no `.env` nem copia tokens.

---

## 14. Pontos fracos e próximos passos conhecidos

- **Odd dropada nos robôs:** a tip chega e a odd já caiu (ex.: UNLV, tip 16:58:25, livro já em 2,13 em 3 s). A separação
  do `cupula-resultados` deve reduzir a demora de 5–8 s para ~1 s; falta medir. Próximo passo possível: ordem esperando
  na odd da tip.
- **Resultado do robô AutoTracker:** dias ruins seguidos; acompanhar CLV por faixa e a sombra (~100 medidas) antes de
  mexer no filtro de novo.
- **Reinícios:** cada atualização reinicia os serviços; tips dessa hora são lidas pela varredura.
- **Fontes que bloqueiam:** ESPN às vezes dá 403/429; bo3.gg também.
- **Canal Águas Profundas sem acesso** desde 19/12 20:12 (depende do dono voltar ao canal).
- Ideias abertas: serviço próprio para planilhar (longe do leitor), avisar quando a sombra chegar a ~100 medidas,
  botão "+ Conta" no painel, e deixar o alarme de "servidor parou" do PC menos sensível (1 falha de ssh já avisava).
