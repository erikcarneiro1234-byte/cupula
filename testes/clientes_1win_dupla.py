"""02/01/2027: dupla do Peixe na 1win (o cupom mostra as 2 odds e a odd total). Nada de casa de verdade.
Uso: python testes/clientes_1win_dupla.py [chromium]"""
import ast, asyncio, re, sys, types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
from casas import onewin as W
RES = []


def ok(nome, certo, extra=""):
    RES.append(bool(certo)); print("ok  " if certo else "ERRO", nome, "" if certo else extra)


def funcao(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


num = lambda x: float(x.replace(",", "."))
CP = types.SimpleNamespace(_num=num, unidades=lambda t: num(re.search(r"([\d.,]+)u", t).group(1)))
op = funcao("robo/onewin_ponte.py", {"ler", "_link_1win", "CASA_RE"}, {"re": re, "CP": CP})
ler = funcao("clientes/apostador.py", {"_ler_1win"}, {"re": re, "OP": types.SimpleNamespace(ler=op["ler"])})["_ler_1win"]
POST = ("🏠 1win\n🆚 {}\n⚽ Futebol\n📌 {}\n🏷 1.97\n💰 1,25u\n🗓 03/01/2027 10h00 / 03/01/2027 13h00\n\nOdd justa: 1.875\n\n"
        "https://r1weurp.com/betting/match/sport/jeunesse-1234567?sharebet=AbC123")
DUPLA = POST.format("Jeunesse Sportive Omrane x ES Zarzis / Maghreb Fez x UTS Rabat", "Menos de 2,5 - Total de gols do jogo / Menos de 2,5 - Total de gols do jogo")
t = ler(DUPLA)
ok("a tip do print do Bika é lida como dupla", t["n_sel"] == 2 and t["odd"] == 1.97 and t["u"] == 1.25, t)
ok("simples continua simples", (ler(POST.format("A x B", "Menos de 2,5 - Total de gols do jogo")).get("n_sel") or 1) == 1)
ok("barra colada no nome não vira dupla", (ler(POST.format("Bodo/Glimt x B", "Bodo/Glimt - Resultado final (1X2)")).get("n_sel") or 1) == 1)
ok("2 jogos e 1 seleção: não inventa", (ler(POST.format("A x B / C x D", "Menos de 2,5 - Total de gols do jogo")).get("n_sel") or 1) == 1)
ok("sem o link ainda: espera", ler(DUPLA.split("https")[0]) == {"esperar": True})
ok("tip de outra casa: nada", ler(DUPLA.replace("🏠 1win", "🏠 Stake")) is None)
CUPOM = "<div><span>BRL 500,00</span><div data-scope=Betslip><button class=_selected>Múltipla</button>{}<input placeholder=Quantia><button>Fazer uma aposta</button></div></div>"


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        for nome, odds, n, quer in (("dupla com a odd total no cupom: monta", ("1.40", "1.41", "1.97"), t["n_sel"], 1.97),
                                    ("sobra de outra aposta (3 odds + total): recusa", ("1.40", "1.41", "1.50", "2.96"), t["n_sel"], None),
                                    ("3 odds que não são 2 + total: recusa", ("1.40", "1.41", "1.50"), t["n_sel"], None),
                                    ("simples com cupom de 2 jogos: recusa", ("1.40", "1.41", "1.97"), 1, None)):
            pg = await b.new_page()
            await pg.set_content(CUPOM.format("".join(f"<div>{o}</div>" for o in odds)))
            r = await W._esperar_cupom(pg, 4, n)
            ok(nome, r[0] is (quer is not None) and r[2] == quer, r[:3])
            await pg.close()
        await b.close()
    print(f"{sum(RES)} de {len(RES)}")
    sys.exit(0 if all(RES) else 1)

asyncio.run(main())
