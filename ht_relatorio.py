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


def _triplas():
    out = []
    for k, t in r._ler()["tips"].items():
        if t.get("status") == "descartada" or t.get("repetida_de") or not r.tripla_ht(t):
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


def verificar(agora=None, enviar=True):
    """Chamado a cada ~1 min pelo cupula.py. Cada horário vai 1 vez, quando todas as triplas dele terminarem
    (se entrar tripla nova num horário já mandado, manda de novo). Na 1ª vez só marca o passado (sem mandar)."""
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
