"""👍 do dono num post do canal Peixe Esperto - Águas Profundas -> aposta no Cúpula Track (pedido 09/12/2026).

O cupula.py (conta do dono) olha a cada minuto os últimos posts do canal e passa para cá os que têm a reação 👍 DELE
(curtidas()). Post curtido = aposta pendente no Track do dono com a casa, o jogo, o mercado, a odd e a stake do post
("🛑 2,17%" = 2,17u; unidade do dono = a do Track, R$50 desde 16/12/2026). A conferência automática vem da leitura do texto (track_print, igual às
apostas planilhadas antes de o mercado ser ensinado). Tirou o 👍 e a aposta ainda está pendente -> exclui.
"""
import json
import logging
import re
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQ = PASTA / "aguas_curtidas.json"  # {nº do post: nº da aposta no Track}
# 23/12 (dono: "sempre que pegar as apostas da Cocobet e Botaficha dos grupos do peixe, dê LIKE"): o robô de apostas
# (/opt/robo/coco_ponte.py) já planilha a aposta e depois dá o 👍; ele anota o post aqui -> esse 👍 NÃO vira outra aposta
ROBO = Path("/opt/robo/coco_curtidas.json")  # {"<canal>:<nº do post>": ...}
CANAL_AGUAS = -1002455542600


def _do_robo(pid, prefixo=""):
    try:
        return f"{prefixo or f'{CANAL_AGUAS}:'}{pid}" in json.loads(ROBO.read_text(encoding="utf-8"))
    except Exception:
        return False
DONO = "1358662817"
TIPSTER = "Peixe Águas"
BRT = timezone(timedelta(hours=-3))
log = logging.getLogger("aguas_like")
_trava = threading.Lock()

ESPORTES = {"futebol": "soccer", "basquete": "basketball", "volei": "volleyball", "tenis": "tennis",
            "hoquei no gelo": "hockey", "hoquei": "hockey", "futebol americano": "football", "beisebol": "baseball",
            "handebol": "handball", "tenis de mesa": "table_tennis", "esports": "esports", "e-sports": "esports",
            "mma": "mma", "boxe": "boxing", "dardos": "darts", "snooker": "snooker", "futsal": "futsal"}


def _sem_acento(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def _num(s):
    return float(str(s).replace(",", "."))


def _aporte(texto):
    # Caçador concatena a tip aberta e o post, nessa ordem. Vale o último
    # campo 💰, nunca a porcentagem total nem os números da explicação.
    jogos = list(re.finditer(r"^[ \t]*🆚[^\n]*", texto, re.M))
    if len(jogos) > 1:
        texto = texto[jogos[-1].end():]
    campos = re.findall(r"^[^\S\n]*💰\ufe0f?[ \t]*:?[ \t]*(.*)$", texto, re.M)
    if not campos:
        return None
    campo = campos[-1].strip()
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:u|%)", campo, re.I)
    if m:
        return _num(m.group(1))
    # Águas também informa US$ ... (R$ ...). A unidade do canal é R$100.
    m = re.fullmatch(r"(?:US\$\s*[\d.,]+\s*\(\s*R\$\s*([\d.]+,\d{2})\s*\)|R\$\s*([\d.]+,\d{2}))", campo, re.I)
    if m:
        valor = m.group(1) or m.group(2)
        if re.fullmatch(r"(?:\d+|\d{1,3}(?:\.\d{3})+),\d{2}", valor):
            return _num(valor.replace(".", "")) / 100
    return None


