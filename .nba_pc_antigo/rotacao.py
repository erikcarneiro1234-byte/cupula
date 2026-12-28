"""Quem esteve em quadra em cada momento (API pública do PBP Stats, api.pbpstats.com/docs), por time, em rot/TIME.json.
A API é lenta e às vezes cai (502): 1 pedido por vez, desiste logo se ela estiver fora, só os jogadores da rotação, e o time só é refeito quando tem jogo novo."""
import json, re, sys, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
AQUI = Path(__file__).resolve().parent; ROT = AQUI / "rot"; ROT.mkdir(exist_ok=True)
API = "https://api.pbpstats.com"; Q = {"Season": "2026-27", "SeasonType": "Regular Season"}
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
JOGOS = 12
TIMES = {t: str(1610612737 + i) for i, t in enumerate("ATL BOS CLE NOR CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHO POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split())}


class ForaDoAr(Exception): pass


def nn(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace("-", " ")
    s = re.sub(r"\s+", " ", re.sub(r"\b(jr|sr|ii|iii|iv)\b|[^a-z ]", "", s)).strip()
    return {"nicolas claxton": "nic claxton", "cameron johnson": "cam johnson", "deuce mcbride": "miles mcbride"}.get(s, s)


def pega(rota, **p):
    for t in range(3):
        try:
            r = S.get(API + rota, params=dict(Q, **p), timeout=70)
            if r.status_code == 200: return r.json()
        except Exception: pass
        time.sleep(10 * (t + 1))
    return None


def do_time(sig, tid, hist):
    js = [(d, j) for d in sorted(hist) for j in hist[d] if sig in (j["casa"], j["fora"])][-JOGOS:]
    if not js: return
    arq = ROT / f"{sig}.json"; ult = js[-1][0]
    if arq.exists():
        v = json.loads(arq.read_text(encoding="utf-8"))
        if v["ate"] == ult and v["completo"]: return
    minutos = {}
    for _, j in js:
        for n, p in j["jogadores"].items():
            if p["time"] == sig: a = str(p["MIN"]).split(":"); minutos[nn(n)] = minutos.get(nn(n), 0) + int(a[0] or 0)
    r = pega("/get-team-players-for-season", TeamId=tid)
    if r is None: raise ForaDoAr
    ids = {nn(n): (i, n) for i, n in (r.get("players") or {}).items()}
    quero = [n for n in sorted(minutos, key=lambda n: -minutos[n]) if n in ids and minutos[n] >= 20][:14]; datas = {d for d, _ in js}
    def um(n):
        r = pega("/get-playing-time-distribution/nba", TeamId=tid, PlayerId=ids[n][0])
        return n, r and {x["Date"]: [x["Opponent"].strip(), [(p["StartTime"], p["EndTime"], p["ScoreMargin"]) for p in x["Possessions"]]] for x in r["results"] if x["Date"] in datas}
    with ThreadPoolExecutor(1) as p: tudo = dict(p.map(um, quero))
    jogos = []
    for d, j in js:
        poss = sorted({tuple(s) for r in tudo.values() if r and d in r for s in r[d][1]})
        if len(poss) < 40: continue
        em = {n: {tuple(s) for s in r[d][1]} for n, r in tudo.items() if r and d in r}; trechos = {}
        for n, s in em.items():   # vale a posse de ataque; entre duas posses seguidas dele, ele ficou em quadra
            T, ini = [], None
            for i, q in enumerate(poss):
                if q in s and ini is None: ini = i
                if ini is not None and (q not in s or i == len(poss) - 1):
                    fim = i if q in s else i - 1; a = poss[ini][0] if ini else 0; b = poss[fim + 1][0] if fim + 1 < len(poss) else max(2880, poss[-1][1]); a = 0 if ini == 0 else a
                    T.append([a, b]); ini = None
            trechos[ids[n][1]] = T
        jogos.append(dict(d=d, adv=j["fora"] if j["casa"] == sig else j["casa"], casa=j["casa"] == sig, placar=[int(j["pts_casa" if j["casa"] == sig else "pts_fora"]), int(j["pts_fora" if j["casa"] == sig else "pts_casa"])], fim=max(2880, poss[-1][1]), t=trechos))
    falta = [n for n in quero if not tudo.get(n)]
    if len(falta) > 3 or not jogos: raise ForaDoAr   # pela metade o desenho sai errado
    tmp = arq.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(ate=ult, completo=not falta, jogos=jogos[::-1]), ensure_ascii=False), encoding="utf-8"); tmp.replace(arq)
    print(time.strftime("%H:%M:%S"), sig, len(jogos), "jogos", len(quero), "jogadores, faltou", falta, flush=True)


def atualizar(primeiro=()):
    """True = tudo em dia; False = a API estava fora, tentar mais tarde."""
    hist = json.loads((AQUI / "nba_hist.json").read_text(encoding="utf-8"))
    for sig in list(primeiro) + [t for t in TIMES if t not in primeiro]:
        try: do_time(sig, TIMES[sig], hist)
        except ForaDoAr: print(time.strftime("%H:%M:%S"), "PBP Stats fora do ar, parei no", sig, flush=True); return False
        except Exception as ex: print("rotacao", sig, type(ex).__name__, ex, flush=True)
    return True


if __name__ == "__main__":
    for _ in range(20):
        if atualizar(sys.argv[1:]): break
        time.sleep(1800)
