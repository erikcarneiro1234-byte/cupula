"""31/12: login automático (clientes/login_casa.py) numa Betou DE MENTIRA (mesmo form da casa, servido pelo próprio teste; nada sai
para a internet). Uso: python testes/clientes_login.py   (precisa de playwright e cryptography)"""
import ast
import asyncio
import contextlib
import io
import os
import re
import sys
import tempfile
import types
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["CLIENTES_PASTA"] = TMP
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "clientes"))
import login_casa as LC


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in nomes or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


ler_saldo = pegar("robo/casas/plataforma.py", {"JS_SALDO", "ler_saldo"}, {"Page": object})["ler_saldo"]
EMAIL, SENHA = "joao.teste@exemplo.com", "S3nha-de-Mentira!"

PAGINA = """<body><header><span id=s hidden>R$ 1.234,56</span><button type=button id=abre onclick="cx.style.visibility='visible'">Entrar</button></header>
<div id=cx style="visibility:hidden"><form id=f novalidate><h2>Entrar</h2><input type=text name=email autocomplete=username>
<input type=password name=password autocomplete=current-password><button type=button>Mostrar</button><button type=submit>Entrar</button><p id=m></p></form></div>
<div style="visibility:hidden"><form><input name=cpf><input type=email name=email><input type=password name=password autocomplete=new-password><button>Criar</button></form></div>
<script>let n = 0; const modo = "%s"; if (modo === "ja") { s.hidden = false; abre.hidden = true; }
if (modo === "captcha0") document.body.insertAdjacentHTML("beforeend", "<p>Confirme que você é humano</p>");
f.onsubmit = e => { e.preventDefault(); console.log("envio"); setTimeout(() => {
  if (modo === "ok" && f.email.value === "joao.teste@exemplo.com" && f.password.value === "S3nha-de-Mentira!") { s.hidden = false; abre.remove(); cx.remove(); }
  else if (modo === "senha") m.textContent = "E-mail ou senha inválidos";
  else if (modo === "codigo") m.textContent = "Enviamos um código de 6 números para jo***@exemplo.com";
  else if (modo === "captcha") m.textContent = "Verification failed"; }, 700); };</script></body>"""
rs = []


def igual(nome, a, b):
    rs.append((nome + ("" if a == b else f"  -> {a!r} != {b!r}"), a == b))


