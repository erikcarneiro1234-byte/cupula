"""
Preenche a planilha "Saldo da Gringa.xlsx" com os saldos do dia de cada casa.

Uso:
  py atualizar_planilha.py            -> busca os saldos e grava na linha de hoje
  py atualizar_planilha.py --teste    -> só mostra os valores, não grava nada
  py atualizar_planilha.py --data 2026-10-01   -> grava numa data específica

A planilha precisa estar FECHADA no Excel na hora de gravar.
Casas sem integração (ou que falharem) ficam como estão, para preencher à mão.
"""
import argparse
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import os

import requests
from dotenv import load_dotenv
from openpyxl import load_workbook

load_dotenv(Path(__file__).with_name(".env"))

PLANILHA = Path(r"C:\Users\PC\Desktop\Saldo da Gringa.xlsx")
LOG = Path(__file__).with_name("planilha.log")

# Endereços públicos das carteiras (não são senhas)
POLY_WALLET = "0x30805BC6c10DA89863416de1a253483d4b2f7Ce6"
SX_WALLET = "0x5D9f3E4AA1233c67F6D8A16972aac94354D91218"
LIMITLESS_WALLET = "0x2aCC5F92964BBBDD1D620A39C2FE2237E2Cf994E"
PREDICT_WALLET = "0xBd5F5114514cb83B283F218DbAF870e720A19c13"

POLYGON_RPCS = ["https://1rpc.io/matic", "https://polygon.drpc.org", "https://polygon-bor-rpc.publicnode.com"]
PUSD = "0xC011a7E12a19f7B1f670d46F03B03f3342E82DFB"  # moeda de caixa da Polymarket (6 casas)
USDC_E = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"
BASE_RPCS = ["https://mainnet.base.org", "https://base-rpc.publicnode.com", "https://1rpc.io/base"]
USDC_BASE = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
BSC_RPCS = ["https://bsc-dataseed.bnbchain.org", "https://bsc-rpc.publicnode.com", "https://1rpc.io/bnb"]
USDT_BSC = "0x55d398326f99059fF775485246999027B3197955"  # 18 casas decimais

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    # pythonw (agendador) roda sem janela: aí não existe sys.stdout
    handlers=[logging.FileHandler(LOG, encoding="utf-8")] + ([logging.StreamHandler(sys.stdout)] if sys.stdout else []),
)
log = logging.getLogger()


def saldo_erc20(rpcs, token, carteira, casas_decimais=6):
    dados = "0x70a08231" + carteira.lower().removeprefix("0x").rjust(64, "0")
    ultimo_erro = None
    for rpc in rpcs:
        try:
            r = requests.post(rpc, timeout=15, json={
                "jsonrpc": "2.0", "id": 1, "method": "eth_call",
                "params": [{"to": token, "data": dados}, "latest"],
            }).json()
            if "result" in r:
                return int(r["result"], 16) / 10 ** casas_decimais
            ultimo_erro = r.get("error")
        except Exception as e:
            ultimo_erro = e
    raise RuntimeError(f"nenhum RPC respondeu: {ultimo_erro}")


def polymarket():
    disponivel = sum(saldo_erc20(POLYGON_RPCS, t, POLY_WALLET) for t in (PUSD, USDC_E))
    r = requests.get("https://data-api.polymarket.com/v2/value", params={"user": POLY_WALLET}, timeout=20)
    r.raise_for_status()
    em_aposta = float(r.json()["data"]["value"])
    return disponivel, em_aposta


def sxbet():
    # Saldo só sai com chave de API (SX_API_KEY no .env). "Em aposta" = valor travado em apostas abertas.
    chave = os.getenv("SX_API_KEY", "").strip()
    if not chave:
        raise RuntimeError("falta SX_API_KEY no .env")
    meta = requests.get("https://api.sx.bet/metadata/obv3", timeout=20).json()["data"]["activeAsset"]
    r = requests.get("https://api.sx.bet/user/balance-v3", headers={"x-sx-api-key": chave}, timeout=20)
    r.raise_for_status()
    div = 10 ** meta["decimals"]
    disponivel = em_aposta = 0.0
    for b in r.json()["data"]["balances"]:
        if b["tokenAddress"].lower() != meta["baseToken"].lower():
            continue
        if SX_WALLET.lower() not in (b["userAddress"].lower(), b["wallet"].lower()):
            log.warning(f"Sx.bet: chave é da conta {b['userAddress']}, não de {SX_WALLET}")
        disponivel += (int(b["availableAmount"]) + int(b.get("pendingAvailableAmount") or 0)) / div
        em_aposta += (int(b["escrowedAmount"]) + int(b.get("pendingEscrowAmount") or 0)) / div
    return disponivel, em_aposta


