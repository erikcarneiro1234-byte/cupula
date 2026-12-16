"""
Relatório do Método HT (pedido do usuário, 27/11/2026): quando terminam TODOS os jogos de um horário (ex.: 14:45, 17:00),
manda no privado do AUTOMAÇÃO uma imagem + um texto prontos para ele repassar no grupo do WhatsApp da Cúpula:
cada aposta do horário (bateu ou não), o dia e o acumulado desde a 1ª tripla (lucro em u e ROI).
Nada vai para o grupo do Telegram nem para o WhatsApp direto: quem repassa é o usuário.
"""
import io
from datetime import datetime, timedelta

import requests

import cupula
import privado
import resultados as r

DECIDIDA = set(privado.STATUS_FRAC)
ESPERA_MAX = timedelta(hours=6)  # jogo travado: depois de 6h do início manda assim mesmo (com ⏳)
FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTE_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _inicio(t):
    try:
        return datetime.fromisoformat((t.get("vinculo") or {}).get("inicio") or t["recebida"]).astimezone(r.BRT)
    except Exception:
        return None


def dupla_ht(t):
    """Vencedor do 1º tempo + primeiro a marcar, do MESMO jogo (27/11 Envios 21303 Nottingham): mesma proteção da tripla."""
    ps = t.get("pernas") or []
    return t.get("tipo") == "combo" and len(ps) == 2 and         sorted((str(p.get("tipo")), p.get("periodo") or "ft") for p in ps) == [("primeiro_gol", "ft"), ("vencedor", "1t")]         and len({tuple(p.get("times") or t.get("times") or ()) for p in ps}) == 1


def _triplas(duplas=False):
    """Triplas do Método HT (relatório). Com duplas=True, também as duplas (vigia de gol / link da Bingo em Casa)."""
    out = []
    for k, t in r._ler()["tips"].items():
        if t.get("status") == "descartada" or t.get("repetida_de") or not (r.tripla_ht(t) or (duplas and dupla_ht(t))):
            continue
        ini = _inicio(t)
        if ini:
            out.append((k, t, ini))
    return sorted(out, key=lambda x: (x[2], x[0]))


def _pl(t):
    if t.get("pl_u") is not None:
        return t["pl_u"]
    f = privado.STATUS_FRAC.get(t.get("status"), 0)
    u = t.get("unidades") or 0
    return u * (t.get("odd", 1) - 1) * f if f > 0 else u * f


def _conta(lista):
    dec = [t for _, t, _ in lista if t.get("status") in DECIDIDA]
    stake = sum(t.get("unidades") or 0 for t in dec if t["status"] != "devolvida")
    pl = sum(_pl(t) for t in dec)
    return {"n": len(dec), "g": sum(t["status"] in ("green", "meio_green") for t in dec), "pl": pl, "stake": stake,
            "roi": pl / stake * 100 if stake else 0}


def _num(v, casas=2):
    return f"{v:+,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _odd(x):
    return f"{x:.2f}".replace(".", ",") if x else "?"


def _u(x):
    return f"{x:g}".replace(".", ",") if x else "?"


def _time(t):
    return next((p.get("time") for p in t.get("pernas") or [] if p.get("tipo") == "vencedor"), "") or ""


def _jogo(t):
    return " x ".join(t.get("times") or [])


