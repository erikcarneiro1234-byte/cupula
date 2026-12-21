"""21/12 (dono: "a gente precisa sempre comparar com a Pinna e a FanDuel, é assim que a gente sabe se tem valor"): justa de cada
linha da Bota Ficha pela MESMA linha na Pinnacle e na FanDuel (margem tirada pelas funções do autotracker.py). Só linha exata: estimada
por outra linha não conta. Com as duas fontes, vale a justa mais alta (a mais exigente)."""
import threading, time
from datetime import timedelta, timezone
import autotracker as A, oddscup as OC
EV_MIN = 0.03; MERC = {}; trava = threading.Lock(); CADA = 600


def _uma(e, ts, ini, n, s, L, lado):
    t = dict(tipo="jogador", jogador=n.title(), stat="3PM" if s == "3PT" else s, lado=lado, linha=L, periodo="ft", times=ts); r = []
    for f in (lambda: e and A._justa_prop_pinnacle(e, t, "basketball"), lambda: A._fd_justa_perna(t, ts, ini)):
        A._PROG["usou"] = False
        try: j = f()
        except Exception: j = None
        r.append(round(j, 3) if j and j > 1 and not A._PROG["usou"] else None)
    return r


def atualizar(g, j, odds, fresco=False):
    """MERC[g] = (hora, {(jogador, stat, linha): {"Mais": [pinnacle, fanduel], "Menos": [...]}})"""
    with trava:
        if fresco: A._fd_cache.clear(); A._pinna_props.clear()
        ts = j["nome"].replace("L.A. ", "Los Angeles ").split(" x "); ini = j["ini"].replace(tzinfo=timezone(timedelta(hours=-3)))
        try: e, _ = OC._par_evento(A._idx_pinnacle(), "basketball", ts[0], ts[1], ini, liga="NBA")
        except Exception: e = None
        d = {}
        for n, s, L in odds:
            x = {"Mais": _uma(e, ts, ini, n, s, L, "over"), "Menos": _uma(e, ts, ini, n, s, L, "under")}
            if any(x["Mais"] + x["Menos"]): d[(n, s, L)] = x
        MERC[g] = (time.time(), d); return d


def valor(g, k, lado, odd):
    """(ev, justa, [pinnacle, fanduel]) ou None se nenhuma das duas tem a linha igual."""
    fs = (MERC.get(g) or (0, {}))[1].get(k, {}).get(lado) or [None, None]; v = [f for f in fs if f]
    return (odd / max(v) - 1, max(v), fs) if v else None
