"""
Bookmaker não tem API: tudo passa pelo bot do Telegram.

- Saldo: o atualizar_planilha.py pergunta logo depois do relatório (23:55) e você responde.
  Pergunta sem resposta fica pendente e é gravada quando você responder.
- Apostas: você manda o print do bilhete; quando resolver, responde com green/red/void.
  As apostas ficam em bookmaker_apostas.json e entram no relatório e no painel.

Quando o bot_telegram.py está rodando, é ele que lê as mensagens; senão, o atualizar_planilha.py lê.
"""
import json
import logging
import os
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv

CASA = "4casters"  # casa sem API: o bot pergunta o saldo dela às 23:55 e registra as apostas pelos prints
# (era a Bookmaker; as apostas antigas dela continuam com casa "Bookmaker")

PASTA = Path(__file__).parent
ESTADO = PASTA / "bookmaker_estado.json"
APOSTAS = PASTA / "bookmaker_apostas.json"
SINAL_BOT = PASTA / ".bot_telegram_ativo"
load_dotenv(PASTA / ".env")
log = logging.getLogger()


def _api(metodo, **dados):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    espera = dados.get("timeout", 0)
    r = requests.post(f"https://api.telegram.org/bot{token}/{metodo}", json=dados, timeout=20 + espera)
    r.raise_for_status()
    return r.json()["result"]


def _chat():
    return os.getenv("TELEGRAM_CHAT_ID", "").strip()


# 29/10/2026: o usuário pediu para tirar TODOS os avisos do bot (fica só a oferta da Cúpula, cupula.py, e as
# respostas ao que ele pede: painel, abertas, ajuda, depósito/saque). O bot continua registrando tudo em silêncio.
SILENCIOSO = True


def enviar(texto, responder_a=None, html=False, forcar=False):
    if SILENCIOSO and not forcar:
        log.info(f"(aviso não enviado) {texto[:120]!r}")
        return {"message_id": None}
    dados = {"chat_id": _chat(), "text": texto, "disable_web_page_preview": True}
    if responder_a:
        dados["reply_to_message_id"] = responder_a
        dados["allow_sending_without_reply"] = True
    if html:
        dados["parse_mode"] = "HTML"
    return _api("sendMessage", **dados)


def _ler_estado():
    if ESTADO.exists():
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    return {"pendentes": {}, "offset": 0}


def _salvar_estado(estado):
    __import__("seguro").gravar_json(ESTADO, estado)


def bot_ativo():
    """O bot_telegram.py atualiza esse arquivo a cada minuto enquanto está rodando."""
    return SINAL_BOT.exists() and time.time() - SINAL_BOT.stat().st_mtime < 180


def dia_alvo():
    agora = datetime.now()
    if agora.hour == 23 and agora.minute >= 45:
        return date.today()
    return date.today() - timedelta(days=1)  # rodou atrasado (PC estava desligado)


def numeros(texto):
    valores = []
    for t in re.findall(r"\d[\d.,]*", texto):
        t = t.rstrip(".,")
        if "," in t:  # formato brasileiro: 1.234,56
            t = t.replace(".", "").replace(",", ".")
        valores.append(float(t))
    return valores


# ---------------- apostas por print ----------------
def ler_apostas():
    if APOSTAS.exists():
        return json.loads(APOSTAS.read_text(encoding="utf-8"))
    return []


def salvar_apostas(apostas):
    __import__("seguro").gravar_json(APOSTAS, apostas, ensure_ascii=False, indent=1)


def total_aberto():
    return round(sum(a["stake"] for a in ler_apostas() if a["status"] == "aberta"), 2)


def lucro(aposta, resultado):
    if resultado == "green":
        if aposta.get("ganho") is not None:  # 4casters informa o "a ganhar" exato
            return round(aposta["ganho"], 2)
        return round(aposta["stake"] * (aposta["odd"] - 1), 2)
    if resultado == "red":
        return -aposta["stake"]
    return 0.0


