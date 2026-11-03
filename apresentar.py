"""
Deixa cada aposta legível no painel: JOGO ("Atlético Nacional x Junior"), APOSTA ("Empate") e
MERCADO ("Resultado final"), em português, a partir do jeito que cada casa guarda os dados.
"""
import re

TIPOS = {  # nome do mercado na casa -> português
    "points": "Pontos", "threes": "Cestas de 3", "rebounds": "Rebotes", "assists": "Assistências",
    "touchdowns": "Touchdowns", "receptions": "Recepções", "receiving yards": "Jardas recebidas",
    "rushing yards": "Jardas corridas", "passing yards": "Jardas passadas", "earned runs": "Corridas cedidas",
    "total runs": "Total de corridas", "strikeouts": "Strikeouts", "hits": "Rebatidas", "goalscorer": "Marcador de gol",
    "spread": "Handicap", "total": "Total", "first half winner": "Vencedor do 1º tempo", "first half spread": "Handicap 1º tempo",
    "first half total": "Total 1º tempo", "1st half total": "Total 1º tempo", "first 5 innings total": "Total 5 primeiras entradas",
    "winner": "Vencedor", "corners": "Escanteios", "total corners": "Total de escanteios",
    "passing attempts": "Tentativas de passe", "goals": "Gols", "runs": "Corridas", "points scored": "Pontos", "passing touchdowns": "Passes para TD",
}


def _jogo(texto):
    t = re.sub(r"\s+-\s+(More Markets|Player Props|Total Corners|Game \d+ Winner)$", "", texto or "", flags=re.I)
    return re.sub(r"\s+vs\.?\s+", " x ", t).strip()


def _tipo(t):
    return TIPOS.get((t or "").strip().lower(), (t or "").strip())


def _mais_menos(lado, linha):
    lado = (lado or "").lower()
    mais = lado.startswith("o") or lado == "yes"  # em O/U de jogador, Yes = mais e No = menos
    menos = lado.startswith("u") or lado == "no"
    return f"{'Mais de' if mais else 'Menos de' if menos else lado.title()} {linha}"


def kalshi(a):
    evento = a.get("evento") or (a["jogo"] if " vs " in a["jogo"] else "")
    jogo, _, tipo = evento.partition(":")
    pergunta, escolha = a["jogo"], a.get("escolha") or ""
    if " vs " in pergunta and "·" in escolha:  # aposta aberta: "Sim · Jewell Loyd: 2+"
        lado, _, pergunta = escolha.partition("·")
        escolha = lado.strip()
    nao = escolha.strip().lower().startswith("n")
    p = pergunta.strip()
    if re.fullmatch(r"tie is the result\??", p, re.I):
        aposta, mercado = "Empate", "Resultado final"
    elif m := re.match(r"(.+?) wins? (?:the )?(1st half|first half|1st quarter) by (?:over|more than) ([\d.]+)", p, re.I):
        # handicap de período: "Las Vegas wins the 1st half by over 3.5 points"
        periodo = "1º quarto" if "quarter" in m.group(2).lower() else "1º tempo"
        aposta, mercado = f"{m.group(1)} -{m.group(3)} no {periodo}", f"Handicap {periodo}"
    elif m := re.match(r"(.+?) wins? by (?:over|more than) ([\d.]+)", p, re.I):
        primeiro = re.search(r"1st half|first half", p, re.I)  # "...by more than 1.5 goals in the 1st Half"
        aposta = f"{m.group(1)} -{m.group(2)}" + (" no 1º tempo" if primeiro else "")
        mercado = "Handicap 1º tempo" if primeiro else "Handicap"
    elif m := re.match(r"(?:first 5 innings: )over ([\d.]+) runs", p, re.I):
        aposta, mercado = f"Mais de {m.group(1)} corridas", "Total 5 primeiras entradas"
    elif m := re.match(r"(?:will there be |will )?over ([\d.]+) (1H |first half )?(goals|points|runs)", p, re.I):
        primeiro = bool(m.group(2))
        aposta = f"Mais de {m.group(1)} {_tipo(m.group(3)).lower()}" + (" no 1º tempo" if primeiro else "")
        mercado = "Total 1º tempo" if primeiro else "Total"
    elif m := re.match(r"(.+?) wins? (?:the )?1st half", p, re.I):
        aposta, mercado = f"{m.group(1)} vence o 1º tempo", "Vencedor do 1º tempo"
    elif m := re.match(r"(?:will )?over ([\d.]+) (goals|points|runs).*", p, re.I):
        aposta, mercado = f"Mais de {m.group(1)} {_tipo(m.group(2)).lower()}", "Total"
    elif m := re.match(r"(.+?): ?([\d.]+\+) ?(.*?)\??$", p):
        aposta, mercado = f"{m.group(1)} {m.group(2)} {_tipo(m.group(3)).lower() or _tipo(tipo).lower()}".strip(), _tipo(tipo) or "Jogador"
    elif m := re.match(r"(.+?) wins?\??$", p, re.I):
        aposta, mercado = f"{m.group(1)} vence", "Vencedor"
    else:  # pergunta sem número (ex.: o nome de um time) = vencedor
        aposta, mercado = p.rstrip("?"), _tipo(tipo) or ("Vencedor" if not re.search(r"\d", p) else "—")
    if nao:
        aposta = "NÃO: " + aposta
    return _jogo(jogo) or _jogo(p), aposta, mercado


