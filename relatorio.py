"""
Relatório das apostas resolvidas, enviado no Telegram, e histórico de todas as apostas.
Chamado pelo atualizar_planilha.py depois de gravar a planilha.

Cada aposta resolvida vai para apostas_historico.json (usado também pelo painel).
Uma aposta entra no relatório na primeira vez que aparece resolvida e ainda não está no histórico.

Precisa no .env: TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID (sem eles, o relatório só vai para o log).
"""
import html
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

PASTA = Path(__file__).parent
ESTADO = PASTA / "relatorio_estado.json"
HISTORICO = PASTA / "apostas_historico.json"
log = logging.getLogger()

GREEN, RED, REEMBOLSO = "✅", "❌", "↩️"
# apostas antes desta data não entram (antes de seguir os grupos, sem método — pedido do usuário)
DATA_CORTE = "2026-09-01"


def depois_do_corte(a):
    dia = (a.get("feita_em") or a.get("data_jogo") or a.get("data") or "")[:10]
    return dia >= DATA_CORTE


ORDEM_CASAS = ["Limitless", "Predict", "Bookmaker", "Polymarket", "Kalshi", "Sx.bet", "Overtime", "4casters", "Cloudbet"]


def _resultado(pnl, reembolso=False):
    if reembolso or abs(pnl) < 0.01:
        return REEMBOLSO
    return GREEN if pnl > 0 else RED


def _data_local(dt_utc):
    return dt_utc.astimezone().date().isoformat()


def ler_historico():
    if HISTORICO.exists():
        return json.loads(HISTORICO.read_text(encoding="utf-8"))
    return []


def _salvar_historico(apostas):
    __import__("seguro").gravar_json(HISTORICO, apostas, ensure_ascii=False, indent=1)


# ---------- POLYMARKET (a API não informa quando resolveu: data = dia em que apareceu resolvida) ----------
MESES = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def data_do_jogo_kalshi(ticker):
    """O código da Kalshi traz a data do jogo: KXNFL1HTOTAL-26OCT01PITCLE -> 2026-10-01."""
    m = re.search(r"-(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(\d{2})", ticker or "")
    return f"20{m.group(1)}-{MESES.index(m.group(2)) + 1:02d}-{m.group(3)}" if m else None


def data_do_jogo_poly(slug, fim=None):
    """O endereço do evento na Polymarket costuma ter a data do jogo (afcq-ben-mau-2026-09-29)."""
    m = re.search(r"\d{4}-\d{2}-\d{2}", slug or "")
    return m.group(0) if m else fim


def _poly_lista(carteira, status):
    r = requests.get("https://data-api.polymarket.com/v2/positions",
                     params={"user": carteira, "status": status, "limit": 500}, timeout=20)
    r.raise_for_status()
    return r.json()["data"]


def polymarket(carteira, dia=None):
    import compras as cp
    try:
        compras = cp.polymarket(carteira)
    except Exception:
        compras = {}
    apostas = []
    for st in ("CLOSED", "REDEEMABLE"):
        for p in _poly_lista(carteira, st):
            pnl = float(p["total_pnl"])
            # depois do resgate o custo zera na API; aí o apostado = tamanho × preço médio
            if float(p.get("current_size") or 0) == 0:
                stake = float(p.get("total_size") or 0) * float(p.get("avg_price") or 0)
            else:
                stake = float(p.get("total_cost_usdc") or 0)
            apostas.append({
                "id": p["token_id"], "casa": "Polymarket",
                "data": (dia.isoformat() if dia else p.get("end_date")),
                "jogo": p["title"], "escolha": p["outcome"], "evento_slug": p.get("event_slug"),
                "data_jogo": data_do_jogo_poly(p.get("event_slug"), p.get("end_date")),
                "inicio": inicio_polymarket(p.get("event_slug")),
                "odd": round(1 / float(p["avg_price"]), 2) if float(p.get("avg_price") or 0) else None,
                "odd_casa": round(1 / float(p["avg_price"]), 2) if float(p.get("avg_price") or 0) else None,
                # mercado resolvido "meio a meio" (cancelado/W.O.: cada cota paga $0,50) = reembolso, não red
                "stake": round(stake, 2), "pnl": round(pnl, 2),
                "res": _resultado(pnl, reembolso=0.05 < float(p.get("current_price") or 0) < 0.95),
            })
            # duas compras no mesmo mercado (ex.: uma tip de cada grupo) viram duas apostas
            apostas[-1:] = cp.dividir_resolvida(apostas[-1], compras.get(p["token_id"], []),
                                                float(p.get("total_size") or 0), _resultado)
    return apostas


