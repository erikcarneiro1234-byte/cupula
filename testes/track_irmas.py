"""30/12 (Soler): aposta do robô do cliente ganha o resultado da mesma tip já decidida; múltipla e "1º período" planilhados inteiros.
Uso: python testes/track_irmas.py"""
import ast
import copy
import logging
import re
import sys
import threading
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
erros = 0


def ver(nome, certo, extra=""):
    global erros
    erros += not certo
    print("ok  " if certo else "ERRO", nome, "" if certo else extra)


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes]
    exec(compile(arv, arq, "exec"), ns)
    return ns


top = pegar("clientes/robo_cli.py", {"_top_sel"}, {"re": re})["_top_sel"]
ver("simples com tempo", top("tip", "CSA (-1,25) - Handicap de gols - 1º tempo") == ("Handicap de gols - 1º tempo", "CSA (-1,25)"), top("tip", "CSA (-1,25) - Handicap de gols - 1º tempo"))
ver("simples sem tempo: como antes", top("tip", "Beer Sheva (+1) - Handicap de gols") == ("Handicap de gols", "Beer Sheva (+1)"))
ver("EV+: como antes", top("ev", "Total 1º tempo: Mais de 69.5") == ("Total 1º tempo", "Mais de 69.5"))
DUP = "Mais de 1,5 / Mais de 1,5 - Total de gols do jogo - 1º período"
ver("múltipla inteira", top("tip", DUP) == ("Múltipla", DUP))

criada = lambda h=0: (datetime.now(timezone.utc) - timedelta(hours=h)).isoformat()
L = lambda jogo, mercado, aposta, st="pendente", ev=None, h=1, **k: {"usuario": "4", "jogo": jogo, "mercado": mercado, "aposta": aposta, "status": st,
                                                                     "ev_id": ev, "criada": criada(h), "mao": [], "casa": "CocoBet", **k}
J2, P2 = "Nagaworld FC x Isi / G FC x Nogoom FC", "Menos de 3 / Mais de 2 - Total de gols do jogo"
D = {"usuarios": {}, "apostas": {
    "1": L(J2, "CocoBet", P2, "green", "coco:-1:2", placar="CocoBet: Ganho"), "2": L(J2, "Total de gols do jogo", "Menos de 3 / Mais de 2", ev="cli4:598"),
    "3": L(J2, "Múltipla", P2, ev="cli5:9"), "4": L(J2, "Múltipla", "Mais de 3 / Menos de 2 - Total de gols do jogo", ev="cli5:10"),
    "5": L("A x B", "Total 1º tempo", "Mais de 69.5", "red", "botaficha|1"), "6": L("A x B", "Total 1º tempo", "Mais de 69.5", ev="cli4:7"),
    "7": L("A x B", "Total 1º tempo", "Mais de 70.5", ev="cli4:8"), "8": L("A x B", "Total 1º tempo", "Mais de 69.5"),
    "9": L("A x B", "Total 1º tempo", "Mais de 69.5", ev="cli4:9", h=30), "10": L("A x B", "Total 1º tempo", "Mais de 69.5", ev="cli4:11", mao=["status"]),
    "11": L("C x D", "Vencedor", "C", "green", "x"), "12": L("C x D", "Vencedor", "C", "red", "y"), "13": L("C x D", "Vencedor", "C", ev="cli4:12"),
    "14": L("E x F", "Handicap", "E (-1)", "cashout", "x"), "15": L("E x F", "Handicap", "E (-1)", ev="cli4:13"),
    "16": L("E x F", "Handicap", "E (+1)", "green", "z"), "17": L("G x H", "Bota ficha", "G (-1,5) - Handicap de gols", "red", "bota:1", casa="Bota ficha"),
    "18": L("G x H", "Handicap de gols", "G (-1,5)", ev="cli4:14", casa="MyStake")}}
grav = []
T = types.SimpleNamespace(FRACAO={"green": 1, "meio_green": .5, "devolvida": 0, "meio_red": -.5, "red": -1}, _trava=threading.RLock(),
                          _ler=lambda: D, _gravar=lambda d: grav.append(1))
