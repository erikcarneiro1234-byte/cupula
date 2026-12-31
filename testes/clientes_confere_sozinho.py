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


VELHA = {"wagerId": "1", "wagerType": "preMatch", "selectionId": "9", "selectionName": "Rangers", "odds": 1.8, "amount": 5}
# a casa não mostra mensagem nenhuma depois do clique (foi o que aconteceu com o Bika)
MUDA = TM.HTML.replace("m.innerText='Bet placed'", "window.clicou=1")


async def casa(b, nome, quer_ok, quer, nova=None, status=200, depois=0.0, quer_sit=None):
    pg = await b.new_page()
    est = {"t": None}

    async def rota(r):
        u = r.request.url
        if "/api/markets/" in u:
            return await r.fulfill(json={"data": [{"name": "H", "status": 1, "selections": [{"id": 9, "status": 1, "odds": 1.8, "name": "Rangers"}]}]})
        if "wagers/v2/pending" in u:
            if est["t"] is None and await pg.evaluate("!!window.clicou"):
                est["t"] = time.time()
            ws = [VELHA] + ([nova] if nova and est["t"] and time.time() - est["t"] >= depois else [])
            return await r.fulfill(status=status, json={"data": {"wagers": ws, "totalWagersCount": len(ws)}, "ok": status == 200})
        await r.fulfill(content_type="text/html", body=MUDA % dict(moeda="BRL", lim=999, erro=""))
    await pg.route("**/*", rota)
    ns = dict(TM.ns)
    exec(compile(TM.arv, "apostador", "exec"), ns)
    ns["_tp_achar"] = lambda ms, s: (ms[0], ms[0]["selections"][0])
    t = {"tp": {"e": "1", "m": "H", "s": "Rangers", "b": "-2.5"}, "odd": 1.8, "n_sel": 1, "jogo": "Rangers x Dundee"}
    t0 = time.time()
    r = await ns["_thunderpick"](pg, t, 76.0, True, 1.764)
    s = await ns["_tp_situacao"](pg, json.loads(json.dumps(t["_tpg"])), True)
    ok(nome, r[0] is quer_ok and quer in r[1] and await pg.evaluate("feitas.length") == 1 and s is quer_sit and (not quer_ok or time.time() - t0 < 25), (r, s))
    await pg.close()


def bate():
    B, g = TM.ns["_tp_bate"], {"sel": "77", "nome": "Under 1.5", "odds": [2.35]}
    ok("mesmo número de seleção", B({"marketSelectionId": 77, "odds": 9}, g))
    ok("outro número e outro nome não vale, mesmo com a mesma odd", not B({"selectionId": 78, "selectionName": "Over 8.5", "odds": 2.35}, g))
    ok("sem número: nome e odd", B({"selectionName": "Under", "selectionTotal": 1.5, "odds": 2.35}, g) and B({"selectionName": "Under 1.5", "odds": 235}, g))
    ok("sem número: odd diferente não vale", not B({"selectionName": "Under 1.5", "odds": 2.10}, g))


