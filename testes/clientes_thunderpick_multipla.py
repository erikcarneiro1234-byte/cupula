"""01/01/2027 (Bika e Victor: 3 duplas perdidas num dia): múltipla na Thunderpick. Leitura com os links de verdade das tips 6508, 6530 e 6499, e uma
página de mentira com o que foi medido no site em 01/01 (sem conta): 2 seleções ficam em "Single" (um valor para CADA) até clicar em Combo; recarregar
volta para Single; em Combo o valor fica no resumo; duas do mesmo jogo = aviso. Não abre casa nenhuma.
Uso: python testes/clientes_thunderpick_multipla.py [chromium]"""
import ast, asyncio, datetime, json, re, sys, time, types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
from casas import cocobet as CB   # noqa: E402

arv = ast.parse((RAIZ / "clientes" / "apostador.py").read_text(encoding="utf-8"))
arv.body = [n for n in arv.body if getattr(n, "name", None) in {"_thunderpick", "_odd_ok", "_recusa", "_ler_tp"} or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "ODD_ACIMA")
            or str(getattr(n, "name", "")).startswith("_tp_")]
fonte = lambda arq, nome: next(ast.unparse(n) for n in ast.parse((RAIZ / "robo" / arq).read_text(encoding="utf-8")).body if getattr(n, "name", None) == nome)
CPns = {"re": re}
for n in ("_num", "_unid_canal", "unidades"):
    exec(fonte("coco_ponte.py", n), CPns)
CP = types.SimpleNamespace(**{k: CPns[k] for k in ("_num", "unidades")})
OPns = {"re": re, "CP": CP, "CASA_RE": "", "_link_1win": None}
exec(fonte("onewin_ponte.py", "ler"), OPns)


def novo():
    cliques = []
    ns = {"TP_OUVE": {}, "TP_CONFLITO": '[data-testid="bet-slip-summary-conflict"]', "time": time, "datetime": datetime, "clicou": lambda: cliques.append(1), "nao_entrou": lambda: None,
          "re": re, "json": json, "asyncio": asyncio, "CB": CB, "CP": CP, "OP": types.SimpleNamespace(ler=OPns["ler"]), "ODD_MIN": 1.6, "TP": "https://thunderpick.io.test",
          "_r": lambda v: f"R$ {v:.2f}", "_brl_por": lambda m: 1.0,
          "P": types.SimpleNamespace(_odd_txt=lambda s: float(m.group()) if (m := re.search(r"\d+\.\d+", s or "")) else None)}
    exec(compile(arv, "apostador", "exec"), ns)
    return ns


L = "https://go.thunder.partners/visit/?bta=38317&amp;brand=thunderpick&amp;landingPage=https%3A%2F%2Fthunderpick.io%2Fmatch%2F{}%3Fpeixe%3Dh.{}"
L6530 = L.format(3269415, "W3siZSI6IjMyNjk0MTUiLCJtIjoiTWF0Y2ggV2lubmVyIiwicyI6IldlbGxpbmd0b24gQmxhemUgVyIsIm8iOjEuNDZ9LHsiZSI6IjMyNzI2NDQiLCJtIjoiTWF0Y2ggV2lubmVyIGluYy4gb3ZlcnRpbWUiLCJzIjoiRmVuZXJiYWhjZSIsIm8iOjEuMzF9XQ")
L6508 = L.format(3276361, "W3siZSI6IjMyNzYzNjEiLCJtIjoiVG90YWwgR29hbHMgLSAxc3QgSGFsZiIsImIiOiIyLjAiLCJzIjoiVW5kZXIiLCJvIjoxLjQ3fSx7ImUiOiIzMjc1MTI4IiwibSI6Ik1hdGNoIFdpbm5lciBpbmMuIG92ZXJ0aW1lIiwicyI6IkFsLUZhcm9vcSIsIm8iOjEuMjZ9XQ")
L6499 = L.format(3267319, "W3siZSI6IjMyNjczMTkiLCJtIjoiTWF0Y2ggV2lubmVyIGluYy4gb3ZlcnRpbWUiLCJzIjoiSmlhb3p1byBDdWx0dXJlIGFuZCBUb3VyaXNtIiwibyI6MS4zNH0seyJlIjoiMzI3MTEyNCIsIm0iOiJNYXRjaCBXaW5uZXIgaW5jLiBvdmVydGltZSIsInMiOiJTaGFuZ2hhaSBCbGFja2JpcmQiLCJvIjoxLjE5fV0")


