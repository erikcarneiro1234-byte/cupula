"""02/01 (Soler, CocoBet com o proxy lento): a página em branco contava como bilhete vazio e a aposta anterior ficava no bilhete. Casa de mentira
(o bilhete guardado na página, como na casa). Não abre casa nenhuma. Uso: python testes/clientes_bilhete_antigo.py [chromium]"""
import ast, asyncio, contextvars, importlib.util, json, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
def modulo():
    sp = importlib.util.spec_from_file_location("cocobet", RAIZ / "robo/casas/cocobet.py")
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m
CB0 = modulo()
arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
arv.body = [x for x in arv.body if getattr(x, "name", "") in ("_mystake", "_fecha_promo", "_sem_promo", "_so_a_tip", "_ve_bilhete", "_ate", "_ler_ate") or getattr(getattr(x, "targets", [None])[0], "id", "") in ("JS_PROMO", "JS_FECHAR", "BIL_ANT", "_JOGOS_BIL")]
ns = {"asyncio": asyncio, "NAV": {}, "CLIQUE": contextvars.ContextVar("c", default=None), "re": re, "CB": CB0, "Path": Path, "importlib": importlib}
exec(compile(arv, "apostador", "exec"), ns)
CB, MS = ns["_sem_promo"](modulo()), ns["_sem_promo"](ns["_mystake"]())

# ATRASO = ms em branco; VOLTA = ms até o bilhete guardado reaparecer; TEIMA = a casa ignora o link e mostra sempre o antigo
HTML = """<body style="margin:0"><div id=topo></div><div id=b style="position:absolute;left:1000px;width:300px"></div><script>
const N={11:'Gaza - Hapoel',12:'London Lions - Leeds',21:'Usti - Brno',22:'Fribourg - Basel'};
const le=()=>JSON.parse(localStorage.s||'[]');
function pinta(l){b.innerHTML='<div>Minhas Apostas</div>'+(l.length?l.map((g,i)=>`<div>${i+1}</div><div>${N[g]}</div>`).join('')+'<div>Probabilidades Totais</div><div>'+(l.includes('11')?'3.29':'3.06')+'</div><button>Fazer Aposta</button><div id=lim>Limpar Boletim</div>':'<div>Nenhuma aposta selecionada</div>');
if(window.lim)lim.onclick=()=>{localStorage.s='[]';pinta([])}}
setTimeout(()=>{topo.innerText='R$ 764.86';if(VOLTA)pinta([]);setTimeout(()=>{pinta(TEIMA?['11','12']:le());
const q=new URLSearchParams(location.search).get('selectedOdds');
if(q)setTimeout(()=>{const g=location.pathname.split('/').pop(),s=le();if(!s.includes(g))s.push(g);localStorage.s=JSON.stringify(s);pinta(TEIMA?['11','12']:s)},ATRASO>5000?2500:400)},VOLTA)},ATRASO)</script>"""
TIP = [("21", "1"), ("22", "2")]


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))

        async def caso(nome, M, quer, atraso, volta=0, teima=False, sels=TIP, guardado='["11","12"]'):
            ctx = await b.new_context(viewport={"width": 1500, "height": 900})
            h = HTML.replace("ATRASO", str(atraso)).replace("VOLTA", str(volta)).replace("TEIMA", str(teima).lower())
            if M is MS:   # os nomes da MyStake (foto de 02/01 12:10)
                for x, y in (("Nenhuma aposta selecionada", "Nenhuma cota selecionada"), ("Probabilidades Totais", "Total de cotas"), ("Fazer Aposta", "Apostar"), ("Limpar Boletim", "Limpar Betslip")):
                    h = h.replace(x, y)
            await ctx.route("**/*", lambda r: r.fulfill(body=h, content_type="text/html; charset=utf-8"))
            pg = await ctx.new_page()
            await pg.goto("https://cocobet.win/br/x")
            await pg.evaluate("s=>{localStorage.s=s}", guardado)
            ns["NAV"][nome] = {"page": pg}
            if teima:
                ns["BIL_ANT"][nome] = ({"11", "12"}, ["Gaza - Hapoel", "London Lions - Leeds"])
            r = await M.montar(pg, sels)
            certo = quer(r)
            print("ok  " if certo else "ERRO", nome, "->", r[0], repr(r[1])[:110], r[2], flush=True)
            await ctx.close()
            return certo
        bom = lambda r: r[0] and r[2] == 3.06 and "Usti" in r[1] and "Gaza" not in r[1]
        rs = await asyncio.gather(
            caso("como era: página lenta aposta no bilhete anterior (o defeito)", CB0, lambda r: r[0] and r[2] == 3.29 and "Gaza" in r[1], 6000),
            caso("página lenta: espera, limpa e monta a tip certa", CB, bom, 6000),
            caso("página rápida com bilhete antigo", CB, bom, 200),
            caso("bilhete antigo volta depois de aparecer vazio", CB, bom, 200, volta=6000),
            caso("bilhete já vazio", CB, bom, 200, guardado="[]"),
            caso("MyStake com o bilhete vazio (Bika, 12:10)", MS, bom, 200, guardado="[]"),
            caso("MyStake lenta com bilhete antigo", MS, bom, 6000),
            caso("MyStake nunca abre: não aposta", MS, lambda r: r[0] is False and "não carregou" in r[1], 10 ** 7),
            caso("página nunca abre: não aposta", CB, lambda r: r[0] is False and "não carregou" in r[1], 10 ** 7),
            caso("a casa teima no bilhete anterior: não aposta", CB, lambda r: r[0] is False and "aposta anterior" in r[1], 200, teima=True))
        await b.close()
        sys.exit(not all(rs))
asyncio.run(main())
