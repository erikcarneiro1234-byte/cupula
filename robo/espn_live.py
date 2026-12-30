"""22/12 (dono: "tinha que ser instantâneo"): placar AO VIVO da NBA pela ESPN, lido aqui no PC (no servidor a ESPN dá 403)
a cada 5 s e mandado para o servidor (/opt/cupula/modelo_nba/live_box.json), onde o nba_live.py usa no lugar do Basketball Monster
(que só atualiza ~1 vez por minuto). Mesmo formato do bmonster.jogos_do_dia."""
import asyncio
import json
import subprocess
import time
from pathlib import Path

import requests

import config

H = {"User-Agent": "Mozilla/5.0"}
API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/"
COD = {"NY": "NYK", "PHX": "PHO", "NO": "NOR", "SA": "SAS", "GS": "GSW", "UTAH": "UTA", "WSH": "WAS"}
ORD = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
CADA = 5


def ler():
    d = requests.get(API + "scoreboard", headers=H, timeout=10).json(); out = []
    for e in d.get("events") or []:
        st = e["status"]
        if st["type"]["state"] != "in":
            continue
        c = e["competitions"][0]; tm = {t["homeAway"]: t for t in c["competitors"]}
        cod = lambda t: COD.get(t["team"]["abbreviation"], t["team"]["abbreviation"])
        s = requests.get(API + "summary", params={"event": e["id"]}, headers=H, timeout=10).json(); J = {}
        for b in (s.get("boxscore") or {}).get("players") or []:
            x = b["statistics"][0]; L = x["labels"]; t = COD.get(b["team"]["abbreviation"], b["team"]["abbreviation"])
            for a in x.get("athletes") or []:
                v = dict(zip(L, a.get("stats") or []))
                if not v: continue
                J[a["athlete"]["displayName"]] = dict(time=t, titular=bool(a.get("starter")), MIN=f"{v.get('MIN', '0')}:00",
                                                     PTS=v.get("PTS", "0"), REB=v.get("REB", "0"), AST=v.get("AST", "0"),
                                                     PF=v.get("PF", "0"), **{"3PT": v.get("3PT", "0")})
        p = st.get("period") or 0
        out.append(dict(fora=cod(tm["away"]), casa=cod(tm["home"]), pts_fora=tm["away"].get("score"), pts_casa=tm["home"].get("score"),
                        final=False, status=f"{ORD.get(p, 'OT')} {st.get('displayClock', '0:00')}", jogadores=J))
    return out


def enviar(jogos):
    subprocess.run(["ssh", "-i", str(Path.home() / ".ssh" / "vps_bot"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", config.TRACK_SERVIDOR,
                    "cat > /opt/cupula/modelo_nba/live_box.tmp && mv /opt/cupula/modelo_nba/live_box.tmp /opt/cupula/modelo_nba/live_box.json"],
                   input=json.dumps({"t": time.time(), "jogos": jogos}), text=True, capture_output=True, timeout=20)


async def laco(bot):
    await asyncio.sleep(20)
    while True:
        ini = time.time(); js = []
        try:
            js = await asyncio.to_thread(ler)
            if js:
                await asyncio.to_thread(enviar, js)
        except Exception as e:
            print("ESPN live:", repr(e)[:150])
        await asyncio.sleep(max(1, CADA - (time.time() - ini)) if js else 60)   # sem jogo rolando: olha a cada minuto
