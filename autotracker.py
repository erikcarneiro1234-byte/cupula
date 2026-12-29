"""AutoTracker (autotracker.app.br): superodds de várias casas. Posta as da 99play no tópico Envios Cúpula.
Token JWT em AUTOTRACKER_TOKEN (vence a cada 24h). Como pegar o token: docs/memoria/autotracker.md.
Só MOSTRA/avisa — nunca aposta."""
import html
import json
import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
from pathlib import Path

import cupula
import seguro

log = logging.getLogger("autotracker")
API = "https://api.autotracker.app.br/oportunidades"
API_OP = "https://api.autotracker.app.br/oportunidades"  # feed completo de EV+ (o que o OddsCup mostra)
LOGO = "https://www.autotracker.app.br/casas"            # logo de cada casa/sharp: /casas/<slug>.png
TOPICO_ENVIOS = 53  # tópico "Envios Cúpula" do grupo
ODD_MAX = 2.0  # só posta superodd de odd BAIXA (as boas: ~1,5). Odd alta (combos 3+) não é o que o Erik quer
GOLDEN_MIN = 0.11  # 03/12 (2ª): Golden Boost (+27..31%) e SUPER ODD (+11..14%: Fulham marca 1,53->1,70; Peñarol +0,5 1,32->1,50). turbinadas comuns +2..10% ficam fora
AUMENTO_MIN_EV = 0.03  # 07/12: aumento de 3% a 11% só posta com justa confirmando EV+ (ver _boa)
                   # (1,66->1,73): o Erik não quer essas (03/12). O feed não diz qual é qual: vale o tamanho do aumento
ANTES_MIN = 5  # jogo a menos de 5 min do início não entra (a casa já está fechando)
# --- Confiança: o que faz uma aposta ser "apostável sem conferir" (02/12) ---
EV_MAX = 0.10       # EV acima disso quase sempre é linha errada/limite baixo, não valor de verdade
SHARPS_MIN = 2      # casas sharp DE VERDADE (fora mercado de previsão) pra confiar na justa
CONF_MIN = 1        # confiança 0 = o próprio AutoTracker não confia; fica fora do padrão
FRESCOR_H = 6       # oferta vista há mais de X h: o preço provavelmente já foi embora
STAKE_MAX = None    # sem teto (03/12: o Erik quer ver o stake cheio; odd bugada já sai do "só confiáveis" pelo EV_MAX)
PINNA_LIMITE_MIN = 500  # 16/12 (dono): MAX da Pinnacle abaixo disso (vermelho no AutoTracker) = pouca liquidez, não confiar


def limite_pinnacle(i):
    """MAX da Pinnacle na oportunidade do feed (US$) ou None."""
    for s in i.get("sharps") or []:
        if _e_pinnacle(s.get("nome")) and s.get("limite") is not None:
            try:
                return float(s["limite"])
            except (TypeError, ValueError):
                return None
    return None


PREVISAO = ("polymarket", "kalshi", "prophet", "novig")  # mercados de previsão: linha fina, inflam o EV
ARQ = cupula.PASTA / "autotracker_99play.json"
EMOJI = {"futebol": "⚽", "basquete": "🏀", "hoquei": "🏒", "tenis": "🎾", "volei": "🏐", "fut_americano": "🏈"}
# esporte do feed -> esporte que o leitor/liquidação usam (o feed é autoritativo: sabe o esporte)
_ESP = {"futebol": "soccer", "basquete": "basketball", "hoquei": "hockey", "tenis": "tennis", "volei": "volleyball",
        "beisebol": "baseball", "fut_americano": "football", "tenis_mesa": "tennis", "esports": "esports"}

_cache = {"quando": 0.0, "ofertas": None}
_cache_op = {"quando": 0.0, "dados": None}
_ultima_rodada = [0.0]   # posta no máximo a cada 60 s
_aviso_token = [0.0]     # avisa token vencido no máx. 1x por hora (03/12: antes 3 h)
_aviso_vence = [None]    # validade do token que já ganhou o aviso "vence em 1 h"


class TokenVencido(Exception):
    pass


ARQ_TOKEN = cupula.PASTA / "autotracker_token.txt"  # 03/12: token novo pelo favorito do Chrome (fora do .env)
ARQ_CHAVE = cupula.PASTA / "autotracker_chave.txt"  # senha do favorito (só o servidor e o favorito do dono têm)


def _token():
    try:
        t = ARQ_TOKEN.read_text().strip()
        if t:
            return t
    except OSError:
        pass
    return cupula._env("AUTOTRACKER_TOKEN")


def validade_token(t=None):
    """Quando o token vence (datetime UTC, do campo exp do JWT) ou None."""
    import base64
    try:
        meio = (t or _token()).split(".")[1]
        exp = json.loads(base64.urlsafe_b64decode(meio + "=" * (-len(meio) % 4))).get("exp")
        return datetime.fromtimestamp(exp, timezone.utc) if exp else None
    except Exception:
        return None


def trocar_token(t):
    """Token novo (vindo do favorito): testa no AutoTracker e, se funcionar, guarda. Devolve a validade (datetime UTC)."""
    import os
    t = (t or "").strip()
    if not re.fullmatch(r"eyJ[\w-]+\.[\w-]+\.[\w-]+", t) or len(t) > 4000:
        raise ValueError("isso não parece um token do AutoTracker")
    r = requests.get(f"{API}/superodds", timeout=30, headers={
        "accept": "application/json", "authorization": f"Bearer {t}", "origin": "https://www.autotracker.app.br",
        "referer": "https://www.autotracker.app.br/", "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/157.0.0.0"})
    if r.status_code != 200:
        raise ValueError(f"o AutoTracker recusou esse token ({r.status_code}): entre de novo no site e toque outra vez")
    tmp = ARQ_TOKEN.with_suffix(".tmp")
    tmp.write_text(t)
    os.chmod(tmp, 0o600)
    tmp.replace(ARQ_TOKEN)
    _cache["ofertas"], _aviso_token[0], _aviso_vence[0] = None, 0.0, None
    log.info(f"AutoTracker: token novo pelo favorito, vale até {validade_token(t)}")
    return validade_token(t)


def _req(url, timeout=30):
    t = _token()
    if not t:
        raise TokenVencido("sem AUTOTRACKER_TOKEN")
    r = requests.get(url, timeout=timeout, headers={
        "accept": "application/json",
        "authorization": f"Bearer {t}",
        "origin": "https://www.autotracker.app.br",
        "referer": "https://www.autotracker.app.br/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/157.0.0.0"})
    if r.status_code in (401, 403):
        raise TokenVencido(str(r.status_code))
    r.raise_for_status()
    return r.json()


def _get(endpoint):
    return _req(f"{API}/{endpoint}")


def superodds():
    """Todas as superodds no ar (cache de 60 s)."""
    if _cache["ofertas"] is not None and time.time() - _cache["quando"] < 60:
        return _cache["ofertas"]
    of = (_get("superodds") or {}).get("ofertas") or []
    _cache.update(quando=time.time(), ofertas=of)
    return of


def _iso(epoch):
    if not epoch:
        return None
    try:
        return datetime.fromtimestamp(float(epoch), timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError, OSError):
        return None


def _tendencia(t):
    """{'dp':..,'min':..} -> rótulo simples da direção da odd na casa."""
    dp = (t or {}).get("dp")
    if dp is None:
        return None
    if abs(dp) < 0.05:
        return "estável"
    return "subindo" if dp > 0 else "caindo"


def _previsao(nome):
    """Mercado de previsão (Polymarket/Kalshi/etc.): linha fina/parada, não conta como sharp forte."""
    n = (nome or "").lower()
    return any(p in n for p in PREVISAO)


def _e_pinnacle(nome):
    return "pinnacle" in (nome or "").lower()


def oportunidades():
    """Feed completo de EV+ do AutoTracker (cache de 12 s). ~20 MB, 5 mil itens."""
    if _cache_op["dados"] is not None and time.time() - _cache_op["quando"] < 12:
        return _cache_op["dados"]
    d = _req(API_OP, timeout=60)
    _cache_op.update(quando=time.time(), dados=d)
    return d


def linhas_painel():
    """Transforma o feed do AutoTracker nas linhas do OddsCup (layout AutoTracker). O painel recria a tela
    Oportunidades: casa com logo e odd, sharps de referência, justa/EV/stake — tudo calculado pelo AutoTracker."""
    d = oportunidades()
    agora = time.time()
    linhas, casas = [], {}
    for i in d.get("itens") or []:
        ev = i.get("ev")
        if ev is None or not i.get("inicio") or not i.get("odd"):
            continue
        try:
            ini_ts = datetime.fromisoformat(i["inicio"].replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            continue
        if ini_ts <= agora + ANTES_MIN * 60:
            continue
        casa = i.get("casa") or ""
        kelly = i.get("kelly_1_4")
        sharps = []
        for s in (i.get("sharps") or []):
            od = s.get("odd") or next((v for v in (s.get("odds") or {}).values() if v), None)
            if od or s.get("justa"):  # "estimada" (justa modelada) e sharp que só cotou o lado contrário também entram
                sharps.append({"nome": s.get("nome"), "odd": od, "justa": s.get("justa"),
                               "limite": s.get("limite"), "alt": s.get("alt"), "prev": _previsao(s.get("nome"))})
        sharps.sort(key=lambda s: (s["prev"], 0 if s.get("odd") else 1))  # sharp de verdade (e com odd) primeiro
        sharps = sharps[:6]

        # --- é confiável? (apostável sem conferir) ---
        bons = [s for s in sharps if not s["prev"]]  # sharps de verdade, fora mercado de previsão
        tem_pinn = bool(i.get("tem_pinnacle")) or any(_e_pinnacle(s["nome"]) for s in bons)
        conf = i.get("confianca")
        tend = _tendencia(i.get("tendencia"))
        visto_ts = i.get("t_soft") or i.get("desde")
        idade_h = (agora - float(visto_ts)) / 3600 if visto_ts else None
        stake_calc = round(kelly * 100, 2) if kelly else None
        stake_u = (min(stake_calc, STAKE_MAX) if STAKE_MAX else stake_calc) if stake_calc else None

        motivos = []  # por que NÃO é confiável (vazio = confiável)
        if ev <= 0:
            motivos.append("EV não positivo")
        if not tem_pinn:
            motivos.append("sem Pinnacle")
        if len(bons) < SHARPS_MIN:
            motivos.append(f"só {len(bons)} sharp" + ("s" if len(bons) != 1 else ""))
        if tend == "caindo":
            motivos.append("odd caindo")
        if conf is not None and conf < CONF_MIN:
            motivos.append("confiança 0")
        if ev > EV_MAX:
            motivos.append(f"EV {round(ev * 100)}% (alto demais)")
        if idade_h is not None and idade_h > FRESCOR_H:
            motivos.append("oferta velha")
        if i.get("suspeito"):
            motivos.append("suspeita")
        lim_p = limite_pinnacle(i)
        if lim_p is not None and lim_p < PINNA_LIMITE_MIN:
            motivos.append(f"Pinnacle MAX ${lim_p:g} (pouca liquidez)")
        confiavel = not motivos

        linhas.append({
            "ev": round(ev, 4), "jogo": i.get("jogo", ""), "liga": i.get("liga", ""), "esporte": i.get("esporte", ""),
            "inicio": i.get("inicio"), "aposta": i.get("aposta_sel") or i.get("mercado", ""), "mercado": i.get("aposta_top", ""),
            "casa": casa, "link": i.get("url"), "odd": i.get("odd"), "justa": i.get("justa"),
            "kelly": kelly, "stake_u": stake_u, "stake_calc": stake_calc,
            "sharps": sharps, "n_sharps": i.get("n_sharps") or len(sharps), "n_bons": len(bons),
            "tem_pinnacle": tem_pinn, "tendencia": tend, "confianca": conf, "suspeito": bool(i.get("suspeito")),
            "confiavel": confiavel, "motivos": motivos,
            "desde": _iso(i.get("desde")), "visto": _iso(i.get("t_soft") or i.get("desde")),
            "clv": round((i.get("retencao") or {}).get("clv"), 4) if (i.get("retencao") or {}).get("clv") is not None else None,
            "aba": "ev"})
        casas[casa] = casas.get(casa, 0) + 1
    linhas.sort(key=lambda l: -(l["ev"] if l["ev"] is not None else -9))
    return {"linhas": linhas[:4000], "casas": {k: {"ofertas": v} for k, v in casas.items()},
            "gerado": d.get("gerado"), "versao": d.get("versao"), "plano": d.get("plano")}


def _estado():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"vistas": {}, "iniciado": False}


def _salvar(e):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(e), encoding="utf-8")
    tmp.replace(ARQ)


def _od(x):
    try:
        return f"{float(x):.2f}".replace(".", ",")
    except (TypeError, ValueError):
        return "?"


def _ini(o):
    try:
        return datetime.fromisoformat(o["inicio"].replace("Z", "+00:00"))
    except Exception:
        return None


def _repetida(o, rec):
    """Tipsters da Cúpula (Lucxs/Lemos/2%...) que já mandaram ESTA MESMA aposta na janela de repetida. Se o leitor
    não entender o mercado, não avisa (melhor faltar aviso que avisar errado)."""
    try:
        import resultados as R
        novo = [t for p in (o.get("pernas") or []) if (t := R.entender(f"{o.get('jogo', '')} - {p.get('texto', '')}")).get("tipo")]
        if not novo:
            return []
        quem = []
        for tip in R._ler().get("tips", {}).values():
            if tip.get("tipster") and tip.get("recebida") and R._na_janela_repetida(tip, rec) \
                    and any(R._mesma_aposta(tip, n) for n in novo):
                quem.append((tip["tipster"], str(tip.get("msg_id") or "").split("#")[0], tip.get("casa"), tip.get("odd")))
        return list(dict.fromkeys(quem))  # 14/12: (tipster, nº da mensagem) -> botão que leva até ela
    except Exception as ex:
        log.error(f"AutoTracker: _repetida falhou ({type(ex).__name__}: {ex})")
        return []


# mercado da 99play -> código de stat (combos ANTES dos simples; o 1º que casar vale)
_STAT_99 = [
    (r"pts\s*-\s*reb\s*-\s*ast", "PRA"), (r"pts\s*-\s*reb", "PR"), (r"pts\s*-\s*ast", "PA"), (r"reb\s*-\s*ast", "RA"),
    (r"3\s*pt", "3PM"),  # 03/12: "Pts-Reb-Ast (incluindo Prorrogação)", "3pt conseguidos (...)"
    (r"pontos?\s*\+\s*rebotes?\s*\+\s*assist\w*", "PRA"), (r"pontos?\s*\+\s*rebotes?", "PR"),
    (r"pontos?\s*\+\s*assist\w*", "PA"), (r"rebotes?\s*\+\s*assist\w*|assist\w*\s*\+\s*rebotes?", "RA"),
    (r"assist\w*", "AST"), (r"rebot\w*|rebound", "REB"), (r"roub\w*|steal", "STL"),
    (r"bloqueio|toco|block", "BLK"), (r"cestas? de 3|arremessos? de 3|3\s*pont|3pm|triplo", "3PM"),
    (r"pontos?\b|points?", "PTS"), (r"\bgols?\b|goals?", "G"), (r"chutes?|shots?", "SOG")]


def _stat99(m):
    m = (m or "").lower()
    return next((c for rx, c in _STAT_99 if re.search(rx, m)), None)


def _lado99(w):
    w = (w or "").lower()
    if w.startswith(("mais", "over", "acima", "más", "+")):
        return "over"
    if w.startswith(("menos", "under", "abaixo", "-")):
        return "under"
    return None


def _dono99(nome, times):
    """Qual dos 2 times do jogo (do feed) é o do texto ("Peñarol" em "Liverpool-URU x Peñarol"); dúvida = None."""
    n = (nome or "").strip().lower()
    achados = [x for x in times if x.lower() == n or n in x.lower() or x.lower() in n]
    return achados[0] if len(achados) == 1 else None


