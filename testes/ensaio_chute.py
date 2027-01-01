"""31/12: ENSAIO da Chute da Sorte na casa de verdade, navegador vazio, sem conta e sem apostar (real=False; clicou() derruba tudo).
1) lê todos os posts guardados da casa e diz quais o robô não entende; 2) monta o bilhete das tips que ainda valem;
3) monta bilhetes de seleções tiradas da própria página de jogos que ainda não começaram.
Uso: CLIENTES_PASTA=/tmp/s/ensaio nice -n 15 /opt/venv/bin/python ensaio_chute.py /tmp/s/chute/novo 106114 106060 105181"""
import asyncio, json, os, re, sys, time
from pathlib import Path
if not os.environ.get("CLIENTES_PASTA", "").startswith("/tmp/"):
    sys.exit("CLIENTES_PASTA precisa ser uma pasta em /tmp")
sys.path[:0] = [sys.argv[1], "/opt/clientes"]
import apostador as A   # noqa: E402
import chute as C       # noqa: E402
from playwright.async_api import async_playwright


def _nunca():
    print("ENSAIO: o código tentou clicar em apostar — parei tudo", flush=True)
    os._exit(9)
A.clicou = _nunca


def leitura():
    posts = json.loads(Path("/opt/cupula/peixe_posts.json").read_text(encoding="utf-8"))
    n, tips = {"lida": 0, "sem link": 0, "não lida": 0}, []
    for p in sorted(posts.values(), key=lambda p: str(p.get("data")), reverse=True):
        x = p.get("texto") or ""
        if not re.search(C.CASA_RE, x, re.I) or not re.search(r"🏠", x):
            continue
        cs, esp = A.candidatos(x)
        t = next((t for c, t in cs if c == "chutedasorte"), None)
        k = "lida" if t else "sem link" if esp else "não lida"
        n[k] += 1
        if t:
            tips.append(t)
        elif k == "não lida" and re.search(r"🏠\s*" + C.CASA_RE, x, re.I):
            print("NÃO LIDA:", str(p.get("data"))[:16], re.findall(r"(?:🆚|📌)[^\n]*", x)[:3], [C.selecao(C.chave(u)) for u in re.findall(r"https?://\S+", x) if C.chave(u)][:1])
    print("LEITURA", n, flush=True)
    return tips


async def main():
    tips = leitura()
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, locale="pt-BR")
        pg = await ctx.new_page()

        async def um(t, rot):
            ini = time.time()
            try:
                ok, msg, odd, _ = await C.apostar(pg, dict(t, odd=None, justa=1.01), 20.0, False, 1.01, A)
            except Exception as e:
                ok, msg = False, f"exceção {type(e).__name__}: {str(e)[:200]}"
            print(f"{'MONTOU' if ok else 'não'} | {rot} | {t.get('pick')} | {time.time() - ini:.0f}s | {msg}", flush=True)
        tips.sort(key=lambda t: not t.get("chs"))   # 01/01: múltiplas primeiro
        for t in tips[:12]:
            await um(t, "tip " + str(t.get("jogo"))[:40])
        for j in sys.argv[2:]:
            async with pg.expect_response(lambda r: r.url.split("?")[0].endswith(f"/api/matches/{j}"), timeout=45000) as e:
                await pg.goto(f"{C.BASE}/matches/{j}?aba=todos", wait_until="domcontentloaded", timeout=60000)
            ms = list(C.mercados(await (await e.value).json()))
            vistos = set()
            for m in ms:
                for x in m["selections"][-2:]:   # as últimas linhas: costumam ficar atrás do "Mostrar todos"
                    c = x.get("canonical") or {}
                    k = c.get("market") or ("jogador" if "(" in m["name"] and x.get("line") is not None and "tempo" not in m["name"] else "")
                    if (k, m["name"] if c else "") in vistos or k not in ("total_goals", "ht_total_goals", "1x2", "handicap", "asian_handicap", "total_points", "winner", "jogador"):
                        continue
                    vistos.add((k, m["name"] if c else ""))
                    ln = x.get("line")
                    s = {"e": j, "tipo": "c" if c else "n", "merc": c.get("market") or m["name"], "lado": c.get("outcome") or x["name"], "linha": None if ln is None else float(ln), "odd": x.get("price")}
                    await um({"ch": s, "pick": f"{m['name']} / {x['name']} {ln if ln is not None else ''}", "jogo": j}, f"jogo {j}")
        await b.close()
    os._exit(0)
asyncio.run(main())