def link(*pernas):
    import base64
    return L.format(pernas[0]["e"], base64.urlsafe_b64encode(json.dumps(list(pernas)).encode()).decode().rstrip("="))


SH = {"e": "1", "m": "Game Handicap", "b": "-5.5", "s": "Alexander Shevchenko", "o": 1.33}   # no link, "b" é a linha do mandante (Shelton)
FE = {"e": "2", "m": "Match Winner inc. overtime", "s": "Fenerbahce", "o": 1.31}


def post(jogo, pick, lk, odd="1.91"):
    return f"🏠 Thunderpick\n🆚 {jogo}\n📌 {pick}\n🏷 {odd}\n🛑 1,30%\n💰 US$2,29 (R$13,00)\n\n{lk}\n\nOdd justa: 1.647\n"


def leitura():
    ler, rs = novo()["_ler_tp"], []
    J = "Ben Shelton x Alexander Shevchenko / Fenerbahce x Galatasaray"
    PK = "Alexander Shevchenko (+5,5) / Fenerbahce - Handicap de games / Vencedor (sem empate) (c/ prorrog.)"
    resumo = lambda t: t and ([(s["e"], s["s"], s.get("b"), s["hc"]) for s in t["tps"]] if t.get("tps") else "simples")
    for nome, tx, quer in (
            ("6530 (críquete + basquete)", post("Wellington Blaze (F) x Otago Sparks (F) / Fenerbahce x Galatasaray", "Wellington Blaze (F) / Fenerbahce - Vencedor (sem empate) / Vencedor (sem empate) (c/ prorrog.)", L6530),
             [("3269415", "Wellington Blaze W", None, None), ("3272644", "Fenerbahce", None, None)]),
            ("6508 (total 1º tempo + vencedor)", post("Sagaing United x Yangon United / Al Farouq x Al Khewaildia", "Menos de 2 / Al Farouq - Total de gols do jogo - 1º tempo / Vencedor (sem empate) (c/ prorrog.)", L6508),
             [("3276361", "Under", "2.0", None), ("3275128", "Al-Farooq", None, None)]),
            ("6499 (um mercado escrito só)", post("Jiaozuo Culture and Tourism x Zhangjiakou / Shanghai Blackbird x Yantai Baiyan", "Jiaozuo Culture and Tourism / Shanghai Blackbird - Vencedor (sem empate) (c/ prorrog.)", L6499, "1.59"),
             [("3267319", "Jiaozuo Culture and Tourism", None, None), ("3271124", "Shanghai Blackbird", None, None)]),
            ("a do print: handicap vale a linha da tip", post(J, PK, link(SH, FE), "1.74"), [("1", "Alexander Shevchenko", "+5.5", 5.5), ("2", "Fenerbahce", None, None)]),
            ("handicap sem linha no texto: não lê", post(J, PK.replace(" (+5,5)", ""), link(SH, FE)), None),
            ("total diferente do link: não lê", post("A x B / C x D", "Mais de 2,5 / C - Total / Vencedor", link(dict(e="1", m="Total", b="3.5", s="Over", o=1.5), FE)), None),
            ("total sem linha no link: não lê", post("A x B / C x D", "Mais de 2,5 / C - Total / Vencedor", link(dict(e="1", m="Total", s="Over", o=1.5), FE)), None),
            ("duas do mesmo jogo: não lê", post(J, PK, link(SH, dict(FE, e="1"))), None),
            ("link com 2 e texto de 1 jogo: não lê", post("A x B", "A - Vencedor", link(SH, FE)), None),
            ("simples continua igual", post("Fenerbahce x Galatasaray", "Fenerbahce - Vencedor", link(FE)), "simples")):
        v = resumo(ler(tx))
        rs.append(v == quer)
        print("ok  " if rs[-1] else "ERRO", "ler:", nome, "->", v)
    return rs