# ---------------------------------------------------------------- robo_cli: o resultado vai para o painel, o Track e o cliente, uma vez só
arv = ast.parse((RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8"))
QUER = {"_conferir_depois", "_conferir_guarda", "_conferir_retoma", "_ja_no_track", "_duvidosa", "_GUARDA_T", "CONFERE_EM", "TXT_CONFERINDO", "_INCERTO", "_PAL_COMUNS"}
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
    trk, tarefas = arq.with_suffix(".json"), []
    ns = {"re": re, "json": json, "time": time, "db": db, "datetime": datetime, "unicodedata": unicodedata, "TRACK": trk, "track_do": lambda c: "u5",
          "asyncio": types.SimpleNamespace(sleep=lambda s: asyncio.sleep(0), to_thread=asyncio.to_thread), "nomec": lambda c, k: k, "_top_sel": lambda a, p: ("m", p),
          "A": types.SimpleNamespace(conferir_depois=conferir, nome=lambda k: "Thunderpick", base=lambda k: k), "TG": types.SimpleNamespace(TIPSTER={}, curtir=curtir),
          "track_planilhar": lambda *a: TR.append(a), "clientes_ligados": lambda todos=False: [{"id": 5}], "_tarefa": tarefas.append}
    exec(compile(arv, "robo_cli", "exec"), ns)
    t = {"jogo": "Charlotte Hornets x San Antonio Spurs", "pick": "Tobias Harris (menos de 1.5) - Assistências", "odd": 2.35, "_post": "-100:7", "_t1": time.time() - 60,
         "_tpg": {"antes": ["a:1"], "sel": 9}}

    async def vai(resp, track=(), status="erro", outra=False, reinicia=False):
        for x in (AV, TR, CU, CHAM, RESP):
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
            await ns["_conferir_depois"]({"id": 5}, 1, "thunderpick", t, 69.0, 2.35, 33, [500.0, "R$", time.time() - 90])
        with db() as c:
            return dict(c.execute("select * from apostas where id=1").fetchone()), c.execute("select count(*) from conferindo").fetchone()[0]
    r, n = await vai([None, True])
    ok("entrou: feita, Track, 👍 e aviso, uma vez", r["status"] == "feita" and len(TR) == 1 and CU == ["👍"] and len(AV) == 1 and "Entrou" in AV[0][0] and AV[0][1] == 33 and not n, (r, AV, TR, CU))
    r, n = await vai([True], reinicia=True)
    ok("reiniciou no meio: continua com o que tinha guardado", r["status"] == "feita" and len(TR) == 1 and len(AV) == 1 and CHAM[0][2] == {"antes": ["a:1"], "sel": 9} and not n, (r, CHAM))
    r, n = await vai([True], track=[{"usuario": "u5", "casa": "Thunderpick", "odd": 2.35, "valor": 69.02, "criada": datetime.now(timezone.utc).isoformat(), "aposta": "Tobias Harris menos de 1.5"}])
    ok("o print do cliente já pôs no Track: não duplica", r["status"] == "feita" and not TR and len(AV) == 1, TR)
    r, n = await vai([True], track=[{"usuario": "u5", "casa": "Thunderpick", "odd": 2.35, "valor": 69.02, "criada": datetime.now(timezone.utc).isoformat(), "aposta": "Kevin Durant mais de 1.5"}])
    ok("outra aposta parecida no Track não atrapalha", len(TR) == 1, TR)
    r, n = await vai([True], status="feita")
    ok("já marcada como feita: não repete nada", not TR and not AV and not CU, (TR, AV))
    r, n = await vai([False, False])
    ok("não entrou: diz isso, 👎, sem Track", r["status"] == "erro" and "não entrou" in r["msg"] and not VG.duvidosa(r["msg"]) and "Não entrou" in AV[0][0] and CU == ["👎"] and not TR, (r, AV))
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
        N = dict(VELHA, wagerId="2")
        await asyncio.gather(
            casa(b, "sem mensagem, a aposta nova apareceu na lista: entrou", True, "conferi nas apostas em aberto", N, quer_sit=True),
            casa(b, "sem mensagem e sem aposta nova: em dúvida, e a lista diz que não entrou", False, "CONFIRA NA CASA", None, quer_sit=False),
            casa(b, "a igual que já existia antes não conta", False, "CONFIRA NA CASA", dict(VELHA), quer_sit=False),
            casa(b, "aposta nova de outra seleção: não afirma nada", False, "CONFIRA NA CASA", dict(N, selectionId="5", selectionName="Dundee"), quer_sit=None),
            casa(b, "a lista não abre: não afirma nada", False, "CONFIRA NA CASA", N, status=403, quer_sit=None))
        await b.close()
    print(f"{sum(RES)}/{len(RES)}")
    sys.exit(0 if all(RES) else 1)

if __name__ == "__main__":
    asyncio.run(main())
