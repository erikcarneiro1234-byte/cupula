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
    """painel e robô: quem usa qual proxy, o que é guardado e o que o painel responde."""
    with db() as c:
        c.execute("create table clientes(id integer, proxy text)")
        c.execute("insert into clientes values(5, 'velho:1:a:b')")
        c.execute("create table casas(cliente integer, casa text, proxy text, sem_proxy integer)")
        c.executemany("insert into casas values(?,?,?,?)", [(5, "1win", None, 0), (5, "99play", None, 1), (5, "99play~2", None, 0), (5, "bullsw", None, 0), (5, "betou", None, 1),
                                                            (5, "br365", None, 0), (5, "br365~2", "dela:1:a:b", 0), (4, "1win", "outro:1:a:b", 0)])
    ev, abre = [], {}

    def casas_do(cid):
        with db() as c:
            return {r["casa"]: dict(r) for r in c.execute("select * from casas where cliente=?", (cid,))}
    for k in casas_do(5):
        (TMP / k).mkdir()
        (TMP / k / ".robo").write_text("1")

    async def chega(px, host, espera=20):
        return abre.get(host, True)
    PS_ = type("PS", (), {"chega": staticmethod(chega), "NEUTRO": PS.NEUTRO})
    base, n_conta = lambda k: k.split("~")[0], lambda k: int((k.split("~") + [1])[1])
    CASA = {k: {"n": k, "url": f"https://{k}.com/x"} for k in ("1win", "99play", "bullsw", "betou", "br365", "copawin")}
    CASA["copawin"]["proxy"] = 1

    def tira(arq, quer, ns):
        arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
        arv.body = [x for x in arv.body if getattr(x, "name", None) in quer]
        exec(compile(arv, arq, "exec"), ns)
        return ns
    comum = dict(asyncio=asyncio, urlparse=urlparse, unquote=unquote, base=base, n_conta=n_conta, MULTI_LIVRE={"br365", "99play", "betou"})
    P = tira("clientes/painel.py", ("proxy_trocado", "proxy_pw", "_guardar_px", "px_da"), dict(
        comum, db=db, PS=PS_, CASA=CASA, evento=lambda c, t: ev.append(t), casas_do=casas_do, nome_conta=str, time=time,
        perfil=lambda c, k: TMP / k, em_loop=lambda co, s: asyncio.run(co)))
    A = tira("clientes/apostador.py", ("px_texto", "px_de", "proxy_pw"), dict(comum))

    def usa(k):
        """host do proxy na janela do painel e no robô (têm que ser o mesmo)."""
        with db() as c:
            cli = {"id": 5, "proxy": c.execute("select proxy from clientes where id=5").fetchone()[0]}
        meu = casas_do(5)
        cli["contas_px"] = {x: v["proxy"] for x, v in meu.items() if "~" in x or v["proxy"]}   # como no clientes_ligados
        cli["sem_px"] = {x for x, v in meu.items() if v["sem_proxy"] and "~" not in x}
        a, b = P["proxy_pw"](P["px_da"](cli, k)), A["px_de"](cli, k)
        assert (a or {}).get("server") == (b or {}).get("server"), (k, a, b)
        return a["server"][7:-2] if a else None
    soltou = lambda: sorted(k for k in casas_do(5) if (TMP / k / ".fechar").exists() and ((TMP / k / ".fechar").unlink() or True))

    def salva(v, casas):
        with db() as c:
            P["_guardar_px"](c, 5, casas)
            for k in casas:
                c.execute("update casas set proxy=?" + (", sem_proxy=0" if v else "") + " where cliente=5 and casa=?", (v, k))
            if not casas:
                c.execute("update clientes set proxy=? where id=5", (v,))
        return P["proxy_trocado"](5, P["proxy_pw"](v), casas)
    ok("antes: todas no principal, desligada sem proxy, conta com o dela", [usa(k) for k in ("1win", "99play", "bullsw", "betou", "br365~2")] == ["velho", None, "velho", None, "dela"])
    m = salva(NOVO, ["1win", "99play"])
    ok("só 1win e 99play no novo", [usa(k) for k in ("1win", "99play", "99play~2", "bullsw", "br365", "br365~2", "betou")] == ["p.test", "p.test", "p.test", "velho", "velho", "dela", None])
    ok("reabre só os navegadores delas", soltou() == ["1win", "99play", "99play~2"])
    ok("diz onde salvou", "Salvo só em: 1win, 99play. O proxy conecta ✓" in m, m)
    m = salva("mais:1:a:b", [])
    ok("troca do principal não mexe nelas", usa("1win") == "p.test" and usa("bullsw") == "mais" and soltou() == ["betou", "br365", "bullsw"] and "não muda 1win, 99play" in m, m)
    abre["99play.com"] = False
    ok("não abre uma: avisa qual", "⚠️ mas não abre: 99play" in salva(NOVO, ["1win", "99play"]))
    abre.update({PS.NEUTRO: False, "1win.com": False})
    ok("proxy morto: avisa", "não conectou" in salva(NOVO, ["1win", "99play"]))
    soltou()
    m = salva("", ["1win"])
    ok("tirar: volta para o principal", usa("1win") == "mais" and "voltou para o proxy principal" in m and soltou() == ["1win"], m)
    with db() as c:
        g = [(r["casa"], r["proxy"]) for r in c.execute("select * from px_antigos where cliente=5")]
    ok("os antigos ficam guardados, e o outro cliente não muda", ("", "velho:1:a:b") in g and ("1win", NOVO) in g and c.execute("select proxy from casas where cliente=4").fetchone()[0] == "outro:1:a:b", g)
    ok("a senha não aparece em nada", "SEGREDO" not in " ".join(ev) + m)


