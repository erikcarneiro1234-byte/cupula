"""
OddsCup (30/11/2026, pedido do usuário: "todo nosso foco será no OddsCup"): painel EV+ de várias casas, no estilo do OddsRadar.
A cada ~1 min (thread do cupula.py) lê as odds das casas com API/fornecedor ABERTO, liga cada jogo à Pinnacle (fair pelo
método power da extensão do Carlin) e guarda as apostas com EV >= 0 em oddscup_dados.json. O painel
(https://150-230-229-46.sslip.io/track/oddscup/, mesmo login do Cúpula Track) lê pela API do track_web ("oddscup").

Casas (fase 1): Golazo (4casters, chave GOLAZO_API_KEY), Bingo em Casa (Betby, autorizado em 27/11), Polymarket (Gamma),
Kalshi (API pública). Mercados: vencedor/1x2, handicap e total, só ANTES do jogo. Props de jogador: fora até ter a FanDuel.
Casas que bloqueiam robô (Stake, 99play, ...) ficam fora: nada de contornar proteção. SÓ MOSTRA, nunca aposta.
"""
import json
import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

import cupula
import winnil as w

log = logging.getLogger("cupula")
ARQ = cupula.PASTA / "oddscup_dados.json"
EV_GUARDA = 0.0  # guarda tudo com EV >= 0 (o painel filtra)
PINNA = {"basketball": 4, "hockey": 19, "football": 15, "soccer": 29, "mma": 22}
NOME_ESPORTE = {"basketball": "Basquete", "hockey": "Hóquei", "football": "Futebol americano", "soccer": "Futebol", "mma": "MMA"}
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
_trava = threading.Lock()
_ultimo = {"rodou": None, "erros": {}}


def _get(url, **params):
    r = requests.get(url, params=params, headers=UA, timeout=40)
    r.raise_for_status()
    return r.json()


def _ts(s):
    if isinstance(s, (int, float)):
        return datetime.fromtimestamp(s, timezone.utc)
    s = str(s).replace("Z", "+00:00").replace(" ", "T")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00", s):
        s += ":00"
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ================================================================ Pinnacle (a referência)
def _pinnacle():
    """{esporte: [evento]}; evento = {id, inicio, casa, fora, liga, ml: {home, away[, draw]}, spread: {pts_casa: (casa, fora)},
    total: {pts: (over, under)}} com odds decimais."""
    out = {}
    for esp, sid in PINNA.items():
        try:
            tudo = w._get(f"{w.API}/sports/{sid}/matchups?brandId=0")
            mk = w._get(f"{w.API}/sports/{sid}/markets/straight?primaryOnly=false")
        except Exception as ex:
            _ultimo["erros"]["Pinnacle"] = str(ex)[:120]
            continue
        evs = {}
        for m in tudo:
            if m.get("type") == "matchup" and not m.get("parentId") and not m.get("isLive") and len(m.get("participants") or []) == 2:
                ps = {p.get("alignment"): p.get("name", "") for p in m["participants"]}
                if "home" in ps and "away" in ps:
                    evs[m["id"]] = {"id": m["id"], "inicio": _ts(m["startTime"]), "casa": ps["home"], "fora": ps["away"],
                                    "liga": (m.get("league") or {}).get("name", ""), "ml": {}, "spread": {}, "total": {}}
        for x in mk:
            e = evs.get(x.get("matchupId"))
            if not e or x.get("period") != 0:
                continue
            ps = {q.get("designation"): q for q in x.get("prices") or [] if q.get("price") is not None}
            if x.get("type") == "moneyline" and "home" in ps and "away" in ps:
                e["ml"] = {k: w.decimal(v["price"]) for k, v in ps.items()}
            elif x.get("type") == "spread" and "home" in ps and "away" in ps and ps["home"].get("points") is not None:
                e["spread"].setdefault(ps["home"]["points"], (w.decimal(ps["home"]["price"]), w.decimal(ps["away"]["price"])))
            elif x.get("type") == "total" and "over" in ps and "under" in ps and ps["over"].get("points") is not None:
                e["total"].setdefault(ps["over"]["points"], (w.decimal(ps["over"]["price"]), w.decimal(ps["under"]["price"])))
        out[esp] = [e for e in evs.values() if e["ml"] or e["spread"] or e["total"]]
    return out


