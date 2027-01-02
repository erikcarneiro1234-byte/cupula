"""31/12/2026 (Victor: "se o cara salvar e-mail e senha, o próprio bot pode fazer login na casa?"): login automático, só para
quem quiser, conta por conta, e só nas casas SEM captcha/Cloudflare na entrada. Começou pela Betou, na conta do Bika.

- E-mail e senha ficam cifrados (Fernet) na tabela `logins` de clientes.db; a chave fica fora do banco (.chave_logins, 0600).
  O robô precisa abrir a senha para usar: quem tomar o servidor inteiro consegue ler. NUNCA pôr a senha em print, alerta,
  evento, resposta do painel ou texto de exceção (o erro do Playwright traz o que foi digitado: aqui só sai o TIPO do erro).
- A senha só é enviada UMA vez: não entrou (senha errada, captcha, código ou não deu para confirmar) -> "parado" até o cliente salvar de novo.
- Só digita em https e no endereço conhecido da casa (HOSTS). Captcha/verificação: para e chama o cliente, nunca tenta passar.
- 01/01 (Bika, 12:43 "a página da casa deu erro"): se falhou ANTES de enviar a senha (a página não abriu), tenta de novo: 3 vezes na hora
  e, no login recém-salvo, mais 5 voltas de 5 em 5 min. Depois do Enter, nunca."""
import asyncio
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlparse

PASTA = Path(os.environ.get("CLIENTES_PASTA", "/opt/clientes"))
DB = PASTA / "clientes.db"
CHAVE = PASTA / ".chave_logins"

# casa -> clientes que podem salvar o login (None = todos). Liberar casa/cliente novo = só mexer aqui.
LIBERADO = {"betou": {5}}          # 31/12 (Victor: "prefiro que o Bika teste"): só o cliente 5
HOSTS = {"betou": {"betou.fun", "bettou.com"}}   # betou.fun leva para bettou.com (visto em 31/12)
URL = {"betou": "https://bettou.com/sports"}   # direto: o betou.fun pula para cá ~5 s depois de abrir, no meio da leitura (01/01)
ESPERAS = (5, 15)                  # a página não abriu e a senha não foi enviada: de novo na hora
ADIA_S, VOLTAS = 300, 6            # login recém-salvo que não abriu: volta de 5 em 5 min, 6 no total
CAI_DE_NOVO_S = 600                # entrou e caiu em menos de 10 min: não fica entrando em círculo

MOTIVO = {"senha": "a casa não aceitou o e-mail ou a senha", "captcha": "a casa pediu uma verificação de segurança",
          "codigo": "a casa pediu o código de aparelho novo. Toque em Conectar, entre e digite o código uma vez; depois salve o login de novo, sem tocar em Desconectar", "endereco": "a casa abriu em um endereço que eu não conheço e não digitei a senha",
          "form": "não achei a tela de entrada da casa", "incerto": "não consegui confirmar se entrou",
          "caiu": "a casa derrubou a conta logo depois de entrar", "chave": "não consegui abrir o login salvo", "erro": "a página da casa deu erro",
          "abriu": "a página da casa não abriu, e a sua senha nem chegou a ser enviada"}

_CAPTCHA = re.compile(r"verification failed|verifying you are human|just a moment|verifica[çc][ãa]o de seguran[çc]a|confirme que (?:voc[êe]|é) .{0,12}humano|n[ãa]o sou um rob[ôo]|captcha", re.I)
_SENHA = re.compile(r"(?:senha|e-?mail|cpf|credenciais|usu[áa]rio|login|dados)[^\n]{0,40}(?:inv[áa]lid|incorret|errad|n[ãa]o (?:encontrad|confere|existe))"
                    r"|(?:inv[áa]lid|incorret)[^\n]{0,20}(?:senha|e-?mail|credenciais|usu[áa]rio)|invalid (?:credentials|password|email)", re.I)
