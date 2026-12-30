"""28/12 (dono: "sim, liga a trava de duplicada"): a MESMA aposta entrava 2 vezes por caminhos diferentes (tip do Caçador
na Bota Ficha + EV+ do AutoTracker minutos depois, mesma linha: Al Shahaniya, Ramsgate, Buxton... -R$ 900 só nas
duplicadas) e o AutoTracker pegava várias linhas do mesmo lado no mesmo jogo (Denver -10,5 e -8,5).

Regra (vale para todos os caminhos que chamam ajustar()):
- já existe aposta do dono (Track, últimas 30 h) no mesmo jogo + mesmo mercado + mesmo período + mesmo lado:
  · mesma linha  -> a nova só COMPLETA até o valor dela (valor novo - já apostado); se já cobre, não aposta;
  · linha diferente -> não aposta (fica a primeira).
Lê o cupula_track.json (só leitura). Em qualquer dúvida de leitura da aposta: deixa passar (não trava o que não entende).
"""
import json
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config

ARQ = Path("/opt/cupula/cupula_track.json")
JANELA_H = 30
COMUNS = {"fc", "sc", "cf", "ac", "afc", "club", "clube", "united", "city", "town", "de", "do", "da", "the", "and", "u19",
          "u20", "u21", "u23", "sub", "w", "women", "fem", "feminino", "reserves", "ii", "b", "al", "el", "sv", "fk", "nk"}


def _n(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.,+\- ]", " ", s)).strip()


def _toks(s):
    return {w for w in re.findall(r"[a-z]{3,}", _n(s))} - COMUNS


def _times(jogo):
    p = re.split(r"\s+(?:x|vs\.?|v|@|-|–)\s+", str(jogo or ""), maxsplit=1, flags=re.I)
    return [_toks(x) for x in p] if len(p) == 2 else None


def _mesmo_jogo(a, b):
    a, b = str(a or "").split(" / ")[0], str(b or "").split(" / ")[0]
    ta, tb = _times(a), _times(b)
    if not ta or not tb:
        return False
    direto = (ta[0] & tb[0]) and (ta[1] & tb[1])
    cruz = (ta[0] & tb[1]) and (ta[1] & tb[0])
    return bool(direto or cruz)


def _num(s):
    try:
        return float(str(s).replace(",", "."))
    except Exception:
        return None


def chave(jogo, aposta, mercado=""):
    """-> dict(familia, periodo, lado, linha) ou None se não entendi."""
    a, m = _n(aposta), _n(mercado)
    t = f"{a} {m}"
    if re.search(r"1 ?[ºo°]? ?(tempo|t)\b|1st half|primeiro tempo|\b1t\b|\bht\b|_1h", t):
        per = "1t"
    elif re.search(r"2 ?[ºo°]? ?tempo|2nd half|segundo tempo", t):
        per = "2t"
    elif (q := re.search(r"([1-4]) ?[ºo°]? ?(quarto|periodo|set)", t)):
        per = f"{q.group(2)[0]}{q.group(1)}"
    else:
        per = "ft"
    times = _times(jogo) or [set(), set()]
    def lado_time(txt):
        tk = _toks(txt)
        h = [bool(tk & times[0]), bool(tk & times[1])]
        return 0 if h == [True, False] else 1 if h == [False, True] else None
    if re.search(r"escanteio|cantos|corner", t):
        fam = "cantos"
    elif re.search(r"cart(ao|oes)|cards?\b|booking", t):
        fam = "cartoes"
    else:
        fam = "gols"
    ou = re.search(r"\b(mais|menos|over|under|acima|abaixo)( de)? ([\d.,]+)", a)
    if ou:
        lado = "mais" if ou.group(1) in ("mais", "over", "acima") else "menos"
        antes = a[:ou.start()].strip(" -")
        quem = lado_time(antes) if _toks(antes) else None
        mt = re.search(r"total de (.+?) (mandante|visitante)\b", m)   # AutoTracker: "Total de Bayern Munich (mandante) — 1º tempo"
        if quem is None and mt:
            quem = 0 if mt.group(2) == "mandante" else 1
        if quem is None and not _toks(antes) and re.search(r"\btotal\b", m):   # Ivibet: "Boston Celtics total (incluindo prolongamento)"
            quem = lado_time(re.sub(r"\b(total|incluindo|prolongamento|prorrogacao|tempo normal|pontos|gols)\b", " ", m))
        if quem is None and _toks(antes):
            # prop de jogador ("Jalen Green menos de 3.5" / "Total de assistências"): jogador + estatística
            st = "+".join(x for x, rx in (("pts", r"pont"), ("reb", r"rebot"), ("ast", r"assist"), ("3pt", r"3 pontos|triplo|3pt|cestas de 3"),
                                          ("rec", r"recep"), ("jds", r"jardas"), ("chu", r"chute|finaliz"), ("def", r"defesa|saves"))
                          if re.search(rx, t))
            if not st:
                return None
            return {"familia": f"jogador:{' '.join(sorted(_toks(antes)))}:{st}", "periodo": per, "lado": lado, "linha": _num(ou.group(3))}
        tipo = f"total_time{quem}" if quem is not None else "total"
        return {"familia": f"{fam}:{tipo}", "periodo": per, "lado": lado, "linha": _num(ou.group(3))}
    hc = re.search(r"\(?([+-]?\d+(?:[.,]\d+)?)\)?", a)
    if re.search(r"handicap|asiatic|\bah\b", t) or (hc and re.search(r"[+-]\d", a)):
        if not hc:
            return None
        quem = lado_time(a[:hc.start()])
        if quem is None:
            return None
        return {"familia": f"{fam}:handicap", "periodo": per, "lado": quem, "linha": _num(hc.group(1))}
    if re.search(r"vencedor|resultado|1x2|moneyline|para vencer|empate anula|dnb", t):
        quem = lado_time(a)
        if quem is None and "empate" not in a:
            return None
        return {"familia": f"{fam}:resultado", "periodo": per, "lado": "empate" if quem is None else quem, "linha": None}
    return None


