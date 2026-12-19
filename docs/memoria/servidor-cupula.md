---
name: servidor-cupula
description: A Cúpula→Cloudbet roda 24 h num VPS Oracle (São Paulo); como acessar, atualizar e o que fica no PC
metadata:
  type: project
---

Desde 29/10/2026 a parte da Cúpula roda no **VPS Oracle Always Free**:
- região Brazil East (São Paulo), IP 150.230.229.46, VM.Standard.E2.1.Micro, Ubuntu 24.04, swap de 2 GB;
- tem que ficar no Brasil por causa das restrições de região da Cloudbet.

**Acesso:** `ssh -i ~/.ssh/vps_bot ubuntu@150.230.229.46`. A chave fica no PC do usuário.

**No servidor:**
- Pasta `/opt/cupula` (venv), serviço systemd `cupula.service` (Restart=always), log `cupula_servidor.log`.
- Arquivos: cupula.py, cloudbet.py, seguro.py, apresentar.py, ocr_tesseract.py, cupula_servidor.py.
- O `.env` do servidor só tem CLOUDBET_API_KEY, CUPULA_BOT_TOKEN, TELEGRAM_CHAT_ID, TG_API_ID e TG_API_HASH.

**Logins:**
- Telegram: login próprio por QR (`sessao_cupula.session` do servidor). Refazer com `python cupula_servidor.py --login`.
- Bot das ofertas: @CupulaTips_Bot (CUPULA_BOT_TOKEN).
- O token do bot foi colado no chat em 29/10. Recomendei /revoke; ainda não sei se o usuário fez.

**OCR do servidor:** Tesseract com 2 leituras (psm 4 + psm 11). Leva ~10 s por imagem na máquina micro.

**No PC:** bot_telegram com `CUPULA_NO_PC=0` (padrão). Ele não lê a Cúpula; a cada minuto puxa `cupula_estado.json` do servidor por scp (`cupula.baixar_do_servidor`) para o painel saber tipster e cotação. Botões antigos do bot pessoal respondem "agora é no @CupulaTips_Bot".

**Atualizar código:**
1. Editar no PC.
2. `scp` para `/opt/cupula`.
3. `sudo systemctl restart cupula`.

Relacionado: [[sem-aposta-automatica]].
- Painel público da Cúpula (30/10/2026): http://150.230.229.46 — painel_cupula.py gera site/index.html a cada 60 s (chamado no laço _resultados do cupula_servidor.py) a partir de painel_cupula_modelo.html; servido pelo systemd cupula-painel (python http.server porta 80). Porta 80 liberada pelo usuário: Oracle Security List da vcn-20261029-1645 + iptables (regra 5). Tópicos "OCA DO INDIO" e "Oca do indio" = mesmo tipster "Oca do indio" (cupula.MESMO_TIPSTER).

- VM tem CPU muito limitada (steal ~70%, 2 vCPU). Tesseract precisa OMP_THREAD_LIMIT=1 (setado no topo do cupula.py): sem isso um print levava 30-90 s; com, ~4 s por passada. INJURY REPORT já baixado (lesoes/{id}.jpg) não é relido ao reiniciar.

- 03/11/2026: ATUALIZAR O SERVIDOR SÓ COM `./atualizar_servidor.sh` (Git Bash, na pasta do projeto): sintaxe, detecta mudança feita por fora no servidor (md5 em .ultima_atualizacao.md5), regressão com testes/regressao.py (1400 leituras), versões antigas em /opt/cupula/versoes/, volta sozinho se der Traceback, commit no git. `--sim` só mostra. A pasta Bot Nomade é repositório git (branch main; .env, sessões, JSON e prints fora).
- leitor_visao.py (Claude lendo prints, modelo claude-opus-5-5) instalado mas DESLIGADO até existir ANTHROPIC_API_KEY em /opt/cupula/.env; resultado de cada print em <print>.visao.json.

