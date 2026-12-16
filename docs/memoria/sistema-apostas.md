---
name: sistema-apostas
description: "Visão geral do sistema de controle de apostas montado na pasta Bot Nomade (planilha, painel, bot do Telegram, tipsters)"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-10-01T23:41:49.446Z
---

Sistema montado em 30/09–01/10/2026 (usuário aposta MANUALMENTE; não quer aposta automática — ver [[sem-aposta-automatica]]):
- Planilha `C:\Users\PC\Desktop\Saldo da Gringa.xlsx` (caminho fixo; NÃO mover — usuário pediu para desfazer quando movi pro OneDrive). Estendida até 30/11/2026 em 21/10 (7 casas por dia a partir de 21/10, com Overtime): estender de novo antes do fim.
- `atualizar_planilha.py` agendado 23:55 (tarefa "Atualizar Saldo da Gringa"): grava saldos, manda relatório no Telegram, pergunta saldo da Bookmaker.
- `bot_telegram.py` (inicia com o Windows via Startup): prints da Bookmaker (OCR do Windows), comando `painel` (imagens p/ iPhone), atualização ao vivo a cada 5 min (:00/:05/:10…).
- Painel `C:\Users\PC\Desktop\Painel.html`, visual em `painel_modelo.html` (lido a cada geração).
- Casas: Polymarket (só leitura; usuário precisa de VPN p/ apostar lá — não automatizar), Kalshi, Sx.bet, Limitless, Predict (API), Bookmaker (manual/print), Overtime (desde 21/10/2026: on-chain na Optimism, `overtime.py`, conta 0xfAe4…2c82; API oficial da Overtime exige chave só p/ empresas). 4casters: login e-mail/senha, sem API → casa MANUAL (bookmaker.CASA = "4casters": saldo perguntado às 23:55, apostas por print — leitor de print da 4casters ainda não feito, falta print de exemplo). Depósitos 21/10: Overtime $393,56; 4casters $5 + $393,88. Em 21/10/2026 o usuário mandou DESATIVAR todas as outras casas (Polymarket, Kalshi, Sx, Limitless, Predict, Bookmaker): saíram de CASAS/fontes (ficam em CASAS_DESATIVADAS), planilha só tem linhas de Overtime e 4casters a partir de 21/10, painel esconde os cards delas (histórico continua). Em 26/10/2026 POLYMARKET e KALSHI foram REATIVADAS (Kalshi: depósito inferido 4,45; planilha agora 4 linhas/dia Overtime, 4casters, Polymarket, Kalshi de 26/10 a 30/11, linhas 138–281, Resumo usa $281). Detalhe Polymarket (CASAS, fontes_apostas, abertas.atualizar, painel.ATIVAS; depósito inferido 273,11). Para reativar outra casa, repetir esses 4 pontos + linhas na planilha. Saques sem aviso aparecem como queda de saldo sem apostas: conferir on-chain (ex.: Overtime -342,61 em 23/10). Valores em US$; painel mostra R$ com dólar fixo em 5.
- Tipsters: 3 canais (Peixe Nômade, Peixe Caçador - FUTEBOL, Peixe Caçador - AMERICAN DREAM); ver [[tipsters-cruzamento]] e [[reacoes-nas-tips]].
- Depósitos/saques: `depositos.py` + `depositos.json`; somados ao saldo inicial do dia na planilha (fórmula "=IF(...)+104.32") para não virar lucro. Registro pelo bot: "deposito 104,32 kalshi" / "saque 50 sx". 1º registrado: Kalshi +$104,32 em 01/10/2026 17:05.
- Data de corte: apostas antes de 01/09/2026 não entram (`relatorio.DATA_CORTE`); usuário pediu para excluir as de jun/jul (sem método, antes de seguir os grupos). As 22 apagadas têm backup em scratchpad, não no projeto.
- `vigia_bot.py` (aberto pelo "Ligar bot Telegram.vbs", cópia na pasta Startup) mantém o bot rodando e religa se cair; motivo das quedas em `bot_quedas.log`. O bot caiu sem log em 01/10 ~19:15 (causa desconhecida) — por isso o vigia. Para reiniciar o bot: matar só o processo bot_telegram.py; o vigia religa em ~30 s.
- Reinício do bot é necessário quando muda código Python que ele importa (o modelo HTML não).
- Arquivos JSON e a planilha são gravados de forma atômica (`seguro.py`); em 10/10 o abertas_cache.json virou zeros (PC desligou gravando) e o painel ficou parado 11 dias sem ninguém notar.
- Em 23/10/2026 o usuário parou de usar a planilha e o relatório: `relatorio.MANDAR_RELATORIO_TELEGRAM = False`. Ele usa só o painel. A planilha continua sendo gravada às 23:55 porque o painel tira dela os fechamentos diários (saldo por dia, P/L por dia, depósitos) — não remover sem trocar essa fonte.

- Unidade do usuário = R$50 (1u = 1% = stake), cupula.UNIDADE_BRL. Histórico: R$50 até 02/11, R$100 de 03/11 a 06/11, R$50 de 07/11 a 06/12, R$100 de 07/12 a 15/12, R$50 de novo desde 16/12/2026 ("toda a minha stake na cupula será de 50 reais"). Na troca mexer em: cupula.UNIDADE_BRL, ivibet_peixe.UNIDADE_DONO, ht_relatorio.REAL_POR_U, prompts de autolidas.py e corretor.py, e a unidade do dono no Track (usuarios[dono].unidade). Tips e apostas já registradas guardam o valor da época (não recalcular).
- MINHA BANCA (07/11/2026): página só do dono em https://150-230-229-46.sslip.io/minha-banca/ (basicauth no Caddy 2.6 — diretiva `basicauth`, não `basic_auth`; usuário dono, senha em /opt/cupula/.senha_banca, mandada pelo AUTOMAÇÃO, nunca no chat). banca.py + banca_modelo.html; dados em /opt/cupula/banca.json. TUDO MANUAL (usuário pediu: nada de saldo automático, nem Cloudbet): comandos soltos no AUTOMAÇÃO "saldo stake 1500", "deposito 99play 300" (tira do banco), "saque velvet 200", "banca", "desfazer". Aba 💰 no painel só aparece no aparelho que abriu a página (localStorage cupula-dono).
