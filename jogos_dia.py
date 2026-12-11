"""Aba "Jogos do dia" do painel do Cúpula Track (11/12/2026, pedido do dono, inspirado no Evobo).

Tudo do 365scores (a mesma fonte gratuita que o bot já usa para liquidar): a lista do dia com placar/odds 1X2, e no
detalhe de um jogo a forma e as médias dos últimos jogos de cada time e os confrontos diretos (H2H).
Só leitura: nada aqui grava tip nem aposta.
"""
import re
import threading
import time
from datetime import datetime, timedelta

import resultados as R

ESPORTES = {"futebol": 1, "basquete": 2, "tenis": 3, "hoquei": 4, "volei": 8, "beisebol": 7, "handebol": 5}
LOGO = ("https://imagecache.365scores.com/image/upload/f_png,w_64,h_64,c_limit,q_auto:eco,d_Competitors:default1.png/"
        "v1/Competitors/{}")
_cache = {}
_trava = threading.Lock()


def _guardado(chave, validade, buscar):
    """Cache em memória (a página pede de novo a cada 30 s; o 365 só é consultado quando vence)."""
    with _trava:
        x = _cache.get(chave)
        if x and time.time() - x[0] < validade:
            return x[1]
    v = buscar()
    with _trava:
        if len(_cache) > 400:
            _cache.clear()
        _cache[chave] = (time.time(), v)
    return v


def _time(c):
    return {"id": c.get("id"), "nome": c.get("name") or "", "curto": c.get("shortName") or c.get("name") or "",
            "logo": LOGO.format(c["id"]) if c.get("id") else None,
            "placar": c.get("score") if isinstance(c.get("score"), (int, float)) and c["score"] >= 0 else None}


def _odds(g):
    o = g.get("odds") or {}
    if (o.get("lineType") or {}).get("id") != 1:
        return None
    saida = {}
    for op in o.get("options") or []:
        dec = (op.get("rate") or {}).get("decimal")
        if dec and op.get("name") in ("1", "X", "2"):
            saida[op["name"]] = dec
    return saida or None


def _estado(g):
    sg = g.get("statusGroup")
    if re.search(r"adiad|cancel|abandon|interromp|suspens", g.get("statusText") or "", re.I):
        return "cancelado"
    return {2: "agendado", 3: "vivo", 4: "fim"}.get(sg, "agendado")


def _meus_jogos(u):
    """{id do jogo no 365: [apostas pendentes da pessoa nele]} (pela tip ligada ou pela leitura do print)."""
    import track as T
    try:
        with T._trava:
            apostas = T._ler()["apostas"]
        tips = R._ler()["tips"]
    except Exception:
        return {}
    n = {}
    for b in apostas.values():
        if b.get("usuario") != u or b.get("excluida") or b.get("status") != "pendente":
            continue
        t = tips.get(b.get("tip")) if b.get("tip") else b.get("leitura")
        vistos = set()
        for x in [t or {}, *((t or {}).get("pernas") or [])]:
            gid = (x.get("vinculo") or {}).get("365")
            if gid and int(gid) not in vistos:
                vistos.add(int(gid))
                n.setdefault(int(gid), []).append({
                    "aposta": b.get("aposta") or "", "mercado": b.get("mercado") or "", "odd": b.get("odd"),
                    "valor": b.get("valor"), "casa": b.get("casa") or "", "tipster": b.get("tipster") or ""})
    return n


