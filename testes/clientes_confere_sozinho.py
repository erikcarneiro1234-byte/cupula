"""31/12 (Victor: "qdo for dnv, da vc o ok e avisa o cliente"): aposta em dúvida -> o robô confere na casa e avisa. Nada de casa de verdade.
Uso: python testes/clientes_confere_sozinho.py [chromium]"""
import ast
import asyncio
import json
import re
import sqlite3
import sys
import tempfile
import time
import types
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
sys.path.insert(0, str(RAIZ / "clientes"))
sys.path.insert(0, str(RAIZ / "testes"))
import clientes_thunderpick_max as TM   # noqa: E402  (a mesma página de mentira)

RES = []


def ok(nome, certo, extra=""):
    RES.append(bool(certo))
    print("ok  " if certo else "ERRO", nome, "" if certo else extra, flush=True)


AG = lambda seg: datetime.fromtimestamp(time.time() + seg, timezone.utc).isoformat().replace("+00:00", "Z")
VELHA = {"wagerId": "1", "wagerType": "PreMatch", "selectionId": 9, "selectionName": "Rangers", "odds": 1.8, "amount": 5, "createTime": AG(-7200)}
OUTRA = dict(VELHA, wagerId="7", selectionId=5, selectionName="Dundee")
# a casa não mostra mensagem nenhuma depois do clique (foi o que aconteceu com o Bika), mas responde ao pedido do próprio site
MUDA = TM.HTML.replace("m.innerText='Bet placed'", "%(tela)s;fetch('/api/v2/wagers',{method:'POST',body:'{}'})")
SIM = {"data": {"responses": [{"status": "Ok", "wagerType": "PreMatch", "errors": []}]}, "ok": True}
NAO = {"data": {"responses": [{"status": "Error", "errors": [{"errorCode": 3019, "translationParameters": {"currentOdds": 1.7}}]}]}, "ok": True}


async def casa(b, nome, quer_ok, quer, post=None, lista=(OUTRA,), status=200, total=None, quer_sit="pula", tela="0", seg=99, posts=1):
    """post = o que a casa responde ao clique (None = não responde); lista = apostas em aberto na página delas."""
    ctx = await b.new_context()
    pg = await ctx.new_page()
    n = []

    async def rota(r):
        u = r.request.url
        if "/api/markets/" in u:
            return await r.fulfill(json={"data": [{"name": "H", "status": 1, "selections": [{"id": 9, "status": 1, "odds": 1.8, "name": "Rangers"}]}]})
        if u.endswith("/api/v2/wagers"):
            n.append(1)
            if post is None:
                return await r.abort()
            return await r.fulfill(status=post[0], json=post[1])
        if "wagers/v2/pending" in u:
            ws = [dict(w, createTime=AG(0)) if w.get("createTime") == "agora" else w for w in lista]
            certo = r.request.headers.get("thunderpick-token") == "x"   # sem a sessão no cabeçalho a casa responde 403 (medido em 31/12)
            return await r.fulfill(status=status if certo else 403, json={"data": {"wagers": ws, "totalWagersCount": len(ws) if total is None else total}, "ok": True})
        if "/profile/open-bets" in u:
            return await r.fulfill(content_type="text/html", body="<script>fetch('/api/wagers/v2/pending',{headers:{'thunderpick-token':'x'}})</script>")
        await r.fulfill(content_type="text/html", body=MUDA % dict(moeda="BRL", lim=999, erro="", tela=tela))
    await ctx.route("**/*", rota)
    ns = dict(TM.ns, TP_OUVE={})
    exec(compile(TM.arv, "apostador", "exec"), ns)
    ns["_tp_achar"] = lambda ms, s: (ms[0], ms[0]["selections"][0])
    t = {"tp": {"e": "1", "m": "H", "s": "Rangers", "b": "-2.5"}, "odd": 1.8, "n_sel": 1, "jogo": "Rangers x Dundee"}
    t0 = time.time()
    r = await ns["_thunderpick"](pg, t, 76.0, True, 1.764)
    dt = time.time() - t0
    s = "pula" if quer_sit == "pula" else await ns["_tp_situacao"](pg, {k: json.loads(json.dumps(v)) for k, v in t["_tpg"].items()})
    ok(nome, r[0] is quer_ok and quer in r[1] and len(n) == posts and s is quer_sit and dt < seg and len(ctx.pages) == 1, (r, s, n, round(dt)))
    await ctx.close()


