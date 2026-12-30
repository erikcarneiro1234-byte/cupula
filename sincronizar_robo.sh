#!/bin/bash
# 29/12 (dono viaja; Victor continua): traz para o git o CÓDIGO que está no ar do robô do dono (/opt/robo) e da
# Cúpula Auto (/opt/clientes). Só código — nunca .env, tokens, sessões, bancos, cookies ou perfis.
# Uso (Git Bash, na pasta do repositório): ./sincronizar_robo.sh   [CHAVE_SSH=~/.ssh/<sua_chave> ./sincronizar_robo.sh]
set -e
CH=${CHAVE_SSH:-~/.ssh/vps_bot}
SRV=ubuntu@163.176.75.30
cd "$(dirname "$0")"
mkdir -p robo/casas clientes/web
ssh -n -i $CH $SRV "cd /opt/robo && tar cf - --exclude='*.bak*' --exclude='*.antes*' --exclude='__pycache__' *.py casas/*.py requirements.txt 2>/dev/null" | tar xf - -C robo
ssh -n -i $CH $SRV "cd /opt/clientes && tar cf - --exclude='*.bak*' --exclude='*.antes*' *.py web/*.html 2>/dev/null" | tar xf - -C clientes
echo "robo: $(ls robo/*.py | wc -l) arquivos · clientes: $(ls clientes/*.py | wc -l) arquivos"
