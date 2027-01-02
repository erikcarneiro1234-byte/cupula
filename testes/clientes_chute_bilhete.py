"""31/12: bilhete da Chute da Sorte num site de mentira com o HTML visto na casa (sem casa, sem aposta). Uso: python testes/clientes_chute_bilhete.py [chromium]"""
import asyncio, json, sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "clientes"))
import chute as C
from playwright.async_api import async_playwright

can = lambda m, o, l: {"market": m, "outcome": o, "line": l}
DADOS = {"match": {"id": 9, "markets": [
    {"name": "Total de gols (tempo regular)", "selections": [{"name": "Mais de", "price": 1.72, "line": 6, "canonical": can("total_goals", "over", 6)}, {"name": "Menos de", "price": 2.03, "line": 6, "canonical": can("total_goals", "under", 6)}]},
    {"name": "Total de gols (inclui tempo extra)", "selections": [{"name": "Mais de", "price": 1.61, "line": 6, "canonical": None}]},
    {"name": "Handicap de gols (tempo regular)", "selections": [{"name": "Rimouski Oceanic", "price": 1.85, "line": 1.5, "canonical": can("handicap", "home", 1.5)}, {"name": "Victoriaville Tigres", "price": 1.85, "line": -1.5, "canonical": can("handicap", "away", 1.5)}]},
    {"name": "Handicap de gols (inclui tempo extra)", "selections": [{"name": "Victoriaville Tigres", "price": 1.85, "line": -1.5, "canonical": None}]},
    {"name": "Resultado Final", "selections": [{"name": "Rimouski Oceanic", "price": 2.19, "line": None, "canonical": can("1x2", "home", None)}, {"name": "Empate", "price": 3.5, "line": None, "canonical": can("1x2", "draw", None)}]},
    {"name": "Resultado final (Pagamento antecipado)", "selections": [{"name": "Rimouski Oceanic", "price": 2.10, "line": None, "canonical": can("1x2_ep", "home", None)}]},
    {"name": "James Harden (Cleveland Cavaliers) Pontos", "selections": [{"name": "Menos de", "price": 2.23, "line": 2.5, "canonical": None}]}]}}

DADOS2 = {"match": {"id": 10, "markets": [   # 01/01: 2º jogo da múltipla (na casa o time vem com "FC")
    {"name": "Resultado Final", "selections": [{"name": "Stafford Rangers FC", "price": 1.35, "line": None, "canonical": can("1x2", "home", None)}, {"name": "Padiham FC", "price": 7.5, "line": None, "canonical": can("1x2", "away", None)}]}]}}
JOGOS = {"9": DADOS, "10": DADOS2}