def _par_evento(idx, esporte, a, b, inicio, janela=3 * 3600):
    """(evento, invertido) da Pinnacle para o jogo "a x b" (a = casa na fonte, se ela souber)."""
    na, nb = w.norm(a), w.norm(b)
    melhor = None
    for e in idx.get(esporte) or []:
        dif = abs((e["inicio"] - inicio).total_seconds())
        if dif > janela:
            continue
        nc, nf = w.norm(e["casa"]), w.norm(e["fora"])
        if w._par(na, nc) and w._par(nb, nf):
            inv = False
        elif w._par(na, nf) and w._par(nb, nc):
            inv = True
        else:
            continue
        if melhor is None or dif < melhor[2]:
            melhor = (e, inv, dif)
    return (melhor[0], melhor[1]) if melhor else (None, None)


def _fair(e, mercado, sel, linha=None):
    """Fair (power) da seleção: sel = home/away/draw/over/under; handicap: linha do lado escolhido."""
    if mercado in ("ML", "1x2"):
        ml = e["ml"]
        if "home" not in ml or "away" not in ml:
            return None
        if mercado == "1x2" and "draw" not in ml or mercado == "ML" and "draw" in ml:
            return None
        lados = ["home", "away"] + (["draw"] if "draw" in ml else [])
        fs = dict(zip(lados, w.fair_power([ml[k] for k in lados])))
        return fs.get(sel)
    if mercado == "Handicap":
        pts_casa = linha if sel == "home" else -linha
        par = e["spread"].get(pts_casa)
        if not par:
            return None
        fc, ff = w.fair_power(list(par))
        return fc if sel == "home" else ff
    if mercado == "Total":
        par = e["total"].get(linha)
        if not par:
            return None
        fo, fu = w.fair_power(list(par))
        return fo if sel == "over" else fu
    return None


# ================================================================ fontes
def _of(casa, esporte, a, b, inicio, mercado, sel, odd, linha=None, disp=None, link=None, liga=""):
    return {"casa_ap": casa, "esporte": esporte, "a": a, "b": b, "inicio": inicio, "mercado": mercado, "sel": sel,
            "linha": linha, "odd": odd, "disp": disp, "link": link, "liga_fonte": liga}


def _golazo():
    import golazo_ev as G
    out = []
    for g in G._jogos_golazo():
        if g.get("isSpecials") or g.get("sport") not in PINNA:
            continue
        ini = _ts(g["start"])
        casa = next((p for p in g.get("participants") or [] if p.get("homeAway") == "home"), {})
        fora = next((p for p in g.get("participants") or [] if p.get("homeAway") == "away"), {})
        a, b, esp, lk = casa.get("longName", ""), fora.get("longName", ""), g["sport"], G.SITE + g["id"]

        def add(mercado, sel, ofs, linha=None):
            if (m := G._melhor_qualquer(ofs)):
                out.append(_of("Golazo", esp, a, b, ini, mercado, sel, m[0], linha, m[2], lk, g.get("league")))
        if g.get("homeMoneylines1x2"):
            add("1x2", "home", (g.get("homeMoneylines1x2") or {}).get("homeYes"))
            add("1x2", "away", (g.get("awayMoneylines1x2") or {}).get("awayYes"))
            add("1x2", "draw", (g.get("draw1x2") or {}).get("drawYes"))
        else:
            add("ML", "home", g.get("homeMoneylines"))
            add("ML", "away", g.get("awayMoneylines"))
        for sel, chave in (("home", "homeSpreads"), ("away", "awaySpreads")):
            for linha, ofs in (g.get(chave) or {}).items():
                add("Handicap", sel, ofs, float(linha))
        for sel in ("over", "under"):
            for linha, ofs in (g.get(sel) or {}).items():
                add("Total", sel, ofs, float(linha))
    return out


