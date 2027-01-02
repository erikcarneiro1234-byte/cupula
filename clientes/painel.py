"""26/12/2026 (dono: vender a automação por assinatura, painel estilo Evobo, "quanto menos coisa o cliente precisar fazer
é melhor"): painel do cliente da Cúpula Auto — https://150-230-229-46.sslip.io/cliente/

- Entrada por link pessoal (/cliente/?k=CHAVE) que o dono manda pelo Telegram; o painel guarda um cookie (só o sha256 da
  chave fica no banco). Depois entra o login por código no Telegram (precisa de um bot próprio).
- Conectar casa: abre uma tela virtual só daquele cliente (Xvfb + x11vnc, vista pelo noVNC do serviço clientes-vnc com
  token) com o Chrome do robô na casa, saindo pelo proxy DO CLIENTE. O cliente entra normalmente; ao tocar em "Terminei",
  guardamos só a sessão (perfil + cookies), nunca a senha.
- O dono (admin) cria clientes, libera casas por cliente, cadastra o proxy e marca o pagamento.
Banco: /opt/clientes/clientes.db (sqlite). Perfis: /opt/clientes/c<ID>/perfis/<casa>.
Roda com o Python do robô (playwright): /opt/robo/venv/bin/python /opt/clientes/painel.py (serviço cupula-clientes)."""
import asyncio
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qs

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import pagamento as MP          # 26/12 (dono): Mercado Pago
import telegram_cli as TG       # 26/12 (dono): Telegram do próprio cliente -> grupos dele
import ganhos as GA             # 30/12: lucro do cliente = Track dele
import apelido as AP            # 31/12: começo do e-mail de cada conta
import login_casa as LC         # 31/12 (Victor): login automático, só para quem salvar
import px_saude as PS             # 31/12: o proxy abre conexão com a casa?
import vigia as VG              # 31/12 (Victor): separa e junta os erros das apostas
import filtros as FI            # 30/12 (Victor): esportes e odd que o cliente escolheu em cada casa
import sessao as SE              # 02/01: o saldo no topo da página, na hora de conectar
import perdidas as PD           # 01/01 (Victor): tips que chegaram com o robô pausado

PASTA = Path(os.environ.get("CLIENTES_PASTA", "/opt/clientes"))
DB = PASTA / "clientes.db"
TOKENS = PASTA / "vnc_tokens"          # websockify --token-source (um arquivo por janela aberta)
PORTA = 8390
MAX_JANELAS = 3                        # memória: cada janela é um Chrome (~350 MB)
JANELA_MIN = 15                        # fecha sozinha depois de 15 min
COOKIE = "cli"
# 26/12 (dono: "não é possível usar o teclado numérico"): o Xvfb fica com o NumLock desligado -> o x11vnc troca as teclas
# do teclado numérico pelas normais
TECLADO_NUM = ("KP_0-0,KP_1-1,KP_2-2,KP_3-3,KP_4-4,KP_5-5,KP_6-6,KP_7-7,KP_8-8,KP_9-9,KP_Decimal-period,KP_Separator-comma,"
               "KP_Add-plus,KP_Subtract-minus,KP_Multiply-asterisk,KP_Divide-slash,KP_Enter-Return")

# casas que o painel conhece (o dono libera por cliente). api=1: conecta com chave, não com janela (próxima etapa)
# 30/12 (dono: "deixar tudo 100% pros próximos clientes"): a janela de conectar é um Chrome COMUM em todas as casas (o
# captcha/reCAPTCHA recusa o navegador controlado pelo robô — 1win, 99play, Thunderpick); "pw": 1 = janela antiga pelo
# Playwright (CocoBet/Bota Ficha guardam cookies de sessão que só ele lê). "proxy": 1 = a casa recusa o IP do servidor.
CASAS = [
    {"k": "betou", "n": "Betou", "url": "https://betou.fun/sports", "sessao": 1},   # 31/12 (Bika: 3 vezes "não estava logada"): guarda os cookies antes de fechar e vê o que a janela mostrava
    {"k": "ivibet", "n": "Ivibet", "url": "https://ivi-betwins.com/pt"},
    {"k": "betako", "n": "Betako", "url": "https://betako.space/"},   # 30/12: /esportes dá 403 (Cloudflare) para quem chega de fora; a página inicial abre   # 30/12: betako.io saiu do ar (Bika: DNS_PROBE_FINISHED_NXDOMAIN)
    {"k": "cocobet", "n": "CocoBet", "url": "https://cocobet.win/br/sportsbook", "sessao": 1},
    {"k": "mystake", "n": "MyStake", "url": "https://mystake.win/br/sportsbook", "sessao": 1},   # 30/12 (dono): clone da CocoBet; mystake.win abre pelo servidor (o .com dava 403; o proxy do Soler recusa o .win: 572)   # 30/12 (Soler: INVALID_V3_CODE no login): Chrome comum
    {"k": "botaficha", "n": "Bota Ficha", "url": "https://botaficha.bet/esportes", "sessao": 1},
    {"k": "luckvolt", "n": "LuckVolt", "url": "https://luckvolt-b3.com"},
    {"k": "1win", "n": "1win", "url": "https://1win.com/pt"},   # 30/12 (Soler: erro no captcha do login): Chrome comum
    {"k": "bullsw", "n": "Bullsw", "url": "https://bullsw.com/"},
    {"k": "copawin", "n": "CopaWin", "url": "https://wncopa.com/", "proxy": 1},   # 30/12: o site recusa o IP do servidor (403)
    {"k": "br365", "n": "BR365", "url": "https://br365.xyz/sports"},
    {"k": "99play", "n": "99play", "url": "https://99play.io/sports"},
    # 30/12 (dono: "adicionar todas as casas que eu usava pras superodds"): mesma plataforma da BR365/99play (mesma API e bilhete)
    {"k": "velvetspin", "n": "Velvet", "url": "https://velvetspin.fun/sports"},
    {"k": "betaro", "n": "Betaro", "url": "https://betarobet.com/sports"},
    {"k": "trunfobet", "n": "Trunfo", "url": "https://trunfopt.com/sports"},
    {"k": "jogou", "n": "Jogou", "url": "https://jogou.io/esportes/odds"},   # 30/12 (dono)   # 30/12 (Soler: captcha não preenchia): Chrome comum   # 29/12: mesma plataforma da BR365   # 28/12: mercado normal das tips do Peixe
    {"k": "chutedasorte", "n": "Chute da Sorte", "url": "https://br-chutedasorte.com/"},   # 31/12 (Victor): login com captcha (o cliente passa na janela)
    {"k": "thunderpick", "n": "Thunderpick", "url": "https://thunderpick.io/"},   # 29/12 (dono: autorizada): o cliente passa o Cloudflare/captcha na janela
    {"k": "captainsbet", "n": "Captainsbet", "url": "https://captainsbet.com/", "proxy": 1, "aprendendo": 1},   # 30/12 (dono)
    {"k": "apexium", "n": "Apexium", "url": "https://apexiumbet.com/", "aprendendo": 1},   # 30/12 (dono)
    {"k": "cloudbet", "n": "Cloudbet", "api": 1},
    {"k": "golazo", "n": "Golazo", "api": 1},
    {"k": "kalshi", "n": "Kalshi", "api": 1},
]
CASA = {c["k"]: c for c in CASAS}

# 28/12 (dono: "varredura das casas que os grupos do cliente utilizam ... quais já tem automação, quais não dá e por quê"):
# situação de cada casa que aparece nas tips (🏠 da 1ª linha). ok = o robô já aposta (conectar); breve = conecta por chave;
# fazer = abre normal no robô, falta ensinar; nao = não dá (motivo). Testado do servidor em 28/12.
SITUACAO = {
    "cocobet": ("ok", "cocobet"), "mystake": ("ok", "mystake"), "botaficha": ("ok", "botaficha"), "bullsw": ("ok", "bullsw"), "betou": ("ok", "betou"),
    "copawin": ("ok", "copawin"), "1win": ("ok", "1win"), "ivibet": ("ok", "ivibet"), "betako": ("ok", "betako"),
    "luckvolt": ("ok", "luckvolt"),
    "cloudbet": ("breve", "conecta pela chave da API (em breve)"), "4casters": ("breve", "Golazo: conecta pela chave (em breve)"),
    "golazo": ("breve", "conecta pela chave (em breve)"), "kalshi": ("breve", "conecta pela chave (em breve)"),
    # 28/12 (dono: "99, velvet, betaro, br365 e trunfo o robo já sabe. Foi as primeiras que fizemos"): o robô já entra e
    # aposta as SUPERODDS delas; tip de mercado normal: mesma plataforma da Betou (que já aposta), falta ligar
    "99play": ("ok", "99play"),
    "velvetspin": ("ok", "velvetspin"), "velvet": ("ok", "velvetspin"), "betaro": ("ok", "betaro"),   # 30/12: ligadas
    "br365": ("ok", "br365"),
    "trunfobet": ("ok", "trunfobet"), "trunfo": ("ok", "trunfobet"),   # 30/12 (dono): de volta para os clientes
    "jogou": ("ok", "jogou"),   # 30/12
    "chutedasorte": ("ok", "chutedasorte"), "brchutedasorte": ("ok", "chutedasorte"),   # 31/12
    "bingoemcasa": ("fazer", "abre normal no robô: falta ensinar"), "oddsturbo": ("fazer", "abre normal no robô: falta ensinar"),
    "finta": ("fazer", "abre normal no robô: falta ensinar"), "betazo": ("fazer", "abre normal no robô: falta ensinar"),
    "legendz": ("fazer", "abre normal no robô: falta ensinar"), "magicmarkets": ("fazer", "abre normal no robô: falta ensinar"),
    "apexium": ("fazer", "conecte a conta: o robô está aprendendo essa casa"), "apexiumbet": ("fazer", "conecte a conta: o robô está aprendendo essa casa"),
    "stake": ("nao", "a casa bloqueia robôs"),
    "betonline": ("nao", "verificação anti-robô na entrada"),   # 30/12: tirei a MyStake daqui (apagava o "ok" dela)
    # 30/12 (dono: "adiciona captainsbet e apexium pros clientes"): já conectam no painel (a Captainsbet com proxy: Cloudflare
    # recusa o servidor; a pessoa passa uma vez na janela); o bilhete o robô aprende com a 1ª conta conectada
    "captainsbet": ("fazer", "conecte a conta: o robô está aprendendo essa casa"),
    "thunderpick": ("ok", "thunderpick"),   # 29/12 (dono: autorizada): o cliente passa o captcha na janela uma vez
    "bet25": ("nao", "verificação anti-robô na entrada"),
    "overtimesportsbook": ("nao", "aposta por carteira cripto"), "polymarket": ("nao", "aposta por carteira cripto"),
}
_CG = {"t": 0, "d": {}}


def _nome_casa(n):
    n = re.sub(r"\.(com|fun|io|bet|win|me|ag)$", "", n.strip().lower())
    return re.sub(r"[^a-z0-9]", "", n)


def casas_dos_grupos(canais):
    """{canal: [(casa, n_tips)]} das tips dos últimos 14 dias (peixe_posts.json da Cúpula), cache de 5 min."""
    if time.time() - _CG["t"] > 300:
        d = {}
        try:
            P = json.loads(Path("/opt/cupula/peixe_posts.json").read_text(encoding="utf-8"))
        except Exception:
            P = {}
        lim = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 14 * 86400))
        for v in P.values():
            m = re.match(r"\s*🏠\s*([^\n]+)", v.get("texto") or "")
            if not m or (v.get("data") or "")[:10] < lim:
                continue
            for c in re.split(r"\s*/\s*", m.group(1).strip()):
                if c:
                    x = d.setdefault(str(v.get("canal")), {})
                    x[c] = x.get(c, 0) + 1
        _CG.update(t=time.time(), d=d)
    return {str(c): sorted(_CG["d"].get(str(c), {}).items(), key=lambda t: -t[1]) for c in canais}


def varredura(cli, casas):
    lib = {c["k"]: c["estado"] for c in casas}
    out = []
    tg = json.loads(cli["grupos"] or "{}").get("tg") or []
    cg = casas_dos_grupos([g["id"] for g in tg])
    for g in tg:
        itens = []
        for nome, n in cg.get(str(g["id"]), []):
            sit, info = SITUACAO.get(_nome_casa(nome), ("?", "ainda não testada"))
            it = {"n": nome, "q": n, "s": sit}
            if sit == "ok":
                k = info
                it["k"] = k
                it["info"] = ("conectada" if lib.get(k) == "ok" else "pronta: é só conectar") if k in lib else "pronta: peça para liberar"
                it["con"] = lib.get(k) == "ok"
            else:
                it["info"] = info
            itens.append(it)
        out.append({"titulo": g.get("titulo"), "casas": itens})
    return out
