"""Planilha "Win To Nil 1º tempo" (29/11/2026) — roda sozinha no servidor, sem o PC e sem o Claude.

- 21h (Brasília): monta a lista com os jogos de amanhã da CopaWin (wncopa.com) + os de hoje que ainda não começaram.
  Só entra jogo que a Pinnacle tem com o mercado "<favorito> To Win To Nil 1st Half", e só o time favorito
  (menor odd no 1X2 da Pinnacle).
- 25 min antes de cada jogo: pega a odd ATUAL na Pinnacle e refaz a fair de todos os jogos que ainda faltam.
- Fair igual à extensão "Pinnacle EV Calculator 4.3.4 by Carlin": método power (Sim/Não), truncada em 3 casas.
- Saída: site/winnil/dados.json (https://150-230-229-46.sslip.io/winnil/dados.json). A planilha Google puxa esse
  arquivo sozinha a cada 5 min (Apps Script em winnil_planilha.gs) e guarda a "Odd Builder" que a pessoa digitou.
As regras de nome/horário para achar o jogo na Pinnacle são as mesmas do conferir_nil/conferir_nil.py.
"""
import json
import logging
import math
import re
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone

import cupula

log = logging.getLogger("cupula")
BRT = timezone(timedelta(hours=-3))
API = "https://guest.api.arcadia.pinnacle.com/0.1"
CHAVE = "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R"  # chave pública que o próprio site da Pinnacle usa
COPAWIN = "https://wncopa.com/api/events"
MERCADO = "to win to nil 1st half"
HORA_MONTAGEM = 21
MERCADO_HT00 = False  # 0x0 no 1º tempo (01/12 à tarde; desligado à noite a pedido do usuário, volta a zebra)
MERCADO_VENCE0 = True  # 06/12 (Erik/Victor): fair do favorito vence a 0 (jogo todo) no lugar da zebra não marca
MERCADO_ESC = False   # 2ª linha por jogo: escanteios -1.5 do favorito (idem)
REVISOES = (7, 14, 18)  # 04/12 (Victor): além das 21h, confere a lista às 7h, 14h e 18h (jogo que aparece de manhã)
ANTES = timedelta(minutes=25)  # 30/11: o usuário confirmou 25 min
A_CADA = 300  # 05/12 (Victor): fair de todos os jogos que faltam a cada 5 min (só com a lista de liberados: não bate na CopaWin)
ML_SEM_MERCADO = 2.0  # jogo sem o mercado WTN só entra se o favorito pagar até isso no ML
ESTADO = cupula.PASTA / "winnil_estado.json"
SAIDA = cupula.PASTA / "site" / "winnil" / "dados.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def _get(url, pinnacle=True):
    h = {"Accept": "application/json", "User-Agent": UA}
    if pinnacle:
        h.update({"X-API-Key": CHAVE, "Referer": "https://www.pinnacle.com/"})
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if tentativa == 2:
                raise
            time.sleep(3)


# ---- mesmas regras do conferir_nil.py ----
def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("ı", "i").replace("İ", "I").replace("ø", "o").replace("æ", "ae")).encode("ascii", "ignore").decode().lower()
    for lixo in (".", "-", "/", "'", "’", "fc ", " fc", "sc ", " sc", "ac ", "cf ", " sk", "fk ", " fk"):
        s = s.replace(lixo, " ")
    s = " ".join(s.split())
    return APELIDOS.get(s, s)


APELIDOS = {"atletico mg": "atletico mineiro", "atletico go": "atletico goianiense"}  # 01/12: "Atletico-MG" da CopaWin


GENERICOS = {"maccabi", "hapoel", "ironi", "bnei", "beitar", "real", "club", "clube", "united", "utd", "city", "sporting",
             "athletic", "atletico", "deportivo", "union", "dinamo", "dynamo", "racing", "olympique", "inter", "town",
             "county", "rovers", "wanderers", "sport", "esporte", "nacional", "academy", "youth", "stade", "royal"}


def _par(a, b):  # a e b já normalizados
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    pa, pb = set(a.split()) - GENERICOS, set(b.split()) - GENERICOS  # 29/11: "Maccabi"/"Hapoel" sozinhos não bastam
    if pa & pb and any(len(p) >= 4 for p in pa & pb):
        return True
    return any(x[:5] == y[:5] and len(x) >= 5 for x in pa for y in pb)


