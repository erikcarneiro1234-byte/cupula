"""Aposta automática (15/12/2026, pedido do dono): tips dos tópicos "Chimpa Chasing" e "Cobaias do Chimpa" cuja casa é a
Cloudbet ou a Golazo viram aposta na PRÓPRIA casa, pelas APIs oficiais (Cloudbet: /v4/bets/place/straight; Golazo/4casters:
/session/v3/place). Sem valor máximo ("pega todas que der, enquanto tiver saldo"). Unidade DESTAS apostas = R$50.

Modos (aposta_auto_estado.json, comandos no privado do AUTOMAÇÃO):
  "apostas teste"  -> SIMULAÇÃO (padrão): faz tudo, menos apostar; avisa "apostaria ..." no privado
  "apostas on"     -> REAL: aposta de verdade
  "apostas off"    -> desligado
  "apostas"        -> mostra o modo e o resumo do dia
Só o dono liga o modo real (o Claude nunca muda o modo sozinho).

Regras: só antes do jogo; odd da casa AGORA >= odd da tip; tip lida sem divergência (2ª leitura); cada aposta uma vez
(a mesma seleção mandada nos dois tópicos não duplica). Registro de tudo em aposta_auto.json (para o Track depois).
"""
import json
import logging
import math
import re
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

log = logging.getLogger("cupula")
PASTA = Path(__file__).resolve().parent
ESTADO = PASTA / "aposta_auto_estado.json"
REGISTRO = PASTA / "aposta_auto.json"
TIPSTERS = {"chimpa chasing", "cobaias do chimpa"}
TIPSTERS_GOLAZO = {"lemos", "padovan all sports", "padovan nbanfl", "lucxs"}  # 16/12 (dono): destes, só as tips da Golazo (17/12: + Lucxs)
CASAS = {"golazo": "Golazo", "golazo44": "Golazo"}  # 17/12 (dono): Cloudbet desligada, só Golazo ("cloudbet": "Cloudbet")
UNIDADE_BRL = 50.0  # 15/12 (dono): "pra esse caso, a minha unidade será de 50 reais"
JANELA_MIN = 30  # tip recebida há mais de 30 min (bot parado/atrasado): não aposta
GZ_API = "https://api.4casters.io"
_trava = threading.Lock()

# código da tip (resultados.NOME_STAT) -> mercado de jogador em cada casa
CB_STAT = {"basketball": {"PTS": "points", "REB": "rebounds", "AST": "assists", "PRA": "points_and_assists_and_rebounds",
                          "PR": "points_and_rebounds", "PA": "points_and_assists", "RA": "assists_and_rebounds",
                          "3PM": "three_pointers", "STL": "steals", "BLK": "blocks"},
           "ice_hockey": {"G": "goals", "SOG": "shots_on_target", "A": "assists", "AST": "assists", "P": "points",
                          "PTS": "points", "SV": "saves"}}
GZ_STAT = {"PTS": "POINTS", "REB": "REBOUNDS", "AST": "ASSISTS", "A": "ASSISTS", "PRA": "P+R+A", "PR": "P+R", "PA": "P+A",
           "RA": "R+A", "3PM": "3 POINT FG", "STL": "STEALS", "BLK": "BLOCKS", "G": "GOALS", "SOG": "SHOTS ON GOAL",
           "P": "POINTS", "SV": "SAVES",
           # 17/12 (dono: "pode ensinar tudo que for possível"): NFL e futebol, nomes como a Golazo escreve
           "ANY_TD": "TOTAL TOUCHDOWNS", "PASS_TD": "TOTAL TOUCHDOWN PASSES", "PASS_YDS": "TOTAL PASSING YARDS",
           "RUSH_YDS": "TOTAL RUSHING YARDS", "REC_YDS": "TOTAL RECEIVING YARDS", "REC": "TOTAL RECEPTIONS",
           "SOT": "SHOTS ON TARGET"}
GZ_STAT_FUTEBOL = {"SOG": "SHOTS ON TARGET", "SOT": "SHOTS ON TARGET", "G": "GOALS"}  # futebol: "chutes ao gol" = no alvo


# ---------------------------------------------------------------- estado / registro
def _estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def modo():
    return _estado().get("modo", "simulacao")


def modo_limite():
    """Ordem limitada (orderType='post') na Golazo: separada do modo principal e DESLIGADA por padrão."""
    return _estado().get("limite", "desligado")


def _mudar_modo(novo):
    import seguro
    atual = _estado()
    atual.update(modo=novo, desde=datetime.now().isoformat(timespec="seconds"))
    seguro.gravar_json(ESTADO, atual, ensure_ascii=False)


def _mudar_limite(novo):
    import seguro
    atual = _estado()
    atual.update(limite=novo, limite_desde=datetime.now().isoformat(timespec="seconds"))
    seguro.gravar_json(ESTADO, atual, ensure_ascii=False)


def _registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _anotar(chave, **dados):
    import seguro
    with _trava:
        r = _registro()
        r[chave] = dict(r.get(chave) or {}, **dados)
        seguro.gravar_json(REGISTRO, r, ensure_ascii=False, indent=1)


def _norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", t))


def _mesmo_time(a, b):
    """'Nashville Predators' x 'NSH Predators' / 'Washington Capitals': última palavra igual (ou nome contido)."""
    pa, pb = _norm(a).split(), _norm(b).split()
    if not pa or not pb:
        return False
    return pa[-1] == pb[-1] or _norm(a) in _norm(b) or _norm(b) in _norm(a)


def _lado_do_time(time_tip, casa, fora):
    c, f = _mesmo_time(time_tip, casa), _mesmo_time(time_tip, fora)
    return "home" if c and not f else "away" if f and not c else None


def _mesmo_jogador(a, b):
    pa, pb = _norm(a).split(), _norm(b).split()
    if not pa or not pb:
        return False
    return pa == pb or (pa[-1] == pb[-1] and pa[0][0] == pb[0][0])


ODD_MIN = 1.60  # 16/12 (dono: "pegue somente odds acima de 1.60; ontem pegou uma 1.20"): odd da casa (Golazo: antes da comissão)
_LES = {"t": 0.0, "d": {}}


