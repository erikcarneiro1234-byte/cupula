---
name: modelo-nba
description: Modelo próprio de props da NBA por desfalque (Bota Ficha), avisos ligados desde 21/12/2026 — pasta modelo_nba/
metadata:
  type: project
---

Pedido do dono em 21/12/2026: apostar em props de jogadores que ganham minutos com desfalques, na Bota Ficha (botaficha.bet), que ele acha lenta para mexer a linha. Inspiração: site "Rotação NBA" do Victor (minutos com e sem o companheiro, defesa adversária; o 4º quarto dele é para livebet).

- **No ar desde 21/12 13h25: serviço `cupula-nba`** (`/opt/cupula/modelo_nba/nba_vivo.py`; subir por scp + `systemctl restart cupula-nba`, fora do atualizar_servidor.sh). Avisa no privado do AUTOMAÇÃO (dono pediu "funcionando pros jogos de hoje"); nunca aposta. Lê canais de lesão da Cúpula + Basketball Monster (lesões, titulares), odds da Bota Ficha a cada 3 min e na hora da notícia. Aviso se EV ≥7% e mudança ≥2 min; segue cada notícia por 60 min. `alertas.jsonl` = avisos, `odds_AAAA-MM-DD.jsonl` = mudanças de odd (medir a demora da casa). Quem não joga há 2+ jogos não é notícia.
- `hist.py` = box scores da temporada; `modelo.py` = previsão de minutos e teste andando no tempo; `uso.py` = produção por minuto sem o companheiro (só pontos e assistências se confirmaram).
- Teste (24/11 a 20/12): previsão de +6 min deu 25,0 contra 24,5 real; chances calibradas. NÃO prova lucro: a linha usada foi a mediana do jogador, não odd real.
- **Lição:** "modelo x odd" direto dá EV falso de +60% (a casa já ajustou, ou sabe algo). Partir sempre da linha da casa antes da notícia e somar só o efeito do desfalque. 21/12 às 13h a casa JÁ tinha ajustado Kolek/Alvarado pelo Brunson fora.
- Falta: defesa adversária, resultado/CLV dos avisos (conferir com box score no dia seguinte).

**Why:** a vantagem é a janela entre a notícia e a casa mexer; medir essa demora vem antes de apostar.
**How to apply:** ler `alertas.jsonl` e `journalctl -u cupula-nba`. Ver [[vigia-victor]].