def _brl(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "")
    x = _num(re.sub(r"[^\d,.]", "", s).replace(".", "").replace(",", ".")) if "," in s else _num(re.sub(r"[^\d.]", "", s))
    if x is None:
        return 0.0
    return x * (5.0 if "US$" in s or "USD" in s else 1.0)   # 1win/Cloudbet em dólar: conta por cima (melhor travar)


def ja_feitas(jogo, aposta, mercado=""):
    """Apostas do dono no Track (30 h) com o mesmo jogo + mercado + período + lado: [(id, valor R$, linha, origem)]."""
    k = chave(jogo, aposta, mercado)
    if not k:
        return k, []
    try:
        d = json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return k, []
    limite = datetime.now(timezone.utc) - timedelta(hours=JANELA_H)
    out = []
    for i, b in d.get("apostas", {}).items():
        if str(b.get("usuario")) != str(config.TRACK_USUARIO) or b.get("excluida") or b.get("status") == "excluida":
            continue
        try:
            cr = datetime.fromisoformat(b["criada"])
            cr = cr if cr.tzinfo else cr.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if cr < limite or not _mesmo_jogo(jogo, b.get("jogo")):
            continue
        kb = chave(b.get("jogo"), b.get("aposta"), b.get("mercado"))
        if not kb or (kb["familia"], kb["periodo"], kb["lado"]) != (k["familia"], k["periodo"], k["lado"]):
            continue
        out.append((i, _brl(b.get("valor")), kb["linha"], b.get("tipster") or b.get("casa")))
    return k, out


def ajustar(jogo, aposta, mercado, valor_brl):
    """-> (valor que ainda pode ir em R$, motivo ou None). valor 0 = não apostar."""
    try:
        k, feitas = ja_feitas(jogo, aposta, mercado)
    except Exception as e:
        return valor_brl, None
    if not feitas:
        return valor_brl, None
    outra = [f for f in feitas if f[2] is not None and k["linha"] is not None and abs(f[2] - k["linha"]) > 1e-6]
    mesma = [f for f in feitas if f not in outra]
    if outra and not mesma:
        f = outra[0]
        return 0.0, f"🔁 já tem aposta do mesmo lado neste jogo em outra linha ({f[2]:g}, {f[3]}, Track {f[0]}) — NÃO repeti"
    ja = sum(f[1] for f in mesma)
    falta = round(valor_brl - ja, 2)
    ids = ", ".join(f"{f[0]} ({f[3]})" for f in mesma)
    if falta < 5:
        return 0.0, f"🔁 já apostado R$ {ja:.2f} nessa mesma linha (Track {ids}) — NÃO repeti"
    return falta, f"🔁 já tinha R$ {ja:.2f} nessa linha (Track {ids}): só completei R$ {falta:.2f}"