def parecido(a, b):
    return _par(norm(a), norm(b))


def slug(x):
    x = unicodedata.normalize("NFKD", (x or "").replace("ı", "i")).encode("ascii", "ignore").decode().lower()
    return "-".join("".join(c if c.isalnum() else " " for c in x).split())


def times_de(m):
    ps = sorted(m.get("participants") or [], key=lambda p: p.get("alignment") != "home")
    return [p.get("name", "") for p in ps]


def link(m):
    t = times_de(m)
    return (f"https://www.pinnacle.com/en/soccer/{slug((m.get('league') or {}).get('name'))}/"
            f"{slug(t[0])}-vs-{slug(t[1])}/{m['id']}/")


_BASE = re.compile(r"\bu-?\d\d\b|\bwomen\b|\breserves?\b|\(w\)| w$")
# 18/12: era uma lista de pedaços (" w" casava com Werder, Warriors, Wrexham, Wolves, West Ham, Wizards... -> o jogo
# "virava" feminino/reserva e não achava a Pinnacle: "jogo não está na Pinnacle"). Agora só palavra inteira.
_BASE_OK = re.compile(r"\bsub\b|\bsub-?\d|\bu-?1\d\b|\bu-?2\d\b|\bw\b|\(w\)|\bwomen|\bfem|\breserv|\bii\b|\bb\b")


# ---- odds ----
def decimal(americana):
    """Odd americana da API -> decimal como o site mostra (3 casas)."""
    a = float(americana)
    return round(1 + (a / 100 if a > 0 else 100 / -a), 3)


def fair_power(odds):
    """Método power (igual à extensão do Carlin): acha k com soma (1/odd)^k = 1; fair = 1/(1/odd)^k, truncada em 3 casas."""
    p = [1 / o for o in odds]
    lo, hi = 0.0, 10.0
    for _ in range(200):
        k = (lo + hi) / 2
        if sum(x ** k for x in p) > 1:
            lo = k
        else:
            hi = k
    k = (lo + hi) / 2
    # corte igual ao truncate3 da extensão: toFixed(6) e fica com 3 casas
    return [float(f"{1 / x ** k:.6f}"[:-3]) for x in p]


def _pinnacle():
    """Jogos da Pinnacle (pai), especiais Win To Nil 1º tempo de cada jogo e os preços de tudo."""
    tudo = _get(f"{API}/sports/29/matchups?withSpecials=true&brandId=0")
    jogos, nil, esc, wtn = {}, {}, {}, {}
    for m in tudo:
        sp = m.get("special")
        if sp:
            desc = (sp.get("description") or "").lower()
            pai = (m.get("parent") or {}).get("id") or m.get("parentId")
            if pai and MERCADO in desc:
                sim = next((p["id"] for p in m.get("participants") or [] if p.get("name") == "Yes"), None)
                nao = next((p["id"] for p in m.get("participants") or [] if p.get("name") == "No"), None)
                nil.setdefault(pai, []).append({"id": m["id"], "time": norm(desc.split(" to win")[0]), "sim": sim, "nao": nao})
            elif pai and desc.endswith(" to win to nil"):  # 06/12: "<time> To Win To Nil" do jogo todo
                sim = next((p["id"] for p in m.get("participants") or [] if p.get("name") == "Yes"), None)
                nao = next((p["id"] for p in m.get("participants") or [] if p.get("name") == "No"), None)
                wtn.setdefault(pai, []).append({"id": m["id"], "time": norm(desc.split(" to win")[0]), "sim": sim, "nao": nao})
        elif m.get("type") == "matchup" and not m.get("parentId") and len(m.get("participants") or []) == 2:
            jogos[m["id"]] = m
        elif m.get("units") == "Corners" and m.get("parentId"):
            esc[m["parentId"]] = m["id"]  # jogo de escanteios (filho) do jogo principal
    precos = _precos()
    precos["_esc"] = esc
    precos["_wtn"] = wtn
    return jogos, nil, precos


