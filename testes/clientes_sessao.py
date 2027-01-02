"""31/12 (Victor: perceber que a conta deslogou ANTES da tip): página de mentira no Chromium de verdade, banco e Telegram de mentira.
Uso: python testes/clientes_sessao.py [caminho do chromium]"""
import ast
import asyncio
import json
import re
import sqlite3
import sys
import tempfile
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "clientes"))
import sessao as SE   # noqa: E402
import vigia as VG    # noqa: E402

TMP = Path(tempfile.mkdtemp())
n = 0


def ok(nome, cond, extra=""):
    global n
    n += 1
    print("ok " if cond else "FALHOU", nome, "" if cond else extra)
    assert cond, (nome, extra)


# ------------------------------------------------ 1) a página
CAB = "<body style='margin:0'><div id=h style='height:60px'>%s</div><div style='margin-top:300px'>Deposite R$ 50,00 e ganhe <button>Entrar</button></div>"
FORA, DENTRO = CAB % "<button>Entrar</button><button>Cadastre-se</button>", CAB % "<span>R$ 112,50</span><button>Depositar</button>"
COCO = CAB % "<div><span>R$</span> <span>345.25</span></div>"
THUNDER = CAB % "<div><div><i>R$</i></div><span>9,999.99</span><svg></svg></div><button>Wallet</button>"
LENTA = FORA + "<script>setTimeout(()=>{h.innerHTML='<span>R$ 5,00</span>'},2500)</script>"
CF = "<body><h1>Just a moment...</h1><button>Entrar</button>"
VAZIA = "<body>carregando"
SE.SEGUNDOS = 4
SE.URL = {"casa": "http://casa.test/"}
PAG = {"html": FORA, "idas": 0}


class Falso:
    def __init__(self, ctx):
        self.ctx, self.NAV, self.TRAVAS, self.fechou, self.leu = ctx, {}, {}, 0, []

    def _gs(self, page, v, moeda="R$"):
        self.leu.append((v, moeda))

    async def saldo_na_tela(self, page, casa):
        return PAG.get("casa_leu")

    base = staticmethod(lambda k: str(k or "").split("~")[0])
    _chrome_vivo = staticmethod(lambda p: False)

    def perfil(self, cid, casa):
        p = TMP / f"{cid}_{casa}"
        p.mkdir(exist_ok=True)
        return p

    async def pagina(self, cli, casa):
        k = (cli["id"], casa)
        if k not in self.NAV:
            self.NAV[k] = {"page": await self.ctx.new_page(), "uso": 0}
        return self.NAV[k]["page"]

    async def fechar(self, k):
        self.fechou += 1
        await self.NAV.pop(k)["page"].close()