SITE = """<button class=odds-button data-testid="selection-%(id)s" onclick="cl(%(id)s)">odd</button><div data-testid="bet-slipTab-vertical">bilhete</div><div id=p></div><script>
const C=%(cfg)s, K='thp.betSlip', O=C.odds; let aba='single', v='', erro='', troca=null, n=0;
if(!localStorage[K])localStorage[K]=JSON.stringify({ids:C.antes});
const ids=()=>JSON.parse(localStorage[K]).ids, tot=()=>Math.floor(ids().reduce((a,i)=>a*O[i],1)*100+1e-6)/100;
function poe(a){localStorage[K]=JSON.stringify({ids:a});des()}
function cl(i){const a=ids();poe(a.includes(i)?a.filter(x=>x!=i):[...a,i])}
const din=x=>x.toFixed(2).replace(/\\B(?=(\\d{3})+(?!\\d))/g,',');
function fmt(e){v=e.value;gan()}
function gan(){const g=document.querySelector('[data-testid="bet-slip-total-payout"] div');if(g)g.innerText=din(Math.floor((+v||0)*tot()*100+1e-6)/100)+' BRL'}
function manda(aceita){const f=C.resp[Math.min(n++,C.resp.length-1)];
 if(aba!='combo'){fetch('/feitas',{method:'POST',body:JSON.stringify(['SINGLE',ids(),v])});return}
 if(C.max&&+v>C.max){erro='Please resolve errors to place a bet. max. '+C.max+'.00';des();return}
 fetch('/feitas',{method:'POST',body:JSON.stringify([ids(),+v,tot()])});
 fetch('/api/v2/wagers',{method:'POST',body:JSON.stringify({i:n})}).then(r=>r.json()).then(r=>{if(f==='mudou'){Object.assign(O,C.novas);troca=1;des()}}).catch(()=>{})}
function des(){const a=ids(), cb=aba=='combo';
 const mesmo=cb&&new Set(a.map(i=>C.jogo[i])).size<a.length;
 p.innerHTML=`<div role=tablist><div role=tab data-testid="single-tab" aria-selected="${!cb}" onclick="aba='single';des()">Single</div><div role=tab data-testid="combo-tab" aria-selected="${cb}" onclick="if(C.combo){aba='combo';des()}">Combo</div></div>`
 +a.map(i=>`<div data-testid="selection-${i}">${C.nome[i]} <span data-testid="selection-odds-${i}">${O[i].toFixed(2)}</span><button data-testid="delete-button-${i}" onclick="cl(${i})">x</button>${cb?'':'<input data-testid="amount-input">'}</div>`).join('')
 +`<div data-testid="bet-slip-summary">`+(mesmo?`<div data-testid="bet-slip-summary-conflict">Warning! Only 1 selection allowed per match.</div>`
  :troca?`<div data-testid="bet-slip-summary-conflict">Odds have changed<button onclick="troca=null;des()">Accept new odds</button></div>`
  :`<div data-testid="bet-slip-summary-message">${erro}</div><i data-testid="currency-icon-BRL">R$</i><input data-testid="amount-input" value="${v}" oninput="erro='';fmt(this)"><button>R$50,000.00</button><div><div><span>Total Odds:</span><div>${tot().toFixed(2)}</div></div><div data-testid="bet-slip-total-payout"><span>Payout:</span><div></div></div></div>`)
 +`</div><button data-testid="bet-slip-submit-button" onclick="manda()">${C.fora?'Log in & Bet':'Place bet'}</button>`;gan()}
des()</script>"""


async def caso(b, nome, quer_ok, quer, feitas, real=True, brl=95.0, tip=None, mk=None, valor_feito=None, **k):
    cfg = dict(odds={"91": 1.33, "92": 1.31, "93": 1.2}, nome={"91": "Alexander Shevchenko +5.5", "92": "Fenerbahce", "93": "velha", "7": "outra"}, jogo={"91": 1, "92": 2, "93": 3}, antes=[], combo=True, resp=["ok"], novas={}, max=0, fora=False) | k
    odds, estado, ctx = dict(cfg["odds"]), {"n": 0, "feitas": []}, await b.new_context(viewport={"width": 1920, "height": 1080})
    pg = await ctx.new_page()

    async def rota(r):
        u = r.request.url
        if u.endswith("/feitas"):
            estado["feitas"].append(json.loads(r.request.post_data))
            return await r.fulfill(json={})
        if "/v2/wagers" in u:
            f = cfg["resp"][min(estado["n"], len(cfg["resp"]) - 1)]
            estado["n"] += 1
            if f == "mudou":
                odds.update(cfg["novas"])
                return await r.fulfill(json={"data": {"responses": [{"status": "Error", "errors": [{"errorCode": 3034}]}]}})
            if f == "mudo":
                return await r.abort()
            if isinstance(f, int):
                return await r.fulfill(status=400, json={"errorCode": f})
            return await r.fulfill(json={"data": {"responses": [{"status": "Ok"}]}})
        if "/api/markets/1" in u:
            return await r.fulfill(json={"data": [dict({"id": 11, "name": "Game Handicap", "status": 1, "hasCombo": True, "selections": [
                {"id": 90, "status": 1, "odds": 3.2, "name": "Alexander Shevchenko", "handicap": -5.5, "total": "-5.5"}, {"id": 91, "status": 1, "odds": odds["91"], "name": "Alexander Shevchenko", "handicap": 5.5, "total": "5.5"}]}, **(mk or {}))]})
        if "/api/markets/2" in u:
            return await r.fulfill(json={"data": [{"id": 12, "name": "Match Winner inc. overtime", "status": 1, "hasCombo": True, "selections": [{"id": 92, "status": 1, "odds": odds["92"], "name": "Fenerbahce"}]}]})
        if "open-bets" in u:
            return await r.fulfill(content_type="text/html", body="x")
        await r.fulfill(content_type="text/html", body=SITE % {"id": 92 if u.endswith("/2") else 91, "cfg": json.dumps(dict(cfg, odds=odds))})
    await pg.route("**/*", rota)
    ns = novo()

    async def lista(page):
        return None
    ns["_tp_lista"] = lista
    t = ns["_ler_tp"](post("Ben Shelton x Alexander Shevchenko / Fenerbahce x Galatasaray", "Alexander Shevchenko (+5,5) / Fenerbahce - Handicap de games / Vencedor (sem empate) (c/ prorrog.)", link(SH, FE), "1.74"))
    t.update(tip or {})
    ok, msg, odd, _ = await ns["_thunderpick"](pg, t, brl, real, 1.647)
    f = estado["feitas"]
    sobra = await pg.evaluate("JSON.parse(localStorage['thp.betSlip']).ids")
    certo = ok is quer_ok and quer in msg and f == feitas and (sobra == [] or "CONFIRA" in msg) and t.get("_valor_feito") == valor_feito
    print("ok  " if certo else "ERRO", nome, "->", ok, msg[:200], "| apostas:", f, "| sobrou:", sobra, flush=True)
    await ctx.close()
    return certo


