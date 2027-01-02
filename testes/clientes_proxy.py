"""31/12 (Bika, 1win): proxy que não chega na casa, clique na odd que trava e trava de reinício. Tudo de mentira: não abre casa nem proxy de verdade.
Uso: python testes/clientes_proxy.py"""
import ast, asyncio, re, sqlite3, ssl, subprocess, sys, tempfile, time, types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "clientes"))
import px_saude as PS   # noqa: E402

rs = []
ok = lambda n, c: rs.append((n, bool(c)))
arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
pega = lambda *n: [x for x in arv.body if getattr(x, "name", "") in n or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") in n)]


async def saude():
    recusa, conexoes = {"ruim.casa"}, []
    d = tempfile.mkdtemp()
    def cert(x):   # "c" = o certificado da casa (aceito); "f" = o do filtro do proxy (ninguém conhece)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", d + "/k" + x, "-out", d + "/" + x, "-days", "2", "-subj", "/CN=casa",
                        "-addext", "subjectAltName=" + ",".join(f"DNS:{x}.casa" for x in ("boa", "volta", "corta", "filtrada", "neutro"))], check=True, capture_output=True)
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(d + "/" + x, d + "/k" + x)
        return c
    ctx, ctx_f = cert("c"), cert("f")
    PS.contexto = lambda: ssl.create_default_context(cafile=d + "/c")
    PS.NEUTRO = "neutro.casa"
    direto = {"ok": True}

    async def _direto(host, espera):
        return direto["ok"]
    PS._direto = _direto

    async def site(r, w):
        await r.read(1); w.close()
    casa = await asyncio.start_server(site, "127.0.0.1", 0, ssl=ctx)
    filtro = await asyncio.start_server(site, "127.0.0.1", 0, ssl=ctx_f)

    async def passa(r, w):
        try:
            while b := await r.read(4096):
                w.write(b); await w.drain()
        except OSError:
            pass
        w.close()

    async def lidar(r, w):
        cab = (await r.readuntil(b"\r\n\r\n")).decode()
        host = cab.split()[1].split(":")[0]
        conexoes.append((host, "Basic dTpw" in cab))
        if host == "volta.casa" and sum(h == host for h, _ in conexoes) >= 3:
            recusa.discard(host)
        w.write(b"HTTP/1.1 424 Failed Dependency\r\n\r\n" if host in recusa else b"HTTP/1.1 200 OK\r\n\r\n")
        await w.drain()
        if host in recusa or host == "corta.casa":   # corta.casa: diz 200 e derruba (o proxy antigo do Bika, 31/12)
            return w.close()
        r2, w2 = await asyncio.open_connection("127.0.0.1", (filtro if host == "filtrada.casa" else casa).sockets[0].getsockname()[1])
        await asyncio.gather(passa(r, w2), passa(r2, w))
    srv = await asyncio.start_server(lidar, "127.0.0.1", 0)
    px = {"server": f"http://127.0.0.1:{srv.sockets[0].getsockname()[1]}", "username": "u", "password": "p"}
    fora = {"server": "http://127.0.0.1:1", "username": "u", "password": "p"}
    PS.REPETE_S = 0.01
    av = []

    async def avisar(cid, casa):
        av.append((cid, casa))
    recusa.add("volta.casa")
    ok("casa abre pelo proxy", await PS.chega(px, "boa.casa", 5))
    ok("proxy diz 200 e derruba: não abre", not await PS.chega(px, "corta.casa", 5))
    ok("filtro do proxy troca o site: não abre", not await PS.chega(px, "filtrada.casa", 5))
    direto["ok"] = False
    ok("certificado ruim também sem proxy: a culpa não é do proxy", await PS.chega(px, "filtrada.casa", 5))
    direto["ok"] = True
    alvos = [(5, "betou", px, "corta.casa"), (5, "1win", px, "ruim.casa"), (5, "mystake", px, "boa.casa"), (5, "ivibet", px, "volta.casa"), (4, "1win", fora, "boa.casa"), (4, "betou", fora, "boa.casa")]
    await PS.volta(alvos, avisar)
    ok("avisa só a casa que o proxy recusa; proxy fora = um aviso só", sorted(av) == [(4, "*"), (5, "1win"), (5, "betou")])
    ok("manda a senha do proxy", all(a for _, a in conexoes))
    await PS.volta(alvos, avisar)
    ok("não repete o aviso", len(av) == 3)
    srv.close(); casa.close(); filtro.close()


