"""Tips do Peixe Esperto - Águas Profundas (pedido 15/11/2026).

A conta não está no canal de tips, mas os posts do canal chegam encaminhados no grupo "CHAT | Peixe Esperto - águas
profundas" (no meio da conversa). O bot guarda só esses posts ("🏠 Casa / 🆚 Jogo / 📌 aposta / 🏷 odd / 🛑 %") e:
- avisa no tópico da Cúpula quando uma tip de lá é REPETIDA de uma do Águas;
- avisa SOBRECARGA no jogador: mesmo jogador e jogo, mesmo lado, estatísticas que se somam (ex.: Over 12.5 assistências
  no Águas + Over 15.5 assistências + rebotes no Lemos).
As tips do Águas NÃO entram no painel nem no tópico de resultados.
"""
import json
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQ = PASTA / "aguas_tips.json"
CHAT = -1002534702486  # CHAT | Peixe Esperto - águas profundas
CANAL = 2455542600  # canal de tips (privado para a conta): os posts dele chegam encaminhados no chat
NOME = "Peixe Águas"
BRT = timezone(timedelta(hours=-3))
log = logging.getLogger("aguas")
_trava = threading.Lock()

# pedaços de cada estatística: duas apostas no mesmo jogador "puxam o mesmo número" quando dividem um pedaço
PEDACOS = {"PTS": {"P"}, "REB": {"R"}, "AST": {"A"}, "PRA": {"P", "R", "A"}, "PR": {"P", "R"}, "PA": {"P", "A"},
           "RA": {"R", "A"}, "3PM": {"P", "3"}, "STL": {"S"}, "BLK": {"B"}, "SB": {"S", "B"},
           "PASS_YDS": {"PY"}, "PASS_CMP": {"PC"}, "PASS_ATT": {"PT"}, "RUSH_YDS": {"RY"}, "RUSH_ATT": {"RT"},
           "REC": {"RC"}, "REC_YDS": {"RCY"}, "TGT": {"TG"}, "SOG": {"SOG"}, "G": {"G"},
           "PASS_TD": {"PTD"}, "INT": {"INT"}, "FGM": {"FG"}, "ANY_TD": {"TD"}}


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(d):
    __import__("seguro").gravar_json(ARQ, d, ensure_ascii=False)


def _num(s):
    return float(str(s).replace(",", "."))


def ler_post(msg_id, texto, data):
    """Post do canal (encaminhado no chat) -> tip guardada. Devolve a tip nova ou None (conversa, já guardada)."""
    if not texto or "📌" not in texto or "🏠" not in texto:
        return None
    chave = str(msg_id)
    with _trava:
        d = _ler()
        if chave in d:
            return None
    import resultados
    try:
        tip = resultados.entender(texto)
    except Exception as ex:
        log.error(f"Águas {msg_id}: não li ({ex})")
        return None
    if not tip or not tip.get("tipo"):
        log.info(f"Águas {msg_id}: post sem aposta entendida: {texto[:80]!r}")
        return None
    if m := re.search(r"🏷\s*(\d+[.,]\d+)", texto):
        tip["odd"] = _num(m.group(1))
    if m := re.search(r"🛑\s*(\d+(?:[.,]\d+)?)\s*%", texto):
        tip["unidades"] = _num(m.group(1))
    tip = {k: v for k, v in tip.items() if not k.startswith("_")}
    tip.update(tipster=NOME, msg_id=chave, status="aberta", recebida=data.astimezone(timezone.utc).isoformat(timespec="seconds"),
               texto=texto[:400])
    with _trava:
        d = _ler()
        if chave in d:
            return None
        d[chave] = tip
        # guarda só os últimos 7 dias
        limite = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        d = {k: v for k, v in d.items() if v.get("recebida", "") >= limite}
        _gravar(d)
    log.info(f"Águas {msg_id}: {tip.get('jogador') or tip.get('times')} {tip.get('stat') or tip.get('tipo')} "
             f"{tip.get('lado') or ''} {tip.get('linha')}")
    return tip