async def main():
    rs = leitura()
    from playwright.async_api import async_playwright
    U = [[91, 92], 95, 1.74]
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        rs += await asyncio.gather(
            caso(b, "dupla do print: uma aposta só, na aba Combo", True, "a casa confirmou", [U]),
            caso(b, "valor acima de mil", True, "✅", [[[91, 92], 1500, 1.74]], brl=1500.0),
            caso(b, "sobrou seleção velha: limpa antes", True, "✅", [U], antes=[93]),
            caso(b, "modo teste: monta e não aposta", True, "TESTE", [], real=False),
            caso(b, "aba Combo não liga: NÃO aposta (iria em Single)", False, "Combo desligada", [], combo=False),
            caso(b, "casa não junta as duas", False, "não deixa juntar", [], jogo={"91": 1, "92": 1}),
            caso(b, "mercado que não aceita múltipla", False, "não aceita", [], mk={"hasCombo": False}),
            caso(b, "uma perna suspensa: nada no bilhete", False, "suspensa", [], mk={"status": 2}),
            caso(b, "odd total abaixo da justa", False, "abaixo da justa", [], odds={"91": 1.2, "92": 1.31, "93": 1.2}),
            caso(b, "uma perna com odd boa demais", False, "outra linha", [], odds={"91": 1.9, "92": 1.0, "93": 1.2}),
            caso(b, "conta fora", False, "não está logada", [], fora=True),
            caso(b, "casa recusa a múltipla (3005)", False, "limite dela em múltiplas", [U], resp=[3005]),
            caso(b, "odd mudou e ainda serve: aceita e aposta", True, "@ 1.7 ", [U, [[91, 92], 95, 1.7]], resp=["mudou", "ok"], novas={"91": 1.3}),
            caso(b, "odd mudou e não serve", False, "abaixo da justa", [U], resp=["mudou"], novas={"91": 1.1}),
            caso(b, "máximo da casa", True, "máximo da casa", [[[91, 92], 27, 1.74]], max=27, valor_feito=27.0),
            caso(b, "sem resposta: dúvida, nunca aposta de novo", False, "CONFIRA NA CASA", [U], resp=["mudo"]))
        ns = novo()
        w = lambda *i: {"odds": 1.74, "subWagers": [{"selectionId": x} for x in i]}
        g = {"sels": ["91", "92"], "nome": "a b", "odds": [1.74]}
        for nome, v, quer in (("a dupla", w(91, 92), True), ("só uma das duas", w(91), False), ("outra dupla", w(91, 93), False)):
            rs.append(ns["_tp_bate"](v, g) is quer)
            print("ok  " if rs[-1] else "ERRO", "apostas em aberto:", nome)
        await b.close()
    print(f"{sum(rs)} de {len(rs)}")
    sys.exit(0 if all(rs) else 1)

asyncio.run(main())
