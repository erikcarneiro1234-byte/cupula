"""25/12 (dono: "o AutoTrack precisa renovar sozinho o token todos os dias ... não quero ter que me preocupar com nada").

O token do AutoTracker vale 24 h e o site NÃO renova sozinho: precisa entrar de novo. O navegador do robô (conta principal)
tem o email e a senha SALVOS (o próprio Chrome preenche a tela de login) -> faltando < 4 h, abre /login numa aba nova,
espera o Chrome preencher e clica em "Entrar" (é o que o dono faria). O token novo vai para /opt/robo/at_token_novo.txt;
o bot da Cúpula (autotracker._renovar_sozinho -> at_token_srv.py) lê de lá e troca. Nada de digitar senha aqui."""
import asyncio
import base64
import json
import os
import time
from pathlib import Path

PASTA = Path(__file__).parent
ARQ_NOVO = PASTA / "at_token_novo.txt"
ARQ_CUPULA = Path("/opt/cupula/autotracker_token.txt")
URL = "https://www.autotracker.app.br/login"
FALTANDO_H = 4          # renova quando faltar menos que isso
INTERVALO = 20 * 60     # no máx. 1 tentativa a cada 20 min
CONTA = "principal"
_ult = [0.0]
_avisou = [None]


def exp(t):
    try:
        pl = t.strip().split(".")[1]
        pl += "=" * (-len(pl) % 4)
        return float(json.loads(base64.urlsafe_b64decode(pl)).get("exp", 0))
    except Exception:
        return 0.0


def _melhor_atual():
    v = 0.0
    for f in (ARQ_CUPULA, ARQ_NOVO):
        try:
            v = max(v, exp(f.read_text()))
        except Exception:
            pass
    return v


async def _token(ctx, g):
    """27/12: o AutoTracker passou a guardar o login no cookie httpOnly "at_sessao" (api.autotracker.app.br), não mais no
    localStorage.jwt_token. O JWT do cookie vale como Bearer na API. Pega o mais novo dos dois."""
    ts = []
    try:
        ts.append(await g.evaluate("()=>(localStorage.jwt_token||'').replace(/^\"|\"$/g,'')"))
    except Exception:
        pass
    try:
        ts += [c["value"] for c in await ctx.cookies("https://api.autotracker.app.br") if c["name"] == "at_sessao"]
    except Exception:
        pass
    ts = [t for t in ts if t and t.count(".") == 2]
    return max(ts, key=exp) if ts else ""


async def entrar(bot):
    """Entra no AutoTracker pela tela de login (credenciais salvas no navegador). Devolve (token|None, motivo)."""
    ctx = bot.contextos.get(CONTA) or await bot.abrir_navegador(CONTA)
    g = await ctx.new_page()
    try:
        await g.goto(URL, wait_until="domcontentloaded", timeout=40000)
        await g.wait_for_timeout(5000)
        antes = await _token(ctx, g)
        email = g.locator("input#email")
        if await email.count() == 0:
            return None, "tela de login sem o campo de email"
        await email.click()          # o Chrome só libera o que preencheu depois de um clique
        await g.wait_for_timeout(1500)
        if not (await email.input_value()).strip():
            return None, "o navegador não preencheu o email salvo"
        await g.locator("input#password").click()
        await g.wait_for_timeout(1500)
        await g.get_by_role("button", name="Entrar").first.click()
        for _ in range(20):
            await g.wait_for_timeout(1000)
            t = await _token(ctx, g)
            if t and t != antes and exp(t) > time.time():
                return t, "ok"
        return None, "cliquei em Entrar e o token não mudou (senha salva sumiu? captcha?)"
    finally:
        try:
            await g.close()
        except Exception:
            pass


def _gravar(t):
    ARQ_NOVO.write_text(t.strip())
    os.chmod(ARQ_NOVO, 0o600)
    try:
        st = ARQ_CUPULA.stat()      # mesmo dono do arquivo da Cúpula (o bot dela roda como ubuntu)
        os.chown(ARQ_NOVO, st.st_uid, st.st_gid)
    except Exception:
        pass


async def renovar(bot, forcar=False):
    falta = _melhor_atual() - time.time()
    if not forcar and falta > FALTANDO_H * 3600:
        return None
    if not forcar and time.time() - _ult[0] < INTERVALO:
        return None
    _ult[0] = time.time()
    try:
        t, mot = await entrar(bot)
    except Exception as e:
        t, mot = None, f"erro: {e!r}"[:200]
    if t:
        _gravar(t)
        _avisou[0] = None
        print(f"at_login: token novo até {time.strftime('%d/%m %H:%M', time.localtime(exp(t)))}")
        return t
    print("at_login:", mot)
    if falta < 3600 and _avisou[0] != round(_melhor_atual()):   # 1 aviso só, já perto de vencer
        _avisou[0] = round(_melhor_atual())
        try:
            await bot.avisar(f"⚠️ AutoTracker: não consegui entrar de novo sozinho ({mot}). Se vencer, as tips do AutoTracker param.")
        except Exception:
            pass
    return None


async def laco(bot):
    await asyncio.sleep(120)
    while True:
        try:
            await renovar(bot)
        except Exception as e:
            print("at_login laco:", repr(e)[:200])
        await asyncio.sleep(300)
