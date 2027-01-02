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
- 01/01/2027 11:49 (ok escrito do Victor): conserto do link no leitor do servidor principal. ivibet_peixe.py: a Chute entrou nas listas do
  ABRIR TIP do Caçador e com_link(m) põe o endereço dela no texto quando vem escondido no "ABRIR APOSTA"; cupula.py usa com_link ao guardar.
  De 31/12 19h a 01/01 11h: 24 de 38 tips sem link (23 do Caçador).
- Múltipla (01/01): o código do link traz uma seleção por jogo; 🆚 e 📌 separados por " / " na mesma ordem. Na casa a seleção fica no bilhete ao
  trocar de jogo, o bilhete vem recolhido (abrir em .slip-bar), a aba Múltipla liga sozinha, valor em .slip-multi input e odd em
  .slip-multi-odd. Duas seleções do mesmo jogo: o robô recusa. Bilhete antigo recolhido também é limpo antes.
- Ensaio de 01/01 na casa (sem conta): duplas e triplas montam. Jogo encerrado = HTTP 410; seleção travada = o botão muda o título para "Odd
  abaixo da mínima do site"; a odd do bilhete pode aparecer como "–" por um instante (o robô espera). Nome na casa pode mudar ("Al Ahli Cairo").
