"""
Vigia de escalação da NBA para o Victor (pedido do usuário, 20/11/2026): ele tem um sistema (sem API) que apita props
de valor na Polymarket, e a Polymarket NÃO devolve a aposta se o jogador não entra em quadra. O @CupulaTips_Bot:
  1. responde no privado do Victor: ele encaminha o print/texto do alerta -> status do jogador (canais de lesão + ESPN)
     e a odd de agora na Polymarket (livro de ofertas);
  2. avisa sozinho quando o status de um jogador que joga HOJE muda (FORA / liberado / titulares confirmados), com os
     props dos companheiros na Polymarket quando alguém fica FORA (oportunidade antes de a odd mexer).
Fontes: canais @NBAInjuries e @nba_injurynews (lidos pela conta, ~1 min; lesoes.py) e a lista de lesões da ESPN (1 min).
O bot NÃO aposta nada: só avisa. O Victor se liga mandando "/start <código>" ao @CupulaTips_Bot (código em
vigia_victor.json, campo "codigo").
"""
import difflib
import json
import logging
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

import cupula

log = logging.getLogger("cupula")
ARQ = cupula.PASTA / "vigia_victor.json"
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
H = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}
BRT = timezone(timedelta(hours=-3))
TIPOS = {"points": "Pontos", "rebounds": "Rebotes", "assists": "Assistências", "threes": "Cestas de 3",
         "steals": "Roubos", "blocks": "Tocos"}
PALAVRAS_TIPO = [(r"cestas? de 3|3-?pointers?|threes?|triplos?", "threes"), (r"pontos|points", "points"),
                 (r"rebotes|rebounds", "rebounds"), (r"assist", "assists"), (r"roubos|steals", "steals"),
                 (r"tocos|blocks|bloqueios", "blocks")]
STATUS_PT = {"out": "🚫 FORA", "doubtful": "⚠️ DÚVIDA (improvável)", "questionable": "❓ DÚVIDA",
             "probable": "🟢 PROVÁVEL", "disponivel": "✅ LIBERADO", "titular": "✅ TITULAR CONFIRMADO"}
_trava = threading.Lock()
_cache = {}


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(d):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARQ)


def codigo():
    """Código que o Victor manda ao bot ("/start <código>") para ligar o privado dele."""
    with _trava:
        d = _ler()
        if not d.get("codigo"):
            d["codigo"] = secrets.token_hex(3)
            _gravar(d)
        return d["codigo"]


def chat_victor():
    return _ler().get("chat_id")


def _mandar(texto, responder_a=None):
    chat = chat_victor()
    if not chat:
        return None
    dados = {"chat_id": chat, "text": texto, "parse_mode": "HTML", "disable_web_page_preview": True}
    if responder_a:
        dados["reply_parameters"] = {"message_id": responder_a, "allow_sending_without_reply": True}
    try:
        enviada = cupula._api("sendMessage", **dados)
        log.info(f"Vigia: mensagem ao Victor enviada ({enviada.get('message_id')}, {len(texto)} letras)")
        # 21/11: o usuário recebe os MESMOS avisos, ao mesmo tempo, no privado dele com o bot
        try:
            if str(cupula._chat()) != str(chat):
                cupula._api("sendMessage", chat_id=cupula._chat(), text=texto, parse_mode="HTML",
                            disable_web_page_preview=True)
        except Exception as ex:
            log.error(f"Vigia: cópia ao usuário falhou ({ex})")
        return enviada
    except Exception as ex:
        log.error(f"Vigia: não consegui mandar ao Victor ({ex})")
        return None


def _get(url, params=None, validade=60):
    chave = (url, json.dumps(params, sort_keys=True))
    agora = time.time()
    if chave in _cache and agora - _cache[chave][0] < validade:
        return _cache[chave][1]
    r = requests.get(url, params=params, headers=H, timeout=20)
    r.raise_for_status()
    dado = r.json()
    _cache[chave] = (agora, dado)
    if len(_cache) > 500:
        for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
            _cache.pop(k, None)
    return dado


