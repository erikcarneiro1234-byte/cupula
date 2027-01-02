"""30/12 (Soler): superodd dos canais do Peixe (🚦) na plataforma da BR365/Betou, pelo número da superodd na casa, contra uma página de
mentira. Não abre casa nenhuma, sem banco e sem Telegram. Uso: python testes/clientes_superodd_peixe.py [chromium]"""
import ast
import asyncio
import functools
import math
import base64
import importlib.util
import json
import re
import sqlite3
import sys
import tempfile
import time
import types
from pathlib import Path
from urllib.parse import urlsplit

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "clientes"))
sys.path.insert(0, str(RAIZ / "robo"))
sys.modules["config"] = types.SimpleNamespace(TOLERANCIA_ODD=0.011, TIMEOUT_PAGINA=10, TIMEOUT_CONFIRMACAO=4, MODO="teste")
import parser_msg   # noqa: E402
from casas import plataforma as P   # noqa: E402

num = lambda s: float(s.replace(".", "").replace(",", ".") if "," in s else s)


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return types.SimpleNamespace(**ns)


CP = pegar("robo/coco_ponte.py", {"unidades", "_unid_canal", "_total_aporte", "_num"}, {"re": re})
OP = pegar("robo/onewin_ponte.py", {"ler"}, {"re": re, "CP": CP, "CASA_RE": "1win", "_link_1win": None})
RP = pegar("robo/br365_ponte.py", {"_link", "CASA_RE", "ler"}, {"re": re, "OW": OP})
A = pegar("clientes/apostador.py", {"_plat", "PLAT", "_ler_plat", "_promo_id", "_ler_promo", "_ler_br365", "_executar", "_odd_ok", "PROMO_API", "_promo",
                                    "_digita_de_novo", "_cortou", "_RE_MAX", "_max_da_casa", "_aceita_menos", "_plat_lateral", "_perna", "_lista_so", "TEM_SO", "_chave_so", "tem_so", "ver_clones", "_plat_apostar", "ODD_MIN", "ODD_ACIMA", "NOME", "base", "_sem", "_r"},
          {"re": re, "json": json, "time": time, "asyncio": asyncio, "importlib": importlib, "ROBO": RAIZ / "robo", "P": P, "OP": OP, "RP": RP, "urlsplit": urlsplit,
           "functools": functools, "math": math, "clicou": lambda: None, "nao_entrou": lambda: None, "_gs": lambda p, s: None, "_perna_original": lambda c, pr: ORIG[0]})
ORIG = [None]
ler_betou = A._ler_plat(r"bett?ou(?:\.fun|\.com)?", r"bett?ou\.\w+/\S*?[?&]peixe=([\w.\-]+)")


def post(casa="betou.fun", host="bettou.com", t=22490424, extra="", pick="Karl-Anthony Towns mais de 0,5 - Duplo-duplo", pct="9,00", lim="US$5,28 (R$30,00)", chave="t"):
    b = base64.urlsafe_b64encode(json.dumps([{chave: t}]).encode()).decode().rstrip("=")
    return (f"🏠 {casa}\n🆚 Utah Jazz x NY Knicks\n⚽️ Basquete\n📌 {pick}\n🏷 1.50\n🚦 Limite da aposta: {lim}\n🛑 {pct}%\n💰 US$5,28 (R$30,00)\n🆓 Não\n"
            f"https://{host}/sports?peixe=a.{b}&ref=1#/sport/67/category/522/championship/2980/event/18349187\n{extra}\nOdd justa: 1.256")


APORTE = "APORTE: Já temos 0,5% que converge com esta seleção. O envio de agora valeria 9% originalmente, e o campo apenas COMPLETA o que já temos."


def promo(i, label, market, price, n=1):
    s = {"odd": {"id": i, "name": label, "price": price}}
    return {"id": str(i), "eventId": 18349187, "price": price, "legs": [{"label": label, "market": market}] * n, "action": {"selections": [s] * n, "oddIds": [i]}}