def _sem_acento(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def _nl(s):
    """Texto normalizado p/ casar mercado: minúsculo, sem acento, sem '(incluindo prorrogação)', espaços simples."""
    s = _sem_acento(" ".join((s or "").split())).lower()
    s = re.sub(r"\(\s*(?:incl\w*\.?|inc\.?|including|com|c/)\s*(?:a\s+)?(?:prorroga\w*|ot|overtime|prol\w*|extra time)\s*\)", " ", s)
    s = re.sub(r"\b(?:incl\w*\.?|including)\s+(?:a\s+)?(?:prorroga\w*|ot|overtime)\b", " ", s)
    s = re.sub(r"\(\s*(?:tempo regulamentar|90 ?min\w*|regular time)\s*\)", " ", s)
    return " ".join(s.split())


_LADO_RX = r"(mais|acima|over|menos|abaixo|under|o|u)\b\.?\s*(?:de\s+|do\s+|que\s+)?([+-]?\d+(?:[.,]\d+)?)"
_SIM = ("sim", "yes", "s")
_NAO = ("nao", "no", "n")
# stats de jogador (normalizado, sem acento). Combos ANTES dos simples; futebol: chutes a gol antes de gol
_STAT_N = [
    (r"pts\.?\s*[-+/]\s*reb\.?\s*[-+/]\s*ast|pontos\s*\+\s*rebotes\s*\+\s*assist|points\s*\+\s*rebounds\s*\+\s*assists|\bpra\b", "PRA"),
    (r"pts\.?\s*[-+/]\s*reb|pontos\s*\+\s*rebotes|points\s*\+\s*rebounds", "PR"),
    (r"pts\.?\s*[-+/]\s*ast|pontos\s*\+\s*assist|points\s*\+\s*assists", "PA"),
    (r"reb\.?\s*[-+/]\s*ast|rebotes\s*\+\s*assist|assist\w*\s*\+\s*rebotes|rebounds\s*\+\s*assists", "RA"),
    # 22/12 (Poeltl "Tentativas de Lances Livres"): tentativas ANTES de pontos/3 pontos/faltas
    (r"turnovers?|perdas? de (?:bola|posse)|\btov\b", "TOV"),
    (r"tentativas? de lances? livres?|lances? livres? tentad|free throws? attempt", "FTA"),
    (r"lances? livres?|free throws?", "FTM"),
    (r"tentativas? de (?:arremess\w* de |cestas? de )?(?:3|tres) pontos|tentativas? de cestas? de 3|three point (?:field goals? )?attempt|3-point attempt", "3PA"),
    (r"tentativas? de arremess\w*|arremessos? (?:de campo )?tentad\w*|field goals? attempt", "FGA"),
    (r"3\s*pt|3\s*pontos|cestas? de 3|arremessos? de 3|bolas? de 3|three|3-point|triplos?|3pm", "3PM"),
    (r"chutes? (?:a|ao|no|em) gol|finaliza\w* (?:a|ao|no) gol|shots? on (?:goal|target)|remates? (?:a|à) baliza", "SOG"),
    (r"total de chutes|chutes|finaliza\w*|remates?|\bshots?\b", "SH"),
    # 07/12 Dembélé 99play "Jogador marcar ou dar assistência": gols + assistências (antes de "assist" e "marcar")
    (r"marcar ou dar assist|gols? ou assist|goals? or assist", "GA"),
    (r"assist\w*", "AST"), (r"rebot\w*|rebounds?", "REB"), (r"roub\w*|steals?", "STL"),
    (r"tocos?|bloqueios?|blocks?", "BLK"), (r"defesas?|saves?", "SV"),
    (r"pontos?\b|points?\b|\bpts\b", "PTS"), (r"\bgols?\b|goals?|marcar", "G"),
    # 16/12 Betaro/Velvet/Betou "Faltas Pessoais Cometidas": no basquete = PF (ESPN); no futebol vira FC/FS abaixo
    (r"faltas? sofridas?|fouls? (?:drawn|suffered)", "FS"), (r"faltas?|fouls?", "PF"),
]


def _stat_n(m):
    return next((c for rx, c in _STAT_N if re.search(rx, m)), None)


def _lado_n(w):
    w = (w or "").lower()
    return "over" if w in ("mais", "acima", "over", "o") else "under" if w in ("menos", "abaixo", "under", "u") else None


def _num_n(x):
    return float(str(x).replace(",", "."))


def _time_n(nome, times):
    """Qual dos 2 times é o citado (sem acento, por pedaço do nome); dúvida = None."""
    n = _nl(nome).strip(" -:.")
    if not n:
        return None
    tn = [_nl(t) for t in times]
    achados = [t for t, x in zip(times, tn) if x == n or n in x or (len(x) > 2 and x in n)]
    if len(achados) != 1:  # por palavra significativa ("Spurs" x "San Antonio Spurs"; "Man United")
        pal = [p for p in n.split() if len(p) > 3]
        achados = [t for t, x in zip(times, tn) if pal and any(p in x.split() for p in pal)] if len(achados) != 1 else achados
    return achados[0] if len(achados) == 1 else None


def _tip_99play(texto, jogo, esporte):
    """Monta a tip de UMA perna de superodd (99play/br365/...) do texto + o jogo (do feed). Só devolve quando tem CERTEZA
    do mercado; senão None (não registra no escuro). 04/12: reescrito com muitas formas de escrita (PT/EN, com/sem acento,
    "incluindo prorrogação", Mais/Acima/Over, ":" ou "-")."""
    bruto = " ".join((texto or "").split())
    if not bruto:
        return None
    times = [x.strip() for x in re.split(r"\s+[xX]\s+|\s+vs\.?\s+|\s+@\s+", jogo or "") if x.strip()]
    esp = _ESP.get(esporte) or "soccer"
    if esp == "hockey":  # 18/12 (dono: "pode ligar" o hóquei): escritas da 99play no hóquei -> as que o leitor já conhece
        bruto = re.sub(r"(?i)\s+e\s+disputa\s+de\s+p[eê]naltis", "", bruto)  # tempo normal + prorrogação + pênaltis = jogo todo
        bruto = re.sub(r"(?i)^total\s*\(mais/menos\)\s*-\s*", "Total (Mais/Menos) ", bruto)
        if len(times) == 2:  # "1 Total (...)" / "2 Total (...)" = total do time 1 / 2
            bruto = re.sub(r"^([12])\s+(?=total\b)", lambda m: times[int(m.group(1)) - 1] + " ", bruto, flags=re.I)
        # "Gols - Jack Eichel (VGK) (incluindo Prorrogação): 1+" -> "Gols (incluindo Prorrogação): Jack Eichel (VGK) mais 0.5"
        if m_ := re.fullmatch(r"(?i)(gols|assist[eê]ncias|pontos)\s*-\s*(.+?\([A-Z]{2,4}\))\s*(\(incluindo prorroga[cç][aã]o\))?\s*:\s*1\+", bruto):
            bruto = f"{m_.group(1)} (incluindo Prorrogação): {m_.group(2)} mais 0.5"
    if esp in ("hockey", "basketball") and len(times) == 2:  # 18/12 "Vencedor (incluindo Prorrogação): 1" = time 1
        bruto = re.sub(r"(?i)^(vencedor\b[^:]*:)\s*([12])$", lambda m: f"{m.group(1)} {times[int(m.group(2)) - 1]}", bruto)
    t = _nl(bruto)
    # período: 1º tempo vale; 2º tempo / quarto / parcial -> não sei conferir com certeza
    if re.search(r"\b(?:2|segundo)\s*[ºo°]?\s*(?:tempo|half)|2nd half|\b\d\s*[ºo°]?\s*(?:quarto|quarter|periodo|set|inning)|\b(?:1st|2nd|3rd|4th) quarter", t):
        return None
    periodo = "1t" if re.search(r"\b(?:1|primeiro)\s*[ºo°]?\s*tempo|1st half|\bht\b|intervalo", t) else "ft"
    t = re.sub(r"\b(?:1|primeiro)\s*[ºo°]?\s*tempo\s*[-:]?\s*|1st half\s*[-:]?\s*", "", t).strip()
    # 16/12 Betaro/Velvet "Multi-gols: 1-4" = total de gols do jogo entre 1 e 4 (antes do filtro de "multi")
    if (m_ := re.fullmatch(r"multi-?\s*gols?\s*:\s*(\d+)\s*-\s*(\d+)", t)) and periodo == "ft" and esp == "soccer" and times:
        return {"times": times, "esporte": esp, "periodo": "ft", "tipo": "faixa_gols",
                "gols_min": int(m_.group(1)), "gols_max": int(m_.group(2))}
    # 17/12 Velvet/Betaro "Ajax multi-gols: 1-3" = gols do TIME (Ajax) entre 1 e 3; o nome tem que ser de um time só do jogo
    if (m_ := re.fullmatch(r"(.+?)\s+multi-?\s*gols?\s*:\s*(\d+)\s*-\s*(\d+)", t)) and periodo == "ft" and esp == "soccer" \
            and len(times) == 2:
        nome = m_.group(1).strip()
        achados = [x for x in times if _nl(x) == nome or (len(nome) >= 4 and (nome in _nl(x) or _nl(x) in nome))]
        if len(achados) != 1:
            return None
        return {"times": times, "esporte": esp, "periodo": "ft", "tipo": "faixa_gols", "time": achados[0],
                "gols_min": int(m_.group(2)), "gols_max": int(m_.group(3))}
    if re.search(r"\s+e\s+(?:ambas|total|mais|menos)|ambas .* ou total|chance dupla e|1x2 e|& |\bmulti|exat|impar|par\b|"
                 r"intervalo/|/final|escala|corrida|faixa|alcance|handicap europeu|handicap 1x2|\(\d+:\d+\)", t):
        return None  # combinados, placar/gols exatos, ímpar/par, faixas, handicap europeu: fora
    base = {"times": times or None, "esporte": esp, "periodo": periodo}
    # separa "mercado: seleção" (último ':'); sem ':' tenta " - "
    if ":" in t:
        mer, sel = t.rsplit(":", 1)
    elif " - " in t:
        mer, sel = t.rsplit(" - ", 1)
    else:
        mer, sel = t, ""
    mer, sel = mer.strip(" -"), sel.strip(" -")
    lado = re.search(_LADO_RX, sel) or re.search(_LADO_RX + r"\s*$", t)
    lado_v = _lado_n(lado.group(1)) if lado else None
    linha = _num_n(lado.group(2)) if lado else None
    sim = sel in _SIM if sel in _SIM + _NAO else None

    # 08/12 Velvet "Total de Defesas do Goleiro (Stas Pokatilov): Mais de 3,5" = defesas DO GOLEIRO citado
    if (m_ := re.fullmatch(r"(?:total de )?defesas do goleiro \(([a-z][a-z .'\-]+)\)", mer)) and lado_v and linha is not None:
        orig = re.search(re.escape(m_.group(1)), _sem_acento(bruto), re.I)
        nome = bruto[orig.start():orig.end()] if orig else m_.group(1).title()
        return dict(base, tipo="jogador", jogador=nome, stat="SV", lado=lado_v, linha=linha)
    # 14/12 Betaro "Para fazer um Duplo Duplo (incluindo Prorrogação): Karl-Anthony Towns (NYK)" = DD Sim (triplo = TD)
    if (m_ := re.search(r"(duplo|triplo|double|triple)[- ]?(?:duplo|double)", mer)) and \
            (n_ := re.fullmatch(r"([a-z][a-z .'\-]+?)\s*(?:\([a-z]{2,4}\))?", sel)) and sel not in _SIM + _NAO and not _time_n(n_.group(1), times):
        dd = "TD" if m_.group(1) in ("triplo", "triple") else "DD"
        orig = re.search(re.escape(n_.group(1)), _sem_acento(bruto), re.I)
        nome = bruto[orig.start():orig.end()] if orig else n_.group(1).title()
        return dict(base, tipo="jogador", jogador=nome, stat=dd, lado="over", linha=1.5 if dd == "DD" else 2.5)
    # ---------- JOGADOR: "Nome (ABB)" no texto, ou "jogador - nome", "jogador marcar ... nome"
    abb = re.search(r"([a-z][a-z .'\-]+?)\s*\(([a-z]{2,4})\)", t)
    nome_j = None
    if abb and not _time_n(abb.group(1), times):
        nome_j = abb.group(1)
        nome_j = re.sub(r"^.*?(?:jogador|player)\s*-\s*", "", nome_j)
        nome_j = re.sub(r"^.*?\s-\s", "", nome_j).strip()
    elif m_ := re.match(r"(?:jogador|player)\s+(?:para\s+)?(marcar ou dar assistencia|marcar|dar assistencia|assistencia)\s+(.+?)$", mer):
        nome_j = m_.group(2)
    # 16/12 Betaro/br365 "Marcador - Ousmane Dembele (PSG): Qualq. Altura" = marca a qualquer momento (gols over 0.5)
    if nome_j and re.search(r"marcador|goalscorer|a qualquer momento", mer) and re.fullmatch(r"qualq\.?\s*altura|a qualquer momento|anytime", sel):
        orig = re.search(re.escape(nome_j), _sem_acento(bruto), re.I)
        nome = bruto[orig.start():orig.end()] if orig else nome_j.title()
        return dict(base, tipo="jogador", jogador=nome, stat="G", lado="over", linha=0.5)
    if nome_j and lado_v and linha is not None:
        resto = t.replace(nome_j, " ")
        # gol OU assistência = stat "GA" (gols + assistências; o liquidador soma, 07/12)
        stat = "GA" if re.search(r"marcar ou dar assist|gols? ou assist|goals? or assist", resto) else _stat_n(resto)
        if stat == "PF" and esp != "basketball":
            stat = "FC"  # futebol: faltas cometidas
        if stat == "FS" and esp == "basketball":
            stat = None
        if stat:
            nome = " ".join(w.capitalize() if w.islower() else w for w in nome_j.split())
            orig = re.search(re.escape(nome_j), _sem_acento(bruto), re.I)  # mantém a grafia original do nome
            if orig:
                nome = bruto[orig.start():orig.end()]
            return dict(base, tipo="jogador", jogador=nome, stat=stat, lado=lado_v, linha=linha)
        return None
    if nome_j:
        return None

    # ---------- VENCEDOR / 1X2 / ML
    if re.fullmatch(r"(?:vencedor|ganhador)(?: (?:do|da) (?:encontro|jogo|partida|confronto))?|resultado(?: final| da partida| do jogo)?|"
                    r"1\s*x\s*2|money ?line|\bml\b|para (?:ganhar|vencer)|quem vence|match winner|winner|to win|"
                    r"vencedor \(?tempo regulamentar\)?|tempo regulamentar|full ?time result|resultado \(?1x2\)?", mer):
        if sel in ("empate", "draw", "x"):
            return dict(base, tipo="empate") if times else None
        dono = _time_n(sel, times)
        return dict(base, tipo="vencedor", time=dono) if dono else None
    if m_ := re.fullmatch(r"(.+?) (?:para )?(?:vencer|ganhar|vence|to win)", mer):
        dono = _time_n(m_.group(1), times)
        if dono and sim is True:
            return dict(base, tipo="vencedor", time=dono)
        return None
    # ---------- EMPATE ANULA (DNB)
    if re.search(r"empate (?:anula|devolve)|draw no bet|\bdnb\b|sem empate", mer):
        dono = _time_n(sel, times)
        return dict(base, tipo="dnb", time=dono) if dono else None
    # ---------- CHANCE DUPLA
    if re.search(r"chance dupla|dupla hipotese|hipotese dupla|double chance", mer):
        cod = sel.replace(" ", "")
        if cod in ("1x", "x2", "12") and len(times) == 2:
            return dict(base, tipo="chance_dupla", com_empate=cod != "12",
                        time=None if cod == "12" else times[0] if cod == "1x" else times[1])
        lados = [x.strip() for x in re.split(r"\s+ou\s+|\s+or\s+|/", sel) if x.strip()]
        if len(lados) == 2:
            emp = [x for x in lados if x in ("empate", "draw", "x")]
            outros = [_time_n(x, times) for x in lados if x not in ("empate", "draw", "x")]
            if None in outros:
                return None
            return dict(base, tipo="chance_dupla", com_empate=bool(emp), time=outros[0] if emp else None)
        return None
    # ---------- AMBAS MARCAM
    if re.search(r"ambas(?: as)?(?: (?:equipes|equipas|times))? (?:marcam|para marcar)|ambos(?: os times)? marcam|\bbtts\b|both teams to score", mer):
        if sim is None or re.search(r"\d\+", mer):
            return None
        return dict(base, tipo="ambas", sim=sim)
    # ---------- 1x2 DE ESCANTEIOS/CARTÕES (08/12 99play "1º tempo - escanteios1x2: Villarreal"; Flashscore liquida, 1º tempo também)
    if m_ := re.fullmatch(r"(escanteios|cantos|cart(?:oes|ao))\s*1\s*x\s*2|1\s*x\s*2\s*(?:de\s+)?(escanteios|cantos|cart(?:oes|ao))", mer):
        tipo_ = "escanteios_1x2" if (m_.group(1) or m_.group(2)).startswith(("esc", "can")) else "cartoes_1x2"
        if sel in ("empate", "draw", "x"):
            return dict(base, tipo=tipo_, time=None, empate=True)
        dono = _time_n(sel, times)
        return dict(base, tipo=tipo_, time=dono, empate=False) if dono else None
    # ---------- CLASSIFICAR (10/12 "Para qualificar: Palmeiras", Copa Intercontinental): o time passa de fase
    if re.fullmatch(r"(?:para )?(?:se )?(?:qualificar|classificar)|(?:time )?(?:a )?(?:se )?classifica(?:r|cao)?|to qualify|qualifica(?:r|cao)", mer):
        dono = _time_n(sel, times)
        return dict(base, tipo="classificar", time=dono) if dono and periodo == "ft" else None
    # ---------- PRIMEIRO ESCANTEIO (08/12 br365 "1º escanteio: Sevilla"; liquida pela narração da ESPN)
    # 28/12: também "1º tempo - primeiro escanteios: Porto" (periodo 1t) e "Ambos os tempos mais de 0.5: Sim" (99play)
    if re.fullmatch(r"(?:1|primeiro)\s*[oº°]?\s*escanteios?|first corner|1st corner", mer):
        dono = _time_n(sel, times)
        return dict(base, tipo="primeiro_escanteio", time=dono) if dono and periodo in ("ft", "1t") else None
    if re.fullmatch(r"ambos (?:os )?tempos (?:com )?mais de 0[.,]5(?: gols?)?", mer):
        return dict(base, tipo="gol_cada_tempo", sim=sim) if sim is not None and periodo == "ft" else None
    # ---------- PRIMEIRO GOL (time)
    if re.fullmatch(r"primeiro (?:gol|time a marcar|a marcar)|(?:time|equipe) a marcar primeiro|first (?:goal|team to score)", mer):
        dono = _time_n(sel, times)
        return dict(base, tipo="primeiro_gol", time=dono) if dono and periodo == "ft" else None
    # ---------- TIME: marca nos 2 tempos / vence os 2 tempos / sem sofrer / para marcar
    if m_ := re.fullmatch(r"(.+?) para marcar em ambos os tempos", mer):
        dono = _time_n(m_.group(1), times)
        return dict(base, tipo="marca_tempos", time=dono, sim=sim) if dono and sim is not None else None
    if m_ := re.fullmatch(r"(.+?) (?:para )?vencer (?:em )?ambos (?:os )?tempos", mer):
        dono = _time_n(m_.group(1), times)
        return dict(base, tipo="vence_tempos", time=dono, sim=sim) if dono and sim is True else None
    # 08/12 br365 "Napoli para vencer um dos tempos: Sim" (vence pelo menos um dos tempos)
    if m_ := re.fullmatch(r"(.+?) (?:para )?vencer (?:pelo menos )?um dos tempos", mer):
        dono = _time_n(m_.group(1), times)
        return dict(base, tipo="vence_tempos", um=True, time=dono, sim=sim) if dono and sim is True else None
    if m_ := re.fullmatch(r"(.+?) (?:sem sofrer gols?|clean sheet|nao sofre gols?)", mer):
        dono = _time_n(m_.group(1), times)
        return dict(base, tipo="sem_sofrer", time=dono) if dono and sim is True else None
    if m_ := re.fullmatch(r"(.+?) (?:para marcar|marca|to score)", mer):
        dono = _time_n(m_.group(1), times)
        if dono and sim is not None:
            return dict(base, tipo="time_total", time=dono, lado="over" if sim else "under", linha=0.5)
        return None
    # ---------- HANDICAP (asiático/spread; linha .5, e no futebol também linha inteira)
    # 10/12 (dono: "Handicap: Monaco (+2)" não planilhou): o "Handicap" da 99play com linha inteira é ASIÁTICO (devolve
    # no empate da linha): a odd normal 1,27 bateu com o asiático +2 da Pinnacle (1,277; o europeu +2 = +1,5 pagava 1,59).
    # O europeu na Altenar vem como "Handicap 3 vias"/"(0:2)", que já fica fora lá em cima.
    if re.search(r"handicap|spread|linha|run line|puck line", mer) and not re.search(r"escanteio|canto|cart", mer):
        m_ = re.match(r"(.+?)\s*\(?\s*([+-]?\d+(?:[.,]\d+)?)\s*\)?$", sel)
        if not m_:
            return None
        h, dono = _num_n(m_.group(2)), _time_n(m_.group(1), times)
        # 16/12 br365 "Handicap: Atlético de Madrid (-2,25)": no futebol, quarto de linha (asiático dividido) também
        if dono and (abs(h * 2) % 2 == 1 or (esp == "soccer" and h != 0 and (h * 4) == int(h * 4))):
            return dict(base, tipo="handicap", time=dono, handicap=h)
        return None
    # ---------- TOTAIS (jogo / time / escanteios / cartões)
    if lado_v and linha is not None:
        if re.search(r"chute|falta|impedimento|desarme|defesa|passe|lateral|tiro de meta|penalt|pontos? do jogador", mer):
            return None
        alvo = re.sub(r"\b(?:total|totais|de|do|da|gols?|pontos?|mais/menos|mais ou menos|over/under|escanteios?|cantos?|"
                      r"cartoes|cartao|corners?|cards?|goals?|points?|team|time|equipe|\(|\)|-)\b", " ", mer)
        alvo = " ".join(alvo.replace("(", " ").replace(")", " ").replace("-", " ").split())
        dono = _time_n(alvo, times) if alvo else None
        # 14/12 (dono: "pq nao registrou", 99play "Tottenham - Total de escanteios: Mais de 4.5"): escanteios/cartões
        # de UM time (time escrito no mercado) também valem — resultados confere escanteios/cartoes com "time"
        if re.search(r"escanteio|canto|corner", mer):
            return dict(base, tipo="escanteios", lado=lado_v, linha=linha, **({"time": dono} if dono else {}))
        if re.search(r"cart(?:ao|oes)|\bcards?\b", mer):  # 18/12: "\b" ("Cardiff - Total de Gols" virava cartões)
            return dict(base, tipo="cartoes", lado=lado_v, linha=linha, **({"time": dono} if dono else {}))
        if dono:
            return dict(base, tipo="time_total", time=dono, lado=lado_v, linha=linha)
        if alvo:  # sobrou palavra que não é time nem termo conhecido: não arrisca
            return None
        return dict(base, tipo="total", lado=lado_v, linha=linha)
    return None


LIMITE_SUPERODD_BRL = 50.0  # o quanto a casa deixa apostar na superodd (aposta = o limite)


def _u_limite():
    """Superodd de limite R$50 em u: 1u com a unidade de R$50 (desde 16/12/2026); 0,5u de 07/12 a 15/12 (unidade R$100)."""
    return round(LIMITE_SUPERODD_BRL / cupula.UNIDADE_BRL, 2)


def _tip_corrida(texto, jogo, esporte):
    """16/12 (Velvet): "1° tempo - corrida aos 3 escanteios: Atlético de Madrid" = o time chega primeiro a 3 escanteios."""
    m = re.fullmatch(r"(?i)\s*(?:(1|2)\s*[°ºo]?\s*tempo\s*-\s*)?corrida\s+(?:aos|até|para)\s+(\d+)\s+escanteios?\s*:\s*(.+?)\s*", texto or "")
    times = [x.strip() for x in re.split(r"\s+[xX]\s+|\s+vs\.?\s+", jogo or "") if x.strip()]
    if not m or len(times) != 2 or m.group(1) == "2":
        return None
    import resultados as R
    alvo = m.group(3)
    time_ = next((t for t in times if R._norm(t) == R._norm(alvo)), None) or \
        next((t for t in times if R._norm(alvo) in R._norm(t) or R._norm(t) in R._norm(alvo)), None)
    if not time_:
        return None
    return {"esporte": _ESP.get(esporte) or "soccer", "times": times, "tipo": "corrida_esc", "time": time_,
            "n": int(m.group(2)), "periodo": "1t" if m.group(1) else "ft"}


def _tip_htft(texto, jogo, esporte):
    """16/12 (Betou, dono: "ta lendo nada"): "Intervalo/final do jogo: 1/1" (intervalo/final) = 2 pernas do mesmo jogo:
    resultado do 1º tempo (1 = casa vence, X = empate, 2 = fora vence) E resultado final. Liquida como combo."""
    m = re.fullmatch(r"(?i)\s*(?:resultado\s+)?intervalo\s*/\s*final(?:\s+do\s+jogo)?\s*:\s*([12x])\s*/\s*([12x])\s*", texto or "")
    times = [x.strip() for x in re.split(r"\s+[xX]\s+|\s+vs\.?\s+|\s+@\s+", jogo or "") if x.strip()]
    if not m or len(times) != 2:
        return None
    base = {"esporte": _ESP.get(esporte) or "soccer", "times": times}
    def perna(c, per):
        c = c.lower()
        return dict(base, periodo=per, tipo="empate") if c == "x" else dict(base, periodo=per, tipo="vencedor", time=times[int(c) - 1])
    return [perna(m.group(1), "1t"), perna(m.group(2), "ft")]


def _tip_esc_janela(texto, jogo, esporte):
    """17/12 (Velvet/Betaro Golden Boost; dono: "aprende sozinho"): "15 minutos - 1 total de escanteios batidos de 0:00 a
    14:59: Mais de 0,5" = escanteios do time 1 (casa) até os 15 min. Sem o número do time = do jogo."""
    m = re.fullmatch(r"(?i)\s*\d+\s*minutos\s*-\s*(?:([12])\s+)?total de escanteios(?: batidos)?\s+de\s+0?0:00\s+a\s+(\d+):59\s*:\s*"
                     r"(mais|menos) de (\d+(?:[.,]\d+)?)\s*", texto or "")
    times = [x.strip() for x in re.split(r"\s+[xX]\s+|\s+vs\.?\s+|\s+@\s+", jogo or "") if x.strip()]
    if not m or len(times) != 2:
        return None
    return {"esporte": _ESP.get(esporte) or "soccer", "times": times, "tipo": "esc_janela", "periodo": "ft",
            "time": times[int(m.group(1)) - 1] if m.group(1) else None, "ate_min": int(m.group(2)) + 1,
            "lado": "over" if m.group(3).lower() == "mais" else "under", "linha": float(m.group(4).replace(",", "."))}


def _tip_num_time(texto, jogo, esporte):
    """10/12 (Velvet Golden Boost, dono: "não leu"): o time vem como NÚMERO (1 = casa, 2 = fora):
    "Handicap: 2 (+0,5)" -> handicap asiático do time 2; "1 - Total de Gols: Mais de 1,5" -> gols do time 1."""
    bruto = " ".join((texto or "").split())
    times = [x.strip() for x in re.split(r"\s+[xX]\s+|\s+vs\.?\s+|\s+@\s+", jogo or "") if x.strip()]
    periodo = "ft"
    # 17/12 (Velvet/Betaro Golden Boost, dono: "leia"): "1° tempo - 2 total: Mais de 1,5" = gols do time 2 no 1º tempo
    if m := re.fullmatch(r"(?i)1\s*[°ºo]?\s*tempo\s*-\s*([12])\s*-?\s*total(?: de gols)?\s*:\s*((?:mais|menos) de \d+(?:[.,]\d+)?)", bruto):
        bruto, periodo = f"{m.group(1)} - Total de Gols: {m.group(2)}", "1t"
    if len(times) != 2 or re.search(r"(?i)tempo|half|escanteio|cart|chute", bruto):
        return None
    base = {"esporte": _ESP.get(esporte) or "soccer", "times": times, "periodo": periodo}
    if m := re.fullmatch(r"(?i)handicap\s*:\s*([12])\s*\(\s*([+-]?\d+(?:[.,]\d+)?)\s*\)", bruto):
        return dict(base, tipo="handicap", time=times[int(m.group(1)) - 1], handicap=float(m.group(2).replace(",", ".")))
    if m := re.fullmatch(r"(?i)([12])\s*-\s*total de gols\s*:\s*(mais|menos) de (\d+(?:[.,]\d+)?)", bruto):
        return dict(base, tipo="time_total", time=times[int(m.group(1)) - 1],
                    lado="over" if m.group(2).lower() == "mais" else "under", linha=float(m.group(3).replace(",", ".")))
    return None


def _tip_geral(texto, jogo, esporte):
    """08/12 (Málaga/Schalke/Palmeiras chutes, impedimentos, 1x2 de chutes): estatística de TIME pelo leitor geral
    (resultados.entender), que já conhece esses mercados. Só aceita quando o time da tip está escrito no mercado (ou
    nenhum time, = do jogo) e o lado/linha batem com o texto."""
    import resultados as R
    bruto = " ".join((texto or "").split())
    times = [x.strip() for x in re.split(r"\s+[xX]\s+|\s+vs\.?\s+|\s+@\s+", jogo or "") if x.strip()]
    t = _nl(bruto)
    if len(times) != 2 or re.search(r"tempo|half|quarto|periodo|jogador|goleiro|escanteio", t):
        return None
    # "1X2 Totais chutes: Venezia" -> "1x2 chutes: Venezia"; "Total de Impedimentos: Mais de 1,5" -> "Totais impedimentos | ..."
    txt = re.sub(r"(?i)\b1\s*x\s*2\s+totais\s+", "1x2 ", bruto)
    txt = re.sub(r"(?i)\s*\((?:incluindo|incl\.?)\s+prorroga\w*\)", "", txt)  # 16/12 "Chutes 2 (incluindo Prorrogação):"
    # 08/12 Velvet "Total (mais/menos) Chutes a Gol 2: Mais de 1,5" = do time 2 (o de fora; o dono confirmou: Málaga)
    if m_ := re.search(r"(?i)\b(chutes(?: a gol| no gol)?|finaliza\w*|escanteios|cart\w+)\s+([12])\s*:", txt):
        txt = txt[:m_.start(2)] + times[int(m_.group(2)) - 1] + txt[m_.end(2):]
        t = _nl(txt)
    txt = re.sub(r"(?i)^(?:total de|totais)\s+([^:|]+?)\s*:\s*(?=mais|menos|acima|abaixo|over|under)", r"Totais \1 | ", txt)
    r = R.entender(jogo + "\n" + txt, "")
    if r.get("tipo") not in ("estat_time", "estat_1x2") or not r.get("estat"):
        return None
    citados = [x for x in times if _sem_acento(x).lower() in t]
    if r.get("time"):
        if citados != [x for x in times if _sem_acento(r["time"]).lower() == _sem_acento(x).lower()]:
            return None
    elif citados or r["tipo"] == "estat_1x2":
        return None
    if r["tipo"] == "estat_time":
        lado = re.search(_LADO_RX, t)
        if not lado or _lado_n(lado.group(1)) != r.get("lado") or _num_n(lado.group(2)) != r.get("linha"):
            return None
    return dict(r, times=times, esporte=_ESP.get(esporte) or "soccer", periodo="ft")


ARQ_SO_LINKS = ARQ.with_name("superodd_links.json")


def guardar_link(o, mid):
    """21/12 (dono: "poderia vir o link da aposta aqui direto"): link do jogo na casa e a odd de antes do aumento, pela
    mensagem do Envios; o bilhete da Central do Track mostra."""
    if not mid or not str(o.get("url") or "").startswith("https://"):
        return
    try:
        d = json.loads(ARQ_SO_LINKS.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    d[str(mid)] = {"url": o["url"], "era": o.get("normal"), "vale": _stake_u(o), "justa": (o.get("pinna") or (None,))[0]}
    tmp = ARQ_SO_LINKS.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(list(d.items())[-600:])), encoding="utf-8")
    tmp.replace(ARQ_SO_LINKS)


