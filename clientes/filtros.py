"""30/12 (Victor: "cada cliente seleciona o seu"; "primeiro ele seleciona o esporte, depois a odd máxima daquele esporte"): o que o cliente deixa o
robô pegar em cada casa. Só contas em cima do texto/da tip, sem rede.
cfg["filtros"] = {casa ou "*": {"esp": {esporte: {"min": odd ou None, "max": odd ou None}}, "alerta": bool}}. Sem filtro na casa = pega tudo, como
sempre; "*" = todas as casas que não têm o seu próprio. Vale para tips, superodds, Stake -> Ivibet e EV+. Esporte que não está na lista, ou que
não deu para saber = não aposta (e diz o motivo). alerta = odd acima da máxima e tip maior que ALERTA_U: avisa no Telegram, sem apostar."""
import re
import unicodedata

ESPORTES = [("futebol", "⚽ Futebol"), ("nba", "🏀 NBA"), ("basquete", "🏀 Basquete (outras ligas)"), ("tenis", "🎾 Tênis"), ("volei", "🏐 Vôlei"), ("hoquei", "🏒 Hóquei"),
            ("fut_americano", "🏈 Futebol americano"), ("beisebol", "⚾ Beisebol"), ("lutas", "🥊 Lutas"), ("esports", "🎮 E-sports"),
            ("outros", "🎯 Outros")]
NOME_ESP = {k: re.sub(r"^\W+", "", n) for k, n in ESPORTES}
# atalho do painel (Victor): na 99play e nas casas da mesma plataforma, o que menos faz a casa limitar a conta. É só sugestão: nada vem ligado.
PADRAO = 1.6   # a odd mínima do robô (apostador.ODD_MIN)
ALERTA_U = 1   # unidade = %
ATALHO = {"casas": ["99play", "velvetspin", "betaro", "br365", "trunfobet", "betou"], "esportes": ["futebol", "nba"], "min": 1.5, "max": 1.7}

# (a ordem importa: "futebol americano" e "e-futebol" antes de "futebol", "tênis de mesa" antes de "tênis")
_RX = [("fut_americano", r"futebol americano|american football|americanfootball|\bnfl\b|\bncaaf\b|fut americano"),
       ("esports", r"e-?sports?\b|e-?soccer|e-?futebol|e-?basquete|efootball|\bcs ?2\b|\bcs:? ?go\b|counter.?strike|\bdota|valorant|league of legends|\blol\b|nba ?2k|rainbow six|cyber"),
       ("outros", r"tenis (de )?mesa|table.?tennis|ping.?pong|handebol|handball|rugby|rugbi|dardos|darts|sinuca|snooker|cricket|criquete|ciclismo|golfe?\b|formula 1|\bf1\b|futsal|futvolei|badminton|polo aquatico|futebol australiano|volei de praia"),
       ("volei", r"volei|volleyball"), ("hoquei", r"hoquei|hockey|\bnhl\b"), ("beisebol", r"beisebol|baseball|\bmlb\b"),
       ("lutas", r"\bmma\b|\bufc\b|\bboxe?\b|boxing|\blutas?\b"), ("tenis", r"tenis|tennis|\batp\b|\bwta\b|kings slam|grand slam|roland garros|wimbledon|australian open"),
       ("basquete", r"basquete|basket|\bw?nba\b|\bncaab\b|euroliga|euroleague|\bnbb\b"), ("futebol", r"futebol|soccer|football")]
_EMOJI = {"⚽": "futebol", "🏀": "basquete", "🏒": "hoquei", "🎾": "tenis", "🏐": "volei", "🏈": "fut_americano", "⚾": "beisebol", "🥊": "lutas", "🎮": "esports"}
_NBA = ("Atlanta Hawks|Boston Celtics|Brooklyn Nets|Charlotte Hornets|Chicago Bulls|Cleveland Cavaliers|Dallas Mavericks|Denver Nuggets|Detroit Pistons|"
        "Golden State Warriors|Houston Rockets|Indiana Pacers|Los Angeles Clippers|LA Clippers|Los Angeles Lakers|LA Lakers|Memphis Grizzlies|Miami Heat|"
        "Milwaukee Bucks|Minnesota Timberwolves|New Orleans Pelicans|New York Knicks|Oklahoma City Thunder|Orlando Magic|Philadelphia 76ers|Phoenix Suns|"
        "Portland Trail Blazers|Sacramento Kings|San Antonio Spurs|Toronto Raptors|Utah Jazz|Washington Wizards").lower().split("|")


def _sem(s):
    return "".join(c for c in unicodedata.normalize("NFKD", str(s or "").lower()) if not unicodedata.combining(c))


def esporte(txt):
    """nome escrito de qualquer jeito -> chave de ESPORTES ou None (não sei)."""
    s = _sem(txt).replace("_", " ")
    if s.strip() == "football":   # no leitor da Cúpula "football" é o americano (o futebol é "soccer")
        return "fut_americano"
    return next((k for k, rx in _RX if re.search(rx, s)), None) if s.strip() else None


