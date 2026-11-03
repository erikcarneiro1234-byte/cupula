"""
Apostas em aberto de todas as casas, para o painel.
Salva em abertas_cache.json; o bot do Telegram atualiza a cada 5 min e a atualização das 23:55 também.

Cada aposta: casa, jogo, escolha, odd, stake (apostado), valor_atual (quanto vale agora, se a casa informa),
possivel (retorno total se ganhar), quando (feita em), data_jogo.
"""
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

PASTA = Path(__file__).parent
CACHE = PASTA / "abertas_cache.json"
log = logging.getLogger()


def _local(dt_utc):
    return dt_utc.astimezone().replace(tzinfo=None).isoformat(timespec="minutes")


def _r(v):
    return None if v is None else round(v, 2)


def _evento_poly(slug):
    import relatorio
    return relatorio.evento_polymarket(slug)


def _inicio_poly(slug):
    import relatorio
    return relatorio.inicio_polymarket(slug)


def polymarket(carteira):
    import compras as cp
    r = requests.get("https://data-api.polymarket.com/v2/positions",
                     params={"user": carteira, "status": "OPEN", "limit": 500}, timeout=20)
    r.raise_for_status()
    try:
        compras = cp.polymarket(carteira)
    except Exception:
        compras = {}
    saida = []
    for p in r.json()["data"]:
        if p["status"] != "OPEN":  # a lista "OPEN" também traz as já resolvidas ainda não resgatadas
            continue
        preco = float(p.get("avg_price") or 0)
        saida.append({
            "casa": "Polymarket", "jogo": p["title"], "escolha": p["outcome"],
            "evento_slug": p.get("event_slug"), "evento": _evento_poly(p.get("event_slug")),
            "odd": _r(1 / preco) if preco else None, "odd_casa": _r(1 / preco) if preco else None,
            "stake": _r(float(p.get("total_cost_usdc") or 0)),
            "valor_atual": _r(float(p.get("current_value") or 0)), "possivel": _r(float(p.get("current_size") or 0)),
            "quando": _local(datetime.fromtimestamp(p["last_event_at"], tz=timezone.utc)) if p.get("last_event_at") else None,
            "data_jogo": p.get("end_date"), "id": p["token_id"],
            "inicio": _inicio_poly(p.get("event_slug")),
        })
        preco = float(p.get("current_price") or 0) if p.get("current_price") is not None else None
        saida[-1:] = cp.dividir_aberta(saida[-1], compras.get(p["token_id"], []), preco)
    return saida


def kalshi(kget):
    import compras as cp
    dados = kget("/trade-api/v2/portfolio/positions", {"limit": 200, "count_filter": "position"})
    try:
        compras = cp.kalshi(kget)
    except Exception:
        compras = {}
    saida, eventos = [], {}
    for m in dados.get("market_positions", []):
        pos = float(m.get("position_fp") or 0)
        if pos == 0:
            continue
        info = requests.get(f'https://api.elections.kalshi.com/trade-api/v2/markets/{m["ticker"]}', timeout=15).json()["market"]
        ev = info.get("event_ticker")
        if ev and ev not in eventos:
            try:
                eventos[ev] = requests.get(f"https://api.elections.kalshi.com/trade-api/v2/events/{ev}", timeout=15).json()["event"].get("title")
            except Exception:
                eventos[ev] = None
        sim = pos > 0
        contratos = abs(pos)
        custo = float(m.get("market_exposure_dollars") or 0) + float(m.get("fees_paid_dollars") or 0)
        lance = info.get("yes_bid_dollars") if sim else info.get("no_bid_dollars")
        escolha = (info.get("yes_sub_title") if sim else info.get("no_sub_title")) or ""
        jogo = eventos.get(ev) or info.get("title") or m["ticker"]
        quando_jogo = info.get("occurrence_datetime") or info.get("expected_expiration_time")
        # o código do mercado traz a data do jogo (ex.: KXNFL1HTOTAL-26OCT01PITCLE -> 01/10/2026)
        mt = re.search(r"-(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(\d{2})", m["ticker"])
        meses = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
        saida.append({
            "casa": "Kalshi", "jogo": jogo, "ticker": m["ticker"],
            "escolha": f'{"Sim" if sim else "Não"} · {escolha}' if escolha else ("Sim" if sim else "Não"),
            "odd": _r(contratos / custo) if custo else None, "stake": _r(custo),
            "taxa": _r(float(m.get("fees_paid_dollars") or 0)),
            "odd_casa": _r(contratos / float(m.get("market_exposure_dollars") or 0)) if float(m.get("market_exposure_dollars") or 0) else None,
            "valor_atual": _r(contratos * float(lance)) if lance else None, "possivel": _r(contratos),
            "quando": _local(datetime.fromisoformat(m["last_updated_ts"].replace("Z", "+00:00"))) if m.get("last_updated_ts") else None,
            "data_jogo": (f"20{mt.group(1)}-{meses.index(mt.group(2)) + 1:02d}-{mt.group(3)}" if mt else
                          _local(datetime.fromisoformat(quando_jogo.replace("Z", "+00:00")))[:10] if quando_jogo else None),
            "id": m["ticker"],
        })
        lado = "yes" if sim else "no"
        saida[-1:] = cp.dividir_aberta(saida[-1], [c for c in compras.get(m["ticker"], []) if c["lado"] == lado],
                                       float(lance) if lance else None)
    return saida