def polymarket(a):
    titulo, lado = a["jogo"], a.get("escolha") or ""
    jogo = _jogo(a.get("evento") or "")
    sim_nao = lado.lower() in ("yes", "no")
    if (m := re.match(r"(.+? vs\.? .+?): (.+?) O/U ([\d.]+)( Corners)?$", titulo, re.I)) and not re.fullmatch(r"1H|1Q|1st Half|2nd Half", m.group(2), re.I):
        # total de um time só: "Senegal vs. Iraq: Senegal O/U 5.5 Corners"
        coisa = "escanteios" if m.group(4) else "gols"
        return jogo or _jogo(m.group(1)), f"{m.group(2)} {_mais_menos(lado, m.group(3)).lower()} {coisa}", f"Total de {coisa} do time"
    if not sim_nao and re.search(r"\bvs\.?\s", titulo) and not re.search(r"O/U|Spread", titulo):
        # vencedor (eSports, tênis, MMA): "Valorant: A vs B (BO3) - Torneio" / "Dota 2: A vs B - Game 1 Winner"
        jogo_t = re.split(r"\s+-\s+", titulo)[0]
        mapa = re.search(r"Game (\d+) Winner", titulo, re.I)
        return _jogo(jogo_t), lado, (f"Vencedor do mapa {mapa.group(1)}" if mapa else "Vencedor")
    if m := re.match(r"(?:(.+?):\s*)?(1H |1Q |1st Half )?O/U ([\d.]+)(.*)", titulo, re.I):
        periodo = {"1h ": " 1º tempo", "1q ": " 1º quarto", "1st half ": " 1º tempo"}.get((m.group(2) or "").lower(), "")
        extra = m.group(4).strip()
        mercado = ("Total de escanteios" if "corner" in extra.lower() else "Total" + periodo)
        aposta = _mais_menos(lado, m.group(3))
        jogo = jogo or _jogo(m.group(1) or "")
    elif m := re.match(r"(1H )?Spread: (.+?) \(([-+][\d.]+)\)", titulo, re.I):
        time, linha = m.group(2), float(m.group(3))
        aposta = f"{lado} {linha:+g}" if lado == time else f"{lado} {-linha:+g}"
        mercado = "Handicap 1º tempo" if m.group(1) else "Handicap"
    elif m := re.match(r"Will (.+?) win on \d{4}-\d{2}-\d{2}\?", titulo, re.I):
        aposta, mercado = (f"{m.group(1)} vence" if lado.lower() == "yes" else f"{m.group(1)} não vence"), "Resultado final"
    elif "run scored in the first inning" in titulo.lower():
        aposta, mercado = ("Sai corrida no 1º inning" if lado.lower() == "yes" else "Não sai corrida no 1º inning"), "Corrida no 1º inning"
    elif "both teams to score" in titulo.lower():
        aposta, mercado = ("Sim" if lado.lower() == "yes" else "Não"), "Ambas marcam"
    elif m := re.match(r"(.+?): Anytime Touchdown", titulo, re.I):
        aposta, mercado = f"{m.group(1)} marca TD" + ("" if lado.lower() == "yes" else " (NÃO)"), "Touchdown a qualquer momento"
    elif m := re.match(r"(.+?): (.+?) O/U ([\d.]+)", titulo, re.I):
        aposta, mercado = f"{m.group(1)} {_mais_menos(lado, m.group(3)).lower()} {_tipo(m.group(2)).lower()}", "Jogador"
    elif " vs" in titulo.lower() and ":" not in titulo:
        aposta, mercado = lado, "Vencedor"
        jogo = jogo or _jogo(titulo)
    else:
        pergunta = re.sub(r"^Will ", "", titulo).rstrip("?")
        aposta, mercado = (pergunta if sim_nao else lado), ("Sim/Não" if sim_nao else "—")
        if lado.lower() == "no":
            aposta = "NÃO: " + aposta
        elif lado.lower() == "yes":
            aposta = "SIM: " + aposta
    return jogo or titulo, aposta, mercado