def limitless():
    disponivel = saldo_erc20(BASE_RPCS, USDC_BASE, LIMITLESS_WALLET)
    r = requests.get(f"https://api.limitless.exchange/portfolio/{LIMITLESS_WALLET}/positions", timeout=20)
    r.raise_for_status()
    dados = r.json()
    em_aposta = 0.0
    # valores vêm em unidades de USDC (1 USDC = 1000000); CLOB traz o valor de mercado de cada lado
    for p in dados.get("clob", []) + dados.get("group", []):
        for lado in (p.get("positions") or {}).values():
            em_aposta += int(lado.get("marketValue") or 0) / 1e6
    for p in dados.get("amm", []):
        # AMM não informa valor de mercado; usa o valor investido
        em_aposta += int(p.get("collateralAmount") or 0) / 1e6
    return disponivel, em_aposta


def predict():
    disponivel = saldo_erc20(BSC_RPCS, USDT_BSC, PREDICT_WALLET, casas_decimais=18)
    chave = os.getenv("PREDICT_API_KEY", "").strip()
    if not chave:
        # sem chave, só o saldo disponível; "Em aposta" fica para preencher à mão
        return disponivel, None
    r = requests.get(f"https://api.predict.fun/v1/positions/{PREDICT_WALLET}", headers={"x-api-key": chave}, timeout=20)
    r.raise_for_status()
    dados = r.json()
    if dados.get("cursor"):
        log.warning("Predict: há mais de uma página de posições, só a primeira foi somada")
    em_aposta = sum(float(p.get("valueUsd") or 0) for p in dados["data"])
    return disponivel, em_aposta


def kalshi_get(caminho, params=None):
    # O saldo da Kalshi fica na conta dela, não na carteira: precisa da chave de API (ID + arquivo .pem no .env).
    import base64
    import time
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    key_id = os.getenv("KALSHI_API_KEY_ID", "").strip()
    pem = os.getenv("KALSHI_PRIVATE_KEY_PATH", "").strip()
    if not key_id or not pem:
        raise RuntimeError("falta KALSHI_API_KEY_ID / KALSHI_PRIVATE_KEY_PATH no .env")
    pem = Path(pem) if Path(pem).is_absolute() else Path(__file__).with_name(pem)
    chave = serialization.load_pem_private_key(pem.read_bytes(), password=None)

    ts = str(int(time.time() * 1000))
    msg = (ts + "GET" + caminho).encode()
    if isinstance(chave, rsa.RSAPrivateKey):
        assinatura = chave.sign(msg, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH), hashes.SHA256())
    else:  # Ed25519
        assinatura = chave.sign(msg)
    r = requests.get("https://api.elections.kalshi.com" + caminho, params=params, timeout=20, headers={
        "KALSHI-ACCESS-KEY": key_id,
        "KALSHI-ACCESS-TIMESTAMP": ts,
        "KALSHI-ACCESS-SIGNATURE": base64.b64encode(assinatura).decode(),
    })
    r.raise_for_status()
    return r.json()


def kalshi():
    dados = kalshi_get("/trade-api/v2/portfolio/balance")
    return dados["balance"] / 100, dados.get("portfolio_value", 0) / 100


# nome da casa na planilha -> função que devolve (saldo disponível, valor em aposta)
# Ativas: Overtime, Polymarket, Kalshi e Cloudbet (automáticas; Polymarket e Kalshi reativadas em 26/10/2026, Cloudbet desde 29/10) e 4casters (manual, ver bookmaker.CASA).
CASAS = {
    "Overtime": lambda: __import__("overtime").saldo(),
    "Polymarket": polymarket,
    "Kalshi": kalshi,
    "Cloudbet": lambda: __import__("cloudbet").saldo(),
}
CASAS_DESATIVADAS = {  # sacou tudo em 05/10/2026; para reativar, volte a casa para CASAS
    "Sx.bet": sxbet,
    "Limitless": limitless,
    "Predict": predict,
}


