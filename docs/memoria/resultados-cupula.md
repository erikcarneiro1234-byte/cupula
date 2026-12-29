---
name: resultados-cupula
description: "Tópico \"📊 Resultados\" — o servidor confere TODAS as tips dos tópicos da Cúpula e posta green/red; fontes e regras"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-11-18T12:33:40.955Z
---

Desde 29/10/2026, `resultados.py` roda no servidor ([[servidor-cupula]]) e confere todas as tips dos tópicos da Cúpula.

**Tópicos:**
- Lidos dinamicamente: hoje são 6 (Lucxs, Lemos, 2%, Envios Cúpula, 2× Oca do índio).
- Ficam de fora o Chat (id 1) e o "📊 Resultados" (id 1530, criado pelo @CupulaTips_Bot, que é admin).

**Postagem e conferência:**
- O bot posta no 📊 Resultados SÓ green/red/devolvida, identificando o grupo. Não posta andamento (pedido do usuário).
- A tip é conferida na casa e na odd em que foi enviada. Nada de Cloudbet aqui: o usuário disse "esquece a cloudbet".
- Roda 24 h numa thread própria (cupula_servidor._resultados) A CADA 30 s; grava /opt/cupula/batimento.txt; o bot do PC lê por ssh a cada minuto e alarma no @relatorio_erik_bot se parado >10 min (1x/h). Liquida AO VIVO quando já é certo: Over que passou da linha, Under que estourou, ambas marcam. O resto sai no fim do jogo.

**Fontes:**
- 365scores (webws.365scores.com/web): principal para jogo/time, quase todos os esportes, escanteios e cartões.
- Flashscore (local-global.flashscore.ninja feed, x-fsign SW9D1eZo): 3ª fonte.
- ESPN: estatísticas de jogador NBA/NHL/NFL.
- SofaScore bloqueia o IP do servidor (403).

**O que conta como tip:**
- Só mensagem com MERCADO reconhecido. Resumo do dia, "bom dia" e link sozinho não entram e não vão para o privado.
- Props de jogador de quarto/período não entram (sem estatística por quarto).
- Mensagens da conta do usuário só são ignoradas se NÃO forem encaminhadas: as tips do Lemos chegam encaminhadas pela conta dele e não podem ser perdidas.

**Travas contra erro (29/10, depois de um GREEN errado do Zion, que usou o jogo da véspera):**
- O jogo tem que começar na JANELA da tip: com horário na tip, ±3 h; sem horário, de 4 h antes até 36 h depois da tip. Nunca jogo antigo nem futuro distante. Vale o mais próximo.
- Dois times têm que bater. Na dúvida entre dois jogos, não escolhe.
- 365scores e Flashscore têm que concordar; se divergirem, não publica.
- A mensagem mostra 📅 data/hora do jogo e a fonte.
- Tip repetida no mesmo tópico em até 12 h não duplica.
- O usuário quer 100% certeiro: na dúvida, NÃO publicar.

**Aposta repetida (pedido 29/10):** tip nova igual (mesmo jogador/jogo, mercado, lado e LINHA) a uma de OUTRO tipster nas últimas 24 h -> @CupulaTips_Bot responde a tip no tópico "🔁 Aposta repetida — já enviada por X às HH:MM (@odd · casa)" (resultados._mesma_aposta/_avisar_repetida). O aviso lista TAMBÉM as casas alternativas: mensagens "🔁 Alternativa adicionada" (Lucxs) são anexadas à tip original, e "Alt:"/"Stake @x" dentro da tip também (pedido 29/10). Rapidez: registra pelo texto ANTES da oferta (2–5 s); só em imagem ~10 s (OCR).

**Também (29/10 noite):** props de jogador de FUTEBOL (remates/finalizações SH, chutes no gol SOT, gols, assistências) pela ESPN rosters; jogo identificado também pelo LINK do bilhete (Stake slug, 1win -vs-, Cloudbet nº do evento); comando "ao vivo" no @CupulaTips_Bot lista as tips em andamento por grupo. O usuário quer TODOS os esportes e mercados, inclusive cavalos.

**Jogador fora do jogo = resultado final (regra do usuário, 29/10):** Stake não tem substituição segura em props -> jogador substituído/expulso (ESPN roster subbedOut/redCards) ou NBA com 6 faltas: Over não atingido = RED na hora; Under = GREEN na hora.

**Vínculo (dica do usuário, 29/10):** assim que a tip chega, resultados.vincular() acha a partida em 365scores/Flashscore/ESPN e guarda os IDs + horário (tip["vinculo"]); durante o jogo vai direto nos IDs; jogo vinculado que não começou não é consultado; sem vínculo, tenta de novo a cada 10 min. Rodada completa ~1 min (feed do Flashscore em cache 2 min). Relatório noturno 00:30 com tips >8 h sem resultado.

**NHL chutes ao gol = coluna "S" da ESPN** (a "SOG" vem sempre 0 — conferido com a Stake em 29/10). Lição: ao mexer em leitura de estatística, comparar com jogo AO VIVO antes de subir. O usuário cobra precisão e rapidez nos greens/reds, sem precisar pedir.

**Painel com prévias (29/10):** previas.py (PC) converte as apostas ABERTAS do usuário (Cloudbet mercado "Fulano Total Rebounds"+escolha, Kalshi "Sim/Não · Fulano: N+") em tip e usa resultados._resultado; decidida -> histórico do painel com "⚡ antes da casa" (previas.json); quando a casa liquida, some. Trava: prop com nome no mercado só vale se entendida como jogador e o nome estiver no mercado (um teste inicial errou lendo como total do jogo). Comando "ao vivo": UMA mensagem por grupo (padrão pedido pelo usuário).

**Não confere:** tips só com link (CopaWin, sharebet sem print) e ligas que nenhuma fonte acha. Essas viram "nao_encontrada" em 48 h, sem incomodar.

