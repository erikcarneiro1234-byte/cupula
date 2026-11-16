# Cúpula — instruções para o Claude

Sempre em **português**. O usuário acompanha pelo celular: respostas curtas, sem jargão.

## Onde você está
- **No servidor** (VPS Oracle A1 163.176.75.30 / interno 10.0.0.51, usuário `ubuntu`; desde 16/11/2026 — a máquina antiga 150.230.229.46
  só repassa o painel https://150-230-229-46.sslip.io para cá e o bot dela está DESLIGADO de vez: não religar): pasta de trabalho `~/cupula-dev` (git). O que está no ar
  fica em `/opt/cupula` (serviços systemd `cupula` = bot/resultados/painel e `caddy` = site na porta 80, só para a rede interna). Não precisa de ssh:
  rode os comandos direto. Python do bot: `cd /opt/cupula && sudo PYTHONPATH=/opt/cupula PYTHONDONTWRITEBYTECODE=1 venv/bin/python ...`
- **No PC** (Windows, pasta `C:\Users\PC\OneDrive\Documentos\Bot Nomade`): o servidor é acessado por
  `ssh -n -i ~/.ssh/vps_bot ubuntu@163.176.75.30`.

## Para colocar código no ar
- No servidor: `./atualizar.sh` (`echo n | ./atualizar.sh --sim` antes; `echo s | ./atualizar.sh` para subir).
- No PC: `./atualizar_servidor.sh` (Git Bash). Os dois detectam se o outro mudou o que está no ar.
- Rode o `--sim` antes de mexer no leitor e só suba se mudaram apenas as leituras que você quis mudar.
- Arquivo .py novo: acrescente na lista `ARQS` dos DOIS scripts.

## Regras que já custaram caro
- Script que GRAVA tips: `sudo systemctl stop cupula` antes e `start` depois (gravação concorrente já truncou o arquivo).
- Scripts de teste em `/tmp/s` (nunca direto em `/tmp`: tem módulos velhos lá).
- Patch com regex: ferramenta Write/Edit com strings raw; confira que não entrou `\x08` nem quebra de linha dentro de regex.
- Nada de mensagem nova no grupo da Cúpula (o bot já posta os resultados). Nada de apostar, de mexer no `.env`, de
  contornar proteção de sites (Stake e 99play bloqueiam: fica o OCR), de ligar aposta automática, de 2ª conta Cloudbet.
- Não registre o que não tem certeza: deixe na lista de não lidas e pergunte.
- Unidade = R$50 (u = % = stake; desde 07/11/2026). Odd de múltipla = produto das seleções. "Botão azul = odd da aposta".

A memória detalhada (como cada parte funciona, regras do usuário, histórico de erros) está nos arquivos de memória do
Claude deste projeto — leia `MEMORY.md` e os arquivos citados antes de mexer.
