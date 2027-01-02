"""31/12 (Victor: vigia que resolve): tenta de novo só o que parou ANTES do clique; depois do clique nunca repete nem vai para a ALT.
Sem casa, sem Telegram, banco de mentira. Uso: python testes/clientes_vigia.py"""
import ast
import asyncio
import contextvars
import json
import math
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
import filtros as FI   # noqa: E402
import vigia as VG     # noqa: E402

BD = Path(tempfile.mkdtemp()) / "c.db"


def db():
    c = sqlite3.connect(BD)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("create table apostas(id integer primary key, cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg, unique(cliente, post))")
    VG.criar(c)

n = 0


def ok(nome, cond, extra=""):
    global n
    n += 1
    print("ok " if cond else "FALHOU", nome, "" if cond else extra)
    assert cond, nome


# ------------------------------------------------ separação dos erros (textos reais do robô)
T = lambda x, c=False: VG.tipo(x, c)
for x in ("erro abrindo a casa: Error('Page.goto: net::ERR_FAILED at https://1win.com')", "não li o saldo — não apostei", "o bilhete ficou com 0 seleções — limpei",
          "ℹ️ faltavam R$ 20.00: a X só aceitou R$ 50.00 · não li a odd no bilhete", "a janela de conexão dessa casa está aberta no painel",
          "não li o saldo da carteira (vazio) — a conta pode ter desconectado — não apostei"):
    ok("passageiro: " + x[:50], T(x) == "passageiro" and VG.espera(x, False, 0) == 30 and VG.espera(x, False, 2) is None, T(x))
    ok("  ... depois do clique nunca repete", VG.espera(x, True, 0) is None)
for x in ("a 1win não está logada (conecte de novo no painel) — não apostei", "💸 saldo R$ 3,00, precisa de R$ 50,00", "a Bullsw está deslogada"):
    ok("cliente: " + x[:50], T(x) == "cliente" and VG.espera(x, False, 0) is None, T(x))
for x in ("odd no bilhete 1.5 abaixo do mínimo 1.600 — não peguei", "a odd mudou na hora — não apostei", "essa superodd não está mais na casa — não apostei",
          "mercado suspenso na 1win agora", "🚫 a Betou limitou esse jogo a R$ 5,00 (pedi R$ 50,00) — pulei"):
    ok("mercado: " + x[:50], T(x) == "mercado" and VG.espera(x, False, 0) is None, T(x))
for x in (VG.CAIU, "a Thunderpick não confirmou em 20 s — CONFIRA NA CASA (pode ter entrado)", "o robô reiniciou no meio — confira na casa",
          "travou no bilhete por 7 min e parei — CONFIRA NA CASA (pode ter entrado)", "cliquei em APOSTA mas não achei a aposta em AS MINHAS APOSTAS. CONFIRA NA IVIBET (contei como feita)."):
    ok("dúvida: " + x[:50], T(x) == "duvida" and VG.espera(x, False, 0) is None and VG.duvidosa(x), T(x))
for x in ("🛡️ a Betako pediu a verificação/bloqueou a entrada — não tentei", "não achei o botão de X : Y na página do jogo", "a Betou ainda não tem proxy próprio", "não li a odd da tip — não apostei"):
    ok("defeito (não repete): " + x[:50], T(x) == "defeito" and VG.espera(x, False, 0) is None, T(x))
ok("o mesmo defeito em outro jogo = a mesma chave", VG.chave("betou~2", "❌ o bilhete mostra valor 10 e eu pus 50.00 — não apostei") == VG.chave("betou", "o bilhete mostra valor 7,5 e eu pus 20.00 — não apostei"))

