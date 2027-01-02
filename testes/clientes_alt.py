"""30/12 (Victor): tip de casa que o robô dos clientes não faz (Stake.com, Captainsbet) com ALT na CocoBet/MyStake/Thunderpick -> vai na ALT,
com a odd, o valor e o link da ALT. Não abre casa nenhuma, sem banco e sem Telegram. Uso: python testes/clientes_alt.py"""
import ast
import importlib.util
import json
import re
import sys
import types
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "clientes"))


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return types.SimpleNamespace(**ns)


CB = pegar("robo/casas/cocobet.py", {"selecoes"}, {"re": re, "unquote": unquote, "urlsplit": urlsplit, "parse_qs": parse_qs})
CP = pegar("robo/coco_ponte.py", {"unidades", "_unid_canal", "_total_aporte", "_num", "ler", "u_da_alt", "NOME_CASA", "CASAS_PRINCIPAIS"},
           {"re": re, "CB": CB, "BF": types.SimpleNamespace(selecoes=lambda u: [])})
OP = pegar("robo/onewin_ponte.py", {"ler"}, {"re": re, "CP": CP, "CASA_RE": "1win", "_link_1win": None})
A = pegar("clientes/apostador.py", {"_tp_chave", "_tp_sels", "_ler_tp", "ALT_CASAS", "_ALT_RX", "_alts", "candidatos", "NOME", "base", "n_conta"},
          {"re": re, "json": json, "CP": CP, "OP": OP, "CH": __import__("chute"), "LEITORES": []})
A.candidatos.__globals__["LEITORES"][:] = [(None, CP.ler), ("thunderpick", A._ler_tp)]
R = pegar("clientes/robo_cli.py", {"decidir", "_filtrar", "_lim_tip", "PECA_MIN", "rodizio", "repartir", "junta_sobra", "SOBRA_MIN", "texto_falta", "_avisa_falta", "valores_contas", "SO_CLONES", "clones", "clones_com", "nas_clones", "ja_apostado", "ler_tip", "CASA_RX", "unidade_de", "contas_de", "sem_limite_dia"},
          {"no_stop": lambda c: False, "FI": __import__("filtros"), "re": re, "json": json, "A": A, "CP": CP, "MP": types.SimpleNamespace(ativo=lambda c: True), "ja_tem": lambda *a, **k: False,
           "OR": __import__("types").SimpleNamespace(tem_outro=lambda *a: False), "TG": None, "CP": None, "ja_tem_boost": lambda *a: False, "em_duvida": lambda *a: False, "ja_hoje": lambda c: 0})

AGUAS = """🏠 Stake.com
🆚 AS Cannes x Nice
⚽️ Vôlei
📌 Nice (-1,5) - Handicap de sets
🏷 4.10
🚦 Limite da aposta: US$??,00
🛑 0,58%
💰 US$10,21 (R$58,00)
🆓 Não

https://stake.com/sports/volleyball/france/ligue-a/1798653600000-as-cannes-volley-ball-nice-volley-ball?peixe=s.W3sibyI6ImYyMmI3MGNjIn1d&amp;c=XXXX

ALT: CocoBet @3.97 · 0,32%
https://go.cocoaff.com/visit/?bta=XXXX&amp;brand=cocobetcom&amp;landingPage=https%3A%2F%2Fcocobet.win%2Fbr%2Fsportsbook%2Fprematch%2Fmatch%2F80234703%3FselectedOdds%3D12157678448

Odd justa: 3.824"""
TOPO = """🏠 Captainsbet
🆚 Dresdner Eislowen x Kassel Huskies
💰 1,25u
📆 30/12/2026 15h30
ALTS: Thunderpick / MyStake"""
CACADOR = TOPO + """
🏠 Captainsbet
🆚 Dresdner Eislowen x Kassel Huskies
⚽️ Hóquei
📌 Kassel Huskies (0) - Handicap de gols
🏷 2.37
💰 1,25u

Odd justa: 2.220

https://calc.peixeesperto.com.br/ir/captainsbet.html?para=https%3A%2F%2Fcaptainsbet.com%2Fbr%2Fsport%2Fevent-details%2F38082-43562041
🔁 ALT Thunderpick @2.41 · 1.5u
https://go.thunder.partners/visit/?bta=XXXX&amp;landingPage=https%3A%2F%2Fthunderpick.io%2Fmatch%2F3258697%3Fpeixe%3Dh.W3siZSI6IjMyNTg2OTciLCJtIjoiTWF0Y2ggSGFuZGljYXAgKFJlZ3VsYXIgVGltZSkiLCJiIjoiMC4wIiwicyI6Ikthc3NlbCBIdXNraWVzIiwibyI6Mi40MX1d
🔁 ALT MyStake @2.4 · 1.5u
https://go.affiliatemystake.com/visit/?bta=XXXX&amp;landingPage=https%3A%2F%2Fmystake.win%2Fbr%2Fsportsbook%2Fprematch%2Fmatch%2F80256708%3FselectedOdds%3D12151844451"""