# ---------- KALSHI ----------
def kalshi(kget, desde=None):
    import compras as cp
    try:
        compras = cp.kalshi(kget)
    except Exception:
        compras = {}
    apostas, cursor = [], None
    while True:
        params = {"limit": 200}
        if cursor:
            params["cursor"] = cursor
        dados = kget("/trade-api/v2/portfolio/settlements", params)
        acabou = False
        for s in dados.get("settlements", []):
            quando = datetime.fromisoformat(s["settled_time"].replace("Z", "+00:00"))
            if desde and quando < desde:
                acabou = True
                break
            custo = float(s.get("yes_total_cost_dollars") or 0) + float(s.get("no_total_cost_dollars") or 0)
            taxa = float(s.get("fee_cost") or 0)
            pnl = s.get("revenue", 0) / 100 - custo - taxa
            apostas.append({
                "id": f'{s["ticker"]}|{s["settled_time"]}', "casa": "Kalshi", "data": _data_local(quando),
                "quando": quando.isoformat(),
                "ticker": s["ticker"], "jogo": s["ticker"], "data_jogo": data_do_jogo_kalshi(s["ticker"]),
                "escolha": "Sim" if float(s.get("yes_count_fp") or 0) > 0 else "Não",
                # odd real (com a taxa da Kalshi) para a conta fechar; odd_casa = preço da casa, sem taxa (compara com a tip)
                "odd": round((float(s.get("yes_count_fp") or 0) + float(s.get("no_count_fp") or 0)) / (custo + taxa), 2) if custo else None,
                "odd_casa": round((float(s.get("yes_count_fp") or 0) + float(s.get("no_count_fp") or 0)) / custo, 2) if custo else None,
                "stake": round(custo + taxa, 2), "taxa": round(taxa, 2), "pnl": round(pnl, 2),
                "res": _resultado(pnl, reembolso=s.get("market_result") not in ("yes", "no")),
            })
            contratos = float(s.get("yes_count_fp") or 0) + float(s.get("no_count_fp") or 0)
            apostas[-1:] = cp.dividir_resolvida(apostas[-1], compras.get(s["ticker"], []), contratos, _resultado)
        cursor = dados.get("cursor")
        if acabou or not cursor:
            return apostas


def _evento_poly(slug, _cache={}):
    if slug and slug not in _cache:
        try:
            ev = requests.get("https://gamma-api.polymarket.com/events", params={"slug": slug}, timeout=15).json()
            _cache[slug] = ev[0] if ev else {}
        except Exception:
            _cache[slug] = {}
    return _cache.get(slug) or {}


def evento_polymarket(slug):
    """Nome do jogo de um mercado da Polymarket (ex.: "Eagles vs. Bears - Player Props")."""
    return _evento_poly(slug).get("title")


_INICIO_KALSHI = Path(__file__).with_name("kalshi_inicio.json")