async def paginas():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})

        async def serve(r):
            PAG["idas"] += 1
            h = PAG["html"]
            if h == "cai":
                return await r.abort("connectionfailed")
            if h == "pendura":
                await asyncio.sleep(3)
            try:
                await r.fulfill(body=h, content_type="text/html; charset=utf-8")
            except Exception:
                pass
        await ctx.route("**/*", serve)
        cli, k = {"id": 5}, (5, "casa")

        async def ve(html):
            PAG.update(html=html, idas=0)
            A = Falso(ctx)
            return (await SE.conferir(A, cli, "casa"))[0], A
        for nome, html, quer in (("dentro", DENTRO, "logada"), ("fora", FORA, "deslogada"), ("CocoBet: R$ separado do número", COCO, "logada"), ("Thunderpick: Wallet", THUNDER, "logada"), ("mostra Entrar e só depois reconhece a conta", LENTA, "logada"),
                                 ("verificação de segurança", CF, "?"), ("não terminou de carregar", VAZIA, "?"), ("não abriu", "cai", "nao_abriu")):
            r, A = await ve(html)
            ok(f"{nome} -> {quer}", r == quer, r)
            ok("  ... abri só para olhar: fechei", A.fechou == 1 and not A.NAV)
            if quer == "deslogada":
                ok("  ... conferiu duas vezes", PAG["idas"] == 2, PAG["idas"])
        # o saldo que vai para o painel
        ZERO = CAB % "<span id=s>R$ 0,00</span><button>Depositar</button>"
        for nome, html, leu, quer in (("lê o topo", DENTRO, None, [(112.5, "R$")]), ("R$ separado", COCO, None, [(345.25, "R$")]), ("Ivibet: número antes do R$", CAB % "<div><span>577.72</span> <span>R$</span></div><button>Depósito</button>", None, [(577.72, "R$")]), ("vírgula de milhar", THUNDER, None, [(9999.99, "R$")]),
                                      ("as duas leituras batem", DENTRO, (112.5, "R$"), [(112.5, "R$")]), ("as duas não batem: não grava", DENTRO, (50.0, "R$"), []),
                                      ("saldo + bônus no topo: não grava", CAB % "<span>R$ 10,00</span><span>R$ 25,00</span>", None, []),
                                      ("saldo + bônus, mas a leitura da aposta sabe qual é", CAB % "<span>R$ 10,00</span><span>R$ 25,00</span>", (10.0, "R$"), [(10.0, "R$")]),
                                      ("zero enquanto carrega", ZERO + "<script>setTimeout(()=>{s.innerText='R$ 1.723,10'},3000)</script>", None, [(1723.1, "R$")]),
                                      ("zero de verdade", ZERO, None, [(0.0, "R$")]), ("Thunderpick: R$ e número soltos", CAB % ("<div><div><i>R$</i><svg width=9 height=9><g><path/><path/><path/></g></svg></div><div><span>%s</span><svg width=9 height=9><g><path/><path/><path/></g></svg></div></div><button>Wallet</button><span>Incoming Deposit</span>" % "1,234.56"), None, [(1234.56, "R$")]), ("soltos, com dois números: não grava", CAB % ("<div><div><i>R$</i><svg width=9 height=9><g><path/><path/><path/></g></svg></div><div><span>%s</span><svg width=9 height=9><g><path/><path/><path/></g></svg></div></div><button>Wallet</button><span>Incoming Deposit</span><b>20.00</b>" % "1,234.56"), None, []),
                                      ("só Depositar, sem número", CAB % "<button>Depositar</button>", None, [])):
            PAG["casa_leu"] = leu
            r, A = await ve(html)
            ok(f"saldo: {nome}", r == "logada" and A.leu == quer, (r, A.leu))
        PAG["casa_leu"] = None
        r, A = await ve(FORA)
        ok("saldo: conta fora não grava nada (nem o R$ 50 do anúncio)", A.leu == [])
        for t, v in (("1.234,56", 1234.56), ("1,234.56", 1234.56), ("1.234", 1234), ("0,5", .5), ("12", 12), ("1.2.3", None), ("", None)):
            ok(f"número {t!r}", SE.numero(t) == v, SE.numero(t))
        PAG["html"] = CAB % "<span>BRL</span><span>12.34 pts</span><span>fulano@x.com 1.23</span>"
        r = await SE.conferir(Falso(ctx), cli, "casa")
        ok("não sei: o registro diz o que viu, sem número nem e-mail", r[0] == "?" and "BRL" in r[1] and "99.99" in r[1] and "@" not in r[1] and "12" not in r[1], r)
        # navegador que já estava aberto continua aberto, em branco
        A = Falso(ctx)
        await A.pagina(cli, "casa")
        PAG["html"] = DENTRO
        r = await SE.conferir(A, cli, "casa")
        ok("já aberto: fica aberto, livre e em branco", r[0] == "logada" and not A.fechou and A.NAV[k]["ocupado"] is False and A.NAV[k]["page"].url == "about:blank")
        # aposta no meio: a conferência larga na hora
        for h in ("pendura", FORA):
            PAG["html"] = h
            tk = asyncio.create_task(SE.conferir(A, cli, "casa"))
            await asyncio.sleep(0.8)
            t0 = time.time()
            async with A.TRAVAS[k]:
                dt = time.time() - t0
                PAG["html"] = DENTRO
                await A.NAV[k]["page"].goto(SE.URL["casa"], timeout=5000)   # o bilhete abre a mesma casa logo em seguida
            ok("aposta chegou no meio: passou na frente", (await tk)[0] == "ocupada" and dt < 1 and k in A.NAV and not A.fechou, dt)
        (A.perfil(*k) / ".fechar").touch()
        ok("cliente quer abrir a janela: nem começa", (await SE.conferir(A, cli, "casa"))[0] == "ocupada")
        (A.perfil(*k) / ".fechar").unlink()
        A.NAV[(9, "outra")] = {"ocupado": True}
        PAG["idas"] = 0
        ok("aposta andando em outra conta: não confere", (await SE.conferir(A, cli, "casa"))[0] == "ocupada" and PAG["idas"] == 0)
        await b.close()


