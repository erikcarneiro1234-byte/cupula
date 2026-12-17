---
name: aposta-auto-chimpa
description: "Aposta automática 15/12: tips do Chimpa (Chasing/Cobaias) na Cloudbet e Golazo pela API; 1u=R$50; começa em SIMULAÇÃO, só o dono liga o real"
metadata:
  type: project
---

Pedido do dono em 15/12/2026: as tips de **Chimpa Chasing** e **Cobaias do Chimpa** cuja casa é a **Cloudbet** ou a **Golazo**
(4casters) devem virar aposta sozinha, na própria casa, pelas APIs oficiais. A Kalshi fica de fora por enquanto. A Polymarket
não entra porque precisa de VPN.

- Módulo `aposta_auto.py`, chamado em `cupula._conferir_e_avisar` (depois da 2ª leitura; tip `divergente` é pulada).
- **1u = R$50** só para estas apostas. Desde 16/12 a unidade geral (`cupula.UNIDADE_BRL`) também é R$50.
- Sem valor máximo ("pega todas que der, enquanto tiver saldo"). Odd da casa agora ≥ odd da tip. Só antes do jogo.
- Tip com mais de 30 min é ignorada. A mesma seleção nos dois tópicos não duplica.
- Modo em `aposta_auto_estado.json`; o padrão é **simulação**, com aviso "apostaria…" no privado.
  - Comandos no privado do AUTOMAÇÃO: `apostas`, `apostas teste`, `apostas on`, `apostas off`.
  - **Só o dono liga o real** (`apostas on`). O Claude nunca liga.
- Registro de tudo em `aposta_auto.json`, base da futura planilha separada no Track, pedida pelo dono.

Mapeamento:
- Cloudbet: props `<esporte>.player_props_<stat>_player_ou_incl_ot`, `moneyline`/`winner`, `handicap` (params = handicap do
  mandante), `totals`. No `_detalhe` o esporte vem "ice-hockey", com hífen.
- Golazo: props são `propGames` com nome tipo "NOME (GOALS)", "(SHOTS ON GOAL)", "(P+R+A)", "(3 POINT FG)".
  - Ordem `fillAndKill` com a odd mínima em americana.
  - `sumUntaken` = ganho disponível.
- Ainda não cobertos: períodos (1T/HT), 1x2 de futebol na Golazo, dnb fora do futebol.

Ver também [[sem-aposta-automatica]] (combinado antigo da Cloudbet) e [[golazo-ev]].

## AutoTracker -> Golazo (16/12/2026)
Pedido do dono: as oportunidades EV+ do AutoTracker na Golazo (casa `golazo44` no feed) também viram aposta sozinha.
- `aposta_auto_at.py`, chamado no laço do OddsCup (serviço **cupula-oddscup**), a cada 60 s.
- Modo próprio em `aposta_auto_at_estado.json`, padrão **simulação**. Comandos no AUTOMAÇÃO: `autotracker on/off/teste`
  (só o dono liga o real). Registro em `aposta_auto_at.json`.
- Filtro: ≥2 sharps de verdade (Pinnacle não obrigatória), odd não caindo, confiança ≥1, não suspeita, ≤6 h, EV do feed ≤10%,
  jogo a ≥10 min. **EV recalculado na odd líquida** (comissão 1%) ≥ 2%; stake ¼ Kelly ×100 u (1u = R$50), arred. 0,05u.
  Ordem fillAndKill com odd mínima = a que ainda dá 2% líquido. Uma aposta por mercado em cada jogo; não repete o Chimpa.
- Só mercados que liquidam sozinhos: total, handicap (spread) e props de basquete/hóquei. Props de NFL ficam de fora.
- No Track: aba 🤖 Robô, `robo="at:<id_selecao>"`, `tip=None`, `leitura` montada do feed (sem IA), tipster "AutoTracker".
- Exemplo do dono: Tennessee Martin +7.5 @2,15 (líquida 2,127) justa 2,057 = EV 3,4% = 0,75u (igual ao painel dele).
- REGRA DO DONO (16/12): **NUNCA** pegar aposta com o MAX da Pinnacle em vermelho no AutoTracker (ex.: MAX $300) = pouca liquidez. Feito: Pinnacle com limite < US$500 (`PINNA_LIMITE_MIN`) = pula; também tira do "confiável" do OddsCup (`autotracker.limite_pinnacle`). O feed não marca o vermelho: US$500 apareceu cinza, US$300 vermelho.
- 16/12 (dono): também **Lemos, Padovan All Sports e Padovan NBANFL**, só as tips da **Golazo** (`TIPSTERS_GOLAZO`). Eles mandam print sem link: `_gz_achar` acha o jogo pelos 2 times na listagem da Golazo (golazo_ev._jogos_golazo, só jogo principal). "Min: @X" do Lemos = odd mínima. Aviso de aposta feita tem "📌 Ver a tip" e fica fixado no AUTOMAÇÃO.
- PENDENTE (combinado 16/12): EV mínimo fica em 2% (`aposta_auto_at.EV_MIN`). Quando o `aposta_auto_at.json` tiver ~100 apostas "apostada", conferir o CLV (odd pega x justa/fechamento da Pinnacle no início do jogo) e o resultado por faixa de EV; se as de 2–3% baterem o fechamento com folga, propor ao dono baixar para 1,5%. Não mudar sem ele.