def resolvidas_para_relatorio(desde=None):
    """No formato do histórico (relatorio.py): só as que já têm resultado."""
    emoji = {"green": "✅", "red": "❌", "void": "↩️"}
    saida = []
    for a in ler_apostas():
        if a["status"] not in emoji:
            continue
        saida.append({
            "id": a["id"], "casa": a.get("casa", "Bookmaker"), "data": a["resolvida_em"][:10], "quando": a["resolvida_em"],
            "jogo": a["jogo"], "escolha": a["escolha"], "mercado": a.get("mercado"),
            "odd": a["odd"], "stake": a["stake"], "pnl": a["pnl"], "res": emoji[a["status"]],
            "feita_em": a.get("quando"), "data_jogo": a.get("data_jogo"), "inicio": a.get("inicio"),
            "odd_casa": a.get("odd_casa"), "liga": a.get("liga"),
        })
    return saida


def lembrar_resolvidas(dia):
    """Manda, uma por mensagem, as apostas abertas cujo jogo já aconteceu (para responder green/red/void)."""
    apostas = ler_apostas()
    ontem = (datetime.now() - timedelta(days=1)).isoformat()
    vencidas = [a for a in apostas if a["status"] == "aberta" and (
        (a.get("data_jogo") and a["data_jogo"] <= dia.isoformat())
        or (not a.get("data_jogo") and (a.get("quando") or a["registrada_em"]) <= ontem))]
    if not vencidas:
        return 0
    enviar(f"⏰ {len(vencidas)} aposta(s) da {CASA} com jogo que já passou.\n"
           "Responda cada mensagem abaixo com: green, red ou void")
    for a in sorted(vencidas, key=lambda a: a.get("data_jogo") or ""):
        jogo_em = f' (jogo {a["data_jogo"][8:10]}/{a["data_jogo"][5:7]})' if a.get("data_jogo") else ""
        escolha = f'{a["mercado"]}: {a["escolha"]}' if a.get("mercado") else a["escolha"]
        resp = enviar(f'🟡 {a["jogo"]}{jogo_em}\n🎯 {escolha} @{a["odd"]:.2f}\n'
                      f'💵 ${a["stake"]:.2f} → possível ${a["stake"] + a["ganho"] if a.get("ganho") is not None else a["stake"] * a["odd"]:.2f}')
        a.setdefault("msgs", []).append(resp["message_id"])  # a resposta a esta mensagem resolve a aposta
    salvar_apostas(apostas)
    return len(vencidas)


# ---------------- saldo ----------------
def _fechar_sozinho(dia):
    """Sem a pergunta das 23:55: grava o saldo que o painel já calcula (prints + depósitos/saques)."""
    import painel
    import atualizar_planilha as ap
    s = painel._bookmaker_ao_vivo(painel.ler_planilha(None))
    if not s:
        return
    try:
        ap.gravar_bookmaker({dia: (round(s["disponivel"], 2), round(s["aberto"], 2))})
        marcar_respondida(dia)
        log.info(f"{CASA}: fechamento de {dia:%d/%m} gravado sozinho (${s['disponivel']:.2f} | aberto ${s['aberto']:.2f})")
    except PermissionError:
        devolver({dia: (round(s["disponivel"], 2), round(s["aberto"], 2))})


