---
name: modelo-nba
description: Modelo próprio de props da NBA por desfalque (Bota Ficha), em TESTE desde 21/12/2026 — pasta modelo_nba/
metadata:
  type: project
---

Pedido do dono em 21/12/2026: apostar em props de jogadores que ganham minutos com desfalques, na Bota Ficha (botaficha.bet), que ele acha lenta para mexer a linha. Inspiração: site "Rotação NBA" do Victor (minutos com e sem o companheiro, defesa adversária; o 4º quarto dele é para livebet).

- `modelo_nba/hist.py` baixa box scores da temporada (Basketball Monster); `modelo.py` prevê minutos (costume + ausentes + estilo parecido + titular + time somar 240) e testa andando no tempo; `coleta.py` grava as odds de jogador da Bota Ficha a cada 3 min; `vivo.py` vê notícia nova e compara com a linha de ANTES da notícia. `hoje.py` = foto do dia.
- Teste (24/11 a 20/12): previsão de +6 min deu 25,0 contra 24,5 real; chances calibradas. NÃO prova lucro: a linha usada foi a mediana do jogador, não odd real.
- **Lição:** "modelo x odd" direto dá EV falso de +60% (a casa já ajustou, ou sabe algo). Partir sempre da linha da casa antes da notícia e somar só o efeito do desfalque. 21/12 às 13h a casa JÁ tinha ajustado Kolek/Alvarado pelo Brunson fora.
- Falta: produção por minuto sem o companheiro (uso), defesa adversária, CLV, nomes que não casam. Só aviso, nunca aposta.

**Why:** a vantagem é a janela entre a notícia e a casa mexer; medir essa demora vem antes de apostar.
**How to apply:** ler `/tmp/s/nba_alertas.jsonl`, `vivo.log` e `bf_odds.jsonl` no servidor. Ver [[vigia-victor]].
