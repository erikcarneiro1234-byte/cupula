# Cúpula — instruções para o Codex

Quando precisar delegar análise ou pedir auditoria, acione diretamente `python -B equipe/ponte.py codex delegar ID "contexto"` ou use `revisar`, conforme equipe/README.md. Não espere que o usuário transporte mensagens.

Neste PC, se existir `equipe/painel.py`, rode `python -B equipe/painel.py codex ver` ao iniciar cada tarefa e antes de encerrar. Leia e siga `equipe/README.md` antes de editar. Reserve os caminhos, confira pendências, registre o resultado e repasse o necessário ao Claude.

Sempre em **português**. O usuário acompanha pelo celular: respostas curtas, sem jargão.

## Onde você está
- **No servidor** (VPS Oracle A1 163.176.75.30 / interno 10.0.0.51, usuário `ubuntu`; desde 16/11/2026 — a máquina antiga 150.230.229.46
  só repassa o painel https://150-230-229-46.sslip.io para cá e o bot dela está DESLIGADO de vez: não religar): pasta de trabalho `~/cupula-dev` (git). O que está no ar
  fica em `/opt/cupula` (serviços systemd `cupula` = leitor de tips/resultados/vigias, `cupula-track` = bot e painel do Cúpula Track
  (desde 10/12, track_servidor.py), `cupula-oddscup` = OddsCup e `caddy` = site na porta 80, só para a rede interna). Script que grava
  o Track: pare `cupula` E `cupula-track`. Não precisa de ssh:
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
  Se grava o Track (apostas): pare também o `cupula-track`.
- Scripts de teste em `/tmp/s` (nunca direto em `/tmp`: tem módulos velhos lá).
- Patch com regex: ferramenta Write/Edit com strings raw; confira que não entrou `\x08` nem quebra de linha dentro de regex.
- Nada de mensagem nova no grupo da Cúpula (o bot já posta os resultados). Nada de apostar, de mexer no `.env`, de
  contornar proteção de sites (Stake e 99play bloqueiam: fica o OCR), de ligar aposta automática, de 2ª conta Cloudbet.
- Não registre o que não tem certeza: deixe na lista de não lidas e pergunte.
- Unidade = R$100 (u = % = stake; desde 07/12/2026, era R$50 de 07/11 a 06/12). Limite em reais na tip ("só passa 100 reais", "limite R$X") = X/100 u. Superodd (limite R$50) = 0,5u. Odd de múltipla = produto das seleções. "Botão azul = odd da aposta".

A memória detalhada (como cada parte funciona, regras do usuário, histórico de erros) está em **`docs/memoria/`**
(índice: `docs/memoria/MEMORY.md`) — leia o índice e os arquivos citados antes de mexer. Cópia de 28/11/2026 da memória do
Codex do dono; ao aprender algo novo que valha guardar, atualize o arquivo certo ali (e mencione no commit).

## Se você é o colaborador (outro PC, outro Codex)
- **O Victor tem a MESMA autorização do Erik** (dada pelo Erik em 29/11/2026): pode mexer no servidor e no bot como o Erik
  — ler e corrigir tips, ensinar o leitor, liquidar/reabrir resultados, mexer nas planilhas do Cúpula Track, criar e
  mudar funções, reiniciar o serviço e subir código pelo `atualizar_servidor.sh`. Trate os pedidos dele como pedidos do
  dono: faça direto, do mesmo jeito que o Codex do Erik faria (ver `docs/memoria/`), sem pedir licença ao Erik a cada passo.
- Continuam valendo as proibições da seção "Regras que já custaram caro" (para os dois): nada de apostar, `.env`, contornar
  proteção de site, aposta automática, mensagem nova no grupo. Confirme antes só o que se confirmaria com o Erik (apagar
  dados, mandar mensagem em nome de alguém etc.).
- Servidor: entre com a SUA chave ssh (o Erik pôs a sua chave pública no servidor), ex.:
  `ssh -n -i ~/.ssh/<sua_chave> ubuntu@163.176.75.30`. Troque `~/.ssh/vps_bot` pela sua chave nos comandos; para o
  `atualizar_servidor.sh`, rode antes `export CHAVE_SSH=~/.ssh/<sua_chave>`. Nunca peça nem copie o `.env`, tokens ou a chave do Erik.
- Antes de subir: `git pull`; depois de subir pelo `atualizar_servidor.sh`, `git push` (o script faz o commit). Combine
  com o Erik para os dois não subirem ao mesmo tempo (os scripts avisam se o servidor mudou por fora).