# 26/12 (dono: "linkar cada cliente com o telegram dele, e aí sim ele escolhe qual grupo (do telegram dele)"): os grupos de
# tipster vêm do Telegram DO CLIENTE (telegram_cli.grupos); aqui ficam só os sinais da própria Cúpula, que não são grupo dele
GRUPOS = [
    # 29/12 (dono): "retire o EV golazo e o Modelo NBA deixa como em breve. Não vamos deixar os clientes ativar isso ainda"
    {"k": "nba", "n": "Modelo NBA", "d": "Props de jogador por desfalque", "breve": 1},
]
# 29/12 (dono): planos novos. Chaves antigas mantidas (basico=Start, completo=Elite) para não mexer nos clientes.
PLANOS = {"basico": ("Start", 49.90), "pro": ("Pro", 97), "completo": ("Elite", 197), "teste": ("Teste grátis", 0)}
LIMITES = {"basico": (3, 7), "pro": (7, None)}   # 30/12 (dono): o teste grátis de 2 dias = tudo do Elite (sem limite)   # (grupos, casas); None/ausente = sem limite (admin nunca tem limite)
DIAS_TESTE = 2


def limites(cli):
    if cli.get("admin") or (cli.get("plano") == "teste" and not cli.get("pago_ate")):   # teste sem data = liberado pelo dono
        return (None, None)
    return LIMITES.get(cli.get("plano"), (None, None))


def reais(v):
    return f"{float(v):.2f}".replace(".", ",").replace(",00", "")
CONFIG_PADRAO = {"unidade": 50, "teto": 200, "lim_dia": 1000, "stop": 300, "modo": "teste", "contas_modo": "partes", "perdidas": "perguntar", "perdidas_queda": 5, "ev": False, "ev_de": "00:00", "ev_ate": "23:59",
                 "ev_min": 2.0, "ev_odd_min": 1.6, "ev_odd_max": 10.0, "ev_horas": 4, "ev_u_max": 3.0, "ev_u_jogo": 4.0}


# ---------------------------------------------------------------- banco
_trava = threading.Lock()


def db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c


def criar_banco():
    PASTA.mkdir(parents=True, exist_ok=True)
    TOKENS.mkdir(parents=True, exist_ok=True)
    with db() as c:
        # 30/12 (dono: "como o cliente vai saber quais casas só abrem com proxy?"): cada conexão fica registrada (com ou sem
        # proxy, e se o login deu certo) -> o cartão da casa mostra o que já aconteceu de verdade
        c.execute("create table if not exists px_teste(casa text, com_px integer, ok integer, quando real)")
        c.executescript("""
        create table if not exists clientes(id integer primary key, nome text, telegram text, plano text default 'teste',
            pago_ate text, proxy text default '', chave text, admin integer default 0, criado real,
            config text default '{}', grupos text default '{}');
        create table if not exists casas(cliente integer, casa text, liberada integer default 0, estado text default '',
            quando real, primary key(cliente, casa));
        create table if not exists eventos(quando real, cliente integer, texto text);
        create table if not exists alertas(quando real, cliente integer, casa text, texto text, ref text unique);
        create table if not exists pagamentos(id text primary key, cliente integer, plano text, valor real, quando real, vence text);
        create table if not exists entradas(cod text primary key, cliente integer, vence real);
        create table if not exists sessoes(chave text primary key, cliente integer, criado real);
        """)
        try:   # 30/12: proxy próprio de cada conta a mais (casa~2, casa~3...)
            c.execute("alter table casas add column proxy text")
        except Exception:
            pass
        for col in ("ativa integer default 1", "saldo real", "saldo_moeda text", "saldo_t real", "sem_saldo real", "deslogada real", "bloqueada real", "sem_proxy integer default 0", "desl_aviso real", "apelido text", "apelido_meu text", "saldo_ver real"):   # 30/12: saldo / sessão / proxy por casa
            try:
                c.execute(f"alter table casas add column {col}")
            except Exception:
                pass
        try:
            pass
        except sqlite3.OperationalError:
            pass


def _h(k):
    return hashlib.sha256(k.encode()).hexdigest()


def novo_cliente(nome, telegram="", plano="teste", admin=0):
    k = secrets.token_urlsafe(24)
    with _trava, db() as c:
        cur = c.execute("insert into clientes(nome, telegram, plano, chave, admin, criado, config) values(?,?,?,?,?,?,?)",
                        (nome, telegram, plano, _h(k), admin, time.time(), json.dumps(CONFIG_PADRAO)))
        return cur.lastrowid, k


def novo_link(cid):
    k = secrets.token_urlsafe(24)
    with _trava, db() as c:
        c.execute("update clientes set chave=? where id=?", (_h(k), cid))
        c.execute("delete from sessoes where cliente=?", (cid,))   # link novo = os aparelhos antigos saem todos
        c.execute("delete from entradas where cliente=?", (cid,))
    return k


SESSAO_DIAS = 90


def cliente_da_chave(k):
    """link pessoal (chave do cliente) ou aparelho que entrou com o código do bot (sessoes)."""
    if not k:
        return None
    with db() as c:
        r = c.execute("select * from clientes where chave=?", (_h(k),)).fetchone() or c.execute(
            "select c.* from clientes c join sessoes s on s.cliente=c.id where s.chave=? and s.criado>?", (_h(k), time.time() - SESSAO_DIAS * 86400)).fetchone()
    return dict(r) if r else None


def entrar_codigo(cod):
    """30/12 (Bika: "pra conectar no cel não chega"): código de uso único que o @Cupulauto_bot manda no Telegram ligado ao painel
    (bot_cli.codigo_entrada) -> (cliente, chave nova deste aparelho). Não mexe no link nem nos outros aparelhos."""
    cod = re.sub(r"[^A-Z0-9]", "", str(cod or "").upper())
    if len(cod) != 8:
        return None, None
    with _trava, db() as c:
        r = c.execute("select cliente from entradas where cod=? and vence>?", (_h(cod), time.time())).fetchone()
        if not r or c.execute("delete from entradas where cod=?", (_h(cod),)).rowcount != 1:
            return None, None
        k = secrets.token_urlsafe(24)
        c.execute("insert into sessoes(chave, cliente, criado) values(?,?,?)", (_h(k), r["cliente"], time.time()))
        c.execute("delete from sessoes where criado<?", (time.time() - SESSAO_DIAS * 86400,))
    return cliente_da_chave(k), k


def evento(cid, texto):
    with _trava, db() as c:
        c.execute("insert into eventos values(?,?,?)", (time.time(), cid, texto))


def casas_do(cid):
    with db() as c:
        rs = {r["casa"]: dict(r) for r in c.execute("select * from casas where cliente=?", (cid,))}
    return rs


def liberar_casas_novas():
    """30/12 (dono: "Jogou não aparece na lista de casas ainda"): casa pronta ("ok") nova entra liberada para TODOS os
    clientes sozinha (quem já tinha a casa bloqueada pelo admin continua como está: só cria o que falta)."""
    prontas = [k for k, (sit, _) in SITUACAO.items() if sit == "ok" and k in CASA and not CASA[k].get("api")]
    with _trava, db() as c:
        for (cid,) in c.execute("select id from clientes").fetchall():
            for k in prontas:
                c.execute("insert or ignore into casas(cliente, casa, liberada) values(?,?,1)", (cid, k))


def set_casa(cid, casa, **kw):
    with _trava, db() as c:
        c.execute("insert or ignore into casas(cliente, casa) values(?,?)", (cid, casa))
        for k, v in kw.items():
            c.execute(f"update casas set {k}=? where cliente=? and casa=?", (v, cid, casa))


def proxy_pw(v):
    """host:porta:usuário:senha ou http://usuário:senha@host:porta -> proxy do Playwright (None = sem proxy)."""
    v = (v or "").strip()
    if not v:
        return None
    pt = v.split(":")
    if "://" not in v and len(pt) == 4 and pt[1].isdigit():
        return {"server": f"http://{pt[0]}:{pt[1]}", "username": pt[2], "password": pt[3]}
    u = urlparse(v if "://" in v else "http://" + v)
    try:
        porta = u.port
    except ValueError:
        porta = None
    if not u.hostname or not porta:   # 29/12 (Betou do dono: ERR_PROXY_CONNECTION_FAILED): proxy escrito errado -> abre sem proxy
        print("painel: proxy em formato inválido, abrindo sem proxy")
        return None
    return {"server": f"{u.scheme}://{u.hostname}:{u.port}", "username": unquote(u.username or ""),
            "password": unquote(u.password or "")}


# 30/12 (dono: "um lugar para o cliente colocar mais de uma conta... quantas o cliente quiser"; "um proxy para cada conta"):
# conta principal = "betou"; contas a mais = "betou~2", "betou~3"... (perfil e sessão próprios). A conta a mais só abre e
# aposta depois que o dono cadastra o proxy DELA (o cliente paga e manda; o plano dá só o da conta principal).
MULTI_LIVRE = {"trunfobet", "velvetspin", "betaro", "betou", "br365", "99play"}   # 30/12 (dono): casas das superodds — contas a mais SEM proxy próprio (não pegam IP, multicontas liberado pelo dono)


def base(k):
    return str(k or "").split("~")[0]


def n_conta(k):
    p = str(k or "").split("~")
    return int(p[1]) if len(p) > 1 and p[1].isdigit() else 1


def nome_conta(k):
    b = CASA.get(base(k), {}).get("n", base(k))
    return b if n_conta(k) == 1 else f"{b} · conta {n_conta(k)}"


def chave_ok(k):
    return base(k) in CASA and (n_conta(k) == 1 and "~" not in str(k) or n_conta(k) >= 2)


def perfil(cid, casa):
    return PASTA / f"c{cid}" / "perfis" / casa


# ---------------------------------------------------------------- janelas (tela virtual + Chrome)
LOOP = asyncio.new_event_loop()
_pw = {}
_CAD = {}                # 29/12: cadastros por IP (no máximo 5 por hora)
JANELAS = {}
JANELAS_ARQ = PASTA / ".janelas"   # 30/12 (Bika: a janela da CopaWin caiu num reinício do painel): existe enquanto tem janela de
# conectar aberta ou abrindo — quem sobe código espera ele sumir (o reinício do painel derruba as janelas)


def marcar_janelas(abrindo=False):
    try:
        if JANELAS or abrindo:
            JANELAS_ARQ.write_text(json.dumps({"t": time.time(), "abertas": [f"{c}:{k}" for c, k in JANELAS] + (["abrindo"] if abrindo else [])}))
        else:
            JANELAS_ARQ.unlink(missing_ok=True)
    except Exception:
        pass
OCUPADO = PASTA / ".conferindo"   # 30/12: existe enquanto o Terminei confere o login (não reiniciar o painel)            # (cid, casa) -> {"n", "token", "ctx", "procs", "abriu"}


def _rodar_loop():
    asyncio.set_event_loop(LOOP)
    LOOP.run_forever()


def em_loop(coro, espera=90):
    return asyncio.run_coroutine_threadsafe(coro, LOOP).result(espera)


async def _playwright():
    if "p" not in _pw:
        from playwright.async_api import async_playwright
        _pw["p"] = await async_playwright().start()
    return _pw["p"]


def _display_livre():
    # 30/12 (Bika: tela preta na Bullsw): uma tela que acabou de fechar ainda pode estar viva por alguns segundos ->
    # pula número com Xvfb/x11vnc ainda rodando (senão a tela nova não sobe e a janela fica preta)
    usados = {j["n"] for j in JANELAS.values()}
    try:
        vivos = {int(m) for m in re.findall(r"(?:Xvfb|x11vnc -display) :(\d+)", subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout)}
    except Exception:
        vivos = set()
    for n in range(101, 101 + MAX_JANELAS):
        if n not in usados and n not in vivos:
            return n
    return None


async def abrir_janela(cli, casa, cel=False):
    marcar_janelas(abrindo=True)
    try:
        return await _abrir_janela(cli, casa, cel)
    finally:
        marcar_janelas()