_CODIGO = re.compile(r"enviamos [^\n]{0,20}c[óo]digo|c[óo]digo de \d|c[óo]digo (?:de (?:verifica|confirma|seguran|acesso)|enviad|recebid)|(?:digite|informe|insira) o c[óo]digo|duas etapas|dois fatores|\b2fa\b", re.I)


def base(casa):
    return casa.split("~")[0]


def pode(cid, casa):
    return base(casa) in LIBERADO and (LIBERADO[base(casa)] is None or int(cid) in LIBERADO[base(casa)])


def _db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("pragma secure_delete=on")     # apagar = zerar o pedaço do arquivo
    c.execute("create table if not exists logins(cliente integer, casa text, dado blob, estado text, motivo text, quando real, primary key(cliente, casa))")
    return c


def _fernet():
    from cryptography.fernet import Fernet
    if not CHAVE.exists():
        try:   # O_EXCL: painel e robô criando juntos -> só um cria. Escreve antes num temporário para ninguém ler pela metade
            tmp = CHAVE.with_name(f"{CHAVE.name}.{os.getpid()}")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.write(fd, Fernet.generate_key())
            os.close(fd)
            try:
                os.link(tmp, CHAVE)
            finally:
                os.unlink(tmp)
        except FileExistsError:
            pass
    return Fernet(CHAVE.read_bytes())


def salvar(cid, casa, email, senha):
    """guarda cifrado e pede ao robô para entrar agora (é o teste do login)."""
    email, senha = str(email or "").strip(), str(senha or "")
    if not pode(cid, casa):
        raise ValueError("essa casa ainda não tem login automático")
    if not (3 <= len(email) <= 120 and 1 <= len(senha) <= 200):
        raise ValueError("preencha o e-mail e a senha")
    dado = _fernet().encrypt(json.dumps([int(cid), casa, email, senha]).encode())
    with _db() as c:
        c.execute("insert or replace into logins values(?,?,?,?,?,?)", (cid, casa, dado, "pedido", "", time.time()))


def apagar(cid, casa):
    with _db() as c:
        return c.execute("delete from logins where cliente=? and casa=?", (cid, casa)).rowcount


def ver(cid):
    """para o painel: {casa: {estado, motivo, quando}} — nunca o e-mail nem a senha."""
    with _db() as c:
        return {r["casa"]: {"estado": r["estado"], "motivo": r["motivo"], "quando": r["quando"]}
                for r in c.execute("select casa, estado, motivo, quando from logins where cliente=?", (cid,))}


def pedidos():
    with _db() as c:
        return [(r["cliente"], r["casa"]) for r in c.execute("select cliente, casa from logins where estado='pedido' and quando<=?", (time.time(),))]


def _marcar(cid, casa, estado, motivo="", quando=None):
    with _db() as c:
        c.execute("update logins set estado=?, motivo=?, quando=? where cliente=? and casa=?", (estado, motivo, time.time() if quando is None else quando, cid, casa))


def adiar(cid, casa, antes=None):
    """não abriu e a senha NÃO foi enviada -> o login continua valendo. antes = (estado, quando) de antes desta ida.
    -> (None, "") vou tentar de novo sozinho (não avisa) · (False, motivo) desta vez não deu."""
    with _db() as c:
        r = c.execute("select estado, motivo, quando from logins where cliente=? and casa=?", (cid, casa)).fetchone()
    if not r:
        return None, ""
    if not antes and r["estado"] == "ok":   # já tinha entrado: o erro foi depois
        return True, ""
    estado, quando = antes or (r["estado"], r["quando"])
    if estado == "ok":            # conta que caiu: a próxima tip ou conferência tenta de novo
        _marcar(cid, casa, "ok", quando=quando)
        return False, MOTIVO["abriu"]
    volta = int((re.search(r"\((\d+)\)$", r["motivo"] or "") or [0, 0])[1]) + 1
    if estado != "pedido" or volta >= VOLTAS:
        _marcar(cid, casa, "parado", MOTIVO["abriu" if estado == "pedido" else "incerto"])
        return False, MOTIVO["abriu" if estado == "pedido" else "incerto"]
    _marcar(cid, casa, "pedido", f"a página não abriu, tento de novo em 5 min ({volta})", quando=time.time() + ADIA_S)
    return None, ""


