"""AutoTracker (autotracker.app.br): superodds de várias casas. Posta as da 99play no tópico Envios Cúpula.
Token JWT em AUTOTRACKER_TOKEN (vence a cada 24h). Como pegar o token: docs/memoria/autotracker.md.
Só MOSTRA/avisa — nunca aposta."""
import html
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone

import requests

import cupula

log = logging.getLogger("autotracker")
API = "https://api.autotracker.app.br/oportunidades"
API_OP = "https://api.autotracker.app.br/oportunidades"  # feed completo de EV+ (o que o OddsCup mostra)
LOGO = "https://www.autotracker.app.br/casas"            # logo de cada casa/sharp: /casas/<slug>.png
TOPICO_ENVIOS = 53  # tópico "Envios Cúpula" do grupo
ODD_MAX = 2.0  # só posta superodd de odd BAIXA (as boas: ~1,5). Odd alta (combos 3+) não é o que o Erik quer
GOLDEN_MIN = 0.11  # 03/12 (2ª): Golden Boost (+27..31%) e SUPER ODD (+11..14%: Fulham marca 1,53->1,70; Peñarol +0,5 1,32->1,50). turbinadas comuns +2..10% ficam fora
                   # (1,66->1,73): o Erik não quer essas (03/12). O feed não diz qual é qual: vale o tamanho do aumento
ANTES_MIN = 5  # jogo a menos de 5 min do início não entra (a casa já está fechando)
# --- Confiança: o que faz uma aposta ser "apostável sem conferir" (02/12) ---
EV_MAX = 0.10       # EV acima disso quase sempre é linha errada/limite baixo, não valor de verdade
SHARPS_MIN = 2      # casas sharp DE VERDADE (fora mercado de previsão) pra confiar na justa
CONF_MIN = 1        # confiança 0 = o próprio AutoTracker não confia; fica fora do padrão
FRESCOR_H = 6       # oferta vista há mais de X h: o preço provavelmente já foi embora
STAKE_MAX = None    # sem teto (03/12: o Erik quer ver o stake cheio; odd bugada já sai do "só confiáveis" pelo EV_MAX)
PREVISAO = ("polymarket", "kalshi", "prophet", "novig")  # mercados de previsão: linha fina, inflam o EV
ARQ = cupula.PASTA / "autotracker_99play.json"
EMOJI = {"futebol": "⚽", "basquete": "🏀", "hoquei": "🏒", "tenis": "🎾", "volei": "🏐"}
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
                quem.append(tip["tipster"])
        return list(dict.fromkeys(quem))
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