def lista(u, dia=None, esporte="futebol"):
    """Jogos de um dia (AAAA-MM-DD, horário de Brasília) de um esporte, agrupados por liga (as mais populares primeiro)."""
    sid = ESPORTES.get(esporte, 1)
    d = datetime.strptime(dia, "%Y-%m-%d") if dia else datetime.now(R.BRT).replace(tzinfo=None)
    ds = d.strftime("%d/%m/%Y")
    hoje = d.date() == datetime.now(R.BRT).date()

    def buscar():
        return R._get(f"{R.S365}/games/allscores/?{R.P365}&sports={sid}&startDate={ds}&endDate={ds}&showOdds=true",
                      None, validade=20)
    j = _guardado(("lista", sid, ds), 20 if hoje else 300, buscar)
    ligas = {c["id"]: c for c in j.get("competitions") or []}
    paises = {c["id"]: c.get("name") for c in j.get("countries") or []}
    meus = _meus_jogos(u)
    grupos = {}
    for g in j.get("games") or []:
        comp = ligas.get(g.get("competitionId")) or {}
        liga = g.get("competitionDisplayName") or comp.get("name") or "?"
        k = g.get("competitionId")
        if k not in grupos:
            grupos[k] = {"liga": liga, "pais": paises.get(comp.get("countryId")) or "", "pop": comp.get("popularityRank") or 0,
                         "jogos": []}
        grupos[k]["jogos"].append({
            "id": g["id"], "inicio": g.get("startTime"), "estado": _estado(g),
            "relogio": g.get("gameTimeDisplay") or g.get("shortStatusText") or "",
            "status": g.get("shortStatusText") or g.get("statusText") or "",
            "casa": _time(g.get("homeCompetitor") or {}), "fora": _time(g.get("awayCompetitor") or {}),
            "odds": _odds(g), "meus": len(meus.get(g["id"]) or []),
            "minhas": [f"{x['aposta']}" + (f" @{x['odd']:g}" if x.get("odd") else "") for x in meus.get(g["id"]) or []]})
    saida = sorted(grupos.values(), key=lambda x: -x["pop"])
    for x in saida:
        x["jogos"].sort(key=lambda j_: j_["inicio"] or "")
    return {"dia": d.strftime("%Y-%m-%d"), "esporte": esporte, "ligas": saida,
            "total": sum(len(x["jogos"]) for x in saida), "atualizado": datetime.now(R.BRT).strftime("%H:%M:%S")}


def _ultimos(cid, sid, antes, n=10):
    """Últimos n jogos TERMINADOS do time (antes do jogo do detalhe)."""
    def buscar():
        return R._get(f"{R.S365}/games/results/?{R.P365}&competitors={cid}&showOdds=false", None, validade=1800)
    j = _guardado(("res", cid), 1800, buscar)
    gs = [g for g in j.get("games") or [] if g.get("statusGroup") == 4 and g.get("sportId") == sid
          and (g.get("startTime") or "") < (antes or "9")
          and isinstance((g.get("homeCompetitor") or {}).get("score"), (int, float))
          and g["homeCompetitor"]["score"] >= 0]
    gs.sort(key=lambda g: g["startTime"], reverse=True)
    return gs[:n]


def _resumo_time(cid, jogos, futebol, linhas):
    """Forma (V/E/D) e médias do time nesses jogos."""
    forma, pro, contra, tot = [], [], [], []
    lista_ = []
    for g in jogos:
        casa = g["homeCompetitor"]["id"] == cid
        a, b = g["homeCompetitor"]["score"], g["awayCompetitor"]["score"]
        p, c = (a, b) if casa else (b, a)
        forma.append("V" if p > c else "D" if p < c else "E")
        pro.append(p)
        contra.append(c)
        tot.append(a + b)
        lista_.append({"data": g["startTime"][:10], "casa": g["homeCompetitor"]["name"], "fora": g["awayCompetitor"]["name"],
                       "placar": f"{a:g} x {b:g}", "r": forma[-1], "liga": g.get("competitionDisplayName") or ""})
    n = len(jogos)
    if not n:
        return {"forma": [], "n": 0, "jogos": []}
    media = lambda xs: round(sum(xs) / len(xs), 1)
    r = {"forma": forma[:5], "n": n, "marcados": media(pro), "sofridos": media(contra), "total": media(tot),
         "vitorias": round(100 * forma.count("V") / n), "jogos": lista_[:5], "overs": []}
    for ln in linhas:
        r["overs"].append({"linha": ln, "pct": round(100 * sum(1 for x in tot if x > ln) / n)})
    if futebol:
        r["ambas"] = round(100 * sum(1 for p, c in zip(pro, contra) if p > 0 and c > 0) / n)
        r["sem_sofrer"] = round(100 * sum(1 for c in contra if c == 0) / n)
    return r