BINGO_ESPORTE = {"soccer": "soccer", "basketball": "basketball", "ice-hockey": "hockey", "american-football": "football"}
# mercado da Betby -> (nosso mercado, {resultado: seleção}); "incl. overtime" no basquete/futebol americano
BINGO_MERCADOS = {"soccer": {"1": ("1x2", {"1": "home", "2": "draw", "3": "away"}), "18": ("Total", {"12": "over", "13": "under"}),
                             "16": ("Handicap", {"1714": "home", "1715": "away"})},
                  "basketball": {"219": ("ML", {"4": "home", "5": "away"}), "225": ("Total", {"12": "over", "13": "under"}),
                                 "223": ("Handicap", {"1714": "home", "1715": "away"})},
                  "football": {"219": ("ML", {"4": "home", "5": "away"}), "225": ("Total", {"12": "over", "13": "under"}),
                               "223": ("Handicap", {"1714": "home", "1715": "away"})},
                  "hockey": {"18": ("Total", {"12": "over", "13": "under"})}}


def _bingo():
    import bingo as B
    out = []
    sports, cats, tors, eventos = {}, {}, {}, {}
    meta = B._get(B.API.format(tipo="prematch", v=0))
    for d in [meta] + [x for x in (B._tenta("prematch", v) for v in (meta.get("top_events_versions") or []) +
                                   (meta.get("rest_events_versions") or [])) if x]:
        sports.update(d.get("sports") or {})
        cats.update(d.get("categories") or {})
        tors.update(d.get("tournaments") or {})
        eventos.update(d.get("events") or {})
    for eid, e in eventos.items():
        ds = e.get("desc") or {}
        esp = BINGO_ESPORTE.get((sports.get(ds.get("sport")) or {}).get("slug"))
        comp = [c.get("name", "") for c in ds.get("competitors") or []]
        if not esp or ds.get("type") != "match" or len(comp) != 2 or not ds.get("scheduled"):
            continue
        cat, tor = cats.get(ds.get("category")) or {}, tors.get(ds.get("tournament")) or {}
        lk = f"{B.SITE}/{(sports.get(ds.get('sport')) or {}).get('slug')}/{cat.get('slug')}/{tor.get('slug')}/{ds.get('slug')}-{eid}"
        ini = _ts(ds["scheduled"])
        for mid, (mercado, mapa) in BINGO_MERCADOS[esp].items():
            for spec, res in ((e.get("markets") or {}).get(mid) or {}).items():
                linha = None
                if spec:
                    mm = re.search(r"(?:total|hcp)=(-?[\d.]+)", spec)
                    if not mm:
                        continue
                    linha = float(mm.group(1))
                for rid, sel in mapa.items():
                    k = (res.get(rid) or {}).get("k")
                    if not k:
                        continue
                    l = linha if mercado != "Handicap" or sel == "home" else (-linha if linha is not None else None)
                    out.append(_of("Bingo em Casa", esp, comp[0], comp[1], ini, mercado, sel, float(k), l, None, lk,
                                   tor.get("name", "")))
    return out


POLY_ESPORTE = {"nba": "basketball", "cbb": "basketball", "nhl": "hockey", "nfl": "football", "cfb": "football",
                "epl": "soccer", "lal": "soccer", "sea": "soccer", "bun": "soccer", "fl1": "soccer", "ucl": "soccer",
                "ufc": "mma"}