def _precos():
    precos = {}
    for mk in _get(f"{API}/sports/29/markets/straight?primaryOnly=false&withSpecials=true"):
        if mk.get("type") == "moneyline" and not mk.get("isAlternate"):
            precos.setdefault(mk.get("matchupId"), {})[mk.get("period")] = mk.get("prices") or []
        elif mk.get("type") == "team_total" and mk.get("period") in (0, 1) and mk.get("side") in ("home", "away"):
            ps = {q.get("designation"): q.get("price") for q in mk.get("prices") or []}
            pts = next((q.get("points") for q in mk.get("prices") or []), None)
            if pts is None or ps.get("over") is None or ps.get("under") is None:
                continue
            par = (decimal(ps["under"]), decimal(ps["over"]))
            d = precos.setdefault(mk.get("matchupId"), {})
            if mk["period"] == 0 and pts == 0.5:
                d.setdefault("tt", {})[mk["side"]] = par
            # 03/12: outras linhas (jogo todo 1.5/2.5 e 1º tempo 0.5) para estimar quando não há a 0.5 do jogo todo
            d.setdefault("tt_linhas", {}).setdefault((mk["period"], mk["side"]), {})[float(pts)] = par
        elif mk.get("type") == "spread" and mk.get("period") == 0:  # handicap do jogo todo (usado nos escanteios)
            ps = {q.get("designation"): q for q in mk.get("prices") or []}
            h, a = ps.get("home"), ps.get("away")
            if h and a and h.get("price") is not None and a.get("price") is not None and h.get("points") is not None:
                d = precos.setdefault(mk.get("matchupId"), {})
                d.setdefault("sp", {})[float(h["points"])] = (decimal(h["price"]), decimal(a["price"]))
                if not mk.get("isAlternate"):
                    d["sp_main"] = float(h["points"])
        elif mk.get("type") == "total" and mk.get("period") == 1:  # linhas de gols do 1º tempo (01/12: método 0x0 HT)
            ps = {q.get("designation"): q.get("price") for q in mk.get("prices") or []}
            pts = next((q.get("points") for q in mk.get("prices") or []), None)
            if pts is not None and ps.get("over") is not None and ps.get("under") is not None:
                precos.setdefault(mk.get("matchupId"), {}).setdefault("t1", {})[float(pts)] = (decimal(ps["under"]), decimal(ps["over"]))
    return precos


def _odd_esc(mid, precos):
    """Handicap de ESCANTEIOS do time favorito nos escanteios, linha -1.5 (= vence os escanteios por 2+; é o que dá o
    combo do builder "-1 europeu + -1 asiático", pedido do usuário 01/12/2026). Devolve (odd, justa, lado, como) ou None.
    Justa power do par -1.5/+1.5 (igual à extensão do Carlin). Sem a -1.5: cruza -0.5 e -1.0:
      P(1+) = 1/justa(-0.5);  -1.0 (margem 1 devolve): P(2+) * (j - 1) = 1 - P(1+)."""
    cid = (precos.get("_esc") or {}).get(mid)
    d = precos.get(cid) or {}
    sp = d.get("sp") or {}
    if not sp:
        return None
    main = d.get("sp_main")
    if main is None or main == 0:
        par0 = sp.get(0.0)
        if not par0:
            return None
        lado = "home" if par0[0] <= par0[1] else "away"
    else:
        lado = "home" if main < 0 else "away"
    i = 0 if lado == "home" else 1
    chave = (lambda x: -x) if lado == "home" else (lambda x: x)  # linha do favorito -X fica em points -X (casa) ou +X (fora)
    par = sp.get(chave(1.5))
    if par:
        return par[i], fair_power(list(par))[i], lado, "-1.5 direto"
    p05, p1 = sp.get(chave(0.5)), sp.get(chave(1.0))
    if not (p05 and p1):
        return None
    j05, j1 = fair_power(list(p05))[i], fair_power(list(p1))[i]
    p2 = (1 - 1 / j05) / (j1 - 1)
    if not 0 < p2 < 1:
        return None
    return None, float(f"{1 / p2:.6f}"[:-3]), lado, "cruzando -0.5 e -1"


