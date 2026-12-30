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

- 22/12 post do DCRACKS (@danicrack18_, guia de props por consenso): consenso = MEDIANA de 5 fontes (FanDuel, Novig, DraftKings, Circa, Pinnacle), só com >=3 pares de odds na MESMA linha (senão alerta pendente), sem margem proporcional; anota CLV e resultado por mercado/casa; usa assistências/rebotes potenciais (NBA tracking). Ideias para o nosso modelo.

- 22/12: **CLV e resultado** de cada aviso em `modelo_nba/clv.json` (todos os dias): odd e justa do aviso, odd da casa e justa no fechamento (última leitura antes do jogo, só se lida DEPOIS do aviso), CLV e green/red. Balanço do privado e site mostram o de hoje e o acumulado. Avisos de 21/12 com Bota Ficha parada: sem fechamento válido.

- 22/12 (dono: "esquece a Bota Ficha, foco na Ivibet"): `USA_BOTAFICHA = False` em nba_vivo.py, nenhum pedido mais à Bota Ficha. Para religar: True + restart (cuidado: leitura leve).

- 22/12 (dono): **DraftKings = 3ª fonte da justa.** A DK dá 403 fora dos EUA (não contornar). O robô do PC (ev_autotracker `_dk_indice/_dk_enviar`, a cada 2 min) manda as justas da DK que vêm no AutoTracker (campo `sharps`, só linha com as duas odds) para `modelo_nba/dk_justas.json`; `mercado.dk()` usa se < 40 min. fs[5] = DK; vale a justa mais alta das 3; DK na linha exata vence a progressão. Cobertura parcial (só linhas que o AutoTracker lista).

- 22/12 (dono: "ler as odds da Ivibet o maior tempo possível"): Ivibet a cada ~15 s por jogo (IVI_VOLTA); FOTOS guarda 1 foto a cada 3 min + a mais nova (26), para a linha de antes da notícia; na notícia relê se a foto tem > 20 s.

- 22/12: **demora** medida (site_nba.demora/_fonte): por notícia de desfalque em jogo Ivibet, minutos até a 1ª mudança forte (linha nova/tirada ou odd ±0,08) nas props do time, se já tinha mexido antes de nós, e atraso do canal (hora da mensagem). Vai no balanço e no site.json (demora). Backtest 22/12: ganho de minutos calibrado (+5,9 previsto/real); lavada e 2º dia seguido quase não mudam o GANHO (a linha da casa já embute adversário/cansaço) -> não mexi no modelo. Live: Ivibet tem props de jogador AO VIVO (669 mercados num jogo em andamento); ESPN e cdn.nba.com dão 403 no servidor (no PC a ESPN abre).

- 22/12 (dono: "monta o aviso do live pra HOJE... testar devagar"): **nba_live.py** (thread no cupula-nba), SÓ AVISO no privado: a cada 30 s placar ao vivo do Basketball Monster (MIN/PF); gatilhos: titular com 2/3/4/5 faltas no 1º/2º/3º/4º quarto, lavada 20+ no 4º (ou fim do 3º), canal "return" (lesão no jogo). Mostra linhas ao vivo da Ivibet (só quem tem linha). Grava live.jsonl; live_ja.json evita repetir. Falta: conferir no fim se as linhas avisadas bateram.

- 22/12: live com conta: proj = feito + taxa/min × minutos que faltam (_normal; faltas: perde o resto do quarto ×1,5 +2; lavada: titular joga metade de (resto-8)); p = média(modelo, linha da casa sem margem); EV>=10% e odd>=1,60 -> live_alertas.jsonl -> nba_ponte (chave "L|", link /live/, 90 s de validade, tipster "Modelo NBA Live", modo live_modo.txt, /live real|teste = DONO). ivibet.py aceita /live/ no link. Sem o meio a meio o modelo dava EV +30–77% (exagero).

- 22/12 (dono: "tinha que ser instantâneo"): Basketball Monster atualiza ~1x/min (gargalo). **espn_live.py no PC** (task no bot.py) lê ESPN scoreboard+summary a cada 5 s e manda live_box.json ao servidor (ESPN dá 403 no servidor); nba_live usa se < 20 s, senão BM; roda a cada 4 s; chaves JA com nn(). Ponte do robô olha live_alertas a cada 3 s (pré-jogo continua 30 s). Atraso total ~5–15 s + o da ESPN.

- 22/12 (dono): gatilho de faltas só com **4+ min restantes no quarto** (FALTA_MIN). Motivo: Doncic 3ª falta a 2:47 do 2º quarto ficou em quadra; o aviso do Grimes não fazia sentido.

