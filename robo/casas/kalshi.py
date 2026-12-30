"""Kalshi pela API oficial (24/12/2026, dono: "coloquei saldo na kalshi, agora dá pra testar os EV+").
Chave do dono em /opt/cupula/modelo_nba/dd (kalshi_key_id.txt + kalshi.key), a mesma do serviço de duplo/triplo-duplo.
Só leitura de preço sem chave; ordem e saldo com a assinatura RSA-PSS."""
import base64, time, uuid
from pathlib import Path

import requests

BASE = "https://api.elections.kalshi.com"
API = "/trade-api/v2"
CHAVES = Path("/opt/cupula/modelo_nba/dd")


def _assinar(metodo, caminho):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    kid = (CHAVES / "kalshi_key_id.txt").read_text().strip()
    chave = serialization.load_pem_private_key((CHAVES / "kalshi.key").read_bytes(), password=None)
    ts = str(int(time.time() * 1000))
    sig = chave.sign((ts + metodo + caminho).encode(), padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                                                   salt_length=padding.PSS.DIGEST_LENGTH), hashes.SHA256())
    return {"KALSHI-ACCESS-KEY": kid, "KALSHI-ACCESS-TIMESTAMP": ts, "KALSHI-ACCESS-SIGNATURE": base64.b64encode(sig).decode(),
            "Content-Type": "application/json"}


def api(metodo, caminho, corpo=None):
    r = requests.request(metodo, BASE + API + caminho, headers=_assinar(metodo, API + caminho.split("?")[0]), json=corpo, timeout=30)
    for espera in (2, 5):   # 24/12: 429 = muitas consultas seguidas -> espera e tenta de novo
        if r.status_code != 429:
            break
        time.sleep(espera)
        r = requests.request(metodo, BASE + API + caminho, headers=_assinar(metodo, API + caminho.split("?")[0]), json=corpo, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Kalshi {r.status_code}: {r.text[:200]}")
    return r.json() if r.text else {}


def mercado(ticker):
    return requests.get(BASE + API + f"/markets/{ticker}", timeout=20).json().get("market") or {}


def saldo():
    return float(api("GET", "/portfolio/balance").get("balance_dollars") or 0)


def garantir_saldo(ticker, usd):
    """24/12: o saldo da Kalshi fica dividido por "exchange_index" (gaveta) e a ordem só usa a gaveta do mercado (NBA = 3).
    O app deles move sozinho; pela API a gente move: tira da gaveta com mais saldo o que faltar (+ 2% de folga)."""
    idx = int(mercado(ticker).get("exchange_index") or 0)
    gav = {int(g["exchange_index"]): float(g["balance"]) for g in api("GET", "/portfolio/balance").get("balance_breakdown") or []}
    falta = usd * 1.02 - gav.get(idx, 0)
    if falta <= 0:
        return True
    for o, v in sorted(gav.items(), key=lambda kv: -kv[1]):
        if o == idx or v <= 0:
            continue
        mover = min(v, falta)
        api("POST", "/portfolio/intra_exchange_instance_transfer",
            {"source": "event_contract", "destination": "event_contract", "amount": int(mover * 10000),
             "source_exchange_shard": o, "destination_exchange_shard": idx, "client_transfer_id": str(uuid.uuid4())})
        falta -= mover
        if falta <= 0.0001:
            break
    time.sleep(2)   # a transferência é processada em segundo plano
    return falta <= 0.0001


def taxa(P):
    return 0.07 * P * (1 - P)   # quem compra na hora (taker)


def odd(P):
    return 1 / (P + taxa(P))


def comprar(ticker, lado, contratos, preco):
    """Compra NA HORA até esse preço e cancela o resto (immediate_or_cancel). 24/12: a Kalshi desligou o /portfolio/orders (410):
    V2 = POST /portfolio/events/orders, preço sempre o do SIM em dólar; comprar o SIM = "bid"; comprar o NÃO = "ask" (vender o SIM)
    a 1 − preço do NÃO. Devolve (executados, custo em US$ com a taxa, id)."""
    preco_sim = preco if lado == "yes" else 1 - preco
    corpo = {"ticker": ticker, "side": "bid" if lado == "yes" else "ask", "count": str(int(contratos)), "price": f"{preco_sim:.2f}",
             "time_in_force": "immediate_or_cancel", "self_trade_prevention_type": "taker_at_cross",
             "client_order_id": str(uuid.uuid4())}
    garantir_saldo(ticker, contratos * (preco + taxa(preco)))
    r = api("POST", "/portfolio/events/orders", corpo)
    feitos = float(r.get("fill_count") or 0)
    if not feitos:
        return 0, 0.0, r.get("order_id")
    media_sim = float(r.get("average_fill_price") or preco_sim)
    custo_un = (media_sim if lado == "yes" else 1 - media_sim) + float(r.get("average_fee_paid") or taxa(preco))
    return feitos, round(feitos * custo_un, 2), r.get("order_id")
