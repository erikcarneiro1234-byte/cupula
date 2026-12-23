"""23/12/2026 (dono: "quero todos os avisos de automações num lugar só... hoje alguns chegam no AUTOMAÇÕES, outros no
MENSAGENS SALVAS, tá uma bagunça"): o robô de apostas (/opt/robo: superodds, EV+, NBA, Cocobet, BotaFicha) não tem o
token do AUTOMAÇÃO. Ele deixa cada aviso em fila_robo/*.json e este laço manda pelo privado do AUTOMAÇÃO.
Os comandos do robô (/super, /ev, /coco...) escritos no AUTOMAÇÃO vão para /opt/robo/comandos_fila/ (o robô executa).
"""
import html
import json
import threading
import time
from pathlib import Path

import cupula
import privado

FILA = cupula.PASTA / "fila_robo"
CMD = Path("/opt/robo/comandos_fila")
ROBO_CMDS = ("/super", "/ev", "/nba", "/live", "/coco", "/bota", "/saldos", "/status", "/parar", "/iniciar", "/ultimas",
             "/diagnostico")
_th = {"t": None}


def comando(txt):
    """Comando do robô escrito no AUTOMAÇÃO -> fila do robô. True = era do robô."""
    t = (txt or "").strip()
    if not t.lower().startswith(ROBO_CMDS):
        return False
    CMD.mkdir(exist_ok=True)
    tmp = CMD / f"{time.time():.6f}.tmp"
    tmp.write_text(t, encoding="utf-8")
    tmp.replace(tmp.with_suffix(".txt"))
    return True


def _uma_volta():
    for f in sorted(FILA.glob("*.json")):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            if time.time() - f.stat().st_mtime > 60:
                f.unlink(missing_ok=True)
            continue
        texto = str(p.get("texto") or "")
        if not p.get("html"):
            texto = html.escape(texto)
        try:
            privado.enviar(f"🤖 {texto}"[:4000], silencioso=bool(p.get("silencioso")))
            f.unlink(missing_ok=True)
        except Exception as ex:
            cupula.log.error(f"Avisos do robô: não mandei ({type(ex).__name__}: {ex})")
            if time.time() - float(p.get("t") or 0) > 900:   # 15 min tentando: desiste (não trava a fila)
                f.unlink(missing_ok=True)
            time.sleep(3)
            return


def iniciar():
    if _th["t"] and _th["t"].is_alive():
        return
    FILA.mkdir(exist_ok=True)

    def laco():
        while True:
            try:
                _uma_volta()
            except Exception as ex:
                cupula.log.error(f"Avisos do robô: {type(ex).__name__}: {ex}")
            time.sleep(1)
    _th["t"] = threading.Thread(target=laco, daemon=True, name="avisos_robo")
    _th["t"].start()