# ------------------------------------------------ o caminho inteiro
arv = ast.parse((RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8"))
quer = {"ja_tem", "em_duvida", "ja_apostado", "ja_hoje", "_chave_linha", "texto_claro", "_lim_tip", "_rodar", "_INCERTO", "_duvidosa", "TXT_CONFERINDO", "_plano_alt", "_filtrar", "_desistir", "_outra_igual", "_porque_nao", "_ini_ts", "_de_novo", "BRT", "saldo_estranho", "_SALDO_DUVIDA"}
arv.body = [x for x in arv.body if getattr(x, "name", None) in quer or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", None) in quer)]
AVISOS, FEZ, EMO, FILA, REABRIU, ALTS = [], [], [], [], [], []
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, txt, *a: AVISOS.append(txt) or 1)
CLIQUE = contextvars.ContextVar("c")
ROT, EST = [], {}


async def executar(cli, casa, t, valor, real):
    FEZ.append((casa, valor))
    p = ROT.pop(0)
    if p.get("clica"):
        CLIQUE.get()["c"] = True
    if p.get("faz"):
        p["faz"]()
    if p.get("cai"):
        raise RuntimeError("Target page, context or browser has been closed")
    return p.get("ok", False), p.get("msg", ""), p.get("odd", 2.0), ""


async def nada(*a, **k):
    return None


async def saldo_depois(*a):
    return ""


async def reagiu(*a):
    return EST.get("like", False)


async def conferir_erro(cli, casa, valor, desde):
    EST["conf"] = EST.get("conf", 0) + 1
    return EST.get("foi")


async def curtir(cid, canal, mid, emo="👍"):
    EMO.append(emo)


async def reabrir(cli, casa):
    REABRIU.append(casa)


A = types.SimpleNamespace(CLIQUE=CLIQUE, base=lambda k: str(k or "").split("~")[0], nome=str, NOME={}, executar=executar, conferir_erro=conferir_erro, saldo_esquece=lambda *a: None, saldo_de=lambda *a: None, foto=nada, reabrir=reabrir)
CONF = []   # conferências pedidas
ns = {"_conferir_guarda": lambda *a: None, "_conferir_depois": lambda *a: CONF.append(a) or nada(), "re": re, "FI": FI, "VG": VG, "math": math, "time": time, "json": json, "db": db, "A": A, "asyncio": asyncio, "datetime": datetime, "timedelta": timedelta, "timezone": timezone,
      "nomec": lambda c, k: k, "no_stop": lambda c: EST.get("stop", False), "sem_limite_dia": lambda c: False, "MP": types.SimpleNamespace(ativo=lambda c: True),
      "TG": types.SimpleNamespace(TIPSTER={}, curtir=curtir, reagiu=reagiu), "saldo_depois": saldo_depois, "_tarefa": FILA.append, "_top_sel": lambda *a: ("", ""),
      "track_planilhar": lambda *a: FEZ.append("track"), "clientes_ligados": lambda todos=False: [EST["cli"]], "perdeu_hoje": lambda c: 0,
      "_proxima_conta": lambda *a: None}
exec(compile(arv, "robo_cli", "exec"), ns)


async def _deslike(cli, canal, mid):
    EMO.append("👎")
ns["_deslike"] = _deslike
R = types.SimpleNamespace(**ns)
VG.ESPERAS = (0.01, 0.01)


def rodar(rot, t=None, cand_alt=None, antes=None, **cfg):
    for x in (AVISOS, FEZ, EMO, FILA, REABRIU):
        x.clear()
    ROT[:] = rot
    with db() as c:
        c.execute("delete from apostas"); c.execute("delete from defeitos")
        aid = c.execute("insert into apostas(cliente, quando, post, casa, jogo, pick, valor, modo, status) values(5,?,'1:2','1win','A x B','Over',50,'real','fila')", (time.time(),)).lastrowid
    if antes:
        antes()
    cli = {"id": 5, "casas_ok": {"1win"}, "cfg": dict(unidade=100, teto=1000, lim_dia=99999, modo="real", **cfg)}
    EST["cli"] = EST.get("cli2") or cli
    tt = {"jogo": "A x B", "pick": "Over", "odd": 2.0, "u": 0.5, "_tipster": "x", "_post": "1:2", **(t or {})}

    async def tudo():
        await R._rodar(cli, aid, "1win", tt, 50)
        while FILA:
            await FILA.pop(0)
    asyncio.run(tudo())
    with db() as c:
        r = dict(c.execute("select * from apostas where id=?", (aid,)).fetchone())
        r["def"] = c.execute("select count(*) from defeitos").fetchone()[0]
    return r


def outra(status, msg="", post="9:9"):
    def f():
        with db() as c:
            c.execute("insert into apostas(cliente, quando, post, casa, jogo, pick, valor, modo, status, msg) values(5,?,?,'betou','A x B','Over',50,'real',?,?)", (time.time(), post, status, msg))
    return f


idas = lambda: [x for x in FEZ if x != "track"]
# 01/01 (Bika, 1win 11:50: leu R$ 0,00 com R$ 1.723 na conta e a casa ficou pausada)
with db() as c:
    c.execute("create table if not exists casas(cliente integer, casa text, saldo real, saldo_moeda text)")
ZERO, POUCO = "💸 saldo R$ 0.00, precisa de R$ 50,00", "💸 saldo R$ 12.00, precisa de R$ 50,00"
PAUSAS = []


async def _sd(cli, casa, ok_, real, valor, res, *a):
    PAUSAS.append("💸" in res)
    return ""
ns["saldo_depois"] = _sd


def tinha(v):
    PAUSAS.clear(); ns["_SALDO_DUVIDA"].clear()
    with db() as c:
        c.execute("delete from casas"); c.execute("insert into casas values(5,'1win',?,'R$')", (v,))
tinha(1723.5)
r = rodar([{"msg": ZERO}, {"ok": True, "msg": "aceita"}])
ok("leu zero uma vez: não pausa, lê de novo e aposta uma vez", r["status"] == "feita" and not any(PAUSAS) and len(idas()) == 2 and FEZ.count("track") == 1, (r, PAUSAS, FEZ))
tinha(0)
r = rodar([{"msg": ZERO}] * 2 + [{"msg": "parou"}])
ok("zero de verdade: a 2ª leitura confirma e aí pausa", PAUSAS[:2] == [False, True] and r["status"] == "erro", (r, PAUSAS))
tinha(1723.5)
r = rodar([{"msg": POUCO}] * 2 + [{"msg": "parou"}])
ok("antes tinha de sobra e agora pouco: confere uma vez e pausa", PAUSAS[:2] == [False, True], PAUSAS)
tinha(12)
r = rodar([{"msg": POUCO}, {"msg": "parou"}])
ok("pouco saldo e já era pouco: pausa na hora, como antes", PAUSAS[:1] == [True], PAUSAS)
ns["saldo_depois"] = saldo_depois
r = rodar([{"cai": 1}, {"ok": True, "msg": "aceita"}])
ok("a casa não abriu, na 2ª entrou: 1 aposta feita, 1 no Track, 👍 só no fim", r["status"] == "feita" and idas() == [("1win", 50)] * 2 and FEZ.count("track") == 1 and EMO == ["👍"], (r, FEZ, EMO))
ok("  ... abriu outro navegador e disse para não apostar na mão", REABRIU == ["1win"] and "Não aposte essa na mão" in AVISOS[0] and "2ª tentativa" in AVISOS[-1] and len(AVISOS) == 2, AVISOS)
r = rodar([{"cai": 1}] * 3)
ok("falhou 3 vezes: para, 2 avisos, 👎, 1 defeito anotado", r["status"] == "erro" and len(idas()) == 3 and len(AVISOS) == 2 and "Tentei 3 vezes" in AVISOS[1] and EMO == ["👎"] and r["def"] == 1 and "🔁" not in r["msg"], (r, AVISOS, EMO))
CONF.clear()
r = rodar([{"clica": 1, "cai": 1}])
ok("em dúvida: o aviso diz que está conferindo, sem 👎, e a conferência sai uma vez", AVISOS[0].startswith("⏳") and "Estou conferindo" in AVISOS[0] and not EMO and len(CONF) == 1, (AVISOS, EMO, CONF))
ok("a página caiu DEPOIS do clique: não repete, manda conferir", len(idas()) == 1 and "CONFIRA NA CASA" in r["msg"] and "Não apostei" not in AVISOS[0] and not REABRIU, (r, AVISOS))
ok("  ... e a mesma tip em outro grupo não aposta por cima", R.em_duvida(5, "A x B", "Over") and not R.em_duvida(5, "A x B", "Under"))
ok("  ... e não vai para a ALT", R._plano_alt({"id": 5}, "1win", {"_cands": [("betou", {})]}, False, VG.CAIU) is None)
r = rodar([{"clica": 1, "msg": "❌ não li o saldo — não apostei"}])
ok("qualquer texto depois do clique: não repete", len(idas()) == 1)
r = rodar([{"msg": "odd no bilhete 1.5 abaixo do mínimo 1.900 — não peguei", "odd": 1.5}])
ok("odd caiu: não repete e não é defeito", len(idas()) == 1 and r["def"] == 0 and EMO == ["👎"])
r = rodar([{"cai": 1, "faz": outra("feita")}])
ok("outra tip pegou a mesma linha enquanto esperava: não repete", len(idas()) == 1 and "por outra tip" in r["msg"], r)
r = rodar([{"cai": 1, "faz": outra("erro", VG.CAIU)}])
ok("outra tip ficou em dúvida na mesma linha: não repete", len(idas()) == 1 and "por outra tip" in r["msg"], r)
r = rodar([{"cai": 1}, {"ok": True}], antes=outra("feita", post="1:2~2"))
ok("outra conta da MESMA tip não impede", r["status"] == "feita", r)
# 31/12 (Victor): a página recarregou depois do clique -> abre de novo, olha o saldo e só repete se com certeza não entrou
EST.update(foi=False, conf=0)
r = rodar([{"cai": 1, "clica": 1}, {"ok": True}])
ok("caiu depois do clique e não entrou: tenta de novo e entra", r["status"] == "feita" and len(idas()) == 2 and EST["conf"] == 1, r)
r = rodar([{"cai": 1, "clica": 1}, {"cai": 1, "clica": 1}, {"ok": True}])
ok("caiu depois do clique 2 vezes: para na segunda", r["status"] == "erro" and len(idas()) == 2 and "não entrou" in r["msg"], r)
EST["foi"] = True
r = rodar([{"cai": 1, "clica": 1}])
ok("caiu depois do clique mas entrou: feita, sem repetir", r["status"] == "feita" and len(idas()) == 1 and "track" in FEZ, r)
EST["foi"] = None
r = rodar([{"cai": 1, "clica": 1}])
ok("caiu depois do clique e não dá para saber: CONFIRA, sem repetir", r["status"] == "erro" and len(idas()) == 1 and "CONFIRA" in r["msg"], r)

# conferir_erro de verdade (casa de mentira): só responde com o saldo lido nesta ida e se ninguém usou a conta no meio
av = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
av.body = [x for x in av.body if getattr(x, "name", None) in {"conferir_erro", "_entrou_pelo_saldo"}]


def confere(leituras, saldo=(200.0, "R$", None), usou=False, valor=50.0, casa="br365"):
    ls, nav, trava = list(leituras), {(5, casa): {"uso": 1}}, asyncio.Lock()

    async def pagina(cli, casa):
        return nav.setdefault((5, casa), {"uso": 2}) and "pg"

    async def fechar(k):
        nav.pop(k, None)

    async def saldo_agora(page, casa):
        if (v := ls.pop(0)) == "cai":
            raise RuntimeError("caiu")
        return v, v is not None
    g = {"asyncio": types.SimpleNamespace(sleep=nada, wait_for=asyncio.wait_for, Lock=asyncio.Lock), "time": time, "base": lambda k: k, "nome": str, "PLAT": {"br365": 1}, "NAV": nav,
         "TRAVAS": {(5, casa): trava}, "saldo_de": lambda *a: saldo and (saldo[0], saldo[1], saldo[2] or time.time() + 5), "fechar": fechar, "pagina": pagina,
         "_saldo_agora": saldo_agora, "_gs": lambda *a: None}
    exec(compile(av, "apostador", "exec"), g)

    async def vai():
        if usou:
            await trava.acquire()
            asyncio.get_running_loop().call_later(0.02, lambda: (nav[(5, casa)].update(uso=9), trava.release()))
        return await g["conferir_erro"]({"id": 5}, casa, valor, time.time())
    return asyncio.run(vai())


ok("saldo caiu o valor = entrou", confere([150.0]) is True)
ok("saldo igual 3 vezes = não entrou", confere([200.0] * 3) is False)
ok("caiu outro valor = não sei", confere([170.0]) is None)
ok("uma leitura falhou = não sei", confere([200.0, "cai", 200.0]) is None)
ok("sem saldo de antes = não sei", confere([200.0] * 3, saldo=None) is None)
ok("saldo de antes é velho = não sei", confere([200.0] * 3, saldo=(200.0, "R$", 1)) is None)
ok("outra tip usou a conta no meio = não sei", confere([150.0], usou=True) is None)
ok("casa sem leitura de saldo = não sei", confere([200.0] * 3, casa="thunderpick") is None)
EST["like"] = True
r = rodar([{"cai": 1}])
ok("cliente deu 👍 (pegou na mão): não repete nem dá 👎", len(idas()) == 1 and EMO == [] and "pegou na mão" in r["msg"], (r, EMO))
EST["like"] = False
VG.ESPERAS = (1.5,)
r = rodar([{"cai": 1}], t={"inicio": (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()})
VG.ESPERAS = (0.01, 0.01)
ok("o jogo começou enquanto esperava: não repete", len(idas()) == 1 and "já começou" in r["msg"], r)
EST["cli2"] = {"id": 5, "casas_ok": {"1win"}, "cfg": dict(modo="real", lim_dia=99999, pausado=1)}
r = rodar([{"cai": 1}])
ok("cliente pausou: não repete", len(idas()) == 1 and "parado" in r["msg"], r)
EST["cli2"] = {"id": 5, "casas_ok": {"1win"}, "cfg": dict(modo="real", lim_dia=40)}
r = rodar([{"cai": 1}])
ok("limite do dia: não repete", len(idas()) == 1 and "limite do dia" in r["msg"], r)
EST.pop("cli2")

# saldo/login: espera o cliente
_sono = asyncio.sleep
asyncio.sleep = lambda s, *a: _sono(min(s, 0.01))
voltas = [0]


def ligados(todos=False):
    voltas[0] += 1
    return [dict(EST["cli"], casas_ok={"1win"} if voltas[0] > 3 else set())]
ns["clientes_ligados"] = ligados
r = rodar([{"msg": "💸 saldo R$ 3,00, precisa de R$ 50,00"}, {"ok": True}])
ok("sem saldo, o cliente depositou: tenta uma vez de novo e entra", r["status"] == "feita" and len(idas()) == 2 and "resolver em até 20 min" in AVISOS[0], (r, AVISOS))
voltas[0] = 0
r = rodar([{"msg": "💸 saldo R$ 3,00, precisa de R$ 50,00"}, {"msg": "💸 saldo R$ 4,00, precisa de R$ 50,00"}])
ok("continuou sem saldo: para (não fica em volta)", len(idas()) == 2 and r["status"] == "erro" and EMO == ["👎"], (r, EMO))
voltas[0], VG.ESPERA_CLIENTE = -10 ** 6, 0.05
r = rodar([{"msg": "💸 saldo R$ 3,00, precisa de R$ 50,00"}])
ok("não resolveu a tempo: larga a tip", len(idas()) == 1 and "🔁" not in r["msg"] and EMO == ["👎"], r)

# o clique em apostar tem que estar marcado em toda casa
txt = (RAIZ / "clientes/apostador.py").read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
falta = [i + 1 for i, l in enumerate(txt) if re.search(r"await \(?(?:M|W|B|BF|IV)\.apostar\(|P\.SEL\[\"botao_apostar\"\]\)\.first\)", l) and "clicou()" not in txt[i - 1]]
ok("clicou() antes de todo clique em apostar", not falta, falta)

# a casa recusou pelo limite (clicou) e a ida com o valor menor cai antes do clique: a marca foi zerada; se cair depois, fica
pa = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
pa.body = [x for x in pa.body if getattr(x, "name", None) in {"clicou", "nao_entrou", "_aceita_menos", "_max_da_casa"} or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", None) in {"_RE_MAX", "CLIQUE"})]
na = {"re": re, "math": math, "functools": __import__("functools"), "contextvars": contextvars, "_r": lambda v: f"R$ {v:.2f}"}
exec(compile(pa, "apostador", "exec"), na)


def limite(clica2):
    d, v = {"c": False}, []

    async def _plat_lateral(page, t, brl, real, minimo):
        v.append(brl)
        if len(v) == 1 or clica2:
            na["clicou"]()
        if len(v) == 2:
            raise RuntimeError("caiu")
        return False, "a casa recusou: valor acima do limite dela (máx R$ 30.00)", 2.0, ""

    async def vai():
        na["CLIQUE"].set(d)
        try:
            await na["_aceita_menos"](_plat_lateral)(None, {}, 50, True, 1.9)
        except RuntimeError:
            pass
    asyncio.run(vai())
    return d["c"], v
ok("valor menor caiu antes do clique: sem marca", limite(False) == (False, [50, 30]), limite(False))
ok("valor menor caiu depois do clique: com marca", limite(True) == (True, [50, 30]), limite(True))

# painel: avisos e contagem (duas voltas do vigia = o mesmo número)
pv = ast.parse((RAIZ / "clientes/painel.py").read_text(encoding="utf-8"))
pv.body = [x for x in pv.body if getattr(x, "name", None) in {"_vigia_problemas", "lista_defeitos"} or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", None) == "_NAO_E_PROBLEMA")]
with db() as c:
    c.executescript("delete from apostas; delete from defeitos; drop table casas; create table casas(cliente, casa, deslogada, desl_aviso); create table alertas(quando, cliente, casa, texto, ref unique)")
    for i, (cl, post, st, msg) in enumerate([(5, "1:1", "sem_casa", "1win: não consegui ler essa tip — não apostei"), (4, "1:1", "sem_casa", "1win: não consegui ler essa tip — não apostei"),
                                             (5, "1:2", "sem_casa", "1win: não consegui ler essa tip — não apostei"), (5, "1:3", "erro", "❌ x · 🔁 tento de novo em 30 s"),
                                             (5, "1:4", "erro", "❌ não achei o botão de Gols 1 : Mais"), (5, "1:5", "erro", "❌ não achei o botão de Gols 2 : Mais"), (5, "1:6", "erro", VG.CAIU), (5, "1:7", "erro", VG.CAIU)]):
        c.execute("insert into apostas(cliente, quando, post, casa, jogo, pick, status, msg) values(?,?,?,'1win',?,'p',?,?)", (cl, time.time(), post, f"jogo {i}", st, msg))


def alerta(cid, casa, texto, ref=None):
    with db() as c:
        c.execute("insert or ignore into alertas values(?,?,?,?,?)", (time.time(), cid, casa, texto, ref))


class Para(BaseException):
    pass


def dormir(s, v=[0]):
    v[0] += 1
    if v[0] == 2:
        raise Para
np = {"re": re, "VG": VG, "db": db, "_INICIO": 0, "CASA": {"1win": {"n": "1win"}}, "base": A.base, "alerta": alerta, "nome_conta": str,
      "time": types.SimpleNamespace(time=time.time, sleep=dormir)}
exec(compile(pv, "painel", "exec"), np)
try:
    np["_vigia_problemas"]()
except Para:
    pass
with db() as c:
    al = [r["ref"] for r in c.execute("select ref from alertas")]
ok("avisos: 2 tips não lidas, 1 defeito repetido, 2 em dúvida; quem ainda vai tentar não avisa", len(al) == 5 and sum(x[0] == "l" for x in al) == 2 and sum(x[0] == "v" for x in al) == 1, al)
ok("tip não lida conta uma vez por tip", [(d["casa"], d["vezes"]) for d in np["lista_defeitos"]()] == [("1win", 2)], np["lista_defeitos"]())
print(n, "ok")
