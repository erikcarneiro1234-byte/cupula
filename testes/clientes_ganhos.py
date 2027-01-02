"""30/12 (Soler: -421 no painel, +139 no Track): lucro e resultado do cliente vêm do Track dele; "Parar se perder no dia" para mesmo.
Uso: python testes/clientes_ganhos.py"""
import ast
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
os.environ["TRACK_JSON"] = str(TMP / "t.json")
sys.path.insert(0, str(RAIZ / "clientes"))
import ganhos as GA   # noqa: E402

erros = 0


def ver(nome, certo, extra=""):
    global erros
    erros += not certo
    print("ok  " if certo else "ERRO", nome, "" if certo else extra)


BRT = timezone(timedelta(hours=-3))
B = lambda **k: {"usuario": "444", "valor": 100, "odd": 2.0, "criada": "2026-12-30T15:00:00+00:00", **k}
ap = {"1": B(status="green", ev_id="cli4:1", inicio="2026-12-30T21:00:00-03:00"),
      "2": B(status="red", ev_id="cli4:2", inicio="2026-12-30T00:30"),                 # sem fuso = Brasília: é dia 30
      "3": B(status="meio_green", ev_id="cli4:3", inicio="2026-12-31T01:00:00Z"),       # 22h do dia 30 em Brasília
      "4": B(status="pendente", ev_id="cli4:4"), "5": B(status="devolvida", ev_id="cli4:5"),
      "6": B(status="red", ev_id="cli4:6", inicio="2026-12-29T21:00:00-03:00"),         # ontem: só no mês
      "7": B(status="green", ev_id="cli4:7", excluida="x"), "8": B(status="cashout", recebido=130, inicio="2026-11-30T20:00:00-03:00"),
      "9": B(status="green", usuario="1", link_post="https://t.me/c/77/8", odd=3)}
Path(os.environ["TRACK_JSON"]).write_text(json.dumps({"apostas": ap}))
r = GA.resumo("444", "2026-12-30")
ver("hoje", r["hoje"] == {"n": 5, "lucro": 50.0, "green": 2, "red": 1, "abertas": 1, "roi": 12.5}, r["hoje"])
ver("mês junta ontem e deixa novembro de fora", r["mes"]["lucro"] == -50.0 and r["mes"]["n"] == 6, r["mes"])
ver("cashout", GA.lucro(ap["8"]) == 30)
ver("sem Track: None", GA.resumo(None) is None)

arv = ast.parse((RAIZ / "clientes" / "robo_cli.py").read_text(encoding="utf-8"))
arv.body = [n for n in arv.body if getattr(n, "name", None) in {"resultados", "_indice_track", "perdeu_hoje", "no_stop"}]


def db():
    c = sqlite3.connect(TMP / "c.db"); c.row_factory = sqlite3.Row
    return c


ns = {"json": json, "re": re, "time": time, "datetime": datetime, "BRT": BRT, "GA": GA, "db": db, "TRACK": Path(os.environ["TRACK_JSON"])}
exec(compile(arv, "robo_cli", "exec"), ns)
ag = time.time()
with db() as c:
    c.execute("create table apostas(id integer primary key, cliente int, quando real, post text, valor real, odd real, status text, resultado text, lucro real)")
    c.executemany("insert into apostas values(?,?,?,?,?,?,?,?,?)", [
        (1, 4, ag, "x", 100, 2, "feita", None, None), (2, 4, ag, "x", 100, 2, "feita", "green", 100.0), (4, 4, ag, "-10077:8", 100, 2, "feita", "red", -100.0),
        (5, 4, ag, "x", 100, 2, "feita", None, None), (50, 4, ag, "-10077:8", 100, 2, "feita", None, None), (51, 4, ag, "nada", 100, 2, "feita", None, None),
        (52, 5, ag, "x", 100, 2, "teste", "red", -100.0)])
ns["resultados"]()
with db() as c:
    v = {r["id"]: (r["resultado"], r["lucro"]) for r in c.execute("select * from apostas")}
ver("fecha pelo Track do cliente", v[1] == ("green", 100.0), v[1])
ver("resultado corrigido no Track muda no painel", v[2] == ("red", -100.0), v[2])
ver("aberta no Track dele volta a aberta", v[4] == (None, None), v[4])
ver("devolvida", v[5] == ("devolvida", 0), v[5])
ver("sem linha no Track dele: usa a tip do dono", v[50] == ("green", 100.0), v[50])
ver("sem nada: fica aberta", v[51] == (None, None), v[51])
cl = lambda i, stop, modo="real": {"id": i, "cfg": {"stop": stop, "modo": modo}}
with db() as c:
    c.execute("update apostas set lucro=-300, resultado='red' where id in (1)")
ver("perda do dia", ns["perdeu_hoje"](cl(4, 300)) == 300 - 100 * 0 + 100 - 100, ns["perdeu_hoje"](cl(4, 300)))
ver("bateu o stop", ns["no_stop"](cl(4, 300)) and not ns["no_stop"](cl(4, 301)))
ver("stop 0 = sem limite", not ns["no_stop"](cl(4, 1e9)))
ver("simulação não para a conta real", ns["perdeu_hoje"](cl(5, 50)) == 0 and ns["no_stop"](cl(5, 50, "teste")))
ver("no lucro: não para", not ns["no_stop"](cl(9, 1)))
sys.exit(erros)
