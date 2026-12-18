"""Filtros que o nosso robô usa para escolher as apostas da Golazo vindas do AutoTracker (versão de 18/12/2026).

Entrada: cada item da lista "itens" de GET https://api.autotracker.app.br/oportunidades (Bearer = token do AutoTracker).
Uso:
    for item in sorted(itens, key=lambda i: -(i.get("ev") or 0)):
        motivo = motivo_para_nao_apostar(item)
        if motivo is None:
            ...  # vai ao livro da Golazo, confere a odd de AGORA (passo 2) e aposta
O arquivo não tem senha, token nem nada nosso: é só a régua.
"""
import math
import time
from datetime import datetime, timezone

# ------------------------------------------------------------------ RÉGUA
CASA = "golazo44"          # nome da Golazo no feed do AutoTracker
ODD_MIN = 1.60             # não pega odd abaixo disso
EV_MIN = 0.02              # EV mínimo de 2%, JÁ DESCONTADA a comissão da Golazo
EV_MAX_FEED = 0.10         # EV acima de 10% no feed = quase sempre linha errada -> ignora
SHARPS_MIN = 2             # pelo menos 2 casas afiadas (sem contar mercado de previsão)
CONF_MIN = 1               # confiança do AutoTracker >= 1
FRESCOR_H = 6              # oferta vista há no máximo 6 h
PINNA_LIMITE_MIN = 500     # limite MAX da Pinnacle abaixo de US$500 = pouca liquidez -> ignora
ANTES_MIN = 3              # não aposta se o jogo começa em menos de 3 min
POR_MERCADO = 2            # no máximo 2 apostas no mesmo mercado do jogo (ex.: Under 135 e Under 135.5)
KELLY_FRACAO = 0.25        # stake = 1/4 de Kelly
U_MIN = 0.1                # stake menor que 0,1u não vale a ordem
COMISSAO = 0.01            # Golazo (4casters): 1% sobre o risco e 1% sobre o ganho
PREVISAO = ("polymarket", "kalshi", "prophet", "novig")  # mercados de previsão: não contam como sharp


# ------------------------------------------------------------------ CONTAS
def odd_liquida(odd):
    """Odd que a Golazo paga de verdade depois da comissão (ex.: 2,19 -> 2,1664)."""
    return 1 + (odd - 1) * (1 - COMISSAO) / (1 + COMISSAO)


def odd_bruta_para(liq):
    """Odd da Golazo (antes da comissão) que paga 'liq' de verdade."""
    return 1 + (liq - 1) * (1 + COMISSAO) / (1 - COMISSAO)


def justa(i):
    """Odd justa. Usa a 'justa esperada' do AutoTracker quando existe (ele desconta o valor que costuma sumir até o jogo)."""
    try:
        return float(i.get("justa_esp") or i["justa"])
    except (TypeError, ValueError):
        return float(i["justa"])


def unidades(odd_liq, odd_justa):
    """Stake em unidades: 1/4 Kelly x 100, arredondado para baixo a 0,05u. (Nós usamos 1u = R$50.)"""
    p = 1 / odd_justa
    f = (odd_liq * p - 1) / (odd_liq - 1)
    return math.floor(max(0.0, f * KELLY_FRACAO * 100) * 20 + 1e-9) / 20


def tendencia(t):
    dp = (t or {}).get("dp")
    if dp is None:
        return None
    if abs(dp) < 0.05:
        return "estável"
    return "subindo" if dp > 0 else "caindo"


def limite_pinnacle(i):
    for s in i.get("sharps") or []:
        if "pinnacle" in (s.get("nome") or "").lower() and s.get("limite") is not None:
            try:
                return float(s["limite"])
            except (TypeError, ValueError):
                return None
    return None


def mercado_id(i):
    """Identifica o mercado do jogo (o total, o handicap, cada prop = jogador + estatística) para o limite POR_MERCADO."""
    ch = i.get("chave") or []
    prop = bool(ch) and ch[0] == "prop"
    return f"{i.get('evento_id')}|{ch[0] if ch else '?'}|{ch[2] if prop and len(ch) > 2 else ''}|{ch[1] if prop else ''}"


