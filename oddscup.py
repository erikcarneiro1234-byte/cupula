"""
OddsCup (30/11/2026, pedido do usuário: "todo nosso foco será no OddsCup"): painel EV+ de várias casas, no estilo do OddsRadar.
Roda sem parar numa thread própria (iniciar()): lê ao mesmo tempo a Pinnacle e as casas com API/fornecedor ABERTO, liga
cada jogo à Pinnacle (justa pelo método power da extensão do Carlin) e grava oddscup_dados.json. Painel:
https://150-230-229-46.sslip.io/track/oddscup/ (mesmo login do Cúpula Track; API POST /track/api/oddscup).

Contra EV FALSO ("o atraso precisa ser zero, não podemos ter chance de captar EV falso", 30/11):
  - só antes do jogo (a Pinnacle sem login atrasa ao vivo; antes do jogo ela bate 100% com a Pinnacle que a Golazo usa —
    conferido em 30/11, 16 de 16 odds iguais);
  - VOTAÇÃO DE JUSTAS: além da Pinnacle, cada referência independente que tiver os dois lados do mesmo mercado (Golazo/
    4casters, Polymarket, Kalshi — cada uma sem a margem) dá a sua justa. Se a mediana delas se afasta da Pinnacle
    (> 2 pontos de probabilidade ou > 10%), a linha é marcada "suspeita" (ex.: 30/11 Bucks x Spurs, a Pinnacle tirou o
    jogo do ar por notícia e o EV ficou falso). "N de M justas" = quantas referências também dão EV+;
  - EV acima de 15% em mercado de jogo = suspeita; mercado que não compara igual não entra (total de hóquei da Bingo é só
    tempo normal, o da Pinnacle tem prorrogação);
  - liquidez e preço de Polymarket/Kalshi conferidos no livro de ofertas na hora (EV >= 0,5%);
  - o painel esconde tudo se a última volta tiver mais de 2 min.
Casas que bloqueiam robô (Stake, 99play, ...) ficam fora: nada de contornar proteção. SÓ MOSTRA, nunca aposta.
"""
import json
import logging
import re
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

import cupula
import winnil as w

log = logging.getLogger("cupula")
ARQ = cupula.PASTA / "oddscup_dados.json"
# 02/12: FONTE dos dados do painel. "autotracker" = recria a tela Oportunidades do AutoTracker (puxa SÓ de lá,
# com logos das casas e sharps de referência; modelo oddscup_modelo.html). "proprio" = pipeline antigo (nós puxamos
# das APIs e comparamos com a Pinnacle; modelo oddscup_modelo_proprio.html). Pra voltar ao antigo: troque para "proprio".
FONTE = "autotracker"
EV_GUARDA = 0.0  # guarda tudo com EV >= 0 (o painel filtra)
EV_SUSPEITO = 0.15
TOL_ABS, TOL_REL = 0.02, 0.10  # justa das referências x Pinnacle (probabilidade)
PAUSA = 3  # segundos de folga entre uma volta e outra (volta a cada ~10 s)
PINNA = {"basketball": 4, "hockey": 19, "football": 15, "soccer": 29, "mma": 22}
SLUG_PINNA = {"basketball": "basketball", "hockey": "hockey", "football": "football", "soccer": "soccer", "mma": "mixed-martial-arts"}
ANTES_MIN = 5  # jogo a menos de 5 min do início some (a casa já está fechando o mercado; 30/11 Crusaders)
NOME_ESPORTE = {"basketball": "Basquete", "hockey": "Hóquei", "football": "Futebol americano", "soccer": "Futebol", "mma": "MMA"}
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
_trava = threading.Lock()
_loop = {"thread": None}
_sessao = requests.Session()
_sessao.headers.update(UA)
_sessao.mount("https://", requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=40))


def _get(url, **params):
    r = _sessao.get(url, params=params, timeout=30)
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


# ================================================================ Pinnacle (a referência principal)
def _pinnacle_esporte(esp):
    sid = PINNA[esp]
    tudo = w._get(f"{w.API}/sports/{sid}/matchups?brandId=0")
    mk = w._get(f"{w.API}/sports/{sid}/markets/straight?primaryOnly=false")
    evs = {}
    for m in tudo:
        if m.get("type") == "matchup" and not m.get("parentId") and not m.get("isLive") and len(m.get("participants") or []) == 2:
            ps = {p.get("alignment"): p.get("name", "") for p in m["participants"]}
            if "home" in ps and "away" in ps:
                liga = (m.get("league") or {}).get("name", "")
                evs[m["id"]] = {"id": m["id"], "inicio": _ts(m["startTime"]), "casa": ps["home"], "fora": ps["away"],
                                "liga": liga, "ml": {}, "spread": {}, "total": {}, "limite": {},
                                "base": bool(w._BASE.search(f"{ps['home']} {ps['away']} {liga}".lower())),
                                "nc": w.norm(ps["home"]), "nf": w.norm(ps["away"]),
                                "link": f"https://www.pinnacle.com/en/{SLUG_PINNA[esp]}/{w.slug(liga)}/"
                                        f"{w.slug(ps['home'])}-vs-{w.slug(ps['away'])}/{m['id']}/"}
    for x in mk:
        e = evs.get(x.get("matchupId"))
        if not e or x.get("period") != 0:
            continue
        ps = {q.get("designation"): q for q in x.get("prices") or [] if q.get("price") is not None}
        lim = max([l.get("amount") or 0 for l in x.get("limits") or []] or [0])
        if x.get("type") == "moneyline" and "home" in ps and "away" in ps:
            e["ml"] = {k: w.decimal(v["price"]) for k, v in ps.items()}
            e["limite"]["ml"] = lim
        elif x.get("type") == "spread" and "home" in ps and "away" in ps and ps["home"].get("points") is not None:
            e["spread"].setdefault(ps["home"]["points"], (w.decimal(ps["home"]["price"]), w.decimal(ps["away"]["price"])))
            e["limite"].setdefault(f"s{ps['home']['points']}", lim)
        elif x.get("type") == "total" and "over" in ps and "under" in ps and ps["over"].get("points") is not None:
            e["total"].setdefault(ps["over"]["points"], (w.decimal(ps["over"]["price"]), w.decimal(ps["under"]["price"])))
            e["limite"].setdefault(f"t{ps['over']['points']}", lim)
    return [e for e in evs.values() if e["ml"] or e["spread"] or e["total"]]


def _sem_cidade(x, y):
    """Tira as palavras que os DOIS times do jogo têm (a cidade num clássico local): 01/12 "Maccabi Petah Tikva x Hapoel
    Petah Tikva" (ivibet) ligou com "Beitar Petah Tikva x Maccabi Ironi Amishav Petah Tikva" (Pinnacle) só pelo "Petah Tikva".
    Se um nome ficar vazio, fica o original."""
    comum = set(x.split()) & set(y.split())
    if not comum:
        return x, y
    x2, y2 = " ".join(p for p in x.split() if p not in comum), " ".join(p for p in y.split() if p not in comum)
    return (x2, y2) if x2 and y2 else (x, y)


_SINONIMO = {"utd": "united", "atl": "atletico"}


def _par_time(a, b, a0, b0):
    """a/b = nomes sem a cidade (ver _sem_cidade); a0/b0 = originais. Igual ao winnil._par, mas se tirou a cidade e um dos
    nomes só tem palavra genérica (sobrou "maccabi"), só liga com as MESMAS palavras (01/12: "Maccabi Petah Tikva" ligava
    com "Maccabi Bnei Abu Snan")."""
    if a0 == b0:
        return True
    ga, gb = set(a.split()) - w.GENERICOS, set(b.split()) - w.GENERICOS
    if (ga and gb) or (a == a0 and b == b0):
        return w._par(a, b)
    return {_SINONIMO.get(p, p) for p in a.split()} == {_SINONIMO.get(p, p) for p in b.split()}


