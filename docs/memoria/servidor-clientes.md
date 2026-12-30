---
name: servidor-clientes
description: Cúpula Auto (clientes) roda desde 30/12/2026 numa máquina própria (147.15.70.168 / 10.0.0.61), ligada à principal por sshfs + túnel
metadata:
  type: project
---
Desde 30/12/2026 11:09 o sistema dos clientes (painel, robô, bot do Telegram, noVNC) roda na máquina **cupula-clientes**
(Oracle São Paulo, AMD VM.Standard.E5.Flex 2 OCPU / 24 GB, ~US$60/mês; IP público 147.15.70.168, interno 10.0.0.61).
A principal (cupula-a1, ARM grátis) ficou só com o robô do dono e a Cúpula. Motivo: carga 35 em 4 núcleos e
"Out of host capacity" ao tentar aumentar a ARM (todos os fault domains).

- Entrar: `ssh -n -i ~/.ssh/vps_bot ubuntu@147.15.70.168`. Python: `/opt/venv/bin/python` (x86; NÃO /opt/robo/venv).
- `/opt/robo` (só leitura) e `/opt/cupula` (leitura e escrita: robo_fila, fila_robo) são a pasta da principal por sshfs
  (serviços montar-robo e montar-cupula, chave ~/.ssh/id_main autorizada na principal). Os serviços dos clientes dependem deles.
- Caddy da principal: /cliente/api -> 127.0.0.1:18390 e /cliente/vnc -> 127.0.0.1:16090, que o serviço `tunel-painel` da
  máquina nova abre (ssh -R). A página /cliente/ (web/index.html) continua sendo servida da principal (/opt/clientes/web lá):
  ao mudar o visual, copiar o index.html para as DUAS.
- Subir código dos clientes: para a máquina NOVA (/opt/clientes), com o mesmo pode_reiniciar.sh. Os serviços cupula-clientes*
  e clientes-vnc da principal estão parados e desabilitados (não religar: Telegram e sessões das casas em dobro).
- **NUNCA abrir um .db de /opt/cupula nesta máquina, nem com mode=ro** (30/12): a trava do SQLite não atravessa o sshfs e abrir o banco em WAL
  refaz o -shm em uso -> o Track perdia linhas já gravadas (13 pedidos do robô das 11:07 às 16:23) e os serviços da principal caíam com SIGBUS.
  Ler o `cupula_track.json` (exportado ~1x/min); gravar só pelas filas (robo_fila, fila_robo). Teste: testes/clientes_track_json.py.
- O IP das casas abertas sem proxy mudou para 147.15.70.168 (alguma pode pedir login de novo).

**Why:** separar os clientes do robô do dono (um não deixa o outro lento) e caber 10+ clientes.
**How to apply:** todo deploy/teste dos clientes é na máquina nova; aumentar a AMD é na própria tela de Edit (tem vaga).