def sxbet(chave):
    import relatorio
    trades = relatorio.sx_juntar(relatorio.sx_apostas(chave, "MATCHED,LOCKED"))
    mercados = relatorio.sx_mercados([t["marketHash"] for t in trades])
    saida = []
    for t in trades:
        a = relatorio.sx_linha(t, mercados.get(t["marketHash"], {}))
        a.update({"valor_atual": None, "quando": _local(datetime.fromisoformat(t["betTime"].replace("Z", "+00:00")))
                  if t.get("betTime") else None})
        saida.append(a)
    return saida


def predict(carteira, chave):
    r = requests.get(f"https://api.predict.fun/v1/positions/{carteira}", headers={"x-api-key": chave}, timeout=20)
    r.raise_for_status()
    saida = []
    for p in r.json()["data"]:
        m = p["market"]
        if m.get("resolution"):
            continue
        cotas = int(p["amount"]) / 1e18
        preco = float(p.get("averageBuyPriceUsd") or 0)
        data = re.search(r"\d{4}-\d{2}-\d{2}", (m.get("categorySlug") or "") + " " + (m.get("question") or ""))
        saida.append({
            "casa": "Predict", "jogo": m.get("question") or m.get("title"), "escolha": p["outcome"]["name"],
            "odd": _r(1 / preco) if preco else None, "stake": _r(cotas * preco),
            "valor_atual": _r(float(p.get("valueUsd") or 0)), "possivel": _r(cotas),
            "quando": None, "data_jogo": data.group(0) if data else None,
        })
    return saida


def limitless(carteira):
    r = requests.get(f"https://api.limitless.exchange/portfolio/{carteira}/positions", timeout=20)
    r.raise_for_status()
    saida = []
    for p in r.json().get("clob", []) + r.json().get("group", []):
        mercado = p.get("market") or {}
        for lado, v in (p.get("positions") or {}).items():
            custo = int(v.get("cost") or 0) / 1e6
            if not custo:
                continue
            preco = int(v.get("fillPrice") or 0) / 1e6
            saida.append({
                "casa": "Limitless", "jogo": mercado.get("title") or mercado.get("slug") or "Mercado Limitless",
                "escolha": "Sim" if lado == "yes" else "Não", "odd": _r(1 / preco) if preco else None,
                "stake": _r(custo), "valor_atual": _r(int(v.get("marketValue") or 0) / 1e6),
                "possivel": _r(custo / preco) if preco else None, "quando": None,
                "data_jogo": (mercado.get("deadline") or mercado.get("expirationDate") or "")[:10] or None,
            })
    return saida


def bookmaker_abertas():
    import bookmaker
    return [{"casa": a.get("casa", "Bookmaker"), "jogo": a["jogo"], "escolha": f'{a["mercado"]}: {a["escolha"]}' if a.get("mercado") else a["escolha"],
             "odd": a["odd"], "stake": a["stake"], "valor_atual": None,
             "possivel": _r(a["stake"] + a["ganho"] if a.get("ganho") is not None else a["stake"] * a["odd"]),
             "quando": a.get("quando"), "data_jogo": a.get("data_jogo"), "liga": a.get("liga"),
             "inicio": a.get("inicio"), "odd_casa": a.get("odd_casa"), "id": a["id"],
             "mercado": a.get("mercado"), "escolha_pura": a["escolha"]}
            for a in bookmaker.ler_apostas() if a["status"] == "aberta"]