# ---------- jogos de hoje: ESPN (times, horário, elencos) + evento da Polymarket (props) ----------

def jogos_hoje():
    """[{times, inicio, slug, link, ids_espn, props: {jogador: [mercados]}}] dos jogos da NBA das próximas ~20 h."""
    import resultados as r
    agora = datetime.now(timezone.utc)
    jogos = []
    try:
        _get(f"{r.ESPN}/basketball/nba/scoreboard", {"dates": agora.strftime("%Y%m%d")}, validade=600)
        espn_ok = True
    except Exception:
        espn_ok = False
    if not espn_ok:   # 25/12: a ESPN dá 403 ao servidor -> jogos e elencos pelo 365scores (NBA = competição 103)
        for dia in {(agora - timedelta(hours=8)).astimezone(r.BRT).date(), (agora + timedelta(hours=8)).astimezone(r.BRT).date()}:
            for g in r._jogos365("basketball", datetime(dia.year, dia.month, dia.day)):
                if g.get("competitionId") != 103 or g.get("statusGroup") == 4:
                    continue
                inicio = datetime.fromisoformat(g["startTime"]).astimezone(timezone.utc)
                if not timedelta(hours=-4) < inicio - agora < timedelta(hours=20):
                    continue
                times = [g["awayCompetitor"]["name"], g["homeCompetitor"]["name"]]
                if any(j["times"] == times for j in jogos):
                    continue
                jogos.append({"times": times, "inicio": inicio, "evento": f"365:{g['id']}",
                              "ids_espn": [f"365:{g['awayCompetitor']['id']}", f"365:{g['homeCompetitor']['id']}"]})
    for dia in ({(agora - timedelta(hours=8)).strftime("%Y%m%d"), (agora + timedelta(hours=8)).strftime("%Y%m%d")} if espn_ok else ()):
        sb = _get(f"{r.ESPN}/basketball/nba/scoreboard", {"dates": dia}, validade=600)
        for e in sb.get("events") or []:
            comp = (e.get("competitions") or [{}])[0]
            inicio = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
            if (comp.get("status") or {}).get("type", {}).get("state") == "post":
                continue
            if not timedelta(hours=-4) < inicio - agora < timedelta(hours=20):
                continue
            cs = sorted(comp.get("competitors") or [], key=lambda c: c.get("homeAway") != "away")
            times = [c["team"]["displayName"] for c in cs]
            ids = [c["team"]["id"] for c in cs]
            if any(j["times"] == times for j in jogos):
                continue
            jogos.append({"times": times, "inicio": inicio, "ids_espn": ids, "evento": e["id"]})
    for j in jogos:
        j["link"] = _link_cache(j["times"], j["inicio"])
        j["slug"] = j["link"].rsplit("/", 1)[-1] if j["link"] else None
        j["props"] = _props(j["slug"]) if j["slug"] else {}
    return jogos


def _link_cache(times, inicio):
    chave = ("link", tuple(times), inicio.isoformat())
    if chave in _cache and time.time() - _cache[chave][0] < 3600 and _cache[chave][1]:
        return _cache[chave][1]
    try:
        link = cupula._link_polymarket(times, inicio)
    except Exception:
        link = None
    _cache[chave] = (time.time(), link)
    return link


def _props(slug):
    """{jogador: [{tipo, linha, sim, nao, pergunta}]} dos props do evento da Polymarket ("Jalen Smith: Points O/U 14.5")."""
    try:
        ev = _get(f"{GAMMA}/events", {"slug": slug}, validade=300)
    except Exception:
        return {}
    props = {}
    for m in (ev[0].get("markets") or []) if ev else []:
        tipo = m.get("sportsMarketType")
        q = m.get("question") or ""
        if tipo not in TIPOS or ":" not in q or m.get("closed"):
            continue
        try:
            sim, nao = json.loads(m.get("clobTokenIds") or "[]")
        except Exception:
            continue
        nome = q.split(":", 1)[0].strip()
        props.setdefault(nome, []).append({"tipo": tipo, "linha": m.get("line"), "sim": sim, "nao": nao, "pergunta": q})
    return props


