"""
Medidor temporário de CPU (28/11/2026, bot lento): só roda se existir /opt/cupula/.diag. A cada 30 s mede quanto de CPU cada
linha de execução gastou (pelo /proc) e escreve no log as que mais gastaram, com o trecho do código onde estão. Não muda
nada no bot.
"""
import os
import sys
import threading
import time
import traceback
from pathlib import Path

LIGA = Path(__file__).with_name(".diag")
TICK = os.sysconf("SC_CLK_TCK")


def _cpu(nid):
    try:
        campos = Path(f"/proc/self/task/{nid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(campos[11]) + int(campos[12])) / TICK
    except Exception:
        return None


def _onde(fr):
    pilha = traceback.extract_stack(fr) if fr else []
    meus = [f for f in pilha if "/opt/cupula/" in f.filename and "/venv/" not in f.filename][-3:]
    topo = pilha[-1] if pilha else None
    return " > ".join(f"{Path(f.filename).name}:{f.name}:{f.lineno}" for f in meus) + (f" <- {topo.name}" if topo else "")


def _amostra():
    import logging
    log = logging.getLogger("diag")
    antes = {}
    while True:
        time.sleep(30)
        if not LIGA.exists():
            continue
        frames = sys._current_frames()
        agora, gasto = {}, []
        for t in threading.enumerate():
            nid = getattr(t, "native_id", None)
            c = _cpu(nid) if nid else None
            if c is None:
                continue
            agora[nid] = c
            if nid in antes:
                gasto.append((c - antes[nid], t.name, _onde(frames.get(t.ident))))
        total = _cpu(os.getpid())
        antes = agora
        gasto.sort(reverse=True)
        log.info("DIAG2 " + " || ".join(f"{g:.1f}s {n}: {o}" for g, n, o in gasto[:6]))


def ligar():
    threading.Thread(target=_amostra, daemon=True, name="diag").start()
