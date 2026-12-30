"""Captura a estrutura de uma página de casa (inclusive partes que o Ctrl+S não salva).
NÃO salva valores de campos (senha, e-mail etc.).

Uso (com o bot FECHADO):
    python capturar.py "https://endereco-do-jogo"
"""
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

PASTA = Path(__file__).parent

JS = r"""
() => {
  const KEEP = ['class','id','title','aria-label','role','type','placeholder','href','name'];
  const SKIP = ['script','style','svg','noscript','link','meta','img','path','iframe'];
  function attrs(n){
    let a='';
    for (const at of n.attributes){
      if (KEEP.includes(at.name) || at.name.startsWith('data-')){
        if (at.name === 'value') continue;
        a += ` ${at.name}="${String(at.value).slice(0,200).replace(/"/g,'&quot;')}"`;
      }
    }
    return a;
  }
  function ser(n){
    if (n.nodeType === 3) return n.textContent.replace(/</g,'&lt;');
    if (n.nodeType !== 1) return '';
    const t = n.tagName.toLowerCase();
    if (SKIP.includes(t)) return t==='iframe' ? `<iframe src="${n.src}"></iframe>` : '';
    let inner = '';
    if (n.shadowRoot) inner += '<shadow-root>' + [...n.shadowRoot.childNodes].map(ser).join('') + '</shadow-root>';
    inner += [...n.childNodes].map(ser).join('');
    return `<${t}${attrs(n)}>${inner}</${t}>`;
  }
  return ser(document.body);
}
"""


async def capturar(page, rotulo):
    partes = []
    for i, frame in enumerate(page.frames):
        try:
            html = await frame.evaluate(JS)
            partes.append(f"\n<!-- ===== FRAME {i}: {frame.url[:150]} ===== -->\n{html}")
        except Exception as e:
            partes.append(f"\n<!-- FRAME {i} erro: {e} -->")
    nome = PASTA / f"captura_{rotulo}_{datetime.now():%H%M%S}.html"
    nome.write_text("".join(partes), encoding="utf-8")
    print(f"Salvo: {nome.name}")


async def main(url):
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(PASTA / "perfil_navegador"), channel="chrome", headless=False,
            viewport={"width": 1400, "height": 900}, locale="pt-BR")
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(url)
        print("Esperando a página carregar (15 s)...")
        await page.wait_for_timeout(15000)
        await capturar(page, "1_pagina")
        input("\nAgora CLIQUE numa super odd para ela ir ao bilhete (NÃO aposte) e aperte Enter aqui...")
        await page.wait_for_timeout(1500)
        await capturar(page, "2_bilhete")
        await ctx.close()
        print("\nPronto. Mande os dois arquivos captura_... para o Claude.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Uso: python capturar.py "https://endereco-do-jogo"')
    else:
        asyncio.run(main(sys.argv[1]))