def perguntar(dia=None):
    dia = dia or dia_alvo()
    if SILENCIOSO:
        return _fechar_sozinho(dia)
    estado = _ler_estado()
    if dia.isoformat() in estado["pendentes"]:
        return
    # pergunta nova substitui as antigas sem resposta (só vale o saldo do último fechamento)
    estado["pendentes"] = {}
    try:
        lembrar_resolvidas(dia)  # primeiro fecha as apostas, depois informa o saldo
    except Exception as e:
        log.error(f"Bookmaker: ERRO no lembrete de apostas -> {e}")
    aberto = total_aberto()
    if aberto:
        texto = (f"🏦 {CASA} — {dia:%d/%m/%Y}\n\n"
                 f"Pelos prints, você tem ${aberto:.2f} em aberto "
                 "(se fechar as apostas acima, eu desconto sozinho).\n"
                 "Me mande o saldo atual (disponível). Ex: 85,30\n\n"
                 "Se o valor em aberto estiver diferente, mande os 2: 85,30 7,50")
    else:
        texto = (f"🏦 {CASA} — {dia:%d/%m/%Y}\n\n"
                 "Me responda com 2 valores:\n"
                 "1️⃣ Saldo atual (disponível)\n"
                 "2️⃣ Valor apostado em aberto\n\n"
                 "Exemplo: 85,30 7,50\n"
                 "Sem aposta aberta, mande só o saldo: 92,46")
    enviar(texto)
    estado["pendentes"][dia.isoformat()] = datetime.now().timestamp()
    _salvar_estado(estado)


def pendentes():
    return [date.fromisoformat(d) for d in _ler_estado()["pendentes"]]


def saldo_da_mensagem(msg, estado, ja_respondidas=()):
    """Se a mensagem responde uma pergunta de saldo pendente, devolve (data, (disponível, em aberto))."""
    # a resposta vale para a pergunta MAIS RECENTE (antes pegava a mais antiga: respostas iam para dias velhos)
    abertas = sorted((d for d, ts in estado["pendentes"].items() if ts <= msg["date"] and d not in ja_respondidas), reverse=True)
    if not abertas or not msg.get("text"):
        return None
    valores = numeros(msg["text"])
    if len(valores) not in (1, 2):
        return "erro"
    em_aberto = valores[1] if len(valores) == 2 else total_aberto()
    return date.fromisoformat(abertas[0]), (valores[0], em_aberto)


def coletar(consumir=True, espera=0):
    """Lê as respostas de saldo no Telegram (quando o bot_telegram.py não está rodando)."""
    estado = _ler_estado()
    if not estado["pendentes"]:
        return {}
    updates = _api("getUpdates", offset=estado["offset"], timeout=espera)
    respostas = {}
    for u in updates:
        estado["offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != _chat():
            continue
        r = saldo_da_mensagem(msg, estado, {d.isoformat() for d in respostas})
        if r == "erro":
            if consumir:
                enviar("⚠️ Não entendi. Mande o saldo e o valor em aberto, ex.: 85,30 7,50")
        elif r:
            respostas[r[0]] = r[1]
    if consumir:
        for d in respostas:
            estado["pendentes"].pop(d.isoformat(), None)
        _salvar_estado(estado)
    return respostas


def marcar_respondida(dia, quando=None):
    estado = _ler_estado()
    estado["pendentes"].pop(dia.isoformat(), None)
    # hora em que o saldo foi informado: se respondeu atrasado, o que resolveu antes disso já está nesse saldo
    estado.setdefault("informado_em", {})[dia.isoformat()] = (quando or datetime.now()).isoformat(timespec="seconds")
    _salvar_estado(estado)


def confirmar(gravadas):
    linhas = [f"✅ {CASA} {d:%d/%m}: saldo ${disp:.2f} | em aberto ${ap:.2f} — gravado na planilha"
              for d, (disp, ap) in sorted(gravadas.items())]
    if linhas:
        enviar("\n".join(linhas))


def devolver(respostas):
    """Planilha não pôde ser gravada: guarda as respostas para a próxima vez."""
    estado = _ler_estado()
    estado.setdefault("guardadas", {}).update({d.isoformat(): v for d, v in respostas.items()})
    _salvar_estado(estado)


def guardadas(consumir=True):
    estado = _ler_estado()
    g = {date.fromisoformat(d): tuple(v) for d, v in estado.get("guardadas", {}).items()}
    if consumir and g:
        estado["guardadas"] = {}
        _salvar_estado(estado)
    return g