def _planilhar(o, mid, recebida):
    """Grava a superodd que acabou de ser postada como tip do 'Envios Cúpula' (aparece no Cúpula Track e liquida igual às
    outras). Usa a fonte estruturada do AutoTracker (odd/linha exatas) + parser próprio da 99play. Se não tem CERTEZA do
    mercado, NÃO grava (regra: não registrar no escuro — fica pra conferir à mão). Aposta = o limite (LIMITE_SUPERODD_BRL)."""
    if not mid:
        return
    import resultados as R
    jogo, esp = o.get("jogo", ""), o.get("esporte")
    pernas_src = o.get("pernas") or []
    if not pernas_src:
        return
    tips, odds_p = [], []
    for p in pernas_src:
        if corr := _tip_corrida(p.get("texto", ""), jogo, esp):  # 16/12 "corrida aos 3 escanteios"
            tips.append(corr)
            odds_p.append(p.get("odd"))
            continue
        if dupla := _tip_htft(p.get("texto", ""), jogo, esp):  # 16/12 "Intervalo/final do jogo: 1/1" = 2 pernas
            tips += dupla
            odds_p += [None, None]
            continue
        t = _tip_esc_janela(p.get("texto", ""), jogo, esp) or _tip_99play(p.get("texto", ""), jogo, esp) \
            or _tip_num_time(p.get("texto", ""), jogo, esp) \
            or _tip_geral(p.get("texto", ""), jogo, esp)
        if not t or (t["tipo"] in ("total", "time_total") and (t.get("linha") is None or t.get("lado") is None)) \
                or (t["tipo"] == "jogador" and not (t.get("stat") and t.get("lado") and t.get("linha") is not None)):
            log.info(f"AutoTracker: superodd {o.get('id')} não entendida ('{(p.get('texto') or '')[:60]}'): não planilha")
            try:  # 04/12 ("tem que ler TODAS"): avisa na hora, para ensinar o leitor e planilhar à mão
                import privado
                privado.enviar(f"📝 Superodd postada mas NÃO planilhada (mercado novo): <code>{html.escape(p.get('texto') or '')}</code> "
                               f"· {html.escape(jogo)} · msg {mid}")
            except Exception:
                pass
            return
        tips.append(t)
        odds_p.append(p.get("odd"))
    recebida = recebida or datetime.now(timezone.utc).isoformat(timespec="seconds")
    # texto descritivo (o registrar exige texto não-vazio; NÃO pode conter "super odd" nem "limite R$", que disparam travas)
    desc = f"{jogo} · " + " + ".join((p.get("texto") or "") for p in pernas_src)
    if len(tips) == 1:
        tip = dict(tips[0], odd=o.get("odd"), unidades=_u_limite(), casa=o.get("casa") or "99play", periodo=tips[0].get("periodo", "ft"), texto=desc,
                   superodd=True)  # 09/12: só a superodd (Golden Boost) da 99play vai no padrão de 5 contas
        R.registrar("Envios Cúpula", mid, desc, "", recebida, tip_pronta=tip)
    else:
        for t, od in zip(tips, odds_p):
            t["odd"] = od
            t.setdefault("periodo", "ft")
            t["superodd"] = True
        R._registrar_combo("Envios Cúpula", str(mid), tips, _u_limite(), o.get("odd"), desc, recebida)
        # 16/12: a múltipla saía sem casa (o texto não diz a casa) e o 👍 no Track pedia a casa: põe a casa da superodd
        with cupula._trava:
            d = R._ler()
            t = d["tips"].get(f"Envios Cúpula:{mid}")
            if t and not t.get("casa"):
                t.update(casa=o.get("casa") or "99play", superodd=True)
                R._gravar(d)
    log.info(f"AutoTracker: superodd {o.get('id')} planilhada em Envios Cúpula:{mid} @{o.get('odd')}")


def _stake_u(o):
    """04/12 (Jordan/Victor): quanto a bet vale de verdade = 1/4 Kelly × 100 em unidades (1u = R$50, igual ao OddsCup),
    pela justa (AutoTracker na 99play, Pinnacle na br365). Sem justa: None (fica o 1u padrão)."""
    j, ev, _ = o.get("pinna") or (None, None, None)
    odd = o.get("odd") or 0
    if not j or ev is None or ev <= 0 or odd <= 1:
        return None
    return round(ev / (odd - 1) / 4 * 100, 2)


def _vale(o):
    """04/12 (Victor): a unidade é de cada um -> stake em % da banca (¼ Kelly), limite e justa, uma por linha."""
    u = _stake_u(o)
    j, ev, motivo = o.get("pinna") or (None, None, "sem justa")
    vale = f"💰 Vale <b>{u:.2f}%</b>".replace(".", ",") if u is not None else "💰 Vale <b>1%</b> (padrão, sem justa)"
    justa = (f"📌 Justa {j:.3f}".replace(".", ",") + (f" ({o['fonte_justa']})" if o.get("fonte_justa") in ("FanDuel", "Pinnacle") else "")
             + (" (estimada por progressão de linha)" if o.get("justa_prog") else "")) if j \
        else f"⚠️ Justa: não achei ({motivo})"
    return "\n".join([vale, f"🔒 Limite R$ {int(LIMITE_SUPERODD_BRL)}", justa])


def _texto(o, quem=None):
    pernas = o.get("pernas") or []
    aposta = " + ".join(p.get("texto", "") for p in pernas) or o.get("jogo", "")
    emj = EMOJI.get(o.get("esporte"), "🎯")
    liga = o.get("liga") or ""
    jogo = html.escape(o.get("jogo", ""))
    cab = f"{emj} {jogo}" + (f" · {html.escape(liga)}" if liga else "")
    try:
        mais = f" · +{round((o.get('aumento') or 0) * 100)}%"
    except (TypeError, ValueError):
        mais = ""
    linhas = [
        f"🔥 <b>Super Odd · {o.get('casa') or '99play'}</b>" + (" · 🥇 <b>Golden Boost</b>" if "golden" in (o.get("selo") or "").lower() else ""),
        cab,
        html.escape(aposta),
        f"📈 {_od(o.get('odd'))}  (normal {_od(o.get('normal'))}{mais})",
        _vale(o),
    ]
    if quem:
        # 14/12 (dono: "era bom avisar que saiu mas foi em outra casa"): grupo + casa @odd de lá
        ja = dict.fromkeys(q[0] + (f" ({q[2]}" + (f" @{float(q[3]):g}" if q[3] else "") + ")" if q[2] else "") for q in quem)
        linhas.append(f"🔁 <b>Já saiu em outro grupo</b>: {html.escape(', '.join(ja))}")
        if any(q[2] and str(q[2]).lower().replace(" ", "") != str(o.get("casa") or "").lower().replace(" ", "") for q in quem):
            linhas.append("⚠️ <b>Lá foi em outra casa</b>")
    if o.get("url"):
        linhas.append(f'🔗 <a href="{html.escape(o["url"])}">abrir na {o.get("casa") or "99play"}</a>')
    return "\n".join(linhas)


COMO_RENOVAR = ("abra o AutoTracker no Chrome (logado) e toque no favorito <b>Token AutoTracker</b> — uma página "
                "nossa confirma \"token novo ok\".")


_renova = [0.0]


def _renovar_sozinho():
    """24/12 (dono: "deixa automático"): faltando <3 h (ou vencido), pega o token novo do navegador do robô (tela do servidor,
    logado no AutoTracker) por /opt/robo/at_token_srv.py e troca sozinho. No máx. 1 tentativa a cada 20 min, numa thread."""
    v = validade_token()
    if v and (v - datetime.now(timezone.utc)).total_seconds() > 3 * 3600:
        return
    if time.time() - _renova[0] < 1200:
        return
    _renova[0] = time.time()

    def vai():
        import subprocess
        try:
            o = subprocess.run(["/opt/robo/venv/bin/python", "/opt/robo/at_token_srv.py"], cwd="/opt/robo",
                               capture_output=True, text=True, timeout=150)
            t = o.stdout.strip()
            nv = validade_token(t) if o.returncode == 0 and t.count(".") == 2 else None
            if nv and (not v or nv > v):
                trocar_token(t)
                log.info(f"AutoTracker: token renovado sozinho pelo navegador do robô (vale até {nv})")
            else:
                log.warning("AutoTracker: renovação automática sem token novo (o navegador do robô saiu do AutoTracker?)")
        except Exception as ex:
            log.error(f"AutoTracker: renovação automática falhou ({type(ex).__name__}: {ex})")
    threading.Thread(target=vai, daemon=True).start()


