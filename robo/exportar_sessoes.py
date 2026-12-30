# 22/12: exporta os logins (cookies + localStorage) de cada perfil do robô para levar ao servidor
import asyncio, json, sys
from pathlib import Path
from playwright.async_api import async_playwright
PASTA = Path(__file__).parent
SAIDA = Path(sys.argv[1])
SITES = ["https://99play.io/sports", "https://velvetspin.fun/sports", "https://velvetspin.io/sports", "https://betou.fun/sports",
         "https://betarobet.com/sports", "https://trunfopt.com/sports", "https://br365.io/sports", "https://futamina.com/",
         "https://ivi-betwins.com/pt", "https://www.autotracker.app.br/"]
CONTAS = ["principal", "bianca", "debora", "pedro", "rafael", "viviane"]
async def main():
    SAIDA.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        for n in CONTAS:
            perfil = PASTA / "perfil_navegador" if n == "principal" else PASTA / "perfis" / n
            if not perfil.exists():
                continue
            ctx = await p.chromium.launch_persistent_context(str(perfil), channel="chrome", headless=True)
            pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
            ls = {}
            for u in SITES:
                try:
                    await pg.goto(u, wait_until="domcontentloaded", timeout=30000)
                    await pg.wait_for_timeout(1500)
                    ls[u] = await pg.evaluate("()=>Object.fromEntries(Object.keys(localStorage).map(k=>[k,localStorage[k]]))")
                except Exception as e:
                    print(n, u, "erro", str(e)[:60])
            st = await ctx.storage_state()
            st["ls"] = ls
            (SAIDA / f"{n}.json").write_text(json.dumps(st), encoding="utf-8")
            print(n, len(st["cookies"]), "cookies,", len(st["ls"]), "sites")
            await ctx.close()
asyncio.run(main())
