# lê o login do AutoTracker do navegador da tela do servidor (conta principal) e imprime o token
import asyncio, shutil, os, sys, json, base64, time
from playwright.async_api import async_playwright
SRC = "/opt/robo/perfil_navegador"
import tempfile
os.makedirs("/tmp/s", exist_ok=True)
DST = tempfile.mkdtemp(prefix="at_cp_", dir="/tmp/s")   # 24/12: pasta própria por vez (a fixa ficou do root e travava)
async def main():
    try:   # 25/12: o robô entra de novo sozinho (at_login.py) e deixa o token aqui
        import at_login
        t = at_login.ARQ_NOVO.read_text().strip()
        if at_login.exp(t) > time.time() + 3600:
            print(t); return
    except Exception:
        pass
    os.makedirs(DST + "/Default", exist_ok=True)
    shutil.copytree(SRC + "/Default/Local Storage", DST + "/Default/Local Storage", ignore=shutil.ignore_patterns("LOCK"))
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(DST, headless=True)
        pg = await ctx.new_page()
        await pg.goto("https://www.autotracker.app.br/", wait_until="domcontentloaded")
        t = await pg.evaluate("()=>(localStorage.jwt_token||localStorage.auth_token||'').replace(/^\"|\"$/g,'')")
        await ctx.close()
    shutil.rmtree(DST, ignore_errors=True)
    if t.count(".") == 2:
        pl = t.split(".")[1]; pl += "=" * (-len(pl) % 4)
        exp = json.loads(base64.urlsafe_b64decode(pl)).get("exp", 0)
        if exp > time.time():
            print(t); return
    sys.exit(1)
asyncio.run(main())