def _avisar_vencendo():
    """1 h antes de vencer: avisa uma vez por token (03/12: venceu ao meio-dia e ninguém viu até de noite)."""
    v = validade_token()
    if not v or _aviso_vence[0] == v or (v - datetime.now(timezone.utc)).total_seconds() > 3600:
        return
    _aviso_vence[0] = v
    try:
        import privado
        privado.enviar(f"⏰ O token do AutoTracker vence às {v.astimezone(timezone(timedelta(hours=-3))):%H:%M}. "
                       f"Para não parar as superodds da 99play: {COMO_RENOVAR}")
    except Exception as ex:
        log.error(f"AutoTracker: não consegui avisar token vencendo ({type(ex).__name__}: {ex})")


def _avisar_token_vencido():
    if time.time() - _aviso_token[0] < 3600:
        return
    _aviso_token[0] = time.time()
    log.error("AutoTracker: token vencido, superodds da 99play PARADAS (avisei no privado)")
    try:
        import privado
        privado.enviar(f"⚠️ O token do AutoTracker venceu: as superodds da 99play PARARAM. Para voltar: {COMO_RENOVAR}")
    except Exception as ex:
        log.error(f"AutoTracker: não consegui avisar token vencido ({type(ex).__name__}: {ex})")


BR365_ESP = {66: "futebol", 67: "basquete"}
BR365_SELOS = ("golden boost",)  # selo que a própria br365 põe nas boas (1,38->1,50; 1,48->1,70). "Novos jogadores" = boas-vindas: fora
# 04/12: casas Altenar com a lista pública de superodds (sem login). casa -> (API de promoções, integração, link, prefixo do id)
ALTENAR_CASAS = {
    "br365": ("https://www.br365.io/sports-native-api/api/v2/promotions", "24games2", "https://br365.io/sports#/event/{ev}", "br365"),
    # 05/12: a Velvet Spin saiu daqui e vem do AutoTracker (CASAS_TRACKER): a lista dela (20) não trazia os Golden Boost
    # de dentro do jogo (Chelsea x Liverpool escanteios +9,5 1,69 -> 1,90). Para voltar a ler direto do site:
    # "Velvet Spin": ("https://velvetspin.fun/sports-native-api-apuesterapido4/api/v2/promotions", "apuesterapido4",
    #                 "https://velvetspin.fun/sports", "velvet"),
}
# 05/12: casas que vêm do feed do AutoTracker -> (nome no post/planilha, chave de 1ª vez). chave None = posta já as abertas
CASAS_TRACKER = {"99play": ("99play", "iniciado")}  # 05/12: a Velvet usa o AutoTracker só para a JUSTA (_justa_do_feed);
# para postar também as turbinadas comuns dela pelo tracker: CASAS_TRACKER["velvetspin"] = ("Velvet Spin", None) e tirar de SO_GOLDEN
SEM_PROP_FUTEBOL = ("Velvet Spin",)  # 04/12 (Victor): prop de jogador de FUTEBOL não manda; basquete (props também) e aposta normal sim


def _prop_jogador(texto, jogo, esporte):
    """Perna que é prop de JOGADOR ("Chutes a Gol - Fulano (CHE)", "Jogador marcar ou dar assistência Fulano", marcador)."""
    if re.search(r"jogador|player|marcador|goalscorer|scorer", texto or "", re.I) or re.search(r"\([A-Z]{2,4}\)", texto or ""):
        return True
    t = _tip_99play(texto, jogo, esporte)
    return bool(t and t.get("tipo") == "jogador")


def _altenar_perna(mercado, sel, times):
    """A Altenar escreve 1/X/2 no lugar do time ("1x2: 1", "2 para vencer ambos os tempos: Sim"): troca pelo nome."""
    mercado, sel = (mercado or "").strip(), (sel or "").strip()
    if len(times) == 2:
        if sel in ("1", "2"):
            sel = times[int(sel) - 1]
        elif sel.upper() == "X":
            sel = "Empate"
        m = re.match(r"([12]) (?=[A-Za-zÀ-ú])", mercado)
        if m:
            mercado = times[int(m.group(1)) - 1] + mercado[1:]
    return f"{mercado}: {sel}"


def _altenar_texto(texto, jogo):
    """Mesma troca de 1/X/2 pelo time num texto pronto "Mercado: seleção" (pernas da Velvet que vêm do AutoTracker)."""
    times = [x.strip() for x in re.split(r"\s+[xX]\s+", jogo or "") if x.strip()]
    if ":" not in (texto or "") or len(times) != 2:
        return texto
    mercado, sel = texto.rsplit(":", 1)
    return _altenar_perna(mercado, sel, times)


BOOSTS_JOGOS = False  # 05/12: o GetEvents da Altenar dá 403 a partir do servidor; a lista da br365 já traz os Golden Boost
ALTENAR_WIDGET = "https://sb2frontend-altenar2.biahosted.com/api/widget/GetEvents"
_altenar_jogos = {}  # casa -> (quando, ofertas): cache de 5 min (a resposta do futebol tem ~3 MB)


def _boosts_jogos(casa):
    """05/12 (Victor: "abriu bet na Velvet e você não mandou"): a lista de promoções vem cortada em 20 e a da Velvet
    estava cheia de odd alta, sem o Golden Boost Frankfurt x Bremen ambas marcam 1,36 -> 1,50, que só aparecia DENTRO do
    jogo. Os boosts também vêm nas odds dos jogos (GetEvents, mercados principais) com boostInfo (price = turbinada,
    id = id da promoção; property 3 = Golden Boost). Cache de 5 min."""
    q = _altenar_jogos.get(casa)
    if q and time.time() - q[0] < 300:
        return q[1]
    _, integ, url, pref = ALTENAR_CASAS[casa]
    out = []
    for sid, esporte in BR365_ESP.items():
        r = requests.get(ALTENAR_WIDGET, timeout=40, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                         params={"culture": "pt-BR", "timezoneOffset": 180, "integration": integ, "deviceType": 1,
                                 "numFormat": "en-GB", "countryCode": "BR", "eventCount": 0, "sportId": sid})
        r.raise_for_status()
        j = r.json()
        odds = {o["id"]: o for o in j.get("odds") or [] if (o.get("boostInfo") or {}).get("price")
                and not o["boostInfo"].get("isWelcome")}
        if not odds:
            continue
        comp = {c["id"]: c.get("name", "") for c in j.get("competitors") or []}
        champ = {c["id"]: c.get("name", "") for c in j.get("champs") or []}
        mercados = {m["id"]: m for m in j.get("markets") or []}
        for ev in j.get("events") or []:
            if ev.get("status") not in (0, None):
                continue
            times = [comp.get(c, "") for c in ev.get("competitorIds") or []]
            jogo = " x ".join(times) if len(times) == 2 else (ev.get("name") or "").replace(" vs. ", " x ")
            for mid in ev.get("marketIds") or []:
                m = mercados.get(mid) or {}
                for oid in m.get("oddIds") or []:
                    o = odds.get(oid)
                    if not o:
                        continue
                    b = o["boostInfo"]
                    try:
                        odd, normal = float(b["price"]), float(o.get("price") or 0)
                    except (TypeError, ValueError):
                        continue
                    out.append({
                        "id": f"{pref}:{b.get('id') or 'odd' + str(oid)}", "odd_id": oid, "casa": casa,
                        "selo": "Golden Boost" if b.get("property") == 3 else "Odds Turbinadas",
                        "tipo": "simples", "odd": odd, "normal": normal or None,
                        "aumento": (odd / normal - 1) if normal > 1 else 0, "jogo": jogo,
                        "liga": champ.get(ev.get("champId"), ""), "esporte": esporte, "inicio": ev.get("startDate"),
                        "url": url.format(ev=ev.get("id")), "pernas": [{"texto": _altenar_perna(m.get("name"), o.get("name"), times), "odd": odd}],
                    })
    _altenar_jogos[casa] = (time.time(), out)
    return out


def _altenar_oferta(d, casa, pref, url):
    """Um item da API de promoções da Altenar -> oferta no formato do AutoTracker (None = boas-vindas/ilegível/prop)."""
    try:
        sel = ((d.get("action") or {}).get("selections") or [{}])
        if any(((s.get("odd") or {}).get("boostInfo") or {}).get("isWelcome") for s in sel):
            return None
        odd, normal = float(d["price"]), float(d.get("basePrice") or 0)
        times = [t.get("name", "") for t in d.get("teams") or []]
        # esporte: no item (br365) ou na seleção (Velvet Spin manda sportId vazio no item)
        sid = d.get("sportId") or next((((s.get("sport") or {}).get("id") or (s.get("event") or {}).get("sportId"))
                                        for s in sel if (s.get("sport") or s.get("event"))), None)
        jogo = " x ".join(times) if len(times) == 2 else (d.get("title") or "").replace(" vs. ", " x ")
        esporte = BR365_ESP.get(sid, "futebol")
        # 14/12 (dono: "como nao ta na pinna?" Jaguars x Steelers): sem sportId a NFL virava futebol e a justa ia
        # procurar no futebol da Pinnacle. A liga diz o esporte
        lg = (d.get("subtitle") or "").strip().lower()
        if sid not in BR365_ESP and re.search(r"\bnfl\b|ncaaf|ncaa football|futebol americano", lg):
            esporte = "fut_americano"
        elif sid not in BR365_ESP and re.search(r"\bnba\b|wnba|ncaab|euroliga|euroleague", lg):
            esporte = "basquete"
        pernas = [{"texto": _altenar_perna(l.get("market"), l.get("label"), times), "odd": l.get("price")} for l in d.get("legs") or []]
        if casa in SEM_PROP_FUTEBOL and esporte == "futebol" and any(_prop_jogador(p["texto"], jogo, esporte) for p in pernas):
            return None
        return {
            "id": f"{pref}:{d['id']}", "casa": casa, "selo": d.get("badge") or "",
            "tipo": "combo" if len(pernas) > 1 else "simples",
            "odd": odd, "normal": normal or None, "aumento": (odd / normal - 1) if normal > 1 else 0,
            "jogo": jogo, "liga": d.get("subtitle") or "", "esporte": esporte, "evento": d.get("eventId"),
            "inicio": d.get("startsAt"), "pernas": pernas, "odd_ids": d.get("oddIds") or [],
            # 05/12 (Erik: "tem que colocar" o link do jogo): https://br365.io/sports#/event/<id> abre direto no jogo
            "url": url.format(ev=d["eventId"]) if d.get("eventId") else url.split("#")[0],
        }
    except (KeyError, TypeError, ValueError):
        return None


# 05/12 (Victor + Erik: "as odds turbinadas limitam a conta, as Golden Boost não" -> "foca nelas, mapeia tudo"):
# TODOS os Golden Boost, jogo a jogo. A lista geral vem cortada em 20 (a da Velvet nem traz Golden Boost); o mapa
# promotions/boosts dá os jogos com boost e promotions?eventId=X traz todas as promoções do jogo, com o selo.
GOLDEN_SCAN = {  # casa -> (API de promoções, integração, link (ev = id do jogo), prefixo do id)
    "br365": ("https://www.br365.io/sports-native-api/api/v2/promotions", "24games2", "https://br365.io/sports#/event/{ev}", "br365"),
    "Velvet Spin": ("https://velvetspin.fun/sports-native-api-apuesterapido4/api/v2/promotions", "apuesterapido4",
                    "https://velvetspin.io/sports#/event/{ev}", "velvet"),
    # 14/12 (dono: "essas apostas da BETOU" — Golden Boost AJ Dybantsa rebotes 1,17 -> 1,50 no Lemos): mesma Altenar
    "Betou": ("https://betou.fun/sports-native-api/api/v2/promotions", "apuesterapido5", "https://betou.fun/sports#/event/{ev}", "betou"),
    # 14/12 (dono: "superodds golden boost da BETAROBET também"): mesma Altenar (a API ignora a integração; vai a do site)
    # 14/12 11h50 (dono: "NAO EXISTE a bet"): no betarobet.com o caminho SEM sufixo (/sports-native-api/) devolve boosts
    # de OUTRA casa (eram os da 99play: Barrett, Randle, Pistons). O site da Betaro usa /sports-native-api-apuesterapido4/
    # (a mesma integração da Velvet; conferido no navegador). A Betou usa mesmo o caminho sem sufixo.
    "Betaro": ("https://betarobet.com/sports-native-api-apuesterapido4/api/v2/promotions", "apuesterapido4",
               "https://betarobet.com/sports#/event/{ev}", "betaro"),
    # 17/12 (dono: "essa casa também tem odds golden"): mesma Altenar. 13h (dono: "chegaram na trunfo e não apitou"): aqui a
    # integração CONTA: o site usa 24games2 (pt.ctech.site, a mesma da br365: os boosts são os mesmos). Com outra integração
    # a API devolve os do 24games1 (de outra casa) -> as 6 primeiras postadas às 12h16 não eram da Trunfobet
    "Trunfobet": ("https://trunfopt.com/sports-native-api/api/v2/promotions", "24games2",
                  "https://trunfopt.com/sports#/event/{ev}", "trunfo"),
}
SO_GOLDEN = ("Velvet Spin", "Betou", "Betaro", "Trunfobet")  # nessas casas só vai Golden Boost (turbinada comum limita a conta)
GOLDEN_POR_RODADA = 15  # jogos consultados por rodada (1/min) por casa; cada jogo é reconsultado a cada 10 min
_golden = {}  # casa -> {"mapa": (quando, [ids]), "ev": {id: (quando, [itens])}}
_HDR = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}


def _golden_boosts(casa):
    api, integ, url, pref = GOLDEN_SCAN[casa]
    g = _golden.setdefault(casa, {"mapa": (0.0, []), "ev": {}})
    agora = time.time()
    # 14/12 (dono: "como pode chegar no peixe esperto primeiro antes da gente?" Towns Br365 só aparecia ~10 min depois):
    # o mapa {jogo: nº de boosts} vem a cada rodada (1/min); jogo NOVO ou com o nº de boosts mudado é consultado na hora
    antes = g.get("cont", {})
    r = requests.get(api + "/boosts", params={"integration": integ}, timeout=30, headers=_HDR)
    r.raise_for_status()
    cont = {str(k): v for k, v in (r.json().get("data") or {}).items()}
    g["mapa"], g["cont"] = (agora, list(cont)), cont
    evs = g["mapa"][1]
    for k in [k for k in g["ev"] if k not in evs]:  # jogo que saiu do mapa (começou/acabou o boost)
        g["ev"].pop(k, None)
    mudou = [ev for ev in evs if ev not in g["ev"] or antes.get(ev) != cont.get(ev)]
    for ev in mudou:
        g.setdefault("mudou_em", {})[ev] = agora
    # 18/12 (dono: "pq nao postou a do gianis na trunfo também? sempre tem na trunfo e na br365 a mesma aposta"): a Trunfobet
    # usa os boosts da br365 (24games2), mas o Giannis entrou num jogo que ela já tinha consultado -> saiu 15 min depois.
    # Jogo que mudou na br365 é reconsultado na hora nas casas da mesma integração.
    for c2, g2 in _golden.items():
        if c2 != casa and GOLDEN_SCAN.get(c2, ("", ""))[1] == integ:
            mudou += [ev for ev in evs if ev not in mudou and g2.get("mudou_em", {}).get(ev, 0) > g["ev"].get(ev, (0.0, []))[0]]
    velhos = sorted((ev for ev in evs if ev not in mudou and agora - g["ev"].get(ev, (0.0, []))[0] > 600),
                    key=lambda ev: g["ev"].get(ev, (0.0, []))[0])[:GOLDEN_POR_RODADA]
    pend = mudou + velhos
    for ev in pend:  # jogo nunca consultado primeiro, depois o mais antigo
        try:
            r = requests.get(api, params={"integration": integ, "eventId": ev}, timeout=20, headers=_HDR)
            r.raise_for_status()
            g["ev"][ev] = (time.time(), [d for d in r.json().get("data") or [] if "golden" in (d.get("badge") or "").lower()])
        except Exception as ex:
            log.error(f"AutoTracker: Golden Boost da {casa} no jogo {ev} falhou ({type(ex).__name__}: {ex})")
            break
        time.sleep(0.2)
    out = []
    for _, itens in g["ev"].values():
        for d in itens:
            o = _altenar_oferta(d, casa, pref, url)
            if o:
                o["selo"] = "Golden Boost"
                out.append(o)
    return out


def superodds_altenar(casa):
    """04/12: superodds de uma casa Altenar direto da API pública do site (sem login), no MESMO formato das
    ofertas do AutoTracker (casa, odd, normal, aumento, jogo, liga, esporte, inicio, url, pernas). br365 e Velvet Spin.
    05/12: + todos os Golden Boost jogo a jogo (GOLDEN_SCAN); nas casas de SO_GOLDEN, só eles."""
    out = []
    if casa in ALTENAR_CASAS:
        api, integ, url, pref = ALTENAR_CASAS[casa]
        r = requests.get(api, params={"integration": integ}, timeout=30, headers=_HDR)
        r.raise_for_status()
        out = [o for o in (_altenar_oferta(d, casa, pref, url) for d in r.json().get("data") or []) if o]
    if casa in GOLDEN_SCAN:
        try:
            ja = {o["id"] for o in out}
            out += [o for o in _golden_boosts(casa) if o["id"] not in ja]
        except Exception as ex:
            log.error(f"AutoTracker: Golden Boost da {casa} falhou ({type(ex).__name__}: {ex})")
    if casa in SO_GOLDEN:
        out = [o for o in out if "golden" in (o.get("selo") or "").lower()]
    try:  # 05/12: + os boosts que só aparecem dentro do jogo (a lista acima vem cortada em 20)
        ja = {o["id"] for o in out} | {i for o in out for i in o.get("odd_ids") or []}
        for o in (_boosts_jogos(casa) if BOOSTS_JOGOS and casa in ALTENAR_CASAS else []):
            if o["id"] in ja or o["odd_id"] in ja:
                continue
            if casa in SEM_PROP_FUTEBOL and o["esporte"] == "futebol" and _prop_jogador(o["pernas"][0]["texto"], o["jogo"], o["esporte"]):
                continue
            ja.add(o["id"])
            out.append(o)
    except Exception as ex:
        log.error(f"AutoTracker: boosts dos jogos da {casa} falharam ({type(ex).__name__}: {ex})")
    return out