TOWNS = promo(22490424, "Karl-Anthony Towns (NYK)", "Para fazer um Duplo Duplo (incluindo Prorrogação)", 1.5)
SHAMET = promo(22484351, "Landry Shamet (NYK) mais 2,5", "Reb.-Ast (incluindo Prorrogação)", 1.5)
HTML = """<body>Saldo R$ 300,00<div class="BetSlipContainer" id=c><div class="BetSlipEmpty">vazio</div></div><script>
window.postas=[];window.altenarWSDK={toggleSelections(a){const s=a.selections[0].odd;window.pediu=a;
c.innerHTML=`<div class="BetSlipSelectionBox"><b>${s.name}</b><i class="OddValue-sc-1">%s</i></div><input class="StakeInput-sc-1" oninput="document.getElementById('tot').innerText='R$ '+(+this.value.replace(',','.')).toFixed(2)">
<u class="TotalsValue-sc-1" id=tot>R$ 0.00</u><button class="ClearAllButton" onclick="c.innerHTML='<div class=BetSlipEmpty>vazio</div>'">x</button>
<button class="PlaceBetButton-sc-1" onclick="postas.push(document.querySelector('input').value);r.innerText='Aposta feita ID 123456'">Fazer aposta</button>`}}
</script><div class="BetSlipBetReceiptContainer" id=r></div></body>"""
BARRA = """<body>Saldo R$ 300,00<div data-evox-betslip-engine id=c></div><div data-evox-native-betslip="bar" id=barra></div><script>
window.postas=[];window.altenarWSDK={toggleSelections(a){const s=a.selections[0].odd;
c.innerHTML=`<b>${s.name}</b><i class="OddValue-sc-1">%s</i><input class="StakeInput-sc-1" oninput="document.getElementById('tot').innerText='R$ '+(+this.value).toFixed(2)">
<u class="TotalsValue-sc-1" id=tot></u><button class="ClearAllButton" onclick="c.innerHTML='';barra.innerHTML=''">x</button>`;
barra.innerHTML=`<button onclick="postas.push(document.querySelector('input').value);r.innerText='Aposta feita ID 123456'">Fazer Aposta</button>`}}
</script><div class="BetSlipBetReceiptContainer" id=r></div></body>"""
rs = []


async def bilhete(b, nome, quer_ok, quer, itens, t, odd="o", valor=30.0, real=True, casa="betou", js="", fica=None):
    pg = await b.new_page(); pedidos = []

    async def rota(r):
        if "/promotions" in r.request.url:
            pedidos.append(r.request.url)
            return await r.fulfill(json={"data": itens})
        await r.fulfill(content_type="text/html; charset=utf-8", body=(BARRA if casa == "br365" else HTML) % ("${s.price}" if odd == "o" else odd) + js)
    await pg.route("**/*", rota)
    ok, msg, o, _ = await A._executar(pg, casa, t, valor, real)
    f = await pg.evaluate("window.postas")
    certo = ok == quer_ok and quer in msg and len(f) == (1 if quer_ok and real else 0) and all(num(x) == (fica or valor) for x in f)
    rs.append((nome, certo))
    if not certo:
        print("   ", ok, msg, o, f, pedidos)
    await pg.close()
    return pedidos


async def saldo(page):
    return 300.0, True