def ler(texto):
    """Post do Águas (ou tip aberta do Caçador + o post) -> {casa, jogo, esporte, aposta, mercado, odd, unidades, inicio,
    link} ou None (não é tip)."""
    if not texto:
        return None
    aporte = re.search(r"\baporte\b", texto, re.I)
    if not aporte and not (re.search(r"limite da aposta", texto, re.I) or re.search(r"^\W*\d+(?:[.,]\d+)?\s*u\s*$", texto, re.M)):
        return None
    linhas = [re.sub(r"^[^\wÀ-ú(]+", "", l).strip() for l in texto.splitlines()]
    linhas = [l for l in linhas if l]
    # o jogo é a 1ª linha com " x "; a casa vem antes dela (09/12: "SOBRECARGA" no topo empurrava tudo uma linha)
    j = next((n for n, l in enumerate(linhas) if re.search(r"\s(?:x|vs\.?)\s", l, re.I)), None)
    if j is None or j < 1 or len(linhas) < j + 4:
        return None
    casa, jogo, esporte, pick = linhas[j - 1], linhas[j], linhas[j + 1], linhas[j + 2]
    odd = next((_num(l) for l in linhas[j + 3:j + 7] if re.fullmatch(r"\d+(?:[.,]\d+)?", l)), None)
    # stake: "🛑 2,17%" (Águas) ou "💰 1,25u" (Caçador: vale o u do post)
    if aporte:
        pct = _aporte(texto)
    else:
        pct = next((_num(m.group(1)) for l in linhas if (m := re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*u", l, re.I))), None) or \
            next((_num(m.group(1)) for l in linhas if (m := re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*%", l))), None)
    if " - " not in pick:
        return None
    if not odd or not pct:
        return None
    sel, _, merc = pick.partition(" - ")
    inicio = None
    if m := re.search(r"(\d{2})/(\d{2})/(\d{4})\s+(\d{1,2})h(\d{2})", texto):
        inicio = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), int(m.group(4)), int(m.group(5)),
                          tzinfo=BRT).isoformat()
    link = next((l for l in linhas if l.startswith("http")), None)
    jogos, sels, mercs = (re.split(r"\s+/\s+", x.strip()) for x in (jogo, sel, merc))
    if len(jogos) > 1 and len(sels) == len(jogos) and len(mercs) == 1:
        mercs = mercs * len(jogos)  # 20/12 (sobrecarga CopaWin): "Sim / Sim - Ambas marcam" = mesmo mercado nas pernas
    if len(jogos) > 1 and not (len(jogos) == len(sels) == len(mercs)):
        # 11/12 (MyStake no Caçador): cada perna completa, "sel A - merc A - 1º tempo / sel B - merc B"
        pernas = re.split(r"\s+/\s+", pick.strip())
        if len(pernas) != len(jogos) or not all(" - " in x for x in pernas):
            return None
        sels = [x.partition(" - ")[0] for x in pernas]
        mercs = [x.partition(" - ")[2] for x in pernas]
    if len(jogos) > 1:  # múltipla: "Jogo A / Jogo B" + "sel A / sel B - merc A / merc B"
        sel = " / ".join(f"{s} ({m}, {g})" for g, s, m in zip(jogos, sels, mercs))
        merc = f"Múltipla ({len(jogos)} seleções)"
    return {"casa": re.sub(r"\.(?:com|io|bet|net)$", "", casa, flags=re.I).strip(), "jogo": re.sub(r"\s+vs\.?\s+", " x ", jogo),
            "esporte": ESPORTES.get(_sem_acento(esporte), "soccer" if "futebol" in _sem_acento(esporte) else None),
            "aposta": sel.strip(), "mercado": merc.strip() or sel.strip(), "odd": odd, "unidades": pct,
            "inicio": inicio, "link": link}


def _casa_do_track(d, nome):
    """"Stake" -> como a casa está escrita no Track do dono ("Stake", "BR365"...)."""
    s = re.sub(r"[^a-z0-9]", "", nome.lower())
    for b in d["apostas"].values():
        c = b.get("casa") or ""
        if b.get("usuario") == DONO and re.sub(r"[^a-z0-9]", "", c.lower()) == s:
            return c
    return nome


def _ler_arq():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar_arq(x):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQ)


