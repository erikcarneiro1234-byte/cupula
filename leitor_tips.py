"""
Lê as tips dos grupos (Peixe Nômade, Peixe Caçador - FUTEBOL, Peixe Caçador - AMERICAN DREAM)
com a SUA conta do Telegram, só leitura, e guarda em tips.json.

A mensagem do canal já traz: casa, jogo, unidades, ADM, data do jogo e liga
(o mercado/odd ficam dentro do mini-app, mas não são necessários para identificar a aposta).

  py leitor_tips.py          -> busca as tips novas (o bot do Telegram chama isso a cada 15 min)
  py leitor_tips.py --login  -> 1ª vez: faz o login e encontra os grupos
"""
import asyncio
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv, set_key

PASTA = Path(__file__).resolve().parent
ENV = PASTA / ".env"
TIPS = PASTA / "tips.json"
SESSAO = PASTA / "sessao_tips"  # login separado do bot.py, para os dois poderem rodar juntos
load_dotenv(ENV)

NOMES_GRUPOS = ["peixe nômade", "peixe caçador - futebol", "peixe caçador - american dream"]

CASAS = {  # como a casa aparece na tip -> nome no painel
    "bookmaker": "Bookmaker", "sx": "Sx.bet", "kalshi": "Kalshi", "polymarket": "Polymarket",
    "poly": "Polymarket", "predict": "Predict", "limitless": "Limitless", "overtime": "Overtime", "4casters": "4casters", "cloudbet": "Cloudbet",
}


def _limpa(linha):
    """Tira emojis e símbolos do começo da linha."""
    return re.sub(r"^[^\wÀ-ÿ]+", "", linha.strip()).strip()


def casa_padrao(texto):
    t = texto.lower()
    for chave, nome in CASAS.items():
        if chave in t:
            return nome
    return texto.strip()


def ler_tip(texto):
    """Devolve os dados da tip a partir do texto da mensagem do canal, ou None se não for tip."""
    if not texto or "ADM" not in texto:
        return None
    linhas = [_limpa(l) for l in texto.splitlines() if _limpa(l)]
    dados = {}
    for i, l in enumerate(linhas):
        if m := re.match(r"ADM:\s*(.+)", l, re.I):
            dados["adm"] = m.group(1).strip()
        elif m := re.search(r"(\d{2})/(\d{2})/(\d{4})\s+(\d{1,2})h(\d{2})", l):
            dados["data_jogo"] = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
            dados["hora_jogo"] = f"{int(m.group(4)):02d}:{m.group(5)}"
            if i + 1 < len(linhas):  # a linha depois da data é a liga
                dados.setdefault("liga", linhas[i + 1])
        elif re.fullmatch(r"\d+(?:[.,]\d+)?\s*u", l, re.I):
            dados["unidades"] = float(l[:-1].replace(",", ".").strip())
        elif " x " in l.lower() and "jogo" not in dados:
            dados["jogo"] = l
        elif "casa" not in dados and "jogo" not in dados and not l.lower().startswith(("peixe", "tip")):
            dados["casa"] = casa_padrao(l)  # 1ª linha antes do jogo = casa (mesmo as que não acompanhamos)
        elif "casa" in dados and "jogo" not in dados:
            dados["jogo"] = l  # evento sem "A x B" (política, mercados especiais): a linha depois da casa
        elif "jogo" in dados and "unidades" not in dados and "esporte" not in dados:
            dados["esporte"] = l  # linha entre o jogo e as unidades (só no Peixe Nômade)
    if not dados.get("jogo") or not dados.get("data_jogo"):
        return None
    return dados


def ler_tips():
    if TIPS.exists():
        return json.loads(TIPS.read_text(encoding="utf-8"))
    return {"ultimo_id": {}, "tips": []}


def minha_reacao(msg):
    """Sua reação na tip: "pegou" (👍), "caiu" (👎, a odd caiu), "nao_quis" (qualquer outro emoji) ou None."""
    for r in (msg.reactions.results if getattr(msg, "reactions", None) else []):
        if getattr(r, "chosen_order", None) is not None:
            emoji = getattr(r.reaction, "emoticon", None) or "outro"
            return {"👍": "pegou", "👎": "caiu"}.get(emoji, "nao_quis"), emoji
    return None, None


