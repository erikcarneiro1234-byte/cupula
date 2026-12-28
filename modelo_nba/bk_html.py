"""28/12 (dono: "nosso bot de nba ta ligado? nao pegou nenhuma bet"): a Betako passou a dar 403 para leitura simples
(Cloudflare) e o modelo ficou sem as linhas dela. Lê a página pelo Chrome da Betako que o robô já usa (robo-bknav,
porta 9223, pelo proxy do dono — autorizado pelo diretor da casa): abre 1 aba, pega o HTML e FECHA a aba.
Uso (com o Python do robô, que tem o Playwright): bk_html.py URL  -> HTML na saída; erro = código 2."""
import sys
from playwright.sync_api import sync_playwright

url = sys.argv[1]
with sync_playwright() as pw:
    nav = pw.chromium.connect_over_cdp("http://127.0.0.1:9223", timeout=15000)
    ctx = nav.contexts[0]
    g = ctx.new_page()
    try:
        g.goto(url, wait_until="domcontentloaded", timeout=40000)
        for _ in range(20):   # a tela "Um momento..." do Cloudflare passa sozinha em 2-3 s
            t = g.title()
            if "momento" not in t.lower() and "just a moment" not in t.lower():
                break
            g.wait_for_timeout(1000)
        g.wait_for_timeout(2500)
        h = g.content()
        if "Sorry, you have been blocked" in h or "Attention Required" in g.title():
            sys.exit(2)
        sys.stdout.write(h)
    finally:
        g.close()