def _justa_do_feed(ofs, feed, cid):
    """Velvet: põe na oferta do site a justa do AutoTracker da MESMA aposta. 05/12: pelo id da odd (o AutoTracker usa
    velvetspin:<jogo>:<odd>, o site manda oddIds); jogo pelo link + mesma odd só quando a oferta não traz o id."""
    por_ev, por_odd = {}, {}
    for f in feed or []:
        if f.get("casa") != cid or len(f.get("pernas") or []) != 1:
            continue
        partes = str(f.get("id") or "").split(":")
        if len(partes) == 3 and partes[2]:
            por_odd[partes[2]] = f
        m = re.search(r"/event/(\d+)", f.get("url") or "")
        if m:
            por_ev.setdefault(m.group(1), []).append(f)
    for o in ofs:
        if len(o.get("pernas") or []) != 1:
            continue
        ids = [str(i) for i in o.get("odd_ids") or []]
        if ids:
            f = next((por_odd[i] for i in ids if i in por_odd), None)
        else:
            f = next((f for f in por_ev.get(str(o.get("evento")), []) if abs((f.get("odd") or 0) - (o.get("odd") or 0)) < 0.011), None)
        if f is not None and abs((f.get("odd") or 0) - (o.get("odd") or 0)) < 0.011:
            o["justa"] = f.get("justa")


def superodds_br365():
    return superodds_altenar("br365")


# ---- 04/12: justa da PINNACLE (devig power da extensão do Carlin, winnil.fair_power) — não usa a justa do AutoTracker
PINNA_FILTRO = True   # odd turbinada abaixo da justa da Pinnacle (EV negativo) não posta
# 05/12 (Pistons x Celtics, Derrick White 3pt: saiu "Justa 1,700 · Vale 0,00%" e virou piada no grupo): EV abaixo disso
# também não posta. EV = odd / justa - 1.
EV_MIN = 0.0005  # Victor 05/12 (card): qualquer EV acima de 0; 0,05% = mínimo técnico pra nunca sair "Vale 0,00%"
_pinna = {"quando": 0.0, "idx": {}}


def _idx_pinnacle():
    """Jogos da Pinnacle (antes do jogo) por esporte, em cache de 60 s. Usa o mesmo leitor do OddsCup."""
    if time.time() - _pinna["quando"] > 60:
        import oddscup as OC
        idx, fora = {}, {}
        for esp in ("soccer", "basketball", "football", "hockey"):  # 18/12: + hóquei
            try:
                idx[esp] = OC._pinnacle_esporte(esp)
            except Exception as ex:
                log.error(f"AutoTracker: Pinnacle {esp} falhou ({type(ex).__name__}: {ex})")
                idx[esp] = (_pinna["idx"] or {}).get(esp) or []
                # 14/12 (dono: "IMPOSSIVEL nao ter o jogo do juventus na pinna"): a API da Pinnacle estava em MANUTENÇÃO
                # (503) e o post dizia "jogo não está na Pinnacle". Guarda o motivo para o post dizer a verdade
                fora[esp] = "Pinnacle em manutenção" if "503" in str(ex) else "Pinnacle fora do ar"
        _pinna.update(quando=time.time(), idx=idx, fora=fora)
    return _pinna["idx"]


_APELIDO_TIME = {"psg": "Paris Saint-Germain", "man utd": "Manchester United", "man united": "Manchester United",
                 "man city": "Manchester City", "inter": "Inter Milan", "inter milao": "Inter Milan", "atletico": "Atletico Madrid",
                 "spurs": "Tottenham Hotspur", "wolves": "Wolverhampton Wanderers", "nottm forest": "Nottingham Forest",
                 "bayern": "Bayern Munich", "leverkusen": "Bayer Leverkusen", "gladbach": "Borussia Monchengladbach",
                 "dortmund": "Borussia Dortmund", "rb leipzig": "RB Leipzig", "napoles": "Napoli", "milao": "AC Milan"}
_pinna_x = {"quando": 0.0, "d": None}


def _pinna_extras():
    """04/12 (Victor: "a Pinnacle tem esses mercados, só que em inglês"): especiais do futebol (Both Teams To Score,
    Team To Score First...), jogo-filho de ESCANTEIOS (units=Corners) e totais de TIME. Cache de 90 s."""
    if _pinna_x["d"] is not None and time.time() - _pinna_x["quando"] < 90:
        return _pinna_x["d"]
    import winnil as w
    tudo = w._get(f"{w.API}/sports/29/matchups?withSpecials=true&brandId=0")
    esp, esc = {}, {}
    for m in tudo:
        sp = m.get("special")
        pai = (m.get("parent") or {}).get("id") or m.get("parentId")
        if sp and pai:
            esp.setdefault(pai, []).append({"id": m["id"], "desc": (sp.get("description") or "").lower(),
                                            "ps": [(p.get("id"), p.get("name") or "") for p in m.get("participants") or []]})
        elif m.get("units") == "Corners" and pai:
            esc[pai] = m["id"]
    preco_p, tot, tt = {}, {}, {}
    for mk in w._get(f"{w.API}/sports/29/markets/straight?primaryOnly=false&withSpecials=true"):
        if mk.get("period") != 0:
            continue
        ps = mk.get("prices") or []
        for q in ps:
            if q.get("participantId") is not None and q.get("price") is not None:
                preco_p[q["participantId"]] = w.decimal(q["price"])
        d = {q.get("designation"): q for q in ps if q.get("price") is not None}
        if "over" in d and "under" in d and d["over"].get("points") is not None:
            par = (w.decimal(d["over"]["price"]), w.decimal(d["under"]["price"]))
            if mk.get("type") == "total":
                tot.setdefault(mk.get("matchupId"), {})[float(d["over"]["points"])] = par
            elif mk.get("type") == "team_total" and mk.get("side") in ("home", "away"):
                tt.setdefault((mk.get("matchupId"), mk["side"]), {})[float(d["over"]["points"])] = par
    _pinna_x.update(quando=time.time(), d={"esp": esp, "esc": esc, "preco": preco_p, "tot": tot, "tt": tt})
    return _pinna_x["d"]


_pinna_tt = {}  # esporte -> (quando, {(matchupId, "home"/"away"): {linha: (over, under)}})
_SPORT_ID = {"basketball": 4, "football": 15, "hockey": 19}


def _pinna_totais_time(esp):
    """18/12 (dono: "tem certeza que não tem a linha na pinna?" — Bucks Mais de 105,5): totais de TIME da Pinnacle no
    basquete/futebol americano (antes só no futebol). Cache de 90 s."""
    c = _pinna_tt.get(esp)
    if c and time.time() - c[0] < 90:
        return c[1]
    import winnil as w
    tt = {}
    for mk in w._get(f"{w.API}/sports/{_SPORT_ID[esp]}/markets/straight?primaryOnly=false"):
        if mk.get("type") != "team_total" or mk.get("period") != 0 or mk.get("side") not in ("home", "away"):
            continue
        d = {q.get("designation"): q for q in mk.get("prices") or [] if q.get("price") is not None}
        if "over" in d and "under" in d and d["over"].get("points") is not None:
            tt.setdefault((mk.get("matchupId"), mk["side"]), {})[float(d["over"]["points"])] = \
                (w.decimal(d["over"]["price"]), w.decimal(d["under"]["price"]))
    _pinna_tt[esp] = (time.time(), tt)
    return tt


# 18/12 (dono: "pode ligar" as props da NBA e o hóquei na Pinnacle): prop de jogador (NBA/NHL) = justa da Pinnacle
# (Player Props, 2 lados, sem a margem) na MESMA linha; linha diferente só pela escada da própria Pinnacle (quando houver
# mais de uma) ou, com uma linha só, Poisson nas contagens pequenas (gols/assistências/pontos do hóquei, tocos, roubos).
_PROP_STAT = {"PTS": {"points"}, "REB": {"rebounds"}, "AST": {"assists"}, "PRA": {"pts rebs asts"},
              "3PM": {"3 point fg", "threes made"}, "STL": {"steals"}, "BLK": {"blocked shots", "blocks"},
              "PR": {"pts rebs", "points rebounds"}, "PA": {"pts asts", "points assists"},
              "RA": {"rebs asts", "rebounds assists"}, "G": {"goals"}, "SOG": {"shots on goal"}, "SV": {"saves"},
              "A": {"assists"}, "P": {"points"},
              # 22/12 (Jenkins turnovers, Poeltl lances livres): nomes possíveis na Pinnacle
              "TOV": {"turnovers", "turnover"}, "FTA": {"free throws attempted", "free throw attempts", "fta"},
              "FTM": {"free throws made", "free throws", "ftm"}}
_PROP_CONTA = {"STL", "BLK", "3PM", "G", "A", "AST", "P", "PTS", "TOV", "FTA", "FTM"}  # (no hóquei PTS = gols+assistências: contagem pequena)
_pinna_props = {}


def _justa_prop_pinnacle(e, t, esp):
    import golazo_ev as GE
    import winnil as w
    c = _pinna_props.get(esp)
    if not c or time.time() - c[0] > 120:
        c = (time.time(), GE._pinnacle(esp))
        _pinna_props[esp] = c
    _, props, mk = c[1]
    alvo = _PROP_STAT.get(t.get("stat"))
    if not alvo or t.get("lado") not in ("over", "under") or t.get("linha") is None:
        return None
    nj = w.norm(t.get("jogador") or "")
    linhas = {}
    for p in props:
        if p.get("parentId") not in (None, e["id"]):
            continue
        d = p["special"].get("description") or ""
        um = p.get("units") or ""
        nome = d[: len(d) - len(um)].strip() if um and d.endswith(um) else d
        nome = re.sub(r"\s+total\s*$", "", nome, flags=re.I)
        nn = w.norm(nome)
        if not (nn == nj or (nn.split() and nj.split() and nn.split()[-1] == nj.split()[-1] and nn[0] == nj[0])):
            continue
        if GE._stat(um or d[len(nome):]) not in alvo:
            continue
        pid = {q.get("id"): str(q.get("name") or "").lower() for q in p.get("participants") or []}
        for mm in mk.get(p["id"], []):
            par = {pid.get(q.get("participantId")): q for q in mm.get("prices") or [] if q.get("points") is not None}
            if "over" in par and "under" in par:
                linhas[float(par["over"]["points"])] = (w.decimal(par["over"]["price"]), w.decimal(par["under"]["price"]))
    if not linhas:
        return None
    conta = t.get("stat") in _PROP_CONTA and (esp == "hockey" or t.get("stat") != "PTS")
    # NBA, 1 linha só e a da superodd é outra (ex.: SGA Pontos Mais de 29,5; Pinnacle 31,5): Normal com o desvio típico
    # da estatística (proporcional à linha); só até 6 pontos de distância (o resto fica sem justa)
    k = _PROP_DP.get(t.get("stat")) if not conta else None
    dp = (k[0] * float(t["linha"]) + k[1]) if k else None
    return _justa_prog_par(linhas, float(t["linha"]), t["lado"], contagem=conta, dp=dp)


# 21/12 (Towns 19,5 pts pela linha 23,5: saiu justa 1,34, o certo era ~1,41): desvio medido em ~2.100 jogos de jogador da NBA
# 2026-27 (projeção feita só com jogos anteriores). O antigo era pequeno demais em pontos e somas: exagerava o vale.
_PROP_DP = {"PTS": (0.12, 4.75), "REB": (0.20, 1.5), "AST": (0.30, 1.0), "PRA": (0.08, 6.25), "PR": (0.08, 6.0),
            "PA": (0.10, 5.25), "RA": (0.16, 2.25)}


def _justa_pinna_extra(e, inv, t, times):
    """Justa Pinnacle (power, igual à extensão) de ambas marcam / primeiro gol / escanteios / total de time (futebol)."""
    import winnil as w
    x = _pinna_extras()
    lado = None
    if t.get("time"):
        lado = "home" if t["time"] == times[0] else "away"
        if inv:
            lado = "away" if lado == "home" else "home"
    if t["tipo"] in ("ambas", "primeiro_gol"):
        um_tempo = t.get("periodo") == "1t"
        for sp in x["esp"].get(e["id"]) or []:
            d = sp["desc"]
            if t["tipo"] == "ambas":
                if "both teams to score" not in d or ("half" in d) != um_tempo or re.search(r"\bor\b|\band\b|&|\+", d.replace("both teams to score", "")):
                    continue
                alvo = "yes" if t["sim"] else "no"
            else:
                if not re.search(r"(?:team|first) to score first|first team to score|to score first goal|first goal", d) or "half" in d:
                    continue
                alvo = _nl(e["casa"] if lado == "home" else e["fora"])
            odds = [x["preco"].get(pid) for pid, _ in sp["ps"]]
            if len(odds) < 2 or None in odds:
                continue
            fs = w.fair_power(odds)
            for (pid, nome), f in zip(sp["ps"], fs):
                n = _nl(nome)
                if n == alvo or (t["tipo"] == "primeiro_gol" and _time_n(nome, [e["casa"] if lado == "home" else e["fora"]])
                                 and not _time_n(nome, [e["fora"] if lado == "home" else e["casa"]])):
                    return f
        return None
    if t["tipo"] == "escanteios" and t.get("periodo") == "ft":
        # 19/12 (dono: "tenho certeza que tem o jogo na pinna" — 99play "Bournemouth - Total de escanteios: Mais de 5.5"):
        # escanteios de UM time = total de time do jogo-filho de escanteios (antes usava o total do jogo e não achava)
        if t.get("time"):
            return _justa_prog_par(x["tt"].get((x["esc"].get(e["id"]), lado)) or {}, t["linha"], t["lado"], contagem=True) if lado else None
        return _justa_prog_par(x["tot"].get(x["esc"].get(e["id"])) or {}, t["linha"], t["lado"], contagem=True)
    if t["tipo"] == "time_total" and t.get("periodo") == "ft" and lado:
        return _justa_prog_par(x["tt"].get((e["id"], lado)) or {}, t["linha"], t["lado"], contagem=True)
    return None


def _justa_marca_tempos(mid, lado, sim=True):
    """22/12 (dono: "isso aqui também tem na pinna"): 'time marca nos dois tempos' não existe pronto na Pinnacle; sai das
    partes dela (sem margem): P(marca no 1º tempo) pela especial "<time> To Score? 1st Half" e o total de gols do time no
    jogo (team total) -> Poisson: λ2 = λ jogo - λ 1º tempo; P = P1 x (1 - e^-λ2). Estimada (aparece como progressão)."""
    import math
    import winnil as w
    c = _pinna_qualif.get("esp")
    if not c or time.time() - c[0] > 120:
        c = (time.time(), w._get(f"{w.API}/sports/29/matchups?withSpecials=true&brandId=0"),
             w._get(f"{w.API}/sports/29/markets/straight?primaryOnly=false&withSpecials=true"))
        _pinna_qualif["esp"] = c
    _, ms, mk = c
    pai = next((m for m in ms if m.get("id") == mid), None)
    if not pai:
        return None
    nome = next((p.get("name") for p in pai.get("participants") or [] if p.get("alignment") == lado), None)
    sp = next((m for m in ms if m.get("parentId") == mid and m.get("special")
               and (m["special"].get("description") or "").strip().lower() == f"{nome} to score? 1st half".lower()), None)
    if not nome or not sp:
        return None
    ids = {p["id"]: (p.get("name") or "").lower() for p in sp.get("participants") or []}
    pr = {ids.get(q.get("participantId")): q.get("price") for x in mk if x.get("matchupId") == sp["id"] for q in x.get("prices") or []}
    if "yes" not in pr or "no" not in pr:
        return None
    f1 = w.fair_power([w.decimal(pr["yes"]), w.decimal(pr["no"])])
    p1 = 1 / f1[0]
    tt = _pinna_extras()["tt"].get((mid, lado)) or {}   # totais de time do futebol (mesma fonte do time_total)
    if not tt or p1 >= 1:
        return None
    L = min(tt, key=lambda x: abs(x - 1.5))
    po = 1 / w.fair_power(list(tt[L]))[0]   # P(gols do time > L)

    def p_mais(lam):
        return 1 - sum(math.exp(-lam) * lam ** k / math.factorial(k) for k in range(int(L) + 1))
    lo, hi = 0.01, 8.0
    for _ in range(60):
        mid_ = (lo + hi) / 2
        lo, hi = (mid_, hi) if p_mais(mid_) < po else (lo, mid_)
    lam = (lo + hi) / 2
    lam1 = -math.log(1 - p1)
    p2 = 1 - math.exp(-max(lam - lam1, 0.01))
    p = p1 * p2 if sim else 1 - p1 * p2
    return round(1 / p, 3) if 0 < p < 1 else None


_pinna_qualif = {}


def _justa_qualificar(mid, lado):
    """22/12 (dono: "tem mercado na pinna"): 'para qualificar' = moneyline de 2 lados do período 8 (prorrogação/pênaltis
    inclusos) no jogo da Pinnacle; justa pelo power (igual à extensão)."""
    import winnil as w
    c = _pinna_qualif.get("x")
    if not c or time.time() - c[0] > 120:
        mk = {}
        for x in w._get(f"{w.API}/sports/29/markets/straight?primaryOnly=false&withSpecials=false"):
            if x.get("period") == 8 and x.get("type") == "moneyline":
                pr = {q.get("designation"): q.get("price") for q in x.get("prices") or []}
                if "home" in pr and "away" in pr and "draw" not in pr:
                    mk[x.get("matchupId")] = pr
        c = (time.time(), mk)
        _pinna_qualif["x"] = c
    pr = c[1].get(mid)
    if not pr or lado not in ("home", "away"):
        return None
    f = w.fair_power([w.decimal(pr["home"]), w.decimal(pr["away"])])
    return f[0] if lado == "home" else f[1]


