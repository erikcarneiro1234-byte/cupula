---
name: sem-aposta-automatica
description: "Aposta automática: só na Cloudbet (API oficial) e com botão de confirmação; nunca Stake/99play/Polymarket por robô"
metadata:
  node_type: memory
  type: feedback
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-10-29T17:07:35.345Z
---

Em 01/10/2026 o usuário desistiu de automatizar. Em 29/10/2026 ele mudou de ideia e pediu para o bot apostar a partir das tips.

**Combinado (29/10):**
- Só na **Cloudbet**, pela API oficial de apostas. Stake e 99play não têm API e iriam contra os termos (robô de navegador, burlar detecção), e eu recusei.
- **Com botão**: o bot manda ✅ Apostar / ❌ Pular no Telegram e o usuário confirma.
- UNIDADE EM REAIS (usuário insiste): 1u = 1% = R$50; 1.5% = R$75; 2u = R$100. A conta Cloudbet é USDT desde 30/10/2026 (antes USDC; cloudbet.MOEDA="USDT", MOEDAS lê as duas no histórico/saldo), mas o site aceita valor em R$: o bot converte R$ -> USDC pela cotação da própria Cloudbet (sports-data/currency-service/v2/exchange-rate.json) na hora de apostar. Sem trava de valor (pedido 29/10).
- Grupos: todos os tópicos do fórum "Cúpula" (id -1004331145790): Lemos👑 (44), Lucxs (54), 2% - Alts (47), Envios Cúpula (53).
- 2% e Envios: tip em imagem, lida por OCR (cupula.ler_imagem/achar_imagem). Unidade do 2%: 1% = 1u = US$10. Exemplos de print em Bot Nomade/exemplos_prints (LEIA.md): a Cloudbet tem tabela (2 lados), cupom e comprovante, e o nome vem invertido ("Sobrenome, Nome"). Lemos manda texto + print da Cloudbet; a odd do print vira o mínimo (>=).
- REGRAS (cupula.conferir, checadas na oferta E de novo na hora de apostar com a odd atual): odd da Cloudbet > odd da tip (>= se a tip é da própria Cloudbet) E > fair (quando a tip tem fair); valor = unidades×R$50 convertido pela cotação da Cloudbet; SEM trava de valor (usuário pediu 29/10: LIMITE_APOSTA=None); saldo suficiente; depois de aceita confere stake/odd registrados.
- CALCULADORA DO LUCXS (lucxstips.com.br/stake, link em cada tip): unidades = (odd·(1/fair) − 1)/(odd − 1)/k ×100, arredondado a 0,05u. O bot recalcula as unidades com a odd da CLOUDBET (odd maior = aposta maior), na oferta e de novo ao apostar (cupula.kelly/unidades). Tips sem calculadora: unidades da tip. Sem teto.
- POST NO GRUPO (pedido 29/10): quando uma tip de QUALQUER tópico (Lucxs, Lemos, 2%, Envios — pedido 29/10) vira oferta com odd Cloudbet ESTRITAMENTE maior que a da tip (odd Cloudbet > tip e > fair), o bot RESPONDE a tip no próprio tópico pela conta do usuário (Telethon) com jogador/linha/odd/fair/unidades da calculadora + link do jogo na Cloudbet — sem R$ nem botão (cupula.POSTAR_NO_TOPICO). Leitura: tempo real + conferência a cada 2 s (o Telegram perde updates de fórum).
- PLANO: o usuário vai passar para modo AUTOMÁTICO (sem botão) depois de alguns testes — só ligar quando ele pedir explicitamente. Ele pediu: 'confira quantas vezes for necessário a odd e o valor'.
- (antigo) REGRA DA ODD: só oferece se a odd da Cloudbet for MAIOR que a odd da tip (se a tip já é da Cloudbet, basta igual). O "fair" não é usado como corte.
- Lemos: "-" = Under, "+" = Over; link da Cloudbet sem odd = tip da própria Cloudbet.
- Leitura em tempo real: `cupula.py` fica conectado (Telethon, sessao_cupula) numa thread do bot_telegram; ofertas em cupula_estado.json.
- AVISOS: o usuário pediu para tirar TODOS os avisos do bot (bookmaker.SILENCIOSO=True). Só tocam as ofertas com botão; avisos de "não ofereço" vão sem som. Respostas a comandos (painel, abertas, ajuda, depósito) usam forcar=True. A pergunta das 23:55 da 4casters virou fechamento automático (bk._fechar_sozinho).

**Why:** a Cloudbet permite apostar pela API nos termos dela. A Polymarket só funciona com VPN na região do usuário, e eu não automatizo nada que contorne bloqueio geográfico.

**How to apply:**
- Nunca ativar o `bot.py` (Polymarket).
- Nada de robô de navegador em casas sem API.
- Qualquer aposta passa pelo botão até o usuário pedir explicitamente o modo automático.

Relacionados: [[sistema-apostas]], [[taxas-valor-exato]].

**ATUALIZAÇÃO 30/10/2026 — APOSTA MANUAL:** a Cloudbet limitou a conta principal (sub 8ce106ba…). O usuário decidiu apostar MANUALMENTE: cupula.APOSTA_PELO_BOT=False — as ofertas chegam como aviso (odd, valor em R$, calculadora, link do jogo), sem botão; status "avisada"; botões antigos respondem "aposta pelo bot desligada". Recusei ligar o bot a uma 2ª conta Cloudbet (sub 40e75a4f…, chave colada no chat — pedir para apagar): multi-conta para fugir de limite viola os termos. O .env do PC voltou para a chave da conta principal.

**17/11/2026:** SolciaNBA escreve "Cloud / 1u / Min. @1.90 / Stake @1.90": "Min. @" é a odd MÍNIMA, não a da tip. O aviso
"📈 Odd maior" comparava a Cloudbet com o mínimo e saía sempre (+1%, que era a própria odd do print). Agora
`cupula.ler_imagem` ignora "Min. @x" e, em tip da Cloudbet ("Cloud /"), a odd da tip é a do print.
