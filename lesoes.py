"""
Lesões da NBA lidas do canal do Telegram @NBAInjuries (2ª fonte, junto com a ESPN):
  - "INJURY REPORT" (foto, ~1x por dia): tabela PROBABLE | QUESTIONABLE | DOUBTFUL | OUT com os jogadores da noite;
  - notícias em texto: "❌Jaylen Brown OUT" / "❌Chet Holmgren (Thunder) OUT 8-10 weeks".
2º canal @nba_injurynews (Hoops Injury & Lineup News): "🚫 Joel #Embiid (injury management) listed out Saturday.",
  "❓ Jaylen Brown (knee) listed questionable", "✅️ Lauri Markkanen (wrist) available to play", lista do dia
  ("Injuries 10/31 / #Jazz / ❓ Lauri Markkanen - Questionable") e escalação ("✅ 5️⃣ Lineup: #Jazz will start #George, ...").
Guarda em lesoes_canal.json: {"relatorio": {"data", "jogadores": {nome: status}}, "noticias": [{data, nome, status, texto, canal}],
"escalacoes": [{data, time, nomes, canal}]}. Status: out / doubtful / questionable / probable / disponivel / titular.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

CANAL = "NBAInjuries"
CANAIS = {"NBAInjuries": "NBA Injuries", "nba_injurynews": "Injury News"}  # canal -> nome curto que aparece no aviso
ARQ = Path(__file__).with_name("lesoes_canal.json")
COLUNAS = ("probable", "questionable", "doubtful", "out")


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"relatorio": None, "noticias": []}


def _gravar(d):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARQ)


def ler_relatorio(caminho):
    """{nome: status} da tabela do INJURY REPORT. As colunas saem da posição dos títulos (PROBABLE, QUESTIONABLE...)."""
    from PIL import Image
    import pytesseract
    im = Image.open(caminho).convert("RGB")
    w, h = im.size
    topo = im.crop((0, 0, w, int(h * 0.12))).resize((w * 2, int(h * 0.12) * 2))
    d = pytesseract.image_to_data(topo, lang="eng", config="--psm 11", output_type=pytesseract.Output.DICT)
    centros, base = {}, 0
    for i, p in enumerate(d["text"]):
        p = re.sub(r"[^a-z]", "", p.lower())
        if p in COLUNAS:
            centros[p] = (d["left"][i] + d["width"][i] / 2) / 2
            base = max(base, (d["top"][i] + d["height"][i]) / 2)
    if len(centros) != 4:
        return {}
    xs = [centros[c] for c in COLUNAS]
    meio = [(xs[i] + xs[i + 1]) / 2 for i in range(3)]
    bordas = [xs[0] - (meio[0] - xs[0]), *meio, w]
    jogadores = {}
    for i, status in enumerate(COLUNAS):
        col = im.crop((int(bordas[i]) + 3, int(base) + 15, int(bordas[i + 1]) - 3, h))
        col = col.resize((col.width * 3, col.height * 3))
        for linha in pytesseract.image_to_string(col, lang="eng", config="--psm 6").splitlines():
            nome = re.sub(r"[^A-Za-zÀ-ÿ.' -]", "", linha).strip(" .-")
            nome = re.sub(r"\s[Il1]{2,3}$", lambda m: " " + "I" * (len(m.group(0)) - 1), nome)  # "Williams Il" = III
            if re.fullmatch(r"[A-ZÀ-Ý][\wÀ-ÿ.'-]+(?: [A-ZÀ-Ý][\wÀ-ÿ.'-]+){1,3}", nome):
                jogadores[nome] = status
    return jogadores


NOME = r"([A-Z][\w.'-]+(?: [A-Z][\w.'-]+){1,3})"


def _status(st):
    st = st.lower()
    if re.search(r"\bout\b|miss", st):
        return "out"
    if re.search(r"available|not listed|expected to play|on track to play|cleared|will play|active", st):
        return "disponivel"
    if re.search(r"\bgtd\b|game.time decision", st):
        return "questionable"
    return next((s for s in ("doubtful", "questionable", "probable") if s in st), None)


def ler_noticias(texto):
    """[(nome, status)] de uma mensagem dos canais (notícia de 1 jogador ou a lista do dia, uma linha por jogador)."""
    texto = re.split(r"#Ad\b|\bAd \|", texto or "")[0].replace("#", "")
    achados = []
    # lista do dia: "❓ Lauri Markkanen - Questionable" / "🚫 Ja Morant - Out"
    for m in re.finditer(NOME + r" - (Out|Questionable|Doubtful|Probable|Available)\b", texto):
        achados.append((m.group(1), _status(m.group(2))))
    if achados:
        return achados
    t = " ".join(texto.split())
    # 20/11 @nba_injurynews: "✅ De'Andre Hunter (hip) - AVAILABLE for Friday (injury report)." / "🚫 X (knee) - OUT
    # Saturday" (o leitor só conhecia "X (knee) listed out"; o Hunter liberado não virou aviso)
    if m := re.search(NOME + r"\s*(?:\([^)]{2,40}\))?\s*[-–—:]\s*(?i:(OUT|ruled out|QUESTIONABLE|DOUBTFUL|PROBABLE|AVAILABLE|GTD|"
                      r"game[- ]time decision|will play|expected to play|cleared))\b", t):
        if st := _status(m.group(2)):
            return [(m.group(1), st)]
    if re.search(r"\bLineup\b|will start", t, re.I):
        return []  # escalação: vai por ler_escalacao
    padrao = NOME + (r"\s*(?:\([^)]{2,40}\))?\s*(?i:(?:is |has been |was |listed |remains |downgraded to |upgraded to |to )*"
                     r"(OUT|ruled out|miss|questionable|doubtful|probable|available|not listed|expected to play|on track to play))\b")
    if (m := re.search(padrao, t)) and (st := _status(m.group(2))):
        return [(m.group(1), st)]
    return []


def ler_noticia(texto):
    """(nome, status) do 1º jogador da mensagem."""
    r = ler_noticias(texto)
    return r[0] if r else None


def ler_escalacao(texto):
    """(time, [5 nomes]) de "✅ 5️⃣ Lineup: #Jazz will start #George, Peterson, Bailey, Markkanen, Hayes on Saturday."."""
    t = " ".join(re.split(r"#Ad\b|\bAd \|", texto or "")[0].replace("#", "").split())
    if m := re.search(r"Lineup:\s*([A-Z][\w.' ]{1,25}?) will start (.+?) on \w+day\b", t):
        nomes = [n.strip() for n in re.split(r",\s*|\s+and\s+", m.group(2)) if n.strip()]
        if len(nomes) == 5:
            return m.group(1).strip(), nomes
    if m := re.search(r"([A-Z][\w.' ]{1,25}?) starters\s*\((\w+day)\)\s*:\s*(.+)$", t):
        nomes = [n.strip(" .") for n in re.split(r"\s*[·•,]\s*", m.group(3)) if n.strip(" .")]
        if len(nomes) == 5:
            return m.group(1).strip(), nomes
    return None


def guardar_relatorio(data, jogadores):
    d = _ler()
    d["relatorio"] = {"data": data, "jogadores": jogadores}
    _gravar(d)


def guardar_noticia(data, texto, canal=CANAL):
    """Guarda as notícias/escalação da mensagem. Devolve o que entrou de novo (lista vazia = nada)."""
    novos = ler_noticias(texto)
    esc = ler_escalacao(texto)
    if not novos and not esc:
        return []
    d = _ler()
    limite = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    d["noticias"] = [n for n in d["noticias"] if n["data"] >= limite]
    d["escalacoes"] = [e for e in d.get("escalacoes") or [] if e["data"] >= limite]
    novos = [r for r in novos if not any(n["data"] == data and n["nome"] == r[0] for n in d["noticias"])]
    # "listed out for Sunday": vale para o jogo de domingo, não para o de hoje
    dia = (re.search(r"\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b", texto) or [None, None])[1]
    d["noticias"] += [{"data": data, "nome": n, "status": s, "texto": texto[:300], "canal": canal, "dia": dia} for n, s in novos]
    if esc and not any(e["data"] == data and e["time"] == esc[0] for e in d["escalacoes"]):
        d["escalacoes"].append({"data": data, "time": esc[0], "nomes": esc[1], "canal": canal, "dia": dia})
        novos.append((esc[0], "titular"))
    if novos:
        _gravar(d)
    return novos


def status_canal(mesmo_nome, jogador, times=None, dia=None):
    """(nome, status, data, canal) mais recente dos canais para o jogador (relatório de até 20 h; notícia/escalação de
    até 16 h: "OUT" de ontem à noite era do jogo de ontem). Escalação só tem sobrenome: conta só se o time é do jogo."""
    d = _ler()
    agora = datetime.now(timezone.utc)
    achados = []
    rel = d.get("relatorio") or {}
    if rel.get("data") and agora - datetime.fromisoformat(rel["data"]) < timedelta(hours=20):
        achados += [(n, s, rel["data"], CANAIS[CANAL]) for n, s in rel["jogadores"].items() if mesmo_nome(jogador, n)]
    achados += [(n["nome"], n["status"], n["data"], CANAIS.get(n.get("canal"), CANAIS[CANAL])) for n in d["noticias"]
                if agora - datetime.fromisoformat(n["data"]) < timedelta(hours=16) and mesmo_nome(jogador, n["nome"])
                and not (dia and n.get("dia") and n["dia"] != dia)]
    if len({re.sub(r"\s+(?:Jr\.?|Sr\.?|I{2,3}|IV)$", "", a[0]) for a in achados}) > 1:
        return None  # dois jogadores diferentes com o mesmo nome curto: sem certeza
    nome = achados[0][0] if achados else jogador
    for e in d.get("escalacoes") or []:
        if agora - datetime.fromisoformat(e["data"]) < timedelta(hours=16) and times and \
                not (dia and e.get("dia") and e["dia"] != dia) and \
                any(e["time"].lower() in (x or "").lower() for x in times) and \
                any(mesmo_nome(jogador, n) for n in e["nomes"]):
            achados.append((nome, "titular", e["data"], CANAIS.get(e.get("canal"), "")))
    if not achados:
        return None
    return max(achados, key=lambda a: a[2])