async def paginas():
    from playwright.async_api import async_playwright
    P.ler_saldo = saldo
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        t = ler_betou(post())
        ped = await bilhete(b, "Towns 1.50: acha pelo número e aposta uma vez", True, "R$ 30", [SHAMET, TOWNS], t)
        rs.append(("consulta certa na casa", "integration=apuesterapido5&eventId=18349187" in ped[0]))
        await bilhete(b, "modo teste não aposta", True, "TESTE", [TOWNS], t, real=False)
        await bilhete(b, "superodd saiu da casa", False, "não está mais na casa", [SHAMET], t)
        await bilhete(b, "odd caiu na lista", False, "não peguei", [dict(TOWNS, price=1.3)], t)
        await bilhete(b, "bilhete sem o turbo (1.20)", False, "não peguei", [TOWNS], t, odd="1.20")
        await bilhete(b, "múltipla: não arrisca", False, "mais de uma seleção", [dict(TOWNS, legs=TOWNS["legs"] * 2)], t)
        # 31/12: Betou com 0 seleções na 1ª ida, e a casa que só aceita uma parte (Victor: "aposta e avisa")
        VAZIA = "<script>{const W=altenarWSDK,g=W.toggleSelections;let n=0;W.toggleSelections=a=>{if(n++>=%d)g.call(W,a)}}</script>"
        await bilhete(b, "seleção não entrou no bilhete: põe de novo e aposta uma vez", True, "R$ 30", [TOWNS], t, js=VAZIA % 1)
        # 31/12 (Bika, Spurs 1º tempo 12:59): o bilhete veio com 2 seleções -> limpa e monta de novo só com a da tip
        DUAS = "<script>if(%s)addEventListener('load',()=>{const g=altenarWSDK.toggleSelections;altenarWSDK.toggleSelections=a=>{g.call(altenarWSDK,a);sessionStorage.v=1;c.insertAdjacentHTML('beforeend','<div class=BetSlipSelectionBox><i class=OddValue-sc-1>2.10</i></div>')}})</script>"
        tb = A._ler_br365(post("Br365", "br365.xyz"))
        await bilhete(b, "BR365 com 2 seleções na 1ª: monta de novo e aposta uma vez", True, "R$ 30", [TOWNS], tb, casa="br365", js=DUAS % "!sessionStorage.v")
        await bilhete(b, "BR365 com 2 seleções sempre: não aposta", False, "montei 2 vezes", [TOWNS], tb, casa="br365", js=DUAS % "1")
        await bilhete(b, "Betou com 2 seleções sempre: não aposta", False, "montei 2 vezes", [TOWNS], t, js=DUAS % "1")
        tl = dict(t)
        TETO = """<script>document.addEventListener('input',e=>{if(+e.target.value.replace(',','.')>10){document.getElementById('tot').innerText='R$ 10.00';e.target.dataset.v=10}},false);
        document.addEventListener('click',e=>{if(/Fazer aposta/.test(e.target.innerText)&&+document.querySelector('input').value.replace(',','.')>10)document.querySelector('input').value='10'},true)</script>"""
        await bilhete(b, "a casa só aceita R$ 10: aposta R$ 10 e avisa quanto faltou", True, "faltaram R$ 20,00", [TOWNS], tl, js=TETO, fica=10.0)
        rs.append(("o valor feito vai para o Track", tl.get("_valor_feito") == 10.0))
        await bilhete(b, "sem saldo", False, "saldo", [TOWNS], t, valor=500.0)
        await bilhete(b, "BR365 (barra): aposta uma vez", True, "R$ 30", [TOWNS], A._ler_br365(post("Br365", "br365.xyz")), casa="br365")
        tc = dict(A._ler_br365(post("Br365", "br365.xyz")), _casa_so="br365")   # o número na clone é outro
        outro = lambda x, i, **k: dict(x, id=i, **k)
        await bilhete(b, "clone, sem ver a original e com nome diferente: na dúvida não pega", False, "não está mais na casa", [outro(TOWNS, 2)], tc, casa="velvetspin")
        ORIG[0] = A._perna(TOWNS)
        await bilhete(b, "clone com outro número: acha a mesma seleção", True, "R$ 30", [outro(SHAMET, 1), outro(TOWNS, 2)], tc, casa="velvetspin")
        await bilhete(b, "clone com outra odd: não pega", False, "não está mais na casa", [outro(TOWNS, 2, price=1.7)], tc, casa="velvetspin")
        await bilhete(b, "na própria casa só o número vale", False, "não está mais na casa", [outro(TOWNS, 2)], dict(tc, _casa_so="br365"), casa="br365")
        so = parser_msg.SuperOdd(casa="Betou", jogo="Utah Jazz x NY Knicks", liga="NBA", mercado="Reb.-Ast (incluindo Prorrogação)", lado="Landry Shamet (NYK) mais 2,5", odd=1.5)
        await bilhete(b, "superodd do tópico, achada pelo jogo", True, "R$ 30", [TOWNS, SHAMET],
                      {"jogo": so.jogo, "pick": so.lado, "odd": 1.5, "justa": 1.349, "_promo": {"ev": "18349187", "so": so}})
        await b.close()