def _elenco(time_id):
    import resultados as r
    if str(time_id).startswith("365:"):   # 25/12: elenco pelo 365scores (sem a comissão técnica)
        try:
            sq = (_get(f"{r.S365}/squads/?{r.P365}&competitors={str(time_id)[4:]}", None, validade=6 * 3600).get("squads") or [{}])[0]
        except Exception:
            return []
        return [a.get("name") for a in sq.get("athletes") or [] if a.get("name")
                and (a.get("position") or {}).get("name") not in ("Gestão", "Management")]
    try:
        d = _get(f"{r.ESPN}/basketball/nba/teams/{time_id}/roster", None, validade=6 * 3600)
    except Exception:
        return []
    return [a.get("displayName") for a in d.get("athletes") or [] if a.get("displayName")]


def odd_agora(token):
    """Odd de compra agora (1 / menor preço à venda no livro da Polymarket) e quanto há nesse preço (US$)."""
    try:
        livro = requests.get(f"{CLOB}/book", params={"token_id": token}, headers=H, timeout=15).json()
    except Exception:
        return None
    # (ordens de US$ 0,01 paradas em todas as linhas do mesmo jogador — 20/11 Jalen Smith 9.5 a 29.5 — não são o preço real)
    asks = [(float(a["price"]), float(a["size"])) for a in livro.get("asks") or [] if float(a["price"]) >= 0.02]
    if not asks:
        return None
    preco, qtd = min(asks)
    if not 0 < preco < 1:
        return None
    return round(1 / preco, 2), round(preco * qtd)


# ---------- status de um jogador ----------

def status(nome, times):
    """[(fonte, status, quando, detalhe)] do jogador: canais (notícia/relatório/escalação) e ESPN."""
    import lesoes
    import resultados as r
    saida = []
    try:
        c = lesoes.status_canal(r._mesmo_nome, nome, times)
        if c:
            quando = datetime.fromisoformat(c[2]).astimezone(BRT).strftime("%d/%m %H:%M")
            arroba = next((k for k, v in lesoes.CANAIS.items() if v == c[3]), None)
            saida.append((f"Telegram @{arroba}" if arroba else f"Telegram ({c[3] or 'canal'})", c[1], quando, ""))
    except Exception:
        pass
    try:
        e = r._lesao(nome, times, "basketball")
        if e:
            saida.append(("site da ESPN (lista de lesões)", e[1], e[2], e[3]))
    except Exception:
        pass
    return saida


def _texto_status(nome, jogo):
    st = status(nome, jogo["times"])
    hora = jogo["inicio"].astimezone(BRT).strftime("%d/%m %H:%M")
    linhas = [f"🏀 <b>{nome}</b> · {jogo['times'][0]} x {jogo['times'][1]} ({hora})"]
    if not st:
        linhas.append("Sem notícia de lesão (canais e ESPN): deve jogar. Titulares saem ~30 min antes do jogo.")
    for fonte, s, quando, detalhe in st:
        s_pt = STATUS_PT.get(s, s)
        linhas.append(f"• {s_pt} — 📡 {fonte} ({quando}){': ' + detalhe[:140] if detalhe else ''}")
    return "\n".join(linhas)


# ---------- privado do Victor: ele manda o alerta, o bot responde ----------

