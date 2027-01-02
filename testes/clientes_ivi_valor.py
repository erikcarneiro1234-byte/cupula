"""01/01/2027 (Bika, Ivibet: "não seguiu a %" e "não deu like"): com odd menor que a da tip, a calculadora só diminui o valor, nunca
passa do que a tip mandou; e a aposta da Ivibet leva o post da tip para o 👍/👎. Nada de Telegram nem de casa de verdade.
Uso: python testes/clientes_ivi_valor.py"""
import ast, asyncio, json, re, sqlite3, sys, tempfile, time, types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
(TMP / "chasing").mkdir(); (TMP / "menor").mkdir()
sys.modules["chasing_ponte"] = types.SimpleNamespace(item=lambda p: ({"jogo": p["achado"]["jogo"], "mercado": "m", "odd": p["achado"]["odd"]}, None))


def pega(arq, quer, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in quer or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in quer)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


def db():
    c = sqlite3.connect(TMP / "x.db"); c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("create table apostas(id integer primary key, cliente integer, quando real, post text, tipster text, casa text, jogo text, pick text, odd real, u real, valor real, modo text, status text, msg text, unique(cliente, post))")
CP = pega("robo/coco_ponte.py", {"_num", "unidades", "_unid_canal"}, {"re": re})
PX = pega("ivibet_peixe.py", {"peixe_u"}, {})
AD, AGUAS, GIRINO = -1003859161625, -1002455542600, -1003939908146
CLI = {"id": 5, "canais": [AD, AGUAS, GIRINO], "tipsters": ["cacador_ad", "aguas", "girino"], "cfg": {"modo": "real"}}
IDAS = []
NS = pega("clientes/robo_cli.py", {"volta_ivi", "_porque_menor", "_post_ivi", "_u_do_post", "IVI_TOPICO", "IVI_GRUPO", "CANAL_TIPSTER"},
          {"re": re, "json": json, "time": time, "db": db, "POSTS": TMP / "p.json", "CUPULA": 1, "IVI_FILA": TMP / "chasing", "IVI_MENOR": TMP / "menor",
           "CP": types.SimpleNamespace(unidades=CP["unidades"]), "FI": types.SimpleNamespace(esporte=lambda e: e), "clientes_ligados": lambda: [CLI],
           "decidir": lambda cli, cands, tip, tk=None: ("fila", round(cands[0][1]["u"] * 50, 2), "ivibet", "⏳ indo na Ivibet", dict(cands[0][1])),
           "_tarefa": lambda x: None, "_avisa_falta": lambda *a: None, "_rodar": lambda cli, aid, conta, t, v: IDAS.append((t, v)), "_tip_espera": lambda *a: None, "_guarda_perdida": lambda *a, **k: None, "_na_mao": lambda *a: None})
TUDO, N = [], [0]


def ver(nome, certo, extra=""):
    TUDO.append(bool(certo)); print("ok  " if certo else "ERRO", nome, "" if certo else extra)


def roda(nome, canal, texto, stake, ivi, justa, u=None):
    """u=None: odd menor (valor da calculadora, como no ivibet_peixe._fila_menor)."""
    IDAS.clear(); N[0] += 1; n = N[0]
    (TMP / "p.json").write_text(json.dumps({f"{canal}:{n}": {"texto": texto}}), encoding="utf-8")
    p = {"chave": f"{nome}:{n}", "origem": nome, "tip": {"casa": "Stake", "odd": stake, "times": ["A", "B"]}, "achado": {"jogo": "A x B", "odd": ivi},
         "u": u or PX["peixe_u"](justa, ivi), "odd_min": round(justa * 1.02, 3), **({} if u else {"menor": True})}
    (TMP / ("chasing" if u else "menor") / f"{n}.json").write_text(json.dumps(p), encoding="utf-8")
    asyncio.run(NS["volta_ivi"](EST))
    with db() as c:
        return (IDAS[0] if IDAS else None), dict(c.execute("select * from apostas order by id desc limit 1").fetchone())


EST = {"ivi_ini": 1}
i, r = roda("Caçador American Dream", AD, "🏠 Stake.com\n🏷 1.74\n💰 0,75u\nOdd justa: 1.675", 1.74, 1.73, 1.675)
ver("caso do Bika: vai no 0,75% da tip (R$ 37,50), não em 1,12%", i and i[1] == 37.5 and r["u"] == 0.75, (i, r))
ver("  ... o recibo diz que foi no valor da tip", i and "valor da tip (0,75%)" in i[0]["nota"] and "calculadora" not in i[0]["nota"], i)
ver("  ... e leva o post para o 👍", i and i[0]["_post"] == f"{AD}:1", i)
i, r = roda("Peixe Águas", AGUAS, "🏠 Stake\n💰 US$21 (R$120,00)\n🛑 1,20%\nOdd justa: 1.681", 1.74, 1.72, 1.681)
ver("odd menor com a calculadora abaixo da tip: continua diminuindo", i and r["u"] == PX["peixe_u"](1.681, 1.72) < 1.2 and "calculadora do Peixe" in i[0]["nota"], (i, r))
i, r = roda("Peixe Girino", GIRINO, "🏠 Stake\n💰 R$ 5,00\n🛑 0,50%", 1.9, 1.88, 1.75)
ver("Girino (unidade R$10): teto de 0,50%", r["u"] == 0.5, r)
i, r = roda("Peixe Águas", AGUAS, "🏠 Stake\nsem valor", 1.74, 1.73, 1.675)
ver("não leu o valor da tip: não aposta e diz por quê", not i and r["status"] == "sem_casa" and "sem o valor" in r["msg"], (i, r))
i, r = roda("Caçador American Dream", AD, "💰 0,75u", 1.74, 1.78, 1.675, u=0.75)
ver("odd igual ou maior: valor da tip, sem nota, com 👍", i and r["u"] == 0.75 and not i[0].get("nota") and i[0]["_post"], (i, r))
CLI["canais"] = []
i, r = roda("Caçador American Dream", AD, "💰 0,75u", 1.74, 1.78, 1.675, u=0.75)
ver("cliente fora do canal: aposta sem tentar o 👍", i and i[0]["_post"] is None, i)
print(f"{sum(TUDO)} de {len(TUDO)}")
sys.exit(0 if all(TUDO) else 1)