- 22/12 (dono: "liga a rotação no live"): nba_live usa rot/TIME.json (10 últimos jogos completos): `rot_resto(t,n,a,b)` = minutos que ele costuma jogar entre os segundos a..b (substitui a média reta em _normal); `substitutos(t,quem)` = P(colega em quadra | quem no banco) − P(colega | quem em quadra), peso>=0,08, divide os minutos extras; faltas: perde o que costuma jogar no resto do quarto (+2 no 1º/2º). Ex.: Doncic->Sexton 0,74, Jokic->Bagley 0,79, Siakam->Toppin 0,83.

- 22/12 (dono: "faz a conferência de resultado dos avisos do live"): nba_live.conferir(BOX) no balanço do fim da noite (site_nba.balanco): cada linha green/red/nao_jogou, robo (EV>=10%), tipo (faltas/lavada/lesão), quarto, min previstos x jogados -> live_res.json; resumo() com u de 1u em cada, só robô, por gatilho/quarto. Hipótese do dono: live melhor no 4º quarto (lavada); faltas valem mais no 1º/2º.

- 22/12 PENDENTE (esperando o dono): **Overtime Markets** (overtimemarkets.xyz) mantém props de jogador AO VIVO mesmo em lavada (Ivibet suspende). API pede chave (401); dá para ler pelo site no PC. É cripto (carteira/USDC): robô NÃO aposta lá, só avisos. Proposta feita: Overtime como 2ª casa nos avisos do live, com projeção/justa/EV.

- 22/12 (dono): aviso pré-jogo da NBA (nba_vivo) também só com odd >= 1,60 (ODD_MIN), não só o robô.
- **23/12 01h50 (dono: "sim, faz isso"): Bota Ficha de volta, JUNTO com a Ivibet** (não substitui). nba_vivo: BOTA_JUNTO, thread coletor_bota (lista 10 min, jogo 5 min, 2 min com notícia; 403 = Bloqueio para sozinha); eventos por (time, jogo); AVISADOS com a casa. Robô: nba_ponte aposta também nos avisos de jogo numérico (Bota) via casas/botaficha.py (JS_PROP acha o botão por data-combo-chave + rotulo); se a casa gêmea paga mais na mesma linha (fotos.json < 5 min), aposta na outra. Nome no Track "Bota ficha". Backups /tmp/s/nba_vivo.bak_bota, /opt/robo/nba_ponte.py.bak_bota.

## Calibração 26/12/2026 (dono: "faz os 5 itens")
- Termômetro: `modelo_nba/termometro.py` (CLV das apostas FEITAS no Track por casa/mercado + calibração) vai no balanço do fim do dia.
  Em 26/12: 79 apostas, CLV +2,4% (justa) / +2,9% (casa); Betako +6% CLV/+18% ROI; Ivibet CLV ~0 e -28%. Justa prevê 57-64% e
  os avisos acertam 52-57% (overs abaixo do previsto: acompanhar).
- EV mínimo 5% (era 3%); 8% em AST/PA/RA/PRA/3PT (`mercado.EV_STAT`). EV<5% tinha CLV de só +1,2%.
- Contexto testado na temporada: titular NÃO perde minutos em lavada nem em 2 dias seguidos; reserva (<28 min) ganha +9,5% no
  2º jogo seguido e +3,7% em jogo desequilibrado -> `contexto()`/`do_metodo` em nba_vivo. Aviso guarda `p_modelo`, `b2b`, `dif`.
- Pausados: Ivibet no robô (`IVI_PAUSADA` em /opt/robo/nba_ponte.py, só aviso) e Kalshi combo (`dd/combo_modo.txt` = teste; 12 de 12 red).
- Betako tem "Double-double do jogador" e "Triple-double do jogador" (Sim/Não) na página do jogo: dono quer DD lá/BotaFicha quando pagar mais.

## Corte 28/12/2026 (dono: "inclui o que você achar importante")
- Fechamento de 7 dias (450 avisos): odd >= 2,20 acertou 15% para 22% esperados (-22,6u em 61); EV > 20% deu -5,2u em 73. Sem os dois: 319, +17,6u (+5,5%).
  `ODD_MAX, EV_MAX = 2.20, 0.20` + `corte()` em nba_vivo (pré-jogo e notícia; "só modelo" também até 2,20). Cortados em `descartados.jsonl` (medir depois).
- Testado e NÃO feito: limite de 2 props por jogador (pegando as 2 primeiras) piorou para -5,3% — os avisos seguintes do mesmo jogador ganharam.
  Encolher a chance do modelo não muda nada: o EV vem da justa (Pinnacle/FanDuel/DK), e a justa está calibrada em 50-70%. O CLV do balanço já é contra a justa.
