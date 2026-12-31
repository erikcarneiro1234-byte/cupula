"""31/12: leitura das tips da Chute da Sorte (posts de verdade de 29 a 31/12). Rodar: python testes/clientes_chute.py"""
import base64, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "clientes"))
import chute as C


def sb(j, k, o=2.0):
    return f"{j}?y." + base64.urlsafe_b64encode(json.dumps([{"j": j, "k": k, "o": o}], ensure_ascii=False).encode()).decode().rstrip("=")


def v(k, jogo, pick):
    s = C.selecao(sb(1, k))
    return C.confere(s, jogo, pick) if s else "não li"


BOAS = [
    ("c|total_goals|over|6", "Utah Mammoth x Colorado Avalanche", "Mais de 6 - Total de gols do jogo"),
    ("c|ht_total_goals|over|2", "TNS x Holywell Town", "Mais de 2 - Total de gols do jogo - 1º tempo"),
    ("c|asian_handicap|home|-1", "Dimona Sport Club x SC Maccabi Ashdod", "Dimona Sport Club (-1) - Handicap de gols"),
    ("c|asian_handicap|away|-1", "Casa FC x Maccabi Nujeidat Ahmed", "Maccabi Nujeidat Ahmed (+1) - Handicap de gols"),
    ("c|handicap|away|1.5", "Victoriaville Tigres x Rimouski Oceanic", "Victoriaville Tigres (-1,5) - Handicap de gols"),
    ("c|1x2|home|", "Al-Ittihad Club x Al Taawoun", "Al-Ittihad Club - Resultado final (1X2)"),
    ("n|James Harden (Cleveland Cavaliers) Arremessos de 3 pontos convertidos|Menos de|2.5", "Cleveland Cavaliers x Los Angeles Clippers", "James Harden menos de 2,5 - Cestas de 3"),
    ("n|Total de gols Asiático|Mais de|2.75", "Al Baqaa U21 x Shabab Al Ordon U21", "Mais de 2,75 - Total de gols do jogo"),
]
RUINS = [
    ("c|asian_handicap|away|-1", "Casa FC x Maccabi", "Maccabi (-1) - Handicap de gols"),
    ("c|total_goals|under|6", "A x B", "Mais de 6 - Total de gols do jogo"),
    ("c|total_goals|over|2", "A x B", "Mais de 2 - Total de gols do jogo - 1º tempo"),
    ("c|total_goals|over|2", "A x B", "Mais de 2 - Total de gols do jogo - 2º tempo"),
    ("c|1x2|home|", "Alfa x Beta", "Gama - Resultado final (1X2)"),
    ("n|James Harden (Cleveland Cavaliers) Pontos|Menos de|2.5", "A x B", "Jaylen Brown menos de 2,5 - Pontos"),
    ("n|Ambas Marcam e Total de Gols 2.5|Não e menos de 2.5|", "A x B", "Não e menos de 2,5"),
]
for b in BOAS:
    assert v(*b) is None, (b, v(*b))
for r in RUINS:
    assert v(*r), r
L = "https://br-chutedasorte.com/matches/106155?peixe=y.W3siaiI6MTA2MTU1LCJrIjoiY3xoYW5kaWNhcHxhd2F5fDEuNSIsIm8iOjIuMTd9XQ&ref=FE6JNX7Y"
s = C.selecao(C.chave(L))
assert (s["e"], s["merc"], s["lado"], s["linha"], s["odd"]) == ("106155", "handicap", "away", -1.5, 2.17), s
assert C.chave("https://br-chutedasorte.com/matches/106060?ref=FE6JNX7Y&peixe=y.abc") == "106060?y.abc"
assert C.chave("https://br-chutedasorte.com/matches/104623") is None
# post inteiro, pelo mesmo leitor das outras casas (o robo/ precisa de bibliotecas do servidor: aqui só as duas funções)
import ast, re, types
RZ = Path(__file__).resolve().parent.parent / "robo"
cp = {"re": re}
arv = ast.parse((RZ / "coco_ponte.py").read_text(encoding="utf-8"))
arv.body = [n for n in arv.body if getattr(n, "name", None) in ("_num", "unidades", "_unid_canal")]
exec(compile(arv, "coco", "exec"), cp)
op = {"re": re, "CP": types.SimpleNamespace(**cp), "CASA_RE": "", "_link_1win": None}
arv = ast.parse((RZ / "onewin_ponte.py").read_text(encoding="utf-8"))
arv.body = [n for n in arv.body if getattr(n, "name", None) == "ler"]
exec(compile(arv, "onewin", "exec"), op)
OP = types.SimpleNamespace(ler=op["ler"])
POST = """🏠 Brchutedasorte
🆚 Victoriaville Tigres x Rimouski Oceanic
⚽️ Hóquei
📌 Victoriaville Tigres (-1,5) - Handicap de gols
🏷 2.17
🚦 Limite da aposta: US$??,00
🛑 1,81%
💰 US$3,19 (R$18,10)
🆓 Não

LINK

Odd justa: 2.000
"""
t = C.ler(POST.replace("LINK", L), OP)
assert t["odd"] == 2.17 and t["justa"] == 2.0 and t["ch"]["linha"] == -1.5 and t["ch"]["time"] == "Victoriaville Tigres", t
print("post do Girino 6437:", t)
assert C.ler(POST.replace("LINK", "ABRIR APOSTA"), OP) == {"esperar": True}
assert C.ler(POST.replace("Brchutedasorte", "Betou").replace("LINK", L), OP) is None
print("ok:", len(BOAS), "certas,", len(RUINS), "recusadas")
