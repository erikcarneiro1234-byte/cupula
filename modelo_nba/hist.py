# baixa os box scores da temporada (só leitura), 3 de cada vez
import sys, json, time
sys.path.insert(0, "/opt/cupula")
import bmonster as B
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
ini, fim, sai = date.fromisoformat(sys.argv[1]), date.fromisoformat(sys.argv[2]), sys.argv[3]
def um(d):
    for t in range(3):
        try:
            js = B._ler(B._baixar(d)); time.sleep(.5); return d.isoformat(), js
        except Exception as ex: e = ex; time.sleep(3)
    print("falhou", d, e); return d.isoformat(), None
with ThreadPoolExecutor(3) as p: r = dict(p.map(um, [ini + timedelta(i) for i in range((fim - ini).days + 1)]))
json.dump(r, open(sai, "w"))
print("dias", len(r), "falhas", sum(v is None for v in r.values()), "jogos", sum(len(v or []) for v in r.values()), "finais", sum(j["final"] for v in r.values() for j in v or []), "linhas", sum(len(j["jogadores"]) for v in r.values() for j in v or []))