- **03/11 19:10 PERDA DO cupula_tips.json** (ficou com 8 tips): script meu gravando junto com o serviço (mesmo .tmp + _ler devolvia vazio em erro). Corrigido (tmp único, _ler tenta e dá erro, _gravar recusa encolher >10%). Recuperado do backup 17:28 + Telegram + mensagens do tópico Resultados (recupera.py). REGRA: script que GRAVA tips só com `sudo systemctl stop cupula` antes e `start` depois. Em teste com /tmp/rn, setar r.ARQ (senão lê arquivo errado e parece que tips sumiram).

**Claude Code no servidor (04/11):** instalado em ~/.local/bin/claude (ubuntu). Pasta de trabalho ~/cupula-dev (clone git do PC; agora é a fonte principal), deploy local ./atualizar.sh (mesmos passos do atualizar_servidor.sh). CLAUDE.md no repo. Memória copiada para ~/.claude/projects/-home-ubuntu-cupula-dev/memory. Sessão em tmux "claude" com --remote-control "Cúpula (servidor)" via ~/claude-remoto.sh (+ @reboot no crontab). cupula/cupula-painel com OOMScoreAdjust=-900 (servidor tem 1 GB). Pendentes: botões do AUTOMAÇÃO e rotina 08:00 ainda dependem do PC.
- 05/11: PC sincronizado com ~/cupula-dev. Antes de editar no PC: `./puxar_do_servidor.sh` (git bundle do servidor + checkout dos arquivos + .ultima_atualizacao.md5). Deploy pode ser feito pelo servidor: `ssh ... "cd ~/cupula-dev && echo n | ./atualizar.sh --sim"` e `echo s | ./atualizar.sh`. Adicionar remote git no PC foi bloqueado pela permissão (usar o bundle).
- Pendentes de infraestrutura (dependem do usuário): HTTPS (abrir porta 443 na Security List da Oracle; depois Caddy + 150-230-229-46.sslip.io), máquina maior grátis (Ampere A1, criar no console), botões do AUTOMAÇÃO e rotina 08:00 ainda dependem do PC (o bot do PC usa o mesmo token).
- 05/11: painel com HTTPS em https://150-230-229-46.sslip.io — Caddy (apt, /etc/caddy/Caddyfile, certificado Let's Encrypt automático, OOMScoreAdjust=-900); http://150.230.229.46 redireciona (301). Serviço cupula-painel (python http.server) PARADO e desabilitado (volta: systemctl stop caddy; enable --now cupula-painel). iptables: regra 6 = tcp 443 (salvo com netfilter-persistent). Porta 443 liberada pelo usuário na Security List. Máquina A1 (Ampere): "Out of capacity" em SP — usuário tentando de 5 em 5 min (2 OCPU/12 GB).

**Lentidão (14/11/2026):** a VPS é a micro (1 GB, ~75% de CPU "steal", swap cheio). O aviso da Cloudbet saía 2–4 min
depois da tip porque `resultados.conferir` regravava o cupula_tips.json (4 MB) a cada 25 s por tip aberta sem resultado,
segurando `cupula._trava`. Corrigido: a hora da conferência fica só na memória (`_conferida_mem`); tips novas têm
executor próprio (`cupula._exec_tips`); `_marcar_lida` fora do laço do Telegram; cupula_estado.json sem recuo.
Medir atraso: oferta `criada` (BRT) vs tip `recebida` (UTC). Diagnóstico de travas: py-spy em /tmp/s/pyspy.
Parte do atraso NÃO é do bot: o Lucxs encaminha a tip do Chimpa para a Cúpula minutos depois (ex.: 14:37 → 14:44).