- UFC/MMA (30/10/2026): esporte "mma", fonte ESPN mma/ufc (cada luta é uma competition do evento). "Total" = rounds (Under 2.5 = acabou antes de 2:30 do 3º round; decisão = 3.0). Data do print "31 de outubro, 21:00" vira `inicio`. Cavalos ainda sem fonte.
- 1win: o texto do print às vezes vem junto da legenda (ocr vazio) e o OCR lê "•" como "«" — já tratado.
- Dica do usuário (30/10): "(F)" no fim do nome do time = time FEMININO. resultados._feminino/_nota_times: jogo feminino só casa com tip feminina (e vice-versa). Vôlei: esporte "volleyball" (365 id 8, Flashscore 12); "Sets exatos N" = total_sets lado "exato".
- Usuário alertou (30/10): "Escanteios. Al-Shamal SC total, Abaixo De 3.5" = escanteios DO TIME, não do jogo. tip["time"] em escanteios/cartões = só a linha daquele time (365 competitorId / ESPN team). "Cartões amarelos" = tip["amarelos"] (vermelho não conta). Sempre conferir se o mercado é do time ou do jogo.
- (02/12) Superbet "Escanteios/Cartões **da Equipe**" (Lemos 23560 "Fluminense -4.5 Cantos ... Fluminense - Menos de 4.5 | Escanteios da Equipe" virou escanteios do JOGO e deu RED por total=5 com o jogo AO VIVO): novo bloco em `entender` pega o time pelo nome LIMPO que vem antes de "- Menos/Mais de N" quando o texto tem "da equipe/do time". ATENÇÃO geral: escanteios/total "under" de um TIME ≠ do jogo — o total ao vivo não liquida o do time; se o mercado é do time e o jogo não acabou, deixa aberta.
- (02/12) OCR quebra linha com casa decimal: 1win "1º tempo Knicks total Abaixo De 57.5" virou "575"/"28" e a linha foi lida como 28 (Envios 23775). Sem fix automático seguro — corrigido à mão para 57.5. Ficar de olho em linha estranhamente baixa de total de time no basquete.
- Regras do prompt do SharkTrack aplicadas (30/10): W1/W2/P1/P2 = vencedor mandante/visitante; "Total 1/2", "Individual Total", "Time 1/2" = total DO TIME; "Handicap 1/2 (x)"; odd riscada "4.20 › 5.32" vale a nova; datas "30 Ago 08:30", "dom 1 nov | 15:00", "30/10 - 20h", "Hoje · 19:00". Popup não dá com Tesseract. Usuário não quer pagar API de visão por enquanto (sugerido Claude vision com o prompt do SharkTrack).
- REGRA DO USUÁRIO (30/10): o texto do LINK só serve para achar os TIMES quando a tip/print não os mostra (fallback), e para casa/esporte. Nunca usar sinais, números ou palavras do link para mercado, lado, linha, jogador, odd, unidade ou data (ex.: "ligue-1" virou handicap -1). entender() e cupula.ler_lemos/ler_imagem tiram os links antes de ler o mercado.
- 30/10 noite: testamos o RESULTADO como resposta à tip no tópico do tipster, mas o grupo NÃO gostou -> voltou para o tópico 📊 Resultados (resultados.RESULTADO_NA_TIP=False); tip postada por bot (2%) -> vai pela conta do usuário (cupula.responder_no_grupo). Devolvidas recentes (6 h) também são postadas.
- Jogador OUT: RotoWire bloqueia o servidor (403) — não contornar. Usa ESPN /basketball/nba/injuries: status "Out" sem comentário "expected to play" etc., nome completo igual, a partir de 45 min antes do jogo -> devolvida (anular_fora_do_jogo).
- Aviso de repetida mostra a aposta, o jogo e a UNIDADE do outro tipster; "Larry Nance" = "Larry Nance Jr." (sufixos ignorados). Mensagens 📈/🔁/✅/❌/↩️ da própria conta nunca viram tip.
- Formatos: "3 INDIVIDUAIS + MÚLTIPLA" (simples + múltipla #M); "Fulano mais X pontos + Fulano mais Y rebotes" = só a dupla; "MÚLTIPLA de N jogos" = só o combo de todas as seleções. Painel: aba Casas.

- (31/10) Props de jogador de futebol que a ESPN não tem (chutes fora/dentro da área, chutes para fora, faltas cometidas/sofridas, desarmes, impedimentos) são conferidos pelo 365scores: game.members + lineups stats + chartEvents (side = fundo %, área ≥84.3; line 20.4–79.6; chute na linha = conferir). Mercado que o bot não conhece NÃO registra (usuário: "não coloque qualquer coisa se não tem certeza").
- (31/10) 1win: botão azul do print = SEMPRE a odd (ocr_tesseract marca "ODD_BOTAO x.xx"; resultados.entender e cupula.ler_imagem dão prioridade).
- Não parar o serviço por muito tempo: o alerta "servidor parou de conferir" dispara pro usuário.
- (31/10) Estatística de TIME (Oca faz muito, em "3 INDIVIDUAIS + MÚLTIPLA" = 3 simples + múltipla #M): "X 1x2 Faltas" = X tem MAIS faltas (empate = red); "X total de impedimentos Menos de 1,5" = do time. tipos estat_1x2 / estat_time, conferidos no 365 /game/stats (faltas 12, impedimentos 9, chutes 3, no gol 4, desarmes 51...). Goal.com = 3ª fonte de placar (só mercados de placar).

- Linha inteira/quarto no futebol (Under 3, +0.25): descrição leva "(asiática)"/"(asiático)" — user exigiu deixar claro (3 gols = devolvida, não red).
- Escanteios/cartões do 1º TEMPO: só Flashscore "1st Half" (SD 16 escanteios, 23 amarelos, 22 vermelhos). 365/ESPN só têm jogo inteiro (bug corrigido 31/10).
- Múltipla da 1win (vários jogos no print): uma combo; só registra se produto das odds dos botões = odd final.
- Lesões (31/10): tip de jogador NBA/NHL/NFL -> aviso 🚑 no tópico se questionável/fora. Fontes: ESPN /injuries + canal Telegram @NBAInjuries (lesoes.py: INJURY REPORT foto lido por coluna, notícias "❌Fulano OUT" valem 16 h). cupula.py lê o canal a cada ~2 min; notícia nova re-checa tips abertas de hoje (jogo não começado); tip["lesao_avisada"] evita repetir. Sobrenome sozinho não usa o canal.

- Lesões NBA: 2 canais Telegram em lesoes.CANAIS — @NBAInjuries (INJURY REPORT foto + notícias) e @nba_injurynews (pedido do usuário 31/10: notícias out/questionable, lista do dia, "available"/"probable", escalações "Lineup: #Time will start ..."). Canal mais recente vence ESPN; liberado/titular confirmado só gera aviso "✅ Atualização — jogador liberado" se o jogador já tinha sido avisado. Notícia com dia da semana ("out for Sunday") só vale para jogo desse dia (ET).
- Escanteios/cartões do jogo inteiro pelo 365: confere com Flashscore "Match"; se discordam espera (até 3 h do início), depois "conferir". Motivo: 31/10 PSV x Willem II liquidou 11 (365 atrasado) e eram 12 → RED errado virou GREEN. Texto do resultado agora: "12 escanteios (PSV 11 x 1 Willem II · placar 7 x 0)".
- Decisão ao vivo de prop (ESPN) só com folga de 1 além da linha; reconferir_ao_vivo() reconfere no fim do jogo tudo que foi decidido "(ao vivo)"/excluído/substituído e corrige + edita a msg (31/10 Markkanen 7 reb ao vivo → 6 final).
- Tip de jogador sem jogo copia o jogo de tip "irmã" só se esse jogo não começou >3h antes da tip chegar (31/10 Simons pegou jogo de ontem).
- Vigia do cupula_servidor reinicia se batimento.txt parado >7 min: conferir/postar_fila/reconferir agora gravam batimento a cada tip (senão volta longa = loop de reinício).
- Tip registrada = reação 👾 na mensagem (pedido 31/10; NADA de mensagem no grupo — usuário recusou resposta por spam). Bot API setMessageReaction; tip de outro bot (2%) o bot não enxerga -> reage pela conta (cupula.reagir_no_grupo). Reações em massa dão 429: ir devagar.
- Legenda sem unidade e sem casa = comentário, não registra (31/10 "ML na pinna 3.16..." virou Empate). Print sem legenda continua registrando.
- Qualquer ação pela CONTA do usuário no grupo (mensagem/reação) marca o tópico como lido e some a notificação — usuário perdeu aposta (31/10). 👾 pela conta (tips do 2%) só depois que o usuário leu (read_inbox_max_id do tópico, messages.GetForumTopicsByIDRequest), em cupula.reacoes_pendentes a cada ~1 min.
- Stake "Abaixo 2.5 Três Convertidos" = cestas de 3 (3PM) do jogador; "tres/convertidos" em NAO_NOME (31/10 2%:4080 Champagnie virou "Total de pontos Under 2.5").
- Overtime (overtimemarkets.xyz): bilhete "Nome | Pontos | Mais de 26.5 ... Pago: Pagamento: 35.00 USDC 73.43 USDC" — odd = pagamento/pago (a cota sai sem vírgula). "1U" maiúsculo = unidade.
- 99play com link shareCode (sem o jogo): times do print "LAGalaxy x AustinFC" (só pedaço inteiro "A x B", separa palavras grudadas).
- MMA método de vitória (tipo "metodo": "X By Submission/KO/Decision | Winning method", "X por submissão | Método vencedor"): perdeu = red; venceu = método pela ESPN (/mma/ufc/scoreboard, details "Unofficial Winner Kotko/Submission/Decision"); sem método = conferir. 31/10 Oca 2769 Sezinando "por decisão" tinha saído GREEN errado (foi KO/TKO) -> corrigida RED.
- CopaWin "HANDICAP ASIÁTICO (1º TEMPO)" = periodo 1t (2º tempo: não registra). Assinatura de "mesma tip mandada de novo" inclui handicap e período (01/11 Corinthians W +0 e -0.5 viraram uma só).
- Vôlei/tênis "1st set - total pontos": tip["set"]=n, liquida só pelo 365 (stage "nº set"), nada ao vivo.
- Oca fecha o dia por calls numeradas (CALL #n); comparar com o painel cruzando os CALL # do tópico (1523) com as tips. 31/10: faltavam #43 (múltipla MMA 8 lutas, não registrada), #46, #59, #64, #65 (registradas à mão, green). Saldo do Oca (+3,92u) ainda não bate com o nosso (≈ −4,16u) — pendente com o usuário.
- "nao_encontrada" (some do painel) agora conta 48 h do INÍCIO do jogo (vinculo.inicio), não da chegada da tip (01/11: NFL mandada na quinta sumia antes do jogo de domingo).
- Oca "N INDIVIDUAIS + MÚLTIPLA" de NFL com as linhas só no print (Cloudbet "O 4.5 @ 2.11", OCR ilegível): o bot não monta as pernas — registrar à mão (feito p/ 2343).
- 2% com várias % juntas na legenda ("1.5% 2.00% 1.25%") + print Cloudbet com várias apostas: _varias_cloudbet vira msg#1, #2, #3 (ignora cabeçalho 📍/👤; se não casar uma a uma, não registra).
- 99play "Criar Aposta" ("Liverpool total de impedimentos | Mais de 1,5 | Arsenal total de impedimentos | Menos de 2,5") = combo de estat_time. 99play "Totais chutes" = chutes do jogo; "Total (mais/menos) Chutes Inter" = do time.
- SUBSTITUIÇÃO SEGURA (usuário 01/11): Cloudbet tem em todas as props de jogador; aplicada a CASAS_SUB_SEGURA = {Cloudbet, CopaWin}. Jogador substituído -> soma a estatística de quem entrou (ESPN rosters "subbedOutFor" = objeto com athlete.displayName). Texto: "1 (Giay 0 + Erick Machado 1, substituição segura)". (A nota antiga "Stake não tem substituição segura" vale só p/ Stake.)
- (02/11) Fechamento do mês ("RESULTADO FINAL OUTUBRO 2026 · 417 APOSTAS · ROI") não é tip. Cloudbet compartilhado sem "v": times "MIN Timberwolves Tomorrow | MIL Bucks 10:00 PM" (sem isso a tip ficava sem jogo e o painel a mostrava no dia da chegada, não do jogo). CopaWin "criar aposta": ícone do OCR ("& Al Nassr") duplicava pernas; odd "ODD TURBINADA 6.34" vem depois; jogo da perna pelo cartão ("A vs B || C vs D") quando o 365 não decide. 99play simples lida 2x pelo OCR ("Georges"/"Genes Niang") virava combo. Múltiplas com o mesmo 1º jogo eram tidas como cópia: assinatura agora inclui as pernas. Backup do servidor: resultados.py.bak_0211.
- (02/11) CopaWin "NO BOLSO"/criar aposta com total do JOGO ("Juventus « Napoli | Mais de 1.5 gols | Mais de 8 escanteios"): pernas total/escanteios/cartões com o jogo do cartão; linha inteira em criar aposta vira .5 ("mais de 8" = Over 8.5, sem devolução); odd = última odd do cartão. Tip registrada à mão não ganha 👾 — chamar _marcar_registrada (usuário achou que a do Grayson Allen 4520 não estava registrada).
- (02/11) Perna de múltipla CopaWin: grafia diferente do 365 ("Al Qadsiah" x "Al-Qadisiya", nota 0.84) vale se o ADVERSÁRIO está escrito no print (_jogo_do_time(..., cartao=ocr): 0.75–0.9 + adversário no cartão = 0.9). Depois de achar o jogo, perna["time"] vira o nome da fonte (lado certo no green/red).
- 02/11: Cloudbet escreve "Total de roubadas de bola" -> STATS_JOGADOR só tinha "roubo"; virava total do JOGO under 1.5 e a 2ª tip igual sumia como cópia (e subia a odd da 1ª). Corrigido (roubada) + 5476/5485 consertadas, 5520 registrada. Sumiço sem log = olhar a dedupe contra uma tip mal lida.
- 02/11: OCR repete o cartão da 1win -> leitor de múltipla 1win fazia "combo" de pernas iguais (5374); agora tira pernas idênticas e com 1 só vira simples. Print "PEGOU: ... Bilhete:" (confirmação do bot de apostas) encaminhado com comentário = aviso, não tip (filtro no registrar; 5602 removida).
- 02/11: "🔁 Alternativa adicionada" do Lucxs era descartada pelo filtro de 🔁/📈 (avisos do bot) antes do leitor de alternativa -> ordem invertida; Stake @2.17 anexada ao Kuminga 5590.
- 02/11: múltipla com jogos em dias diferentes virava "não encontrada" 48h após o 1º jogo -> vincular guarda vinculo.inicio_ultimo e o prazo conta dele. _limpa_time mantém UF em nome ambíguo ("Atletico GO"); _parecido entende MG/GO/PR por extenso. LIMITE conhecido: _dias só procura dia da tip ±1 — tip mandada 2+ dias antes do jogo (3676/3677) precisou de "inicio" à mão.
- 02/11: linha do texto ≠ linha do bilhete Cloudbet (Lemos "Kuminga -5.5" + print U 2.5) -> vale a do print; 2ª passada (com OCR) re-registra e checa repetida. 2% "0.25% - Tripla @10" = múltipla das simples do print (#M); nome "Mitchell, Donovan" desinvertido. _norm apaga "+": "pontos + assistências" caía em AST -> padrões PA/PR/PRA/RA com "+" opcional (3982 Smart virou green, 5468 PRA).
- REGRA DO USUÁRIO (02/11): "🚧 Limite da casa: aposte até R$ X" -> a aposta planilhada é o limite: unidades = min(indicada, X / UNIDADE_BRL (R$50)); a indicada fica em unidades_tip. Feito no registrar; 10 tips antigas recalculadas e mensagens editadas.
- 02/11: OCR do cupom Cloudbet às vezes come o ponto da linha ("025 2.45 | Fulano - Total de" = O 2.5; "0245" = O 24.5) -> cupula.odd_do_print e _varias_cloudbet aceitam (só antes de "Nome - Total de"). OCR "Homets" = Hornets. Mensagem que nunca foi gravada: dá para pegar o texto original com Telethon (sessao_cupula) com o serviço PARADO.
- "1ª parte"/"primeira parte" = 1º tempo; "2ª parte/2º tempo/2nd half" = não registra. Oca: mesma aposta com outro "CALL #n" = call nova -> registra e avisa 🔁 (repetida do próprio Oca). Aviso de repetida em bilhete "msg#n" responde a msg base (antes dava 400).
- ATENÇÃO: há OUTRA sessão do Claude editando os mesmos arquivos e fazendo deploy (02/11 18:56, via /tmp/resultados.py e /tmp/cupula.py). Sempre editar o arquivo LOCAL atual, conferir md5 de /opt antes de copiar, e rodar scripts de teste fora de /tmp (ex.: /tmp/s), pois /tmp/cupula.py sombreia o import (PASTA=/tmp -> .env não acha). /tmp/rn precisa do cupula.py atual para a regressão.
- Mercado "X marca primeiro / o time que marcar o primeiro gol" (tipo primeiro_gol): só 365scores (events eventType 1 em ordem); decide ao vivo no 1º gol; 0x0 ou gol contra primeiro = conferir. Nome traduzido da 1win ("CA Todos os Meninos" = All Boys) -> acha o jogo pelo time da legenda (_jogo_do_time).
- NUNCA chamar _avisar_repetida/avisos de script com o serviço parado em tip de OUTRO BOT (2%): o bot não pode responder bot, o fallback pela conta precisa da conexão do serviço, e o aviso cai solto no tópico CHAT (02/11, usuário reclamou de spam). Em script: montar o texto e mandar pela conta (telethon send_message reply_to=msg) — ver refaz_avisos.py. Bot só apaga msg com < 48 h.
- Painel: filtro de casa "Cloudbet" (opção simples, sem criar outra) inclui tips de outras casas com oferta da Cloudbet (campo "cb" = odd da mesma aposta lá, de cupula_estado.json ofertas) e recalcula o lucro com essa odd. O dados.json é gerado pelo serviço cupula (painel_cupula.gerar) — mudou painel_cupula.py, reiniciar cupula.

- 02/11: novo tópico **CR7 VIP** (id 6018) — entra sozinho (tópicos novos são lidos automaticamente); cor no painel #f472b6. Posta prints de Múltipla da 99play (lidos por `_multipla_99play`, odd = "Cotações totais", cada perna com o próprio jogo/horário).
- Resumo do dia ("Lista de entradas"/"Total de entradas") não é tip. CopaWin: "N PESSOAS APOSTARAM" não é odd.
- CR7 VIP: print de múltipla = registra SÓ a múltipla. Individuais só quando o texto da mensagem disser (regra do usuário, 02/11).
- 03/11: jogo de base/feminino/reserva (Sub-19, U19...) só se a tip disser (_escolher). Youth League tem os mesmos times da Champions no mesmo dia.
- Bilhete 99play (Simples/Múltipla/Criar aposta) de futebol: `_multipla_99play` (odd = ganho ÷ valor); não entendeu inteiro -> não registra. GiroCerto: `_multipla_girocerto`. Mercado escanteios_1x2 (jogo ou 1º tempo) pelo Flashscore.
- Stake liquidou tênis como derrota quando a fonte disse "abandonado" (2%:5656): na dúvida, vale o print da casa.
- Limite da casa ("aposte até R$ X") SEMPRE vale como unidade da tip (R$X / UNIDADE_BRL). Exceção única pedida: Oca 6549 ficou 0,75u (03/11).
- Painel novo (03/11): cartões no celular + abas embaixo, hoje em destaque, minha unidade R$ (localStorage), tema claro/escuro, instalar (ícone/manifest gerados em site/), ranking com forma/pior queda, onde cada um é bom (esporte/mercado/odd/casa), calendário mensal, simulador, resumo do dia em imagem, barra ao vivo estilo bet365 (aovivo.json "barras"), link da mensagem e selo de quem conferiu. Usuário NÃO quis "consenso".
- Tip com mais 👎 que 👍 depois de 5 min (até 3 h) = status "descartada" (fora do painel e da conferência); volta se os 👍 passarem. cupula.checar_votos + resultados.aplicar_votos (03/11).
- Aba "Ao vivo" só no filtro Hoje, mas mostra TODO jogo em andamento ignorando a data (04/11: jogos NHL/NCAA de 03/11 sumiam depois da meia-noite).
- Time da aposta no placar: _alvo_do_placar (nome nos 2 sentidos sem "basket/bc/fc..." + eliminação pelo adversário, p/ nome de patrocinador como "Dolomiti Energia Trento"). Flashscore basquete 1º tempo = Q1+Q2 (antes pegava só Q1). 04/11.
- 04/11: beisebol (esporte baseball, 365 sportId 7; "Innings 1 a 5" = periodo 5inn, só 365 por entrada). Futebol 1º tempo decide no intervalo (_cedo365). Múltipla de jogos diferentes confere a cada 2 min ignorando o início do 1º jogo. "Fecha hoje às HH:MM" (Oca) NÃO é horário do jogo. Resposta "jogo é dia 05" adia a pendência (privado.adiar_jogo). Scripts de teste NUNCA em /tmp direto (tem privado.py velho lá): usar /tmp/s.
- 04/11: LuckVolt múltipla (_multipla_luckvolt; data do topo = hora da APOSTA, jogo = "Hoje, HH:MM"); promo "Super odd" não é tip; Goal.com também filtra Sub-19/feminino (BASE_RE). CR7 VIP 6812 (2º erro de Sub-19 do usuário) virou combo Real+Arsenal+Flamengo @1.75.
- 04/11 noite: não lidas corrigidas (38: 16 tips registradas à mão a partir dos prints baixados por Telethon com cópia da sessão em /tmp/s; resto ignorado). Oca manda "2u ate 2.05" / "stake 1u @2.10" logo depois da call = limite/alternativa, não tip. Novos: stat SB (roubos+tocos), cartoes_1x2 com_empate (dupla chance de cartões), leitor Cloudbet "O 3.5 1.89 | Fulano Total Assists", formato Chimpa Sniper "PASSOU O FILTRO" (tópico 7401 descoberto sozinho; usuário ainda não disse se conta). ATENÇÃO: atualizar_servidor com "echo s" sobe mesmo com leitura piorada: rodar --sim antes quando mexer em leitor.
- Chimpa Sniper (tópico 7401) CONTA como tipster (usuário 04/11: filtro de apostas do Lucxs) e recebe aviso de odd maior na Cloudbet (cupula.ler_sniper).
- Múltipla com jogos em dias diferentes (usuário 04/11): conta no dia do ÚLTIMO jogo; se deu red antes, no dia do red (painel_cupula._dia).
- 04/11: bilhete.py lê a tip pelo LINK (CopaWin copawnbr.com/b/ = __SHARED_SLIP__; Cloudbet shared/sports/bets = __NEXT_DATA__ positionData + cloudbet._evento p/ times), só com 1 link e 1 unidade na msg; senão OCR. Stake = Cloudflare (não forçar). 99play (Altenar biahosted Storage/GetValue) BLOQUEIA o servidor pelo Cloudflare (testado com permissão do usuário 04/11) — fica no OCR, não forçar. Rotina diária criada: tarefa agendada cupula-rotina-diaria, 08:00, modo Auto (roteiro em testes/rotina_diaria.md). Arquivo .py novo tem que entrar em ARQS do atualizar_servidor.sh.
- 05/11 (rotina): tip montada à mão PRECISA de "status": "aberta" (sem ele privado._motivo_pendente dá KeyError). 99play simples de NBA/vôlei às vezes sai com esporte "soccer"/"tennis" (6858, 6862, 7042, 6864) e Stake de 1º quarto com 2 jogadores virou "Phoenix Suns – Pontos" (7608): corrigido à mão, leitor ainda não. "JJ" (Lemos) = Jalen Johnson. Alternativas "🔁" do Lucxs aparecem nas não lidas mesmo já anexadas: conferir e ignorar.
- MMA "X by TKO/KO, DQ or Decision" (dupla chance de método, Betonline) o bot não tem: leu como vencedor do adversário (Oca 6961); ficou "Vencedor: Degli" — se ele vencer por finalização é red.
- 05/11 (usuário): CR7 VIP saiu do grupo — as 9 tips dele foram apagadas (cópia em /opt/cupula/backups/removidas_0511_cr7_7288.json). Oca "alt cloudbet ..." = AVISO, não tip (7288 apagada). MMA "metodo" agora aceita lista (["KO/TKO","DQ","decisão"] = dupla chance de método; ESPN também detecta DQ). _varias_cloudbet aceita odd sem ponto "213" = 2.13 (2%:8153 Curry). Deploy feito pelo ./atualizar.sh do servidor (~/cupula-dev é a fonte principal).
- 05/11: aposta repetida agora também pega tip AINDA ABERTA de outro tipster mandada até 7 dias antes (resultados._na_janela_repetida) — 2%:8160#2 Mark Andrews era repetida do Oca 6316 de 03/11 (NFL) e passou batido pela janela de 24 h. Usuário cobra: conferir repetida sempre ao registrar à mão.
- 05/11 melhorias (pedido "faça tudo"): legenda com 2+ unidades e print com 1 aposta lida -> não registra, vai p/ não lidas (_varias_cloudbet); jogo não achado no esporte lido -> procura nos outros esportes do 365 e corrige se achar em UM só (vincular, _esporte_certo); pendência "tip sem odd/unidade" no AUTOMAÇÃO (privado._motivo_pendente, 30 min–2 dias); faltas de jogador NBA = stat "PF" (ESPN), só com esporte basquete. Link pulse da Cloudbet (cldbt.cloud/go/pulse) redireciona por gtly.io: acesso bloqueado pela proteção — NÃO tentar, fica o OCR.
- Painel 05/11: "Lucro de hoje" junta green/red; ícones do topo com nome no celular; botão Filtros na linha dos filtros rápidos; celular com 5 abas (Calendário/Simulador/Casas no "☰ Mais").
- 05/11 (usuário cobrou: "sem jogo na tip, procure pelo jogador"): _time_do_jogador aceita nome escrito errado — busca ESPN pelo sobrenome e pelo 1º nome, mesma inicial, UM jogador da liga (Oca "Yaxel Lendeberg" = Lendeborg/GSW, "Coilin Gillespie" = Collin/PHX) e corrige tip["jogador"]. Múltipla de props sem jogo: vincular acha o jogo de cada perna pelo jogador (8231#M).
- 05/11: Oca "MÚLTIPLA de N jogos" com "1️⃣ Bet Builder" (cabeçalho) e seleção sem jogo (= jogo da parte de cima) agora lida (8167). Mercados em inglês "Assists + Rebounds"/"Points, Rebounds & Assists" = RA/PRA (antes virava só REB). 1win simples com cartão repetido no OCR ("AFC Aja" + x) virava "múltipla de 2 jogos": _multipla_1win junta jogo com nomes ≥0.9 e mesmo mercado (8234). Oca "link pulse + print GabrielProps" sem jogador/unidade e "ate 1.94 pode ir 2,5u" = ignorar.
- 05/11: Oca "🥊 MÚLTIPLA (mesmo jogo)" + "A - B" + "• seleção" = UMA combo (odd do bilhete); MMA: "X por KO" (método), "Menos de 2.5" (rounds), "X e 2" = tipo vence_round (vence E acaba no round N). Combo de luta antes caía em _resultado_luta ("não reconhecido"): agora vai p/ _resultado_combo. _limpa_time tira "xX" (X de fechar da 1win lido duplo): "KAA Gent xX" fazia cartões DO TIME virarem do jogo.
- Lentidão (usuário reclamou 05/11): VM micro com ~77% de CPU "steal" + cada deploy roda a regressão 2x (--sim e de verdade, ~3-4 min cada). Agrupar correções num deploy só.
- REGRA DO USUÁRIO (05/11): "opte preferencialmente pelo PRINT". registrar: na 2ª passada (com OCR), se a leitura com o print dá outro mercado/time/linha/lado/jogador (mesmo jogador), a tip aberta e sem resultado postado é REFEITA pelo print (log "refeita pelo print"); nunca troca prop de jogador por total; não repete aviso de repetida. entender: bilhete Cloudbet do mesmo jogador/mercado com outra linha/lado/odd -> vale o bilhete. Múltipla "de N jogos" com perna "X total, Acima De 1.5" sem mercado: espera o print e usa o mercado dele ("Cartões amarelos. X total" — Oca 8233 era cartões, não gols).
- 05/11: 1win "Chance dupla. Cartões amarelos, Empate Ou Juventus" = cartoes_1x2 com_empate (_um_x_dois). Trava: linha de cartões > 12 (jogo) / 6 (time) ou escanteios > 25/12.5 = OCR grudou a odd ("Acima 18, | ODD 1.80 | De 1.5", Lemos 8322) -> vale a linha do texto, ou "De x.5" do print, ou não registra.

- Reserva (06/11): prop de jogador de FUTEBOL com jogador que COMEÇOU NO BANCO (ESPN starter=false) não decide sozinho: vai para "conferir" (BC.Game devolve; cada casa tem regra). Lemos 8478 Erick Pulga virou devolvida. Escada "Fulano 2+ X 2u Fulano 3+ X 1u" = uma tip por linha (msg, #2, #3), odd de cada linha no print.

- Chimpa Sniper (06/11): só mensagem que começa com "🎯 PASSOU O FILTRO" é tip. O bot dele EDITA a mesma mensagem para "✅ GREEN +2.66u — ..." depois do jogo (o 👾 fica nela).
- 06/11 (rotina): MMA "X por finalização" caía no filtro de estatística de futebol ("finaliza") e não registrava -> corrigido (sem_metodo). "X vence por KO/TKO/DQ no round N" = vence_round com metodo (lista); _resultado exige round E método (_metodo_espn agora procura também no dia de tip["inicio"]). Lutas do Oca com "Fecha 07/11" ficam sem horário: usar privado.adiar_jogo(chave, 7, 11). 2% "1st set - handicap de pontos" de vôlei saiu com esporte "tennis" ("Cv Haris" = Tenerife La Laguna (F)). Lucxs reposta a mesma tip com outra casa (msg nova, 2-3 min depois) = não lida repetida: ignorar.
- 06/11: OUTRA sessão do Claude (no PC) deployou resultados.py às 09:32 sem passar pelo ~/cupula-dev; o dev do servidor ficou atrás e minha correção sumiu de lá. Antes de deployar, comparar md5 de /opt, ~/cupula-dev e PC; sincronizar o dev depois.
- 07/11 (rotina): Shuffle "Cantos 1x2" = escanteios_1x2 (o leitor só conhece "escanteios"; Oca 8881 registrada à mão). "Tentativas de Invasão" (Stake NFL) = tentativas de corrida (ESPN "CAR"), o bot NÃO confere: a múltipla 8911#M lia como "Total Under 17.5" do jogo (red errado garantido) -> pernas trocadas por jogador stat "CAR" (fica pendente p/ o usuário). Jardas de passe (Herbert, Envios 9011) também não existem. 2% vôlei de Israel/handebol feminino saem como esporte "tennis"/sem time -> corrigir esporte e times à mão. Mensagens "📍 2% - Alts" com media=True sem imagem são só prévia de link (download_media = None): não são print. ~/cupula-dev estava ATRÁS do /opt (deploy do PC 06/11 23:14): não deployar pelo servidor sem sincronizar.
- REGRA DO USUÁRIO (07/11): toda aposta da CAMPEONBET (Envios, "Golden Boost", link campeonbet.io shareCode) tem limite máximo R$30 -> unidades = 30 / UNIDADE_BRL (0,6u com R$50), mesmo sem valor no print. O leitor ainda NÃO lê o print da Campeonbet (registradas à mão 9407/9408/9409 como combo do mesmo jogo).
- 08/11 (rotina): leitor novo `_bilhete_campeonbet` (chamado no registrar antes do entender): print "— A vs. B ABERTO | e 1x2 2.42 » 2.80 | Time | ... GOLDEN BOOST | A vs. B 08/11 • 11:30 | Cotações totais" = combo do mesmo jogo, odd do bilhete, "Marcador - Fulano (XXX) | Qualq. Altura" = gol do jogador; unidades = min(valor do print, R$30)/UNIDADE_BRL (R$15 = 0,3u). "1x2 | Chelsea" pelo entender virava o 1º time (Sunderland) — 1x2 agora lido direto. 11 bilhetes de hoje registrados à mão (10417-10435) e 10424 consertada (lida como só escanteios, inicio = hora da APOSTA 00:38).
- 08/11: Oca "3 INDIVIDUAIS + MÚLTIPLA" de NBA com linhas só no print Cloudbet ("O 4.5 @ 2.25") de novo virou só #M com pernas "Total" sem linha (9433) — feito à mão. Print de aposta JÁ GANHA ("GANHOU — Fulano finalizou 4 vezes", Lemos 10141 "pecado n validar") não é tip: descartada. "3U" maiúsculo na legenda da CopaWin pelo link ficou sem unidade (9890).
- 09/11 (rotina): Oca "➕ Entrada a mais na CALL #384 ... CALL #385" — resultados._call pega o 1º "CALL #" (384) e a call original lida depois pela varredura virou "cópia" (10850 sumiu e subiu a odd da 10855 p/ 2.14). Corrigido à mão; o leitor ainda não (trocar _call para o ÚLTIMO "CALL #n"). Lemos com print pulse "Acima de 1.5 @ 2.60" fica sem odd e com apelido ("Tez" = Tez Johnson) no jogo errado: odd/jogador corrigidos olhando o print. SolciaNBA (tópico 10897) é tipster: "Daily Recap" dele não é tip (11585 apagada); Polymarket "Yes · Fulano: Points O/U 9.5" = Over.
- 10/11 (rotina): NFL prop "Under 0.5" com jogador fora do box score — procurar o nome no play-by-play da ESPN (summary): Tai Felton aparecia em punt ("downed by MIN-T.Felton") = jogou com 0 rec = GREEN; sem menção nenhuma (Skyler Bell, Odell) = deixar p/ usuário. Futamina (2% 11774, tênis "Handicap da partida (Games) +4.5") saiu como esporte esports e handicap −9 — corrigido à mão, leitor não. SolciaNBA "Daily Recap" (11585) apareceu de novo no painel apesar de apagada em 09/11: apagada de novo; se voltar, o leitor está re-registrando. Pinnacle "YOUR OPEN BETS | Time +1.5 Asian Handicap, 1u at 1.72" (Envios) virava odd 2.26 (Moneyline) sem unidade.
- 11/11 (rotina): Futamina (2%) — o link "futamina.com/esportes" cai no filtro de e-sports (de propósito, até ter leitor próprio: o leitor geral erra o bilhete, ex. "Minden handicap - +1.5" lido −10); "Simples - 10/11, 12:08" é a hora da APOSTA (já tirada do início). Corrigir à mão esporte/times/mercado. Shuffle "Mais De 25 | Total Sets" = 2.5 (leitor corrigido; 12110 RED errado virou GREEN). Kalshi combo cortado "double do..." e legenda "• Fulano 10+ assists • Fulano duplo-duplo" agora lidos; "Daily Recap"/"P/L:" (SolciaNBA) não é tip.
- 12/11 (rotina): Lucxs "👌 Randle, Julius — Rebotes" (nome invertido) ficava aberta (box score não achava) -> _entender desinverte; Kalshi "MÚLTIPLA (mesmo jogo) GS Warriors contra HOU Rockets" agora separa por "contra". Envios: número solto na legenda ("2.87 - vale 4% sem half") NÃO é a odd — vale a do print/bilhete. E-sports "duelo de abates" registrado como vencedor do mapa com o texto no time (vai p/ pendência). Outra sessão do PC deployou durante a rotina e gravou .ultima_atualizacao.md5 com o meu arquivo -> "conflito" falso no atualizar_servidor (servidor = base antiga): conferir o diff de .servidor_conflito/ antes de usar --forcar.

- Cartões com vermelho: 99play conta vermelho = 2 cartões (12/11 Lemos 13180 Tchéquia 1 vermelho x Espanha 2 amarelos = 2x2 → red). O bot só liquida 1x2 de cartões se amarelos-só, vermelho=1 e vermelho=2 derem o mesmo resultado; senão "conferir".
- 13/11 (rotina): Envios manda print do RASTREADOR DE ODDS ("Best preferred X at Casa (+12% vs fair)", "PRICES BY BOOK", "MOVEMENTS | FAIR PRICE MAX BET") antes/junto da tip — virava tip lixo (13330 "59% de ev" = 59u!). Filtro no registrar (só sem "Nu" na legenda); a tip real é a mensagem seguinte (Futamina). Registro à mão: r.registrar(..., tip_pronta=dict) com r._avisar_repetida = no-op (jogo já passou) — script /tmp/s/reg1311.py serve de modelo. Futamina "Money linha 1" (hóquei) é ambíguo: perguntar. ~/cupula-dev do servidor segue ATRÁS do /opt (deploy feito pelo PC).

- E-SPORTS (13/11/2026): bo3.gg (api.bo3.gg, aberta; HLTV dá 403 no servidor). _resultado_bo3 em resultados.py: vencedor (série/mapa N), handicap (mapas; rounds com mapa), total. Busca por disciplina (1 CS2, 3 LoL, 4 Dota, 2 Valorant, 7 R6, 8 MLBB). LoL não tem placar por mapa. Pendência de e-sports no privado só após 8 h.

- TÊNIS handicap: "Handicap da partida (games)" (Futamina) = handicap_games; e no _resultado, tênis com |handicap| > 2.5 vira handicap_games (13/11: 2% 13290/13295/13300 saíram red pelos SETS).

- TÊNIS (13/11): set único cai no Flashscore se o 365 não tiver (_set_fs); nomes "Ma Y." = "Yexin Ma" (_abrev_tenis/_bate_abrev em _nota_times e _nota_nome); vínculo fs procura também dia+1/-1 (jogo adiado). Futamina total 45-70 sem esporte (jogo inteiro) = handebol.
- 14/11 (rotina): Kalshi corta "double d..." -> _pernas_combo aceita (deployado). Oca "dupla @X vale Yu pra quem tá limitado" depois de "2 INDIVIDUAIS" = alternativa, ignorar. Mensagem curta de casa alternativa ("tem girocerto tb" + print, Lemos 14077) virava tip lixo "E SF Se – Pontos Under 13" — apagada; print do RASTREADOR sem legenda (Lemos 13706 "+13.21%") lia a % como linha/odd. Futamina "Empate devolve aposta: Time" = dnb (2% 13818 lia "Empate"); leitor ainda não. Oca e Envios mandaram o MESMO bilhete @64 (13731/13936).

**14/11/2026:**
- Link do jogo no SolciaNBA (pedido do usuário: ele nunca manda o link): `cupula.responder_link_depois` → responde a tip
  no tópico (pela conta) com o link do jogo na casa da tip — Cloudbet (achar), Kalshi (API pública KXNBAGAME,
  URL kalshi.com/markets/kxnbagame/professional-basketball-game/<ticker>), Polymarket (gamma public-search, slug
  nba-<fora>-<casa>-<data ET>). Tópicos em `cupula.LINK_TOPICOS`; já feitas em cupula_links.json.
- "Cloud / 1.5u" = Cloudbet (CASAS["cloud"]). Odd do print: valores em dinheiro (R$ 18,33) são ignorados.
- Edição de post de resultado por script: `cupula._api("editMessageText", ..., parse_mode="HTML")` (sem isso os <b> aparecem).
- 15/11 (rotina, rodou às 21:40): Futamina "APOSTA FEITA! | Simples/Múltipla ... | 8 Reed Sheppard - HOU Rockets 300) | Reb.-Ast (incluindo Prorrogação) | HOU x WAS" = prop de jogador N+ (Over N-0.5); leitor ensinado em _bilhete_futamina (8 tips do Lemos). Stake do 2% "Abaixo 2.5 Chutes | Jogador | times da NHL" (link só betId) saía FUTEBOL/SH e nunca liquidava: _esporte agora reconhece times da NHL e SH no hóquei vira SOG (9 tips corrigidas). Código só no PC (não subi: outra sessão tinha cupula.py/aguas.py pela metade). Registro em lote: setar r.vincular = no-op e r.ARQ (senão leva ~4 min por tip e o serviço fica parado demais). "Super Odds" na OCR da 99play faz o registrar descartar como promoção (Mbappé Lemos 14944 registrado à mão).
- 16/11 (rotina): servidor trocou para a A1 163.176.75.30 NO MEIO da rotina (outra sessão; serviço antigo renomeado "cupula.service.MAQUINA-NOVA-..."): se `systemctl start cupula` der "unit not found" no 150.230, NÃO religar — trabalhar na máquina nova. A outra sessão também guardou/devolveu os arquivos do PC durante o deploy (subiu a versão velha): depois de subir, conferir md5 de /opt com o PC. Hóquei pela lista de times: só NOME COMPLETO (Flames/Flyers/Sharks/Bruins/Hurricanes/Islanders também são basquete/universidade). Kalshi: odd = 1/(% chance); ticker "-100" = 100+ (OCR leu 166+/108+). MMA "round 3 5:00" = decisão (ESPN details "Unofficial Winner Decision") → "por finalização"/"vence no round 1" = red. Print do Lemos sem legenda igual a tip já registrada = repetido, ignorar.

**NFL (16/11/2026):** novos mercados de jogador — ANY_TD ("1+ - Touchdowns" = TD correndo+recebendo), INT
(interceptações lançadas), FGM (field goals), "jardas POR corridas" = RUSH_YDS; "Futebol Americano"/touchdown/jardas =
esporte football (antes caía em futebol!). Jogador no box score em QUALQUER tabela mas sem a estatística = 0
(`_zero_se_jogou_nfl`; Roschon Johnson 0 jardas, só times especiais). Oca 11237 (red→green), 14495 e 14502 tinham sido
liquidadas pelo placar do jogo (tipo "total"): corrigidas. Mercados de TIME do Águas na NFL/college ("Vencedor 1ª
parte", "Handicap") ainda não são lidos direito.

**Dupla do Lemos (16/11/2026, pedido do usuário):** texto "Fulano +4.5 Rebotes e Beltrano +1.5 Cestas de 3 / 2u na Dupla /
link / X individual vale ..." + print do parlay da Cloudbet ("O 4.5 @ 2.20 | Sobrenome, Nome - Total De ..."). Vale SÓ a
dupla: combo de 2 pernas (nome/mercado do print, lado/linha conferidos com o texto), odd = PRODUTO das odds do print
(confere com a odd da dupla no print; a Cloudbet corta a 3ª casa), unidade = "Xu na Dupla". `resultados._dupla_lemos`;
na 1ª passada (só texto) não registra nada. Mensagens "individual vale" ficam fora.
18/11: 8 duplas de 16-17/11 tinham ficado de fora e 3 sem "na Dupla" viraram simples do 1º jogador (achado ao bater a
planilha SharkTrack do usuário). Agora: dupla também sem "na Dupla" (Lemos, texto "X ±n ... e Y ±n" + print de parlay),
tenta 1º leitor, 2º leitor e os dois; odd confirmada pelo produto OU por "Para ganhar/Aposta" ($179.40/$50); formato
"Total De X De Fulano"; "2 Seleções @ 5.04" sem odd por seleção (vale a do bilhete). Matt Hibner U0.5 rec (Lemos:15754,
16/11) ficou aberta: não aparece no box da ESPN (sem saber se jogou) — perguntado ao usuário.

**2º leitor de prints (16/11):** `leitor2.py` (RapidOCR, venv: rapidocr_onnxruntime + opencv-python-headless; cache
"<print>.alt.txt"). Confere linha/odd das tips de print (corrige sozinho só quando os dois leitores viram o número; senão
avisa no privado) e tenta registrar não lidas só no caso seguro (simples de jogador, nome igual nos dois leitores, linha/
odd/lado confirmados). Teste em 863 prints: 7 correções de odd, todas certas (ex.: Brazile @4.73 -> @2.18).

**Melhorias da máquina nova (16/11/2026):** conferência de resultados em PARALELO (`conferir` busca `_resultado` em 8
linhas ao mesmo tempo; grava uma por vez em `_aplicar_conferencia`, que pula tip mudada no meio). Vigia: tip parada >5 min
no processamento -> aviso no privado (`cupula._em_andamento`/`vigiar_tips_travadas`); download de print com limite de 90 s e
2 tentativas (`_baixar`); reinício pelo vigia avisa no privado ao religar (`reinicio_motivo.txt`). CLV: `capturar_fechamento`
(thread _rever, a cada min, nos 15 min antes do jogo) guarda `odd_fechamento` na oferta da Cloudbet; painel mostra "fech. @x"
na tip e CLV médio + "% acima" no card do tipster (campo `cbf`). Backup diário já existia (zip 04h, 30 dias, cópia no privado).

**Oca e Águas (16/11/2026):** Oca "N INDIVIDUAIS" = só as simples (cada uma com sua u/odd); "MÚLTIPLA/DUPLA/TRIPLA de X
jogos" = UMA combo com todas as seleções (odd/u do 💰). Linhas sem lado na legenda vêm do print: usa a leitura do 2º leitor
(`_leitura_alt`) quando ela acha mais linhas (Tesseract "U05@191"); jogo "A v B" aceito; "2.5 ou menos" e "Bey, Saddiq"
normalizados (`_ou_mais_menos`); múltipla só grava com TODAS as pernas com linha. Novo mercado NBA: TOV (perdas de bola,
ESPN "TO"). Águas lido direto do CANAL -1002455542600 (`aguas.CANAL_ID`), guarda SÓ props de jogador de NBA/NFL/NHL pela
linha do esporte do post (Basquete/Futebol Americano/Hóquei no Gelo).

**2% (16/11):** legenda "3.00% / 2.00% / 1.75% / 0.25% - @9.29" = 3 simples + a múltipla delas (o "% - @odd" sem a palavra
tripla/múltipla agora conta como múltipla em `_varias_cloudbet`); time "PHI 76ers" (começa com número) aceito no jogo.
Repetida/sobrecarga (aguas.py) agora olha CADA PERNA de dupla/múltipla (`pernas_de`), nos dois sentidos.
Avisos (pedido 16/11): ⚖️ "Sobrecarga" só quando os MERCADOS são diferentes e se somam (AST x RA, PTS x PRA); mesmo mercado,
mesmo lado, outra linha (Gadsden U20.5 x U16.5 jardas) = aviso separado "⚠️ mesmo mercado, outra linha"; 🔁 = mesma aposta.
2% tela "2 Confrontos" da Cloudbet (16/11): "U3.5 @ 1.98"/"U3.5 O 1.98" e "Total de X de Sobrenome, Nome" normalizados em
`_varias_cloudbet`. Ainda NÃO lidos sozinhos (registrados à mão em 16/11 com tip_pronta): Andershow Futamina hóquei "1º
período 1 - Mais de 1.5" / handebol "Linhas do jogo Total - Menos de 67.5", 1win KHL "Totais, Abaixo De 5.0" (faltam os
times), Shuffle tênis sem a odd no OCR, 99play tênis "Handicap de jogos Lukas Neumayer (+3,5)".

**Andershow (2%) — 16/11/2026, lidos sozinhos agora:** Futamina cupom com rótulo novo ("1º período 1 · Mais de 1.5:
Total 1" = total do 1º período; "Linhas do jogo Total · Menos de X: <time> total" = total do jogo) como 2ª tentativa
(`_bilhete_futamina` -> `_bilhete_futamina_1`), sujeira antes do nome do time ("[x]", "4 ") limpa, seleções repetidas
pelo OCR juntadas; 1win: prefere o trecho "esporte • país • liga" para achar os times; odd que só o 2º leitor vê (Shuffle);
times da Shuffle pelo link (`_jogo_do_link`); 99play tênis "Handicap de jogos | Fulano (+3,5)". Ainda NÃO: Futamina
"Linhas do jogo 1: Money linha 1", handicap asiático sem adversário no print, aposta AO VIVO com placar.
**Avisos no Lucxs:** o tópico 54 não existe mais -> `cupula._api` reenvia sem message_thread_id quando dá "thread not
found" (a resposta cai no tópico da tip). TODO aviso no Lucxs falhava antes disso.

**16/11 noite:** link da Stake no SolciaNBA (`cupula._link_stake`): montado SEM acessar a Stake —
"stake.com/pt/sports/<basketball/usa/nba|ice-hockey/usa/nhl|american-football/usa/nfl>/<início em ms>-<casa>-<visitante>"
pelo jogo da ESPN (44 de 46 links reais do Lucxs iguais). BUG antigo corrigido: `_esporte` achava "gol" em "GOLDEN State"
e lia props do Warriors como futebol/total de gols (Solcia 15845 Draymond virou total Under 6.5) -> agora `\bgols?\b`.
Stake "Acima 0.5 Duplo-Duplo" = DD Over 1.5 (DD conta estatísticas com 10+).

- 18/11: Lemos manda múltipla SÓ com print ("Quádrupla @16.6 0,25u ... Individuais já postadas"): vale só a múltipla, pernas do print (`_multipla_lemos`/`_sels_parlay`), odd = a do texto (usuário). Antes virava simples do 1º jogador com a linha de outro.
- 19/11: Oca formato "CALL #"/"INDIVIDUAIS #"/"ESCADA #": `_oca_call` (legenda = jogador/mercado/odd/u; print = lado/linha pela odd + sobrenome, 2 leitores) entra só quando o leitor de sempre não dá jogador ou o post tem 2+ apostas. Usuário mandou ignorar as não lidas sem print claro (duplas Cloudbet só com "Under 0.5, Over 2.5", e-sports, GTA, 1º escanteio).

- 21/11: Velvetspin conta cartão VERMELHO como 2 cartões no handicap de cartões (Lemos 17776 Hoffenheim -1: 2A+1V x 2A = green, casa pagou). Implementado só para handicap_cartoes da Velvetspin (365scores).
- 21/11: CopaWin usa também wncopa.com/b/<código> (bilhete lido pelo copawnbr.com). Leitor do link: "Total de Gols/Cartões — Time" = do TIME; "Resultado com Handicap (3 vias)" = europeu. Tip editada ainda não registrada é relida (cupula.tip_editada). Envios às vezes cola o link de OUTRA tip (17858): na dúvida vale o print.
- 22/11: Betazo (betazo44.com, casa "Betazo"): o bilhete mostra só "Nome 1.5" — é SEMPRE Over (usuário). Leitor `_bilhete_betazo`; "Player Fouls" no futebol = FC. Osasuna x Málaga 22/11 cartões: casa NÃO conta 2º amarelo do vermelho (red certo, não mexer).
- 23/11: 1º tempo de basquete universitário (NCAA, 2 tempos) = 1ª parte no Flashscore (antes somava Q1+Q2 = jogo todo). Data de print lida errado ("19/71") derrubava a leitura da 99play: agora ignora. testes/nao_lidas.py não para mais numa leitura que quebra.
- BingoEmCasa, GOLS do jogador, começou no banco: o regulamento 1.19 diz ANULADA, mas a casa PAGOU Dembélé (reserva, marcou) e deu RED no Raphinha (reserva, não marcou) em 25/11: vale como entrou; a 99play também deu red no Raphinha. Segue perguntando.

- Rebaixamento na liga (30/11, 1win "para ser despromovido, <time> - Yes"): tipo `rebaixamento` (time, sim, liga ESPN bra.1/bra.2/eng.1/esp.1/ita.1, caem). Liquida pela tabela da ESPN (apis/v2/.../standings) no fim ou quando matematicamente decidido; vinculo.inicio = data do print. Track: leitura feita à mão (aposta 6210); o leitor do Track (Claude) ainda não gera esse tipo.
- 30/11: Golden Boost da Campeonbet formato C ("GOLDEN BOOST | A vs. B 2.30 » 3.00 | 1x2 | Time | Total | Mais de 2.5 | Ganha") lia só a última perna — `_golden_boost_c`. Reconferidas 9 tips TP Props (22575-22628, 23125): 22598 e 22613 eram GREEN e viraram RED (mensagens editadas).
- 01/12: TP Props lido pela LEGENDA (`_tp_props`: "Filtro de Apostas A x B Futebol <aposta> N% @odd Limite X casa"; ML/gols/cantos/ambas com "+" = combo) e "Limite X" = aposta máxima em R$ (unidades = min(%, X/50), regra de 02/11). Corrigidas 16 tips (Bayern 10u->1.2u; 22572/22600 gols+cantos e 23126 besiktas ml+ambas viraram RED; 23151 Shai), mensagens editadas. 22610 (Como x Juve 2.5 gols + 9.5 cantos) ficou como estava: escanteios não achados.
- 02/12: link `br365.io` (e `futamina`, `campeonbet`) entrou em CASAS (Lemos ficava "falta a casa"). BR365 "ODDS TURBINADAS | Primeiro gol | Time" + legenda "X primeiro gol" = `primeiro_gol` (o "+15% APOSTA AUMENTADA" virava "Gols Over 15"), em `entender`. "Nu ou limite X" / "ou X reais" / "limite 20 dólares ou 111 reais" = aposta máx em R$ para QUALQUER tipster (antes só funcionava em alguns leitores; "dólares" com acento escapava). Corrigidas 60 tips (Lemos desde 01/11 com o limite; 22633 Barça odd 15.0 -> 1.50), mensagens editadas. Backup backups/tips_antes_lemosfix_0212.json.
- 02/12: CopaWin "TOTAL DE CARTÕES — LIVERPOOL 1.91 | Menos 1.5" com OCR quebrado ("MANCHESTER || CITY") virava cartões do JOGO no Track (6606 cac fut, 6564 Peixe): reserva em `entender` pega o time do cabeçalho "CARTÕES/ESCANTEIOS — TIME". Apostas do Track corrigidas à mão (backup backups/track_antes_cartoes_0212.json). Ao gravar o track com sudo, devolver o dono (chown ubuntu).
- 02/12: múltipla "COMBO BOOST" da betfury (Betby) lida como simples errada — Envios 23469 "Real Sociedad vs Real Madrid | 1x2 Real Madrid | ... | FC Barcelona vs Atletico Madrid | 1x2 FC Barcelona" virou "Vencedor: Real Sociedad" @1.08 (o 1.08 é só "Prebuilt X1.08" da promo; a odd real é "Cotação À 2.116"). Novo bloco no `registrar`: com 2+ pernas "<A> vs <B> | 1x2 <seleção>" e "Cotação À N", lê a múltipla certa (vencedor de cada jogo) ou deixa nas não lidas — nunca registra simples. "betfury" entrou em CASAS.

- **03/12 CopaWin múltipla layout novo (wncopa.com):** "9 SELEÇÕES COMBINADAS 89.82 | o Time 1.53 | Resultado Final
  (90 min) · A vs B" (o 2º time às vezes quebra de linha, até "Bragantino vs | Fluminense") -> `_multipla_copawin_v3`.
  Só aceita se a contagem bater com o "N SELEÇÕES". Antes virava "Total de gols Over 18" por causa do rodapé
  "+18 · Jogue com responsabilidade": esse rodapé agora é apagado do OCR no início do `entender` (Envios 23292 corrigida).

## 03/12/2026 — CPU, trava de plausibilidade e revisão
- **Backoff de rede** (`_get_rede`): host que responde 403/429 fica em pausa (10 min; 60 s para 365scores/429). A ESPN dá 403 para o IP do servidor e o bot martelava ela (82% da CPU). CPU do bot caiu de 360% para 66%.
- **Trava de plausibilidade** (`_linha_impossivel`, `LINHAS_POSSIVEIS`): linha fora da faixa possível do esporte (ex.: total de gols 18), odd > 200 em simples ou odd de múltipla que não bate com o produto das pernas → não registra, vai para não lidas.
- Auditoria achou 16 leituras impossíveis; 9 já liquidadas. Corrigidas à mão (nota `corrigida_a_mao`, resultados reais da ESPN pelo PC): Oca 15058 (green→red), 19566 (red→green), 21069 (green→red), 22146 (red→green); 18958 e 22147 estavam certas no resultado. 3740 e 2% 6869 (handebol) certas. Envios 13027 (Colts x Dolphins 15/11, "BEST OVER 2.25") ficou para o Erik dizer qual era a aposta.
- 06/12 (Envios 27153, LuckVolt "Total de gols do Anaheim Ducks - 3º período"): período do HÓQUEI = campo `quarto` (1-3)
  com esporte hockey; liquida pelo placar de cada parte do Flashscore (mesmo caminho do quarto do basquete). Vale no
  leitor da LuckVolt (`_gols_time_luckvolt`), no Claude das não lidas e no Track print (`autolidas._valida`).
- 07/12: UNIDADE = R$100 (Erik: "1u = 100 agora"; cupula.UNIDADE_BRL). "vale 1.5u, mas só passa 100 reais" = 1u (frase
  "só passa/aceita X reais" é limite). Superodd do AutoTracker: aposta = limite R$50 = 0,5u (autotracker.LIMITE_SUPERODD_BRL).
  LuckVolt "Cartões do <Time>"/"Escanteios do <Time>" = cartões/escanteios do time (_gols_time_luckvolt).
- 08/12 (rotina): Stake MMA "X Por KO | Método vencedor | X E 1 | Vencedor e rondas exatas" = vence_round (KO E round 1);
  antes virava só "metodo" (green errado se KO em outro round; Oca 8249/16542 corrigidas na leitura). Na "🥊 MÚLTIPLA
  (mesmo jogo)" a perna "X E 1" (E maiúsculo) não casava e a tip ficava nas não lidas. Teste: script de registro NÃO pode
  ficar na mesma pasta de uma cópia de teste do resultados.py (o Python importa a da pasta do script).
- 10/12 (rotina): mercado "<Time> para qualificar / classifica / Para se qualificar" (mata-mata, ex. Copa Intercontinental Palmeiras x Toluca) = tipo classificar (time): liquida SÓ pelo 365scores, campo isQualified de cada time (conta prorrogação/pênaltis/agregado); sem a marca = conferir. Lido por autolidas (TIPOS/INSTRUCOES), autotracker (superodd/Track) e resultados (_resultado365). Ao registrar com tip_pronta, ponha texto= na tip: sem o texto o "CALL #" do Padovan some e as calls dele viram cópia da 1ª.
- 10/12 (dono bravo: "NAO PODE ERRAR mais leitura da 1win"): 1win "Cartões amarelos. <Time> total, Acima De X" = do TIME. O OCR
  enfia a odd do botão no meio ("Cartoes amarelos. Bayer 04 Leverkusen 225. | ODD_BOTAO 2.25 | total, Acima De 1.5") e a 1ª
  menção a cartões costuma ser a legenda do Lemos ("Leverkusen +1.5 Cards" = do time). Reserva em `entender`: todas as menções,
  só com "total," logo depois E a mesma linha da tip (o print pode ter 2 apostas: 17564 jogo 4.5 x La Coruña 2.5).
  Corrigidas: Lemos 29794 (aberta) e 25222 (green -> red, United levou 1 cartão).
- 10/12 (dono: "como pode voce errar isso?", Lemos 29860): formato Bllatz "🏠 Betaro · VelvetSpin / Juventus Vencedor do encontro /
  @2" — seleção ANTES de "Vencedor do encontro"; "Betaro" entrou em CASAS (pegava a VelvetSpin); conferência ganhos÷aposta
  pega o valor DEPOIS de "Ganhos potenciais" (o "R$ 50,00 | Ganhos" era a aposta -> odd 50). Mesmo dia, achados pela 2ª
  leitura (divergências que ficaram paradas): "Atalanta - Total de Gols" / "1º tempo - Real Sociedad total" = do TIME;
  Stake "1º tempo - Benfica escanteios exatos | 4+" = do time; Lemos "+9.0 Cantos" = Over (sinal da legenda = lado);
  Padovan 1win múltipla de 2 jogos (29726). Texto guardado no banco perde as quebras de linha: na regressão o Bllatz fica
  sem times (lê "Riga" como jogador), na hora do registro não.

## ESPN bloqueada -> props de basquete pelo 365scores (10/12)
- Desde ~02/12 a ESPN (site.api.espn.com) dá 403 para o servidor quase o dia todo (a cada 10 min tenta e leva 403).
  NÃO contornar (sem trocar User-Agent etc.). O cdn.nba.com também dá 403.
- Props de basquete ficavam "nao_encontrada" (376 de 01/12 a 07/12) e sumiam do ao vivo.
- Agora: `_box365_basquete` monta, da escalação do 365scores (lineups.members[].stats, tipos em `B365`), as estatísticas no
  formato da ESPN e usa `_valor_stat` (combos, DD/TD iguais). `_jogador_365_basquete` liquida (ao vivo com folga de 1,
  fim: não jogou = devolvida) quando a ESPN não acha o jogo; `_situacao_ao_vivo` usa o 365 para o ao vivo.
- Prop de um quarto só (tip["quarto"]) continua só na ESPN.

## MyStake (11/12)
- Casa nova (o dono pega no Caçador; lá são múltiplas de 2+ jogos). A múltipla vira combo e dá red assim que uma perna perde, sem esperar os outros jogos.
- "mystake" está na lista CASAS do resultados.py: antes o link mystake.com era lido como Stake (6 tips do Envios corrigidas).

**Props da NHL (14/12):** a ESPN (site.api.espn.com) bloqueia o IP do servidor com 403 desde 03/12 e as props de hóquei
ficavam abertas/"nao_encontrada". Agora `_jogador_nhl` (API oficial api-web.nhle.com: /v1/score/<dia ET> +
/gamecenter/<id>/boxscore + play-by-play rosterSpots para o nome completo) decide ANTES da ESPN, conferida pelo
`_jogador_365_hoquei` (365scores lineups: tipo 1 gols, 2 assist., 3 pontos, 5 chutes no gol, 8 defesas, 17 bloqueios,
7/11 tempo de gelo; número zero vem OMITIDO = 0 se jogou). Fontes discordam = conferir. As duas bateram 179/179 com as
props já liquidadas pela ESPN. A NHL dá 429 para o User-Agent "python-requests": o dono LIBEROU (14/12) mandar o de
navegador só para nhle.com (em `_get_rede`). Outra ESPN (site.web.api.espn.com) responde, mas não foi liberada.

18/12: props de basquete de ARREMESSOS tentados: FGA (tentativas de arremessos), 3PA (tentativas de 3), 2PA (tentativas
de 2) e 2PM (cestas de 2), contados de "FG" e "3PT" (convertidos-tentados) da ESPN/365scores (2PA = FGA - 3PA). Por
quarto não dá (`_so_do_quarto` põe FG em branco). Antes "Tentativas de arremessos de 2 pontos" virava PONTOS (Envios
40794, Oca 16447#2). Códigos em `autolidas.STATS` e na tabela de regex do resultados, ANTES de 3PM.
- 19/12 (rotina): handebol com legenda "⚽ Futebol" (Padovan/LuckVolt, Linz x Atzgersdorf): futebol simples com total 40-75, total do time 18-40 ou handicap >=5.5 "com prorrogação" vira handball antes da trava de linha impossível; "Total de gols do X com prorrogação Menos de N" (sem dois-pontos) = time_total.
- 19/12: Basketball Monster (fonte reserva NBA) pegava o jogo da VÉSPERA do time (16 tips de Magic x Hawks e Blazers x Hornets liquidadas no início do jogo). Agora só o dia do jogo (vinculo.inicio) e os DOIS times. Para reabrir resultado errado sem msg nova: status aberta + `msg_reaberta` = id da msg antiga (o _postar_fila EDITA essa msg quando liquidar).
- 21/12 (Lemos 45503, Futamina/Giro Certo): "Pontos do jogador + rebotes" era lido só como REB, "Pontos e Assistências" só AST e "Pontos, assistências do jogador + rebotes" (PRA) só PA -> padrões novos em STATS_JOGADOR (lembrar: _norm apaga "+" e ","). "Giro Certo"/"Baixar" não são mais nome de jogador. Tips abertas 45449 e 45503 corrigidas. REDS ERRADOS já publicados, NÃO mexidos (esperando o dono): 29636 Markkanen (24+5=29, linha 20,5), 41281 K. George (18+6=24, linha 20,5), 43923 LaVine (19+4=23, linha 18,5) seriam green; 36061 e 41303 seguem red. Regressão agora usa 2 processos por versão (~3 min).
- 21/12 (Lemos 45662-45673, GiroCerto/Fut365 "marcos"): "20 Dylan Harper | Pontos do jogador — marcos" = 20+ (over 19.5); o número vem antes do nome, sem "+". A data do bilhete ("Simples - 21/12") virava "Under 21": `_linha_lado` ignora data e `_marcos_jogador` lê o formato. A 45663 (20+ @6.94) tinha sumido como cópia da 45662 (15+ @2.77) e trocado a odd dela. Corrigidas antes do jogo; a 45673 (devolvida errada) reaberta com `msg_reaberta`.
- 21/12 (Track 13104): tipo `primeiro_td` (NFL, 1º touchdown do jogo) pelos lances do 365scores (evento 16; playerId = quem marcou, passador em extraPlayers), porque a ESPN bloqueia o servidor. Ao vivo só decide depois do lance seguinte; red só se o jogador está em playersStatistics, senão "conferir".
- Script que grava tips: parar também o `cupula-resultados` (serviço desde 19/12), além de `cupula` e `cupula-track`.
- 23/12: tip de NBA com link da Superbeteiros vem com o rodapé "Como achar: ... Basquete › NBA (ou Hóquei › NHL)": o `_esporte` lia hóquei e a tip nunca liquidava (88 tips de Cobaias/Lucxs desde 16/12, 58 já "nao_encontrada"). O `_esporte` agora ignora esse trecho. Para liquidar tip antiga SEM postar no grupo: gravar `msg_resultado=True` junto com o resultado. Procurar sinal parecido: texto começa com 🏀 e esporte diferente de basketball.
- 25/12 (Padovan All Sports 49018, Jogou "Super Odd: A e B vencem por 3 ou mais gols de diferença? Sim"): resultados._super_odd_margem = múltipla de handicap -(N-0,5) dos dois times, cada um no seu jogo. Só futebol, com "Sim", odd, unidade e casa escritas; o limite em reais da casa vale (R$30 = 0,6u).
- 26/12 (Lemos 50448, legenda "Ausar -14.5 PR", bilhete "Assistências + rebotes ... Menos de 14.5"): sigla errada na legenda, com jogador, lado e linha iguais = vale o mercado do BILHETE (RA). Regra nas INSTRUCOES do autolidas; se a linha, o lado ou o jogador também diferem, continua "duvida".
- 28/12 (br365/Trunfobet "1º tempo - primeiro escanteios: Porto"; 99play "Ambos os tempos mais de 0.5: Sim"): autolidas conhece `primeiro_escanteio` (com periodo 1t; se o 1º do jogo só sai no 2º tempo = conferir) e o tipo novo `gol_cada_tempo` (sim, sem time: gol de qualquer time em cada tempo, Flashscore). No autotracker a leitura está pronta mas falta subir (trava do md5).
- 28/12: Basketball Monster (bmonster._baixar) devolvia o box score da VÉSPERA quando pedido o dia de hoje (a página padrão marca "hoje" mas mostra ontem) -> agora sempre faz POST da data. 28 tips de 23/12 e 25/12 tinham saído "devolvida, não jogou"/green errado: corrigidas pelo banco (R._ler/_gravar; o cupula_tips.json é só exportação) e mensagens editadas (nota_correcao). Em dúvida (fonte 365scores ≠ BM), não mexidas: Padovan 46132, 47158, Lucxs 48137; Track 14483, 15402, 15404.
- 27/12: Futamina/Giro Certo NFL "Corridas do jogador" = corridas TENTADAS (RUSH_ATT); "Jardas corridas do jogador" = RUSH_YDS (`_corridas_futamina`, Lemos 51668). A legenda do admin dizia "MÚLTIPLA", mas o print era SIMPLES: vale o print.
- 28/12: CopaWin "Handicap europeu de cartões": o cartão VERMELHO conta (18 apostas marcadas à mão, todas batem valendo 1 ou 2; só com amarelos 2 davam errado). Empate no handicap = red. Se vermelho 1 e 2 derem resultados diferentes, fica 'conferir'.