t = ler_betou(post())
rs += [("lê a superodd da Betou", bool(t) and t["_promo"] == {"id": "22490424", "ev": "18349187"} and t["_limite"] == 30.0 and t["u"] == 9.0 and t["justa"] == 1.256),
       ("APORTE: só a diferença", (x := ler_betou(post(extra=APORTE)))["aporte"] and x["u"] == 8.5),
       ("BR365 também", (A._ler_br365(post("Br365", "br365.xyz")) or {}).get("_limite") == 30.0),
       ("link sem o número da superodd: não lê", ler_betou(post(chave="c")) is None),
       ("sem limite em reais: não lê", ler_betou(post(lim="US$??,00")) is None),
       ("outra casa: não lê", ler_betou(post("Stake.com")) is None),
       ("tip normal: como antes", "_promo" not in ler_betou(re.sub(r"🚦.*\n", "", post())))]

pasta = Path(tempfile.mkdtemp())
cx = sqlite3.connect(pasta / "b.db"); cx.execute("create table apostas(cliente, quando, post, tipster, jogo, pick, status, valor, casa, modo, msg)"); cx.commit()


def db():
    c = sqlite3.connect(pasta / "b.db"); c.row_factory = sqlite3.Row
    return c


(pasta / "so.json").write_text(json.dumps([{"msg_id": 7, "odd": 1.5, "link": "https://betou.fun/sports#/event/18349187"}]), encoding="utf-8")
(pasta / "posts.json").write_text(json.dumps({"-1:9": {"texto": post(t=22484351, pick="Landry Shamet mais de 2,5 - Rebotes + Assistências")}}), encoding="utf-8")
R = pegar("clientes/robo_cli.py", {"decidir", "em_duvida", "_filtrar", "_lim_tip", "PECA_MIN", "rodizio", "repartir", "junta_sobra", "SOBRA_MIN", "texto_falta", "_avisa_falta", "valores_contas", "SO_CLONES", "clones", "clones_com", "nas_clones", "ja_apostado", "unidade_de", "contas_de", "sem_limite_dia", "ja_hoje", "_chave_linha", "ja_tem", "_PAL_COMUNS", "_boost_de", "ja_tem_boost", "_casa_do_so"},
          {"VG": __import__("vigia"), "no_stop": lambda c: False, "FI": __import__("filtros"), "re": re, "json": json, "time": time, "A": types.SimpleNamespace(NOME=A.NOME, base=A.base, nome=lambda k: k, _sem=A._sem, n_conta=lambda k: 1, tem_so=lambda c, t: A.tem_so(c, t)), "CP": CP, "db": db, "math": __import__("math"),
           "MP": types.SimpleNamespace(ativo=lambda c: True), "SO_FEED": pasta / "so.json", "POSTS": pasta / "posts.json", "datetime": __import__("datetime").datetime,
           "BRT": __import__("datetime").timezone.utc})
R.decidir.__globals__["A"].so_casa = lambda n: str(n or "").lower().replace(" ", "") or None
cli = {"id": 4, "casas_ok": {"betou"}, "casas_off": set(), "cfg": {"unidade": 50, "teto": 250, "lim_dia": 1e9, "modo": "real"}}


def dec(tx, cli=cli, **k):
    t = ler_betou(tx); t["_texto"] = tx
    return R.decidir(cli, [("betou", dict(t, **k))], None, "aguas")


def linha(post_, pick, casa="betou"):
    with db() as c:
        c.execute("delete from apostas"); c.execute("insert into apostas(cliente, quando, post, tipster, jogo, pick, status, valor, casa) values(4,?,?,'x','Utah Jazz x NY Knicks',?,'feita',50,?)", (time.time(), post_, pick, casa))