def fontes_apostas(dia=None):
    import relatorio
    return {  # casas desativadas (Sx.bet, Limitless, Predict, Bookmaker) saíram daqui; o histórico delas fica
        "Overtime": lambda desde: __import__("overtime").resolvidas(),
        "Polymarket": lambda desde: relatorio.polymarket(POLY_WALLET),
        "Kalshi": lambda desde: relatorio.kalshi(kalshi_get, desde),
        "Cloudbet": lambda desde: __import__("cloudbet").resolvidas(),
        "Manual": lambda desde: __import__("bookmaker").resolvidas_para_relatorio(),  # 4casters (e Bookmaker antigas)
    }


def rodar_relatorio(dia, enviar, ws=None):
    # nunca deixa um erro do relatório ou do painel atrapalhar a planilha
    try:
        import painel
        import relatorio
        bancas = painel.bancas_do_dia(dia, ws) if ws is not None else None
        relatorio.gerar(dia, fontes_apostas(dia), bancas=bancas, enviar=enviar)
    except Exception as e:
        log.error(f"Relatório: ERRO -> {e}")
    if enviar:
        atualizar_painel(ws)


def atualizar_painel(ws=None, buscar_abertas=True):
    if buscar_abertas:
        try:
            import abertas
            abertas.atualizar()
        except Exception as e:
            log.error(f"Abertas: ERRO -> {e}")
    try:
        import painel
        log.info(f"Painel atualizado: {painel.gerar_painel(ws)}")
    except Exception as e:
        log.error(f"Painel: ERRO -> {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teste", action="store_true")
    ap.add_argument("--data")
    args = ap.parse_args()
    if args.data:
        dia = date.fromisoformat(args.data)
    else:
        agora = datetime.now()
        if agora.hour == 23 and agora.minute >= 50:
            dia = date.today()  # rodou no horário agendado
        else:
            # rodou atrasado (PC estava desligado às 23:55, ex.: sábado -> domingo):
            # os saldos contam como fechamento do dia anterior
            dia = date.today() - timedelta(days=1)

    resultados = {}
    for casa, buscar in CASAS.items():
        try:
            disp, aposta = buscar()
            if aposta is None:  # "Em aposta" é preenchido à mão
                resultados[casa] = (round(disp, 2), None)
                log.info(f"{casa}: disponível ${disp:.2f} | em aposta: preencher à mão")
                continue
            resultados[casa] = (round(disp, 2), round(aposta, 2))
            log.info(f"{casa}: disponível ${disp:.2f} | em aposta ${aposta:.2f} | total ${disp + aposta:.2f}")
        except Exception as e:
            log.error(f"{casa}: ERRO ao buscar saldo -> {e}")

    # Bookmaker: respostas dadas no Telegram (podem ser de dias anteriores, se respondeu atrasado)
    bookmaker = {}
    try:
        import bookmaker as bk
        bookmaker = bk.guardadas(consumir=not args.teste)
        if not bk.bot_ativo():  # com o bot_telegram.py rodando, é ele que lê as respostas
            bookmaker.update(bk.coletar(consumir=not args.teste))
        for d, (disp, aposta) in sorted(bookmaker.items()):
            log.info(f"Bookmaker ({d:%d/%m}): disponível ${disp:.2f} | em aposta ${aposta:.2f} (resposta no Telegram)")
        if not bookmaker:
            log.info("Bookmaker: sem resposta no Telegram ainda")
    except Exception as e:
        log.error(f"Bookmaker: ERRO ao ler resposta -> {e}")

    if args.teste or not (resultados or bookmaker):
        rodar_relatorio(dia, enviar=False)
        return

    def nao_gravou():
        log.error("Planilha aberta no Excel, não consegui gravar. Feche e rode de novo.")
        if bookmaker:
            bk.devolver(bookmaker)
        rodar_relatorio(dia, enviar=True)
        esperar_bookmaker(dia)
        sys.exit(1)

    try:
        wb = load_workbook(PLANILHA)
    except PermissionError:
        nao_gravou()
    ws = wb["Registro"]
    gravadas, bk_gravadas = set(), {}
    for linha in range(2, ws.max_row + 1):
        d, casa = ws.cell(linha, 1).value, ws.cell(linha, 2).value
        if isinstance(d, datetime):
            d = d.date()
        if d == dia and casa in resultados:
            disp, aposta = resultados[casa]
            ws.cell(linha, 4).value = disp
            if aposta is not None:
                ws.cell(linha, 5).value = aposta
            gravadas.add(casa)
        elif casa == bk.CASA and d in bookmaker:
            disp, aposta = bookmaker[d]
            ws.cell(linha, 4).value, ws.cell(linha, 5).value = round(disp, 2), round(aposta, 2)
            bk_gravadas[d] = bookmaker[d]
    faltando = set(resultados) - gravadas
    if faltando:
        log.error(f"Não achei linha de {dia:%d/%m/%Y} para: {', '.join(faltando)}")
    wb.calculation.fullCalcOnLoad = True
    try:
        __import__("seguro").salvar_planilha(wb, PLANILHA)
    except PermissionError:
        nao_gravou()
    log.info(f"Planilha atualizada ({dia:%d/%m/%Y}): {', '.join(sorted(gravadas)) or 'nada'}")
    if bk_gravadas:
        log.info(f"Bookmaker gravada: {', '.join(f'{d:%d/%m}' for d in sorted(bk_gravadas))}")
        try:
            bk.confirmar(bk_gravadas)
        except Exception as e:
            log.error(f"Bookmaker: ERRO ao confirmar no Telegram -> {e}")
    rodar_relatorio(dia, enviar=True, ws=ws)
    esperar_bookmaker(dia)


