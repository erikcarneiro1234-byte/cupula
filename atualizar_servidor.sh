#!/usr/bin/env bash
# Atualiza o servidor da Cúpula com o código desta pasta, com segurança (03/11/2026).
#
#   ./atualizar_servidor.sh            confere, testa, pergunta e atualiza
#   ./atualizar_servidor.sh --sim      só mostra o que mudaria (não mexe em nada)
#   ./atualizar_servidor.sh --forcar   atualiza mesmo se o servidor foi mudado por fora
#
# Passos:
#  1. sintaxe dos .py
#  2. o servidor mudou por fora desde a última atualização (outra sessão, cópia na mão)? -> para e avisa
#  3. sobe só o que mudou para uma pasta de teste no servidor
#  4. regressão: relê todas as tips guardadas com o código atual e com o novo, e mostra o que mudou
#  5. guarda a versão atual em /opt/cupula/versoes/<data>, copia, reinicia
#  6. se o serviço não voltar ou der erro grave (Traceback) nos primeiros 40 s -> volta a versão anterior sozinho
#  7. anota o que foi para o servidor e faz um commit no git
set -uo pipefail
cd "$(dirname "$0")"

SRV=ubuntu@163.176.75.30
CHAVE=${CHAVE_SSH:-~/.ssh/vps_bot}  # colaborador: export CHAVE_SSH=~/.ssh/<sua_chave>
OPT=/opt/cupula
# 30/11: duas atualizações juntas (Victor e Erik às 23:40 de 29/11) usavam a MESMA pasta /tmp/cupula_novo e uma
# subiu os arquivos da outra. Agora cada uma tem a sua pasta e só uma atualização roda por vez (trava no servidor).
ID=$(date +%s)_$$
NOVO=/tmp/cupula_novo_$ID
TESTES=/tmp/cupula_testes_$ID
TRAVA=/tmp/cupula_atualizando
REG=.ultima_atualizacao.md5   # md5 de cada arquivo como ficou no servidor na última atualização
ARQS=(relatorio_dia.py avisos_robo.py fechamento.py resultados_servidor.py fila_codex.py raiox.py bmonster.py aposta_auto.py aposta_auto_at.py aguas.py aguas_like.py jogos_dia.py corretor.py alarme.py cartao.py track_servidor.py track_robo.py segunda_leitura.py ivibet.py ivibet_peixe.py autotracker_token.html banco.py apresentar.py autolidas.py autotracker.py carteira.py banca.py banca_modelo.html bilhete.py cloudbet.py cupula.py cupula_servidor.py leitor_visao.py leitor2.py lesoes.py ocr_tesseract.py
      painel_cupula.py painel_cupula_modelo.html privado.py resultados.py seguro.py track.py track_modelo.html track_print.py track_web.py vigia_poly.py ht_relatorio.py bingo.py metodo_ht.html diag.py winnil.py vigia_externo.py golazo_ev.py oddscup.py oddscup_modelo.html oddscup_modelo_proprio.html oddscup_servico.py)

SIM=0; FORCAR=0
for a in "$@"; do
  case "$a" in --sim) SIM=1 ;; --forcar) FORCAR=1 ;; *) echo "opção desconhecida: $a"; exit 2 ;; esac
done
ssh_() { ssh -n -i "$CHAVE" -o ConnectTimeout=15 "$SRV" "$@"; }
md5() { md5sum < "$1" | cut -c1-32; }
limpar() { ssh_ "rm -rf $NOVO $TESTES; [ -f $TRAVA/$ID ] && rm -rf $TRAVA" >/dev/null 2>&1; }
trap limpar EXIT
if [ $SIM -eq 0 ]; then  # trava: outra atualização rodando agora (a trava vence sozinha depois de 20 min)
  QUEM=$(ssh_ "find $TRAVA -maxdepth 0 -mmin +20 -exec rm -rf {} \; 2>/dev/null; mkdir $TRAVA 2>/dev/null && touch $TRAVA/$ID && echo ok || cat $TRAVA/quem 2>/dev/null")
  [ "$QUEM" = "ok" ] || { echo "Outra atualização está rodando agora ($QUEM). Espere ela terminar e rode de novo."; trap - EXIT; exit 1; }
  ssh_ "echo '$(whoami)@$(hostname) desde $(date +%H:%M)' > $TRAVA/quem"
fi

echo "== 1. sintaxe"
for f in "${ARQS[@]}"; do
  [[ $f == *.py ]] || continue
  python -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" "$f" || { echo "ERRO de sintaxe em $f"; exit 1; }
done
echo "ok"

echo "== 2. o que está no servidor"
declare -A NO_SRV ANTES
while read -r m f; do NO_SRV[$f]=$m; done < <(ssh_ "cd $OPT && for f in ${ARQS[*]}; do [ -f \$f ] && echo \$(md5sum < \$f | cut -c1-32) \$f || echo nenhum \$f; done")
[ -f "$REG" ] && while read -r m f; do ANTES[$f]=$m; done < "$REG"
MUDAR=(); MEXERAM=()
for f in "${ARQS[@]}"; do
  local_=$(md5 "$f"); srv=${NO_SRV[$f]:-nenhum}; antes=${ANTES[$f]:-}
  if [ -n "$antes" ] && [ "$srv" != "$antes" ] && [ "$srv" != "$local_" ]; then MEXERAM+=("$f"); fi
  [ "$local_" != "$srv" ] && MUDAR+=("$f")