SH = post(t=22484351, pick="Landry Shamet mais de 2,5 - Rebotes + Assistências", pct="0,98")
rs.append(("valor vai no limite de R$ 30", dec(post())[:2] == ("fila", 30.0)))
rs.append(("aporte sem ter a original: valor cheio, no limite", (d := dec(post(extra=APORTE)))[:2] == ("fila", 30.0) and d[4]["u"] == 9))
rs.append(("unidade menor que o limite", dec(SH, dict(cli, cfg=dict(cli["cfg"], unidade=10)))[1] == 9.8))
linha("so:7", "Landry Shamet (NYK) mais 2,5 - Reb.-Ast (incluindo Prorrogação)")
rs.append(("já veio pelo tópico Superodds: não repete", dec(SH)[0] == "repetida"))
rs.append(("outra superodd do mesmo jogo: pega", dec(post())[0] == "fila"))
linha("-1:9", "Landry Shamet mais de 2,5 - Rebotes + Assistências")
SO = {"jogo": "Utah Jazz x NY Knicks", "pick": "Landry Shamet (NYK) mais 2,5 - Reb.-Ast (incluindo Prorrogação)", "odd": 1.5, "u": 1, "_so": {"link": "https://x/#/event/18349187"}}
rs.append(("já veio pelo Águas: o tópico não repete", R.decidir(cli, [("betou", SO)], None, "superodds")[0] == "repetida"))
linha("so:7", "Landry Shamet mais 2,5 - RA")
rs.append(("tópico x tópico: como antes", R.decidir(cli, [("betou", SO)], None, "superodds")[0] == "fila"))
SV = dict(SO, _so={"link": "https://x/#/event/18349187", "casa": "Betaro"})
linha("so:7", "Landry Shamet mais 2,5 - RA", "velvetspin")
rs.append(("a mesma superodd já foi pela clone: não vai de novo", R.decidir(dict(cli, casas_ok={"betaro"}), [("betaro", SV)], None, "superodds")[0] == "repetida"))
linha("so:7", "Landry Shamet mais 2,5 - RA", "99play")
rs.append(("a mesma numa casa que não é clone: é outra aposta", R.decidir(dict(cli, casas_ok={"betaro"}), [("betaro", SV)], None, "superodds")[0] == "fila"))
rs.append(("não leu a tip: aviso certo", "não consegui ler" in R.decidir(cli, [], {"casa": "betou", "casa_txt": "betou.fun"}, "aguas")[3]))
LISTAS = {"99play": [dict(TOWNS)], "trunfobet": [SHAMET], "br365": [dict(TOWNS)], "velvetspin": [dict(TOWNS, id="7")], "betaro": None}
A._executar.__globals__["_lista_so"] = lambda c, ev: LISTAS[c]
tq = {"_promo": {"id": str(TOWNS["id"]), "ev": "18349187"}, "odd": 1.5, "pick": "x"}
asyncio.run(A.ver_clones("99play", ["trunfobet", "br365", "velvetspin", "betaro"], tq))
rs.append(("vê quais clones têm a superodd (99play x Trunfo do Bika)", [A.tem_so(c, tq) for c in ("trunfobet", "br365~2", "velvetspin", "betaro")] == [False, True, True, None]))
asyncio.run(A.ver_clones("trunfobet", ["br365"], dict(tq, _promo={"id": "999", "ev": "18349187"})))
rs.append(("não viu nem na casa da tip: não conclui nada", A.tem_so("br365", {"_promo": {"id": "999", "ev": "18349187"}}) is None))
tt = {"_so": {"link": "https://x/#/event/18349187", "lado": SHAMET["legs"][0]["label"], "mercado": SHAMET["legs"][0]["market"]}, "odd": SHAMET["price"]}
asyncio.run(A.ver_clones("trunfobet", ["br365"], tt))
rs.append(("superodd do tópico também", A.tem_so("br365", tt) is False))
asyncio.run(paginas())
for n, ok in rs:
    print("ok  " if ok else "ERRO", n)
print(f"{sum(bool(o) for _, o in rs)} de {len(rs)}")
sys.exit(0 if all(o for _, o in rs) else 1)
