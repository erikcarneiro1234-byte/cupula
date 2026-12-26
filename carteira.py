"""
Saldo de uma carteira (MetaMask) direto da blockchain, em dólar (26/11/2026, Wallet do Cúpula Track). Só LÊ: com o endereço
público consulta os saldos (nada de chave, nada de transação). Stablecoins valem US$1; ETH/POL/BNB pelo preço da CoinGecko.
"""
import requests

REDES = {  # rede: (RPC público, moeda nativa (id CoinGecko), {token: (contrato, casas decimais)})
    "Ethereum": ("https://ethereum-rpc.publicnode.com", "ethereum", {"USDC": ("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", 6),
                                                                      "USDT": ("0xdAC17F958D2ee523a2206206994597C13D831ec7", 6)}),
    "Polygon": ("https://polygon-bor-rpc.publicnode.com", "polygon-ecosystem-token", {
        "USDC": ("0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", 6), "USDC.e": ("0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174", 6),
        "USDT": ("0xc2132D05D31c914a87C6611C10748AEb04B58e8F", 6)}),
    "Base": ("https://base-rpc.publicnode.com", "ethereum", {"USDC": ("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", 6)}),
    "Arbitrum": ("https://arbitrum-one-rpc.publicnode.com", "ethereum", {"USDC": ("0xaf88d065e77c8cC2239327C5EDb3A432268e5831", 6),
                                                                          "USDC.e": ("0xFF970A61A04b1cA14834A43f5dE4533eBDDB5CC8", 6),
                                                                          "USDT": ("0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9", 6)}),
    "Optimism": ("https://optimism-rpc.publicnode.com", "ethereum", {"USDC": ("0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", 6),
                                                                      "USDC.e": ("0x7F5c764cBc14f9669B88837ca1490cCa17c31607", 6)}),
    "BNB": ("https://bsc-rpc.publicnode.com", "binancecoin", {"USDC": ("0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", 18),
                                                              "USDT": ("0x55d398326f99059fF775485246999027B3197955", 18)}),
}
NATIVA = {"ethereum": "ETH", "polygon-ecosystem-token": "POL", "binancecoin": "BNB", "solana": "SOL"}
# 26/12 (dono: "tem que ler todas minhas wallets"): vários endereços (EVM 0x... e Solana) separados por espaço, somados
SOL_RPC = "https://api.mainnet-beta.solana.com"   # 26/12: o publicnode pede token para ler tokens
SOL_TOKENS = {"USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "USDT": "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}


def _evm_ok(e):
    import re
    return bool(re.fullmatch(r"0x[0-9a-fA-F]{40}", e or ""))


def _sol_ok(e):
    import re
    return bool(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", e or ""))


def enderecos(texto):
    import re
    return [e for e in re.split(r"[\s,;]+", (texto or "").strip()) if e]


def endereco_ok(e):
    """um ou mais endereços (EVM ou Solana), todos válidos."""
    es = enderecos(e)
    return bool(es) and all(_evm_ok(x) or _sol_ok(x) for x in es)


def _sol(end, preco):
    def rpc(m, p):
        r = requests.post(SOL_RPC, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
        return r["result"]
    itens = []
    q = rpc("getBalance", [end])["value"] / 1e9
    if q > 0 and preco and q * preco >= 0.01:
        itens.append(["Solana", "SOL", round(q, 6), round(q * preco, 2)])
    for nome, mint in SOL_TOKENS.items():
        contas = rpc("getTokenAccountsByOwner", [end, {"mint": mint}, {"encoding": "jsonParsed"}])["value"]
        q = sum(float(c["account"]["data"]["parsed"]["info"]["tokenAmount"]["uiAmount"] or 0) for c in contas)
        if q >= 0.01:
            itens.append(["Solana", nome, round(q, 4), round(q, 2)])
    return itens


def _rpc(url, metodo, params):
    r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}, timeout=15).json()
    return int(r["result"], 16)


def ler(endereco):
    """{"total": US$, "itens": [[rede, moeda, quantidade, US$], ...]} ou None se alguma rede não respondeu (não guarda conta pela metade).
    Vários endereços: soma tudo; a rede leva o fim do endereço ("Polygon …c851")."""
    es = enderecos(endereco)
    if not endereco_ok(endereco):
        return None
    if len(es) > 1 or _sol_ok(es[0]):
        itens = []
        for e in es:
            r = _ler_um(e)
            if r is None:
                return None
            itens += [[f"{x[0]} …{e[-4:]}" if len(es) > 1 else x[0]] + x[1:] for x in r["itens"]]
        return {"total": round(sum(x[3] for x in itens), 2), "itens": sorted(itens, key=lambda x: -x[3])}
    return _ler_um(es[0])


def _ler_um(endereco):
    try:
        precos = requests.get("https://api.coingecko.com/api/v3/simple/price",
                              params={"ids": ",".join(NATIVA), "vs_currencies": "usd"}, timeout=15).json()
    except Exception:
        precos = {}
    itens = []
    if _sol_ok(endereco):
        try:
            return {"total": 0, "itens": _sol(endereco, (precos.get("solana") or {}).get("usd"))}
        except Exception:
            return None
    try:
        for rede, (rpc, nativa, tokens) in REDES.items():
            for nome, (contrato, casas) in tokens.items():
                q = _rpc(rpc, "eth_call", [{"to": contrato, "data": "0x70a08231" + endereco[2:].lower().rjust(64, "0")}, "latest"]) / 10 ** casas
                if q >= 0.01:
                    itens.append([rede, nome, round(q, 4), round(q, 2)])
            q = _rpc(rpc, "eth_getBalance", [endereco, "latest"]) / 1e18
            preco = (precos.get(nativa) or {}).get("usd")
            if q > 0 and preco and q * preco >= 0.01:
                itens.append([rede, NATIVA[nativa], round(q, 6), round(q * preco, 2)])
    except Exception:
        return None
    return {"total": round(sum(x[3] for x in itens), 2), "itens": sorted(itens, key=lambda x: -x[3])}