def recentes(horas=36):
    limite = (datetime.now(timezone.utc) - timedelta(hours=horas)).isoformat()
    return [t for t in _ler().values() if t.get("recebida", "") >= limite]


def _mesmo_jogo(a, b):
    import resultados
    ta, tb = a.get("times") or [], b.get("times") or []
    if len(ta) == 2 and len(tb) == 2:
        return resultados._nota_times(a, tb[0], tb[1]) >= 0.8
    # sem os dois times: o jogador só joga um jogo por dia
    try:
        return abs((datetime.fromisoformat(a["recebida"]) - datetime.fromisoformat(b["recebida"])).total_seconds()) < 20 * 3600
    except Exception:
        return False


def sobrecarregam(a, b):
    """As duas apostas (de fontes diferentes) puxam o mesmo número do mesmo jogador, no mesmo jogo e no mesmo lado
    (ex.: AST Over 12.5 + RA Over 15.5). A MESMA aposta (repetida) não conta aqui: já tem o aviso de repetida."""
    import resultados
    if a.get("tipo") != "jogador" or b.get("tipo") != "jogador" or not a.get("lado") or a.get("lado") != b.get("lado"):
        return False
    if a.get("lado") not in ("over", "under"):
        return False
    pa, pb = PEDACOS.get(a.get("stat")), PEDACOS.get(b.get("stat"))
    if not pa or not pb or not (pa & pb):
        return False
    if not resultados._mesmo_nome(a.get("jogador") or "", b.get("jogador") or ""):
        return False
    if resultados._mesma_aposta(a, b):
        return False
    return _mesmo_jogo(a, b)


def descricao(t):
    import resultados
    lado = {"over": "Over", "under": "Under"}.get(t.get("lado"), t.get("lado") or "")
    linha = f" {t['linha']:g}" if t.get("linha") is not None else ""
    stat = resultados.NOME_STAT.get(t.get("stat"), t.get("stat") or "")
    return f"{t.get('jogador')} {lado}{linha} {stat}".strip()


def linha_aviso(o):
    hora = datetime.fromisoformat(o["recebida"]).astimezone(BRT).strftime("%H:%M")
    casa = " ".join(x for x in (o.get("casa") or "", f"@{o['odd']:g}" if o.get("odd") else "") if x)
    unid = f", {o['unidades']:g}u" if o.get("unidades") is not None else ""
    return f"• <b>{o['tipster']}</b> às {hora}: {descricao(o)}" + (f" ({casa}{unid})" if casa or unid else "")


def checar_tip_cupula(tip):
    """Tip nova da Cúpula: (repetidas do Águas, sobrecargas com Águas + outras tips da Cúpula)."""
    import resultados
    rec = datetime.fromisoformat(tip["recebida"])
    do_aguas = [o for o in recentes() if resultados._na_janela_repetida(o, rec, so_antes=True)]
    repetidas = [o for o in do_aguas if resultados._mesma_aposta(o, tip)]
    outras = do_aguas + [o for o in resultados._ler()["tips"].values()
                         if o.get("tipster") != tip.get("tipster") and o.get("status") in ("aberta",)
                         and resultados._na_janela_repetida(o, rec, so_antes=True)]
    sobre = [o for o in outras if sobrecarregam(tip, o)]
    return repetidas, sobre


