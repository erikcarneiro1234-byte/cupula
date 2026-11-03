"""
Horário oficial de início dos jogos, pela lista pública de jogos da Kalshi ("milestones").
Usado nas casas que não informam bem o horário: a 4casters mostra o mercado principal 10 min depois
do início real (Timberwolves × Heat: 20:40 no bilhete, 20:30 de verdade) e os prints podem ser mal lidos.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

CACHE = Path(__file__).with_name("horarios_oficiais.json")
URL = "https://api.elections.kalshi.com/trade-api/v2/milestones"
VALIDADE = timedelta(minutes=30)


def _jogos():
    """[(título, início UTC ISO)] dos jogos de ontem em diante (cache de 30 min)."""
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
        if datetime.now() - datetime.fromisoformat(cache["em"]) < VALIDADE:
            return cache["jogos"]
    except Exception:
        cache = None
    desde = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
    jogos, cursor = [], None
    try:
        for _ in range(15):
            params = {"minimum_start_date": desde, "limit": 500, "category": "Sports"}
            if cursor:
                params["cursor"] = cursor
            r = requests.get(URL, params=params, timeout=30).json()
            for m in r.get("milestones") or []:
                if m.get("type") != "esports_match" and m.get("start_date"):
                    jogos.append([m["title"], m["start_date"]])
            cursor = r.get("cursor")
            if not cursor or not r.get("milestones"):
                break
    except Exception:
        return cache["jogos"] if cache else []
    __import__("seguro").gravar_json(CACHE, {"em": datetime.now().isoformat(timespec="seconds"), "jogos": jogos})
    return jogos


def _apelido(time):
    """Última palavra do nome do time: "Minnesota Timberwolves" / "MIN TIMBERWOLVES" -> "timberwolves"."""
    palavras = re.findall(r"[a-zà-ú0-9]+", time.lower())
    return palavras[-1] if palavras else ""


def inicio_oficial(jogo, data_jogo=None, perto_de=None):
    """Início oficial (datetime local, sem fuso) do jogo "Time A × Time B", ou None se não achar."""
    times = [t for t in re.split(r"\s+[×x@]\s+|\s+vs\.?\s+", jogo or "") if t.strip()]
    if len(times) != 2:
        return None
    a, b = _apelido(times[0]), _apelido(times[1])
    if len(a) < 3 or len(b) < 3:
        return None
    candidatos = []
    for titulo, inicio in _jogos():
        palavras = set(re.findall(r"[a-zà-ú0-9]+", titulo.lower()))
        if a in palavras and b in palavras:
            local = datetime.fromisoformat(inicio.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
            if data_jogo and abs((local.date() - datetime.fromisoformat(data_jogo).date()).days) > 1:
                continue
            candidatos.append(local)
    if not candidatos:
        return None
    alvo = perto_de or (datetime.fromisoformat(data_jogo) + timedelta(hours=20) if data_jogo else datetime.now())
    return min(candidatos, key=lambda d: abs(d - alvo))
