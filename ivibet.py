"""
Ivibet (08/12, pedido do dono): toda tip da Cúpula (prop de jogador e, desde a 2ª versão, qualquer mercado: resultado, dupla,
empate anula, ambas, totais, handicap, escanteios, cartões) que a Ivibet também tem vira uma RESPOSTA à tip
no grupo, no mesmo tópico, como a da Cloudbet (até 08/12 à tarde ia para o privado AUTOMAÇÃO). Só LEITURA do feed público de odds do site
(platform.ivi-betwins.com/api/event/list, o mesmo que a página usa, sem login): o bot nunca aposta.
Só avisa quando a Ivibet paga IGUAL ou MAIS que a odd da tip (no teste de 08/12, 40 tips achadas, todas pagando menos).
Mercados: "{jogador} total X" (Mais/Menos) e, só para Mais, "Jogador X" com degraus "N+" (= Mais de N-0,5).
"""
import json
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

import requests

API = "https://platform.ivi-betwins.com/api"
DIF_MAX = 1.35  # Ivibet pagando mais de 35% acima da tip = mercado errado (09/12 @12 x @4,66)
SITE = "https://ivi-betwins.com/pt/prematch/{esporte}/{liga}/{id}-{slug}"  # ivibet4.com/br perdia o caminho e caía na lista do futebol (08/12)
ESPORTE = {"soccer": (1, "football"), "basketball": (2, "basketball"), "hockey": (4, "ice-hockey")}
# id do mercado (market-descriptions da Ivibet) -> stats do bot. Total = Mais/Menos com "total=" no specifier.
TOTAL = {1119: ("SH",), 1122: ("SOT", "SOG"), 1120: ("TKL",), 1249: ("SV",), 3449: ("G",), 981: ("PTS",), 2596: ("PTS",),
         2599: ("3PM",), 751: ("3PM",), 2600: ("AST",), 1014: ("AST",), 2602: ("PRA",), 2607: ("REB",), 217: ("REB",),
         3232: ("STL",), 3233: ("BLK",), 3235: ("PA",), 3236: ("PR",), 3237: ("RA",)}
# degraus "N+" (variant=pre:playerprops:...): só servem para Mais
DEGRAU = {287: ("SH",), 714: ("SOT", "SOG"), 437: ("G",), 743: ("AST",), 812: ("TKL",), 398: ("PTS",), 1057: ("REB",),
          94: ("3PM",), 250: ("STL",), 1065: ("BLK",)}
NOME = {"SH": "Chutes", "SOT": "Chutes no gol", "SOG": "Chutes no gol", "TKL": "Desarmes", "SV": "Defesas", "G": "Gols",
        "PTS": "Pontos", "3PM": "Cestas de 3", "AST": "Assistências", "PRA": "Pts+Reb+Ast", "REB": "Rebotes",
        "STL": "Roubos", "BLK": "Tocos", "PA": "Pts+Ast", "PR": "Pts+Reb", "RA": "Reb+Ast"}
_AVISADAS = Path(__file__).with_name("ivibet_avisadas.json")
_trava = threading.Lock()
_cache = {}  # chave -> (quando, dados)
log = None


def _log(txt):
    global log
    if log is None:
        import logging
        log = logging.getLogger("cupula")
    log.info(txt)