def _link_abrir_tip(msg):
    """Link do botão "ABRIR TIP" (ex.: https://t.me/PeixeCacadorPostador_bot/tips?startapp=t2986c100...)."""
    for linha in getattr(msg.reply_markup, "rows", None) or []:
        for b in linha.buttons:
            url = getattr(b, "url", None) or getattr(getattr(b, "type", None), "url", None)
            if url and "startapp=" in url:
                return url
    return None


async def _conectar():
    from telethon import TelegramClient
    cliente = TelegramClient(str(SESSAO), int(os.getenv("TG_API_ID")), os.getenv("TG_API_HASH"))
    await cliente.connect()
    if not await cliente.is_user_authorized():
        raise RuntimeError("Telegram sem login: rode 'Entrar no Telegram (tips).bat' uma vez")
    return cliente


# ---------------- detalhe da tip (mini-app): mercado, odd e link ----------------
DETALHES = PASTA / "tips_detalhes.json"


def chave(tip):
    return f'{tip["grupo_id"]}:{tip["msg_id"]}'


def ler_detalhes():
    if DETALHES.exists():
        return json.loads(DETALHES.read_text(encoding="utf-8"))
    return {}


def _ler_html(j):
    import html as _html
    texto = _html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", j.get("html") or "", flags=re.I)))
    det = {"texto": texto, "resultado": j.get("resultado") or None, "justa": j.get("justa")}
    for linha in texto.splitlines():
        l = linha.strip()
        if l.startswith("📌"):
            det["mercado"] = _limpa(l)
        elif l.startswith("🏷"):
            m = re.search(r"\d+(?:[.,]\d+)?", l)
            det["odd"] = float(m.group(0).replace(",", ".")) if m else None
    link = re.search(r"https?://\S+", texto)
    det["link"] = link.group(0) if link else None
    if "mercado" not in det:  # sem emoji (American Dream): linha depois do esporte, antes da odd
        linhas = [x.strip() for x in texto.splitlines() if x.strip()]
        for i, x in enumerate(linhas):
            if re.fullmatch(r"\d+[.,]\d+", x) and i > 0:
                det["mercado"], det["odd"] = linhas[i - 1], float(x.replace(",", "."))
                break
    return det


async def _abrir(tips, pausa=2.0):
    """Abre cada tip no mini-app (como clicar em ABRIR TIP) e guarda o detalhe. Nunca abre a mesma duas vezes."""
    import random
    import uuid
    from urllib.parse import parse_qs, urlparse

    import requests
    from telethon import functions, types, utils
    detalhes = ler_detalhes()
    pendentes = [t for t in tips if t.get("botao") and chave(t) not in detalhes]
    if not pendentes:
        return 0
    arq_dev = PASTA / "tips_device_id.txt"  # sempre o mesmo aparelho
    if not arq_dev.exists():
        arq_dev.write_text(str(uuid.uuid4()), encoding="utf-8")
    dev = arq_dev.read_text(encoding="utf-8").strip()
    cliente = await _conectar()
    abertas = 0
    try:
        for t in pendentes:
            u = urlparse(t["botao"])
            bot, app = u.path.strip("/").split("/")[:2]
            inicio = parse_qs(u.query)["startapp"][0]
            try:
                alvo = await cliente.get_input_entity(bot)
                r = await cliente(functions.messages.RequestAppWebViewRequest(
                    peer=alvo, app=types.InputBotAppShortName(bot_id=utils.get_input_user(alvo), short_name=app),
                    platform="tdesktop", write_allowed=True, start_param=inicio))
                web = urlparse(r.url)
                init = (parse_qs(web.fragment).get("tgWebAppData") or parse_qs(web.query).get("tgWebAppData"))[0]
                site = f"{web.scheme}://{web.netloc}"
                resp = requests.post(f"{site}/api/tip", timeout=20, json={
                    "initData": init, "deviceId": dev, "tgVersion": "8.0", "tgPlatform": "tdesktop",
                    "perf": f"h0b{random.randint(125, 195)}"}, headers={
                    "Origin": site, "Referer": site + "/", "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"})
                j = resp.json()
                if j.get("ok"):
                    detalhes[chave(t)] = _ler_html(j)
                    abertas += 1
            except Exception as e:
                detalhes[chave(t)] = {"erro": str(e)[:200]}
            __import__("seguro").gravar_json(DETALHES, detalhes, ensure_ascii=False, indent=1)
            await asyncio.sleep(pausa)
    finally:
        await cliente.disconnect()
    return abertas