async def goto():
    dorme = []
    ns = {"re": re, "time": time, "asyncio": types.SimpleNamespace(sleep=lambda s: (dorme.append(s), asyncio.sleep(0))[1])}
    exec(compile(ast.Module(pega("_ERR_REDE", "_ivi_direto", "_ivi_montou", "_goto_teimoso"), []), "a", "exec"), ns)
    idas = []

    class Pg:
        url = "https://x.casa/"

        async def reload(self, **k):
            idas.append("r")
            if self.ruim and self.ruim != len(idas):
                raise RuntimeError(self.erro)
            return "recarregou"

        async def goto(self, url, **k):
            idas.append(url)
            if self.ruim:
                raise RuntimeError("net::ERR_FAILED")
            return "abriu"
    p = Pg(); p.ruim = True; ns["_goto_teimoso"](p)
    for quer in (3, 4, 5):   # quem chama repete 3 vezes: eram 9 idas, agora 5
        try:
            await p.goto("x")
        except RuntimeError:
            pass
        ok(f"proxy fora: {quer} idas", len(idas) == quer)
    p.ruim = False
    ok("voltou: abre", await p.goto("x") == "abriu")
    p.ruim = True; n = len(idas)
    try:
        await p.goto("x")
    except RuntimeError:
        pass
    ok("depois de abrir bem, volta a insistir 3 vezes", len(idas) == n + 3)
    p._ja_aberta = "y"; n = len(idas)
    ok("página já aberta: não recarrega, e só uma vez", await p.goto("y") is None and len(idas) == n and p._ja_aberta is None)
    # 01/01 (Soler/Bika, Ivibet): recarregar caía na 1ª falha; a queda da Ivibet dura uns 30 s
    async def recarrega(url, erro, volta=99):
        idas.clear(); dorme.clear(); q = Pg(); q.url, q.erro, q.ruim = url, erro, volta; ns["_goto_teimoso"](q)
        try:
            return await q.reload()
        except RuntimeError:
            return "caiu"
    ivi = "https://ivi-betwins.com/pt/sport/1"
    ok("Ivibet: recarregar insiste uns 35 s", await recarrega(ivi, "net::ERR_FAILED") == "caiu" and len(idas) == 5 and 30 <= sum(dorme) <= 45)
    ok("Ivibet: voltou na 4ª, segue", await recarrega(ivi, "net::ERR_FAILED", 4) == "recarregou" and len(idas) == 4)
    ok("outra casa: 3 vezes, 6 s", await recarrega("https://x.casa/?u=ivibet", "net::ERR_FAILED") == "caiu" and len(idas) == 3 and sum(dorme) == 6)
    # 02/01 (Bika): ivibet.com é recusado por dois dos proxies dele -> vai direto em ivi-betwins.com; só a última ida usa o endereço da tip
    D, B = ns["_ivi_direto"], "https://ivi-betwins.com"
    ok("Ivibet: endereço direto", [D(u) for u in ("https://ivibet.com/", "https://ivibet4.com/pt/prematch/football/1-a/2-b?x=1", "https://ivibet4.com/br/live", "https://ivibet.com", B + "/pt/live", "https://x.com/?u=https://ivibet.com/", "https://notivibet.com/", "about:blank")]
       == [B + "/pt", B + "/pt/prematch/football/1-a/2-b?x=1", B + "/pt/live", B + "/pt", B + "/pt/live", "https://x.com/?u=https://ivibet.com/", "https://notivibet.com/", "about:blank"])
    q = Pg(); q.ruim = True; ns["_goto_teimoso"](q); idas.clear()
    try:
        await q.goto("https://ivibet.com/pt/x")
    except RuntimeError:
        pass
    ok("Ivibet fora: 4 idas diretas e a última no endereço da tip", idas == [B + "/pt/x"] * 4 + ["https://ivibet.com/pt/x"])
    q = Pg(); q.ruim = False; ns["_goto_teimoso"](q); dorme.clear(); leu = []

    async def evaluate(js):
        leu.append(js)
        if len(leu) == 1:
            raise RuntimeError("Execution context was destroyed")
        return len(leu) >= 30
    q.evaluate = evaluate
    await q.goto("https://ivibet4.com/pt/prematch/football/1/2")
    ok("Ivibet: espera os mercados aparecerem", len(leu) == 30 and sum(dorme) == 14.5)
    leu.clear(); await q.goto("https://ivibet.com/"); await q.goto("https://x.casa/pt/prematch/1")
    ok("página inicial e outra casa: não espera", not leu)
    ok("erro que não é de rede: não repete", await recarrega(ivi, "Target crashed") == "caiu" and len(idas) == 1)


