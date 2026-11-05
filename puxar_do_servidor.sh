#!/usr/bin/env bash
# Traz para o PC a versão do código que está no servidor (~/cupula-dev é a fonte principal desde 04/11/2026).
# Rode no Git Bash, na pasta do projeto, ANTES de editar no PC:   ./puxar_do_servidor.sh
# Não apaga nada: só troca os arquivos que mudaram no servidor e faz um commit "Sincroniza o PC com o servidor".
set -euo pipefail
cd "$(dirname "$0")"
SRV=ubuntu@150.230.229.46
CHAVE=~/.ssh/vps_bot
ARQS=(apresentar.py bilhete.py cloudbet.py cupula.py cupula_servidor.py leitor_visao.py lesoes.py ocr_tesseract.py
      painel_cupula.py painel_cupula_modelo.html privado.py resultados.py seguro.py atualizar.sh CLAUDE.md
      testes/nao_lidas.py testes/regressao.py testes/rotina_diaria.md)

if [ -n "$(git status --porcelain -- "${ARQS[@]}")" ]; then
  echo "Há mudanças não salvas no PC nesses arquivos. Faça commit (ou desfaça) antes de puxar:"; git status --short -- "${ARQS[@]}"; exit 1
fi
TMP=$(mktemp -d)
ssh -n -i "$CHAVE" "$SRV" "cd ~/cupula-dev && git bundle create /tmp/cupula_pc.bundle main >/dev/null 2>&1"
scp -q -i "$CHAVE" "$SRV:/tmp/cupula_pc.bundle" "$TMP/b.bundle"
git fetch -q "$TMP/b.bundle" main
mudou=$(git diff --name-only HEAD FETCH_HEAD -- "${ARQS[@]}")
if [ -z "$mudou" ]; then echo "PC já está igual ao servidor."; rm -rf "$TMP"; exit 0; fi
echo "Vindo do servidor:"; echo "$mudou"
git checkout FETCH_HEAD -- $mudou
git commit -q -m "Sincroniza o PC com o servidor (~/cupula-dev)" -- $mudou
# o script de atualização do PC passa a saber que o que está no ar é esta versão
md5() { md5sum < "$1" | cut -c1-32; }
for f in apresentar.py bilhete.py cloudbet.py cupula.py cupula_servidor.py leitor_visao.py lesoes.py ocr_tesseract.py \
         painel_cupula.py painel_cupula_modelo.html privado.py resultados.py seguro.py; do echo "$(md5 "$f") $f"; done > .ultima_atualizacao.md5
rm -rf "$TMP"
echo "Pronto: PC igual ao servidor."
