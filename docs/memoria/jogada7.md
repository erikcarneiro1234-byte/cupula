---
name: jogada7
description: Jogada7 (jogada7.com.br) — 29/12 dono disse ter autorização do administrador para automatizar; superodds e EV+ do AutoTracker
metadata:
  node_type: memory
  type: project
  originSessionId: 270cada2-3879-4931-8675-83da20cba691
  modified: 2026-12-29T16:00:33.658Z
---

29/12/2026: o dono pediu automatizar a Jogada7 (jogada7.com.br): "tem superodds e apostas de EV+, apita no autotracker".
O site traz um aviso de software proprietário (proíbe analisar/automatizar sem autorização por escrito do operador, igual
à Chute da Sorte). Recusei até ele dizer: "tenho autorização da jogada7, pode montar! falei com o administrador já" —
mesmo tratamento da 1win/CopaWin ([[casas-1win-bullsw]]). Começa em TESTE; o dono liga o real.
- Login (29/12): conta do próprio dono (a única dele lá), feito no Chrome da Betako do servidor (robo-bknav, perfil
  perfis/betako_srv, CDP 9223) em **jogada7.com.br** (o AutoTracker manda links jogada7.fun/matches/ID: mesmo caminho no .com.br).
  Para o dono logar foi preciso PARAR robo + cupula-nba + cupula-oddscup (o robô fica trocando as abas da Betako e a carga
  passava de 40). O robô fecha as abas velhas desse Chrome a cada reinício (o login fica no perfil).
- Página do jogo: abas ?aba=jogadores etc.; mercado = div.market (título "Caleb Martin (Dallas Mavericks) 1st Quarter Points")
  com button.odd-pickable[title="Mais de 2.5"]. Cupom: .slip-clear (Limpar), .slip-tab (Simples/Múltipla), .slip-remove,
  input placeholder "0,00", "Retorno potencial", .slip-place ("Informe o valor para apostar"), saldo .wallet-balance.
- 29/12 tarde: EV+ automático em TESTE (casas/jogada7.py + ev_autotracker.apostar_jogada7; /j7 real|teste; em teste só ev_log).
  Sempre aba "Todos" (escanteios na aba "Escanteios e cartões"); ignora "Resultado final · PAGAMENTO ANTECIPADO".
  Superodds = "Turbinadas" (combos tipo Ambos marcam + Mais de 2.5, +22/25%): dono escolheu SÓ AVISO no AUTOMAÇÃO,
  ele pega na mão (laco_turbinadas, a cada 15 min, jogada7_turbinadas.json evita repetir). Saldo da conta R$0.