def abrir_detalhes(tips):
    return asyncio.run(_abrir(tips))


async def _atualizar_reacoes(cliente, dados, dias=7):
    """Relê a sua reação nas tips recentes (ou em todas, com dias=None)."""
    from datetime import timedelta
    limite = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat() if dias else ""
    por_grupo = {}
    for t in dados["tips"]:
        if t["postada_em"] >= limite:
            por_grupo.setdefault(t["grupo_id"], []).append(t)
    for gid, tips in por_grupo.items():
        entidade = await cliente.get_entity(int(gid))
        por_id = {t["msg_id"]: t for t in tips}
        ids = list(por_id)
        for i in range(0, len(ids), 100):
            for msg in await cliente.get_messages(entidade, ids=ids[i:i + 100]):
                if msg is not None:
                    por_id[msg.id]["reacao"], por_id[msg.id]["emoji"] = minha_reacao(msg)


async def _buscar(login=False, limite_inicial=3000, reacoes_dias=7):
    import logging
    from telethon import TelegramClient
    logging.getLogger("telethon").setLevel(logging.WARNING)  # sem poluir o log a cada 15 min
    api_id, api_hash = os.getenv("TG_API_ID", "").strip(), os.getenv("TG_API_HASH", "").strip()
    if not api_id or not api_hash:
        raise RuntimeError("falta TG_API_ID / TG_API_HASH no .env (pegue em my.telegram.org)")
    cliente = TelegramClient(str(SESSAO), int(api_id), api_hash)
    if login:
        await cliente.start()  # pede telefone e código na janela
    else:
        await cliente.connect()
        if not await cliente.is_user_authorized():
            raise RuntimeError("Telegram sem login: rode 'Entrar no Telegram (tips).bat' uma vez")
    try:
        grupos = [g.strip() for g in os.getenv("TIPS_GRUPOS", "").split(",") if g.strip()]
        if not grupos:
            achados = []
            async for d in cliente.iter_dialogs():
                # só os canais de tips (não os chats de comentários nem os bots postadores)
                if getattr(d.entity, "broadcast", False) and d.name.lower() in NOMES_GRUPOS:
                    achados.append((d.id, d.name))
            for gid, nome in achados:
                print(f"  encontrado: {nome}  ({gid})")
            grupos = [str(gid) for gid, _ in achados]
            set_key(str(ENV), "TIPS_GRUPOS", ",".join(grupos), quote_mode="never")
        dados = ler_tips()
        novas = 0
        for gid in grupos:
            entidade = await cliente.get_entity(int(gid))
            nome_grupo = getattr(entidade, "title", str(gid))
            ultimo = dados["ultimo_id"].get(gid, 0)
            async for msg in cliente.iter_messages(entidade, min_id=ultimo, limit=None if ultimo else limite_inicial):
                dados["ultimo_id"][gid] = max(dados["ultimo_id"].get(gid, 0), msg.id)
                tip = ler_tip(msg.message)
                if not tip:
                    continue
                tip.update({"grupo": nome_grupo, "grupo_id": gid, "msg_id": msg.id,
                            "postada_em": msg.date.astimezone(timezone.utc).isoformat(),
                            "botao": _link_abrir_tip(msg)})
                tip["reacao"], tip["emoji"] = minha_reacao(msg)
                dados["tips"].append(tip)
                novas += 1
        await _atualizar_reacoes(cliente, dados, dias=reacoes_dias)
        __import__("seguro").gravar_json(TIPS, dados, ensure_ascii=False, indent=1)
        return novas, len(dados["tips"])
    finally:
        await cliente.disconnect()


def buscar(login=False, reacoes_dias=7):
    return asyncio.run(_buscar(login, reacoes_dias=reacoes_dias))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    login = "--login" in sys.argv
    if login:
        print("Login no Telegram (só desta vez). Digite o telefone com DDI, ex.: +5511999999999")
    novas, total = buscar(login)
    print(f"\nTips novas: {novas} · total guardado: {total}")
    if login:
        print("\nPronto! Pode fechar esta janela.")
