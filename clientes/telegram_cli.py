"""26/12/2026 (dono: "você precisa linkar cada cliente com o telegram dele, e aí sim ele escolhe qual grupo (do telegram dele)
ele quer que o robô aposte automaticamente"): login do Telegram do cliente pelo painel (telefone -> código -> senha de 2 etapas
se tiver) e a lista dos grupos/canais DELE. A sessão fica em /opt/clientes/c<ID>/telegram.session (só leitura dos grupos; o
robô nunca manda mensagem pela conta do cliente).

App do Telegram (api_id/api_hash de my.telegram.org): /opt/clientes/telegram_app.json {"api_id": 123, "api_hash": "..."}
(o dono cria; o painel nunca mostra esses valores)."""
import json
import re
import time
from pathlib import Path

from telethon import TelegramClient, errors, utils

PASTA = Path("/opt/clientes")
APP = PASTA / "telegram_app.json"
# grupos que o robô já sabe ler e apostar (id do Telegram ou nome) -> chave do tipster
SUPORTADOS = {-1002455542600: "aguas", -1003939908146: "girino", -1003680547854: "cacador", -1003859161625: "cacador_ad",
              -1004331145790: "superodds"}   # 30/12 (dono): o grupo da Cúpula (tópico das superodds), para quem é membro
NOMES = []   # só pelo id: nome parecido não garante que é o mesmo grupo
TIPSTER = {"aguas": "Peixe · Águas Profundas", "girino": "Peixe Girino", "cacador": "Caçador Futebol", "cacador_ad": "Caçador American Dream",
           "superodds": "Cúpula · Superodds"}
PENDENTE = {}      # cid -> {"cl": TelegramClient, "tel": "+55...", "hash": "...", "t": time}


def app():
    try:
        a = json.loads(APP.read_text(encoding="utf-8"))
        return int(a["api_id"]), str(a["api_hash"])
    except Exception:
        return None


def _sessao(cid):
    p = PASTA / f"c{cid}"
    p.mkdir(parents=True, exist_ok=True)
    return str(p / "telegram")


def ligado(cid):
    return (PASTA / f"c{cid}" / "telegram.session").exists() and (PASTA / f"c{cid}" / "telegram_ok").exists()


def _tel(t):
    t = re.sub(r"[^\d+]", "", str(t or ""))
    if not t.startswith("+"):
        t = "+55" + t.lstrip("0") if len(t) <= 11 else "+" + t
    if not re.fullmatch(r"\+\d{10,15}", t):
        raise ValueError("telefone inválido (ex.: 11 91234-5678)")
    return t


async def _cliente(cid):
    a = app()
    if not a:
        raise RuntimeError("o Telegram do painel ainda não foi configurado pelo dono")
    cl = TelegramClient(_sessao(cid), a[0], a[1], device_model="Cupula Auto", system_version="painel", app_version="1.0")
    await cl.connect()
    return cl


async def pedir_codigo(cid, tel):
    tel = _tel(tel)
    velho = PENDENTE.pop(cid, None)
    if velho:
        await velho["cl"].disconnect()
    cl = await _cliente(cid)
    try:
        r = await cl.send_code_request(tel)
    except errors.FloodWaitError as e:
        await cl.disconnect()
        raise RuntimeError(f"o Telegram pediu para esperar {e.seconds // 60 + 1} min antes de mandar outro código")
    PENDENTE[cid] = {"cl": cl, "tel": tel, "hash": r.phone_code_hash, "t": time.time()}
    return {"enviado": True, "tel": tel[:-4] + "****"}


def passo(cid):
    """30/12 (Soler, celular: foi ao app do Telegram ler o código e a página recarregou no passo do número):
    em que passo o login está -> o painel volta direto nele."""
    p = PENDENTE.get(cid)
    if not p or time.time() - p["t"] > 600:
        return None
    return "senha" if p.get("senha") else "cod"


async def entrar(cid, codigo=None, senha=None):
    p = PENDENTE.get(cid)
    if not p or time.time() - p["t"] > 600:
        raise RuntimeError("peça o código de novo")
    cl = p["cl"]
    try:
        if senha:
            await cl.sign_in(password=senha)
        else:
            await cl.sign_in(p["tel"], re.sub(r"\D", "", str(codigo or "")), phone_code_hash=p["hash"])
    except errors.SessionPasswordNeededError:
        p["senha"] = True
        return {"senha": True}       # a conta tem verificação em 2 etapas: o painel pede a senha DELE
    except (errors.PhoneCodeInvalidError, errors.PhoneCodeExpiredError):
        raise RuntimeError("código errado ou vencido")
    except errors.PasswordHashInvalidError:
        raise RuntimeError("senha de 2 etapas errada")
    except errors.FloodWaitError as e:   # 30/12 (Soler): várias tentativas -> o Telegram trava por um tempo
        PENDENTE.pop(cid, None)
        raise RuntimeError(f"o Telegram travou novas tentativas por {e.seconds // 60 + 1} min (muitas tentativas seguidas). "
                           "Espere esse tempo e peça o código de novo — e confira a senha de 2 etapas antes de tocar em Entrar")
    eu = await cl.get_me()
    await cl.disconnect()
    PENDENTE.pop(cid, None)
    (PASTA / f"c{cid}" / "telegram.session").chmod(0o600)
    (PASTA / f"c{cid}" / "telegram_ok").write_text(json.dumps({"id": eu.id, "nome": utils.get_display_name(eu), "user": eu.username}),
                                                  encoding="utf-8")
    return {"ok": True, "nome": utils.get_display_name(eu)}


