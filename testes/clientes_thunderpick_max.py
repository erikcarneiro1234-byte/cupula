"""30/12: limite da Thunderpick (clientes/apostador._thunderpick) contra uma página de mentira. Não abre casa nenhuma.
Uso: python testes/clientes_thunderpick_max.py [chromium]"""
import ast
import asyncio
import datetime
import json
import re
import sys
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
from casas import cocobet as CB   # noqa: E402

FONTE = (RAIZ / "clientes" / "apostador.py").read_text(encoding="utf-8")
arv = ast.parse(FONTE)
QUER = {"_thunderpick", "_odd_ok", "_recusa"}
arv.body = [n for n in arv.body if getattr(n, "name", None) in QUER or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "ODD_ACIMA") or str(getattr(n, "name", "")).startswith("_tp_")]
ns = {"TP_OUVE": {}, "TP_CONFLITO": '[data-testid="bet-slip-summary-conflict"]', "time": time, "datetime": datetime, "clicou": lambda: None, "nao_entrou": lambda: None, "re": re, "json": json, "asyncio": asyncio, "CB": CB, "ODD_MIN": 1.6, "TP": "https://thunderpick.io.test", "_r": lambda v: f"R$ {v:.2f}",
      "_brl_por": lambda m: {"BRL": 1.0, "USDT": 5.0}[m],
      "P": types.SimpleNamespace(_odd_txt=lambda s: float(m.group()) if (m := re.search(r"\d+\.\d+", s or "")) else None)}
exec(compile(arv, "apostador", "exec"), ns)

HTML = """<button class=odds-button data-testid="selection-9" onclick="document.body.append(modelo.content.cloneNode(true))">Rangers -2.5</button>
<template id=modelo><aside id=b><div data-testid="selection-9">Rangers -2.5 <span data-testid="selection-odds-9">1.80</span>
<i data-testid="currency-icon-%(moeda)s">.</i><button data-testid="delete-button-9" onclick="b.remove()">x</button><button>MAX</button>
<input data-testid="amount-input" oninput="v()"><p id=e></p></div>
<div data-testid="bet-slip-summary">Total <span id=t>0.00</span> %(moeda)s<p data-testid="bet-slip-summary-message" id=m></p></div>
<button data-testid="bet-slip-submit-button" onclick="ap()">Place bet</button></aside></template>
<script>window.feitas=[];const i=()=>document.querySelector('input');
function v(){t.innerText=(+i().value||0).toFixed(2);e.innerText='';m.innerText=''}
function ap(){if(+i().value>%(lim)s){e.innerText='%(erro)s';m.innerText='Please resolve errors to place a bet.'}
 else{feitas.push(+i().value);m.innerText='Bet placed'}}</script>"""


async def caso(b, nome, quer_ok, quer, feitas, feito=None, **k):
    d = dict(moeda="BRL", lim=27, erro="Max 27") | k
    pg = await b.new_page()

    async def rota(r):
        if "/api/markets/" in r.request.url:
            return await r.fulfill(json={"data": [{"name": "H", "status": 1, "selections": [{"id": 9, "status": 1, "odds": 1.8, "name": "Rangers"}]}]})
        await r.fulfill(content_type="text/html", body=HTML % d)
    await pg.route("**/*", rota)
    ns2 = dict(ns)
    exec(compile(arv, "apostador", "exec"), ns2)
    ns2["_tp_achar"] = lambda ms, s: (ms[0], ms[0]["selections"][0])
    t = {"tp": {"e": "1", "m": "H", "s": "Rangers", "b": "-2.5"}, "odd": 1.8, "n_sel": 1, "jogo": "Rangers x Dundee"}
    ok, msg, odd, txt = await ns2["_thunderpick"](pg, t, 76.0, True, 1.764)
    f = await pg.evaluate("window.feitas")
    certo = ok is quer_ok and quer in msg and f == feitas and t.get("_valor_feito") == feito
    print("ok  " if certo else "ERRO", nome, "->", ok, msg[:170], "| apostas:", f, "| Track:", t.get("_valor_feito"), flush=True)
    await pg.close()
    return certo