def _odd_ht00(mid, precos):
    """(odd, justa, como) do 0x0 no 1º tempo (= Menos de 0.5 gols HT), ou None. 01/12/2026, pedido do usuário.
    Tem o Under 0.5 do 1º tempo na Pinnacle -> justa power dele (igual à extensão do Carlin).
    Não tem -> cruza linhas, cada uma com a justa power do próprio par:
      P(2+ gols) = 1 - 1/justa(Under 1.5)
      Under 1    (1 gol devolve):            P0 = P2 / (j - 1)
      Under 0.75 (metade 0.5, metade 1):     P0 = (1 + P2) / (2j - 1)
      Under 1.25 (metade 1, metade 1.5):     P0 = 2*P2/(j - 1) - (1 - P2)
    justa = 1 / média dos P0 que deu para calcular."""
    t1 = (precos.get(mid) or {}).get("t1") or {}
    if 0.5 in t1:
        u, o = t1[0.5]
        return u, fair_power([u, o])[0], "Under 0.5 HT direto"
    if 1.5 not in t1:
        return None
    j = {k: fair_power(list(v))[0] for k, v in t1.items() if k in (0.75, 1.0, 1.25, 1.5)}
    p2 = 1 - 1 / j[1.5]
    est = {}
    if 1.0 in j:
        est["U1"] = p2 / (j[1.0] - 1)
    if 0.75 in j:
        est["U0.75"] = (1 + p2) / (2 * j[0.75] - 1)
    if 1.25 in j:
        est["U1.25"] = 2 * p2 / (j[1.25] - 1) - (1 - p2)
    est = {k: v for k, v in est.items() if 0 < v < 1 - p2}
    if not est:
        return None
    p0 = sum(est.values()) / len(est)
    return None, float(f"{1 / p0:.6f}"[:-3]), "cruzando " + "/".join(est) + " com U1.5"


FRACAO_1T = 0.45  # parte dos gols de um time que sai no 1º tempo (futebol, média ~44-45%)


def _lambda_poisson(p_ate, k):
    """Média de gols λ tal que P(gols <= k) = p_ate (Poisson), por bisseção."""
    from math import exp, factorial
    cdf = lambda lam: sum(exp(-lam) * lam ** i / factorial(i) for i in range(k + 1))
    lo, hi = 1e-6, 15.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > p_ate else (lo, mid)
    return (lo + hi) / 2


def _odd_zebra(mid, lado, precos):
    """(odd, justa, como) do "Menos de 0.5 gols" do time `lado` no jogo todo (zebra não marca), ou None.
    Sem essa linha na Pinnacle (03/12: Emmen só com 1.5, Jaén só com o 1º tempo), a justa é ESTIMADA (odd None):
    pela linha do jogo todo (Poisson: P(<= k) da justa do Menos -> λ -> P(0)) ou, sem ela, pelo Menos 0.5 do 1º tempo
    (λ do 1º tempo / FRACAO_1T)."""
    from math import exp, floor, log
    d = precos.get(mid) or {}
    par = (d.get("tt") or {}).get(lado)
    if par:
        return par[0], fair_power(list(par))[0], None
    linhas = d.get("tt_linhas") or {}
    jogo = {k: v for k, v in (linhas.get((0, lado)) or {}).items() if k != 0.5 and k % 1 == 0.5}
    if jogo:
        L = min(jogo)  # a linha mais baixa diz mais sobre o 0
        p_ate = 1 / fair_power(list(jogo[L]))[0]
        lam = _lambda_poisson(p_ate, int(floor(L)))
        return None, round(exp(lam), 3), f"estimada pela linha {L:g} do jogo"
    ht = (linhas.get((1, lado)) or {}).get(0.5)
    if ht:
        p0_ht = 1 / fair_power(list(ht))[0]
        lam = -log(p0_ht) / FRACAO_1T
        return None, round(exp(lam), 3), "estimada pelo 1º tempo"
    return None


def _odd_nil(esp, precos):
    """(odd do Sim, fair do Sim) do especial, ou None."""
    pr = (precos.get(esp["id"]) or {}).get(1) or (precos.get(esp["id"]) or {}).get(0)
    if not pr:
        return None
    por = {p.get("participantId"): p.get("price") for p in pr}
    if por.get(esp["sim"]) is None or por.get(esp["nao"]) is None:
        return None
    sim, nao = decimal(por[esp["sim"]]), decimal(por[esp["nao"]])
    return sim, fair_power([sim, nao])[0]


