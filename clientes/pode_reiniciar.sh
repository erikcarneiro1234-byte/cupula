#!/bin/bash
# 30/12 (dono: "essas coisas precisam ser corrigidas agora pra não termos problema com clientes novos"):
# sai 0 só quando dá para reiniciar o painel/robô dos clientes sem derrubar nada de cliente:
# nenhuma janela de conectar aberta ou abrindo, nenhum login sendo conferido, nenhuma aposta na fila,
# nenhuma nova tentativa esperando (31/12: o reinício das 13:45 cancelou a última ida da 1win do Bika).
# Uso: until /opt/clientes/pode_reiniciar.sh; do sleep 10; done; sudo systemctl restart cupula-clientes
P=/opt/clientes
[ -e $P/.janelas ] && { echo "janela aberta: $(cat $P/.janelas)"; exit 1; }
[ -e $P/.conferindo ] && { echo "conferindo login"; exit 1; }
pgrep -f "x11vnc -display :1[0-9][0-9]" >/dev/null && { echo "x11vnc aberto"; exit 1; }
f=$(/opt/robo/venv/bin/python -c "import sqlite3;print(sqlite3.connect('$P/clientes.db').execute(\"select count(*) from apostas where status='fila' or (status='erro' and msg like '%🔁 tento de novo em%' and quando > strftime('%s','now') - 400)\").fetchone()[0])")
[ "$f" != 0 ] && { echo "aposta na fila: $f"; exit 1; }
exit 0
