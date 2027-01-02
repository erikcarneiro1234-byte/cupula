"""30/12 (Soler: -421 no painel e +139 no Track): o dinheiro do cliente no painel é o do Cúpula Track DELE, com a mesma conta e o mesmo dia
da página do Track. Antes o resultado era copiado da mesma tip no Track do dono, que nem sempre tem a tip (19 de 99 fechadas).
Só lê o JSON que o principal exporta (~1x por minuto); NUNCA abrir o .db de /opt/cupula daqui (ver robo_cli.TRACK)."""
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQ = Path(os.environ.get("TRACK_JSON", "/opt/cupula/cupula_track.json"))
BRT = timezone(timedelta(hours=-3))
FRACAO = {"green": 1, "meio_green": 0.5, "devolvida": 0, "meio_red": -0.5, "red": -1}   # = track.FRACAO
_g = {"m": None, "t": 0.0, "l": []}
_trava = threading.Lock()


def ler():
    """apostas do Track (sem as apagadas). Relê só se o arquivo mudou e no máximo 1x por 30 s; leitura que falha usa a última boa."""
    with _trava:
        if time.time() - _g["t"] > 30:
            try:
                m = ARQ.stat().st_mtime
                if m != _g["m"]:
                    d = json.loads(ARQ.read_text(encoding="utf-8")).get("apostas") or {}
                    _g.update(m=m, l=[b for b in d.values() if not b.get("excluida")])
            except Exception as e:
                print("ganhos: não li o Cúpula Track", repr(e)[:120], flush=True)
            _g["t"] = time.time()
        return _g["l"]


def lucro(b):
    """lucro em R$ da aposta decidida, igual à página do Track; None = aberta (ou faltando valor/odd)."""
    v, o = b.get("valor"), b.get("odd")
    if b.get("status") == "cashout":
        return b["recebido"] - v if v and b.get("recebido") is not None else None
    f = FRACAO.get(b.get("status"))
    if f is None or not v or (f > 0 and not o):
        return None
    return v * f * (o - 1 if f > 0 else 1)


def dia(b):
    """dia da aposta no Track: o do jogo (hora sem fuso = Brasília); sem data do jogo, o dia em que foi planilhada."""
    s = str(b.get("inicio") or b.get("criada") or "")
    if b.get("inicio") and not re.search(r"(Z|[+-]\d\d:\d\d)$", s):
        s += "-03:00"
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(BRT).date().isoformat()


def resumo(u, hoje=None):
    """usuário do Track -> {"hoje": {...}, "mes": {...}} com os números que a página do Track mostra; None se não tem Track."""
    l = ler()
    if not u or not l:
        return None
    hoje = hoje or datetime.now(BRT).date().isoformat()
    minhas = [(dia(b), b) for b in l if b.get("usuario") == u]

    def conta(L):
        f = [(lucro(b), b) for b in L]
        f = [(x, b) for x, b in f if x is not None]
        inv, luc = sum(b["valor"] for _, b in f), sum(x for x, _ in f)
        return {"n": len(L), "lucro": round(luc, 2), "green": sum(x > .004 for x, _ in f), "red": sum(x < -.004 for x, _ in f),
                "abertas": sum(b.get("status") == "pendente" for b in L), "roi": round(luc / inv * 100, 1) if inv else None}
    return {"hoje": conta([b for q, b in minhas if q == hoje]), "mes": conta([b for q, b in minhas if q[:7] == hoje[:7]])}


def do_robo():
    """"cli<cliente>:<id>" -> aposta do Track do próprio cliente (as que o robô planilhou)."""
    return {b["ev_id"]: b for b in ler() if re.match(r"cli\d+:\d+$", str(b.get("ev_id") or ""))}
