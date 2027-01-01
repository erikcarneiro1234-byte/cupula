"""
Peixe Esperto x Ivibet (08/12, pedido do dono): post da STAKE nos canais do Peixe (Girino e Águas Profundas) que a Ivibet
paga IGUAL ou MAIS vira aviso no chat do dono com o Cúpula Track (o AUTOMAÇÃO tem informação demais). 28/12: e vira aposta
do robô na Ivibet (pedido do dono; fila_chasing -> /opt/robo/chasing_ponte.py).

Formato do post (sem os emojis): "Stake.com / A x B / Futebol / <seleção> - <mercado> / 1.51 / Limite ... ".
"""
import html
import json
import re
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ivibet

CANAIS = {-1003939908146: "Peixe Girino", -1002455542600: "Peixe Águas"}
# 09/12 (dono): no Caçador o mercado fica atrás do botão ABRIR TIP; o bot abre o mini-app pela conta do dono (como um
# clique dele, igual ao leitor_tips.abrir_detalhes) só nas tips da Stake e checa o texto da tip do mesmo jeito.
CACADOR = {-1003680547854: "Caçador Futebol", -1003859161625: "Caçador American Dream"}
_DEVICE = Path(__file__).with_name("tips_device_id.txt")  # o mesmo "aparelho" do leitor_tips do PC
DONO = "1358662817"  # o dono no Cúpula Track
ESPORTES = {"futebol": "soccer", "basquete": "basketball", "hoquei": "hockey", "hoquei no gelo": "hockey"}
_AVISADAS = Path(__file__).with_name("ivibet_peixe_avisadas.json")
_trava = threading.Lock()