def _num(x):
    m = re.match(r"\s*([+-]?\d+(?:\.\d+)?)", str(x or ""))
    return float(m.group(1)) if m else None


def _mercados(gid):
    """Odds do 365scores do jogo por mercado: [{nome, linhas:[{linha, opcoes:[[nome, odd]]}]}] (sem placar exato)."""
    try:
        j = _guardado(("linhas", gid), 60, lambda: R._get(f"{R.S365}/bets/lines/?games={gid}&{R.P365}", None, validade=60))
    except Exception:
        return []
    grupos = {}
    for ln in j.get("lines") or []:
        nome = ((ln.get("lineType") or {}).get("name") or "").strip()
        if not nome or re.search(r"resultado correto|placar exato|correct score", nome, re.I):
            continue
        ops = [[o.get("name"), (o.get("rate") or {}).get("decimal")] for o in ln.get("options") or []
               if (o.get("rate") or {}).get("decimal")]
        if not ops:
            continue
        g = grupos.setdefault(nome, {"nome": nome, "linhas": []})
        g["linhas"].append({"linha": re.sub(r"\s*(gols?|pontos|goals|escanteios|corners)$", "", str(ln.get("internalOption") or ""), flags=re.I),
                            "opcoes": ops})
    saida = list(grupos.values())
    for g in saida:
        g["linhas"].sort(key=lambda x: (_num(x["linha"]) is None, _num(x["linha"]) or 0))
    return saida[:12]


def detalhe(u, gid):
    """Odds, forma/médias dos 2 times (últimos 10) e H2H de um jogo."""
    gid = int(gid)
    g = _guardado(("jogo", gid), 30, lambda: R._get(f"{R.S365}/game/?{R.P365}&gameId={gid}", None, validade=30)["game"])
    sid = g.get("sportId")
    futebol = sid == 1
    casa, fora = g.get("homeCompetitor") or {}, g.get("awayCompetitor") or {}
    # linhas de over: futebol pelos gols; nos outros, em volta da média de pontos dos dois
    uc, uf = _ultimos(casa.get("id"), sid, g.get("startTime")), _ultimos(fora.get("id"), sid, g.get("startTime"))
    if futebol or sid == 4:
        linhas = [1.5, 2.5, 3.5] if futebol else [4.5, 5.5, 6.5]
    else:
        tots = [x["homeCompetitor"]["score"] + x["awayCompetitor"]["score"] for x in uc + uf]
        m = round(sum(tots) / len(tots)) if tots else 0
        linhas = [m - 10.5, m - 0.5, m + 9.5] if m > 60 else [m - 0.5] if m else []
    try:
        h = _guardado(("h2h", gid), 1800, lambda: R._get(f"{R.S365}/games/h2h/?gameId={gid}&{R.P365}", None,
                                                       validade=1800).get("game") or {})
        h2h = [{"data": x["startTime"][:10], "casa": x["homeCompetitor"]["name"], "fora": x["awayCompetitor"]["name"],
                "placar": f"{x['homeCompetitor']['score']:g} x {x['awayCompetitor']['score']:g}",
                "liga": x.get("competitionDisplayName") or ""}
               for x in h.get("h2hGames") or [] if x.get("statusGroup") == 4
               and isinstance(x["homeCompetitor"].get("score"), (int, float)) and x["homeCompetitor"]["score"] >= 0][:6]
    except Exception:
        h2h = []
    return {"id": gid, "liga": g.get("competitionDisplayName") or "", "inicio": g.get("startTime"), "estado": _estado(g),
            "relogio": g.get("gameTimeDisplay") or g.get("shortStatusText") or "",
            "casa": dict(_time(casa), **_resumo_time(casa.get("id"), uc, futebol, linhas)),
            "fora": dict(_time(fora), **_resumo_time(fora.get("id"), uf, futebol, linhas)),
            "h2h": h2h, "futebol": futebol, "gols": sid in (1, 4), "mercados": _mercados(gid),
            "minhas": _meus_jogos(u).get(gid, []), "link": f"https://www.365scores.com/pt-br/match/{gid}"}
