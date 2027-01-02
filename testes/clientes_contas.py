"""30/12 (Bika: 0,65% entrou cheio em 10 contas da BR365 = 6,5%): o valor da tip é o TOTAL. Sem casa, sem Telegram, banco de mentira.
Uso: python testes/clientes_contas.py"""
import ast
import asyncio
import math
import re
import sqlite3
import sys
import tempfile
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BD = Path(tempfile.mkdtemp()) / "c.db"


def db():
    c = sqlite3.connect(BD)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("create table apostas(id integer primary key, cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg, unique(cliente, post))")

A = types.SimpleNamespace(CLIQUE=__import__("contextvars").ContextVar("c"), foto=lambda *a: asyncio.sleep(0), base=lambda k: str(k or "").split("~")[0], n_conta=lambda k: int(str(k).split("~")[1]) if "~" in str(k) else 1,
                          nome=str, NOME={}, saldo_de=lambda *a: None, tem_so=lambda c, t: TEM.get(c))
TEM = {}
sys.path.insert(0, str(RAIZ / "clientes"))
import filtros as FI   # noqa: E402
import apelido as AP   # noqa: E402
import vigia as VG   # noqa: E402


async def _sem_repetir(*a):   # (a nova tentativa tem o teste dela: clientes_vigia.py)
    return None
ns = {"OR": __import__("types").SimpleNamespace(tem_outro=lambda *a: False), "CP": None, "saldo_estranho": lambda *a: False, "_conferir_guarda": lambda *a: None, "_conferir_depois": _sem_repetir, "_de_novo": _sem_repetir, "_ini_ts": lambda t: None, "VG": VG, "re": re, "FI": FI, "AP": AP, "math": math, "time": time, "db": db, "A": A, "asyncio": asyncio, "sem_limite_dia": lambda c: False, "ja_hoje": lambda cid: ns["_ja"], "_ja": 0,
      "unidade_de": lambda cf, tk: float(cf["unidade"]), "no_stop": lambda c: False, "Path": Path,
      "track_planilhar": lambda *a: TRACK.append((a[2], a[7])), "_top_sel": lambda *a: ("", ""),
      "TG": types.SimpleNamespace(TIPSTER={}, curtir=None), "saldo_depois": None, "_tarefa": lambda co: FILA.append(co)}
arv = ast.parse((RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8"))
quer = {"em_duvida", "decidir", "_filtrar", "ja_tem", "ja_apostado", "_chave_linha", "justa_do_texto", "texto_claro", "_lim_tip", "contas_de", "PECA_MIN", "rodizio", "repartir", "junta_sobra", "SOBRA_MIN", "texto_falta", "_avisa_falta", "valores_contas", "SO_CLONES", "clones", "clones_com", "nas_clones", "nomec", "_guardar_mail", "ja_tem_boost", "_casa_do_so", "_proxima_conta", "_rodar", "_INCERTO", "_duvidosa", "TXT_CONFERINDO", "_plano_alt"}
arv.body = [n for n in arv.body if getattr(n, "name", None) in quer or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in quer)]
exec(compile(arv, "robo_cli", "exec"), ns)
R = types.SimpleNamespace(**ns)
TRACK, FILA, AVISOS = [], [], []
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, txt: AVISOS.append(txt))


async def _sd(*a):
    return ""
ns["saldo_depois"] = _sd
n = 0


def ok(nome, cond, extra=""):
    global n
    n += 1
    print("ok " if cond else "FALHOU", nome, extra)
    assert cond, nome


def cli(k=10, casa="br365", **cf):
    return {"id": 5, "casas_ok": {casa} | {f"{casa}~{i}" for i in range(2, k + 1)}, "cfg": dict(unidade=100, teto=1000, lim_dia=99999, modo="real", **cf)}


