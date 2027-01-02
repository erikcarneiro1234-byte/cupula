"""30/12 (Victor): esportes do cliente, superodds da 99play por liga/odd e entrada pelo código do bot. Sem rede, sem banco real.
Uso: python testes/clientes_filtros.py [chromium]   (com o caminho do chromium: abre a página de verdade, com servidor falso)"""
import ast
import hashlib
import json
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "clientes"))
import filtros as FI

erros = n = 0


def ver(nome, certo, extra=""):
    global erros, n
    n += 1
    erros += not certo
    print("ok  " if certo else "ERRO", nome, "" if certo else extra)


def pegar(arq, nomes, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [x for x in arv.body if getattr(x, "name", None) in nomes or (isinstance(x, ast.Assign) and getattr(x.targets[0], "id", None) in nomes)]
    exec(compile(arv, arq, "exec"), ns)
    return types.SimpleNamespace(**ns)


# ---- ler o esporte
for txt, k in {"Vôlei": "volei", "Futebol": "futebol", "soccer": "futebol", "football": "fut_americano", "tenis_mesa": "outros", "hoquei": "hoquei", "Football League": "futebol", "Futebol Americano": "fut_americano", "Múltiplos esportes": None, "Futebol americano": "fut_americano", "fut_americano": "fut_americano", "basketball": "basquete",
               "Tênis de mesa": "outros", "Tênis": "tenis", "Hóquei no gelo": "hoquei", "E-Soccer": "esports", "esports": "esports", "CS2": "esports", "mma": "lutas",
               "handball": "outros", "": None, "Xadrez": None}.items():
    ver(f"esporte {txt!r}", FI.esporte(txt) == k, FI.esporte(txt))
POST = "🏠 Stake.com\n🆚 Cannes x Nice\n⚽️ Vôlei\n📌 Nice (-1,5) - Handicap de sets\n🏷 4.10"
ver("post: vale o escrito, não a bola", FI.esportes_do_post(POST) == ["volei"])
ver("post com cabeçalho e bloco", FI.esportes_do_post("🏠 Captainsbet\n🆚 A x B\n💰 1,25u\n📆 30/12\n🏠 Captainsbet\n🆚 A x B\n⚽️ Hóquei\n📌 B") == ["hoquei"])
ver("post múltipla", FI.esportes_do_post("🆚 A x B\n⚽️ Futebol\n📌 A\n🆚 C x D\n🏀 Basquete\n📌 C") == ["futebol", "basquete"])
ver("post sem esporte", FI.esportes_do_post("🆚 A x B\n📌 A vence") == [None])
SO = {"casa": "99play", "jogo": "Boston Celtics x Miami Heat", "liga": "NBA", "odd": 1.65, "texto": "🔥 Super Odd · 99play\n🏀 Boston Celtics x Miami Heat · NBA\nPontos: X"}
ver("superodd: emoji", FI.esporte_da_so(SO) == "basquete")
ver("superodd sem emoji: liga", FI.esporte_da_so({"jogo": "a x b", "liga": "NBA", "texto": ""}) == "basquete")
dj = {"jogo": "Musetti x Djokovic", "texto": "⚽ Musetti x Djokovic · Six Kings Slam", "mercado": "Djokovic vencer um set", "lado": "Sim"}
ver("superodd de tênis com a bola de futebol", FI.esporte_da_so(dict(dj, liga="Six Kings Slam")) == "tenis" and FI.esporte_da_so(dict(dj, liga="Torneio X")) is None)
ver("superodd da Premier League", FI.esporte_da_so({"jogo": "A x B", "liga": "Premier League", "texto": "⚽ A x B · Premier League", "mercado": "A total de faltas", "lado": "Mais de 10,5"}) == "futebol")
for jogo, liga, r in [("a x b", "NBA", True), ("a x b", "WNBA", False), ("a x b", "NBA G League", False), ("a x b", "NBA 2K26", False), ("a x b", "NCAAB", False),
                      ("Boston Celtics x Miami Heat", "", True), ("Celtics x Heat", "", True), ("Toledo Rockets x Buffalo Bulls", "", False), ("Real Madrid x Heat", "", False)]:
    ver(f"NBA? {jogo} {liga}", FI.e_nba(jogo, liga) is r)
# ---- a regra por casa
FX = {"min": 1.5, "max": 1.7}
F99 = {"filtros": {"99play": {"esp": {"futebol": FX, "nba": FX}, "alerta": True}}}
av = lambda cf, casa="99play", odd=1.6, e="futebol", jogo="a x b", liga="": FI.avaliar(cf, casa, odd, e if isinstance(e, list) else [e], jogo, liga)
m = lambda *a, **k: av(*a, **k)[0]
ver("nada configurado = pega tudo, até sem saber o esporte", m({}, odd=9, e=None) is None and m({"filtros": {}}, odd=None) is None)
ver("99play: futebol 1,50 a 1,70 passa", all(m(F99, odd=o) is None for o in (1.5, 1.6, 1.7)))
ver("99play: 1,49 e 1,71 não", "1,49" in (m(F99, odd=1.49) or "") and "1,71" in (m(F99, odd=1.71) or ""))
ver("99play: NBA passa, outro basquete e hóquei não", m(F99, e="basquete", liga="NBA") is None and m(F99, e="basquete", liga="Euroliga") and m(F99, e="hoquei"))
ver("outra casa continua pegando tudo", m(F99, casa="betou", odd=5, e="hoquei") is None)
ver("sem esporte: não aposta", "não consegui" in m(F99, e=None))
ver("múltipla com um esporte fora ou desconhecido", m(F99, e=["futebol", "volei"]) and m(F99, e=["futebol", None]))
D = {"filtros": {"99play": {"esp": {"futebol": {"min": None, "max": 1.7}, "volei": {"min": 2, "max": None}, "tenis": {"min": None, "max": None}}, "alerta": False}}}
ver("cada esporte tem a sua odd", m(D, odd=1.6) is None and m(D, odd=2.2) and m(D, odd=2.2, e="volei") is None and m(D, odd=1.6, e="volei") and m(D, odd=50, e="tenis") is None)
ver("alerta só quando passou da máxima", av(F99, odd=2)[1] and not av(F99, odd=1.2)[1] and not av(F99, odd=2, e="volei")[1] and not av(F99, odd=1.6)[1])
ver("alerta só acima de 1u e se marcou", FI.alertar(F99, "99play", 1.01) and not FI.alertar(F99, "99play", 1) and not FI.alertar(D, "99play", 3) and not FI.alertar(F99, "betou", 3))
G = {"filtros": {"*": {"esp": {"futebol": {"min": None, "max": 3}}}, "betou": {"esp": {"volei": {"min": None, "max": None}}}}}
ver("todas as casas vale onde não há filtro próprio", m(G, casa="ivibet", e="volei") and m(G, casa="ivibet", odd=3.5) and m(G, casa="betou", odd=9, e="volei") is None)
CS = {"99play": 1, "betou": 1}


def falha(q, cf=None):
    try:
        FI.mudar(cf or {}, q, CS)
    except ValueError as e:
        return str(e)


ver("salvar", FI.mudar({}, {"casa": "99play", "alerta": True, "esp": {"nba": {"min": "1,5", "max": "1.70"}, "futebol": {"min": 1.5, "max": 1.7}, "x": {}}}, CS) == F99["filtros"])
ver("tirar", FI.mudar(F99, {"casa": "99play", "tirar": 1}, CS) == {})
f1 = lambda lo, hi: falha({"casa": "betou", "esp": {"futebol": {"min": lo, "max": hi}}})
ver("recusa o que não faz sentido", falha({"casa": "zz"}) and falha({"casa": "betou", "esp": {}}) and "Futebol" in f1(2, 1.5) and f1("abc", "") and f1("", "nan") and not f1("", ""))
# ---- dentro do decidir de verdade
A = types.SimpleNamespace(base=lambda k: k.split("~")[0], NOME={}, n_conta=lambda k: 1)
R = pegar("clientes/robo_cli.py", {"decidir", "_filtrar", "_lim_tip", "PECA_MIN", "rodizio", "repartir", "junta_sobra", "SOBRA_MIN", "texto_falta", "_avisa_falta", "valores_contas", "SO_CLONES", "clones", "clones_com", "nas_clones", "ja_apostado", "unidade_de", "contas_de", "sem_limite_dia"},
          {"no_stop": lambda c: False, "re": re, "json": json, "A": A, "FI": FI, "CP": None, "MP": types.SimpleNamespace(ativo=lambda c: True), "math": __import__("math"),
           "OR": __import__("types").SimpleNamespace(tem_outro=lambda *a: False), "TG": None, "CP": None, "ja_tem": lambda *a, **k: False, "ja_tem_boost": lambda *a: False, "em_duvida": lambda *a: False, "ja_hoje": lambda c: 0})
cli = lambda **cf: {"id": 5, "admin": 0, "plano": "pro", "casas_ok": ["99play", "cocobet"], "casas_off": [], "casas": {}, "cfg": {"unidade": 50, "teto": 200, "lim_dia": 1000, "modo": "real", **cf}}
t = lambda **k: {"jogo": "a x b", "pick": "x", "odd": 1.6, "u": 1, **k}
d = lambda c, casa, tt: R.decidir(c, [(casa, tt)], None, "aguas")[0]
ver("decidir: na faixa vai", d(cli(**F99), "99play", t(_so={"liga": "x"}, _esp=["futebol"])) == "fila")
ver("decidir: superodd 2,40 não vai", d(cli(**F99), "99play", t(_so={}, _esp=["futebol"], odd=2.4)) == "filtro")
ver("decidir: tip comum também segue o filtro da casa", d(cli(**F99), "99play", t(_esp=["volei"])) == "filtro")
al = lambda c, casa="99play", **k: R.decidir(c, [(casa, t(_esp=["futebol"], odd=2.4, **k))], None, "aguas")
x = al(cli(**F99), u=1.8)
ver("alerta: 1,8u acima da máxima avisa e não aposta", x[0] == "filtro" and x[1] == 0 and x[4] and x[4]["_alerta"] and "te avisei" in x[3], x)
ver("alerta: 1u não avisa", al(cli(**F99), u=1)[4] is None)
ver("alerta: casa que o cliente não conectou não avisa", al(dict(cli(**F99), casas_ok=["cocobet"]), u=3)[4] is None)
import asyncio
msgs = []
sys.modules["bot_cli"] = types.SimpleNamespace(avisar=lambda cid, txt: msgs.append(txt))
# 01/01 (Bika: "1win não está aceitando odd menor que 1,6 e meu filtro é 1,49"): ele só salvou nas outras casas
_bk = {"filtros": {"br365": {"esp": {"futebol": {"min": 1.49}, "nba": {"min": 1.49}}}, "99play": {"esp": {"futebol": {"min": 1.45}, "tenis": {"min": None}}}}}
ver("casa sem filtro usa a mínima do cliente nas outras", FI.odd_min(_bk, "1win", ["futebol"]) == 1.49, FI.odd_min(_bk, "1win", ["futebol"]))
ver("  ... também no esporte que ele não pôs", FI.odd_min(_bk, "1win", ["hoquei"]) == 1.49 and FI.odd_min(_bk, "1win", [None]) == 1.49)
ver("  ... a casa com filtro continua com o dela", FI.odd_min(_bk, "99play", ["futebol"]) == 1.45 and FI.odd_min(_bk, "99play", ["tenis"]) is None)
ver("  ... mínima maior que 1,60 não passa para as outras casas; sem filtro nenhum = 1,60", FI.odd_min({"filtros": {"br365": {"esp": {"futebol": {"min": 2}}}}}, "1win", ["futebol"]) is None and FI.odd_min({}, "1win", ["futebol"]) is None)
NM = pegar("clientes/robo_cli.py", {"_na_mao", "unidade_de"}, {"asyncio": asyncio, "re": re, "A": types.SimpleNamespace(nome=lambda k: k), "TG": types.SimpleNamespace(TIPSTER={"superodds": "Superodds"}), "CASA_SITE": {}})
asyncio.run(NM._na_mao(cli(**F99), "99play", dict(x[4], link="https://99play.me/x"), "superodds", 50))
ver("texto do alerta", "acima da sua máxima" in msgs[0] and "Vale 1,80u" in msgs[0] and "não apostou" in msgs[0] and "R$ 50,00" in msgs[0] and "não deixou" not in msgs[0] and "aba Filtros" not in msgs[0], msgs)
print(msgs[0])
asyncio.run(NM._na_mao(cli(), "99play", t(link=""), "superodds"))
ver("aviso de casa barrada segue igual", "não deixou o robô conectar" in msgs[1] and "aposte na mão" in msgs[1])
ver("decidir: a segunda conta da casa segue o mesmo filtro", R._filtrar(F99, [("99play~2", t(_esp=["volei"]))])[1])
ver("decidir: outra casa não muda", d(cli(**F99), "cocobet", t(_esp=["volei"], odd=9)) == "fila")
ver("decidir: sem filtro, nada muda", d(cli(), "99play", t(odd=9)) == "fila")
duas = R.decidir(cli(**F99), [("99play", t(_esp=["volei"])), ("cocobet", t(_esp=["volei"]))], None, "aguas")
ver("decidir: barrada numa casa, vai na outra da tip", duas[0] == "fila" and duas[2] == "cocobet", duas[:4])
fonte = (RAIZ / "clientes/robo_cli.py").read_text(encoding="utf-8")
ver("todas as fontes dizem o esporte", fonte.count('_esp"') >= 5 and fonte.count("FI.avaliar(cf") == 2 and fonte.count('.get("_alerta"):') >= 5)
# ---- entrada pelo código
P0 = Path(tempfile.mkdtemp())
DB = P0 / "clientes.db"


def db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("create table clientes(id integer primary key, nome text, chave text, tg_chat text)")
    c.executescript("create table entradas(cod text primary key, cliente integer, vence real); create table sessoes(chave text primary key, cliente integer, criado real);")
    c.execute("insert into clientes values(5,'B',?,'99')", (hashlib.sha256(b"link").hexdigest(),))
env = []
B = pegar("clientes/bot_cli.py", {"codigo_entrada", "mandar_entrada", "mensagem", "cliente_do_chat", "PAINEL_URL", "ENTRADA_MIN", "SUPORTE"},
          {"db": db, "secrets": secrets, "hashlib": hashlib, "time": time, "tg": lambda met, **k: env.append(k), "menu": lambda *a: env.append({"text": "menu"}), "_evento": lambda *a: None})
P = pegar("clientes/painel.py", {"_h", "cliente_da_chave", "entrar_codigo", "novo_link", "SESSAO_DIAS"},
          {"db": db, "secrets": secrets, "hashlib": hashlib, "time": time, "re": re, "_trava": threading.Lock()})
fala = lambda chat, txt: B.mensagem({"chat": {"id": chat, "type": "private"}, "text": txt})
fala(99, "/start entrar")
cod = re.search(r"<code>(.+?)</code>", env[-1]["text"]).group(1)
ver("bot manda o código e o botão", env[-1]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("#entrar=" + cod.replace("-", "")))
fala(77, "/entrar")
ver("Telegram desconhecido não recebe código", "<code>" not in env[-1]["text"] and "ainda não está ligado" in env[-1]["text"])
fala(99, "/start")
ver("/start normal segue no menu", env[-1]["text"] == "menu")
with db() as c:
    ver("o código não fica escrito no banco", cod.replace("-", "") not in str([tuple(r) for r in c.execute("select * from entradas")]))
c5, k = P.entrar_codigo(cod.lower())
ver("código entra (minúscula e traço valem)", c5 and c5["id"] == 5 and P.cliente_da_chave(k)["id"] == 5)
ver("serve uma vez só", P.entrar_codigo(cod) == (None, None))
ver("o link antigo e o outro aparelho continuam", P.cliente_da_chave("link")["id"] == 5)
ver("código errado não entra", P.entrar_codigo("AAAAAAAA") == (None, None) and P.entrar_codigo("") == (None, None))
velho = B.codigo_entrada(5)
novo = B.codigo_entrada(5)
ver("código novo cancela o anterior", P.entrar_codigo(velho)[0] is None and P.entrar_codigo(novo)[0])
velho = B.codigo_entrada(5)
with db() as c:
    c.execute("update entradas set vence=?", (time.time() - 1,))
ver("vencido não entra", P.entrar_codigo(velho) == (None, None))
P.novo_link(5)
ver("link novo tira todos os aparelhos", P.cliente_da_chave(k) is None and P.cliente_da_chave("link") is None)

# ---- a página de verdade
if len(sys.argv) > 1:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from playwright.sync_api import sync_playwright
    st = {"in": False, "cf": {"unidade": 50, "teto": 200, "lim_dia": 0, "stop": 0, "modo": "teste"}}

    def eu():
        return {"nome": "B", "admin": 0, "plano": "Pro", "plano_k": "pro", "pago_ate": "2027-01-01", "proxy": False, "casas": [{"k": k, "n": k, "logo": k, "conta": 1, "api": 0, "apr": 0, "estado": e, "ativa": True, "saldo": None} for k, e in (("99play", "ok"), ("betou", ""))], "bot": True, "track": True, "tg_passo": "tel", "grupos": [],
                "telegram": None, "tg_pronto": True, "tg_grupos": [], "varredura": [], "ativo": True, "preco": 97, "mp_pronto": True, "limites": {}, "ev_pode": False, "ev_casas": [],
                "planos_pagos": [], "filtro": {"esportes": FI.ESPORTES, "atalho": FI.ATALHO}, "config": st["cf"]}

    class S(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def r(self, o, cod=200, tipo="application/json"):
            b = o if isinstance(o, bytes) else json.dumps(o).encode()
            self.send_response(cod); self.send_header("Content-Type", tipo + "; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            if self.path.startswith("/cliente/api/eu"):
                return self.r(eu()) if st["in"] else self.r({"erro": "entrar"}, 401)
            if self.path.startswith("/cliente/api"):
                return self.r({"apostas": [], "hoje": {"n": 0, "valor": 0}, "mes": {"n": 0, "valor": 0, "fechadas": 0, "lucro": 0, "roi": None, "acerto": None}, "tipster": [], "mais": 0,
                               "track": {"hoje": {"n": 81, "lucro": 139.33, "green": 20, "red": 24, "abertas": 37, "roi": 5.6}, "mes": {"n": 93, "lucro": -20.5, "green": 20, "red": 26, "abertas": 47, "roi": -0.8}}})
            self.r((RAIZ / "clientes/web/index.html").read_bytes(), tipo="text/html")

        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path.endswith("/entrar"):
                st["in"] = str(q.get("codigo") or "").replace("-", "").upper() == "ABCDEFGH"
                return self.r({"ok": True}) if st["in"] else self.r({"erro": "código errado"}, 403)
            try:
                st["cf"]["filtros"] = FI.mudar(st["cf"], q, CS)
            except ValueError as e:
                return self.r({"erro": str(e)}, 400)
            self.r(eu())
    srv = ThreadingHTTPServer(("127.0.0.1", 0), S)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    U = f"http://127.0.0.1:{srv.server_port}/cliente/"
    FOTOS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=sys.argv[1])
        pg = br.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg.route(re.compile("fonts\\."), lambda r: r.abort())
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(U)
        ver("celular: a entrada mostra o botão do Telegram", pg.locator("a[href='https://t.me/Cupulauto_bot?start=entrar']").is_visible())
        FOTOS and pg.screenshot(path=str(FOTOS / "entrada.png"))
        pg.fill("#entCod", "zzzz-zzzz"); pg.click("#entBt"); pg.wait_for_function("document.querySelector('#msgEntrar').textContent.includes('errado')")
        ver("código errado: avisa e deixa tentar de novo", pg.locator("#entBt").is_enabled())
        pg.fill("#entCod", "abcd-efgh"); pg.click("#entBt"); pg.wait_for_selector("#ola", state="visible")
        pg.wait_for_function("document.getElementById('kHoje').textContent.includes('139')")
        ver("lucro de hoje e do mês do Track", pg.inner_text("#kMes") == "-R$ 21" and "Track" in pg.inner_text("#kNota"), pg.inner_text("#kMes"))
        FOTOS and pg.screenshot(path=str(FOTOS / "inicio.png"))
        ver("código certo: entra", True)
        st["in"] = False
        pg.goto("about:blank"); pg.goto(U + "#entrar=ABCDEFGH"); pg.wait_for_selector("#ola", state="visible")
        ver("botão da mensagem: entra e tira o código do endereço", "ABCDEFGH" not in pg.url)
        pg.evaluate("location.hash='filtros'"); pg.wait_for_selector("#fCasa")
        diz = lambda txt: pg.wait_for_function("t => document.querySelector('#fMsg').textContent.includes(t)", arg=txt)
        ver("começa sem filtro nenhum", "Nenhum filtro" in pg.inner_text("#filtroLista") and not pg.locator("[data-esp]").count())
        pg.select_option("#fCasa", "99play"); pg.click("#fAtalho"); pg.check("#fAlerta"); ver("a sugestão só preenche, não salva", "filtros" not in st["cf"])
        pg.click("#fSalvar"); diz("salvo")
        ver("salva a sugestão na 99play", st["cf"]["filtros"] == F99["filtros"] and "1,50 a 1,70" in pg.inner_text("#filtroLista"))
        FOTOS and pg.screenshot(path=str(FOTOS / "filtros.png"), full_page=True)
        pg.select_option("#fCasa", "betou"); ver("outra casa abre limpa", pg.locator("[data-esp]:checked").count() == 0 and not pg.locator("[data-emin=futebol]").is_visible())
        pg.click("#fSalvar"); diz("pelo menos um esporte")
        pg.check("[data-esp=futebol]"); pg.fill("[data-emin=futebol]", "1,40"); pg.check("[data-esp=volei]"); pg.fill("[data-emax=volei]", "2"); pg.click("#fSalvar"); diz("salvo")
        ver("filtro da segunda casa não mexe no da primeira", st["cf"]["filtros"]["betou"] == {"esp": {"futebol": {"min": 1.4, "max": None}, "volei": {"min": None, "max": 2.0}}, "alerta": False} and st["cf"]["filtros"]["99play"] == F99["filtros"]["99play"])
        pg.click("[data-feditar='99play']")
        ver("editar abre o filtro salvo preenchido", pg.input_value("#fCasa") == "99play" and pg.input_value("[data-emax=nba]") == "1,70" and pg.is_checked("#fAlerta") and not pg.is_checked("[data-esp=volei]"))
        pg.fill("[data-emax=nba]", "5"); pg.fill("#fLim", "50"); pg.click("#fSalvar"); diz("salvo")
        ver("editar muda só o que mexi, sem apagar", st["cf"]["filtros"]["99play"]["esp"]["nba"] == {"min": 1.5, "max": 5.0} and st["cf"]["filtros"]["99play"]["lim"] == 50 and "betou" in st["cf"]["filtros"] and "limite da aposta até R$ 50" in pg.inner_text("#filtroLista"), st["cf"]["filtros"])
        FOTOS and pg.screenshot(path=str(FOTOS / "editar.png"), full_page=True)
        pg.click("[data-ftirar='99play']"); diz("tirado")
        ver("tirar o filtro", list(st["cf"]["filtros"]) == ["betou"])
        ver("cabe no celular", pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        ver("sem erro na página", not errs, errs)
        br.close()
print(f"{n - erros} de {n}")
sys.exit(1 if erros else 0)
