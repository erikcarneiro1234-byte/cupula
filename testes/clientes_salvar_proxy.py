"""31/12 (Victor: "faz um botão pra salvar"): botão Salvar proxy no cartão do cliente. Página de verdade, servidor e proxy de mentira.
Uso: python testes/clientes_salvar_proxy.py [caminho do chromium]"""
import ast
import asyncio
import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "clientes"))
import px_saude as PS   # noqa: E402

n = 0


def ok(nome, cond, extra=""):
    global n
    n += 1
    print("ok " if cond else "FALHOU", nome, "" if cond else extra)
    assert cond, (nome, extra)


NOVO = "p.test:1:ana:SEGREDO"
TMP = Path(tempfile.mkdtemp())


def db():
    c = sqlite3.connect(TMP / "c.db")
    c.row_factory = sqlite3.Row
    return c


def servidor():
    with db() as c:
        c.execute("create table clientes(id integer, proxy text)")
        c.execute("insert into clientes values(5, ?)", (NOVO,))
        c.execute("create table casas(cliente integer, casa text, proxy text)")
        c.executemany("insert into casas values(?,?,?)", [(5, "1win", None), (5, "br365~2", "velho2"), (5, "br365~3", ""), (4, "br365~2", "outro")])
    for k in ("1win", "betou"):
        (TMP / k).mkdir()
    (TMP / "1win" / ".robo").write_text("1")
    ev, abre, CS = [], {}, {"1win": {}, "betou": {}}

    async def chega(px, host, espera=20):
        return abre.get(host, True)
    PS_ = type("PS", (), {"chega": staticmethod(chega), "NEUTRO": PS.NEUTRO})
    arv = ast.parse((RAIZ / "clientes/painel.py").read_text(encoding="utf-8"))
    arv.body = [x for x in arv.body if getattr(x, "name", None) in ("proxy_trocado", "proxy_pw", "_guardar_px")]
    ns = dict(db=db, asyncio=asyncio, PS=PS_, urlparse=urlparse, unquote=unquote, evento=lambda c, t: ev.append(t), casas_do=lambda c: CS, nome_conta=str, time=time,
              perfil=lambda c, k: TMP / k, em_loop=lambda co, s: asyncio.run(co))
    exec(compile(arv, "painel", "exec"), ns)
    f = ns["proxy_trocado"]
    with db() as c:
        ns["_guardar_px"](c, 5, True)
        g = [(r["cliente"], r["casa"], r["proxy"]) for r in c.execute("select * from px_antigos")]
    ok("guarda os antigos só desse cliente", g == [(5, "", NOVO), (5, "br365~2", "velho2")], g)
    m = f(5)
    ok("conecta: diz que salvou", m.startswith("✓ Salvo e conectando") and "⚠️" not in m, m)
    ok("robô solta só os navegadores abertos", (TMP / "1win/.fechar").exists() and not (TMP / "betou/.fechar").exists())
    abre["1win.com"] = False
    ok("não abre a 1win: avisa", "não abre a 1win" in f(5))
    abre.update({PS.NEUTRO: False, "bullsw.com": False})
    ok("proxy morto: avisa", "não conectou" in f(5))
    abre.clear()
    CS.update({"betou": {"sem_proxy": 1}, "betou~2": {}})
    (TMP / "betou~2").mkdir()
    m = f(5, True)
    ok("todas: diz em quantas e qual casa está com o proxy desligado", "mais 1 contas" in m and "não vão usar: betou." in m, m)
    ok("a senha não aparece em nada", "SEGREDO" not in " ".join(ev) + f(5))


async def pagina():
    from playwright.async_api import async_playwright
    cli = {"id": 5, "nome": "Bika", "telegram": "", "plano": "completo", "pago_ate": "", "proxy": True, "admin": 0, "casas": {"br365": {}, "br365~2": {}, "br365~3": {}}}
    adm = {"clientes": [cli], "casas": [], "planos": {"completo": ["Elite", 1]}, "eventos": [], "tg_pronto": True, "mp_pronto": True, "proxies": None}
    pedidos, resp = [], {}
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        pg = await b.new_page(viewport={"width": 390, "height": 800})

        async def rota(r):
            u = r.request.url
            if r.request.resource_type == "document":
                return await r.fulfill(content_type="text/html; charset=utf-8", body=(RAIZ / "clientes/web/index.html").read_text(encoding="utf-8").replace("const PXMSG = {};", "window.__adm = () => carregarAdm(); const PXMSG = {};"))
            if "/adm/editar" in u:
                pedidos.append(json.loads(r.request.post_data))
                return await r.fulfill(status=resp.get("cod", 200), json=resp.get("json") or dict(adm, px_msg="✓ Salvo e conectando."))
            if u.endswith("/adm"):
                return await r.fulfill(json=adm)
            await r.fulfill(status=401, json={"erro": "entre"})
        await pg.route("**/*", rota)
        await pg.goto("http://painel.test/cliente/")
        await pg.evaluate("async () => { await __adm(); let e = document.getElementById('listaCli'); while (e && e !== document.body) { e.hidden = false; e.style.display = 'block'; e.classList.add('ab', 'on'); e = e.parentElement; } }")
        cp, bt, ms = pg.locator('[data-pxp="5"]'), pg.locator('[data-pxpsalvar="5"]:not([data-todas])'), pg.locator('[data-pxpmsg="5"]')
        await bt.click()
        ok("campo vazio: não manda nada", "Cole o proxy" in await ms.inner_text() and not pedidos)
        await cp.fill(NOVO)
        await pg.locator("body").click(position={"x": 1, "y": 1})
        ok("clicar fora não salva nem apaga", not pedidos and await cp.input_value() == NOVO)
        resp.update(cod=400, json={"erro": "proxy inválido"})
        await bt.click()
        await pg.wait_for_function("document.querySelector('[data-pxpmsg]').textContent.includes('Não salvou')")
        ok("recusado: diz e deixa o que foi colado", "proxy inválido" in await ms.inner_text() and await cp.input_value() == NOVO)
        resp.clear()
        await bt.click()
        await pg.wait_for_function("document.querySelector('[data-pxpmsg]').textContent.includes('✓ Salvo')")
        ok("salvou: avisa, limpa o campo e manda para o cliente certo", pedidos[-1] == {"id": 5, "proxy": NOVO, "todas": False} and await cp.input_value() == "")
        pergunta, aceita = [], [False, True]

        async def dialogo(d):
            pergunta.append(d.message)
            await (d.accept() if aceita.pop(0) else d.dismiss())
        pg.on("dialog", dialogo)
        tb, antes = pg.locator('[data-todas="1"][data-pxpsalvar="5"]'), len(pedidos)
        await cp.fill(NOVO)
        await tb.click()
        ok("todas: pergunta antes, e cancelar não manda nada", "2 contas a mais" in pergunta[0] and len(pedidos) == antes, pergunta)
        await tb.click()
        await pg.wait_for_function("document.querySelector('[data-pxp]').value === ''")
        ok("todas: confirmou, manda para todas", pedidos[-1] == {"id": 5, "proxy": NOVO, "todas": True}, pedidos[-1])
        if len(sys.argv) > 2:
            await pg.locator("#listaCli").screenshot(path=sys.argv[2])
        await b.close()

servidor()
asyncio.run(pagina())
print(f"\n{n} conferências ok")