def _par_evento(idx, esporte, a, b, inicio, janela=3 * 3600, liga=""):
    """(evento, invertido) da Pinnacle para o jogo "a x b" (a = casa na fonte, se ela souber). Time principal nunca liga com
    reserva/sub-21/feminino (30/11: Crusaders x Carrick da Bingo ligou com o da Reserve League e deu EV falso de 18%)."""
    na0, nb0 = w.norm(a), w.norm(b)
    na, nb = _sem_cidade(na0, nb0)
    base_fonte = bool(w._BASE.search(f"{a} {b} {liga}".lower())) or any(x in f" {a} {b} {liga} ".lower() for x in w._BASE_OK)
    melhor = None
    for e in idx.get(esporte) or []:
        dif = abs((e["inicio"] - inicio).total_seconds())
        if dif > janela or e["base"] != base_fonte:
            continue
        nc, nf = _sem_cidade(e["nc"], e["nf"])
        if _par_time(na, nc, na0, e["nc"]) and _par_time(nb, nf, nb0, e["nf"]):
            inv = False
        elif _par_time(na, nf, na0, e["nf"]) and _par_time(nb, nc, nb0, e["nc"]):
            inv = True
        else:
            continue
        if melhor is None or dif < melhor[2]:
            melhor = (e, inv, dif)
    return (melhor[0], melhor[1]) if melhor else (None, None)


def _fair(e, mercado, sel, linha=None):
    """Justa Pinnacle (power): sel = home/away/draw/over/under; handicap: linha do lado escolhido."""
    if mercado in ("ML", "1x2"):
        ml = e["ml"]
        if "home" not in ml or "away" not in ml:
            return None
        if mercado == "1x2" and "draw" not in ml or mercado == "ML" and "draw" in ml:
            return None
        lados = ["home", "away"] + (["draw"] if "draw" in ml else [])
        return dict(zip(lados, w.fair_power([ml[k] for k in lados]))).get(sel)
    if mercado == "Handicap":
        par = e["spread"].get(linha if sel == "home" else -linha)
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


def _chave_mercado(mercado, lado, linha):
    """Mesmo mercado/linha/lado em qualquer casa (handicap do ponto de vista do lado escolhido)."""
    return (mercado, lado, None if linha is None else round(float(linha), 2))


# ================================================================ fontes
def _of(casa, esporte, a, b, inicio, mercado, sel, odd, linha=None, disp=None, link=None, liga="", pj=None, extra=None):
    """Oferta de uma casa. pj = a justa da PRÓPRIA casa para essa seleção (probabilidade sem margem), se ela for
    referência (bolsa/mercado de previsão com os dois lados)."""
    return {"casa_ap": casa, "esporte": esporte, "a": a, "b": b, "inicio": inicio, "mercado": mercado, "sel": sel,
            "linha": linha, "odd": odd, "disp": disp, "link": link, "liga_fonte": liga, "pj": pj, "extra": extra or {}}


def _degraus(ofertas, conv=None):
    """Livro de um lado: [[odd decimal, US$ disponível]] da melhor para a pior (mesma odd somada), até 8 degraus."""
    import golazo_ev as G
    soma = {}
    for x in ofertas or []:
        if x.get("odds") is None or (x.get("sumUntaken") or 0) <= 0:
            continue
        o = round(G._decimal_am(x["odds"]), 3)
        soma[o] = soma.get(o, 0) + x["sumUntaken"]
    return [[o, round(v, 2)] for o, v in sorted(soma.items(), reverse=True)[:8]]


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
        melhor = {}  # (mercado, sel, linha) -> (odd, disponível)
        livros = {}  # (mercado, sel, linha) -> degraus
        if g.get("homeMoneylines1x2"):
            for sel, ofs in (("home", (g.get("homeMoneylines1x2") or {}).get("homeYes")),
                             ("away", (g.get("awayMoneylines1x2") or {}).get("awayYes")),
                             ("draw", (g.get("draw1x2") or {}).get("drawYes"))):
                if (m := G._melhor_qualquer(ofs)):
                    melhor[("1x2", sel, None)] = (m[0], m[2])
                    livros[("1x2", sel, None)] = _degraus(ofs)
        else:
            for sel, ofs in (("home", g.get("homeMoneylines")), ("away", g.get("awayMoneylines"))):
                if (m := G._melhor_qualquer(ofs)):
                    melhor[("ML", sel, None)] = (m[0], m[2])
                    livros[("ML", sel, None)] = _degraus(ofs)
        for sel, chave in (("home", "homeSpreads"), ("away", "awaySpreads")):
            for linha, ofs in (g.get(chave) or {}).items():
                if (m := G._melhor_qualquer(ofs)):
                    melhor[("Handicap", sel, float(linha))] = (m[0], m[2])
                    livros[("Handicap", sel, float(linha))] = _degraus(ofs)
        for sel in ("over", "under"):
            for linha, ofs in (g.get(sel) or {}).items():
                if (m := G._melhor_qualquer(ofs)):
                    melhor[("Total", sel, float(linha))] = (m[0], m[2])
                    livros[("Total", sel, float(linha))] = _degraus(ofs)
        # justa da própria bolsa: os dois lados com pelo menos US$ 100 (power)
        for (mercado, sel, linha), (odd, disp) in melhor.items():
            if mercado == "1x2":
                lados = [melhor.get(("1x2", s, None)) for s in ("home", "away", "draw")]
            elif mercado == "ML":
                lados = [melhor.get(("ML", s, None)) for s in ("home", "away")]
            elif mercado == "Handicap":
                outro = ("Handicap", "away" if sel == "home" else "home", -linha)
                lados = [melhor.get(("Handicap", sel, linha)), melhor.get(outro)]
            else:
                lados = [melhor.get(("Total", sel, linha)), melhor.get(("Total", "under" if sel == "over" else "over", linha))]
            pj = None
            if all(x and x[1] >= 100 for x in lados) and sum(1 / x[0] for x in lados) > 1:
                fs = w.fair_power([x[0] for x in lados])
                idx = (["home", "away", "draw"].index(sel) if mercado in ("1x2", "ML") else 0)
                pj = 1 / fs[idx]
            out.append(_of("Golazo", esp, a, b, ini, mercado, sel, odd, linha, disp, lk, g.get("league"), pj,
                           {"livro": livros.get((mercado, sel, linha))}))
    return out


BINGO_ESPORTE = {"soccer": "soccer", "basketball": "basketball", "american-football": "football"}
# mercado da Betby -> (nosso mercado, {resultado: seleção}); basquete/futebol americano: "incl. overtime" (igual à Pinnacle).
# (hóquei fora: o total da Bingo é só tempo normal e o da Pinnacle tem prorrogação — dava EV falso, 30/11)
BINGO_MERCADOS = {"soccer": {"1": ("1x2", {"1": "home", "2": "draw", "3": "away"}), "18": ("Total", {"12": "over", "13": "under"}),
                             "16": ("Handicap", {"1714": "home", "1715": "away"})},
                  "basketball": {"219": ("ML", {"4": "home", "5": "away"}), "225": ("Total", {"12": "over", "13": "under"}),
                                 "223": ("Handicap", {"1714": "home", "1715": "away"})},
                  "football": {"219": ("ML", {"4": "home", "5": "away"}), "225": ("Total", {"12": "over", "13": "under"}),
                               "223": ("Handicap", {"1714": "home", "1715": "away"})}}


