"""
Compras individuais na Polymarket e na Kalshi.

As duas casas juntam numa "posição" tudo o que você comprou no mesmo mercado. Se você entrou duas vezes
(ex.: uma tip de cada grupo), a posição soma as duas. Aqui pegamos cada compra separada, com horário,
valor e preço, para o painel mostrar uma aposta por compra e ligar cada uma ao tipster certo.
"""
from collections import defaultdict
from datetime import datetime, timezone

import requests

JUNTAR_SEGUNDOS = 120  # compras do mesmo mercado com menos de 2 min de diferença = a mesma aposta (ordem em partes)


def _agrupar(itens, chave_tempo):
    """Junta itens muito próximos no tempo (execuções da mesma ordem)."""
    grupos = []
    for it in sorted(itens, key=chave_tempo):
        if grupos and chave_tempo(it) - chave_tempo(grupos[-1][-1]) <= JUNTAR_SEGUNDOS:
            grupos[-1].append(it)
        else:
            grupos.append([it])
    return grupos


def polymarket(carteira):
    """{token_id: [{id, quando (UTC), stake, cotas}]} só com compras (BUY)."""
    atividades, offset = [], 0
    while True:
        r = requests.get("https://data-api.polymarket.com/activity",
                         params={"user": carteira, "limit": 500, "offset": offset}, timeout=30)
        r.raise_for_status()
        lote = r.json()
        atividades += lote
        if len(lote) < 500:
            break
        offset += 500
    por_token = defaultdict(list)
    for a in atividades:
        if a.get("type") == "TRADE" and a.get("side") == "BUY":
            por_token[a["asset"]].append(a)
    saida = {}
    for token, lista in por_token.items():
        saida[token] = [{
            "id": g[0]["transactionHash"][:12],
            "quando": datetime.fromtimestamp(g[0]["timestamp"], tz=timezone.utc).isoformat(),
            "stake": round(sum(float(x["usdcSize"]) for x in g), 4),
            "cotas": sum(float(x["size"]) for x in g),
            # taxa da Poly = o que saiu além de cotas × preço (a tela da Poly mostra o custo sem ela)
            "taxa": round(max(0.0, sum(float(x["usdcSize"]) - float(x["size"]) * float(x["price"]) for x in g)), 4),
        } for g in _agrupar(lista, lambda x: x["timestamp"])]
    return saida


def kalshi(kget):
    """{ticker: [{id, quando (UTC), stake (com taxa), contratos, lado}]} por ordem de compra."""
    fills, cursor = [], None
    while True:
        params = {"limit": 200}
        if cursor:
            params["cursor"] = cursor
        d = kget("/trade-api/v2/portfolio/fills", params)
        fills += d.get("fills", [])
        cursor = d.get("cursor")
        if not cursor or not d.get("fills"):
            break
    por_ordem = defaultdict(list)
    for f in fills:
        if f.get("action") == "buy":
            por_ordem[(f["ticker"], f["order_id"])].append(f)
    saida = defaultdict(list)
    for (ticker, ordem), fs in por_ordem.items():
        contratos = sum(float(f["count_fp"]) for f in fs)
        preco = lambda f: float(f["yes_price_dollars"] if f["side"] == "yes" else f["no_price_dollars"])
        stake = sum(float(f["count_fp"]) * preco(f) + float(f.get("fee_cost") or 0) for f in fs)
        saida[ticker].append({
            "id": ordem[:8], "quando": min(f["created_time"] for f in fs).replace("Z", "+00:00"),
            "stake": round(stake, 4), "contratos": contratos, "lado": fs[0]["side"],
            "taxa": round(sum(float(f.get("fee_cost") or 0) for f in fs), 4),
        })
    for lista in saida.values():
        lista.sort(key=lambda c: c["quando"])
    return dict(saida)


def _local(iso):
    return datetime.fromisoformat(iso).astimezone().replace(tzinfo=None).isoformat(timespec="minutes")


def dividir_resolvida(a, lista, total_cotas, resultado):
    """Uma aposta resolvida (posição) -> uma por compra. O que cada cota pagou vale igual para todas."""
    if not lista:
        return [a]
    custo = sum(c["stake"] for c in lista)
    por_cota = (custo + a["pnl"]) / total_cotas if total_cotas else 0  # 1 = ganhou, 0 = perdeu, meio = reembolso parcial
    saida = []
    for c in lista:
        cotas = c.get("cotas") or c.get("contratos") or 0
        pnl = cotas * por_cota - c["stake"]
        saida.append(dict(a, id=a["id"] if len(lista) == 1 else f'{a["id"]}#{c["id"]}', feita_em=c["quando"], stake=round(c["stake"], 2),
                          pnl=round(pnl, 2), taxa=round(c.get("taxa") or 0, 2), odd=round(cotas / c["stake"], 2) if c["stake"] else a.get("odd"),
                          res=resultado(pnl, reembolso=a.get("res") == "↩️")))
    return saida


def dividir_aberta(a, lista, preco_atual):
    """Uma aposta aberta (posição) -> uma por compra, com o valor atual de cada parte."""
    if not lista:
        return [a]
    saida = []
    for c in lista:
        cotas = c.get("cotas") or c.get("contratos") or 0
        saida.append(dict(a, id=a.get("id") if len(lista) == 1 else f'{a.get("id", "")}#{c["id"]}', quando=_local(c["quando"]), stake=round(c["stake"], 2),
                          possivel=round(cotas, 2), taxa=round(c.get("taxa") or 0, 2), odd=round(cotas / c["stake"], 2) if c["stake"] else a.get("odd"),
                          valor_atual=round(cotas * preco_atual, 2) if preco_atual is not None else None))
    return saida