def inicio_kalshi(ticker):
    """Horário de início do jogo (UTC, ISO) pelo "milestone" da Kalshi. O código do mercado só traz o dia."""
    if not ticker:
        return None
    evento = "-".join(ticker.split("-")[:2])  # KXNFLREC-26OCT04NEBUF-BUFTJOHNSON26-2 -> KXNFLREC-26OCT04NEBUF
    try:
        cache = json.loads(_INICIO_KALSHI.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    if cache.get(evento):
        return cache[evento]
    try:
        ms = requests.get("https://api.elections.kalshi.com/trade-api/v2/milestones",
                          params={"related_event_ticker": evento, "limit": 5}, timeout=15).json().get("milestones") or []
        inicio = next((m["start_date"] for m in ms if m.get("start_date")), None)
    except Exception:
        return None
    if inicio:
        cache[evento] = inicio
        __import__("seguro").gravar_json(_INICIO_KALSHI, cache, indent=1)
    return inicio


def inicio_polymarket(slug):
    """Horário de início do jogo (UTC, ISO), quando a Polymarket informa."""
    return _evento_poly(slug).get("startTime")


def _kalshi_titulos(apostas):
    for a in apostas:
        if a["casa"] == "Polymarket" and not a.get("evento"):
            a["evento"] = evento_polymarket(a.get("evento_slug"))  # props de jogador: o título não tem os times
        if a["casa"] != "Kalshi" or a["jogo"] != a.get("ticker"):
            continue
        try:
            m = requests.get(f'https://api.elections.kalshi.com/trade-api/v2/markets/{a["ticker"]}', timeout=15).json()["market"]
            if m.get("event_ticker"):  # nome do jogo: "Pittsburgh vs Cleveland: Receptions" (usado para achar o tipster)
                try:
                    a["evento"] = requests.get(f'https://api.elections.kalshi.com/trade-api/v2/events/{m["event_ticker"]}',
                                               timeout=15).json()["event"].get("title")
                except Exception:
                    pass
            titulo, sub = m.get("title") or a["ticker"], (m.get("yes_sub_title") or "").strip()
            if sub and sub.lower() not in titulo.lower():
                titulo += f" ({sub})"
            a["jogo"] = titulo
        except Exception:
            pass


# ---------- SX.BET ----------
def sx_apostas(chave, status):
    """Apostas individuais da Sx.bet (/trades-v3): uma linha por aposta, mesmo no mesmo mercado.
    status: "SETTLED" ou vários separados por vírgula (a API aceita um por vez)."""
    apostas = []
    for st in status.split(","):
        proxima = None
        while True:
            params = {"status": st.strip(), "perPage": 100, "sortAsc": "false"}
            if proxima:
                params["nextKey"] = proxima
            r = requests.get("https://api.sx.bet/trades-v3", params=params, headers={"x-sx-api-key": chave}, timeout=20)
            r.raise_for_status()
            dados = r.json()["data"]
            apostas += [t for t in dados.get("trades", []) if not t.get("isParlay")]
            proxima = dados.get("nextKey")
            if not proxima:
                break
    return apostas


def sx_juntar(trades):
    """A Sx.bet às vezes executa uma aposta em partes (2 trades no mesmo minuto): junta numa só."""
    grupos = []
    for t in sorted(trades, key=lambda t: (t["marketHash"], t["isBettingOutcomeOne"], t["betTime"])):
        ult = grupos[-1] if grupos else None
        if (ult and ult["marketHash"] == t["marketHash"] and ult["isBettingOutcomeOne"] == t["isBettingOutcomeOne"]
                and (datetime.fromisoformat(t["betTime"].replace("Z", "+00:00"))
                     - datetime.fromisoformat(ult["_ultimo"].replace("Z", "+00:00"))).total_seconds() <= 120):
            for k in ("totalStake", "totalReturn", "netTotalReturn"):
                ult[k] = str(int(ult.get(k) or 0) + int(t.get(k) or 0))
            if t.get("settlement") and ult.get("settlement"):
                ult["settlement"] = dict(ult["settlement"], settleReturnAmount=str(
                    int(ult["settlement"].get("settleReturnAmount") or 0) + int(t["settlement"].get("settleReturnAmount") or 0)))
            ult["_ultimo"] = t["betTime"]
        else:
            grupos.append(dict(t, _ultimo=t["betTime"]))
    return grupos


def sx_mercados(hashes, _cache={}):
    """Times, escolhas e resultado de cada mercado da Sx.bet (consulta pública, em lotes)."""
    faltam = [h for h in dict.fromkeys(hashes) if h not in _cache]
    for i in range(0, len(faltam), 25):
        r = requests.get("https://api.sx.bet/markets/find", params={"marketHashes": ",".join(faltam[i:i + 25])}, timeout=20)
        r.raise_for_status()
        for m in r.json()["data"]:
            _cache[m["marketHash"]] = m
    return {h: _cache.get(h, {}) for h in hashes}


def sx_linha(t, m):
    """Campos comuns de uma aposta da Sx.bet (aberta ou resolvida)."""
    stake = int(t["totalStake"]) / 1e6
    retorno = int(t.get("netTotalReturn") or t.get("totalReturn") or 0) / 1e6
    return {
        "id": t["tradeId"], "mercado_id": t["marketHash"], "casa": "Sx.bet",
        "inicio": t["gameTime"].replace("Z", "+00:00") if t.get("gameTime") else None,
        "jogo": f'{m.get("teamOneName")} x {m.get("teamTwoName")}',
        "escolha": m.get("outcomeOneName") if t["isBettingOutcomeOne"] else m.get("outcomeTwoName"),
        "esporte": m.get("sportLabel"), "liga": m.get("leagueLabel"),
        "data_jogo": _data_local(datetime.fromisoformat(t["gameTime"].replace("Z", "+00:00"))) if t.get("gameTime") else None,
        "feita_em": t.get("betTime"),
        "odd": round(int(t["totalReturn"]) / int(t["totalStake"]), 2) if int(t["totalStake"]) else None,
        "stake": round(stake, 2), "possivel": round(retorno, 2),
    }


def sxbet(chave, desde=None):
    trades = sx_juntar(sx_apostas(chave, "SETTLED"))
    mercados = sx_mercados([t["marketHash"] for t in trades])
    apostas = []
    for t in trades:
        m = mercados.get(t["marketHash"], {})
        quando = (datetime.fromtimestamp(m["reportedDate"], tz=timezone.utc) if m.get("reportedDate")
                  else datetime.fromisoformat(t["updatedAt"].replace("Z", "+00:00")))
        if desde and quando < desde:
            continue
        stake = int(t["totalStake"]) / 1e6
        volta = int((t.get("settlement") or {}).get("settleReturnAmount") or 0) / 1e6
        pnl = volta - stake
        a = sx_linha(t, m)
        a.update({"data": _data_local(quando), "quando": quando.isoformat(), "pnl": round(pnl, 2),
                  "res": _resultado(pnl, reembolso=(t.get("settlement") or {}).get("outcome") == 0)})
        apostas.append(a)
    return apostas


# ---------- TEXTO ----------
def _curto(texto, limite=40):
    t = re.sub(r"\s*\((BO\d|Featherweight[^)]*|[^)]*Card[^)]*)\)", "", texto)
    t = t.split(" - ")[0]
    t = re.sub(r"\s+vs\.?\s+|\s+x\s+", " × ", t)
    t = re.sub(r"^(Will )(.*?)( win on \d{4}-\d{2}-\d{2}\?)$", r"\2 vence?", t)
    t = t.strip()
    return t if len(t) <= limite else t[:limite - 1].rstrip() + "…"


def _sinal(v, cifrao=True):
    s = "+" if v >= 0 else "−"
    return f"{s}{'$' if cifrao else ''}{abs(v):.2f}"


def montar_texto(dia, novas, bancas, pendentes):
    e = html.escape
    por_casa = {c: [a for a in novas if a["casa"] == c] for c in ORDEM_CASAS}
    total = sum(a["pnl"] for a in novas)
    g = sum(a["res"] == GREEN for a in novas)
    r = sum(a["res"] == RED for a in novas)
    rb = sum(a["res"] == REEMBOLSO for a in novas)

    linhas = [f"📊 <b>{dia:%d/%m}</b> · <b>{_sinal(total)}</b> · {g}✅ {r}❌ {rb}↩️", "━━━━━━━━━━━━━━━━━━"]
    if novas:
        for casa, ap in por_casa.items():
            if ap:
                pc = sum(a["pnl"] for a in ap)
                cg, cr, crb = (sum(a["res"] == x for a in ap) for x in (GREEN, RED, REEMBOLSO))
                cont = f"{cg}✅ {cr}❌" + (f" {crb}↩️" if crb else "")
                linhas.append(f"<b>{e(casa)}</b>  {_sinal(pc)}  ·  {cont}")
    else:
        linhas.append("Nenhuma aposta resolvida hoje.")
    linhas.append("━━━━━━━━━━━━━━━━━━")

    if bancas:
        linhas.append("💰 <b>Banca por casa</b>")
        tab = []
        for casa in ORDEM_CASAS:
            if casa not in bancas:
                continue
            inicial, atual = bancas[casa]
            if atual is None:
                tab.append(f"{casa:<11}    aguardando")
            else:
                var = f"({_sinal(atual - inicial)})" if inicial is not None else ""
                tab.append(f"{casa:<11}{'$' + format(atual, '.2f'):>9}  {var}")
        linhas.append("<pre>" + e("\n".join(tab)) + "</pre>")

    for casa, ap in por_casa.items():
        if not ap:
            continue
        linhas.append(f"\n<b>{e(casa)}</b>")
        for a in sorted(ap, key=lambda a: -a["pnl"]):
            nome = f'{_curto(a["jogo"])} · {_curto(a["escolha"], 22)}'
            linhas.append(f'{a["res"]} {e(nome)}\n      <code>${a["stake"]:.2f} → {_sinal(a["pnl"], cifrao=False)}</code>')

    if pendentes:
        linhas.append(f"\n<i>Sem relatório de apostas: {e(', '.join(pendentes))}</i>")
    return "\n".join(linhas)


def enviar_telegram(texto, html_mode=False):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        log.warning("Relatório não enviado: falta TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID no .env")
        return False
    # divide em blocos de até ~4000 caracteres, sem cortar linhas (limite do Telegram)
    blocos, atual = [], ""
    for linha in texto.split("\n"):
        if len(atual) + len(linha) > 3900:
            blocos.append(atual)
            atual = ""
        atual += linha + "\n"
    blocos.append(atual)
    for b in blocos:
        dados = {"chat_id": chat, "text": b, "disable_web_page_preview": True}
        if html_mode:
            dados["parse_mode"] = "HTML"
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json=dados, timeout=20)
        r.raise_for_status()
    log.info("Relatório enviado no Telegram")
    return True


