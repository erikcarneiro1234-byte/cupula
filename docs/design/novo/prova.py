"""Servidor de prova do visual novo: serve a página com apostas INVENTADAS (nada do Track de verdade)."""
import json
import random
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).parent
BR = timezone(timedelta(hours=-3))
agora = datetime.now(BR).replace(second=0, microsecond=0)
DESV = agora.replace(hour=16, minute=12) - agora  # a prova finge que são 16h12
agora += DESV
R = random.Random(7)
CASAS = {"99play": 4, "Betaro": 5, "Trunfobet": 5, "Velvetspin": 4, "Br365": 5, "Betou": 2}
OUTRAS = ["Cloudbet", "Golazo", "CopaWin", "Stake", "Ivibet", "LuckVolt", "BingoEmCasa", "Polymarket", "Cocobet", "Lowvig"]
CORES = ["#3b82f6", "#ec4899", "#f59e0b", "#22c55e", "#a855f7"]
contas = {c: [{"id": f"{c}{i}", "nome": f"Conta {i}", "cor": CORES[i - 1], "fav": i == 1, "ativa": True} for i in range(1, n + 1)] for c, n in CASAS.items()}
JOGOS = [("Chelsea x Aston Villa", "soccer"), ("Milan x Lazio", "soccer"), ("Real Madrid x Sevilla", "soccer"), ("Warriors x Nuggets", "basketball"),
         ("Celtics x Knicks", "basketball"), ("Chiefs x Raiders", "football"), ("Arsenal x Fulham", "soccer"), ("Suns x Lakers", "basketball"), ("Sinner x Alcaraz", "tennis")]
MK = [("Total de gols", "Mais de 2,5"), ("Ambas marcam", "Sim"), ("Finalizações no gol", "Mbappé 2+"), ("Rebotes", "Jokic 10+"), ("Pontos", "Booker mais de 24,5"),
      ("Escanteios", "Mais de 9,5"), ("Resultado final", "Arsenal"), ("Assistências", "Tatum 4+")]
aps, n = [], 100


def nova(ini, st):
    global n
    n += 1
    j, e = R.choice(JOGOS)
    m, a = R.choice(MK)
    casa = R.choice(list(CASAS) + OUTRAS)
    k = R.randint(1, CASAS[casa]) if casa in CASAS else 1
    aps.append({"id": str(n), "criada": (ini - timedelta(hours=3)).isoformat(), "inicio": ini.isoformat(), "status": st, "jogo": j, "esporte": e, "mercado": m, "aposta": a,
                "casa": casa, "odd": round(R.uniform(1.45, 2.3), 2), "valor": 50 * k, "unidade": 50, "tipster": R.choice(["Cupula", "Caçador", "Lucxs", "Lemos"]), "robo": casa == "Golazo",
                "conta_lista": [c["id"] for c in contas[casa][:k]] if casa in CASAS else None, "liquidada": None if st == "pendente" else (ini + timedelta(hours=2)).isoformat()})


dia0 = agora.replace(hour=0, minute=0)
import os
for _ in range(int(os.environ.get('MUITAS', 0))):  # teste de velocidade
    nova(dia0 - timedelta(days=R.randint(25, 400), hours=R.randint(1, 20)), R.choice(['green', 'red']))
for d in range(1, 24):
    for _ in range(R.randint(3, 9)):
        nova(dia0 - timedelta(days=d) + timedelta(hours=R.randint(11, 22)), R.choices(["green", "red", "devolvida"], [56, 42, 2])[0])
for h in (-6, -5, -4.5, -3.5, -3, -3, -2.5):
    t = agora + timedelta(hours=h)
    if t > dia0:
        nova(t, R.choice(["green", "green", "red"]))
for h in (-.7, -.7, .5, 1, 1, 1.5, 2, 2, 3, 3.5, 4, 5):
    t = agora + timedelta(hours=h)
    if dia0 < t < dia0 + timedelta(days=1):
        nova(t, "pendente")
