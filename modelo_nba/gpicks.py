"""28/12 (dono: "monta e compara em 2 semanas"): guarda os picks do G-Picks&Bets (propsnba.pages.dev) — SÓ ANOTA, não aposta.
Roda pelo cron de hora em hora (14h-23h). Cada dia vira gpicks/AAAA-MM-DD.json com o último estado de cada pick
(jogador, mercado, linha, lado, odd, stake, prob, ev, hora do jogo) e quando ele apareceu pela 1ª vez."""
import json, re, sys, time, urllib.request
from pathlib import Path

PASTA = Path(__file__).with_name("gpicks"); PASTA.mkdir(exist_ok=True)
CAMPOS = ("gameId", "team", "opp", "matchup", "tipoff", "player", "playerId", "market", "line", "side", "odds", "stake", "prob",
          "evPct", "projected", "lineSource")


def baixar():
    req = urllib.request.Request("https://propsnba.pages.dev/", headers={"User-Agent": "Mozilla/5.0"})
    h = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    m = re.search(r'<script[^>]*id="simanti-payload"[^>]*>(.*?)</script>', h, re.S)
    return json.loads(m.group(1)) if m else None


def main():
    j = baixar()
    if not j or not j.get("picks"):
        print(time.strftime("%d/%m %H:%M"), "sem picks"); return
    dia = f"{j['date'][:4]}-{j['date'][4:6]}-{j['date'][6:8]}"
    arq = PASTA / f"{dia}.json"
    try:
        velho = json.loads(arq.read_text())
    except Exception:
        velho = {"picks": {}}
    agora = time.strftime("%Y-%m-%dT%H:%M:%S")
    for p in j["picks"]:
        k = f"{p.get('playerId')}|{p.get('market')}|{p.get('line')}|{p.get('side')}"
        x = {c: p.get(c) for c in CAMPOS}
        x["visto_em"] = velho["picks"].get(k, {}).get("visto_em") or agora
        x["ult"] = agora
        velho["picks"][k] = x
    velho.update(atualizado=j.get("updatedAt"), n=len(velho["picks"]))
    tmp = arq.with_suffix(".tmp"); tmp.write_text(json.dumps(velho, ensure_ascii=False)); tmp.replace(arq)
    print(time.strftime("%d/%m %H:%M"), dia, len(j["picks"]), "picks agora,", len(velho["picks"]), "no dia")


if __name__ == "__main__":
    main()