done
if [ ${#MEXERAM[@]} -gt 0 ]; then
  echo "ATENÇÃO: no servidor, estes arquivos mudaram desde a última atualização e não são iguais aos daqui:"
  printf '   %s\n' "${MEXERAM[@]}"
  echo "   (outra sessão atualizou direto?) Atualizar agora apagaria essa mudança."
  mkdir -p .servidor_conflito
  for f in "${MEXERAM[@]}"; do scp -q -i "$CHAVE" "$SRV:$OPT/$f" ".servidor_conflito/$f"; done
  echo "   A versão do servidor foi baixada em .servidor_conflito/ para comparar."
  [ $FORCAR -eq 1 ] || { echo "Nada foi feito. Junte as mudanças e rode de novo (ou use --forcar)."; exit 1; }
fi
if [ ${#MUDAR[@]} -eq 0 ]; then echo "Nada a atualizar: o servidor já está igual a esta pasta."; exit 0; fi
echo "vão para o servidor: ${MUDAR[*]}"

echo "== 3. pasta de teste no servidor"
ssh_ "sudo rm -rf $NOVO $TESTES && mkdir -p $NOVO $TESTES && cp $OPT/*.py $OPT/*.html $NOVO/" || exit 1
scp -q -i "$CHAVE" "${MUDAR[@]}" "$SRV:$NOVO/" || exit 1
scp -q -i "$CHAVE" testes/regressao.py testes/comparar.py "$SRV:$TESTES/" || exit 1

echo "== 4. regressão (relendo todas as tips; leva uns 3 minutos)"
ssh_ "cd $OPT && (sudo PYTHONDONTWRITEBYTECODE=1 nice -n 19 venv/bin/python $TESTES/regressao.py $OPT $TESTES/antes.json & \
      sudo PYTHONDONTWRITEBYTECODE=1 nice -n 19 venv/bin/python $TESTES/regressao.py $NOVO $TESTES/depois.json & wait) >/dev/null 2>&1; \
      python3 $TESTES/comparar.py $TESTES/antes.json $TESTES/depois.json"
DIFERENCA=$?
if [ $SIM -eq 1 ]; then echo "(--sim: parei aqui, nada foi mudado)"; exit 0; fi
if [ $DIFERENCA -ne 0 ]; then
  read -r -p "Algumas leituras mudaram (acima). Estão certas? Atualizar mesmo assim? [s/N] " r
  [[ $r =~ ^[sS] ]] || { echo "Nada foi feito."; exit 1; }
fi

echo "== 5. atualizando"
TS=$(date +%Y-%m-%d_%H%M%S)
# 10/12: o Track é um serviço próprio (cupula-track). Mudou só o painel do Track -> reinicia só ele; o resto -> todos
SERV="cupula cupula-resultados cupula-track"; SO_TRACK=1  # 19/12: + cupula-resultados (resultados_servidor.py)
for f in ${MUDAR[*]}; do case $f in track_modelo.html|track_web.py|track_servidor.py) ;; *) SO_TRACK=0;; esac; done
[ $SO_TRACK = 1 ] && SERV="cupula-track"
echo "reiniciando: $SERV"
ssh_ "sudo mkdir -p $OPT/versoes/$TS && cd $OPT && for f in ${MUDAR[*]}; do [ -f \$f ] && sudo cp \$f $OPT/versoes/$TS/; done; \
      ls -1d $OPT/versoes/*/ | head -n -20 | xargs -r sudo rm -rf; \
      for f in ${MUDAR[*]}; do sudo cp $NOVO/\$f $OPT/\$f; done; sudo systemctl restart $SERV; [ $SO_TRACK = 1 ] || sudo systemctl try-restart cupula-oddscup" || exit 1

echo "== 6. conferindo se voltou (40 s)"
sleep 40
U=$(for s in $SERV; do printf -- "-u %s " $s; done)
ERROS=$(ssh_ "systemctl is-active $SERV | grep -vx active | head -1; sudo journalctl $U --since '-45s' | grep -ci 'traceback'")
ATIVO=$(echo "$ERROS" | head -1); NERR=$(echo "$ERROS" | tail -1); [ "$ATIVO" = "$NERR" ] && ATIVO=active
if [ "$ATIVO" != "active" ] || [ "${NERR:-0}" -gt 0 ]; then
  echo "PROBLEMA: serviço $ATIVO, $NERR erro(s) grave(s) (Traceback) no log. Voltando a versão anterior..."
  ssh_ "sudo journalctl $U --since '-45s' | grep -i -A6 'traceback' | tail -20; \
        for f in ${MUDAR[*]}; do [ -f $OPT/versoes/$TS/\$f ] && sudo cp $OPT/versoes/$TS/\$f $OPT/\$f; done; sudo systemctl restart $SERV"
  echo "Versão anterior restaurada. Nada mudou no servidor."
  exit 1
fi
echo "ok: serviço ativo, sem erros"

echo "== 7. anotando"
for f in "${ARQS[@]}"; do echo "$(md5 "$f") $f"; done > "$REG"
if git add -A && git commit -q -m "Servidor atualizado: ${MUDAR[*]}"; then echo "commit feito"
else echo "(o commit no git não saiu — veja a mensagem acima; o servidor já está atualizado)"; fi
echo "Pronto. Versão anterior guardada em $OPT/versoes/$TS"
