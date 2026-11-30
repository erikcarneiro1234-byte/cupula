---
name: relatorio-metodo-ht
description: ht_relatorio.py manda no privado AUTOMAÇÃO imagem+texto do Método HT quando fecha cada horário (para o usuário repassar no WhatsApp)
metadata:
  type: project
---
Desde 27/11/2026: `ht_relatorio.py` (chamado ~1 min no laço do cupula.py). Agrupa `resultados.tripla_ht` por horário de início; quando todas do horário estão decididas (ou 6h depois do início) manda PNG (PIL, DejaVu) + texto puro com *negrito* de WhatsApp: cada aposta, horário, dia e acumulado desde 23/11 (u e ROI). Estado em cupula_privado.json `ht_horarios`.

**Why:** o usuário repassa no grupo do WhatsApp da Cúpula; automatizar o WhatsApp pessoal dele foi descartado (risco de ban).

**How to apply:** não mandar direto no WhatsApp nem no grupo do Telegram. Ver [[privado-automacao]].

**Vigia de gol (27/11):** `ht_relatorio.vigiar_gols` (~20 s no laço): tripla HT aberta, jogo ao vivo no 1º tempo e o time da tripla na frente sem sofrer (1x0) -> RESPONDE a tip no Envios Cúpula ("GOL DO X… buscar Over 1.5 gols no 1º tempo @2+"). Um aviso por tip (`gol_ht_avisado` na tip). Exceção pedida pelo usuário à regra de não postar no grupo: só respostas a tips de tripla HT.

**Surebet + link (27/11):** o aviso de gol traz a conta da proteção (tripla = % da tip × R$100; Over 1.5 HT P = S×T/O para @2,00/2,20/2,50; garante S×T−S−P) e o link do jogo na Bingo em Casa (`bingo.py`: lista do fornecedor Betby, api-j-c7818b61-624.sptpub.com, respostas gzip; o usuário AUTORIZOU esse acesso em 27/11; o site bingoemcasa18.com fica atrás do Cloudflare e não é acessado). O link é buscado assim que a tripla chega (até 3 h antes), em paralelo, e fica em memória.

**Página pública (27/11):** https://150-230-229-46.sslip.io/metodo-ht/ — modelo `metodo_ht.html` (no ARQS) copiado para /opt/cupula/site/metodo-ht/index.html + dados.json regravados por `ht_relatorio.pagina()` (a cada ~1 min, só se mudou). Triplas/duplas/todas, lucro u, ROI, gráfico acumulado, por dia, por horário, lista. Sem nome de membro.

- 30/11: vigia da odd (`vigiar_odd_ht`): depois do aviso de gol, lê o Over 1.5 do 1º tempo AO VIVO na Pinnacle (API guest, markets/live/straight) e responde a tip quando a odd SOBE a @1.85 ou mais (PINNA_AVISO; o usuário corrigiu: "só quando chegar a 1.85 no mínimo"). Guarda a série minuto x odd em tip["pinna_ht"] para medir o atraso da Pinnacle sem login (~30 min segundo o usuário) — conferir depois.
- 30/11: gol do NOSSO time antes do aviso -> passa para a próxima linha (2x0 = Over 2.5 HT, 3x0 = Over 3.5 HT); gol do outro time = para. Linhas avisadas em tip["odd_ht_linhas"]; série com a linha em pinna_ht.
