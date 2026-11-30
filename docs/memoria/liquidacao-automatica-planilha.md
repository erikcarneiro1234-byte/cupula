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
- Ensinados em 29/11 (Victor), todos batendo com os marcados à mão: total do TIME num quarto do basquete (Flashscore; só decide com 4 quartos no placar, NCAA masculino em 2 tempos fica manual), "Vence os dois tempos" (tipo vence_tempos: intervalo + final do Flashscore), gol contra (tipo gol_contra, 365scores), "Margem da vitória: X por N+" = handicap −(N−0,5), "1x2 e ambas marcam" = combo vencedor/empate + ambas. Chutes no gol de jogador (SOT/SOG) ficavam sem conferência porque a trava "gol marcado lido como chute" via "gol" em "chutes no gol" (track_print._gol_marcado).
- Ficam sem conferência (não têm como ou faltam dados): futuros (título, rebaixamento, MVP), seleção "não visível", cartões sem jogo no print, "Total (NFL props)" sem o mercado do jogador.
- Ainda manuais: primeiro chute a gol, maior passe, handicap europeu de cartões/escanteios, múltipla de vários jogos sem tip.

**Why:** o usuário quer a planilha sem trabalho manual; errar resultado é pior que deixar pendente.
**How to apply:** só ligar conferência nova depois de bater com as apostas já marcadas à mão. Ver [[feedback-mercado-novo]], [[sistema-apostas]].