async def _abrir_janela(cli, casa, cel=False):
    cid = cli["id"]
    lg, al = (500, 680) if cel else (1280, 800)   # 30/12: no celular em pé a tela da casa abre estreita (letra legível, em vez de 1280 espremido)
    if (cid, casa) in JANELAS:
        return JANELAS[(cid, casa)]["token"]
    n = _display_livre()
    if n is None:
        raise RuntimeError("todas as janelas estão ocupadas agora; tente de novo em alguns minutos")
    # 26/12 (1ª janela do dono: "Target page ... has been closed"): a trava de uma tela antiga ficou para trás e o Xvfb
    # novo não subia -> apaga trava/socket velhos antes e confere que a tela subiu
    for f in (Path(f"/tmp/.X{n}-lock"), Path(f"/tmp/.X11-unix/X{n}")):
        f.unlink(missing_ok=True)
    procs = [subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", f"{lg}x{al}x24", "-nolisten", "tcp"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    await asyncio.sleep(1.5)
    if procs[0].poll() is not None:
        raise RuntimeError("a tela virtual não abriu; tente de novo")
    procs.append(subprocess.Popen(["x11vnc", "-display", f":{n}", "-rfbport", str(5900 + n), "-localhost", "-nopw",
                                   "-forever", "-shared", "-quiet", "-noxdamage",
                                   # 29/12 (dono: "precisa funcionar todas as teclas... as maiúsculas"): -xkb + -skip_lockkeys = o
                                   # x11vnc usa a letra que o navegador do cliente mandou (Caps Lock e Shift já vêm aplicados);
                                   # antes o Caps Lock virava minúscula. -defer/-wait 10 = tela atualiza mais rápido
                                   "-xkb", "-skip_lockkeys", "-defer", "10", "-wait", "10", "-remap", TECLADO_NUM],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    pasta = perfil(cid, casa)
    pasta.mkdir(parents=True, exist_ok=True)
    if (pasta / ".robo").exists():   # 29/12: o robô do cliente está com essa casa aberta -> pede para ele soltar
        (pasta / ".fechar").write_text("1")
        for _ in range(40):
            await asyncio.sleep(1)
            if not (pasta / ".robo").exists():
                break
        else:
            _parar(procs, n)
            raise RuntimeError("o robô está apostando nessa casa agora; tente de novo em 1 minuto")
    for f in ("SingletonLock", "SingletonSocket", "SingletonCookie"):   # trava do Chrome de uma janela que caiu
        (pasta / f).unlink(missing_ok=True)
    extra = {}
    pxv = px_da(cli, casa)
    if n_conta(casa) > 1 and base(casa) not in MULTI_LIVRE:
        pxv = casas_do(cid).get(casa, {}).get("proxy")
        if not proxy_pw(pxv):
            _parar(procs, n)
            raise RuntimeError("essa conta ainda não tem proxy próprio: mande o seu proxy para o suporte da Cúpula")
    if px := proxy_pw(pxv):
        extra["proxy"] = px
    p = await _playwright()
    if not CASA[base(casa)].get("pw"):
        # 29/12 (Thunderpick do dono: "Invalid reCAPTCHA" no login): o reCAPTCHA recusa o navegador controlado pelo
        # Playwright. Quem entra na conta é a PESSOA -> nessa casa a janela é um Chrome comum, sem controle nenhum
        # (nada disfarçado); o robô só reusa a sessão (perfil) depois. Proxy com senha não cabe aqui -> fica o modo antigo.
        _sessao_fica(pasta)
        ponte = None
        servidor_px = px["server"] if px else None
        if px and px.get("username"):   # proxy com senha: o Chrome comum não aceita senha na linha -> ponte local que põe a senha
            ponte, porta = await _ponte_proxy(px)
            servidor_px = f"http://127.0.0.1:{porta}"
        cmd = [p.chromium.executable_path, f"--user-data-dir={pasta}", "--kiosk", "--no-first-run", "--no-default-browser-check",
               "--lang=pt-BR", "--disable-features=Translate", f"--window-size={lg},{al}", "--window-position=0,0",
               "--password-store=basic", "--no-sandbox"] + ([f"--proxy-server={servidor_px}"] if px else []) \
            + ([f"--remote-debugging-port={9300 + n}", "--remote-debugging-address=127.0.0.1"] if CASA[base(casa)].get("sessao") else []) \
            + [CASA[base(casa)]["url"]]
        # 30/12 (Soler: CocoBet "não estava logada"): CocoBet/Bota Ficha guardam o login em cookies DE SESSÃO, que o Chrome
        # apaga ao fechar -> nessas o painel lê os cookies pela porta local (127.0.0.1) antes de fechar e guarda no cookies_X.json
        procs.append(subprocess.Popen(cmd, env={**os.environ, "DISPLAY": f":{n}"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        await asyncio.sleep(2)
        if procs[-1].poll() is not None:
            _parar(procs, n)
            if ponte:
                ponte.close()
            raise RuntimeError("o navegador não abriu; tente de novo em 1 minuto")
        token = secrets.token_urlsafe(18)
        (TOKENS / f"{token}.cfg").write_text(f"{token}: 127.0.0.1:{5900 + n}\n")
        JANELAS[(cid, casa)] = {"n": n, "token": token, "ctx": None, "procs": procs, "abriu": time.time(), "ponte": ponte, "cel": cel,
                                "cdp": 9300 + n if CASA[base(casa)].get("sessao") else None}
        evento(cid, f"abriu a janela da {CASA[base(casa)]['n']}")
        return token
    try:
        ctx = await p.chromium.launch_persistent_context(
            str(pasta), headless=False, no_viewport=True, locale="pt-BR", env={**os.environ, "DISPLAY": f":{n}"},
            args=["--kiosk", "--no-first-run", "--disable-infobars", "--lang=pt-BR", "--disable-features=Translate", f"--window-size={lg},{al}", "--window-position=0,0"], **extra)
    except Exception as e:
        _parar(procs, n)
        print("painel: o Chrome não abriu", casa, repr(e)[:600])
        raise RuntimeError("o navegador não abriu; tente de novo em 1 minuto")
    pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
    try:
        await pg.goto(CASA[base(casa)]["url"], wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        print("painel: a casa demorou para abrir", casa, repr(e)[:120])
        alerta(cli["id"], nome_conta(casa), f"a página da casa não abriu na janela de login: {str(e)[:150]}"
               + (" (com proxy: pode ser o proxy)" if extra.get("proxy") else ""))
    token = secrets.token_urlsafe(18)
    (TOKENS / f"{token}.cfg").write_text(f"{token}: 127.0.0.1:{5900 + n}\n")
    JANELAS[(cid, casa)] = {"n": n, "token": token, "ctx": ctx, "procs": procs, "abriu": time.time(), "cel": cel}
    evento(cid, f"abriu a janela da {CASA[base(casa)]['n']}")
    return token


async def _ponte_proxy(px):
    """proxy http com usuário/senha -> proxy local sem senha (127.0.0.1:porta) que repassa tudo pondo a senha.
    -> (servidor asyncio, porta)."""
    import base64
    up = urlparse(px["server"])
    chave = ("Proxy-Authorization: Basic " + base64.b64encode(f"{px.get('username', '')}:{px.get('password', '')}".encode()).decode()).encode()

    async def cano(a, b):
        try:
            while d := await a.read(65536):
                b.write(d)
                await b.drain()
        except Exception:
            pass
        finally:
            try:
                b.close()
            except Exception:
                pass

    async def lidar(r, w):
        try:
            cab = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 30)
            ur, uw = await asyncio.wait_for(asyncio.open_connection(up.hostname, up.port), 20)
            ls = cab.split(b"\r\n")
            uw.write(b"\r\n".join([ls[0], chave] + [x for x in ls[1:] if not x.lower().startswith(b"proxy-authorization")]))
            await uw.drain()
            await asyncio.gather(cano(r, uw), cano(ur, w))
        except Exception:
            try:
                w.close()
            except Exception:
                pass

    srv = await asyncio.start_server(lidar, "127.0.0.1", 0)
    return srv, srv.sockets[0].getsockname()[1]


def _sessao_fica(pasta):
    """Chrome comum apaga os cookies de sessão ao fechar; com 'continuar de onde parou' eles ficam no perfil."""
    arq = Path(pasta) / "Default" / "Preferences"
    try:
        pr = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except Exception:
        pr = {}
    pr.setdefault("session", {})["restore_on_startup"] = 1
    pr.setdefault("profile", {})["exit_type"] = "Normal"
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(pr), encoding="utf-8")


def _parar(procs, n):
    for pr in reversed(procs):          # x11vnc antes, Xvfb por último; terminate deixa o Xvfb apagar a própria trava
        pr.terminate()
    for pr in procs:
        try:
            pr.wait(5)
        except Exception:
            pr.kill()
    for f in (Path(f"/tmp/.X{n}-lock"), Path(f"/tmp/.X11-unix/X{n}")):
        f.unlink(missing_ok=True)


async def digitar(cid, casa, texto, enter=False):
    """26/12 (dono: "não dá para escrever em maiúsculo nem dar CTRL+V"): escreve no campo que está selecionado na casa,
    pelo Playwright (o texto vem do campo do painel ou do Ctrl+V; não fica guardado em lugar nenhum)."""
    j = JANELAS.get((cid, casa))
    if not j:
        raise RuntimeError("a janela já fechou; toque em Conectar de novo")
    if not j["ctx"]:   # Chrome comum (Thunderpick): digita pelo teclado da própria tela virtual
        env = {**os.environ, "DISPLAY": f":{j['n']}"}
        if texto:
            await asyncio.to_thread(subprocess.run, ["xdotool", "type", "--clearmodifiers", "--delay", "15", "--", texto],
                                    env=env, timeout=60)
        if enter:
            await asyncio.to_thread(subprocess.run, ["xdotool", "key", "Return"], env=env, timeout=10)
        j["abriu"] = max(j["abriu"], time.time() - (JANELA_MIN - 5) * 60)
        return True
    pg = j["ctx"].pages[-1]
    if texto:
        await pg.keyboard.insert_text(texto)
    if enter:
        await pg.keyboard.press("Enter")
    j["abriu"] = max(j["abriu"], time.time() - (JANELA_MIN - 5) * 60)   # mexeu: ganha mais uns minutos
    return True


async def fechar_janela(cid, casa, salvar=True):
    j = JANELAS.pop((cid, casa), None)
    marcar_janelas()
    if not j:
        return False
    if not j["ctx"]:   # Chrome comum (Thunderpick): fecha com calma para ele gravar a sessão no perfil
        if salvar and j.get("cdp"):
            try:
                p = await _playwright()
                br = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{j['cdp']}", timeout=15000)
                cs = [c for ctx in br.contexts for c in await ctx.cookies()]
                if cs:
                    arq = perfil(cid, casa).parent / f"cookies_{casa}.json"
                    arq.write_text(json.dumps(cs), encoding="utf-8")
                    os.chmod(arq, 0o600)
                print(f"painel: {len(cs)} cookies guardados ({casa})", flush=True)
            except Exception as e:
                print("painel: cookies pela porta local", casa, repr(e)[:150], flush=True)
        ch = j["procs"][-1]
        ch.terminate()
        try:
            ch.wait(10)
        except Exception:
            ch.kill()
        _parar(j["procs"][:-1], j["n"])
        if j.get("ponte"):
            j["ponte"].close()
        (TOKENS / f"{j['token']}.cfg").unlink(missing_ok=True)
        return True
    try:
        if salvar:
            cs = await j["ctx"].cookies()
            arq = perfil(cid, casa).parent / f"cookies_{casa}.json"
            arq.write_text(json.dumps(cs), encoding="utf-8")
            os.chmod(arq, 0o600)
    finally:
        try:
            await j["ctx"].close()
        except Exception:
            pass
        _parar(j["procs"], j["n"])
        (TOKENS / f"{j['token']}.cfg").unlink(missing_ok=True)
    return True


_SAIU = re.compile(r"^(entrar|login|log in|fazer login|iniciar sess[aã]o|cadastr(e-se|ar)|registr(ar|e-se)|join|sign ?up|sign in|criar conta)$", re.I)
_DENTRO = re.compile(r"\b(depositar|dep[oó]sito|deposit|saldo|balance|wallet|carteira|sair|logout|log out|minha conta|meu perfil|saque|sacar|withdraw)\b|R\$\s*\d", re.I)


def px_da(cli, casa):
    """30/12 (dono: "o cliente escolher em qual casa e qual conta ele quer usar o proxy"): conta a mais = o proxy dela;
    conta principal = o proxy do cliente, a não ser que ele tenha desligado o proxy nessa casa (casa que exige proxy: sempre)."""
    r = casas_do(cli["id"]).get(casa, {})
    if n_conta(casa) > 1:
        if base(casa) in MULTI_LIVRE and not proxy_pw(r.get("proxy")):   # 30/12: conta a mais = mesma rede da conta principal
            return px_da(cli, base(casa))
        return r.get("proxy")
    if r.get("sem_proxy") and not CASA[base(casa)].get("proxy"):
        return None
    return r["proxy"] if proxy_pw(r.get("proxy")) else cli.get("proxy")   # 31/12: o proxy próprio da casa vem antes do principal


# 30/12 (Bika, 99play: Cloudflare "Verification failed" na janela): a casa barrou a entrada. O painel NÃO tenta passar: explica
# que não é a senha e o robô passa a avisar as tips dessa casa com o link, para o cliente apostar na mão
_BARROU = re.compile(r"verification failed|verifying you are human|just a moment|verifica[çc][ãa]o de seguran[çc]a|confirme que (?:voc[êe]|é) .{0,12}humano", re.I)
DUVIDA = {}   # (cliente, casa) -> quando a conferência caiu na verificação da casa (31/12)
BARROU_MSG = "a casa pediu uma verificação de segurança e não deixou entrar por aqui (não é a sua senha)"


async def _na_tela(pg):
    """-> (texto, tem botão de entrar?, tem sinal de conta logada?) da página aberta."""
    txt = await pg.evaluate("document.body ? document.body.innerText : ''")
    botoes = await pg.evaluate("""() => [...document.querySelectorAll('button,a,[role=button]')].filter(e => e.offsetParent !== null)
                                   .map(e => (e.innerText || '').trim()).filter(t => t && t.length < 30)""")
    return txt, any(_SAIU.match(b) for b in botoes), bool(_DENTRO.search(txt))


async def olhar_janela(cid, casa):
    """31/12 (Bika, Betou: 3 vezes "a conta não estava logada"): o que a janela mostrava no Terminei, antes de fechar.
    -> True (logada) · "codigo" (a casa ainda pedia o código) · False (sem login) · None (não deu para saber)."""
    j = JANELAS.get((cid, casa))
    if not j or not (j.get("ctx") or j.get("cdp")):
        return None
    try:
        if j.get("ctx"):
            pgs = j["ctx"].pages
        else:   # Chrome comum: olha pela porta local só agora, depois que a pessoa já tocou em Terminei
            br = await (await _playwright()).chromium.connect_over_cdp(f"http://127.0.0.1:{j['cdp']}", timeout=8000)
            pgs = [pg for ctx in br.contexts for pg in ctx.pages]
        vistos = [await asyncio.wait_for(_na_tela(pg), 5) for pg in pgs[-3:]]
    except Exception as e:
        print("painel: olhar_janela", casa, type(e).__name__, flush=True)
        return None
    if any(d and not s for _, s, d in vistos):
        return True
    if any(LC._CODIGO.search(t) and not d for t, _, d in vistos):
        return "codigo"
    return False if any(s and not d for _, s, d in vistos) else None


async def conferir_login(cli, casa):
    """depois do Terminei: abre a sessão salva (sem mostrar) e vê se a conta está logada.
    -> (True, "") logada · (False, motivo) · ("?", "") não deu para saber (fica conectada)."""
    pasta = perfil(cli["id"], casa)
    for f in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        (pasta / f).unlink(missing_ok=True)
    pxv = px_da(cli, casa)
    extra, ponte = {}, None
    if px := proxy_pw(pxv):   # 30/12 (Bika: ERR_PROXY_CONNECTION_FAILED ao conferir): proxy com senha passa pela ponte local
        if px.get("username"):
            ponte, porta = await _ponte_proxy(px)
            extra["proxy"] = {"server": f"http://127.0.0.1:{porta}"}
        else:
            extra["proxy"] = px
    ctx = None
    try:
        p = await _playwright()
        ctx = await p.chromium.launch_persistent_context(str(pasta), headless=True, locale="pt-BR", viewport={"width": 1366, "height": 900}, **extra)
        arq = pasta.parent / f"cookies_{casa}.json"
        if arq.exists():   # cookies de sessão (CocoBet/Bota Ficha), como o robô faz ao abrir a casa
            try:
                salvos = json.loads(arq.read_text(encoding="utf-8"))
                atuais = {(c["name"], c["domain"], c["path"]) for c in await ctx.cookies()}
                faltam = [c for c in salvos if (c["name"], c["domain"], c["path"]) not in atuais]
                if faltam:
                    await ctx.add_cookies(faltam)
            except Exception as e:
                print("painel: cookies (restaurar)", repr(e)[:120])
        achado = {}
        AP.escutar(ctx, achado)
        pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await pg.goto(CASA[base(casa)]["url"], wait_until="domcontentloaded", timeout=45000)
        await pg.wait_for_timeout(9000)
        txt, saiu, dentro = await _na_tela(pg)
        for _ in range(5):   # 31/12: com proxy lento o botão de entrar aparece antes de a casa reconhecer a conta: espera até 15 s a mais
            if dentro or not saiu:
                break
            await pg.wait_for_timeout(3000)
            txt, saiu, dentro = await _na_tela(pg)
        if re.search(r"403 Forbidden|Access denied|Acesso negado", txt[:400], re.I):
            return False, "o site recusou a entrada (precisa de proxy)"
        if _BARROU.search(txt) and not _DENTRO.search(txt):
            return "barrou", BARROU_MSG
        if dentro:   # cookies de sessão (CocoBet/Bota Ficha) que o robô repõe ao abrir a casa
            try:
                cs = await ctx.cookies()
                arq = pasta.parent / f"cookies_{casa}.json"
                arq.write_text(json.dumps(cs), encoding="utf-8")
                os.chmod(arq, 0o600)
            except Exception:
                pass
        if not saiu or dentro:   # 31/12: de quem é essa conta (só o começo do e-mail, para os avisos)
            set_casa(cli["id"], casa, apelido=await AP.da_pagina(pg, achado))
            # 02/01 (Victor: casa sem saldo no painel): já mostra o saldo ao conectar. Na dúvida (ou 0,00, que pode ser a casa carregando)
            # fica vazio e o robô lê em seguida; o saldo de antes some, porque pode ser de outra conta
            try:
                sd = SE.saldo_topo(await pg.evaluate(SE.JS))
            except Exception:
                sd = []
            sd = sd[0] if len(sd) == 1 and sd[0][0] else None
            set_casa(cli["id"], casa, saldo=sd and sd[0], saldo_moeda=sd and sd[1], saldo_t=time.time() if sd else None)
        if saiu and not dentro:
            return False, "a conta não estava logada (apareceu o botão de entrar)"
        return (True, "") if dentro else ("?", "")
    except Exception as e:
        print("painel: conferir_login", casa, repr(e)[:150])
        return "?", ""
    finally:
        if ctx:
            try:
                await ctx.close()
            except Exception:
                pass
        if ponte:
            ponte.close()


async def _vigia():
    while True:
        await asyncio.sleep(30)
        for (cid, casa), j in list(JANELAS.items()):
            if time.time() - j["abriu"] > JANELA_MIN * 60:
                print("painel: fechando janela esquecida", cid, casa)
                await fechar_janela(cid, casa, salvar=True)


# ---------------------------------------------------------------- respostas
# 30/12 (dono: "linkar ... com o Telegram que está dentro do Cúpula Track... o Bica já tem o Cúpula Track"): a mesma pessoa
# nos dois = a mesma conta do Telegram (o Track não tem e-mail: entra pelo @CupulaTrack_bot). Ids do cliente: o chat do
# @Cupulauto_bot (tg_chat) e a conta que ele ligou no painel (telegram_ok). Só leitura do banco do Track.
# 30/12 (Bika: "pegou e não planilhou"): NUNCA abrir o cupula_track.db daqui, nem só para ler. /opt/cupula é a pasta do servidor principal
# montada pela rede (sshfs): a trava do SQLite não atravessa a rede e abrir o banco (WAL) refaz o arquivo -shm em uso -> gravação já feita
# sumia e o número da aposta voltava (13 linhas perdidas e quedas por SIGBUS no dia). O principal exporta o JSON ~1x por minuto: ler ele.
TRACK_JSON = Path(os.environ.get("TRACK_JSON", "/opt/cupula/cupula_track.json"))
_track_cache = [0.0, {}]


def _track_usuarios():
    if time.time() - _track_cache[0] > 300:
        try:
            _track_cache[1] = json.loads(TRACK_JSON.read_text(encoding="utf-8")).get("usuarios") or {}
        except Exception as e:
            print("painel: não li o Cúpula Track", repr(e)[:120])
        _track_cache[0] = time.time()
    return _track_cache[1]


def track_de(cli):
    """id do Telegram do cliente que já usa o Cúpula Track (ou None)."""
    ids = {str(cli.get("tg_chat") or "")}
    tq = TG.quem(cli["id"]) or {}
    ids.add(str(tq.get("id") or ""))
    us = _track_usuarios()
    return next((i for i in ids if i and i in us), None)


def px_info(casa):
    """o que já se sabe da casa sem proxy (pelo servidor) -> texto curto do cartão."""
    if CASA[casa].get("proxy"):
        return "🔒 só abre com proxy (a casa recusa o nosso servidor)"
    with db() as c:
        r = c.execute("select sum(ok=1), sum(ok=0) from px_teste where casa=? and com_px=0", (casa,)).fetchone()
    if r and r[0]:
        return "✅ já conectaram sem proxy: ela abre pelo nosso servidor"
    if r and r[1]:
        return "⚠️ sem proxy o login já falhou nela: deixe o proxy ligado"
    return "❔ sem proxy ainda não testado: deixe o proxy ligado; se a casa não abrir com ele, desligue e tente"


def estado_cliente(cli):
    cs = casas_do(cli["id"])
    casas, lgs = [], LC.ver(cli["id"])
    for c in CASAS:
        r = cs.get(c["k"], {})
        if not (r.get("liberada") or cli["admin"]):
            continue
        extras = sorted((k for k in cs if base(k) == c["k"] and n_conta(k) > 1), key=n_conta)
        for k in [c["k"]] + extras:
            r = cs.get(k, {})
            est = r.get("estado") or ""
            if (cli["id"], k) in JANELAS:
                est = "janela"
            casas.append({"k": k, "lg_pode": LC.pode(cli["id"], k), "lg": lgs.get(k), "n": nome_conta(k), "mail": r.get("apelido_meu") or r.get("apelido") or "", "logo": c["n"], "conta": n_conta(k), "api": c.get("api", 0), "apr": c.get("aprendendo", 0), "estado": est,
                          "quando": r.get("quando"), "ativa": r.get("ativa", 1) != 0,
                          "saldo": r.get("saldo"), "saldo_moeda": r.get("saldo_moeda") or "R$", "saldo_t": r.get("saldo_t"),
                          "sem_saldo": time.time() - float(r.get("sem_saldo") or 0) < 2 * 3600,
                          "deslogada": bool(r.get("deslogada")), "barrou": bool(r.get("bloqueada")) and est != "ok",
                          "usa_px": bool(proxy_pw(px_da(cli, k))), "px_obrig": bool(c.get("proxy")), "px_info": px_info(c["k"]),
                          "px": True if n_conta(k) == 1 or base(k) in MULTI_LIVRE else bool(proxy_pw(r.get("proxy"))), "contas": 1 + len(extras),
                          "precisa_px": bool(c.get("proxy")) and not proxy_pw(px_da(cli, k) if n_conta(k) == 1 else r.get("proxy"))})
    return {"nome": cli["nome"], "admin": cli["admin"], "plano": PLANOS.get(cli["plano"], (cli["plano"], 0))[0],
            "pago_ate": cli["pago_ate"], "proxy": bool(cli["proxy"]), "casas": casas, "bot": bool(cli.get("tg_chat")), "track": bool(track_de(cli)), "tg_passo": TG.passo(cli["id"]),
            "grupos": [{**g, "on": bool(json.loads(cli["grupos"] or "{}").get(g["k"])) and not g.get("breve")} for g in GRUPOS],
            "telegram": TG.quem(cli["id"]) if TG.ligado(cli["id"]) else None, "tg_pronto": bool(TG.app()),
            "tg_grupos": json.loads(cli["grupos"] or "{}").get("tg") or [],
            "varredura": varredura(cli, casas),
            "ativo": MP.ativo(cli), "preco": PLANOS.get(cli["plano"], ("", 0))[1], "mp_pronto": bool(MP.token()),
            "plano_k": cli["plano"], "limites": limites(cli), "ev_pode": cli["plano"] in ("completo", "teste") or bool(cli["admin"]),
            # 30/12: casas que o EV+ sabe apostar (o cliente escolhe quais; as não conectadas aparecem apagadas)
            "ev_casas": [{"k": k, "n": CASA[k]["n"], "con": any(base(c["k"]) == k and c["estado"] == "ok" for c in casas)}
                         for k in ("betou", "99play", "velvetspin", "betaro", "trunfobet", "botaficha", "ivibet", "br365", "1win", "betako", "jogou") if k in CASA],
            "planos_pagos": [[k, PLANOS[k][0], PLANOS[k][1]] for k in ("basico", "pro", "completo")],
            "filtro": {"esportes": FI.ESPORTES, "atalho": FI.ATALHO},
            "config": {**CONFIG_PADRAO, **json.loads(cli["config"] or "{}")}}


# 29/12 (dono: "os proxys nós que vamos fornecer pro cliente"): estoque de proxies. O dono cola a lista no painel (aba
# Clientes); cada cliente novo (teste grátis ou pagamento confirmado) pega um livre sozinho; quem fica 3 dias vencido devolve.
SOLTAR_DIAS = 3


def aviso_dono(texto):
    try:
        (Path("/opt/cupula/fila_robo") / f"{time.time():.6f}_cli.json").write_text(json.dumps({"texto": texto, "t": time.time()}), encoding="utf-8")
    except Exception:
        pass


def _px_tabela(c):
    c.execute("create table if not exists proxies(px text primary key, cliente integer, desde real)")


def px_contagem():
    with db() as c:
        _px_tabela(c)
        r = c.execute("select count(*), sum(cliente is not null) from proxies").fetchone()
    return {"total": r[0] or 0, "em_uso": r[1] or 0, "livres": (r[0] or 0) - (r[1] or 0)}


def dar_proxy(cid):
    """Põe um proxy livre do estoque no cliente (se ele ainda não tem). -> True se ficou com proxy."""
    with _trava, db() as c:
        _px_tabela(c)
        cl = c.execute("select nome, proxy from clientes where id=?", (cid,)).fetchone()
        if not cl or (cl["proxy"] or "").strip():
            return bool(cl)
        r = c.execute("select px from proxies where cliente is null order by rowid limit 1").fetchone()
        if r:
            c.execute("update proxies set cliente=?, desde=? where px=?", (cid, time.time(), r["px"]))
            c.execute("update clientes set proxy=? where id=?", (r["px"], cid))
        livres = c.execute("select count(*) from proxies where cliente is null").fetchone()[0]
    if not r:
        aviso_dono(f"⚠️ Cúpula Auto: acabaram os proxies! {cl['nome']} ficou SEM proxy. Compre mais e cole na aba Clientes do painel.")
        return False
    evento(cid, "recebeu um proxy do estoque")
    if livres <= 2:
        aviso_dono(f"⚠️ Cúpula Auto: só {livres} proxy(s) livre(s) no estoque. Compre mais e cole na aba Clientes do painel.")
    return True


def soltar_proxies():
    """Cliente (não admin) vencido há SOLTAR_DIAS dias devolve o proxy do estoque (o perfil das casas fica)."""
    from datetime import date, timedelta
    lim = (date.today() - timedelta(days=SOLTAR_DIAS)).isoformat()
    with _trava, db() as c:
        _px_tabela(c)
        rs = c.execute("select p.px, k.id, k.nome from proxies p join clientes k on k.id=p.cliente where k.admin=0 and "
                       "k.pago_ate is not null and k.pago_ate<>'' and substr(k.pago_ate,1,10)<?", (lim,)).fetchall()
        for r in rs:
            c.execute("update proxies set cliente=null, desde=null where px=?", (r["px"],))
            c.execute("update clientes set proxy='' where id=? and proxy=?", (r["id"], r["px"]))
    for r in rs:
        evento(r["id"], f"devolveu o proxy ao estoque (vencido há {SOLTAR_DIAS}+ dias)")


def _px_vigia():
    while True:
        try:
            soltar_proxies()
        except Exception as e:
            print("proxies:", repr(e)[:150], flush=True)
        time.sleep(3600)


# ---------------------------------------------------------------- problemas dos clientes (30/12, dono: "me avisasse sempre que
# desse algum erro em algum dos clientes ... o nome do cliente, o perfil, o que aconteceu, página que não abriu, proxy")
# Tudo vai para a tabela alertas (aba Problemas dos admins) e para o Telegram de cada admin (clientes.admin=1).
_INICIO = time.time()
_NAO_E_PROBLEMA = re.compile(r"abaixo d[ao] (?:m[ií]nimo|justa|odd)|n[aã]o est[aá] mais na|suspensa|odd (?:caiu|mudou)|j[aá] tem essa aposta"
                             r"|n[aã]o peguei|o rob[oô] est[aá] apostando nessa casa agora", re.I)   # 30/12: odd que caiu e janela ocupada não são problema


def _alerta_tg(nome, cid, casa, texto):
    import html
    try:
        import bot_cli
        with db() as c:
            adms = [r[0] for r in c.execute("select id from clientes where admin=1")]
        for a in adms:
            bot_cli.avisar(a, f"🚨 <b>{html.escape(nome)}</b> (cliente {cid})" + (f" · {html.escape(casa)}" if casa else "") +
                           f"\n{html.escape(texto)}")
    except Exception as e:
        print("alerta tg:", repr(e)[:150], flush=True)


def alerta(cid, casa, texto, ref=None):
    """registra um problema de cliente (ref repetida = já avisado) e avisa os admins."""
    texto = str(texto or "")[:400]
    if _NAO_E_PROBLEMA.search(texto):
        return
    ref = ref or f"{cid}|{casa}|{texto}|{int(time.time() // 1800)}"   # mesmo problema: no máximo 1 aviso a cada 30 min
    try:
        with _trava, db() as c:
            if not c.execute("insert or ignore into alertas values(?,?,?,?,?)", (time.time(), cid, casa or "", texto, ref)).rowcount:
                return
            r = c.execute("select nome, admin from clientes where id=?", (cid,)).fetchone()
        threading.Thread(target=_alerta_tg, args=(r[0] if r else "?", cid, casa, texto), daemon=True).start()
    except Exception as e:
        print("alerta:", repr(e)[:150], flush=True)


def _vigia_problemas():
    """aposta que deu erro e casa que deslogou (o robô grava no banco) -> alerta."""
    while True:
        try:
            desde = max(_INICIO, time.time() - 6 * 3600)
            with db() as c:
                er = [dict(r) for r in c.execute("select id, cliente, casa, jogo, pick, msg from apostas where status='erro' and quando>?", (desde,))]
                # 31/12 (vigia): tip que o robô não soube ler também é problema -> 1 aviso por tip, não por cliente
                nl = [dict(r) for r in c.execute("select min(id) id, cliente, casa, msg, post, tipster from apostas where status='sem_casa' and quando>?"
                                                 " and msg like '%não consegui ler essa tip%' group by post", (desde,))]
                VG.criar(c)
                for a in nl:
                    if not c.execute("select 1 from alertas where ref=?", (f"l{a['post']}",)).fetchone():   # (esta volta roda a cada 20 s: conta uma vez)
                        VG.anotar(c, a["casa"], "não consegui ler essa tip", f"tip {a['post']}", a["tipster"] or "", a["id"])
                dl = [dict(r) for r in c.execute("select cliente, casa, coalesce(desl_aviso, deslogada) deslogada from casas where deslogada>?", (desde,))]
            for a in er:
                if _NAO_E_PROBLEMA.search(a["msg"] or "") or "🔁 tento de novo em" in (a["msg"] or ""):   # (ainda vai tentar: espera o fim)
                    continue
                dv = VG.duvidosa(a["msg"])   # pode ter entrado = 1 aviso por jogo; o resto = 1 aviso a cada 6 h por cliente e motivo
                alerta(a["cliente"], CASA.get(base(a["casa"] or ""), {}).get("n", a["casa"]),
                       f"aposta não saiu — {a['jogo'] or ''} · {a['pick'] or ''}: {a['msg'] or ''}",
                       ref=f"a{a['cliente']}|{base(a['casa'] or '')}|{a['jogo']}|{re.sub(r'[0-9.,]+', '', a['msg'] or '')[:60]}" if dv   # 30/12: várias contas da mesma casa na mesma aposta = 1 aviso
                       else f"v{a['cliente']}|{VG.chave(a['casa'], a['msg'])}|{int(time.time() // 21600)}")
            for a in nl:
                alerta(a["cliente"], CASA.get(base(a["casa"] or ""), {}).get("n", a["casa"]), "o robô não conseguiu ler uma tip dessa casa (vale para todos os clientes do grupo)", ref=f"l{a['post']}")
            for x in dl:
                alerta(x["cliente"], nome_conta(x["casa"]), "a sessão da casa caiu (deslogou): o robô pausou essa casa até o cliente tocar em Entrar de novo",
                       ref=f"d{x['cliente']}|{x['casa']}|{int(x['deslogada'])}")
        except Exception as e:
            print("vigia problemas:", repr(e)[:150], flush=True)
        time.sleep(20)


def lista_problemas():
    with db() as c:
        return [dict(r) for r in c.execute("select a.quando, a.cliente, k.nome, a.casa, a.texto from alertas a left join clientes k on k.id=a.cliente"
                                           " order by a.quando desc limit 200")]


def lista_defeitos():
    with db() as c:
        VG.criar(c)
        return [{"casa": CASA.get(r[1], {}).get("n", r[1]), "motivo": r[2], "vezes": r[3], "ultima": r[5], "jogo": r[6]} for r in VG.abertos(c)]


def _guardar_px(c, cid, casas=()):
    """guarda o proxy que vai ser trocado (tabela px_antigos, só no servidor), para dar para voltar. casas vazio = o principal."""
    c.execute("create table if not exists px_antigos(quando real, cliente integer, casa text, proxy text)")
    if not casas:
        c.execute("insert into px_antigos select ?, id, '', proxy from clientes where id=? and coalesce(proxy, '')<>''", (time.time(), cid))
    for k in casas:
        c.execute("insert into px_antigos select ?, cliente, casa, proxy from casas where cliente=? and casa=? and coalesce(proxy, '')<>''", (time.time(), cid, k))


def proxy_trocado(cid, px, casas=()):
    """31/12 (Victor, proxy do Bika): salvou o proxy (px; None = tirou o próprio) -> o robô reabre os navegadores que mudaram (o Chrome aberto
    segue no antigo; ele espera a aposta em andamento acabar) e testa se o novo conecta nas casas. -> texto para o painel, sem o proxy."""
    cs = casas_do(cid)
    proprio = lambda k: bool(proxy_pw((cs.get(k) or {}).get("proxy")))
    if casas:   # as marcadas e as contas a mais que seguem a rede delas
        mudou = set(casas) | {k for k in cs if "~" in k and base(k) in casas and base(k) in MULTI_LIVRE and not proprio(k)}
        nomes = ", ".join(nome_conta(k) for k in casas)
    else:
        mudou = {k for k in cs if not proprio(k) and not ("~" in k and proprio(base(k)))}
    evento(cid, ("proxy próprio " + ("salvo" if px else "tirado") + f": {nomes}") if casas else "proxy principal trocado")
    for casa in mudou:
        if (perfil(cid, casa) / ".robo").exists():
            (perfil(cid, casa) / ".fechar").write_text("1")
    login = " Se a casa pedir login, é por causa do endereço novo."
    if not px:
        return f"✓ {nomes}: voltou para o proxy principal.{login}"
    if casas:
        onde, testar = f"✓ Salvo só em: {nomes}", list(dict.fromkeys(base(k) for k in casas))[:6]
    else:
        so = [nome_conta(k) for k in cs if "~" not in k and proprio(k)]
        onde, testar = "✓ Salvo como principal" + (f" (não muda {', '.join(so)}, que têm proxy próprio)" if so else ""), [k for k in ("1win", "bullsw") if k in mudou]
    if not px["server"].startswith("http://"):
        return f"{onde}. Não testei: não é proxy http.{login}"

    async def testa():
        return await asyncio.gather(*(PS.chega(px, h, 15) for h in [PS.NEUTRO] + [urlparse(CASA[k]["url"]).hostname for k in testar]))
    try:
        net, *abre = em_loop(testa(), 40)
    except Exception as e:
        print("teste do proxy:", type(e).__name__, flush=True)   # (sem o texto do erro: pode trazer o proxy)
        return f"{onde}. Não consegui testar agora.{login}"
    if not net and not any(abre):
        return f"⚠️ {onde[2:]}, mas o proxy não conectou no teste. Confira se copiou inteiro."
    ruins = [CASA[k]["n"] for k, bom in zip(testar, abre) if not bom]
    return f"{onde}. O proxy conecta" + (f", ⚠️ mas não abre: {', '.join(ruins)}." if ruins else " ✓.") + login


def lista_admin():
    with db() as c:
        cl = [dict(r) for r in c.execute("select id, nome, telegram, plano, pago_ate, proxy, admin, criado from clientes order by id")]
        cs = [dict(r) for r in c.execute("select * from casas")]
        tgs = [dict(r) for r in c.execute("select id, tg_chat from clientes")]
        ev = [dict(r) for r in c.execute("select * from eventos order by quando desc limit 30")]
    for x in cl:
        x["proxy"] = bool(x["proxy"])          # o proxy (com senha) nunca volta para a página
        x["casas"] = {r["casa"]: {"lib": r["liberada"], "estado": r["estado"], "px": bool(proxy_pw(r.get("proxy"))), "px_off": bool(r.get("sem_proxy"))}
                      for r in cs if r["cliente"] == x["id"]}
        x["track"] = bool(track_de({**x, "tg_chat": next((r["tg_chat"] for r in tgs if r["id"] == x["id"]), None)}))
    return {"clientes": cl, "casas": [{"k": c["k"], "n": c["n"]} for c in CASAS], "planos": PLANOS, "eventos": ev,
            "tg_pronto": bool(TG.app()), "mp_pronto": bool(MP.token()), "proxies": px_contagem(),
            "janelas": [{"cliente": k[0], "casa": k[1], "desde": v["abriu"]} for k, v in JANELAS.items()]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, cod=200, cookie=None):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(cod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            self.send_header("Set-Cookie", f"{COOKIE}={cookie}; Path=/cliente/; Max-Age={86400 * 90}; HttpOnly; Secure; SameSite=Lax")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _janela_fim(self, cid, casa):
        # 30/12 (Soler: "Terminei" na 1win e na CopaWin sem ter logado): confere a sessão antes de dar como conectada
        viu = em_loop(olhar_janela(cid, casa), 25)
        em_loop(fechar_janela(cid, casa, salvar=True))
        ok, porque = em_loop(conferir_login(self._cli(), casa), 95)
        print(f"painel: Terminei cliente {cid} {casa}: na janela={viu} · na conferência={ok}", flush=True)
        if ok == "barrou":
            # 31/12 (Bika, Thunderpick): a verificação apareceu na NOSSA conferência (outro navegador, depois de fechar a janela), não na tela
            # onde a pessoa entrou -> não dá para dizer que a casa barrou. Quem sabe é a pessoa: o painel pergunta se ela viu o saldo.
            DUVIDA[(cid, casa)] = time.time()
            set_casa(cid, casa, estado="", quando=time.time())
            return self._json({**estado_cliente(self._cli()), "duvida": nome_conta(casa)})
        if ok is True or ok is False:
            with _trava, db() as c:
                c.execute("insert into px_teste values(?,?,?,?)", (base(casa), 1 if proxy_pw(px_da(self._cli(), casa)) else 0, 1 if ok else 0, time.time()))
        if not ok:
            set_casa(cid, casa, estado="", quando=time.time())
            if viu == "codigo" and "logada" in porque:
                porque = "a casa ainda estava pedindo o código de confirmação quando a janela fechou"
                evento(cid, f"tentou conectar a {nome_conta(casa)}, mas {porque}")
                alerta(cid, nome_conta(casa), f"tentou conectar, mas {porque}")
                return self._json({"erro": f"Não conectou a {nome_conta(casa)}: {porque}. Toque em Conectar, entre, digite o código "
                                           "e só toque em Terminei quando aparecer o seu saldo."}, 400)
            if viu and "logada" in porque:   # entrou na janela e a sessão não ficou: não adianta mandar a pessoa entrar de novo
                porque = "você entrou, mas a casa não manteve a conta conectada depois que a janela fechou (não é a sua senha)"
                evento(cid, f"tentou conectar a {nome_conta(casa)}, mas {porque}")
                alerta(cid, nome_conta(casa), f"tentou conectar, mas {porque}")
                return self._json({"erro": f"Não conectou a {nome_conta(casa)}: {porque}. O suporte já recebeu o aviso."}, 400)
            evento(cid, f"tentou conectar a {nome_conta(casa)}, mas {porque}")
            alerta(cid, nome_conta(casa), f"tentou conectar, mas {porque}" + (" (na janela também estava sem login)" if viu is False else ""))
            return self._json({"erro": f"Não conectou a {nome_conta(casa)}: {porque}. Toque em Conectar e entre na conta de novo; "
                                       "toque em Terminei só quando aparecer o seu saldo."}, 400)
        set_casa(cid, casa, estado="ok", quando=time.time(), deslogada=0, bloqueada=0)
        evento(cid, f"conectou a {nome_conta(casa)}" + ("" if ok is True else " (não deu para conferir o login)"))
        return self._json(estado_cliente(self._cli()))

    def _cli(self):
        ck = SimpleCookie(self.headers.get("Cookie") or "")
        return cliente_da_chave(ck[COOKIE].value if COOKIE in ck else "")

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 20000:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        rota = urlparse(self.path).path.replace("/cliente/api", "", 1)
        cli = self._cli()
        if not cli:
            return self._json({"erro": "entrar"}, 401)
        if rota == "/eu":
            return self._json(estado_cliente(cli))
        if rota == "/apostas":   # 26/12: o que o robô do cliente fez/faria (robo_cli.py)
            with db() as c:
                try:
                    rs = [dict(r) for r in c.execute("select quando, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg, resultado, lucro"
                                                     " from apostas where cliente=? order by quando desc limit 60", (cli["id"],))]
                    import datetime as _dt
                    ag = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-3)))
                    d0 = ag.replace(hour=0, minute=0, second=0, microsecond=0).timestamp(); m0 = ag.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
                    mes = [dict(r) for r in c.execute("select quando, tipster, casa, valor, resultado, lucro from apostas where cliente=? and status in ('teste','feita')"
                                                      " and quando>=?", (cli["id"], m0))]
                except sqlite3.OperationalError:
                    rs, mes, d0 = [], [], 0
            def res(L):   # 26/12 (dono): "amostra" do Cúpula Track — o resto é no Track
                f = [x for x in L if x["resultado"]]
                inv = sum(x["valor"] for x in f); luc = sum(x["lucro"] or 0 for x in f)
                return {"n": len(L), "valor": round(sum(x["valor"] for x in L), 2), "fechadas": len(f), "lucro": round(luc, 2),
                        "roi": round(luc / inv * 100, 1) if inv else None,
                        "acerto": round(sum(x["resultado"] == "green" for x in f) / len(f) * 100) if f else None}
            por = {}
            for x in mes:
                por.setdefault(x["tipster"], []).append(x)
            tips = sorted(({"t": TG.TIPSTER.get(k, k), **res(v)} for k, v in por.items()), key=lambda q: -q["n"])
            return self._json({"apostas": rs, "hoje": res([x for x in mes if x["quando"] >= d0]), "mes": res(mes),
                               "tipster": tips[:1], "mais": max(0, len(tips) - 1), "track": GA.resumo(track_de(cli))})
        if rota == "/adm" and cli["admin"]:
            return self._json(lista_admin())
        if rota == "/problemas" and cli["admin"]:
            return self._json({"problemas": lista_problemas(), "defeitos": lista_defeitos()})
        self._json({"erro": "não achei"}, 404)

    def do_POST(self):
        rota = urlparse(self.path).path.replace("/cliente/api", "", 1)
        q = self._corpo()
        if rota == "/mp/aviso":          # Mercado Pago (sem cookie): o pagamento é conferido na API, nunca pelo aviso
            return self._json(aviso_mp(q, parse_qs(urlparse(self.path).query)))
        if rota == "/cadastro":   # 29/12 (dono): página de venda (assinar.html) -> conta nova + pagamento no Mercado Pago
            ip = (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()
            agora = time.time()
            _CAD[ip] = [x for x in _CAD.get(ip, []) if agora - x < 3600]
            if len(_CAD[ip]) >= 5:
                return self._json({"erro": "muitas contas criadas daqui; tente mais tarde ou fale com a Cúpula"}, 429)
            nome = re.sub(r"\s+", " ", str(q.get("nome") or "")).strip()[:40]
            plano = q.get("plano")
            tg_txt = str(q.get("telegram") or "").strip()[:40]
            if len(nome) < 2 or plano not in ("basico", "pro", "completo", "teste"):
                return self._json({"erro": "preencha o seu nome e escolha um plano"}, 400)
            if plano == "teste":   # 29/12 (dono): teste grátis de 2 dias, um por pessoa (pelo Telegram/celular)
                chave_tg = re.sub(r"[^a-z0-9]", "", tg_txt.lower().lstrip("@"))
                if len(chave_tg) < 4:
                    return self._json({"erro": "para o teste grátis, informe o seu @ do Telegram ou celular"}, 400)
                with db() as c:
                    usados = [re.sub(r"[^a-z0-9]", "", (r[0] or "").lower().lstrip("@")) for r in c.execute("select telegram from clientes")]
                if chave_tg in usados:
                    return self._json({"erro": "esse Telegram/celular já usou o teste grátis — escolha um plano"}, 400)
            _CAD[ip].append(agora)
            nid, k = novo_cliente(nome, tg_txt, plano)
            nplano, preco = PLANOS[plano]
            if plano == "teste":
                from datetime import date, timedelta
                with _trava, db() as c:
                    c.execute("update clientes set pago_ate=? where id=?", ((date.today() + timedelta(days=DIAS_TESTE)).isoformat(), nid))
            for kc, (sit, _) in SITUACAO.items():   # 29/12: quem vem pelo site já tem as casas prontas liberadas
                if sit == "ok" and kc in CASA and not CASA[kc].get("api"):
                    set_casa(nid, kc, liberada=1)
            evento(nid, f"se cadastrou pelo site (plano {nplano})")
            try:   # aviso no AUTOMAÇÃO do dono (fila do robô -> avisos_robo da Cúpula)
                fila = Path("/opt/cupula/fila_robo")
                (fila / f"{agora:.6f}_cad.json").write_text(json.dumps({"texto": f"🆕 Cúpula Auto: {nome} ({q.get('telegram') or 'sem Telegram'}) "
                                                                                 + (f"começou o teste grátis de {DIAS_TESTE} dias." if plano == "teste" else f"se cadastrou no plano {nplano} (R$ {reais(preco)}) e foi para o pagamento."), "t": agora}), encoding="utf-8")
            except Exception:
                pass
            if plano == "teste":
                dar_proxy(nid)
                return self._json({"link": "./"}, cookie=k)
            try:
                link = MP.criar_link(nid, plano, nplano, preco)
            except Exception as e:
                print("cadastro: pagamento", repr(e)[:150])
                link = None
            return self._json({"link": link}, cookie=k)
        if rota == "/entrar" and q.get("codigo"):
            cli, k = entrar_codigo(q["codigo"])
            if not cli:
                time.sleep(1)
                return self._json({"erro": "código errado, vencido ou já usado — toque em Entrar pelo Telegram e pegue outro"}, 403)
            evento(cli["id"], "entrou no painel pelo código do Telegram")
            return self._json({"ok": True}, cookie=k)
        if rota == "/entrar":
            cli = cliente_da_chave(str(q.get("k") or ""))
            if not cli:
                time.sleep(1)
                return self._json({"erro": "link inválido ou trocado — peça um novo"}, 403)
            evento(cli["id"], "entrou no painel")
            return self._json({"ok": True}, cookie=q["k"])
        cli = self._cli()
        if not cli:
            return self._json({"erro": "entrar"}, 401)
        cid = cli["id"]
        try:
            if rota == "/sair":
                ck = SimpleCookie(self.headers.get("Cookie") or "")
                with _trava, db() as c:
                    c.execute("delete from sessoes where chave=?", (_h(ck[COOKIE].value),))
                return self._json({"ok": True}, cookie="")
            if rota == "/digitar":
                em_loop(digitar(cid, str(q.get("casa") or ""), str(q.get("texto") or "")[:500], bool(q.get("enter"))))
                return self._json({"ok": True})
            if rota == "/bot_link":   # 29/12: liga o @Cupulauto_bot (código de uso único)
                cod = secrets.token_urlsafe(12)
                with _trava, db() as c:
                    c.execute("update clientes set bot_cod=? where id=?", (cod, cid))
                return self._json({"url": f"https://t.me/Cupulauto_bot?start={cod}"})
            if rota == "/conta_nova":   # 30/12: mais uma conta na mesma casa
                b = str(q.get("casa") or "")
                cs = casas_do(cid)
                if b not in CASA or CASA[b].get("api") or not (cs.get(b, {}).get("liberada") or cli["admin"]):
                    return self._json({"erro": "casa não liberada"}, 403)
                nn = max([n_conta(k) for k in cs if base(k) == b] + [1]) + 1
                if nn > (60 if b in MULTI_LIVRE else 20):
                    return self._json({"erro": f"até {60 if b in MULTI_LIVRE else 20} contas por casa"}, 400)
                set_casa(cid, f"{b}~{nn}", liberada=1, estado="", quando=time.time())
                evento(cid, f"➕ pediu a conta {nn} da {CASA[b]['n']} (falta cadastrar o proxy dela)")
                return self._json(estado_cliente(self._cli()))
            if rota == "/conta_remover":
                k = str(q.get("casa") or "")
                if not chave_ok(k) or n_conta(k) < 2 or k not in casas_do(cid):
                    return self._json({"erro": "conta?"}, 400)
                em_loop(fechar_janela(cid, k, salvar=False))
                shutil.rmtree(perfil(cid, k), ignore_errors=True)
                (perfil(cid, k).parent / f"cookies_{k}.json").unlink(missing_ok=True)
                with _trava, db() as c:
                    c.execute("delete from casas where cliente=? and casa=?", (cid, k))
                LC.apagar(cid, k)
                evento(cid, f"tirou a {nome_conta(k)}")
                return self._json(estado_cliente(self._cli()))
            if rota in ("/login_salvar", "/login_apagar"):   # 31/12 (Victor): nunca devolver nem registrar o que veio em q
                casa = str(q.get("casa") or "")
                lib = casas_do(cid).get(base(casa), {}).get("liberada") or cli["admin"]
                if not chave_ok(casa) or not lib or (n_conta(casa) > 1 and casa not in casas_do(cid)):
                    return self._json({"erro": "casa não liberada"}, 403)
                if rota == "/login_apagar":
                    if LC.apagar(cid, casa):
                        evento(cid, f"apagou o login salvo da {nome_conta(casa)}")
                    return self._json(estado_cliente(self._cli()))
                if (cid, casa) in JANELAS:
                    return self._json({"erro": "feche a janela dessa casa antes de salvar o login"}, 400)
                lc = limites(cli)[1]
                feitas = {base(k) for k, v in casas_do(cid).items() if v.get("estado") == "ok"}
                if lc and base(casa) not in feitas and len(feitas) >= lc:
                    return self._json({"erro": f"o seu plano conecta até {lc} casas"}, 403)
                try:
                    LC.salvar(cid, casa, q.get("email"), q.get("senha"))
                except ValueError as e:      # textos nossos, sem o que foi digitado
                    return self._json({"erro": str(e)}, 400)
                set_casa(cid, casa, quando=time.time())
                evento(cid, f"salvou o login da {nome_conta(casa)} (cifrado)")
                return self._json(estado_cliente(self._cli()))
            if rota == "/conta_apelido":   # 31/12 (Victor): o cliente põe/corrige o nome da conta (vazio = o que o robô leu)
                casa = str(q.get("casa") or "")
                if not chave_ok(casa) or casa not in casas_do(cid):
                    return self._json({"erro": "casa?"}, 400)
                set_casa(cid, casa, apelido_meu=AP.limpo(q.get("nome")) or None)
                return self._json(estado_cliente(self._cli()))
            if rota == "/casa_saldo_ok":   # 30/12: "Já depositei" -> a casa pausada por saldo volta na hora
                casa = str(q.get("casa") or "")
                if not chave_ok(casa):
                    return self._json({"erro": "casa?"}, 400)
                set_casa(cid, casa, sem_saldo=0, saldo_ver=time.time())
                evento(cid, f"depositou na {nome_conta(casa)} (casa liberada)")
                return self._json(estado_cliente(self._cli()))
            if rota == "/casa_proxy":   # 30/12 (dono): o cliente escolhe se a casa abre pelo proxy dele ou pela rede do servidor
                casa = str(q.get("casa") or "")
                if not chave_ok(casa) or n_conta(casa) > 1:
                    return self._json({"erro": "casa?"}, 400)
                if CASA[base(casa)].get("proxy") and not q.get("on"):
                    return self._json({"erro": f"a {CASA[base(casa)]['n']} recusa o endereço do servidor: nela o proxy é obrigatório"}, 400)
                set_casa(cid, casa, sem_proxy=0 if q.get("on") else 1)
                evento(cid, f"{'ligou' if q.get('on') else 'desligou'} o proxy na {nome_conta(casa)}")
                return self._json(estado_cliente(self._cli()))
            if rota == "/casa_ativa":   # 29/12 (dono): o cliente liga/desliga cada casa conectada
                casa = str(q.get("casa") or "")
                if not chave_ok(casa):
                    return self._json({"erro": "casa?"}, 400)
                set_casa(cid, casa, ativa=1 if q.get("on") else 0)
                evento(cid, f"{'ligou' if q.get('on') else 'desligou'} a {nome_conta(casa)}")
                return self._json(estado_cliente(self._cli()))
            if rota in ("/janela_sim", "/janela", "/janela_fim", "/desconectar", "/janela_fechar", "/janela_barrou"):
                casa = str(q.get("casa") or "")
                lib = casas_do(cid).get(base(casa), {}).get("liberada") or cli["admin"]
                if not chave_ok(casa) or not lib or CASA[base(casa)].get("api") or (n_conta(casa) > 1 and casa not in casas_do(cid)):
                    return self._json({"erro": "casa não liberada"}, 403)
                if rota == "/janela":
                    pxv = px_da(cli, casa)
                    if CASA[base(casa)].get("proxy") and not proxy_pw(pxv):
                        return self._json({"erro": f"a {CASA[base(casa)]['n']} só abre com proxy (ela recusa o endereço do nosso servidor). "
                                                   "Fale com o suporte da Cúpula para cadastrar o seu proxy"}, 403)
                    lc = limites(cli)[1]
                    feitas = {base(k) for k, v in casas_do(cid).items() if v.get("estado") == "ok"}   # o limite conta casas, não contas
                    if lc and base(casa) not in feitas and len(feitas) >= lc:
                        return self._json({"erro": f"o seu plano conecta até {lc} casas — desconecte uma ou mude para o Pro"}, 403)
                    try:
                        tok = em_loop(abrir_janela(cli, casa, bool(q.get("cel"))))
                    except Exception as e:
                        alerta(cid, nome_conta(casa), f"a janela de login não abriu: {e}" + (" (com proxy)" if proxy_pw(px_da(cli, casa)) else ""))
                        raise
                    return self._json({"token": tok, "cel": bool((JANELAS.get((cid, casa)) or {}).get("cel"))})
                if rota == "/janela_sim":   # 31/12: a conferência não deu, mas a pessoa viu o saldo dela na janela (vale só logo depois do Terminei)
                    if time.time() - DUVIDA.pop((cid, casa), 0) > 1800:
                        return self._json({"erro": "toque em Conectar e entre na casa de novo"}, 400)
                    set_casa(cid, casa, estado="ok", quando=time.time(), deslogada=0, bloqueada=0, saldo=None, saldo_t=None)
                    evento(cid, f"conectou a {nome_conta(casa)} (viu o saldo na janela; o painel não conseguiu conferir)")
                    return self._json(estado_cliente(self._cli()))
                if rota == "/janela_barrou":   # 30/12: o cliente diz que a casa mostrou a verificação e não deixou entrar
                    em_loop(fechar_janela(cid, casa, salvar=False))
                    set_casa(cid, casa, bloqueada=time.time())
                    if casas_do(cid).get(casa, {}).get("estado") == "janela":
                        set_casa(cid, casa, estado="", quando=time.time())
                    evento(cid, f"🛡️ {nome_conta(casa)}: {BARROU_MSG}")
                    alerta(cid, nome_conta(casa), BARROU_MSG)
                    return self._json(estado_cliente(self._cli()))
                if rota == "/janela_fechar":   # 30/12 (Bika): fecha a janela sem salvar; a conexão de antes fica como estava
                    em_loop(fechar_janela(cid, casa, salvar=False))
                    if casas_do(cid).get(casa, {}).get("estado") == "janela":
                        set_casa(cid, casa, estado="", quando=time.time())
                    evento(cid, f"fechou a janela da {nome_conta(casa)} sem salvar")
                    return self._json(estado_cliente(self._cli()))
                if rota == "/janela_fim":
                    OCUPADO.write_text(str(time.time()))   # 30/12: quem sobe código espera este arquivo sumir (ver atualizar)
                    try:
                        return self._janela_fim(cid, casa)
                    finally:
                        OCUPADO.unlink(missing_ok=True)
                em_loop(fechar_janela(cid, casa, salvar=False))
                shutil.rmtree(perfil(cid, casa), ignore_errors=True)
                (perfil(cid, casa).parent / f"cookies_{casa}.json").unlink(missing_ok=True)
                LC.apagar(cid, casa)      # desconectou = o login salvo também some
                set_casa(cid, casa, estado="", quando=time.time(), bloqueada=0, apelido=None, apelido_meu=None)
                evento(cid, f"desconectou a {nome_conta(casa)}")
                return self._json(estado_cliente(self._cli()))
            if rota == "/grupos":
                g = {**json.loads(cli["grupos"] or "{}"),
                     **{k: bool(v) for k, v in (q.get("grupos") or {}).items() if k in {x["k"] for x in GRUPOS if not x.get("breve")}}}
                with _trava, db() as c:
                    c.execute("update clientes set grupos=? where id=?", (json.dumps(g), cid))
                return self._json(estado_cliente(self._cli()))
            if rota == "/tg/codigo":
                return self._json(em_loop(TG.pedir_codigo(cid, q.get("tel")), 60))
            if rota == "/tg/entrar":
                r = em_loop(TG.entrar(cid, q.get("codigo"), q.get("senha")), 60)
                if r.get("ok"):
                    evento(cid, f"ligou o Telegram ({r['nome']})")
                return self._json(r)
            if rota == "/tg/grupos":
                return self._json({"grupos": em_loop(TG.grupos(cid), 90)})
            if rota == "/tg/escolher":
                ok = {g["id"]: g for g in em_loop(TG.grupos(cid), 90)}
                esc = [{"id": i, "titulo": ok[i]["titulo"], "tipster": ok[i]["tipster"]} for i in (q.get("ids") or []) if i in ok][:30]
                lg = limites(cli)[0]
                if lg and len(esc) > lg:
                    return self._json({"erro": f"o seu plano segue até {lg} grupos — escolha {lg} ou mude para o Pro"}, 400)
                g = {**json.loads(cli["grupos"] or "{}"), "tg": esc}
                with _trava, db() as c:
                    c.execute("update clientes set grupos=? where id=?", (json.dumps(g, ensure_ascii=False), cid))
                evento(cid, f"escolheu {len(esc)} grupo(s) do Telegram")
                return self._json(estado_cliente(self._cli()))
            if rota == "/tg/sair":
                em_loop(TG.sair(cid), 60)
                evento(cid, "desligou o Telegram")
                return self._json(estado_cliente(self._cli()))
            if rota == "/quero_track":   # 26/12 (dono): interesse no Cúpula Track (aparece na Atividade do dono)
                evento(cid, "⭐ quer assinar o Cúpula Track")
                return self._json({"ok": True})
            if rota == "/pagar":   # 29/12: o cliente pode escolher o plano (sai do teste grátis ou troca de plano)
                pl = q.get("plano") if q.get("plano") in ("basico", "pro", "completo") else cli["plano"]
                nome, preco = PLANOS.get(pl, (pl, 0))
                if pl != cli["plano"]:
                    evento(cid, f"foi pagar o plano {nome}")
                return self._json({"link": MP.criar_link(cid, pl, nome, preco)})
            if rota == "/filtro":   # 30/12 (Victor): esportes e odd por casa (cada cliente escolhe o seu; nada vem ligado)
                with _trava, db() as c:
                    cf = json.loads(c.execute("select config from clientes where id=?", (cid,)).fetchone()[0] or "{}")
                    try:
                        cf["filtros"] = FI.mudar(cf, q, CASA)
                    except ValueError as e:
                        return self._json({"erro": str(e)}, 400)
                    c.execute("update clientes set config=? where id=?", (json.dumps(cf), cid))
                evento(cid, f"mudou o filtro ({CASA[q['casa']]['n'] if q['casa'] in CASA else 'todas as casas'})")
                return self._json(estado_cliente(self._cli()))
            if rota == "/config":
                cf = {**CONFIG_PADRAO, **json.loads(cli["config"] or "{}")}
                for k in ("unidade", "teto", "lim_dia", "stop"):
                    if k in q:
                        cf[k] = max(0.0, min(100000.0, float(q[k])))
                if q.get("modo") in ("teste", "real"):
                    cf["modo"] = q["modo"]
                if isinstance(q.get("unidade_tip"), dict):   # 30/12 (dono): unidade por tipster/tópico (vazio = a geral)
                    ut = {}
                    for k, v in list(q["unidade_tip"].items())[:40]:
                        try:
                            if float(v or 0) > 0:
                                ut[str(k)[:40]] = max(1.0, min(100000.0, float(v)))
                        except (TypeError, ValueError):
                            pass
                    cf["unidade_tip"] = ut
                if isinstance(q.get("casas_grupo"), dict):   # 30/12 (dono): casas por grupo/tópico (lista vazia = todas)
                    ks = {c["k"] for c in CASAS}
                    cf["casas_grupo"] = {str(k)[:40]: [c for c in v if c in ks][:40] for k, v in list(q["casas_grupo"].items())[:40]
                                         if isinstance(v, list) and [c for c in v if c in ks]}
                if isinstance(q.get("cupula_topicos"), list):   # 30/12 (dono): tópicos da Cúpula que o membro quer
                    ok_t = {"Superodds", "Lemos", "Padovan All Sports", "Padovan NBANFL", "Envios Cúpula", "Chimpa Chasing", "Cobaias do Chimpa", "Lucxs", "Lucxs PROPS"}
                    cf["cupula_topicos"] = [str(x) for x in q["cupula_topicos"] if str(x) in ok_t]
                if q.get("coco_casa") in ("auto", "cada", "cocobet", "mystake"):   # 30/12 (dono): CocoBet/MyStake
                    cf["coco_casa"] = q["coco_casa"]
                    cf.pop("coco_junto", None)
                if "stake_ivi" in q:   # 30/12 (dono): tip da Stake -> Ivibet quando paga igual ou mais (padrão) ou direto na Stake
                    cf["stake_ivi"] = bool(q["stake_ivi"])
                if "alt_fora" in q:   # 30/12 (Victor): tip de casa que o robô não faz -> ALT da tip (o cliente liga; padrão desligado)
                    cf["alt_fora"] = bool(q["alt_fora"])
                if q.get("perdidas") in PD.MODOS:   # 01/01 (Victor): tips que chegaram com o robô pausado
                    cf["perdidas"] = q["perdidas"]
                if "perdidas_queda" in q:
                    cf["perdidas_queda"] = PD.queda(q)
                if q.get("contas_modo") in ("partes", "cheio"):   # 30/12 (Victor): o total da tip repartido entre as contas (padrão)
                    cf["contas_modo"] = q["contas_modo"]
                    cf.pop("contas_valor", None)
                # 29/12 (dono): apostas EV+ automáticas, só no Elite — liga/desliga e horário (Brasília)
                if "ev" in q and (cli["plano"] in ("completo", "teste") or cli["admin"]):
                    cf["ev"] = bool(q["ev"])
                # 29/12 (dono: "esses filtros tem que deixar para o cliente configurar, com exceção da liquidez da pina")
                for k, lo, hi in (("ev_min", 0.5, 50), ("ev_odd_min", 1.01, 20), ("ev_odd_max", 1.1, 100), ("ev_horas", 1, 168),
                                  ("ev_u_max", 0.25, 20), ("ev_u_jogo", 0.25, 50)):
                    if k in q:
                        cf[k] = max(lo, min(hi, float(q[k])))
                for k in ("ev_de", "ev_ate"):
                    if re.fullmatch(r"\d{2}:\d{2}", str(q.get(k) or "")):
                        cf[k] = q[k]
                if isinstance(q.get("ev_casas"), list):   # 30/12: casas do EV+ escolhidas pelo cliente
                    cf["ev_casas"] = [str(x) for x in q["ev_casas"] if str(x) in CASA][:30]
                with _trava, db() as c:
                    c.execute("update clientes set config=? where id=?", (json.dumps(cf), cid))
                evento(cid, f"mudou os valores ({cf['modo'].upper()}, 1u = R$ {cf['unidade']:.0f})")
                return self._json(estado_cliente(self._cli()))
            if not cli["admin"]:
                return self._json({"erro": "só o dono"}, 403)
            # ---- admin
            alvo = int(q.get("id") or 0)
            if rota == "/adm/novo":
                nid, k = novo_cliente(str(q.get("nome") or "Cliente")[:40], str(q.get("telegram") or "")[:40],
                                      q.get("plano") if q.get("plano") in PLANOS else "teste")
                return self._json({"id": nid, "chave": k})
            if rota == "/adm/chaves":   # 26/12: o dono cola as chaves aqui (Telegram app e Mercado Pago); nunca voltam para a página
                if str(q.get("api_id") or "").strip() and str(q.get("api_hash") or "").strip():
                    aid = int(str(q["api_id"]).strip())
                    TG.APP.write_text(json.dumps({"api_id": aid, "api_hash": str(q["api_hash"]).strip()}), encoding="utf-8"); TG.APP.chmod(0o600)
                if str(q.get("mp_token") or "").strip():
                    MP.ARQ.write_text(json.dumps({"access_token": str(q["mp_token"]).strip()}), encoding="utf-8"); MP.ARQ.chmod(0o600)
                evento(cid, "atualizou as chaves do painel")
                return self._json(lista_admin())
            if rota == "/adm/proxies":   # 29/12: um proxy por linha (host:porta:usuário:senha ou http://usuário:senha@host:porta)
                novos = [l.strip() for l in str(q.get("lista") or "").splitlines() if l.strip()]
                def px_ok(l):
                    try:
                        p = proxy_pw(l)
                        return bool(p and re.match(r"^\w+://[^:/]+:\d+$", p["server"]))
                    except Exception:
                        return False
                ruins = [l for l in novos if not px_ok(l)]
                if ruins:
                    return self._json({"erro": f"{len(ruins)} linha(s) fora do formato host:porta:usuário:senha"}, 400)
                with _trava, db() as c:
                    _px_tabela(c)
                    usados = {r[0] for r in c.execute("select proxy from clientes where proxy<>''")}
                    n = 0
                    for l in novos:
                        if l not in usados:
                            n += c.execute("insert or ignore into proxies(px) values(?)", (l,)).rowcount
                evento(cid, f"colocou {n} proxy(s) no estoque")
                with db() as c:   # quem já está ativo e ficou sem proxy pega agora
                    sem = [r[0] for r in c.execute("select id from clientes where admin=0 and (proxy is null or proxy='')")]
                for i in sem:
                    with db() as c:
                        cl = dict(c.execute("select * from clientes where id=?", (i,)).fetchone())
                    if MP.ativo(cl) and cl.get("pago_ate"):
                        dar_proxy(i)
                return self._json(lista_admin())
            if rota == "/adm/casas_proxy":   # 31/12 (Victor: "só quero colocar a 1win e a 99play"): proxy só nas casas marcadas; vazio = tira
                ks, v = list(dict.fromkeys(str(k) for k in (q.get("casas") or []))), str(q.get("proxy") or "").strip()
                if not ks or any(not chave_ok(k) or (n_conta(k) > 1 and k not in casas_do(alvo)) for k in ks):
                    return self._json({"erro": "marque pelo menos uma casa"}, 400)
                if v and not proxy_pw(v):
                    return self._json({"erro": "proxy inválido: use host:porta:usuário:senha"}, 400)
                with _trava, db() as c:
                    _guardar_px(c, alvo, ks)
                for k in ks:
                    set_casa(alvo, k, proxy=v[:300], **({"sem_proxy": 0} if v else {}))
                return self._json(dict(lista_admin(), px_msg=proxy_trocado(alvo, proxy_pw(v), ks)))
            if rota == "/adm/conta_proxy":   # 30/12: o dono cadastra o proxy que o cliente mandou para a conta a mais
                k = str(q.get("casa") or "")
                if not chave_ok(k) or n_conta(k) < 2 or k not in casas_do(alvo):
                    return self._json({"erro": "conta?"}, 400)
                v = str(q.get("proxy") or "").strip()
                if v and not proxy_pw(v):
                    return self._json({"erro": "proxy em formato inválido (host:porta:usuário:senha)"}, 400)
                set_casa(alvo, k, proxy=v)
                evento(alvo, f"{'proxy cadastrado' if v else 'proxy tirado'} na {nome_conta(k)}")
                return self._json(lista_admin())
            if rota == "/adm/link":
                return self._json({"chave": novo_link(alvo)})
            if rota == "/adm/casa":
                set_casa(alvo, str(q.get("casa")), liberada=1 if q.get("lib") else 0)
                return self._json(lista_admin())
            if rota == "/adm/editar":
                with _trava, db() as c:
                    if str(q.get("proxy") or "").strip() and not proxy_pw(str(q["proxy"])):
                        return self._json({"erro": "proxy inválido: use host:porta:usuário:senha"}, 400)
                    if str(q.get("proxy") or "").strip():
                        _guardar_px(c, alvo)
                    for k in ("nome", "telegram", "plano", "pago_ate", "proxy"):
                        if k in q:
                            c.execute(f"update clientes set {k}=? where id=?", (str(q[k])[:300], alvo))
                if str(q.get("proxy") or "").strip():
                    return self._json(dict(lista_admin(), px_msg=proxy_trocado(alvo, proxy_pw(str(q["proxy"])))))
                return self._json(lista_admin())
            return self._json({"erro": "não achei"}, 404)
        except Exception as e:
            print("painel:", rota, repr(e))
            return self._json({"erro": str(e)[:200]}, 500)


def aviso_mp(q, qs):
    """Aviso do Mercado Pago: confere o pagamento na API e, aprovado, soma 30 dias (cada pagamento uma vez só)."""
    pid = str((q.get("data") or {}).get("id") or (qs.get("data.id") or qs.get("id") or [""])[0])
    tipo = q.get("type") or (qs.get("type") or qs.get("topic") or [""])[0]
    if tipo != "payment" or not pid.isdigit() or not MP.token():
        return {"ok": True}
    try:
        r = MP.conferir(pid)
    except Exception as e:
        print("mp:", repr(e)); return {"ok": False}
    if not r or r[3] != "approved":
        return {"ok": True}
    cid, plano, valor, _, _ = r
    with _trava, db() as c:
        if c.execute("select 1 from pagamentos where id=?", (pid,)).fetchone():
            return {"ok": True}
        cl = c.execute("select * from clientes where id=?", (cid,)).fetchone()
        if not cl:
            return {"ok": True}
        preco = PLANOS.get(plano, ("", 0))[1]
        if valor + 0.01 < preco:
            print("mp: valor menor que o plano", pid, valor, preco); return {"ok": True}
        vence = MP.novo_vencimento(cl["pago_ate"])
        c.execute("insert into pagamentos values(?,?,?,?,?,?)", (pid, cid, plano, valor, time.time(), vence))
        c.execute("update clientes set pago_ate=?, plano=? where id=?", (vence, plano, cid))
        c.execute("insert into eventos values(?,?,?)", (time.time(), cid, f"pagou R$ {valor:.2f} (Mercado Pago) — ativo até {vence}"))
    dar_proxy(cid)
    return {"ok": True}


def main():
    JANELAS_ARQ.unlink(missing_ok=True)   # 30/12: reiniciou = nenhuma janela aberta
    OCUPADO.unlink(missing_ok=True)       # (e nenhum login sendo conferido)
    criar_banco()
    liberar_casas_novas()
    threading.Thread(target=_rodar_loop, daemon=True).start()
    threading.Thread(target=_px_vigia, daemon=True).start()
    threading.Thread(target=_vigia_problemas, daemon=True).start()
    asyncio.run_coroutine_threadsafe(_vigia(), LOOP)
    for f in TOKENS.glob("*.cfg"):
        f.unlink()
    print(f"painel dos clientes em 127.0.0.1:{PORTA}")
    ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "novo-admin":      # cria o dono: python painel.py novo-admin "Erik"
        criar_banco()
        cid, k = novo_cliente(sys.argv[2], admin=1, plano="completo")
        print(f"id {cid} · link: https://150-230-229-46.sslip.io/cliente/?k={k}")
    else:
        main()
