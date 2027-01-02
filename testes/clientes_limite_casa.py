"""31/12 (Victor: "limite é X e passa só Y: o bot deve apostar e avisar"): a casa recusa e diz o máximo -> vai uma vez com ele. Sem casa."""
import ast
import asyncio
import functools
import math
import re
import sys
from pathlib import Path

arv = ast.parse((Path(__file__).resolve().parent.parent / "clientes/apostador.py").read_text(encoding="utf-8"))
quer = {"_RE_MAX", "_max_da_casa", "_aceita_menos"}
arv.body = [n for n in arv.body if getattr(n, "name", None) in quer or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in quer)]
ns = {"nao_entrou": lambda: None, "re": re, "math": math, "functools": functools, "_r": lambda v: f"R$ {v:.2f}".replace(".", ",")}
exec(compile(arv, "apostador", "exec"), ns)
M = ns["_max_da_casa"]
rs = []
for tx, v in [("a casa recusou: valor acima do limite dela (máx R$ 30.00)", 30), ("a Jogou recusou: limite de R$ 1.250,50 por aposta", 1250.5), ("maximum bet is 27.5 BRL", 27.5),
              ("valor máximo: R$ 1.000", 1000), ("a casa recusou: valor acima do limite dela", None), ("limite mínimo R$ 5,00", None), ("a odd máxima é 2,10", None),
              ("limite 30 — CONFIRA NA CASA (pode ter entrado)", None), ("💸 saldo R$ 20,00, precisa de R$ 50", None), ("a casa NÃO aceitou (saldo 100.00) — não confirmou", None),
              ("limite de 5% por jogo", None), ("limite de 3 seleções", None)]:
    rs.append((f"{tx[:50]!r} -> {v}", M(tx) == v))


async def corre(nome, respostas, brl=39.0, real=True):
    pedidos, t = [], {}

    async def f(page, casa, t, brl, real, minimo):
        pedidos.append(brl)
        return respostas[len(pedidos) - 1]
    f.__name__ = nome
    r = await ns["_aceita_menos"](f)(None, "betou", t, brl, real, 1.6)
    return r, pedidos, t.get("_valor_feito")
OK = (True, "✅ feita", 3.1, "R$ 30,00")
LIM = (False, "❌ a casa recusou: valor acima do limite dela (máx R$ 30.00)", 3.1, "R$ 39,00")
go = lambda *a, **k: asyncio.run(corre(*a, **k))
r, p, v = go("_plat_lateral", [LIM, OK])
rs.append(("vai com o máximo e avisa quanto faltou", r[0] and p == [39.0, 30.0] and v == 30 and "faltaram R$ 9,00" in r[1]))
r, p, v = go("_plat_lateral", [LIM, LIM])
rs.append(("recusou de novo: para", not r[0] and len(p) == 2))
rs.append(("teste nunca repete", len(go("_plat_lateral", [LIM, OK], real=False)[1]) == 1))
rs.append(("máximo acima do pedido: não repete", len(go("_plat_lateral", [LIM, OK], brl=20.0)[1]) == 1))
rs.append(("1win sem prova do saldo: não repete", len(go("_1win", [LIM, OK])[1]) == 1))
P2 = (False, "❌ a 1win NÃO aceitou (saldo US$ 100.00) — a 1win recusou: limite de 5.00", 3.1, "US$ 10.00 (R$ 50,00)")
r, p, v = go("_1win", [P2, OK], brl=50.0)
rs.append(("carteira em dólar: máximo convertido", p == [50.0, 25.0] and v == 25))
for n, ok in rs:
    print("ok  " if ok else "ERRO", n)
sys.exit(0 if all(o for _, o in rs) else 1)
