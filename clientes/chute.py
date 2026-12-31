"""31/12 (Victor: "Quero add a chutedasorte"; "Os grupos ja enviam ela"): leitura das tips da Chute da Sorte (br-chutedasorte.com).

O link da tip do Peixe traz a aposta: /matches/106155?peixe=y.BASE64([{"j":106155,"k":"c|handicap|away|1.5","o":2.17}])
  c|mercado|lado|linha  = mercado comum (total_goals, ht_total_goals, 1x2, handicap, asian_handicap...)
  n|título|seleção|linha = o mercado pelo nome escrito na casa (jogador, "Total de gols Asiático"...)
No handicap a linha do link é SEMPRE a do mandante: "away|1.5" = visitante -1,5. Mandante/visitante são os da CASA e podem vir trocados na tip (Girino 6437: a tip põe o
Victoriaville primeiro e o link diz away) -> o time vale pelo nome. O link só vale se bater com o 📌 da tip."""
import base64
import json
import re
import unicodedata

CASA_RE = r"(?:br[\s\-]*)?chute\s*da\s*sorte(?:\.\w+)?"
_LINK = re.compile(r"br-chutedasorte\.\w+/matches/(\d+)\?(?:\S*?[?&;])?peixe=(y\.[\w\-]+)")


def chave(u):
    """link da tip -> "jogo?y.CODIGO", ou None."""
    m = _LINK.search(u or "")
    return f"{m.group(1)}?{m.group(2)}" if m else None


def _sem(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", s)).strip()


def _num(s):
    try:
        return float(str(s).replace(",", ".").replace("+", ""))
    except ValueError:
        return None


def selecao(sb):
    """-> {"e", "tipo", "merc", "lado", "linha", "odd"} (linha do handicap já do lado apostado), ou None."""
    m = re.fullmatch(r"(\d+)\?y\.([\w\-]+)", sb or "")
    if not m:
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(m.group(2) + "=" * (-len(m.group(2)) % 4)))
        if len(d) != 1 or str(d[0]["j"]) != m.group(1):   # múltipla, ou o código é de outro jogo
            return None
        tipo, merc, lado, linha = str(d[0]["k"]).split("|")
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    if tipo not in ("c", "n"):
        return None
    n = _num(linha) if linha else None
    if linha and n is None:
        return None
    if tipo == "c" and "handicap" in merc:
        if n is None or lado not in ("home", "away"):
            return None
        n = -n + 0.0 if lado == "away" else n
    return {"e": m.group(1), "tipo": tipo, "merc": merc, "lado": lado, "linha": n, "odd": _num(d[0].get("o"))}


def _time_da_tip(pick, times):
    """0 = mandante, 1 = visitante, None = não sei (a tip tem que começar pelo nome do time)."""
    p = _sem(re.split(r"\s*(?:\([+\-]?\d|\s-\s)", pick)[0])
    bate = [i for i, x in enumerate(times) if p and p == _sem(x)]
    return bate[0] if len(bate) == 1 else None


def confere(s, jogo, pick):
    """o link e o texto da tip dizem a mesma aposta? -> None (sim) ou o motivo."""
    times = [x.strip() for x in re.split(r"\s+x\s+", jogo or "")]
    p = _sem(pick)
    if s["tipo"] == "c" and s["lado"] in ("home", "away", "draw"):
        if s["lado"] == "draw":
            if not p.startswith("empate"):
                return "o link é no empate e a tip não"
        else:
            if len(times) != 2:
                return "não li os dois times"
            i = _time_da_tip(pick, times)
            if i is None:
                return "o time da tip não é nenhum dos dois do jogo"
            s["time"], s["outro"] = times[i], times[1 - i]   # na casa, o botão é conferido pelo NOME do time
        if "handicap" in s["merc"]:
            m = re.search(r"\(([+\-]?\d+(?:[.,]\d+)?)\)", pick or "")
            if not m or _num(m.group(1)) != s["linha"]:
                return "a linha do handicap do link não é a da tip"
        elif re.search(r"\([+\-]?\d+(?:[.,]\d+)?\)", pick or ""):
            return "a tip é handicap e o link não"
    elif s["linha"] is not None:
        m = re.search(r"\b(mais|menos) de (\d+(?:[.,]\d+)?)", pick or "", re.I)
        lado = "mais" if re.match(r"over|mais", s["lado"], re.I) else "menos" if re.match(r"under|menos", s["lado"], re.I) else None
        if not m or not lado or m.group(1).lower() != lado or _num(m.group(2)) != s["linha"]:
            return "o mais/menos ou a linha do link não é a da tip"
        if s["tipo"] == "n" and (j := re.match(r"(.+?) \(", s["merc"])) and not p.startswith(_sem(j.group(1)) + " "):
            return "o jogador do link não é o da tip"
    else:
        return "mercado que ainda não sei conferir"
    if bool(re.search(r"1.? tempo|1.? metade", _sem(pick))) != bool(re.match(r"ht_|h1_", s["merc"]) or re.search(r"1.? (?:tempo|metade)", _sem(s["merc"]))):
        return "tempo do jogo (1º tempo ou jogo todo) diferente no link e na tip"
    if re.search(r"\b(?:[2-4]o? (?:tempo|quarto|periodo)|1o? (?:quarto|periodo))\b", p) and s["tipo"] == "c":
        return "período que ainda não sei conferir"
    return None


def ler(texto, OP):
    """leitor da Chute da Sorte para o apostador.LEITORES: dict, None ou {"esperar": True}."""
    t = OP.ler(texto or "", CASA_RE, chave)
    if not t or t.get("esperar"):
        return t
    s = selecao(t.get("sb"))
    if not s:
        return None
    if mot := confere(s, t.get("jogo"), t.get("pick")):
        print(f"chute da sorte: {mot}: {t.get('jogo')} | {t.get('pick')} | {s}", flush=True)
        return None
    return dict(t, ch=s)
