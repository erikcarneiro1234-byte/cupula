---
name: sharktrack
description: Planilha pessoal do usuário no SharkTrack — como ler e liquidar as apostas dele pelo navegador do app
metadata:
  node_type: memory
  type: reference
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-11-18T12:33:49.005Z
---

Planilha pessoal do usuário (não é a da Cúpula): https://dashboard.sharktrack.app/dashboard/update. Ele faz o login no
navegador do app (nunca digitar senha). Autorizou (18/11/2026) liquidar as apostas dele lá.

- Listar: fetch (com cookies, de dentro da página) `https://newbackend.sharktrack.app/internal/apostas/historico?startRow=0&endRow=100&pivotMode=false&sortModel[0][sort]=desc&sortModel[0][colId]=data_jogo&data_jogo[startDate]=...&data_jogo[endDate]=...&status[0][value]=pendente&include_metrics=true`
  (campos aposta/mercado/odd/valor_apostado/tipster; múltipla vem com " / " entre as pernas; o mercado pode vir CORTADO).
- Liquidar: PUT `/internal/apostas/{id}` com `{status, cashout_value:0, valorResultado}`; status ganha / perdida /
  meio-ganha / meio-perdida / reembolsada (= devolvida) / cashout; valorResultado = stake*(odd-1), -stake ou 0.
- Resultados pelo box da ESPN. Na dúvida (mercado cortado, jogador que não jogou) perguntar antes.
- Os tipsters dele: goku ≈ Lucxs, lemos = Lemos, peixe = Águas Profundas, american, cupula (99play @1.5).
  Bater a planilha dele com o painel já revelou tips que o bot não leu: ver [[resultados-cupula]].
- **Planilhar Cúpula (teste 25/11/2026):** o SharkTrack é do CHEFE do usuário (uso autorizado). Tip criada em "Minhas Tips" gera `deep_link`
  `t.me/SharkTrackAPP_bot?start=tip_<id>`; cada pessoa planilha na própria conta vinculada. Testado ok: planilhar, jogo/data/torneio completados
  sozinhos, e resultado na tip (PUT /internal/tips/{id}/settle {result}) liquidou a aposta. Criar (POST /internal/tips) EXIGE reCAPTCHA: não
  burlar; para o bot criar sozinho falta o chefe dar uma chave/isenção. Usuário ainda não decidiu se vai para o grupo.
  A conta dele tem menu Administração: não mexer.
- **Desistiu da integração (25/11): "Cúpula Track" próprio.** track.py (thread no cupula_servidor), @CupulaTrack_bot (admin do grupo só para
  receber reações; nunca escreve no grupo), chave em /opt/cupula/track_token.txt, dados em cupula_track.json. 👍 = planilha automático.
  Aberto a TODOS os membros do grupo em 25/11 (track.liberado = membro do grupo).
- Etapa 2 no ar (25/11): /painel abre site/track/<segredo>/ (track_modelo.html, só leitura; /novolink troca o endereço). 
- Painel virou WEB com login (25/11, usuário não quer abrir dentro do Telegram; inspirado na tela "Atualizar" do SharkTrack, visual nosso):
  https://150-230-229-46.sslip.io/track/ — track_web.py (API 127.0.0.1:8377 atrás do Caddy /track/api/*), código pelo bot (/painel), cookie 90 dias.
  (/novolink e páginas secretas não existem mais.)
- **Chat Geral do grupo: NUNCA ler tip de lá** (usuário, 25/11): mensagem de tip no Geral é bug do bot que encaminha; ignorar, nem registrar nem planilhar.
- Prints de fora (25/11): track_print.py — foto no privado do bot com legenda (1ª casa, 2ª tipster, 3ª valor opcional); Claude do servidor lê, pessoa
  confirma, liquida sozinha por r._resultado se o mercado tiver suporte. Limites: 25/pessoa/dia, 200/dia (gasta o plano do usuário).
- Nomes de tipster SÓ na planilha do usuário (usuarios[u]["nomes"]): Envios Cúpula=Cupula, Oca do indio=Oca, Lemos=Lemos, SolciaNBA=Solcia,
  Lucxs=Goku, lemo=Lemos, cac=cac fut. Novembro/2026 do SharkTrack importado (origem "sharktrack") em 25/11.
- O grupo **2% saiu da Cúpula** (25/11/2026): não vêm mais tips dele; as antigas ficam no histórico, no painel e na planilha; liquidam mas NÃO postam no grupo (resultados.SEM_POST).
- Dólar (25/11): stake em US$/USDT (print, legenda "US$ 10", bot ou painel) vira R$ pela PTAX venda do dia (BCB; mesma do SharkTrack); recibo mostra a cotação.
- "Tripla HT" = mercado próprio (resultados.tripla_ht) na Análise do Track e no painel da Cúpula.
- 25/11: aba Bancas no Track (saldo por casa: /saldo, /deposito, /saque). A linha "👥 membros planilharam" nos resultados foi TIRADA a pedido (não gostou).
- Wallet (26/11): MetaMask do usuário 0x874221124aedC65deF28b7EAdC357ae0f5bFc851, lida da blockchain a cada 10 min (carteira.py, só leitura:
  USDC/USDT em Ethereum, Polygon, Base, Arbitrum, Optimism, BNB + gás pelo preço CoinGecko). Entra na Banca total do Track.

**Importar SharkTrack de membro (26/11, Bika 5495815277, 34.343 apostas):** do mês atual em diante entra no cupula_track.json normal
(origem "sharktrack", liquidada=inicio p/ não lotar "Últimas liquidadas"); o mais antigo vai para /opt/cupula/track_historico/<u>.json
(ids "h…"), que o painel mostra e deixa editar (track.historico / gravar_historico). Depois de rodar com sudo: chown ubuntu (serviço roda como ubuntu).