def _bingo():
    import bingo as B
    out = []
    sports, cats, tors, eventos = {}, {}, {}, {}
    meta = B._get(B.API.format(tipo="prematch", v=0))
    vs = (meta.get("top_events_versions") or []) + (meta.get("rest_events_versions") or [])
    with ThreadPoolExecutor(8) as ex:
        pedacos = [x for x in ex.map(lambda v: B._tenta("prematch", v), vs) if x]
    for d in [meta] + pedacos:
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
                    mm = re.fullmatch(r"(?:total|hcp)=(-?[\d.]+)", spec)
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

    def busca(chave):
        s = series.get(chave)
        if not s or not s.get("series"):
            return chave, []
        return chave, _get("https://gamma-api.polymarket.com/events", series_id=s["series"], closed="false", limit=200,
                           end_date_min=agora.strftime("%Y-%m-%dT%H:%M:%SZ"))
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(busca, POLY_ESPORTE))
    for chave, evs in res:
        esp = POLY_ESPORTE[chave]
        for ev in evs:
            mm = re.match(r"\s*(.+?)\s+vs\.?\s+(.+?)\s*$", ev.get("title") or "")
            if not mm:
                continue
            a, b = mm.group(1), mm.group(2)
            lk = f"https://polymarket.com/event/{ev.get('slug')}"
            for m in ev.get("markets") or []:
                tipo, ask, bid = m.get("sportsMarketType"), m.get("bestAsk"), m.get("bestBid")
                if not m.get("gameStartTime") or m.get("closed") or tipo not in ("moneyline", "totals", "spreads"):
                    continue
                if tipo == "moneyline" and esp == "soccer":
                    continue  # no futebol o "moneyline" da Polymarket é Sim/Não de cada time (3 vias): não compara com 1x2
                ini = _ts(m["gameStartTime"])
                if ini <= agora:
                    continue
                try:
                    outs = json.loads(m.get("outcomes") or "[]")
                    tokens = json.loads(m.get("clobTokenIds") or "[]")
                except ValueError:
                    continue
                if len(outs) != 2 or len(tokens) != 2:
                    continue
                ask, bid = float(ask or 0), float(bid or 0)
                mid = (ask + bid) / 2 if 0 < bid < ask < 1 and ask - bid <= 0.04 else None  # justa da própria Polymarket
                for i, (nome, p) in enumerate(((outs[0], ask), (outs[1], 1 - bid if bid else 0))):
                    if not 0.01 < p < 0.99:
                        continue
                    pj = None if mid is None else (mid if i == 0 else 1 - mid)
                    extra = {"token": tokens[i]}
                    if tipo == "moneyline":
                        out.append(_of("Polymarket", esp, a, b, ini, "ML", nome, round(1 / p, 4), None, None, lk, chave.upper(), pj, extra))
                    elif tipo == "totals" and m.get("line") is not None:
                        out.append(_of("Polymarket", esp, a, b, ini, "Total", nome.lower(), round(1 / p, 4), float(m["line"]), None, lk,
                                       chave.upper(), pj, extra))
                    elif tipo == "spreads" and m.get("line") is not None:
                        linha = float(m["line"]) if i == 0 else -float(m["line"])
                        out.append(_of("Polymarket", esp, a, b, ini, "Handicap", nome, round(1 / p, 4), linha, None, lk,
                                       chave.upper(), pj, extra))
    return out


KALSHI = {"KXNBAGAME": "basketball", "KXNHLGAME": "hockey", "KXNFLGAME": "football", "KXNCAAFGAME": "football",
          "KXNCAAMBGAME": "basketball", "KXUFCFIGHT": "mma"}


def _taxa_kalshi(p):
    return 0.07 * p * (1 - p)  # taxa de quem pega a oferta (taker), por contrato de US$ 1


def _kalshi():
    out = []

    def busca(serie):
        return serie, _get("https://api.elections.kalshi.com/trade-api/v2/events", status="open", limit=200,
                           with_nested_markets="true", series_ticker=serie).get("events") or []
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(busca, KALSHI))
    for serie, evs in res:
        esp = KALSHI[serie]
        for ev in evs:
            mm = re.match(r"\s*(.+?)\s+(?:vs\.?|at|@)\s+(.+?)\s*$", ev.get("title") or "")
            if not mm:
                continue
            a, b = mm.group(1), mm.group(2)
            ms = []
            for m in ev.get("markets") or []:
                ask = float(m.get("yes_ask_dollars") or 0) or ((m.get("yes_ask") or 0) / 100)
                bid = float(m.get("yes_bid_dollars") or 0) or ((m.get("yes_bid") or 0) / 100)
                quando = m.get("expected_expiration_time") or m.get("close_time")
                if quando and 0.01 < ask < 0.99:
                    ms.append((m, ask, bid, quando))
            mids = [(a_ + b_) / 2 for _, a_, b_, _ in ms if 0 < b_ < a_ and a_ - b_ <= 0.04]
            soma = sum(mids) if len(mids) == len(ms) == 2 else None
            for m, ask, bid, quando in ms:
                pj = ((ask + bid) / 2) / soma if soma else None
                ini = _ts(quando) - timedelta(hours=3)  # a Kalshi não dá o início: ~3 h antes do "expected_expiration"
                out.append(_of("Kalshi", esp, a, b, ini, "ML", m.get("yes_sub_title") or "",
                               round(1 / (ask + _taxa_kalshi(ask)), 4), None, None, f"https://kalshi.com/markets/{serie.lower()}",
                               serie, pj, {"ticker": m.get("ticker")}))
    return out


COPAWIN_INTERVALO = 600  # 30/11: a cada ~10 s a CopaWin bloqueou o IP do servidor (403 no site todo) -> 1 leitura a cada 10 min
COPAWIN_PAUSA_403 = 2 * 3600
PAUSAS = cupula.PASTA / "oddscup_pausas.json"  # a pausa sobrevive às atualizações (antes cada deploy recomeçava as 2 h)


def _pausa_ler(nome):
    try:
        return float(json.loads(PAUSAS.read_text(encoding="utf-8")).get(nome) or 0)
    except Exception:
        return 0.0


def _pausa_gravar(nome, ate):
    try:
        d = json.loads(PAUSAS.read_text(encoding="utf-8")) if PAUSAS.exists() else {}
    except Exception:
        d = {}
    d[nome] = ate
    PAUSAS.write_text(json.dumps(d), encoding="utf-8")


_copawin_pausa = [_pausa_ler("copawin")]


def _copawin():
    """CopaWin (wncopa.com, API própria): 1x2 de todos os jogos de futebol, lido DEVAGAR (a cada 10 min; recusou = pausa
    de 2 h — nunca forçar). A data da CopaWin às vezes vem +1 dia (29/11): o cruzamento tenta também 24 h antes."""
    if time.time() < _copawin_pausa[0]:
        raise RuntimeError(f"CopaWin recusou o acesso; pausa até {datetime.fromtimestamp(_copawin_pausa[0], timezone(timedelta(hours=-3))):%H:%M}")
    if time.time() - _cache_fonte.get("copawin", (0, None))[0] < COPAWIN_INTERVALO:
        return _cache_fonte["copawin"][1]
    try:
        return _copawin_ler()
    except requests.HTTPError as ex:
        if ex.response is not None and ex.response.status_code in (403, 429):
            _copawin_pausa[0] = time.time() + COPAWIN_PAUSA_403
            _pausa_gravar("copawin", _copawin_pausa[0])
            log.warning("OddsCup: CopaWin recusou (403/429) — pausa de 2 h")
        raise


def _copawin_ler():
    todos = _get("https://wncopa.com/api/events").get("data") or []
    if todos:  # a planilha Win To Nil usa a lista guardada se a CopaWin recusar depois
        try:
            arq = cupula.PASTA / "copawin_eventos.json"
            arq.with_suffix(".tmp").write_text(json.dumps({"quando": time.time(), "data": todos}), encoding="utf-8")
            arq.with_suffix(".tmp").replace(arq)
        except Exception:
            pass
    evs = [e for e in todos if e.get("sport") == "football" and e.get("status") == "pending"]
    ids = [str(e["id"]) for e in evs]

    def lote(i):
        return (_get("https://wncopa.com/api/odds/batch", ids=",".join(ids[i:i + 40])).get("data") or {})
    odds = {}
    for i in range(0, len(ids), 40):  # uma consulta por vez, com folga (nada de rajada)
        odds.update(lote(i))
        time.sleep(1)
    out = []
    for e in evs:
        h2h = next((m for m in odds.get(str(e["id"])) or [] if m.get("market") == "h2h"), None)
        if not h2h:
            continue
        ini = _ts(e["commence_time"])
        for oc in h2h.get("outcomes") or []:
            if oc.get("sel") in ("home", "away", "draw") and oc.get("price"):
                out.append(_of("CopaWin", "soccer", e.get("home_team", ""), e.get("away_team", ""), ini, "1x2", oc["sel"],
                               float(oc["price"]), None, None, "https://wncopa.com/", e.get("league", ""),
                               extra={"um_dia": True}))
    _cache_fonte["copawin"] = (time.time(), out)
    return out