def _achar_jogadores(texto, jogos):
    import resultados as r
    t = r._norm(texto)
    achados = []
    for j in jogos:
        for nome in j["props"]:
            n = r._norm(nome)
            if n and (n in t or (len(n.split()) > 1 and n.split()[-1] in t.split() and n.split()[0] in t.split())):
                achados.append((nome, j))
            # o OCR troca letras com acento ("Sengün" -> "Sengiin"): 1º nome igual e sobrenome parecido
            elif len(n.split()) > 1 and n.split()[0] in t.split() and len(n.split()[-1]) >= 4 and any(
                    difflib.SequenceMatcher(None, n.split()[-1], w).ratio() >= 0.75 for w in t.split()):
                achados.append((nome, j))
    return achados[:6]


def _apostas_do_alerta(texto):
    """As apostas do print do sistema do Victor, uma por linha (20/11):
    "De'Andre Hunter · Mais de 3.5 | Rebotes Prop | Polymarket | Alperen Sengün · Mais de 9.5 | Rebotes Prop ...".
    -> [(trecho do nome, lado, linha, tipo)] na ordem do print."""
    t = " ".join((texto or "").replace("\n", " | ").split())
    saida = []
    blocos = list(re.finditer(r"(mais|menos|over|under|acima|abaixo)\s*(?:de)?\s*(\d+[.,]5)", t, re.I))
    for i, m in enumerate(blocos):
        antes = t[blocos[i - 1].end() if i else 0:m.start()]
        depois = t[m.end():blocos[i + 1].start() if i + 1 < len(blocos) else len(t)]
        # o nome: o que vem logo antes do "Mais de" (depois do último "|"/"Prop"/"Polymarket" do bloco anterior)
        nome = re.split(r"\||\bProp\b|Polymarket|\bPolymarket\b", antes)[-1]
        nome = re.sub(r"[·•\-–]\s*$", "", nome).strip(" ·•-–|")
        tipo = next((tp for padrao, tp in PALAVRAS_TIPO if re.search(padrao, depois[:40], re.I)), None)
        lado = "over" if m.group(1).lower() in ("mais", "over", "acima") else "under"
        saida.append((nome, lado, float(m.group(2).replace(",", ".")), tipo))
    return saida


def responder(texto, msg_id=None):
    """Alerta encaminhado pelo Victor (texto ou o OCR do print) -> status de cada jogador + odd de agora de cada aposta."""
    import resultados as r
    jogos = jogos_hoje()
    log.info(f"Vigia: {len(jogos)} jogos de hoje lidos")
    # (o OCR lê o print 2-3 vezes: a mesma aposta conta uma vez só)
    apostas = list(dict.fromkeys(_apostas_do_alerta(texto)))
    log.info(f"Vigia: {len(apostas)} apostas no alerta do Victor")
    por_jogador = {}  # nome da Polymarket -> (jogo, [apostas])
    for trecho, lado, linha, tipo in apostas:
        achado = _achar_jogadores(trecho, jogos)
        if len({n for n, _ in achado}) == 1:
            nome, jogo = achado[0]
            por_jogador.setdefault(nome, (jogo, []))[1].append((lado, linha, tipo))
    if not por_jogador:  # texto livre ("Jalen Smith mais de 14.5 pontos") ou nome que o OCR leu de outro jeito
        for nome, jogo in _achar_jogadores(texto, jogos):
            por_jogador.setdefault(nome, (jogo, []))
    if not por_jogador:
        _mandar("🤔 Não achei jogador da NBA de hoje com props na Polymarket nessa mensagem. Mande o nome (ex.: "
                "<i>Jalen Smith mais de 14.5 pontos</i>) ou o print do alerta.", msg_id)
        return
    _observar(por_jogador)
    partes = []
    for nome, (jogo, lista) in por_jogador.items():
        txt = _texto_status(nome, jogo)
        for lado, linha, tipo in dict.fromkeys(lista):
            rotulo = f"{TIPOS.get(tipo, '?')} {'Mais' if lado == 'over' else 'Menos'} de {linha:g}"
            alvo = next((p for p in jogo["props"][nome] if p["tipo"] == tipo and p["linha"] == linha), None) if tipo else None
            o = odd_agora(alvo["sim" if lado == "over" else "nao"]) if alvo else None
            txt += f"\n💲 {rotulo}: " + (f"<b>@{o[0]:.2f}</b> agora (até US$ {o[1]})" if o else "não achei o preço agora")
        if jogo.get("link"):
            txt += f"\n🔗 <a href=\"{jogo['link']}\">jogo na Polymarket</a>"
        partes.append(txt)
    partes.append("👀 Vou ficar de olho nesses jogadores: aviso aqui se for confirmado titular, liberado, dúvida ou fora.")
    _mandar("\n\n".join(partes), msg_id)