def sxbet(a):
    escolha = a.get("escolha") or ""
    if escolha.lower() in ("tie", "draw"):
        return a["jogo"], "Empate", "Resultado final"
    if m := re.match(r"(Over|Under) ([\d.]+)(.*)", escolha, re.I):
        primeiro = "1st half" in m.group(3).lower()
        return a["jogo"], _mais_menos(m.group(1), m.group(2)), "Total 1º tempo" if primeiro else "Total"
    if "(sets)" in escolha:
        return a["jogo"], escolha.replace(" (sets)", " sets"), "Handicap de sets"
    if re.search(r"[-+]\d+(\.\d+)?", escolha):
        return a["jogo"], escolha, "Handicap"
    if m := re.match(r"(.+?) \((1st 5 Innings)\)", escolha, re.I):
        return a["jogo"], m.group(1), "Vencedor 5 primeiras entradas"
    if escolha.lower().startswith("not "):
        return a["jogo"], escolha.replace("Not ", "Não: "), "Resultado final"
    return a["jogo"], escolha, "Vencedor"


def bookmaker(a):
    escolha = a.get("escolha") or ""
    mercado = a.get("mercado") or ""
    if ": " in escolha and not mercado:  # aposta aberta já vem "Mercado: Escolha"
        mercado, escolha = escolha.split(": ", 1)
    traduz = {"full time result": "Resultado final", "draw": "Empate"}
    return a["jogo"], traduz.get(escolha.lower(), escolha), traduz.get(mercado.lower(), mercado) or "—"


def predict(a):
    jogo, aposta, mercado = polymarket(dict(a, evento=None))
    if m := re.match(r"Will (.+?) win on", a["jogo"], re.I):
        jogo = f'{m.group(1)} ({a.get("data_jogo", "")[8:10]}/{a.get("data_jogo", "")[5:7]})' if a.get("data_jogo") else m.group(1)
    return jogo, aposta, mercado


_OT_MERCADOS = {"winner": "Vencedor", "handicap": "Handicap", "total": "Total", "double chance": "Dupla chance",
               "both teams to score": "Ambas marcam", "draw no bet": "Empate anula", "corners": "Escanteios"}


