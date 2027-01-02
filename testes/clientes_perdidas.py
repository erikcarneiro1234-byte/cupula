"""01/01/2027 (Victor: "desliga para dormir, acorda e vê"): tips que chegaram com o robô pausado -> lista na volta, toque, aposta.
Roda o robô de verdade (volta, decidir, volta_perdidas, bot) com banco, posts, Telegram e casa de mentira. Uso: python testes/clientes_perdidas.py"""
import asyncio, json, sys, tempfile, time, types
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "robo"), str(RAIZ / "clientes")]
for m in ("config", "requests", "telegram_cli", "pagamento"):
    sys.modules[m] = types.SimpleNamespace()
sys.modules["config"].TRACK_USUARIO = 1
import vigia as VG   # noqa: E402
import perdidas as PD   # noqa: E402

TMP = Path(tempfile.mkdtemp())
AP = types.ModuleType("apostador")
AP.__dict__.update(base=lambda k: str(k or "").split("~")[0], nome=lambda k: {"thunderpick": "Thunderpick", "1win": "1win"}.get(k, k), NOME={"1win": "1win"}, n_conta=lambda k: 1, SO_URL={}, EV_CASAS=(),
                   MULTI_LIVRE=set(), tem_so=lambda *a: None, CP=types.SimpleNamespace(_total_aporte=lambda t: None, unidades=lambda t: 1))
sys.modules["apostador"] = AP
sys.modules.setdefault("login_casa", types.SimpleNamespace()); sys.modules.setdefault("sessao", types.SimpleNamespace())
import robo_cli as R   # noqa: E402
import bot_cli as B   # noqa: E402

R.DB = B.DB = TMP / "c.db"; R.POSTS = TMP / "p.json"; R.EV_LISTA = TMP / "ev.json"; R.TRACK = TMP / "t.json"; R.SO_FEED = TMP / "so.json"; R.PASTA = TMP
R.TRACK.write_text("{}"); R.EV_LISTA.write_text('{"itens": []}')
ENV, APOSTAS, LIKES, TUDO = [], [], set(), []
B.tg = lambda met, **d: (ENV.append((met, d)), {"ok": True, "result": {"message_id": 1}})[1]


def candidatos(tx):   # leitor de mentira: casa 1win, campos do post
    tip = R.ler_tip(tx)
    return ([("1win", {"jogo": tip["jogo"], "pick": tip["pick"], "odd": tip["odd"], "u": tip["u"], "aporte": "APORTE" in tx})] if tip else []), False


AP.candidatos = candidatos


async def reagiu(cid, canal, mid, e="👍"):
    return f"{canal}:{mid}" in LIKES
R.TG = types.SimpleNamespace(ligado=lambda c: True, reagiu=reagiu, TIPSTER={"girino": "Girino"}, quem=lambda c: None)
R.MP = types.SimpleNamespace(ativo=lambda c: True)


async def rodar(cli, aid, casa, t, valor):
    APOSTAS.append((t["pick"], valor, t.get("_queda"), t.get("_post")))
    with R.db() as c:
        c.execute("update apostas set status='feita' where id=?", (aid,))
R._rodar = rodar

CANAL = -1003939908146
with R.db() as c:
    c.execute("create table clientes(id integer primary key, nome text, telegram text, plano text, chave text, admin integer, criado real, pago_ate text, config text, grupos text, tg_chat text, proxy text)")
    c.execute("create table casas(cliente integer, casa text, estado text, liberada integer, proxy text)")
    c.execute("create table eventos(quando real, cliente integer, texto text)")
    c.execute("insert into clientes(id,nome,plano,admin,config,grupos,tg_chat) values(5,'x','pro',0,?,?,'77')",
              (json.dumps({"modo": "real", "unidade": 10, "lim_dia": 0}), json.dumps({"tg": [{"id": CANAL, "tipster": "girino"}]})))
    c.execute("insert into casas values(5,'1win','ok',1,null)")
R.criar()


def ver(nome, certo, extra=""):
    TUDO.append(bool(certo)); print("ok  " if certo else "ERRO", nome, "" if certo else repr(extra))


def conf(**k):
    with R.db() as c:
        cf = json.loads(c.execute("select config from clientes").fetchone()[0]); cf.update(k)
        c.execute("update clientes set config=?", (json.dumps(cf),))


def toca(d):
    B.toque({"id": "q", "data": d, "message": {"chat": {"id": 77}, "message_id": 9}})


N = [0]