def _n(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def _num(s):
    return float(str(s).replace(",", "."))


# mercado de prop (sem acento, sem espaço em volta do "+", sem "total de") -> estatística do ivibet.TOTAL/DEGRAU
STATS = {"pontos": "PTS", "rebotes": "REB", "ressaltos": "REB", "assistencias": "AST",
         "cestas de 3": "3PM", "cestas de 3 pontos": "3PM", "cestas de tres": "3PM", "tres convertidos": "3PM",
         "3 point fg": "3PM", "bolas de 3": "3PM", "arremessos de 3": "3PM",
         "roubos": "STL", "roubos de bola": "STL", "roubadas de bola": "STL", "tocos": "BLK", "bloqueios": "BLK",
         "pontos+rebotes+assistencias": "PRA", "pontos+rebotes": "PR", "pontos+ressaltos": "PR",
         "pontos+assistencias": "PA", "rebotes+assistencias": "RA", "assistencias+rebotes": "RA",
         "chutes": "SH", "finalizacoes": "SH", "desarmes": "TKL", "defesas": "SV", "saves": "SV", "gols": "G"}


def _stat(mercado, esporte):
    m = re.sub(r"\s*\+\s*", "+", re.sub(r"^total de ", "", _n(mercado)))
    if m in ("chutes a gol", "chutes ao gol", "chutes no gol", "finalizacoes no gol", "chutes no alvo"):
        return "SOG" if esporte == "hockey" else "SOT"
    if esporte == "hockey" and m in ("pontos", "gols"):  # NHL: "pontos" do jogador não está no mapa da Ivibet
        return "G" if m == "gols" else None
    return STATS.get(m)


def ler(texto):
    """Post do Peixe -> tip no formato do bot (só Stake; futebol, basquete e hóquei) ou None."""
    linhas = [re.sub(r"^[^\wÀ-ú(+-]+", "", l).strip() for l in (texto or "").splitlines()]
    linhas = [l for l in linhas if l]
    if len(linhas) < 5 or not re.match(r"stake", linhas[0], re.I):
        return None
    jogo = re.split(r"\s+x\s+", linhas[1], maxsplit=1)
    esporte = ESPORTES.get(_n(linhas[2]))
    odd = re.fullmatch(r"(\d{1,3}[.,]\d{1,3})", linhas[4])
    if len(jogo) != 2 or not esporte or not odd or " - " not in linhas[3]:
        return None
    times = [j.strip() for j in jogo]
    sel, mercado = linhas[3].rsplit(" - ", 1)
    sel, m = sel.strip(), _n(mercado)
    tip = {"times": times, "esporte": esporte, "odd": _num(odd.group(1)), "periodo": "ft", "casa": "Stake"}
    # "... - Handicap de gols - 1º tempo": o período vem como mais um pedaço
    if re.fullmatch(r"1. tempo|1o tempo|1a? metade", m):
        if " - " not in sel:
            return None
        sel, mercado = sel.rsplit(" - ", 1)
        sel, m, tip["periodo"] = sel.strip(), _n(mercado), "1t"
    m = re.sub(r"\s*\(c/ prorrog\.?\)", "", m).strip()
    time_de = lambda s: next((t for t in times if _n(t) == _n(s)), None)
    # 09/12 props de jogador (Caçador American Dream): "J. Murray mais de 10.5 - Rebotes+Assistências"
    prop = re.fullmatch(r"(.+?)\s+(mais de|acima de|over|menos de|abaixo de|under)\s+(\d+(?:[.,]\d+)?)", sel, re.I)
    stat = _stat(m, esporte)
    if prop and stat and not time_de(prop.group(1)):
        lado = "over" if _n(prop.group(2)) in ("mais de", "acima de", "over") else "under"
        jog = prop.group(1).strip()
        return dict(tip, tipo="jogador", jogador=jog, candidatos=[jog], stat=stat, lado=lado, linha=_num(prop.group(3)))
    lado_linha = re.fullmatch(r"(mais|menos) de (\d+(?:[.,]\d+)?)", _n(sel))
    com_time = re.fullmatch(r"(.+?) (mais|menos) de (\d+(?:[.,]\d+)?)", sel, re.I)
    hcp = re.fullmatch(r"(.+?)\s*\(([+-]?\d+(?:[.,]\d+)?)\)", sel)
    if m in ("resultado final (1x2)", "resultado final"):
        if _n(sel) == "empate":
            return dict(tip, tipo="empate", tres_vias=True)
        return dict(tip, tipo="vencedor", time=time_de(sel), tres_vias=True) if time_de(sel) else None
    if m.startswith("vencedor (sem empate)") or m == "empate anula":
        if not time_de(sel):
            return None
        return dict(tip, tipo="dnb" if esporte == "soccer" else "vencedor", time=time_de(sel))
    if m == "chance dupla":
        partes = [p.strip() for p in re.split(r"\s+ou\s+", sel, flags=re.I)]
        if len(partes) == 2 and "empate" in [_n(p) for p in partes]:
            dono = time_de(next(p for p in partes if _n(p) != "empate"))
            return dict(tip, tipo="chance_dupla", time=dono, com_empate=True) if dono else None
        if len(partes) == 2 and all(time_de(p) for p in partes):
            return dict(tip, tipo="chance_dupla", time=None, com_empate=False)
        return None
    if m in ("handicap de gols", "handicap de pontos", "handicap") and hcp and time_de(hcp.group(1)):
        return dict(tip, tipo="handicap", time=time_de(hcp.group(1)), handicap=_num(hcp.group(2)))
    if m == "handicap de escanteios" and hcp and time_de(hcp.group(1)):
        return dict(tip, tipo="handicap_escanteios", time=time_de(hcp.group(1)), handicap=_num(hcp.group(2)))
    if m in ("1x2 de escanteios", "1x2 de cartoes"):
        tipo = "escanteios_1x2" if "escanteio" in m else "cartoes_1x2"
        if _n(sel) == "empate":
            return dict(tip, tipo=tipo, time=None, empate=True)
        return dict(tip, tipo=tipo, time=time_de(sel), empate=False) if time_de(sel) else None
    if lado_linha:
        lado, linha = ("over" if lado_linha.group(1) == "mais" else "under"), _num(lado_linha.group(2))
        if m in ("total de gols do jogo", "total de pontos do jogo", "total de gols", "total de pontos"):
            return dict(tip, tipo="total", lado=lado, linha=linha)
        if m in ("total de escanteios do jogo", "total de escanteios"):
            return dict(tip, tipo="escanteios", lado=lado, linha=linha)
        if m in ("total de cartoes do jogo", "total de cartoes"):
            return dict(tip, tipo="cartoes", lado=lado, linha=linha)
        return None
    if com_time and time_de(com_time.group(1)):
        lado, linha = ("over" if com_time.group(2).lower() == "mais" else "under"), _num(com_time.group(3))
        dono = time_de(com_time.group(1))
        if m in ("total de gols do time", "total de pontos do time"):
            return dict(tip, tipo="time_total", time=dono, lado=lado, linha=linha)
        if m == "total de escanteios do time":
            return dict(tip, tipo="escanteios", time=dono, lado=lado, linha=linha)
    return None


def _brl(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


UNIDADE = {"Peixe Girino": 10.0}  # R$ de 1u NO POST de cada canal: o Girino escreve com 1u = R$10, os outros R$100
UNIDADE_DONO = 50.0  # a do dono: R$50 desde 16/12/2026 (era R$100, 08/12 "MANTEM 100"): Girino R$10,80 = 1,08u = R$54


def _unidades(texto, nome):
    """Quanto a aposta vale na odd do post, em u (o 💰 em R$ dividido pela unidade do canal) ou None."""
    rs = re.search(r"\(R\$\s*([\d.]*\d,\d{2})\)", texto or "")
    if not rs:
        un = re.search(r"💰\s*(\d+(?:[.,]\d+)?)\s*u\b", texto or "")  # Caçador: "💰 2,75u" (u de R$100)
        return round(_num(un.group(1)), 2) if un else None
    return round(float(rs.group(1).replace(".", "").replace(",", ".")) / UNIDADE.get(nome, 100.0), 2)


def _assinatura(tip):
    """Mesma aposta em canais diferentes (Girino e Caçador postam a mesma tip da Stake): avisa uma vez só."""
    return "|".join(str(x) for x in (_n(" x ".join(tip["times"])), tip.get("tipo"), _n(tip.get("time") or ""),
                                       tip.get("lado"), tip.get("linha"), tip.get("handicap"), tip.get("periodo"),
                                       tip.get("empate"), tip.get("com_empate")))


async def abrir_tip(cliente, m, so_stake=True):
    """Post do Caçador -> texto da tip de dentro do ABRIR TIP (mini-app, pela conta do dono) ou None.
    Só abre tip da Stake (a 1ª linha do post é a casa)."""
    import asyncio
    import random
    from urllib.parse import parse_qs, urlparse

    import requests
    from telethon import functions, types, utils
    linhas = [re.sub(r"^[^\wÀ-ú]+", "", l).strip() for l in (m.message or "").splitlines()]
    linhas = [l for l in linhas if l and not _n(l).startswith("peixe")]
    # 23/12: abre também as tips da CocoBet, da MyStake (clone) e da BotaFicha ( o robô de apostas do servidor aposta nelas: coco_ponte.py em /opt/robo)
    # 24/12 (dono): "em casos que tem ALTS ... e a gente tiver automatizado essa casa alternativa, pode pegar a aposta naquela casa"
    alts = re.search(r"ALTS?:\s*([^\n]+)", m.message or "", re.I)
    # 26/12 (dono): + 1win, Bullsw e OddsTurbo (o robô de apostas vai apostar nela; parceria liberada pela casa)
    alt_nossa = bool(alts and re.search(r"coco\s*bet|my\s*stake|bota\s*ficha|1\s*win|bulls\s*w|odds\s*turbo|copa\s*win|wncopa|chute\s*da\s*sorte", alts.group(1), re.I))
    if not linhas or (so_stake and not alt_nossa and not re.match(r"stake|cocobet|my\s*stake|bota\s*ficha|1\s*win|bulls\s*w|odds\s*turbo|copa\s*win|wncopa|(?:br[\s-]*)?chute\s*da\s*sorte", linhas[0], re.I)) or "ADM" not in (m.message or ""):
        return None
    url = None
    for linha in getattr(m.reply_markup, "rows", None) or []:
        for b in linha.buttons:
            u = getattr(b, "url", None) or getattr(getattr(b, "type", None), "url", None)
            if u and "startapp=" in u:
                url = u
    if not url:
        return None
    u = urlparse(url)
    bot, app = u.path.strip("/").split("/")[:2]
    alvo = await cliente.get_input_entity(bot)
    r = await cliente(functions.messages.RequestAppWebViewRequest(
        peer=alvo, app=types.InputBotAppShortName(bot_id=utils.get_input_user(alvo), short_name=app),
        platform="tdesktop", write_allowed=True, start_param=parse_qs(u.query)["startapp"][0]))
    web = urlparse(r.url)
    init = (parse_qs(web.fragment).get("tgWebAppData") or parse_qs(web.query).get("tgWebAppData"))[0]
    site = f"{web.scheme}://{web.netloc}"
    dev = _DEVICE.read_text(encoding="utf-8").strip()

    def post():
        return requests.post(f"{site}/api/tip", timeout=20, json={
            "initData": init, "deviceId": dev, "tgVersion": "8.0", "tgPlatform": "tdesktop",
            "perf": f"h0b{random.randint(125, 195)}"}, headers={
            "Origin": site, "Referer": site + "/", "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/128.0 Safari/537.36"}).json()
    j = await asyncio.get_running_loop().run_in_executor(None, post)
    if not j.get("ok"):
        return None
    h = j.get("html") or ""
    # 23/12: o link da casa (com o bilhete montado, ?peixe=...) fica no href do botão: guarda o endereço junto do texto
    bruto = h
    h = re.sub(r"""<a\b[^>]*?href=["']([^"']+)["'][^>]*>(.*?)</a>""", lambda m: f"{m.group(2)}\n{m.group(1)}\n", h, flags=re.I | re.S)
    txt = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", h, flags=re.I)))
    # 24/12 (dono): o link da CASA ALTERNATIVA fica num botão (data-*), não num <a> -> guarda todos os links do HTML
    extras = []
    for u in re.findall(r"""https?://[^\s"'<>]+""", html.unescape(bruto)):
        if u not in txt and u not in extras and not re.search(r"\.(png|jpe?g|webp|svg|css|js|woff2?)(\?|$)", u, re.I):
            extras.append(u)
    # 24/12: as CASAS ALTERNATIVAS vêm em j["alts"] = [{nome, odd, stake, url}] (o robô pega na que tiver automatizada)
    for a in j.get("alts") or []:
        if a.get("url") and a["url"] not in txt:
            extras.append(f"🔁 ALT {a.get('nome')} @{a.get('odd')} · {a.get('stake')}u\n{a['url']}")
    return txt + ("\n" + "\n".join(extras) + "\n" if extras else "")


def _valor(u, odd_stake):
    """Linha do aviso: só o valor na odd do post (sem estimativa para a odd da Ivibet: pedido do dono, 08/12)."""
    if u is None:
        return ""
    us = f"{u:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"💰 Vale <b>{us}u</b> ({_brl(u * UNIDADE_DONO)}) @{odd_stake:g}\n"


def _link_post(canal, msg_id):
    """09/12 (dono): botão "📌 Ver a tip" que abre o post original no canal (Girino, Águas, Caçador)."""
    c = str(canal)
    return f"https://t.me/c/{c[4:] if c.startswith('-100') else c.lstrip('-')}/{msg_id}"


_POSTS = Path(__file__).with_name("peixe_posts.json")
_GENERICAS = {"club", "clube", "united", "city", "sporting", "athletic", "atletico", "deportivo", "real", "women", "feminino",
              "basket", "basketball", "volley", "volleyball", "hockey", "esporte", "sport", "sports", "town", "rovers"}


def com_link(m):
    """31/12 (Chute da Sorte: tip sem o link): texto do post com o endereço da casa no lugar do "ABRIR APOSTA" (link escondido). Só os da Chute
    da Sorte; sem link escondido dela = o texto como era. (as posições do Telegram contam em UTF-16)"""
    txt = m.message or ""
    try:
        b = txt.encode("utf-16-le")
        for e in sorted(getattr(m, "entities", None) or [], key=lambda e: -e.offset):
            u = str(getattr(e, "url", None) or "")
            if re.match(r"https?://(?:www\.)?br-chutedasorte\.\w+/matches/", u):
                b = b[:e.offset * 2] + u.encode("utf-16-le") + b[(e.offset + e.length) * 2:]
        return b.decode("utf-16-le")
    except Exception:
        return txt


def guardar_post(canal, msg_id, texto, data=None, ref=None):
    """09/12 (dono: "abrir a tip" em TODAS as apostas): guarda os posts do Peixe/Caçador (4 dias) para ligar a aposta de
    print ao post de onde ela veio. No Caçador guarda também o texto de dentro do ABRIR TIP, quando o bot abre."""
    if not texto:
        return
    with _trava:
        try:
            ps = json.loads(_POSTS.read_text(encoding="utf-8"))
        except Exception:
            ps = {}
        k = f"{canal}:{msg_id}"
        velho = (ps.get(k) or {}).get("texto") or ""
        ref = ref or (ps.get(k) or {}).get("ref")   # 24/12: o ABRIR TIP regravava o post e apagava a tip original do APORTE
        ps[k] = {"canal": canal, "id": msg_id, "data": (data or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
                 "texto": velho if texto in velho else (velho + "\n" + texto).strip()}
        # 23/12: era "texto if texto in velho" -> ao reler o canal (cada reinício) o post curto apagava o ABRIR TIP
        # 23/12 (dono): APORTE só completa a tip original ("conforme aposta marcada neste post") -> guarda qual é
        if ref:
            ps[k]["ref"] = ref
        lim = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()
        ps = {k: v for k, v in ps.items() if v["data"] >= lim}
        tmp = _POSTS.with_suffix(".tmp")  # troca de uma vez: quem lê nunca pega o arquivo pela metade
        tmp.write_text(json.dumps(ps, ensure_ascii=False), encoding="utf-8")
        tmp.replace(_POSTS)


def _fichas(time_):
    return {w for w in re.findall(r"[a-z0-9]{4,}", _n(time_)) if w not in _GENERICAS}


def dois_times(jogo):
    """"A x B", "A - B", "A / B"; múltipla ("A x B / C x D") -> o 1º jogo."""
    j = jogo or ""
    if re.search(r"\s+x\s+", j):
        return re.split(r"\s+x\s+", re.split(r"\s+/\s+", j)[0], maxsplit=1)
    for sep in (r"\s+-\s+", r"\s+/\s+"):
        p = re.split(sep, j)
        if len(p) >= 2:
            return p[:2]
    return [j]


def achar_post(jogo, criada, tipster=""):
    """Aposta de print -> link do post do Peixe/Caçador do mesmo jogo (o mais recente até a hora da aposta) ou None."""
    times = dois_times(jogo)
    if len(times) != 2:
        return None
    fa, fb = _fichas(times[0]), _fichas(times[1])
    if not fa or not fb:
        return None
    try:
        ps = json.loads(_POSTS.read_text(encoding="utf-8"))
        quando = datetime.fromisoformat(criada)
        quando = quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)
    except Exception:
        return None
    t = _n(tipster)
    canais = list(CACADOR) if t.startswith("ca") else list(CANAIS) if "peixe" in t else list(CANAIS) + list(CACADOR)
    melhor = None
    for p in ps.values():
        if p["canal"] not in canais:
            continue
        d = datetime.fromisoformat(p["data"])
        if not (quando - timedelta(hours=24) <= d <= quando + timedelta(minutes=5)):
            continue
        txt = set(re.findall(r"[a-z0-9]{4,}", _n(p["texto"])))
        if fa & txt and fb & txt and (melhor is None or d > melhor[0]):
            melhor = (d, p)
    return _link_post(melhor[1]["canal"], melhor[1]["id"]) if melhor else None


def _teclado(url):
    return {"reply_markup": {"inline_keyboard": [[{"text": "📌 Ver a tip", "url": url}]]}} if url else {}


def fixar(msg, sim=True):
    """11/12 (dono: "fico perdido no meio dos bilhetes"): aviso da Ivibet fixado no topo do chat do Track enquanto vale."""
    import track as T
    try:
        if sim:
            T._api("pinChatMessage", chat_id=int(DONO), message_id=msg, disable_notification=True)
        else:
            T._api("unpinChatMessage", chat_id=int(DONO), message_id=msg)
        return True
    except Exception as ex:
        ivibet._log(f"Ivibet Track: {'fixar' if sim else 'desafixar'} {msg} falhou ({type(ex).__name__})")
        return False


def apagar(msg):
    import track as T
    try:
        T._api("deleteMessage", chat_id=int(DONO), message_id=msg)
    except Exception as ex:
        ivibet._log(f"Ivibet Track: apagar {msg} falhou ({type(ex).__name__})")


def _ler_avisadas():
    try:
        return json.loads(_AVISADAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def checar(canal, msg_id, texto, data=None):
    """Post novo num canal do Peixe: se for da Stake e a Ivibet pagar igual ou mais, avisa o dono no Cúpula Track."""
    nome = CANAIS.get(canal) or CACADOR.get(canal) or "Peixe"
    chave = f"{nome}:{msg_id}"
    tip = ler(texto)
    if not tip:
        if canal in CACADOR:
            ivibet._log(f"Ivibet {chave}: tip aberta, mercado não entendido")
        return
    if data and data < datetime.now(timezone.utc) - timedelta(minutes=30):
        return  # post antigo (reinício): não avisa
    with _trava:
        if chave in _ler_avisadas():
            return
    try:
        achado, motivo = ivibet.procurar(tip)
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: erro {type(ex).__name__}: {ex}")
        return
    if not achado:
        ivibet._log(f"Ivibet {chave}: {motivo}")
        return
    if achado["odd"] < tip["odd"] - 1e-9:
        ivibet._log(f"Ivibet {chave}: tem, mas paga menos (@{achado['odd']} x Stake @{tip['odd']})")
        _fila_menor(chave, nome, tip, achado, texto)
        return
    if achado["odd"] > tip["odd"] * ivibet.DIF_MAX:
        ivibet._log(f"Ivibet {chave}: diferença grande demais (@{achado['odd']} x Stake @{tip['odd']}): não aviso")
        return
    assin = _assinatura(tip)
    with _trava:
        av = _ler_avisadas()
        if chave in av:
            return
        recente = (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
        outro = next((k for k, v in av.items() if v.get("assin") == assin and v["quando"] >= recente), None)
        if outro:
            ivibet._log(f"Ivibet {chave}: mesma aposta já avisada ({outro})")
            return
        av[chave] = {"odd": achado["odd"], "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "assin": assin}
        limite = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
        av = {k: v for k, v in av.items() if v["quando"] >= limite}
        _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")
    import resultados
    import track as T
    maior = achado["odd"] > tip["odd"] + 1e-9
    ganho = f" (+{(achado['odd'] / tip['odd'] - 1) * 100:.1f}%)" if maior else ""
    texto_aviso = (f"{'📈 <b>Odd maior na Ivibet</b>' if maior else '🟰 <b>Mesma odd na Ivibet</b>'} · {html.escape(tipster_track(nome))}\n"
                   f"<b>{html.escape(resultados.descricao(tip))}</b>\n"
                   f"Ivibet <b>@{achado['odd']:g}</b> · Stake @{tip['odd']:g}{ganho}\n"
                   + _valor(_unidades(texto, nome), tip["odd"])
                   + (f"📋 Na Ivibet: <b>{html.escape(achado['mercado'])}</b>\n" if achado.get("mercado") else "")
                   + f"🔗 <a href=\"{html.escape(achado['link'])}\">{html.escape(achado['jogo'])}</a>\n"
                   + ("🤖 o robô vai pegar na Ivibet sozinho (o resultado chega no AUTOMAÇÃO) · 👍 só se pegar na mão"
                      if _ROBO else "👍 aqui = planilhar no Track"))
    if _ROBO:
        _fila_robo(chave, nome, tip, achado, _unidades(texto, nome))
    try:  # com som (o recibo do Track vai em silêncio; este não)
        botao = _link_post(canal, msg_id)
        msg = T._api("sendMessage", chat_id=int(DONO), text=texto_aviso, parse_mode="HTML",
                     link_preview_options={"is_disabled": True}, **_teclado(botao))
        ivibet._log(f"Ivibet {chave}: avisado no Track @{achado['odd']}")
        fixar(msg["message_id"])
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: aviso falhou ({ex})")
        return
    # 14/12 (dono): cópia também no grupo "Avisos de odd" (com o nome do canal grande); 👍 lá = 👍 aqui
    copia = None
    try:
        import cartao
        c = T._api("sendMessage", chat_id=cartao.AVISOS, parse_mode="HTML", link_preview_options={"is_disabled": True},
                   text=f"📣 <b>{html.escape(tipster_track(nome).upper())}</b>\n━━━━━━━━━━━━\n" + texto_aviso.replace("👍 aqui = planilhar no Track", "👍 = planilhar no Track"),
                   **_teclado(botao))
        copia = c["message_id"]
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: cópia no grupo de avisos falhou ({type(ex).__name__}: {ex})")
    # guarda o que precisa para o 👍 no aviso virar aposta no Track (curtir())
    with _trava:
        av = _ler_avisadas()
        if chave in av:
            av[chave].update(aviso=msg["message_id"], tip=tip, u=_unidades(texto, nome), canal=nome,
                             odd_ivi=achado["odd"], jogo=achado["jogo"], inicio=achado.get("inicio"),
                             texto=texto_aviso, botao=botao, aviso_grupo=copia)
            _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")


def tipster_track(nome):
    """28/12 (dono: "planilha como Peixe e Cac fut ... preciso que siga sempre esse padrão"): nome no Track e nos avisos."""
    n = str(nome or "")
    if n.startswith("Caçador Futebol") or n == "Caçador":
        return "Cac fut"
    if n.startswith("Caçador"):
        return n
    return "Peixe"


_ROBO = True   # 28/12 (dono: "quando chegar uma aposta na Stake tanto do peixe quanto no caçador, que tenha odd igual ou maior na
# Ivibet, voce aposta na ivibet"): o aviso também vira pedido para o robô (/opt/robo/chasing_ponte.py, mesma fila do Chasing).


FILA_MENOR = Path(__file__).with_name("fila_ivi_menor")


def justa_do_post(texto):
    m = re.search(r"Odd justa:\s*(\d+(?:[.,]\d+)?)", texto or "")
    return _num(m.group(1)) if m else None


def peixe_u(justa, odd):
    """30/12: a calculadora do Peixe = ¼ de Kelly na odd justa do post (confere com os posts: 1.85/1.769 = 1,34%;
    4.10/3.791 = 0,65%; 1.84/1.767 = 1,22%). -> u (% da banca) nessa odd, 0 = abaixo da justa."""
    if not justa or not odd or odd <= justa:
        return 0.0
    return round(25 * (odd / justa - 1) / (odd - 1), 2)


def _fila_menor(chave, nome, tip, achado, texto):
    """30/12 (dono: clientes "pegar uns tics abaixo" na Ivibet, valendo o que a calculadora do Peixe der nessa odd, desde que
    acima da justa): a Ivibet paga MENOS que a Stake, mas ainda acima da odd justa -> pedido só para o robô dos CLIENTES
    (/opt/cupula/fila_ivi_menor/; o robô do dono continua só com igual ou maior, na fila_chasing)."""
    try:
        justa = justa_do_post(texto)
        u = peixe_u(justa, achado["odd"] / 1.02) if justa else 0   # folga de 2% acima da justa, como o EV+
        if not u:
            ivibet._log(f"Ivibet {chave}: abaixo da justa ({justa}) também — nada para os clientes")
            return
        FILA_MENOR.mkdir(exist_ok=True)
        pedido = {"chave": chave, "tip": tip, "achado": achado, "u": peixe_u(justa, achado["odd"]), "justa": justa,
                  "origem": nome, "odd_min": round(justa * 1.02, 3), "menor": True,
                  "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        arq = FILA_MENOR / f"{int(datetime.now().timestamp() * 1000)}.json"
        arq.with_suffix(".tmp").write_text(json.dumps(pedido, ensure_ascii=False, default=str), encoding="utf-8")
        arq.with_suffix(".tmp").rename(arq)
        ivibet._log(f"Ivibet {chave}: menor que a Stake mas acima da justa (@{achado['odd']} x justa {justa}, {pedido['u']}u) -> clientes")
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: fila dos clientes falhou ({ex})")


def _fila_robo(chave, nome, tip, achado, u):
    try:
        if not u:
            ivibet._log(f"Ivibet {chave}: sem o valor da tip, não mandei para o robô")
            return
        pasta = Path(__file__).with_name("fila_chasing")
        pasta.mkdir(exist_ok=True)
        pedido = {"chave": chave, "tip": tip, "achado": achado, "brl": round(u * UNIDADE_DONO, 2), "u": u,
                  "tipster": tipster_track(nome), "origem": nome,
                  "odd_min": tip.get("odd"), "odd_min_bilhete": tip.get("odd"),
                  "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        arq = pasta / f"{int(datetime.now().timestamp() * 1000)}.json"
        arq.with_suffix(".tmp").write_text(json.dumps(pedido, ensure_ascii=False, default=str), encoding="utf-8")
        arq.with_suffix(".tmp").rename(arq)
        ivibet._log(f"Ivibet {chave}: mandei para o robô (R$ {u * UNIDADE_DONO:.2f})")
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: fila do robô falhou ({ex})")


def _marcar(chave, **campos):
    with _trava:
        av = _ler_avisadas()
        if chave in av:
            av[chave].update(campos)
            _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")


def curtir(x):
    """Reação do dono no chat do Track. 👍 num aviso Ivibet do Peixe -> aposta no Track dele (casa Ivibet, odd da Ivibet,
    stake = u do post x UNIDADE_DONO); tirar o 👍 -> exclui (se ainda pendente). True = era um aviso nosso."""
    import cartao
    if str((x.get("user") or {}).get("id")) != DONO or x["chat"]["id"] not in (int(DONO), cartao.AVISOS):
        return False
    campo = "aviso_grupo" if x["chat"]["id"] == cartao.AVISOS else "aviso"  # 14/12: 👍 na cópia do grupo de avisos
    with _trava:
        av = _ler_avisadas()
    chave, a = next(((k, v) for k, v in av.items() if v.get(campo) == x["message_id"]), (None, None))
    if not a or not a.get("tip"):
        return False
    import resultados
    import track as T
    antes = any(e.get("emoji") == "👍" for e in x.get("old_reaction") or [])
    agora = any(e.get("emoji") == "👍" for e in x.get("new_reaction") or [])
    with T._trava:
        d = T._ler()
        minha = next((i for i, b in d["apostas"].items() if b.get("peixe_ivibet") == chave and not b.get("excluida")), None)
        if agora and not antes and not minha:
            tip, odd = a["tip"], a["odd_ivi"]
            inicio = None
            if a.get("inicio"):
                inicio = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")).replace(tzinfo=timezone.utc) \
                    .astimezone(T.BRT).replace(tzinfo=None).isoformat(timespec="seconds")
            desc = resultados.descricao(tip)
            mercado, aposta = T.mercado_aposta(desc)
            b = {"usuario": DONO, "tip": None, "origem": "peixe", "peixe_ivibet": chave, "criada": T._agora(), "mao": [],
                 "unidade": UNIDADE_DONO, "jogo": " x ".join(tip["times"]), "mercado": mercado, "aposta": aposta,
                 "descricao": desc, "tipster": tipster_track(str(a.get("canal", ""))),
                 "casa": "Ivibet", "odd": odd,
                 "valor": round(a["u"] * UNIDADE_DONO, 2) if a.get("u") else None, "inicio": inicio,
                 "esporte": tip.get("esporte"), "status": "pendente",
                 "leitura": dict(tip, odd=odd, casa="Ivibet", status="aberta", inicio=inicio, tipster="peixe", msg_id=0,
                                 recebida=T._agora(), unidades=a.get("u") or 1)}
            d["seq"] += 1
            i = str(d["seq"])
            d["apostas"][i] = b
            T._gravar(d)
            T._recibo(d, i)
            T._gravar(d)
            ivibet._log(f"Ivibet {chave}: 👍 do dono -> aposta {i} no Track")
            fixar(a.get("aviso") or x["message_id"], False)  # 11/12: planilhou -> sai do topo
            _marcar(chave, curtida=True)
            # 09/12: liga ao jogo nas fontes (vinculo) -> aparece no ao vivo do painel, igual aos prints
            threading.Thread(target=__import__("track_print")._data_depois, args=(i,), daemon=True).start()
        elif antes and not agora and minha and d["apostas"][minha]["status"] == "pendente":
            d["apostas"][minha]["excluida"] = T._agora()
            T._recibo(d, minha)
            T._gravar(d)
            ivibet._log(f"Ivibet {chave}: 👍 tirado -> aposta {minha} excluída")
            _marcar(chave, curtida=False)
    return True
