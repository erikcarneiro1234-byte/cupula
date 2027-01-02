"""02/01 (Bika, 12:03): cliquei em APOSTA e a Ivibet demorou a mostrar -> o robô olha o histórico da conta. Nada de casa de verdade.
Uso: python testes/clientes_ivibet_confere.py [chromium]"""
import ast
import asyncio
import datetime
import re
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "robo"), str(RAIZ / "clientes")]
import vigia as VG   # noqa: E402
from casas import ivibet as IV   # noqa: E402

RES = []


def ok(nome, certo, extra=""):
    RES.append(bool(certo))
    print("ok  " if certo else "ERRO", nome, "" if certo else extra, flush=True)


arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
QUER = {"IVI_DUVIDA", "_ivi_no_historico", "conferir_depois", "_ev_ivi", "executar_ivi"}
arv.body = [n for n in arv.body if getattr(n, "name", None) in QUER or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in QUER)]


class Trava:
    async def __aenter__(self): pass
    async def __aexit__(self, *a): pass


async def nada(*a, **k):
    return None


def mundo(page):
    K = (5, "ivibet")

    async def pagina(cli, casa):
        return page
    ns = {"re": re, "asyncio": asyncio, "time": time, "datetime": datetime, "base": lambda c: c, "TRAVAS": {}, "NAV": {K: {}}, "pagina": pagina, "LIMITE": Trava(),
          "_vigiar": lambda *a: None, "_gs_ivi": nada, "_r": lambda v: f"R$ {v:.2f}", "clicou": lambda: None, "_ev_minimo": lambda *a: 1.8, "_ev_valor": lambda *a: (1, 50.0)}
    exec(compile(arv, "apostador", "exec"), ns)
    return ns


AGORA = time.time()
L = lambda seg=40, valor=114.5, odd=1.8, **k: dict({"id": "9", "quando": datetime.datetime.fromtimestamp(AGORA + seg).strftime("%Y-%m-%dT%H:%M"), "odd": odd, "valor": valor}, **k)
C = [AGORA, 1.8]


def historico():
    H = mundo(None)["_ivi_no_historico"]
    ok("está lá: mesmo valor, odd e hora", H([L(-9000, 20), L()], 114.5, C) is True)
    ok("não está: só apostas velhas ou de outro valor", H([L(-90000), L(valor=62.5)], 114.5, C) is False)
    ok("a mesma aposta de ontem não conta", H([L(-86400)], 114.5, C) is False)
    ok("mesmo valor e hora com outra odd: não dá para saber", H([L(odd=2.4)], 114.5, C) is None)
    ok("fuso diferente: não dá para saber (nunca diz que não entrou)", H([L(3 * 3600 + 40)], 114.5, C) is None)
    ok("lista que não carregou: não dá para saber", H([], 114.5, C) is None)
    ok("sem a hora do clique guardada: não dá para saber", H([L()], 114.5, None) is None)
    ok("linha quebrada: não dá para saber", H([L(quando="x")], 114.5, C) is None)
    ok("clique no fim do minuto: conta", H([L(0)], 114.5, [AGORA + 59, 1.8]) is True)


async def navegador():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
        for nome, linha, quer, faz in (("achou", L(), True, 0), ("não achou, 3 min depois do clique", L(-90000), False, 180), ("não achou logo depois do clique: ainda não sabe", L(-90000), None, 0)):
            pg = await b.new_page()
            d = datetime.datetime.fromisoformat(linha["quando"]).strftime("%d.%m.%Y, %H:%M")
            tr = f"<tr><td>#18352841</td><td>{d}</td><td>Único</td><td>1.80</td><td>R$ 114.50</td><td></td><td>Pendente</td></tr>"
            html = f"<table id=t></table><script>setTimeout(()=>t.innerHTML={tr!r},6000)</script>"   # proxy lento: a lista vem depois

            def rota(h):
                return lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=h)
            await pg.route("**/*", rota(html))
            ns = mundo(pg)
            r = await ns["conferir_depois"]({"id": 5}, "ivibet", {"_ivi": {"_clique": [time.time() - 30 - faz if faz else AGORA, 1.8]}}, 114.5)
            ok(f"página do histórico lenta (6 s): {nome}", r is quer and not ns["NAV"][(5, "ivibet")]["ocupado"], r)
            await pg.close()
        await b.close()


async def duvida():
    velho = {k: getattr(IV, k) for k in ("montar", "apostar", "limpar", "ja_apostei", "_linha_bilhete")}
    R = []

    async def montar(*a): return True, "", 114.5, 1.8
    async def apostar(*a): return R[0]

    class Pg:
        async def evaluate(self, *a): return ""
    IV.montar, IV.apostar, IV.limpar, IV.ja_apostei, IV._linha_bilhete = montar, apostar, nada, nada, lambda b: "x"
    try:
        ns = mundo(Pg())
        for nome, f in (("tip", lambda i: ns["executar_ivi"]({"id": 5}, "ivibet", i, 114.5, True, 1.8)), ("EV+", lambda i: ns["_ev_ivi"](Pg(), "ivibet", i, {}, True))):
            R[:] = [(False, "cliquei em APOSTA mas não achei a aposta em AS MINHAS APOSTAS. CONFIRA NA IVIBET (contei como feita).")]
            i = {}
            r = await f(i)
            ok(f"{nome}: sem confirmação fica em dúvida, com a hora e a odd do clique", r[0] is False and VG.tipo(r[1], True) == "duvida" and VG.espera(r[1], True, 0) is None
               and i["_clique"][1] == 1.8 and abs(i["_clique"][0] - time.time()) < 5, (r, i))
            R[:] = [(True, "ID 77")]
            ok(f"{nome}: confirmada continua feita", (await f({}))[0] is True)
            R[:] = [(False, "a odd mudou na hora de apostar — NÃO apostei (limpei o bilhete)")]
            r = await f({})
            ok(f"{nome}: recusada não vira dúvida", r[0] is False and VG.tipo(r[1], True) != "duvida", r)
    finally:
        for k, v in velho.items():
            setattr(IV, k, v)


historico()
asyncio.run(duvida())
asyncio.run(navegador())
print(f"{sum(RES)}/{len(RES)}")
sys.exit(0 if all(RES) else 1)