def _observar(por_jogador):
    """Jogadores dos prints do Victor (com as apostas) ficam observados até o jogo: notícia deles vem marcada 👀."""
    with _trava:
        d = _ler()
        obs = d.get("observados") or {}
        agora = datetime.now(timezone.utc)
        obs = {k: v for k, v in obs.items() if datetime.fromisoformat(v["inicio"]) > agora - timedelta(hours=4)}
        for nome, (jogo, lista) in por_jogador.items():
            o = obs.setdefault(nome, {"inicio": jogo["inicio"].isoformat(), "evento": jogo["evento"],
                                      "times": jogo["times"], "apostas": []})
            for ap in lista:
                if list(ap) not in o["apostas"]:
                    o["apostas"].append(list(ap))
        d["observados"] = obs
        _gravar(d)


def _observado(nome):
    import resultados as r
    agora = datetime.now(timezone.utc)
    for k, v in (_ler().get("observados") or {}).items():
        if r._mesmo_nome(k, nome) and datetime.fromisoformat(v["inicio"]) > agora - timedelta(hours=4):
            return k, v
    return None


def _odds_observado(nome_poly, obs, jogo):
    linhas = []
    for lado, linha, tipo in obs.get("apostas") or []:
        alvo = next((p for p in jogo["props"].get(nome_poly, []) if p["tipo"] == tipo and p["linha"] == linha), None)
        o = odd_agora(alvo["sim" if lado == "over" else "nao"]) if alvo else None
        rotulo = f"{TIPOS.get(tipo, '?')} {'Mais' if lado == 'over' else 'Menos'} de {linha:g}"
        linhas.append(f"💲 {rotulo}: " + (f"<b>@{o[0]:.2f}</b> agora" if o else "sem preço agora"))
    return linhas


def tratar_mensagem(m):
    """Mensagem no privado do @CupulaTips_Bot. Devolve True se era do Victor (ou o /start dele)."""
    chat = str((m.get("chat") or {}).get("id") or "")
    if (m.get("chat") or {}).get("type") != "private" or not chat:
        return False
    texto = (m.get("text") or m.get("caption") or "").strip()
    if (c := re.match(r"/start\s+(\S+)", texto)) and c.group(1) == codigo():
        with _trava:
            d = _ler()
            d["chat_id"] = chat
            d["nome"] = (m.get("from") or {}).get("first_name")
            _gravar(d)
        log.info(f"Vigia: Victor ligado (chat {chat})")
        _mandar("👋 Pronto! Vou te avisar aqui quando sair notícia de jogador da NBA de hoje (fora, liberado, titulares).\n"
                "Mande o print ou o texto de um alerta da Polymarket e eu respondo se o jogador vai jogar e a odd de agora.")
        return True
    if chat != str(chat_victor() or ""):
        return False
    msg_id = m.get("message_id")

    def rodar():
        try:
            t = texto
            log.info(f"Vigia: mensagem do Victor ({'print' if m.get('photo') else 'texto'})")
            if m.get("photo"):
                arq = _baixar_foto(m["photo"][-1]["file_id"], msg_id)
                t = f"{texto}\n{cupula.ler_print(arq) or ''}"
                log.info(f"Vigia: print do Victor lido ({len(t)} letras)")
            responder(t, msg_id)
        except Exception as ex:
            log.exception(f"Vigia: resposta ao Victor falhou ({ex})")
            _mandar("⚠️ Não consegui ler essa. Tente mandar o nome do jogador e o mercado em texto.", msg_id)
    threading.Thread(target=rodar, daemon=True).start()
    return True