v = R.valores_contas(cli(), "br365", 61)
ok("Bika: R$ 61 em 10 contas vai em UMA", list(v.values()) == [61], v)
ok("120 com limite 50 = 50 + 50 + 20", list(R.valores_contas(cli(), "br365", 120, 50).values()) == [50, 50, 20])
ok("150 com limite 50 = 3 contas", list(R.valores_contas(cli(), "br365", 150, 50).values()) == [50, 50, 50])
ok("900 com limite 50 e 10 contas = 500 (nunca passa do limite)", sum(R.valores_contas(cli(), "br365", 900, 50).values()) == 500)
# 31/12 (Bika, BR365: 50+50+50+10 e os R$ 10 não entraram): a sobra pequena se junta com um pedaço da conta anterior
ok("160 com limite 50 = 50 + 50 + 40 + 20", list(R.valores_contas(cli(), "br365", 160, 50).values()) == [50, 50, 40, 20])
ok("sobra de R$ 2 não some: 50 + 32 + 20", list(R.valores_contas(cli(), "br365", 102, 50).values()) == [50, 32, 20])
ok("limite pequeno: nunca passa dele", list(R.valores_contas(cli(), "br365", 35, 30).values()) == [17.5, 17.5])
ok("coube tudo: sem aviso", R.texto_falta({"_total_brl": 160, "_valores": {"br365": 160}}) is None)
ok("não coube: avisa quanto falta", "Ficam faltando R$ 400,00" in (R.texto_falta({"_total_brl": 900, "_limite": 50, "jogo": "A x B", "_valores": {f"br365~{i}": 50 for i in range(10)}}) or ""))
ok("config antiga 'cheio' de fábrica não conta como escolha", len(R.valores_contas(cli(contas_valor="cheio"), "br365", 61)) == 1)
ok("config antiga 'dividir' também não pica", len(R.valores_contas(cli(contas_valor="dividir"), "br365", 61)) == 1)
v = R.valores_contas(cli(contas_modo="cheio"), "br365", 61)
ok("quem escolhe cheio: todas", len(v) == 10 and set(v.values()) == {61})
v = R.valores_contas(cli(contas_modo="cheio", ), "br365", 500)
ok("cheio: a soma respeita o máximo por aposta", sum(v.values()) <= 1000, v["br365"])
for tot in (5, 33.33, 61, 99.99, 250, 777):
    for lim in (None, 20, 50, 61):
        for q in (1, 2, 7, 10):
            x = R.valores_contas(cli(q), "br365", tot, lim)
            assert sum(x.values()) <= tot + 1e-6 and all(y <= (lim or 1e9) for y in x.values())
ok("nunca passa do total nem do limite (72 combinações)", True)


def por(casa, post, valor=61, status="feita", quando=None):
    with db() as c:
        return c.execute("insert into apostas(cliente, quando, post, casa, u, valor, status) values(5,?,?,?,?,?,?)", (quando or time.time(), post, casa, 1.2, valor, status)).lastrowid


por("br365", "p1", quando=100)
por("br365~2", "p2", quando=200)
ok("rodízio: a próxima tip vai na conta parada há mais tempo", list(R.valores_contas(cli(3), "br365", 61)) == ["br365~3"])
por("br365~3", "p3", quando=300)
ok("rodízio dá a volta", list(R.valores_contas(cli(3), "br365", 61)) == ["br365"])

# 31/12 (Victor): o que falta da superodd vai nas casas clones, nunca passando do total da tip
ns["MP"] = types.SimpleNamespace(ativo=lambda c: True)
ns["ja_tem_boost"], boost_real = (lambda cid, t: None), ns["ja_tem_boost"]


def dois(q1, q2, casa="br365", clone="trunfobet", **cf):
    cc = cli(q1, casa, **cf)
    cc["casas_ok"] |= {clone} | {f"{clone}~{i}" for i in range(2, q2 + 1)}
    cc["casas_barradas"] = cc["casas_off"] = set()
    return cc


def sup(u=4, limite=50, **mais):
    return dict(jogo="Al Ittihad x Al Hilal", pick="Al Ittihad", odd=1.6, u=u, _promo={"id": "1", "ev": "9"}, _limite=limite, **mais)


def dec(cc, casa="br365", t=None, tk="aguas"):
    st, v, cs, msg, t2 = R.decidir(cc, [(casa, t or sup())], None, tk)
    por_casa = {}
    for k, x in ((t2 or {}).get("_valores") or {}).items():
        por_casa[A.base(k)] = por_casa.get(A.base(k), 0) + x
    return st, por_casa, msg, t2