BR365_ESPORTE = {66: "soccer", 67: "basketball"}


def _br365():
    """br365 (API do próprio site, /sports-native-api): resultado final dos jogos por campeonato (futebol 1x2,
    basquete vencedor)."""
    base = "https://www.br365.io/sports-native-api/api/v2"
    if time.time() - _cache_fonte.get("br365", (0, None))[0] < 120:  # ~40 campeonatos por leitura: a cada 2 min
        return _cache_fonte["br365"][1]
    camps = [c for c in (_get(f"{base}/menu/championships").get("data") or []) if c.get("sportId") in BR365_ESPORTE]

    def camp(c):
        try:
            return c, (_get(f"{base}/events", championshipId=c["id"], pageSize=40).get("data") or {}).get("events") or []
        except Exception:
            return c, []
    out = []
    with ThreadPoolExecutor(8) as ex:
        for c, evs in ex.map(camp, camps):
            esp = BR365_ESPORTE[c["sportId"]]
            for e in evs:
                comp = [x.get("name", "") for x in e.get("competitors") or []]
                if e.get("live") or len(comp) != 2 or not e.get("startDate"):
                    continue
                ini = _ts(e["startDate"])
                for m in e.get("markets") or []:
                    if m.get("typeId") != 1:
                        continue
                    for o in m.get("odds") or []:
                        if o.get("status") != 0 or not o.get("price"):
                            continue
                        sel = {1: "home", 2: "draw", 3: "away"}.get(o.get("typeId"))
                        if not sel:
                            continue
                        mercado = "1x2" if esp == "soccer" else "ML"
                        if mercado == "ML" and sel == "draw":
                            continue
                        out.append(_of("br365", esp, comp[0], comp[1], ini, mercado, sel, float(o["price"]), None, None,
                                       "https://www.br365.io/sports", c.get("name", "")))
                        _br365_det["lista"][e["id"]] = (esp, comp[0], comp[1], ini, c.get("name", ""))
    _cache_fonte["br365"] = (time.time(), out)
    _br365_detalhes_fundo()
    return out + list(_br365_det["ofertas"])


# detalhes (total/handicap) da br365: em SEGUNDO PLANO e devagar (1 jogo a cada 2 s, próximas 24 h, renova a cada 10 min)
_br365_det = {"lista": {}, "ofertas": [], "quando": 0.0, "rodando": False}


def _br365_detalhes_fundo():
    if _br365_det["rodando"] or time.time() - _br365_det["quando"] < 600:
        return
    _br365_det["rodando"] = True

    def faz():
        try:
            base = "https://www.br365.io/sports-native-api/api/v2"
            agora = datetime.now(timezone.utc)
            out = []
            for eid, (esp, a, b, ini, liga) in list(_br365_det["lista"].items()):
                if not agora < ini < agora + timedelta(hours=24) or esp != "soccer":
                    continue
                try:
                    d = _get(f"{base}/events/{eid}", integration="24games2").get("data") or {}
                except requests.HTTPError as ex:
                    if ex.response is not None and ex.response.status_code in (403, 429):
                        log.warning("OddsCup: br365 recusou os detalhes — paro por agora")
                        break
                    continue
                except Exception:
                    continue
                ev = d.get("event", d)
                for m in ev.get("markets") or []:
                    if m.get("typeId") not in (16, 18):
                        continue
                    for o in m.get("odds") or []:
                        mm = re.search(r"\(?([+-]?\d+(?:,\d+)?)\)?\s*$", o.get("label") or "")
                        sel = {12: "over", 13: "under", 1714: "home", 1715: "away"}.get(o.get("typeId"))
                        if o.get("status") != 0 or not o.get("price") or not sel or not mm:
                            continue
                        linha = float(mm.group(1).replace(",", "."))
                        out.append(_of("br365", esp, a, b, ini, "Total" if m["typeId"] == 18 else "Handicap", sel, float(o["price"]),
                                       linha, None, "https://www.br365.io/sports", liga))
                time.sleep(2)
            _br365_det["ofertas"] = out
            _br365_det["quando"] = time.time()
        finally:
            _br365_det["rodando"] = False
    threading.Thread(target=faz, daemon=True, name="br365-detalhes").start()


IVI_ESPORTE = {1: "soccer", 2: "basketball", 17: "football"}
IVI_ALIAS = {1: "football", 2: "basketball", 17: "american-football"}


def _link_ivibet(ev, liga):
    """Link direto do jogo (30/11: o padrão do site é /br/prematch/<esporte>/<id-liga>-<liga>/<id-jogo>-<jogo>)."""
    if not liga:
        return "https://ivibet4.com/br/prematch"
    # 01/12: o site monta o pedaço da liga a partir do NOME ("Taça do Rei" -> "ta-a-do-rei"); com o translationSlug
    # ("taca-do-rei") ele jogava para a lista de futebol.
    nome_liga = re.sub(r"[^a-z0-9]+", "-", (liga.get("name") or "").lower()).strip("-") or liga.get("translationSlug") or ""
    return (f"https://ivibet4.com/br/prematch/{IVI_ALIAS.get(ev.get('sportId'), 'football')}/{liga['id']}-"
            f"{nome_liga}/{ev['id']}-{ev.get('translationSlug') or ev.get('defaultSlug') or ''}")
IVI_ESPORTE_BINGO = {"soccer": "soccer", "basketball": "basketball", "football": "football"}
_desde = {}  # (jogo, mercado, aposta, casa) -> quando apareceu na lista
_cache_fonte = {}  # fonte -> (quando, ofertas): casa pesada é lida a cada 30 s, não a cada volta


def _ivibet():
    """ivibet (API do próprio site, platform.ivibet4.com/api/event/list): mesmos códigos de mercado da Bingo (Betradar:
    1 = 1x2, 18 = total, 16 = handicap no futebol; 219/225/223 no basquete e futebol americano, com prorrogação)."""
    if time.time() - _cache_fonte.get("ivibet", (0, None))[0] < 60:  # (30/11: espaçado para a casa não bloquear)
        return _cache_fonte["ivibet"][1]
    url = "https://platform.ivibet4.com/api/event/list"

    def pagina(args):
        sid, pg = args
        q = [("lang", "pt"), ("relations", "odds"), ("relations", "competitors"), ("relations", "league"), ("oddsExists_eq", "1"),
             ("main", "1"), ("period", "0"), ("sportId_eq", str(sid)), ("limit", "50"), ("page", str(pg)), ("status_in", "0"),
             ("isLive", "false")]
        r = _sessao.get(url, params=q, headers={"Referer": "https://ivibet4.com/"}, timeout=30)
        r.raise_for_status()
        return sid, r.json().get("data") or {}
    primeiras = {}
    with ThreadPoolExecutor(3) as ex:
        for sid, d in ex.map(pagina, [(s_, 1) for s_ in IVI_ESPORTE]):
            primeiras[sid] = d
    resto = [(sid, pg) for sid, d in primeiras.items() for pg in range(2, min(int(d.get("lastPage") or 1), 40) + 1)]
    with ThreadPoolExecutor(8) as ex:
        paginas = list(primeiras.items()) + list(ex.map(pagina, resto))
    out = []
    for sid, d in paginas:
        esp = IVI_ESPORTE[sid]
        rel = d.get("relations") or {}
        comps = {c["id"]: c.get("name", "") for c in rel.get("competitors") or []}
        ligas = {l["id"]: l.get("name", "") for l in rel.get("league") or []}
        ligas_obj = {l["id"]: l for l in rel.get("league") or []}
        odds = rel.get("odds") or {}
        for ev in d.get("items") or []:
            a, b = comps.get(ev.get("competitor1Id")), comps.get(ev.get("competitor2Id"))
            if not a or not b or not ev.get("time"):
                continue
            ini = _ts(ev["time"].replace(" ", "T") + "+00:00")
            lk = _link_ivibet(ev, ligas_obj.get(ev.get("leagueId")))
            mapa_esp = BINGO_MERCADOS[IVI_ESPORTE_BINGO[esp]]
            for m in odds.get(str(ev["id"])) or []:
                info = mapa_esp.get(str(m.get("vendorMarketId")))
                if not info or m.get("status") != 1:
                    continue
                mercado, mapa = info
                spec, linha = m.get("specifiers") or "", None
                if spec:
                    mm = re.fullmatch(r"(?:total|hcp)=(-?[\d.]+)", spec)
                    if not mm:
                        continue
                    linha = float(mm.group(1))
                for oc in m.get("outcomes") or []:
                    sel = mapa.get(str(oc.get("vendorOutcomeId")))
                    if not sel or not oc.get("active") or not oc.get("odds"):
                        continue
                    l = linha if mercado != "Handicap" or sel == "home" else (-linha if linha is not None else None)
                    out.append(_of("ivibet", esp, a, b, ini, mercado, sel, float(oc["odds"]), l, None, lk,
                                   ligas.get(ev.get("leagueId"), "")))
    _cache_fonte["ivibet"] = (time.time(), out)
    return out