def overtime(a):
    m = a.get("mercado") or "—"
    for en, pt in _OT_MERCADOS.items():
        if m.lower().startswith(en):
            m = pt + m[len(en):]
            break
    else:
        m = traduz_prop(m)  # props de jogador: "Points" -> "Pontos"
    return a.get("jogo"), (a.get("escolha") or "").replace(" · ", " "), m


def quatro_casters(a):
    escolha = a.get("escolha_pura") or a.get("escolha")
    # prop da lista: "Jock Landale (Rebounds) Over 3.5" -> "Jock Landale Over 3.5" / Rebotes
    m = re.match(r"(.+?)\s*\(([^)]+)\)\s*(.*)$", escolha or "")
    if m:
        return a.get("jogo"), f"{m.group(1)} {m.group(3)}".strip(), traduz_prop(m.group(2))
    return a.get("jogo"), escolha, a.get("mercado") or "—"


def cloudbet(a):
    """"ATL Hawks × CLE Cavaliers" | mercado "Aaron Wiggins Total Rebounds" + escolha "Over 2.5"
    -> "Aaron Wiggins Over 2.5" / Rebotes."""
    jogo = re.sub(r"^[A-Z]{2,3}\s+", "", (a.get("jogo") or "").split(" × ")[0])
    if " × " in (a.get("jogo") or ""):
        jogo = f'{jogo} x {re.sub(r"^[A-Z]{2,3}\s+", "", a["jogo"].split(" × ")[1])}'
    m = re.match(r"(.+?)\s+(Total\s+)?(Points?|Rebounds|Assists|Three|3|Steals|Blocks|Turnovers|Shots|Goals|Saves|"
                 r"Passing|Rushing|Receiving|Receptions)(.*)$", a.get("mercado") or "", re.I)
    if m:
        prop = re.sub(r"\s+and\s+", " + ", f"{m.group(3)}{m.group(4)}", flags=re.I)  # "Points and Rebounds"
        return jogo, f'{m.group(1)} {a.get("escolha") or ""}'.strip(), traduz_prop(prop)
    return jogo, a.get("escolha"), a.get("mercado") or "—"


PROPS_EN = [(r"3[- ]?point|three[- ]?pointers?|threes|3pt", "Cestas de 3 pontos"), (r"rebound", "Rebotes"), (r"assist", "Assistências"),
            (r"points?\b", "Pontos"), (r"steal", "Roubos de bola"), (r"block", "Tocos"), (r"strikeout", "Strikeouts"),
            (r"shots? on (goal|target)", "Chutes a gol"), (r"saves?\b", "Defesas")]


def traduz_prop(texto):
    if "+" in (texto or ""):  # "Points + Assists" -> "Pontos + Assistências"
        return " + ".join(traduz_prop(p.strip()) for p in texto.split("+"))
    for padrao, pt in PROPS_EN:
        if re.search(padrao, texto or "", re.I):
            return pt
    return texto


def jogador_da_tip(aposta, tip_mercado):
    """Aposta "Over 1.5" + tip "Andrew Nembhard mais de 1.5 - 3 Point FG" -> ("Andrew Nembhard Over 1.5", "3 Point FG").
    Só quando a linha e o lado (mais = Over, menos = Under) batem; senão None."""
    m = re.fullmatch(r"(Over|Under)\s+(\d+(?:\.\d+)?)", (aposta or "").strip(), re.I)
    t = re.match(r"(.+?)\s+(mais|menos)\s+de\s+(\d+(?:[.,]\d+)?)\s*-\s*(.+)$", (tip_mercado or "").strip(), re.I)
    if not m or not t:
        return None
    lado = "Over" if t.group(2).lower() == "mais" else "Under"
    if lado.lower() != m.group(1).lower() or float(t.group(3).replace(",", ".")) != float(m.group(2)):
        return None
    return f"{t.group(1)} {lado} {m.group(2)}", traduz_prop(t.group(4).strip())