async def pagina():
    from playwright.async_api import async_playwright
    cli = {"id": 5, "nome": "Bika", "telegram": "", "plano": "completo", "pago_ate": "", "proxy": True, "admin": 0, "casas": {"1win": {"lib": 1, "estado": "ok"}, "99play": {"lib": 1}, "bullsw": {"lib": 1, "px": True}, "betou": {"lib": 1, "px_off": True}, "betako": {"lib": 0}}}
    adm = {"clientes": [cli], "casas": [{"k": k, "n": k} for k in ("1win", "99play", "bullsw", "betou", "betako")], "planos": {"completo": ["Elite", 1]}, "eventos": [], "tg_pronto": True, "mp_pronto": True, "proxies": None}
    pedidos, resp = [], {}
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        pg = await b.new_page(viewport={"width": 390, "height": 800})

        async def rota(r):
            u = r.request.url
            if r.request.resource_type == "document":
                return await r.fulfill(content_type="text/html; charset=utf-8", body=(RAIZ / "clientes/web/index.html").read_text(encoding="utf-8").replace("const PXMSG = {};", "window.__adm = () => carregarAdm(); const PXMSG = {};"))
            if "/adm/editar" in u or "/adm/casas_proxy" in u:
                pedidos.append(dict(json.loads(r.request.post_data), rota=u.rsplit('/', 1)[1]))
                return await r.fulfill(status=resp.get("cod", 200), json=resp.get("json") or dict(adm, px_msg="✓ Salvo e conectando."))
            if u.endswith("/adm"):
                return await r.fulfill(json=adm)
            await r.fulfill(status=401, json={"erro": "entre"})
        await pg.route("**/*", rota)
        await pg.goto("http://painel.test/cliente/")
        await pg.evaluate("async () => { await __adm(); let e = document.getElementById('listaCli'); while (e && e !== document.body) { e.hidden = false; e.style.display = 'block'; e.classList.add('ab', 'on'); e = e.parentElement; } }")
        cp, bt, ms = pg.locator('[data-pxp="5"]'), pg.locator('[data-pxpsalvar="5"]'), pg.locator('[data-pxpmsg="5"]')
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
        ok("salvou: avisa, limpa o campo e manda para o cliente certo", pedidos[-1] == {"id": 5, "proxy": NOVO, "rota": "editar"} and await cp.input_value() == "")
        sn, k = pg.locator('[data-pxksalvar="5"]:not([data-pxtirar])'), len(pedidos)
        ok("só aparecem as casas liberadas", await pg.locator('[data-pxde="5"]').count() == 4)
        await cp.fill(NOVO)
        await sn.click()
        ok("nenhuma marcada: não manda", "Marque" in await ms.inner_text() and len(pedidos) == k)
        for c in ("1win", "99play"):
            await pg.locator(f'[data-pxk="{c}"]').click()
        if len(sys.argv) > 2:
            await pg.locator("#listaCli").screenshot(path=sys.argv[2])
        await sn.click()
        await pg.wait_for_function("document.querySelector('[data-pxp]').value === ''")
        ok("manda só as marcadas", pedidos[-1] == {"id": 5, "casas": ["1win", "99play"], "proxy": NOVO, "rota": "casas_proxy"}, pedidos[-1])
        ok("depois de salvar, nada fica marcado", await pg.locator('[data-pxde="5"].on').count() == 0)
        await pg.locator('[data-pxkmarcar="5"]').click()
        perguntas = []

        async def dialogo(d):
            perguntas.append(d.message)
            await d.accept()
        pg.on("dialog", dialogo)
        await pg.locator('[data-pxtirar="1"]').click()
        await pg.wait_for_function("document.querySelectorAll('[data-pxde].on').length === 0")
        ok("marcar todas pula a que está com o proxy desligado", "betou" not in pedidos[-1]["casas"], pedidos[-1])
        ok("marcar todas e tirar", pedidos[-1]["proxy"] == "" and len(pedidos[-1]["casas"]) == 3 and not perguntas, (pedidos[-1], perguntas))
        await b.close()

servidor()
asyncio.run(pagina())
print(f"\n{n} conferências ok")
