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

## AutoTracker -> Cloudbet de volta (25/12/2026)
Dono: "vamos começar a automatizar a cloudbet agora" (é parceiro da Cloudbet, chave API aprovada, conta única = a do
perfil Débora no Multilogin; a chave do AutoTracker é a mesma do servidor). `aposta_auto_at.CASAS_FEED` voltou com
"cloudbet", mas com modo PRÓPRIO `aposta_auto_at_cb_estado.json` (padrão simulação; comandos no AUTOMAÇÃO
`cloudbet on/off/teste/status`; real só se `autotracker` também estiver real). Props seguem fora (CB_SEM_PROPS).
Não automatizo o navegador do Multilogin (antidetect + proxy). Próximo passo pedido: links do **Pulse** (ferramenta da
Cloudbet) de cada aposta para ele mandar aos seguidores — esperando ele mandar doc/exemplo do Pulse. Futuro: Peixe Esperto.
- 26/12 00:50: chave da Cloudbet no servidor TROCADA (o dono colou) da "flatter-she" (8ce106ba, limitada em 30/10) para
  **"brightest-award"** = conta de parceiro aprovada pela Cloudbet (dono confirmou; é a do perfil Débora). Backup do .env
  antigo: /opt/cupula/.env.bak_flatter. Toda chamada à API sai pelo proxy do Multilogin (CLOUDBET_PROXY no .env, formato
  host:porta:usuário:senha aceito por cloudbet.proxy()). Saldo na hora: US$0,01. Pulse ainda pendente.
- 26/12 **Águas Profundas -> Cloudbet** (aposta_auto.aguas_cloudbet, chamado em cupula.tratar_aguas para todo post novo
  de até 30 min): post com link do Pulse (`cloudbet.com/go/...pulse?post=<uuid>`) -> a página pública
  cloudbet.com/pt-br/pulse/post/<uuid> traz `"legs":[{eventId, marketKey, params, outcome}]` -> acha a seleção em
  cupula._detalhe -> aposta pela API. Modo = o cru de aposta_auto_at_cb_estado.json ("cloudbet on/off/teste"), SEM
  depender do "autotracker on". **Unidade R$30** (dono: "1% = 30, 2% = 60"); stake = 🛑 x% do post. Regras: antes do
  jogo, só simples, odd da casa >= odd do post, sem repetir seleção; props valem. Aviso no AUTOMAÇÃO no mesmo padrão
  das outras casas; aposta feita vai ao Track (aguas_like._criar + valor/odd reais) e marca aguas_curtidas.json.
  Registro em aposta_auto.json com chave "aguas:<post>". Pulse para gerar links: deixado de lado (dono, 26/12).
  Posts "SOBRECARGA" (sem emojis; o Águas passa do teto de 10% na Cloudbet) TAMBÉM valem — nunca ignorar (dono 26/12); aguas_like.ler já lê.
  - 26/12 BUG corrigido: o leitor de 👍 (aguas_like.curtidas) EXCLUÍA as apostas do robô (post sem 👍 do dono = "👍 tirado") e
    um 👍 depois recriava com unidade 100. Agora aposta_auto marca aguas_curtidas[pid]="robo" e curtidas() nunca exclui "robo".
    Track corrigido: 6 do robô (15391/98/402/405/414/416) voltaram, duplicadas 15400/15401 excluídas. A conta da API é só a do robô.
- 26/12 (dono, bravo: "pegou SETE apostas do mesmo mercado, mesmo que seja linhas diferentes, não pode acontecer jamais. Um
  problema e reda tudo"): UMA aposta por jogo + mercado (título com o tempo, ex. "Handicap asiático — 1º tempo"), qualquer
  linha, lado ou casa — `mesmo_mercado()` no início de `teto_estoura` (ev_autotracker.py; vale EV+, NBA e Chasing). 1º tempo
  e jogo todo são mercados diferentes. Depois o dono liberou: MÁXIMO 2 por jogo+mercado; outro lado pode ("É EV+ IGUAL!"); mesmo
  lado só com linha MELHOR e as 2 juntas até 3u (prop 2u) — `_regra_mercado()`.