def _favorito(m, precos):
    """'home'/'away' pela menor odd do 1X2 (jogo todo) da Pinnacle."""
    pr = (precos.get(m["id"]) or {}).get(0) or []
    d = {p.get("designation"): decimal(p["price"]) for p in pr if p.get("price") is not None}
    if "home" not in d or "away" not in d:
        return None, None, None
    lado = "home" if d["home"] <= d["away"] else "away"
    return lado, d[lado], d["away" if lado == "home" else "home"]


LISTA_COPAWIN = cupula.PASTA / "copawin_eventos.json"


def _lista_copawin():
    """Lista de jogos da CopaWin; guarda a última boa. Se a CopaWin recusar (30/11: bloqueou o IP do servidor), usa a guardada
    de até 36 h (só jogos que ainda não começaram entram na planilha mesmo)."""
    try:
        evs = _get(COPAWIN, pinnacle=False).get("data") or []
        if evs:
            tmp = LISTA_COPAWIN.with_suffix(".tmp")
            tmp.write_text(json.dumps({"quando": time.time(), "data": evs}), encoding="utf-8")
            tmp.replace(LISTA_COPAWIN)
        return evs
    except Exception as ex:
        try:
            d = json.loads(LISTA_COPAWIN.read_text(encoding="utf-8"))
            if time.time() - d["quando"] < 36 * 3600:
                log.warning(f"Win To Nil: CopaWin fora ({ex}); uso a lista guardada de {(time.time() - d['quando']) / 3600:.0f} h atrás")
                return d["data"]
        except Exception:
            pass
        raise


# ---- montagem (21h) ----
# 30/11: a CopaWin bloqueou o IP do servidor (o OddsCup consultava demais). Agora: tenta a CopaWin UMA vez por montagem/
# atualização (poucas por dia); recusou -> a lista vem da própria Pinnacle (só jogos com o mercado). Liberou -> volta sozinha.
_copawin_ok = {"ultimo": None}


def _lista_pinnacle(jogos, agora, ate):
    """Jogos de futebol da Pinnacle (time principal) de agora até o fim de `ate`, no formato da lista da CopaWin."""
    out = []
    for m in jogos.values():
        ini = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00"))
        if ini.astimezone(BRT) <= agora or ini.astimezone(BRT).date() > ate:
            continue
        t = times_de(m)
        if _BASE.search(" ".join(t + [(m.get("league") or {}).get("name", "")]).lower()):
            continue
        out.append({"sport": "football", "status": "pending", "home_team": t[0], "away_team": t[1],
                    "commence_time": ini.isoformat(), "_pinnacle": True})
    return out


# 01/12/2026 (pedido do usuário): a conta dele na CopaWin tem cadeado na maioria dos jogos. O Claude do PC lê pelo Chrome
# (logado) quais estão LIBERADOS (regra do próprio site, js/travas.js + /api/grupo/travas) e grava este arquivo no servidor
# (9h e 21h). Se ele estiver fresco, a planilha usa SÓ esses jogos.
LIBERADOS = cupula.PASTA / "copawin_liberados.json"


def _liberados():
    """(quando, eventos) da lista de jogos liberados da conta, ou (None, None) se não houver uma de até 36 h."""
    try:
        d = json.loads(LIBERADOS.read_text(encoding="utf-8"))
        if time.time() - d["quando"] < 36 * 3600:
            return d["quando"], [e for e in d["data"] if e.get("sport") == "football" and e.get("status") == "pending"]
    except Exception:
        pass
    return None, None