FINTA_ESPORTE = {"Football": ("soccer", "1X2"), "Basketball": ("basketball", "Moneyline"), "Ice Hockey": ("hockey", "Moneyline"),
                 "American Football": ("football", "Moneyline"), "MMA": ("mma", "Moneyline")}


def _finta():
    """Finta (finta.win, API do próprio site: /rs/finta/public/lobby): mercado principal de cada jogo (1x2 no futebol,
    vencedor nos outros) com a odd atual."""
    d = _get("https://finta.win/rs/finta/public/lobby")
    out = []
    for g in d.get("games") or []:
        info = FINTA_ESPORTE.get(g.get("sport"))
        if not info or g.get("locked") or g.get("mk") != info[1] or not g.get("starts_at"):
            continue
        esp, mk = info
        mercado = "1x2" if mk == "1X2" else "ML"
        for x in g.get("x") or []:
            if len(x) < 3 or x[1] not in ("home", "away", "draw") or not x[2]:
                continue
            if mercado == "ML" and x[1] == "draw":
                continue
            out.append(_of("Finta", esp, g.get("home", ""), g.get("away", ""), _ts(g["starts_at"]), mercado, x[1], float(x[2]),
                           None, None, f"https://finta.win/jogo/{g['id']}", g.get("league", "")))
    return out + _finta_completo(d.get("games") or [])


def _finta_completo(jogos):
    """Handicap e total da Finta (/public/match/<id>), lidos a cada 60 s. Futebol: "Spread" (asiático) e "Total" (90 min);
    basquete: só o total COM prorrogação ("Extra: Total {Full time with overtimes}") — o "Total" simples dela é sem
    prorrogação e a Pinnacle conta a prorrogação."""
    if time.time() - _cache_fonte.get("finta", (0, None))[0] < 120:
        return _cache_fonte["finta"][1]
    alvo = [g for g in jogos if g.get("sport") in ("Football", "Basketball") and not g.get("locked") and g.get("starts_at")]

    def jogo(g):
        try:
            return g, _get(f"https://finta.win/rs/finta/public/match/{g['id']}")
        except Exception:
            return g, {}
    out = []
    with ThreadPoolExecutor(8) as ex:
        for g, d in ex.map(jogo, alvo[:400]):
            esp = "soccer" if g["sport"] == "Football" else "basketball"
            for m in d.get("markets") or []:
                nome = m.get("market")
                if m.get("period") != 0:
                    continue
                if esp == "soccer" and nome in ("Spread", "Total") or esp == "basketball" and nome == "Extra: Total {Full time with overtimes}":
                    mercado = "Handicap" if nome == "Spread" else "Total"
                else:
                    continue
                for sel in m.get("selections") or []:
                    if sel.get("locked") or not sel.get("odd") or sel.get("selection") not in ("home", "away", "over", "under"):
                        continue
                    out.append(_of("Finta", esp, g.get("home", ""), g.get("away", ""), _ts(g["starts_at"]), mercado, sel["selection"],
                                   float(sel["odd"]), float(sel.get("line") or 0), None, f"https://finta.win/jogo/{g['id']}", g.get("league", "")))
    _cache_fonte["finta"] = (time.time(), out)
    return out


# ================================================================ Super Odds
SUPER_MERCADO = {"Moneyline": "ML", "1X2": "1x2", "Total": "Total", "Spread": "Handicap", "Double Chance": "DC", "Draw no bet": "DNB"}


def _justa_perna(e, mercado, lado, linha, esp):
    """Justa Pinnacle de uma perna de Super Odd (inclui chance dupla e empate anula)."""
    if mercado in ("DC", "DNB"):
        ml = e["ml"]
        if not all(k in ml for k in ("home", "away", "draw")):
            return None
        ps = dict(zip(("home", "away", "draw"), (1 / f for f in w.fair_power([ml["home"], ml["away"], ml["draw"]]))))
        if mercado == "DNB":
            p = ps[lado] / (ps["home"] + ps["away"]) if lado in ("home", "away") else None
        else:
            p = {"dc_1x": ps["home"] + ps["draw"], "dc_12": ps["home"] + ps["away"], "dc_x2": ps["draw"] + ps["away"]}.get(lado)
        return round(1 / p, 3) if p else None
    if mercado in ("Total", "Handicap") and esp != "soccer":
        return None  # fora do futebol o total/handicap da Finta é sem prorrogação
    if mercado == "1x2" and esp != "soccer":
        mercado = "ML"
    return _fair(e, mercado, lado, linha)


def _supers_finta(idx, agora):
    d = _get("https://finta.win/rs/finta/public/promos.js")
    lista = list(d.get("supers") or [])
    dia = d.get("day") or {}
    for m in dia.get("markets") or []:  # Super Odd do dia: cada seleção turbinada vira uma aposta de uma perna
        for sl in m.get("sels") or []:
            if sl.get("odd") and sl.get("normal") and sl["odd"] > sl["normal"]:
                lista.append({"id": f"dia-{sl.get('sel_id')}", "kind": "dia", "odd": sl["odd"], "normal_total": sl["normal"],
                              "legs": [dict(bid=dia.get("bid"), home=dia.get("home"), away=dia.get("away"), league=dia.get("league"),
                                            sport="Football", starts_at=dia.get("starts_at"), market=m.get("market"),
                                            sel=sl.get("sel"), line=m.get("line"), period=m.get("period"), label=sl.get("label"))]})
    out = []
    for s_ in lista:
        if s_.get("taken") or not s_.get("odd") or not s_.get("legs"):
            continue
        justa, pernas, jogos, falta = 1.0, [], set(), None
        for lg in s_["legs"]:
            esp = (FINTA_ESPORTE.get(lg.get("sport")) or (None,))[0]
            mercado = SUPER_MERCADO.get(lg.get("market"))
            if not esp or not mercado or (lg.get("period") or 0) != 0 or not lg.get("starts_at"):
                falta = f"mercado {lg.get('market')} não comparável"
                break
            ini = _ts(lg["starts_at"])
            e, inv = _par_evento(idx, esp, lg.get("home", ""), lg.get("away", ""), ini, liga=lg.get("league") or "")
            if not e:
                falta = "jogo não está na Pinnacle"
                break
            lado = lg.get("sel")
            if lado in ("home", "away") and inv:
                lado = "away" if lado == "home" else "home"
            linha = float(lg.get("line") or 0) if mercado in ("Total", "Handicap") else None
            f = _justa_perna(e, mercado, lado, linha, esp)
            if not f:
                falta = f"Pinnacle sem a linha de {lg.get('label') or lg.get('market')}"
                break
            justa *= f
            jogos.add(e["id"])
            pernas.append({"texto": lg.get("label") or f"{lg.get('market')} {lg.get('sel')}", "justa": f, "jogo": f"{e['casa']} x {e['fora']}",
                           "inicio": e["inicio"].isoformat(), "link_pinna": e["link"], "liga": e["liga"]})
        if any(lg.get("player") or str(lg.get("market", "")).startswith("Player") for lg in s_["legs"]):
            # Golden Boost "time vence + pontos do jogador" (01/12, opção B do usuário): prop de jogador não tem justa
            # (só com a FanDuel) -> aparece na aba só com a odd turbinada e o aumento, sem EV
            out += _super_sem_justa(s_, agora)
            continue
        if falta or not pernas:
            continue
        if min(_ts(p_["inicio"]) for p_ in pernas) <= agora + timedelta(minutes=ANTES_MIN):
            continue
        justa = round(justa, 3)
        ev = s_["odd"] / justa - 1
        mesmo_jogo = len(jogos) < len(pernas)
        out.append({"ev": round(ev, 4), "jogo": " / ".join(dict.fromkeys(p_["jogo"] for p_ in pernas)), "liga": pernas[0]["liga"],
                    "esporte": "Super Odd" + (" relâmpago" if s_.get("flash") else ""), "inicio": min(p_["inicio"] for p_ in pernas),
                    "aposta": " + ".join(p_["texto"] for p_ in pernas),
                    "mercado": f"Super Odd ({len(pernas)} perna{'s' if len(pernas) > 1 else ''}) · normal {s_.get('normal_total')}",
                    "casa": "Finta", "odd": s_["odd"], "justa": justa, "disp": s_.get("max_stake"),
                    "link": (f"https://finta.win/jogo/{s_['legs'][0].get('bid')}" if len(s_["legs"]) == 1 and s_["legs"][0].get("bid")
                             else "https://finta.win/super-odds"), "kelly": round(max(0, ev / (s_["odd"] - 1)) / 4, 4),
                    "justas": [{"casa": "Pinnacle", "justa": justa}], "votos": 1 if ev > 0 else 0,
                    "suspeita": "pernas do mesmo jogo: a justa multiplicada é aproximada (as pernas dependem uma da outra)" if mesmo_jogo else None,
                    "limite_pinna": None, "visto": agora.isoformat(timespec="seconds"), "livro": None,
                    "link_pinna": pernas[0]["link_pinna"], "aba": "super", "pernas": pernas, "ate": s_.get("ends_at")})
    return out