def _justa_pinnacle(o):
    """(justa, ev, motivo): justa da Pinnacle da superodd inteira (produto das pernas). motivo = por que não tem."""
    try:
        import oddscup as OC
        jogo, esp_feed = o.get("jogo", ""), o.get("esporte")
        times = [x.strip() for x in re.split(r"\s+[xX]\s+", jogo) if x.strip()]
        esp = _ESP.get(esp_feed) or "soccer"
        ini = _ini(o)
        if len(times) != 2 or not ini or esp not in ("soccer", "basketball", "football", "hockey"):
            return None, None, "jogo não comparável"
        e, inv = OC._par_evento(_idx_pinnacle(), esp, times[0], times[1], ini, liga=o.get("liga") or "")
        if not e:  # 04/12: apelido da casa x nome da Pinnacle ("PSG" x "Paris Saint-Germain")
            ap = [_APELIDO_TIME.get(_nl(x), x) for x in times]
            if ap != times:
                e, inv = OC._par_evento(_idx_pinnacle(), esp, ap[0], ap[1], ini, liga=o.get("liga") or "")
        if not e:
            return None, None, (_pinna.get("fora") or {}).get(esp) or "jogo não está na Pinnacle"
        justa = 1.0
        for p in o.get("pernas") or []:
            mg = re.match(r"\s*multi[\s-]*gols?\s*:?\s*(\d+)\s*(?:-|–|a|até)\s*(\d+)\s*$", p.get("texto") or "", re.I)  # 17/12 só do jogo
            if mg and esp == "soccer" and not re.search(r"tempo|half", p.get("texto") or "", re.I):
                f = _justa_faixa_gols(OC, e, int(mg.group(1)), int(mg.group(2)))
                if not f:
                    return None, None, "mercado sem linha na Pinnacle"
                justa *= f
                continue
            t = _tip_99play(p.get("texto", ""), jogo, esp_feed)
            f = None
            if t and t.get("periodo", "ft") == "ft":
                lado = None
                if t["tipo"] in ("vencedor", "handicap", "dnb", "classificar", "marca_tempos") or (t["tipo"] == "chance_dupla" and t.get("time")):
                    lado = "home" if t.get("time") == times[0] else "away"
                    if inv:
                        lado = "away" if lado == "home" else "home"
                if t["tipo"] == "vencedor":
                    f = OC._justa_perna(e, "1x2" if esp == "soccer" else "ML", lado, None, esp)
                elif t["tipo"] == "empate" and esp == "soccer":
                    f = OC._justa_perna(e, "1x2", "draw", None, esp)
                elif t["tipo"] == "marca_tempos" and esp == "soccer" and lado:   # 22/12 Sporting "marcar em ambos os tempos"
                    f = _justa_marca_tempos(e["id"], lado, t.get("sim", True))
                    _PROG["usou"] = _PROG["usou"] or bool(f)
                elif t["tipo"] == "classificar" and esp == "soccer":   # 22/12 Leicester "para qualificar" (Pinnacle: período 8)
                    f = _justa_qualificar(e["id"], lado)
                elif t["tipo"] == "dnb" and esp == "soccer":
                    f = OC._justa_perna(e, "DNB", lado, None, esp)
                elif t["tipo"] == "chance_dupla" and esp == "soccer":
                    dc = "dc_12" if not t.get("com_empate") else ("dc_1x" if lado == "home" else "dc_x2")
                    f = OC._justa_perna(e, "DC", dc, None, esp)
                elif t["tipo"] == "total":  # basquete: total da Pinnacle já tem prorrogação (igual à superodd)
                    f = OC._fair(e, "Total", t["lado"], t["linha"]) or \
                        _justa_prog_par(e.get("total") or {}, t["linha"], t["lado"], contagem=esp in ("soccer", "hockey"),
                                        dp=PROG_DP["total"] if esp == "basketball" else None)  # 06/12: progressão
                elif t["tipo"] == "handicap":
                    f = OC._fair(e, "Handicap", lado, t["handicap"]) or \
                        _justa_prog_handicap(e.get("spread") or {}, t["handicap"], lado,
                                             dp=PROG_DP["handicap"] if esp == "basketball" else None)
                elif t["tipo"] == "jogador" and esp in ("basketball", "hockey"):
                    f = _justa_prop_pinnacle(e, t, esp)
                elif t["tipo"] == "time_total" and esp in _SPORT_ID and t.get("time") in times:
                    lado = "home" if t["time"] == times[0] else "away"
                    if inv:
                        lado = "away" if lado == "home" else "home"
                    f = _justa_prog_par(_pinna_totais_time(esp).get((e["id"], lado)) or {}, t["linha"], t["lado"],
                                        contagem=esp == "hockey",
                                        dp=PROG_DP["time_total"] if esp == "basketball" else None, longe=True)
                elif esp == "soccer" and t["tipo"] in ("ambas", "primeiro_gol", "escanteios", "time_total"):
                    f = _justa_pinna_extra(e, inv, t, times)
            elif t and esp == "soccer" and t["tipo"] == "ambas":  # ambas marcam do 1º tempo
                f = _justa_pinna_extra(e, inv, t, times)
            if not f:
                return None, None, "mercado sem linha na Pinnacle"
            justa *= f
        if justa == 1.0:
            return None, None, "mercado sem linha na Pinnacle"
        justa = round(justa, 3)
        return justa, (o.get("odd") or 0) / justa - 1, None
    except Exception as ex:
        log.error(f"AutoTracker: justa Pinnacle falhou ({type(ex).__name__}: {ex})")
        return None, None, "Pinnacle fora do ar"


def _p_gols_min(OC, e, n):
    """P(n ou mais gols) pela Pinnacle: linha n-0,5; sem ela (jogo de muito gol não tem 2,5), a asiática n,0 com a n+0,5
    (Over n,0 devolve com n gols: justa = 1 + P(<=n-1)/P(>=n+1)) ou a Under n-1,0 com a n-1,5. None = não dá."""
    if n <= 0:
        return 1.0
    fo = OC._fair(e, "Total", "over", n - 0.5)
    if fo:
        return 1 / fo
    fo_int, fo_meia = OC._fair(e, "Total", "over", float(n)), OC._fair(e, "Total", "over", n + 0.5)
    if fo_int and fo_meia:
        return 1 - (1 / fo_meia) * (fo_int - 1)
    if n >= 2:
        fu_int, fu_meia = OC._fair(e, "Total", "under", float(n - 1)), OC._fair(e, "Total", "under", n - 1.5)
        if fu_int and fu_meia:
            return (1 / fu_meia) * (fu_int - 1)
    return None


FAIXA_CAUDA = "poisson"  # ponta de cima do Multi-gols sem linha na Pinnacle: "poisson" (estimada, Victor escolheu 05/12) ou "3%"


def _p_gols_poisson(OC, e, n):
    """P(n ou mais gols) estimada por Poisson ajustada à linha de total mais equilibrada da Pinnacle."""
    import math
    pts = [(m, _p_gols_min(OC, e, m)) for m in range(1, 8)]
    pts = [(m, p) for m, p in pts if p is not None and 0.02 < p < 0.98]
    if not pts:
        return None
    m, p = min(pts, key=lambda x: abs(x[1] - 0.5))

    def pmin(k, lam):
        return 1 - sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k))
    lo, hi = 0.05, 12.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if pmin(m, mid) < p else (lo, mid)
    return pmin(n, (lo + hi) / 2)


def _justa_faixa_gols(OC, e, a, b):
    """05/12 (Victor, Barcelona x Celta "Multi-gols: 3-6"): P(a..b gols) = P(Over a-0,5) da Pinnacle menos a ponta de
    cima P(Over b+0,5); sem essa linha na Pinnacle, estima por Poisson (FAIXA_CAUDA; reserva: 3%). Justa truncada em 3
    casas, igual à extensão do Carlin."""
    p = _p_gols_min(OC, e, a)
    if p is None:
        return None
    cauda = _p_gols_min(OC, e, b + 1)
    if cauda is None:
        cauda = (_p_gols_poisson(OC, e, b + 1) if FAIXA_CAUDA == "poisson" else None) or 0.03
    p -= cauda
    if p <= 0.02:
        return None
    return int(1000 / p) / 1000


# ---- 06/12 (Erik, Jokic Assist. Mais 7.5 na Velvet saiu "sem a linha"): PROGRESSÃO DE LINHA. Quando a casa sharp
# não tem a linha exata, a justa é deduzida das linhas que ela TEM (principal, alternativas, escada "8+"): probabilidade
# justa de cada linha (já sem margem) -> interpola em logit entre as vizinhas; fora da escada, estende 1 degrau pela
# inclinação das 2 mais próximas; com 1 linha só, Poisson (contagem: gols, escanteios, stats de jogador) ou Normal
# (total/handicap de basquete, desvio PROG_DP). A justa sai marcada "estimada por progressão de linha".
_PROG = {"usou": False}
PROG_DP = {"total": 13.0, "handicap": 12.0, "time_total": 11.0}  # NBA: desvio do total de pontos, da margem final e dos pontos de um time


def _progressao(pontos, linha, contagem=False, dp=None, longe=False):
    """P(Over `linha`) a partir de [(linha, P(Over) justa)]. None = não dá pra deduzir com segurança."""
    import math
    pts = sorted({round(float(x), 2): pr for x, pr in pontos if pr and 0.005 < pr < 0.995}.items())
    if not pts:
        return None
    exato = dict(pts).get(round(float(linha), 2))
    if exato:
        return exato
    lg = lambda q: math.log(q / (1 - q))
    inv = lambda z: 1 / (1 + math.exp(-z))
    abaixo = [x for x in pts if x[0] < linha]
    acima = [x for x in pts if x[0] > linha]
    if abaixo and acima:  # entre duas linhas: interpola
        (x0, p0), (x1, p1) = abaixo[-1], acima[0]
        r = inv(lg(p0) + (lg(p1) - lg(p0)) * (linha - x0) / (x1 - x0))
    elif len(pts) >= 2:  # fora da escada: estende pela inclinação das 2 mais próximas, no máx. 1 degrau
        (x0, p0), (x1, p1) = (pts[-2], pts[-1]) if acima == [] else (pts[0], pts[1])
        perto = pts[-1][0] if acima == [] else pts[0][0]
        if abs(linha - perto) > max(abs(x1 - x0), 1.0) + 1e-9 or lg(p1) >= lg(p0):
            if not (longe and dp and abs(linha - perto) <= 6):
                return None
            # 18/12 total de time da NBA (Bucks Mais de 105,5 com a Pinnacle de 108,5 a 112,5): Normal pela linha mais perto
            x0, p0 = (pts[-1] if acima == [] else pts[0])
            mu = x0 - _norm_inv(1 - p0) * dp
            r = 1 - 0.5 * (1 + math.erf((linha - mu) / (dp * math.sqrt(2))))
        else:
            r = inv(lg(p0) + (lg(p1) - lg(p0)) * (linha - x0) / (x1 - x0))
    elif contagem:  # 1 linha só: Poisson com a média que reproduz essa linha
        x0, p0 = pts[0]
        n0 = math.floor(x0) + 1  # Over x0 = n0 ou mais
        def p_min(n, lam):
            return 1 - sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(n))
        lo, hi = 0.01, 80.0
        for _ in range(80):
            md = (lo + hi) / 2
            lo, hi = (md, hi) if p_min(n0, md) < p0 else (lo, md)
        if abs(linha - x0) > max(3.0, 0.35 * x0):
            return None
        r = p_min(math.floor(linha) + 1, (lo + hi) / 2)
    elif dp:  # 1 linha só, basquete (jogo): Normal
        x0, p0 = pts[0]
        if abs(linha - x0) > 6:
            return None
        z0 = _norm_inv(1 - p0)
        mu = x0 - z0 * dp
        r = 1 - 0.5 * (1 + math.erf((linha - mu) / (dp * math.sqrt(2))))
    else:
        return None
    if not 0.01 < r < 0.99:
        return None
    _PROG["usou"] = True
    return r


def _norm_inv(q):
    import math
    lo, hi = -8.0, 8.0
    for _ in range(80):
        md = (lo + hi) / 2
        lo, hi = (md, hi) if 0.5 * (1 + math.erf(md / math.sqrt(2))) < q else (lo, md)
    return (lo + hi) / 2


def _fair_meia(linha):
    """Progressão só com linhas .5 (sem devolução) — linha inteira/quarto não entra (asiática tem push)."""
    return abs((float(linha) * 2) % 2 - 1) < 1e-9


def _justa_prog_par(linhas, alvo, lado, contagem=False, dp=None, longe=False):
    """linhas = {linha: (odd over, odd under)} (Pinnacle). Justa do lado na linha alvo, exata ou por progressão."""
    import winnil as w
    if alvo in linhas:
        fo, fu = w.fair_power(list(linhas[alvo]))
        return fo if lado == "over" else fu
    if not _fair_meia(alvo):
        return None
    pts = []
    for x, par in linhas.items():
        if _fair_meia(x):
            fo, fu = w.fair_power(list(par))
            pts.append((x, 1 / fo))
    po = _progressao(pts, alvo, contagem, dp, longe)
    if po is None:
        return None
    return int(1000 / (po if lado == "over" else 1 - po)) / 1000


def _justa_prog_handicap(spread, hcp, lado, dp=None):
    """spread = {handicap da casa: (odd casa, odd fora)}. Handicap do lado escolhido (hcp) por progressão."""
    h_casa = hcp if lado == "home" else -hcp
    # "P(casa cobre h)" cresce com h -> vira "Over" trocando o sinal: P(margem > -h)
    linhas = {-h: par for h, par in spread.items()}
    j = _justa_prog_par(linhas, -h_casa, "over", False, dp)
    if j is None or lado == "home":
        return j
    return int(1000 / (1 - 1 / j)) / 1000 if j > 1 else None


# ---- 04/12: FanDuel (basquete sem justa na Pinnacle/AutoTracker). Devig = extensão "FanDuel EV+ Calculator 2.1 by Carlin":
# mesmo método power da Pinnacle, mas a justa é ARREDONDADA em 3 casas (não truncada). API pública do sportsbook (NJ).
FD_API = "https://sbapi.nj.sportsbook.fanduel.com/api"
FD_AK = "FhMFpcPWXMeyZxOx"
_fd_cache = {}
# stat do leitor -> (aba da FanDuel, pedaço do marketType)
FD_STAT = {"PTS": ("player-points", "TOTAL_POINTS"), "REB": ("player-rebounds", "TOTAL_REBOUNDS"),
           "AST": ("player-assists", "TOTAL_ASSISTS"), "3PM": ("player-threes", "MADE_THREES"),
           "PRA": ("player-combos", "PTS_+_REB_+_AST"), "PR": ("player-combos", "PTS_+_REB"),
           "PA": ("player-combos", "PTS_+_AST"), "RA": ("player-combos", "REB_+_AST"),
           # 22/12: turnovers / lances livres (a aba muda; procura em várias)
           "TOV": ("player-defense", "TURNOVERS"), "FTA": ("player-points", "FREE_THROWS_ATTEMPTED"),
           "FTM": ("player-points", "FREE_THROWS_MADE")}
FD_ABAS_EXTRA = ("player-defense", "player-points", "popular", "player-props", "player-combos")