def _baixar_foto(file_id, msg_id):
    info = cupula._api("getFile", file_id=file_id)
    url = f"https://api.telegram.org/file/bot{cupula._env('CUPULA_BOT_TOKEN') or cupula._env('TELEGRAM_BOT_TOKEN')}/{info['file_path']}"
    pasta = cupula.PASTA / "vigia_prints"
    pasta.mkdir(exist_ok=True)
    arq = pasta / f"{msg_id}.jpg"
    arq.write_bytes(requests.get(url, timeout=30).content)
    return arq


# ---------- avisos automáticos ----------

def _ja_avisado(chave):
    with _trava:
        d = _ler()
        feitos = d.get("avisados") or []
        if chave in feitos:
            return True
        d["avisados"] = (feitos + [chave])[-1500:]
        _gravar(d)
        return False


def _jogo_do(nome, jogos):
    import resultados as r
    for j in jogos:
        if any(r._mesmo_nome(nome, n) for n in j["props"]):
            return j
    for j in jogos:  # sem props ainda: pelo elenco da ESPN
        if any(r._mesmo_nome(nome, n) for tid in j["ids_espn"] for n in _elenco(tid)):
            return j
    return None


def _companheiros(nome, jogo):
    """Props dos companheiros de time na Polymarket: a linha de pontos mais equilibrada de cada um, com a odd de agora."""
    import resultados as r
    time_id = next((tid for tid in jogo["ids_espn"] if any(r._mesmo_nome(nome, n) for n in _elenco(tid))), None)
    if not time_id:
        return []
    elenco = _elenco(time_id)
    saida = []
    for jog, mercados in jogo["props"].items():
        if r._mesmo_nome(jog, nome) or not any(r._mesmo_nome(jog, n) for n in elenco):
            continue
        pontos = [p for p in mercados if p["tipo"] == "points"]
        melhor = None
        for p in sorted(pontos, key=lambda p: p["linha"] or 0):
            o = odd_agora(p["sim"])
            if o and 1.6 <= o[0] <= 2.6:
                melhor = (p["linha"], o[0])
                break
        saida.append((jog, melhor))
        if len(saida) >= 8:
            break
    return saida


def aviso_noticia(nome, st, quando, fonte, texto=""):
    """Notícia nova de um jogador (canal/ESPN): avisa o Victor se ele joga hoje."""
    if not chat_victor() or st not in ("out", "doubtful", "questionable", "disponivel", "probable"):
        return
    # 21/11 (pedido do usuário): SÓ jogadores dos prints do Victor — nada do resto do canal
    obs = _observado(nome)
    if not obs:
        return
    jogos = jogos_hoje()
    jogo = _jogo_do(nome, jogos)
    if not jogo:
        return
    if _ja_avisado(f"{jogo['evento']}:{nome}:{st}"):
        return
    hora = jogo["inicio"].astimezone(BRT).strftime("%H:%M")
    linhas = ["👀 <b>DO SEU ALERTA</b>\n" + f"{STATUS_PT.get(st, st)} · <b>{nome}</b>",
              f"{jogo['times'][0]} x {jogo['times'][1]} ({hora})", f"📡 Fonte: <b>{fonte}</b> às {quando}"]
    if texto:
        # só a linha desse jogador (a lista do dia do canal tem o time inteiro)
        sobre = nome.split()[-1].lower()
        trecho = next((l.strip() for l in texto.splitlines() if sobre in l.lower()), texto.strip().splitlines()[0])
        linhas.append(f"<i>{trecho[:200]}</i>")
    if obs:
        linhas += _odds_observado(obs[0], obs[1], jogo)
    if st in ("out", "doubtful"):
        comp = _companheiros(nome, jogo)
        if comp:
            linhas.append("Companheiros com props na Polymarket (pontos, odd agora):")
            linhas += [f"• {j}" + (f" — Mais de {m[0]:g} @{m[1]:.2f}" if m else "") for j, m in comp]
    if st in ("out", "doubtful") and jogo["props"].get(nome):
        linhas.append(f"⛔ Props do próprio {nome.split()[-1]} na Polymarket NÃO são devolvidos: não entre.")
    if jogo.get("link"):
        linhas.append(f"🔗 <a href=\"{jogo['link']}\">jogo na Polymarket</a>")
    _mandar("\n".join(linhas))
    log.info(f"Vigia: aviso ao Victor — {nome} {st}")


