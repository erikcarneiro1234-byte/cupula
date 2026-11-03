"""
Overtime Markets (rede Optimism): saldo e apostas lidos direto da blockchain, sem chave de API.
Cada aposta é um "ticket" (um contrato). O valor apostado é exatamente o que sai da conta
(a taxa da Overtime é paga pela casa, não pelo apostador), e a odd é 1 / totalQuote do ticket.
Nomes de jogos/jogadores/mercados vêm da API pública da Overtime (games-info, players-info, market-types).
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

CONTA = "0xfAe497C1c91f4eFB8C776B9EAa7479a2B3112c82"  # conta inteligente da Overtime (Optimism)
RPCS = ["https://mainnet.optimism.io", "https://optimism-rpc.publicnode.com", "https://1rpc.io/op",
        "https://optimism.drpc.org", "https://op-pokt.nodies.app"]
SPORTS_AMM = "0xFb4e4811C7A811E098A556bD79B64c20b479E431"
USDC = "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85"  # USDC nativo da Optimism (6 casas)
API = "https://api.overtime.io/overtime-v2"
PASTA = Path(__file__).parent / "overtime_abi"
_CACHE_JOGOS = Path(__file__).with_name("overtime_jogos.json")


_vez = 0


def _com_rpc(funcao):
    """Roda funcao(w3) num servidor público da Optimism; se ele recusar ("429 Too Many Requests") ou cair,
    tenta o próximo. Vai alternando o primeiro a ser usado para dividir as consultas entre eles."""
    global _vez
    from web3 import Web3
    ultimo = None
    for i in range(len(RPCS)):
        url = RPCS[(_vez + i) % len(RPCS)]
        try:
            resultado = funcao(Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 20})))
            _vez = (_vez + i + 1) % len(RPCS)
            return resultado
        except Exception as e:
            ultimo = e
    raise RuntimeError(f"Overtime: nenhum servidor da Optimism respondeu ({ultimo})")


def _w3():
    return _com_rpc(lambda w3: (w3.eth.block_number, w3)[1])


def _abi(nome):
    return json.loads((PASTA / f"{nome}.json").read_text(encoding="utf-8"))


def _tickets(w3):
    """Endereços dos tickets da conta: (ativos, resolvidos)."""
    from web3 import Web3
    amm = w3.eth.contract(Web3.to_checksum_address(SPORTS_AMM), abi=_abi("sportsamm"))
    man = w3.eth.contract(amm.functions.manager().call(), abi=_abi("manager"))
    conta = Web3.to_checksum_address(CONTA)
    na = man.functions.numOfActiveTicketsPerUser(conta).call()
    nr = man.functions.numOfResolvedTicketsPerUser(conta).call()
    ativos = man.functions.getActiveTicketsPerUser(0, na, conta).call() if na else []
    resolvidos = man.functions.getResolvedTicketsPerUser(0, nr, conta).call() if nr else []
    return ativos, resolvidos


def contagem():
    """(tickets ativos, resolvidos) — consulta rápida para saber se apareceu ou resolveu aposta."""
    return _com_rpc(_contagem)


def _contagem(w3):
    from web3 import Web3
    amm = w3.eth.contract(Web3.to_checksum_address(SPORTS_AMM), abi=_abi("sportsamm"))
    man = w3.eth.contract(amm.functions.manager().call(), abi=_abi("manager"))
    conta = Web3.to_checksum_address(CONTA)
    return man.functions.numOfActiveTicketsPerUser(conta).call(), man.functions.numOfResolvedTicketsPerUser(conta).call()


def _jogo(game_id):
    """{teams, tournamentName, ...} de um jogo (guardado em cache depois que termina)."""
    try:
        cache = json.loads(_CACHE_JOGOS.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    if game_id in cache and cache[game_id].get("isGameFinished"):
        return cache[game_id]
    try:
        r = requests.get(f"{API}/games-info/{game_id}", timeout=20)
        info = r.json() if r.ok else {}
    except Exception:
        info = {}
    if info:
        cache[game_id] = info
        __import__("seguro").gravar_json(_CACHE_JOGOS, cache, ensure_ascii=False)
    return info or cache.get(game_id) or {}


_TIPOS, _JOGADORES = None, None


def _tipos():
    global _TIPOS
    if _TIPOS is None:
        try:
            _TIPOS = requests.get(f"{API}/market-types", timeout=20).json()
        except Exception:
            _TIPOS = _abi("market_types")
    return _TIPOS


def _jogador(pid):
    global _JOGADORES
    if not pid:
        return None
    if _JOGADORES is None:
        try:
            _JOGADORES = requests.get(f"{API}/players-info", timeout=30).json()
        except Exception:
            _JOGADORES = {}
    return (_JOGADORES.get(str(pid)) or {}).get("playerName")


def _linha(v):
    v = v / 100
    return f"{v:+g}" if v else "0"


def _perna(t, i):
    """Uma seleção do ticket -> {jogo, mercado, escolha, inicio, liga, odd}."""
    game_id, sport_id, tipo, maturity, status, linha, jogador, posicao, odd = t.functions.markets(i).call()
    gid = "0x" + game_id.hex()
    info = _jogo(gid)
    times = info.get("teams") or []
    casa_t = next((x["name"] for x in times if x.get("isHome")), None)
    fora_t = next((x["name"] for x in times if not x.get("isHome")), None)
    jogo = f"{casa_t} × {fora_t}" if casa_t and fora_t else (info.get("tournamentName") or gid[:12])
    mt = _tipos().get(str(tipo)) or {}
    mercado = mt.get("name") or f"Mercado {tipo}"
    saidas = mt.get("outcomes") or []
    lado = saidas[posicao] if posicao < len(saidas) else str(posicao)
    nome_jog = _jogador(jogador)
    if not saidas and info.get("positionNames") and posicao < len(info["positionNames"]):
        escolha = info["positionNames"][posicao]  # futuros (campeão, MVP...)
    else:
        # "home over" -> "San Antonio Spurs Over 30.5", "away or draw" -> "OKC Thunder ou Empate"
        palavras = {"home": casa_t or "Casa", "away": fora_t or "Fora", "draw": "Empate", "or": "ou",
                    "yes": "Sim", "no": "Não", "odd": "Ímpar", "even": "Par",
                    "over": f"Over {linha / 100:g}", "under": f"Under {linha / 100:g}"}
        escolha = " ".join(palavras.get(p, p) for p in lado.split(" "))
        # handicap: a linha é do mandante; para o visitante, inverte o sinal
        if "spread" in (mt.get("key") or "").lower() or "handicap" in mercado.lower():
            escolha += f" {_linha(linha if lado.startswith('home') else -linha)}"
    if nome_jog:
        escolha = f"{nome_jog} · {escolha}"
    try:
        esporte = (json.loads((PASTA / "sports.json").read_text(encoding="utf-8")).get(str(sport_id)) or {}).get("sport")
    except Exception:
        esporte = None
    return {
        "jogo": jogo, "mercado": mercado, "escolha": escolha, "liga": info.get("tournamentName"), "esporte": esporte,
        "inicio": datetime.fromtimestamp(maturity, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "fim": info.get("finishedTimestamp"),  # ms: quando o jogo acabou (= quando a aposta resolveu)
        "odd": round(1e18 / odd, 2) if odd else None, "game_id": gid,
    }


def _ler_ticket(w3, endereco):
    t = w3.eth.contract(endereco, abi=_abi("ticket"))
    f = t.functions
    n = f.numOfMarkets().call()
    pernas = [_perna(t, i) for i in range(n)]
    buy_in = f.buyInAmount().call() / 1e6
    quote = f.totalQuote().call() / 1e18
    criado = datetime.fromtimestamp(f.createdAt().call(), tz=timezone.utc)
    resolvido, cancelado = f.resolved().call(), f.cancelled().call()
    ganhou, perdeu = f.isUserTheWinner().call(), f.isTicketLost().call()
    final = f.finalPayout().call() / 1e6
    if n == 1:
        p = pernas[0]
        jogo, escolha, mercado = p["jogo"], p["escolha"], p["mercado"]
    else:
        jogo = f"Múltipla ({n} seleções)"
        escolha = " + ".join(f'{p["jogo"]}: {p["escolha"]}' for p in pernas)
        mercado = "Múltipla"
    inicio = min(p["inicio"] for p in pernas)
    return {
        "id": endereco, "casa": "Overtime", "jogo": jogo, "escolha": escolha, "mercado": mercado,
        "liga": pernas[0]["liga"], "pernas": pernas,
        "esporte": pernas[0]["esporte"] if len({p["esporte"] for p in pernas}) == 1 else None,
        "odd": round(1 / quote, 2) if quote else None, "odd_casa": round(1 / quote, 2) if quote else None,
        "stake": round(buy_in, 2), "taxa": 0, "possivel": round(buy_in / quote, 2) if quote else None,
        "feita_em": criado.isoformat(), "quando": criado.astimezone().replace(tzinfo=None).isoformat(timespec="minutes"),
        "inicio": inicio, "data_jogo": datetime.fromisoformat(inicio.replace("Z", "+00:00")).astimezone().date().isoformat(),
        "_resolvido": resolvido, "_cancelado": cancelado, "_ganhou": ganhou, "_perdeu": perdeu, "_final": final,
    }


_CACHE_RESOLVIDOS = Path(__file__).with_name("overtime_tickets.json")
_ultimo = (0, None)


def _todos():
    """(ativos, resolvidos) já lidos. Ticket resolvido não muda mais: fica guardado e não é relido.
    A leitura completa vale por 50 s (saldo, abertas e resolvidas usam a mesma)."""
    global _ultimo
    import time
    if _ultimo[1] and time.time() - _ultimo[0] < 50:
        return _ultimo[1]
    try:
        guardados = json.loads(_CACHE_RESOLVIDOS.read_text(encoding="utf-8"))
    except Exception:
        guardados = {}

    def ler(w3):
        ativos, resolvidos = _tickets(w3)
        lidos_r = [guardados.get(a) or _ler_ticket(w3, a) for a in resolvidos]
        return [_ler_ticket(w3, a) for a in ativos], lidos_r

    ativos, resolvidos = _com_rpc(ler)
    novos = {a["id"]: a for a in resolvidos if a["_resolvido"] and a["id"] not in guardados}
    if novos:
        guardados.update(novos)
        __import__("seguro").gravar_json(_CACHE_RESOLVIDOS, guardados, ensure_ascii=False)
    _ultimo = (time.time(), (ativos, resolvidos))
    return ativos, resolvidos


def saldo():
    """(disponível, em aposta) em dólar. Ticket ganho e ainda não resgatado conta como disponível."""
    from web3 import Web3
    ativos, _ = _todos()
    abi = [{"name": "balanceOf", "type": "function", "stateMutability": "view",
            "inputs": [{"type": "address"}], "outputs": [{"type": "uint256"}]}]
    disponivel = _com_rpc(lambda w3: w3.eth.contract(Web3.to_checksum_address(USDC), abi=abi).functions
                          .balanceOf(Web3.to_checksum_address(CONTA)).call()) / 1e6
    em_aposta = 0.0
    for a in ativos:
        if a["_cancelado"]:
            disponivel += a["stake"]
        elif a["_ganhou"]:
            disponivel += a["possivel"] or 0
        elif not a["_perdeu"]:
            em_aposta += a["stake"]
    return disponivel, em_aposta


def _limpa(a):
    return {k: v for k, v in a.items() if not k.startswith("_") and k != "pernas"}


def abertas():
    """Tickets ainda em jogo (formato do abertas.py)."""
    ativos, _ = _todos()
    return [dict(_limpa(a), valor_atual=None) for a in ativos
            if not (a["_cancelado"] or a["_ganhou"] or a["_perdeu"])]


def resolvidas():
    """Tickets já decididos (formato do relatorio.py): ganhos/perdidos/cancelados, resgatados ou não."""
    import relatorio
    ativos, resolvidos = _todos()
    saida = []
    for a in ativos + resolvidos:
        if not (a["_resolvido"] or a["_cancelado"] or a["_ganhou"] or a["_perdeu"]):
            continue
        if a["_cancelado"]:
            retorno = a["stake"]
        elif a["_ganhou"]:
            retorno = a["_final"] if a["_resolvido"] and a["_final"] else (a["possivel"] or 0)
        else:
            retorno = 0.0
        pnl = round(retorno - a["stake"], 2)
        item = dict(_limpa(a), pnl=pnl, res=relatorio._resultado(pnl, reembolso=a["_cancelado"]))
        fins = [p.get("fim") for p in a.get("pernas", []) if p.get("fim")]
        if fins and not a["_cancelado"]:  # resolveu quando terminou o último jogo do ticket (não quando o bot viu)
            # o resultado entra na Overtime uns minutos depois do fim do jogo (Pelicans × Pacers: fim 23:51,
            # resolvido 00:00) — é nessa hora que conta no saldo
            fim = datetime.fromtimestamp(max(fins) / 1000 + 20 * 60, tz=timezone.utc).astimezone()
            item["data"], item["quando"] = fim.date().isoformat(), fim.isoformat(timespec="seconds")
        saida.append(item)
    return saida


if __name__ == "__main__":
    d, e = saldo()
    print(f"Overtime: disponível ${d:.2f} | em aposta ${e:.2f}")
    for a in abertas():
        print("ABERTA", a["jogo"], "|", a["escolha"], a["odd"], a["stake"])
    for a in resolvidas():
        print("RESOLVIDA", a["jogo"], "|", a["escolha"], a["odd"], a["stake"], a["pnl"], a["res"])
