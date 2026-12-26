"""
Cloudbet: saldo e apostas pela API oficial (chave CLOUDBET_API_KEY no .env, gerada em cloudbet.com/en/player/api).
Só LEITURA: o bot nunca aposta por aqui. A conta é em USDT desde 30/10/2026 (antes USDC); 1 = 1 dólar.
Nomes dos jogos/ligas e horário de início vêm do feed de odds da própria Cloudbet (/v2/odds/events/{id}).
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

CASA = "Cloudbet"
MOEDA = "USDT"  # moeda em que o bot aposta (o usuário trocou o saldo de USDC para USDT em 30/10/2026)
MOEDAS = ("USDC", "USDT")  # as duas valem 1 dólar: apostas antigas são em USDC
API = "https://sports-api.cloudbet.com/pub"
DESDE = "2026-10-29T00:00:00Z"  # casa adicionada em 29/10/2026: apostas antes disso não existem
_CACHE_EVENTOS = Path(__file__).with_name("cloudbet_eventos.json")


def _chave():
    if not os.getenv("CLOUDBET_API_KEY"):
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).with_name(".env"))
    chave = os.getenv("CLOUDBET_API_KEY", "").strip()
    if not chave:
        raise RuntimeError("falta CLOUDBET_API_KEY no .env")
    return chave


def proxy():
    """25/12 (dono: "a conta que estou usando em conjunto com a casa limita exclusivamente pra apostar pelo proxy"): com
    CLOUDBET_PROXY no .env (o dono põe; ex. http://usuario:senha@host:porta), TODA chamada à API da Cloudbet sai por esse
    proxy. Sem ele, direto (como antes). Proxy configurado e fora do ar = a chamada falha (nunca cai para o direto)."""
    _chave()
    p = os.getenv("CLOUDBET_PROXY", "").strip()
    partes = p.split(":")
    if p and "://" not in p and len(partes) == 4 and partes[1].isdigit():   # formato do Multilogin: host:porta:usuário:senha
        from urllib.parse import quote
        p = f"http://{quote(partes[2], safe='')}:{quote(partes[3], safe='')}@{partes[0]}:{partes[1]}"
    elif p and "://" not in p:
        p = "http://" + p
    return {"proxies": {"http": p, "https": p}} if p else {}


def _get(caminho, params=None):
    r = requests.get(API + caminho, headers={"X-API-Key": _chave()}, params=params, timeout=20, **proxy())
    r.raise_for_status()
    return r.json()


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _ler_cache():
    try:
        return json.loads(_CACHE_EVENTOS.read_text(encoding="utf-8"))
    except Exception:
        return {}  # cache corrompido/ausente: busca de novo


def _evento(eid, cache):
    """Times, liga, esporte e horário do jogo. Jogo já terminado fica no cache para sempre."""
    e = cache.get(str(eid))
    if e and e.get("_fim"):
        return e
    try:
        d = _get(f"/v2/odds/events/{eid}")
    except Exception:
        return e or {}
    nome = lambda t: (t or {}).get("name")
    e = {"casa_time": nome(d.get("home")), "fora": nome(d.get("away")), "nome": d.get("name"),
         "liga": (d.get("competition") or {}).get("name"), "esporte": (d.get("sport") or {}).get("name"),
         "inicio": d.get("cutoffTime"), "_fim": d.get("endTime") or d.get("resultedTime")}
    cache[str(eid)] = e
    return e


def _jogo(e):
    if e.get("fora") and e.get("casa_time"):
        return f'{e["casa_time"]} × {e["fora"]}'
    return e.get("nome") or "?"


def _escolha(sel):
    """"Over" + linha da URL do mercado ("basketball.totals/over?total=220.5") quando o nome não traz a linha."""
    nome = sel.get("outcomeName") or (sel.get("marketUrl") or "").split("/")[-1].split("?")[0].title()
    params = (sel.get("marketUrl") or "").split("?", 1)[1] if "?" in (sel.get("marketUrl") or "") else ""
    linha = next((v for k, v in (p.split("=", 1) for p in params.split("&") if "=" in p)
                  if k in ("total", "handicap")), None)
    if linha and linha not in nome:
        nome = f"{nome} {linha}"
    return nome


def _local(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone() if iso else None


def _todas():
    """Todas as apostas (menos as rejeitadas), com os dados que o painel usa."""
    itens, offset = [], 0
    while True:
        d = _get("/v4/bets", {"from": DESDE, "limit": 50, "offset": offset})
        itens += d.get("items", [])
        if not d.get("hasNext"):
            break
        offset += 50
    cache = _ler_cache()
    saida = []
    for b in itens:
        if b.get("state") == "REJECTED" or (b.get("currency") or MOEDA) not in MOEDAS:
            continue
        sels = b.get("selections") or ([b["selection"]] if b.get("selection") else [])
        evs = [_evento(s.get("eventId"), cache) for s in sels]
        stake, preco = _num(b.get("stake")) or 0.0, _num(b.get("price"))
        criada = _local(b.get("createTime"))
        inicio = min((e["inicio"] for e in evs if e.get("inicio")), default=None)
        saida.append({
            "id": b.get("betId"), "casa": CASA,
            # mercado exato da aposta simples: liga a aposta manual ao aviso da Cúpula do mesmo mercado (tipster no painel)
            "mercado_url": sels[0].get("marketUrl") if len(sels) == 1 else None,
            "evento_id": sels[0].get("eventId") if len(sels) == 1 else None,
            "jogo": " + ".join(_jogo(e) for e in evs) if evs else "?",
            "escolha": " + ".join(_escolha(s) for s in sels),
            "mercado": " + ".join(s.get("marketName") or "" for s in sels).strip(" +") or None,
            "liga": evs[0].get("liga") if evs else None,
            "esporte": evs[0].get("esporte") if len({e.get("esporte") for e in evs}) == 1 else None,
            "odd": round(preco, 2) if preco else None, "odd_casa": round(preco, 3) if preco else None,
            "stake": round(stake, 6), "taxa": 0,  # exato (o valor em R$ vem dele)
            "possivel": round(stake * preco if preco else (_num(b.get("potentialReturnAmount")) or 0), 6),
            "feita_em": criada.isoformat() if criada else None,
            "quando": criada.replace(tzinfo=None).isoformat(timespec="minutes") if criada else None,
            "inicio": inicio, "data_jogo": _local(inicio).date().isoformat() if inicio else None,
            "_estado": b.get("state"), "_liquidada": bool(b.get("isSettled")), "_resultado": b.get("result"),
            "_ganho_perda": _num(b.get("winLoss")), "_fim": b.get("completeTime"), "_preco": preco or 0.0,
        })
    try:
        __import__("seguro").gravar_json(_CACHE_EVENTOS, cache, ensure_ascii=False)
    except Exception:
        pass
    return saida


def _limpa(a):
    return {k: v for k, v in a.items() if not k.startswith("_")}


def _aberta(a):
    return not a["_liquidada"] and a["_estado"] not in ("CANCELLED", "COMPLETED")


def disponivel(moeda=MOEDA):
    """Saldo livre só na moeda em que o bot aposta."""
    return _num(_get(f"/v1/account/currencies/{moeda}/balance").get("amount")) or 0.0


def saldo():
    """(disponível, em aposta) em dólar. O saldo da API já vem sem o valor das apostas abertas."""
    disponivel = 0.0
    for moeda in MOEDAS:
        try:
            disponivel += _num(_get(f"/v1/account/currencies/{moeda}/balance").get("amount")) or 0.0
        except Exception:
            pass
    return disponivel, sum(a["stake"] for a in _todas() if _aberta(a))


def abertas():
    return [dict(_limpa(a), valor_atual=None) for a in _todas() if _aberta(a)]


def _retorno(a):
    """Quanto voltou para a conta (stake incluído)."""
    s, p, r = a["stake"], a["_preco"], a["_resultado"]
    if a["_estado"] == "CANCELLED" or r == "PUSH":
        return s
    if r == "WIN":
        return s * p
    if r == "HALF_WIN":
        return s / 2 * p + s / 2
    if r == "HALF_LOSS":
        return s / 2
    if r in ("CASHED_OUT", "PARTIAL") and a["_ganho_perda"] is not None:
        return s + a["_ganho_perda"]  # winLoss = lucro/prejuízo do bilhete
    return 0.0


def resolvidas():
    import relatorio
    saida = []
    for a in _todas():
        if _aberta(a):
            continue
        pnl = round(_retorno(a) - a["stake"], 6)
        if a["_ganho_perda"] is not None and abs(a["_ganho_perda"] - pnl) > 0.01:
            pnl = round(a["_ganho_perda"], 6)  # a casa diz o valor exato (arredondamento, regra especial)
        item = dict(_limpa(a), pnl=pnl,
                    res=relatorio._resultado(pnl, reembolso=a["_estado"] == "CANCELLED" or a["_resultado"] == "PUSH"))
        fim = _local(a["_fim"])
        if fim:
            item["data"], item["quando"] = fim.date().isoformat(), fim.isoformat(timespec="seconds")
        saida.append(item)
    return saida


if __name__ == "__main__":
    d, e = saldo()
    print(f"Cloudbet: disponível ${d:.2f} | em aposta ${e:.2f}")
    for a in abertas():
        print("ABERTA", a["jogo"], "|", a["escolha"], a["odd"], a["stake"], a["inicio"])
    for a in resolvidas():
        print("RESOLVIDA", a["jogo"], "|", a["escolha"], a["odd"], a["stake"], a["pnl"], a["res"])
