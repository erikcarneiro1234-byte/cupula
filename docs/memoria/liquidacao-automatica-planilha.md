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

## Pelo histórico da casa (28/12/2026, dono: "NAO DEIXE COISA PENDENTE")
- 178 pendentes com jogo terminado há 3h+ (Cloudbet 39, 1win 26, Thunderpick 24, Cocobet 19, MyStake 11, Captainsbet 11, Stake 9).
- `track_print._cb_pela_casa` (laço `_laco_casas`, 10 min): Cloudbet pela API (`cloudbet._todas`), liga só com jogo + lado + linha +
  odd ±0,03 + hora ±36h e 1 para 1 (duplicadas ficam). 1ª rodada: 10 liquidadas. As outras não estão na conta da API (outra conta).
- CocoBet: `_coco_pela_casa` (coco_historico.json do robô), só apostas do robô (ev_id coco:).
- PRÓXIMO: 1win, Ivibet, Betako, BotaFicha pelo histórico do robô; Thunderpick/Stake/Captainsbet/MyStake não dá (sem login/bloqueio) -> ver por que a fonte de resultados falha (props NFL).
- Ao vivo do Track: jogo só do Flashscore agora traz esporte/liga/relógio (`resultados.FS_FASE`, `_fs_relogio`).
- 30/12 Track 17727 (Stake, vôlei "Aluron Virtu Warta Zawiercie - A..."): o 365scores escreve os times sem patrocinador ("Zawiercie", "Resovia Rzeszów").
  Time escrito com patrocinador = `TIME_TRADUZIDO`; adversário cortado com patrocinador na frente = `TIME_PATROCINIO` (track_print.py).