# ------------------------------------------------------------------ PASSO 1: filtro no feed (sem chamar a Golazo)
def motivo_para_nao_apostar(i, apostas_por_mercado=None):
    """None = passou. Senão, devolve o motivo (texto)."""
    if i.get("casa") != CASA:
        return "não é Golazo"
    if apostas_por_mercado is not None and apostas_por_mercado.get(mercado_id(i), 0) >= POR_MERCADO:
        return f"já tem {POR_MERCADO} apostas nesse mercado"
    try:
        ini = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00"))
    except Exception:
        return "sem horário"
    if (ini - datetime.now(timezone.utc)).total_seconds() < ANTES_MIN * 60:
        return "jogo começa já"
    if not i.get("odd") or not i.get("justa") or i.get("ev") is None:
        return "sem odd/justa"
    if i["ev"] > EV_MAX_FEED:
        return "EV alto demais (linha suspeita)"
    bons = [s for s in i.get("sharps") or []
            if not any(p in (s.get("nome") or "").lower() for p in PREVISAO)
            and (s.get("odd") or s.get("justa") or s.get("odds"))]
    if len(bons) < SHARPS_MIN:
        return f"só {len(bons)} sharp"
    if tendencia(i.get("tendencia")) == "caindo":
        return "odd caindo"
    if i.get("confianca") is not None and i["confianca"] < CONF_MIN:
        return "confiança 0"
    if i.get("suspeito"):
        return "suspeita"
    lim = limite_pinnacle(i)
    if lim is not None and lim < PINNA_LIMITE_MIN:
        return f"Pinnacle MAX ${lim:g} (pouca liquidez)"
    visto = i.get("t_soft") or i.get("desde")
    try:
        if visto and (time.time() - float(visto)) / 3600 > FRESCOR_H:
            return "oferta velha"
    except (TypeError, ValueError):
        pass
    if float(i["odd"]) < ODD_MIN - 1e-9:
        return f"odd abaixo de {ODD_MIN:g}"
    if odd_liquida(float(i["odd"])) / justa(i) - 1 < EV_MIN:
        return "sem 2% de EV depois da comissão"
    return None


# ------------------------------------------------------------------ PASSO 2: conferir a odd de AGORA no livro da Golazo
def conferir_odd_golazo(i, odd_golazo_agora):
    """odd_golazo_agora = melhor odd que o livro da Golazo oferece AGORA nessa seleção.
    Devolve (unidades, odd_minima_da_ordem) ou (None, motivo)."""
    if odd_golazo_agora < ODD_MIN - 1e-9:
        return None, f"Golazo paga só @{odd_golazo_agora:g} (abaixo de {ODD_MIN:g})"
    j = justa(i)
    odd_min = round(odd_bruta_para(j * (1 + EV_MIN)), 4)  # abaixo disso não tem os 2% líquidos
    if odd_golazo_agora < odd_min - 1e-9:
        return None, f"Golazo paga @{odd_golazo_agora:g}, precisa de @{odd_min:g}"
    un = unidades(odd_liquida(odd_golazo_agora), j)
    if un < U_MIN:
        return None, f"stake pequena demais ({un:g}u)"
    # A ordem vai como "fill and kill" com odd mínima = odd_min: se a odd cair antes de casar, não entra.
    return un, odd_min


# Outras regras nossas, fora deste arquivo:
# - Prop de jogador que está como DÚVIDA ou FORA no relatório de lesões: não pega.
# - Mesma seleção já apostada (por outro grupo de tips ou pelo próprio robô): não repete.
# - Ordem recusada pela Golazo ("no matches"): tenta de novo depois de 5 min, enquanto o feed mostrar a linha.
# - Valor limitado ao que tem de liquidez na Golazo nessa odd e ao saldo; ordem mínima de US$1.