R = pegar("track_robo.py", {"_irmas", "_limpo", "_tip_inteira", "_arrumar_textos"}, {"T": T, "time": time, "log": logging.getLogger("x")})
n = R["_irmas"]()
st = {k: b["status"] for k, b in D["apostas"].items()}
ver("mesma dupla, formato antigo e novo", st["2"] == st["3"] == "green" and D["apostas"]["2"]["placar"] == "CocoBet: Ganho", st)
ver("lados trocados: não", st["4"] == "pendente")
ver("EV+ igual", st["6"] == "red")
ver("outra linha: não", st["7"] == "pendente")
ver("aposta que não é do robô: não mexe", st["8"] == "pendente")
ver("de outro dia: não", st["9"] == "pendente")
ver("resultado à mão: não mexe", st["10"] == "pendente")
ver("iguais que discordam: não", st["13"] == "pendente")
ver("cashout de um não vale para o outro; sinal contrário também não", st["15"] == "pendente")
ver("mesma tip em outra casa", st["18"] == "red")
ver("gravou uma vez", n == 4 and grav == [1], (n, grav))
ver("sem novidade não grava", R["_irmas"]() == 0 and grav == [1])

# texto antigo das pendentes volta a ser a tip inteira
D["apostas"] = {
    "1": L(JH := "Chur x Arosa / DEG x Eis", "1º período", "Mais de 1,5 / Mais de 1,5 - Total de gols do jogo", ev="cli4:1", leitura={"x": 1}),
    "2": L("CSA x América", "1º tempo", "CSA (-1,25) - Handicap de gols", ev="cli5:1", leitura={"x": 1}),
    "3": L("CSA x América", "Total 1º tempo", "Mais de 1.5", ev="cli5:2", leitura={"x": 1}), "4": L("CSA x América", "1º tempo", "CSA (-1) - Handicap", "red", ev="cli5:3"),
    "5": L(J2, "Bota ficha", P2, ev="coco:1:2")}
ver("arruma só as do robô dos clientes que estão abertas", R["_arrumar_textos"]() == 2 and D["apostas"]["1"]["aposta"] == DUP and D["apostas"]["1"]["mercado"] == "Múltipla"
    and (D["apostas"]["2"]["mercado"], D["apostas"]["2"]["aposta"]) == top("tip", "CSA (-1,25) - Handicap de gols - 1º tempo") and "leitura" not in D["apostas"]["2"]
    and "leitura" in D["apostas"]["3"] and D["apostas"]["4"]["mercado"] == "1º tempo" and D["apostas"]["5"]["mercado"] == "Bota ficha", D["apostas"])
ver("segunda vez não mexe", R["_arrumar_textos"]() == 0)

# leitura das duplas: o período escrito tem que ficar na leitura
lido = {}
ns = pegar("track_print.py", {"_pernas_robo", "leitura_robo"}, {
    "re": re, "copy": copy, "T": types.SimpleNamespace(log=types.SimpleNamespace(info=lambda *a: None)), "_curto": lambda x: x,
    "r": types.SimpleNamespace(_norm=lambda s: str(s or "").lower()), "leitura_pelo_texto": lambda b: copy.deepcopy(lido["t"])})
hk = lambda a, b, **k: {"tipo": "total", "esporte": "hockey", "times": [a, b], "lado": "over", "linha": 1.5, "periodo": "ft", **k}
JH = "Chur x Arosa / Dusseldorfer EG x Eispiraten"
b = {"jogo": JH, "mercado": "Múltipla", "aposta": DUP}
lido["t"] = {"tipo": "combo", "pernas": [hk("Chur", "Arosa"), hk("Dusseldorfer EG", "Eispiraten")]}
t = ns["leitura_robo"](b)
ver("1º período entra na leitura", t and [p.get("quarto") for p in t["pernas"]] == [1, 1], t)
ver("formato antigo (período só no mercado): não confia", ns["leitura_robo"](dict(b, mercado="1º período", aposta="Mais de 1,5 / Mais de 1,5 - Total de gols do jogo")) is None)
t = ns["leitura_robo"](dict(b, aposta="Mais de 1,5 / Mais de 1,5 - Total de gols do jogo"))
ver("jogo inteiro continua igual", t and not any(p.get("quarto") for p in t["pernas"]), t)
lido["t"]["pernas"][0]["quarto"] = 2
ver("período inventado: não confia", ns["leitura_robo"](dict(b, aposta="Mais de 1,5 / Mais de 1,5 - Total de gols do jogo")) is None)
sys.exit(erros)