def exibir(a):
    """Devolve (jogo, aposta, mercado) para mostrar no painel."""
    try:
        f = {"Kalshi": kalshi, "Polymarket": polymarket, "Sx.bet": sxbet, "Bookmaker": bookmaker, "Predict": predict,
             "Overtime": overtime, "4casters": quatro_casters, "Cloudbet": cloudbet}.get(a.get("casa"))
        if f:
            return f(a)
    except Exception:
        pass
    return a.get("jogo"), a.get("escolha"), "—"


# ---------------- classificação para a aba Análise ----------------
ESPORTE_POR_CODIGO = [  # (trecho no código do mercado da casa, esporte)
    (("nfl", "ncaaf", "cfb"), "Futebol Americano"), (("wnba", "nba", "ncaab", "basket"), "Basquete"),
    (("mlb", "baseball"), "Beisebol"), (("nhl", "hockey"), "Hóquei"), (("atp", "wta", "tennis"), "Tênis"),
    (("ufc", "mma", "dwcs", "boxing"), "MMA / Luta"),
    (("cs2", "csgo", "counter", "dota", "lol", "valorant", "val-", "esport"), "eSports"),
    (("election", "elec", "politic", "president", "chamber"), "Política"),
    (("soccer", "fifa", "uefa", "unl", "afcq", "afcon", "concacaf", "conmebol", "intlfriendly", "ucl", "epl",
      "laliga", "seriea", "bundes", "ligue", "mls", "usl", "liga", "copa", "cup", "football"), "Futebol"),
]
ESPORTE_TIP = {"futebol": "Futebol", "futebol americano": "Futebol Americano", "basquete": "Basquete",
               "beisebol": "Beisebol", "hóquei": "Hóquei", "hoquei": "Hóquei", "tênis": "Tênis", "tenis": "Tênis",
               "mma": "MMA / Luta", "esports": "eSports", "e-sports": "eSports"}


def esporte(a, esporte_da_tip=None):
    """Esporte da aposta: pela tip, pela casa (Sx informa) ou pelo código do mercado."""
    if esporte_da_tip and esporte_da_tip.lower() in ESPORTE_TIP:
        return ESPORTE_TIP[esporte_da_tip.lower()]
    sx = (a.get("esporte") or "").lower()
    sx_map = {"soccer": "Futebol", "football": "Futebol Americano", "american football": "Futebol Americano",
              "basketball": "Basquete", "baseball": "Beisebol", "hockey": "Hóquei", "tennis": "Tênis", "mma": "MMA / Luta",
              "esports": "eSports", "fighting": "MMA / Luta", "volleyball": "Vôlei", "handball": "Handebol"}
    if sx in sx_map:
        return sx_map[sx]
    codigo = " ".join(str(a.get(k) or "") for k in ("evento_slug", "ticker", "id", "jogo", "evento", "liga")).lower()
    for trechos, nome in ESPORTE_POR_CODIGO:
        if any(t in codigo for t in trechos):
            return nome
    return "Outros"


def grupo_mercado(mercado, aposta=""):
    """Tipo de mercado em poucas categorias: Handicap, Total, Vencedor, Ambas marcam, Jogador, Escanteios, Outros."""
    m = (mercado or "").lower()
    if "escanteio" in m:
        return "Escanteios"
    if "ambas" in m:
        return "Ambas marcam"
    if "handicap" in m:
        return "Handicap"
    if m.startswith("total") or "corrida no 1º" in m:
        return "Total (gols/pontos)"
    if any(k in m for k in ("vencedor", "resultado final")):
        return "Vencedor / Resultado"
    if any(k in m for k in ("jogador", "pontos", "recepç", "touchdown", "cestas", "assist", "rebote", "marcador",
                            "corridas cedidas", "tentativas", "jardas", "strikeout", "rebatida")):
        return "Jogador (props)"
    return "Outros"