def html(modo, jogo="9"):
    def tit(m, x):
        n = x["line"]
        return x["name"] if n is None else f'{x["name"]} {("%+g" % n) if "Handicap" in m["name"] and n else "%g" % n}'
    ms = ""
    for m in JOGOS[jogo]["match"]["markets"]:
        nome = m["name"].replace(" (Pagamento antecipado)", "")
        ms += (f'<div class="market"><div class="market-head-row"><button class="market-head" aria-expanded="true"><span>{nome}</span>{'<span class="ca-badge">CA</span>' if m['name'] == 'Resultado Final' else ''}</button></div><div class="market-grid" {"hidden" if 0 else ""}>'
               + "".join(f'<button class="odd odd-pickable" title="{tit(m, x)}" data-m="{nome}" data-o="{x["price"]:.2f}"><span class="odd-sr">{x["price"]:.2f}</span></button>' for x in m["selections"]) + "</div></div>")
    topo = '<button class="account-signin">Entrar</button>' if modo == "fora" else '<span class="wallet-balance" id="sd"></span><a class="topbar-bets" id="ab" href="#">Minhas apostas</a>'
    return f"""<html><body>{topo}<button class="odd odd-pickable" title="Mais de 6" data-m="outro jogo" data-o="9.00">lista do lado</button>{ms}
<aside class="slip" id="slip"></aside><div role="alert" id="av"></div><script>
const M = {json.dumps(modo)};
const st = () => JSON.parse(localStorage.st || '{{"s":"R$ 200,00","n":2}}');
if (document.getElementById('sd')) {{ sd.innerText = st().s; ab.setAttribute('aria-label', `Minhas apostas (${{st().n}} em aberto)`); }}
fetch('/api/matches/{jogo}');
const rot = v => M == 'fora' ? 'Gerar pré-bilhete · R$ ' + v : M == 'estranho' ? 'Validar com código' : 'Apostar · R$ ' + v;
const pk = () => JSON.parse(localStorage.p || '[]'), gr = x => localStorage.p = JSON.stringify(x);
function por(b) {{ if (M == 'so_uma' && pk().length) return; gr([...pk(), {{s: b.title, m: b.dataset.m, o: b.dataset.o, j: '/matches/{jogo}'}}]); des({jogo} == 9); }}
function des(aberto) {{ const ps = pk(), mu = ps.length > 1, o = M == 'odd_louca' ? '9.99' : ps.reduce((a, x) => a * x.o, 1).toFixed(2), inp = '<input placeholder="0,00">';
  slip.innerHTML = ''; if (!ps.length) return;
  slip.innerHTML = `<button class="slip-bar" aria-expanded="${{aberto}}" onclick="des(true)"><span class="slip-count">${{ps.length}}</span></button>`; if (!aberto) return;
  slip.innerHTML += `<button class="slip-clear" onclick="gr([]);des(true)">Limpar</button><button class="slip-tab" aria-selected="${{!mu}}">Simples</button><button class="slip-tab" aria-selected="${{mu}}">Múltipla</button><ul>` + ps.map(x => `<li class="slip-pick-row"><strong class="slip-pick-label">${{x.s}}</strong><span class="slip-price-num">${{x.o}}</span><div class="slip-pick-market">${{x.m}}</div><a class="slip-pick-match" href="${{x.j}}">jogo</a>${{mu ? '' : inp}}</li>`).join('') + `</ul>${{mu ? `<div class="slip-multi"><strong class="slip-multi-odd">${{o}}</strong>${{inp}}</div>` : ''}}<div class="slip-return"><dt>Retorno potencial</dt><dd>R$&nbsp;0,00</dd></div><button class="slip-place" disabled>Informe o valor para apostar</button>`;
  if (M == 'demora' && !window.dm) {{ window.dm = 1; slip.querySelectorAll('.slip-price-num,.slip-multi-odd').forEach(x => x.innerText = '–'); setTimeout(() => des(true), 2500); }}
  slip.querySelector('input').oninput = e => {{ const v = parseFloat(e.target.value.replace(',', '.')) || 0; slip.querySelector('dd').innerText = 'R$ ' + (v * o).toFixed(2).replace('.', ','); const p = slip.querySelector('.slip-place'); p.disabled = !v; p.innerText = rot(v.toFixed(2).replace('.', ',')); }};
  slip.querySelector('.slip-place').onclick = () => {{ fetch('/clique'); if (M == 'aceita' || M == 'velho') localStorage.st = '{{"s":"R$ 180,00","n":3}}'; if (M == 'sumiu') localStorage.st = '{{"s":"R$ 180,00","n":2}}'; if (M == 'incerto') localStorage.st = '{{"s":"R$ 150,00","n":2}}';
    if (M == 'recusa') av.innerText = 'Limite máximo de R$ 10,00 para esta seleção'; if (M == 'aceita' || M == 'velho') ab.setAttribute('aria-label', 'Minhas apostas (3 em aberto)'); }}; }}
if (M == 'velho' && !localStorage.v) {{ localStorage.v = 1; gr([{{s: 'Antiga', m: 'x', o: '2.00', j: '/matches/77'}}]); }}
des(false);
if (M == 'trava') document.querySelectorAll('.market .odd-pickable').forEach(b => b.title = 'Odd abaixo da mínima do site');
document.querySelectorAll('.odd-pickable').forEach(b => b.onclick = () => por(b));
</script></body></html>"""


cl = {"n": 0}
A = types.SimpleNamespace(_r=lambda v: f"R$ {v:.2f}".replace(".", ","), _gs=lambda *a: None, clicou=lambda: cl.__setitem__("n", cl["n"] + 1),
                          _odd_ok=lambda o, m, t: None if o and o + 1e-9 >= m else "odd baixa", _recusa=lambda n, m: f"❌ a {n} recusou: {m[:140]}",
                          P=types.SimpleNamespace(_fmt_valor=lambda v: str(int(v)) if v == int(v) else f"{v:.2f}".replace(".", ",")))


def tip(k, jogo="Victoriaville Tigres x Rimouski Oceanic", pick=""):
    if isinstance(k, list):   # múltipla: 9 + 10
        ss = []
        for j, x, jg, pc in zip(("9", "10"), k, (jogo, "Stafford Rangers x Padiham"), pick.split(" / ")):
            ss.append(dict(tip(x, jg, pc)["ch"], e=j, pick=pc))
        return {"ch": ss[0], "chs": ss, "pick": pick, "jogo": jogo + " / Stafford Rangers x Padiham", "odd": 2.3}
    tp, mc, ld, ln = k.split("|")
    n = float(ln) if ln else None
    s = {"e": "9", "tipo": tp, "merc": mc, "lado": ld, "linha": -n if ld == "away" else n, "odd": 1.8}
    if (mot := C.confere(s, jogo, pick)):
        raise AssertionError(mot)
    return {"ch": s, "pick": pick, "jogo": jogo, "odd": 1.8}