st, pc, msg, t2 = dec(dois(4, 4))
ok("R$ 400, limite 50, 4 + 4 contas = 200 na casa e 200 na clone", st == "fila" and pc == {"br365": 200, "trunfobet": 200} and len(t2["_contas"]) == 8, msg)
st, pc, _, t2 = dec(dois(4, 10))
ok("nunca passa do total (sobram contas na clone)", sum(pc.values()) == 400 and len(t2["_prox"]) == 6, pc)
ok("cabe na própria casa: não vai na clone", dec(dois(8, 4))[1] == {"br365": 400})
ok("a Velvet não é clone da BR365", dec(dois(4, 4, clone="velvetspin"))[1] == {"br365": 200})
ok("a 99play não tem clone", dec(dois(4, 4, "99play", "trunfobet"), "99play")[1] == {"99play": 200})
ok("Velvet completa na Betaro", dec(dois(4, 4, "velvetspin", "betaro"), "velvetspin")[1] == {"velvetspin": 200, "betaro": 200})
cc = dois(1, 8)
cc["casas_ok"] -= {"br365"}
st, pc, _, t2 = dec(cc)
ok("sem conta na casa da tip vai toda na clone", pc == {"trunfobet": 400} and t2["_casa_so"] == "br365", pc)
ok("filtro do cliente na clone é respeitado", dec(dois(4, 4, filtros={"trunfobet": {"esp": {"nba": {}}}}))[1].get("trunfobet", 0) == 0)
ok("máximo por aposta vale para a soma", sum(dec(dict(dois(4, 4), cfg=dict(dois(4, 4)["cfg"], teto=250)))[1].values()) == 250)
TEM.update(trunfobet=False, velvetspin=False)
ok("a clone não tem a superodd: nem tenta lá", dec(dois(4, 4))[1] == {"br365": 200})
cc = dois(1, 6)
cc["casas_ok"] -= {"br365"}
ok("casa da tip não conectada e a clone não tem: sem tentativa", dec(cc)[0] == "sem_casa")
TEM.clear()
t = dict(sup())
t.pop("_promo")
ok("tip comum não usa clone", dec(dois(2, 4), t=t)[1] == {"br365": 100})
ok("grupo com casas escolhidas: só nelas", dec(dois(4, 4, casas_grupo={"aguas": ["br365"]}))[1] == {"br365": 200})
ns["ja_tem_boost"] = boost_real

# a superodd não está na clone: as contas dela saem da fila e vai para a próxima clone
px = ["velvetspin~2", "betaro", "betaro~2"]
aid = por("velvetspin", "sem1", 50, "fila")
r = R._proxima_conta(cli(1), "velvetspin", dict(sup(), _prox=px, _aid=aid, _sem_so=set()), False, "essa superodd não está mais na casa — não apostei", 50, 0)
ok("sem a superodd na Velvet, vai na Betaro", r and r[1] == "betaro" and px == ["betaro~2"], r and r[1])
ok("tip que não é superodd não troca de casa por isso", R._proxima_conta(cli(1), "velvetspin", dict(_prox=["betaro"], _aid=aid), False, "essa superodd não está mais na casa", 50, 0) is None)

# 31/12 (Bika, Al Ittihad: conta 9 sem confirmação, faltaram R$ 50): confere pelo saldo e só então passa para a próxima conta
ax = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
ax.body = [n for n in ax.body if getattr(n, "name", None) in ("_entrou_pelo_saldo", "_sem_recibo", "_saldo_agora")]
lidos = []


async def _ls(page):
    v = lidos.pop(0)
    return v, v is not None


async def _nada(*a, **k):
    return None
na = {"re": re, "asyncio": asyncio, "PLAT": {"br365": types.SimpleNamespace(BASE="x")}, "_gs": lambda *a: None, "_ler_saldo_casa": _ls, "_r": lambda v: f"R$ {v:.2f}"}
exec(compile(ax, "apostador", "exec"), na)
pag = types.SimpleNamespace(goto=_nada, wait_for_timeout=_nada)


def saldo_diz(*vs, antes=283.57):
    lidos[:] = vs
    return asyncio.run(na["_entrou_pelo_saldo"](pag, "br365", antes, 50, (0, 0, 0)))


