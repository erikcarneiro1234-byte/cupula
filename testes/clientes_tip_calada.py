"""01/01/2027 (Bika, Thunderpick: "não falou nem que pegou, nem que não pegou"): tip de casa ligada que o robô não consegue levar tem linha no
painel e aviso; link que não veio é procurado no post do Telegram. Nada de Telegram nem de casa de verdade.
Uso: python testes/clientes_tip_calada.py"""
import ast, asyncio, base64, json, re, sqlite3, sys, tempfile, time, types
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "robo"), str(RAIZ / "clientes")]
for m in ("config", "requests"):
    sys.modules.setdefault(m, types.SimpleNamespace(TRACK_USUARIO=1))
import onewin_ponte as OP   # noqa: E402
import vigia as VG   # noqa: E402


def pega(arq, quer, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in quer or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in quer)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


AP = pega("clientes/apostador.py", {"_ler_tp", "_tp_chave", "_tp_sels", "_tp_pernas", "_tp_hc", "base"}, {"re": re, "json": json, "OP": OP, "CP": OP.CP})


def candidatos(tx):   # como no apostador.candidatos, só com a Thunderpick
    t = AP["_ler_tp"](tx)
    return ([("thunderpick", t)] if t and not t.get("esperar") else []), bool(t and t.get("esperar"))


TMP = Path(tempfile.mkdtemp())


def db():
    c = sqlite3.connect(TMP / "x.db")
    c.row_factory = sqlite3.Row
    return c


AV, TAREFAS, LIDOS, LINKS = [], [], [], []
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, tx, *a: AV.append((cid, tx)))


async def links_msg(cid, canal, mid):
    LIDOS.append(mid)
    return list(LINKS)


async def nada(*a):
    AV.append(("outra", a))
CLI = {"id": 5, "casas_ok": ["thunderpick", "1win"], "casas_off": [], "canais": [-1003939908146], "tipsters": [], "casas_barradas": [], "cfg": {"modo": "real", "teto": 1000}}
CLS = [CLI]
NS = pega("clientes/robo_cli.py", {"volta", "_busca_link", "_avisa_nao_pegou", "BUSCA_LINK", "_LINKS", "ESPERA_LINK", "ler_tip", "CASA_RX", "NOME", "CANAL_TIPSTER", "decidir"},
          {"re": re, "json": json, "time": time, "datetime": datetime, "asyncio": asyncio, "db": db, "POSTS": TMP / "p.json", "clientes_ligados": lambda todos=False: CLS, "_tarefa": TAREFAS.append,
           "A": types.SimpleNamespace(candidatos=candidatos, base=AP["base"], NOME={"thunderpick": "Thunderpick"}), "TG": types.SimpleNamespace(links_msg=links_msg, ligado=lambda c: True, TIPSTER={"girino": "Girino"}),
           "FI": types.SimpleNamespace(esportes_do_post=lambda t: [], limite_do_post=lambda t: None), "MP": types.SimpleNamespace(ativo=lambda c: True), "unidade_de": lambda cf, tk: 50,
           "clones_com": lambda *a: [], "clones": lambda c: [], "_filtrar": lambda cf, c: (c, "", None), "_deslike": nada, "_tip_espera": nada, "_guarda_perdida": lambda *a, **k: None, "_na_mao": nada, "_avisa_falta": nada, "_rodar": nada})
TUDO = []


def ver(nome, certo, extra=""):
    TUDO.append(bool(certo))
    print("ok  " if certo else "ERRO", nome, "" if certo else extra)


def link(n, jogos=()):   # sem os jogos, a múltipla fica ilegível
    s = base64.urlsafe_b64encode(json.dumps([{"m": "ML", "s": "A", "b": "", "e": e} for e in jogos] or [{"m": "ML", "s": "A", "b": ""}] * n).encode()).decode().rstrip("=")
    return f"https://go.thunder.partners/visit/?landingPage=https%3A%2F%2Fthunderpick.io%2Fmatch%2F123%3Fpeixe%3Dh.{s}"


def post(casa, jogo, pick, us=()):
    return f"🏠 {casa}\n🆚 {jogo}\n📌 {pick}\n🏷 1.91\n🛑 1,00%\n" + "\n".join(us)


