"""02/01/2027: EV+ da Jogou e da 1win usa a odd mínima do cliente, e "interrompido" na página da 1win não é recusa. Nada de casa de verdade.
Uso: python testes/clientes_ev_minima.py [chromium]"""
import ast, asyncio, re, sys, types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
Q = {"_ev_min_cli", "_ev_minimo", "_ev_jg", "_ev_1win", "_odd_ok", "ODD_MIN", "ODD_ACIMA", "_1W_RECUSA", "_1win_clicar"}
arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
arv.body = [n for n in arv.body if getattr(n, "name", None) in Q or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in Q)]
sys.modules["ev_autotracker"] = types.SimpleNamespace(_bf_pick=lambda i: ("p", ""))
RES = []


def ok(nome, certo, extra=""):
    RES.append(bool(certo)); print("ok  " if certo else "ERRO", nome, "" if certo else extra)


async def nada(*a, **k):
    return 0


async def bilhete(page, t, brl, real, minimo):   # o que _jogou e _1win fazem com a odd
    m = ns["_odd_ok"](1.57, minimo, t)
    return (not m), m or "entrou", 1.57, ""


async def destino(*a):
    return "https://1win.com/betting?sharebet=X"
ns = {"re": re, "asyncio": types.SimpleNamespace(to_thread=destino), "_ev_destino": None, "_ev_valor": lambda *a: (1, 50), "_jogou": bilhete, "_1win": bilhete,
      "BF": types.SimpleNamespace(casar=lambda *a: ({"odd": 1.57, "sid": 1, "ev": "2"}, ""), _JS_BOTOES="")}
exec(compile(arv, "apostador", "exec"), ns)
P = types.SimpleNamespace(goto=nada, wait_for_timeout=nada, evaluate=nada, get_by_text=lambda t: types.SimpleNamespace(count=nada))
I = {"url": "https://x/1", "odd": 1.57, "justa": 1.45, "jogo": "A x B"}


async def main():
    for f in ("_ev_jg", "_ev_1win"):
        for cf, quer in (({"ev_odd_min": 1.5}, True), ({}, False), ({"ev_odd_min": 1.6}, False)):
            r = await ns[f](P, "c", I, cf, True)
            ok(f"{f} com a mínima {cf.get('ev_odd_min', 'padrão')}: {'entra' if quer else 'recusa'} a 1,57", r[0] is quer, r)
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        for nome, antes, depois, quer, tx in (
                ("jogo interrompido na página e a casa confirma", "Jogo interrompido", "Aposta aceita", True, "confirmou"),
                ("jogo fica interrompido DEPOIS do clique e a casa confirma", "", "Jogo interrompido", None, ""),
                ("limite escrito na página antes do clique não é recusa", "Limite diário da conta", "Aposta aceita", True, "confirmou"),
                ("erro de verdade: recusa", "", "Erro ao processar", False, "recusou: Erro"),
                ("cotação mudou: recusa", "", "Cotação mudou", False, "recusou: Cota")):
            pg = await b.new_page()
            await pg.set_content(f"<p>{antes}</p><p id=m></p><div data-scope=Betslip><button onclick=\"n=(window.n||0)+1;setTimeout(()=>m.innerText='{depois}',300);"
                                 f"{'setTimeout(()=>m.innerText=`Aposta aceita`,2500)' if quer is None else ''}\">Fazer uma aposta</button></div>")
            r = await ns["_1win_clicar"](pg)
            ok(nome, r[0] is (quer is not False) and tx in r[1] and await pg.evaluate("window.n") == 1, r)
            await pg.close()
        await b.close()
    print(f"{sum(RES)} de {len(RES)}")
    sys.exit(0 if all(RES) else 1)

asyncio.run(main())