def montar(slot, agora=None):
    """slot = datetime do horário (BRT). Devolve (texto, dados) do relatório."""
    todas = _triplas()
    dele = [x for x in todas if x[2] == slot]
    dia = [x for x in todas if x[2].date() == slot.date() and x[2] <= slot]
    ate = [x for x in todas if x[2] <= slot]
    h, d, a = _conta(dele), _conta(dia), _conta(ate)
    linhas = []
    for _, t, _ in dele:
        st = t.get("status")
        ic = "✅" if st in ("green", "meio_green") else "❌" if st in ("red", "meio_red") else "↩️" if st == "devolvida" else "⏳"
        fim = f"{_num(_pl(t))}u" if st in DECIDIDA else "aguardando"
        linhas.append((ic, _time(t), _jogo(t), t.get("odd"), t.get("unidades"), fim, st))
    inicio = ate[0][2] if ate else slot
    txt = [f"📊 *MÉTODO HT · {slot:%H:%M}* ({slot:%d/%m})", ""]
    for ic, tm, jg, odd, u, fim, _ in linhas:
        txt.append(f"{ic} {tm} ({jg}) @{_odd(odd)} · {_u(u)}u → {fim}")
    txt += ["",
            f"🕐 *Horário:* {h['g']}/{h['n']} bateram · {_num(h['pl'])}u · ROI {_num(h['roi'], 1)}%",
            f"📅 *Dia {slot:%d/%m}:* {d['g']}/{d['n']} · {_num(d['pl'])}u · ROI {_num(d['roi'], 1)}%",
            f"🏆 *Desde {inicio:%d/%m}:* {a['g']}/{a['n']} ({a['g'] / a['n'] * 100 if a['n'] else 0:.0f}%) · "
            f"{_num(a['pl'])}u · ROI {_num(a['roi'], 1)}%"]
    return "\n".join(txt), {"slot": slot, "linhas": linhas, "h": h, "d": d, "a": a, "inicio": inicio}


