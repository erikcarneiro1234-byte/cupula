import asyncio, json, sys
from pathlib import Path
from playwright.async_api import async_playwright
SESS = Path(sys.argv[1])
async def main():
    async with async_playwright() as p:
        for f in sorted(SESS.glob("*.json")):
            n = f.stem
            perfil = Path("/opt/robo/perfil_navegador") if n == "principal" else Path("/opt/robo/perfis") / n
            perfil.mkdir(parents=True, exist_ok=True)
            st = json.loads(f.read_text(encoding="utf-8"))
            ctx = await p.chromium.launch_persistent_context(str(perfil), headless=True)
            await ctx.add_cookies(st["cookies"])
            pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
            for u, kv in st.get("ls", {}).items():
                if u.startswith("https://www.autotracker"):
                    continue   # o AutoTracker do servidor já foi logado pelo dono
                try:
                    await pg.goto(u, wait_until="domcontentloaded", timeout=30000)
                    await pg.evaluate("kv=>{for(const k in kv) localStorage.setItem(k, kv[k])}", kv)
                except Exception as e:
                    print(n, u, "erro", str(e)[:60])
            await ctx.close()
            print(n, "ok")
asyncio.run(main())
