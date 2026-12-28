"""Box scores da temporada (Basketball Monster, só leitura) em nba_hist.json; busca só os dias que faltam + os 2 últimos."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, "/opt/cupula")
import bmonster as B
ARQ, INICIO = Path(__file__).with_name("nba_hist.json"), date(2026, 10, 19)


def _um(d):
    for t in range(3):
        try:
            js = B._ler(B._baixar(d)); time.sleep(.5)
            return d.isoformat(), [j for j in js if j["final"]]
        except Exception as ex:
            e = ex; time.sleep(3)
    print("hist: falhou", d, e, flush=True)
    return d.isoformat(), None


def atualizar():
    r = json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}
    ontem = (datetime.now(timezone.utc) - timedelta(hours=5)).date() - timedelta(days=1)
    dias = [INICIO + timedelta(i) for i in range((ontem - INICIO).days + 1)]
    with ThreadPoolExecutor(3) as p:
        r.update({k: v for k, v in p.map(_um, [d for d in dias if d.isoformat() not in r or (ontem - d).days < 2]) if v is not None})
    tmp = ARQ.with_suffix(".tmp"); tmp.write_text(json.dumps(r), encoding="utf-8"); tmp.replace(ARQ)
    print("hist: dias", len(r), "jogos", sum(map(len, r.values())), flush=True)


if __name__ == "__main__":
    atualizar()