def _polymarket():
    out = []
    series = {x["sport"]: x for x in _get("https://gamma-api.polymarket.com/sports")}
    agora = datetime.now(timezone.utc)
    for chave, esp in POLY_ESPORTE.items():
        s = series.get(chave)
        if not s or not s.get("series"):
            continue
        try:
            evs = _get("https://gamma-api.polymarket.com/events", series_id=s["series"], closed="false", limit=200,
                       end_date_min=agora.strftime("%Y-%m-%dT%H:%M:%SZ"))
        except Exception as ex:
            _ultimo["erros"]["Polymarket"] = str(ex)[:120]
            continue
        for ev in evs:
            mm = re.match(r"\s*(.+?)\s+vs\.?\s+(.+?)\s*$", ev.get("title") or "")
            if not mm:
                continue
            a, b = mm.group(1), mm.group(2)
            lk = f"https://polymarket.com/event/{ev.get('slug')}"
            for m in ev.get("markets") or []:
                tipo, ask, bid = m.get("sportsMarketType"), m.get("bestAsk"), m.get("bestBid")
                if not m.get("gameStartTime") or m.get("closed"):
                    continue
                ini = _ts(m["gameStartTime"])
                if ini <= agora:
                    continue
                try:
                    outs = json.loads(m.get("outcomes") or "[]")
                except ValueError:
                    continue
                if len(outs) != 2:
                    continue
                precos = []  # (nome do resultado, preço de compra)
                if ask and 0.01 < float(ask) < 0.99:
                    precos.append((outs[0], float(ask)))
                if bid and 0.01 < float(bid) < 0.99:
                    precos.append((outs[1], 1 - float(bid)))
                for nome, p in precos:
                    odd = round(1 / p, 3)
                    if tipo == "moneyline":
                        out.append(_of("Polymarket", esp, a, b, ini, "ML" if esp != "soccer" else "?", nome, odd, None, None, lk, chave.upper()))
                    elif tipo == "totals" and m.get("line") is not None:
                        out.append(_of("Polymarket", esp, a, b, ini, "Total", nome.lower(), odd, float(m["line"]), None, lk, chave.upper()))
                    elif tipo == "spreads" and m.get("line") is not None:
                        linha = float(m["line"]) if nome == outs[0] else -float(m["line"])
                        out.append(_of("Polymarket", esp, a, b, ini, "Handicap", nome, odd, linha, None, lk, chave.upper()))
    return [o for o in out if o["mercado"] != "?"]


KALSHI = {"KXNBAGAME": "basketball", "KXNHLGAME": "hockey", "KXNFLGAME": "football", "KXNCAAFGAME": "football",
          "KXNCAAMBGAME": "basketball", "KXUFCFIGHT": "mma"}


def _kalshi():
    out = []
    for serie, esp in KALSHI.items():
        try:
            evs = _get("https://api.elections.kalshi.com/trade-api/v2/events", status="open", limit=200,
                       with_nested_markets="true", series_ticker=serie).get("events") or []
        except Exception as ex:
            _ultimo["erros"]["Kalshi"] = str(ex)[:120]
            continue
        for ev in evs:
            mm = re.match(r"\s*(.+?)\s+(?:vs\.?|at|@)\s+(.+?)\s*$", ev.get("title") or "")
            if not mm:
                continue
            a, b = mm.group(1), mm.group(2)
            for m in ev.get("markets") or []:
                ask = m.get("yes_ask_dollars") or (m.get("yes_ask") / 100 if m.get("yes_ask") else None)
                quando = m.get("expected_expiration_time") or m.get("close_time")
                if not ask or not quando or not 0.01 < float(ask) < 0.99:
                    continue
                p = float(ask)
                p_eff = p + 0.07 * p * (1 - p)  # taxa da Kalshi (taker) entra no preço
                # o jogo começa ~3 h antes do "expected_expiration" (Kalshi não dá a hora do início)
                ini = _ts(quando) - timedelta(hours=3)
                out.append(_of("Kalshi", esp, a, b, ini, "ML", m.get("yes_sub_title") or "", round(1 / p_eff, 3), None, None,
                               f"https://kalshi.com/markets/{serie.lower()}", serie))
    return out


FONTES = {"Golazo": _golazo, "Bingo em Casa": _bingo, "Polymarket": _polymarket, "Kalshi": _kalshi}