MUDOU = """<button class=odds-button data-testid="selection-9" onclick="document.body.append(modelo.content.cloneNode(true))">Rangers</button>
<template id=modelo><aside id=b><div data-testid="selection-9">Rangers <span id=o data-testid="selection-odds-9">1.80</span><button data-testid="delete-button-9" onclick="b.remove()">x</button>
<input data-testid="amount-input" oninput="val()"></div><div data-testid="bet-slip-summary" id=r></div></aside></template>
<script>window.feitas=[];let n=0,antes=%(antes)s,vai=0;const q=()=>document.querySelector('input');
function normal(){r.innerHTML=`Total ${(+q().value||0).toFixed(2)} BRL<p data-testid="bet-slip-summary-message"></p><button data-testid="bet-slip-submit-button" onclick="ap()">Place bet</button>`}
function conf(){r.innerHTML='<div data-testid="bet-slip-summary-conflict">Odds have changed <button onclick="ac()">Accept new odds</button><button>Discard</button></div>'}
function val(){if(antes&&!n)conf();else normal()}
function ac(){n++;o.innerText='%(nova)s';if(%(jaaposta)s)manda();else normal()}
function ap(){if(!antes&&!n)conf_post();else manda()}
function manda(){feitas.push([+q().value,o.innerText]);fetch('/api/v2/wagers',{method:'POST',body:'sim'})}
function conf_post(){fetch('/api/v2/wagers',{method:'POST',body:'nao'}).then(conf)}</script>"""


async def mudou(b, nome, quer_ok, quer, nova, feitas, antes="true", jaaposta="false"):
    """a odd muda com o bilhete montado ("Accept new odds")."""
    ctx = await b.new_context()
    pg, leu = await ctx.new_page(), []

    async def rota(r):
        u = r.request.url
        if "/api/markets/" in u:
            leu.append(1)
            return await r.fulfill(json={"data": [{"name": "H", "status": 1, "selections": [{"id": 9, "status": 1, "odds": 1.8 if len(leu) == 1 else nova, "name": "Rangers"}]}]})
        if u.endswith("/api/v2/wagers"):
            return await r.fulfill(json=SIM if r.request.post_data == "sim" else NAO)
        await r.fulfill(content_type="text/html", body=MUDOU % dict(antes=antes, nova=f"{nova:.2f}", jaaposta=jaaposta))
    await ctx.route("**/*", rota)
    ns = dict(TM.ns, TP_OUVE={})
    marca = []
    ns.update(clicou=lambda: marca.append(1), nao_entrou=marca.clear)
    exec(compile(TM.arv, "apostador", "exec"), ns)
    ns["_tp_achar"] = lambda ms, s: (ms[0], ms[0]["selections"][0])
    t = {"tp": {"e": "1", "m": "H", "s": "Rangers"}, "odd": 1.8, "n_sel": 1, "jogo": "Rangers x Dundee"}
    r = await ns["_thunderpick"](pg, t, 61.5, True, 1.764)
    f = await pg.evaluate("feitas")
    ok(nome, r[0] is quer_ok and quer in r[1] and f == feitas and (not quer_ok or r[2] == nova) and (bool(marca) or not feitas), (r, f, marca))
    await ctx.close()


