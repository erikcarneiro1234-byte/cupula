"""21/12 (dono: "a gente precisa sempre comparar com a Pinna e a FanDuel, é assim que a gente sabe se tem valor"): justa de cada
linha da Bota Ficha pela Pinnacle e pela FanDuel (margem tirada pelas funções do autotracker.py). Primeiro a MESMA linha; se nenhuma das
duas tiver, progressão a partir das linhas que elas têm (dono, 21/12: "usa progressão de linha"), marcada e com EV mínimo maior. Com as duas fontes, vale a justa mais alta (a mais exigente)."""
import threading, time
from datetime import timedelta, timezone
import autotracker as A, oddscup as OC, winnil as W
ULT = {}   # odds da tela usadas na última conta (para mostrar "1,65 na tela, 1,74 justa")
_fp, _fk = W.fair_power, A._fd_k


def _pin(odds): ULT["p"] = list(odds); return _fp(odds)


def _fd(odds): ULT["k"] = _fk(odds); return ULT["k"]


W.fair_power, A._fd_k = _pin, _fd
EV_MIN = 0.05; EV_EST = 0.05; EV_EST2 = 0.10;
# 26/12 (dono: "faz os 5 itens"): 318 avisos medidos -> EV < 5% teve CLV de só +1,2% (quase nada); assistências e as somas com
# assistência (PA, RA, PRA) deram -24% a -58% no Track com CLV menor -> EV mínimo 5% em tudo e 8% nesses
EV_STAT = {"AST": 0.08, "PA": 0.08, "RA": 0.08, "PRA": 0.08, "3PT": 0.08};   # erro medido da progressão (21/12): ~1 p.p. em pontos/somas, 3 a 6 em assistências e bolas de 3
MERC = {}; trava = threading.Lock(); CADA = 600
# 22/12 (dono): DraftKings = 3ª fonte. Ela bloqueia fora dos EUA; o robô do PC manda a justa dela que vem no AutoTracker
# (só linha com as duas odds) para dk_justas.json. Vale só se lida há menos de 40 min.
import json as _json
from pathlib import Path as _Path
ARQ_DK = _Path(__file__).resolve().parent / "dk_justas.json"; _DK = [0.0, {}]


def dk(n, s, L, lado):
    try:
        mt = ARQ_DK.stat().st_mtime
        if mt != _DK[0]: _DK[:] = [mt, _json.loads(ARQ_DK.read_text(encoding="utf-8")).get("linhas", {})]
    except Exception: return None
    x = _DK[1].get(f"{' '.join(sorted(n.split()))}|{s}|{float(L)}")
    return round(x[lado], 3) if x and time.time() - x.get("t", 0) < 2400 and x.get(lado, 0) > 1 else None


def _uma(e, ts, ini, n, s, L, lado):
    """[justa pinnacle, justa fanduel, odd da tela pinnacle, odd da tela fanduel, EV mínimo se for estimada por progressão]"""
    t = dict(tipo="jogador", jogador=n.title(), stat="3PM" if s == "3PT" else s, lado=lado, linha=L, periodo="ft", times=ts); r = []; crua = []; est = []
    for f in (lambda: e and A._justa_prop_pinnacle(e, t, "basketball"), lambda: A._fd_justa_perna(t, ts, ini)):
        A._PROG["usou"] = False; ULT.clear()
        try: j = f()
        except Exception: j = None
        est.append(round(j, 3) if j and j > 1 and A._PROG["usou"] else None)
        ok = j and j > 1 and not A._PROG["usou"]; r.append(round(j, 3) if ok else None)
        crua.append(None if not ok else round(ULT["p"][lado == "under"], 2) if len(ULT.get("p") or []) == 2 else round(j ** (1 / ULT["k"]), 2) if ULT.get("k") else None)
    d = dk(n, s, L, lado)
    if not any(r) and d: return [None, None, None, None, False, d]   # a DraftKings tem a linha exata: vale mais que a progressão
    if not any(r) and any(est): return est + [None, None, EV_EST2 if s in ("AST", "3PT") else EV_EST, None]
    return r + crua + [False, d]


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
            if any(x["Mais"][:2] + x["Menos"][:2] + x["Mais"][5:6] + x["Menos"][5:6]): d[(n, s, L)] = x
        MERC[g] = (time.time(), d); return d


def valor(g, k, lado, odd):
    """(ev, justa, [justas e odds da tela, como em _uma]) ou None se não dá nem para estimar."""
    fs = (MERC.get(g) or (0, {}))[1].get(k, {}).get(lado) or [None] * 4 + [False]; v = [f for f in fs[:2] + fs[5:6] if f]   # Pinnacle, FanDuel e DraftKings: vale a mais alta (a mais exigente)
    return (odd / max(v) - 1, max(v), fs) if v else None


def minimo(fs, s=None): return max(fs and len(fs) > 4 and fs[4] or 0, EV_STAT.get(s, EV_MIN))


def passa(v, s=None): return bool(v) and v[0] >= minimo(v[2], s)


def vale(odd, justa):   # 1/4 de Kelly em % da banca, igual ao "Vale" das superodds
    return round((odd / justa - 1) / (odd - 1) / 4 * 100, 2) if justa and odd > justa else 0
