"""31/12 (Crewe (0), handicap 1º tempo, Bika): o link da Bullsw/CopaWin some com a linha quando ela é 0. Página de mentira, sem apostar.
Uso: python testes/clientes_bullsw_linha0.py [caminho do chromium]"""
import ast
import asyncio
import base64
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
from casas import bullsw as BU0, copawin as CW0   # noqa: E402

n = 0


def ok(nome, cond, extra=""):
    global n
    n += 1
    print("ok " if cond else "FALHOU", nome, "" if cond else extra)
    assert cond, (nome, extra)


arv0 = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
arv0.body = [x for x in arv0.body if getattr(x, "name", None) == "_linha_zero"]
ns0 = {"Path": Path, "importlib": importlib}
exec(compile(arv0, "ap", "exec"), ns0)
BU, CW = ns0["_linha_zero"](BU0), ns0["_linha_zero"](CW0)
ok("cópia só para os clientes, com todas as trocas", BU is not BU0 and CW is not CW0 and BU.URL == BU0.URL and CW.URL == CW0.URL)

HT = "Handicap Asiático (1º Tempo)"
link = lambda **x: "https://bullsw.com/match/21417039?peixe=w." + base64.urlsafe_b64encode(json.dumps([x]).encode()).decode().rstrip("=")
real = "https://bullsw.com/match/21417039?peixe=w.W3sibiI6IkhhbmRpY2FwIEFzacOhdGljbyAoMcK6IFRlbXBvKSIsIm0iOiJhc2lhbmhhbmRpY2FwZmlyc3RoYWxmIiwiayI6ImhvbWUiLCJvIjoxLjgxfV0"
for B in (BU0, CW0):
    ok("o módulo do dono não mudou", B.cartao(real) == f"j21417039|{HT}|home" and "zero" not in B.JS_JOGO)
for B in (BU, CW):
    ok("link de verdade da Crewe -> linha 0", B.cartao(real) == f"j21417039|{HT}|home_0", B.cartao(real))
    ok("linha escrita continua igual", B.cartao(link(n=HT, k="home", l=-0.5)).endswith("|home_-0.5") and B.cartao(link(n=HT, k="away", l=0)).endswith("|away_0"))
    ok("resultado final e cartões não ganham linha", B.cartao(link(n="Resultado Final (90 min)", k="away")).endswith("|away")
       and B.cartao(link(n="Handicap Asiático de Cartões", k="Arsenal +1")).endswith("|Arsenal +1"))

bt = lambda s, t, m=HT: f'<button class="odd-btn" data-market-name="{m}" data-selection="{s}" data-odds="1.81">{t}</button>'
outros = bt("home_-0.5", "CREWE (-0.5) 2.40") + bt("home_0.5", "CREWE (+0.5) 1.40") + bt("away_0", "OLDHAM (0) 2.00") + bt("home_0", "CREWE", "Handicap Asiático")


async def paginas():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        pg = await b.new_page()

        async def ve(B, html, sel="home_0"):
            await pg.set_content(html)
            r = await pg.evaluate(B.JS_JOGO, [HT, sel])
            return r, await pg.evaluate("(document.querySelector('[data-bot-alvo]')||{}).innerText||''")
        for B in (BU, CW):
            for s, t in (("home_0", "CREWE (0) 1.81"), ("home_0.0", "CREWE (0) 1.81"), ("home_-0", "CREWE 1.81"), ("home", "CREWE (0) 1.81")):
                r, alvo = await ve(B, outros + bt(s, t))
                ok(f"botão {s!r}: marca o da Crewe, linha 0", r["n"] == 1 and alvo == t, (r, alvo))
            r, alvo = await ve(B, outros)
            ok("sem a linha 0: não marca outra e diz o que tem", r["n"] == 0 and not alvo and "home_-0.5" in r["tem"], r)
            r, alvo = await ve(B, outros + bt("home", "CREWE (+0.25) 1.60"))
            ok("botão sem linha e texto com outra: não marca", r["n"] == 0 and not alvo, r)
            r, alvo = await ve(B, outros + bt("home_0", "A") + bt("home_0.0", "B"))
            ok("dois botões: não escolhe", r["n"] == 2 and not alvo, r)
            r, alvo = await ve(B, outros, "home_-0.5")
            ok("linha normal continua igual", r["n"] == 1 and "-0.5" in alvo, r)
        await b.close()

    arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
    arv.body = [x for x in arv.body if getattr(x, "name", None) == "_bullsw"]
    arv.body[0].decorator_list = []
    abriu = []

    async def abrir(page, l):
        abriu.append(l)
        return False, "parei aqui", None, {}, None

    async def limpar(page):
        return True
    ns = {"re": re, "_r": str}
    exec(compile(arv, "ap", "exec"), ns)
    F = types.SimpleNamespace(cartao=BU.cartao, abrir=abrir, limpar=limpar)
    vai = lambda l, pick: ns["_bullsw"](None, F, "bullsw", {"link": l, "pick": pick}, 50, True, 1.7)
    await vai(real, "Crewe (0) - Handicap de gols - 1º tempo")
    ok("tip diz (0): segue", len(abriu) == 1)
    r = await vai(real, "Crewe (-0.5) - Handicap de gols")
    ok("tip não diz (0): não abre nem aposta", len(abriu) == 1 and not r[0] and "linha" in r[1], r)
    await vai(link(n=HT, k="home", l=-0.5), "Crewe (-0.5)")
    ok("linha no link: segue como antes", len(abriu) == 2)
asyncio.run(paginas())
print(f"\n{n} conferências ok")
