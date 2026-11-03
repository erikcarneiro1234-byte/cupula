"""
Resultado das SUAS apostas abertas antes da casa liquidar (pedido do usuário, 29/10/2026).

Usa a mesma conferência do tópico "📊 Resultados" (resultados.py: ESPN / 365scores / Flashscore, ao vivo e no fim):
a aposta aberta vira uma "tip" (jogador, mercado, linha, jogo) e, quando o resultado é certo, o painel já a mostra no
histórico como green/red com o lucro (pelo valor e pela odd real da aposta), marcada "⚡ antes da casa".
Quando a casa liquida, a aposta sai das abertas e entra o valor oficial no lugar (a prévia some sozinha).
"""
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQ = Path(__file__).with_name("previas.json")
BRT = timezone(timedelta(hours=-3))
ESPORTE = {"basketball": "basketball", "american football": "football", "ice hockey": "hockey", "soccer": "soccer",
           "tennis": "tennis", "handball": "handball"}
STATS_KALSHI = {"assists": "assistências", "threes": "cestas de 3", "points": "pontos", "rebounds": "rebotes",
                "goals": "gols", "shots": "chutes ao gol", "receptions": "recepções"}
log = logging.getLogger("previas")


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(d):
    __import__("seguro").gravar_json(ARQ, d, ensure_ascii=False, indent=1)


def _sem_acento(s):
    import resultados as r
    return r._norm(s).replace(" ", "")


def _tip(a):
    """Aposta aberta do painel -> tip no formato do resultados.py (ou None se não dá para montar)."""
    import resultados as r
    jogo, escolha, mercado = a.get("jogo") or "", a.get("escolha") or "", a.get("mercado") or ""
    if a.get("casa") == "Kalshi":
        # "Sacramento vs New Orleans: Assists" + "Não · Jeremiah Fears: 4+"
        m = re.match(r"(Sim|Não|Yes|No)\s*·\s*(.+?):\s*(\d+)\+", escolha)
        j = re.match(r"(.+?)\s+vs\.?\s+(.+?):\s*(.+)$", jogo)
        if not (m and j):
            return None
        stat = STATS_KALSHI.get(j.group(3).strip().lower(), j.group(3))
        lado = "mais de" if m.group(1) in ("Sim", "Yes") else "menos de"
        texto = f"{m.group(2)} – {stat}: {lado} {int(m.group(3)) - 0.5}"
        times = [j.group(1), j.group(2)]
        esporte = "basketball" if "NBA" in a.get("id", "") else "hockey" if "NHL" in a.get("id", "") else None
    else:
        texto = f"{mercado} {escolha}".strip()
        times = re.split(r"\s+[×x]\s+|\s+v\s+", jogo) if re.search(r"\s[×x]\s|\sv\s", jogo) else None
        esporte = ESPORTE.get((a.get("esporte") or "").lower())
    tip = r.entender(texto)
    if not tip.get("tipo"):
        return None
    # trava: mercado com nome de jogador ("Karlo Matkovic Total Rebounds") só vale se foi entendido como prop de jogador
    if a.get("casa") != "Kalshi" and re.match(r"[A-ZÀ-Ú][\w'.-]+ [A-ZÀ-Ú][\w'.-]+.* Total ", mercado) and tip["tipo"] != "jogador":
        return None
    if tip["tipo"] == "jogador" and _sem_acento(tip["jogador"]) not in _sem_acento(f"{mercado} {escolha}"):
        return None  # o jogador entendido tem que estar escrito no mercado da aposta
    tip["esporte"] = esporte or tip.get("esporte")
    if times and len(times) == 2:
        tip["times"] = [r._limpa_time(x) for x in times]
    feita = a.get("feita_em") or a.get("quando")
    if not feita:
        return None
    dt = datetime.fromisoformat(feita.replace("Z", "+00:00"))
    tip["recebida"] = (dt if dt.tzinfo else dt.replace(tzinfo=BRT)).astimezone(timezone.utc).isoformat()
    if a.get("inicio"):
        ini = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00"))
        tip["inicio"] = (ini if ini.tzinfo else ini.replace(tzinfo=BRT)).astimezone(BRT).replace(tzinfo=None).isoformat()
    return tip


def _status(frac):
    return {1: "✅", 0.5: "✅", 0: "↩️", -0.5: "❌", -1: "❌"}[frac]


def _pnl(a, frac):
    stake, possivel = a.get("stake") or 0, a.get("possivel") or 0
    if frac > 0:
        return round((possivel - stake) * frac, 6)
    return round(stake * frac, 6)


def conferir_abertas(abertas):
    """Atualiza previas.json com o resultado das apostas abertas (só as com jogo já começado; cada uma a cada 60 s)."""
    import resultados as r
    cache = _ler()
    agora = datetime.now(timezone.utc)
    ids = {a.get("id") for a in abertas}
    for chave in [k for k in cache if k not in ids]:  # a casa liquidou: a prévia não precisa mais
        cache.pop(chave)
    for a in abertas:
        chave = a.get("id")
        if not chave:
            continue
        c = cache.get(chave) or {}
        if c.get("res"):
            continue  # já decidida
        if c.get("conferida") and agora - datetime.fromisoformat(c["conferida"]) < timedelta(seconds=60):
            continue
        tip = _tip(a)
        if not tip:
            continue
        if tip.get("inicio") and datetime.fromisoformat(tip["inicio"]).replace(tzinfo=BRT) > agora:
            continue  # jogo ainda não começou
        try:
            res = r._resultado(tip)
        except Exception as ex:
            log.error(f"Prévia {chave}: {ex}")
            res = None
        c["conferida"] = agora.isoformat(timespec="seconds")
        if res and isinstance(res[0], (int, float)):
            c.update(res=_status(res[0]), frac=res[0], placar=res[1], pnl=_pnl(a, res[0]),
                     decidida=agora.isoformat(timespec="seconds"))
            log.info(f"Prévia: {a.get('casa')} {a.get('mercado') or a.get('jogo')} {a.get('escolha')} -> {c['res']} ({res[1]})")
        cache[chave] = c
    _gravar(cache)
    return cache


def aplicar(apostas, abertas):
    """Painel: tira das abertas as apostas já decididas e põe no histórico como green/red '⚡ antes da casa'."""
    cache = conferir_abertas(abertas)
    hoje = datetime.now(BRT).date().isoformat()
    ficam = []
    for a in abertas:
        c = cache.get(a.get("id")) or {}
        if not c.get("res"):
            ficam.append(a)
            continue
        apostas.append(dict(a, res=c["res"], pnl=c["pnl"], data=hoje, quando=c["decidida"], previa=True,
                            placar_previa=c.get("placar")))
    abertas[:] = ficam