def quem(cid):
    try:
        return json.loads((PASTA / f"c{cid}" / "telegram_ok").read_text(encoding="utf-8"))
    except Exception:
        return None


def tipster_de(gid, titulo):
    if gid in SUPORTADOS:
        return SUPORTADOS[gid]
    for rx, k in NOMES:
        if re.search(rx, titulo or ""):
            return k
    return None


async def grupos(cid):
    """Grupos e canais do cliente: [{id, titulo, tipster (None = o robô ainda não lê esse)}], os que o robô lê primeiro."""
    cl = await _cliente(cid)
    try:
        if not await cl.is_user_authorized():
            (PASTA / f"c{cid}" / "telegram_ok").unlink(missing_ok=True)
            raise RuntimeError("o Telegram saiu — entre de novo")
        out = []
        async for d in cl.iter_dialogs(limit=400):
            if not (d.is_group or d.is_channel):
                continue
            t = tipster_de(d.id, d.name)
            out.append({"id": d.id, "titulo": d.name[:80], "tipster": t, "tn": TIPSTER.get(t)})
        out.sort(key=lambda g: (g["tipster"] is None, g["titulo"].lower()))
        return out
    finally:
        await cl.disconnect()


async def sair(cid):
    p = PENDENTE.pop(cid, None)
    if p:
        await p["cl"].disconnect()
    try:
        cl = await _cliente(cid)
        if await cl.is_user_authorized():
            await cl.log_out()
        await cl.disconnect()
    except Exception:
        pass
    for f in ("telegram.session", "telegram_ok"):
        (PASTA / f"c{cid}" / f).unlink(missing_ok=True)


_TRAVA_LIKE = {}


async def links_msg(cid, canal, msg_id):
    """30/12: URLs da mensagem (texto, links escondidos e botões), lida pela conta do cliente."""
    import asyncio
    import re
    tr = _TRAVA_LIKE.setdefault(cid, asyncio.Lock())
    async with tr:
        cl = await _cliente(cid)
        try:
            if not await cl.is_user_authorized():
                return []
            m = await cl.get_messages(await cl.get_input_entity(int(canal)), ids=int(msg_id))
            if not m:
                return []
            us = re.findall(r"https?://\S+", m.message or "")
            for ent, _txt in (m.get_entities_text() or []):
                if getattr(ent, "url", None):
                    us.append(ent.url)
            for linha in (getattr(m.reply_markup, "rows", None) or []):
                for b in linha.buttons:
                    if getattr(b, "url", None):
                        us.append(b.url)
            return us
        finally:
            await cl.disconnect()


async def reagiu(cid, canal, msg_id, emoji="👍"):
    """30/12 (Bika: "eu dei like na original"): o cliente deu 👍 nesse post (pegou a tip na mão)?"""
    import asyncio
    tr = _TRAVA_LIKE.setdefault(cid, asyncio.Lock())
    async with tr:
        cl = await _cliente(cid)
        try:
            if not await cl.is_user_authorized():
                return False
            m = await cl.get_messages(await cl.get_input_entity(int(canal)), ids=int(msg_id))
            rs = m.reactions.results if m and m.reactions else []
            return any(getattr(x.reaction, "emoticon", "") == emoji and x.chosen_order is not None for x in rs)
        finally:
            await cl.disconnect()


async def curtir(cid, canal, msg_id, emoji="👍"):
    """29/12 (dono: "o LIKE na mensagem do telegram de cada cliente, no grupo que foi pega a tip, precisa aparecer"):
    dá o 👍 pela conta do cliente no post da tip, igual ao robô do dono (bot.curtir), e CONFERE que ficou (3 tentativas)."""
    import asyncio
    from telethon import functions, types
    tr = _TRAVA_LIKE.setdefault(cid, asyncio.Lock())   # uma sessão do Telegram por cliente de cada vez
    async with tr:
        cl = await _cliente(cid)
        try:
            if not await cl.is_user_authorized():
                raise RuntimeError("o Telegram do cliente saiu")
            peer = await cl.get_input_entity(int(canal))
            for i in range(3):
                await cl(functions.messages.SendReactionRequest(peer=peer, msg_id=int(msg_id),
                                                                reaction=[types.ReactionEmoji(emoticon=emoji)]))
                await asyncio.sleep(2 + 2 * i)
                m = await cl.get_messages(peer, ids=int(msg_id))
                rs = m.reactions.results if m and m.reactions else []
                if any(getattr(x.reaction, "emoticon", "") == emoji and x.chosen_order is not None for x in rs):
                    return True
            raise RuntimeError(f"o {emoji} não ficou no post")
        finally:
            await cl.disconnect()
