"""31/12 (Soler, Pacers x Magic: "cliquei em Confirmar, mas a aposta não apareceu"): bilhete da Jogou de mentira, sem casa e sem aposta.
Uso: python testes/clientes_jogou.py [chromium]"""
import ast
import asyncio
import functools
import math
import re
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "clientes")]
arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
quer = {"_jogou", "_jg_turbo", "_jg_odd_bilhete", "_jg_limpar", "_jg_saldo", "_jg_textos", "_jg_abertas", "_recusa", "JG", "_RE_MAX", "_max_da_casa", "_aceita_menos"}
arv.body = [n for n in arv.body if getattr(n, "name", None) in quer or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in quer)]


async def _txt(page, sel):
    return "\n".join([await x.inner_text() for x in await page.locator(sel).all() if await x.is_visible()])
P = types.SimpleNamespace(_txt=_txt, _odd_txt=lambda s: float(re.search(r"[\d.,]+", s).group(0).replace(".", "").replace(",", ".")) if re.search(r"\d", s) else None,
                          _fmt_valor=lambda v: f"{v:.2f}".replace(".", ","))
P._odd_txt = lambda s: (lambda m: float(m.group(0).replace(",", ".")) if m else None)(re.search(r"\d+[.,]\d+", s or ""))
ns = {"clicou": lambda: None, "nao_entrou": lambda: None, "functools": functools, "math": math, "re": re, "asyncio": asyncio, "P": P, "_r": lambda v: f"R$ {v:.2f}".replace(".", ","), "_gs": lambda *a: None, "_odd_ok": lambda o, m, t: None if o and o >= m else "odd baixa"}
exec(compile(arv, "apostador", "exec"), ns)

PAG = """<body><div>SALDO</div><div>R$ %(saldo)s</div><button class="sbo-odd" data-selection-id="7" data-odd="1.90" data-mercado="Total" data-rotulo="Menos" onclick="painel.innerHTML=molde.innerHTML;painel.hidden=false">1.90</button>
<div class="sbo-cupom-painel" id=painel hidden></div><template id=molde><div class="sbo-cupom-item"><span class="sbo-cupom-item-odd">1.90</span></div><button class="sbo-cupom-limpar" onclick="painel.innerHTML=''">Limpar</button>
<label>Odd mudou até 5%%: aceitar</label><input name=aposta oninput="document.getElementById('ret').innerText='Retorno potencial R$ '+(this.value.replace(',','.')*1.9).toFixed(2)"><div class="sbo-cupom-retorno" id=ret></div>
<p id=av></p><button class="sbo-cupom-confirmar" onclick="fetch('/clique').then(r=>r.text()).then(t=>document.getElementById('av').innerText=t)">Confirmar</button></template></body>"""
# 01/01 (Bika): seleção com odd turbinada, como no site da casa em 01/01 (dois botões na página; no bilhete a riscada vem antes da que vale)
TURBO = """<body><div>SALDO</div><div>R$ 200,00</div>
<button class="sbj-turbo-btn" data-super-odd-id="406" data-selecao-id="7" data-odd="2.4" data-odd-normal="2.18" data-teto="%(teto)s" data-super-simples="1" onclick="poe('super:406','<del>2,18</del>2,40',2.4)"><del>2,18</del><strong>2,40</strong></button>
<button class="sbo-odd" data-selection-id="7" data-odd="2.18" onclick="poe('7','2,18',2.18)">2,18</button><div class="sbo-cupom-painel" id=painel></div>
<script>window.feitas=[];let o=0;function poe(id,h,v){o=v;painel.innerHTML=`<div class="sbo-cupom-item" data-item="${id}"><div>Aposta máxima R$ %(teto)s,00</div><span class="sbo-cupom-item-odd">${h}</span></div><button class="sbo-cupom-limpar" onclick="painel.innerHTML=''">Limpar</button>
<input name=aposta oninput="ret.innerText='Retorno potencial R$ '+(this.value.replace(',','.')*o).toFixed(2)"><div class="sbo-cupom-retorno" id=ret></div><p id=av></p><button class="sbo-cupom-confirmar" onclick="feitas.push([o,document.querySelector('input').value]);av.innerText='Aposta realizada'">Confirmar</button>`}</script></body>"""
n = 0


async def turbo(b, nome, quer_ok, quer_txt, feitas, odd, minimo, teto=200, feito=None):
    global n
    ctx = await b.new_context()
    pg = await ctx.new_page()

    async def rota(r):
        await r.fulfill(content_type="text/html; charset=utf-8", body="<div>Em aberto</div><div>4</div>" if "minhas-apostas" in r.request.url else TURBO % {"teto": teto})
    await ctx.route("**/*", rota)
    real = pg.wait_for_timeout
    pg.wait_for_timeout = lambda ms: real(min(ms, 60))
    t = {"jg": {"e": "1", "s": "7"}, "odd": odd}
    ok, msg, o, _ = await ns["_jogou"](pg, t, 62.5, True, minimo)
    f = await pg.evaluate("feitas")
    certo = ok == quer_ok and re.search(quer_txt, msg) and f == feitas and t.get("_valor_feito") == feito
    print("ok  " if certo else "ERRO", nome, "->", ok, msg[:170], f, flush=True)
    n += not certo
    await ctx.close()