TOTAL, HAND = ("c|total_goals|over|6", "Mais de 6 - Total de gols do jogo"), ("c|handicap|away|1.5", "Victoriaville Tigres (-1,5) - Handicap de gols")
MULT = (["c|total_goals|over|6", "c|1x2|home|"], TOTAL[1] + " / Stafford Rangers - Resultado final (1X2)")
CASOS = [   # nome, modo do site, (código, 📌), real, mínimo, ok?, texto, cliques em apostar
    ("teste total no mercado certo", "fora", TOTAL, False, 1.6, True, "tempo regular): Mais de 6), R$ 20,00 @ 1.72", 0),
    ("teste handicap do visitante", "aceita", HAND, False, 1.6, True, "tempo regular): Victoriaville Tigres -1.5", 0),
    ("teste 1x2 (não o antecipado)", "aceita", ("c|1x2|home|", "Rimouski Oceanic - Resultado final (1X2)"), False, 1.6, True, "Resultado Final: Rimouski Oceanic), R$ 20,00 @ 2.19", 0),
    ("teste jogador", "aceita", ("n|James Harden (Cleveland Cavaliers) Pontos|Menos de|2.5", "James Harden menos de 2,5 - Pontos"), False, 1.6, True, "@ 2.23", 0),
    ("odd caiu", "aceita", TOTAL, True, 1.9, False, "odd baixa", 0),
    ("linha saiu", "aceita", ("c|total_goals|over|9", "Mais de 9 - Total de gols do jogo"), True, 1.1, False, "não está mais", 0),
    ("tip com prorrogação", "aceita", (TOTAL[0], TOTAL[1] + " (c/ prorrog.)"), True, 1.1, False, "prorrogação", 0),
    ("deslogada", "fora", TOTAL, True, 1.6, False, "não está logada", 0),
    ("botão que não conheço", "estranho", TOTAL, True, 1.6, False, "não conheço", 0),
    ("aceita", "aceita", TOTAL, True, 1.6, True, "✅ R$ 20,00 @ 1.72", 1),
    ("aceita só pelo saldo", "sumiu", TOTAL, True, 1.6, True, "conferi pelo saldo", 1),
    ("recusa com limite", "recusa", TOTAL, True, 1.6, False, "Limite máximo de R$ 10,00", 1),
    ("sem resposta e saldo igual", "nada", TOTAL, True, 1.6, False, "não entrou: o saldo continuou igual", 1),
    ("saldo mudou outro tanto", "incerto", TOTAL, True, 1.6, False, "CONFIRA NA CASA", 1),
    ("bilhete antigo recolhido", "velho", TOTAL, True, 1.6, True, "✅ R$ 20,00 @ 1.72", 1),
    ("múltipla teste", "fora", MULT, False, 2.3, True, "Mais de 6 + Resultado Final: Stafford Rangers FC), R$ 20,00 @ 2.32", 0),
    ("múltipla aceita", "aceita", MULT, True, 2.3, True, "✅ R$ 20,00 @ 2.32", 1),
    ("múltipla com bilhete antigo", "velho", MULT, True, 2.3, True, "✅ R$ 20,00 @ 2.32", 1),
    ("múltipla odd demora a aparecer", "demora", MULT, False, 2.3, True, "R$ 20,00 @ 2.32", 0),
    ("jogo encerrado (410)", "fim", MULT, True, 2.3, False, "o jogo já acabou", 0),
    ("seleção travada", "trava", TOTAL, True, 1.1, False, "travou essa seleção", 0),
    ("múltipla odd baixa", "aceita", MULT, True, 2.4, False, "odd baixa", 0),
    ("múltipla sem a 2ª", "so_uma", MULT, True, 2.3, False, "ficou com 1 seleções e esperava 2", 0),
    ("múltipla odd errada", "odd_louca", MULT, True, 2.3, False, "não é o produto", 0),
    ("múltipla recusada", "nada", MULT, True, 2.3, False, "não entrou: o saldo continuou igual", 1),
    ("múltipla linha saiu", "aceita", (["c|total_goals|over|6", "c|1x2|draw|"], TOTAL[1] + " / Empate - Resultado final (1X2)"), True, 1.1, False, "não está mais", 0),
]


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)

        async def um(nome, modo, tp, real, mini, qok, qtx, qcl):
            ctx = await b.new_context()
            n = [0]

            async def rota(r):
                u = r.request.url
                if "/api/matches/" in u and modo == "fim" and u.endswith("/10"):
                    return await r.fulfill(status=410, json={"error": "Partida encerrada"})
                if "/api/matches/" in u:
                    return await r.fulfill(json=JOGOS[u.rsplit("/", 1)[1]])
                if "/clique" in u:
                    n[0] += 1
                    return await r.fulfill(body="ok")
                await r.fulfill(body=html(modo, "10" if "/matches/10" in u else "9"), content_type="text/html; charset=utf-8")
            await ctx.route("**/*", rota)
            pg = await ctx.new_page()
            t = tip(tp[0], pick=tp[1])
            ok, msg, odd, _ = await C.apostar(pg, t, 20.0, real, mini, A)
            assert not n[0] or t["_ch_antes"]["saldo"], "a conferência das dúvidas precisa do saldo de antes"
            await ctx.close()
            certo = ok == qok and qtx in msg and n[0] == qcl
            print("ok  " if certo else "ERRO", nome, "|", ok, msg, n[0])
            return certo
        r = await asyncio.gather(*(um(*c) for c in CASOS))
        await b.close()
    print(sum(r), "de", len(r))
    sys.exit(0 if all(r) else 1)
asyncio.run(main())
