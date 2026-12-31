---
name: chute-da-sorte
description: Chute da Sorte (br-chutedasorte.com) no robô dos clientes — 31/12 Victor confirmou a autorização; leitura da tip, bilhete e cuidados
---
31/12/2026: o Victor pediu a casa ("Quero add a chutedasorte") e confirmou: "Sim, a chnute autorizou" (o site proíbe automação sem
autorização, igual à [[jogada7]]). Código: clientes/chute.py. Mesma plataforma da Jogada7 (mesmos números de jogo e classes da tela).
- Link do Peixe: /matches/ID?peixe=y.BASE64 com "c|mercado|lado|linha" (código da casa) ou "n|título|seleção|linha" (nome escrito).
  A página recebe /api/matches/ID e cada seleção traz "canonical" com o mesmo código: é por ele que o robô acha o mercado.
- Handicap: a linha do código é SEMPRE a do mandante (away|1.5 = visitante -1,5). Mandante/visitante da casa podem vir trocados na tip.
- Hóquei: total_goals e handicap = "tempo regular"; os "(inclui tempo extra)" não têm código. A mesma linha aparece nos dois.
- Futebol: "Resultado Final" (1x2) x "Resultado final" (pagamento antecipado, odd menor): só muda o F.
- Fora de div.market há odds de OUTROS jogos (lista do lado). Odd = .odd-sr (o innerText repete os dígitos).
- Sem conta o botão é "Gerar pré-bilhete · R$ X" (não é aposta). Com conta ainda não foi visto: o robô só clica se o botão começar
  com Apostar/Fazer aposta/Confirmar; se disser outra coisa, não aposta e anota o texto no registro.
- Login com captcha (Turnstile): o cliente passa na janela do painel. Testes: testes/clientes_chute*.py; ensaio: testes/ensaio_chute.py.