# ------------------------------------------------ 2) o robô: aviso único, pausa e tip que espera
BD = TMP / "c.db"


def db():
    c = sqlite3.connect(BD)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("create table apostas(id integer primary key, cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg, unique(cliente, post))")
    c.execute("create table casas(cliente, casa, quando real, saldo_t real, deslogada real, desl_aviso real, sessao text, sessao_t real, sessao_ok real, saldo real, saldo_moeda text, saldo_ver real)")
    c.execute("create table eventos(quando, cliente, texto)")
arv = ast.parse((RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8"))
quer = {"_deslogou", "_tip_espera", "_poe_na_fila", "_sessao_uma", "_AVISO_ESPERA", "_ini_ts", "BRT", "_SALDO_ZERO", "saldo_depois"}
arv.body = [x for x in arv.body if getattr(x, "name", None) in quer or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", None) in quer)]
AVISOS, RODOU, LIKE, EST = [], [], [], {}
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, txt, *a: AVISOS.append(txt))


def ligados(todos=False):
    with db() as c:
        rs = [dict(r) for r in c.execute("select * from casas where cliente=5")]
    fora = {r["casa"] for r in rs if time.time() - (r["deslogada"] or 0) < 7200}
    return [{"id": 5, "cfg": {"modo": EST.get("modo", "real")}, "casas_ok": {r["casa"] for r in rs} - fora, "casas_deslogadas": fora}]


async def conferir(A, cli, casa):
    EST["olhou"] = EST.get("olhou", 0) + 1
    if EST.get("tira"):
        A.NAV.pop((5, "x"))
    if EST.get("no_meio"):
        EST["no_meio"]()
    SALDOS[(5, casa)] = (*EST["saldo"], time.time()) if EST.get("saldo") else SALDOS.get((5, casa))
    return EST["viu"], ""


async def entrar_agora(cli, casa):
    return EST.get("login", False), ""


async def reagiu(*a):
    return EST.get("like", False)


async def deslike(cli, canal, mid):
    LIKE.append(mid)


def _rodar(cli, aid, conta, t, valor):
    RODOU.append((aid, conta, valor, t))


def decidir(cli, cands, tip, tk=None):
    return EST["decide"]


async def dorme(s):
    EST["dormiu"] = EST.get("dormiu", 0) + 1
    if EST["dormiu"] == 2 and EST.get("volta"):
        EST["volta"]()
    if EST["dormiu"] > 3:
        VG.ESPERA_CLIENTE = -1
    await asyncio.sleep(0)


async def nada(*a):
    pass
SALDOS = {}
Afake = types.SimpleNamespace(saldo_de=lambda *k: SALDOS.get(k), base=Falso.base, NAV={}, entrar_agora=entrar_agora, aquecer=lambda clis: EST.update(aqueceu=len(clis)))
aio = types.SimpleNamespace(**{k: getattr(asyncio, k) for k in ("to_thread", "wait_for")}, sleep=dorme)
ns = {"_guardar_mail": nada, "_INCERTO": re.compile("CONFIRA"), "re": re, "VG": VG, "time": time, "json": json, "db": db, "A": Afake, "asyncio": aio, "datetime": datetime, "timedelta": timedelta, "timezone": timezone,
      "nomec": lambda c, k: k, "MP": types.SimpleNamespace(ativo=lambda c: True), "TG": types.SimpleNamespace(reagiu=reagiu), "clientes_ligados": ligados, "decidir": decidir,
      "_deslike": deslike, "_rodar": _rodar, "_tarefa": lambda x: None, "_avisa_falta": lambda *a: None,
      "SE": types.SimpleNamespace(URL={"bullsw": "x"}, A_CADA=2400, conferir=conferir), "LC": types.SimpleNamespace(pode=lambda cid, casa: EST.get("login") is not None)}
exec(compile(arv, "robo_cli", "exec"), ns)
R = types.SimpleNamespace(**ns)


def zera(**k):
    for x in (AVISOS, RODOU, LIKE):
        x.clear()
    EST.clear()
    EST.update(k)
    ns["_AVISO_ESPERA"].clear()
    VG.ESPERA_CLIENTE = 1200


def casa(**k):
    d = dict(cliente=5, casa="bullsw", quando=1, sessao_ok=1)
    d.update(k)
    with db() as c:
        c.execute("delete from casas")
        c.execute(f"insert into casas({','.join(d)}) values({','.join('?' * len(d))})", list(d.values()))


def le(sql="select * from casas"):
    with db() as c:
        return dict(c.execute(sql).fetchone())


def muda(sql, *a):
    with db() as c:
        c.execute(sql, a)


async def robo():
    zera(viu="deslogada"); casa()
    ok("deslogada: avisou e pausou", await R._sessao_uma() == "deslogada" and len(AVISOS) == 1 and le()["deslogada"] and not ligados()[0]["casas_ok"], AVISOS)
    ok("pausada: não confere de novo", await R._sessao_uma() is None and EST["olhou"] == 1)
    muda("update casas set deslogada=?, sessao_t=1", time.time() - 7300)
    ok("a pausa venceu e continua fora: renova calado", await R._sessao_uma() == "deslogada" and len(AVISOS) == 1 and not ligados()[0]["casas_ok"])
    muda("update casas set deslogada=0, quando=?, sessao_t=1", time.time() - 9000)   # entrou pelo painel e caiu horas depois
    await R._sessao_uma()
    ok("entrou e caiu outra vez: avisa de novo", len(AVISOS) == 2)
    zera(viu="logada"); casa(deslogada=time.time() - 7300)
    await R._sessao_uma()
    ok("voltou sozinha: tira a marca, sem mensagem", not le()["deslogada"] and not AVISOS)
    ok("acabou de conferir: espera a próxima volta", await R._sessao_uma() is None and EST["olhou"] == 1)
    zera(viu="logada"); casa(saldo_t=time.time() - 60)
    ok("aposta acabou de ler o saldo: não precisa conferir", await R._sessao_uma() is None)
    for v in ("?", "nao_abriu", "ocupada"):
        zera(viu=v); casa()
        await R._sessao_uma()
        ok(f"{v}: não avisa nem pausa", not AVISOS and not le()["deslogada"])
    zera(viu="deslogada"); casa(sessao_ok=None)
    await R._sessao_uma()
    ok("casa em que a conferência nunca reconheceu ninguém: não acredita", not AVISOS and not le()["deslogada"])
    zera(viu="deslogada", no_meio=lambda: muda("update casas set quando=?", time.time())); casa()
    await R._sessao_uma()
    ok("entrou pelo painel durante a conferência: não pausa", not AVISOS and not le()["deslogada"])
    zera(viu="deslogada", login=True); casa()
    ok("login salvo: entrou sozinho, sem incomodar", await R._sessao_uma() == "entrou" and not AVISOS)
    zera(viu="deslogada", login=False); casa()
    await R._sessao_uma()
    ok("login salvo não deu: avisa", len(AVISOS) == 1)
    zera(viu="logada", tira=True); casa(); Afake.NAV[(5, "x")] = {}
    await R._sessao_uma()
    ok("fechou um navegador aquecido para conferir: reabre", EST.get("aqueceu") == 1)
    zera(viu="logada"); casa()
    await R._sessao_uma()
    ok("não fechou nenhum: não mexe", "aqueceu" not in EST)
    # o saldo no painel
    agora = time.time()
    zera(viu="logada", saldo=(80.0, "R$")); casa(saldo=500, saldo_t=agora - 9000)
    await R._sessao_uma()
    ok("painel: saldo velho troca pelo de agora", le()["saldo"] == 80 and le()["saldo_t"] >= agora, le())
    zera(viu="logada"); casa(saldo=500, saldo_t=agora - 9000); SALDOS[(5, "bullsw")] = (7.0, "R$", agora - 5000)
    await R._sessao_uma()
    ok("painel: não leu agora -> leitura antiga não vira nova", le()["saldo"] == 500 and le()["saldo_t"] < agora - 8000, le())
    SALDOS.clear()
    zera(viu="logada"); casa(quando=time.time())
    await R._sessao_uma(); await R._sessao_uma()
    ok("painel: acabou de conectar e está sem saldo: lê já, uma vez só", EST["olhou"] == 1, EST)
    zera(viu="logada"); casa(quando=time.time() - 60, saldo_t=time.time() - 50, sessao_t=time.time() - 50, saldo_ver=time.time())
    await R._sessao_uma(); await R._sessao_uma()
    ok("painel: Já depositei / apostou sem ler: lê já, uma vez só", EST["olhou"] == 1, EST)
    zera(viu="logada", saldo=(0.0, "R$")); casa(saldo=500, saldo_moeda="R$", saldo_t=agora - 9000)
    await R._sessao_uma()
    um = le()["saldo"]
    await asyncio.sleep(1.1)
    await R._sessao_uma(); await R._sessao_uma()
    ok("painel: 0,00 em quem tinha dinheiro só vale na 2ª leitura", um == 500 and le()["saldo"] == 0 and EST["olhou"] == 2, (um, le()))
    SALDOS.clear()
    casa(saldo=500, saldo_moeda="R$", saldo_t=5)
    t0 = time.time(); SALDOS[(5, "bullsw")] = (300.0, "R$", t0 - 999)
    await R.saldo_depois(ligados()[0], "bullsw", True, True, 50, "✅ feita", t0)
    ok("aposta sem leitura nova: não inventa saldo, pede para ler", le()["saldo"] == 500 and le()["saldo_t"] == 5 and le()["saldo_ver"] >= t0, le())
    SALDOS[(5, "bullsw")] = (300.0, "R$", time.time())
    await R.saldo_depois(ligados()[0], "bullsw", True, True, 50, "✅ feita", t0)
    ok("aposta com leitura nova: desconta o valor", le()["saldo"] == 250, le())
    SALDOS.clear()
    zera(viu="deslogada", modo="teste"); casa()
    ok("modo teste: não confere", await R._sessao_uma() is None)
    zera(viu="deslogada"); casa()
    muda("insert into apostas(cliente, post, status) values(9, 'x', 'fila')")
    ok("tem aposta na fila: não confere", await R._sessao_uma() is None and not EST.get("olhou"))
    muda("delete from apostas")

    async def espera(canal=True, **k):
        zera(**k); casa(deslogada=time.time())
        muda("delete from apostas")
        muda("insert into apostas(id, cliente, post, jogo, pick, status, msg) values(1, 5, '7:8', 'A x B', 'Over', 'sem_casa', '🔑 bullsw: pausada')")
        t = {"jogo": "A x B", "pick": "Over", "odd": 1.81, **k.get("t", {})}
        await R._tip_espera(ligados()[0], 1, [("bullsw", t)], None, "x", {"_post": "7:8"} if canal else None)
        return le("select * from apostas where id=1")
    volta = lambda: muda("update casas set deslogada=0")
    t2 = {"jogo": "A x B", "pick": "Over", "_contas": ["bullsw"], "_valores": {"bullsw": 112.5}, "u": 1}
    fila = ("fila", 112.5, "bullsw", "indo", t2)
    r = await espera(volta=volta, decide=fila)
    ok("entrou na conta: a tip vai, uma vez", r["status"] == "fila" and r["valor"] == 112.5 and len(RODOU) == 1 and len(AVISOS) == 1 and not LIKE, r)
    ok("  ... com a hora em que ela chegou", time.time() - RODOU[0][3]["_t1"] < 5)
    r = await espera(volta=volta, decide=("fila", 50, "bullsw", "indo", dict(t2, _contas=["bullsw", "bullsw~2"], _valores={"bullsw": 50, "bullsw~2": 62.5})))
    ok("duas contas: cada uma com o seu valor", [x[1:3] for x in RODOU] == [("bullsw", 50), ("bullsw~2", 62.5)] and le("select count(*) q from apostas")["q"] == 2)
    r = await espera(volta=volta, decide=("repetida", 0, "bullsw", "você já tem", None))
    ok("já tinha pego por outro grupo: não repete", r["status"] == "sem_casa" and not RODOU and "você já tem" in r["msg"])
    r = await espera(volta=volta, decide=fila, like=True)
    ok("deu 👍 (pegou na mão): não aposta", not RODOU and "👍" in r["msg"] and not LIKE)
    r = await espera(decide=fila)
    ok("não entrou em 20 min: desiste e marca 👎", not RODOU and r["status"] == "sem_casa" and "🔁" not in r["msg"] and LIKE == ["8"], r)
    await espera(False, volta=volta, decide=fila)
    ok("tip sem post de canal também espera", len(RODOU) == 1)
    r = await espera(modo="teste", decide=fila)
    ok("modo teste não espera", not RODOU and not AVISOS)


async def tudo():
    await asyncio.gather(paginas(), robo())
asyncio.run(tudo())
print(f"\n{n} conferências ok")