nova(dia0 + timedelta(days=1, hours=16), "pendente")
nova(dia0 - timedelta(days=1), "pendente"); aps[-1].update(id="999", aposta="Zubac Duplo-duplo (ao vivo)", mercado="", jogo="Clippers x Pacers", casa="Br365")
SO = [("99play", "Jogador - Erling Haaland (MCI) Marca a qualquer momento: Sim", "Man City x Leeds", 1.5, .8), ("Betaro", "Jogador - Stephen Curry (GSW) Bolas de três: Mais de 2,5", "Warriors x Nuggets", 1.6, 4),
      ("Br365", "Total de gols: Mais de 2,5", "Chelsea x Aston Villa", 1.65, 26), ("Trunfobet", "Total cartões: Mais de 2,5", "Rio Ave x Benfica", 1.5, 3), ("Betaro", "Total de gols: Menos de 4", "Milan x Lazio", 1.5, 3), ("Betaro", "Ambas marcam: Sim", "Milan x Lazio", 1.65, 3)]
novas = [{"id": f"so{i}", "chave": f"so{i}", "origem": "", "casa": c, "aposta": a, "jogo": j, "odd": o, "inicio": (agora + timedelta(hours=h)).isoformat(), "recebida": agora.isoformat(), "site": "https://example.com/jogo", "era": round(o - .3, 2), **[{"vale": 2.5, "justa": 1.342, "ja": 100}, {"vale": 2.5, "justa": 1.4}, {"vale": 5.9, "justa": 1.5}, {"vale": None, "justa": None}, {"vale": None, "justa": 1.7}, {"vale": 1, "justa": 1.6, "ja": 100}][i], "vista": True, "un": 100, "lim": 50} for i, (c, a, j, o, h) in enumerate(SO)]
V, FORA = [1], []


def plan():
    return {"nome": "Exemplo", "unidade": 50, "casas": list(CASAS) + OUTRAS, "apostas": aps, "bancas": {c: {"inicial": 400, "desde": (dia0 - timedelta(days=30)).isoformat(), "moeda": "BRL"} for c in CASAS},
            "contas": contas, "bancas_conta": {}, "bancas_fora": FORA, "unidade_tipster": {}, "banco": None, "wallet": None, "wallet_auto": False, "wallet_hist": [], "movs": [], "dolar": 5.2, "so_novas": novas, "b": "x", "v": str(V[0]), "hh": ""}


class S(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _manda(self, x, tipo="application/json"):
        x = x if isinstance(x, bytes) else json.dumps(x).encode()
        self.send_response(200)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(x)))
        self.end_headers()
        self.wfile.write(x)

    def do_GET(self):
        self._manda((AQUI.parents[2] / "track_modelo.html").read_bytes().replace(b"<script>", b"<script>{const D0=Date,k=%d;window.Date=class extends D0{constructor(...a){a.length?super(...a):super(D0.now()+k)}static now(){return D0.now()+k}}}</script><script>" % int(DESV.total_seconds() * 1000), 1), "text/html")

    def do_POST(self):
        c = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        nome = self.path.rsplit("/", 1)[1]
        if nome == "espera":
            v0 = V[0]
            for _ in range(40):
                if V[0] != v0:
                    break
                time.sleep(.5)
        elif nome == "vivo":
            a = next(b for b in aps if b["id"] == "999")
            return self._manda({"vivo": {a["id"]: {"situacao": "1 x 0, 38 min", "barra": None, "partida": None}} if a else {}, "atualizado": "agora"})
        elif nome == "conta_lista":
            b = next(b for b in aps if b["id"] == c["ids"][0])
            b["conta_lista"], b["valor"] = c["lista"], 50 * len(c["lista"])
            V[0] += 1
        elif nome == "banca_esconder":
            FORA.append(c["casa"])
            V[0] += 1
        elif nome == "so_fora":
            novas[:] = [x for x in novas if x["id"] != c["id"]]
            V[0] += 1
        elif nome == "so_pegar":
            x = next(x for x in novas if x["chave"] == c["chave"])
            novas.remove(x)
            aps.append({"id": str(900 + V[0]), "criada": agora.isoformat(), "inicio": x["inicio"], "status": "pendente", "jogo": x["jogo"], "esporte": "soccer", "mercado": "", "aposta": x["aposta"], "casa": x["casa"], "odd": x["odd"],
                        "valor": 50 * len(c["lista"]), "unidade": 50, "tipster": "Cupula", "conta_lista": c["lista"]})
            V[0] += 1
        self._manda(plan())


ThreadingHTTPServer(("127.0.0.1", int(os.environ.get('PORTA', 8799))), S).serve_forever()