def _super_sem_justa(s_, agora):
    """Super Odd com prop de jogador: lista sem justa/EV (o painel mostra "sem justa"), com o aumento sobre a normal."""
    legs = s_["legs"]
    inis = [_ts(lg["starts_at"]) for lg in legs if lg.get("starts_at")]
    if not inis or min(inis) <= agora + timedelta(minutes=ANTES_MIN):
        return []
    def txt(lg):
        if lg.get("player"):
            lado = {"over": "mais de", "under": "menos de"}.get(lg.get("side"), lg.get("side") or "")
            return f"{lg['player']} {lg.get('stat') or ''} {lado} {lg.get('line') or ''}".replace("  ", " ").strip()
        return lg.get("label") or f"{lg.get('market')} {lg.get('sel')}"
    normal = s_.get("normal_total")
    aum = f" (+{(s_['odd'] / normal - 1) * 100:.0f}%)" if normal else ""
    jogos = list(dict.fromkeys(f"{lg.get('home', '')} x {lg.get('away', '')}" for lg in legs))
    return [{"ev": None, "jogo": " / ".join(jogos), "liga": legs[0].get("league", ""),
             "esporte": "Golden Boost" if s_.get("kind") == "golden" else "Super Odd", "inicio": min(inis).isoformat(),
             "aposta": " + ".join(txt(lg) for lg in legs),
             "mercado": f"Super Odd ({len(legs)} pernas) · normal {normal} → {s_['odd']}{aum}",
             "casa": "Finta", "odd": s_["odd"], "justa": None, "disp": s_.get("max_stake"),
             "link": f"https://finta.win/jogo/{legs[0]['bid']}" if len(jogos) == 1 and legs[0].get("bid") else "https://finta.win/super-odds",
             "kelly": None, "justas": [], "votos": 0,
             "suspeita": "prop de jogador: sem justa (só com a FanDuel) — aqui só o aumento sobre a odd normal",
             "limite_pinna": None, "visto": agora.isoformat(timespec="seconds"), "livro": None, "link_pinna": None,
             "aba": "super", "pernas": None, "ate": s_.get("ends_at"), "sem_justa": True}]


AT_CASA = {"betbluff": "Betbluff", "campeonbet": "Campeonbet", "froggybet": "Froggybet",
           "99play": "99play", "oddsturbo": "OddsTurbo", "bingoemcasa": "Bingo em Casa"}


def _supers_autotracker(idx, agora):
    """Superodds do AutoTracker (6 casas, inclusive a 99play). A justa e o EV são DELES (não da Pinnacle)."""
    import autotracker
    try:
        ofs = autotracker.superodds()
    except autotracker.TokenVencido:
        return []
    out = []
    for o in ofs:
        if not o.get("inicio") or not o.get("odd") or not o.get("pernas"):
            continue
        ini = _ts(o["inicio"])
        if ini <= agora + timedelta(minutes=ANTES_MIN):
            continue
        ev, justa, odd = o.get("ev"), o.get("justa"), o["odd"]
        normal, aum = o.get("normal"), o.get("aumento") or 0
        casa = AT_CASA.get(o.get("casa"), (o.get("casa") or "").title())
        fnorm = f"{normal:.2f}".replace(".", ",") if normal else "?"
        fodd = f"{odd:.2f}".replace(".", ",")
        maisp = f" (+{aum * 100:.0f}%)" if aum else ""
        pernas = [{"texto": p.get("texto", ""), "justa": p.get("justa"), "jogo": o.get("jogo", ""),
                   "inicio": o["inicio"], "link_pinna": None, "liga": o.get("liga", "")} for p in o["pernas"]]
        out.append({
            "ev": round(ev, 4) if ev is not None else None,
            "jogo": o.get("jogo", ""), "liga": o.get("liga", ""), "esporte": "Super Odd",
            "inicio": o["inicio"], "aposta": " + ".join(p.get("texto", "") for p in o["pernas"]),
            "mercado": f"Super Odd ({len(o['pernas'])} perna{'s' if len(o['pernas']) > 1 else ''}) · normal {fnorm} → {fodd}{maisp}",
            "casa": casa, "odd": odd, "justa": justa, "disp": None, "link": o.get("url"),
            "kelly": round(max(0, ev / (odd - 1)) / 4, 4) if (ev is not None and odd > 1) else None,
            "justas": [{"casa": "AutoTracker", "justa": justa}] if justa else [],
            "votos": 1 if (ev is not None and ev > 0) else 0,
            "suspeita": o.get("aviso") or "justa e EV do AutoTracker (não da Pinnacle)",
            "limite_pinna": None, "visto": agora.isoformat(timespec="seconds"), "livro": None, "link_pinna": None,
            "aba": "super", "pernas": pernas, "ate": o.get("ate"), "sem_justa": justa is None})
    return out


IVI_BOOST = 1.04  # 30/11: a turbinada da ivibet = odd normal x 1,04 arredondada para cima (conferido na tela: 2,95 -> 3,07; 2,12 -> 2,21)