def montar(agora, ate=None):
    """Jogos de agora até o fim do dia `ate` (padrão: amanhã)."""
    jogos, nil, precos = _pinnacle()
    quando, evs = _liberados()
    if evs is None:  # sem lista de liberados: CopaWin direto; se recusar, Pinnacle
      try:
        evs = [e for e in _get(COPAWIN, pinnacle=False).get("data") or [] if e.get("sport") == "football" and e.get("status") == "pending"]
        if _copawin_ok["ultimo"] is False:
            log.info("Win To Nil: a CopaWin voltou a responder — lista da CopaWin de novo")
        _copawin_ok["ultimo"] = True
      except Exception as ex:
        if _copawin_ok["ultimo"] is not False:
            log.warning(f"Win To Nil: CopaWin fora ({ex}) — lista da Pinnacle")
        _copawin_ok["ultimo"] = False
        evs = _lista_pinnacle(jogos, agora, ate or agora.date() + timedelta(days=1))
    amanha = ate or agora.date() + timedelta(days=1)
    cand = []  # jogos da Pinnacle que ainda não começaram, com nomes normalizados
    for m in jogos.values():
        ini = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00")).astimezone(BRT)
        if ini <= agora or ini.date() > amanha:
            continue
        t = times_de(m)
        base = bool(_BASE.search(" ".join(t + [(m.get("league") or {}).get("name", "")]).lower()))
        cand.append((m, ini, norm(t[0]), norm(t[1]), base))
    linhas, vistos = [], set()
    for e in evs:
        a, b = e.get("home_team") or "", e.get("away_team") or ""
        na, nb = norm(a), norm(b)
        nome = f"{a} x {b}"
        base_ok = bool(_BASE_OK.search(nome.lower()))
        try:  # a CopaWin às vezes erra o DIA do jogo (29/11); a hora vale -> o mais perto na hora do dia (até 3 h)
            casa = datetime.fromisoformat(e["commence_time"]).astimezone(BRT)
        except Exception:
            continue
        achado, melhor = None, None
        for m, ini, t0, t1, base in cand:
            if base and not base_ok:
                continue
            if _par(na, t0) and _par(nb, t1):
                virado = False
            elif _par(na, t1) and _par(nb, t0):
                virado = True
            else:
                continue
            dif = abs((ini.hour * 60 + ini.minute) - (casa.hour * 60 + casa.minute))
            dif = min(dif, 1440 - dif)
            if dif > 180:
                continue
            nota = (dif, ini)
            if melhor is None or nota < melhor:
                achado, melhor = (m, ini, virado), nota
        if not achado:
            continue
        m, ini, virado = achado
        if m["id"] in vistos:
            continue
        lado, ml, ml_zebra = _favorito(m, precos)
        if not lado:
            continue
        t = times_de(m)
        # MÉTODO (de volta em 01/12/2026 à noite, pedido do usuário): a ZEBRA (maior odd no resultado) NÃO marca gol no
        # jogo = "Menos de 0.5 gols" do time zebra (team total da Pinnacle, jogo todo). O 0x0 HT e os escanteios -1.5
        # (01/12 à tarde) ficam guardados em _odd_ht00 / _odd_esc, desligados (MERCADO_HT00 / MERCADO_ESC).
        zebra_lado = "away" if lado == "home" else "home"
        zebra = t[0] if zebra_lado == "home" else t[1]
        esp = None
        od = _odd_zebra(m["id"], zebra_lado, precos) if not MERCADO_VENCE0 else None
        if MERCADO_VENCE0:  # 06/12 (Erik/Victor): FAVORITO VENCE A 0 = "<favorito> To Win To Nil" do jogo todo, só direto
            zebra_lado = lado
            zebra = t[0] if lado == "home" else t[1]
            ml_zebra = ml
            esp = next((x for x in (precos.get("_wtn") or {}).get(m["id"], []) if _par(x["time"], norm(zebra))), None)
            od = _odd_nil(esp, precos) if esp else None
        if MERCADO_HT00:
            zebra_lado = None
            od = _odd_ht00(m["id"], precos)
            zebra = f"0x0 HT ({od[2]})" if od else "0x0 HT"
        if not od and (ml > ML_SEM_MERCADO or e.get("_pinnacle")):  # sem o mercado: só jogo com favorito claro (ML até 2.00);
            continue  # com a lista vinda da Pinnacle, só entra jogo que tem o mercado
        vistos.add(m["id"])
        if od and len(od) > 2 and od[2] and not MERCADO_HT00:
            zebra = f"{zebra} (justa {od[2]})"
        linhas.append({"id": m["id"], "esp": esp, "zebra_lado": zebra_lado, "ini": ini.isoformat(), "jogo": nome,
                       "favorito": zebra, "ml": ml_zebra,
                       "liga": (m.get("league") or {}).get("name", ""), "odd": od[0] if od else None,
                       "fair": od[1] if od else None, "fair_em": agora.strftime("%d/%m %H:%M") if od else "",
                       "link": link(m)})
        # 2º MERCADO (01/12/2026): handicap de escanteios do favorito nos escanteios, -1.5 (vence por 2+). Linha própria;
        # o nome do jogo leva " · escanteios" (a planilha guarda a Odd Builder pelo nome, não pode repetir).
        oe = _odd_esc(m["id"], precos) if MERCADO_ESC else None
        if oe:
            linhas.append({"id": f"{m['id']}:esc", "mid": m["id"], "esp": None, "ini": ini.isoformat(),
                           "jogo": f"{nome} · escanteios", "favorito": f"{t[0] if oe[2] == 'home' else t[1]} -1.5 escanteios "
                           f"(vence por 2+ · {oe[3]})", "ml": ml_zebra, "liga": (m.get("league") or {}).get("name", ""),
                           "odd": oe[0], "fair": oe[1], "fair_em": agora.strftime("%d/%m %H:%M"), "link": link(m)})
    linhas.sort(key=lambda x: (x["ini"], x["jogo"]))
    return linhas


