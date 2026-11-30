"""
Vigia de fora (30/11/2026, pedido do usuário: "aviso se o bot cair"). Roda SEPARADO do bot, pelo systemd (timer
cupula-vigia, a cada 2 min), então avisa mesmo com o bot parado. Manda no privado do AUTOMAÇÃO quando:
  - o serviço cupula não está ativo, ou reiniciou várias vezes seguidas (caindo e voltando);
  - a conferência de resultados (batimento.txt) está parada há mais de 10 min;
  - a leitura de prints bateu no limite de uso do Claude (29/11: ficou 2 h sem ler).
Avisa uma vez por problema (repete a cada 1 h se continuar) e avisa quando voltar ao normal.
Instalação: python3 vigia_externo.py --instalar (cria o serviço e o timer no systemd).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ESTADO = PASTA / "vigia_externo.json"
REPETE = 3600


def _sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip()


def problemas():
    achados = {}
    ativo = _sh("systemctl", "is-active", "cupula")
    if ativo != "active":
        achados["parado"] = f"o serviço do bot está <b>{ativo or 'parado'}</b>"
    try:
        reinicios = int(_sh("systemctl", "show", "cupula", "-p", "NRestarts", "--value") or 0)
    except ValueError:
        reinicios = 0
    est = _ler()
    antes = est.get("reinicios", [])
    antes = [x for x in antes if time.time() - x[0] < 1800] + [[time.time(), reinicios]]
    est["reinicios"] = antes
    _gravar(est)
    if len(antes) > 1 and antes[-1][1] - antes[0][1] >= 3:
        achados["reiniciando"] = f"o bot reiniciou {antes[-1][1] - antes[0][1]} vezes na última meia hora (caindo e voltando)"
    oc = _sh("systemctl", "is-active", "cupula-oddscup")
    if oc in ("failed", "inactive") and (PASTA / "oddscup_servico.py").exists():
        achados["oddscup"] = f"o OddsCup está <b>{oc}</b> (o painel não atualiza)"
    else:
        try:
            if time.time() - (PASTA / "oddscup_dados.json").stat().st_mtime > 300:
                achados["oddscup_parado"] = "o OddsCup não lê odds há mais de 5 min (o painel esconde a lista)"
        except OSError:
            pass
    if ativo == "active":
        try:
            parado = time.time() - (PASTA / "batimento.txt").stat().st_mtime
        except OSError:
            parado = 0
        if parado > 600:
            achados["travado"] = f"a conferência de resultados está parada há {parado / 60:.0f} min"
        log = _sh("journalctl", "-u", "cupula", "--since", "-10min", "--no-pager", "-o", "cat")
        if "hit your" in log.lower() and "limit" in log.lower():
            achados["limite"] = "a leitura de prints bateu no <b>limite de uso do Claude</b> (prints não estão sendo lidos)"
    return achados


def _ler():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(est):
    ESTADO.write_text(json.dumps(est), encoding="utf-8")


def _avisar(texto):
    sys.path.insert(0, str(PASTA))
    import privado
    privado.enviar(texto)


def rodar():
    achados = problemas()
    est = _ler()
    avisados = est.get("avisados", {})
    for k, txt in achados.items():
        if time.time() - avisados.get(k, 0) > REPETE:
            _avisar(f"🚨 <b>Vigia:</b> {txt}.")
            avisados[k] = time.time()
    for k in [k for k in avisados if k not in achados]:
        _avisar(f"✅ <b>Vigia:</b> resolvido ({ {'parado': 'o bot está ligado de novo', 'reiniciando': 'o bot parou de reiniciar', 'travado': 'a conferência voltou a andar', 'limite': 'a leitura de prints voltou', 'oddscup': 'o OddsCup está ligado de novo', 'oddscup_parado': 'o OddsCup voltou a ler odds'}.get(k, k) }).")
        avisados.pop(k)
    est = _ler()
    est["avisados"] = avisados
    _gravar(est)


UNIDADE = """[Unit]
Description=Vigia de fora do bot da Cupula (avisa no privado se o bot cair)

[Service]
Type=oneshot
User=ubuntu
WorkingDirectory=/opt/cupula
ExecStart=/opt/cupula/venv/bin/python /opt/cupula/vigia_externo.py
"""
TIMER = """[Unit]
Description=Vigia da Cupula a cada 2 min

[Timer]
OnBootSec=3min
OnUnitActiveSec=2min

[Install]
WantedBy=timers.target
"""

if __name__ == "__main__":
    if "--instalar" in sys.argv:
        Path("/etc/systemd/system/cupula-vigia.service").write_text(UNIDADE)
        Path("/etc/systemd/system/cupula-vigia.timer").write_text(TIMER)
        _sh("systemctl", "daemon-reload")
        print(_sh("systemctl", "enable", "--now", "cupula-vigia.timer") or "timer ligado")
    elif "--teste" in sys.argv:
        print(problemas())
    else:
        rodar()
