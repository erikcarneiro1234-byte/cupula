"""30/12: casa que barra o login (99play, verificação de segurança) -> o robô só avisa a tip com o link. Sem banco, sem Telegram.
Uso: python testes/clientes_casa_barrou.py"""
import ast
import asyncio
import re
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "clientes"))


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / "clientes" / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


A = types.SimpleNamespace(NOME={"99play": "99play", "betou": "Betou"}, base=lambda k: k.split("~")[0], nome=lambda k: k)
ns = pegar("robo_cli.py", {"decidir", "_filtrar", "_lim_tip", "_na_mao", "unidade_de", "CASA_SITE"},
           {"FI": __import__("filtros"), "A": A, "MP": types.SimpleNamespace(ativo=lambda c: True), "TG": types.SimpleNamespace(TIPSTER={"aguas": "Peixe"}), "asyncio": asyncio, "re": re})
enviados = []
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, txt: enviados.append((cid, txt)))
pn = pegar("painel.py", {"_BARROU", "_DENTRO"}, {"re": re})

cli = {"id": 5, "casas_ok": set(), "casas_off": set(), "casas_barradas": {"99play"}, "cfg": {"unidade": 50, "teto": 200, "modo": "real"}}
t = {"jogo": "A x B <1>", "pick": "Mais de 2,5", "odd": 1.9, "u": 2, "link": "https://99play.io/x?a=1&b=2"}
st, v, casa, msg, _ = ns["decidir"](cli, [("99play", t)], None, "aguas")
rs = [("barrada: não aposta e marca para avisar", st == "sem_casa" and msg.startswith("🛡️"))]
st2, _, _, msg2, _ = ns["decidir"](dict(cli, casas_barradas=set()), [("99play", t)], None, "aguas")
rs.append(("só não conectada: como antes", st2 == "sem_casa" and "não está conectada" in msg2))
asyncio.run(ns["_na_mao"](cli, "99play", t, "aguas"))
asyncio.run(ns["_na_mao"](cli, "99play", dict(t, link=None, u=9), "superodds", 50))
rs.append(("aviso com valor e link", "R$ 100,00" in enviados[0][1] and 'href="https://99play.io/x?a=1&amp;b=2"' in enviados[0][1] and "&lt;1&gt;" in enviados[0][1]))
rs.append(("limite da superodd e site da casa", "R$ 50,00" in enviados[1][1] and "https://99play.io/sports" in enviados[1][1]))
B = lambda x: bool(pn["_BARROU"].search(x) and not pn["_DENTRO"].search(x))
rs.append(("painel reconhece o bloqueio", B("Entrar\nVerification failed\nTroubleshoot") and B("Just a moment...") and not B("Saldo R$ 10,00") and not B("Entrar Cadastre-se")))
for n, ok in rs:
    print("ok  " if ok else "ERRO", n)
print(f"{sum(o for _, o in rs)} de {len(rs)}")
sys.exit(0 if all(o for _, o in rs) else 1)
