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

## 30/12 (noite) — lucro do painel, stop do dia, Thunderpick e múltiplas (pacote 3012i)
- **Lucro**: o painel copiava o resultado da mesma tip no Track de OUTRA pessoa (19 de 99 fechadas no Soler; painel -421, Track +139). Agora `clientes/ganhos.py`
  usa o Track do próprio cliente (ev_id `cli<cliente>:<id>`), com a conta e o dia da página do Track (dia do JOGO); sem linha no Track dele, usa a tip do dono.
- **"Parar se perder no dia"** (`stop`) existia no painel e nada olhava: `perdeu_hoje`/`no_stop` em robo_cli (decidir e EV+), 0 = não parar, aviso 1x por dia.
- **Tip no Track**: `_top_sel` cortava no último " - " e mandava só "1º período"/mercado da 2ª perna -> múltipla não fechava ou perdia o tempo. Agora a múltipla vai
  inteira ("Múltipla") e o tempo fica junto do mercado. track_robo: `_arrumar_textos` (conserta as pendentes ao ligar) e `_irmas` (mesma tip já decidida
  para outra pessoa -> mesmo resultado, só aposta do robô dos clientes, pendente, sem resultado à mão). track_print.leitura_robo exige o período escrito.
- **Thunderpick**: abas têm data-testid `<grupo>-tab` (groupIds de /api/markets/<jogo>) e quadros `market-<ids>`; a página só desenha o que está na tela -> `_tp_abrir`.

## 31/12 — Thunderpick "0 seleções" e ensaio
- O site lembra se o painel do bilhete ficou fechado; fechado, os `delete-button-*` não existem na tela e clicar de novo na odd TIRA a seleção. `_tp_painel` abre antes; a verdade do bilhete é `localStorage['thp.betSlip'].ids` (`_tp_no_bilhete`). Teste: testes/clientes_thunderpick_painel.py.
- `testes/ensaio_bilhetes.py`: monta bilhetes das tips recentes nas casas, em navegador vazio (nenhuma conta), e nunca clica em apostar. Rodar antes de subir mudança no apostador.

## Saldo no painel (02/01/2027)
- Antes só mudava quando o robô montava aposta na casa: sem aposta = sem saldo (a Thunderpick nunca mostrava), e depois de um green, depósito
  ou aposta na mão ficava velho. Além disso, na Ivibet o saldo de um cliente podia ir para o painel de outro (IV.ULT_SALDO é um só para todos).
- Agora a conferência de sessão (`sessao.ler_saldo`, ~40 min por conta) também lê o saldo; lê logo depois de conectar, de "Já depositei" e de
  aposta em que o bilhete não mostrou o saldo (coluna `saldo_ver`). Leituras que não batem (bônus no topo) não são gravadas: o registro diz
  "logada saldo? ...". 0,00 em quem tinha dinheiro só vale na 2ª leitura. Contas do modo teste, pausadas ou deslogadas não são conferidas.