def sincronizar(fontes, hoje):
    """Põe no histórico as apostas que resolveram e ainda não estão lá (marcadas como não reportadas).
    Roda a cada 15 min pelo bot e também antes do relatório. Devolve (novas, casas com erro)."""
    estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    historico = ler_historico()
    conhecidas = {(a["casa"], a["id"]) for a in historico}
    # trava extra contra duplicata: mesma aposta com outro código (ex.: mudança no jeito de ler a casa)
    assinaturas = {(a["casa"], a["jogo"], a["escolha"], a["stake"], a["pnl"], a.get("quando")) for a in historico}
    agora = datetime.now(timezone.utc)
    # busca com folga de 2 dias antes da última busca; o histórico evita repetir apostas
    desde = (datetime.fromisoformat(estado["ultimo"]) if "ultimo" in estado else agora - timedelta(hours=24)) - timedelta(days=2)
    novas, erros = [], []
    for casa, buscar in fontes.items():
        try:
            novas += [a for a in buscar(desde) if (a["casa"], a["id"]) not in conhecidas and depois_do_corte(a)
                      and (a["casa"], a["jogo"], a["escolha"], a["stake"], a["pnl"], a.get("quando")) not in assinaturas]
        except Exception as e:
            log.error(f"Histórico {casa}: ERRO -> {e}")
            erros.append(casa)
    if novas:
        _kalshi_titulos(novas)
        for a in novas:
            a["reportada"] = False
            if a["casa"] == "Polymarket" or (a["casa"] == "Overtime" and not a.get("data")):
                # a casa não diz quando resolveu: vale quando apareceu resolvida
                a["data"] = hoje.isoformat()
                a["quando"] = agora.isoformat()
        _salvar_historico(ler_historico() + novas)
        log.info(f"Histórico: {len(novas)} aposta(s) resolvida(s) nova(s)")
    estado["ultimo"] = agora.isoformat()
    __import__("seguro").gravar_json(ESTADO, estado)
    return novas, erros