def _get(caminho, params, validade=120):
    chave = caminho + json.dumps(params, sort_keys=True)
    if (c := _cache.get(chave)) and time.time() - c[0] < validade:
        return c[1]
    r = requests.get(API + caminho, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    d = r.json()
    if d.get("status") != "ok":
        raise RuntimeError(f"Ivibet: {d.get('error') or d.get('code')}")
    if len(_cache) > 300:
        _cache.clear()
    _cache[chave] = (time.time(), d["data"])
    return d["data"]


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", s))


def _time_n(s):
    """"Barcelona (F)" = "FC Barcelona Women"; "Coreia do Sul Sub-20" = "... U20" (nomes do Peixe/Cúpula x Ivibet)."""
    s = _norm(s)
    s = re.sub(r"\bsub (\d+)\b", r"u\1", s)
    s = re.sub(r"\b(?:f|w|women|feminino|fem)\b", " ", s)
    return " ".join(s.split())


def _marcas(s):
    """Categoria do time: idade (Sub-19 = U19), feminino, reserva (B/II). Sub-19 nunca casa com o time principal."""
    s = re.sub(r"\bsub (\d+)\b", r"u\1", _norm(s))
    return (frozenset(re.findall(r"\bu\d+\b", s)), bool(re.search(r"\b(?:f|w|women|feminino|fem)\b", s)),
            bool(re.search(r"\b(?:b|ii)\b", s)))


def _parecido(a, b):
    if _marcas(a) != _marcas(b):
        return 0
    a, b = _time_n(a), _time_n(b)
    if not a or not b:
        return 0
    if a == b or (len(a) >= 4 and (a in b or b in a)):
        return 1.0
    # 09/12 "Club Atletico Quilmes" = "Quilmes Mar del Plata": sem as palavras genéricas, um nome contido no outro
    # (o jogo só casa com os DOIS times e o horário, então "Madrid" sozinho não troca de jogo)
    a2, b2 = (" ".join(w_ for w_ in x.split() if w_ not in _GENERICAS) for x in (a, b))
    if len(a2) >= 5 and len(b2) >= 5 and (re.search(rf"\b{re.escape(a2)}\b", b2) or re.search(rf"\b{re.escape(b2)}\b", a2)):
        return 0.9
    return SequenceMatcher(None, a, b).ratio()


_GENERICAS = {"club", "clube", "atletico", "athletic", "basket", "basketball", "bc", "bk", "kk", "cd", "ca", "sc", "fc", "ac",
              "cf", "sd", "ud", "de", "del", "la", "el", "sporting", "deportivo", "asociacion", "sociedad", "the"}


def _jogos(sport_id):
    """Jogos que ainda não começaram (todas as páginas), com o nome dos times."""
    jogos, pagina = [], 1
    while pagina <= 6:
        d = _get("/event/list", {"period": 0, "status_in": 0, "limit": 150, "main": 1, "relations": ["competitors", "league"],
                                 "sportId_eq": sport_id, "oddsExists_eq": 1, "lang": "pt", "page": pagina}, validade=300)
        comp = {c["id"]: c["name"] for c in d["relations"].get("competitors") or []}
        ligas = {l["id"]: l for l in d["relations"].get("league") or []}
        for e in d["items"]:
            jogos.append(dict(e, _times=[comp.get(e["competitor1Id"], ""), comp.get(e["competitor2Id"], "")],
                              _liga=ligas.get(e["leagueId"]) or {}))
        if pagina >= (d.get("lastPage") or 1):
            break
        pagina += 1
    return jogos


def _achar_jogo(tip):
    esp = ESPORTE.get(tip.get("esporte"))
    times = [t for t in (tip.get("times") or []) if t]
    if not esp or len(times) != 2:
        return None
    ini = (tip.get("vinculo") or {}).get("inicio") or tip.get("inicio")
    try:
        ini = datetime.fromisoformat(ini) if ini else None
        if ini and not ini.tzinfo:
            ini = ini.replace(tzinfo=timezone(timedelta(hours=-3)))
    except ValueError:
        ini = None
    melhor, nota_m = None, 0
    for e in _jogos(esp[0]):
        a, b = e["_times"]
        nota = max(min(_parecido(times[0], a), _parecido(times[1], b)), min(_parecido(times[0], b), _parecido(times[1], a)))
        if nota < 0.75:
            continue
        if ini:
            quando = datetime.fromisoformat(e["time"]).replace(tzinfo=timezone.utc)
            if abs(quando - ini) > timedelta(hours=3):
                continue
        if nota > nota_m:
            melhor, nota_m = e, nota
    return melhor


def _jogador(jogadores, nome):
    """id do jogador ("Rakell, Rickard" = "Rickard Rakell"): nome completo; senão sobrenome único."""
    def cheio(n):
        if "," in n:
            sob, pre = n.split(",", 1)
            n = f"{pre} {sob}"
        return _norm(n.replace(".", ","))
    alvo = _norm(nome)
    for j in jogadores:
        if cheio(j["name"]) == alvo or _norm(j["name"].replace(",", " ")) == alvo:
            return j["id"]
    sob = alvo.split()[-1] if alvo else ""
    achados = [j["id"] for j in jogadores if sob and sob in cheio(j["name"]).split()]
    if len(achados) == 1:
        return achados[0]
    bons = [(SequenceMatcher(None, cheio(j["name"]), alvo).ratio(), j["id"]) for j in jogadores]
    bons.sort(reverse=True)
    return bons[0][1] if bons and bons[0][0] >= 0.85 else None


def _num_spec(spec, nome):
    m = re.search(nome + r"=(-?[\d.]+)(?:\||$)", spec or "")
    return float(m.group(1)) if m else None


def _mercados_time(tip, lado_casa):
    """Tip que NÃO é prop (08/12, pedido do dono: "qualquer mercado") -> [(id do mercado Sportradar, specifier exigido,
    resultado)]. lado_casa: o time da tip é o 1º time da Ivibet (True), o 2º (False) ou não tem time (None).
    Ids: futebol jogo todo / 1º tempo; basquete e hóquei contam a prorrogação (como a conferência)."""
    t, per, esp = tip.get("tipo"), tip.get("periodo") or "ft", tip.get("esporte")
    if tip.get("quarto"):
        return []
    um = per == "1t"
    lado = {"over": "12", "under": "13"}.get(tip.get("lado"))
    linha = tip.get("linha")
    casa_fora = lambda a, b: a if lado_casa else b
    precisa_time = t in ("vencedor", "dnb", "handicap", "time_total") or (t == "chance_dupla" and tip.get("com_empate")) \
        or (t in ("escanteios_1x2", "cartoes_1x2") and not tip.get("empate"))
    if precisa_time and lado_casa is None:
        return []
    if t == "vencedor":
        if esp == "soccer" or tip.get("tres_vias"):  # (hóquei "Resultado final (1X2)" do Peixe = 3 vias, tempo normal)
            return [(60 if um else 1, None, casa_fora("1", "3"))]
        if um:
            return []
        return [({"basketball": 219, "hockey": 406}.get(esp), None, casa_fora("4", "5"))]
    if t == "empate" and (esp == "soccer" or tip.get("tres_vias")):
        return [(60 if um else 1, None, "2")]
    if t == "dnb":
        return [(64 if um else 11, None, casa_fora("4", "5"))]
    if t == "chance_dupla":
        res = casa_fora("9", "11") if tip.get("com_empate") else "10"
        return [(63 if um else 10, None, res)]
    if t == "ambas" and tip.get("sim") is not None and esp == "soccer":
        return [(75 if um else 29, None, "74" if tip["sim"] else "76")]
    if t == "total" and lado and linha is not None:
        mid = (68 if um else 18) if esp == "soccer" or um else {"basketball": 225, "hockey": 412}.get(esp)
        return [(mid, ("total", linha), lado)]
    if t == "time_total" and lado and linha is not None:
        if um:
            mid = casa_fora(69, 70)
        else:
            mid = {"soccer": casa_fora(19, 20), "basketball": casa_fora(227, 228), "hockey": casa_fora(414, 415)}.get(esp)
        return [(mid, ("total", linha), lado)]
    if t == "handicap" and tip.get("handicap") is not None:
        h = float(tip["handicap"])
        hcp_casa = h if lado_casa else -h  # a linha da Ivibet é sempre a do 1º time
        mid = 66 if um else {"soccer": 16, "basketball": 223, "hockey": 410}.get(esp)
        return [(mid, ("hcp", hcp_casa), casa_fora("1714", "1715"))]
    if esp != "soccer":
        return []
    if t == "escanteios" and lado and linha is not None:
        if tip.get("time"):
            return [] if um or lado_casa is None else [(casa_fora(167, 168), ("total", linha), lado)]
        return [(177 if um else 166, ("total", linha), lado)]
    if t == "handicap_escanteios" and tip.get("handicap") is not None and lado_casa is not None:
        h = float(tip["handicap"])
        return [(176 if um else 165, ("hcp", h if lado_casa else -h), casa_fora("1714", "1715"))]
    if t in ("escanteios_1x2", "cartoes_1x2"):
        mid = {"escanteios_1x2": (162, 173), "cartoes_1x2": (136, 149)}[t][um]
        return [(mid, None, "2" if tip.get("empate") else casa_fora("1", "3"))]
    if t == "cartoes" and lado and linha is not None and not tip.get("time") and not tip.get("amarelos"):
        return [(152 if um else 139, ("total", linha), lado)]
    return []


def _nome_mercado(m, e):
    """Nome do mercado como a Ivibet mostra na página do jogo (para achar com Ctrl+F; o endereço não leva ao mercado)."""
    try:
        nomes = {x["id"]: x["name"] for x in _get("/market-descriptions/get-all-markets/pt", {}, validade=6 * 3600)["items"]}
    except Exception:
        return None
    n = nomes.get(m.get("id"))
    if not n:
        return None
    a, b = e["_times"]
    n = n.replace("{$competitor1}", a).replace("{$competitor2}", b)
    for k, v in re.findall(r"(\w+)=([^|]+)", m.get("specifiers") or ""):
        n = re.sub(r"\{[+-]?" + k + r"\}", v, n)
    return re.sub(r"\s*\{[^}]*\}", "", n).strip() or None


def _procurar_time(tip, e, d):
    a, b = e["_times"]
    lado_casa = None
    if tip.get("time"):
        na, nb = _parecido(tip["time"], a), _parecido(tip["time"], b)
        if max(na, nb) < 0.75 or abs(na - nb) < 0.05:
            return None, "não sei de qual time é a tip"
        lado_casa = na > nb
    alvos = [x for x in _mercados_time(tip, lado_casa) if x[0]]
    if not alvos:
        return None, f"mercado {tip.get('tipo')} não mapeado"
    odd = None
    for m in (d["relations"].get("odds") or {}).get(str(e["id"])) or []:
        if m.get("status") != 1:
            continue
        for mid, spec, res in alvos:
            if m.get("vendorMarketId") != mid:
                continue
            if spec:
                v = _num_spec(m.get("specifiers"), spec[0])
                if v is None or abs(v - float(spec[1])) > 0.01:
                    continue
            for o in m["outcomes"]:
                if o.get("active") and o["vendorOutcomeId"] == res and o["odds"] > (odd or 0):
                    odd, achou = o["odds"], m
    return (odd, achou) if odd else (None, "Ivibet não tem essa linha")


def procurar(tip):
    """Odd da Ivibet para a tip -> (dict(odd, jogo, link), None) ou (None, motivo)."""
    if tip.get("tipo") in (None, "combo"):
        return None, "múltipla/sem tipo"
    if tip.get("tipo") != "jogador":
        e = _achar_jogo(tip)
        if not e:
            return None, "jogo não está na Ivibet"
        d = _get("/event/list", {"eventId_eq": e["id"], "main": 0, "relations": ["odds"], "lang": "pt"}, validade=60)
        odd, m = _procurar_time(tip, e, d)
        if not odd:
            return None, m
        return {"odd": odd, "jogo": " x ".join(e["_times"]), "link": _link(tip, e), "mercado": _nome_mercado(m, e), "inicio": e.get("time")}, None
    if tip.get("lado") not in ("over", "under") or tip.get("linha") is None:
        return None, "prop sem linha"
    stat, lado, linha = tip.get("stat"), tip["lado"], float(tip["linha"])
    if not any(stat in v for v in list(TOTAL.values()) + list(DEGRAU.values())):
        return None, f"mercado {stat} não mapeado"
    e = _achar_jogo(tip)
    if not e:
        return None, "jogo não está na Ivibet"
    d = _get("/event/list", {"eventId_eq": e["id"], "main": 0, "relations": ["odds", "players"], "lang": "pt"}, validade=60)
    pid = _jogador(d["relations"].get("players") or [], tip.get("jogador") or "")
    if not pid:
        return None, "jogador não está na Ivibet"
    odd = None
    for m in (d["relations"].get("odds") or {}).get(str(e["id"])) or []:
        if m.get("status") != 1:
            continue
        spec = m.get("specifiers") or ""
        if stat in TOTAL.get(m["id"], ()) and f"player={pid}|" in spec + "|":
            t = re.search(r"total=([\d.]+)", spec)
            if t and abs(float(t.group(1)) - linha) < 0.01:
                for o in m["outcomes"]:
                    if o.get("active") and o["vendorOutcomeId"] == ("12" if lado == "over" else "13") and o["odds"] > (odd or 0):
                        odd, achou = o["odds"], m
        elif m["id"] == 261 and stat == "G" and lado == "over" and abs(linha - 0.5) < 0.01:
            # 12/12 (Lucxs Props): "Marcador a qualquer altura" = gols Mais de 0,5 (uma odd por jogador)
            for o in m["outcomes"]:
                if o.get("active") and o.get("vendorOutcomeId") == f"sr:player:{pid}" and o["odds"] > (odd or 0):
                    odd, achou = o["odds"], m
        elif lado == "over" and stat in DEGRAU.get(m["id"], ()) and spec.endswith(f":{pid}"):
            for o in m["outcomes"]:
                n = o["vendorOutcomeId"].rsplit(":", 1)[-1]
                if o.get("active") and n.isdigit() and abs(int(n) - 0.5 - linha) < 0.01 and o["odds"] > (odd or 0):
                    odd, achou = o["odds"], m
    if not odd:
        return None, "Ivibet não tem essa linha"
    return {"odd": odd, "jogo": " x ".join(e["_times"]), "link": _link(tip, e), "mercado": _nome_mercado(achou, e), "inicio": e.get("time")}, None


def _link(tip, e):
    liga = e["_liga"]
    return SITE.format(esporte=ESPORTE[tip["esporte"]][1],
                       # o slug traduzido com acento ("campeoes") não abre: o site usa o padrão em inglês (08/12)
                       liga=f"{liga.get('id', e['leagueId'])}-{liga.get('defaultSlug') or liga.get('translationSlug') or 'liga'}",
                       id=e["id"], slug=e.get("defaultSlug") or e.get("translationSlug") or "")


def _ler_avisadas():
    try:
        return json.loads(_AVISADAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _fila_bet25(chave, t):
    """24/12 (dono: "coloquei saldo na bet25 ... começar a pegar as apostas de lá automático"): manda a tip do Chasing
    que já é da Bet25 Margem Zero para o robô (/opt/robo/chasing_ponte.py), com o link, a fair e a stake da tip."""
    try:
        m = re.search(r"https://bet25\.com/\S+", t.get("texto") or "")
        if not m:
            _log(f"Bet25 {chave}: tip sem link da Bet25")
            return
        with _trava:
            av = _ler_avisadas()
            if "bet25|" + chave in av:
                return
            av["bet25|" + chave] = {"odd": t.get("odd"), "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "assin": "bet25|" + m.group(0)}
            _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")
        c = _calc(t)
        pasta = Path(__file__).with_name("fila_chasing")
        pasta.mkdir(exist_ok=True)
        pedido = {"casa": "bet25", "chave": chave, "tip": t, "link": m.group(0).rstrip(".,)"), "u": t.get("unidades"),
                  "fair": c["f"] if c else None, "k": c.get("k") if c else None, "odd_tip": t.get("odd"),
                  "odd_min": (c["f"] if c else t.get("odd")), "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        nome = pasta / f"{int(datetime.now().timestamp() * 1000)}.json"
        nome.with_suffix(".tmp").write_text(json.dumps(pedido, ensure_ascii=False, default=str), encoding="utf-8")
        nome.with_suffix(".tmp").rename(nome)
        _log(f"Bet25 {chave}: mandei para o robô")
    except Exception as ex:
        _log(f"Bet25 {chave}: fila do robô falhou ({ex})")


def bet25_ja(tipster, msg_id):
    """24/12 (dono: "pode reduzir esses 12 segundos"): tip do Chasing na Bet25 vai para o robô NA HORA, sem esperar a
    2ª leitura (o aviso usa o texto do post: jogo, 👌 mercado, @odd, link). O checar() de depois não repete (avisadas)."""
    return   # 27/12: dono parou de usar a Bet25 (sem aviso "pegue na mão")
    if tipster not in CHASING_ROBO:
        return
    try:
        import resultados
        base = str(msg_id).split("#")[0]
        for chave, t in resultados._ler()["tips"].items():
            if (chave == f"{tipster}:{base}" or chave.startswith(f"{tipster}:{base}#")) and "bet25" in str(t.get("casa") or "").lower():
                _fila_bet25(chave, t)
    except Exception as ex:
        _log(f"Bet25 {tipster} {msg_id}: {ex}")


def checar(tipster, msg_id):
    """Chamado depois de registrar a tip: avisa uma vez por tip se a Ivibet tem a mesma aposta."""
    try:
        import resultados
        base = str(msg_id).split("#")[0]
        tips = {k: t for k, t in resultados._ler()["tips"].items()
                if k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#")}
    except Exception as ex:
        _log(f"Ivibet {tipster} {msg_id}: {ex}")
        return
    for chave, t in tips.items():
        if t.get("divergente"):  # 09/12: 2ª leitura discordou -> leitura em dúvida, sem aviso
            continue
        # 27/12 (dono: "pode tirar a bet25 dos nossos avisos, parei de usar ela"): tip do Chasing na Bet25 não vai mais para o
        # robô ("pegue na mão"); segue o caminho normal (Ivibet / outras casas que pagam igual ou mais)
        if "ivi" in str(t.get("casa") or "").lower():  # 14/12 (dono: "ivibetwins é a mesma casa que ivibet"): tip já na Ivibet
            continue
        with _trava:
            if chave in _ler_avisadas():
                continue
        try:
            achado, motivo = procurar(t)
        except Exception as ex:
            _log(f"Ivibet {chave}: erro {type(ex).__name__}: {ex}")
            continue
        if not achado:
            _log(f"Ivibet {chave}: {motivo}")
            continue
        # só vale se pagar igual ou mais que a tip; 09/12 (dono): com a calculadora do Lucxs no post, odd menor mas ainda
        # acima da fair também vale (a stake sai da calculadora nessa odd, igual à Cloudbet)
        # 14/12 (dono: "como voce pode dizer que ainda tem valor se voce nem sabe qual é a odd justa?"): odd menor SÓ com a
        # fair da calculadora no post (sem calculadora, unidades() devolvia a stake da tip e passava qualquer odd menor)
        menor = achado["odd"] < (t.get("odd") or 0) - 1e-9
        if not t.get("odd") or (menor and not (_calc(t) and (unidades(t, achado["odd"]) or 0) > 0)):
            _log(f"Ivibet {chave}: tem, mas paga menos (@{achado['odd']} x tip @{t.get('odd')})")
            continue
        if achado["odd"] > t["odd"] * DIF_MAX:  # 09/12: @12 x tip @4,66 era outro mercado (leitura errada da tip)
            _log(f"Ivibet {chave}: diferença grande demais (@{achado['odd']} x tip @{t['odd']}): mercado deve ser outro, não aviso")
            continue
        _avisar(chave, t, achado)


def _calc(t):
    try:
        import cupula
        return cupula._calculadora(t.get("texto") or "")
    except Exception:
        return None


def unidades(t, odd):
    """Stake nessa odd: com a calculadora do Lucxs no post (lucxstips.com.br/stake#f=..&k=..), a conta dela nessa odd
    (0 = abaixo da fair); sem calculadora, a stake da tip."""
    c = _calc(t)
    if c and odd:
        import cupula
        return cupula.kelly(c["f"], odd, c["k"], c.get("p"))
    return t.get("unidades")


def _fmt_u(u):
    return f"{float(u):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _stake(t, odd=None):
    """09/12 (dono): quanto apostar = a stake da tip original no grupo (em u); com a calculadora do Lucxs no post, a
    stake dela na odd da Ivibet (igual à Cloudbet)."""
    u = unidades(t, odd)
    if not u:
        return ""
    import cupula  # 16/12 (dono): o valor em reais da unidade dele junto ("Vale 0,67u (R$ 33,50)")
    rs = f"{float(u) * cupula.UNIDADE_BRL:.2f}".replace(".", ",")
    return f"💰 Apostar <b>{_fmt_u(u)}u</b> (R$ {rs})" + (" — calculadora do Lucxs nessa odd" if _calc(t) else "") + "\n"


CHASING_ROBO = {"Chimpa Chasing", "Cobaias do Chimpa"}   # 24/12: tipsters cujo aviso da Ivibet vira aposta do robô; 28/12 (dono): + Cobaias do Chimpa


def _avisar(chave, t, a):
    """08/12 (dono): RESPONDE a tip no grupo, no mesmo tópico, como a "📈 Odd maior na Cloudbet" (pela conta que lê a
    Cúpula). Sem conexão com o grupo: vai para o privado (AUTOMAÇÃO)."""
    import html
    odd_tip = t.get("odd")
    try:
        import resultados
        aposta = resultados.descricao(t)
    except Exception:
        aposta = f"{t.get('jogador') or ''} {NOME.get(t.get('stat'), t.get('stat'))} {t.get('lado')} {t.get('linha')}"
    maior = odd_tip and a["odd"] > odd_tip + 1e-9
    ganho = f" (+{(a['odd'] / odd_tip - 1) * 100:.1f}%)" if maior else ""
    menor = odd_tip and a["odd"] < odd_tip - 1e-9
    if menor:
        ganho = f" ({(a['odd'] / odd_tip - 1) * 100:.1f}%" + (f", ainda acima da fair @{_calc(t)['f']:g})" if _calc(t) else ")")
    titulo = "📈 <b>Odd maior na Ivibet</b>" if maior else \
        "🟡 <b>Mesma linha na Ivibet</b> (odd menor, ainda com valor)" if menor else "🟰 <b>Mesma odd na Ivibet</b>"
    texto = (f"{titulo}\n"
             f"<b>{html.escape(aposta)}</b>\n"
             f"Ivibet <b>@{a['odd']:g}</b> · tip @{odd_tip:g}{ganho}\n"
             + _stake(t, a["odd"])
             + (f"📋 Na Ivibet: <b>{html.escape(a['mercado'])}</b>\n" if a.get("mercado") else "")
             + f"🔗 <a href=\"{html.escape(a['link'])}\">{html.escape(a['jogo'])}</a>")
    # 14/12 (dono: "repetiu a mesma bet quase peguei 2 vezes"): a mesma aposta da Ivibet (mesmo jogo + mesma linha) vinda de
    # OUTRA tip/tipster não ganha um 2º aviso de "pode pegar": sai só "já avisada, não pegue de novo"
    assin = f"{a.get('link')}|{aposta}".lower()
    with _trava:
        av = _ler_avisadas()
        if chave in av:
            return
        ja = next((k for k, v in av.items() if v.get("assin") == assin), None)
        av[chave] = {"odd": a["odd"], "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "assin": assin}
        for k in [k for k, v in av.items() if v["quando"] < (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()]:
            av.pop(k)
        _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")
    if not ja and str(chave).split(":")[0] in CHASING_ROBO:
        # 24/12 (dono: "começa a puxar os chasing de lá também e pegar para mim"): o robô de apostas (/opt/robo,
        # chasing_ponte.py) pega na Ivibet; ele confere a odd de novo no bilhete (mínimo = fair da calculadora ou a odd da tip)
        try:
            c = _calc(t)
            pasta = Path(__file__).with_name("fila_chasing")
            pasta.mkdir(exist_ok=True)
            pedido = {"chave": chave, "tip": t, "achado": a, "u": unidades(t, a["odd"]), "fair": c["f"] if c else None,
                      "k": c.get("k") if c else None, "p": c.get("p") if c else None,
                      "odd_min": (c["f"] if c else t.get("odd")), "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            nome = pasta / f"{int(datetime.now().timestamp() * 1000)}.json"
            nome.with_suffix(".tmp").write_text(json.dumps(pedido, ensure_ascii=False, default=str), encoding="utf-8")
            nome.with_suffix(".tmp").rename(nome)
        except Exception as ex:
            _log(f"Ivibet {chave}: fila do robô falhou ({ex})")
    if ja:
        texto = (f"🔁 <b>Essa aposta da Ivibet já foi avisada</b> (tip do {html.escape(ja.rsplit(':', 1)[0])}): "
                 f"<b>não pegue de novo</b>\n<b>{html.escape(aposta)}</b> · Ivibet @{a['odd']:g}")
    try:
        import cupula
        msg = int(str(t.get("msg_id") or chave.split(":")[-1]).split("#")[0])
        resp = __import__("cartao").publicar(chave, msg, "ivibet", texto)  # 09/12: cartão único da tip
        if resp:
            _log(f"Ivibet {chave}: respondido no grupo @{a['odd']} (msg {resp})")
            with _trava:  # para a vigia editar o aviso se a odd cair
                av = _ler_avisadas()
                if chave in av and not ja:  # o "já avisada" não precisa da vigia de odd
                    av[chave].update(msg=resp, texto=texto, tip=t, inicio=a.get("inicio"), mercado=a.get("mercado"))
                    _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")
            return
        import privado
        privado.enviar("(não consegui responder no grupo)\n" + texto)
        _log(f"Ivibet {chave}: avisado no privado @{a['odd']}")
    except Exception as ex:
        _log(f"Ivibet {chave}: aviso falhou ({ex})")


# ---------------------------------------------------------------------------------------------------------------------
# 09/12 (dono): "edita o aviso quando a odd cair". A cada 5 min, até o jogo começar, relê a odd da Ivibet de cada aviso
# (grupo da Cúpula e Track do dono). Ficou ABAIXO da odd da tip (ou a linha sumiu) -> o aviso ganha um ⚠️ no topo;
# voltou a pagar igual/mais -> o ⚠️ sai. Só edita quando a situação muda (ou a odd mostrada no ⚠️ muda).
VIGIA_SEG = 300


def _cabeca(odd_agora, odd_tip, tip=None, odd_aviso=None):
    if odd_agora is None:
        return "⚠️ <b>A Ivibet tirou essa linha</b> (o aviso abaixo não vale mais)\n\n"
    if tip and _calc(tip):  # com a calculadora: vale enquanto estiver acima da fair; a stake muda com a odd
        u = unidades(tip, odd_agora) or 0
        if u <= 0:
            return (f"⚠️ <b>ODD CAIU: Ivibet agora @{odd_agora:g}</b> (abaixo da fair @{_calc(tip)['f']:g}, "
                    "não compensa mais)\n\n")
        if odd_aviso and abs(odd_agora - odd_aviso) > 1e-9:
            return f"ℹ️ <b>Ivibet agora @{odd_agora:g}</b> → apostar <b>{_fmt_u(u)}u</b>\n\n"
        return ""
    if odd_agora < odd_tip - 1e-9:
        return f"⚠️ <b>ODD CAIU: Ivibet agora @{odd_agora:g}</b> (menor que @{odd_tip:g}, não compensa mais)\n\n"
    return ""


def _conferir_um(a, editar):
    """a = entrada das avisadas (com texto e tip). Devolve as mudanças para gravar ou None."""
    tip = a.get("tip") or {}
    odd_tip = tip.get("odd")
    if not odd_tip or not a.get("texto"):
        return None
    if a.get("inicio"):
        ini = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00"))
        if not ini.tzinfo:
            ini = ini.replace(tzinfo=timezone.utc)
        if ini <= datetime.now(timezone.utc):
            return {"vigia_fim": True}
    try:
        achado, _ = procurar(tip)
    except Exception as ex:
        _log(f"Ivibet vigia: erro {type(ex).__name__}")
        return None
    agora = achado["odd"] if achado else None
    cab = _cabeca(agora, odd_tip, tip, a.get("odd"))
    if cab == a.get("cabeca", ""):
        return None
    if not editar(cab + a["texto"]):
        return None
    return {"cabeca": cab, "odd_agora": agora}


def _vigiar_uma_vez():
    import ivibet_peixe as P
    import track as T

    def no_grupo(k):  # 09/12: edita só a parte da Ivibet do cartão da tip
        return lambda txt: __import__("cartao").editar(k, "ivibet", txt)

    def no_track(msg, botao, a=None):
        def f(txt):
            try:
                T._api("editMessageText", chat_id=int(P.DONO), message_id=msg, text=txt, parse_mode="HTML",
                       link_preview_options={"is_disabled": True}, **P._teclado(botao))
            except Exception as ex:
                _log(f"Ivibet vigia: não editei o aviso {msg} ({type(ex).__name__})")
                return False
            if (a or {}).get("aviso_grupo"):  # 14/12: a cópia no grupo "Avisos de odd" também
                try:
                    import html as _h
                    T._api("editMessageText", chat_id=__import__("cartao").AVISOS, message_id=a["aviso_grupo"],
                           text=f"📣 <b>{_h.escape(str(a.get('canal') or 'Peixe').upper())}</b>\n━━━━━━━━━━━━\n"
                                + txt.replace("👍 aqui = planilhar no Track", "👍 = planilhar no Track"),
                           parse_mode="HTML", link_preview_options={"is_disabled": True}, **P._teclado(botao))
                except Exception as ex:
                    _log(f"Ivibet vigia: não editei a cópia {a['aviso_grupo']} ({type(ex).__name__})")
            return True
        return f

    for arq, trava, msg_de, editor in ((_AVISADAS, _trava, "msg", lambda k, a: no_grupo(k)),
                                       (P._AVISADAS, P._trava, "aviso", lambda k, a: no_track(a["aviso"], a.get("botao"), a))):
        with trava:
            try:
                av = json.loads(arq.read_text(encoding="utf-8"))
            except Exception:
                continue
        for k, a in av.items():
            if not a.get(msg_de) or a.get("vigia_fim") or not a.get("texto"):
                continue
            mud = _conferir_um(a, editor(k, a))
            if not mud:
                continue
            if "cabeca" in mud:
                _log(f"Ivibet vigia {k}: aviso editado (Ivibet agora @{mud['odd_agora']})")
            if arq == P._AVISADAS and not a.get("curtida") and not any(  # 11/12: aviso do Track fixado só enquanto vale
                    b.get("peixe_ivibet") == k and not b.get("excluida") for b in T._ler()["apostas"].values()):
                if mud.get("vigia_fim"):
                    P.fixar(a["aviso"], False)
                    P.apagar(a["aviso"])  # jogo começou e não planilhou: sai do chat
                elif "cabeca" in mud:
                    P.fixar(a["aviso"], not mud["cabeca"].startswith("⚠️"))
            with trava:
                try:
                    atual = json.loads(arq.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if k in atual:
                    atual[k].update(mud)
                    arq.write_text(json.dumps(atual, ensure_ascii=False), encoding="utf-8")


_vigia_ligada = []


def ligar_vigia():
    if _vigia_ligada:
        return
    _vigia_ligada.append(True)

    def laco():
        import time
        while True:
            time.sleep(VIGIA_SEG)
            try:
                _vigiar_uma_vez()
            except Exception as ex:
                _log(f"Ivibet vigia: erro {type(ex).__name__}: {ex}")
    threading.Thread(target=laco, name="ivibet-vigia", daemon=True).start()
