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

## Site e bloqueio da Bota Ficha (21/12/2026)
- **Site:** https://150-230-229-46.sslip.io/track/nba/ (login do Track, por enquanto só o dono: `track_web.py`, nomes `nba` e `nba_rot`).
  Página `modelo_nba/site.html` (o `cupula-nba` copia para `site/track/nba/` ao ligar); dados em `site.json`, feitos por `site_nba.py`:
  jogos, desfalques e quem cresce, linhas, movimentações, avisos com placar ao vivo e o balanço no privado quando o último jogo acaba.
- **13h29: a Bota Ficha respondeu 403 ao servidor.** Provável causa: leitura pesada demais (10 páginas a cada 3 min + ensaios).
  **NÃO contornar** (nem outro IP, nem o navegador do PC). O serviço para, confere 1 página por hora e, liberando, lê a cada 20 min.
  Enquanto isso usa as últimas odds vistas (`fotos.json`) e o aviso diz a hora delas e a partir de que odd vale.
  Sem odds nenhumas, a grade vem da página de escalações (`grade()`).
- **Rotação animada:** `rotacao.py`, dados do PBP Stats (api.pbpstats.com), 1 pedido por vez; em 21/12 a API estava fora (502): tenta a cada 30 min.
- Subir: scp de `modelo_nba/` + `sudo systemctl restart cupula-nba` (cada reinício faz 1 pedido à casa: evitar repetir).

## Valor = Pinnacle/FanDuel (regra do dono, 21/12/2026)
- "A gente precisa sempre comparar com a Pinna e a FanDuel, é assim que a gente sabe se a aposta tem valor." `modelo_nba/mercado.py`: justa pela
  MESMA linha; sem ela, PROGRESSÃO de linha (dono, 21/12), marcada "estimada", EV mínimo 5% (10% em assistências e bolas de 3); com as duas fontes vale a mais alta; aviso com EV ≥ 3%. Cobertura: 742 de 1.179 linhas.
- Cartões e avisos mostram odd da tela → justa de cada casa e o "Vale" (¼ Kelly, %): o dono confundiu a justa com a odd crua quando só ela aparecia.
- **Dois filtros juntos** (dono: "nosso diferencial é esse, quero só apostas que tenham valor dentro disso"): `metodo()` = minutos mudam ≥ 2 no lado
  da aposta COM motivo (colega fora, virou/perdeu titular, volta) e projeção do lado certo da linha; e a justa confirma EV ≥ 3%. Aposta só de preço não entra.
- "Volta" só vale para quem está nos titulares de hoje: em 21/12 o Derik Queen passou por "volta" de reserva que só tinha ficado no banco (falso).
- 21/12 14:54 (Wembanyama fora): pegamos antes do canal, mas não avisou. Dois furos corrigidos: (1) titular de 30+ min não ganha minuto e sim arremesso:
  agora +6% de produção esperada (minutos x uso) também conta (`GANHO_USO`); (2) Pinnacle/FanDuel tiram as linhas após a notícia: segue tentando por 3h
  e, com a casa bloqueada, avisa com a odd mínima; no site ficam em "Esperando a justa".
- O 403 é recusa do próprio site (nginx) ao endereço do servidor, não defeito nosso (visto 21/12 15h). `bloqueio.json` guarda o bloqueio: reiniciar não bate mais na porta. Print das linhas mandado pelo dono serve para comparar.
- 21/12 Spurs sem Wembanyama/Vassell: notícia 14:54; FanDuel reabriu ~15:05-15:10 com as linhas ~2 pontos acima; a Bota Ficha ainda estava com as velhas às ~15:00
  (print do dono). Saíram os 7 primeiros avisos reais às 15:11. Jogo com notícia: justa a cada 3 min; os outros a cada 10.
- Futamina (sugestão do dono, boa em props): `/esportes` tem verificação "Confirme que é humano" (Cloudflare). Não ler; comparar por print.
- Site: time por extenso (o dono não conhece as siglas: nunca mostrar só a sigla) e apito em notícia nova/aposta nova (botão "Ativar som"; o navegador exige 1 clique).
- 21/12 tarde: a Bota Ficha fechou as linhas do Spurs antes de o dono pegar (aviso com justa só às 15:11). Criado o **pré-aviso** (`pre_aviso`): sai na hora da
  notícia, SEM justa e dizendo isso, com projeção, última odd vista e odd mínima do modelo (folga `PRE_EV` 10%); depois vem o aviso confirmado. Laço a cada 3 s
  (era 15); justa a cada 90 s nos 40 min depois da notícia. O dono pediu para contornar o bloqueio usando o PC dele: recusado, continua valendo não contornar.
- A ponte com o Codex (`equipe/ponte.py`) agora acha o programa no npm, como o `codex_leitor.py`.
- Erro medido da progressão (21/12, ~90 linhas): ~1 p.p. em pontos/somas, 3 a 6 p.p. em assistências e 3PT. Jogador sem NENHUMA linha nas duas (ex.: Demin) não tem como.
- Odd vista antes da notícia: o cartão não mostra EV/Vale, só a odd mínima.
- **22/12 (dono: "odds sempre desatualizadas, faz alguma coisa"): com a Bota Ficha bloqueada, a casa do modelo vira a Ivibet** — API aberta
  `platform.ivi-betwins.com/api/event/list` (liga NBA 1008918; mercados total de jogador 981 PTS, 217 REB, 1014 AST, 751 3PT), a cada 3 min.
  Jogo da Ivibet = código "i"+id; `nome_casa(g)`/`link(g)`; botões e títulos do site mostram a casa do jogo. Quando a Bota Ficha voltar, os jogos
  da Ivibet dos mesmos times saem. O site mostra "Vale X%" em cada linha com EV ≥ 3% (5% se justa estimada). Não é contornar bloqueio: outra casa.
