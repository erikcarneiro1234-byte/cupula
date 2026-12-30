"""26/12/2026 (dono: "pagamentos pelo mercado pago"): assinatura mensal pelo Mercado Pago (Checkout Pro: Pix, cartão, boleto).
- O cliente toca em "Pagar" no painel -> link do Mercado Pago do mês do plano dele.
- O Mercado Pago avisa em /cliente/api/mp/aviso; o painel NÃO confia no aviso: busca o pagamento na API com o token do dono e,
  aprovado, soma 30 dias no "pago até" (cada pagamento só conta uma vez).
- Venceu e não pagou: o robô do cliente para sozinho (ativo() = False).
Token: /opt/clientes/mercadopago.json {"access_token": "APP_USR-..."} (o dono cria em mercadopago.com.br/developers; o painel
nunca mostra)."""
import json
import time
from datetime import date, timedelta
from pathlib import Path

import requests

PASTA = Path("/opt/clientes")
ARQ = PASTA / "mercadopago.json"
API = "https://api.mercadopago.com"
SITE = "https://150-230-229-46.sslip.io/cliente/"
DIAS = 30


def token():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))["access_token"].strip() or None
    except Exception:
        return None


def teste():
    try:
        return bool(json.loads(ARQ.read_text(encoding="utf-8")).get("teste"))
    except Exception:
        return False


def _h():
    return {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}


def criar_link(cid, plano, nome_plano, preco):
    if not token():
        raise RuntimeError("o pagamento ainda não foi configurado pelo dono")
    if preco <= 0:
        raise RuntimeError("plano sem preço")
    corpo = {"items": [{"title": f"Cúpula Auto — plano {nome_plano} (30 dias)", "quantity": 1, "unit_price": float(preco), "currency_id": "BRL"}],
             "external_reference": f"c{cid}:{plano}:{int(time.time())}",
             "notification_url": SITE + "api/mp/aviso",
             "back_urls": {"success": SITE + "?pago=1", "pending": SITE + "?pago=2", "failure": SITE + "?pago=0"},
             "auto_return": "approved", "statement_descriptor": "CUPULA AUTO"}
    r = requests.post(API + "/checkout/preferences", headers=_h(), json=corpo, timeout=20)
    if r.status_code >= 300:
        raise RuntimeError(f"Mercado Pago recusou ({r.status_code})")
    j = r.json()
    return j.get("sandbox_init_point") if teste() else j["init_point"]   # credencial de teste: página de pagamento de teste


def conferir(pid):
    """Busca o pagamento na API. Devolve (cid, plano, valor, status, data) ou None."""
    r = requests.get(f"{API}/v1/payments/{int(pid)}", headers=_h(), timeout=20)
    if r.status_code != 200:
        return None
    p = r.json()
    ref = str(p.get("external_reference") or "")
    if not ref.startswith("c") or ref.count(":") != 2:
        return None
    c, plano, _ = ref.split(":")
    return int(c[1:]), plano, float(p.get("transaction_amount") or 0), p.get("status"), p.get("date_approved")


def novo_vencimento(pago_ate):
    hoje = date.today()
    try:
        base = max(hoje, date.fromisoformat(str(pago_ate)[:10]))
    except Exception:
        base = hoje
    return (base + timedelta(days=DIAS)).isoformat()


def ativo(cli):
    """Robô do cliente pode rodar? admin e teste grátis sim; os outros só com o mês pago."""
    if cli["admin"]:
        return True
    if cli["plano"] == "teste" and not cli["pago_ate"]:   # teste grátis sem data = liberado; com data, vale até ela
        return True
    try:
        return date.fromisoformat(str(cli["pago_ate"])[:10]) >= date.today()
    except Exception:
        return False
