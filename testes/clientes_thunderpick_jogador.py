"""30/12 (Bika): linha de jogador da Thunderpick numa lista que só desenha o que está na tela. Página de mentira, não abre casa nenhuma.
Uso: python testes/clientes_thunderpick_jogador.py [chromium]"""
import ast
import asyncio
import re
import sys
from pathlib import Path

FONTE = (Path(__file__).resolve().parent.parent / "clientes" / "apostador.py").read_text(encoding="utf-8")
arv = ast.parse(FONTE)
arv.body = [n for n in arv.body if getattr(n, "name", None) in ("_tp_abrir", "_tp_mostrar")]
ns = {"re": re}
exec(compile(arv, "apostador", "exec"), ns)

# mesma estrutura da página real (medida em 30/12): abas "<grupo>-tab", quadros "market-<ids>" só os visíveis, lista alta
HTML = """<body style="margin:0"><div id=abas></div><div id=l style="position:relative"></div><script>
const M=%s, TABS=%s, FECH=%s; let g=TABS[0], A=300; window.cliques=[];
for(const t of TABS){const d=document.createElement('div');d.dataset.testid=t+'-tab';d.innerText=t;d.onclick=()=>{g=t;cliques.push(t);des()};abas.append(d)}
const ab=new Set();
function des(){const L=M.filter(m=>g=='all'||g=='532'&&m.g.includes(532)||m.g.includes(+g));l.style.height=L.length*A+'px';l.innerHTML='';
 L.forEach((m,i)=>{const y=i*A; if(y+A<scrollY||y>scrollY+innerHeight)return; const f=FECH&&!ab.has(m.id);
 const q=document.createElement('div');q.dataset.testid='market-9'+m.id+','+m.id;q.dataset.state=f?'closed':'open';q.style='position:absolute;top:'+y+'px;height:'+A+'px';
 q.innerHTML='<div aria-controls=x>'+m.n+'</div>'+(f?'':'<button class=odds-button data-testid="selection-'+m.id+'0">o</button>');
 q.firstChild.onclick=()=>{ab.has(m.id)?ab.delete(m.id):ab.add(m.id);des()};l.append(q)})}
addEventListener('scroll',des);des()</script>"""


async def caso(b, nome, quer, abas, fechado=False, alvo=170, aba=None):
    import json
    ms = [{"id": 1, "n": "Winner", "g": [532]}] + [{"id": 100 + i, "n": f"J{i}", "g": [521, 51 if i % 2 == 0 else 347]} for i in range(90)]
    pg = await b.new_page(viewport={"width": 1280, "height": 800})
    await pg.set_content(HTML % (json.dumps(ms), json.dumps(abas), json.dumps(fechado)))
    api = [{"id": m["id"], "name": m["n"], "groupIds": m["g"]} for m in ms]
    bt = pg.locator(f'button.odds-button[data-testid="selection-{alvo}0"]')
    antes = await bt.count()
    ok = await ns["_tp_abrir"](pg, api, next((m for m in api if m["id"] == alvo), {"id": alvo, "name": "?", "groupIds": [51]}), bt)
    cl = await pg.evaluate("cliques")
    certo = antes == 0 and ok is quer and (await bt.count() == 1) is quer and (aba is None or cl == [aba])
    print("ok  " if certo else "ERRO", nome, "->", ok, "abas:", cl, flush=True)
    await pg.close()
    return certo


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        T = ["532", "521", "51", "347", "all"]
        rs = [await caso(b, "vai direto na aba menor (rebotes)", True, T, aba="51"),
              await caso(b, "sem a aba de rebotes: usa a geral de jogadores", True, ["532", "521", "all"], aba="521"),
              await caso(b, "só a aba All", True, ["532", "all"], aba="all"),
              await caso(b, "último da lista", True, T, alvo=188, aba="51"),
              await caso(b, "quadros recolhidos: abre o certo", True, T, fechado=True, aba="51"),
              await caso(b, "a linha não está na página: desiste", False, T, alvo=999)]
        await b.close()
    print(f"{sum(rs)} de {len(rs)}")
    sys.exit(0 if all(rs) else 1)

asyncio.run(main())
