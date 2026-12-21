---
name: liquidacao-automatica-planilha
description: Apostas de print (Cúpula Track) são todas conferidas sozinhas quando possível; mercado desconhecido vai para cupula_mercados_novos.json para o Claude ensinar
metadata:
  type: project
---
Pedido do usuário (27/11/2026): TODAS as pendentes resolvidas automaticamente; mercado que o bot não conhece -> começar a buscar na hora.

- Print sem conferência (`leitura` None): `track_print._mercado_novo` anota em `/opt/cupula/cupula_mercados_novos.json` (mercado, exemplos com seleções) e avisa o usuário no AUTOMAÇÃO (1ª vez de cada mercado). **Ao abrir uma sessão, ler esse arquivo e ensinar os mercados com `resolvido: false`** (fonte + conferência + teste contra as marcadas à mão).
- `leitura_pelo_texto(b)`: releitura pelo texto (Claude, sem imagem); o laço de resultados tenta 1x/dia cada pendente sem leitura (<6 dias, não múltipla de vários jogos). Validado em 27/11: 30 certas, 1 errada (handicap europeu de cartões -> agora bloqueado), 9 sem resposta.
- Mercados ensinados em 27/11: G_CAB/G_FORA/G_PEN (narração keyEvents da ESPN), REC_LONG/RUSH_LONG (coluna LONG da ESPN), quarto no futebol americano (linescores ESPN, também total do time no quarto e no 1º tempo; os 2 times têm que bater), placar_exato, handicap europeu (só de gols).
- Ainda manuais: primeiro chute a gol, maior passe, handicap europeu de cartões/escanteios, múltipla de vários jogos sem tip.

**Why:** o usuário quer a planilha sem trabalho manual; errar resultado é pior que deixar pendente.
**How to apply:** só ligar conferência nova depois de bater com as apostas já marcadas à mão. Ver [[feedback-mercado-novo]], [[sistema-apostas]].

- 30/11: print com ✓ ao lado da seleção NÃO é ganha; jogo que ainda não começou nunca recebe resultado do print (track_print). Cartão do Track tem "💰 Retorno potencial" (valor × odd). Casas sempre com 1ª letra maiúscula (track.casa_padrao; dados antigos migrados).
- 30/11: ANTHROPIC_API_KEY ainda NÃO foi colocada no .env (por isso o limite do login segue parando a leitura). Reserva sem Claude no Track: track_print._sem_claude = OCR (cupula._ler_print) + resultados.entender; só aceita aposta completa e marca obs "Lido sem o Claude: confira". Regra nova no entender: Bingo "Nome 32+ | A vs B | Pontos do jogador" = Over 31.5 (só stats de basquete; futebol "chutes ao gol" fica SOT).
- 07/12 (Track 8094, vôlei "Total exato de sets: Exatamente 3"): autolidas aceita lado "exato" SÓ em total_sets com linha inteira (schema + _valida + INSTRUCOES); liquida pelo caminho "Sets exatos" do resultados.
- 07/12 CopaWin (sharps) "Ambas Marcam (2º Tempo)" + "Par/Ímpar — Time" + "Tempo com Mais Gols — Time": os mercados com "— Time" são do TIME, não do jogo (Track 6806/7341 green com Mirassol/Paderborn 0 gols). Ensino pronto e testado (Flashscore), AINDA NÃO SUBIDO (outra sessão mexendo nos mesmos arquivos): ver `C:\Users\PC\.claude\scheduled-tasks\cupula-ensinar-mercados\pendente\LEIA.md` (só no PC do Erik).
- 18/12 (Track 11942/11949): quarto do basquete agora aceita também "dnb" ("2º quarto - Empate não tem aposta": autolidas._valida + resultados 365/ESPN). track_print._leitura: parte da aposta "1ª metade - Mais/Menos de N" do basquete que vinha sem_suporte vira total periodo "1t". ATENÇÃO: o laço de releitura do Track pula MÚLTIPLA de vários jogos (" / " no jogo): depois de ensinar, gravar a leitura dessas à mão (track_print._leitura com as seleções de cupula_mercados_novos.json, cupula e cupula-track parados).
- 20/12 (Track 12486 CopaWin "Vence sem sofrer gols" Brighton + PSV): track_print._leitura transforma seleção sem_suporte de futebol (jogo todo) com "vence sem sofrer gols"/"win to nil"/"vence a zero" no mercado ou na parte da aposta em 2 pernas: vencedor + sem_sofrer (sem_sofrer sozinho = só não sofrer gol). sem_sofrer NÃO está no enum do autolidas de propósito (o Claude poderia usá-lo sozinho para "vence sem sofrer"). Testes no servidor: pasta NOVA em /tmp/s (a /tmp/s/ens tem um resultados.py velho com banco de teste).
- 20/12 (Track 12519/12520 CopaWin "Odd turbinada" com seleções separadas por " + "): track_print._leitura também divide a aposta por " + " quando " / " não bate com o nº de seleções (pega o win to nil). "Nº set - vencedor" de tênis/vôlei que vinha sem_suporte vira vencedor com set=N (autolidas._valida NÃO guarda 'set': posto depois; resultados confere pelo 365scores/Flashscore).
- 20/12 (Track 12853, Kalshi "3 MARKETS COMBO" com o nome da estatística cortado: "6+ as... / 20+ ... / 6+ re..."): track_print._leitura põe PONTOS na perna sem estatística só quando é Kalshi, basquete, 3 pernas do mesmo jogador, as outras duas são assistências e rebotes e a linha é >= 14.5. Fora disso continua sem conferência.
- 20/12: na dupla do Lemos, mensagem separada só com "Fulano 2,25u ind / Beltrano 1,6u ind" (45001) NÃO é tip (regra do dono de 16/11: só a dupla vale). A 41447 tinha sido registrada à mão em 18/12, contra essa regra.
