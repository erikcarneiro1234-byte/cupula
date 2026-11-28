---
name: feedback-nao-escrever-tips
description: O usuário NÃO quer escrever as tips que o bot não leu; não-lidas ficam numa lista que o Claude resolve em lote
metadata:
  type: feedback
---
Nunca pedir ao usuário para digitar a aposta que o bot não entendeu (03/11: "isso vai me tomar MUITO TEMPO"). Ele também recusou a API do Claude para ler prints (custo: ~120 prints/dia).

**Why:** chegam dezenas de tips por dia; o tempo dele é o recurso escasso. E quando ele escreveu, o bot não entendeu.

**How to apply:** o ❓ no AUTOMAÇÃO agora é só aviso silencioso ("ficou na lista de não lidas"). Quando ele pedir "corrige as não lidas", rodar no servidor `sudo PYTHONPATH=/opt/cupula venv/bin/python testes/nao_lidas.py` (mostra legenda, print e o que o leitor atual entende), ensinar o leitor cada formato novo, publicar com ./atualizar_servidor.sh e rodar de novo com `--registrar`. Quando ele apontar erro com print, corrigir o leitor (não só a tip). Ver [[privado-automacao]].

**25/11/2026: o usuário não quer mais pedir "corrige as não lidas".** `autolidas.py` (thread no serviço, a cada minuto): Claude do servidor (`claude -p`, login dele, sem ferramentas, modelo sonnet) lê legenda+print, só registra se 2 leituras baterem; conversa/repetida -> `ignorada`; dúvida fica na lista (campo `auto` no cupula_privado.json). Sem chave de API. Log "Auto:". Limite 300 chamadas/dia.
