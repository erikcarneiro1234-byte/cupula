"""31/12: siglas curtas no nome do time (USC x USC Trojans) contam como o mesmo jogo na trava do EV+. Uso: python testes/clientes_mesmo_jogo.py"""
import ast
import re
import sys
import types
import unicodedata   # noqa: F401
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
QUER = {"mesmo_jogo", "_lados", "_jogo_k", "_palavras_time", "_GENERICAS", "_sem"}


def tira(arq, quer):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [x for x in arv.body if getattr(x, "name", None) in quer or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", None) in quer)]
    return compile(arv, arq, "exec")


eva = types.ModuleType("ev_autotracker")
eva.__dict__.update(re=re, unicodedata=unicodedata)
exec(tira("robo/ev_autotracker.py", QUER), eva.__dict__)
sys.modules["ev_autotracker"] = eva
ns = {"re": re}
exec(tira("clientes/robo_cli.py", {"_mesmo_jogo"}), ns)
J = ns["_mesmo_jogo"]
for a, b, quer in (("Ole Miss Rebels x USC", "Ole Miss Rebels x USC Trojans", True), ("LSU x Alabama", "LSU Tigers x Alabama Crimson Tide", True),
                   ("PSG x Lyon", "PSG x Lyon", True), ("Ole Miss Rebels x USC", "Ole Miss Rebels x UCF Knights", False),
                   ("Manchester City x PSG", "Manchester United x PSG", False), ("Al Hilal x Al Nassr", "Al Hilal x Al Ahli", False),
                   ("USC x UCF", "UCF x USC", False)):
    r = J(a, b)
    print("ok " if r is quer else "FALHOU", a, "|", b, r)
    assert r is quer
print("7 conferências ok")