def _tip_99play(texto, jogo, esporte):
    """Monta a tip de UMA perna de superodd da 99play do texto + o jogo (do feed). Só devolve quando tem CERTEZA do
    mercado; senão None (não registra no escuro — o leitor genérico lê errado total de time)."""
    t = " ".join((texto or "").split())
    if not t:
        return None
    times = [x.strip() for x in re.split(r"\s+[xX]\s+", jogo or "") if x.strip()]
    esp = _ESP.get(esporte) or "soccer"
    # total do 1º tempo (futebol): "1º tempo - total de gols: Mais de 1.25"
    m = re.search(r"1\s*[ºo°]?\s*tempo\s*-\s*total de gols:?\s*(mais|menos)\s*de\s*(\d+(?:[.,]\d+)?)", t, re.I)
    if m:
        return {"tipo": "total", "times": times or None, "esporte": esp, "periodo": "1t",
                "lado": _lado99(m.group(1)), "linha": float(m.group(2).replace(",", "."))}
    # prop de JOGADOR: "<Mercado> (incluindo Prorrogação): <Jogador> (ABB) mais/menos N"
    m = re.match(r"(.+?)\s*\(inclu[^)]*\):\s*(.+?)\s*\(([A-Za-z]{2,4})\)\s*"
                 r"(mais|menos|over|under|acima|abaixo|más)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*$", t, re.I)
    if m:
        stat, lado = _stat99(m.group(1)), _lado99(m.group(4))
        if stat and lado:
            return {"tipo": "jogador", "jogador": m.group(2).strip(), "stat": stat, "lado": lado,
                    "linha": float(m.group(5).replace(",", ".")), "times": times or None, "esporte": esp}
        return None
    # VENCEDOR (04/12): "Vencedor do encontro: PSG" / "...: Empate"
    m = re.match(r"vencedor do (?:encontro|jogo|partida)(?:\s*\(inclu[^)]*\))?:\s*(.+?)\s*$", t, re.I)
    if m and times:
        if re.fullmatch(r"empate", m.group(1), re.I):
            return {"tipo": "empate", "times": times, "esporte": esp}
        dono = _dono99(m.group(1), times)
        return {"tipo": "vencedor", "time": dono, "times": times, "esporte": esp} if dono else None
    # CARTÕES do jogo (04/12): "Total cartões: Menos de 7.5"
    m = re.match(r"total (?:de )?cart(?:õ|o)es:\s*(mais|menos)\s*de\s*(\d+(?:[.,]\d+)?)\s*$", t, re.I)
    if m:
        return {"tipo": "cartoes", "times": times or None, "esporte": esp, "lado": _lado99(m.group(1)),
                "linha": float(m.group(2).replace(",", "."))}
    # TIME MARCA NOS DOIS TEMPOS (04/12): "Bayern Munich para marcar em ambos os tempos: Sim"
    m = re.match(r"(.+?)\s+para marcar em ambos os tempos:\s*(sim|n[ãa]o)\s*$", t, re.I)
    if m and times:
        dono = _dono99(m.group(1), times)
        return {"tipo": "marca_tempos", "time": dono, "times": times, "esporte": esp,
                "sim": m.group(2).lower() == "sim"} if dono else None
    # HANDICAP de gols (03/12): "Handicap: Peñarol (+0.5)" — só linha .5 (inteira/.25 = asiático x europeu: não arrisca)
    m = re.match(r"handicap:\s*(.+?)\s*\(([+-]?\d+(?:[.,]\d+)?)\)\s*$", t, re.I)
    if m and times:
        h = float(m.group(2).replace(",", "."))
        dono = _dono99(m.group(1), times)
        if dono and abs(h * 2) % 2 == 1:
            return {"tipo": "handicap", "time": dono, "handicap": h, "times": times, "esporte": esp}
        return None
    # TIME MARCA (03/12): "Fulham para marcar: Sim" = total do time over 0.5; "Não" = under 0.5
    m = re.match(r"(.+?)\s+para marcar:\s*(sim|n[ãa]o)\s*$", t, re.I)
    if m and times:
        dono = _dono99(m.group(1), times)
        if dono:
            return {"tipo": "time_total", "time": dono, "times": times, "esporte": esp,
                    "lado": "over" if m.group(2).lower() == "sim" else "under", "linha": 0.5}
        return None
    # TOTAL DE TIME: "<Time> <mercado total> (incluindo Prorrogação): Mais/Menos de N"
    m = re.match(r"(.+?)\s+(?:pontos totais|total(?:\s*\(mais/menos\))?|gols totais)\s*\(inclu[^)]*\):\s*"
                 r"(mais|menos|over|under|acima|abaixo|más)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*$", t, re.I)
    if m and times:
        pref = m.group(1).strip().lower()
        dono = next((x for x in times if x.lower() == pref or x.lower() in pref or pref in x.lower()), None)
        if dono:
            return {"tipo": "time_total", "time": dono, "times": times, "esporte": esp,
                    "lado": _lado99(m.group(2)), "linha": float(m.group(3).replace(",", "."))}
    return None