MANDAR_RELATORIO_TELEGRAM = False  # True volta a mandar o relatório das 23:55 no Telegram


def gerar(dia, fontes, bancas=None, enviar=True):
    """Relatório do dia: todas as apostas do histórico que ainda não foram mandadas no Telegram."""
    if enviar:
        _, erros = sincronizar(fontes, dia)
        historico = ler_historico()
    else:  # teste: só mostra, sem gravar nada
        historico = ler_historico()
        conhecidas = {(a["casa"], a["id"]) for a in historico}
        erros = []
        for casa, buscar in fontes.items():
            try:
                historico += [dict(a, reportada=False) for a in buscar(None if casa == "Polymarket" else datetime.now(timezone.utc) - timedelta(days=2))
                              if (a["casa"], a["id"]) not in conhecidas and depois_do_corte(a)]
            except Exception as e:
                erros.append(casa)
    novas = [a for a in historico if a.get("reportada") is False]
    texto = montar_texto(dia, novas, bancas, erros)
    log.info("Relatório:\n" + texto)
    # desde 23/10/2026 o relatório não vai mais para o Telegram (o usuário usa só o painel); continua sincronizando
    if enviar and (not MANDAR_RELATORIO_TELEGRAM or enviar_telegram(texto, html_mode=True)):
        ids = {(a["casa"], a["id"]) for a in novas}
        historico = ler_historico()
        for a in historico:
            if (a["casa"], a["id"]) in ids:
                a["reportada"] = True
        _salvar_historico(historico)
    return texto
