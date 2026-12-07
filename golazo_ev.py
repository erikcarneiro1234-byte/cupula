"""
EV+ na Golazo (30/11/2026, pedido do usuário): compara as ofertas da Golazo (exchange da 4casters, API com a chave
GOLAZO_API_KEY do .env) com a fair da Pinnacle (mesma API pública da planilha Win To Nil, método power da extensão do
Carlin) e avisa no privado do AUTOMAÇÃO quando a Golazo paga acima da fair:
  - EV mínimo 2,5% (EV_MIN); oferta com pelo menos US$ 30 disponíveis (MIN_DISPONIVEL);
  - mercados: vencedor (1x2 no futebol), handicap, total e props de jogador (NBA/NHL/NFL);
  - só antes do jogo (a Pinnacle sem login atrasa ao vivo);
  - SÓ AVISO: quem aposta é o usuário (aposta automática é proibida no projeto).
Cada aviso fica em golazo_ev.json com a fair na hora; no início do jogo grava a fair de fechamento (CLV).
A FanDuel (pedida para comparar as props) é só dos EUA: não dá para ler daqui, as props vão só contra a Pinnacle.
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
API = "https://api.4casters.io"
SITE = "https://golazo44.com/exchange-single/"
EV_MIN = 0.025
MIN_DISPONIVEL = 30.0
PROPS = False  # 30/11: props de jogador fora até ter a FanDuel (a sharp das props); comparar com a Pinnacle não serve
ESTADO = cupula.PASTA / "golazo_ev.json"
PINNA_ESPORTE = {"basketball": 4, "hockey": 19, "football": 15, "soccer": 29, "mma": 22}
LIGAS_BASE = {"NBA": "basketball", "NBA-PROPS": "basketball", "NCAAB": "basketball", "NHL": "hockey", "NHL-PROPS": "hockey",
              "NFL": "football", "NFL-PROPS": "football", "NCAAF": "football", "UFCMMA": "mma",
              "PREMIER-LEAGUE": "soccer", "LA-LIGA": "soccer"}
_trava = threading.Lock()
_ligas = dict(LIGAS_BASE)


# ---------------------------------------------------------------- Golazo
def _gz(caminho, **params):
    k = cupula._env("GOLAZO_API_KEY")
    if not k:
        raise RuntimeError("sem GOLAZO_API_KEY no .env")
    r = requests.get(API + caminho, params=params, timeout=40,
                     headers={"Authorization": k, "Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.json().get("data") or {}


def _decimal_am(o):
    o = float(o)
    return 1 + (o / 100 if o > 0 else 100 / -o)


def _melhor(ofertas):
    """Melhor oferta (maior odd) com pelo menos MIN_DISPONIVEL: (odd decimal, americana, disponível) ou None."""
    boas = [x for x in ofertas or [] if (x.get("sumUntaken") or 0) >= MIN_DISPONIVEL and x.get("odds") is not None]
    if not boas:
        return None
    x = max(boas, key=lambda x: _decimal_am(x["odds"]))
    return _decimal_am(x["odds"]), x["odds"], x["sumUntaken"]


def _jogos_golazo():
    try:  # ligas que aparecem nas "melhores ofertas" entram sozinhas
        for x in _gz("/exchange/getBestOdds").get("odds") or []:
            g = (x.get("additionalInfo") or {}).get("game") or {}
            if g.get("league") and g.get("sport") in PINNA_ESPORTE:
                _ligas.setdefault(g["league"], g["sport"])
    except Exception as ex:
        log.error(f"Golazo EV: melhores ofertas ({ex})")
    def liga_(item):  # (30/11) todas as ligas ao mesmo tempo: uma por vez levava ~8 s
        liga, esporte = item
        try:
            d = _gz("/exchange/getOrderbookPaginated", leagueRequested=liga, sportRequested=esporte, limit=500,
                    timeZone="America/Sao_Paulo")
        except Exception as ex:
            log.error(f"Golazo EV: {liga} ({ex})")
            return []
        return [g for g in d.get("games") or [] if not g.get("live") and not g.get("ended")]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as ex:
        return [g for lista in ex.map(liga_, list(_ligas.items())) for g in lista]


# ---------------------------------------------------------------- Pinnacle
def _pinnacle(esporte):
    sid = PINNA_ESPORTE[esporte]
    tudo = w._get(f"{w.API}/sports/{sid}/matchups?withSpecials=true&brandId=0")
    mk = {}
    for x in w._get(f"{w.API}/sports/{sid}/markets/straight?primaryOnly=false&withSpecials=true"):
        if x.get("period") == 0:
            mk.setdefault(x.get("matchupId"), []).append(x)
    jogos, props = [], []
    for m in tudo:
        if m.get("isLive"):
            continue
        if m.get("special"):
            if (m["special"].get("category") == "Player Props" and len(m.get("participants") or []) == 2):
                props.append(m)
        elif m.get("type") == "matchup" and not m.get("parentId") and len(m.get("participants") or []) == 2:
            jogos.append(m)
    return jogos, props, mk


def _inicio(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _casa_fora(m):
    ps = {p.get("alignment"): p.get("name", "") for p in m.get("participants") or []}
    return ps.get("home", ""), ps.get("away", "")


def _par_jogo(g, jogos):
    casa = next((p["longName"] for p in g.get("participants") or [] if p.get("homeAway") == "home"), "")
    fora = next((p["longName"] for p in g.get("participants") or [] if p.get("homeAway") == "away"), "")
    ini = _inicio(g["start"])
    melhor, nota = None, None
    for m in jogos:
        if abs((_inicio(m["startTime"]) - ini).total_seconds()) > 5400:
            continue
        h, a = _casa_fora(m)
        nh, na = w.norm(h), w.norm(a)
        if w._par(w.norm(casa), nh) and w._par(w.norm(fora), na):
            n = abs((_inicio(m["startTime"]) - ini).total_seconds())
            if nota is None or n < nota:
                melhor, nota = m, n
    return melhor


STAT = {"points": "points", "pts": "points", "rebounds": "rebounds", "rebs": "rebounds", "assists": "assists",
        "asts": "assists", "goals": "goals", "shots on goal": "shots on goal", "sog": "shots on goal",
        "receptions": "receptions", "receiving yards": "receiving yards", "rushing yards": "rushing yards",
        "passing yards": "passing yards", "passing touchdowns": "passing touchdowns", "total touchdowns": "touchdowns",
        "touchdowns": "touchdowns", "threes": "3 point fg", "3pt made": "3 point fg", "three pointers made": "3 point fg",
        "pts rebs asts": "pts rebs asts", "points rebounds assists": "pts rebs asts", "pra": "pts rebs asts",
        "saves": "saves", "blocked shots": "blocked shots", "steals": "steals"}


def _stat(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower().replace("+", " ").replace("&", " "))
    s = " ".join(s.replace("total", " ").split())
    return STAT.get(s, s)


def _par_prop(g, props):
    m = re.match(r"\s*(.+?)\s*\((.+)\)\s*$", g.get("eventName") or "")
    if not m:
        return None
    jogador, stat = w.norm(m.group(1)), _stat(m.group(2))
    ini = _inicio(g["start"])
    for p in props:
        d = p["special"].get("description") or ""
        if abs((_inicio(p["startTime"]) - ini).total_seconds()) > 5400:
            continue
        um = (p.get("units") or "")
        nome = d[: len(d) - len(um)].strip() if um and d.endswith(um) else d
        nome = re.sub(r"\s+total\s*$", "", nome, flags=re.I)
        if w.norm(nome) == jogador and _stat(um or d[len(nome):]) == stat:
            return p
    return None


def _fair(odds):
    return w.fair_power(odds)


# ---------------------------------------------------------------- comparação
def _oportunidades(g, m, mk, prop=None):
    """[(mercado, seleção, odd golazo, americana, disponível, fair)] de um jogo."""
    out = []
    mercados = mk.get((prop or m)["id"], [])
    pid = {p.get("id"): p.get("name") for p in (prop or m).get("participants") or [] if p.get("id")}

    def preco(tipo, desig=None, pontos=None, nome=None):
        for x in mercados:
            if x.get("type") != tipo or (tipo != "moneyline" and x.get("isAlternate") and pontos is None):
                continue
            ps = x.get("prices") or []
            if nome:
                ps = [q for q in ps if pid.get(q.get("participantId")) == nome]
            elif desig:
                ps = [q for q in ps if q.get("designation") == desig]
            if pontos is not None:
                ps = [q for q in ps if q.get("points") is not None and abs(q["points"] - pontos) < 1e-9]
            if ps:
                return x, ps[0]
        return None, None

    casa = next((p for p in g.get("participants") or [] if p.get("homeAway") == "home"), {})
    fora = next((p for p in g.get("participants") or [] if p.get("homeAway") == "away"), {})
    if prop is not None:  # props de jogador: Over/Under
        for lado, chave in (("Over", "over"), ("Under", "under")):
            for linha, ofs in (g.get(chave) or {}).items():
                b = _melhor(ofs)
                if not b:
                    continue
                x, p = preco("total", nome=lado, pontos=float(linha))
                if not x:
                    continue
                outros = [q for q in x["prices"] if q is not p and q.get("points") == p.get("points")]
                if len(outros) != 1:
                    continue
                f = _fair([w.decimal(p["price"]), w.decimal(outros[0]["price"])])[0]
                out.append(("Prop", f"{lado} {float(linha):g}", *b, f))
        return out
    # vencedor (2 vias) / 1x2
    x, _ = preco("moneyline", "home")
    if x:
        dz = {q.get("designation"): w.decimal(q["price"]) for q in x["prices"]}
        if "draw" in dz and g.get("homeMoneylines1x2"):
            fs = dict(zip(("home", "away", "draw"), _fair([dz["home"], dz["away"], dz["draw"]])))
            for nome, ofs, k in ((casa.get("longName"), (g.get("homeMoneylines1x2") or {}).get("homeYes"), "home"),
                                 (fora.get("longName"), (g.get("awayMoneylines1x2") or {}).get("awayYes"), "away"),
                                 ("Empate", (g.get("draw1x2") or {}).get("drawYes"), "draw")):
                if (b := _melhor(ofs)):
                    out.append(("1x2", nome, *b, fs[k]))
        elif "draw" not in dz and "home" in dz and "away" in dz:
            fh, fa = _fair([dz["home"], dz["away"]])
            for nome, ofs, f in ((casa.get("longName"), g.get("homeMoneylines"), fh), (fora.get("longName"), g.get("awayMoneylines"), fa)):
                if (b := _melhor(ofs)):
                    out.append(("Vencedor", nome, *b, f))
    # handicap
    for nome, chave, desig, outro in ((casa.get("longName"), "homeSpreads", "home", "away"), (fora.get("longName"), "awaySpreads", "away", "home")):
        for linha, ofs in (g.get(chave) or {}).items():
            b = _melhor(ofs)
            if not b:
                continue
            pts = float(linha)
            for x in mercados:
                if x.get("type") != "spread":
                    continue
                ps = {q.get("designation"): q for q in x.get("prices") or []}
                if desig in ps and outro in ps and abs((ps[desig].get("points") or 99) - pts) < 1e-9:
                    f = _fair([w.decimal(ps[desig]["price"]), w.decimal(ps[outro]["price"])])[0]
                    out.append(("Handicap", f"{nome} {pts:+g}", *b, f))
                    break
    # total
    for lado, chave in (("over", "over"), ("under", "under")):
        for linha, ofs in (g.get(chave) or {}).items():
            b = _melhor(ofs)
            if not b:
                continue
            pts = float(linha)
            for x in mercados:
                if x.get("type") != "total":
                    continue
                ps = {q.get("designation"): q for q in x.get("prices") or []}
                if "over" in ps and "under" in ps and abs((ps["over"].get("points") or -1) - pts) < 1e-9:
                    fo, fu = _fair([w.decimal(ps["over"]["price"]), w.decimal(ps["under"]["price"])])
                    out.append(("Total", f"{'Over' if lado == 'over' else 'Under'} {pts:g}", *b, fo if lado == "over" else fu))
                    break
    return out


def _ler():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {"avisos": {}}


def _gravar(e):
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ESTADO)


def varrer(enviar=True):
    """Uma volta: devolve a lista de oportunidades novas (e manda no privado)."""
    if not _trava.acquire(blocking=False):
        return []
    try:
        return _varrer(enviar)
    finally:
        _trava.release()


def _varrer(enviar):
    agora = datetime.now(timezone.utc)
    jogos = [g for g in _jogos_golazo() if _inicio(g["start"]) > agora + timedelta(minutes=2)]
    pinna = {}
    achados = []
    fair_agora = {}  # chave -> fair de agora (todas as ofertas, para o fechamento/CLV)
    for g in jogos:
        esporte = g.get("sport")
        if esporte not in PINNA_ESPORTE:
            continue
        if esporte not in pinna:
            try:
                pinna[esporte] = _pinnacle(esporte)
            except Exception as ex:
                log.error(f"Golazo EV: Pinnacle {esporte} ({ex})")
                pinna[esporte] = ([], [], {})
        pj, pp, mk = pinna[esporte]
        try:
            if g.get("isSpecials"):
                if not PROPS:
                    continue
                p = _par_prop(g, pp)
                ops = _oportunidades(g, None, mk, prop=p) if p else []
            else:
                m = _par_jogo(g, pj)
                ops = _oportunidades(g, m, mk) if m else []
        except Exception as ex:
            log.error(f"Golazo EV: {g.get('eventName')} ({type(ex).__name__}: {ex})")
            continue
        for mercado, sel, odd, am, disp, fair in ops:
            fair_agora[f"{g['id']}|{mercado}|{sel}"] = fair
            ev = odd / fair - 1
            if ev >= EV_MIN:
                achados.append({"chave": f"{g['id']}|{mercado}|{sel}", "jogo": g.get("eventName"), "liga": g.get("league"),
                                "inicio": g["start"], "mercado": mercado, "selecao": sel, "odd": round(odd, 3), "am": am,
                                "disp": round(disp, 2), "fair": fair, "ev": round(ev, 4), "id": g["id"],
                                "kelly": round(max(0, (odd / fair - 1) / (odd - 1)) / 4, 4)})
    # (30/11) mesma trava do OddsCup: preço velho ou justa que as referências não confirmam = não avisa
    try:
        import oddscup
        oc = oddscup.dados()
        fresco = oc.get("atualizado") and (agora - datetime.fromisoformat(oc["atualizado"])).total_seconds() < 180
        nome_oc = {"Vencedor": "Vencedor", "1x2": "Resultado final (1X2)", "Handicap": "Handicap", "Total": "Total"}
        suspeitas = {(l["link"], l["mercado"]) for l in oc.get("linhas") or [] if l.get("casa") == "Golazo" and l.get("suspeita")}
    except Exception:
        fresco, suspeitas, nome_oc = False, set(), {}
    if not fresco:
        log.warning("Golazo EV: OddsCup sem leitura recente — não aviso (sem a votação de justas)")
        achados = []
    achados = [a for a in achados if (SITE + a["id"], nome_oc.get(a["mercado"], a["mercado"])) not in suspeitas]
    e = _ler()
    novos = []
    for a in achados:
        velho = e["avisos"].get(a["chave"])
        if velho and a["odd"] <= velho["odd"] + 1e-9:
            continue  # já avisado com essa odd (ou melhor)
        a["quando"] = agora.isoformat(timespec="seconds")
        e["avisos"][a["chave"]] = dict(velho or {}, **a)
        novos.append(a)
    _fechamento(e, agora, fair_agora)
    limite = (agora - timedelta(days=30)).isoformat()
    e["avisos"] = {k: v for k, v in e["avisos"].items() if v.get("inicio", "") > limite}
    _gravar(e)
    if novos and enviar:
        _mandar(novos)
    return novos


def _fechamento(e, agora, fair_agora):
    """Fair da Pinnacle a menos de 10 min do início de cada aviso (a última vista fica): CLV = odd pega / fair final - 1."""
    for k, v in e["avisos"].items():
        if k in fair_agora and timedelta(0) < _inicio(v["inicio"]) - agora <= timedelta(minutes=10):
            v["fair_fech"] = fair_agora[k]
            v["clv"] = round(v["odd"] / fair_agora[k] - 1, 4)


AVISAR_PRIVADO = False  # 06/12 (Erik): "pode tirar esses avisos, agora estamos usando o AutoTracker"


def _mandar(novos):
    """Um aviso por varredura no privado do AUTOMAÇÃO (as 10 melhores; o resto fica no golazo_ev.json)."""
    if not AVISAR_PRIVADO:
        return
    import html
    import privado
    BRT = timezone(timedelta(hours=-3))
    blocos = []
    for a in sorted(novos, key=lambda x: -x["ev"])[:10]:
        ini = _inicio(a["inicio"]).astimezone(BRT)
        am = f"{a['am']:+g}" if isinstance(a["am"], (int, float)) else a["am"]
        blocos.append(f"<b>{html.escape(a['jogo'] or '')}</b> · {html.escape(a['liga'] or '')} · {ini:%d/%m %H:%M}\n"
                      f"{html.escape(a['mercado'])}: <b>{html.escape(a['selecao'] or '')} @{a['odd']:.2f}</b> ({am}) · "
                      f"fair {a['fair']:.3f} · <b>EV +{a['ev'] * 100:.1f}%</b>\n"
                      f"¼ Kelly {a['kelly'] * 100:.2f}% · disponível US$ {a['disp']:,.0f} · "
                      f"<a href=\"{SITE}{a['id']}\">abrir</a>")
    extra = f"\n\n(+{len(novos) - 10} com EV menor)" if len(novos) > 10 else ""
    try:
        privado.enviar(f"💎 <b>EV+ Golazo</b> ({len(novos)})\n\n" + "\n\n".join(blocos) + extra)
    except Exception as ex:
        log.error(f"Golazo EV: aviso falhou ({ex})")
    log.info(f"Golazo EV: {len(novos)} oportunidade(s) avisada(s)")


def _melhor_qualquer(ofertas):
    """Melhor oferta (maior odd) de qualquer tamanho — o painel do OddsCup filtra a liquidez."""
    boas = [x for x in ofertas or [] if (x.get("sumUntaken") or 0) > 0 and x.get("odds") is not None]
    if not boas:
        return None
    x = max(boas, key=lambda x: _decimal_am(x["odds"]))
    return _decimal_am(x["odds"]), x["odds"], x["sumUntaken"]