**MUDANÇA DE MÁQUINA (16/11/2026):** o bot roda agora na **Oracle A1** (VM.Standard.A1.Flex, 4 OCPU / 24 GB, ARM,
Always Free; conta virou Pay As You Go com alerta de gasto R$1) — **163.176.75.30**, interno 10.0.0.51, mesma chave
~/.ssh/vps_bot, /opt/cupula, serviço `cupula`; site servido pelo **caddy na porta 80 só para a rede interna** (iptables
libera 10.0.0.0/16). A máquina ANTIGA (150.230.229.46, micro) ficou só como porta de entrada: Caddy com https em
150-230-229-46.sslip.io faz reverse_proxy para 10.0.0.51:80 (link do painel não mudou). O bot da antiga está desligado DE
VEZ (unit renomeada para cupula.service.MAQUINA-NOVA-163.176.75.30) — nunca religar (dois bots = conflito no Telegram).
Scripts (atualizar_servidor.sh, puxar_do_servidor.sh, cupula.SERVIDOR) e CLAUDE.md apontam para o IP novo.
Velocidade: ler tips 0,06 s (antes ~0,2–1 s); print comum 1–3 s de OCR. Claude Code do servidor (controle remoto "Cúpula
(servidor)") também está na nova (instalado 16/11 com autorização do usuário; tmux "claude", @reboot no crontab). Na
antiga foi desligado e tirado do crontab (ficou ~/LEIA-MAQUINA-ANTIGA.txt).

**Desempenho (28/11/2026, bot do Track lento):** causas achadas e corrigidas — (1) track_web `_esperar` remontava a planilha de cada página aberta a cada 5 s segurando `T._mudou` (a do Bika: 0,8 s/23 MB) -> agora só remonta quando `T.GRAVACOES` muda e fora da trava; (2) `_parecido` (difflib) recalculado sem parar -> `lru_cache`; (3) "conferir" regravava cupula_tips.json (6,8 MB) a cada rodada -> não grava mais; (4) tip com jogo começado há >4 h conferida a cada 5 min (>12 h ou "conferir": 15 min), antes 25 s; (5) `requests.Session` única em `resultados._get_rede`. Medidor de CPU por linha de execução: `diag.py` (liga criando /opt/cupula/.diag; log "DIAG2"). py-spy foi negado pela permissão.

**Colaborador (28/11/2026):** Vitor tem acesso ao servidor com a chave dele (linha "colaborador-vitor" em ~/.ssh/authorized_keys do ubuntu; tirar o acesso = apagar essa linha). Código no GitHub privado https://github.com/erikcarneiro1234-byte/cupula (remote origin); memória copiada em docs/memoria. Antes de mexer: `git pull` (ele também sobe código); depois de subir: `git push`.

- 30/11: vigia de fora `vigia_externo.py` (systemd cupula-vigia.timer, 2 min, separado do bot): avisa no privado se o serviço parar/reiniciar em loop, batimento >10 min ou limite do Claude; avisa quando volta. Prints do Track guardados em /opt/cupula/track_prints (120 dias; campo "print" na aposta). Resultado com só o 365scores decidindo espera 20 min o Flashscore confirmar (SO_UMA_ESPERA).

**Banco de dados (03/12/2026):** as tips ficam em `cupula_tips.db` (SQLite, `banco.py`, `resultados.BANCO_TIPS = True`): uma linha por tip, gravação só do que mudou e sem uma gravação apagar a de outro processo (cada `_gravar(d)` aplica só o que aquela leitura mudou). O `cupula_tips.json` continua: exportado do banco pelo laço do painel (no máx. 1x/min) e antes do backup — scripts que só LEEM o JSON funcionam (até 1 min atrasado); quem GRAVA tem que usar `r._ler()`/`r._gravar()` (gravar o JSON direto = na próxima partida de um processo o banco é refeito a partir do JSON). Ligar/desligar só com o serviço parado; para desligar, antes `r.exportar_tips(forcar=True)`. O Cúpula Track tem o mesmo pronto e DESLIGADO (`track.BANCO_TRACK`). Teste em cópia: /tmp/s/db (tbanco.py). ATENÇÃO: /tmp/s tinha um resultados.py velho (24/11) que era importado por scripts rodados de lá — renomeado; rode scripts de subpastas (/tmp/s/xx).

**Chave de API da Anthropic (03/12/2026):** o Erik pôs `ANTHROPIC_API_KEY` no .env do servidor (ele mesmo, pelo comando `read -s`; no PowerShell 5.1 NÃO usar aspas duplas dentro do comando ssh: somem). A chave é SÓ RESERVA (pedido dele, 03/12): sempre pelo login; quando o login bate o limite ("hit your limit"), `autolidas.login_estourou` passa 30 min pela chave e tenta o login de novo. leitor_visao (Opus, sempre pela chave) desligado: `VISAO_LIGADA = False`. Chave sem crédito/inválida: 30 min pelo login + aviso no log.

## 06/12: trava do banco de tips
221 "database is locked" em 3 dias (vincular e 2 superodds não planilhadas): a trava ficava segurada até 27 s, mas o
banco em si leva < 1 s. banco.py agora: diferença calculada FORA da trava, JSON montado fora da trava, BEGIN IMMEDIATE
com 3 tentativas, e `faulthandler` grava em /opt/cupula/trava_lenta.log as pilhas de TODAS as threads quando alguém
segura > 5 s (log "trava segurada X s"). Olhar esse arquivo para achar o culpado.
- 06/12: BANCO_TRACK = True (Cúpula Track também no SQLite, cupula_track.db; o JSON é exportação). Script que grava:
  chown também de cupula_track.db*. Rotina do PC "cupula-ensinar-mercados" (a cada 30 min, app aberto) acha não
  lidas/superodds/apostas do Track sem conferência, ensina o leitor, sobe e registra sozinha.

## Leitura de prints pela API (07/12/2026)
O Erik pôs créditos (US$ 20) na conta da chave ANTHROPIC_API_KEY (console.anthropic.com) para tirar os prints do Track do login dele. track_print._claude chama autolidas.api_json direto pelo SDK: Haiku 5.5 primeiro; se _duvida() (sem aposta, sem odd/valor/jogo, sem_suporte) reconfere com Sonnet 5.5 (effort medium). Esquema vai no texto (o JSON garantido da API recusa: "too many parameters"). Sem crédito/chave recusada: aviso no privado (1x/6 h) e volta ao login por 30 min. Teste em 30 prints: 30/30 certos, ~US$ 0,0015 por print (~US$ 5-10/mês). PELA_API=False em track_print desliga. Autolidas (tips não lidas) ainda pelo login.

## Segurança (15/12/2026)
- `sessao_cupula.session` (+ `-journal`) passou de 644 para **600** (dono ubuntu, autorizado pelo Erik). Sem reinício; o SQLite recria o journal com a permissão da sessão (confirmado 600). Só o `cupula` usa essa sessão.
- `autotracker_token.html`: público de propósito (página do favorito do Chrome; não contém token; a API exige a senha de `autotracker_chave.txt`, 600). Resolvido.
- **PENDENTE:** o `/etc/caddy/Caddyfile` contém o valor do cookie que libera `/minha-banca` em texto puro (quem lê o arquivo entra na página). Não alterado; tratar depois (ex.: trocar por autenticação no app ou guardar fora do Caddyfile).
- Segredos já em 600: `.env`, `autotracker_token.txt`, `track_token.txt`, `autotracker_chave.txt`, `.senha_banca`. Backups (`backups/*.zip`) seguem 644.
- **Cúpula AI Shadow (15/12/2026):** instalada com autorização do Erik em `/opt/cupula-ai` (root, só leitura), usuário `cupula-ai` (UID 987), dados em `/var/lib/cupula-ai` (700), unit `cupula-ai-shadow.service` (oneshot, sem rede, só vê os 5 JSON em /cupula-src; nota 0,6 SAFE). **Timer NÃO instalado** — roda só com `sudo systemctl start cupula-ai-shadow`. 1ª execução: 11 s, ok, sem efeito nos serviços. Relatórios em docs/cupula_ai_270/. Para parar/remover: `systemctl stop` + apagar unit/usuário; não mexe na Cúpula original.
- **Cúpula AI 2.8.1 (15/12/2026, 13:09):** instalada (Learning Real: interpreta divergencias.json pelo formato de resultados.descricao). Backup da 2.7 + rollback testado em `/var/backups/cupula-ai/2.7-20261215-130912/rollback.sh` (código antigo também em /opt/cupula-ai.prev-2.7). Timer continua NÃO instalado. 1ª execução real: 144/147 divergências interpretadas; maior problema = chance_dupla (26% de divergência). Relatório: docs/cupula_ai_280/PRIMEIRA_EXECUCAO_2.8.md.
- **Cúpula AI: auditoria + timer (15/12/2026, 13:27):** pacote `docs/cupula_ai_280/CUPULA_AI_281_AUDITORIA.zip` (código exato, 164 testes OK no servidor). Timer de 30 min PREPARADO e NÃO ativado: scripts em `/home/ubuntu/cupula-ai-timer/` (ativar_timer.sh / desligar_timer.sh / acompanhar.sh, plano de 7 dias no ZIP). Chance dupla: bug comprovado no leitor original (resultados.py ~3640-3647: "Chance Dupla↵Empate ou X" vira 12 sem empate, a regex gruda as palavras antes de "Empate"); 25 tips já trocadas pela 2ª leitura, 3 ainda com leitura errada (+2,58u a mais no lucro). NÃO corrigido (espera decisão do dono).
- **Custo da chave de API (15/12/2026):** o dono foi cobrado US$ 15,02 (fatura mensal da API, R$ 86,96) — mês em US$ 25 (Sonnet 20, Haiku 4,9, Opus 2,1). O contador do bot ("Auto: API em ...") ERRA para baixo: zera a cada reinício (use o console, não o log). Causa: track_print mandava ao Sonnet todo print do Haiku sem VALOR (915 de 985 reconferências desde 08/12). Desde 15/12 só "sem odd"/sem aposta/mercado sem tipo vão ao Sonnet; valor faltando = padrão de contas. Previsão: US$ 0,30-0,50/dia. Antes de trabalho grande/caro, avisar o dono do custo.

## Serviço cupula-resultados (19/12/2026)
- `resultados_servidor.py` (systemd `cupula-resultados`): conferência green/red + postar no grupo (postar_fila), aba Ao vivo
  (painel_cupula.ao_vivo), painel público/exportar JSON (painel_cupula.vigiar), vigia que reinicia se a conferência parar
  (batimento.txt). Saiu do `cupula` porque o processo único ficava 70-95% com o GIL ocupado e o robô de apostas levava 5-8 s.
- `cupula` continua: Telegram (escutar), registrar/planilhar, robôs, autolidas, vigias do Victor, botões, ponte.
- Trava das tips entre processos: `cupula.trava_entre_processos()` (flock em /opt/cupula/cupula.lock), ligada nos dois.
- Ponte 127.0.0.1:8791 (`cupula.ligar_ponte`): o cupula-resultados (CUPULA_PONTE=1) responde/edita no grupo PELA CONTA
  através do cupula. Tópicos lidos do grupo vão para `cupula_topicos.json` (salvar_topicos/carregar_topicos).
- `postar_fila` tem flock próprio (postar.lock, sem esperar): só um processo posta por vez (track/privado também chamam).
- Os atualizar (PC e servidor) reiniciam `cupula cupula-resultados cupula-track`. Voltar ao antigo:
  RESULTADOS_SEPARADO = False no cupula_servidor.py + `sudo systemctl disable --now cupula-resultados`.