def _planilhar(o, mid, recebida):
    """Grava a superodd que acabou de ser postada como tip do 'Envios Cúpula' (aparece no Cúpula Track e liquida igual às
    outras). Usa a fonte estruturada do AutoTracker (odd/linha exatas) + parser próprio da 99play. Se não tem CERTEZA do
    mercado, NÃO grava (regra: não registrar no escuro — fica pra conferir à mão). 1u = limite R$50."""
    if not mid:
        return
    import resultados as R
    jogo, esp = o.get("jogo", ""), o.get("esporte")
    pernas_src = o.get("pernas") or []
    if not pernas_src:
        return
    tips = []
    for p in pernas_src:
        t = _tip_99play(p.get("texto", ""), jogo, esp)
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
    recebida = recebida or datetime.now(timezone.utc).isoformat(timespec="seconds")
    # texto descritivo (o registrar exige texto não-vazio; NÃO pode conter "super odd" nem "limite R$", que disparam travas)
    desc = f"{jogo} · " + " + ".join((p.get("texto") or "") for p in pernas_src)
    if len(tips) == 1:
        tip = dict(tips[0], odd=o.get("odd"), unidades=1.0, casa="99play", periodo=tips[0].get("periodo", "ft"), texto=desc)
        R.registrar("Envios Cúpula", mid, desc, "", recebida, tip_pronta=tip)
    else:
        for t, p in zip(tips, pernas_src):
            t["odd"] = p.get("odd")
            t.setdefault("periodo", "ft")
        R._registrar_combo("Envios Cúpula", str(mid), tips, 1.0, o.get("odd"), desc, recebida)
    log.info(f"AutoTracker: superodd {o.get('id')} planilhada em Envios Cúpula:{mid} @{o.get('odd')}")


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
        "🔥 <b>Super Odd · 99play</b> (limite R$50)",
        cab,
        html.escape(aposta),
        f"📈 {_od(o.get('odd'))}  (normal {_od(o.get('normal'))}{mais})",
        f"💰 Vale <b>1u</b> (R${int(cupula.UNIDADE_BRL)})",
    ]
    if quem:
        linhas.append(f"🔁 <b>Já saiu em outro grupo</b>: {html.escape(', '.join(quem))}")
    if o.get("url"):
        linhas.append(f'🔗 <a href="{html.escape(o["url"])}">abrir na 99play</a>')
    return "\n".join(linhas)


COMO_RENOVAR = ("abra o AutoTracker no Chrome (logado) e toque no favorito <b>Token AutoTracker</b> — uma página "
                "nossa confirma \"token novo ok\".")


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


def postar_99play():
    """Posta no Envios Cúpula as superodds NOVAS da 99play. 1ª vez: marca as atuais como vistas, SEM postar
    (evita despejar todas de uma vez). Só posta jogos que ainda não começaram."""
    if time.time() - _ultima_rodada[0] < 60:
        return
    _ultima_rodada[0] = time.time()
    _avisar_vencendo()
    try:
        of = superodds()
    except TokenVencido:
        _avisar_token_vencido()
        return
    except Exception as ex:
        log.error(f"AutoTracker: leitura falhou ({type(ex).__name__}: {ex})")
        return

    e = _estado()
    agora = time.time()
    agora_dt = datetime.now(timezone.utc)
    e["vistas"] = {k: v for k, v in e.get("vistas", {}).items() if agora - v < 2 * 86400}
    nove = [o for o in of if o.get("casa") == "99play" and o.get("id")]
    primeira = not e.get("iniciado")

    novas = []
    for o in nove:
        nova = o["id"] not in e["vistas"]
        e["vistas"][o["id"]] = agora
        ini = _ini(o)
        odd = o.get("odd") or 99
        if nova and not primeira and ini and ini > agora_dt and odd <= ODD_MAX \
                and (o.get("aumento") or 0) >= GOLDEN_MIN and not (o.get("justa") and odd < o["justa"]):
            novas.append(o)

    if primeira:
        e["iniciado"] = True
        _salvar(e)
        log.info(f"AutoTracker: 1ª vez, {len(nove)} superodds da 99play marcadas como vistas (sem postar)")
        return

    postadas = 0
    for o in novas:
        try:
            resp = cupula._api("sendMessage", chat_id=cupula.GRUPO, message_thread_id=TOPICO_ENVIOS,
                               parse_mode="HTML", disable_web_page_preview=True, text=_texto(o, _repetida(o, agora_dt)))
            postadas += 1
            try:  # grava na planilha (Cúpula Track) — não pode derrubar o post se falhar
                _planilhar(o, (resp or {}).get("message_id"), agora_dt.isoformat(timespec="seconds"))
            except Exception as ex:
                log.error(f"AutoTracker: não planilhou {o.get('id')} ({type(ex).__name__}: {ex})")
            time.sleep(1.5)
        except Exception as ex:
            log.error(f"AutoTracker: falha ao postar {o.get('id')} ({type(ex).__name__}: {ex})")
    _salvar(e)
    if postadas:
        log.info(f"AutoTracker: {postadas} superodds novas da 99play postadas no Envios Cúpula")
