"""Aposta automática pelo AutoTracker na Golazo (16/12/2026, pedido do dono: "linke o AUTOTRACKER ao nosso bot da golazo,
lá chega muita aposta boa e com valor, desse jeito podemos apostar sozinho por conta da API lá também").

Roda no laço do OddsCup (serviço cupula-oddscup, que já puxa o feed do AutoTracker a cada ~15 s). A cada ~60 s:
  1. pega as oportunidades da casa golazo44 no feed;
  2. filtro de confiança: >= 2 sharps de verdade (fora mercado de previsão), odd não caindo, confiança >= 1, não suspeita,
     oferta vista há <= 6 h, EV do feed <= 10% (acima disso quase sempre é linha errada), jogo começa em >= 3 min;
     prop de jogador só nas últimas 2 h antes do jogo (18/12);
  3. só mercados que o Track sabe liquidar sozinho: total, handicap e props de jogador de basquete/hóquei;
  4. confere a odd AGORA no livro da Golazo e refaz a conta na odd que ela PAGA (já sem a comissão de 1%):
     EV líquido >= 2%; stake = 1/4 Kelly x 100 em u (1u = R$50), arredondado a 0,05u;
  5. uma aposta por mercado em cada jogo (não empilha Under 135 + Under 135,5 + Under 136); nem repete o que o Chimpa já pegou.

Modos (aposta_auto_at_estado.json; comandos no privado do AUTOMAÇÃO, tratados em aposta_auto.comando):
  "autotracker teste" -> SIMULAÇÃO (padrão): avisa "apostaria ..." no privado, não aposta
  "autotracker on"    -> REAL
  "autotracker off"   -> desligado
Só o dono liga o real (o Claude nunca muda o modo sozinho). Aposta feita -> Track do dono, aba 🤖 Robô, com a leitura
montada do próprio feed (liquida sozinha, sem gastar IA).
"""
import json
import logging
import math
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aposta_auto as A

log = logging.getLogger("cupula")
PASTA = Path(__file__).resolve().parent
ESTADO = PASTA / "aposta_auto_at_estado.json"
REGISTRO = PASTA / "aposta_auto_at.json"
CASA_FEED = "golazo44"
CASAS_FEED = {"golazo44": "Golazo", "4casters": "Golazo", "cloudbet": "Cloudbet"}  # 29/12 (dono: "desliga a automação de props do peixe na cloudbet e liga pra automatizar pra apostas normais vindas do autotracker, sem props"): Cloudbet de volta, só linhas de jogo, modo próprio (cloudbet on/off), independente do "autotracker on/off" da Golazo  # 26/12 (dono: "vamos pegar só tips do águas, nao do autotracker"): Cloudbet fora do AutoTracker de novo; o "cloudbet on/off" agora vale só para o Águas  # 25/12 (dono: "vamos começar a automatizar a cloudbet agora ... puxar as apostas de lá [AutoTracker]"): volta, com modo PRÓPRIO (cb_modo, padrão simulação)  # 22/12 (dono, filtros do OddsHub do amigo): 4casters = o mesmo livro da Golazo  # 17/12 (dono): Cloudbet desligada ("cloudbet": "Cloudbet")  # 16/12 (dono): Cloudbet também, no mesmo filtro
ODD_MIN = 1.60  # 16/12 (dono): só odd acima de 1.60 (ontem pegou Kris Murray @1.26)
EV_MIN = 0.02        # EV na odd líquida (depois da comissão)
# 19/12 (dono: "foi mais um dia ruim", aprovou): handicap/total de JOGO pede 4% (CLV pela Pinnacle ~0% desde o começo,
# -1,1% em 18/12); props seguem com 2% (CLV +7% em 18/12). A sombra continua medindo as de 2-4% que ficam de fora.
EV_MIN_LINHA = 0.04
# 22/12 (dono: "copia tudo [os filtros do amigo no OddsHub], menos a odd: mínimo 1.60"): EV 3,5% em props e linhas,
# 5% em liga universitária, EV até 15%, odd até 5.00, Pinnacle MAX >= ~€75, props até 72 h antes, sem filtro de nº de
# sharps/tendência/idade, ¼ Kelly em degraus de 0,25u (arredonda p/ cima a 0,05u do degrau), 0,25u a 2u, para com saldo < US$10,
# veto da FanDuel nas props (FanDuel diz que não tem valor = não pega).
EV_MIN = 0.035
EV_MIN_LINHA = 0.02  # 26/12 (dono: "baixa pra 2%"): linhas de jogo (não props) a partir de 2% na odd líquida
EV_MIN_NCAA = 0.05
ODD_MAX = 5.00
U_MAX = 2.0
SALDO_MIN_USD = 10.0
RE_NCAA = re.compile(r"ncaa|college|universit|collegiate", re.I)
# 22/12 (arquivo do amigo): exposição e travas de preço
U_MAX_JOGO, U_MAX_JOGO_NCAA = 4.0, 1.0


def eh_prop(y):
    """24/12 (dono: props de jogador são individuais, como na NBA): registro de prop não entra no teto por jogo.
    Prop = "Jogador – Stat ..." (Cúpula) / "Jogador — Stat: ..." (AutoTracker) ou chave "prop"."""
    if (y.get("chave") or [None])[0] == "prop":
        return True
    return bool(re.search(r"\s[–—]\s", f"{y.get('tip') or ''} {y.get('mercado') or ''}"))
ODD_ACIMA_FEED = {"prop": 0.02, "outro": 0.005}   # odd da casa acima da do feed além disso = linha quebrada/velha: não pega


def _ev_min(i):
    if RE_NCAA.search(f"{i.get('liga') or ''} {i.get('liga_nome') or ''}"):
        return EV_MIN_NCAA
    return EV_MIN if (i.get("chave") or [None])[0] == "prop" else EV_MIN_LINHA


def _veto_fanduel(i, odd_liq):
    """Todos os mercados (arquivo do amigo): a FanDuel tem a linha e, pela justa dela, não há valor -> não pega."""
    for s_ in i.get("sharps") or []:
        j = (s_.get("justas") or {}).get(i.get("lado"))
        if s_.get("nome") == "fanduel" and not s_.get("alt") and j and odd_liq / float(j) - 1 <= 0:
            return f"FanDuel veta (justa dela {float(j):.3f})"
    return None
EV_MAX_FEED = 0.15
SHARPS_MIN = 1
CONF_MIN = 0
FRESCOR_H = 10 ** 6
PINNA_LIMITE_MIN = 250  # 29/12 (dono: "jamais pegue apostas do autotracker... liquidez na Pinnacle"; depois "250 dólares ou mais já está legal") — era 80 (22/12)  # 16/12 (dono): MAX da Pinnacle em vermelho (ex.: $300) = pouca liquidez -> NUNCA pegar
ANTES_MIN = 3        # jogo a menos de 3 min: não aposta (17/12, dono: era 10)
GZ_SEM_PROPS = True   # 24/12 (dono): na Golazo só EV+ de linhas (handicap, ML, total, escanteio...); props nunca
PROP_ANTES_H = 2   # 23/12 (dono: "pegar PROPS NBA na golazo só a partir de 2h antes... quero que seja assim!"); 22/12 tinha ido a 72   # 18/12 (dono): prop de jogador só nas últimas 2 h antes do jogo (era 4; mais cedo o valor some: CLV -7% com 12h+)
KELLY_FRACAO = 0.25
U_MIN = 0.25  # 22/12 (era 0.1)          # menos que isso não vale a ordem
USD_MIN = 5.0  # 22/12 (amigo): ordem mínima US$ 5 (era 1)
INTERVALO = 3  # 18/12 (dono: "não pode demorar... NUNCA"): era 60 s; agora laço próprio (iniciar) a cada 3 s
ESPORTE = {"basquete": "basketball", "hoquei": "hockey", "fut_americano": "football", "futebol": "soccer",
           "tenis": "tennis", "volei": "volleyball", "handebol": "handball", "beisebol": "baseball",
           "esports": "esports"}  # 16/12: todos os esportes (tênis de mesa/dardos: o Track não confere)
PROP_ESPORTES = {"basquete", "hoquei", "fut_americano"}   # 24/12: + NFL (dono liberou as da Golazo)
STAT_FEED = {"pontos": "PTS", "rebotes": "REB", "assistencias": "AST", "tocos": "BLK", "roubos": "STL", "roubadas": "STL",
             "cestas_3": "3PM", "triplos": "3PM", "tres": "3PM", "pra": "PRA", "pts_reb_ast": "PRA", "pts_reb": "PR",
             "pts_ast": "PA", "reb_ast": "RA", "pontos_rebotes": "PR", "pontos_assistencias": "PA",
             "rebotes_assistencias": "RA", "pontos_rebotes_assistencias": "PRA", "chutes_gol": "SOG", "gols": "G",
             "defesas": "SV",
             # 24/12: NFL (nomes do AutoTracker -> GZ_STAT; o Track confere ANY_TD/PASS_TD/jardas/recepções pelo box score)
             "td_qualquer": "ANY_TD", "td_passe": "PASS_TD", "jardas_passe": "PASS_YDS", "jardas_corrida": "RUSH_YDS",
             "jardas_recepcao": "REC_YDS", "recepcoes": "REC"}
_trava = threading.Lock()
_ultima = {"t": 0.0}


# ---------------------------------------------------------------- estado / registro
def modo():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8")).get("modo", "simulacao")
    except Exception:
        return "simulacao"


CB_ESTADO = PASTA / "aposta_auto_at_cb_estado.json"


def cb_modo():
    """25/12: AutoTracker -> Cloudbet tem o modo dele (simulação até o dono mandar "cloudbet on"); "real" só se o geral também for."""
    try:
        m = json.loads(CB_ESTADO.read_text(encoding="utf-8")).get("modo", "simulacao")
    except Exception:
        m = "simulacao"
    return m if m in ("real", "simulacao", "desligado") else "simulacao"   # 29/12: não depende mais do modo da Golazo


def _modo_casa(casa):
    return cb_modo() if casa == "Cloudbet" else modo()


