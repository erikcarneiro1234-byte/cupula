"""01/01/2027: ENSAIO das múltiplas da Thunderpick na casa de verdade: navegador vazio, sem conta e sem apostar (real=False; clicou() derruba tudo).
1) lê as múltiplas guardadas dos posts; 2) monta as que ainda valem e outras com jogos que ainda não começaram (vencedor, handicap, total, jogador, tripla);
3) depois de uma múltipla, monta uma simples na mesma página (a aba Combo não pode ficar ligada).
Uso: CLIENTES_PASTA=/tmp/s/ensaio nice -n 15 /opt/venv/bin/python ensaio_thunderpick_multipla.py <pasta do apostador.py novo>"""
import asyncio, json, os, sys, time
from datetime import datetime
from pathlib import Path
if not os.environ.get("CLIENTES_PASTA", "").startswith("/tmp/"):
    sys.exit("CLIENTES_PASTA precisa ser uma pasta em /tmp")
sys.path[:0] = [sys.argv[1], "/opt/clientes"]
import apostador as A   # noqa: E402
from playwright.async_api import async_playwright


def _nunca():
    print("ENSAIO: o código tentou clicar em apostar — parei tudo", flush=True)
    os._exit(9)
A.clicou = _nunca
PEGA = "async u => (await fetch(u, {credentials: 'include'})).json()"


def leitura():
    tips, vistos = [], set()
    for k, p in json.loads(Path("/opt/cupula/peixe_posts.json").read_text(encoding="utf-8")).items():
        x = p.get("texto") or ""
        if "thunderpick" not in x.lower():
            continue
        t = A._ler_tp(x)
        if t and t.get("tps") and t["sb"] not in vistos:
            vistos.add(t["sb"]); tips.append(t)
            print("LIDA", k, [(s["e"], s["m"], s["s"], s.get("b"), s["hc"]) for s in t["tps"]], "odd", t["odd"], "u", t["u"], flush=True)
    return tips


def sel(ev, m, s):
    return {"e": str(ev), "m": m["name"], "s": s["name"], "b": s["total"] if s.get("total") is not None else s.get("handicap"), "o": s["odds"], "hc": s.get("handicap") if "andicap" in m["name"] else None, "pick": s["name"]}


async def main():
    tips = leitura()
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        abre = lambda: b.new_context(viewport={"width": 1920, "height": 1080}, locale="pt-BR")
        pg = await (await abre()).new_page()
        ids = []
        for cam in ("/sports", "/sports/tennis", "/sports/basketball"):
            await pg.goto(A.TP + cam, wait_until="domcontentloaded", timeout=60000)
            await pg.wait_for_timeout(5000)
            ids += await pg.evaluate("() => [...document.querySelectorAll('[data-testid^=\"match-list-row-\"]')].map(x => x.dataset.testid.slice(15))")
        ids = list(dict.fromkeys(ids))[:60]
        js = (await pg.evaluate(PEGA, "/api/matches?" + "&".join(f"matchesIds={i}" for i in ids)))["data"]["matches"] if ids else []
        js = [j for j in js if not j.get("isLive") and datetime.fromisoformat(j["startTime"]).timestamp() > time.time() + 3600]
        print("jogos que ainda não começaram:", [(j["id"], j["name"]) for j in js][:25], flush=True)
        js.sort(key=lambda j: not ("Shevchenko" in j["name"] or "Fenerbah" in j["name"]))
        acha = {"v": [], "h": [], "t": [], "j": []}
        for j in js[:14]:
            for m in (await pg.evaluate(PEGA, f"/api/markets/{j['id']}")).get("data") or []:
                if m.get("status") != 1 or not m.get("hasCombo"):
                    continue
                n = m["name"].lower()
                c = "j" if n.startswith("player ") else "h" if "handicap" in n else "t" if n.startswith("total") else "v" if n in ("1x2", "match winner", "match winner inc. overtime") else None
                ss = [s for s in m.get("selections") or [] if s.get("status") == 1]
                if c and ss and not any(x["e"] == str(j["id"]) for x in acha[c]):
                    acha[c].append(sel(j["id"], m, ss[-1]))
        print("achei", {k: [(x["e"], x["m"], x["s"], x["b"]) for x in v][:4] for k, v in acha.items()}, flush=True)

        def junta(*tipos):
            out = []
            for c in tipos:
                x = next((x for x in acha[c] if x["e"] not in [y["e"] for y in out]), None)
                if x:
                    out.append(x)
            return out if len(out) == len(tipos) else None
        fila = [(f"tip {t['pick'][:50]}", t["tps"]) for t in tips] + [("+".join(c), junta(*c)) for c in (("v", "v"), ("h", "v"), ("t", "h"), ("v", "t", "h"), ("j", "v"))]
        fila = [x for x in fila if x[1]]
        vez = asyncio.Semaphore(3)

        async def um(rot, ss, e_simples):
            async with vez:
                c = await abre()
                q = await c.new_page()
                for nome, t in ((rot, {"tps": ss, "tp": ss[0], "n_sel": len(ss)}),) + (((rot + " -> simples depois", {"tp": ss[-1], "n_sel": 2, "pick": ""}),) if e_simples else ()):
                    ini = time.time()
                    try:
                        ok, msg, odd, _ = await A._thunderpick(q, t, 20.0, False, 1.01)
                    except Exception as e:
                        ok, msg = False, f"exceção {type(e).__name__}: {str(e)[:200]}"
                    print(f"{'MONTOU' if ok else 'não'} | {nome} | {time.time() - ini:.0f}s | {msg}", flush=True)
                await c.close()
        await asyncio.gather(*(um(r, ss, r == "v+v") for r, ss in fila))
        await b.close()
    os._exit(0)
asyncio.run(main())
