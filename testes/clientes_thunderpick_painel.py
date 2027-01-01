"""31/12 (Bika, Garland rebotes: 3 vezes "0 seleções"): painel do bilhete da Thunderpick fechado. Página de mentira com o comportamento medido
na casa em 31/12 (bilhete guardado em thp.betSlip; clicar de novo na odd TIRA a seleção; painel fechado = nada na tela). Não abre casa nenhuma.
Uso: python testes/clientes_thunderpick_painel.py [chromium]"""
import ast, asyncio, datetime, json, re, sys, time, types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
from casas import cocobet as CB   # noqa: E402

arv = ast.parse((RAIZ / "clientes" / "apostador.py").read_text(encoding="utf-8"))
arv.body = [n for n in arv.body if getattr(n, "name", None) in {"_thunderpick", "_odd_ok", "_recusa"} or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "ODD_ACIMA")
            or str(getattr(n, "name", "")).startswith("_tp_")]
HTML = """<button class=odds-button data-testid="selection-9" onclick="cl(9)">1.5</button>
<button data-testid="bet-slipTab-vertical" onclick="if(!TRAVA){aberto=true;des()}">bilhete</button><div id=p></div><script>
let aberto=%(aberto)s, TRAVA=%(trava)s, surdo=%(surdo)s, LENTO=%(lento)s, pronto=!LENTO; window.feitas=[]; const K='thp.betSlip';
if(!sessionStorage.x){sessionStorage.x=1;localStorage[K]=JSON.stringify({ids:%(antes)s})}
const ids=()=>JSON.parse(localStorage[K]).ids, poe=a=>{localStorage[K]=JSON.stringify({ids:a});des()};
function cl(i){if(surdo-->0)return;const a=ids();poe(a.includes(i)?a.filter(x=>x!=i):[...a,i])}
function des(){if(!pronto&&aberto&&ids().length){p.innerHTML='<i>cinza</i><div data-testid="bet-slip-summary">0.00 BRL</div><button data-testid="bet-slip-submit-button">Place bet</button>';setTimeout(()=>{pronto=1;des()},LENTO);return}p.innerHTML=!aberto?'':ids().map(i=>`<div data-testid="selection-${i}">Under 1.5 <span data-testid="selection-odds-${i}">1.80</span><i data-testid="currency-icon-BRL">.</i>
<button data-testid="delete-button-${i}" onclick="cl(${i})">x</button><input data-testid="amount-input" oninput="t.innerText=(+this.value||0).toFixed(2)"></div>`).join('')
+'<div data-testid="bet-slip-summary">Total <span id=t>0.00</span> BRL<p data-testid="bet-slip-summary-message" id=m></p></div><button data-testid="bet-slip-submit-button" onclick="feitas.push([ids(),+document.querySelector(`input`).value]);m.innerText=`Bet placed`">Place bet</button>'}
des()</script>"""


async def caso(b, nome, quer_ok, quer, feitas, **k):
    d = dict(aberto="false", trava="false", surdo=0, lento=0, antes="[]") | k
    ctx = await b.new_context()
    pg = await ctx.new_page()

    async def rota(r):
        if "/api/markets/" in r.request.url:
            return await r.fulfill(json={"data": [{"name": "H", "status": 1, "selections": [{"id": 9, "status": 1, "odds": 1.8, "name": "Under", "total": "1.5"}]}]})
        await r.fulfill(content_type="text/html", body=HTML % d)
    await pg.route("**/*", rota)
    ns = {"TP_OUVE": {}, "TP_CONFLITO": '[data-testid="bet-slip-summary-conflict"]', "time": time, "datetime": datetime, "clicou": lambda: None, "nao_entrou": lambda: None, "re": re, "json": json, "asyncio": asyncio, "CB": CB, "ODD_MIN": 1.6, "TP": "https://thunderpick.io.test",
          "_r": lambda v: f"R$ {v:.2f}", "_brl_por": lambda m: 1.0,
          "P": types.SimpleNamespace(_odd_txt=lambda s: float(m.group()) if (m := re.search(r"\d+\.\d+", s or "")) else None)}
    exec(compile(arv, "apostador", "exec"), ns)
    t = {"tp": {"e": "1", "m": "H", "s": "Under", "b": "1.5"}, "odd": 1.8, "n_sel": 1, "jogo": "A x B"}
    ok, msg, _, _ = await ns["_thunderpick"](pg, t, 54.0, True, 1.764)
    f = await pg.evaluate("window.feitas")
    certo = ok is quer_ok and quer in msg and f == feitas
    print("ok  " if certo else "ERRO", nome, "->", ok, msg[:130], "| apostas:", f, flush=True)
    await ctx.close()
    return certo


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        rs = await asyncio.gather(
            caso(b, "painel fechado: abre e aposta uma vez", True, "✅", [[[9], 54]]),
            caso(b, "sobrou a mesma seleção com o painel fechado: limpa e aposta uma vez", True, "✅", [[[9], 54]], antes="[9]"),
            caso(b, "sobrou OUTRA seleção com o painel fechado: limpa antes", True, "✅", [[[9], 54]], antes="[7]"),
            caso(b, "sobraram duas", True, "✅", [[[9], 54]], antes="[7,8]", aberto="true"),
            caso(b, "o primeiro clique não pegou: clica de novo", True, "✅", [[[9], 54]], surdo=1),
            caso(b, "painel não abre de jeito nenhum: não aposta e diz a verdade", False, "não consegui conferir na tela — limpei", [], trava="true"),
            caso(b, "painel não abre e tem seleção velha: apaga recarregando e não aposta às cegas", False, "— limpei", [], trava="true", antes="[7]"),
            caso(b, "cartão fica cinza uns 6 s (Bika 18:16): espera e aposta uma vez", True, "✅", [[[9], 54]], aberto="true", lento=6000),
            caso(b, "clique nunca pega: 0 de verdade", False, "ficou com 0 seleções", [], surdo=9))
        await b.close()
    print(f"{sum(rs)} de {len(rs)}")
    sys.exit(0 if all(rs) else 1)

asyncio.run(main())