ok("3 leituras iguais = não entrou", saldo_diz(283.57, 283.57, 283.57) is False)
ok("caiu exatamente o valor = entrou", saldo_diz(283.57, 233.57) is True)
ok("mudou outro valor, ou não leu tudo = não sabe", saldo_diz(300) is None and saldo_diz(283.57, None, 283.57) is None and saldo_diz(antes=None) is None)
na["_entrou_pelo_saldo"] = lambda *a: _nada()
r0 = types.SimpleNamespace(msg="cliquei em Fazer aposta mas não veio 'Aposta feita'. CONFIRA NA CASA.")
ok("não sabe: continua pedindo para conferir e não vai para outra conta", (m := asyncio.run(na["_sem_recibo"](pag, "br365", r0, 283.57, 50)))[0] is False and R._INCERTO.search(m[1])
   and R._proxima_conta(cli(1), "br365~9", dict(_prox=["br365~3"], _aid=por("br365~9", "ai1", 50)), False, m[1], 50, 0) is None)


async def _nao(*a):
    return False
na["_entrou_pelo_saldo"] = _nao
m = asyncio.run(na["_sem_recibo"](pag, "br365", r0, 283.57, 50))
r = R._proxima_conta(cli(1), "br365~5", dict(_prox=["br365~3"], _aid=por("br365~5", "ai3", 39)), False, "o bilhete ficou com 2 seleções (montei 2 vezes) — não apostei", 39, 0)
ok("bilhete com 2 seleções nas 2 vezes: vai para a próxima conta", r and r[1] == "br365~3" and r[3] == 39, r)
r = R._proxima_conta(cli(1), "br365~9", dict(_prox=["br365~3"], _aid=por("br365~9", "ai2", 50)), False, "❌ " + m[1], 50, 0)
ok("com certeza não entrou: os R$ 50 vão na próxima conta", r and r[1] == "br365~3" and r[3] == 50, m[1])

# 31/12: começo do e-mail
ok("e-mail lido do texto da casa", AP.do_texto('{"id":1,"email":"joao.silva@gmail.com"}') == "joao.silva")
ok("e-mail do suporte não conta", AP.do_texto('"email":"suporte@99play.io"') is None and AP.do_texto('"email":""') is None)
ok("e-mail inteiro colado fica só o começo", AP.limpo("joao.silva@gmail.com") == "joao.silva")
with db() as c:
    c.execute("create table casas(cliente, casa, apelido, apelido_meu)")
    c.executemany("insert into casas values(5,?,?,?)", [("99play", "maria", None), ("99play~2", "joao.silva", None), ("99play~3", None, None), ("betou", "ana", None)])
c5 = {"id": 5}
ok("aviso com o começo do e-mail", R.nomec(c5, "99play~2") == "99play · joao.silva" and R.nomec(c5, "99play") == "99play · maria")
ok("conta sem e-mail lido continua com o número; casa de uma conta só, sem nada", R.nomec(c5, "99play~3") == "99play~3" and R.nomec(c5, "betou") == "betou")


def rodar(respostas, valor=120, contas=3, modo="real", **mais):
    """executa a tip até acabar a fila; respostas = [(ok, texto, valor_feito ou None)]"""
    TRACK.clear(); AVISOS.clear(); FILA.clear()
    cc, feitos, seq = cli(contas), [], iter(respostas)
    cc["cfg"]["modo"] = modo

    async def executar(cl, casa, t, val, real):
        o, m, vf = next(seq)
        if vf:
            t["_valor_feito"] = vf
        feitos.append((casa, val))
        return o, m, 2.0, val
    A.executar = executar
    ks = sorted(cc["casas_ok"], key=A.n_conta)
    post = f"t{time.time()}"
    aid = por(ks[0], post, valor, "fila")
    t = dict(jogo="A x B", pick="Over", odd=2.0, u=1.2, _tipster="x", _prox=ks[1:], **mais)

    async def tudo():
        await R._rodar(cc, aid, ks[0], t, valor)
        while FILA:
            await FILA.pop(0)
    asyncio.run(tudo())
    with db() as c:
        linhas = [(r["casa"], r["valor"], r["status"]) for r in c.execute("select * from apostas where post like ? order by id", (post + "%",))]
    return feitos, linhas