def post(pick, horas=5, u="1,00", idade=60, jogo=None, extra=""):
    N[0] += 1
    h = datetime.now(PD.BRT) + timedelta(hours=horas) if horas is not None else None
    return f"{CANAL}:{N[0]}", {"canal": CANAL, "id": N[0], "data": (datetime.now(timezone.utc) - timedelta(seconds=idade)).isoformat(),
                               "texto": f"{extra}🏠 1win\n🆚 {jogo or f'Time {N[0]} x B'}\n⚽️ Futebol\n📌 {pick}\n🏷 2.00\n🛑 {u}%\n" + (f"📆 {h:%d/%m/%Y %Hh%M}" if h else "")}


EST = {"vistos": {}}


async def chega(*ps):
    R.POSTS.write_text(json.dumps(dict(ps))); await R.volta(EST); await R.volta_perdidas()


async def volta():
    """tira da pausa pelo botão do bot, como o cliente, e deixa o robô dar uma volta"""
    ENV.clear(); APOSTAS.clear(); toca("p"); await R.volta_perdidas(); await fim()


async def fim():
    while R._TAREFAS:
        await asyncio.gather(*list(R._TAREFAS), return_exceptions=True)


lista = lambda: next(((d["text"], d["reply_markup"]["inline_keyboard"]) for m, d in ENV if m == "sendMessage" and "Enquanto você" in d["text"] and d.get("reply_markup")), (None, None))


def envelhece():
    with R.db() as c:
        c.execute("delete from apostas"); c.execute("delete from perdidas")