def textos():
    M = ns["_tp_maximo"]
    rs = []
    for txt, quer in (("Max 27", 27), ("max 27.00 brl", 27), ("Maximum stake: 27.50 BRL", 27.5), ("maximum bet is R$ 1,234.56", 1234.56),
                      ("Max. bet amount: 27", 27), ("MAX\n1.80\n136.80", None), ("odds 1.80", None), ("climax 3", None)):
        rs.append(M(txt) == quer)
        print("ok  " if rs[-1] else "ERRO", "ler o limite", repr(txt), "->", M(txt))
    return rs


HC = """<script>window.feitas=[]</script><button class=odds-button data-testid="selection-%(id)s" onclick="document.body.append(modelo.content.cloneNode(true))">x</button>
<template id=modelo><aside id=b><div data-testid="selection-%(id)s">Hapoel Beer Sheva %(mostra)s <span data-testid="selection-odds-%(id)s">%(odd)s</span>
<button data-testid="delete-button-9" onclick="b.remove()">x</button><input data-testid="amount-input" oninput="t.innerText=(+this.value||0).toFixed(2)"></div>
<div data-testid="bet-slip-summary">Total <span id=t>0.00</span> BRL<p data-testid="bet-slip-summary-message" id=m></p></div>
<button data-testid="bet-slip-submit-button" onclick="feitas.push(document.querySelector('input').value);m.innerText='Bet placed'">Place bet</button></aside></template>"""


async def handicap(b, nome, quer_ok, quer, link, mostra="+1", pick="Hapoel Beer Sheva (+1) - Handicap de gols", api=((1, 6.2, -1.0), (2, 1.68, 1.0))):
    """30/12: tip +1 @1.68 com o link dizendo -1 (o robô apostou -1 @6.20)."""
    pg = await b.new_page()
    sels = [{"id": i, "status": 1, "odds": o, "name": "Hapoel Beer Sheva", "handicap": h} for i, o, h in api]

    async def rota(r):
        if "/api/markets/" in r.request.url:
            return await r.fulfill(json={"data": [{"name": "Asian Handicap", "status": 1, "selections": sels}]})
        await r.fulfill(content_type="text/html", body="".join(HC % dict(id=i, odd=o, mostra=mostra) for i, o, _ in api[1:]) or "x")
    await pg.route("**/*", rota)
    t = {"tp": {"e": "1", "m": "Asian Handicap", "s": "Hapoel Beer Sheva", "b": link}, "odd": 1.68, "n_sel": 1, "jogo": "Maccabi x Hapoel", "pick": pick}
    ok, msg, odd, _ = await ns["_thunderpick"](pg, t, 65.5, True, 1.6464)
    f = await pg.evaluate("window.feitas || []")
    certo = ok is quer_ok and quer in msg and f == (["65.50"] if quer_ok else [])
    print("ok  " if certo else "ERRO", nome, "->", ok, msg[:150], "| apostas:", f, flush=True)
    await pg.close()
    return certo


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        rs = textos() + list(await asyncio.gather(
            caso(b, "Bika: Max 27", True, "máximo da casa", [27], 27.0),
            caso(b, "sem limite", True, "✅ 76.00 BRL", [76], None, lim=500),
            caso(b, "conta em dólar, máximo 10", True, "10.00 USDT", [10], 50.0, moeda="USDT", lim=10, erro="Max 10"),
            caso(b, "outro erro, sem número", False, "recusou", [], None, erro="Selection unavailable"),
            handicap(b, "link -1, tip +1: aposta a da tip", True, "@ 1.68", "-1.0"),
            handicap(b, "link certo", True, "@ 1.68", "1.0"),
            handicap(b, "só existe a contrária: não aposta", False, "não está mais", "-1.0", api=((1, 6.2, -1.0),)),
            handicap(b, "tip sem a linha: a odd alta barra", False, "muito acima", "-1.0", pick="Hapoel Beer Sheva"),
            handicap(b, "bilhete mostra a contrária: não aposta", False, "linha contrária", "1.0", mostra="-1.0"),
            caso(b, "limite escrito não resolve: para", False, "recusou", [], 27.0, lim=20),
        ))
        await b.close()
    print(f"{sum(rs)} de {len(rs)}")
    sys.exit(0 if all(rs) else 1)

if __name__ == "__main__":
    asyncio.run(main())