f, l = rodar([(True, "aceita", 50), (True, "aceita", 50), (True, "aceita", None)])
ok("a casa só aceita 50: 120 vira 50 + 50 + 20", [x[1] for x in l] == [50, 50, 20] and sum(x[1] for x in TRACK) == 120, l)
f, l = rodar([(True, "aceita", None)])
ok("coube tudo: uma conta só", len(f) == 1)
f, l = rodar([(False, "💸 SALDO INSUFICIENTE — NÃO entrou", None), (True, "aceita", None)])
ok("conta sem saldo: vai inteira na próxima", f == [("br365", 120), ("br365~2", 120)] and [x[2] for x in l] == ["erro", "feita"], l)
f, l = rodar([(False, "cliquei e não confirmou. CONFIRA NA CASA (contei como feita)", None)])
ok("dúvida se entrou: NÃO tenta em outra conta", len(f) == 1)
f, l = rodar([(False, "a odd mudou para 1.5 — NÃO apostei", None)])
ok("odd caiu: não sai tentando nas outras", len(f) == 1)
f, l = rodar([(True, "🧪 TESTE", 50), (True, "🧪 TESTE", 50), (True, "🧪 TESTE", None)], modo="teste")
ok("modo teste segue a mesma conta e não planilha", len(f) == 3 and not TRACK)

# APORTE com várias contas (Bika, BR365 21:29: R$ 25 em cada conta)
ns.update(MP=types.SimpleNamespace(ativo=lambda c: True), ja_tem_boost=lambda *a: False,
          CP=types.SimpleNamespace(_total_aporte=lambda tx: float(m.group(1)) if (m := re.search(r"valeria ([\d.]+)%", tx)) else None))
APO = lambda u, tot, jogo: {"jogo": jogo, "pick": "Poeltl mais de 24,5", "odd": 2.15, "u": u, "aporte": True, "_texto": f"APORTE valeria {tot}%", "_esp": ["nba"]}


def tenho(jogo, *vals, status="feita"):
    with db() as c:
        for n_, v_ in enumerate(vals):
            c.execute("insert into apostas(cliente, quando, post, casa, jogo, pick, u, valor, status) values(5,?,?,?,?,?,?,?,?)",
                      (time.time(), f"{jogo}{n_}{status}", f"br365~{n_ + 1}", jogo, "Poeltl mais de 24,5", .61, v_, status))


dec = lambda t: R.decidir(cli(), [("br365", t)], None, None)
tenho("j1", 61)
d = dec(APO(.25, .86, "j1"))
ok("aporte de 0,25 em 10 contas: R$ 25 no total, em uma conta só", d[0] == "fila" and list(d[4]["_valores"].values()) == [25] and d[1] == 25, d[3])
tenho("j2", *[61] * 10)
d = dec(APO(.25, .86, "j2"))
ok("já tem R$ 610 da original (10 contas): o aporte não aposta mais nada", d[0] == "repetida" and "610.00" in d[3], d[3])
tenho("j3", 50, 21)
d = dec(APO(.25, .86, "j3"))
ok("já tem 71 em duas contas e o total é 86: só os 15 que faltam", list(d[4]["_valores"].values()) == [15], d[3])
tenho("j4", 30)
d = dec(APO(.25, .86, "j4"))
ok("original entrou menor: o aporte continua só na diferença", d[1] == 25)
tenho("j5", 61, status="erro")
d = dec(APO(.25, .86, "j5"))
ok("a original não entrou: vai no valor cheio, uma conta só", d[1] == 86 and len(d[4]["_valores"]) == 1, d[3])
d = dec(dict(APO(1.5, 1.8, "j6"), _ref_ok=True, _limite=50))
ok("aporte com limite de R$ 50: 50 + 50 + 50", list(d[4]["_valores"].values()) == [50, 50, 50], d[3])

T = R.texto_claro
ok("texto: caiu", T("❌ odd no bilhete 6.21 abaixo da odd da tip -2% 6.301 — não peguei", 6.43) == "❌ A odd caiu (era 6,43, agora 6,21). Não apostei.")
ok("texto: não leu a odd não vira 'caiu'", T("não li a odd total no bilhete (seleção encerrada?)", 2) == "❌ Não consegui confirmar a odd. Não apostei.")
ok("texto: mesma odd não vira 'caiu'", "caiu" not in T("❌ a casa NÃO aceitou (saldo 1.00) — a odd mudou para 6.43 e não consegui aceitar (TimeoutError) — NÃO apostei", 6.43))
ok("texto: nome de erro some", "Error" not in T("erro abrindo a casa: TimeoutError('x')"))
ok("texto: CONFIRA NA CASA continua", "CONFIRA NA CASA" in T("a odd mudou para 6.43, aceitei e o botão sumiu (RuntimeError). CONFIRA NA CASA (contei como feita).", 6.43))