def esportes_do_post(texto):
    """post dos grupos: a linha logo depois do jogo (🆚) diz o esporte ("⚽️ Vôlei": o emoji é sempre a bola, vale o que está escrito).
    Um esporte por jogo da múltipla; jogo sem essa linha = None na lista."""
    ls = [x.strip() for x in str(texto or "").splitlines() if x.strip()]
    out = []
    for n, l in enumerate(ls):
        if not re.match(r"^\W*🆚", l):
            continue
        prox = ls[n + 1] if n + 1 < len(ls) else ""
        e = None if re.match(r"^\W*(🏠|🆚|📌|🏷|💰|📆|🚦|🛑|https?:)", prox) else esporte(prox)
        if e is None and n + 1 < len(ls) and re.match(r"^\W*📆|^\W*💰", prox):   # cabeçalho com data: o bloco completo vem abaixo
            continue
        out.append(e)
    return out or [None]


def esporte_da_so(d):
    """superodd do grupo: não tem campo de esporte. Vale a liga; sem ela dizer, o emoji da linha do jogo ("⚽ A x B · Premier League").
    A ⚽ também sai em jogo de outro esporte (30/12: Musetti x Djokovic): se o mercado é de sets/games ou de pontos, não vale -> não sei."""
    if e_nba(d.get("jogo"), d.get("liga")):
        return "basquete"
    e = esporte(d.get("liga"))
    if e:
        return e
    linha = next((l for l in str(d.get("texto") or "").splitlines() if d.get("jogo") and str(d["jogo"]) in l), "")
    k = next((v for x, v in _EMOJI.items() if x in linha), None)
    if k == "futebol" and re.search(r"\b(sets?|games?|aces?|tie.?break|rebotes?|pontos|touchdowns?|jardas|rounds?|mapas?)\b", _sem(f"{d.get('mercado')} {d.get('lado')}")):
        return None
    return k


def e_nba(jogo, liga=""):
    s = _sem(liga)
    if s.strip():
        return bool(re.search(r"\bnba\b", s)) and not re.search(r"2k|g.?league|summer|cyber|e-?basket|e-?sport", s)
    ts = [x.strip() for x in re.split(r"\s+(?:x|vs\.?|@)\s+", _sem(jogo))]
    return len(ts) == 2 and all(any(t == n or t == n.split()[-1] for n in _NBA) for t in ts)


def _com_nba(esps, jogo, liga):
    return ["nba" if e == "basquete" and e_nba(jogo, liga) else e for e in (esps or [None])]


def limite_do_post(texto):
    """🚦 "Limite da aposta: R$ 100,00" / "US$5,28 (R$30,00)" -> em reais; "US$??,00", só dólar ou sem a linha = None (não sei).
    Mais de um bloco na múltipla: o menor (é o que segura a aposta)."""
    ls = re.findall(r"(?mi)^[^\n]*(?:🚦|limite da aposta)[^\n]*$", str(texto or ""))
    vs = [re.search(r"(?<!US)R\$\s*(\d[\d.]*(?:,\d{1,2})?)", l) for l in ls]
    if not vs or not all(vs):
        return None
    return min(float(v.group(1).replace(".", "").replace(",", ".")) for v in vs) or None


def regra(cf, casa):
    fs = cf.get("filtros") or {}
    return fs.get(casa) or fs.get("*")


def avaliar(cf, casa, odd, esps, jogo="", liga="", limite=0):
    """-> (motivo, acima). motivo None = pode; acima = só não pode porque a odd passou da máxima do esporte (dá para alertar).
    esps = esportes da aposta (um por jogo da múltipla; None = não sei): na múltipla, a odd total tem de caber em todos.
    limite = o "Limite da aposta" da tip em R$ (None = não veio; 0 = não se aplica, como no EV+)."""
    r = regra(cf, casa)
    if not r:
        return None, False
    if r.get("lim") and limite != 0:   # 30/12 (Victor): "quer pegar a que passa 50, que é menos limitante, não as que passam 999"
        rs = lambda v: f"R$ {float(v):.2f}".replace(".", ",").replace(",00", "")
        if limite is None:
            return f"🎯 a tip não diz o limite da aposta e você só pega até {rs(r['lim'])} nessa casa — não apostei (aba Filtros)", False
        if float(limite) > float(r["lim"]) + 0.01:
            return f"🎯 fora do seu filtro nessa casa: limite da aposta {rs(limite)}, você pega até {rs(r['lim'])} (aba Filtros)", False
    if not r.get("esp"):   # só o limite, sem escolher esporte = todos os esportes
        return None, False
    ok, esps = r.get("esp") or {}, _com_nba(esps, jogo, liga)
    fora = [e for e in esps if e and e not in ok]
    if fora:
        return "🎯 fora do seu filtro nessa casa: " + " / ".join(dict.fromkeys(NOME_ESP.get(e, e) for e in fora)) + " (aba Filtros)", False
    if None in esps:
        return "🎯 não consegui saber o esporte dessa aposta e você tem filtro nessa casa — não apostei", False
    n, acima = (lambda v: f"{float(v):.2f}".replace(".", ",")), None
    for e in dict.fromkeys(esps):
        lo, hi = ok[e].get("min"), ok[e].get("max")
        if not (lo or hi):
            continue
        try:
            o = float(odd)
        except (TypeError, ValueError):
            return "🎯 não li a odd dessa aposta e você filtra a odd nessa casa — não apostei", False
        faixa = f"de {n(lo)} a {n(hi)}" if lo and hi else f"a partir de {n(lo)}" if lo else f"até {n(hi)}"
        txt = f"🎯 fora do seu filtro nessa casa: odd {n(o)}, você pega {NOME_ESP.get(e, e)} {faixa} (aba Filtros)"
        if lo and o < lo - 1e-9:
            return txt, False
        if hi and o > hi + 1e-9:
            acima = acima or txt
    return acima, bool(acima)