def imagem(dados):
    from PIL import Image, ImageDraw, ImageFont
    f = lambda s, b=False: ImageFont.truetype(FONTE_B if b else FONTE, s)
    W, pad, lh = 1080, 56, 74
    n = len(dados["linhas"])
    H = 250 + n * lh + 40 + 3 * 150 + 90
    im = Image.new("RGB", (W, H), (15, 17, 21))
    g = ImageDraw.Draw(im)
    VERDE, VERM, CINZA, BRANCO, AMAR = (52, 199, 120), (235, 87, 87), (140, 146, 158), (236, 238, 242), (230, 180, 60)
    s = dados["slot"]
    g.text((pad, 60), "MÉTODO HT", font=f(58, True), fill=BRANCO)
    g.text((pad, 135), f"Jogos das {s:%H:%M} · {s:%d/%m/%Y}", font=f(32), fill=CINZA)
    y = 220
    g.line((pad, y, W - pad, y), fill=(40, 44, 52), width=2)
    y += 22
    for ic, tm, jg, odd, u, fim, st in dados["linhas"]:
        cor = VERDE if st in ("green", "meio_green") else VERM if st in ("red", "meio_red") else CINZA if st == "devolvida" else AMAR
        g.ellipse((pad, y + 14, pad + 26, y + 40), fill=cor)
        nome = tm if len(tm) <= 22 else tm[:21] + "…"
        g.text((pad + 46, y + 4), nome, font=f(32, True), fill=BRANCO)
        sub = jg if len(jg) <= 40 else jg[:39] + "…"
        g.text((pad + 46, y + 42), f"{sub} · @{_odd(odd)} · {_u(u)}u", font=f(22), fill=CINZA)
        g.text((W - pad, y + 6), fim, font=f(32, True), fill=cor, anchor="ra")
        y += lh
    y += 30
    blocos = [("HORÁRIO", dados["h"]), (f"DIA {s:%d/%m}", dados["d"]), (f"DESDE {dados['inicio']:%d/%m}", dados["a"])]
    for titulo, c in blocos:
        g.rounded_rectangle((pad, y, W - pad, y + 128), radius=22, fill=(24, 27, 33))
        g.text((pad + 30, y + 22), titulo, font=f(24, True), fill=CINZA)
        g.text((pad + 30, y + 60), f"{c['g']}/{c['n']} bateram", font=f(36, True), fill=BRANCO)
        cor = VERDE if c["pl"] >= 0 else VERM
        g.text((W - pad - 30, y + 20), f"{_num(c['pl'])}u", font=f(44, True), fill=cor, anchor="ra")
        g.text((W - pad - 30, y + 78), f"ROI {_num(c['roi'], 1)}%", font=f(26), fill=cor, anchor="ra")
        y += 150
    g.text((W // 2, H - 50), "Cúpula · Método HT em validação", font=f(22), fill=(90, 96, 108), anchor="mm")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _mandar(texto, png):
    tk, chat = privado._token(), cupula._env("TELEGRAM_CHAT_ID")
    resp = requests.post(f"https://api.telegram.org/bot{tk}/sendPhoto", data={"chat_id": chat}, timeout=60,
                         files={"photo": ("metodo_ht.png", png, "image/png")}).json()
    if not resp.get("ok"):
        raise RuntimeError(f"AUTOMAÇÃO foto: {resp.get('description')}")
    resp = requests.post(f"https://api.telegram.org/bot{tk}/sendMessage", timeout=25,  # texto puro: copiar e colar no WhatsApp
                         json={"chat_id": chat, "text": texto, "disable_web_page_preview": True}).json()
    if not resp.get("ok"):
        raise RuntimeError(f"AUTOMAÇÃO texto: {resp.get('description')}")


def pagina():
    """Página pública do método (27/11, para o grupo do WhatsApp): https://150-230-229-46.sslip.io/metodo-ht/ — o modelo
    (metodo_ht.html) + dados.json com todas as triplas e duplas. Só regrava o que mudou."""
    import json
    pasta = cupula.PASTA / "site" / "metodo-ht"
    pasta.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(r.BRT)
    aps = []
    for k, t, ini in _triplas(duplas=True):
        dec = t.get("status") in DECIDIDA
        aps.append({"data": ini.date().isoformat(), "dia": ini.strftime("%d/%m"), "hora": ini.strftime("%H:%M"),
                    "jogo": _jogo(t), "time": _time(t), "odd": float(t.get("odd") or 0), "u": float(t.get("unidades") or 0),
                    "st": t.get("status") if dec else "aberta", "pl": round(_pl(t), 4) if dec else None,
                    "tipo": "tripla" if r.tripla_ht(t) else "dupla"})
    dados = {"atualizado": agora.strftime("%d/%m %H:%M"), "hoje": agora.date().isoformat(),
             "desde": aps[0]["dia"] if aps else agora.strftime("%d/%m"), "apostas": aps}
    for nome, conteudo in (("index.html", (cupula.PASTA / "metodo_ht.html").read_text(encoding="utf-8")),
                           ("dados.json", json.dumps(dados, ensure_ascii=False))):
        arq = pasta / nome
        antigo = arq.read_text(encoding="utf-8") if arq.exists() else None
        if nome == "dados.json" and antigo:  # só a hora mudou: não regrava
            try:
                velho = json.loads(antigo)
                if velho.get("apostas") == aps and velho.get("hoje") == dados["hoje"]:
                    continue
            except ValueError:
                pass
        if antigo != conteudo:
            tmp = arq.with_suffix(".tmp")
            tmp.write_text(conteudo, encoding="utf-8")
            tmp.replace(arq)


def verificar(agora=None, enviar=True):
    """Chamado a cada ~1 min pelo cupula.py. Cada horário vai 1 vez, quando todas as triplas dele terminarem
    (se entrar tripla nova num horário já mandado, manda de novo). Na 1ª vez só marca o passado (sem mandar)."""
    if enviar:
        try:
            pagina()
        except Exception as ex:
            r.log.error(f"Método HT: página ({ex})")
    agora = agora or datetime.now(r.BRT)
    slots = {}
    for k, t, ini in _triplas():
        slots.setdefault(ini, []).append((k, t))
    with privado._trava:
        e = privado._ler()
        feitos = e.setdefault("ht_horarios", None)
        if feitos is None:
            e["ht_horarios"] = {s.isoformat(): sorted(k for k, _ in v) for s, v in slots.items()
                                if all(t.get("status") in DECIDIDA for _, t in v)}
            privado._gravar(e)
            return []
    mandados = []
    for s, v in sorted(slots.items()):
        if s < agora - timedelta(days=2) or s > agora:
            continue
        chaves = sorted(k for k, _ in v)
        if feitos.get(s.isoformat()) == chaves:
            continue
        if not all(t.get("status") in DECIDIDA for _, t in v) and agora < s + ESPERA_MAX:
            continue
        texto, dados = montar(s, agora)
        if enviar:
            _mandar(texto, imagem(dados))
            r.log.info(f"Método HT: relatório das {s:%d/%m %H:%M} mandado ({len(chaves)} triplas)")
        with privado._trava:
            e = privado._ler()
            e.setdefault("ht_horarios", {})[s.isoformat()] = chaves
            privado._gravar(e)
        mandados.append(s)
    return mandados


# ---------------------------------------------------------------------------------------------------------------------
# Vigia de gol (pedido do usuário, 27/11/2026): o time da tripla HT abriu o placar no 1º tempo (1 x 0) -> responde a tip
# no Envios Cúpula. Com a vantagem eles pegam "Over 1.5 gols no 1º tempo" a @2+ em outra casa (sure bet / duplo green).
# Só pelo 365scores (rápido, ~20 s). Um aviso por tip ("gol_ht_avisado").
# ---------------------------------------------------------------------------------------------------------------------
import html
import re
import threading
import time
from datetime import timezone

_preparando = None


def _primeiro_tempo(g):
    st = g.get("statusText") or ""
    if re.search(r"interv|2º|segundo|2nd|half.?time|fim|encerr", st, re.I):
        return False
    return bool(re.search(r"1º|primeiro|1st", st, re.I)) or (g.get("gameTime") or 0) <= 45


def _lado(t, g):
    time = _time(t)
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    return ("casa", casa, fora) if r._parecido(time, casa["name"]) >= r._parecido(time, fora["name"]) else ("fora", fora, casa)


def _jogo365(t):
    vid = (t.get("vinculo") or {}).get("365")
    if vid:
        try:
            return r._get(f"{r.S365}/game/?{r.P365}&gameId={vid}", None, validade=8)["game"]
        except Exception:
            pass
    return r._achar365(dict(t))


def texto_gol(t, g):
    _, nos, eles = _lado(t, g)
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    placar = f"{casa['name']} {casa.get('score', 0):g} x {fora.get('score', 0):g} {fora['name']}"
    minuto = g.get("gameTimeDisplay") or (f"{g['gameTime']:g}'" if g.get("gameTime") else "")
    return (f"⚽ <b>GOL DO {html.escape(_time(t).upper(), quote=False)}!</b> Saiu na frente no 1º tempo\n"
            f"{html.escape(placar, quote=False)}" + (f" · {html.escape(minuto, quote=False)}" if minuto else "") +
            "\n🎯 Hora de buscar o <b>Over 1.5 gols no 1º tempo</b> a @2.00+" + _link_bingo(t, g) + surebet(t))


_LINKS = {}  # (tipster, msg_id) -> link da Bingo em Casa, buscado assim que a tripla chega (~20 min antes do jogo)
_BUSCOU = {}  # (tipster, msg_id) -> última tentativa


def _chave_link(t):
    return (t.get("tipster"), str(t.get("msg_id")))


def _buscar_link(t, g=None):
    try:
        import bingo
        ini = (t.get("vinculo") or {}).get("inicio") or (g or {}).get("startTime")
        url = bingo.link(t.get("times"), ini)
        if not url and g:
            url = bingo.link([g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]], ini)
    except Exception as ex:
        r.log.error(f"Vigia HT: link da Bingo em Casa ({ex})")
        return None
    if url:
        _LINKS[_chave_link(t)] = url
    return url


def preparar_links(agora=None):
    """Triplas que vão começar (até 3 h antes) ou em andamento: já deixa o link da Bingo em Casa guardado (pedido do
    usuário, 27/11) — o aviso de gol sai na hora, sem esperar a busca. Sem achar: tenta de novo a cada 5 min."""
    agora = agora or datetime.now(timezone.utc)
    for k, t, ini in _triplas(duplas=True):
        c = _chave_link(t)
        if t.get("status") != "aberta" or c in _LINKS or not (ini - timedelta(hours=3) <= agora <= ini + timedelta(minutes=50)):
            continue
        if time.time() - _BUSCOU.get(c, 0) < 300:
            continue
        _BUSCOU[c] = time.time()
        if url := _buscar_link(t):
            r.log.info(f"Vigia HT: link da Bingo em Casa guardado para {k}")


def _link_bingo(t, g):
    """Link da partida na Bingo em Casa (27/11: clicar e apostar o Over na hora). Tenta com os nomes da tip e do 365."""
    url = _LINKS.get(_chave_link(t)) or _buscar_link(t, g)
    return (f'\n🔗 <a href="{html.escape(url)}"><b>Abrir o jogo na Bingo em Casa</b></a>' if url
            else "\n🔗 (jogo não encontrado na Bingo em Casa)") + \
        f'\n🔗 <a href="{AO_VIVO_99PLAY}"><b>99play: jogos ao vivo</b></a>' + \
        f'\n🔗 <a href="{AO_VIVO_STAKE}"><b>Stake: futebol ao vivo</b></a>' + \
        f'\n🔗 <a href="{AO_VIVO_1WIN}"><b>1win: ao vivo</b></a>'


# 99play (28/11): o fornecedor dela (Altenar) bloqueia o servidor (403) -> não dá para achar o nº de cada jogo; vai o link da
# página "ao vivo" (na hora do gol o jogo está lá). Link de um jogo: https://99play.io/sports#/sport/0/category/0/championship/0/event/<nº>
AO_VIVO_99PLAY = "https://99play.io/sports/ao-vivo"
# Stake (28/11, pedido do Victor): também bloqueia o servidor -> link da página de futebol ao vivo, como a 99play.
AO_VIVO_STAKE = "https://stake.com/pt/sports/live/soccer"
# 1win (29/11, pedido do Victor): link da aba ao vivo que ele usa (o link de cada jogo tem um nº interno da 1win).
AO_VIVO_1WIN = "https://1win.io/betting/live"


REAL_POR_U = 50  # unidade do dono: tip a 1% = R$50 na tripla desde 16/12/2026 (era R$100, 27/11)
ODDS_PROTECAO = (2.0, 2.2, 2.5)


def _rs(v):
    return ("−" if v < 0 else "") + f"R$ {abs(v):,.0f}".replace(",", ".")


def surebet(t):
    """Quanto pôr no Over 1.5 HT: P = S x T / O (empata os dois lados: 1 x 0 no intervalo = só a tripla paga; mais um
    gol do adversário = só a proteção). Lucro garantido = S x T - S - P; 2 x 0 = duplo green. Confere com as apostas do
    usuário em 27/11 (Rizespor 180 @3,78 -> 324 @2,10; Alanyaspor 180 @5,87 -> 528 @2,00)."""
    u, odd = t.get("unidades"), t.get("odd")
    if not u or not odd or odd <= 1:
        return ""
    s = u * REAL_POR_U
    nome = "dupla" if dupla_ht(t) else "tripla"
    linhas = [f"\n\n💰 <b>Surebet</b> — {nome} {u:g}% = {_rs(s)} @{odd:.2f}".replace(".", ",")]
    for o in ODDS_PROTECAO:
        p = s * odd / o
        linhas.append(f"• Over @{o:.2f}: aposte <b>{_rs(p)}</b> → garante {_rs(s * odd - s - p)} "
                      f"(2x0: {_rs(s * (odd - 1) + p * (o - 1))})".replace("@2.", "@2,"))
    return "\n".join(linhas)


def _responder(t, texto):
    import cupula as c
    msg_id = int(str(t["msg_id"]).split("#")[0])
    topico = next((tid for tid, nome in c.TOPICOS.items() if nome == t.get("tipster")), None)
    dados = {"chat_id": c.GRUPO, "parse_mode": "HTML", "disable_web_page_preview": True, "text": texto,
             "reply_parameters": {"message_id": msg_id, "allow_sending_without_reply": True}}
    if topico:
        dados["message_thread_id"] = topico
    enviada = c._api("sendMessage", **dados)
    if (enviada.get("reply_to_message") or {}).get("message_id") != msg_id:
        # tip postada por outro bot: o bot não consegue responder -> vai pela conta, como resposta à tip
        if pela_conta := c.responder_no_grupo(msg_id, texto):
            try:
                c._api("deleteMessage", chat_id=c.GRUPO, message_id=enviada["message_id"])
            except Exception:
                pass
            return pela_conta
    return enviada.get("message_id")


def vigiar_gols(agora=None, enviar=True):
    agora = agora or datetime.now(timezone.utc)
    avisos = []
    global _preparando
    if enviar and not (_preparando and _preparando.is_alive()):  # busca dos links em paralelo: não atrasa o vigia
        _preparando = threading.Thread(target=preparar_links, daemon=True)
        _preparando.start()
    for k, t, ini in _triplas(duplas=True):
        if t.get("status") != "aberta" or t.get("gol_ht_avisado") or not t.get("msg_id"):
            continue
        if not (ini - timedelta(minutes=10) <= agora <= ini + timedelta(minutes=80)):
            continue
        try:
            g = _jogo365(t)
        except Exception as ex:
            r.log.error(f"Vigia HT {k}: {ex}")
            continue
        if not g or g.get("statusGroup") != 3 or not _primeiro_tempo(g):
            continue
        _, nos, eles = _lado(t, g)
        if (nos.get("score") or 0) < 1 or (eles.get("score") or 0) != 0:
            continue
        texto = texto_gol(t, g)
        if not enviar:
            avisos.append((k, texto))
            continue
        with cupula._trava:  # marca antes de mandar: nunca 2 avisos
            d = r._ler()
            if k not in d["tips"] or d["tips"][k].get("gol_ht_avisado"):
                continue
            d["tips"][k]["gol_ht_avisado"] = agora.isoformat()
            r._gravar(d)
        if enviar:
            try:
                _responder(t, texto)
                r.log.info(f"Vigia HT: gol do {_time(t)} avisado em {k}")
            except Exception as ex:
                r.log.error(f"Vigia HT: aviso de {k} falhou ({ex})")
        avisos.append((k, texto))
    return avisos


# ---- vigia da odd do Over 1.5 HT na Pinnacle (30/11, pedido do usuário) ----
# Depois do aviso de gol (1 x 0 no 1º tempo), acompanha o Over 1.5 gols do 1º tempo AO VIVO na Pinnacle (a mesma API
# pública da planilha Win To Nil) e responde de novo na tip quando a odd chegar a @1.85 ou mais. A odd da Bingo não dá
# para ler de fora: a da Pinnacle é o alarme para ir conferir lá. A Pinnacle sem login pode ter ATRASO (~30 min, segundo o
# usuário): cada leitura (minuto do jogo no 365scores x odd da Pinnacle) fica guardada na tip ("pinna_ht") para medir.
PINNA_AVISO = 1.85  # 30/11: avisa quando a odd SOBE e chega a @1.85 no mínimo (com 1 x 0 a odd começa baixa e sobe com o tempo)
_PIN = {"quando": 0.0, "jogos": {}, "over": {}}


def _pinna_vivo():
    """({id: [time casa, time fora]}, {id: {linha: odd do Over do 1º tempo}}) dos jogos ao vivo (cache 15 s)."""
    import time as _t
    import winnil as w
    if _t.time() - _PIN["quando"] > 15:
        tudo = w._get(f"{w.API}/sports/29/matchups?brandId=0")
        jogos = {m["id"]: w.times_de(m) for m in tudo
                 if m.get("isLive") and m.get("type") == "matchup" and len(m.get("participants") or []) == 2}
        over = {}  # {jogo: {linha: odd do Over no 1º tempo}} (a 1ª vez que cada linha aparece)
        for x in w._get(f"{w.API}/sports/29/markets/live/straight?primaryOnly=false"):
            if x.get("matchupId") in jogos and x.get("period") == 1 and x.get("type") == "total":
                for p in x.get("prices") or []:
                    if p.get("designation") == "over" and p.get("points") is not None and p.get("price") is not None:
                        over.setdefault(x["matchupId"], {}).setdefault(p["points"], w.decimal(p["price"]))
        _PIN.update(quando=_t.time(), jogos=jogos, over=over)
    return _PIN["jogos"], _PIN["over"]


def _pinna_id(t):
    jogos, _ = _pinna_vivo()
    times = t.get("times") or []
    if len(times) != 2:
        return None
    melhor, nota = None, 0
    for mid, (a, b) in jogos.items():
        for x, y in ((a, b), (b, a)):
            n1, n2 = r._parecido(times[0], x), r._parecido(times[1], y)
            if min(n1, n2) >= 0.6 and n1 + n2 > nota:
                melhor, nota = mid, n1 + n2
    return melhor


def vigiar_odd_ht(agora=None, enviar=True):
    """Tips com o aviso de gol já dado: avisa (respondendo a tip) quando o Over 1.5 HT da Pinnacle chega a @1.85 ou mais."""
    agora = agora or datetime.now(timezone.utc)
    for k, t, ini in _triplas(duplas=True):
        if t.get("status") != "aberta" or not t.get("gol_ht_avisado") or not t.get("msg_id"):
            continue
        if not (ini <= agora <= ini + timedelta(minutes=60)):
            continue
        try:
            g = _jogo365(t)
            if not g or g.get("statusGroup") != 3 or not _primeiro_tempo(g):
                continue
            _, nos, eles = _lado(t, g)
            # (30/11) só enquanto o outro time não marcou; gol NOSSO antes do aviso: passa para a próxima linha
            # (2 x 0 -> Over 2.5 HT, 3 x 0 -> Over 3.5 HT...)
            if (eles.get("score") or 0) != 0 or (nos.get("score") or 0) < 1:
                continue
            linha = (nos.get("score") or 0) + 0.5
            if linha in (t.get("odd_ht_linhas") or []):
                continue  # essa linha já foi avisada
            mid = t.get("pinna_id") or _pinna_id(t)
            odd = (_pinna_vivo()[1].get(mid) or {}).get(linha) if mid else None
        except Exception as ex:
            r.log.error(f"Vigia odd HT {k}: {ex}")
            continue
        minuto = g.get("gameTime")
        with cupula._trava:
            d = r._ler()
            x = d["tips"].get(k)
            if not x or linha in (x.get("odd_ht_linhas") or []):
                continue
            if mid:
                x["pinna_id"] = mid
            serie = x.setdefault("pinna_ht", [])
            if odd is not None and (not serie or serie[-1][2:] != [odd, linha]):
                serie.append([agora.isoformat(timespec="seconds"), minuto, odd, linha])
                del serie[:-80]
            avisa = odd is not None and odd >= PINNA_AVISO
            if avisa:
                x["odd_ht_avisado"] = agora.isoformat(timespec="seconds")
                x["odd_ht_linhas"] = (x.get("odd_ht_linhas") or []) + [linha]
            r._gravar(d)
        if not avisa:
            continue
        casa, fora = g["homeCompetitor"], g["awayCompetitor"]
        texto = (f"⏰ <b>Over {linha:g} gols no 1º tempo a @{odd:.2f} na Pinnacle</b>\n"
                 f"{html.escape(casa['name'], quote=False)} {casa.get('score', 0):g} x {fora.get('score', 0):g} "
                 f"{html.escape(fora['name'], quote=False)}" + (f" · {minuto:g}'" if minuto else "") +
                 "\n👉 Confere a odd na Bingo agora" + _link_bingo(t, g))
        r.log.info(f"Vigia odd HT: {k} Over {linha:g} HT @{odd} na Pinnacle ({minuto}')")
        if enviar:
            try:
                _responder(t, texto)
            except Exception as ex:
                r.log.error(f"Vigia odd HT: aviso de {k} falhou ({ex})")