async def roda(texto, idade, est, links=()):
    AV.clear(); TAREFAS.clear(); LIDOS.clear(); LINKS[:] = links
    (TMP / "p.json").write_text(json.dumps({"-1003939908146:9": {"canal": -1003939908146, "id": 9, "texto": texto, "data": (datetime.now(timezone.utc) - timedelta(seconds=idade)).isoformat()}}))
    await NS["volta"](est)
    for c in list(TAREFAS):
        await c
    with db() as c:
        return [dict(r) for r in c.execute("select * from apostas")]


def novo():
    NS["_LINKS"].clear()
    with db() as c:
        c.execute("drop table if exists apostas")
        c.execute("create table apostas(id integer primary key, cliente integer, quando real, post text, tipster text, casa text, jogo text, pick text, odd real, u real, valor real, modo text, status text, msg text, unique(cliente, post))")
    return {"vistos": {}}


async def main():
    dupla = post("Thunderpick", "Jiaozuo x Zhangjiakou / Shanghai x Yantai", "Jiaozuo / Shanghai", [link(2)])
    r = await roda(dupla, 5, novo())
    ver("múltipla ilegível da Thunderpick: linha no painel com o motivo", len(r) == 1 and r[0]["casa"] == "thunderpick" and "múltipla" in r[0]["msg"] and r[0]["status"] == "sem_casa", r)
    ver("  ... e um aviso só, com valor e link", len(AV) == 1 and "não peguei essa" in AV[0][1] and "R$ 50,00" in AV[0][1] and "go.thunder.partners" in AV[0][1], AV)
    foi = []
    NS["decidir"], velho = lambda cli, cands, tip, tk=None: (foi.append(cands), ("fila", 50, cands[0][0], "⏳", dict(cands[0][1])))[1], NS["decidir"]
    r = await roda(dupla.replace(link(2), link(2, ("123", "124"))), 5, novo())
    NS["decidir"] = velho
    ver("01/01: múltipla com o link inteiro vai para a casa", len(r) == 1 and r[0]["status"] == "fila" and [x["e"] for x in foi[0][0][1]["tps"]] == ["123", "124"], r)
    CLI["casas_ok"] = ["1win"]
    r = await roda(dupla, 5, novo())
    ver("cliente sem a casa ligada: sem aviso", not AV and len(r) == 1, AV)
    CLI["casas_ok"] = ["thunderpick", "1win"]
    CLI["cfg"]["pausado"] = True
    await roda(dupla, 5, novo())
    ver("robô pausado: sem aviso", not AV, AV)
    CLI["cfg"].pop("pausado")
    sem = post("Thunderpick", "Portland x Edmonton", "Portland - Vencedor")
    est = novo()
    r = await roda(sem, 20, est)
    ver("sem link há 20 s: espera quieto", not r and not AV and not LIDOS)
    r = await roda(sem, 70, est)
    ver("sem link há 70 s: lê o post no Telegram uma vez", not r and LIDOS == [9])
    r = await roda(sem, 90, est)
    ver("  ... e não fica lendo toda hora", not r and not LIDOS)
    await roda(sem, 250, est, [link(1), "https://t.me/x"])
    ver("  ... lê de novo aos 4 min e acha", LIDOS == [9])
    NS["decidir"], velho = lambda cli, cands, tip, tk=None: ("fila", 50, cands[0][0], "⏳", dict(cands[0][1])), NS["decidir"]
    r = await roda(sem, 260, est)
    NS["decidir"] = velho
    ver("  ... e a tip vai para a casa", len(r) == 1 and r[0]["status"] == "fila" and r[0]["casa"] == "thunderpick", r)
    est = novo()
    r = await roda(sem, 610, est)
    ver("o link não veio em 10 min: linha na casa certa e aviso", len(r) == 1 and r[0]["casa"] == "thunderpick" and "não chegou" in r[0]["msg"] and sum("não peguei essa" in str(a[1]) for a in AV) == 1, (r, AV))
    r = await roda(post("Captainsbet", "A x B", "A - Vencedor"), 5, novo())
    ver("casa que o robô não faz: sem aviso", not AV, AV)
    print(f"{sum(TUDO)} de {len(TUDO)}")
    sys.exit(0 if all(TUDO) else 1)

asyncio.run(main())