def duvida(jogador):
    """16/12 (dono: "se o jogador for DÚVIDA não pegue a aposta, nem na Golazo nem na Cloudbet"): status do jogador no
    relatório oficial de lesões da NBA (o mesmo que o AutoTracker mostra) se for Fora/Improvável/Dúvida; senão None.
    Sem o relatório (token vencido, site fora): não bloqueia."""
    if not jogador:
        return None
    if time.time() - _LES["t"] > 300:
        _LES["t"] = time.time()
        try:
            import autotracker as AT
            r = requests.get("https://api.autotracker.app.br/nba/injury-report", params={"horas": 36}, timeout=20,
                             headers={"Authorization": f"Bearer {AT._token()}", "User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            _LES["d"] = {_norm(j.get("jogador") or ""): j.get("status_pt") or j.get("status")
                         for g in r.json().get("jogos") or [] for tm in g.get("times") or [] for j in tm.get("jogadores") or []
                         if j.get("status") in ("Out", "Doubtful", "Questionable")}
        except Exception as ex:
            log.error(f"Aposta auto: relatório de lesões falhou ({type(ex).__name__}: {ex})")
    n = _norm(jogador)
    return _LES["d"].get(n) or next((v for k, v in _LES["d"].items() if _mesmo_jogador(k, n)), None)


def parcial_txt(d):
    """16/12 (dono: "como apostou só 5,78 se valia bem mais?"): a casa aceitou só parte do valor pedido (a Cloudbet
    aceita parcial: o limite da conta naquele jogo/mercado é menor que o limite geral que ela mostra)."""
    pedido, feito = float(d.get("valor_usd") or 0), float(d.get("stake_usd") or 0)
    if pedido > 0 and feito < pedido * 0.9:
        return (f"⚠️ Pedi US$ {pedido:.2f}, a {d.get('casa')} só aceitou US$ {feito:.2f} "
                f"(limite da conta nesse jogo)").replace(".", ",")
    return ""


def saldo_txt(casa):
    """16/12 (dono: "avisar em cada aposta quanto de saldo eu ainda tenho"): saldo na casa depois da aposta."""
    try:
        usd = _gz_saldo() if casa == "Golazo" else _cb_saldo()
        brl = usd * _brl_por_usd()
        return (f"💰 Saldo na {casa}: R$ {brl:.2f} (US$ {usd:.2f})".replace(".", ",")
                + (" ⚠️ acabando" if usd < 20 else ""))
    except Exception as ex:
        return f"💰 Saldo na {casa}: não consegui ler ({type(ex).__name__})"


def _brl_por_usd():
    import cupula
    return cupula.reais_por_usdc()


# ---------------------------------------------------------------- Cloudbet
def _cb_selecao(tip, eid):
    """(seleção, motivo). Seleção = dict com marketUrl, odd, max, inicio, evento, descricao."""
    import cupula
    d = cupula._detalhe(eid)
    if not d.get("markets"):
        return None, "jogo não encontrado na Cloudbet"
    sp = (d.get("sport") or {}).get("key", "").replace("-", "_")  # o site diz "ice-hockey"; os mercados, "ice_hockey"
    home, away = (d.get("home") or {}).get("name", ""), (d.get("away") or {}).get("name", "")
    tipo, per = tip.get("tipo"), tip.get("periodo") or "ft"
    if per != "ft" and not (per == "1t" and sp == "basketball" and tipo in ("handicap", "total")):
        return None, f"período {per} ainda não suportado"
    mks = d["markets"]

    def sels(chave):
        return [s for sub in (mks.get(chave) or {}).get("submarkets", {}).values() for s in sub.get("selections", [])]

    def par(s, nome):
        m = re.search(rf"(?:^|&){nome}=([-\d.]+)", s.get("params") or "")
        return float(m.group(1)) if m else None

    alvo = []
    if tipo == "jogador":
        st = (CB_STAT.get(sp) or {}).get(tip.get("stat"))
        if not st:
            return None, f"prop {tip.get('stat')} ({sp}) ainda não suportada"
        chave = f"{sp}.player_props_{st}_player_ou_incl_ot"
        subs = (mks.get(chave) or {}).get("submarkets", {})
        pk = cupula._jogador(subs, tip.get("jogador") or "")
        if not pk:
            return None, "jogador não achado na Cloudbet"
        alvo = [s for s in sels(chave) if s["outcome"] == tip.get("lado") and f"player_key={pk}&" in s["params"] + "&"
                and par(s, "total") is not None and abs(par(s, "total") - tip["linha"]) < 0.01]
    elif tipo in ("vencedor", "dnb"):
        lado = _lado_do_time(tip.get("time"), home, away)
        if not lado:
            return None, "não sei qual time da tip é o da casa/fora"
        chave = {"basketball": "basketball.moneyline", "ice_hockey": "ice_hockey.winner",
                 "soccer": "soccer.match_odds" if tipo == "vencedor" else "soccer.draw_no_bet"}.get(sp)
        if tipo == "dnb" and sp != "soccer":
            chave = None
        alvo = [s for s in sels(chave) if s["outcome"] == lado] if chave else []
    elif tipo == "handicap":
        lado = _lado_do_time(tip.get("time"), home, away)
        if not lado or tip.get("handicap") is None:
            return None, "não sei qual time da tip é o da casa/fora"
        chave = {"basketball": "basketball.handicap", "ice_hockey": "ice_hockey.handicap", "soccer": "soccer.asian_handicap"}.get(sp)
        if per == "1t":  # 16/12: handicap do 1º tempo do basquete (AutoTracker)
            chave = "basketball.handicap_period_first_half"
        # a Cloudbet põe no params o handicap do MANDANTE: visitante = -params
        alvo = [s for s in sels(chave) if s["outcome"] == lado and par(s, "handicap") is not None
                and abs((par(s, "handicap") if lado == "home" else -par(s, "handicap")) - tip["handicap"]) < 0.01] if chave else []
    elif tipo == "total":
        chave = {"basketball": "basketball.totals", "ice_hockey": "ice_hockey.totals", "soccer": "soccer.total_goals"}.get(sp)
        if per == "1t":
            chave = "basketball.total_period_first_half"
        alvo = [s for s in sels(chave) if s["outcome"] == tip.get("lado") and par(s, "total") is not None
                and abs(par(s, "total") - tip["linha"]) < 0.01] if chave else []
    else:
        return None, f"mercado {tipo} ainda não suportado"
    if not alvo:
        return None, "linha/seleção da tip não existe na Cloudbet agora"
    s = alvo[0]
    if s.get("status") != "SELECTION_ENABLED" or not s.get("price"):
        return None, "mercado fechado na Cloudbet agora"
    return {"casa": "Cloudbet", "evento": d["id"], "marketUrl": s["marketUrl"], "odd": float(s["price"]),
            "max_usd": float(s.get("maxStake") or 0), "inicio": d.get("cutoffTime"), "jogo": d.get("name"),
            "id_selecao": f"cb|{d['id']}|{s['marketUrl']}", "liga": (d.get("competition") or {}).get("key"),
            "liga_nome": (d.get("competition") or {}).get("name")}, None


CB_MAX_MIN = 40.0  # 16/12 (dono: "não aposta em liga pequena na Cloudbet"): limite geral da Cloudbet abaixo disso = pula
CB_ACEITE_MIN = 0.5  # aceitou menos da metade do pedido = liga que não aceita dinheiro: vai para a lista e não aposta mais
LIGAS_PEQUENAS = PASTA / "cloudbet_ligas_pequenas.json"


def _ligas_pequenas():
    try:
        return json.loads(LIGAS_PEQUENAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _liga_pequena(sel, pedido, aceito):
    liga = sel.get("liga")
    if not liga or pedido <= 0 or aceito >= pedido * CB_ACEITE_MIN:
        return
    with _trava:
        d = _ligas_pequenas()
        d[liga] = {"nome": sel.get("liga_nome"), "pedido": round(pedido, 2), "aceito": round(aceito, 2),
                   "quando": datetime.now().isoformat(timespec="seconds")}
        LIGAS_PEQUENAS.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info(f"Aposta auto: Cloudbet aceitou US$ {aceito:.2f} de {pedido:.2f} em {liga}: liga pequena, não aposto mais nela")


GZ_SEM_PROPS = True  # 24/12 (dono): tips da Cúpula na Golazo só mercado normal (handicap, ML, total, escanteio); props não
CB_SEM_PROPS = True  # 16/12 19h40 (dono: "pode pausar, deixa só mercado normal, handicap etc"): sem props na Cloudbet
CB_TRAVA_PROPS_H = 24  # 16/12: a Cloudbet recusou 49 props da NBA seguidas (LIABILITY_LIMIT_EXCEEDED, nenhuma aceita)


def _props_travadas():
    try:
        ate = datetime.fromisoformat(str(_ligas_pequenas().get("_props_ate")))
        return datetime.now() < ate
    except Exception:
        return False


def _travar_props():
    with _trava:  # (se falhar, o chamador segue: a aposta já foi tratada)
        d = _ligas_pequenas()
        d["_props_ate"] = (datetime.now() + timedelta(hours=CB_TRAVA_PROPS_H)).isoformat(timespec="seconds")
        LIGAS_PEQUENAS.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info(f"Aposta auto: Cloudbet não aceita props de jogador nesta conta (limite de risco); pauso props por {CB_TRAVA_PROPS_H} h")


def cb_liga_motivo(sel):
    """Motivo para não apostar na Cloudbet por liga pequena (None = pode)."""
    if "player_props" in str(sel.get("marketUrl")) and (CB_SEM_PROPS or _props_travadas()):
        return "props de jogador na Cloudbet desligadas (limite de risco da conta)"
    if sel.get("liga") and sel["liga"] in _ligas_pequenas():
        return f"liga pequena na Cloudbet ({sel.get('liga_nome') or sel['liga']}: já aceitou pouco)"
    if sel.get("max_usd") and float(sel["max_usd"]) < CB_MAX_MIN:
        return f"liga pequena na Cloudbet (limite US$ {float(sel['max_usd']):.0f})"
    return None


def _cb_apostar(sel, valor_usd, odd_min):
    import cloudbet as cb
    if motivo := cb_liga_motivo(sel):
        return {"ok": False, "motivo": motivo}
    res = _cb_apostar_ja(sel, valor_usd, odd_min)
    if res.get("ok"):
        try:  # 16/12: um erro aqui (arquivo sem permissão) fazia a aposta FEITA virar "não feita" e o robô tentar de novo
            _liga_pequena(sel, valor_usd, float(res.get("stake_usd") or 0))
        except Exception as ex:
            log.error(f"Aposta auto: lista de ligas pequenas falhou ({type(ex).__name__}: {ex})")
    elif "LIABILITY_LIMIT" in str(res.get("motivo")) and "player_props" in str(sel.get("marketUrl")):
        _travar_props()
    return res


def _cb_apostar_ja(sel, valor_usd, odd_min):
    import cloudbet as cb
    ref = str(uuid.uuid4())
    corpo = {"referenceId": ref, "currency": _cb_moeda()[0], "stake": f"{valor_usd:.6f}", "acceptPartialStake": True,
             "priceChange": {"value": "BETTER"},
             "selection": {"eventId": str(sel["evento"]), "marketUrl": sel["marketUrl"], "price": str(odd_min)}}
    r = requests.post(cb.API + "/v4/bets/place/straight", headers={"X-API-Key": cb._chave()}, json=corpo, timeout=20, **cb.proxy())
    resp = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    estado = resp.get("state")
    for _ in range(8):
        if estado != "PENDING_ACCEPTANCE":
            break
        time.sleep(2)
        itens = cb._get("/v4/bets", {"referenceIds": ref}).get("items", [])
        if itens:
            resp, estado = itens[0], itens[0].get("state")
    if estado == "ACCEPTED":
        itens = cb._get("/v4/bets", {"referenceIds": ref}).get("items", []) or [resp]
        return {"ok": True, "bet_id": itens[0].get("betId"), "stake_usd": float(itens[0].get("stake") or 0),
                "odd": float(itens[0].get("price") or 0), "ref": ref}
    return {"ok": False, "motivo": resp.get("rejectionCode") or resp.get("error") or estado or f"HTTP {r.status_code}", "ref": ref}


def _cb_moeda():
    """(moeda, saldo) da carteira com mais saldo: USDC ou USDT (15/12: o saldo do dono está em USDC; cb.MOEDA é USDT)."""
    import cloudbet as cb
    saldos = []
    for m in cb.MOEDAS:
        try:
            saldos.append((m, cb.disponivel(m)))
        except Exception:
            pass
    return max(saldos, key=lambda x: x[1]) if saldos else (cb.MOEDA, 0.0)


def _cb_saldo():
    return _cb_moeda()[1]


# ---------------------------------------------------------------- Golazo (4casters)
def _gz(metodo, caminho, **kw):
    import cupula
    k = cupula._env("GOLAZO_API_KEY")
    if not k:
        raise RuntimeError("sem GOLAZO_API_KEY")
    r = requests.request(metodo, GZ_API + caminho, timeout=30, headers={"Authorization": k, "Accept": "application/json"}, **kw)
    r.raise_for_status()
    return r.json().get("data") or {}


def _decimal(am):
    am = float(am)
    return 1 + (am / 100 if am > 0 else 100 / -am)


def _americana_min(dec):
    """Odd americana que equivale a PELO MENOS a decimal dada (arredonda para o lado melhor para quem aposta)."""
    x = (dec - 1) * 100 if dec >= 2 else -100 / (dec - 1)
    return round(x) if abs(x - round(x)) < 0.01 else math.ceil(x)  # (1,4717 -> -211,9999: é -212, não -211)


def _gz_ofertas(tabela, numero):
    """tabela = dict 'linha' -> ofertas (formato getSingleOrderbook) ou lista; numero = linha (ou None)."""
    if isinstance(tabela, dict):
        return [o for k, v in tabela.items() if numero is not None and abs(float(k) - numero) < 0.01 for o in v]
    return list(tabela or [])


def _gz_selecao(tip, gid):
    d = _gz("GET", "/exchange/getSingleOrderbook", params={"gameID": gid})
    g = d.get("game") or {}
    if not g:
        return None, "jogo não encontrado na Golazo"
    parts = {p.get("homeAway"): p for p in g.get("participants") or []}
    home, away = parts.get("home") or {}, parts.get("away") or {}
    tipo, per = tip.get("tipo"), tip.get("periodo") or "ft"
    if per != "ft":
        return None, f"período {per} ainda não suportado"
    if tip.get("quarto"):
        return None, "mercado de quarto/período ainda não suportado na Golazo"
    jogo, ordem = g, {}
    esporte_gz = (g.get("sport") or "").lower()

    def _prop(nome_ok, rotulo):
        """propGames cujo nome é 'ALGUÉM (RÓTULO)' e 'ALGUÉM' passa no teste."""
        achou = []
        for p in d.get("propGames") or []:
            m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", p.get("eventName") or "")
            if m and m.group(2).upper() == rotulo and nome_ok(m.group(1)):
                achou.append(p)
        return achou

    # 24/12 tarde (dono: "pode liberar pra props de FUTEBOL AMERICANO tanto no autotracker quanto na cupula, esses da golazo")
    # 26/12 (dono: "pode pegar as props de NHL e NFL que tiver na golazo. Só não quero que pegue de nba")
    if tipo == "jogador" and GZ_SEM_PROPS and esporte_gz not in ("football", "american football", "americanfootball", "american_football", "hockey", "ice hockey") and tip.get("esporte") not in ("football", "hockey", "hoquei"):   # 24/12 (dono: "não quero que você pegue props de jogadores na golazo mais")
        return None, "props de NBA na Golazo desligadas (dono: NBA só pelo Modelo NBA e pelo Victor; NHL e NFL valem)"
    if tipo == "jogador":
        rot = (GZ_STAT_FUTEBOL if esporte_gz == "soccer" else {}).get(tip.get("stat")) or GZ_STAT.get(tip.get("stat"))
        if not rot:
            return None, f"prop {tip.get('stat')} ainda não suportada na Golazo"
        cand = []
        for p in d.get("propGames") or []:
            m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", p.get("eventName") or "")
            if m and m.group(2).upper() == rot and _mesmo_jogador(m.group(1), tip.get("jogador")):
                cand.append(p)
        if len(cand) != 1:
            return None, "jogador/prop não achado na Golazo" if not cand else "mais de um jogador possível na Golazo"
        jogo = cand[0]
        ofertas = _gz_ofertas(jogo.get(tip["lado"]), tip["linha"])
        ordem = {"type": "total", "side": tip["lado"], "number": tip["linha"]}
    elif tipo == "total":
        ofertas = _gz_ofertas(g.get(tip.get("lado")), tip.get("linha"))
        ordem = {"type": "total", "side": tip.get("lado"), "number": tip.get("linha")}
    elif tipo == "time_total":  # 17/12: "TIME (TEAM TOTAL POINTS/GOALS)" nos propGames
        rot = "TEAM TOTAL GOALS" if esporte_gz in ("soccer", "hockey") else "TEAM TOTAL POINTS"
        cand = _prop(lambda n: _mesmo_time(tip.get("time") or "", n), rot) if tip.get("time") else []
        if len(cand) != 1:
            return None, "total do time não achado na Golazo" if not cand else "mais de um time possível na Golazo"
        jogo = cand[0]
        ofertas = _gz_ofertas(jogo.get(tip.get("lado")), tip.get("linha"))
        ordem = {"type": "total", "side": tip.get("lado"), "number": tip.get("linha")}
    elif tipo == "escanteios" and esporte_gz == "soccer":  # 17/12: "Total Corners (JOGO)" e "TIME (TEAM TOTAL CORNERS)"
        if tip.get("time"):
            cand = _prop(lambda n: _mesmo_time(tip["time"], n), "TEAM TOTAL CORNERS")
        else:
            cand = [p for p in d.get("propGames") or [] if (p.get("eventName") or "").lower().startswith("total corners (")]
        if len(cand) != 1:
            return None, "escanteios não achados na Golazo" if not cand else "mais de um time possível na Golazo"
        jogo = cand[0]
        ofertas = _gz_ofertas(jogo.get(tip.get("lado")), tip.get("linha"))
        ordem = {"type": "total", "side": tip.get("lado"), "number": tip.get("linha")}
    elif tipo == "ambas":  # 17/12: "JOGO (BOTH TEAMS TO SCORE)": participantes Yes/No, cada um com sua moneyline
        cand = [p for p in d.get("propGames") or [] if (p.get("eventName") or "").upper().endswith("(BOTH TEAMS TO SCORE)")]
        if len(cand) != 1:
            return None, "ambas marcam não achado na Golazo"
        jogo = cand[0]
        quer = "YES" if tip.get("sim", True) else "NO"
        part = next((x for x in jogo.get("participants") or [] if (x.get("shortName") or x.get("longName") or "").upper() == quer), None)
        if not part:
            return None, "ambas marcam: lado Sim/Não não achado na Golazo"
        ofertas = [o for o in (jogo.get("homeMoneylines") or []) + (jogo.get("awayMoneylines") or [])
                   if o.get("participantID") == part.get("id")]
        ordem = {"type": "moneyline", "side": part.get("id")}
    elif tipo in ("vencedor", "handicap"):
        lado = _lado_do_time(tip.get("time"), home.get("longName"), away.get("longName"))
        if not lado:
            return None, "não sei qual time da tip é o da casa/fora"
        pid = (home if lado == "home" else away).get("id")
        if tipo == "vencedor":
            if (g.get("sport") or "").lower() == "soccer":
                return None, "vencedor no futebol (1x2) ainda não suportado na Golazo"
            ofertas = _gz_ofertas(g.get(f"{lado}Moneylines"), None)
            ordem = {"type": "moneyline", "side": pid}
        else:
            ofertas = _gz_ofertas(g.get(f"{lado}Spreads"), tip.get("handicap"))  # a linha é a do próprio lado
            ordem = {"type": "spread", "side": pid, "number": tip.get("handicap")}
    else:
        return None, f"mercado {tipo} ainda não suportado na Golazo"
    boas = [o for o in ofertas if o.get("odds") is not None and (o.get("sumUntaken") or 0) > 0]
    if not boas:
        return None, "sem oferta na Golazo para essa linha agora"
    melhor = max(_decimal(o["odds"]) for o in boas)
    return {"casa": "Golazo", "gameID": jogo.get("id"), "ordem": ordem, "odd": round(melhor, 4),
            "ofertas": [(round(_decimal(o["odds"]), 4), o.get("sumUntaken")) for o in sorted(boas, key=lambda o: -_decimal(o["odds"]))],
            "inicio": g.get("start"), "jogo": g.get("eventName"),
            "id_selecao": f"gz|{jogo.get('id')}|{ordem.get('type')}|{ordem.get('side')}|{ordem.get('number')}"}, None


_jogos_cache = {"t": 0.0, "jogos": []}


def _gz_achar(tip):
    """16/12: tip da Golazo sem link (Lemos/Padovan mandam print): acha o jogo pelos 2 times (e o esporte)."""
    times = [x for x in tip.get("times") or [] if x]
    if len(times) != 2:  # 17/12 (Padovan, print do livro da Golazo): "17 dez 20:10 - Dallas Mavericks @ Philadelphia 76ers"
        m = re.search(r"\d{1,2}:\d{2}\s*-\s*([^|@\n]+?)\s+(?:@|vs\.?|x)\s+([^|\n]+?)\s*(?:\||\n|$)", tip.get("texto") or "")
        times = [m.group(1).strip(), m.group(2).strip()] if m else []
    if len(times) != 2:
        return None
    if time.time() - _jogos_cache["t"] > 60:
        import golazo_ev
        _jogos_cache.update(t=time.time(), jogos=golazo_ev._jogos_golazo())
    esp = {"hockey": "hockey", "ice_hockey": "hockey"}.get(tip.get("esporte"), tip.get("esporte"))
    achados = []
    for g in _jogos_cache["jogos"]:
        if esp and g.get("sport") and g["sport"] != esp:
            continue
        if g.get("parentGameID") or g.get("isSpecials") or (g.get("periodName") or "Full Time") != "Full Time":
            continue  # (prop, especial e 1º tempo têm os mesmos times: só o jogo principal)
        nomes = [p.get("longName") or "" for p in g.get("participants") or []]
        if len(nomes) == 2 and ((_mesmo_time(times[0], nomes[0]) and _mesmo_time(times[1], nomes[1]))
                                or (_mesmo_time(times[0], nomes[1]) and _mesmo_time(times[1], nomes[0]))):
            achados.append(g.get("id"))
    return achados[0] if len(set(achados)) == 1 else None


def _gz_disponivel_usd(sel, odd_min):
    """Quanto dá para arriscar (US$) nas ofertas com odd >= odd_min. sumUntaken = ganho disponível -> risco = ganho/(odd-1)."""
    return sum((s or 0) / (o - 1) for o, s in sel["ofertas"] if o >= odd_min - 1e-9 and o > 1)


def _gz_apostar(sel, valor_usd, odd_min):
    ref = "cupula-" + uuid.uuid4().hex[:12]
    ordem = dict(sel["ordem"], gameID=sel["gameID"], odds=_americana_min(odd_min), bet=round(valor_usd, 2),
                 orderType="fillAndKill", userReference=ref)
    if ordem.get("number") is None:
        ordem.pop("number", None)
    d = _gz("POST", "/session/v3/place", json={"orders": [ordem]})
    res = (d.get("createdSessions") or [{}])[0]
    if res.get("error"):
        return {"ok": False, "motivo": f"{res.get('errorType')}: {res.get('error')}", "ref": ref}
    feitas = res.get("matched") or []
    risco = sum(float(x.get("risk") or 0) for x in feitas)
    if risco <= 0:
        return {"ok": False, "motivo": "nenhuma oferta casou (odd mudou ou sem liquidez)", "ref": ref}
    ganho = sum(float(x.get("win") or 0) for x in feitas)
    return {"ok": True, "bet_id": ",".join(str(x.get("wagerRequestID") or x.get("orderID")) for x in feitas),
            "stake_usd": round(risco, 2), "odd": round(1 + ganho / risco, 4), "ref": ref}


# ---------------------------------------------------------------- Golazo: ordem limitada (post + cancel)
LIMITE_TTL_MIN = 30
LIMITE_CANCELAR_ANTES_MIN = 2


def _gz_apostar_limite(sel, valor_usd, odd_min):
    """Coloca ordem limitada (orderType='post') esperando na odd mínima; retorna 'imediata', 'parcial', 'esperando' ou erro."""
    ref = "cupula-lim-" + uuid.uuid4().hex[:10]
    ordem = dict(sel["ordem"], gameID=sel["gameID"], odds=_americana_min(odd_min), bet=round(valor_usd, 2),
                 orderType="post", userReference=ref)
    if ordem.get("number") is None:
        ordem.pop("number", None)
    d = _gz("POST", "/session/v3/place", json={"orders": [ordem]})
    res = (d.get("createdSessions") or [{}])[0]
    if res.get("error"):
        return {"ok": False, "motivo": f"{res.get('errorType')}: {res.get('error')}", "ref": ref}
    feitas = res.get("matched") or []
    risco = sum(float(x.get("risk") or 0) for x in feitas)
    ganho = sum(float(x.get("win") or 0) for x in feitas)
    unm = res.get("unmatched") or {}
    if isinstance(unm, list):
        unm = unm[0] if unm else {}
    session_id = res.get("sessionID") or res.get("id") or unm.get("sessionID") or unm.get("orderID")
    order_id = unm.get("orderID") or res.get("orderID") or session_id
    wager_req = (unm.get("wagerRequestID") or (feitas[0].get("wagerRequestID") if feitas else None)
                 or res.get("wagerRequestID"))
    restante = float(unm.get("remaining") or unm.get("offered") or 0)
    odd_casada = round(1 + ganho / risco, 4) if risco > 0 else 0.0
    bet_ids = ",".join(str(x.get("wagerRequestID") or x.get("orderID")) for x in feitas if x)
    if risco > 0 and restante <= 0.01:
        return {"ok": True, "estado": "imediata", "bet_id": bet_ids, "stake_usd": round(risco, 2),
                "odd": odd_casada, "ref": ref, "wager_request_id": wager_req}
    if session_id or order_id or restante > 0:
        return {"ok": True, "estado": "parcial" if risco > 0 else "esperando", "session_id": str(session_id or ""),
                "order_id": str(order_id or ""), "wager_request_id": str(wager_req or ""), "bet_id": bet_ids,
                "stake_usd": round(risco, 2), "odd": odd_casada, "restante_usd": round(restante or max(0.0, valor_usd - risco), 2),
                "ref": ref}
    return {"ok": False, "motivo": "resposta sem matched/unmatched na ordem limitada", "ref": ref}


def _gz_cancelar(session_id):
    """Cancela uma ordem limitada aberta na Golazo (POST /session/cancel). 409 = já casou ou não pode cancelar."""
    import cupula
    k = cupula._env("GOLAZO_API_KEY")
    if not k:
        raise RuntimeError("sem GOLAZO_API_KEY")
    if not session_id:
        return {"ok": False, "motivo": "sem sessionID"}
    r = requests.post(GZ_API + "/session/cancel", json={"sessionID": str(session_id)}, timeout=20,
                      headers={"Authorization": k, "Accept": "application/json"})
    if r.status_code == 409:
        return {"ok": False, "ja_casou": True, "motivo": "ordem já casou ou já foi encerrada (409)"}
    if r.status_code >= 400:
        return {"ok": False, "motivo": f"HTTP {r.status_code}: {r.text[:160]}"}
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    return {"ok": True, "data": body.get("data") or body}


def _gz_consultar_wager(wager_request_id):
    """Consulta fills (matched + graded) de uma ordem limitada por wagerRequestID."""
    if not wager_request_id:
        return {"matched": [], "graded": [], "unmatched": []}
    d = _gz("GET", "/user/getBetByWagerRequestID", params={"wagerRequestID": wager_request_id})
    return {"matched": d.get("matched") or [], "graded": d.get("graded") or [], "unmatched": d.get("unmatched") or []}


def _gz_fills_resumo(consulta):
    """(risco_usd, odd_media, bet_ids) juntando matched e graded da consulta por wagerRequestID."""
    itens = list(consulta.get("matched") or []) + list(consulta.get("graded") or [])
    risco = sum(float(x.get("risk") or 0) for x in itens)
    ganho = sum(float(x.get("win") or 0) for x in itens)
    ids = ",".join(dict.fromkeys(str(x.get("wagerRequestID") or x.get("orderID") or "") for x in itens if x))
    return round(risco, 2), (round(1 + ganho / risco, 4) if risco > 0 else 0.0), ids


def _motivo_cancelar_limite(x):
    """Retorna o motivo para cancelar uma ordem limitada aberta (ou None para manter no livro)."""
    if modo() == "desligado" or modo_limite() == "desligado":
        return "robô/limite desligado"
    if x.get("inicio"):
        try:
            ini = datetime.fromisoformat(str(x["inicio"]).replace("Z", "+00:00"))
            falta_min = (ini - datetime.now(timezone.utc)).total_seconds() / 60
            if falta_min <= LIMITE_CANCELAR_ANTES_MIN:
                return f"jogo começa em {max(0, falta_min):.1f} min"
        except Exception:
            pass
    if x.get("limite_expira"):
        try:
            if datetime.now() >= datetime.fromisoformat(str(x["limite_expira"])):
                return f"tempo limite de {LIMITE_TTL_MIN} min expirado"
        except Exception:
            pass
    if x.get("jogador") and (st := duvida(x["jogador"])):
        return f"jogador {st} no relatório de lesões"
    return None


def gerenciar_ordens_limite():
    """Confere ordens limitadas abertas na Golazo: detecta fills, planilha no Track e cancela ao vencer/próximo do jogo."""
    if modo() == "desligado" and modo_limite() == "desligado":
        return
    abertas = [(k, x) for k, x in list(_registro().items()) if x.get("status") == "limite_aberta"]
    for chave, x in abertas:
        try:
            alvo_usd = float(x.get("valor_usd") or 0)
            risco, odd_f, ids = float(x.get("stake_usd") or 0), float(x.get("odd_final") or 0), str(x.get("bet_id") or "")
            if x.get("wager_request_id"):
                c = _gz_consultar_wager(x["wager_request_id"])
                r2, o2, id2 = _gz_fills_resumo(c)
                if r2 > risco:
                    risco, odd_f, ids = r2, o2 or odd_f, id2 or ids
                    _anotar(chave, stake_usd=risco, odd_final=odd_f, bet_id=ids)
            if alvo_usd > 0 and risco >= alvo_usd * 0.95:
                _anotar(chave, status="apostada", stake_usd=risco, odd_final=odd_f or x.get("limite_odd"),
                        bet_id=ids, apostada_em=datetime.now().isoformat(timespec="seconds"))
                planilhar(chave)
                try:
                    import resultados
                    t = resultados._ler()["tips"].get(chave)
                    if t:
                        _curtir(t)
                except Exception:
                    pass
                _avisar(chave, dict(x, stake_usd=risco, odd_final=odd_f or x.get("limite_odd")), None, None,
                        " (ordem limitada casou)", feita=True)
                continue
            motivo = _motivo_cancelar_limite(x)
            if not motivo:
                continue
            cancel = _gz_cancelar(x.get("session_id") or x.get("order_id"))
            if x.get("wager_request_id"):  # reconferência pós-cancelamento (pode ter casado no mesmo segundo)
                try:
                    r2, o2, id2 = _gz_fills_resumo(_gz_consultar_wager(x["wager_request_id"]))
                    if r2 > risco:
                        risco, odd_f, ids = r2, o2 or odd_f, id2 or ids
                except Exception:
                    pass
            if risco > 0:
                _anotar(chave, status="apostada", stake_usd=risco, odd_final=odd_f or x.get("limite_odd"),
                        bet_id=ids, apostada_em=datetime.now().isoformat(timespec="seconds"),
                        obs=f"parcial cancelada: {motivo}")
                planilhar(chave)
                _avisar(chave, dict(x, stake_usd=risco, odd_final=odd_f or x.get("limite_odd")), None, None,
                        f" (ordem limitada parcial cancelada: {motivo})", feita=True)
            elif cancel.get("ok") or cancel.get("ja_casou"):
                _anotar(chave, status="limite_cancelada", motivo=motivo,
                        cancelada_em=datetime.now().isoformat(timespec="seconds"))
                _avisar(chave, x, None, f"ordem limitada cancelada ({motivo})")
            else:
                log.error(f"Aposta auto limite {chave}: falha ao cancelar ({cancel.get('motivo')})")
        except Exception as ex:
            log.error(f"Aposta auto limite {chave}: {type(ex).__name__}: {ex}")


def _gz_saldo():
    """Saldo LIVRE para apostar: o displayBalance ainda conta o que está preso em apostas abertas ("liability",
    negativo). 16/12 (dono: "preciso saber o quanto tem SOBRANDO"): R$1.824 era o total, livre eram ~US$100."""
    u = (_gz("GET", "/user/getMe").get("user") or {})
    return max(0.0, float(u.get("displayBalance") or 0) + min(0.0, float(u.get("liability") or 0)))


# ---------------------------------------------------------------- fluxo
GZ_COMISSAO = 0.01  # 4casters: 1% sobre o risco e 1% sobre o ganho (15/12: @2,19 -> risco 14,40, ganho 16,80 = @2,1664)


def _odd_liquida(casa, odd):
    """Odd que a casa paga de verdade. Golazo: tira a comissão (2,19 -> 2,1664); Cloudbet: a própria odd."""
    if casa == "Golazo":
        return 1 + (odd - 1) * (1 - GZ_COMISSAO) / (1 + GZ_COMISSAO)
    return odd
def _link_id(tip, casa):
    txt = tip.get("texto") or ""
    if casa == "Cloudbet":
        m = re.search(r"cloudbet\.com/\S*?/(\d{6,})", txt)
    else:
        m = re.search(r"golazo44\.com/exchange-single/([0-9a-f]{24})", txt)
    return m.group(1) if m else None


def _ja_comecou(inicio):
    try:
        return datetime.now(timezone.utc) >= datetime.fromisoformat(str(inicio).replace("Z", "+00:00"))
    except Exception:
        return False


def checar(tipster, msg_id):
    """Chamado depois de registrar a tip e da 2ª leitura (cupula._conferir_e_avisar)."""
    if str(tipster).lower() not in TIPSTERS | TIPSTERS_GOLAZO or modo() == "desligado":
        return
    try:
        import resultados
        base = str(msg_id).split("#")[0]
        tips = {k: t for k, t in resultados._ler()["tips"].items()
                if (k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#"))}
    except Exception as ex:
        log.error(f"Aposta auto {tipster}:{msg_id}: {type(ex).__name__}: {ex}")
        return
    for chave, t in tips.items():
        try:
            _uma(chave, t)
        except Exception as ex:
            log.error(f"Aposta auto {chave}: {type(ex).__name__}: {ex}")
            _anotar(chave, status="erro", motivo=f"{type(ex).__name__}: {str(ex)[:160]}")


def _mesmo_jogo(j1, i1, j2, i2):
    """23/12: os robôs escrevem o jogo diferente ("PACERS VS CLIPPERS" x "Indiana Pacers x Los Angeles Clippers"):
    mesmo jogo = os dois times batem (palavras) e o início difere em até 3 h."""
    def times(j):
        partes = re.split(r"\s+(?:vs\.?|x|@|-)\s+", str(j or "").lower())
        return [set(re.findall(r"[a-zà-ú0-9]{3,}", p_)) for p_ in partes if p_.strip()]
    a, b = times(j1), times(j2)
    if len(a) != 2 or len(b) != 2:
        return False
    if not ((a[0] & b[0] and a[1] & b[1]) or (a[0] & b[1] and a[1] & b[0])):
        return False
    try:
        d1 = datetime.fromisoformat(str(i1).replace("Z", "+00:00"))
        d2 = datetime.fromisoformat(str(i2).replace("Z", "+00:00"))
        return abs((d1 - d2).total_seconds()) <= 3 * 3600
    except Exception:
        return True


def _pular(chave, base, motivo):
    """16/12 (dono: "quero saber toda vez que tenta pegar e não dá"): toda tip pulada também avisa."""
    _anotar(chave, **base, status="pulada", motivo=motivo)
    return _avisar(chave, base, None, motivo)


# ---------------------------------------------------------------- tentar de novo (16/12)
# Dono: Sensabaugh Under 15.5 @2,22 -> no minuto da tip a Golazo só tinha @1,29 (a de 2,22 foi pega) e 15 min depois voltou
# @2,21. O que pode mudar (odd baixa, sem oferta, sem valor, "fill and kill has no matches") é tentado de novo a cada
# RETENTAR_MIN min por até RETENTAR_H h (e só antes do jogo). Só o 1º "não apostei" avisa; a aposta feita avisa sempre.
RETENTAR_MIN = 5
RETENTAR_H = 3
_quieto = threading.local()


# 24/12 (dono: "pode ir pro próximo passo, mete marcha"): feed em tempo real da Golazo (golazo_feed.py). Se o preço do
# jogo de uma tip "sem valor/sem oferta" mudou depois da última tentativa, tenta de novo já (a cada 5 s, mínimo 15 s
# entre tentativas da mesma tip) em vez de esperar os RETENTAR_MIN min.
_GID = {}            # chave da tip -> gameID da Golazo (guardado na 1ª tentativa)
FEED_MUDOU = PASTA / "golazo_feed_mudou.json"
FEED_MIN_S = 15
_feed_cache = {"mt": 0, "d": {}}


def feed_mudou_desde(gid, desde_ts):
    """True = o feed viu mudança de preço nesse jogo depois de desde_ts (e o feed está vivo)."""
    try:
        mt = FEED_MUDOU.stat().st_mtime
        if mt != _feed_cache["mt"]:
            _feed_cache["d"], _feed_cache["mt"] = json.loads(FEED_MUDOU.read_text(encoding="utf-8")), mt
        d = _feed_cache["d"]
        if time.time() - float(d.get("atualizado") or 0) > 30:
            return False
        return float((d.get("jogos") or {}).get(gid) or 0) > desde_ts
    except Exception:
        return False


def _laco_feed():
    while True:
        time.sleep(5)
        try:
            retentar(so_feed=True)
        except Exception as ex:
            log.error(f"Aposta auto: laço do feed ({type(ex).__name__}: {ex})")


def _retentavel(x):
    st, mo = (x or {}).get("status"), str((x or {}).get("motivo") or "")
    return (st == "sem_valor" or (st == "pulada" and mo.startswith("odd ")) or (st == "sem_mercado" and "sem oferta" in mo)
            or (st == "recusada" and bool(re.search(r"no matches|fill and kill", mo, re.I)))
            or (st == "pulada" and mo.startswith("tip sem link")))  # 17/12: o jogo pode aparecer depois na Golazo


def retentar(so_feed=False):
    """Chamado a cada minuto pelo bot (cupula.rever); so_feed=True: laço de 5 s (só as tips cujo jogo mudou no feed)."""
    if not so_feed:
        if not getattr(_laco_feed, "rodando", False):
            _laco_feed.rodando = True
            threading.Thread(target=_laco_feed, daemon=True).start()
        try:
            gerenciar_ordens_limite()
        except Exception as ex:
            log.error(f"Aposta auto: gerenciar ordens limitadas falhou ({type(ex).__name__}: {ex})")
    if modo() == "desligado":
        return
    import resultados
    import seguro
    agora, tips = datetime.now(), None
    for chave, x in list(_registro().items()):
        if not _retentavel(x):
            continue
        try:
            primeira = datetime.fromisoformat(str(x.get("primeira") or x.get("quando")))
            ultima = datetime.fromisoformat(str(x.get("quando")))
        except Exception:
            continue
        if primeira.tzinfo or agora - primeira > timedelta(hours=RETENTAR_H):
            continue
        pelo_feed = (chave in _GID and agora - ultima >= timedelta(seconds=FEED_MIN_S)
                     and feed_mudou_desde(_GID[chave], ultima.timestamp()))
        if so_feed and not pelo_feed:
            continue
        if not pelo_feed and agora - ultima < timedelta(minutes=RETENTAR_MIN):
            continue
        if pelo_feed:
            log.info(f"Aposta auto {chave}: preço mudou no feed da Golazo -> tento de novo agora")
        tips = tips if tips is not None else resultados._ler()["tips"]
        t = tips.get(chave)
        if not t:
            continue
        with _trava:
            r = _registro()
            velho = r.get(chave)
            if not _retentavel(velho):
                continue
            r.pop(chave)
            seguro.gravar_json(REGISTRO, r, ensure_ascii=False, indent=1)
        _quieto.v = True
        try:
            _uma(chave, t, de_novo=True)
        except Exception as ex:
            log.error(f"Aposta auto {chave}: nova tentativa falhou ({type(ex).__name__}: {ex})")
        finally:
            _quieto.v = False
        if chave in _registro():
            _anotar(chave, primeira=velho.get("primeira") or velho.get("quando"), tentativas=(velho.get("tentativas") or 1) + 1)
        else:
            _anotar(chave, **velho)


def _uma(chave, t, de_novo=False):
    import resultados
    casa = CASAS.get(str(t.get("casa") or "").lower().replace(" ", ""))
    if not casa or t.get("status") != "aberta" or t.get("divergente") or not t.get("tipo"):
        return
    if str(t.get("tipster")).lower() in TIPSTERS_GOLAZO and casa != "Golazo":
        return
    if chave in _registro():
        return
    m = modo()
    base = {"tipster": t.get("tipster"), "casa": casa, "tip": resultados.descricao(t), "odd_tip": t.get("odd"),
            "unidades": t.get("unidades"), "modo": m, "quando": datetime.now().isoformat(timespec="seconds")}
    try:
        recebida = datetime.fromisoformat(str(t.get("recebida")).replace("Z", "+00:00"))
        agora = datetime.now(timezone.utc) if recebida.tzinfo else datetime.now()
        if not de_novo and (agora - recebida).total_seconds() > JANELA_MIN * 60:
            return _pular(chave, base, "tip antiga (bot atrasado)")
    except Exception:
        pass
    if not t.get("odd") or not t.get("unidades"):
        return _pular(chave, base, "tip sem odd ou unidades")
    gid = _link_id(t, casa) or (_gz_achar(t) if casa == "Golazo" else None)  # 16/12: sem link, acha pelos times
    if gid and casa == "Golazo":
        _GID[chave] = gid
    if not gid:
        return _pular(chave, base, f"tip sem link da {casa}")
    if t.get("tipo") == "jogador" and (st := duvida(t.get("jogador"))):
        return _pular(chave, base, f"jogador {st} no relatório de lesões")
    sel, motivo = (_cb_selecao if casa == "Cloudbet" else _gz_selecao)(t, gid)
    if sel and sel["odd"] < ODD_MIN - 1e-9:
        return _pular(chave, base, f"odd {sel['odd']:g} abaixo de {ODD_MIN:g}")
    if not sel:
        _anotar(chave, **base, status="sem_mercado", motivo=motivo)
        return _avisar(chave, base, None, motivo)
    if _ja_comecou(sel.get("inicio")):
        return _pular(chave, base, "jogo já começou")
    # 17/12 (dono: "nunca repita a mesma bet, independente dos grupos; se alguma for repetida, não pega e me avisa pelo
    # automação"): a mesma seleção já apostada por qualquer grupo (ou pelo robô AutoTracker) = não aposta e avisa
    with _trava:
        dup = next((k for k, x in _registro().items() if x.get("id_selecao") == sel["id_selecao"]
                    and x.get("status") in ("apostada", "simulada", "limite_aberta")), None)
    quem = str(dup).split(":")[0] if dup else None
    if not dup:
        try:
            at = __import__("aposta_auto_at").registro()
            if any(k == sel["id_selecao"] and x.get("status") in ("apostada", "simulada") for k, x in at.items()):
                dup, quem = sel["id_selecao"], "robô AutoTracker"
        except Exception:
            pass
    if dup:
        _anotar(chave, **base, status="duplicada", motivo=f"mesma seleção de {dup}", id_selecao=sel["id_selecao"])
        return _avisar(chave, dict(base, jogo=sel.get("jogo")), None, f"aposta repetida — já peguei essa mesma pelo {quem}")
    odd_tip = float(t["odd"])
    # 15/12 (dono): com a calculadora do Lucxs na tip, vale a odd que a casa PAGA de verdade (Golazo: já sem a comissão)
    # contra a fair: aposta se ainda tem valor e recalcula as unidades nessa odd. Sem calculadora: odd >= a da tip.
    import cupula
    calc = t.get("kelly") or cupula._calculadora(t.get("texto"))
    odd_real = _odd_liquida(casa, sel["odd"])
    if calc:
        un = cupula.kelly(calc["f"], odd_real, calc["k"], calc.get("p"))
        odd_limite = sel["odd"]  # só a melhor oferta (a que deu essas unidades)
    else:
        un, odd_limite = float(t["unidades"]), odd_tip
        if (mn := re.search(r"\bmin(?:imo|ima)?\s*[:.]?\s*@\s*(\d+(?:[.,]\d+)?)", t.get("texto") or "", re.I)):
            odd_limite = min(odd_tip, float(mn.group(1).replace(",", ".")))  # Lemos "Min: @2.02" = pega até essa odd
    # 23/12 (dono: "coloca o teto por jogo na cúpula também"): mesmo teto do robô AutoTracker — no máximo 4u por jogo
    # (1u em liga universitária), somando o que este robô e o do AutoTracker já pegaram nesse jogo; corta a stake no que falta
    try:
        AT = __import__("aposta_auto_at")
        teto = AT.U_MAX_JOGO_NCAA if AT.RE_NCAA.search(f"{t.get('liga') or ''} {t.get('texto') or ''}") else AT.U_MAX_JOGO
        vivos = ("apostada", "simulada", "limite_aberta")
        with _trava:
            regs = list(_registro().values())
        regs += list(AT.registro().values())
        # 24/12 (dono): "é a mesma coisa da NBA: os props de jogadores são individuais" -> prop fora do teto e fora da soma
        no_jogo = sum(float(y.get("unidades") or 0) for y in regs
                      if y.get("status") in vivos and not AT.eh_prop(y)
                      and _mesmo_jogo(y.get("jogo"), y.get("inicio"), sel.get("jogo"), sel.get("inicio")))
        if t.get("tipo") == "jogador":
            no_jogo, teto = 0.0, max(teto, float(t.get("unidades") or 0) + 99)
    except Exception:
        teto, no_jogo = 4.0, 0.0
    if un > 0 and no_jogo + un > teto + 1e-9:
        sobra = math.floor((teto - no_jogo) * 20 + 1e-9) / 20   # corta em 0,05u
        if sobra < 0.25:
            return _pular(chave, dict(base, jogo=sel.get("jogo")), f"já tenho {no_jogo:g}u nesse jogo (teto {teto:g}u)")
        un = sobra
    valor_brl = round(un * UNIDADE_BRL, 2)
    cot = _brl_por_usd()
    valor_usd = round(valor_brl / cot, 2)
    dados = dict(base, unidades=un, unidades_tip=t.get("unidades"), valor_brl=valor_brl, valor_usd=valor_usd,
                 cotacao=round(cot, 4), odd_casa=sel["odd"], odd_real=round(odd_real, 4), fair=(calc or {}).get("f"),
                 id_selecao=sel["id_selecao"], jogo=sel.get("jogo"), inicio=sel.get("inicio"))
    if calc and un <= 0:
        motivo = f"{casa} paga @{odd_real:.3f}, sem valor sobre a fair @{calc['f']:g}"
        _anotar(chave, **dados, status="sem_valor", motivo=motivo)
        return _avisar(chave, dados, sel, motivo)
    if not calc and sel["odd"] < odd_limite - 1e-9:
        ml = modo_limite()
        if casa == "Golazo" and ml != "desligado":
            expira = (datetime.now() + timedelta(minutes=LIMITE_TTL_MIN)).isoformat(timespec="seconds")
            dados_lim = dict(dados, limite_odd=odd_limite, limite_expira=expira, jogador=t.get("jogador"))
            if m != "real" or ml != "real":
                _anotar(chave, **dados_lim, status="limite_simulada",
                        motivo=f"odd atual @{sel['odd']:g} < @{odd_limite:g} (simularia ordem limitada)")
                return _avisar(chave, dados_lim, sel, None,
                               f" · ⏳ deixaria ordem limitada @{odd_limite:.2f} por {LIMITE_TTL_MIN} min")
            saldo = _gz_saldo()
            if saldo < 1:
                _anotar(chave, **dados_lim, status="sem_saldo", motivo=f"saldo US$ {saldo:.2f}")
                return _avisar(chave, dados_lim, sel, f"sem saldo na {casa} (US$ {saldo:.2f})")
            v_lim = min(valor_usd, round(saldo, 2))
            res = _gz_apostar_limite(sel, v_lim, odd_limite)
            if not res.get("ok"):
                _anotar(chave, **dados_lim, status="recusada", motivo=res.get("motivo"), ref=res.get("ref"))
                return _avisar(chave, dados_lim, sel, f"{casa} recusou ordem limitada: {res.get('motivo')}")
            if res["estado"] == "imediata":
                _anotar(chave, **dados_lim, status="apostada", bet_id=res.get("bet_id"), stake_usd=res["stake_usd"],
                        odd_final=res["odd"], ref=res.get("ref"), apostada_em=datetime.now().isoformat(timespec="seconds"))
                dados_lim.update(stake_usd=res["stake_usd"], odd_final=res["odd"])
                planilhar(chave)
                _curtir(t)
                return _avisar(chave, dados_lim, sel, None, " (ordem limitada casou na hora)", feita=True)
            _anotar(chave, **dados_lim, status="limite_aberta", session_id=res.get("session_id"),
                    order_id=res.get("order_id"), wager_request_id=res.get("wager_request_id"),
                    bet_id=res.get("bet_id"), stake_usd=res.get("stake_usd") or 0.0,
                    odd_final=res.get("odd") or 0.0, restante_usd=res.get("restante_usd"), ref=res.get("ref"))
            return _avisar(chave, dados_lim, sel, None,
                           f" · ⏳ ordem limitada aberta @{odd_limite:.2f} (resta US$ {res['restante_usd']:.2f}, "
                           f"cancela em {LIMITE_TTL_MIN} min ou {LIMITE_CANCELAR_ANTES_MIN} min antes do jogo)")
        motivo = f"{casa} @{sel['odd']:g} abaixo da tip @{odd_limite:g}"
        _anotar(chave, **dados, status="sem_valor", motivo=motivo)
        return _avisar(chave, dados, sel, motivo)
    extra = ""
    if calc and abs(un - float(t.get("unidades") or 0)) > 1e-9:
        extra = f" · calculadora: {un:g}u na odd real {odd_real:.3f}"
    if casa == "Golazo":
        disp = _gz_disponivel_usd(sel, odd_limite)
        dados["liquidez_usd"] = round(disp, 2)
        if disp < valor_usd:
            extra = f" (liquidez na odd: só US$ {disp:.2f})"
    elif sel.get("max_usd") and sel["max_usd"] < valor_usd:
        extra = f" (limite da Cloudbet: US$ {sel['max_usd']:.2f})"
    if m != "real":
        _anotar(chave, **dados, status="simulada", obs=extra.strip(" ()"))
        return _avisar(chave, dados, sel, None, extra)
    saldo = _cb_saldo() if casa == "Cloudbet" else _gz_saldo()
    if saldo < 1:
        _anotar(chave, **dados, status="sem_saldo", motivo=f"saldo US$ {saldo:.2f}")
        return _avisar(chave, dados, sel, f"sem saldo na {casa} (US$ {saldo:.2f})")
    valor_usd = min(valor_usd, round(saldo, 2))
    res = (_cb_apostar if casa == "Cloudbet" else _gz_apostar)(sel, valor_usd, odd_limite)
    if res.get("ok"):
        _anotar(chave, **dados, status="apostada", bet_id=res.get("bet_id"), stake_usd=res["stake_usd"],
                odd_final=res["odd"], ref=res.get("ref"), apostada_em=datetime.now().isoformat(timespec="seconds"))
        dados.update(stake_usd=res["stake_usd"], odd_final=res["odd"])
        planilhar(chave)
        _curtir(t)
        return _avisar(chave, dados, sel, None, extra, feita=True)
    _anotar(chave, **dados, status="recusada", motivo=res.get("motivo"), ref=res.get("ref"))
    return _avisar(chave, dados, sel, f"{casa} recusou: {res.get('motivo')}")


def _avisar(chave, d, sel, motivo, extra="", feita=False):
    try:
        import privado
        if motivo and getattr(_quieto, "v", False):
            return  # nova tentativa que ainda não deu: não repete o aviso
        # 19/12 (dono: "pq não tá vindo no formato novo? é pra vir todas padronizadas"): mesmo padrão do aviso do
        # AutoTracker (aposta_auto_at._avisar): uma info por linha, com ícone, e a data/hora do jogo
        import aposta_auto_at as AA
        import resultados
        tip = resultados._ler()["tips"].get(chave) or {}
        f = lambda v: f"{v:.2f}".replace(".", ",")
        cab = {"real": "🤖", "simulacao": "🧪 SIMULAÇÃO ·"}.get(d.get("modo"), "🤖")
        esp = AA._ESPORTE_TXT.get(str(tip.get("esporte") or "").lower())
        ini = (tip.get("vinculo") or {}).get("inicio") or tip.get("inicio")
        linhas = [f"🏠 <b>{d.get('casa')}</b> · {cab} {d.get('tipster')}", f"🆚 {d['jogo']}" if d.get("jogo") else "",
                  f"{esp[0]} {esp[1]}" if esp else "", f"📌 {d.get('tip')}",
                  f"📈 Tip @{f(d.get('odd_tip') or 0)} · {(d.get('unidades_tip') or d.get('unidades')):g}u".replace(".", ",")]
        if motivo:
            linhas.append(f"⏭️ Não apostei: {motivo}")
            if _retentavel(_registro().get(chave)):
                linhas.append(f"🔄 Tento de novo a cada {RETENTAR_MIN} min (até {RETENTAR_H} h, antes do jogo)")
        elif feita:
            brl = d["stake_usd"] * d.get("cotacao", 0)
            linhas.append(f"✅ Apostado R$ {f(brl)} (US$ {f(d['stake_usd'])}) @{f(d['odd_final'])}{extra}")
            linhas.append(parcial_txt(d))
            linhas.append(saldo_txt(d.get("casa")))
        else:
            linhas.append(f"Apostaria R$ {f(d['valor_brl'])} (US$ {f(d['valor_usd'])}) @{f(d['odd_casa'])}{extra}")
        if ini:
            linhas.append(f"📆 {AA._data_jogo(ini)}")
        if tip.get("liga"):
            linhas.append(f"🏆 {tip['liga']}")
        bt = ((resultados.botao_tip(tip).get("reply_markup") or {}).get("inline_keyboard") or [[{}]])[0][0]
        links = [(bt["text"], bt["url"])] if bt.get("url") else None  # 16/12: "📌 Ver a tip", igual aos resultados
        mid = privado.enviar("\n".join(x for x in linhas if x), silencioso=bool(motivo), links=links)
        if feita:
            privado.fixar(mid)  # 16/12 (dono): aposta feita pela API fica fixada no AUTOMAÇÃO
    except Exception as ex:
        log.error(f"Aposta auto {chave}: aviso falhou ({type(ex).__name__}: {ex})")


# ---------------------------------------------------------------- Track (aba 🤖 Robô)
DONO = "1358662817"


def planilhar(chave):
    """Aposta feita pelo robô -> aposta no Track do dono, marcada "robo" (aparece só na aba 🤖 Robô do painel).
    Valor/odd/casa = o que a casa aceitou (ficam "à mão"); o resultado vem da tip, como as outras."""
    import resultados
    import track as T
    x = _registro().get(chave) or {}
    if x.get("status") != "apostada" or x.get("track"):
        return x.get("track")
    t = resultados._ler()["tips"].get(chave)
    if not t:
        return None
    with T._trava:
        d = T._ler()
        if DONO not in d["usuarios"]:
            return None
        ja = next((i for i, b in d["apostas"].items() if b.get("robo") == chave and not b.get("excluida")), None)
        if not ja:
            cot = x.get("cotacao") or _brl_por_usd()
            usd = float(x["stake_usd"])
            b = {"usuario": DONO, "tip": chave, "robo": chave, "criada": str(x.get("apostada_em") or x.get("quando")),
                 "mao": ["valor", "odd", "casa"], "status": "pendente", "unidade": UNIDADE_BRL}
            T._da_tip(b, t)
            b.update(casa=x["casa"], odd=round(float(x.get("odd_final") or x["odd_casa"]), 4), valor=round(usd * cot, 2),
                     usd=round(usd, 2), cotacao=round(cot, 4), obs=f"🤖 {x['casa']} {x.get('bet_id') or ''}".strip())
            d["seq"] += 1
            ja = str(d["seq"])
            d["apostas"][ja] = b
            T._gravar(d)
    _anotar(chave, track=ja)
    log.info(f"Aposta auto {chave}: no Track (aposta {ja})")
    return ja


def _curtir(t):
    """15/12 (dono: "pode dar like nas tips que pegar"): 👍 pela conta dele na tip do grupo. A aposta do robô já está no
    Track, então o 👍 não cria outra (track._criar vê que já tem) e, se o 👍 sair, a do robô fica (track._reacao)."""
    try:
        import cupula
        cupula.reagir_no_grupo(int(str(t.get("msg_id")).split("#")[0]), "👍", "agora")
    except Exception as ex:
        log.error(f"Aposta auto: 👍 na tip {t.get('msg_id')} falhou ({type(ex).__name__}: {ex})")


# ---------------------------------------------------------------- comandos no privado
def comando(texto):
    n = _norm(texto)
    try:  # 16/12: "autotracker on/off/teste" = aposta automática pelo AutoTracker na Golazo (aposta_auto_at.py)
        r = __import__("aposta_auto_at").comando(n)
        if r:
            return r
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: comando falhou ({type(ex).__name__}: {ex})")
    if re.fullmatch(r"apostas? limite(?: (on|off|ligar|desligar|teste|simulacao|status))?", n):
        acao = n.split()[-1] if n.split()[-1] in ("on", "off", "ligar", "desligar", "teste", "simulacao") else "status"
        if acao in ("on", "ligar"):
            _mudar_limite("real")
            aviso_m = "" if modo() == "real" else "\n⚠️ O robô principal ainda está fora do modo real; nenhuma ordem real sai até <b>apostas on</b>."
            return (f"⏳ <b>Ordem limitada na Golazo LIGADA</b> (expira em {LIMITE_TTL_MIN} min ou "
                    f"{LIMITE_CANCELAR_ANTES_MIN} min antes do jogo).{aviso_m}\nPara parar: <b>apostas limite off</b>")
        if acao in ("off", "desligar"):
            _mudar_limite("desligado")
            gerenciar_ordens_limite()
            return "⏹️ Ordem limitada DESLIGADA (ordens abertas foram canceladas)."
        if acao in ("teste", "simulacao"):
            _mudar_limite("simulacao")
            return "🧪 Ordem limitada em SIMULAÇÃO: aviso que deixaria ordem no livro, sem enviar."
        abertas = sum(1 for x in _registro().values() if x.get("status") == "limite_aberta")
        nome_l = {"real": "LIGADA (real)", "simulacao": "SIMULAÇÃO", "desligado": "DESLIGADA"}.get(modo_limite(), modo_limite())
        return (f"⏳ Ordem limitada Golazo: <b>{nome_l}</b> · {abertas} aberta(s)\n"
                f"Expira em {LIMITE_TTL_MIN} min · cancela {LIMITE_CANCELAR_ANTES_MIN} min antes do jogo\n"
                "Comandos: apostas limite on · off · teste")
    if not re.fullmatch(r"apostas?(?: auto(?:matica)?)?(?: (on|off|ligar|desligar|teste|simulacao|status))?", n):
        return None
    acao = n.split()[-1] if n.split()[-1] in ("on", "off", "ligar", "desligar", "teste", "simulacao") else "status"
    if acao in ("on", "ligar"):
        _mudar_modo("real")
        return ("🤖 <b>Aposta automática LIGADA (dinheiro de verdade)</b>\nCloudbet e Golazo · Chimpa Chasing e Cobaias do Chimpa · "
                "1u = R$50 · sem limite, enquanto tiver saldo.\nPara parar: <b>apostas off</b>")
    if acao in ("off", "desligar"):
        _mudar_modo("desligado")
        try:
            gerenciar_ordens_limite()
        except Exception as ex:
            log.error(f"Aposta auto: cancelar ordens limitadas em 'apostas off' falhou ({type(ex).__name__}: {ex})")
        return "⏹️ Aposta automática DESLIGADA (ordens limitadas abertas serão canceladas)."
    if acao in ("teste", "simulacao"):
        _mudar_modo("simulacao")
        return "🧪 Aposta automática em SIMULAÇÃO: aviso o que apostaria, sem apostar."
    hoje = datetime.now().strftime("%Y-%m-%d")
    r = [x for x in _registro().values() if str(x.get("quando", "")).startswith(hoje)]
    cont = {}
    for x in r:
        cont[x.get("status")] = cont.get(x.get("status"), 0) + 1
    feitas = [x for x in r if x.get("status") == "apostada"]
    total = sum(x.get("stake_usd", 0) * x.get("cotacao", 0) for x in feitas)
    nome = {"real": "LIGADA (real)", "simulacao": "SIMULAÇÃO", "desligado": "DESLIGADA"}.get(modo(), modo())
    nome_l = {"real": "LIGADA", "simulacao": "SIMULAÇÃO", "desligado": "DESLIGADA"}.get(modo_limite(), modo_limite())
    return (f"🤖 Aposta automática: <b>{nome}</b> · Ordem limitada: <b>{nome_l}</b>\nHoje: " + (", ".join(f"{k} {v}" for k, v in sorted(cont.items())) or "nada")
            + (f"\nApostado hoje: R$ {total:.2f} em {len(feitas)} apostas" if feitas else "")
            + "\nComandos: apostas on · apostas off · apostas teste · apostas limite on/off/teste")


# ---------------------------------------------------------------- Águas Profundas -> Cloudbet (26/12)
# Dono (26/12): "quando eu der cloudbet on, preciso que voce comece a puxar as apostas que são enviadas no ÁGUAS PROFUNDAS
# e faça a aposta". Post do canal com a casa Cloudbet e o link do Pulse -> a página do Pulse diz o jogo (eventId), o
# mercado (marketKey + params) e o lado; aposta pela API na conta brightest-award (pelo proxy do dono, cloudbet.proxy()).
# Modo = o do "cloudbet on/off/teste" (aposta_auto_at_cb_estado.json), SEM depender do "autotracker on".
# Regras: post de no máximo 30 min, antes do jogo, só aposta simples, odd da casa AGORA >= odd do post,
# stake = 🛑 x% do post em u, cada seleção uma vez. Props de jogador valem (o Águas é quase só props).
# Roda dentro do serviço cupula (24 h). Dono 26/12: "a unidade pra essas apostas na cloudbet serão de 30 reais, então
# 1% = 30, 2% = 60"; avisos no AUTOMAÇÃO "seguindo o mesmo padrão que já é os avisos de hoje em outras casas. Tudo igual".
AGUAS_TIPSTER = "Peixe Águas"
AGUAS_UNIDADE_BRL = 30.0


AGUAS_ESTADO = PASTA / "aposta_auto_aguas_estado.json"   # 29/12: botão próprio (aguas on/off); o "cloudbet on/off" agora é do AutoTracker


def aguas_modo():
    try:
        return json.loads(AGUAS_ESTADO.read_text(encoding="utf-8")).get("modo", "desligado")
    except Exception:
        return "desligado"


def aguas_mudar_modo(novo):
    AGUAS_ESTADO.write_text(json.dumps({"modo": novo, "desde": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
    log.info(f"Águas -> Cloudbet: modo -> {novo}")


def _pulse_pernas(post_uuid):
    """Pernas da aposta do post do Pulse: [{eventId, marketKey, params, outcome, eventName, marketName, outcomeName}]."""
    import cloudbet as cb
    r = requests.get(f"https://www.cloudbet.com/pt-br/pulse/post/{post_uuid}", timeout=20,
                     headers={"User-Agent": "Mozilla/5.0"}, **cb.proxy())
    r.raise_for_status()
    s = r.text.replace('\\"', '"').replace("\\u0026", "&")
    i = s.find('"ssrActivity"')
    j = s.find('"legs":', i if i >= 0 else 0)
    if j < 0:
        return None
    pernas, _ = json.JSONDecoder().raw_decode(s[s.index("[", j):])
    return pernas


def _cb_selecao_pulse(perna):
    """Seleção da Cloudbet AGORA para a perna do Pulse (preço, status, limite)."""
    import cupula
    d = cupula._detalhe(perna["eventId"])
    if not d.get("markets"):
        return None, "jogo não encontrado na Cloudbet"
    parts = lambda p: set(str(p or "").split("&")) - {""}
    alvo = [s for sub in ((d["markets"].get(perna["marketKey"]) or {}).get("submarkets") or {}).values()
            for s in sub.get("selections", [])
            if s.get("outcome") == perna["outcome"] and parts(s.get("params")) == parts(perna.get("params"))]
    if not alvo:
        return None, "linha do post não existe mais na Cloudbet"
    s = alvo[0]
    if s.get("status") != "SELECTION_ENABLED" or not s.get("price"):
        return None, "mercado fechado na Cloudbet agora"
    return {"casa": "Cloudbet", "evento": d["id"], "marketUrl": s["marketUrl"], "odd": float(s["price"]),
            "max_usd": float(s.get("maxStake") or 0), "inicio": d.get("cutoffTime"), "jogo": d.get("name"),
            "id_selecao": f"cb|{d['id']}|{s['marketUrl']}", "liga": (d.get("competition") or {}).get("key"),
            "liga_nome": (d.get("competition") or {}).get("name")}, None


def _aguas_avisar(d, motivo=None, feita=False):
    try:
        import privado
        f = lambda v: f"{float(v or 0):.2f}".replace(".", ",")
        cab = {"real": "🤖", "simulacao": "🧪 SIMULAÇÃO ·"}.get(d.get("modo"), "🤖")
        import aposta_auto_at as AA
        esp = AA._ESPORTE_TXT.get(str(d.get("esporte") or "").lower())
        linhas = [f"🏠 <b>Cloudbet</b> · {cab} {AGUAS_TIPSTER}", f"🆚 {d['jogo']}" if d.get("jogo") else "",
                  f"{esp[0]} {esp[1]}" if esp else "", f"📌 {d.get('tip')}",
                  f"📈 Tip @{f(d.get('odd_tip'))} · {float(d.get('unidades') or 0):g}u".replace(".", ",")]
        if motivo:
            linhas.append(f"⏭️ Não apostei: {motivo}")
        elif feita:
            linhas.append(f"✅ Apostado R$ {f(d['stake_usd'] * d.get('cotacao', 0))} (US$ {f(d['stake_usd'])}) @{f(d['odd_final'])}")
            linhas.append(parcial_txt(d))
            linhas.append(saldo_txt("Cloudbet"))
        else:
            linhas.append(f"Apostaria R$ {f(d['valor_brl'])} (US$ {f(d['valor_usd'])}) @{f(d['odd_casa'])}"
                          + (f" (limite da Cloudbet: US$ {f(d['max_usd'])})" if d.get("max_usd") and d["max_usd"] < d["valor_usd"] else ""))
        if d.get("inicio"):
            linhas.append(f"📆 {AA._data_jogo(d['inicio'])}")
        if d.get("liga_nome"):
            linhas.append(f"🏆 {d['liga_nome']}")
        links = [("📌 Ver a tip", d["link_post"])] if d.get("link_post") else None
        mid = privado.enviar("\n".join(x for x in linhas if x), silencioso=bool(motivo), links=links)
        if feita:
            privado.fixar(mid)
    except Exception as ex:
        log.error(f"Águas -> Cloudbet: aviso falhou ({type(ex).__name__}: {ex})")


def _aguas_track(pid, texto, link_post, dados):
    """Aposta feita -> Track do dono (como o 👍 no post faria), com o valor/odd que a Cloudbet aceitou; e o post fica
    marcado em aguas_curtidas.json, para um 👍 do dono depois não criar outra."""
    import aguas_like
    import track as T
    i = aguas_like._criar(pid, texto, link_post)
    if not i:
        return None
    with T._trava:
        d = T._ler()
        b = d["apostas"].get(i)
        if b:
            usd, cot = float(dados["stake_usd"]), float(dados.get("cotacao") or _brl_por_usd())
            b.update(casa="Cloudbet", odd=round(float(dados.get("odd_final") or dados["odd_casa"]), 4), valor=round(usd * cot, 2),
                     usd=round(usd, 2), cotacao=round(cot, 4), mao=["valor", "odd", "casa"], robo=f"aguas:{pid}", unidade=AGUAS_UNIDADE_BRL,
                     obs=f"🤖 Cloudbet {dados.get('bet_id') or ''}".strip())
            T._recibo(d, i)
            T._gravar(d)
    with aguas_like._trava:
        feitas = aguas_like._ler_arq()
        # 26/12 (dono: "planilhou coisas erradas na cloudbet do peixe"): marcado como o robô de apostas ("robo"), senão o
        # leitor de 👍 via o post SEM o 👍 do dono e EXCLUÍA a aposta do robô (e um 👍 depois recriava com o valor do 👍)
        feitas[aguas_like.chave(pid)] = "robo"
        aguas_like._gravar_arq(feitas)
    return i


def aguas_cloudbet(pid, texto, data):
    """Chamado para cada post NOVO do canal Águas Profundas (cupula.tratar_aguas)."""
    try:
        _aguas_cloudbet(pid, texto or "", data)
    except Exception as ex:
        log.error(f"Águas -> Cloudbet post {pid}: {type(ex).__name__}: {ex}")
        _anotar(f"aguas:{pid}", tipster=AGUAS_TIPSTER, casa="Cloudbet", status="erro", motivo=f"{type(ex).__name__}: {str(ex)[:160]}")


def _aguas_cloudbet(pid, texto, data):
    m_pulse = re.search(r"cloudbet\.com/\S*?pulse\S*?post=([0-9a-f-]{36})", texto)
    if not m_pulse:
        return
    m = aguas_modo()
    if m == "desligado":
        return
    chave = f"aguas:{pid}"
    if chave in _registro():
        return
    import aguas_like
    p = aguas_like.ler(texto) or {}
    link_post = f"https://t.me/c/{str(aguas_like.CANAL_AGUAS)[4:]}/{pid}"
    base = {"tipster": AGUAS_TIPSTER, "casa": "Cloudbet", "tip": f"{p.get('mercado') or ''}: {p.get('aposta') or ''}".strip(": "),
            "odd_tip": p.get("odd"), "unidades": p.get("unidades"), "modo": m, "jogo": p.get("jogo"), "link_post": link_post,
            "esporte": p.get("esporte"), "inicio": p.get("inicio"),
            "quando": datetime.now().isoformat(timespec="seconds")}

    def pular(motivo, **extra):
        _anotar(chave, **base, **extra, status="pulada", motivo=motivo)
        _aguas_avisar(dict(base, **extra), motivo)

    if (datetime.now(timezone.utc) - data).total_seconds() > JANELA_MIN * 60:
        return _anotar(chave, **base, status="pulada", motivo="post antigo (bot atrasado)")
    if not p.get("odd") or not p.get("unidades"):
        return pular("não li a odd ou a stake (🛑 %) do post")
    pernas = _pulse_pernas(m_pulse.group(1))
    if not pernas:
        return pular("não consegui ler a aposta no link do Pulse")
    if len(pernas) != 1:
        return pular(f"múltipla de {len(pernas)} seleções (só aposto simples)")
    sel, motivo = _cb_selecao_pulse(pernas[0])
    if not sel:
        return pular(motivo)
    base.update(jogo=sel.get("jogo") or base["jogo"], inicio=sel.get("inicio") or base["inicio"], liga_nome=sel.get("liga_nome"))
    if _ja_comecou(sel.get("inicio")):
        return pular("jogo já começou")
    with _trava:
        dup = next((k for k, x in _registro().items() if x.get("id_selecao") == sel["id_selecao"]
                    and x.get("status") in ("apostada", "simulada")), None)
    if not dup:
        try:
            if any(k == sel["id_selecao"] and x.get("status") == "apostada" for k, x in __import__("aposta_auto_at").registro().items()):
                dup = "robô AutoTracker"
        except Exception:
            pass
    if dup:
        return pular(f"aposta repetida — já peguei essa mesma ({dup})", id_selecao=sel["id_selecao"])
    odd_tip = float(p["odd"])
    if sel["odd"] < odd_tip - 1e-9:
        return pular(f"Cloudbet @{sel['odd']:g} abaixo do post @{odd_tip:g}", odd_casa=sel["odd"], id_selecao=sel["id_selecao"])
    un = float(p["unidades"])
    cot = _brl_por_usd()
    valor_brl = round(un * AGUAS_UNIDADE_BRL, 2)
    valor_usd = round(valor_brl / cot, 2)
    dados = dict(base, valor_brl=valor_brl, valor_usd=valor_usd, cotacao=round(cot, 4), odd_casa=sel["odd"],
                 id_selecao=sel["id_selecao"], max_usd=sel.get("max_usd"))
    if m != "real":
        _anotar(chave, **dados, status="simulada")
        return _aguas_avisar(dados)
    saldo = _cb_saldo()
    if saldo < 1:
        _anotar(chave, **dados, status="sem_saldo", motivo=f"saldo US$ {saldo:.2f}")
        return _aguas_avisar(dados, f"sem saldo na Cloudbet (US$ {saldo:.2f})")
    res = _cb_apostar_ja(sel, min(valor_usd, round(saldo, 2)), odd_tip)
    if not res.get("ok"):
        _anotar(chave, **dados, status="recusada", motivo=res.get("motivo"), ref=res.get("ref"))
        return _aguas_avisar(dados, f"Cloudbet recusou: {res.get('motivo')}")
    dados.update(stake_usd=res["stake_usd"], odd_final=res["odd"], bet_id=res.get("bet_id"))
    _anotar(chave, **dados, status="apostada", ref=res.get("ref"), apostada_em=datetime.now().isoformat(timespec="seconds"))
    try:
        if i := _aguas_track(pid, texto, link_post, dados):
            _anotar(chave, track=i)
    except Exception as ex:
        log.error(f"Águas -> Cloudbet post {pid}: Track falhou ({type(ex).__name__}: {ex})")
    _aguas_avisar(dados, feita=True)
