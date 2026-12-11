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
- **Correção por frase (11/12, corretor.py):** dono pediu "entender QUALQUER comando de correção, como eu mando pra você". Mensagem solta no AUTOMAÇÃO (texto/print/encaminhada, juntadas se chegam em 6 s) ou resposta que os comandos curtos não entendem -> Claude (claude-opus-5-5, ferramentas buscar/ver/simular/propor/perguntar/responder/anotar_para_claude) -> proposta "✏️ Correção" com ref; "sim" (ou botão ✅ Aplicar) aplica: tip muda campos e refaz a conferência (reaberta: apaga o resultado postado; liquidada: edita), aposta do Track muda campos (vai para "mao"). Banca ("saldo stake 1500") continua antes. Conversas em /opt/cupula/corretor_conversas (3 dias).
- **Ler sempre /opt/cupula/cupula_pedidos_claude.jsonl**: o corretor anota ali o que precisa de CÓDIGO (ensinar o leitor). Corrigir no leitor e esvaziar o arquivo.
- Teste do corretor no servidor: `cd /opt/cupula` com PYTHONPATH=/tmp/s/cor; NUNCA copiar resultados.py para a pasta de teste (ele lê o banco da pasta dele -> 0 tips).
