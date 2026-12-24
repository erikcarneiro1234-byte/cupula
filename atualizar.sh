#!/usr/bin/env bash
# Atualiza a Cúpula RODANDO NO PRÓPRIO SERVIDOR (04/11/2026): a pasta ~/cupula-dev é a de trabalho, /opt/cupula é a
# que está no ar. Mesmos passos do atualizar_servidor.sh do PC, sem ssh.
#
#   ./atualizar.sh            confere, testa, pergunta e atualiza
#   ./atualizar.sh --sim      só mostra o que mudaria (não mexe em nada)
#   ./atualizar.sh --forcar   atualiza mesmo se /opt/cupula foi mudado por fora (pelo PC, por exemplo)
set -uo pipefail
cd "$(dirname "$0")"

OPT=/opt/cupula
# 30/11: duas atualizações juntas (Victor e Erik às 23:40 de 29/11) usavam a MESMA pasta /tmp/cupula_novo e uma
# subiu os arquivos da outra. Agora cada uma tem a sua pasta e só uma atualização roda por vez (trava no servidor).
ID=$(date +%s)_$$
NOVO=/tmp/cupula_novo_$ID
TESTES=/tmp/cupula_testes_$ID
TRAVA=/tmp/cupula_atualizando
REG=.ultima_atualizacao.md5
ARQS=(relatorio_dia.py avisos_robo.py fechamento.py resultados_servidor.py fila_codex.py raiox.py bmonster.py aposta_auto.py aposta_auto_at.py aguas.py aguas_like.py jogos_dia.py corretor.py alarme.py cartao.py track_servidor.py track_robo.py segunda_leitura.py ivibet.py ivibet_peixe.py autotracker_token.html banco.py apresentar.py autolidas.py autotracker.py carteira.py bilhete.py cloudbet.py cupula.py cupula_servidor.py leitor_visao.py leitor2.py lesoes.py ocr_tesseract.py
      painel_cupula.py painel_cupula_modelo.html privado.py resultados.py seguro.py track.py track_modelo.html track_print.py track_web.py vigia_poly.py ht_relatorio.py bingo.py metodo_ht.html diag.py winnil.py vigia_externo.py golazo_ev.py oddscup.py oddscup_modelo.html oddscup_modelo_proprio.html oddscup_servico.py)

SIM=0; FORCAR=0
for a in "$@"; do
  case "$a" in --sim) SIM=1 ;; --forcar) FORCAR=1 ;; *) echo "opção desconhecida: $a"; exit 2 ;; esac
done
md5() { md5sum < "$1" | cut -c1-32; }
limpar() { sudo rm -rf $NOVO $TESTES; [ -f $TRAVA/$ID ] && rm -rf $TRAVA; }
trap limpar EXIT
if [ $SIM -eq 0 ]; then  # trava: outra atualização rodando agora (a trava vence sozinha depois de 20 min)
  find $TRAVA -maxdepth 0 -mmin +20 -exec rm -rf {} \; 2>/dev/null
  if mkdir $TRAVA 2>/dev/null; then touch $TRAVA/$ID; echo "$(whoami)@servidor desde $(date +%H:%M)" > $TRAVA/quem
  else echo "Outra atualização está rodando agora ($(cat $TRAVA/quem 2>/dev/null)). Espere ela terminar e rode de novo."; trap - EXIT; exit 1; fi
fi

echo "== 1. sintaxe"
for f in "${ARQS[@]}"; do
  [[ $f == *.py ]] || continue
  python3 -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" "$f" || { echo "ERRO de sintaxe em $f"; exit 1; }
done
echo "ok"

echo "== 2. o que está no ar"
declare -A ANTES
[ -f "$REG" ] && while read -r m f; do ANTES[$f]=$m; done < "$REG"
MUDAR=(); MEXERAM=()
for f in "${ARQS[@]}"; do
  local_=$(md5 "$f"); srv=$([ -f "$OPT/$f" ] && md5 "$OPT/$f" || echo nenhum); antes=${ANTES[$f]:-}
  if [ -n "$antes" ] && [ "$srv" != "$antes" ] && [ "$srv" != "$local_" ]; then MEXERAM+=("$f"); fi
  [ "$local_" != "$srv" ] && MUDAR+=("$f")