async def main():
    f = lambda s, a="2027-01-01T12:00": PD.hora_do_post(s, datetime.fromisoformat(a).replace(tzinfo=PD.BRT).timestamp())
    br = lambda *a: datetime(*a, tzinfo=PD.BRT).timestamp()
    ver("hora: 30/12/2026 15h30", f("📆 30/12/2026 15h30") == br(2026, 12, 30, 15, 30))
    ver("hora: sem ano, dois pontos", f("x\n📆 02/01 às 20:05") == br(2027, 1, 2, 20, 5))
    ver("hora: 31/12 sem ano lido em 01/01", f("📆 31/12 21h") == br(2026, 12, 31, 21))
    ver("hora: 01/01 sem ano lido em 31/12", f("📆 01/01 21h", "2026-12-31T22:00") == br(2027, 1, 1, 21))
    ver("hora: só a data = não sei", f("📆 02/01/2027") is None)
    ver("hora: múltipla = a primeira", f("📆 02/01/2027 20h\n📆 02/01/2027 18h15") == br(2027, 1, 2, 18, 15))

    ver("hora: múltipla na mesma linha = a primeira", f("📆 02/01/2027 20h00 / 02/01/2027 18h15\n🏆") == br(2027, 1, 2, 18, 15))
    ver("hora: 📆 vazio = não sei", f("📆\n🏆\nOdd justa: 1.55") is None)

    conf(pausado=True)
    await chega(post("A"), post("B", horas=-1), post("C", horas=None), post("D"))
    ver("pausado: não manda nada nem aposta", not APOSTAS and not ENV)
    await volta()
    tx, bt = lista()
    ver("na volta: mostra A e D com o total", tx and "Chegaram 2" in tx and "R$ 20,00" in tx and "1 já começou" in tx and "1 sem a hora" in tx, ENV)
    ver("na volta: não aposta sem o toque", not APOSTAS)
    sim = bt[0][0]["callback_data"]
    LIKES.add(f"{CANAL}:4")
    toca(sim); await R.volta_perdidas(); await fim()
    ver("tocou em Pegar: aposta a A com a queda de 5% e o post", APOSTAS == [("A", 10.0, 5.0, f"{CANAL}:1")], APOSTAS)
    ver("👍 na D = não repete, e avisa", any("não peguei" in d.get("text", "") and "D" in d["text"] for _, d in ENV))
    APOSTAS.clear(); toca(sim); await R.volta_perdidas(); await fim()
    ver("tocar duas vezes não aposta de novo", not APOSTAS)

    envelhece(); conf(pausado=True)
    await chega(post("E")); await volta()
    nao = lista()[1][0][1]["callback_data"]; toca(nao); toca(nao.replace(":n:", ":s:")); await R.volta_perdidas(); await fim()
    ver("deixou passar: nada, nem tocando em Pegar depois", not APOSTAS)

    envelhece(); conf(pausado=True)   # 📆 vazio (NBA do Águas): a hora vem da lista do AutoTracker
    R.EV_LISTA.write_text(json.dumps({"itens": [{"jogo": "Detroit Pistons x Orlando Magic", "inicio": (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()}]}))
    await chega(post("M", horas=None, jogo="Detroit Pistons x Orlando Magic")); await volta()
    ver("sem hora no post: usa a da lista de jogos", lista()[0] and "Chegou 1 tip" in lista()[0], ENV)

    envelhece(); conf(pausado=True, perdidas="sozinho", perdidas_queda=2)
    await chega(post("F")); await volta(); await R.volta_perdidas(); await fim()
    ver("sozinho: pega sem perguntar, com a % dele", [a[:3] for a in APOSTAS] == [("F", 10.0, 2.0)] and lista()[1] is None, APOSTAS)

    envelhece(); conf(pausado=True, perdidas="nao")
    await chega(post("G")); await volta()
    ver("não pegar: nada guardado e nenhum aviso", not APOSTAS and lista() == (None, None))

    envelhece(); conf(pausado=True, perdidas="perguntar")
    await chega(*[post(f"T{i}", u="3,00") for i in range(5)]); await volta()
    ver("no máximo 10u por vez", "Chegaram 3" in lista()[0] and "2 passariam do total de 10u" in lista()[0], lista()[0])

    envelhece(); conf(pausado=True, lim_dia=25)
    await chega(*[post(f"L{i}") for i in range(3)]); await volta()
    ver("respeita o limite do dia", "Chegaram 2" in lista()[0] and "1 passaria do seu limite" in lista()[0], lista()[0])
    conf(lim_dia=0)

    envelhece(); conf(pausado=True)
    await chega(post("H", jogo="Z x Y"), post("H", jogo="Z x Y")); await volta()
    ver("a mesma tip em dois posts = uma vez", "Chegou 1 tip" in lista()[0], lista()[0])

    envelhece(); conf(pausado=True)
    await chega(post("I")); await volta(); sim = lista()[1][0][0]["callback_data"]
    conf(pausado=True); toca(sim); await R.volta_perdidas(); await fim()
    ver("pausado de novo: o Pegar não aposta", not APOSTAS)
    conf(pausado=False); toca(sim)
    with R.db() as c:
        c.execute("update perdidas set ok=ok-7200")
    await R.volta_perdidas(); await fim()
    ver("ok de 2 h atrás não vale mais", not APOSTAS)

    envelhece(); conf(pausado=True)
    await chega(post("J"))
    with R.db() as c:
        c.execute("update perdidas set quando=quando-13*3600")
    await volta()
    ver("tip de mais de 12 h fica de fora", lista()[1] is None and not APOSTAS)

    envelhece(); conf(pausado=False)
    with R.db() as c:   # linhas de pausas de antes da instalação
        c.execute("insert into apostas(cliente,quando,post,status,msg) values(5,?,'x:1','parado','robô pausado por você')", (time.time(),))
    ENV.clear(); await R.volta_perdidas(); await fim()
    ver("instalação: pausa antiga não gera nada", not ENV and not APOSTAS)

    envelhece(); conf(pausado=True)
    await chega(post("K")); await volta(); sim = lista()[1][0][0]["callback_data"]
    with R.db() as c:
        c.execute("update apostas set quando=quando-86400")
    toca(sim); await R.volta_perdidas(); await fim()
    ver("tip de ontem conta no limite de hoje", R.ja_hoje(5) == 10.0, R.ja_hoje(5))
    envelhece(); conf(pausado=True, contas_modo="cheio"); AP.MULTI_LIVRE.add("1win")
    with R.db() as c:
        c.execute("insert into casas(cliente,casa,estado,liberada,ativa) values(5,'1win~2','ok',1,1)")
    await chega(post("P")); await volta(); toca(lista()[1][0][0]["callback_data"]); await R.volta_perdidas(); await fim()
    ver("duas contas: uma ida em cada, 👍 só na primeira", len(APOSTAS) == 2 and [bool(a[3]) for a in APOSTAS] == [True, False], APOSTAS)
    envelhece(); conf(pausado=False, contas_modo="partes")
    with R.db() as c:
        c.execute("delete from casas where casa='1win~2'")
    R.POSTS.write_text(json.dumps(dict([post("N")]))); await R.volta(EST); await fim()
    ver("rodando normal: tip nova vai direto, sem a % da pausa", APOSTAS[-1][0] == "N" and APOSTAS[-1][2] is None, APOSTAS)
    print(sum(TUDO), "de", len(TUDO)); sys.exit(not all(TUDO))

asyncio.run(main())
