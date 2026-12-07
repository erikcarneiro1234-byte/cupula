---
name: privado-automacao
description: Mensagens privadas da Cúpula vão pelo bot AUTOMAÇÃO (@relatorio_erik_bot), não pelo @CupulaTips_Bot; respostas lidas pela conta do usuário
metadata:
  type: project
---
Desde 03/11/2026 (`privado.py` no servidor): ❓ tip não entendida, ⏳ pendências (aberta >6h após o jogo, conferir, nao_encontrada <7 dias) e backup diário (04:00, zip em /opt/cupula/backups + arquivo no privado) vão pelo bot AUTOMAÇÃO (token AUTOMACAO_BOT_TOKEN no .env do servidor).

**Why:** o usuário recebe dezenas de ofertas da Cloudbet no @CupulaTips_Bot e perdia os avisos. O AUTOMAÇÃO é lido (getUpdates) pelo bot_telegram.py do PC — por isso o servidor só ENVIA por ele e lê as respostas pela conta do usuário (Telethon); botões não funcionam. Mensagens começam com 🏛 (o PC ignora respostas a elas) e terminam com "ref #xxxxxx" (no privado o id da mensagem é diferente para bot e usuário).

**How to apply:** comandos: g/r/d/mg/mr, "odd 2.55", "1u", apagar, esperar, ignorar; para "não entendi", a aposta escrita (várias linhas = múltipla). No tópico 📊 Resultados, responder a mensagem do resultado com o comando corrige (a mensagem do usuário é apagada, confirmação no privado). Ver [[resultados-cupula]].
- Botões no AUTOMAÇÃO (04/11): pendência tem ✅/❌/↩️/🗑/⏰ e não lida tem 🙈 ignorar. callback "pv:<ref>:<acao>" chega no bot do PC (mesmo token), que faz ssh e escreve em /opt/cupula/cupula_botoes.jsonl; o servidor (privado.processar_botoes, no ler_respostas ~10 s) aplica e responde. Com o PC desligado os botões não funcionam (resposta por texto continua). Reiniciar bot do PC: apagar .bot_telegram_ativo antes.

## 06/12: SEM avisos de pendente — liquida sozinho (regra do Erik)
"Retire esses avisos pra corrigir apostas. Eu não quero corrigir nada na mão; você tem que corrigir tudo sozinho o mais
rápido possível." -> `privado.AVISAR_PENDENCIAS = False`. No lugar: `autolidas.vigiar_pendentes` (thread, a cada 5 min):
tip aberta com motivo de pendente (jogo acabou e as fontes não deram resultado, "não achei o jogo") -> Claude do servidor
com WebSearch/WebFetch procura o resultado; liquida (privado.aplicar) só se DUAS buscas derem o mesmo resultado e placar.
Até 6 tentativas por tip (30 min entre elas), 160 buscas/dia, mais recentes primeiro, reserva 60 chamadas/dia p/ não lidas.
Grava `conferido_web` (placar, dados, fontes) na tip. Não lidas: espera 20 s (era 60) e volta de 15 s (era 60).
Golazo EV+ no privado DESLIGADO (`golazo_ev.AVISAR_PRIVADO = False`): "agora estamos usando o AutoTracker".
- 07/12: AUTO_PENDENTES = False (Erik: "PARE de conferir manualmente, tá gastando todos os meus tokens"; ~260 buscas
  web/24 h, 99 liquidadas). Avisos de pendente continuam desligados. Ligar de novo só com OK dele (gasta o login dele).