def atualizar(estado, agora):
    """Odd/fair atuais da Pinnacle para os jogos que ainda não começaram. Jogo que ganhou o mercado depois da
    montagem entra também (a planilha guarda a Odd Builder pelo nome do jogo, então inserir linha não bagunça)."""
    ate = datetime.fromisoformat(estado["montagem"]).date() + timedelta(days=1)
    novos = {x["id"]: x for x in montar(agora, ate)}
    ainda = set(_pinnacle()[0])  # jogos que a Pinnacle ainda tem (o que não entrou na lista por outro motivo não é "saiu")
    mudou = 0
    for x in estado["jogos"]:
        n = novos.pop(x["id"], None)
        if not n and datetime.fromisoformat(x["ini"]) > agora and x.get("mid", x["id"]) not in ainda:
            x["fora"] = agora.strftime("%H:%M")  # 30/11 Septemvri x Levski: o jogo saiu da Pinnacle (adiado/tirado)
        elif n:
            x.pop("fora", None)
        if n and datetime.fromisoformat(x["ini"]) > agora:
            x["ml"] = n["ml"]
            if n["fair"] is not None:  # mercado sumiu: fica a última fair
                x["esp"], x["odd"], x["fair"], x["fair_em"] = n["esp"], n["odd"], n["fair"], n["fair_em"]
                x["favorito"] = n["favorito"]  # (03/12: leva o "(justa estimada ...)" quando a justa não é da linha 0.5)
                mudou += 1
    estado["jogos"] = sorted(estado["jogos"] + list(novos.values()), key=lambda x: (x["ini"], x["jogo"]))
    return mudou + len(novos)


