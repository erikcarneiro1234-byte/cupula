"""
Bot Peixe Nômade -> Polymarket

Fica ouvindo o canal de tips. Quando chega uma tip nova:
  1. abre a tip do mesmo jeito que a mini app faz (initData + POST /api/tip);
  2. lê casa, jogo, seleção, odd, unidades, odd justa e link;
  3. acha o mercado certo na Polymarket (Gamma API);
  4. confere o livro de ofertas até a odd mínima;
  5. em MODO_TESTE só avisa o que faria; senão, aposta;
  6. manda o resumo nas suas "Mensagens salvas".

Uso:
  py bot.py              -> liga o bot e fica ouvindo
  py bot.py --tip t2374  -> processa só essa tip (sempre em modo teste) e sai
"""
import asyncio
import difflib
import html
import json
import logging
import math
import os
import random
import re
import sys
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from dotenv import load_dotenv
from telethon import TelegramClient, events, functions, types, utils

PASTA = Path(__file__).resolve().parent
load_dotenv(PASTA / ".env")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%d/%m %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(PASTA / "bot.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("bot")
logging.getLogger("telethon").setLevel(logging.WARNING)


# ------------------------------------------------------------------ config --

def cfg(nome, padrao=""):
    return os.getenv(nome, padrao).strip()


def cfg_bool(nome, padrao="false"):
    return cfg(nome, padrao).lower() in ("1", "true", "sim", "yes")


def cfg_float(nome, padrao):
    return float(cfg(nome, str(padrao)).replace(",", "."))


TG_API_ID = cfg("TG_API_ID")
TG_API_HASH = cfg("TG_API_HASH")
GRUPO_ID = cfg("GRUPO_ID")
BOT_USERNAME = cfg("BOT_USERNAME", "peixenomadepostadorbot")
BOT_APP_NAME = cfg("BOT_APP_NAME", "app")

SITE_URL = cfg("SITE_URL", "https://tipsnomade.peixeesperto.com.br").rstrip("/")
TG_PLATFORM = cfg("TG_PLATFORM", "tdesktop")
TG_VERSION = cfg("TG_VERSION", "8.0")
DEVICE_ORIGEM = cfg("DEVICE_ORIGEM")
PERF = cfg("PERF")

MODO_TESTE = cfg_bool("MODO_TESTE", "true")
VALOR_UNIDADE_USD = cfg_float("VALOR_UNIDADE_USD", 10)
STAKE_MAXIMA_USD = cfg_float("STAKE_MAXIMA_USD", 50)
MIN_APOSTA_USD = cfg_float("MIN_APOSTA_USD", 1)
LIMITE_ODD = cfg("LIMITE_ODD", "tip").lower()          # "tip" ou "justa"
ACEITAR_PARCIAL = cfg_bool("ACEITAR_PARCIAL", "true")
AVISAR_OUTRAS_CASAS = cfg_bool("AVISAR_OUTRAS_CASAS", "false")
APOSTAR_AO_VIVO = cfg_bool("APOSTAR_AO_VIVO", "false")

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/128.0 Safari/537.36")


class Pular(Exception):
    """Motivo pra não apostar. Vai pras Mensagens salvas."""


class Ignorar(Exception):
    """Tip que não interessa (outra casa). Só aparece no log."""


# ---------------------------------------------------------------- arquivos --

def device_id():
    """Sempre o mesmo deviceId: criado uma vez e guardado em device_id.txt."""
    fixo = cfg("DEVICE_ID")
    if fixo:
        return fixo
    arq = PASTA / "device_id.txt"
    if arq.exists():
        return arq.read_text(encoding="utf-8").strip()
    novo = str(uuid.uuid4())
    arq.write_text(novo, encoding="utf-8")
    log.info("Criei um deviceId novo e salvei em device_id.txt")
    return novo


ARQ_PROCESSADAS = PASTA / "tips_processadas.json"


def carregar_processadas():
    try:
        return set(json.loads(ARQ_PROCESSADAS.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return set()


def salvar_processadas(ids):
    __import__("seguro").gravar_json(ARQ_PROCESSADAS, sorted(ids))


# ------------------------------------------------------------------ textos --

def sem_acento(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def norm(s):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sem_acento(s)).split())


def parecido(a, b):
    """0 a 1: quanto dois nomes se parecem (México ~ Mexico = 1)."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.9
    return difflib.SequenceMatcher(None, a, b).ratio()


def numero(txt):
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", txt or "")
    return float(m.group().replace(",", ".")) if m else None


# --------------------------------------------------------- tip do Telegram --

RE_STARTAPP = re.compile(r"startapp=([A-Za-z0-9_-]+)")


def achar_tip_id(msg):
    """Procura o 'startapp=t2374' no botão, nos links ou no texto da mensagem."""
    textos = [msg.raw_text or ""]
    for linha in getattr(msg.reply_markup, "rows", None) or []:
        for botao in linha.buttons:
            if getattr(botao, "url", None):
                textos.append(botao.url)
    for ent in msg.entities or []:
        if isinstance(ent, types.MessageEntityTextUrl):
            textos.append(ent.url)
    for t in textos:
        m = RE_STARTAPP.search(t)
        if m:
            return m.group(1)
    return None


async def pegar_init_data(client, tip_id):
    """Pede ao Telegram a URL da mini app (como se você clicasse no botão)."""
    bot = await client.get_input_entity(BOT_USERNAME)
    resp = await client(functions.messages.RequestAppWebViewRequest(
        peer=bot,
        app=types.InputBotAppShortName(bot_id=utils.get_input_user(bot), short_name=BOT_APP_NAME),
        platform=TG_PLATFORM,
        write_allowed=True,
        start_param=tip_id,
    ))
    url = urlparse(resp.url)
    for parte in (url.fragment, url.query):
        dados = parse_qs(parte).get("tgWebAppData")
        if dados:
            return dados[0]
    raise RuntimeError("O Telegram não devolveu o initData")


def valor_config(txt):
    """Permite escrever número/JSON no .env (ex.: PERF=123)."""
    try:
        return json.loads(txt)
    except (json.JSONDecodeError, TypeError):
        return txt


def valor_perf():
    """A mini app manda "h0b" + o tempo de carregamento (ex.: h0b133, h0b187)."""
    if PERF.lower() == "auto":
        return f"h0b{random.randint(125, 195)}"
    return valor_config(PERF)


def buscar_tip_no_site(init_data, dev_id):
    # Se no DevTools os nomes dos campos forem outros, ajuste aqui.
    corpo = {
        "initData": init_data,
        "deviceId": dev_id,
        "deviceOrigem": valor_config(DEVICE_ORIGEM),
        "tgVersion": TG_VERSION,
        "tgPlatform": TG_PLATFORM,
        "perf": valor_perf(),
    }
    r = requests.post(f"{SITE_URL}/api/tip", json=corpo, timeout=20, headers={
        "Origin": SITE_URL,
        "Referer": SITE_URL + "/",
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    })
    if r.status_code != 200:
        raise RuntimeError(f"Site respondeu {r.status_code}: {r.text[:200]}")
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Site respondeu sem ok: {str(j)[:200]}")
    return j


async def baixar_tip(client, tip_id, dev_id):
    erro = None
    for tentativa in range(1, 4):
        try:
            init_data = await pegar_init_data(client, tip_id)
            return await asyncio.to_thread(buscar_tip_no_site, init_data, dev_id)
        except Exception as e:  # noqa: BLE001 - tenta de novo qualquer falha
            erro = e
            log.warning(f"Tentativa {tentativa} de abrir {tip_id} falhou: {e}")
            await asyncio.sleep(3)
    raise erro


EMOJIS = {"🏠": "casa", "🆚": "jogo", "📌": "selecao", "🏷": "odd", "💰": "unidades"}


def ler_tip(j):
    bruto = j.get("html") or ""
    texto = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", bruto, flags=re.I)))
    tip = {}
    for linha in texto.splitlines():
        linha = linha.strip()
        for emoji, chave in EMOJIS.items():
            if linha.startswith(emoji) and chave not in tip:
                tip[chave] = linha[len(emoji):].lstrip("️").strip()
    link = re.search(r"https?://(?:www\.)?polymarket\.com/[^\s<>\"']+", texto + "\n" + html.unescape(bruto))
    tip["link"] = link.group() if link else None
    tip["odd"] = numero(tip.get("odd"))
    tip["unidades"] = numero(tip.get("unidades"))
    justa = j.get("justa")
    if justa is None:
        m = re.search(r"odd justa:?\s*([\d.,]+)", texto, re.I)
        justa = numero(m.group(1)) if m else None
    tip["justa"] = float(justa) if justa else None
    return tip


# ---------------------------------------------------------- entender aposta --

def times_do_jogo(jogo):
    partes = re.split(r"\s+(?:x|vs\.?|v)\s+", jogo or "", flags=re.I)
    return (partes[0].strip(), partes[1].strip()) if len(partes) == 2 else (None, None)


def adversario(time, time_a, time_b):
    if not time_a or not time_b:
        raise Pular("Não consegui ler os dois times do jogo")
    return time_b if parecido(time, time_a) >= parecido(time, time_b) else time_a


def interpretar_selecao(sel):
    if " - " in sel:
        parte, tipo = sel.rsplit(" - ", 1)
    else:
        parte, tipo = sel, ""
    parte = parte.strip()
    p, t = sem_acento(parte), sem_acento(tipo)
    tudo = f"{p} {t}"

    if re.search(r"\b(escanteios?|cantos?|cart[oa]o|cartoes|corners?|cards?|(1|2|primeiro|segundo)\s*(o\s*)?tempo|1t|2t|ht)\b", tudo):
        raise Pular("Mercado de escanteios/cartões/tempo não é suportado")
    if re.search(r"\b(dupla|double|ou|or|anula|dnb)\b", tudo):
        raise Pular("Dupla chance / empate anula não existem na Polymarket")

    if re.search(r"\b(ambas|btts|both teams)\b", tudo):
        return {"tipo": "ambas", "sim": not re.search(r"\b(nao|no)\b", tudo)}

    m = re.search(r"\b(over|under|mais de|menos de|acima de|abaixo de|acima|abaixo)\s*(\d+(?:[.,]\d+)?)", p)
    if m:
        lado = "Over" if m.group(1) in ("over", "mais de", "acima de", "acima") else "Under"
        return {"tipo": "total", "lado": lado, "linha": float(m.group(2).replace(",", "."))}

    m = re.match(r"^(.*?)\s*\(?([+-]\d+(?:[.,]\d+)?)\)?$", parte)
    if m and m.group(1):
        return {"tipo": "handicap", "time": m.group(1).strip(), "linha": float(m.group(2).replace(",", "."))}

    if re.search(r"\b(empate|draw)\b", p):
        return {"tipo": "empate"}
    if not tipo or re.search(r"resultado|vencedor|moneyline|1x2|match odds|\bml\b", t):
        return {"tipo": "vitoria", "time": parte}

    raise Pular(f'Não sei ler a seleção "{sel}"')


# -------------------------------------------------------------- Polymarket --

def mercados_do_jogo(slug):
    """Mercados do evento principal + do '<slug>-more-markets'."""
    lista = []
    for s in (slug, f"{slug}-more-markets"):
        r = requests.get(f"{GAMMA}/events", params={"slug": s}, timeout=20)
        r.raise_for_status()
        for ev in r.json():
            for m in ev.get("markets") or []:
                if m.get("closed") or m.get("active") is False or m.get("acceptingOrders") is False:
                    continue
                try:
                    out, tok = m.get("outcomes"), m.get("clobTokenIds")
                    m["_outcomes"] = out if isinstance(out, list) else json.loads(out or "[]")
                    m["_tokens"] = tok if isinstance(tok, list) else json.loads(tok or "[]")
                except json.JSONDecodeError:
                    continue
                m["_evento"] = ev
                if len(m["_outcomes"]) == len(m["_tokens"]) >= 2:
                    lista.append(m)
    return lista


def jogo_inteiro(pergunta):
    return not re.search(r"\b(1h|2h|half|1st|2nd|first|second|corners?|cards?)\b", pergunta, re.I)


def indice_lado(mercado, nome):
    nota, i = max((parecido(o, nome), i) for i, o in enumerate(mercado["_outcomes"]))
    return i if nota >= 0.6 else None


def melhor_mercado(mercados, teste):
    """Devolve o mercado com maior nota em teste(m) (nota 0 = não serve)."""
    notas = [(teste(m), n) for n, m in enumerate(mercados)]
    notas = [x for x in notas if x[0] >= 0.6]
    return mercados[max(notas)[1]] if notas else None


def mercado_vitoria(mercados, time, lado):
    def teste(m):
        mm = re.search(r"will (.+?) win", m["question"], re.I)
        return parecido(mm.group(1), time) if mm and jogo_inteiro(m["question"]) else 0
    m = melhor_mercado(mercados, teste)
    if not m:
        raise Pular(f'Não achei o mercado "Will {time} win" na Polymarket')
    return m, indice_lado(m, lado)


def escolher_mercado(sel, mercados, time_a, time_b):
    tipo = sel["tipo"]

    if tipo == "vitoria":
        return mercado_vitoria(mercados, sel["time"], "Yes")

    if tipo == "empate":
        m = melhor_mercado(mercados, lambda m: 1 if "draw" in m["question"].lower() and jogo_inteiro(m["question"]) else 0)
        if not m:
            raise Pular("Não achei o mercado de empate na Polymarket")
        return m, indice_lado(m, "Yes")

    if tipo == "ambas":
        m = melhor_mercado(mercados, lambda m: 1 if "both teams to score" in m["question"].lower() and jogo_inteiro(m["question"]) else 0)
        if not m:
            raise Pular("Não achei o mercado Ambas Marcam na Polymarket")
        return m, indice_lado(m, "Yes" if sel["sim"] else "No")

    linha = sel["linha"]
    if not math.isclose(abs(linha) % 1, 0.5):
        raise Pular(f"Linha {linha:+g} não existe na Polymarket (lá só tem linhas .5)")

    if tipo == "total":
        def teste(m):
            # "Mexico vs. Peru: O/U 2.5" (não "...: Mexico O/U 2.5", que é gol de um time só)
            mm = re.search(r":\s*o/u\s*(\d+(?:\.\d+)?)", m["question"], re.I)
            return 1 if mm and math.isclose(float(mm.group(1)), linha) and jogo_inteiro(m["question"]) else 0
        m = melhor_mercado(mercados, teste)
        if not m:
            raise Pular(f"Não achei o mercado O/U {linha:g} na Polymarket")
        return m, indice_lado(m, sel["lado"])

    # handicap
    time = sel["time"]
    oponente = adversario(time, time_a, time_b)
    if linha == -0.5:
        return mercado_vitoria(mercados, time, "Yes")
    if linha == 0.5:
        return mercado_vitoria(mercados, oponente, "No")
    favorito, alvo = (time, -linha) if linha < 0 else (oponente, linha)

    def teste(m):
        mm = re.search(r"spread:\s*(.+?)\s*\(\s*[-+]?(\d+(?:\.\d+)?)\s*\)", m["question"], re.I)
        if mm and math.isclose(float(mm.group(2)), alvo) and jogo_inteiro(m["question"]):
            return parecido(mm.group(1), favorito)
        return 0
    m = melhor_mercado(mercados, teste)
    if not m:
        raise Pular(f"Não achei o mercado Spread: {favorito} (-{alvo:g}) na Polymarket")
    return m, indice_lado(m, time)


def jogo_ja_comecou(evento):
    if evento.get("live") or evento.get("ended"):
        return True
    inicio = evento.get("startTime")
    if not inicio:
        return False
    inicio = datetime.fromisoformat(inicio.replace("Z", "+00:00"))
    return inicio <= datetime.now(timezone.utc)


def livro_asks(token_id):
    r = requests.get(f"{CLOB}/book", params={"token_id": token_id}, timeout=20)
    r.raise_for_status()
    return sorted((float(a["price"]), float(a["size"])) for a in r.json().get("asks", []))


def simular_compra(asks, preco_max, valor_usd):
    """Quanto dá pra gastar (e quantas shares vêm) comprando até preco_max."""
    gasto = shares = 0.0
    for preco, tamanho in asks:
        if preco > preco_max + 1e-9 or gasto >= valor_usd:
            break
        compra = min(preco * tamanho, valor_usd - gasto)
        gasto += compra
        shares += compra / preco
    return gasto, shares


_clob = None


def clob():
    global _clob
    if _clob is None:
        from py_clob_client.client import ClobClient
        chave, funder = cfg("POLY_PRIVATE_KEY"), cfg("POLY_FUNDER")
        if not chave or not funder:
            raise RuntimeError("Falta POLY_PRIVATE_KEY ou POLY_FUNDER no .env")
        c = ClobClient(CLOB, key=chave, chain_id=137,
                       signature_type=int(cfg("POLY_SIGNATURE_TYPE", "1")), funder=funder)
        c.set_api_creds(c.create_or_derive_api_creds())
        _clob = c
    return _clob


def apostar_real(token, valor, preco_max, tick, neg_risk):
    from py_clob_client.clob_types import MarketOrderArgs, OrderType, PartialCreateOrderOptions
    from py_clob_client.order_builder.constants import BUY
    c = clob()
    ordem = c.create_market_order(
        MarketOrderArgs(token_id=token, amount=valor, side=BUY, price=preco_max),
        PartialCreateOrderOptions(tick_size=f"{tick:g}", neg_risk=bool(neg_risk)),
    )
    return c.post_order(ordem, OrderType.FOK)


# ---------------------------------------------------------------- decisão --

def decidir_e_apostar(tip_id, tip, teste):
    cab = (f"🆚 {tip.get('jogo', '?')}\n📌 {tip.get('selecao', '?')}\n"
           f"🏷 odd tip {tip.get('odd')} | justa {tip.get('justa')} | {tip.get('unidades')}u")
    try:
        if "polymarket" not in norm(tip.get("casa")):
            raise Ignorar(f"casa é {tip.get('casa')}")
        if not tip.get("link"):
            raise Pular("A tip não tem link da Polymarket")
        if not tip.get("odd") or not tip.get("unidades"):
            raise Pular("Não consegui ler a odd ou as unidades")

        time_a, time_b = times_do_jogo(tip.get("jogo"))
        sel = interpretar_selecao(tip.get("selecao") or "")
        slug = urlparse(tip["link"]).path.rstrip("/").split("/")[-1]
        mercados = mercados_do_jogo(slug)
        if not mercados:
            raise Pular(f"Não achei o evento {slug} na Polymarket (ou já fechou)")
        m, i = escolher_mercado(sel, mercados, time_a, time_b)
        if i is None:
            raise Pular(f'Achei "{m["question"]}", mas não o lado certo ({m["_outcomes"]})')

        if not APOSTAR_AO_VIVO and jogo_ja_comecou(m["_evento"]):
            placar = m["_evento"].get("score")
            raise Pular(f'O jogo já começou ou acabou{f" (placar {placar})" if placar else ""}')

        lado = m["_outcomes"][i]
        token = m["_tokens"][i]
        odd_limite = tip["justa"] if LIMITE_ODD == "justa" and tip.get("justa") else tip["odd"]
        tick = float(m.get("orderPriceMinTickSize") or 0.01)
        preco_max = round(math.floor((1 / odd_limite) / tick + 1e-9) * tick, 4)
        stake = min(tip["unidades"] * VALOR_UNIDADE_USD, STAKE_MAXIMA_USD)

        asks = livro_asks(token)
        if not asks:
            raise Pular(f'Ninguém vendendo "{lado}" em "{m["question"]}"')
        odd_poly = 1 / asks[0][0]
        gasto, shares = simular_compra(asks, preco_max, stake)
        gasto = math.floor(gasto * 100) / 100
        mercado_txt = f'🎯 {m["question"]} → {lado}'

        if gasto < MIN_APOSTA_USD:
            raise Pular(f"{mercado_txt}\nOdd na Poly {odd_poly:.2f} está abaixo do limite "
                        f"{odd_limite:g} ({LIMITE_ODD}). Até esse limite só tem US$ {gasto:.2f}.")
        if gasto < stake - 0.01 and not ACEITAR_PARCIAL:
            raise Pular(f"{mercado_txt}\nSó dá pra comprar US$ {gasto:.2f} de US$ {stake:.2f} até odd {odd_limite:g}")

        detalhes = (f"{mercado_txt}\n"
                    f"📈 melhor odd na Poly: {odd_poly:.2f} | limite: {odd_limite:g} ({LIMITE_ODD})\n"
                    f"💵 stake: US$ {stake:.2f} | dá pra comprar: US$ {gasto:.2f} "
                    f"(~{shares:.1f} shares, odd média {shares / gasto:.2f})\n"
                    f"🔗 {tip['link']}")

        if teste:
            return f"🧪 MODO TESTE — tip {tip_id}: eu apostaria\n\n{cab}\n{detalhes}"

        resp = apostar_real(token, gasto, preco_max, tick, m.get("negRisk"))
        if resp.get("success"):
            return f"✅ APOSTEI — tip {tip_id}\n\n{cab}\n{detalhes}\n🧾 ordem {resp.get('orderID')} ({resp.get('status')})"
        return f"❌ A Polymarket recusou a ordem — tip {tip_id}\n\n{cab}\n{detalhes}\nResposta: {resp}"

    except Pular as e:
        return f"⏭️ PULEI a tip {tip_id}\nMotivo: {e}\n\n{cab}"


# ------------------------------------------------------------------- main --

async def main():
    faltando = [n for n in ("TG_API_ID", "TG_API_HASH", "GRUPO_ID") if not cfg(n)]
    if faltando:
        log.error(f"Preencha no arquivo .env: {', '.join(faltando)}")
        return

    client = TelegramClient(str(PASTA / "sessao_peixe"), int(TG_API_ID), TG_API_HASH)
    await client.start()
    dev_id = device_id()
    processadas = carregar_processadas()
    trava = asyncio.Lock()

    async def cuidar(tip_id, teste, forcar=False):
        async with trava:
            if tip_id in processadas and not forcar:
                return
            log.info(f"Tip nova: {tip_id}")
            try:
                dados = await baixar_tip(client, tip_id, dev_id)
                tip = ler_tip(dados)
                log.info(f"Lida: {tip}")
                texto = await asyncio.to_thread(decidir_e_apostar, tip_id, tip, teste)
            except Ignorar as e:
                log.info(f"Ignorei {tip_id}: {e}")
                texto = f"🙈 Ignorei a tip {tip_id}: {e}" if AVISAR_OUTRAS_CASAS else None
            except Exception as e:  # noqa: BLE001 - qualquer erro vira aviso
                log.exception(f"Erro na tip {tip_id}")
                texto = f"⚠️ Erro na tip {tip_id}: {e}\n(pra tentar de novo: py bot.py --tip {tip_id})"
            processadas.add(tip_id)
            salvar_processadas(processadas)
            if texto:
                log.info(texto)
                await client.send_message("me", texto, link_preview=False)

    if len(sys.argv) >= 3 and sys.argv[1] == "--tip":
        await cuidar(sys.argv[2], teste=True, forcar=True)
        await client.disconnect()
        return

    grupo = int(GRUPO_ID) if GRUPO_ID.lstrip("-").isdigit() else GRUPO_ID

    @client.on(events.NewMessage(chats=grupo))
    @client.on(events.MessageEdited(chats=grupo))
    async def ao_receber(evento):
        tip_id = achar_tip_id(evento.message)
        if tip_id:
            await cuidar(tip_id, MODO_TESTE)

    modo = "🧪 MODO TESTE (não aposta)" if MODO_TESTE else "💸 MODO REAL (aposta de verdade)"
    log.info(f"Bot ligado — {modo}. Deixe esta janela aberta.")
    await client.send_message("me", f"🤖 Bot ligado — {modo}\n1u = US$ {VALOR_UNIDADE_USD:g} | limite de odd: {LIMITE_ODD}")
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Bot desligado.")