## 16/12/2026 — regras novas do dono (robôs AutoTracker e Chimpa)
- Só odd >= 1.60 (odd da casa; Golazo antes da comissão). Ontem o robô pegou Kris Murray @1.26 e o dono não queria.
- Jogador Fora/Improvável/Dúvida = não aposta (`aposta_auto.duvida`, relatório de lesões NBA do AutoTracker:
  GET api.autotracker.app.br/nba/injury-report?horas=36 com o token; cache 5 min; sem relatório não bloqueia).
- Robô AutoTracker também na Cloudbet (`CASAS_FEED`), mesmo filtro; e "aposta em tudo que há valor": vencedor/1x2/empate,
  vencedor de mapa (esports), handicap, total, total do time, ambas marcam, 1º tempo (basquete/futebol), todos os esportes
  que o Track confere (`leitura` + `cb_selecao` genérico pelos mercados da Cloudbet). Fora: quartos, períodos do hóquei,
  sets, handicap de mapas, escanteios, tênis de mesa/dardos.
- Golazo: comissão faz o EV do feed cair ~1,2 ponto (ex. Troy 2,11% no feed = 0,9% líquido -> não pega).
- 16/12 13h45 (dono escolheu A e C; stake NÃO muda: "já estou sendo conservador, banca é maior"):
  A = EV pela `justa_esp` do feed (o AutoTracker desconta o valor que some até o jogo; props 6-12 h retêm ~78%). Na hora,
  das 4 que passariam, 0 passaram -> volume cai muito.
  C = CLV no fechamento: nos 10 min antes do jogo grava justa_fech/clv no aposta_auto_at.json (feed pelo `grupo`, senão
  jogo+mercado, senão lado de lá, senão os 2 lados da Golazo); "autotracker status" mostra a média.
  Medição manual 16/12 13h (45 abertas): odd pega vs odd de agora na Golazo -0,4% (16 de 39 melhores) = zero a zero.
  Dono NÃO quis contar Novig/ProphetX/Kalshi/Polymarket como sharp (evita falso EV+).
- 16/12 16h (dono): NÃO apostar em liga pequena na Cloudbet. Pula se o limite geral < US$40 (CB_MAX_MIN) ou se a liga está em cloudbet_ligas_pequenas.json (entra sozinha quando a Cloudbet aceita < 50% do pedido). Começou com LNA suíça e Eurocup. Avisos mostram "Pedi US$ X, só aceitou Y" quando aceita < 90%.
- 16/12 20h ERRO CARO: script rodado com sudo (root) criou cloudbet_ligas_pequenas.json de root -> serviços (usuário ubuntu) sem permissão -> 72 props da Cloudbet ENTRARAM (US$40,54, parciais) mas ficaram "recusada/sem_saldo" no registro e fora do Track. Consertado (registro + Track). Scripts que gravam arquivos do /opt/cupula: rodar com `sudo -u ubuntu`, não `sudo`. Props na Cloudbet desligadas de vez (CB_SEM_PROPS, pedido do dono).
- 17/12 (dono): robôs dos 2 dias deram -R$1.216 (-25%, 177 apostas). CLV do feed do AutoTracker era INFLADO (o feed só mostra o que ainda tem valor; pelo livro da Golazo deu +0,5%). Dono pôs o AutoTracker em SIMULAÇÃO e deixou só o Chimpa (histórico do Chimpa dez/26: +5,1% em 3.615 tips). CLV agora pela PINNACLE (_fair_pinnacle: mesma linha; props só se a Pinnacle tiver a linha), também nas simuladas; "autotracker status" mostra só o da Pinnacle. Critério para voltar ao real: 100 medidas, CLV > +1,5%, >55% positivas.
- Golazo ANULA prop se o jogador não entrar (regras golazo44.com/rules); começar no banco não anula.
