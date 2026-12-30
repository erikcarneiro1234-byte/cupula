---
name: inicializacao-pc
description: "Como o PC abre os programas e o bot ao ligar (tarefas agendadas, não pasta Inicializar) e o trojan removido em 09/12/2026"
metadata:
  node_type: memory
  type: project
  originSessionId: cbccd223-8a30-4cf7-8e5d-fbb4d5f94c39
  modified: 2026-12-09T11:36:52.900Z
---

Desde 09/12/2026 o PC NÃO usa mais a pasta Inicializar: os arquivos foram para `C:\Users\PC\AutoInicio` e rodam por tarefas agendadas
"ao entrar no Windows": **"Cupula - Abrir programas"** (INICIAR-PC.bat: Claude, WhatsApp, Telegram, Multilogin, perfis do Chrome) e
**"Cupula - Bot Telegram"** (Ligar bot Telegram.vbs -> vigia_bot.py). Em 09/12 a pasta Inicializar não rodou.

Em 09/12/2026 foi achado e removido um trojan (TrojanDownloader:VBS/Donut + minerador gtservices.exe/WinRing0) instalado em 18/11/2026
11:37, provavelmente pelo Photoshop pirata (`C:\Dumper` "adobe pack", PHOTOSHOP CS6 na Área de Trabalho). Ele criava tarefas falsas
(DriverUpdate, GraphicsCardEngineupdater, MicrosoftdriverUpdate), pastas C:\diagnostics, C:\cache, C:\rescache, C:\runtime, C:\perfdata,
%APPDATA%\Sound e exceções do Defender na política (HKLM\SOFTWARE\Policies\Microsoft\Windows Defender\Exclusions\Paths). Tudo removido.

**Why:** se algo parar de abrir ao ligar ou voltar tarefa com nome "Microsoft/driver/update" rodando .vbs, é reinfecção.
**How to apply:** conferir essas tarefas/pastas; exceções legítimas do Defender são só Multilogin e C:\Users\PC\mlx.

- 22/12 (dono: "coloca pra abrir sozinho"): tarefa agendada **"Cupula - Robo de apostas"** (ao entrar no Windows) -> C:\Users\PC\AutoInicio\Ligar robo apostas.vbs: espera 60 s, só abre iniciar_bot.bat (minimizado) se não houver python bot.py rodando. Testado: não duplica e liga quando está desligado.

23/12/2026: tarefa "Cupula - Placar ESPN" (ao entrar no Windows) roda C:\bot_superodds_amigo\espn_pc.py com pythonw: SÓ lê o placar ao vivo da NBA na ESPN a cada 5 s e manda para /opt/cupula/modelo_nba/live_box.json (ESPN dá 403 no servidor). Não aposta. Log espn_pc.log. PC desligado = live cai para o Basketball Monster (~1 min). O robô de apostas em si roda no servidor (tarefa "Cupula - Robo de apostas" do PC está DESATIVADA).