# aviso de odd nova com o bilhete na odd velha: monta de novo 1 vez, só com o saldo provando que não entrou
at = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
at.body = [x for x in at.body if getattr(x, "name", None) in {"_coco", "_odd_ok", "_porque_sem_odd", "_max_da_casa", "_aceita_menos", "_ate", "_ler_ate"} or getattr(getattr(x, "targets", [None])[0], "id", None) in ("_RE_MAX", "_JOGOS_BIL")]


def coco(odds, apostas, saldos, corpo="R$ 10", slip="", justa=None):
    cont = {"m": 0, "a": 0, "s": 0}

    class Pg:
        url = "x"
        async def evaluate(self, *a): return corpo
        async def wait_for_timeout(self, *a): pass
        async def reload(self, **k): pass
        async def goto(self, *a, **k): pass

    class M:
        ULT_ODD, BASE = [None], "x/prematch"
        async def montar(p, s):
            o = odds[cont["m"]]; cont["m"] += 1; M.odd = o
            return (True, "", o) if o else (False, "não li a odd total no bilhete (seleção encerrada?)", None)
        async def saldo(p):
            v = saldos[min(cont["s"], len(saldos) - 1)]; cont["s"] += 1
            return v
        async def por_valor(p, v): return True
        async def texto_slip(p): return slip or f"Ganhos Possíveis\n{25 * M.odd:.2f} BRL"
        async def limpar(p): pass
        async def apostar(p, m):
            r = apostas[cont["a"]]; cont["a"] += 1
            return r
    g = {"clicou": lambda: None, "nao_entrou": lambda: None, "functools": __import__("functools"), "math": math, "re": re, "asyncio": asyncio, "BF": M, "MS": M, "CB": M, "NOME": {}, "_gs": lambda *a: None, "_r": lambda v: f"R$ {v}", "ODD_ACIMA": 1.4, "ODD_MIN": 1.6, "CP": None}
    exec(compile(at, "apostador", "exec"), g)
    return asyncio.run(g["_coco"](Pg(), "cocobet", {"sels": [1, 2], "odd": 6.43, "justa": justa, "jogo": "", "pick": ""}, 25, True, justa or 6.43 * .98)), cont


NAO = (False, "a odd mudou para 6.43 e não consegui aceitar (TimeoutError) — NÃO apostei")
r, c = coco([6.43, 6.40], [NAO, (True, "aposta aceita")], [100])
ok("6,43 parada: monta de novo e entra", r[0] and c["a"] == 2, r[1])
r, c = coco([6.43, 6.21], [NAO], [100])
ok("6,43 -> 6,21: não aposta e diz que caiu", not r[0] and c["a"] == 1 and "caiu (era 6,43, agora 6,21)" in T(r[1], 6.43), r[1])
# Victor: "não é se cair até 2%, é se ainda tiver na odd justa" (nos dois sentidos)
r, c = coco([6.21], [(True, "aposta aceita")], [100], justa=6.10)
ok("com justa 6,10: 6,21 (caiu 3,4%) ainda entra", r[0] and c["a"] == 1, r[1])
r, c = coco([6.38], [], [100], justa=6.40)
ok("com justa 6,40: 6,38 (caiu menos de 2%) NÃO entra", not r[0] and c["a"] == 0 and T(r[1], 6.43) == "❌ A odd caiu abaixo da justa (era 6,43, agora 6,38, justa 6,40). Não apostei.", T(r[1], 6.43))
r, c = coco([6.40], [(True, "aposta aceita")], [100], justa=6.40)
ok("em cima da justa: entra", r[0])
J = R.justa_do_texto
ok("justa escrita na tip da Cúpula", J("Ajax ML\nOdd justa: 1,80", 2) == 1.8 and J("fair @1.7747 · EV +11.6%", 1.98) == 1.7747)
ok("número que não é justa não vale", J("fair 11.6%", 2) is None and J("fair 3.82", 2) is None and J("sem nada", 2) is None and J("justa 1.80", None) is None)
r, c = coco([6.43, 6.43], [NAO, NAO], [100])
ok("recusou de novo: para (2 idas no máximo)", not r[0] and c["a"] == 2 and c["m"] == 2)
r, c = coco([6.43], [NAO], [100, 75])
ok("o saldo caiu na 1ª: conta como feita, não repete", r[0] and c["a"] == 1, r[1])
r, c = coco([6.43, 6.43], [NAO], [100, 100, 75])
ok("o saldo caiu entre as duas: não repete e pede para conferir", not r[0] and c["a"] == 1 and "CONFIRA NA CASA" in r[1], r[1])
r, c = coco([6.43], [NAO], [100, None])
ok("não leu o saldo depois do clique: não repete", c["a"] == 1 and "CONFIRA NA CASA" in r[1])
r, c = coco([None, 6.43], [(True, "aposta aceita")], [100])
ok("não leu a odd (antes do clique): tenta de novo e entra", r[0] and c["m"] == 2)
r, c = coco([None, None], [], [100])
ok("site não abriu: diz isso", "não carregou" in r[1] and c["a"] == 0, r[1])
r, c = coco([None, None], [], [100], corpo="x" * 500, slip="Seleção suspensa")
ok("aposta fechada: diz isso", "fechada" in r[1], r[1])
r, c = coco([None, None], [], [100], corpo="x" * 500, slip="1\nA - B")
ok("não deu para saber: 'não consegui confirmar a odd'", "Não consegui confirmar a odd" in T(r[1], 2), r[1])