async def clique():
    async def corre(erros, link="https://1win.com/betting/match/1"):
        page, vezes = types.SimpleNamespace(_ja_aberta=None), []

        async def abrir(pg, *a, **k):
            vezes.append(pg._ja_aberta)
            if erros:
                raise RuntimeError(erros.pop(0))
            return False, "odd lida", 1.72, {}

        async def limpar(pg):
            pass
        ns = {"re": re, "asyncio": asyncio, "_aceita_menos": lambda f: f, "CP": types.SimpleNamespace(dolar=lambda: 5.0), "_r": str,
              "W": types.SimpleNamespace(abrir=abrir, limpar=limpar, link_jogo=lambda u: u if "/match/" in u else None)}
        exec(compile(ast.Module(pega("_1win"), []), "a", "exec"), ns)
        try:
            r = (await ns["_1win"](page, {"link": link, "pick": "p", "jogo": "j"}, 100.0, True, 1.669))[1]
        except RuntimeError as e:
            r = "erro: " + str(e)
        return r, vezes, page._ja_aberta
    async def saldo(leituras, depois=()):
        """01/01 (Bika 11:50): o cupom abre com R$ 0,00 e o saldo chega depois. leituras = o que a carteira mostra; depois = após o clique."""
        ls, ds, feito = list(leituras), list(depois), []

        async def ler(pg):
            tx = (ds.pop(0) if len(ds) > 1 else ds[0]) if feito and ds else ls.pop(0) if len(ls) > 1 else ls[0]
            return {"carteira": tx, "texto": "x"}

        async def abrir(pg, *a, **k):
            return True, "", 2.0, await ler(pg)

        async def poe(pg, v):
            return True

        async def limpar(pg):
            pass

        async def apostar(pg):
            feito.append(1)
            return False, "a 1win recusou: cotação mudou"

        async def nada(*a, **k):
            pass
        num = lambda s: float(re.sub(r"[^\d,]", "", s).replace(",", ".")) if re.search(r"\d", s) else None
        ns = {"re": re, "asyncio": asyncio, "_aceita_menos": lambda f: f, "CP": types.SimpleNamespace(dolar=lambda: 5.0), "_r": str, "_odd_ok": lambda *a: None, "_gs": lambda *a: None, "clicou": lambda: None,
              "_1win_clicar": apostar, "W": types.SimpleNamespace(abrir=abrir, limpar=limpar, ler=ler, num_br=num, por_valor=poe, ganho=lambda i: 200.0, BASE="b")}
        exec(compile(ast.Module(pega("_1win"), []), "a", "exec"), ns)
        r = await ns["_1win"](types.SimpleNamespace(wait_for_timeout=nada, goto=nada, _ja_aberta=None), {"link": "l", "pick": "p", "jogo": "j"}, 100.0, True, 1.5)
        return r, len(feito)
    r, n = await saldo(["R$ 0,00", "R$ 0,00", "R$ 1723,50"], ["R$ 1723,50"]); ok("saldo ainda carregando: espera e segue", n == 1)
    ok("  ... recusa da casa com saldo igual: fica em dúvida, para conferir antes de repetir", not r[0] and "não confirmou" in r[1])
    r, n = await saldo(["R$ 0,00"]); ok("zero o tempo todo: não aposta", n == 0 and "💸" in r[1])
    r, n = await saldo(["R$ 1723,50"], ["R$ 0,00", "R$ 1723,50"]); ok("depois do clique, zero carregando não vira 'aceitou'", not r[0])
    r, n = await saldo(["R$ 1723,50"], ["R$ 1623,50"]); ok("depois do clique, o saldo caiu o valor: aceitou", r[0])
    T = "Locator.click: Timeout 10000ms exceeded"
    r, v, fim = await corre([T])
    ok("clique na odd travou: tenta na mesma página, sem recarregar", r == "odd lida" and v == [None, "https://1win.com/betting/match/1"] and fim is None)
    r, v, _ = await corre([T, T]); ok("travou 2 vezes: para (o vigia assume)", r.startswith("erro") and len(v) == 2)
    r, v, _ = await corre(["net::ERR_FAILED"]); ok("outro erro: como antes", r.startswith("erro") and len(v) == 1)
    r, v, _ = await corre([T], "https://1win.com/?sharebet=1"); ok("cupom: como antes", r.startswith("erro") and len(v) == 1)


def reinicio():
    linha = next(x for x in (RAIZ / "clientes/pode_reiniciar.sh").read_text(encoding="utf-8").splitlines() if x.startswith("f="))
    d = tempfile.mkdtemp()
    c = sqlite3.connect(d + "/clientes.db")
    c.execute("create table apostas(status, msg, quando)")

    def conta(*l):
        c.execute("delete from apostas"); c.executemany("insert into apostas values(?,?,?)", l); c.commit()
        return subprocess.run(["bash", "-c", f"P={d}\n" + linha.replace("/opt/robo/venv/bin/python", sys.executable) + "\necho $f"], capture_output=True, text=True).stdout.strip()
    t = time.time()
    ok("nova tentativa esperando: não reinicia", conta(("erro", "❌ x · 🔁 tento de novo em 90 s", t - 200)) == "1")
    ok("tentativa velha ou já cancelada: pode", conta(("erro", "❌ x · 🔁 tento de novo em 90 s", t - 900), ("erro", "❌ x · o robô reiniciou antes de tentar de novo", t), ("feita", "ok", t)) == "0")
    ok("aposta na fila: não reinicia", conta(("fila", "", t)) == "1")

asyncio.run(saude()); asyncio.run(goto()); asyncio.run(clique()); reinicio()
for n, c in rs:
    print("ok  " if c else "ERRO", n)
print(f"{sum(c for _, c in rs)} de {len(rs)}")
sys.exit(0 if all(c for _, c in rs) else 1)
