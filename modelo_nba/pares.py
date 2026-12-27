"""24/12 (post DCRACKS, parte 2): rede de assistências passador -> finalizador por JOGO (PBP Stats, 1 pedido por vez,
devagar). pares.json = {GameId: {"d": data, "t": {sigla: [[passador, finalizador, assistências], ...]}}}. Só baixa o que falta."""
import json, sys, time, urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ARQ, JOGOS = AQUI / "pares.json", AQUI / "pbp_jogos.json"
API = "https://api.pbpstats.com"
TEMP = "2026-27"


def _get(caminho):
    req = urllib.request.Request(API + caminho, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def atualizar(pausa=8, limite=None):
    try:
        js = _get(f"/get-games/nba?Season={TEMP}&SeasonType=Regular%20Season")["results"]
        JOGOS.write_text(json.dumps(js), encoding="utf-8")
    except Exception as e:
        print("pares: lista de jogos falhou", e, flush=True)
        js = json.loads(JOGOS.read_text(encoding="utf-8"))
    d = json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}
    falta = [g for g in js if g["GameId"] not in d]
    n = 0
    for g in falta:
        if limite and n >= limite:
            break
        out = {"d": g["Date"], "t": {}, "poss": {g["HomeTeamAbbreviation"]: g.get("HomePossessions"), g["AwayTeamAbbreviation"]: g.get("AwayPossessions")}}
        ok = True
        for tid, sig in ((g["HomeTeamId"], g["HomeTeamAbbreviation"]), (g["AwayTeamId"], g["AwayTeamAbbreviation"])):
            r = None
            for tent in range(4):   # 503 = o PBP Stats pedindo calma: espera e tenta de novo
                try:
                    r = _get(f"/get-assist-networks/nba?Season={TEMP}&SeasonType=Regular%20Season&EntityType=Team&EntityId={tid}&GameId={g['GameId']}")["results"]
                    break
                except Exception as e:
                    print("pares: tentativa", tent + 1, g["GameId"], sig, repr(e)[:120], flush=True)
                    time.sleep(90 * (tent + 1) if ("503" in str(e) or "429" in str(e)) else 20)
            try:
                if r is None:
                    raise RuntimeError("sem resposta")
                nome = {x["id"]: x["name"] for x in r.get("nodes") or []}
                out["t"][sig] = [[nome.get(l["source"], l["source"]), nome.get(l["target"], l["target"]), l["value"]] for l in r.get("links") or []]
            except Exception as e:
                print("pares:", g["GameId"], sig, e, flush=True)
                ok = False
            time.sleep(pausa)
        if ok:
            d[g["GameId"]] = out
            n += 1
            if n % 20 == 0:
                ARQ.write_text(json.dumps(d), encoding="utf-8")
                print("pares:", len(d), "jogos", flush=True)
    ARQ.write_text(json.dumps(d), encoding="utf-8")
    print("pares: pronto", len(d), "jogos", flush=True)


if __name__ == "__main__":
    atualizar()
