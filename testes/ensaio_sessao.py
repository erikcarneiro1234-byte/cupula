"""Abre cada casa num navegador vazio (sem conta de ninguém, sem clicar em nada) e diz o que a conferência de sessão vê.
O esperado é "deslogada" em todas; "?" = essa casa não vai avisar (a página não mostrou o botão Entrar no topo, ou pediu verificação).
Rodar no servidor dos clientes: PYTHONPATH=/opt/clientes /opt/robo/venv/bin/python ensaio_sessao.py [casa ...]"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "clientes"))
import sessao as SE   # noqa: E402


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for casa in sys.argv[1:] or SE.URL:
            ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, locale="pt-BR")
            page = await ctx.new_page()
            try:
                r = await SE._olhar(page, SE.URL[casa])
                d = await page.evaluate(SE.JS)
                print(casa, "->", r, "| botões:", d["botoes"][:8], flush=True)
            except Exception as e:
                print(casa, "-> não abriu:", str(e)[:80], flush=True)
            await ctx.close()
        await b.close()

if __name__ == "__main__":
    asyncio.run(main())