def _supers_ivibet(idx, agora):
    """Odds turbinadas da ivibet (api/v4/boosted-odds + event/list?oddsBooster=1): cada uma é uma seleção simples."""
    import math
    H = {"Referer": "https://ivibet4.com/"}
    bs = (_sessao.get("https://platform.ivibet4.com/api/v4/boosted-odds", params={"clientType": 0, "countryCode": "BR"},
                      headers=H, timeout=30).json().get("data") or [])
    if not bs:
        return []
    q = [("lang", "pt"), ("relations", "odds"), ("relations", "competitors"), ("relations", "league"), ("oddsBooster", "1"),
         ("status_in", "0"), ("isLive", "false"), ("limit", "50"), ("period", "0")]
    d = _sessao.get("https://platform.ivibet4.com/api/event/list", params=q, headers=H, timeout=30).json().get("data") or {}
    rel = d.get("relations") or {}
    comps = {c["id"]: c.get("name", "") for c in rel.get("competitors") or []}
    ligas = {l["id"]: l.get("name", "") for l in rel.get("league") or []}
    evs = {e["id"]: e for e in d.get("items") or []}
    out = []
    for bo in bs:
        ev = evs.get(bo.get("eventId"))
        if not ev or ev.get("sportId") not in IVI_ESPORTE:
            continue
        esp = IVI_ESPORTE[ev["sportId"]]
        m = next((m for m in (rel.get("odds") or {}).get(str(ev["id"])) or []
                  if m.get("id") == bo.get("marketId") and (m.get("specifiers") or None) == (bo.get("specifiers") or None)), None)
        info = BINGO_MERCADOS[IVI_ESPORTE_BINGO[esp]].get(str((m or {}).get("vendorMarketId")))
        oc = next((o for o in (m or {}).get("outcomes") or [] if o.get("id") == bo.get("outcomeId")), None)
        if not m or not info or not oc or not oc.get("odds"):
            continue
        mercado, mapa = info
        sel = mapa.get(str(oc.get("vendorOutcomeId")))
        linha = None
        if m.get("specifiers"):
            mm = re.fullmatch(r"(?:total|hcp)=(-?[\d.]+)", m["specifiers"])
            if not mm:
                continue
            linha = float(mm.group(1))
            if mercado == "Handicap" and sel == "away":
                linha = -linha
        a, b = comps.get(ev.get("competitor1Id"), ""), comps.get(ev.get("competitor2Id"), "")
        ini = _ts(ev["time"].replace(" ", "T") + "+00:00")
        e, inv = _par_evento(idx, esp, a, b, ini, liga=ligas.get(ev.get("leagueId"), ""))
        if not sel or not e or e["inicio"] <= agora + timedelta(minutes=ANTES_MIN):
            continue
        lado = ("away" if sel == "home" else "home") if inv and sel in ("home", "away") else sel
        justa = _fair(e, mercado, lado, linha)
        if not justa:
            continue
        normal = float(oc["odds"])
        odd = math.ceil(normal * IVI_BOOST * 100 - 1e-9) / 100
        ev_ = odd / justa - 1
        nome = {"home": e["casa"], "away": e["fora"], "draw": "Empate", "over": "Mais de", "under": "Menos de"}[lado]
        aposta = f"{nome} {linha:g}" if mercado == "Total" else f"{nome} {linha:+g}" if mercado == "Handicap" else nome
        out.append({"ev": round(ev_, 4), "jogo": f"{e['casa']} x {e['fora']}", "liga": e["liga"], "esporte": "Odd turbinada",
                    "inicio": e["inicio"].isoformat(), "aposta": aposta,
                    "mercado": f"{ {'1x2': 'Resultado final (1X2)', 'ML': 'Vencedor'}.get(mercado, mercado)} · turbinada (normal {normal:g})",
                    "casa": "ivibet", "odd": odd, "justa": justa, "disp": None,
                    "link": _link_ivibet(ev, next((l for l in rel.get("league") or [] if l["id"] == ev.get("leagueId")), None)),
                    "kelly": round(max(0, ev_ / (odd - 1)) / 4, 4),
                    "justas": [{"casa": "Pinnacle", "justa": justa}], "votos": 1 if ev_ > 0 else 0, "suspeita": None,
                    "limite_pinna": None, "visto": agora.isoformat(timespec="seconds"), "livro": None, "link_pinna": e["link"],
                    "aba": "super",
                    "pernas": [{"texto": aposta, "justa": justa, "jogo": f"{e['casa']} x {e['fora']}", "link_pinna": e["link"]}]})
    return out


FONTES = {"Golazo": _golazo, "Bingo em Casa": _bingo, "Polymarket": _polymarket, "Kalshi": _kalshi,
          "br365": _br365, "ivibet": _ivibet, "Finta": _finta}  # (CopaWin fora: bloqueou o IP do servidor, 30/11)


# ================================================================ livro de ofertas (na hora)
def _livro(linha):
    """Preço e liquidez reais no livro de ofertas (Polymarket/Kalshi): atualiza odd/disp da linha; None se sumiu."""
    ex = linha.pop("_extra", {})
    try:
        if linha["casa"] == "Polymarket" and ex.get("token"):
            b = _get("https://clob.polymarket.com/book", token_id=ex["token"])
            asks = sorted(((float(a["price"]), float(a["size"])) for a in b.get("asks") or []), key=lambda x: x[0])
            if not asks:
                return None
            p, tam = asks[0]
            linha["odd"], linha["disp"] = round(1 / p, 4), round(p * tam, 2)
            linha["livro"] = [[round(1 / pp, 3), round(pp * tt, 2)] for pp, tt in asks[:8]]
        elif linha["casa"] == "Kalshi" and ex.get("ticker"):
            b = _get(f"https://api.elections.kalshi.com/trade-api/v2/markets/{ex['ticker']}/orderbook").get("orderbook") or {}
            nos = b.get("no_dollars") or [[x[0] / 100, x[1]] for x in b.get("no") or []]
            if not nos:
                return None
            nos = sorted(((float(x[0]), float(x[1])) for x in nos), key=lambda x: -x[0])
            preco_no, qtd = nos[0]
            p = round(1 - preco_no, 4)  # comprar "Sim" = pegar a melhor oferta de "Não"
            if not 0.01 < p < 0.99:
                return None
            linha["odd"], linha["disp"] = round(1 / (p + _taxa_kalshi(p)), 4), round(p * qtd, 2)
            linha["livro"] = [[round(1 / ((1 - pn) + _taxa_kalshi(1 - pn)), 3), round((1 - pn) * q, 2)]
                              for pn, q in nos[:8] if 0.01 < 1 - pn < 0.99]
        else:
            return linha
    except Exception:
        return linha  # livro fora do ar: fica o preço da lista (sem liquidez)
    linha["ev"] = round(linha["odd"] / linha["justa"] - 1, 4)
    linha["kelly"] = round(max(0, linha["ev"] / (linha["odd"] - 1)) / 4, 4)
    return linha