def odd_min(cf, casa, esps, jogo="", liga=""):
    """30/12 (Bika: "meu min aqui é odd 1,49, pq não tá pegando?"): a odd mínima que o cliente pôs para o esporte nessa casa, ou None (vale a
    do robô, 1,60). 01/01 (Bika de novo, na 1win: ele só tinha salvo nas outras casas): casa sem filtro nenhum usa a mínima que ele pôs nas
    outras (a maior delas), se for menor que a do robô. Não vale para a casa que tem o filtro dela."""
    r, es = regra(cf, casa), _com_nba(esps, jogo, liga)
    if not r:
        vs = [_min_geral(cf, e) for e in es]
        return max(vs) if vs and all(vs) and max(vs) < PADRAO else None
    ok = r.get("esp") or {}
    vs = [(ok.get(e) or {}).get("min") for e in es]
    return max(vs) if vs and all(vs) else None


def _min_geral(cf, e):
    """a mínima do cliente para o esporte nas casas em que ele filtrou; esporte que ele não pôs em nenhuma = a maior de todas."""
    fs = [x.get("esp") or {} for x in (cf.get("filtros") or {}).values()]
    doe = [x[e].get("min") for x in fs if e in x and x[e].get("min")]
    todas = [v.get("min") for x in fs for v in x.values() if v.get("min")]
    return max(doe or todas, default=None)


def alertar(cf, casa, u):
    """o cliente pediu alerta de odd acima da máxima nessa casa e a tip vale mais que 1u?"""
    return bool((regra(cf, casa) or {}).get("alerta")) and float(u or 0) > ALERTA_U + 1e-9


def _odd(v):
    v = str(v if v is not None else "").strip().replace(",", ".")
    if not v:
        return None
    try:
        o = round(float(v), 2)
    except ValueError:
        raise ValueError("confira a odd: escreva só o número, ex.: 1,50") from None
    if not 1.01 <= o <= 1000:
        raise ValueError("confira a odd: escreva só o número, ex.: 1,50")
    return o


def mudar(cf, q, casas):
    """q = {casa, esp: {esporte: {min, max}}, alerta} ou {casa, tirar: 1} -> o cfg["filtros"] novo. ValueError com o texto para o cliente."""
    casa = str(q.get("casa") or "")
    if casa != "*" and casa not in casas:
        raise ValueError("escolha a casa")
    fs = dict(cf.get("filtros") or {})
    fs.pop(casa, None)
    if q.get("tirar"):
        return fs
    veio, esp = q.get("esp") if isinstance(q.get("esp"), dict) else {}, {}
    for k, nome in ESPORTES:
        if k not in veio:
            continue
        v = veio[k] if isinstance(veio[k], dict) else {}
        try:
            lo, hi = _odd(v.get("min")), _odd(v.get("max"))
        except ValueError as e:
            raise ValueError(f"{NOME_ESP[k]}: {e}") from None
        if lo and hi and lo > hi:
            raise ValueError(f"{NOME_ESP[k]}: a odd mínima está maior que a máxima")
        esp[k] = {"min": lo, "max": hi}
    lim = str(q.get("lim") if q.get("lim") is not None else "").replace("R$", "").strip()
    if lim:
        try:
            lim = round(float(lim.replace(".", "").replace(",", ".") if "," in lim else lim), 2)
        except ValueError:
            lim = -1
        if not 1 <= lim <= 1000000:
            raise ValueError("confira o limite da aposta: escreva só o número, ex.: 50")
    if not esp and not lim:
        raise ValueError("marque pelo menos um esporte (para não apostar nessa casa, desligue ela na aba Casas)")
    fs[casa] = {"esp": esp, "alerta": bool(q.get("alerta")), **({"lim": lim} if lim else {})}
    return fs
