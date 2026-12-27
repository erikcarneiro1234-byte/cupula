"""24/12 (post do DCRACKS "Del pase a la asistencia", dono: "faz as 3"): defesa adversária. Quanto o adversário CEDE de cada
estatística (soma do time rival por jogo, só jogos até a véspera), puxado para a média da liga, dividido pela média da liga.
Testado na temporada (teste_defesa, minutos reais, teste a partir de 24/11): melhora REB e AST, pouco 3PT, nada PTS ->
PTS fica 1. fator(adv, "AST") ~ 0,93..1,08."""
import json
import time
from pathlib import Path

ARQ = Path(__file__).with_name("nba_hist.json")
PARAM = {"REB": (1.0, 10), "AST": (1.0, 10), "3PT": (0.5, 20)}   # (expoente, jogos de "puxão" para a média)
_C = {"mt": 0, "f": {}}


def _val(p, k):
    return int(str(p.get(k) or 0).split("-")[0])


def _min(s):
    a = str(s).split(":")
    try:
        return int(a[0] or 0) + (int(a[1]) / 60 if len(a) > 1 else 0)
    except Exception:
        return 0


def _calc():
    r = json.loads(ARQ.read_text(encoding="utf-8"))
    ced, n = {}, {}
    for d in sorted(r):
        for j in r[d]:
            if not j.get("final"):
                continue
            for t, o in (("fora", "casa"), ("casa", "fora")):
                tm = j[t]
                c = ced.setdefault(tm, {k: 0 for k in PARAM})
                for k in PARAM:
                    c[k] += sum(_val(p, k) for p in j["jogadores"].values() if p["time"] == j[o] and _min(p["MIN"]) > 0)
                n[tm] = n.get(tm, 0) + 1
    tot = sum(n.values()) or 1
    liga = {k: sum(c[k] for c in ced.values()) / tot for k in PARAM}
    f = {}
    for tm, c in ced.items():
        f[tm] = {}
        for k, (beta, n0) in PARAM.items():
            v = (c[k] + liga[k] * n0) / (n[tm] + n0)
            f[tm][k] = (v / liga[k]) ** beta if liga[k] else 1.0
    return f


def fator(adv, k):
    """Fator da defesa de 'adv' (sigla, ex. WAS) para a estatística k (PTS/REB/AST/3PT/STL/BLK ou combinação: média simples)."""
    try:
        mt = ARQ.stat().st_mtime
        if mt != _C["mt"]:
            _C.update(f=_calc(), mt=mt)
        d = _C["f"].get(adv) or {}
        return d.get(k, 1.0)
    except Exception:
        return 1.0


if __name__ == "__main__":
    import sys
    f = (_calc())
    for k in PARAM:
        xs = sorted(f.items(), key=lambda x: -x[1][k])
        print(k, "cede mais:", [(t, round(v[k], 3)) for t, v in xs[:3]], "cede menos:", [(t, round(v[k], 3)) for t, v in xs[-3:]])