async def caso(br, modo, casa="betou", salvar=True, vezes=1):
    ctx = await br.new_context(); page = await ctx.new_page(); envios = []
    page.on("console", lambda m: envios.append(1) if m.text == "envio" else None)

    async def rota(r):
        if modo == "outro" and "bettou.com" in r.request.url:
            return await r.fulfill(content_type="text/html", body="<script>location.replace('https://betou-falsa.example/')</script>")
        await r.fulfill(content_type="text/html; charset=utf-8", body=PAGINA % modo)
    await ctx.route("**/*", rota)
    if salvar:
        LC.salvar(5, casa, EMAIL, SENHA)
    for _ in range(vezes):
        r = await LC.tentar(page, 5, casa, ler_saldo)
    if not r[0]:
        igual(f"{modo}: não deixa nada na página", page.url, "about:blank")
    dig = await page.evaluate("[...document.querySelectorAll('input[type=password]')].some(i => i.value)")
    await ctx.close()
    return r, len(envios), LC.ver(5).get(casa, {}).get("estado"), dig


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
        igual("entra e fica ok", (await caso(br, "ok"))[:3], ((True, ""), 1, "ok"))
        igual("caiu logo depois: não entra em círculo", (await caso(br, "ok", salvar=False))[:3], ((False, LC.MOTIVO["caiu"]), 0, "parado"))
        igual("já estava dentro", (await caso(br, "ja"))[:3], ((True, ""), 0, "ok"))
        for m in ("senha", "codigo", "captcha"):   # a 2ª chamada não envia nada
            igual(f"{m}: um envio só", (await caso(br, m, vezes=2))[:3], ((False, LC.MOTIVO[m]), 1, "parado"))
        igual("casa muda: um envio só", (await caso(br, "nada", vezes=2))[:3], ((False, LC.MOTIVO["incerto"]), 1, "parado"))
        igual("captcha antes: não digita", await caso(br, "captcha0"), ((False, LC.MOTIVO["captcha"]), 0, "parado", False))
        igual("endereço estranho: não digita", await caso(br, "outro"), ((False, LC.MOTIVO["endereco"]), 0, "parado", False))

        class Quebra:   # erro do Playwright traz o texto digitado: não pode ir para o registro
            async def goto(self, *a, **k):
                raise RuntimeError(f'fill("{SENHA}")')
        LC.salvar(5, "betou", EMAIL, SENHA)
        # 01/01 (Bika): a página não abriu e a senha não foi enviada -> o login continua valendo e ele tenta de novo sozinho
        LC.ESPERAS = (0.5, 0.5); st = lambda: LC.ver(5)["betou"]["estado"]
        igual("não abriu: fica para depois, calado", (await LC.tentar(Quebra(), 5, "betou", ler_saldo), st(), LC.pedidos()), ((None, ""), "pedido", []))
        for _ in range(LC.VOLTAS - 2):
            r = await LC.tentar(Quebra(), 5, "betou", ler_saldo)
        igual("5ª volta ainda espera", (r, st()), ((None, ""), "pedido"))
        igual("6ª volta: para e diz", (await LC.tentar(Quebra(), 5, "betou", ler_saldo), st()), ((False, LC.MOTIVO["abriu"]), "parado"))
        LC.salvar(5, "betou", EMAIL, SENHA); LC._marcar(5, "betou", "ok", quando=1)
        igual("conta que caiu e a página não abriu: o login não se perde", (await LC.tentar(Quebra(), 5, "betou", ler_saldo), st(), LC.ver(5)["betou"]["quando"]), ((False, LC.MOTIVO["abriu"]), "ok", 1))

        class Lenta:
            async def goto(self, *a, **k):
                await asyncio.sleep(9)
        try:
            await asyncio.wait_for(LC.tentar(Lenta(), 5, "betou", ler_saldo), 0.3)
        except asyncio.TimeoutError:
            pass
        igual("cancelado antes de enviar: o login não se perde", st(), "ok")
        igual("erro depois de entrar: continua entrado", LC.adiar(5, "betou"), (True, ""))
        # abre na 3ª ida; e erro DEPOIS do Enter nunca repete
        for nome, falhas, apos, quer in (("abre na 3ª", 2, False, ((True, ""), 1, "ok")), ("caiu depois do Enter: um envio só", 0, True, ((False, LC.MOTIVO["erro"]), 1, "parado"))):
            ctx = await br.new_context(); page = await ctx.new_page(); envios, idas = [], []
            page.on("console", lambda m: envios.append(1) if m.text == "envio" else None)

            async def rota(r):
                idas.append(1)
                await (r.abort() if len(idas) <= falhas else r.fulfill(content_type="text/html; charset=utf-8", body=PAGINA % ("nada" if apos else "ok")))
            await ctx.route("**/*", rota)
            LC.salvar(5, "betou", EMAIL, SENHA); js, real = LC._JS_SALDO, LC._captcha
            if apos:
                LC._JS_SALDO = "() => { throw Error('caiu') }"
            r = await LC.tentar(page, 5, "betou", ler_saldo)
            LC._JS_SALDO = js
            igual(nome, (r, len(envios), st()), quer); await ctx.close()
        # 01/01 (Bika, 3 de 3): a página recarrega sozinha no meio da leitura do saldo, e também logo depois do Enter
        for nome, extra in (("recarrega durante a leitura", "if (!sessionStorage.v) setTimeout(() => { sessionStorage.v = 1; location.reload() }, 5000)"),
                            ("recarrega depois do Enter", "document.addEventListener('keydown', e => { if (e.key === 'Enter') setTimeout(() => location.replace('/dentro'), 1000) })")):
            ctx = await br.new_context(); page = await ctx.new_page(); envios, navs = [], []
            page.on("console", lambda m: envios.append(1) if m.text == "envio" else None)
            page.on("framenavigated", lambda f: navs.append(f.url))

            async def rota(r):
                m = "ja" if r.request.url.endswith("/dentro") else "nada" if "Enter" in nome else "ok"
                await r.fulfill(content_type="text/html; charset=utf-8", body=PAGINA % m + f"<script>{extra}</script>")
            await ctx.route("**/*", rota)
            LC.salvar(5, "betou", EMAIL, SENHA)
            igual(nome, (await LC.tentar(page, 5, "betou", ler_saldo), len(envios), st(), len(navs) >= 2), ((True, ""), 1, "ok", True)); await ctx.close()
        await br.close()

    # nova tentativa do bilhete (apostador._com_login)
    LCf = types.SimpleNamespace(pode=lambda c, k: True)
    ns = pegar("clientes/apostador.py", {"_SAIU_DA_CONTA", "_com_login"}, {"re": re, "LC": LCf, "P": types.SimpleNamespace(ler_saldo=None)})
    feitas = []

    async def de_novo():
        feitas.append(1); return (True, "apostou", 2.0, "R$ 50")
    fora = (False, "a Betou não está logada (conecte de novo no painel) — não apostei", 2.0, "R$ 50")

    async def roda(r, resp):
        async def tentar(*a):
            return resp
        LCf.tentar = tentar; feitas.clear()
        return await ns["_com_login"](None, {"id": 5}, "betou", r, de_novo), len(feitas)
    igual("entrou: refaz o bilhete uma vez", await roda(fora, (True, "")), ((True, "apostou", 2.0, "R$ 50"), 1))
    igual("sem login salvo: como antes", await roda(fora, (None, "")), (fora, 0))
    r, n = await roda(fora, (False, "x")); igual("não entrou: não refaz e diz por quê", (r[0], n, "não está logada" in r[1] and "login salvo: x" in r[1]), (False, 0, True))
    for txt in ("travou no bilhete por 7 min e parei — CONFIRA NA CASA (pode ter entrado)", "a aposta não entrou: a casa não respondeu"):
        igual("outro erro nunca refaz: " + txt[:22], (await roda((False, txt, 2.0, ""), (True, "")))[1], 0)
    igual("aposta feita nunca refaz", (await roda((True, "ok", 2.0, ""), (True, "")))[1], 0)


saida = io.StringIO()
with contextlib.redirect_stdout(saida):
    asyncio.run(main())
LC.salvar(5, "betou", EMAIL, SENHA)
bruto = b"".join(f.read_bytes() for f in Path(TMP).iterdir())
igual("nada em claro no disco", (SENHA.encode() in bruto, EMAIL.encode() in bruto), (False, False))
igual("nada no registro", (SENHA in saida.getvalue(), EMAIL in saida.getvalue()), (False, False))
igual("painel só recebe a situação", sorted(LC.ver(5)["betou"]), ["estado", "motivo", "quando"])
igual("chave 0600", oct(LC.CHAVE.stat().st_mode & 0o777), "0o600")
for cid, casa in ((3, "betou"), (4, "betou"), (5, "br365")):
    try:
        LC.salvar(cid, casa, EMAIL, SENHA); igual(f"trava {cid}/{casa}", "salvou", "erro")
    except ValueError:
        igual(f"trava {cid}/{casa}", 1, 1)
LC.apagar(5, "betou"); igual("apagar", LC.ver(5), {})
for n, ok in rs:
    print("OK  " if ok else "ERRO", n)
sys.exit(not all(ok for _, ok in rs))