def gravar_bookmaker(respostas):
    """Grava as respostas da Bookmaker. Levanta PermissionError se a planilha estiver aberta."""
    import bookmaker as bk
    wb = load_workbook(PLANILHA)
    ws = wb["Registro"]
    gravadas = {}
    for linha in range(2, ws.max_row + 1):
        d, casa = ws.cell(linha, 1).value, ws.cell(linha, 2).value
        if isinstance(d, datetime):
            d = d.date()
        if casa == __import__("bookmaker").CASA and d in respostas:
            disp, aposta = respostas[d]
            ws.cell(linha, 4).value, ws.cell(linha, 5).value = round(disp, 2), round(aposta, 2)
            gravadas[d] = respostas[d]
    wb.calculation.fullCalcOnLoad = True
    __import__("seguro").salvar_planilha(wb, PLANILHA)
    log.info(f"Bookmaker gravada: {', '.join(f'{d:%d/%m}' for d in sorted(gravadas)) or 'nenhuma linha encontrada'}")
    if gravadas:
        bk.confirmar(gravadas)
        atualizar_painel(ws, buscar_abertas=False)


def esperar_bookmaker(dia, minutos=60):
    """Pergunta o saldo da Bookmaker logo depois do relatório e grava assim que você responder."""
    import time
    import bookmaker as bk
    try:
        bk.perguntar(dia)
        log.info("Bookmaker: pergunta enviada no Telegram, esperando resposta")
    except Exception as e:
        log.error(f"Bookmaker: ERRO ao perguntar -> {e}")
        return
    if bk.bot_ativo():
        log.info("Bookmaker: o bot do Telegram vai gravar a resposta")
        return
    fim = time.time() + minutos * 60
    respostas, avisou = {}, False
    while time.time() < fim:
        try:
            respostas.update(bk.coletar(espera=max(1, min(50, int(fim - time.time())))))
        except Exception as e:
            log.error(f"Bookmaker: ERRO ao ler resposta -> {e}")
            time.sleep(30)
            continue
        if respostas:
            try:
                gravar_bookmaker(respostas)
                respostas = {}
            except PermissionError:
                if not avisou:
                    bk._api("sendMessage", chat_id=bk._chat(),
                            text="📂 Recebi! A planilha está aberta: feche que eu gravo em seguida.")
                    avisou = True
                time.sleep(30)
                continue
        if not respostas and not bk.pendentes():
            return
    if respostas:
        bk.devolver(respostas)  # grava na próxima execução
        log.info("Bookmaker: planilha continuou aberta, resposta guardada para a próxima execução")
    else:
        log.info(f"Bookmaker: sem resposta em {minutos} min, a pergunta fica pendente")


if __name__ == "__main__":
    main()
