"""
Teste: a API oficial da Cloudbet aceita aposta em mercado de JOGADOR (rebotes, pontos...)?
Faz UMA aposta de $0,10 (USDC) em "Over" de rebotes de um jogador do próximo jogo da NBA,
aceitando só a mesma odd ou melhor, e mostra se foi aceita ou recusada (e o motivo).

  py teste_cloudbet.py            -> só mostra qual aposta faria (não aposta)
  py teste_cloudbet.py --apostar  -> faz a aposta de $0,10
"""
import json
import sys
import time
import uuid

import requests

import cloudbet as cb

SITE = "https://www.cloudbet.com/sports-api/c/v6/sports/events/{}?entities=all&locale=en"
MERCADO = "basketball.player_props_rebounds_player_ou_incl_ot"
VALOR = "0.1"


def escolher():
    jogos = [e for e in cb._get("/v2/odds/competitions/basketball-usa-nba").get("events", [])
             if e.get("type") == "EVENT_TYPE_EVENT" and e.get("status") == "TRADING"]
    for e in sorted(jogos, key=lambda e: e["cutoffTime"]):
        d = requests.get(SITE.format(e["id"]), headers={"User-Agent": "Mozilla/5.0"}, timeout=20).json()
        subs = (d.get("markets", {}).get(MERCADO) or {}).get("submarkets", {})
        for s in subs.values():
            for sel in s.get("selections", []):
                if sel["outcome"] == "over" and sel["status"] == "SELECTION_ENABLED" and sel.get("price"):
                    return e, sel
    return None, None


def main():
    jogo, sel = escolher()
    if not sel:
        print("Nenhum mercado de rebotes de jogador aberto agora. Tente mais perto dos jogos.")
        return
    print(f"Jogo: {jogo['name']} ({jogo['cutoffTime']})")
    print(f"Mercado: {sel['marketUrl']}  @ {sel['price']}  |  valor: ${VALOR}")
    if "--apostar" not in sys.argv:
        print("\n(nada apostado; rode com --apostar para fazer a aposta de teste)")
        return
    ref = str(uuid.uuid4())
    corpo = {"referenceId": ref, "currency": cb.MOEDA, "stake": VALOR, "acceptPartialStake": False,
             "priceChange": {"value": "BETTER"},
             "selection": {"eventId": str(jogo["id"]), "marketUrl": sel["marketUrl"], "price": str(sel["price"])}}
    r = requests.post(cb.API + "/v4/bets/place/straight", headers={"X-API-Key": cb._chave()}, json=corpo, timeout=20)
    print("\nResposta:", r.status_code, r.text[:600])
    for _ in range(8):
        time.sleep(3)
        itens = cb._get("/v4/bets", {"referenceIds": ref}).get("items", [])
        if itens:
            b = itens[0]
            print("Situação:", b.get("state"), "|", b.get("rejectionCode") or "", "| odd", b.get("price"))
            if b.get("state") != "PENDING_ACCEPTANCE":
                print("\n✅ ACEITA: a API aposta em mercado de jogador." if b.get("state") == "ACCEPTED"
                      else "\n❌ Não foi aceita (veja o motivo acima).")
                return
    print("Ainda processando; confira em Minhas apostas na Cloudbet.")


if __name__ == "__main__":
    main()