ok("limite do post em reais", FI.limite_do_post("🚦 Limite da aposta: US$5,28 (R$30,00)") == 30 and FI.limite_do_post("🚦 Limite da aposta: R$ 1.200,00") == 1200)
ok("limite só em dólar, ilegível ou ausente = não sei", all(FI.limite_do_post(x) is None for x in ("🚦 Limite da aposta: US$ 5,28", "🚦 Limite da aposta: US$??,00", "💰 R$ 50,00")))
cf = {"filtros": FI.mudar({}, {"casa": "br365", "esp": {}, "lim": "50"}, ["br365"])}
av = lambda lim: FI.avaliar(cf, "br365", 2, [None], limite=lim)[0]
ok("filtro 50: pega 50, pula 999 e sem limite, não mexe no EV+", av(50) is None and "999" in av(999) and "não diz" in av(None) and av(0) is None, av(999))
# Bika 21:42 (1win 1,51): a odd mínima do filtro vale no lugar do 1,60, a da casa em que a aposta vai
g = {"re": re, "ODD_ACIMA": 1.4, "ODD_MIN": 1.6}
exec(compile(ast.Module([x for x in at.body if getattr(x, "name", None) == "_odd_ok"], []), "a", "exec"), g)
cf = {"filtros": {"1win": {"esp": {"futebol": {"min": 1.49, "max": 5}, "nba": {"min": None, "max": 2}}}, "botaficha": {"esp": {"futebol": {"min": 1.7, "max": None}}}}}
mn = lambda casa, e="futebol": FI.odd_min(cf, casa, [e])
vai = lambda odd, m, tip=1.51, **k: g["_odd_ok"](odd, k.get("justa") or tip * .98, dict(odd=tip, _min_cli=m, **k))
ok("mínima 1,49 na 1win: 1,51 passa", mn("1win") == 1.49 and vai(1.51, mn("1win")) is None)
ok("abaixo da mínima dele: não passa", "sua mínima 1.49" in vai(1.48, 1.49), vai(1.48, 1.49))
ok("sem filtro, ou esporte sem mínima: segue 1,60", mn("betou") is None and mn("1win", "nba") is None and "1,60" in vai(1.51, None))
ok("na ALT vale a mínima da casa da ALT", mn("botaficha") == 1.7 and "1.70" in vai(1.65, mn("botaficha"), tip=1.65))
ok("a justa continua mandando", "justa" in vai(1.5, 1.49, justa=1.505))
ok("texto da mínima", T("odd 1.48 abaixo da sua mínima 1.49 — não peguei", 1.51) == "❌ A odd está em 1,48, abaixo da sua mínima (1,49). Não apostei.", T("odd 1.51 abaixo de 1,60 — não peguei", 1.51))
visto = []


async def _ex(cl, casa, t, val, real):
    visto.append(t.get("_min_cli"))
    return True, "aceita", 1.51, val
A.executar = _ex
cc = cli(1, "1win"); cc["cfg"].update(cf)
asyncio.run(R._rodar(cc, por("1win", "min", 50, "fila"), "1win", dict(jogo="A x B", pick="Menos", odd=1.51, u=.5, _esp=["futebol"], _tipster="x"), 50))
ok("a mínima chega ao bilhete", visto == [1.49])
print(f"{n} ok")
