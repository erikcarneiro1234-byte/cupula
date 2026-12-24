"""Relatório do dia no privado do AUTOMAÇÃO, FIXADO (24/12, dono: "esse relatório precisa ficar FIXADO na automação" e
"coloca no servidor pra rodar sozinho todo dia").

Roda todo dia às 03:20 (cron do servidor) e resume o dia ANTERIOR do Track do dono: resultado por origem, o Modelo NBA
com os grupos "só modelo" e "linha alternativa" à parte (para decidir subir a stake deles), e o CLV do modelo no dia.
Uso: python relatorio_dia.py [AAAA-MM-DD] [--teste]   (--teste só imprime, não manda nem fixa)
"""
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import track as T

DONO = "1358662817"
BRT = timezone(timedelta(hours=-3))
NBA = Path(__file__).resolve().parent / "modelo_nba"
SOMBRA_ALT = Path("/opt/robo/sombra_alt.jsonl")
FIXADO = Path(__file__).resolve().parent / "relatorio_fixado.json"


def _dia_do_jogo(b):
    """Dia "de apostas": o jogo das 00:30 da madrugada conta no dia anterior (corte às 06:00)."""
    x = b.get("inicio") or b.get("criada")
    try:
        d = datetime.fromisoformat(str(x))
    except Exception:
        return None
    d = d.astimezone(BRT) if d.tzinfo else d.replace(tzinfo=BRT)
    return (d - timedelta(hours=6)).date().isoformat()


def _chave(g, n, stat, linha, lado):
    return f"{g}|{str(n).lower()}|{stat}|{float(linha):g}|{lado}"


def _grupos_modelo():
    so, alt = set(), set()
    try:
        for l in open(NBA / "alertas.jsonl", encoding="utf-8"):
            a = json.loads(l)
            if a.get("so_modelo"):
                so.add(_chave(a.get("g"), a.get("n"), a.get("stat"), a.get("linha"), a.get("lado")))
    except Exception:
        pass
    try:
        for l in open(SOMBRA_ALT, encoding="utf-8"):
            a = json.loads(l)
            alt.add(_chave(a.get("g"), a.get("n"), a.get("stat"), a.get("linha"), a.get("lado")))
    except Exception:
        pass
    return so, alt


def _origem(b, so, alt):
    tp = str(b.get("tipster") or "")
    if tp.startswith("Modelo NBA"):
        if "Live" in tp:
            return "🏀 Modelo NBA ao vivo"
        k = str(b.get("ev_id") or "")[4:].split("|")
        k = _chave(*k[:5]) if len(k) >= 5 else ""
        return "🏀 NBA · 🧠 só modelo" if k in so else "🏀 NBA · ½ linha alternativa" if k in alt else "🏀 Modelo NBA"
    if b.get("origem") in ("AutoTracker EV+", "autotracker"):
        return "🎯 AutoTracker EV+" if tp.startswith("AutoTracker") else f"🎯 {tp or 'AutoTracker'} (robô)"
    if b.get("tip"):
        return "📣 Tips da Cúpula"
    return f"✍️ {tp or 'outras'}"


def _linha(nome, l):
    g = sum(1 for b in l if b["status"] in ("green", "meio_green"))
    r = sum(1 for b in l if b["status"] in ("red", "meio_red"))
    dv = sum(1 for b in l if b["status"] == "devolvida")
    luc = sum(T._lucro(b) or 0 for b in l)
    inv = sum(float(b.get("valor") or 0) for b in l)
    roi = f" · ROI {luc / inv * 100:+.1f}%" if inv else ""
    return f"{nome}: {g}G {r}R" + (f" {dv}D" if dv else "") + f" · <b>{luc:+,.2f}</b>{roi}".replace(",", "X").replace(".", ",").replace("X", ".")


def _clv(dia):
    try:
        c = json.load(open(NBA / "clv.json", encoding="utf-8"))
    except Exception:
        return None
    xs = [v for v in c.values() if v.get("dia") == dia and v.get("clv_justa") is not None]
    if not xs:
        return None
    m = sum(v["clv_justa"] for v in xs) / len(xs)
    bat = sum(1 for v in xs if v["clv_justa"] > 0)
    return f"📈 CLV do modelo NBA: {m * 100:+.1f}%".replace(".", ",") + f" em média · {bat} de {len(xs)} bateram a justa de fechamento"


def montar(dia):
    d = T._ler()
    so, alt = _grupos_modelo()
    todas = [b for b in d["apostas"].values() if str(b.get("usuario")) == DONO and not b.get("excluida")
             and _dia_do_jogo(b) == dia]
    feitas = [b for b in todas if b["status"] not in ("pendente",) and T._lucro(b) is not None]
    pend = len(todas) - len(feitas)
    por = defaultdict(list)
    for b in feitas:
        por[_origem(b, so, alt)].append(b)
    dd = datetime.fromisoformat(dia)
    txt = [f"📊 <b>Resultado do dia {dd:%d/%m}</b>", _linha("<b>Total</b>", feitas), ""]
    ordem = sorted(por, key=lambda k: (not k.startswith("🏀"), -len(por[k])))
    txt += [_linha(k, por[k]) for k in ordem]
    nba_m = [b for k in por if k.startswith("🏀") for b in por[k]]
    if nba_m:
        txt += ["", _linha("🏀 <b>Modelo NBA (tudo)</b>", nba_m)]
    if c := _clv(dia):
        txt.append(c)
    # acumulado dos grupos em teste (decidir subir a stake com ~50 apostas de cada)
    acum = defaultdict(list)
    for b in d["apostas"].values():
        if str(b.get("usuario")) == DONO and not b.get("excluida") and b["status"] != "pendente" and T._lucro(b) is not None:
            o = _origem(b, so, alt)
            if "só modelo" in o or "alternativa" in o:
                acum[o].append(b)
    if acum:
        txt += ["", "🧪 <b>Em teste (desde o começo)</b>"] + [_linha(k, v) + f" · {len(v)}/50" for k, v in acum.items()]
    if pend:
        txt.append(f"\n⏳ {pend} aposta(s) desse dia ainda pendente(s)")
    return "\n".join(txt)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dia = args[0] if args else (datetime.now(BRT) - timedelta(days=1)).date().isoformat()
    texto = montar(dia)
    if "--teste" in sys.argv:
        print(texto)
        return
    import privado
    mid = privado.enviar(texto)
    try:
        velho = json.load(open(FIXADO)).get("msg_id")
    except Exception:
        velho = None
    if velho:   # o de hoje substitui o fixado de ontem
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{privado._token()}/unpinChatMessage", timeout=25,
                          json={"chat_id": privado.cupula._env("TELEGRAM_CHAT_ID"), "message_id": velho})
        except Exception:
            pass
    privado.fixar(mid)
    json.dump({"msg_id": mid, "dia": dia}, open(FIXADO, "w"))


if __name__ == "__main__":
    main()