def _criar(post_id, texto, link_post, tipster=TIPSTER):
    import track as T
    p = ler(texto)
    if not p:
        log.info(f"Águas 👍 post {post_id}: não entendi o post, não planilhei")
        return None
    with T._trava:
        d = T._ler()
        us = d["usuarios"].get(DONO) or {}
        unidade = float(us.get("unidade") or 50)
        tipster = T.nome_tipster(us, tipster)  # nome no padrão do dono ("Caçador Futebol" -> "Cac fut")
        b = {"usuario": DONO, "tip": None, "origem": "peixe", "criada": T._agora(), "mao": ["valor"], "status": "pendente",
             "unidade": unidade, "jogo": p["jogo"], "mercado": p["mercado"], "aposta": p["aposta"],
             "descricao": f"{p['mercado']}: {p['aposta']}", "tipster": tipster, "casa": _casa_do_track(d, p["casa"]),
             "odd": p["odd"], "valor": round(p["unidades"] * unidade, 2), "inicio": p["inicio"], "esporte": p["esporte"],
             "link_post": link_post, "aguas_post": post_id}
        d["seq"] += 1
        i = str(d["seq"])
        d["apostas"][i] = b
        T._gravar(d)
        T._recibo(d, i)
        T._gravar(d)
    log.info(f"{tipster} 👍 post {post_id} -> aposta {i}: {b['descricao']} @{b['odd']} {p['unidades']:g}u ({b['casa']})")
    try:  # conferência automática: leitura pelo texto (Claude)
        import track_print as P
        lt = P.leitura_pelo_texto(b)
        if lt:
            if p["inicio"]:
                lt["inicio"] = p["inicio"]
            with T._trava:
                d = T._ler()
                if i in d["apostas"]:
                    d["apostas"][i]["leitura"] = lt
                    T._gravar(d)
            P._data_depois(i)  # liga ao jogo nas fontes (vinculo): aparece no ao vivo do painel
        else:
            log.info(f"Águas 👍 aposta {i}: mercado sem conferência automática ({b['mercado']})")
    except Exception as ex:
        log.error(f"Águas 👍 aposta {i}: leitura falhou ({type(ex).__name__}: {ex})")
    return i


def _excluir(i):
    import track as T
    with T._trava:
        d = T._ler()
        b = d["apostas"].get(i)
        if not b or b.get("excluida") or b["status"] != "pendente":
            return
        b["excluida"] = T._agora()
        if b.get("msg"):
            T._recibo(d, i)
        T._gravar(d)
    log.info(f"Águas 👍 tirado -> aposta {i} excluída")


def chave(pid, prefixo=""):
    return f"{prefixo}{pid}"  # Águas: só o nº (como desde o começo); Caçador: "<canal>:<nº>"


def falta(pid, prefixo=""):
    """Post curtido que ainda não virou aposta (o Caçador só abre a tip nesse caso)."""
    feitas = _ler_arq()
    return f"_inicio{prefixo}" in feitas and chave(pid, prefixo) not in feitas and not _do_robo(pid, prefixo)


def curtidas(posts, link_de, tipster=TIPSTER, prefixo=""):
    """posts = {nº do post: (texto, curtido pelo dono?)} dos últimos posts do canal. Cria/exclui as apostas."""
    with _trava:
        feitas = _ler_arq()
        if feitas and not prefixo:
            feitas.setdefault("_inicio", True)  # (Águas já ligado antes do marcador existir)
        if f"_inicio{prefixo}" not in feitas:  # 1ª vez: os 👍 que já existiam não viram aposta (podem já estar planilhados)
            feitas.update({chave(p, prefixo): "" for p, (_, c) in posts.items() if c}, **{f"_inicio{prefixo}": True})
            _gravar_arq(feitas)
            log.info(f"{tipster} 👍: começando; {sum(1 for _, c in posts.values() if c)} curtidas antigas ignoradas")
            return
        mudou = False
        for pid, (texto, curtido) in sorted(posts.items()):
            k = chave(pid, prefixo)
            if curtido and k not in feitas:
                if _do_robo(pid, prefixo):   # 23/12: o robô pegou e curtiu; a aposta já está no Track
                    feitas[k] = "robo"
                    mudou = True
                    continue
                if not texto:  # (Caçador: a tip não abriu agora; tenta no próximo minuto)
                    continue
                i = _criar(pid, texto, link_de(pid), tipster)
                feitas[k] = i or "nao_entendi"
                mudou = True
            elif not curtido and k in feitas and feitas[k] != "robo":   # 26/12: aposta do robô nunca sai por falta de 👍
                if feitas[k] and feitas[k] not in ("nao_entendi", "robo"):
                    _excluir(feitas[k])
                feitas.pop(k)
                mudou = True
        if mudou:
            _gravar_arq(feitas)