def aviso_escalacao(time_nome, nomes, quando, fonte=""):
    if not chat_victor():
        return
    jogos = jogos_hoje()
    jogo = next((j for j in jogos if any(time_nome.lower() in t.lower() for t in j["times"])), None)
    if not jogo:
        return
    import resultados as r
    # 21/11: só avisa se um jogador dos prints do Victor está entre os titulares (não a escalação de todo time)
    for k, v in (_ler().get("observados") or {}).items():
        if v.get("evento") == jogo["evento"] and any(r._mesmo_nome(k, n) for n in nomes) and \
                not _ja_avisado(f"{jogo['evento']}:{k}:titular"):
            _mandar("\n".join([f"👀 <b>DO SEU ALERTA</b>\n✅ TITULAR CONFIRMADO · <b>{k}</b>",
                               f"{jogo['times'][0]} x {jogo['times'][1]} ({jogo['inicio'].astimezone(BRT).strftime('%H:%M')})",
                               f"📡 Fonte: <b>{fonte}</b> às {quando}", f"<i>Titulares {time_nome}: {' · '.join(nomes)}</i>"]
                              + _odds_observado(k, v, jogo)
                              + ([f"🔗 <a href=\"{jogo['link']}\">jogo na Polymarket</a>"] if jogo.get("link") else [])))
            log.info(f"Vigia: aviso ao Victor — {k} titular")


def novas_do_canal(novos, data, texto, canal):
    """Chamado pelo leitor dos canais (cupula.py) com o que entrou de novo: [(nome, status)] ou [(time, 'titular')]."""
    import lesoes
    if datetime.now(timezone.utc) - datetime.fromisoformat(data) > timedelta(minutes=30):
        return  # mensagem antiga (releitura do canal depois de reiniciar): não é notícia
    quando = datetime.fromisoformat(data).astimezone(BRT).strftime("%H:%M")
    for nome, st in novos:
        try:
            if st == "titular":
                esc = lesoes.ler_escalacao(texto)
                if esc:
                    aviso_escalacao(esc[0], esc[1], quando, f"Telegram @{canal}")
            else:
                aviso_noticia(nome, st, quando, f"Telegram @{canal}", texto)
        except Exception as ex:
            log.error(f"Vigia: aviso de {nome} falhou ({ex})")


