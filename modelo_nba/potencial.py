"""24/12 (post DCRACKS, parte 3): taxa de AST e REB pelas oportunidades (stats.nba.com, puxado pelo PC -> potenciais.json).
AST esperado por minuto = assistências potenciais/min x conversão do jogador (puxada para a da liga, ~0,56);
REB = chances de rebote/min x conversão (liga ~0,53). Mistura 75% essa taxa + 25% a taxa simples (últimos jogos).
Teste (teste_pot, minutos reais, a partir de 24/11, 2.949 linhas): AST +0,0137 e REB +0,0119 por linha (defesa deu ~0,002)."""
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

ARQ = Path(__file__).with_name("potenciais.json")
PESO, C0, ULT = 0.75, 150, 12
IX = {"AST": ("POTENTIAL_AST", "AST"), "REB": ("REB_CHANCES", "REB")}
COMBO = {"PRA": ("PTS", "REB", "AST"), "PR": ("PTS", "REB"), "PA": ("PTS", "AST"), "RA": ("REB", "AST")}
_C = {"mt": 0, "h": {}, "liga": {}}


ALIAS = {"alexandresarr": "alexsarr", "nicolasclaxton": "nicclaxton", "ronholland": "ronaldholland"}   # Basketball Monster -> NBA


def nn(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    s = re.sub(r"[^a-z]", "", s)
    return ALIAS.get(s, s)


def _carregar():
    try:
        mt = ARQ.stat().st_mtime
    except OSError:
        return
    if mt == _C["mt"]:
        return
    P = json.loads(ARQ.read_text(encoding="utf-8"))
    h, soma = {}, {k: [0, 0] for k in IX}
    for d in sorted(P):
        for n, x in P[d].items():
            if not x.get("MIN") or any(x.get(a) is None or x.get(b) is None for a, b in IX.values()):
                continue
            h.setdefault(nn(n), []).append((d, x))
            for k, (a, b) in IX.items():
                soma[k][0] += x[a]; soma[k][1] += x[b]
    _C.update(mt=mt, h=h, liga={k: (s[1] / s[0] if s[0] else 0.55) for k, s in soma.items()})


def taxa_pot(nome, k, ate=None):
    """AST/REB por minuto pelas oportunidades, só jogos ANTES de `ate` (AAAA-MM-DD; padrão hoje). None = sem dados."""
    try:
        _carregar()
    except Exception:
        return None
    ate = ate or date.today().isoformat()
    js = [x for d, x in _C["h"].get(nn(nome), []) if d < ate][-ULT:]
    if len(js) < 3:
        return None
    a, b = IX[k]
    m = sum(x["MIN"] for x in js); pot = sum(x[a] for x in js); y = sum(x[b] for x in js)
    if m <= 0:
        return None
    return pot / m * (y + C0 * _C["liga"][k]) / (pot + C0)


def ajustar(nome, taxa, ate=None):
    """devolve uma cópia de `taxa` {cat: por minuto} com AST/REB misturados (e as combinações refeitas)."""
    t = dict(taxa)
    mudou = False
    for k in IX:
        if k in t:
            tp = taxa_pot(nome, k, ate)
            if tp is not None:
                t[k] = (1 - PESO) * t[k] + PESO * tp
                mudou = True
    if mudou:
        for c, ps in COMBO.items():
            if c in t and all(p in t for p in ps):
                t[c] = sum(t[p] for p in ps)
    return t