def reiniciou():
    """o robô caiu no meio de um login: não sei se entrou -> não tenta de novo sozinho."""
    with _db() as c:
        c.execute("update logins set estado='parado', motivo=? where estado='entrando'", (MOTIVO["incerto"],))


ANTES = {}   # (cliente, casa) -> (estado, quando) antes de reservar


def _pegar(cid, casa):
    """reserva a única tentativa -> (email, senha), ou (None, motivo) quando não é para tentar ('' = sem login salvo)."""
    if not pode(cid, casa):
        return None, ""
    with _db() as c:
        r = c.execute("select * from logins where cliente=? and casa=?", (cid, casa)).fetchone()
        if not r:
            return None, ""
        if r["estado"] not in ("pedido", "ok"):   # parado, ou 'entrando' de um robô que caiu no meio
            return None, r["motivo"] or MOTIVO["incerto"]
        if r["estado"] == "ok" and time.time() - r["quando"] < CAI_DE_NOVO_S:
            c.execute("update logins set estado='parado', motivo=?, quando=? where cliente=? and casa=?", (MOTIVO["caiu"], time.time(), cid, casa))
            return None, MOTIVO["caiu"]
        if c.execute("update logins set estado='entrando', quando=? where cliente=? and casa=? and estado=?",
                     (time.time(), cid, casa, r["estado"])).rowcount != 1:
            return None, MOTIVO["incerto"]
        ANTES[(int(cid), casa)] = (r["estado"], r["quando"])
    try:
        d = json.loads(_fernet().decrypt(r["dado"]))
        assert d[0] == int(cid) and d[1] == casa      # login de outra conta trocado no banco não serve
        return (d[2], d[3]), ""
    except Exception:
        _marcar(cid, casa, "parado", MOTIVO["chave"])
        return None, MOTIVO["chave"]


async def tentar(page, cid, casa, ler_saldo):
    """-> (True, "") entrou · (False, motivo) não entrou · (None, "") não há login salvo. ler_saldo = P.ler_saldo (saldo, logada)."""
    par, porque = _pegar(cid, casa)
    if not par:
        return (False if porque else None), porque
    antes, passo = ANTES.pop((int(cid), casa), None), {}
    try:
        for espera in (*ESPERAS, None):
            try:
                r = await _entrar(page, base(casa), par[0], par[1], ler_saldo, passo)
                if r != "form" or espera is None:   # "form" = a página veio pela metade: nada foi digitado
                    break
            except Exception as e:      # NUNCA imprimir e: traz o texto digitado. Só o tipo, o passo e o código de rede
                rede = re.search(r"net::ERR_[A-Z_]+", str(e))
                print(f"login {casa} do cliente {cid}: erro {type(e).__name__} {rede[0] if rede else ''} (passo: {passo.get('onde', '?')})", flush=True)
                r = "erro" if passo.get("enviou") else "abriu"
                if passo.get("enviou") or espera is None:
                    break
            await asyncio.sleep(espera)
    except asyncio.CancelledError:      # passou do tempo do bilhete
        if passo.get("enviou"):
            _marcar(cid, casa, "parado", MOTIVO["incerto"])
        else:
            adiar(cid, casa, antes)
        raise
    finally:
        par = None
    if r == "ja":                       # estava dentro (a leitura do saldo falhou): não conta como entrada
        _marcar(cid, casa, "ok", quando=0)
        return True, ""
    if r == "ok":
        _marcar(cid, casa, "ok")
        print(f"login {casa} do cliente {cid}: entrou", flush=True)
        return True, ""
    volta = adiar(cid, casa, antes) if r == "abriu" else (False, MOTIVO[r])
    if r != "abriu":
        _marcar(cid, casa, "parado", MOTIVO[r])
    print(f"login {casa} do cliente {cid}: " + ("não abriu, a senha não foi enviada" if r == "abriu" else f"parei ({r})"), flush=True)
    try:      # não deixa o e-mail/senha digitados na página (o vigia tira foto da tela quando algo falha)
        await page.goto("about:blank", timeout=10000)
    except Exception:
        pass
    return volta