def bate():
    B, g = TM.ns["_tp_bate"], {"sel": "77", "nome": "Under 1.5", "odds": [2.35]}
    ok("mesmo número de seleção", B({"selectionId": 77, "odds": 9}, g))
    ok("outro número e outro nome não vale, mesmo com a mesma odd", not B({"selectionId": 78, "selectionName": "Over 8.5", "odds": 2.35}, g))
    ok("sem número: nome e odd", B({"selectionName": "Under", "selectionTotal": 1.5, "odds": 2.35}, g) and B({"selectionName": "Under 1.5", "odds": 235}, g))
    ok("sem número: odd diferente não vale", not B({"selectionName": "Under 1.5", "odds": 2.10}, g))
    Q = TM.ns["_tp_quando"]
    ok("hora da aposta: texto com e sem fuso, e em milissegundos", Q({"createTime": "2026-12-31T18:00:00Z"}) == Q({"createTime": "2026-12-31T18:00:00"}) == Q({"createTime": 1798740000000}) == 1798740000 and Q({}) is None)


# ---------------------------------------------------------------- robo_cli: o resultado vai para o painel, o Track e o cliente, uma vez só
arv = ast.parse((RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8"))
QUER = {"_conferir_depois", "_conferir_guarda", "_conferir_retoma", "_ja_no_track", "_duvidosa", "_GUARDA_T", "CONFERE_EM", "TXT_CONFERINDO", "_INCERTO", "_PAL_COMUNS", "REPETE"}
arv.body = [n for n in arv.body if getattr(n, "name", None) in QUER or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in QUER)]
import vigia as VG   # noqa: E402


async def robo():
    arq = Path(tempfile.mkdtemp()) / "x.db"

    def db():
        c = sqlite3.connect(arq)
        c.row_factory = sqlite3.Row
        return c
    with db() as c:
        c.execute("create table apostas(id integer primary key, cliente integer, quando real, casa text, modo text, status text, msg text)")
        c.execute("create table conferindo(aid integer primary key, cliente integer, casa text, dados text, quando real)")
    AV, TR, CU, RESP, CHAM = [], [], [], [], []
    sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, tx, sil=False, resp=None: AV.append((tx, resp)))

    async def conferir(cli, casa, t, valor, sd, sozinha):
        CHAM.append((sd, sozinha, t.get("_tpg")))
        r = RESP.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    async def curtir(cid, canal, mid, emo):
        CU.append(emo)
    DN = []

    async def de_novo(*a):
        DN.append(a)
    trk, tarefas = arq.with_suffix(".json"), []
    ns = {"re": re, "json": json, "time": time, "db": db, "datetime": datetime, "unicodedata": unicodedata, "TRACK": trk, "track_do": lambda c: "u5",
          "asyncio": types.SimpleNamespace(sleep=lambda s: asyncio.sleep(0), to_thread=asyncio.to_thread), "nomec": lambda c, k: k, "_top_sel": lambda a, p: ("m", p),
          "A": types.SimpleNamespace(conferir_depois=conferir, nome=lambda k: "Thunderpick", base=lambda k: k), "TG": types.SimpleNamespace(TIPSTER={}, curtir=curtir),
          "_de_novo": de_novo, "track_planilhar": lambda *a: TR.append(a), "clientes_ligados": lambda todos=False: [{"id": 5}], "_tarefa": tarefas.append}
    exec(compile(arv, "robo_cli", "exec"), ns)
    t = {"jogo": "Charlotte Hornets x San Antonio Spurs", "pick": "Tobias Harris (menos de 1.5) - Assistências", "odd": 2.35, "_post": "-100:7", "_t1": time.time() - 60,
         "_tpg": {"t": 5, "sel": 9}}

    async def vai(resp, track=(), status="erro", outra=False, reinicia=False, pedido=None, casa="thunderpick", t=t):
        for x in (AV, TR, CU, CHAM, RESP, DN):
            x.clear()
        RESP.extend(resp)
        trk.write_text(json.dumps({"apostas": dict(enumerate(track))}))
        with db() as c:
            c.execute("delete from apostas")
            c.execute("insert into apostas values(1, 5, ?, 'thunderpick', 'real', ?, '⏳ estou conferindo na casa se entrou · não confirmou em 20 s — CONFIRA NA CASA (pode ter entrado)')", (time.time() - 100, status))
            if outra:
                c.execute("insert into apostas values(2, 5, ?, 'thunderpick', 'real', 'feita', '')", (time.time(),))
        ns["_conferir_guarda"]({"id": 5}, 1, "thunderpick", t, 69.0, 2.35, 33, [500.0, "R$", time.time() - 90])
        if reinicia:
            ns["_conferir_retoma"]()
            await tarefas.pop()
        else:
            await ns["_conferir_depois"]({"id": 5}, 1, casa, t, 69.0, 2.35, 33, [500.0, "R$", time.time() - 90], pedido)
        with db() as c:
            return dict(c.execute("select * from apostas where id=1").fetchone()), c.execute("select count(*) from conferindo").fetchone()[0]
    r, n = await vai([None, True])
    ok("entrou: feita, Track, 👍 e aviso, uma vez", r["status"] == "feita" and len(TR) == 1 and CU == ["👍"] and len(AV) == 1 and "Entrou" in AV[0][0] and AV[0][1] == 33 and not n, (r, AV, TR, CU))
    r, n = await vai([True], reinicia=True)
    ok("reiniciou no meio: continua com o que tinha guardado", r["status"] == "feita" and len(TR) == 1 and len(AV) == 1 and CHAM[0][2] == {"t": 5, "sel": 9} and not n, (r, CHAM))
    r, n = await vai([True], track=[{"usuario": "u5", "casa": "Thunderpick", "odd": 2.35, "valor": 69.02, "criada": datetime.now(timezone.utc).isoformat(), "aposta": "Tobias Harris menos de 1.5"}])
    ok("o print do cliente já pôs no Track: não duplica", r["status"] == "feita" and not TR and len(AV) == 1, TR)
    r, n = await vai([None] * 4, track=[{"usuario": "u5", "casa": "Thunderpick", "odd": 2.35, "valor": 69.02, "criada": datetime.now(timezone.utc).isoformat(), "aposta": "Tobias Harris menos de 1.5"}])
    ok("não deu para ler a casa, mas o print dele está no Track: entrou", r["status"] == "feita" and not TR and "Entrou" in AV[0][0], (r, AV))
    r, n = await vai([True], track=[{"usuario": "u5", "casa": "Thunderpick", "odd": 2.35, "valor": 69.02, "criada": datetime.now(timezone.utc).isoformat(), "aposta": "Kevin Durant mais de 1.5"}])
    ok("outra aposta parecida no Track não atrapalha", len(TR) == 1, TR)
    r, n = await vai([True], status="feita")
    ok("já marcada como feita: não repete nada", not TR and not AV and not CU, (TR, AV))
    r, n = await vai([False, False])
    ok("não entrou: diz isso, 👎, sem Track", r["status"] == "erro" and "não entrou" in r["msg"] and not VG.duvidosa(r["msg"]) and "Não entrou" in AV[0][0] and CU == ["👎"] and not TR, (r, AV))
    # 01/01 (Victor: "quando a casa tira o bilhete, ele pega de novo"): só com certeza de que não entrou, e uma vez
    for cs in ("thunderpick", "1win"):
        r, n = await vai([False, False], pedido=70.0, casa=cs)
        ok(f"{cs}: não entrou (2 conferências): tenta de novo uma vez, com o valor da tip e sem 👎", len(DN) == 1 and DN[0][4:] == (70.0, 0) and DN[0][3]["_repetiu"] and "_tpg" not in DN[0][3]
           and not CU and len(AV) == 1 and "tentar de novo agora" in AV[0][0] and "pegar na mão" not in AV[0][0] and not VG.duvidosa(r["msg"]) and not n, (DN, AV, r))
    await vai([False, False], pedido=70.0, t=dict(t, _repetiu=True))
    ok("a segunda também não entrou: para", not DN and CU == ["👎"] and "pegar na mão" in AV[0][0], (DN, AV))
    for nome, resp in (("entrou", [True]), ("não deu para saber", [None] * 4), ("só um 'não achei'", [False, None, None, None]), ("não achei e depois achei", [False, True])):
        await vai(resp, pedido=70.0)
        ok(f"{nome}: NÃO tenta de novo", not DN, DN)
    await vai([False, False], pedido=70.0, casa="jogou")
    ok("outra casa: não repete", not DN and CU == ["👎"], DN)
    await vai([False, False], reinicia=True)
    ok("o robô reiniciou no meio: não repete", not DN and CU == ["👎"], DN)
    r, n = await vai([False, False], pedido=70.0, track=[{"usuario": "u5", "casa": "Thunderpick", "odd": 2.35, "valor": 69.02, "criada": datetime.now(timezone.utc).isoformat(), "aposta": "Tobias Harris menos de 1.5"}])
    ok("a casa diz que não, mas o print dele diz que sim: não repete, pede para olhar", not DN and "Não consegui confirmar" in AV[0][0] and VG.duvidosa(r["msg"]), (DN, AV))
    r, n = await vai([False, None, True])
    ok("um 'não achei' sozinho não decide", r["status"] == "feita", r)
    r, n = await vai([None, RuntimeError("x"), None, None], outra=True)
    ok("não deu para saber: só aí pede para o cliente olhar", VG.duvidosa(r["msg"]) and not r["msg"].startswith("⏳") and "Não consegui confirmar" in AV[0][0] and not CU and not TR, (r, AV))
    ok("com outra aposta na conta, o saldo não vale de prova", CHAM and all(x[1] is False for x in CHAM), CHAM)


