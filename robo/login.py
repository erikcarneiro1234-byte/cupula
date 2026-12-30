import os
"""Abre o navegador de UMA conta para você entrar nas casas dela.

Rodar (com o bot FECHADO):
    python login.py                 -> conta "principal"
    python login.py cliente_ana     -> conta "cliente_ana" (tem que estar em CONTAS no config.py)
Faça login em cada aba e depois FECHE a janela do navegador.
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

import config
from parser_msg import norm

PASTA = Path(__file__).parent


async def main(nome):
    contas = getattr(config, "CONTAS", None) or [{"nome": "principal", "casas": "todas"}]
    conta = next((c for c in contas if c["nome"] == nome), None)
    if not conta:
        print(f'A conta "{nome}" não está em CONTAS no config.py. Contas: {[c["nome"] for c in contas]}')
        return
    perfil = PASTA / "perfil_navegador" if nome == "principal" else PASTA / "perfis" / nome
    perfil.mkdir(parents=True, exist_ok=True)
    casas = conta.get("casas", "todas")
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(perfil), channel=("chrome" if os.name == "nt" else None), headless=False, viewport={"width": 1920, "height": 1080}, locale="pt-BR",
            # 21/12: o bot abre o perfil FORA da tela e o Chrome guarda a posição; aqui a janela volta para o meio da tela
            args=["--window-position=40,40", "--window-size=1500,900"])
        if sys.argv[1:] in (["principal"], []):   # 21/12: casas do AutoTracker EV+ (só a conta principal)
            for u in ("https://futamina.com/", "https://ivi-betwins.com/pt", "https://www.autotracker.app.br/oportunidades"):
                asyncio.ensure_future((await ctx.new_page()).goto(u, wait_until="domcontentloaded", timeout=60000))
        for casa, c in config.CASAS.items():
            if casas != "todas" and casa not in [norm(x).replace(" ", "") for x in casas]:
                continue
            pg = await ctx.new_page()
            try:
                await pg.goto(c["url_base"])
            except Exception as e:
                print(f"não consegui abrir {casa}: {e}")
        print(f'Conta "{nome}": entre em cada aba com o login DESSA conta. Quando terminar, FECHE a janela.')
        await ctx.wait_for_event("close", timeout=0)


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "principal"))
