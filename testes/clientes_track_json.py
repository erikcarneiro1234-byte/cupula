"""30/12: o servidor dos clientes lê o Track só pelo JSON exportado (abrir o .db pela rede apagava gravações do principal).
Uso: python testes/clientes_track_json.py"""
import ast
import json
import os
import re
import sys
import tempfile
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
J = Path(tempfile.mkdtemp()) / "cupula_track.json"
erros = 0


def ver(nome, certo):
    global erros
    erros += not certo
    print("ok  " if certo else "ERRO", nome)


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


for f in sorted((RAIZ / "clientes").glob("*.py")):
    txt = [n.value for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    ver(f"{f.name}: não abre banco da pasta do principal", not [x for x in txt if re.search(r"/opt/cupula/\S*\.db", x)])

TG = types.SimpleNamespace(quem=lambda i: {"id": 555} if i == 5 else None)
R = pegar("clientes/robo_cli.py", {"_indice_track", "track_do", "_TRACK_US"}, {"json": json, "re": re, "time": time, "TG": TG, "TRACK": J})
ap = {"1": {"status": "green", "odd": 2.0, "ev_id": "coco:-100123:9"}, "2": {"status": "red", "odd": 3, "link_post": "https://t.me/c/77/8"},
      "3": {"status": "pendente", "ev_id": "coco:-100123:10"}, "4": {"status": "green", "ev_id": "coco:-100123:11", "excluida": "x"}, "5": {"status": "green"}}
bica, soler = {"id": 5, "tg_chat": None}, {"id": 4, "tg_chat": 444}
ver("sem o arquivo: não cai", R["track_do"](bica) is None)
J.write_text(json.dumps({"usuarios": {"555": {}}, "apostas": ap}), encoding="utf-8")
ver("resultados do Track pelo JSON", R["_indice_track"]() == {"-100123:9": ("green", 2.0), "-10077:8": ("red", 3)})
ver("acha o cliente", R["track_do"](bica) == "555")
ver("quem não usa o Track: None", R["track_do"](soler) is None)
J.write_text(json.dumps({"usuarios": {"555": {}, "444": {}}, "apostas": ap}), encoding="utf-8")
R["_TRACK_US"][0] -= 61
ver("cliente novo no Track: acha em 1 min", R["track_do"](soler) == "444")
J.write_text("{", encoding="utf-8")
R["_TRACK_US"][0] -= 400
ver("arquivo ilegível: usa a última lista boa", R["track_do"](bica) == "555")
P = pegar("clientes/painel.py", {"_track_usuarios", "_track_cache"}, {"json": json, "time": time, "os": os, "TRACK_JSON": J})
J.write_text(json.dumps({"usuarios": {"555": {"nome": "B"}}, "apostas": {}}), encoding="utf-8")
ver("painel lê os usuários pelo JSON", P["_track_usuarios"]() == {"555": {"nome": "B"}})
sys.exit(erros)