async def main():
    from playwright.async_api import async_playwright
    bate()
    await robo()
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        N = dict(VELHA, wagerId="2", createTime="agora")
        await asyncio.gather(
            casa(b, "sem mensagem na tela, a casa respondeu que aceitou: entrou na hora", True, "a casa confirmou", (200, SIM), seg=25),
            casa(b, "a casa respondeu que a odd mudou: diz isso, sem dúvida", False, "a odd mudou na hora para 1.7", (200, NAO), seg=25),
            casa(b, "recusa com erro 4xx e número", False, "limite dela nessa seleção", (400, {"errorCode": 3018, "ok": False, "data": None}), seg=25),
            casa(b, "a tela fala em limite mas a casa aceitou: vale a casa", True, "a casa confirmou", (200, SIM), tela="m.innerText='limit'"),
            casa(b, "sem resposta, a aposta está nas abertas: entrou", True, "conferi nas apostas em aberto", None, (VELHA, N), quer_sit=True),
            casa(b, "sem resposta e a lista inteira sem aposta nova: não entrou", False, "CONFIRA NA CASA", None, (OUTRA,), quer_sit=False),
            casa(b, "lista cortada (9 abertas, vieram 1): não afirma que não entrou", False, "CONFIRA NA CASA", None, (OUTRA,), total=9, quer_sit=None),
            casa(b, "já tinha a mesma seleção de antes: não afirma nada", False, "CONFIRA NA CASA", None, (VELHA,), quer_sit=None),
            casa(b, "aposta nova de outra seleção: não afirma nada", False, "CONFIRA NA CASA", None, (dict(OUTRA, createTime="agora"),), quer_sit=None),
            mudou(b, "odd mudou ao pôr o valor e ainda serve: aceita e aposta uma vez", True, "a casa confirmou", 1.78, [[61.5, "1.78"]]),
            mudou(b, "odd mudou ao pôr o valor e caiu demais: não aposta", False, "abaixo da", 1.65, []),
            mudou(b, "aceitar já manda a aposta: não clica de novo", True, "a casa confirmou", 1.79, [[61.5, "1.79"]], jaaposta="true"),
            mudou(b, "recusou no clique porque a odd mudou, ainda serve: aceita e aposta uma vez", True, "a casa confirmou", 1.77, [[61.5, "1.77"]], antes="false"),
            mudou(b, "recusou no clique porque a odd caiu demais: para", False, "abaixo da", 1.6, [], antes="false"),
            casa(b, "erro 500 da casa não é recusa certa", False, "CONFIRA NA CASA", (500, {"x": 1}), (OUTRA,)))
        await b.close()
    print(f"{sum(RES)}/{len(RES)}")
    sys.exit(0 if all(RES) else 1)

if __name__ == "__main__":
    asyncio.run(main())