def atualizar():
    """Busca as abertas de todas as casas e salva no cache. Casa que der erro mantém o que tinha antes."""
    import atualizar_planilha as ap
    fontes = {  # só as casas ativas (as outras foram desativadas em 21/10/2026; funções continuam acima)
        "Overtime": lambda: __import__("overtime").abertas(),
        "Polymarket": lambda: polymarket(ap.POLY_WALLET),
        "Kalshi": lambda: kalshi(ap.kalshi_get),
        "Cloudbet": lambda: __import__("cloudbet").abertas(),
    }
    anterior = ler_cache()
    por_casa = {}
    for casa, buscar in fontes.items():
        try:
            por_casa[casa] = buscar()
        except Exception as e:
            log.error(f"Abertas {casa}: ERRO -> {e}")
            por_casa[casa] = [a for a in anterior.get("apostas", []) if a["casa"] == casa]
    cache = {"atualizado": datetime.now().isoformat(timespec="minutes"),
             "apostas": [a for lista in por_casa.values() for a in lista]}
    __import__("seguro").gravar_json(CACHE, cache, ensure_ascii=False, indent=1)
    return cache


def ler_cache():
    try:  # arquivo estragado (ex.: PC desligou gravando) não pode travar o painel: recomeça vazio
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {"atualizado": None, "apostas": []}


def todas():
    """Cache das casas com API + Bookmaker (sempre na hora, direto dos prints)."""
    cache = ler_cache()
    return cache["atualizado"], cache["apostas"] + bookmaker_abertas()


# ---------------- painel ao vivo ----------------
SALDOS = PASTA / "saldos_cache.json"


def atualizar_saldos():
    """Saldo de agora (disponível + em aposta) das casas com integração, para o painel mostrar o dia ao vivo."""
    import atualizar_planilha as ap
    saldos = ler_saldos().get("casas", {})
    for casa, buscar in ap.CASAS.items():
        try:
            disp, aposta = buscar()
            if aposta is None:  # Predict sem chave: usa o em aberto que já tinha
                aposta = (saldos.get(casa) or {}).get("aberto", 0)
            saldos[casa] = {"disponivel": round(disp, 2), "aberto": round(aposta, 2)}
        except Exception as e:
            log.error(f"Saldo ao vivo {casa}: ERRO -> {e}")
    cache = {"atualizado": datetime.now().isoformat(timespec="minutes"), "casas": saldos}
    __import__("seguro").gravar_json(SALDOS, cache, ensure_ascii=False, indent=1)
    return cache


def ler_saldos():
    try:  # arquivo estragado (ex.: PC desligou gravando) não pode travar o painel: recomeça vazio
        return json.loads(SALDOS.read_text(encoding="utf-8"))
    except Exception:
        return {"atualizado": None, "casas": {}}


def atualizar_ao_vivo():
    """O que o bot roda a cada 5 min: apostas abertas, saldos e apostas resolvidas (histórico)."""
    from datetime import date
    import atualizar_planilha as ap
    import relatorio
    atualizar()
    atualizar_saldos()
    try:  # tips novas dos canais (para saber de qual grupo veio cada aposta)
        import leitor_tips
        import tipsters
        leitor_tips.buscar()
        # aposta ambígua (mesmo jogo em mais de um grupo): abre as tips candidatas no mini-app
        import bookmaker
        historico = relatorio.ler_historico()
        ids = {(a["casa"], a["id"]) for a in historico}
        historico += [a for a in bookmaker.resolvidas_para_relatorio() if (a["casa"], a["id"]) not in ids]
        _, abertas_agora = todas()
        apostas = historico + [dict(a, feita_em=a.get("quando")) for a in abertas_agora]
        faltam = tipsters.faltando_detalhes(apostas, leitor_tips.ler_tips()["tips"], limite=20)
        if faltam:
            log.info(f"Tips: abrindo {leitor_tips.abrir_detalhes(faltam)} tip(s) no mini-app para desempatar")
    except Exception as e:
        log.error(f"Tips: ERRO -> {e}")
    relatorio.sincronizar(ap.fontes_apostas(date.today()), date.today())