# ---- estado e saída ----
def _ler():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(arq, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(arq)


def _publicar(estado, agora):
    dia = datetime.fromisoformat(estado["montagem"]).date() + timedelta(days=1)  # o dia da lista; os de hoje levam a data

    def hora(x):
        ini = datetime.fromisoformat(x["ini"])
        return ini.strftime("%H:%M") if ini.date() == dia else ini.strftime("%d/%m %H:%M")

    jogos = [{"hora": hora(x), "jogo": x["jogo"], "liga": x.get("liga", ""), "link": x["link"], "odd": x["odd"],
              "favorito": x["favorito"] if x["fair"] is not None else
              f"{x['favorito']} (sem o mercado na Pinna · ML {x.get('ml') or 0:.2f})",
              "fair": x["fair"], "fair_em": f"saiu {x['fora']}" if x.get("fora") else x["fair_em"]} for x in estado["jogos"]]
    estado["versao"] = agora.strftime("%Y-%m-%d %H:%M:%S")
    _gravar(ESTADO, estado)
    _gravar(SAIDA, {"versao": estado["versao"], "montada": estado["montagem"], "jogos": jogos,
                    "cabecalho": ["Hora", "Jogo", "Favorito vence a 0" if MERCADO_VENCE0 else "Zebra (não marca)", "Liga", "Fair", "Atualizada", "Odd Builder", "1/4 Kelly",
                                  "Pinnacle"]})


def ciclo(agora=None):
    """Chamado ~1 vez por minuto pelo cupula.py."""
    agora = agora or datetime.now(BRT)
    estado = _ler()
    dia = (agora.date() if agora.hour >= HORA_MONTAGEM else agora.date() - timedelta(days=1)).isoformat()
    if estado.get("montagem") != dia:
        if time.time() - estado.get("tentou", 0) < 600:
            return
        estado["tentou"] = time.time()
        try:
            linhas = montar(agora)
        except Exception as ex:
            _gravar(ESTADO, estado)
            log.error(f"Win To Nil: montagem falhou ({ex})")
            return
        if not linhas and agora.hour < 23:
            _gravar(ESTADO, estado)
            log.warning("Win To Nil: nenhum jogo achado; tento de novo em 10 min")
            return
        estado.update({"montagem": dia, "jogos": linhas, "feitos": [], "liberados": _liberados()[0]})
        _publicar(estado, agora)
        log.info(f"Win To Nil: planilha montada com {len(linhas)} jogos")
        return
    lib = _liberados()[0]
    if lib and lib != estado.get("liberados"):  # chegou lista nova de jogos liberados -> refaz a lista já
        try:
            ate = datetime.fromisoformat(estado["montagem"]).date() + timedelta(days=1)
            if agora.hour >= 18:  # lista das 20h: já entra o dia seguinte (01/12 a das 20h deixou a planilha vazia até as 21h)
                ate = max(ate, agora.date() + timedelta(days=1))
            linhas = montar(agora, ate)
        except Exception as ex:
            log.error(f"Win To Nil: refazer com os liberados falhou ({ex})")
            return
        # jogo que já começou continua na planilha (01/12: o Coventry sumiu às 20h, no meio do jogo)
        ids = {x["id"] for x in linhas}
        comecados = [x for x in estado.get("jogos") or [] if datetime.fromisoformat(x["ini"]) <= agora and x["id"] not in ids]
        feitos = [h for h in estado.get("feitos") or [] if any(x["ini"] == h for x in comecados)]
        linhas = sorted(comecados + linhas, key=lambda x: x["ini"])
        estado.update({"jogos": linhas, "feitos": feitos, "liberados": lib})
        _publicar(estado, agora)
        log.info(f"Win To Nil: planilha refeita só com os jogos liberados da conta ({len(linhas)} jogos)")
        return
    if agora.hour in REVISOES and estado.get("revisao") != f"{agora:%Y-%m-%d %H}":
        estado["revisao"] = f"{agora:%Y-%m-%d %H}"
        try:
            n = atualizar(estado, agora)
            _publicar(estado, agora)
            log.info(f"Win To Nil: conferência das {agora.hour}h ({n} jogos novos/atualizados)")
        except Exception as ex:
            _gravar(ESTADO, estado)
            log.error(f"Win To Nil: conferência das {agora.hour}h falhou ({ex})")
        return
    if (time.time() - estado.get("fair5", 0) >= A_CADA and _liberados()[0]
            and any(datetime.fromisoformat(x["ini"]) > agora for x in estado.get("jogos") or [])):
        estado["fair5"] = time.time()
        try:
            n = atualizar(estado, agora)
            _publicar(estado, agora)
            log.info(f"Win To Nil: fair de 5 em 5 min ({n} jogos)")
        except Exception as ex:
            _gravar(ESTADO, estado)
            log.error(f"Win To Nil: fair de 5 em 5 min falhou ({ex})")
        return
    feitos = set(estado.get("feitos") or [])
    hora = sorted({x["ini"] for x in estado.get("jogos") or []} - feitos)
    vez = [h for h in hora if datetime.fromisoformat(h) - ANTES <= agora]
    if not vez:
        return
    agora_jogos = [h for h in vez if datetime.fromisoformat(h) > agora]
    if agora_jogos:
        try:
            n = atualizar(estado, agora)
            log.info(f"Win To Nil: fair atualizada ({n} jogos que faltam)")
        except Exception as ex:
            log.error(f"Win To Nil: atualização falhou ({ex})")
            return
    estado["feitos"] = sorted(feitos | set(vez))
    _publicar(estado, agora)