# ================================================================ junta tudo
def _sel_lado(o, e, inv):
    """Seleção da fonte -> home/away/draw/over/under da Pinnacle (nome do time vira lado)."""
    s = o["sel"]
    if s in ("over", "under", "draw"):
        return s
    if s in ("home", "away"):
        return s if not inv else ("away" if s == "home" else "home")
    if s.lower() in ("over", "under"):
        return s.lower()
    ns = w.norm(s)
    em_casa, em_fora = w._par(ns, w.norm(e["casa"])), w._par(ns, w.norm(e["fora"]))
    if em_casa and not em_fora:
        return "home"
    if em_fora and not em_casa:
        return "away"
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
    erros = {}
    with ThreadPoolExecutor(10) as ex:  # tudo ao mesmo tempo: a Pinnacle e as casas no mesmo instante
        fp = {esp: ex.submit(_pinnacle_esporte, esp) for esp in PINNA}
        ff = {nome: ex.submit(f) for nome, f in FONTES.items()}
        idx = {}
        for esp, f in fp.items():
            try:
                idx[esp] = f.result()
            except Exception as e:
                erros["Pinnacle"] = f"{esp}: {type(e).__name__}"
        fontes = {}
        for nome, f in ff.items():
            try:
                fontes[nome] = f.result()
            except Exception as e:
                erros[nome] = f"{type(e).__name__}: {str(e)[:100]}"
                log.error(f"OddsCup: {nome} ({type(e).__name__}: {e})")
    lido = datetime.now(timezone.utc)
    agora = lido
    contagem, ligadas, refs, cache = {}, [], {}, {}
    for nome, ofs in fontes.items():
        contagem[nome] = [len(ofs), 0]
        for o in ofs:
            if o["inicio"] <= agora + timedelta(minutes=ANTES_MIN):
                continue
            ck = (o["esporte"], o["a"], o["b"], o["inicio"], o["liga_fonte"])  # cada jogo é cruzado UMA vez
            if ck not in cache:
                cache[ck] = _par_evento(idx, o["esporte"], o["a"], o["b"], o["inicio"],
                                        janela=6 * 3600 if o["casa_ap"] == "Kalshi" else 3 * 3600, liga=o["liga_fonte"] or "")
                if not cache[ck][0] and (o["extra"] or {}).get("um_dia"):  # CopaWin com a data +1 dia
                    cache[ck] = _par_evento(idx, o["esporte"], o["a"], o["b"], o["inicio"] - timedelta(days=1),
                                            janela=3 * 3600, liga=o["liga_fonte"] or "")
            e, inv = cache[ck]
            if e and e["inicio"] <= agora + timedelta(minutes=ANTES_MIN):
                continue
            if not e:
                continue
            lado = _sel_lado(o, e, inv)
            if not lado:
                continue
            contagem[nome][1] += 1
            k = (e["id"],) + _chave_mercado(o["mercado"], lado, o["linha"])
            if o["pj"]:
                refs.setdefault(k, []).append((o["casa_ap"], o["pj"]))
            ligadas.append((o, e, lado, k))
    linhas = []
    for o, e, lado, k in ligadas:
        fair = _fair(e, o["mercado"], lado, o["linha"])
        if not fair or fair <= 1:
            continue
        ev = o["odd"] / fair - 1
        if ev < EV_GUARDA:
            continue
        aposta, mercado = _texto_aposta(o, e, lado)
        outras = [(c, p) for c, p in refs.get(k, []) if c != o["casa_ap"]]
        p_pin = 1 / fair
        justas = [{"casa": "Pinnacle", "justa": fair}] + [{"casa": c, "justa": round(1 / p, 3)} for c, p in outras]
        votos = sum(1 for j in justas if o["odd"] > j["justa"])
        suspeita = None
        if outras:
            med = statistics.median(p for _, p in outras)
            if abs(med - p_pin) > max(TOL_ABS, TOL_REL * p_pin):
                suspeita = f"referências não batem com a Pinnacle (justa {1 / med:.2f} x {fair:.2f})"
        if ev > EV_SUSPEITO and not suspeita:
            suspeita = f"EV acima de {EV_SUSPEITO * 100:.0f}%"
        lim = e["limite"].get("ml" if o["mercado"] in ("ML", "1x2") else
                              f"s{o['linha'] if lado == 'home' else -o['linha']}" if o["mercado"] == "Handicap" else f"t{o['linha']}")
        linhas.append({"ev": round(ev, 4), "jogo": f"{e['casa']} x {e['fora']}", "liga": e["liga"],
                       "esporte": NOME_ESPORTE.get(o["esporte"], o["esporte"]), "inicio": e["inicio"].isoformat(),
                       "aposta": aposta, "mercado": mercado, "casa": o["casa_ap"], "odd": round(o["odd"], 3), "justa": fair,
                       "disp": round(o["disp"], 2) if o["disp"] is not None else None, "link": o["link"],
                       "kelly": round(max(0, ev / (o["odd"] - 1)) / 4, 4), "justas": justas, "votos": votos,
                       "suspeita": suspeita, "limite_pinna": lim, "visto": lido.isoformat(timespec="seconds"),
                       "livro": (o["extra"] or {}).get("livro"), "link_pinna": e["link"], "_extra": o["extra"]})
    # Polymarket/Kalshi com EV: preço e liquidez reais no livro de ofertas agora
    conferir = [l for l in linhas if l["casa"] in ("Polymarket", "Kalshi") and l["ev"] >= 0.005]
    with ThreadPoolExecutor(12) as ex:
        conferidas = list(ex.map(_livro, conferir[:200]))
    tirar = {id(a) for a, b in zip(conferir[:200], conferidas) if b is None}
    linhas = [l for l in linhas if id(l) not in tirar and l["ev"] >= EV_GUARDA]
    for l in linhas:
        l.pop("_extra", None)
        l["votos"] = sum(1 for j in l["justas"] if l["odd"] > j["justa"])
    linhas.sort(key=lambda x: -x["ev"])
    vistas, unicas = set(), []  # a mesma aposta da mesma casa uma vez só (a de maior odd)
    for l in linhas:
        k = (l["jogo"], l["mercado"], l["aposta"], l["casa"])
        if k not in vistas:
            vistas.add(k)
            unicas.append(l)
    linhas = unicas
    supers = []  # Super Odds (aba própria no painel): mostra todas, com EV positivo ou não
    for nome_s, f_s in (("Finta", _supers_finta), ("ivibet", _supers_ivibet), ("AutoTracker", _supers_autotracker)):
        try:
            supers += f_s(idx, datetime.now(timezone.utc))
        except Exception as ex:
            erros[f"Super Odds {nome_s}"] = f"{type(ex).__name__}: {str(ex)[:80]}"
    linhas = linhas[:3000] + sorted(supers, key=lambda x: -(x["ev"] if x["ev"] is not None else -9))
    # "desde" = quando a aposta apareceu na lista pela 1ª vez (02/12: ordem "Mais recentes" no painel). Some da lista e
    # volta -> conta de novo.
    agora_iso, vistas_agora = datetime.now(timezone.utc).isoformat(timespec="seconds"), {}
    for l in linhas:
        k = (l["jogo"], l["mercado"], l["aposta"], l["casa"])
        vistas_agora[k] = _desde.get(k, agora_iso)
        l["desde"] = vistas_agora[k]
    _desde.clear()
    _desde.update(vistas_agora)
    dados = {"atualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lido": lido.isoformat(timespec="seconds"),
             "segundos": round(time.time() - t0, 1), "casas": {k: {"ofertas": v[0], "ligadas": v[1]} for k, v in contagem.items()},
             "erros": erros, "linhas": linhas}
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQ)
    return dados


def _varrer_autotracker():
    """Monta o oddscup_dados.json a partir do feed de EV+ do AutoTracker (nenhuma leitura própria/Pinnacle)."""
    t0 = time.time()
    import autotracker
    erros, linhas, casas = {}, [], {}
    gerado = None
    try:
        p = autotracker.linhas_painel()
        linhas, casas, gerado = p["linhas"], p["casas"], p.get("gerado")
    except autotracker.TokenVencido:
        erros["AutoTracker"] = "token vencido — me manda um novo (ver docs/memoria/autotracker.md)"
    except Exception as ex:
        erros["AutoTracker"] = f"{type(ex).__name__}: {str(ex)[:80]}"
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    dados = {"atualizado": agora, "lido": gerado or agora, "segundos": round(time.time() - t0, 1),
             "casas": casas, "erros": erros, "linhas": linhas, "fonte": "autotracker"}
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQ)
    return dados


def _laco():
    while True:
        t = time.time()
        try:
            d = _varrer_autotracker() if FONTE == "autotracker" else varrer()
            if d and int(t) % 600 < 40:
                log.info(f"OddsCup[{FONTE}]: {len(d['linhas'])} oportunidades, volta de {d['segundos']} s")
        except Exception as ex:
            log.error(f"OddsCup: volta falhou ({type(ex).__name__}: {ex})")
        try:
            import autotracker
            autotracker.postar_99play()  # superodds novas da 99play no Envios Cúpula (seu próprio controle de 60 s)
        except Exception as ex:
            log.error(f"AutoTracker: postar_99play falhou ({type(ex).__name__}: {ex})")
        try:
            import aposta_auto_at
            aposta_auto_at.rodar()  # 16/12: AutoTracker -> aposta na Golazo pela API (simulação até o dono ligar)
        except Exception as ex:
            log.error(f"Aposta auto AutoTracker: falhou ({type(ex).__name__}: {ex})")
        alvo = 15 if FONTE == "autotracker" else 10  # o feed do AutoTracker é grande (~20 MB): não puxa mais que ~1x/15 s
        time.sleep(max(PAUSA, alvo - (time.time() - t)))


def iniciar():
    """Liga o laço do OddsCup (uma vez só)."""
    if _loop["thread"] and _loop["thread"].is_alive():
        return
    _loop["thread"] = threading.Thread(target=_laco, daemon=True, name="oddscup")
    _loop["thread"].start()


def dados():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"linhas": [], "atualizado": None, "casas": {}, "erros": {}}