def cb_mudar_modo(novo):
    CB_ESTADO.write_text(json.dumps({"modo": novo, "desde": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
    log.info(f"Aposta auto AutoTracker -> Cloudbet: modo -> {novo}")


def mudar_modo(novo):
    ESTADO.write_text(json.dumps({"modo": novo, "desde": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
    log.info(f"Aposta auto AutoTracker: modo -> {novo}")


def registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _anotar(chave, **dados):
    with _trava:
        r = registro()
        r.setdefault(chave, {}).update(dados)
        tmp = REGISTRO.with_suffix(".tmp")
        tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(REGISTRO)


# ---------------------------------------------------------------- contas
def _liq(casa, odd):
    """Odd que paga de verdade: Golazo tira a comissão; Cloudbet paga a odd cheia."""
    return liquida(odd) if casa == "Golazo" else float(odd)


def liquida(odd):
    return A._odd_liquida("Golazo", odd)


def bruta_para(liq):
    """Odd da Golazo (antes da comissão) que paga 'liq' de verdade."""
    return 1 + (liq - 1) * (1 + A.GZ_COMISSAO) / (1 - A.GZ_COMISSAO)


def unidades(odd_liq, justa):
    p = 1 / justa
    f = (odd_liq * p - 1) / (odd_liq - 1)
    x = max(0.0, f * KELLY_FRACAO * 100)
    return min(U_MAX, math.floor((x + 0.05) / 0.25 + 1e-9) * 0.25)   # 22/12: degraus de 0,25u, sobe se faltar <= 0,05u


# ---------------------------------------------------------------- feed -> seleção
def _boa(i):
    """Motivo para NÃO apostar (None = passa no filtro de confiança)."""
    try:
        ini = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00"))
    except Exception:
        return "sem horário"
    if (ini - datetime.now(timezone.utc)).total_seconds() < ANTES_MIN * 60:
        return "jogo começa já"
    # 24/12 (dono: "não quero que você pegue props de jogadores na golazo mais... props só do nosso modelo e do Vitor"):
    # 24/12 tarde (dono: "pode liberar pra props de FUTEBOL AMERICANO ... esses da golazo")
    # 26/12 (dono: "pode pegar as props de NHL e NFL que tiver na golazo. Só não quero que pegue de nba")
    if GZ_SEM_PROPS and (i.get("chave") or [None])[0] == "prop" and i.get("esporte") not in ("fut_americano", "hoquei"):
        return "props de NBA na Golazo desligadas (dono: NBA só pelo Modelo NBA e pelo Victor; NHL e NFL valem)"
    if (i.get("chave") or [None])[0] == "prop" and (ini - datetime.now(timezone.utc)).total_seconds() > PROP_ANTES_H * 3600:
        return f"prop: só a partir de {PROP_ANTES_H} h antes do jogo"
    if not i.get("odd") or not i.get("justa") or i.get("ev") is None:
        return "sem odd/justa"
    if i["ev"] > EV_MAX_FEED:
        return "EV alto demais (linha suspeita)"
    import autotracker as AT
    bons = [s for s in i.get("sharps") or [] if not AT._previsao(s.get("nome"))
            and (s.get("odd") or s.get("justa") or s.get("odds"))]
    if len(bons) < SHARPS_MIN:
        return f"só {len(bons)} sharp"
    if i.get("confianca") is not None and i["confianca"] < CONF_MIN:
        return "confiança 0"
    if i.get("suspeito"):
        return "suspeita"
    lim = AT.limite_pinnacle(i)
    if not any(AT._e_pinnacle(s.get("nome")) for s in i.get("sharps") or []):
        return "sem a Pinnacle na referência"   # 29/12 (dono: "sim, bloqueia também as sem Pinnacle")
    if lim is None:
        return "liquidez da Pinnacle desconhecida"
    if lim < PINNA_LIMITE_MIN:
        return f"Pinnacle MAX ${lim:g} (pouca liquidez)"
    visto = i.get("t_soft") or i.get("desde")
    try:
        if visto and (time.time() - float(visto)) / 3600 > FRESCOR_H:
            return "oferta velha"
    except (TypeError, ValueError):
        pass
    return None


def _justa(i):
    try:
        return float(i.get("justa_esp") or i["justa"])
    except (TypeError, ValueError):
        return float(i["justa"])


# ---------------------------------------------------------------- CLV (opção C, 16/12)
FECH_MIN = 10  # nos últimos 10 min antes do jogo: grava a justa de fechamento (a última vista fica)


def _fechamento(itens):
    """Justa de FECHAMENTO de cada aposta feita: a das casas afiadas no feed do AutoTracker (mesmo mercado e lado, em
    qualquer casa; ou o lado de lá), senão o meio dos dois lados no livro da Golazo. CLV = odd que paga / justa final - 1
    (positivo = pegamos melhor que o mercado fechou = aposta boa de verdade, ganhe ou perca)."""
    agora = datetime.now(timezone.utc)
    pend = []
    for k, x in registro().items():
        if x.get("status") not in ("apostada", "simulada") or x.get("clv_fonte") == "Pinnacle":
            continue
        try:
            ini = datetime.fromisoformat(str(x.get("inicio")).replace("Z", "+00:00"))
        except Exception:
            continue
        if timedelta(0) < ini - agora <= timedelta(minutes=FECH_MIN):
            pend.append((k, x))
    if not pend:
        return
    por_grupo, por_texto = {}, {}
    for i in itens:
        if i.get("justa"):
            por_grupo.setdefault(i.get("grupo"), float(i["justa"]))
            por_texto.setdefault((i.get("jogo"), i.get("mercado")), float(i["justa"]))
    for k, x in pend:
        j, fonte = None, None
        try:  # 17/12 (dono): a régua é a PINNACLE (o feed do AutoTracker só mostra o que ainda tem valor: CLV inflado)
            j = _fair_pinnacle(x)
            fonte = "Pinnacle" if j else None
        except Exception as ex:
            log.error(f"Aposta auto AutoTracker: Pinnacle no fechamento ({type(ex).__name__}: {ex})")
        g = x.get("grupo") or ""
        if j:
            pass
        elif g and g in por_grupo:
            j, fonte = por_grupo[g], "AutoTracker"
        elif (x.get("jogo"), x.get("mercado")) in por_texto:
            j, fonte = por_texto[(x.get("jogo"), x.get("mercado"))], "AutoTracker"
        elif g:
            lado = g.rsplit("|", 1)[-1]
            outro = {"over": "under", "under": "over", "home": "away", "away": "home"}.get(lado)
            jo = por_grupo.get(g.rsplit("|", 1)[0] + "|" + outro) if outro else None
            if jo and jo > 1:
                j, fonte = 1 / (1 - 1 / jo), "AutoTracker (lado de lá)"
        if j is None and k.startswith("gz|"):
            try:
                j, fonte = _justa_golazo(k), "Golazo (2 lados)"
            except Exception:
                j = None
        if not j:
            continue
        clv = round(float(x.get("odd_real") or _liq(x.get("casa") or "Golazo", x.get("odd_final") or x["odd_casa"])) / j - 1, 4)
        _anotar(k, justa_fech=round(j, 4), clv=clv, clv_fonte=fonte, clv_em=agora.isoformat(timespec="seconds"))


# ---------------------------------------------------------------- Pinnacle (17/12)
PINNA_ESP = {"basketball": "basketball", "basquete": "basketball", "hockey": "hockey", "hoquei": "hockey",
             "soccer": "soccer", "futebol": "soccer", "football": "football", "fut_americano": "football"}
PINNA_STAT = {"PTS": {"points"}, "REB": {"rebounds"}, "AST": {"assists"}, "PRA": {"pts rebs asts"},
              "3PM": {"3 point fg", "threes made"}, "STL": {"steals"}, "BLK": {"blocked shots", "blocks"},
              "PR": {"pts rebs", "points rebounds"}, "PA": {"pts asts", "points assists"},
              "RA": {"rebs asts", "rebounds assists"}, "G": {"goals"}, "SOG": {"shots on goal"}, "SV": {"saves"},
              "A": {"assists"}, "P": {"points"}}
_pinna_cache = {}


def _pinna(esporte):
    import golazo_ev as GE
    t, v = _pinna_cache.get(esporte, (0, None))
    if time.time() - t > 120:
        v = GE._pinnacle(esporte)
        _pinna_cache[esporte] = (time.time(), v)
    return v


def _fair_pinnacle(x):
    """Justa da Pinnacle (sem margem) para a aposta do registro: mesmo jogo, mercado, linha e lado; None se não achar."""
    import golazo_ev as GE
    import winnil as w
    lt = x.get("leitura") or {}
    esp = PINNA_ESP.get(str(lt.get("esporte") or ""))
    if not esp:
        return None
    jogos, props, mk = _pinna(esp)
    times = [t for t in re.split(r"\s+(?:x|v|vs|@)\s+", str(x.get("jogo") or ""), flags=re.I) if t]
    if len(times) != 2:
        return None
    ini = datetime.fromisoformat(str(x.get("inicio")).replace("Z", "+00:00"))
    m = None
    for c in jogos:
        if abs((GE._inicio(c["startTime"]) - ini).total_seconds()) > 5400:
            continue
        h, a = GE._casa_fora(c)
        nh, na = w.norm(h), w.norm(a)
        t1, t2 = w.norm(times[0]), w.norm(times[1])
        if (w._par(t1, nh) and w._par(t2, na)) or (w._par(t1, na) and w._par(t2, nh)):
            m = c
            break
    tipo, lado, linha = lt.get("tipo"), str(lt.get("lado") or "").lower(), lt.get("linha")

    def dois(ps, meu):
        out = [q for q in ps if q is not meu]
        if len(out) != 1:
            return None
        return GE._fair([w.decimal(meu["price"]), w.decimal(out[0]["price"])])[0]

    if tipo == "jogador":
        alvo = PINNA_STAT.get(lt.get("stat"))
        if not alvo:
            return None
        for p in props:
            if m and p.get("parentId") not in (None, m["id"]):
                continue
            if abs((GE._inicio(p["startTime"]) - ini).total_seconds()) > 5400:
                continue
            d = p["special"].get("description") or ""
            um = p.get("units") or ""
            nome = d[: len(d) - len(um)].strip() if um and d.endswith(um) else d
            nome = re.sub(r"\s+total\s*$", "", nome, flags=re.I)
            if w.norm(nome) != w.norm(lt.get("jogador") or "") or GE._stat(um or d[len(nome):]) not in alvo:
                continue
            pid = {q.get("id"): q.get("name") for q in p.get("participants") or []}
            for mm in mk.get(p["id"], []):
                ps = [q for q in mm.get("prices") or [] if q.get("points") is not None and abs(q["points"] - float(linha)) < 1e-9]
                meu = next((q for q in ps if str(pid.get(q.get("participantId"))).lower() == lado), None)
                if meu:
                    return dois(ps, meu)
        return None
    if not m:
        return None
    per = 1 if str(lt.get("periodo") or "ft").lower() in ("1t", "ht", "1h") else 0   # 22/12: só o período certo
    if str(lt.get("periodo") or "ft").lower() not in ("ft", "1t", "ht", "1h"):
        return None
    mercados = [mm for mm in mk.get(m["id"], []) if int(mm.get("period") or 0) == per]
    if tipo in ("total",):
        for mm in mercados:
            if mm.get("type") != "total":
                continue
            ps = [q for q in mm.get("prices") or [] if q.get("points") is not None and abs(q["points"] - float(linha)) < 1e-9]
            meu = next((q for q in ps if q.get("designation") == lado), None)
            if meu:
                return dois(ps, meu)
        return None
    h, a = GE._casa_fora(m)
    time_ = w.norm(lt.get("time") or "")
    desig = "home" if w._par(time_, w.norm(h)) else "away" if w._par(time_, w.norm(a)) else None
    if not desig:
        return None
    if tipo == "handicap":
        hc = float(lt.get("handicap") if lt.get("handicap") is not None else linha)
        for mm in mercados:
            if mm.get("type") != "spread":
                continue
            ps = {q.get("designation"): q for q in mm.get("prices") or []}
            if desig in ps and abs((ps[desig].get("points") or 99) - hc) < 1e-9:
                return dois(list(ps.values()), ps[desig])
        return None
    if tipo == "vencedor":
        for mm in mercados:
            if mm.get("type") == "moneyline":
                ps = {q.get("designation"): q for q in mm.get("prices") or []}
                if desig in ps:
                    fs = GE._fair([w.decimal(q["price"]) for q in ps.values()])
                    return dict(zip(ps.keys(), fs))[desig]
    return None


def _justa_golazo(k, so_lado=False):
    """Justa pelos 2 lados do livro da Golazo; so_lado=True: a melhor odd do NOSSO lado agora."""
    _, gid, typ, side, num = k.split("|")
    num = None if num == "None" else float(num)
    d = A._gz("GET", "/exchange/getSingleOrderbook", params={"gameID": gid})
    g = d.get("game") or {}
    j = next((y for y in [g] + list(d.get("propGames") or []) if y.get("id") == gid), None)
    if not j:
        return None
    if typ == "total":
        meu, outro = A._gz_ofertas(j.get(side), num), A._gz_ofertas(j.get("under" if side == "over" else "over"), num)
    elif typ == "spread":
        ha = {p.get("id"): p.get("homeAway") for p in g.get("participants") or []}.get(side)
        oh = "away" if ha == "home" else "home"
        meu, outro = A._gz_ofertas(g.get(f"{ha}Spreads"), num), A._gz_ofertas(g.get(f"{oh}Spreads"), -num if num is not None else None)
    elif typ == "moneyline":
        ha = {p.get("id"): p.get("homeAway") for p in g.get("participants") or []}.get(side)
        oh = "away" if ha == "home" else "home"
        meu, outro = A._gz_ofertas(g.get(f"{ha}Moneylines"), None), A._gz_ofertas(g.get(f"{oh}Moneylines"), None)
    else:
        return None
    melhor = lambda of: max([A._decimal(o["odds"]) for o in of if o.get("odds") is not None and (o.get("sumUntaken") or 0) > 0] or [0])
    a, b = melhor(meu), melhor(outro)
    if so_lado:
        return a if a > 1 else None
    if a <= 1 or b <= 1:
        return None
    return (1 / a + 1 / b) / (1 / a)


def resumo_clv():
    r = [x for x in registro().values() if x.get("status") in ("apostada", "simulada") and x.get("clv") is not None
         and x.get("clv_fonte") == "Pinnacle"]  # 17/12: só a régua da Pinnacle (as outras inflavam)
    if not r:
        return "📏 CLV: ainda nenhuma aposta medida no fechamento."
    import statistics as st
    c = [x["clv"] for x in r]
    pos = sum(v > 0 for v in c)
    return (f"📏 CLV pela Pinnacle ({len(c)} apostas/simulações medidas no fechamento): média <b>{st.mean(c) * 100:+.2f}%</b> · "
            f"{pos} melhores que o fechamento, {len(c) - pos} piores").replace(".", ",")


# ---------------------------------------------------------------- CLV das apostas do robô do PC (22/12)
ARQ_PC_CLV = Path("/opt/cupula/aposta_pc_clv.json")


def _pc_clv():
    try:
        return json.loads(ARQ_PC_CLV.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _fechamento_pc(itens):
    """22/12 (dono: "está marcando o CLV das entradas da Ivibet/Betou?"): apostas do robô do PC (tipster "AutoTracker EV+",
    no Track) -> justa da Pinnacle nos últimos 10 min antes do jogo. Só lê o Track; grava em aposta_pc_clv.json."""
    try:
        tr = json.loads(Path("/opt/cupula/cupula_track.json").read_text(encoding="utf-8")).get("apostas") or {}
    except Exception:
        return
    feito, agora, novos = _pc_clv(), datetime.now(timezone.utc), {}
    por_id = {i.get("id"): i for i in itens}
    for k, x in tr.items():
        tp = str(x.get("tipster") or "")   # 23/12: o Modelo NBA (pré-jogo) também tem o CLV medido
        if not (tp.startswith("AutoTracker EV+") or tp == "Modelo NBA") or k in feito or not x.get("leitura") or not x.get("odd"):
            continue
        try:
            ini = datetime.fromisoformat(str(x.get("inicio")).replace("Z", "+00:00"))
        except Exception:
            continue
        if ini.tzinfo is None:   # 25/12: o Track guarda alguns inícios sem fuso (horário de Brasília) -> parava o CLV de todas
            ini = ini.replace(tzinfo=timezone(timedelta(hours=-3)))
        falta = ini - agora
        if not timedelta(0) < falta <= timedelta(minutes=FECH_MIN):
            continue
        try:
            j = _fair_pinnacle({"jogo": x.get("jogo"), "inicio": x.get("inicio"), "leitura": x["leitura"]})
        except Exception:
            j = None
        fonte = "Pinnacle" if j else None
        if not j and x.get("ev_id") in por_id and por_id[x["ev_id"]].get("justa"):
            j, fonte = float(por_id[x["ev_id"]]["justa"]), "AutoTracker"
        if not j:
            if falta < timedelta(minutes=2):
                novos[k] = {"sem_justa": True, "casa": x.get("casa"), "valor": x.get("valor")}
            continue
        novos[k] = {"casa": x.get("casa"), "odd": float(x["odd"]), "valor": x.get("valor"), "justa_fech": round(j, 4),
                    "clv": round(float(x["odd"]) / j - 1, 4), "fonte": fonte, "esporte": x["leitura"].get("esporte"),
                    "em": agora.isoformat(timespec="seconds")}
    if novos:
        feito.update(novos)
        ARQ_PC_CLV.write_text(json.dumps(feito, ensure_ascii=False), encoding="utf-8")


def resumo_pc():
    r = [x for x in _pc_clv().values() if x.get("clv") is not None]
    if not r:
        return "📏 CLV do robô do PC (Ivibet/Betou): ainda nenhuma aposta medida no fechamento."
    import statistics as st
    out = [f"📏 CLV do robô do PC ({len(r)} apostas medidas):"]
    for nome, f in (("Pinnacle", lambda x: x["fonte"] == "Pinnacle"), ("AutoTracker (só se ainda tinha valor: otimista)", lambda x: x["fonte"] != "Pinnacle")):
        for casa in sorted({x["casa"] for x in r}):
            c = [x["clv"] for x in r if f(x) and x["casa"] == casa]
            if c:
                out.append(f"• {casa} · {nome}: {len(c)} apostas, média <b>{st.mean(c) * 100:+.2f}%</b>, "
                           f"{sum(v > 0 for v in c)} melhores que o fechamento")
    return "\n".join(out).replace(".", ",")


# ---------------------------------------------------------------- sombra (17/12)
# Dono (17/12, vendo o painel do OddsHub de um amigo, que pega bem mais na Golazo): "pode montar essa medição do CLV".
# Anota, SEM apostar, cada linha da Golazo do feed que o robô deixou passar (filtro de confiança ou EV < 2%), na odd
# em que apareceu pela 1ª vez; nos 10 min antes do jogo mede o CLV pela Pinnacle. Mostra se afrouxar o filtro valeria.
SOMBRA = PASTA / "aposta_auto_at_sombra.json"
_trava_sombra = threading.Lock()


def sombra():
    try:
        return json.loads(SOMBRA.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar_sombra(r):
    tmp = SOMBRA.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(SOMBRA)


def _sombra(cand, feitos):
    agora = datetime.now(timezone.utc)
    novos = {}
    for i in cand:
        if CASAS_FEED.get(i.get("casa")) != "Golazo" or _mercado_id(i) in feitos or not _url(i):
            continue
        try:
            if float(i["odd"]) < ODD_MIN - 1e-9 or not i.get("justa"):
                continue
            ini = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00"))
        except Exception:
            continue
        if ini <= agora:
            continue
        lt = leitura(i)
        if not lt:
            continue
        _, _, lado, linha = _url(i)
        k = f"sb|{_mercado_id(i)}|{lado}|{linha}"
        ev = _liq("Golazo", i["odd"]) / _justa(i) - 1
        novos[k] = {"jogo": i.get("jogo"), "mercado": i.get("mercado"), "liga": i.get("liga"), "inicio": i.get("inicio"),
                    "odd": float(i["odd"]), "odd_real": round(_liq("Golazo", i["odd"]), 4), "justa_at": float(i["justa"]),
                    "ev_at": round(ev, 4), "motivo": _boa(i) or (f"EV < {_ev_min(i) * 100:g}%" if ev < _ev_min(i) else "passava (robô tentou)"),
                    "leitura": lt, "visto": agora.isoformat(timespec="seconds")}
    if not novos:
        return
    with _trava_sombra:
        r = sombra()
        n = 0
        for k, v in novos.items():
            if k not in r:
                r[k] = v
                n += 1
        if n:
            limite = (agora - timedelta(days=21)).isoformat()
            r = {k: v for k, v in r.items() if str(v.get("visto")) >= limite}
            _gravar_sombra(r)


def _fechamento_sombra():
    agora = datetime.now(timezone.utc)
    pend = []
    for k, x in sombra().items():
        if x.get("clv") is not None or x.get("sem_pinnacle"):
            continue
        try:
            ini = datetime.fromisoformat(str(x.get("inicio")).replace("Z", "+00:00"))
        except Exception:
            continue
        if timedelta(0) < ini - agora <= timedelta(minutes=FECH_MIN):
            pend.append((k, x))
    if not pend:
        return
    res = {}
    for k, x in pend:
        try:
            j = _fair_pinnacle(x)
        except Exception:
            j = None
        if j:
            res[k] = {"justa_fech": round(j, 4), "clv": round(x["odd_real"] / j - 1, 4), "clv_em": agora.isoformat(timespec="seconds")}
        elif (datetime.fromisoformat(str(x.get("inicio")).replace("Z", "+00:00")) - agora) < timedelta(minutes=2):
            res[k] = {"sem_pinnacle": True}
    if res:
        with _trava_sombra:
            r = sombra()
            for k, v in res.items():
                if k in r:
                    r[k].update(v)
            _gravar_sombra(r)


def resumo_sombra():
    # 18/12 (dono perguntou das 8 "barradas"): 2 delas o robô APOSTOU (Peterka, Trabzonspor): a sombra anotou na mesma
    # volta, antes da aposta. Mercado que o robô apostou não é sombra.
    apostados = {x.get("mercado_id") for x in registro().values() if x.get("status") in ("apostada", "simulada")}
    r = [x for k, x in sombra().items() if x.get("clv") is not None and k[3:].rsplit("|", 2)[0] not in apostados]
    if not r:
        return "👻 Sombra (as que o robô não pega): ainda nenhuma medida no fechamento."
    import statistics as st
    faixas = [("EV negativo", lambda x: x["ev_at"] < 0), ("EV 0–2%", lambda x: 0 <= x["ev_at"] < EV_MIN),
              ("EV ≥ 2% (barrada no filtro ou no livro)", lambda x: x["ev_at"] >= EV_MIN)]
    linhas = [f"👻 Sombra pela Pinnacle ({len(r)} medidas, sem apostar):"]
    for nome, f in faixas:
        c = [x["clv"] for x in r if f(x)]
        if c:
            linhas.append(f"• {nome}: {len(c)} · CLV médio <b>{st.mean(c) * 100:+.2f}%</b> · {sum(v > 0 for v in c) * 100 // len(c)}% positivas")
    return "\n".join(linhas).replace(".", ",")


def _url(i):
    q = dict(re.findall(r"[?&](\w+)=([^&#]+)", i.get("url") or ""))
    try:
        return q["game"], q["market"], q["side"], (float(q["line"]) if q.get("line") not in (None, "") else None)
    except (KeyError, ValueError):
        return None


def leitura(i):
    """O feed -> leitura no formato das tips (o Track liquida sozinho). None = mercado que ainda não monto.
    16/12 (dono: "pode ensinar ele a apostar em tudo, tudo que há valor"): vencedor (com empate no futebol e mapa no
    esports), handicap, total, total do time e ambas marcam, jogo inteiro e 1º tempo (basquete/futebol), em todos os
    esportes que o Track confere; props de jogador como antes."""
    esp = ESPORTE.get(i.get("esporte"))
    times = [x.strip() for x in str(i.get("jogo") or "").split(" x ")]
    casa = CASAS_FEED.get(i.get("casa"))
    ch, lado, u = i.get("chave") or [], i.get("lado"), _url(i)
    if not esp or len(times) != 2 or not ch or not casa or (casa == "Golazo" and not u):
        return None
    base = {"esporte": esp, "times": times, "periodo": "ft", "odd": None, "unidades": None, "casa": casa,
            "alternativas": [], "status": "aberta", "texto": "", "tipster": "AutoTracker", "msg_id": 0,
            "repetida_de": None, "inicio": i.get("inicio")}
    fam = str(ch[0])
    if fam == "prop":
        if len(ch) < 4 or lado not in ("over", "under") or i.get("esporte") not in PROP_ESPORTES:
            return None
        stat = STAT_FEED.get(str(ch[1]))
        jog = str(i.get("aposta_top") or "").split(" — ")[0].strip(" -")
        tabela = A.GZ_STAT if casa == "Golazo" else (A.CB_STAT.get(esp) or {})
        if not stat or not jog or stat not in tabela:
            return None
        return dict(base, tipo="jogador", jogador=jog, candidatos=[jog], stat=stat, lado=lado, linha=float(ch[3]))
    m = re.fullmatch(r"(ml[23]?|ah|total|tt_home|tt_away|btts)(?:_(1h|rt|map(\d)))?", fam)
    if not m:
        return None  # quarto, período do hóquei, set, mapas, escanteios: o Track ainda não confere com certeza
    f, suf = m.group(1), m.group(2)
    per, mapa = "ft", None
    if suf == "1h":
        if esp not in ("basketball", "soccer"):
            return None
        per = "1t"
    elif suf == "rt" and esp != "soccer":  # tempo normal: no futebol é o padrão; no hóquei (sem prorrogação) não
        return None
    elif suf and suf.startswith("map"):
        if esp != "esports" or f not in ("ml", "ml2"):
            return None
        mapa = int(m.group(3))
    if casa == "Golazo" and (per != "ft" or mapa or f in ("tt_home", "tt_away", "btts") or esp == "soccer" and f.startswith("ml")):
        return None  # a Golazo só tem vencedor, handicap e total do jogo
    b = dict(base, periodo=per)
    lin = float(ch[1]) if len(ch) > 1 and ch[1] is not None else None
    if f.startswith("ml"):
        if esp == "soccer" and f != "ml3":
            return None  # futebol: só o 1x2
        if lado == "draw":
            return dict(b, tipo="empate") if f == "ml3" else None
        if lado not in ("home", "away"):
            return None
        t = dict(b, tipo="vencedor", time=times[0 if lado == "home" else 1])
        return dict(t, mapa=mapa) if mapa else t
    if f == "ah" and lado in ("home", "away") and lin is not None:
        h = u[3] if casa == "Golazo" and u and u[3] is not None else (lin if lado == "home" else -lin)
        return dict(b, tipo="handicap", time=times[0 if lado == "home" else 1], handicap=float(h))
    if f == "total" and lado in ("over", "under") and lin is not None:
        return dict(b, tipo="total", lado=lado, linha=lin)
    if f in ("tt_home", "tt_away") and lado in ("over", "under") and lin is not None:
        return dict(b, tipo="time_total", time=times[0 if f == "tt_home" else 1], lado=lado, linha=lin)
    if f == "btts" and lado in ("yes", "no"):
        return dict(b, tipo="ambas", sim=lado == "yes")
    return None


def cb_selecao(i, lt):
    """16/12: a seleção na Cloudbet para qualquer mercado do feed: acha o mercado pela família (vencedor, handicap,
    total, total do time, ambas), o lado e a linha da chave. (seleção, motivo)."""
    if lt.get("tipo") == "jogador":
        return A._cb_selecao(lt, i.get("evento_id"))
    import cupula
    d = cupula._detalhe(i.get("evento_id"))
    mks = d.get("markets") or {}
    if not mks:
        return None, "jogo não encontrado na Cloudbet"
    sp = (d.get("sport") or {}).get("key", "").replace("-", "_")
    ch = i.get("chave") or []
    f = re.match(r"(ml[23]?|ah|total|tt_home|tt_away|btts)", str(ch[0])).group(1)
    um = lt.get("periodo") == "1t"
    mapa = lt.get("mapa")
    fh = ["{}_period_first_half", "1st_half_{}"]
    if f.startswith("ml"):
        nomes = (["1st_half_1x2", "1x2_period_first_half"] if um else ["map_winner"] if mapa else
                 ["match_odds", "1x2"] if f == "ml3" else ["moneyline", "winner", "match_odds"])
        lados, params = ({"home": "home", "away": "away", "draw": "draw"}[i["lado"]],), {}
    elif f == "ah":
        nomes = ["handicap_period_first_half", "asian_handicap_period_first_half"] if um else \
            ["handicap", "asian_handicap", "game_handicap"]
        lados, params = (i["lado"],), {"handicap": float(ch[1])}
    elif f == "total":
        nomes = ["total_period_first_half", "total_goals_period_first_half"] if um else \
            ["totals", "total_goals", "total_games", "total_points"]
        lados, params = (i["lado"],), {"total": float(ch[1])}
    elif f in ("tt_home", "tt_away"):
        if um:
            return None, "total do time no 1º tempo ainda não"
        nomes = ["team_totals", "team_total_goals", "team_total_games", "team_total_points"]
        lados, params = (i["lado"],), {"total": float(ch[1]), "team": "home" if f == "tt_home" else "away"}
    else:
        nomes = ["both_teams_to_score_period_first_half"] if um else ["both_teams_to_score"]
        lados, params = (i["lado"],), {}

    def par(s, nome):
        m = re.search(rf"(?:^|&){nome}=([^&]+)", s.get("params") or "")
        return m.group(1) if m else None

    for n in nomes:
        mk = mks.get(f"{sp}.{n}")
        if not mk:
            continue
        for chave_sub, sub in (mk.get("submarkets") or {}).items():
            # jogo inteiro: só o submercado do jogo (não set/quarto/mapa); 1º tempo já está no nome do mercado
            if mapa:
                if f"period=map{mapa}" not in chave_sub:
                    continue
            elif not um and re.search(r"period=(?!ft\b|ot\b|match\b|default\b)", chave_sub) and "period=ft" not in chave_sub:
                continue
            for s in sub.get("selections") or []:
                if s.get("outcome") not in lados:
                    continue
                ok = True
                for k, v in params.items():
                    pv = par(s, k)
                    ok = ok and pv is not None and (abs(float(pv) - v) < 0.01 if isinstance(v, float) else pv == v)
                if not ok:
                    continue
                if s.get("status") != "SELECTION_ENABLED" or not s.get("price"):
                    return None, "mercado fechado na Cloudbet agora"
                return {"casa": "Cloudbet", "evento": d["id"], "marketUrl": s["marketUrl"], "odd": float(s["price"]),
                        "max_usd": float(s.get("maxStake") or 0), "inicio": d.get("cutoffTime"), "jogo": d.get("name"),
                        "id_selecao": f"cb|{d['id']}|{s['marketUrl']}", "liga": (d.get("competition") or {}).get("key"),
                        "liga_nome": (d.get("competition") or {}).get("name")}, None
    return None, "seleção não achada na Cloudbet"


def _mercado_id(i):
    """Um mercado por jogo: o total, o handicap, cada prop (jogador + stat)."""
    ch = i.get("chave") or []
    return f"{i.get('evento_id')}|{ch[0] if ch else '?'}|{ch[2] if ch and ch[0] == 'prop' and len(ch) > 2 else ''}" + \
           f"|{ch[1] if ch and ch[0] == 'prop' else ''}"


def selecao(i):
    """Confere no livro da Golazo agora: (sel no formato do aposta_auto, motivo)."""
    gid, mercado, lado, linha = _url(i)
    d = A._gz("GET", "/exchange/getSingleOrderbook", params={"gameID": i.get("evento_id") or gid})
    g = d.get("game") or {}
    jogos = [g] + list(d.get("propGames") or [])
    jogo = next((x for x in jogos if x.get("id") == gid), None)
    if not jogo:
        d = A._gz("GET", "/exchange/getSingleOrderbook", params={"gameID": gid})
        g = d.get("game") or {}
        jogo = g if g.get("id") == gid else None
    if not jogo:
        return None, "jogo não achado na Golazo"
    if mercado == "total":
        ofertas = A._gz_ofertas(jogo.get(lado), linha)
        ordem = {"type": "total", "side": lado, "number": linha}
    elif mercado == "spread":
        parts = {p.get("homeAway"): p for p in g.get("participants") or []}
        pid = (parts.get(lado) or {}).get("id")
        if not pid:
            return None, "time não achado na Golazo"
        ofertas = A._gz_ofertas(g.get(f"{lado}Spreads"), linha)
        ordem = {"type": "spread", "side": pid, "number": linha}
    elif mercado in ("moneyline", "ml"):  # 16/12: vencedor
        parts = {p.get("homeAway"): p for p in g.get("participants") or []}
        pid = (parts.get(lado) or {}).get("id")
        if not pid:
            return None, "time não achado na Golazo"
        ofertas = A._gz_ofertas(g.get(f"{lado}Moneylines"), None)
        ordem = {"type": "moneyline", "side": pid}
    else:
        return None, f"mercado {mercado} ainda não"
    boas = [o for o in ofertas if o.get("odds") is not None and (o.get("sumUntaken") or 0) > 0]
    if not boas:
        return None, "sem oferta agora"
    melhor = max(A._decimal(o["odds"]) for o in boas)
    return {"casa": "Golazo", "gameID": jogo.get("id"), "ordem": ordem, "odd": round(melhor, 4),
            "ofertas": [(round(A._decimal(o["odds"]), 4), o.get("sumUntaken")) for o in sorted(boas, key=lambda o: -A._decimal(o["odds"]))],
            "inicio": g.get("start") or i.get("inicio"), "jogo": i.get("jogo"),
            "id_selecao": f"gz|{jogo.get('id')}|{ordem['type']}|{ordem['side']}|{ordem.get('number')}"}, None


# ---------------------------------------------------------------- laço
_laco_at = {"thread": None}


def iniciar():
    """18/12: laço PRÓPRIO (antes ia junto com a volta do OddsCup, atrás das superodds; até ~75 s de atraso). O feed do
    AutoTracker é o mesmo em cache (12 s): a linha nova é tentada assim que o feed a traz."""
    if _laco_at["thread"] and _laco_at["thread"].is_alive():
        return

    def laco():
        while True:
            try:
                rodar()
            except Exception as ex:
                log.error(f"Aposta auto AutoTracker: falhou ({type(ex).__name__}: {ex})")
            time.sleep(1)
    _laco_at["thread"] = threading.Thread(target=laco, daemon=True, name="aposta_auto_at")
    _laco_at["thread"].start()


def _ate_4h(i):
    """27/12 (dono: "somente de jogos até 4 horas pra frente. Não pegue NBA de manhã"): só aposta em jogo que começa em até 4 h."""
    try:
        ini = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00"))
        ini = ini if ini.tzinfo else ini.replace(tzinfo=timezone(timedelta(hours=-3)))   # sem fuso = horário de Brasília
    except Exception:
        return True   # sem horário: os outros filtros decidem (o jogo já começou etc.)
    return ini - datetime.now(timezone.utc) <= timedelta(hours=4)


def rodar(itens=None):
    """Chamado pelo laço do OddsCup; roda no máximo a cada INTERVALO s."""
    if time.time() - _ultima.get("pc", 0) >= 60:   # 22/12: CLV do robô do PC roda mesmo com este robô desligado
        _ultima["pc"] = time.time()
        try:   # 23/12: com o feed (cache de 12 s): sem a Pinnacle, a justa do AutoTracker no fechamento ainda mede o CLV
            if itens is None:
                import autotracker as AT
                itens = (AT.oportunidades() or {}).get("itens") or []
            _fechamento_pc(itens or [])
        except Exception as ex:
            log.error(f"Aposta auto AutoTracker: CLV do PC falhou ({type(ex).__name__}: {ex})")
    if (modo() == "desligado" and cb_modo() == "desligado") or time.time() - _ultima["t"] < INTERVALO:
        return
    _ultima["t"] = time.time()
    if itens is None:
        import autotracker as AT
        itens = (AT.oportunidades() or {}).get("itens") or []
    extras = time.time() - _ultima.get("extras", 0) >= 60  # CLV, lesões e sombra: 1x/min (só a aposta vai a cada 3 s)
    if extras:
        _ultima["extras"] = time.time()
        try:
            _fechamento(itens)
        except Exception as ex:
            log.error(f"Aposta auto AutoTracker: fechamento/CLV falhou ({type(ex).__name__}: {ex})")
    cand = [i for i in itens if i.get("casa") in CASAS_FEED and _modo_casa(CASAS_FEED[i["casa"]]) != "desligado"
            and not (CASAS_FEED[i["casa"]] == "Cloudbet" and (i.get("chave") or [None])[0] == "prop")]   # 29/12: Cloudbet sem props
    cand.sort(key=lambda i: -(i.get("ev") or 0))
    reg = registro()
    feitos = _Feitos(x.get("mercado_id") for x in reg.values() if x.get("status") in ("apostada", "simulada"))
    chimpa = {x.get("id_selecao") for x in A._registro().values() if x.get("status") in ("apostada", "simulada")}
    for i in [x for x in cand if _ate_4h(x)]:
        try:
            _uma(i, reg, feitos, chimpa)
        except Exception as ex:
            log.error(f"Aposta auto AutoTracker {i.get('mercado')}: {type(ex).__name__}: {ex}")
    if not extras:
        return
    try:
        _avisos_lesao()
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: avisos de lesão falharam ({type(ex).__name__}: {ex})")
    try:  # 17/12 (dono): CLV das que o robô NÃO pega (o que um bot mais otimista, tipo OddsHub, pegaria)
        _sombra(cand, feitos)
        _fechamento_sombra()
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: sombra falhou ({type(ex).__name__}: {ex})")


# ---------------------------------------------------------------- notícias de lesão da NBA (18/12)
# Dono: "isso muda muito as odds ... se sai notícia que algum jogador machucou ou tá fora, altera demais".
# Fonte: relatório oficial da NBA + notícias (Underdog NBA) pelo AutoTracker, com a hora de cada mudança.
#  1. trava: mudou o status de QUALQUER jogador do jogo nos últimos NOTICIA_MIN min -> não aposta agora (o mercado ainda
#     está se ajustando; a Golazo demora mais que a Pinnacle); o laço tenta de novo a cada minuto;
#  2. aviso: aposta já feita e, DEPOIS dela, alguém do jogo virou Fora/Dúvida -> avisa no AUTOMAÇÃO (uma vez por jogador).
NOTICIA_MIN = 30
_RUINS = {"Out": "Fora", "Doubtful": "Improvável", "Questionable": "Dúvida"}
_LESOES = {"t": 0.0, "jogos": []}


def _apelido(t):
    return re.sub(r"[^a-z0-9]", "", str(t or "").lower().split()[-1]) if str(t or "").strip() else ""


def _lesoes():
    """[{"inicio": dt, "apelidos": {...}, "mudancas": [(quando dt, jogador, status, status_pt, anterior_pt, time)]}]"""
    if time.time() - _LESOES["t"] < 120:
        return _LESOES["jogos"]
    _LESOES["t"] = time.time()
    try:
        import requests
        import autotracker as AT
        r = requests.get("https://api.autotracker.app.br/nba/injury-report", params={"horas": 36}, timeout=20,
                         headers={"Authorization": f"Bearer {AT._token()}", "User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        d = r.json()
        dt = lambda s: datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        jogos, time_de = [], {}
        for g in d.get("jogos") or []:
            j = {"inicio": dt(g["inicio"]), "apelidos": {_apelido(t.get("time")) for t in g.get("times") or []}, "mudancas": []}
            for t in g.get("times") or []:
                for p in t.get("jogadores") or []:
                    time_de[p.get("chave")] = j
                    if p.get("mudou_em"):
                        j["mudancas"].append((dt(p["mudou_em"]), p.get("jogador"), p.get("status"), p.get("status_pt"),
                                              p.get("anterior_pt"), t.get("time")))
            jogos.append(j)
        for n in d.get("noticias") or []:  # notícia (Underdog) costuma sair antes do relatório oficial
            j = time_de.get(n.get("chave"))
            if j and n.get("em"):
                j["mudancas"].append((dt(n["em"]), n.get("jogador"), n.get("status"), n.get("status_pt"), None,
                                      f"notícia: {n.get('autor') or ''}".strip()))
        _LESOES["jogos"] = jogos
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: relatório de lesões falhou ({type(ex).__name__}: {ex})")
    return _LESOES["jogos"]


def _jogo_nba(jogo, inicio):
    try:
        ini = datetime.fromisoformat(str(inicio).replace("Z", "+00:00"))
    except Exception:
        return None
    times = {_apelido(t) for t in re.split(r"\s+(?:x|v|vs|@)\s+", str(jogo or ""), flags=re.I) if t.strip()}
    return next((g for g in _lesoes() if abs((g["inicio"] - ini).total_seconds()) <= 3600 and len(times & g["apelidos"]) == 2), None)


def _noticia_fresca(i):
    """Motivo para esperar (status de alguém do jogo mudou há pouco) ou None. Só NBA (é o relatório que temos)."""
    if i.get("esporte") != "basquete":
        return None
    g = _jogo_nba(i.get("jogo"), i.get("inicio"))
    if not g:
        return None
    limite = datetime.now(timezone.utc) - timedelta(minutes=NOTICIA_MIN)
    novas = sorted((m for m in g["mudancas"] if m[0] >= limite), reverse=True)
    if novas:
        q, jog, _, st, _, _ = novas[0]
        return f"notícia de lesão no jogo há {int((datetime.now(timezone.utc) - q).total_seconds() // 60)} min ({jog}: {st})"
    return None


def _avisos_lesao():
    """Aposta feita (ainda antes do jogo) e, depois dela, alguém do jogo virou Fora/Improvável/Dúvida -> avisa uma vez."""
    agora = datetime.now(timezone.utc)
    for k, x in registro().items():
        if x.get("status") != "apostada" or (x.get("leitura") or {}).get("esporte") != "basketball":
            continue
        try:
            ini = datetime.fromisoformat(str(x["inicio"]).replace("Z", "+00:00"))
            feita = datetime.fromisoformat(x["apostada_em"]).astimezone(timezone.utc)
        except Exception:
            continue
        if ini < agora or ini - agora > timedelta(hours=36):
            continue
        g = _jogo_nba(x.get("jogo"), x.get("inicio"))
        if not g:
            continue
        ja = set(x.get("avisos_lesao") or [])
        por_jog = {}  # 18/12 (dono): notícia + relatório do mesmo jogador = uma linha só (a mais antiga)
        for m in sorted(g["mudancas"]):
            if m[0] > feita and m[2] in _RUINS and f"{m[1]}|{m[2]}" not in ja:
                por_jog.setdefault(A._norm(m[1]), m)
        if not por_jog:
            continue
        _anotar(k, avisos_lesao=sorted(ja | {f"{m[1]}|{m[2]}" for m in g["mudancas"] if A._norm(m[1]) in por_jog and m[2] in _RUINS}))
        threading.Thread(target=_enviar_aviso_lesao, args=(k, dict(x), list(por_jog.values()), g), daemon=True).start()


# 18/12 (dono): "consegue avisar se isso é bom ou ruim para nossa aposta? ... ver qual é a minutagem do nosso jogador ...
# se o nosso jogador vai ganhar mais minutos". Duas respostas no aviso:
#  1. o MERCADO: a odd justa de agora na Golazo (2 lados do livro) contra a justa de quando apostamos (valor ganho/perdido);
#  2. os NÚMEROS (Basketball Monster, últimos ~15 dias): minutos/pontos do lesionado e a média do nosso jogador na
#     estatística da aposta com ele em quadra x sem ele. Companheiro fora = mais minutos/arremessos p/ o nosso (bom p/ Mais,
#     ruim p/ Menos); adversário fora = efeito pequeno.
_STAT_BM = {"PTS": ("PTS",), "REB": ("REB",), "AST": ("AST",), "STL": ("STL",), "BLK": ("BLK",), "3PM": ("3PM",),
            "PRA": ("PTS", "REB", "AST"), "PR": ("PTS", "REB"), "PA": ("PTS", "AST"), "RA": ("REB", "AST")}


def _num(st, c):
    try:
        return float(str(st.get("3PT") or "0-0").split("-")[0]) if c == "3PM" else float(st.get(c) or 0)
    except ValueError:
        return 0.0


def _min(st):
    try:
        m = str(st.get("MIN") or "0")
        return float(m.split(":")[0]) + (float(m.split(":")[1]) / 60 if ":" in m else 0)
    except ValueError:
        return 0.0


def _impacto(lt, ferido):
    """Texto com os números do lesionado e do nosso jogador (com x sem ele) ou None."""
    import bmonster as BM
    from datetime import date
    jog, stat = lt.get("jogador"), lt.get("stat")
    hoje = (datetime.now(timezone.utc) - timedelta(hours=5)).date()
    meus, dele, time_meu, time_dele = [], {}, None, None
    for n in range(1, 16):
        dia = hoje - timedelta(days=n)
        for j in BM.jogos_do_dia(dia):
            if not j.get("final"):
                continue
            eu = next((v for nm, v in j["jogadores"].items() if A._mesmo_jogador(jog, nm)), None)
            ele = next((v for nm, v in j["jogadores"].items() if A._mesmo_jogador(ferido, nm)), None)
            if ele:
                time_dele = time_dele or ele.get("time")
                dele[(dia, j["casa"])] = ele
            if eu and _min(eu) > 0:
                time_meu = time_meu or eu.get("time")
                meus.append(((dia, j["casa"]), eu))
    if not dele or not time_dele:
        return None
    # 18/12 (dono: "consegue deixar isso mais resumido? mto texto"): 1 linha curta por lesionado
    jogou = [v for v in dele.values() if _min(v) > 0]
    mmin = sum(_min(v) for v in jogou) / len(jogou) if jogou else 0
    partes = [f"{mmin:.0f} min/jogo" if jogou else "não vinha jogando"]
    if not time_meu:
        return " · ".join(partes)
    mesmo = time_meu == time_dele
    partes.append("companheiro" if mesmo else "adversário")
    if mesmo and stat in _STAT_BM:
        soma = lambda st: sum(_num(st, c) for c in _STAT_BM[stat])
        com = [soma(st) for kk, st in meus if kk in dele and _min(dele[kk]) > 0]
        sem = [soma(st) for kk, st in meus if not (kk in dele and _min(dele[kk]) > 0)]
        if com and sem:
            partes.append(f"{stat} do nosso: {sum(com) / len(com):.1f} com ele x {sum(sem) / len(sem):.1f} sem")
    return " · ".join(partes).replace(".", ",")


def _enviar_aviso_lesao(k, x, novos, g):
    try:
        lt = x.get("leitura") or {}
        lado = str(lt.get("lado") or "").lower()
        f2 = lambda v: f"{float(v):.2f}".replace(".", ",")
        linhas = [f"🚑 <b>{x.get('mercado')}</b> @{f2(x.get('odd_final'))}"]
        bom = False
        for q, jog, st, st_pt, ant, tm in novos:
            t = None
            if lt.get("tipo") == "jogador":
                try:
                    t = _impacto(lt, jog)
                except Exception as ex:
                    log.error(f"Aposta auto AutoTracker: impacto de {jog} falhou ({type(ex).__name__}: {ex})")
            linhas.append(f"• {jog}: <b>{(st_pt or _RUINS.get(st, st)).lower()}</b>" + (f" · {t}" if t else ""))
            if t and "companheiro" in t and "não vinha" not in t:
                try:
                    bom = bom or float(t.split(" min")[0]) >= 18
                except ValueError:
                    pass
        if bom and lado in ("over", "mais", "under", "menos"):
            linhas.append("👍 Em tese bom pra nós" if lado in ("over", "mais") else "👎 Em tese ruim pra nós")
        # 18/12 (dono: "tu disse que a aposta ta pagando 1.54 agora mas nao ta"): a odd "agora" lida do livro da Golazo
        # saiu errada (site: 2,76). Fora até eu entender como a Golazo mostra o "mercado agora".
        linhas.append(f"<i>{x.get('jogo')}</i>")
        import privado
        privado.enviar("\n".join(linhas), silencioso=False)
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: aviso de lesão falhou ({type(ex).__name__}: {ex})")


POR_MERCADO = 2  # 17/12 (dono): até 2 apostas no mesmo mercado do jogo (linhas diferentes; antes 1)


class _Feitos(dict):
    """Apostas por mercado do jogo. "mid in feitos" = o mercado já está cheio (POR_MERCADO)."""
    def __init__(self, mids=()):
        super().__init__()
        for m in mids:
            self.add(m)

    def add(self, m):
        self[m] = self.get(m, 0) + 1

    def discard(self, m):
        if self.get(m, 0) > 1:
            self[m] -= 1
        else:
            self.pop(m, None)

    def __contains__(self, m):
        return self.get(m, 0) >= POR_MERCADO


def _uma(i, reg, feitos, chimpa):
    mid = _mercado_id(i)
    if mid in feitos or _boa(i):
        return
    lt = leitura(i)
    casa = CASAS_FEED.get(i.get("casa"))
    if not lt or (casa == "Golazo" and not _url(i)) or (casa == "Cloudbet" and (i.get("chave") or [None])[0] == "prop"):
        return
    if float(i["odd"]) < ODD_MIN - 1e-9 or float(i["odd"]) > ODD_MAX + 1e-9:  # 16/12 (dono): só odd acima de 1.60; 22/12: até 5.00
        return
    # 1ª conta pelo feed (sem chamar a casa): na odd do feed, depois da comissão, ainda tem EV?
    # 16/12 (dono, opção A): vale a justa ESPERADA ("justa_esp": o AutoTracker desconta o valor que costuma sumir até o
    # jogo, ~78% fica em props 6-12 h antes). Sem ela, a justa de agora.
    if _liq(casa, i["odd"]) / _justa(i) - 1 < _ev_min(i):
        return
    if nf := _noticia_fresca(i):  # 18/12 (dono): o mercado ainda está se ajustando à notícia -> espera (tenta a cada min)
        if mid not in _esperando:
            _esperando.add(mid)
            log.info(f"Aposta auto AutoTracker: esperando {i.get('jogo')} | {i.get('mercado')}: {nf}")
        return
    # 18/12: laço a cada 3 s -> linha NOVA vai na hora; a que já foi consultada na Golazo e não deu espera 15 s
    ck = (mid, i.get("url"), i.get("casa"))  # por linha (o 2º do mesmo mercado não espera)
    if time.time() - _consultou.get(ck, 0) < 15:
        return
    _consultou[ck] = time.time()
    if len(_consultou) > 20000:
        _consultou.clear()
    if lt.get("tipo") == "jogador" and (st := A.duvida(lt.get("jogador"))):  # 16/12 (dono): DÚVIDA/fora = não pega
        return _falhou(i, casa, f"jogador {st} no relatório de lesões", tenta=False)
    if casa == "Cloudbet":
        sel, motivo = cb_selecao(i, lt)
    else:
        sel, motivo = selecao(i)
    if not sel:
        return _falhou(i, casa, motivo or f"mercado não achado na {casa}")
    if sel["odd"] < ODD_MIN - 1e-9:
        return _falhou(i, casa, f"{casa} paga só @{sel['odd']:g} agora (abaixo de {ODD_MIN:g})")
    if sel["odd"] > ODD_MAX + 1e-9:
        return _falhou(i, casa, f"{casa} paga @{sel['odd']:g} (acima de {ODD_MAX:g})", tenta=False)
    if casa == "Cloudbet" and A.cb_liga_motivo(sel):  # liga pequena ou props travadas: em silêncio
        return
    chave = sel["id_selecao"]
    if chave in chimpa:
        return
    # 23/12 (dono: "pegou duas vezes a mesma bet? jamais pode acontecer"): o feed trouxe a mesma linha 2x na mesma volta e
    # o "reg" lido no começo da volta ainda não tinha a 1ª -> relê o registro na hora; "enviando" = ordem já saiu
    x = registro().get(chave) or {}
    reg[chave] = x
    if x.get("status") in ("apostada", "simulada", "enviando"):
        return
    if x.get("status") == "recusada":  # 16/12 (dono): "fill and kill has no matches" etc. = tenta de novo depois de 5 min
        if not A._retentavel(x):
            return
        try:
            q = datetime.fromisoformat(str(x.get("quando")))
            gid_ = str(chave).split("|")[1] if str(chave).startswith("gz|") else ""
            # 24/12: o preço do jogo mudou no feed da Golazo depois da recusa -> tenta já (mínimo 15 s)
            pelo_feed = gid_ and datetime.now() - q >= timedelta(seconds=A.FEED_MIN_S) and A.feed_mudou_desde(gid_, q.timestamp())
            if not pelo_feed and datetime.now() - q < timedelta(minutes=A.RETENTAR_MIN):
                return
        except Exception:
            return
    justa = _justa(i)
    # abaixo disso, sem o EV líquido mínimo (2% props, 4% linhas de jogo)
    evm = _ev_min(i)
    odd_min = round(bruta_para(justa * (1 + evm)) if casa == "Golazo" else justa * (1 + evm), 4)
    if sel["odd"] < odd_min - 1e-9:
        return _falhou(i, casa, f"{casa} paga @{sel['odd']:g} agora, sem os {evm * 100:g}% de valor (precisa de @{odd_min:g})")
    odd_liq = _liq(casa, sel["odd"])
    if vt := _veto_fanduel(i, odd_liq):
        return _falhou(i, casa, vt)
    tol = ODD_ACIMA_FEED["prop" if (i.get("chave") or [None])[0] == "prop" else "outro"]
    if sel["odd"] > float(i["odd"]) * (1 + tol) + 1e-9:
        return _falhou(i, casa, f"{casa} paga @{sel['odd']:g}, bem acima do feed (@{i['odd']}): linha estranha, não pego")
    un = unidades(odd_liq, justa)
    teto = U_MAX_JOGO_NCAA if RE_NCAA.search(f"{i.get('liga') or ''} {i.get('liga_nome') or ''}") else U_MAX_JOGO
    no_jogo = sum(float(y.get("unidades") or 0) for y in reg.values()
                  if y.get("status") in ("apostada", "simulada") and not eh_prop(y)
                  and y.get("jogo") == i.get("jogo") and y.get("inicio") == i.get("inicio"))
    if (i.get("chave") or [None])[0] != "prop" and no_jogo + un > teto:
        un = math.floor((teto - no_jogo) / 0.25 + 1e-9) * 0.25
        if un < U_MIN:
            return _falhou(i, casa, f"já tenho {no_jogo:g}u nesse jogo (teto {teto:g}u)", tenta=False)
    if un < U_MIN:
        return _falhou(i, casa, f"stake pequena demais ({un:g}u)")
    m = _modo_casa(casa)
    if m == "desligado":
        return
    cot = A._brl_por_usd()
    valor_brl = round(un * A.UNIDADE_BRL, 2)
    valor_usd = round(valor_brl / cot, 2)
    disp = A._gz_disponivel_usd(sel, odd_min) if casa == "Golazo" else float(sel.get("max_usd") or 0)
    extra = f" (liquidez: só US$ {disp:.2f})" if disp < valor_usd else ""
    # 25/12 (dono: "oq é o erro da golazo?" — Joe Mixon 0,25u = US$ 2,2 com US$ 232 disponíveis): a stake menor que a
    # ordem mínima da Golazo aparecia como "pouca liquidez"
    if valor_usd < USD_MIN and disp >= USD_MIN:
        return _falhou(i, casa, f"stake pequena: {un:g}u = US$ {valor_usd:.2f}, abaixo da ordem mínima da {casa} (US$ {USD_MIN:g})")
    valor_usd = round(min(valor_usd, disp), 2)
    if valor_usd < USD_MIN:
        return _falhou(i, casa, f"pouca liquidez na {casa} nessa odd (US$ {disp:.2f})")
    import autotracker as AT
    sharps = ", ".join(f"{s.get('nome')}" for s in (i.get("sharps") or [])[:4])
    dados = {"origem": "AutoTracker", "casa": casa, "mercado_id": mid, "id_selecao": chave, "modo": m,
             "quando": datetime.now().isoformat(timespec="seconds"), "jogo": i.get("jogo"), "liga": i.get("liga"),
             "mercado": i.get("mercado"), "inicio": i.get("inicio"), "esporte": i.get("esporte"), "odd_feed": i.get("odd"), "justa": justa,
             "ev_feed": i.get("ev"), "ev_esp": i.get("ev_esp"), "justa_agora": i.get("justa"), "grupo": i.get("grupo"),
             "odd_casa": sel["odd"], "odd_real": round(odd_liq, 4), "odd_min": odd_min,
             "ev_liq": round(odd_liq / justa - 1, 4), "unidades": un, "valor_brl": valor_brl, "valor_usd": valor_usd,
             "cotacao": round(cot, 4), "liquidez_usd": round(disp, 2), "liq_pin": AT.limite_pinnacle(i), "sharps": sharps, "leitura": lt, "link": i.get("url")}
    feitos.add(mid)
    if m != "real":
        _anotar(chave, **dados, status="simulada")
        return _avisar(dados, None, extra)
    saldo = A._gz_saldo() if casa == "Golazo" else A._cb_saldo()
    if saldo < max(USD_MIN, SALDO_MIN_USD):   # 22/12: para abaixo de US$ 10
        _anotar(chave, **dados, status="sem_saldo")
        feitos.discard(mid)
        return _falhou(i, casa, f"sem saldo na {casa} (US$ {saldo:.2f})")
    valor_usd = round(min(valor_usd, saldo), 2)
    _anotar(chave, **dados, status="enviando")   # 23/12: se a resposta se perder, não manda de novo
    res = (A._gz_apostar if casa == "Golazo" else A._cb_apostar)(sel, valor_usd, odd_min)
    if res.get("ok"):
        dados.update(stake_usd=res["stake_usd"], odd_final=res["odd"], bet_id=res.get("bet_id"), ref=res.get("ref"),
                     apostada_em=datetime.now().isoformat(timespec="seconds"))
        _anotar(chave, **dados, status="apostada")
        planilhar(chave)
        return _avisar(dados, None, extra, feita=True)
    _anotar(chave, **dados, status="recusada", motivo=res.get("motivo"))
    feitos.discard(mid)
    log.info(f"Aposta auto AutoTracker {chave}: recusada ({res.get('motivo')})")
    _falhou(i, casa, f"{casa} recusou: {res.get('motivo')}", tenta=A._retentavel({"status": "recusada", "motivo": res.get("motivo")}))


# 16/12 (dono: "quero saber toda vez que tenta pegar e não dá"): o feed tinha valor, o robô foi à casa e não deu -> avisa
# UMA vez por mercado (o laço confere o feed a cada minuto e tenta de novo sozinho enquanto o AutoTracker mostrar a linha)
_avisadas = set()
_esperando = set()
_consultou = {}  # mercado -> última consulta à casa (18/12)  # 18/12: mercados esperando a notícia de lesão assentar (log uma vez)


def _falhou(i, casa, motivo, tenta=True):
    mid = _mercado_id(i)
    if mid not in _avisadas:  # 17/12: o motivo fica no log também (antes só ia para o privado)
        log.info(f"Aposta auto AutoTracker: não apostei {i.get('jogo')} | {i.get('mercado')} @{i.get('odd')}: {motivo}")
    if mid in _avisadas or _modo_casa(casa) == "desligado":
        return
    _avisadas.add(mid)
    try:
        import privado
        f = lambda v: f"{float(v):.2f}".replace(".", ",")
        linhas = [f"🤖 <b>{casa}</b> · AutoTracker", f"{i.get('mercado')}",
                  f"Feed: @{f(i['odd'])} · justa @{f(_justa(i))}", f"⏭️ Não apostei: {motivo}"]
        if tenta:
            linhas.append("🔄 Tento de novo a cada minuto enquanto o AutoTracker mostrar a linha")
        linhas.append(f"<i>{i.get('jogo')} · {i.get('liga')}</i>")
        privado.enviar("\n".join(linhas), silencioso=True,
                       links=[(f"📌 Ver na {casa}", i.get("url"))] if i.get("url") else None)
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: aviso de falha falhou ({type(ex).__name__}: {ex})")


_ESPORTE_TXT = {"futebol": ("⚽", "Futebol"), "soccer": ("⚽", "Futebol"), "basquete": ("🏀", "Basquete"),
                "basketball": ("🏀", "Basquete"), "hoquei": ("🏒", "Hóquei"), "hockey": ("🏒", "Hóquei"),
                "tenis": ("🎾", "Tênis"), "tennis": ("🎾", "Tênis"), "volei": ("🏐", "Vôlei"), "volleyball": ("🏐", "Vôlei"),
                "futebol americano": ("🏈", "Futebol americano"), "fut_americano": ("🏈", "Futebol americano"), "football": ("🏈", "Futebol americano"),
                "beisebol": ("⚾", "Beisebol"), "baseball": ("⚾", "Beisebol"), "mma": ("🥊", "MMA")}


def _data_jogo(inicio):
    """'2026-12-19T17:00:00Z' -> '19/12/2026 14h00' (Brasília)."""
    try:
        ini = datetime.fromisoformat(str(inicio).replace("Z", "+00:00"))
        return ini.astimezone(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y %Hh%M")
    except Exception:
        return "horário não informado"


def _avisar(d, motivo, extra="", feita=False):
    try:
        import privado
        # 19/12 (dono: "muda o aviso da golazo pra esse padrão do peixe esperto" + "que horário é o jogo"): uma info
        # por linha, com ícone, e a data/hora do jogo (horário de Brasília)
        cab = "🤖 AutoTracker" if d.get("modo") == "real" else "🧪 SIMULAÇÃO · AutoTracker"
        f = lambda v: f"{v:.2f}".replace(".", ",")
        casa = d.get("casa") or "Golazo"
        paga = f" (paga @{f(d['odd_real'])} sem a comissão)" if casa == "Golazo" else ""
        esp = _ESPORTE_TXT.get(str(d.get("esporte") or "").lower())
        linhas = [f"🏠 <b>{casa}</b> · {cab}", f"🆚 {d.get('jogo')}", f"{esp[0]} {esp[1]}" if esp else "",
                  f"📌 {d.get('mercado')}", f"📈 @{f(d['odd_casa'])}{paga}", f"⚖️ Justa @{f(d['justa'])}",
                  f"🎯 EV {d['ev_liq'] * 100:.1f}% · {d['unidades']:g}u".replace(".", ","),
                  # 29/12 (dono: "cade a liq da pinna aqui nesses?")
                  f"💧 Liquidez Pinnacle: US$ {d['liq_pin']:,.0f}".replace(",", ".") if d.get("liq_pin") is not None else ""]
        if motivo:
            linhas.append(f"⏭️ Não apostei: {motivo}")
        elif feita:
            linhas.append(f"✅ Apostado R$ {f(d['stake_usd'] * d['cotacao'])} (US$ {f(d['stake_usd'])}) @{f(d['odd_final'])}{extra}")
            linhas.append(A.parcial_txt(d))
            linhas.append(A.saldo_txt(casa))
        else:
            linhas.append(f"Apostaria R$ {f(d['valor_usd'] * d['cotacao'])} (US$ {f(d['valor_usd'])}){extra}")
        linhas += [f"📆 {_data_jogo(d.get('inicio'))}", f"🏆 {d.get('liga')}" if d.get("liga") else "",
                   f"🦈 Sharps: {d['sharps']}" if d.get("sharps") else ""]
        mid = privado.enviar("\n".join(x for x in linhas if x), silencioso=not feita,
                             links=[(f"📌 Ver na {casa}", d.get("link"))] if d.get("link") else None)
        if feita:
            privado.fixar(mid)  # 16/12 (dono): aposta feita pela API fica fixada no AUTOMAÇÃO
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: aviso falhou ({type(ex).__name__}: {ex})")


# ---------------------------------------------------------------- Track (aba 🤖 Robô)
def planilhar(chave):
    import track as T
    x = registro().get(chave) or {}
    if x.get("status") != "apostada" or x.get("track"):
        return x.get("track")
    lt = dict(x["leitura"], odd=float(x["odd_final"]), unidades=x["unidades"])
    with T._trava:
        d = T._ler()
        us = d["usuarios"].get(A.DONO)
        if not us:
            return None
        cot, usd = float(x["cotacao"]), float(x["stake_usd"])
        b = {"usuario": A.DONO, "tip": None, "robo": f"at:{chave}", "origem": "autotracker", "criada": x["apostada_em"],
             "mao": ["valor", "odd", "casa"], "status": "pendente", "unidade": A.UNIDADE_BRL}
        T._da_tip(b, lt)
        if lt.get("tipo") == "jogador":  # 16/12 (dono): a aposta mostra a estatística ("Jack Eichel – Chutes ao gol Over 3.5")
            b["aposta"] = b.get("descricao") or b.get("aposta")
        b.update(casa=x.get("casa") or "Golazo", odd=round(float(x["odd_final"]), 4), valor=round(usd * cot, 2), usd=round(usd, 2),
                 cotacao=round(cot, 4), tipster=T.nome_tipster(us, "AutoTracker"), leitura=lt,
                 jogo=x.get("jogo") or b.get("jogo"), inicio=x.get("inicio") or b.get("inicio"),
                 obs=f"🤖 {x.get('casa') or 'Golazo'} {x.get('bet_id') or ''} · AutoTracker justa {x['justa']:g}".strip())
        d["seq"] += 1
        i = str(d["seq"])
        d["apostas"][i] = b
        T._gravar(d)
    _anotar(chave, track=i)
    try:
        __import__("track_print")._data_depois(i)  # liga ao jogo nas fontes (ao vivo do painel / liquidação)
    except Exception as ex:
        log.error(f"Aposta auto AutoTracker: vínculo da aposta {i} falhou ({type(ex).__name__}: {ex})")
    log.info(f"Aposta auto AutoTracker {chave}: no Track (aposta {i})")
    return i


# ---------------------------------------------------------------- comandos (chamado por aposta_auto.comando)
def comando(n):
    if (mc := re.fullmatch(r"(?:aguas|águas)(?: (on|off|ligar|desligar|teste|simulacao|status))?", n)):   # 29/12: Águas com botão próprio
        import aposta_auto as AU
        acao = mc.group(1) or "status"
        if acao in ("on", "ligar"):
            AU.aguas_mudar_modo("real")
            return "🐟 <b>Águas Profundas → Cloudbet LIGADO (dinheiro de verdade)</b>.\nPara parar: <b>aguas off</b>"
        if acao in ("off", "desligar"):
            AU.aguas_mudar_modo("desligado")
            return "⏹️ Águas Profundas → Cloudbet DESLIGADO."
        if acao in ("teste", "simulacao"):
            AU.aguas_mudar_modo("simulacao")
            return "🧪 Águas Profundas → Cloudbet em SIMULAÇÃO."
        nome = {"real": "LIGADO (real)", "simulacao": "SIMULAÇÃO", "desligado": "DESLIGADO"}.get(AU.aguas_modo(), AU.aguas_modo())
        return f"🐟 Águas Profundas → Cloudbet: <b>{nome}</b>\nComandos: aguas on · aguas off · aguas teste"
    if (mc := re.fullmatch(r"cloudbet(?: (on|off|ligar|desligar|teste|simulacao|status))?", n)):   # 29/12: AutoTracker -> Cloudbet (sem props)
        acao = mc.group(1) or "status"
        if acao in ("on", "ligar"):
            cb_mudar_modo("real")
            with _trava:  # o que só foi simulado na Cloudbet não trava a aposta de verdade
                r = {k: x for k, x in registro().items() if not (x.get("casa") == "Cloudbet" and x.get("status") == "simulada")}
                tmp = REGISTRO.with_suffix(".tmp")
                tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
                tmp.replace(REGISTRO)
            _ultima["t"] = 0.0
            return ("🤖 <b>AutoTracker → Cloudbet LIGADO (dinheiro de verdade)</b>: só linhas de jogo (handicap, total, vencedor...), "
                    "sem props, mesmos filtros da Golazo.\nPara parar: <b>cloudbet off</b>")
        if acao in ("off", "desligar"):
            cb_mudar_modo("desligado")
            return "⏹️ AutoTracker → Cloudbet DESLIGADO."
        if acao in ("teste", "simulacao"):
            cb_mudar_modo("simulacao")
            return "🧪 AutoTracker → Cloudbet em SIMULAÇÃO: aviso o que apostaria, sem apostar."
        nome = {"real": "LIGADO (real)", "simulacao": "SIMULAÇÃO", "desligado": "DESLIGADO"}.get(cb_modo(), cb_modo())
        hoje = datetime.now().strftime("%Y-%m-%d")
        cont = {}
        for x in registro().values():
            if x.get("casa") == "Cloudbet" and str(x.get("quando", "")).startswith(hoje):
                cont[x.get("status")] = cont.get(x.get("status"), 0) + 1
        return (f"🤖 AutoTracker → Cloudbet (sem props): <b>{nome}</b>\nHoje: " + (", ".join(f"{k} {v}" for k, v in sorted(cont.items())) or "nada")
                + "\nComandos: cloudbet on · cloudbet off · cloudbet teste")
    if not re.fullmatch(r"(?:auto ?tracker|at)(?: (on|off|ligar|desligar|teste|simulacao|status))?", n):
        return None
    acao = n.split()[-1] if n.split()[-1] in ("on", "off", "ligar", "desligar", "teste", "simulacao") else "status"
    if acao in ("on", "ligar"):
        mudar_modo("real")
        with _trava:  # 16/12: o que só foi simulado não trava a aposta de verdade (ex.: Tennessee Martin +7.5)
            r = {k: x for k, x in registro().items() if x.get("status") != "simulada"}
            tmp = REGISTRO.with_suffix(".tmp")
            tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(REGISTRO)
        _ultima["t"] = 0.0
        return ("🤖 <b>AutoTracker → Golazo LIGADO (dinheiro de verdade)</b>\nEV ≥ 3,5% (5% em liga universitária) · odd 1,60 a 5,00 · ¼ Kelly de 0,25u a 2u · "
                "1u = R$50 · até 4u por jogo · veto da FanDuel nas props.\nPara parar: <b>autotracker off</b>")
    if acao in ("off", "desligar"):
        mudar_modo("desligado")
        return "⏹️ AutoTracker → Golazo DESLIGADO."
    if acao in ("teste", "simulacao"):
        mudar_modo("simulacao")
        return "🧪 AutoTracker → Golazo em SIMULAÇÃO: aviso o que apostaria, sem apostar."
    hoje = datetime.now().strftime("%Y-%m-%d")
    r = [x for x in registro().values() if str(x.get("quando", "")).startswith(hoje)]
    cont = {}
    for x in r:
        cont[x.get("status")] = cont.get(x.get("status"), 0) + 1
    feitas = [x for x in r if x.get("status") == "apostada"]
    total = sum(x.get("stake_usd", 0) * x.get("cotacao", 0) for x in feitas)
    nome = {"real": "LIGADO (real)", "simulacao": "SIMULAÇÃO", "desligado": "DESLIGADO"}.get(modo(), modo())
    return (f"🤖 AutoTracker → Golazo: <b>{nome}</b>\nHoje: " + (", ".join(f"{k} {v}" for k, v in sorted(cont.items())) or "nada")
            + (f"\nApostado hoje: R$ {total:.2f} em {len(feitas)}" if feitas else "") + "\n" + resumo_clv() + "\n" + resumo_sombra() + "\n" + resumo_pc()
            + "\nComandos: autotracker on · autotracker off · autotracker teste")
