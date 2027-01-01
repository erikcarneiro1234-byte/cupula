"""30/12 (Bika: "pegou e não avisou nem planilhou"): depois da aposta o pedido do Track e o aviso saem ANTES do 👍; 👍 travado não segura nada,
e a tarefa não é jogada fora pelo Python no meio. Sem casa, sem Telegram, sem banco. Uso: python testes/clientes_aviso_antes.py"""
import ast
import asyncio
import contextlib
import gc
import json
import re
import sys
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
fez, pend = [], []


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return types.SimpleNamespace(**ns)


async def executar(cli, casa, t, valor, real):
    await asyncio.sleep(0)
    gc.collect()
    if cli.get("nao"):
        return False, "❌ sem saldo", 2.0, ""
    return True, "a casa aceitou", 2.36, ""


async def curtir_preso(*a):   # Telegram do cliente que não responde: ninguém mais segura esta espera
    fez.append("curtir")
    await asyncio.get_running_loop().create_future()


async def saldo_depois(*a):
    return ""


@contextlib.contextmanager
def db():
    yield types.SimpleNamespace(execute=lambda *a: None)


sys.path.insert(0, str(RAIZ / "clientes"))
import contextvars   # noqa: E402
import vigia as VG   # noqa: E402
VG.anotar = lambda *a, **k: None


async def _nada(*a):
    return None
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, txt: fez.append("aviso " + txt.split("\n")[0]) or 1)
R = pegar("clientes/robo_cli.py", {"_TAREFAS", "_tarefa", "_rodar", "nomec", "_duvidosa", "TXT_CONFERINDO"},
          {"saldo_estranho": lambda *a: False, "VG": VG, "_ini_ts": lambda t: None, "_de_novo": _nada, "asyncio": asyncio, "re": re, "time": time, "json": json, "db": db, "_INCERTO": re.compile("CONFIRA"), "saldo_depois": saldo_depois,
           "A": types.SimpleNamespace(CLIQUE=contextvars.ContextVar("c"), foto=_nada, executar=executar, nome=lambda c: "CocoBet", base=str), "_plano_alt": lambda *a: None, "_proxima_conta": lambda *a: None, "_lim_tip": lambda t: None, "FI": types.SimpleNamespace(odd_min=lambda *a: None), "texto_claro": lambda r, o=None: r, "_top_sel": lambda *a: ("", ""),
           "TG": types.SimpleNamespace(curtir=curtir_preso, TIPSTER={}), "track_planilhar": lambda *a: fez.append("track")})
erros = 0


def ver(nome, certo):
    global erros
    erros += not certo
    print("ok  " if certo else "ERRO", nome, "" if certo else fez)


async def main():
    cli = {"id": 5, "cfg": {"modo": "real"}}
    R._tarefa(R._rodar(cli, 1, "cocobet", {"_post": "1:2", "pick": "x", "jogo": "a x b"}, 50))
    await asyncio.sleep(0.3)
    ver("track, aviso e só depois o 👍", fez[:3] == ["track", "aviso ✅ <b>CocoBet</b> · ", "curtir"])
    for _ in range(3):
        gc.collect()
    ver("👍 preso: a tarefa continua guardada (o Python não joga fora)", len(R._TAREFAS) == 1)
    for x in list(R._TAREFAS):
        x.cancel()
    await asyncio.sleep(0.05)
    ver("acabou: sai da lista", not R._TAREFAS)
    fez.clear()
    R._tarefa(R._rodar(dict(cli, nao=1), 2, "cocobet", {"_post": "1:2", "pick": "x", "jogo": "a x b"}, 50))
    await asyncio.sleep(0.3)
    ver("não entrou: avisa e não planilha", fez[:2] == ["aviso ❌ <b>CocoBet</b> · ", "curtir"])
    for x in list(R._TAREFAS):
        x.cancel()

    async def cai():
        raise ValueError("x")
    R._tarefa(cai())
    await asyncio.sleep(0.05)
    ver("tarefa que cai: vai para o log e sai da lista", not [x for x in R._TAREFAS if x.done()])
asyncio.run(main())
sem = [n for n, l in enumerate((RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8").splitlines(), 1) if "asyncio.create_task(" in l]
ver("nenhuma tarefa solta no robô dos clientes", len(sem) == 1)
sys.exit(erros)