def _endereco_ok(url, casa):
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "").removeprefix("www.") in HOSTS[casa]


_MUDOU = re.compile(r"context was destroyed|because of a navigation|cannot find context|frame was detached", re.I)


async def _calma(page, ler, vezes=5):
    """lê a página; se ela recarregar sozinha no meio da leitura, espera e lê de novo. Só leitura: nunca envolve digitar nem Enter."""
    for i in range(vezes):
        try:
            return await ler()
        except Exception as e:
            if i == vezes - 1 or not _MUDOU.search(str(e)):
                raise
        await page.wait_for_timeout(1500)


async def _texto(page):
    return await page.evaluate("document.body ? document.body.innerText : ''")


async def _captcha(page):
    return bool(_CAPTCHA.search((await _texto(page))[:6000])) or await page.evaluate(
        """() => [...document.querySelectorAll('iframe')].some(f => /captcha|turnstile|challenges\\.cloudflare/i.test(f.src) && f.getBoundingClientRect().height > 20)""")


async def _entrar(page, casa, email, senha, ler_saldo, passo):
    passo["onde"] = "abrir"
    await page.goto(URL[casa], wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(4000)
    if (await _calma(page, lambda: ler_saldo(page)))[0] is not None:
        return "ja"
    if await _calma(page, lambda: _captcha(page)):
        return "captcha"
    passo["onde"] = "formulário"
    # a página tem também o cadastro, com outros campos de e-mail/senha: vale o form com SÓ usuário + 1 senha "current-password"
    form = page.locator("form", has=page.locator('input[type=password][autocomplete="current-password"]')).first
    if not await form.is_visible():                    # a Betou deixa a tela pronta e escondida até tocar em Entrar
        await page.get_by_role("button", name=re.compile(r"^\s*(entrar|login)\s*$", re.I)).first.click(timeout=8000)
        try:
            await form.wait_for(state="visible", timeout=8000)
        except Exception:
            return "form"
    usuario, campo = form.locator('input[name=email], input[autocomplete="username"]'), form.locator("input[type=password]")
    if await usuario.count() != 1 or await campo.count() != 1:
        return "form"
    if not _endereco_ok(page.url, casa):
        return "endereco"
    await usuario.fill(email, timeout=8000)
    await campo.fill(senha, timeout=8000)
    antes = await _texto(page)
    if await usuario.input_value(timeout=3000) != email or await campo.input_value(timeout=3000) != senha or not _endereco_ok(page.url, casa):
        return "form"                                  # a página recarregou e apagou o que foi digitado: nada foi enviado
    passo.update(enviou=True, onde="depois de enviar")
    await campo.press("Enter", timeout=8000)           # uma vez só
    for _ in range(12):
        await page.wait_for_timeout(1000)
        if await _calma(page, lambda: page.evaluate(_JS_SALDO)):
            return "ok"
        txt = await _calma(page, lambda: _texto(page))
        if await _calma(page, lambda: _captcha(page)):
            return "captcha"
        novo = "\n".join(x for x in txt.split("\n") if x not in antes)   # só o que apareceu depois do Enter
        if _CODIGO.search(novo):
            return "codigo"
        if _SENHA.search(novo):
            return "senha"
    return "ok" if (await _calma(page, lambda: ler_saldo(page)))[0] is not None else "incerto"


# saldo "R$ 1.234,56" no topo da página (mesma leitura do robo/casas/plataforma.py, sem esperar)
_JS_SALDO = r"""() => [...document.querySelectorAll('body *')].some(e => { const r = e.getBoundingClientRect();
  return e.children.length <= 3 && r.width > 0 && r.height > 0 && r.top >= 0 && r.top < 90 &&
    /^(?:saldo)?\s*R\$\s*\d[\d.]*,\d{2}$/i.test((e.textContent || '').replace(/\u00a0/g, ' ').trim()); })"""