def vigiar_espn():
    """A cada 1 min: lista de lesões da ESPN; status que mudou de jogador que joga hoje -> aviso ao Victor."""
    import resultados as r
    anterior = None
    while True:
        try:
            if chat_victor():
                lista = r._lista_lesoes("basketball/nba", 60)   # 25/12: ESPN (403 no servidor) -> CBS Sports
                atual = {}
                for t in lista:
                    for i in t.get("injuries") or []:
                        nome = (i.get("athlete") or {}).get("displayName")
                        st = (i.get("status") or "").lower()
                        if nome and st:
                            atual[nome] = (st, i.get("shortComment") or "")
                if anterior is not None:
                    for nome, (st, com) in atual.items():
                        if anterior.get(nome, (None,))[0] != st:
                            norm = "out" if st == "out" else "doubtful" if st == "doubtful" else \
                                "questionable" if st in ("questionable", "day-to-day") else None
                            if norm:
                                aviso_noticia(nome, norm, datetime.now(BRT).strftime("%H:%M"), "site da ESPN (lista de lesões)", com)
                    for nome in set(anterior) - set(atual):  # saiu da lista: liberado
                        aviso_noticia(nome, "disponivel", datetime.now(BRT).strftime("%H:%M"), "site da ESPN (saiu da lista de lesões)")
                anterior = atual
        except Exception as ex:
            log.error(f"Vigia: ESPN falhou ({ex})")
        time.sleep(15)  # 20/11: era 60 s (a odd da Polymarket cai em 15-30 s depois da notícia)


def vigiar_odds():
    """A cada 5 s: odd das apostas dos jogadores observados (prints do Victor). Caiu 12%+ em até 1 min = provavelmente
    saiu notícia (às vezes antes de chegar nos canais) -> aviso ⚡ na hora."""
    historico = {}  # token -> [(hora, odd)]
    while True:
        try:
            obs = (_ler().get("observados") or {}) if chat_victor() else {}
            agora = datetime.now(timezone.utc)
            vivos = {k: v for k, v in obs.items()
                     if agora - timedelta(hours=1) < datetime.fromisoformat(v["inicio"]) + timedelta(minutes=5)
                     and datetime.fromisoformat(v["inicio"]) > agora}  # só antes do jogo começar
            if vivos:
                jogos = {j["evento"]: j for j in jogos_hoje()}
                for nome, v in vivos.items():
                    jogo = jogos.get(v.get("evento"))
                    if not jogo:
                        continue
                    for lado, linha, tipo in v.get("apostas") or []:
                        alvo = next((p for p in jogo["props"].get(nome, []) if p["tipo"] == tipo and p["linha"] == linha), None)
                        if not alvo:
                            continue
                        tok = alvo["sim" if lado == "over" else "nao"]
                        o = odd_agora(tok)
                        if not o:
                            continue
                        h = [x for x in historico.get(tok, []) if time.time() - x[0] < 60] + [(time.time(), o[0])]
                        historico[tok] = h
                        maior = max(x[1] for x in h)
                        if maior and (maior - o[0]) / maior >= 0.12:
                            rotulo = f"{TIPOS.get(tipo, '?')} {'Mais' if lado == 'over' else 'Menos'} de {linha:g}"
                            chave = f"odd:{tok}:{round(o[0], 1)}"
                            if not _ja_avisado(chave):
                                # Over caindo forte = o mercado passou a contar que ele JOGA (20/11 Hunter: a odd caiu às
                                # 23:00 e nenhum canal/ESPN tinha dito que ele foi liberado)
                                leitura = ("📈 O mercado passou a apostar que ele <b>JOGA</b> (provável liberação — notícia "
                                           "ainda não chegou nas nossas fontes)") if lado == "over" else \
                                    "📉 O mercado passou a apostar contra ele (pode estar fora ou com minutos limitados)"
                                _mandar(f"⚡ <b>ODD DESPENCOU — {nome}</b> (do seu alerta)\n💲 {rotulo}: @{maior:.2f} → "
                                        f"<b>@{o[0]:.2f}</b> em menos de 1 min\n{leitura}\n📡 Fonte: livro de ofertas da "
                                        f"Polymarket (movimento do mercado, sem notícia confirmada)"
                                        + (f"\n🔗 <a href=\"{jogo['link']}\">jogo na Polymarket</a>" if jogo.get("link") else ""))
                                historico[tok] = [(time.time(), o[0])]
                                log.info(f"Vigia: odd de {nome} {rotulo} caiu {maior} -> {o[0]}")
        except Exception as ex:
            log.error(f"Vigia: odds falharam ({ex})")
        time.sleep(5)