def responder_tip(tipster, msg_id, texto_html):
    """Responde a tip no tópico (o @CupulaTips_Bot; se a tip é de outro bot, pela conta) — mesmo caminho da repetida."""
    import cupula
    topico = next((tid for tid, nome in cupula.TOPICOS.items() if nome == tipster), None)
    resp = int(str(msg_id).split("#")[0])
    dados = {"chat_id": cupula.GRUPO, "parse_mode": "HTML", "disable_web_page_preview": True, "text": texto_html,
             "reply_parameters": {"message_id": resp, "allow_sending_without_reply": True}}
    if topico:
        dados["message_thread_id"] = topico
    try:
        enviada = cupula._api("sendMessage", **dados)
        if (enviada.get("reply_to_message") or {}).get("message_id") != resp:
            if cupula.responder_no_grupo(resp, texto_html):
                try:
                    cupula._api("deleteMessage", chat_id=cupula.GRUPO, message_id=enviada["message_id"])
                except Exception:
                    pass
        return True
    except Exception as ex:
        log.error(f"Águas: aviso em {tipster}:{msg_id} falhou -> {ex}")
        return False


def avisar_tip_cupula(tipster, msg_id, tip):
    """Chamado quando uma tip da Cúpula é registrada (tip nova)."""
    try:
        repetidas, sobre = checar_tip_cupula(tip)
    except Exception as ex:
        log.error(f"Águas: checar {tipster}:{msg_id} -> {ex}")
        return
    partes = []
    if repetidas:
        partes.append("🔁 <b>Repetida do Águas Profundas</b> — já enviada por:\n" + "\n".join(linha_aviso(o) for o in repetidas))
    if sobre:
        partes.append(f"⚖️ <b>Sobrecarga em {tip.get('jogador')}</b> — já tem aposta puxando o mesmo número:\n"
                      + "\n".join(linha_aviso(o) for o in sobre))
    if partes:
        responder_tip(tipster, msg_id, "\n\n".join(partes))
        log.info(f"Águas: {tipster}:{msg_id} repetida={len(repetidas)} sobrecarga={len(sobre)}")


def avisar_post_aguas(tip):
    """Tip nova do Águas: as tips da Cúpula abertas que ela repete ou sobrecarrega ganham o aviso (resposta na tip)."""
    import resultados
    rec = datetime.fromisoformat(tip["recebida"])
    for chave, o in list(resultados._ler()["tips"].items()):
        if o.get("status") != "aberta" or not o.get("msg_id"):
            continue
        try:
            dt = (rec - datetime.fromisoformat(o["recebida"])).total_seconds()
        except Exception:
            continue
        if not 0 <= dt < 24 * 3600:
            continue
        if resultados._mesma_aposta(o, tip):
            texto = f"🔁 <b>Chegou igual no Águas Profundas</b>:\n{linha_aviso(tip)}"
        elif sobrecarregam(o, tip):
            texto = f"⚖️ <b>Sobrecarga em {o.get('jogador')}</b> — chegou no Águas Profundas:\n{linha_aviso(tip)}"
        else:
            continue
        responder_tip(o["tipster"], o["msg_id"], texto)
        log.info(f"Águas: post {tip['msg_id']} avisado em {chave}")


_ARQ_FEITAS = PASTA / "aguas_conferidas.json"  # tips da Cúpula já conferidas (o registro roda 2x: texto e print)


def checar_novas(tipster, msg_id):
    """Depois do registro de uma tip nova da Cúpula: confere cada aposta dela (bilhete "5722#1"...) uma vez só."""
    import time
    import resultados
    time.sleep(2)
    base = str(msg_id).split("#")[0]
    agora = datetime.now(timezone.utc)
    for chave, t in list(resultados._ler()["tips"].items()):
        if t.get("tipster") != tipster or str(t.get("msg_id")).split("#")[0] != base:
            continue
        try:
            if agora - datetime.fromisoformat(t["recebida"]) > timedelta(minutes=30):
                continue  # tip antiga refeita: não avisa
        except Exception:
            continue
        with _trava:
            try:
                feitas = json.loads(_ARQ_FEITAS.read_text(encoding="utf-8"))
            except Exception:
                feitas = []
            if chave in feitas:
                continue
            feitas = (feitas + [chave])[-2000:]
            _ARQ_FEITAS.write_text(json.dumps(feitas, ensure_ascii=False), encoding="utf-8")
        avisar_tip_cupula(tipster, t.get("msg_id"), t)
