"""
Medidor temporário de CPU (28/11/2026, bot lento): só roda se existir /opt/cupula/.diag. A cada 60 s tira 40 amostras (a cada
0,25 s) de onde cada linha de execução está no código e escreve no log as funções que mais aparecem. Não muda nada no bot.
"""
import collections
import sys
import threading
import time
import traceback
from pathlib import Path

LIGA = Path(__file__).with_name(".diag")


def _amostra():
    import logging
    log = logging.getLogger("diag")
    while True:
        time.sleep(20)
        if not LIGA.exists():
            continue
        cont = collections.Counter()
        eu = threading.get_ident()
        for _ in range(40):
            for tid, fr in sys._current_frames().items():
                if tid == eu:
                    continue
                pilha = traceback.extract_stack(fr)
                # ignora quem está parado esperando (sleep/select/wait/socket)
                topo = pilha[-1]
                if topo.name in ("wait", "select", "sleep", "_wait_for_tstate_lock", "readinto", "recv_into", "accept",
                                 "poll", "get", "run_forever", "_run_once", "read", "recv", "acquire"):
                    continue
                meus = [f for f in pilha if "/opt/cupula/" in f.filename and "/venv/" not in f.filename]
                if meus:
                    f, g = meus[-1], meus[-2] if len(meus) > 1 else meus[-1]
                    url = ""
                    if topo.name == "decompress":  # quem está baixando (o endereço, sem a parte depois do ?)
                        loc = fr.f_back.f_back.f_locals if fr.f_back and fr.f_back.f_back else {}
                        url = str(getattr(loc.get("self"), "_request_url", "") or "")[:60]
                    cont[f"{Path(g.filename).name}:{g.name} > {Path(f.filename).name}:{f.name}:{f.lineno} <- {topo.name} {url}"] += 1
            time.sleep(0.25)
        log.info("DIAG " + " | ".join(f"{n}x {k}" for k, n in cont.most_common(8)))


def ligar():
    threading.Thread(target=_amostra, daemon=True).start()