mal = 0


def ok(nome, cond, det=""):
    global mal
    mal += not cond
    print("ok " if cond else "MAL", nome, "" if cond else det)


def ir(texto, casas, **cf):
    cands, _ = A.candidatos(texto)
    cli = {"id": 5, "admin": 0, "plano": "pro", "casas_ok": set(casas), "casas_off": set(), "cfg": {"unidade": 50, "teto": 200, "lim_dia": 1000, "alt_fora": True, **cf}}
    return R.decidir(cli, cands, R.ler_tip(texto), "x")


c, e = A.candidatos(AGUAS)
x = dict(c).get("cocobet") or {}
ok("Águas/Stake: ALT CocoBet com link, odd e valor dela", x.get("sels") == [("80234703", "12157678448")] and x["odd"] == 3.97 and x["u"] == 0.32 and x["justa"] == 3.824, c)
ok("jogo e aposta da tip", x.get("jogo") == "AS Cannes x Nice" and x.get("pick", "").startswith("Nice (-1,5)"), x)
st = ir(AGUAS, ["cocobet"])
ok("cliente com CocoBet: R$ 16,00 e avisa que é ALT", st[0] == "fila" and st[1] == 16 and "(ALT)" in st[3], st)
ok("cliente sem CocoBet: não aposta", ir(AGUAS, ["betou"])[0] == "sem_casa")
c, e = A.candidatos(CACADOR); d = dict(c)
ok("Caçador: Thunderpick e depois MyStake", [k for k, _ in c] == ["thunderpick", "mystake"], c)
ok("Thunderpick 2.41 / 1,5u / seleção", d["thunderpick"]["odd"] == 2.41 and d["thunderpick"]["u"] == 1.5 and d["thunderpick"]["tp"]["s"] == "Kassel Huskies", d)
ok("MyStake 2.40 / 1,5u / seleção", d["mystake"]["odd"] == 2.4 and d["mystake"]["u"] == 1.5 and d["mystake"]["sels"] == [("80256708", "12151844451")], d)
st = ir(CACADOR, ["mystake", "thunderpick"])
ok("tem as duas: uma aposta só, na primeira", st[0] == "fila" and st[2] == "thunderpick" and st[1] == 75, st)
ok("só MyStake: vai nela", ir(CACADOR, ["mystake"])[2:3] == ("mystake",) and ir(CACADOR, ["mystake"])[0] == "fila")
ok("só CocoBet: não troca MyStake por CocoBet", ir(CACADOR, ["cocobet"])[0] == "sem_casa")
st = ir(CACADOR, ["mystake", "thunderpick"], alt_fora=False)
ok("opção desligada: não aposta e avisa que dá para ligar", st[0] == "sem_casa" and st[3].startswith("Captainsbet: o robô ainda não aposta") and "Valores" in st[3], st)
ok("opção nunca mexida = desligada", ir(CACADOR, ["mystake"], alt_fora=None)[0] == "sem_casa")
ok("link da ALT ainda não chegou: espera", A.candidatos(TOPO) == ([], True), A.candidatos(TOPO))
ok("APORTE não vai na ALT", A.candidatos("APORTE: já temos 0,5%\n" + AGUAS) == ([], False))
ok("ALT de casa que não pediram (1win): segue sem apostar", A.candidatos(AGUAS.replace("ALT: CocoBet", "ALT: 1win"))[0] == [])
ok("ALT com linha diferente no nome: não aposta", A.candidatos(AGUAS.replace("ALT: CocoBet @", "ALT: CocoBet (-2,5) @"))[0] == [])
ok("link de outra casa embaixo da ALT: não aposta", A.candidatos(CACADOR.replace("🔁 ALT Thunderpick @2.41 · 1.5u\n", "🔁 ALT Thunderpick @2.41 · 1.5u\nhttps://x.com/1\n"))[0][0][0] == "mystake")
propria = AGUAS.replace("🏠 Stake.com", "🏠 MyStake").replace("https://stake.com/", "https://mystake.win/br/sportsbook/prematch/match/1?selectedOdds=2&z=")
c, _ = A.candidatos(propria)
ok("tip da própria MyStake: igual a antes (não usa a ALT)", c[0][0] == "mystake" and c[0][1]["odd"] == 4.1 and not any(t.get("_alt") for _, t in c), c)
print("MAL:", mal)
sys.exit(bool(mal))