def _fd_get(caminho, seg=120, **params):
    chave = (caminho, tuple(sorted(params.items())))
    if chave in _fd_cache and time.time() - _fd_cache[chave][0] < seg:
        return _fd_cache[chave][1]
    r = requests.get(f"{FD_API}/{caminho}", params=dict(params, _ak=FD_AK), timeout=25,
                     headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    r.raise_for_status()
    d = r.json()
    _fd_cache[chave] = (time.time(), d)
    if len(_fd_cache) > 200:
        _fd_cache.pop(next(iter(_fd_cache)))
    return d


def _fd_k(odds):
    """k do método power (igual calculateFairOdd da extensão: Newton a partir de k=1, soma 0,5..1,5, k 0,5..1,5)."""
    import math
    p = [1 / o for o in odds]
    if not 0.5 <= sum(p) <= 1.5:
        return None
    k = 1.0
    for _ in range(20):
        f = sum(x ** k for x in p) - 1
        d = sum(x ** k * math.log(x) for x in p)
        if abs(d) < 1e-9:
            break
        diff = f / d
        k -= diff
        if abs(diff) < 1e-9:
            break
    return k if 0.5 <= k <= 1.5 else None


def _fd_dec(r):
    try:
        return float(r["winRunnerOdds"]["trueOdds"]["decimalOdds"]["decimalOdds"])
    except (KeyError, TypeError, ValueError):
        return None


def _fd_nome(nome_mercado, jogador):
    """'Victor Wembanyama - Alt Pts + Reb' ou 'V Wembanyama - ...' é do jogador 'Victor Wembanyama'."""
    m, j = _nl(nome_mercado).split(" - ")[0].strip(), _nl(jogador).split()
    if not j or not m:
        return False
    if m == " ".join(j) or m.startswith(" ".join(j) + " "):
        return True
    mp = m.split()
    return len(mp) >= 2 and mp[-1] == j[-1] and mp[0][0] == j[0][0]


def _fd_evento(times, ini):
    """eventId da FanDuel do jogo (nome "Visitante @ Mandante"; jogos virtuais com apelido entre parênteses ficam fora)."""
    d = _fd_get("content-managed-page", 300, page="CUSTOM", customPageId="nba", timezone="America/New_York")
    for ev in ((d.get("attachments") or {}).get("events") or {}).values():
        nome = ev.get("name") or ""
        if "@" not in nome or "(" in nome:
            continue
        lados = [x.strip() for x in nome.split("@")]
        try:
            dt = datetime.fromisoformat(ev["openDate"].replace("Z", "+00:00"))
        except Exception:
            continue
        if ini and abs((dt - ini).total_seconds()) > 4 * 3600:
            continue
        if all(_time_n(t, lados) for t in times) and len({_time_n(t, lados) for t in times}) == 2:
            return ev.get("eventId"), d
    return None, d


# 08/12 (sim no servidor com os nomes REAIS da FanDuel): o "pedaço do marketType" do FD_STAT errava 3 coisas —
# (1) a linha principal de bolas de 3 é PLAYER_X_TOTAL_MADE_3_POINT_FIELD_GOALS (não tem "MADE_THREES") e a escada é
# "3+_MADE_THREES" (sem TO_): bola de 3 NUNCA tinha justa da FanDuel; (2) "PTS_+_REB" e "REB_+_AST" também casam com a
# escada de Pts+Reb+Ast (ALT_TOTAL_PTS_+_REB_+_AST): Pts+Reb e Reb+Ast pegavam a odd do PRA e a justa saía MUITO baixa
# (ex.: Pts+Reb 9,5 = 1,295 em vez de 1,956 -> "Vale" inflado); (3) a principal dos combos chama TOTAL_POINTS_+_ASSISTS
# etc. e não era achada. Agora cada marketType vira (forma, stat) exata: principal / alt / mais ("N+" = Over N-0,5).
_FD_TOK = {"POINTS": "P", "POINT": "P", "PTS": "P", "REBOUNDS": "R", "REBOUND": "R", "REB": "R", "REBS": "R",
           "ASSISTS": "A", "ASSIST": "A", "AST": "A", "ASTS": "A"}
_FD_SOMA = {"P": "PTS", "R": "REB", "A": "AST", "PR": "PR", "PA": "PA", "RA": "RA", "PRA": "PRA"}


def _fd_stat_n(s):
    """Pedaço da stat no marketType da FanDuel -> stat do leitor ("POINTS_+_ASSISTS" e "PTS_+_AST" = PA). Dúvida = None."""
    s = (s or "").upper().strip("_ ")
    if re.search(r"TURNOVER", s):   # 22/12
        return "TOV"
    if re.search(r"FREE_?THROW", s):
        return "FTA" if re.search(r"ATTEMPT", s) else "FTM" if re.search(r"MADE", s) else None
    if re.search(r"THREE|3_POINT|3PT|3_PT|3PM", s):
        return "3PM"
    letras = set()
    for parte in re.split(r"_?\+_?|_AND_|_&_", s):
        for x in [x for x in parte.split("_") if x]:
            if x not in _FD_TOK:
                return None
            letras.add(_FD_TOK[x])
    return _FD_SOMA.get("".join(c for c in "PRA" if c in letras))


def _fd_forma(mt):
    """marketType -> (forma, stat, N): "principal" (PLAYER_A_TOTAL_ASSISTS: Over/Under), "alt" (PLAYER_A_ALT_TOTAL_...: escada,
    só Over) ou "mais" (TO_RECORD_8+_ASSISTS, 3+_MADE_THREES: um runner por jogador = Over N-0,5). Quarto/tempo/duplo-duplo: None."""
    mt = (mt or "").upper()
    if re.search(r"QUARTER|HALF|1ST|2ND|3RD|4TH|FIRST|DOUBLE|TRIPLE|TEAM|PERIOD|MOST|ODD|EVEN|_Q[1-4](?:_|$)", mt):
        return None
    m = re.search(r"(\d+)\+_(.+)$", mt)
    if m:
        st = _fd_stat_n(m.group(2))
        return ("mais", st, int(m.group(1))) if st else None
    m = re.match(r"PLAYER_[A-Z]+_(ALT_)?(?:TOTAL_)?(.+)$", mt)
    if m:
        st = _fd_stat_n(m.group(2))
        return ("alt" if m.group(1) else "principal", st, None) if st else None
    return None


def _fd_e(m, forma, stat):
    f = _fd_forma(m.get("marketType"))
    return bool(f) and f[0] == forma and f[1] == stat


def _fd_justa_perna(t, times, ini):
    """Justa FanDuel de UMA perna de basquete: prop de jogador (linha principal ou alternativa) ou ML/spread/total."""
    eid, pag = _fd_evento(times, ini)
    if not eid:
        return None
    if t["tipo"] == "jogador":
        aba = FD_STAT.get(t["stat"], (None, None))[0]
        if not aba:
            return None
        def mercados(aba_, stat_):  # 08/12: principal e ALT do jogador, pela forma EXATA do marketType (_fd_forma)
            mk_ = ((_fd_get("event-page", 120, eventId=eid, tab=aba_).get("attachments") or {}).get("markets") or {}).values()
            return [m for m in mk_ if str(m.get("eventId")) == str(eid)
                    and (_fd_e(m, "principal", stat_) or _fd_e(m, "alt", stat_))
                    and _fd_nome(m.get("marketName"), t["jogador"])]

        def principal_de(ms):
            p_ = next((m for m in ms if (_fd_forma(m.get("marketType")) or ("",))[0] == "principal"
                       and len(m.get("runners") or []) == 2), None)
            par_ = {(r.get("result") or {}).get("type"): r for r in (p_ or {}).get("runners") or []}
            return par_ if "OVER" in par_ and "UNDER" in par_ else None
        meus = mercados(aba, t["stat"])
        if not meus and t["stat"] in ("TOV", "FTA", "FTM"):   # 22/12: aba incerta -> procura nas outras
            for ab in FD_ABAS_EXTRA:
                if ab != aba and (meus := mercados(ab, t["stat"])):
                    break
        par = principal_de(meus)
        tem_principal = par is not None
        if par is None and t["stat"] in ("PR", "PA", "RA", "PRA"):
            # 04/12: combo (Pts+Reb etc.) sem a linha principal -> margem tirada da linha principal de
            # PONTOS do mesmo jogador (mesmo jogo, mesma casa)
            par = principal_de(mercados("player-points", "PTS"))
        if par is None:
            return None
        k = _fd_k([_fd_dec(par["OVER"]), _fd_dec(par["UNDER"])])
        if not k:
            return None
        lado = "OVER" if t["lado"] == "over" else "UNDER"
        if tem_principal and abs(float(par[lado].get("handicap") or 0) - t["linha"]) < 1e-9:
            return round(_fd_dec(par[lado]) ** k, 3)
        # 06/12: linha alternativa -> P(Over) justa de TODAS as linhas do jogador (principal, ALT e a escada "8+ Assists",
        # que a FanDuel tem em vez da ALT em assistências/rebotes/pontos), margem tirada com o k da principal.
        pts = []
        if tem_principal:
            pts.append((float(par["OVER"].get("handicap") or 0), (1 / _fd_dec(par["OVER"])) ** k))
        for m in meus:
            if not _fd_e(m, "alt", t["stat"]):
                continue
            for r in m.get("runners") or []:
                mm = re.search(r"\b(over)\s+(\d+(?:\.\d+)?)", _nl(r.get("runnerName")))
                if mm and _fd_dec(r):
                    pts.append((float(mm.group(2)), (1 / _fd_dec(r)) ** k))
        # escada "N+" (TO_RECORD_8+_ASSISTS, 3+_MADE_THREES, TO_RECORD_25+_PTS_+_AST...): runner = jogador, Over N-0,5
        mk_ = ((_fd_get("event-page", 120, eventId=eid, tab=aba).get("attachments") or {}).get("markets") or {}).values()
        for m in mk_:
            f_ = _fd_forma(m.get("marketType"))
            if not f_ or f_[0] != "mais" or f_[1] != t["stat"] or str(m.get("eventId")) != str(eid):
                continue
            for r in m.get("runners") or []:
                if _fd_nome(r.get("runnerName") or "", t["jogador"]) and _fd_dec(r):
                    pts.append((f_[2] - 0.5, (1 / _fd_dec(r)) ** k))
        po = _progressao(pts, t["linha"], contagem=True)
        if po is None:
            return None
        return int(1000 / (po if lado == "OVER" else 1 - po)) / 1000
    # jogo: ML / spread / total (na página nba)
    mk = [m for m in ((pag.get("attachments") or {}).get("markets") or {}).values() if str(m.get("eventId")) == str(eid)]
    def achar(tipo):
        return next((m for m in mk if m.get("marketType") == tipo and len(m.get("runners") or []) == 2), None)
    if t["tipo"] == "vencedor":
        m = achar("MONEY_LINE")
        if not m:
            return None
        odds = [_fd_dec(r) for r in m["runners"]]
        i = next((n for n, r in enumerate(m["runners"]) if _time_n(r.get("runnerName"), [t["time"]])), None)
    elif t["tipo"] == "handicap":
        m = achar("MATCH_HANDICAP_(2-WAY)")
        if not m:
            return None
        odds = [_fd_dec(r) for r in m["runners"]]
        i = next((n for n, r in enumerate(m["runners"]) if _time_n(r.get("runnerName"), [t["time"]])
                  and abs(float(r.get("handicap") or 0) - t["handicap"]) < 1e-9), None)
        meu = next((r for r in m["runners"] if _time_n(r.get("runnerName"), [t["time"]])), None)
        if i is None and meu is not None and None not in odds and (k := _fd_k(odds)):  # 06/12: progressão (Normal)
            p_meu = (1 / _fd_dec(meu)) ** k
            # "margem do meu time > -h": Over da linha -h
            po = _progressao([(-float(meu.get("handicap") or 0), p_meu)], -t["handicap"], dp=PROG_DP["handicap"])
            return int(1000 / po) / 1000 if po else None
    elif t["tipo"] == "total":
        m = achar("TOTAL_POINTS_(OVER/UNDER)")
        if not m:
            return None
        odds = [_fd_dec(r) for r in m["runners"]]
        i = next((n for n, r in enumerate(m["runners"]) if (mm := re.search(r"(over|under)\s+(\d+(?:\.\d+)?)", _nl(r.get("runnerName"))))
                  and mm.group(1) == t["lado"] and abs(float(mm.group(2)) - t["linha"]) < 1e-9), None)
        ov = next((r for r in m["runners"] if re.search(r"\bover\b", _nl(r.get("runnerName")))), None)
        if i is None and ov is not None and None not in odds and (k := _fd_k(odds)):  # 06/12: progressão (Normal)
            linha_fd = float(ov.get("handicap") or re.search(r"(\d+(?:\.\d+)?)", ov.get("runnerName") or "0").group(1))
            po = _progressao([(linha_fd, (1 / _fd_dec(ov)) ** k)], t["linha"], dp=PROG_DP["total"])
            return int(1000 / (po if t["lado"] == "over" else 1 - po)) / 1000 if po else None
    else:
        return None
    if i is None or None in odds:
        return None
    k = _fd_k(odds)
    return round(odds[i] ** k, 3) if k else None


def _justa_fanduel(o):
    """(justa, ev, motivo) pela FanDuel — só basquete (NBA)."""
    try:
        jogo, esp_feed = o.get("jogo", ""), o.get("esporte")
        if (_ESP.get(esp_feed) or "soccer") != "basketball":
            return None, None, "FanDuel só no basquete"
        times = [x.strip() for x in re.split(r"\s+[xX]\s+", jogo) if x.strip()]
        justa = 1.0
        for p in o.get("pernas") or []:
            t = _tip_99play(p.get("texto", ""), jogo, esp_feed)
            f = _fd_justa_perna(t, times, _ini(o)) if t and t.get("periodo", "ft") == "ft" else None
            if not f:
                return None, None, "sem a linha na FanDuel"
            justa *= f
        justa = round(justa, 3)
        return justa, (o.get("odd") or 0) / justa - 1, None
    except Exception as ex:
        log.error(f"AutoTracker: justa FanDuel falhou ({type(ex).__name__}: {ex})")
        return None, None, "FanDuel fora do ar"


def _justa(o, casa):
    """Justa da superodd (04/12, Victor): 99play = a do AutoTracker; resto = Pinnacle. Basquete sem nenhuma das duas = FanDuel.
    05/12: Velvet Spin também vem do AutoTracker -> justa dele; sem justa lá, tenta a Pinnacle."""
    _PROG["usou"] = False
    j = _justa_sem_marca(o, casa)
    o["justa_prog"] = bool(j and j[0] and _PROG["usou"])
    return j


def _justa_sem_marca(o, casa):
    if casa in ("99play", "Velvet Spin"):
        j = _justa_tracker(o)
        if not j[0]:  # 08/12 (dono): na 99play também — sem justa no AutoTracker, procura na Pinnacle
            jp = _justa_pinnacle(o)
            j = jp if jp[0] else (None, None, f"{j[2]}; {jp[2]}")
            if jp[0]:
                o["fonte_justa"] = "Pinnacle"
    else:
        j = _justa_pinnacle(o)
    if not j[0]:  # 14/12: sem Pinnacle (ex.: em manutenção) -> justa da mesma aposta no feed EV+ do AutoTracker
        jf = _justa_feed_ev(o)
        if jf[0]:
            o["fonte_justa"] = "AutoTracker"
            return jf
    if not j[0] and (_ESP.get(o.get("esporte")) or "soccer") == "basketball":
        fd = _justa_fanduel(o)
        if fd[0]:
            o["fonte_justa"] = "FanDuel"
            return fd
        return None, None, f"{j[2]}; {fd[2]}"
    return j


def _justa_feed_ev(o):
    """14/12 (Pinnacle em manutenção, Juventus ML na Betou saiu sem justa): a justa do AutoTracker para a MESMA aposta em
    qualquer casa do feed EV+ (a justa é da aposta, não da casa). Só superodd de uma perna e mercados que _mesmo_mercado
    reconhece (1x2, empate anula, totais, handicap asiático); grupo ambíguo = sem justa."""
    try:
        if len(o.get("pernas") or []) != 1:
            return None, None, "múltipla"
        jogo = o.get("jogo", "")
        t = _tip_99play(o["pernas"][0].get("texto", ""), jogo, o.get("esporte"))
        if not t:
            return None, None, "mercado não lido"
        t = dict(t, times=[x.strip() for x in re.split(r"\s+[xX]\s+", jogo) if x.strip()], odd=o.get("odd"))
        x = _item_da_tip(oportunidades().get("itens") or [], t)
        j = float(x["justa"]) if x and x.get("justa") else None
    except Exception as ex:
        log.error(f"AutoTracker: justa pelo feed falhou ({type(ex).__name__}: {ex})")
        return None, None, "feed fora"
    if not j or abs((o.get("odd") or 0) / j - 1) < 0.005:
        return None, None, "sem a aposta no feed"
    return j, (o.get("odd") or 0) / j - 1, None


def _justa_tracker(o):
    """99play (04/12, Victor): usa a justa do próprio AutoTracker (tem basquete, props etc.).
    05/12 (Derrick White 3pt na Velvet, 1,50->1,70): sem referência, o AutoTracker devolve a PRÓPRIA odd turbinada como
    justa (1,7 com ev 0.0; depois oscilou 1,7003 e 1,6986) e saiu "Vale 0,00%". Justa a menos de 0,5% da odd não é justa:
    segue como sem justa (tenta Pinnacle/FanDuel; sem nenhuma, sai com o Vale 1% padrão e o aviso, regra do Victor de 04/12)."""
    j = o.get("justa")
    try:
        j = float(j) if j else None
    except (TypeError, ValueError):
        j = None
    o["fonte_justa"] = "AutoTracker"
    if j and abs((o.get("odd") or 0) / j - 1) < 0.005:
        return None, None, "AutoTracker deu justa ≈ odd"
    return (j, (o.get("odd") or 0) / j - 1, None) if j else (None, None, "sem justa no AutoTracker")


def _boa(o, pre=False):
    """Superodd que vale postar: odd baixa e aumento de Golden Boost/SUPER ODD (ou o selo Golden Boost da br365)."""
    odd = o.get("odd") or 99
    if odd > ODD_MAX:
        return False
    ev = (o.get("pinna") or (None, None))[1]
    if PINNA_FILTRO and ev is not None and ev < EV_MIN:
        return False  # abaixo da justa ou quase em cima dela (Pinnacle; na 99play/Velvet a do AutoTracker)
    if (o.get("aumento") or 0) >= GOLDEN_MIN or (o.get("selo") or "").lower() in BR365_SELOS:
        return True
    # 07/12 (Haliburton 5.5 ast 99play 1,38->1,50 = +8,3%, justa 1,43: o Peixe postou e a Cúpula não): aumento menor que o
    # GOLDEN_MIN também passa quando a justa CONFIRMA valor (EV >= EV_MIN). pre=True: 1ª triagem, antes de calcular a justa.
    return (o.get("aumento") or 0) >= AUMENTO_MIN_EV and (pre or ev is not None)


AVISO_SEM_VALOR = False   # 28/12 (dono: "n quero mais esses avisos no Automação")


def _avisar_sem_valor(o, casa):
    """18/12 (dono: "consegue me avisar pelo AUTOMAÇÃO quando alguma que voce olhar nao der valor?"): 1 aviso por superodd
    recusada (só na 1ª recusa; ela continua sendo reavaliada a cada 10 min e, se passar a valer, posta normalmente)."""
    if not AVISO_SEM_VALOR:
        return
    try:
        import privado
        j, ev, mot = (o.get("pinna") or (None, None, None))[:3]
        aposta = " + ".join(p.get("texto", "") for p in o.get("pernas") or []) or o.get("jogo", "")
        if j:
            por = f"justa @{j:.2f}".replace(".", ",") + f" · EV {(ev or 0) * 100:+.1f}%".replace(".", ",")
        else:
            por = f"sem justa ({mot or 'mercado sem referência'})"
        privado.enviar(f"🚫 <b>Super Odd sem valor</b> · {html.escape(casa)}\n{html.escape(o.get('jogo', ''))}\n"
                       f"{html.escape(aposta)}\n@{str(o.get('odd')).replace('.', ',')} → {html.escape(por)}", silencioso=True)
    except Exception as ex:
        log.error(f"AutoTracker: aviso sem valor falhou ({type(ex).__name__}: {ex})")


# ---- 22/12 (dono: "edita a mensagem com o valor que vale"): superodd postada SEM justa é reconferida a cada 10 min até
# o jogo começar; quando a justa aparece (Pinnacle/FanDuel abrem as props mais tarde), a mensagem do Envios é editada.
ARQ_SEM_JUSTA = ARQ.with_name("superodd_sem_justa.json")


def _sem_justa_ler():
    try:
        return json.loads(ARQ_SEM_JUSTA.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _sem_justa_gravar(d):
    tmp = ARQ_SEM_JUSTA.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(ARQ_SEM_JUSTA)


def guardar_sem_justa(o, casa, mid, quem=None, bts=None):
    if not mid or (o.get("pinna") or (None,))[0]:
        return
    d = _sem_justa_ler()
    d[str(mid)] = {"o": {k: v for k, v in o.items() if k != "pinna"}, "casa": casa, "quem": quem or [], "bts": bts or [], "t": 0}
    _sem_justa_gravar(d)


def rejustar(forcar=False):
    """Reconfere a justa das superodds postadas sem justa; achou -> edita a mensagem (Vale certo ou 'não vale')."""
    d = _sem_justa_ler()
    if not d:
        return
    agora, mudou = time.time(), False
    for mid, x in list(d.items()):
        o = x["o"]
        ini = _ini(o)
        if not ini or ini < datetime.now(timezone.utc):
            d.pop(mid); mudou = True
            continue
        if not forcar and agora - x.get("t", 0) < 600:
            continue
        x["t"] = agora; mudou = True
        try:
            o["pinna"] = _justa(o, x["casa"])
        except Exception as ex:
            log.error(f"AutoTracker: rejustar {mid}: {type(ex).__name__}: {ex}")
            continue
        j, ev = (o["pinna"] or (None, None))[:2]
        if not j:
            continue
        texto = _texto(o, [tuple(q) for q in x.get("quem") or []])
        if ev is None or ev <= 0:
            texto = texto.replace("💰 Vale <b>1%</b> (padrão, sem justa)", "🚫 <b>NÃO VALE</b> (abaixo da justa)")
        texto += "\n✏️ <i>justa achada depois do post</i>"
        try:
            cupula._api("editMessageText", chat_id=cupula.GRUPO, message_id=int(mid), parse_mode="HTML", text=texto,
                        disable_web_page_preview=True,
                        **({"reply_markup": {"inline_keyboard": [[b] for b in x["bts"]]}} if x.get("bts") else {}))
            guardar_link(o, mid)
            log.info(f"AutoTracker: superodd msg {mid} editada com a justa {j} (EV {ev})")
        except Exception as ex:
            if "not modified" not in str(ex):
                log.error(f"AutoTracker: editar {mid}: {ex}")
                continue
        d.pop(mid)
    if mudou:
        _sem_justa_gravar(d)


def _postar(ofertas, casa, e, chave_ini):
    """Posta no Envios Cúpula as superodds NOVAS de uma casa. 1ª vez da casa: marca as atuais como vistas, SEM postar."""
    agora, agora_dt = time.time(), datetime.now(timezone.utc)
    primeira = bool(chave_ini) and not e.get(chave_ini)  # chave_ini=None: sem semear, posta já as boas abertas
    novas = []
    rec = e.setdefault("recusadas", {})  # 04/12: id -> quando foi recusada pela justa (reavalia a cada 10 min)
    for k in [k for k, v in rec.items() if agora - v > 2 * 86400]:
        rec.pop(k, None)
    for o in ofertas:
        if primeira or o["id"] in e["vistas"]:  # já postada (ou semeada): só renova a data
            e["vistas"][o["id"]] = agora
            continue
        # 04/12 (Wembanyama 99play): só marca como vista a que for POSTADA. Antes marcava tudo antes do filtro, e a
        # superodd recusada uma vez (aumento/justa) nunca mais era reavaliada, mesmo quando passava a valer.
        ini = _ini(o)
        if not (ini and ini > agora_dt + timedelta(minutes=ANTES_MIN) and _boa(o, pre=True)):
            continue
        if agora - rec.get(o["id"], 0) < 600:
            continue
        o["pinna"] = _justa(o, casa)
        if _boa(o):
            novas.append(o)
            e["vistas"][o["id"]] = agora
            rec.pop(o["id"], None)
        else:
            if o["id"] not in rec:
                log.info(f"AutoTracker: {o['id']} sem EV suficiente (odd {o['odd']}, justa {o['pinna'][0]}, "
                         f"EV {(o['pinna'][1] or 0) * 100:+.2f}%, mínimo {EV_MIN * 100:.2f}%): não posta")
                _avisar_sem_valor(o, casa)
            rec[o["id"]] = agora
    if primeira:
        e[chave_ini] = True
        log.info(f"AutoTracker: 1ª vez, {len(ofertas)} superodds da {casa} marcadas como vistas (sem postar)")
        return
    postadas = 0
    for o in novas:
        try:
            quem = _repetida(o, agora_dt)
            # 14/12 (dono: "tem que botar o pin que leva até a msg"): um botão por grupo que já mandou a aposta
            bts = [{"text": f"📌 Ver no {q[0]}", "url": f"https://t.me/c/{str(cupula.GRUPO)[4:]}/{q[1]}"}
                   for q in quem if str(q[1]).isdigit()][:4]
            resp = cupula._api("sendMessage", chat_id=cupula.GRUPO, message_thread_id=TOPICO_ENVIOS,
                               parse_mode="HTML", disable_web_page_preview=True, text=_texto(o, quem),
                               **({"reply_markup": {"inline_keyboard": [[x] for x in bts]}} if bts else {}))
            postadas += 1
            try:
                guardar_sem_justa(o, casa, (resp or {}).get("message_id"), quem, bts)
            except Exception as ex:
                log.error(f"AutoTracker: sem justa {o.get('id')}: {ex}")
            try:
                guardar_link(o, (resp or {}).get("message_id"))
            except Exception as ex:
                log.error(f"AutoTracker: link de {o.get('id')} não guardado ({type(ex).__name__}: {ex})")
            try:  # grava na planilha (Cúpula Track) — não pode derrubar o post se falhar
                _planilhar(o, (resp or {}).get("message_id"), agora_dt.isoformat(timespec="seconds"))
            except Exception as ex:
                log.error(f"AutoTracker: não planilhou {o.get('id')} ({type(ex).__name__}: {ex})")
            time.sleep(1.5)
        except Exception as ex:
            log.error(f"AutoTracker: falha ao postar {o.get('id')} ({type(ex).__name__}: {ex})")
    if postadas:
        log.info(f"AutoTracker: {postadas} superodds novas da {casa} postadas no Envios Cúpula")
    try:
        rejustar()
    except Exception as ex:
        log.error(f"AutoTracker: rejustar: {type(ex).__name__}: {ex}")


def postar_99play():
    """Posta no Envios Cúpula as superodds NOVAS da 99play (AutoTracker), da br365 e os Golden Boost da Velvet Spin (site; justa do AutoTracker).
    1ª vez de cada casa: marca as atuais como vistas, SEM postar. Só jogos que ainda não começaram."""
    if time.time() - _ultima_rodada[0] < 30:  # 14/12 (dono: "chegou no peixe esperto primeiro"): de 60 s para 30 s
        return
    _ultima_rodada[0] = time.time()
    e = _estado()
    e["vistas"] = {k: v for k, v in e.get("vistas", {}).items() if time.time() - v < 2 * 86400}
    _renovar_sozinho()
    _avisar_vencendo()
    try:
        of = superodds()
    except TokenVencido:
        _avisar_token_vencido()
        of = None
    except Exception as ex:
        log.error(f"AutoTracker: leitura falhou ({type(ex).__name__}: {ex})")
        of = None
    for casa in list(ALTENAR_CASAS) + [c for c in GOLDEN_SCAN if c not in ALTENAR_CASAS]:  # br365 e Velvet Spin (site)
        try:
            ofs = [o for o in superodds_altenar(casa) if o.get("id")]
            if casa == "Velvet Spin" and of:
                _justa_do_feed(ofs, of, "velvetspin")
            _postar(ofs, casa, e, None)  # 04/12: Victor quer as já abertas também
        except Exception as ex:
            log.error(f"AutoTracker: {casa} falhou ({type(ex).__name__}: {ex})")
    _salvar(e)
    if of is None:
        return
    for cid, (nome, chave) in CASAS_TRACKER.items():
        ofs = [dict(o, casa=nome) for o in of if o.get("casa") == cid and o.get("id")]  # cópia: o feed fica em cache
        if cid == "velvetspin":  # a Velvet (Altenar) escreve "Primeiro gol: 1": troca 1/X/2 pelo time
            ofs = [dict(o, pernas=[dict(p, texto=_altenar_texto(p.get("texto", ""), o.get("jogo", ""))) for p in o.get("pernas") or []])
                   for o in ofs]
        if nome in SEM_PROP_FUTEBOL:  # Velvet (Victor 04/12): prop de jogador de futebol não vai
            ofs = [o for o in ofs if not (o.get("esporte") == "futebol"
                                         and any(_prop_jogador(p.get("texto", ""), o.get("jogo", ""), "futebol")
                                                 for p in o.get("pernas") or []))]
        _postar(ofs, nome, e, chave)
    _salvar(e)


# =====================================================================================================================
# 09/12 (dono): tip da Bet25 (Margem Zero, Chimpa) -> varre as casas que a gente usa no feed do AutoTracker e responde a
# tip no grupo com as que pagam IGUAL ou PARECIDO (até 4% abaixo). Achar a aposta: no feed, o item da Bet25 do mesmo
# evento (id no fim do link da tip) com a mesma odd (o feed já desconta a taxa de 5%, igual à tip); o "grupo" desse item
# é a mesma aposta em todas as casas.
OUTRAS_PARECIDA = 0.96  # (não usado desde 09/12: dono "IGUAL ou MAIOR", em todas as casas)
OUTRAS_MIN_APOSTAS = 5  # "casas que a gente usa" = casas com >= 5 apostas no Track nos últimos 30 dias
_OUTRAS_ARQ = cupula.PASTA / "outras_casas_avisadas.json"
_OUTRAS_TRAVA = __import__("threading").Lock()  # 13/12: avisos ao mesmo tempo apagavam o registro um do outro


def _nosso_slug(nome):
    return re.sub(r"[^a-z0-9]", "", (nome or "").lower())


CASAS_PARADAS = {"bet25", "luckvolt"}  # 26-27/12: casas que o dono parou de usar (fora dos avisos de outras casas)
_APELIDO_SLUG = {"augebet": "auge", "golazo": "golazo44", "fintabet": "finta"}  # nome no Track -> slug do feed


def _casas_nossas(slugs):
    """slug do feed -> nome da casa como está no Track (só as casas usadas nos últimos 30 dias)."""
    import collections

    import track as T
    lim = (datetime.now() - timedelta(days=30)).isoformat()
    cont = collections.Counter(b.get("casa") for b in T._ler()["apostas"].values()
                               if (b.get("criada") or "") >= lim and not b.get("excluida") and b.get("casa"))
    out = {}
    for nome, n in cont.most_common():
        if n < OUTRAS_MIN_APOSTAS:
            break
        s = _nosso_slug(nome)
        if s in CASAS_PARADAS:   # 27/12 (dono: "pode tirar a bet25 dos nossos avisos, parei de usar ela")
            continue
        for sl in slugs:
            if sl not in out and (sl == s or _APELIDO_SLUG.get(s) == sl):
                out[sl] = nome
    return out


_GENERICOS_TIME = {"united", "city", "women", "club", "sporting", "real", "athletic", "atletico", "sport", "town", "rovers",
                   "deportivo", "olympic", "dynamo", "basket", "basketball", "volley", "esports", "team", "under", "reserves"}


def _fichas_time(nome):
    return {w_ for w_ in re.findall(r"[a-z0-9]{4,}", _nl(nome or "")) if w_ not in _GENERICOS_TIME}


def _mesmo_mercado(x, t, toks):
    """O item do feed é a aposta da tip (linha/lado/time/período)? O texto do mercado é o mesmo em todas as casas."""
    tipo = t.get("tipo")
    lado = {"over": "Mais de", "under": "Menos de"}.get(t.get("lado"))
    merc = x.get("mercado") or ""
    sel = _nl(merc.split(":", 1)[-1])
    if tipo in ("total", "time_total") and t.get("linha") is not None and lado:
        if not merc.endswith(f"{lado} {float(t['linha']):g}"):
            return False
        if (tipo == "total") == merc.startswith("Total de "):
            return False
        if tipo == "time_total" and not any(w_ in _nl(merc.split(":", 1)[0]) for w_ in toks):
            return False
    elif tipo == "handicap" and t.get("handicap") is not None and toks:
        if not merc.startswith("Handicap asi") or not sel.endswith(f"{float(t['handicap']):+g}") or not any(w_ in sel for w_ in toks):
            return False
    elif tipo == "empate":
        if not merc.startswith("Resultado (1X2)") or sel != "empate":
            return False
    elif tipo in ("vencedor", "dnb") and toks:
        if not re.match(r"Vencedor|Resultado \(1X2\)|Empate anula", merc) or not any(w_ in sel for w_ in toks):
            return False
    else:
        return False
    if t.get("periodo") == "1t" and "1º" not in merc:
        return False
    if t.get("periodo", "ft") == "ft" and re.search(r"1º|2º|set|período|quarto|mapa", merc):
        return False
    return True


def _item_da_tip(itens, t):
    """O item do feed com a aposta da tip (o "grupo" dele = a mesma aposta em todas as casas). Jogo: pelo id do evento no
    link da Bet25 ou pelos dois times; mercado: linha/lado/time (a odd mexe depois da tip). Mais de um grupo possível
    (ex.: hóquei tempo normal x com prorrogação) = não sei qual é -> None."""
    if not t.get("odd"):
        return None
    m = re.search(r"bet25\.com/\S*?-(\d{12,})", t.get("texto") or "")
    ev = m.group(1) if m else None
    times = t.get("times") or []
    f_times = [_fichas_time(x) for x in times]
    if not ev and (len(f_times) != 2 or not all(f_times)):
        return None

    def do_jogo(x):
        if ev and x.get("casa") == "bet25":
            return ev in (x.get("url") or "")
        if len(f_times) != 2 or not all(f_times):
            return False
        lados = [_fichas_time(y) for y in re.split(r"\s+x\s+", x.get("jogo") or "", maxsplit=1)]
        return len(lados) == 2 and ((f_times[0] & lados[0] and f_times[1] & lados[1]) or (f_times[0] & lados[1] and f_times[1] & lados[0]))

    toks = sorted(_fichas_time(t.get("time")) or {w_ for w_ in re.findall(r"[a-z0-9]{4,}", _nl(t.get("time") or ""))})
    ok = [x for x in itens if x.get("grupo") and do_jogo(x) and _mesmo_mercado(x, t, toks)]
    # Bet25 com link: o evento certo vem pelo id; os outros itens do mesmo grupo entram pelo grupo
    if ev:
        gs = {x["grupo"].split("|")[1] for x in ok if x.get("casa") == "bet25"}
        ok = [x for x in ok if x["grupo"].split("|")[1] in gs] if gs else ok
    grupos = {x["grupo"] for x in ok}
    if len(grupos) != 1:
        if len(grupos) > 1:
            log.info(f"Outras casas: {len(grupos)} apostas possíveis no feed, não sei qual ({sorted(grupos)[:3]})")
        return None
    casa_tip = _nosso_slug(t.get("casa"))
    return min(ok, key=lambda x: (x.get("casa") not in (casa_tip, _APELIDO_SLUG.get(casa_tip)), abs(x["odd"] - t["odd"])))


ROBO_OUTRAS = ("betou", "betako", "botaficha", "luckvolt", "kalshi")   # 24/12 (dono: "liga todas as casas que temos automatizadas")   # casas do feed que o robô aposta sozinho (EV.apostar_betou)


def _robo_outras(chave, t, achadas, com_calc):
    """24/12 (dono: "nas apostas do Chimpa Chasing em que tem alternativas da mesma aposta em outras casas, você pode pegar
    em alguma das casas em que estamos automatizados ... nessa poderia pegar na Betou"): manda a melhor casa automatizada
    para o robô (fila_chasing, casa "outra"). Stake = calculadora do Lucxs na odd da casa (ou a da tip); mínimo = fair."""
    try:
        import ivibet
        if str(chave).split(":")[0] not in ivibet.CHASING_ROBO:
            return
        i = next((i for i in achadas if i["casa"] in ROBO_OUTRAS and i.get("url")), None)
        if not i:
            return
        c = ivibet._calc(t) if com_calc else None
        u = ivibet.unidades(t, i["odd"]) if c else t.get("unidades")
        if not u:
            return
        pasta = Path(__file__).with_name("fila_chasing")
        pasta.mkdir(exist_ok=True)
        pedido = {"casa": "outra", "chave": chave, "tip": t, "item": i, "u": u,
                  "odd_min": c["f"] if c else t.get("odd"), "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        nome = pasta / f"{int(time.time() * 1000)}.json"
        nome.with_suffix(".tmp").write_text(json.dumps(pedido, ensure_ascii=False, default=str), encoding="utf-8")
        nome.with_suffix(".tmp").rename(nome)
        log.info(f"Outras casas {chave}: mandei para o robô apostar na {i['casa']} @{i['odd']} ({u}u)")
    except Exception as ex:
        log.error(f"Outras casas {chave}: fila do robô falhou ({type(ex).__name__}: {ex})")


def outras_casas(tipster, msg_id, tentativa=0):
    """Chamado depois de registrar a tip (cupula.py). Tips da Bet25 (qualquer tópico) e, desde 09/12 (dono: "QUALQUER aposta
    que for enviada nesse tópico, independente da casa"), todas as do Chimpa Chasing."""
    try:
        import resultados
        base = str(msg_id).split("#")[0]
        tips = {k: t for k, t in resultados._ler()["tips"].items()
                if (k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#"))
                and (str(t.get("casa")).lower() == "bet25" or str(tipster).lower().startswith("chimpa")
                     or str(tipster).lower() == "cobaias do chimpa")}  # 10/12 (dono): Cobaias do Chimpa = igual ao Chimpa Chasing
        if not tips:
            return
        itens = oportunidades().get("itens") or []
    except Exception as ex:
        log.error(f"Outras casas {tipster}:{msg_id}: {type(ex).__name__}")
        return
    for chave, t in tips.items():
        if t.get("divergente"):  # 09/12: 2ª leitura discordou -> leitura em dúvida, sem aviso
            continue
        try:
            av = json.loads(_OUTRAS_ARQ.read_text(encoding="utf-8"))
        except Exception:
            av = {}
        if chave in av:
            continue
        x = _item_da_tip(itens, t)
        if not x:
            if tentativa < 2:  # o feed pode ainda não ter a aposta: tenta de novo em 1 min
                import threading
                threading.Timer(60, outras_casas, args=(tipster, msg_id, tentativa + 1)).start()
            else:
                log.info(f"Outras casas {chave}: aposta não achada no feed do AutoTracker")
            continue
        import ivibet
        nossas = _casas_nossas({i["casa"] for i in itens})
        casa_tip = _nosso_slug(t.get("casa"))
        achadas, vistas = [], set()
        for i in sorted((i for i in itens if i.get("grupo") == x.get("grupo") and i["casa"] in nossas
                         and i["casa"] not in (casa_tip, _APELIDO_SLUG.get(casa_tip))
                         # 10/12 (dono: "não tem a linha do -1 no asiático, só no europeu"): o feed chamou o handicap
                         # EUROPEU da Ivibet de asiático. A Ivibet fica só com o ivibet.py (lê o site, separa os mercados)
                         and i["casa"] != "ivibet"
                         # 09/12 (dono): igual/maior; com a calculadora do Lucxs no post, menor mas acima da fair também
                         and (i["odd"] >= t["odd"] - 1e-9 or (ivibet.unidades(t, i["odd"]) or 0) > 0 and ivibet._calc(t))),
                        key=lambda i: -i["odd"]):
            if i["casa"] not in vistas:
                vistas.add(i["casa"])
                achadas.append(i)
        com_calc = bool(ivibet._calc(t))
        u_casa = lambda i: f" → <b>{ivibet._fmt_u(ivibet.unidades(t, i['odd']))}u</b>" if com_calc else ""
        pct = lambda i: (f" (+{(i['odd'] / t['odd'] - 1) * 100:.1f}%)" if i["odd"] > t["odd"] + 1e-9 else
                         f" ({(i['odd'] / t['odd'] - 1) * 100:.1f}%)" if i["odd"] < t["odd"] - 1e-9 else " (igual)")
        _robo_outras(chave, t, achadas, com_calc)   # 24/12: Chasing com a mesma aposta na Betou -> o robô aposta lá
        if not achadas:
            log.info(f"Outras casas {chave}: nenhuma casa nossa com odd parecida")
            av[chave] = {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "casas": []}
        else:
            linhas = "\n".join(
                f"• <a href=\"{html.escape(i.get('url') or '')}\">{html.escape(nossas[i['casa']])}</a> <b>@{i['odd']:g}</b>"
                + pct(i) + u_casa(i) for i in achadas[:8])
            fair = f" · fair do Lucxs @{ivibet._calc(t)['f']:g}" if com_calc else \
                (f" · justa @{x['justa']:g}" if x.get("justa") else "")
            texto = (f"🔎 <b>Mesma aposta em outras casas</b>\n<b>{html.escape(x.get('mercado') or '')}</b>\n{linhas}\n"
                     f"{html.escape(str(t.get('casa') or 'Tip'))} @{t['odd']:g}{fair}"
                     + ("\n<i>(stake pela calculadora do Lucxs em cada odd)</i>" if com_calc else ""))
            resp = __import__("cartao").publicar(chave, int(str(t.get("msg_id") or base).split("#")[0]), "outras", texto)
            log.info(f"Outras casas {chave}: {len(achadas)} casas -> {'respondido no grupo' if resp else 'NÃO respondi'}")
            if not resp:
                continue
            av[chave] = {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "casas": [[i["casa"], i["odd"]] for i in achadas], "msg": resp,
                         # 09/12: 👍 no aviso -> aposta na 1ª casa; o recibo traz um botão por casa (track._curtir_outras)
                         "linhas": [{"casa": nossas[i["casa"]], "odd": i["odd"],
                                     "u": (ivibet.unidades(t, i["odd"]) if com_calc else t.get("unidades"))}
                                    for i in achadas[:8]]}
        # 13/12 (dono: 👍 no aviso da Fredrikstad não planilhou): 2 avisos quase juntos -> o 2º regravava a cópia velha e
        # apagava o registro do 1º. Agora relê o arquivo na hora de gravar, com trava, e só acrescenta esta tip
        with _OUTRAS_TRAVA:
            try:
                atual = json.loads(_OUTRAS_ARQ.read_text(encoding="utf-8"))
            except Exception:
                atual = {}
            atual[chave] = av[chave]
            lim = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
            atual = {k: v for k, v in atual.items() if v["quando"] >= lim}
            seguro.gravar_json(_OUTRAS_ARQ, atual, ensure_ascii=False)