done
if [ ${#MEXERAM[@]} -gt 0 ]; then
  echo "ATENÇÃO: em $OPT estes arquivos mudaram desde a última atualização e não são iguais aos daqui:"
  printf '   %s\n' "${MEXERAM[@]}"
  echo "   (alguém atualizou pelo PC?) Atualizar agora apagaria essa mudança. Compare com: diff $OPT/<arquivo> <arquivo>"
  [ $FORCAR -eq 1 ] || { echo "Nada foi feito. Junte as mudanças e rode de novo (ou use --forcar)."; exit 1; }
fi
if [ ${#MUDAR[@]} -eq 0 ]; then echo "Nada a atualizar: o que está no ar já é igual a esta pasta."; exit 0; fi
echo "vão para o ar: ${MUDAR[*]}"

echo "== 3. pasta de teste"
sudo rm -rf $NOVO $TESTES && mkdir -p $NOVO $TESTES && cp $OPT/*.py $OPT/*.html $NOVO/ || exit 1
cp "${MUDAR[@]}" $NOVO/ && cp testes/regressao.py testes/comparar.py $TESTES/ || exit 1

echo "== 4. regressão (relendo todas as tips; leva uns 3 minutos)"
(cd $OPT && (sudo PYTHONDONTWRITEBYTECODE=1 nice -n 19 venv/bin/python $TESTES/regressao.py $OPT $TESTES/antes.json & \
  sudo PYTHONDONTWRITEBYTECODE=1 nice -n 19 venv/bin/python $TESTES/regressao.py $NOVO $TESTES/depois.json & wait) >/dev/null 2>&1)
python3 $TESTES/comparar.py $TESTES/antes.json $TESTES/depois.json
DIFERENCA=$?
if [ $SIM -eq 1 ]; then echo "(--sim: parei aqui, nada foi mudado)"; exit 0; fi
if [ $DIFERENCA -ne 0 ]; then
  read -r -p "Algumas leituras mudaram (acima). Estão certas? Atualizar mesmo assim? [s/N] " r
  [[ $r =~ ^[sS] ]] || { echo "Nada foi feito."; exit 1; }
fi

echo "== 5. atualizando"
TS=$(date +%Y-%m-%d_%H%M%S)
sudo mkdir -p $OPT/versoes/$TS || exit 1
for f in "${MUDAR[@]}"; do [ -f $OPT/$f ] && sudo cp $OPT/$f $OPT/versoes/$TS/; done
ls -1d $OPT/versoes/*/ | head -n -20 | xargs -r sudo rm -rf
for f in "${MUDAR[@]}"; do sudo cp $NOVO/$f $OPT/$f; done
# 10/12: o Track é um serviço próprio (cupula-track). Mudou só o painel do Track -> reinicia só ele; o resto -> todos
SERV="cupula cupula-resultados cupula-track"; SO_TRACK=1  # 19/12: + cupula-resultados (resultados_servidor.py)
for f in "${MUDAR[@]}"; do case $f in track_modelo.html|track_web.py|track_servidor.py) ;; *) SO_TRACK=0;; esac; done
[ $SO_TRACK = 1 ] && SERV="cupula-track"
echo "reiniciando: $SERV"
sudo systemctl restart $SERV || exit 1
[ $SO_TRACK = 1 ] || sudo systemctl try-restart cupula-oddscup

echo "== 6. conferindo se voltou (40 s)"
sleep 40
U=$(for s in $SERV; do printf -- "-u %s " $s; done)
ATIVO=$(systemctl is-active $SERV | grep -vx active | head -1); ATIVO=${ATIVO:-active}; NERR=$(sudo journalctl $U --since '-45s' | grep -ci 'traceback')
if [ "$ATIVO" != "active" ] || [ "${NERR:-0}" -gt 0 ]; then
  echo "PROBLEMA: serviço $ATIVO, $NERR erro(s) grave(s) (Traceback) no log. Voltando a versão anterior..."
  sudo journalctl $U --since '-45s' | grep -i -A6 'traceback' | tail -20
  for f in "${MUDAR[@]}"; do [ -f $OPT/versoes/$TS/$f ] && sudo cp $OPT/versoes/$TS/$f $OPT/$f; done
  sudo systemctl restart $SERV
  echo "Versão anterior restaurada. Nada mudou no ar."
  exit 1
fi
echo "ok: serviço ativo, sem erros"

echo "== 7. anotando"
for f in "${ARQS[@]}"; do echo "$(md5 "$f") $f"; done > "$REG"
if git add -A && git commit -q -m "Servidor atualizado: ${MUDAR[*]}"; then echo "commit feito"
else echo "(o commit no git não saiu — veja a mensagem acima; já está no ar)"; fi
echo "Pronto. Versão anterior guardada em $OPT/versoes/$TS"
