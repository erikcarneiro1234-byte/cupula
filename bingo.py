"""
Link do jogo na Bingo em Casa (pedido do usuário, 27/11/2026): o aviso de gol da tripla HT leva direto para a partida,
para pegar o Over 1.5 HT na hora. A lista de jogos vem do fornecedor do sportsbook da casa (Betby, sptpub.com) — o
usuário autorizou o acesso em 27/11. O site da Bingo em Casa em si fica atrás do Cloudflare (não é acessado).
Link: https://www.bingoemcasa18.com/pt-BR/sportsbook/<esporte>/<país>/<liga>/<jogo>-<id>
"""
import gzip
import json
import threading
import time
import urllib.request
from datetime import datetime, timezone

import resultados as r

SITE = "https://www.bingoemcasa18.com/pt-BR/sportsbook"
API = "https://api-j-c7818b61-624.sptpub.com/api/v4/{tipo}/brand/2653178116142407687/pt-BR/{v}"
_cache = {"quando": 0, "eventos": {}}
_trava = threading.Lock()


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Origin": "https://www.bingoemcasa18.com"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        dados = resp.read()
    if dados[:2] == b"\x1f\x8b":  # os pedaços grandes vêm compactados (gzip) mesmo sem pedir
        dados = gzip.decompress(dados)
    return json.loads(dados)


def _tenta(tipo, v):
    try:
        return _get(API.format(tipo=tipo, v=v))
    except Exception:
        return None


def _baixar():
    """{id: (inicio_utc, [time1, time2], link)} de futebol, pré-jogo + ao vivo."""
    out = {}
    sports, cats, torneios, eventos = {}, {}, {}, {}
    for tipo in ("live", "prematch"):
        try:
            meta = _get(API.format(tipo=tipo, v=0))
        except Exception as ex:
            r.log.error(f"Bingo em Casa: lista {tipo} falhou ({ex})")
            continue
        for d in [meta] + [x for x in (_tenta(tipo, v) for v in (meta.get("top_events_versions") or []) +
                                       (meta.get("rest_events_versions") or [])) if x]:
            # (a liga/país de um jogo pode vir em outro pedaço: junta tudo antes)
            sports.update(d.get("sports") or {})
            cats.update(d.get("categories") or {})
            torneios.update(d.get("tournaments") or {})
            eventos.update(d.get("events") or {})
    if True:
            for eid, e in eventos.items():
                ds = e.get("desc") or {}
                comp = [c.get("name", "") for c in ds.get("competitors") or []]
                if ds.get("type") != "match" or len(comp) != 2 or (sports.get(ds.get("sport")) or {}).get("slug") != "soccer":
                    continue
                cat, tor = cats.get(ds.get("category")) or {}, torneios.get(ds.get("tournament")) or {}
                if not (cat.get("slug") and tor.get("slug") and ds.get("slug")):
                    continue
                out[eid] = (ds.get("scheduled"), comp, f"{SITE}/soccer/{cat['slug']}/{tor['slug']}/{ds['slug']}-{eid}")
    return out


def _eventos():
    with _trava:
        if time.time() - _cache["quando"] > 300 or not _cache["eventos"]:
            ev = _baixar()
            if ev:
                _cache.update(quando=time.time(), eventos=ev)
        return _cache["eventos"]


def link(times, inicio=None):
    """Link da partida (os 2 times batendo; se 'inicio' vier, até 3 h de diferença) ou None."""
    if not times or len(times) != 2:
        return None
    ini = None
    if inicio:
        try:
            ini = datetime.fromisoformat(str(inicio).replace("Z", "+00:00"))
            ini = ini if ini.tzinfo else ini.replace(tzinfo=r.BRT)
        except ValueError:
            ini = None
    melhor, nota_melhor = None, 0
    for quando, comp, url in _eventos().values():
        if ini and quando and abs(quando - ini.timestamp()) > 3 * 3600:
            continue
        for a, b in ((0, 1), (1, 0)):
            n1, n2 = r._parecido(times[0], comp[a]), r._parecido(times[1], comp[b])
            if min(n1, n2) >= 0.6 and n1 + n2 > nota_melhor:
                melhor, nota_melhor = url, n1 + n2
    return melhor
