"""31/12 (Bika, Thunderpick): verificação na conferência do painel = pergunta para a pessoa, não "a casa barrou". Sem casa e sem banco de verdade."""
import ast
import re
import sys
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
arv = ast.parse((RAIZ / "clientes/painel.py").read_text(encoding="utf-8"))
fim = next(f for c in arv.body if isinstance(c, ast.ClassDef) and c.name == "H" for f in c.body if getattr(f, "name", "") == "_janela_fim")
C, EV, DB = {}, [], []


class Cx:
    __enter__ = lambda s: s
    __exit__ = lambda s, *a: None
    execute = lambda s, q, a=(): DB.append(a)
RESP = [None]
ns = {"time": time, "DUVIDA": {}, "em_loop": lambda x, *a: x, "fechar_janela": lambda *a, **k: None, "conferir_login": lambda *a: RESP[0], "_trava": Cx(), "db": Cx,
      "base": lambda k: k, "proxy_pw": bool, "px_da": lambda *a: "", "set_casa": lambda cid, casa, **k: C.update(k), "evento": lambda c, t: EV.append(t),
      "alerta": lambda c, n, t: EV.append(t), "nome_conta": lambda k: k, "estado_cliente": lambda c: {"casas": []}, "n_conta": lambda k: 1}
exec(compile(ast.Module([fim], []), "painel", "exec"), ns)
eu = types.SimpleNamespace(_cli=lambda: {}, _json=lambda o, cod=200: (cod, o))
rs = []
RESP[0] = ("barrou", "x"); r = ns["_janela_fim"](eu, 5, "thunderpick")
rs.append(("verificação: pergunta, sem marcar bloqueio nem erro", r[0] == 200 and r[1]["duvida"] == "thunderpick" and "bloqueada" not in C and not EV and not DB and (5, "thunderpick") in ns["DUVIDA"]))
RESP[0] = (False, "não logada"); r = ns["_janela_fim"](eu, 5, "x")
rs.append(("sem login: erro como antes", r[0] == 400 and len(DB) == 1))
RESP[0] = (True, ""); r = ns["_janela_fim"](eu, 5, "x")
rs.append(("logada: conecta", r[0] == 200 and C["estado"] == "ok" and "duvida" not in r[1]))
for n, ok in rs:
    print("ok  " if ok else "ERRO", n)
sys.exit(0 if all(o for _, o in rs) else 1)