async def caso(b, nome, quer_ok, quer_txt, cliques, respostas, saldos=("200,00",) * 9, entra_no=0):
    """entra_no = em qual clique a casa registra a aposta (0 = nunca)."""
    global n
    ctx = await b.new_context()
    pg = await ctx.new_page()
    est = {"c": 0, "s": list(saldos)}

    async def rota(r):
        u = r.request.url
        if "/clique" in u:
            est["c"] += 1
            return await r.fulfill(content_type="text/plain; charset=utf-8", body=respostas[min(est["c"], len(respostas)) - 1])
        if "minhas-apostas" in u:
            q = 4 + (1 if entra_no and est["c"] >= entra_no else 0)
            return await r.fulfill(content_type="text/html; charset=utf-8", body=f"<div>Em aberto</div><div>{q}</div>")
        await r.fulfill(content_type="text/html; charset=utf-8", body=PAG % {"saldo": est["s"].pop(0) if len(est["s"]) > 1 else est["s"][0]})
    await ctx.route("**/*", rota)
    real = pg.wait_for_timeout
    pg.wait_for_timeout = lambda ms: real(min(ms, 60))
    ok, msg, *_ = await ns["_jogou"](pg, {"jg": {"e": "1", "s": "7"}}, 62.5, True, 1.8)
    certo = ok == quer_ok and re.search(quer_txt, msg) and est["c"] == cliques
    print("ok  " if certo else "ERRO", nome, "->", ok, msg[:170], "| cliques", est["c"], flush=True)
    n += not certo
    await ctx.close()


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        fila = []
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        fila.append(turbo(b, "tip da turbinada 2,40: aposta nela, não na riscada", True, "@ 2.4", [[2.4, "62,50"]], 2.4, 2.35))
        fila.append(turbo(b, "justa abaixo da riscada: mesmo assim vai na turbinada", True, "@ 2.4", [[2.4, "62,50"]], 2.4, 2.1))
        fila.append(turbo(b, "turbinada com máximo menor: aposta o máximo e avisa", True, "máximo da odd turbinada", [[2.4, "40,00"]], 2.4, 2.35, teto=40, feito=40.0))
        fila.append(turbo(b, "tip da odd normal: fica na normal", True, "@ 2.18", [[2.18, "62,50"]], 2.18, 2.13, teto=40))
        fila.append(turbo(b, "nem a turbinada chega na mínima: não aposta", False, "odd baixa", [], 2.6, 2.55))
        fila.append(caso(b, "aceita", True, "✅", 1, ["Aposta realizada"]))
        fila.append(caso(b, "recusa por saldo, com 'Odd mudou até 5%' no bilhete", False, "💸", 1, ["Saldo insuficiente"]))
        fila.append(caso(b, "recusa por limite: vai com o máximo da casa e avisa", True, "só aceitou R. 40,00 de R. 62,50: faltaram R. 22,50", 2, ["Valor máximo para esta aposta: R$ 40,00", "Aposta realizada"]))
        fila.append(caso(b, "recusa por limite nas duas: para", False, "recusou: .*valor máximo", 2, ["Valor máximo para esta aposta: R$ 40,00", "Valor máximo para esta aposta: R$ 20,00"]))
        fila.append(caso(b, "recusa por limite sem o número: mostra o motivo", False, "recusou: .*limite", 1, ["Acima do limite desta aposta"]))
        fila.append(caso(b, "falou em limite mas entrou: não repete", True, "conferida", 1, ["Valor máximo para esta aposta: R$ 40,00"], entra_no=1))
        fila.append(caso(b, "sem saldo: nem clica", False, "💸", 0, [""], saldos=("20,00", "20,00")))
        fila.append(caso(b, "sem resposta e não entrou: tenta mais uma vez e entra", True, "conferida em Minhas apostas", 2, [""], entra_no=2))
        fila.append(caso(b, "sem resposta duas vezes: para e diz o saldo", False, "não entrou.*Saldo lá", 2, [""]))
        fila.append(caso(b, "saldo caiu: não repete", False, "CONFIRA NA CASA", 1, [""], saldos=("200,00", "137,50", "137,50")))
        fila.append(caso(b, "entrou sem mensagem: conta como feita", True, "conferida", 1, [""], entra_no=1))
        await asyncio.gather(*fila)
        await b.close()
asyncio.run(main())
print("todos ok" if not n else f"{n} com erro")
sys.exit(bool(n))