# ================================================================ junta tudo
def _sel_lado(o, e, inv):
    """Seleção da fonte -> home/away/draw/over/under da Pinnacle (nome do time vira lado)."""
    s = o["sel"]
    if s in ("over", "under", "draw"):
        return s
    if s in ("home", "away"):
        return s if not inv else ("away" if s == "home" else "home")
    ns = w.norm(s)
    if w._par(ns, w.norm(e["casa"])) and not w._par(ns, w.norm(e["fora"])):
        return "home"
    if w._par(ns, w.norm(e["fora"])) and not w._par(ns, w.norm(e["casa"])):
        return "away"
    if s.lower() in ("over", "under"):
        return s.lower()
    return None


def _texto_aposta(o, e, lado):
    nome = {"home": e["casa"], "away": e["fora"], "draw": "Empate", "over": "Mais de", "under": "Menos de"}[lado]
    if o["mercado"] == "Total":
        return f"{nome} {o['linha']:g}", "Total"
    if o["mercado"] == "Handicap":
        return f"{nome} {o['linha']:+g}", "Handicap"
    return nome, {"ML": "Vencedor", "1x2": "Resultado final (1X2)"}[o["mercado"]]


def varrer():
    if not _trava.acquire(blocking=False):
        return None
    try:
        return _varrer()
    finally:
        _trava.release()


def _varrer():
    t0 = time.time()
    _ultimo["erros"] = {}
    idx = _pinnacle()
    agora = datetime.now(timezone.utc)
    linhas, contagem = [], {}
    for nome, f in FONTES.items():
        try:
            ofs = f()
        except Exception as ex:
            _ultimo["erros"][nome] = f"{type(ex).__name__}: {str(ex)[:100]}"
            log.error(f"OddsCup: {nome} ({type(ex).__name__}: {ex})")
            continue
        contagem[nome] = [len(ofs), 0]
        for o in ofs:
            if o["inicio"] <= agora + timedelta(minutes=1):
                continue
            e, inv = _par_evento(idx, o["esporte"], o["a"], o["b"], o["inicio"],
                                 janela=6 * 3600 if o["casa_ap"] == "Kalshi" else 3 * 3600)
            if not e:
                continue
            contagem[nome][1] += 1
            lado = _sel_lado(o, e, inv)
            if not lado:
                continue
            linha = o["linha"]
            if o["mercado"] == "Handicap" and linha is not None and inv and o["sel"] in ("home", "away"):
                pass  # a linha já é do lado escolhido
            fair = _fair(e, o["mercado"], lado, linha)
            if not fair or fair <= 1:
                continue
            ev = o["odd"] / fair - 1
            if ev < EV_GUARDA:
                continue
            aposta, mercado = _texto_aposta(o, e, lado)
            linhas.append({"ev": round(ev, 4), "jogo": f"{e['casa']} x {e['fora']}", "liga": e["liga"],
                           "esporte": NOME_ESPORTE.get(o["esporte"], o["esporte"]), "inicio": e["inicio"].isoformat(),
                           "aposta": aposta, "mercado": mercado, "casa": o["casa_ap"], "odd": round(o["odd"], 3),
                           "justa": fair, "disp": round(o["disp"], 2) if o["disp"] is not None else None,
                           "link": o["link"], "kelly": round(max(0, (o["odd"] / fair - 1) / (o["odd"] - 1)) / 4, 4),
                           "visto": agora.isoformat(timespec="seconds")})
    linhas.sort(key=lambda x: -x["ev"])
    dados = {"atualizado": agora.isoformat(timespec="seconds"), "segundos": round(time.time() - t0, 1),
             "casas": {k: {"ofertas": v[0], "ligadas": v[1]} for k, v in contagem.items()},
             "erros": _ultimo["erros"], "linhas": linhas[:3000]}
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQ)
    log.info(f"OddsCup: {len(linhas)} apostas EV>=0 em {dados['segundos']} s ({contagem})")
    return dados


def dados():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"linhas": [], "atualizado": None, "casas": {}, "erros": {}}
