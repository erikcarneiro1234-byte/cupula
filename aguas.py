"""Tips do Peixe Esperto - Águas Profundas (pedido 15/11/2026).

Desde 16/11 a conta está no CANAL de tips e o bot lê direto dele (antes: os posts encaminhados no CHAT). Guarda SÓ props de
jogador de NBA, NFL e NHL (pedido do usuário: o Águas manda todo esporte/mercado; futebol etc. não interessa) e:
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
CHAT = -1002534702486  # CHAT | Peixe Esperto - águas profundas (não é mais lido: só o canal)
CANAL = 2455542600  # canal de tips "Peixe Esperto - águas profundas"
CANAL_ID = -1002455542600
# linha do esporte no post ("⚽️ Basquete" / "Futebol Americano" / "Hóquei no Gelo") -> esporte do bot; só estes 3 entram
ESPORTES = {"basquete": "basketball", "futebol americano": "football", "hoquei no gelo": "hockey", "hoquei": "hockey"}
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
    """Post do canal -> tip guardada. Devolve a tip nova ou None (conversa, já guardada, ou não é prop de NBA/NFL/NHL)."""
    if not texto or not ("📌" in texto or re.search(r"limite da aposta", texto, re.I)):
        return None
    # a linha do esporte decide (alguns posts vêm sem os emojis: "Magic Markets / Islândia x Luxemburgo / Futebol / ...")
    linhas = [re.sub(r"^[^\wÀ-ú]+", "", l).strip() for l in texto.splitlines()]
    norm = lambda x: __import__("unicodedata").normalize("NFKD", x).encode("ascii", "ignore").decode().lower()
    esporte = next((ESPORTES[norm(l)] for l in linhas if norm(l) in ESPORTES), None)
    if not esporte:
        return None  # futebol, vôlei, tênis, MMA...: fora (pedido 16/11)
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
    if not tip or tip.get("tipo") != "jogador":
        if not tip or not tip.get("tipo"):
            log.info(f"Águas {msg_id}: post sem aposta entendida: {texto[:80]!r}")
        return None  # só PROPS de jogador (vencedor, handicap, total do jogo: fora)
    if re.search(r"clique|aqui|link|odds?|total", tip.get("jogador") or "", re.I) or len((tip.get("jogador") or "").split()) < 2:
        return None  # "Clique AQUI Under 57.5 Pontos" (texto do link virou jogador, 16/11): não é prop de jogador
    tip["esporte"] = esporte
    if m := re.search(r"(?m)^\W*(\d{1,2}[.,]\d{2,3})\s*$", texto):  # "🏷 2.27" ou "1.72" sozinho na linha
        tip["odd"] = _num(m.group(1))
    if m := re.search(r"(\d+(?:[.,]\d+)?)\s*%", texto):
        tip["unidades"] = _num(m.group(1))
    tip = {k: v for k, v in tip.items() if not k.startswith("_")}
    tip.update(tipster=NOME, msg_id=chave, status="aberta", recebida=data.astimezone(timezone.utc).isoformat(timespec="seconds"),
               texto=texto[:400])
    with _trava:
        d = _ler()
        if chave in d:
            return None
        d[chave] = tip
        # guarda só os últimos 7 dias, e só props de NBA/NFL/NHL (limpa o que entrou antes do filtro)
        limite = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        d = {k: v for k, v in d.items() if v.get("recebida", "") >= limite and v.get("tipo") == "jogador"
             and v.get("esporte") in ("basketball", "football", "hockey")}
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
    if o.get("na_combo"):  # perna de dupla/múltipla
        hora = datetime.fromisoformat(o["recebida"]).astimezone(BRT).strftime("%H:%M")
        tipo = "dupla" if o["na_combo"] == 2 else f"múltipla de {o['na_combo']}"
        odd = f" @{o['combo_odd']:g}" if o.get("combo_odd") else ""
        unid = f", {o['unidades']:g}u" if o.get("unidades") is not None else ""
        return f"• <b>{o['tipster']}</b> às {hora}: {descricao(o)} (na {tipo}{odd}{unid})"
    hora = datetime.fromisoformat(o["recebida"]).astimezone(BRT).strftime("%H:%M")
    casa = " ".join(x for x in (o.get("casa") or "", f"@{o['odd']:g}" if o.get("odd") else "") if x)
    unid = f", {o['unidades']:g}u" if o.get("unidades") is not None else ""
    return f"• <b>{o['tipster']}</b> às {hora}: {descricao(o)}" + (f" ({casa}{unid})" if casa or unid else "")


def pernas_de(t):
    """As apostas de jogador de uma tip: ela mesma (simples) ou cada perna da dupla/múltipla (16/11: a dupla do Lemos
    Sheppard + Yaxel não foi conferida — a perna do Sheppard era a mesma aposta do Oca)."""
    if t.get("tipo") != "combo":
        return [t]
    base = {k: t.get(k) for k in ("tipster", "msg_id", "recebida", "status", "casa", "unidades")}
    return [dict(p, **base, combo_odd=t.get("odd"), na_combo=len(t.get("pernas") or []))
            for p in t.get("pernas") or [] if p.get("tipo") == "jogador"]


def checar_tip_cupula(tip):
    """Tip nova da Cúpula (simples ou cada perna da dupla/múltipla): ([(perna, repetida)], [(perna, sobrecarga)]).
    Repetida: a mesma aposta no Águas — e, se a tip nova é dupla/múltipla, também nas outras tips da Cúpula (a repetida
    "normal" do bot só olha simples). Sobrecarga: Águas + outras tips da Cúpula (simples e pernas de combos)."""
    import resultados
    rec = datetime.fromisoformat(tip["recebida"])
    do_aguas = [o for o in recentes() if resultados._na_janela_repetida(o, rec, so_antes=True)]
    da_cupula = [p for o in resultados._ler()["tips"].values()
                 if o.get("tipster") != tip.get("tipster") and o.get("status") == "aberta"
                 and resultados._na_janela_repetida(o, rec, so_antes=True) for p in pernas_de(o)]
    repetidas, sobre = [], []
    for perna in pernas_de(tip):
        # (simples x simples da Cúpula já tem o aviso de repetida do bot; aqui entra o que envolve dupla/múltipla)
        alvo_rep = do_aguas + [o for o in da_cupula if tip.get("tipo") == "combo" or o.get("na_combo")]
        repetidas += [(perna, o) for o in alvo_rep if resultados._mesma_aposta(o, perna)]
        sobre += [(perna, o) for o in do_aguas + da_cupula if sobrecarregam(perna, o)]
    return repetidas, sobre


def _pins(itens):
    """10/12 (dono): um botão "📌 <grupo>" por grupo citado no aviso, que leva direto à tip (como na repetida).
    Tips do Águas Profundas ficam de fora (são de outro canal)."""
    import cupula
    botoes, vistos = [], set()
    for o in sorted(itens, key=lambda o: o.get("recebida") or ""):
        m = str(o.get("msg_id") or "").split("#")[0]
        if o.get("tipster") == NOME or o.get("tipster") in vistos or not m.isdigit() or int(m) <= 0:
            continue
        vistos.add(o.get("tipster"))
        botoes.append([{"text": f"📌 {o['tipster']}", "url": f"https://t.me/c/{str(abs(cupula.GRUPO))[3:]}/{m}"}])
    return {"inline_keyboard": botoes} if botoes else None


def responder_tip(tipster, msg_id, texto_html, itens=()):
    """Responde a tip no tópico (o @CupulaTips_Bot; se a tip é de outro bot, pela conta) — mesmo caminho da repetida."""
    import cupula
    topico = next((tid for tid, nome in cupula.TOPICOS.items() if nome == tipster), None)
    resp = int(str(msg_id).split("#")[0])
    dados = {"chat_id": cupula.GRUPO, "parse_mode": "HTML", "disable_web_page_preview": True, "text": texto_html,
             "reply_parameters": {"message_id": resp, "allow_sending_without_reply": True}}
    if topico:
        dados["message_thread_id"] = topico
    teclado = _pins(itens)
    if teclado:
        dados["reply_markup"] = teclado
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


AVISOS_REPETICAO_GRUPO = False  # 20/12: sem respostas de sobrecarga ou repetição


def avisar_tip_cupula(tipster, msg_id, tip):
    """Chamado quando uma tip da Cúpula é registrada (tip nova)."""
    if not AVISOS_REPETICAO_GRUPO:
        return
    try:
        repetidas, sobre = checar_tip_cupula(tip)
    except Exception as ex:
        log.error(f"Águas: checar {tipster}:{msg_id} -> {ex}")
        return
    partes, citadas = [], []
    chave_p = lambda p: (p.get("jogador"), p.get("stat"), p.get("lado"), p.get("linha"))
    for perna in pernas_de(tip):  # simples, ou cada perna da dupla/múltipla
        rep = [o for p, o in repetidas if chave_p(p) == chave_p(perna)]
        sob = [o for p, o in sobre if chave_p(p) == chave_p(perna)]
        quem = perna.get("jogador")
        citadas += rep + sob
        if rep:
            origem = "Águas Profundas" if all(o.get("tipster") == NOME for o in rep) else "já enviada"
            partes.append(f"🔁 <b>{quem}: mesma aposta</b> ({descricao(perna)}) — {origem}:\n"
                          + "\n".join(linha_aviso(o) for o in rep))
        # (16/11, pedido do usuário: o MESMO mercado com outra linha não é "sobrecarga" — aviso separado)
        mesmo = [o for o in sob if o.get("stat") == perna.get("stat")]
        outro = [o for o in sob if o.get("stat") != perna.get("stat")]
        if outro:
            partes.append(f"⚖️ <b>Sobrecarga em {quem}</b> — já tem apostas puxando estatísticas desse jogador:\n"
                          + "\n".join(linha_aviso(o) for o in outro))
        if mesmo:
            partes.append(f"⚠️ <b>{quem}: mesmo mercado, outra linha</b> ({descricao(perna)}):\n"
                          + "\n".join(linha_aviso(o) for o in mesmo))
    if partes:
        responder_tip(tipster, msg_id, "\n\n".join(partes), citadas)
        log.info(f"Águas: {tipster}:{msg_id} repetida={len(repetidas)} sobrecarga={len(sobre)}")


def avisar_post_aguas(tip):
    """Tip nova do Águas: as tips da Cúpula abertas que ela repete ou sobrecarrega ganham o aviso (resposta na tip)."""
    if not AVISOS_REPETICAO_GRUPO:
        return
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
        texto = None
        for perna in pernas_de(o):  # simples, ou cada perna da dupla/múltipla
            if resultados._mesma_aposta(perna, tip):
                texto = f"🔁 <b>{perna.get('jogador')}: chegou igual no Águas Profundas</b>:\n{linha_aviso(tip)}"
            elif sobrecarregam(perna, tip) and perna.get("stat") == tip.get("stat"):
                texto = (f"⚠️ <b>{perna.get('jogador')}: mesmo mercado, outra linha</b> — chegou no Águas Profundas:\n"
                         f"{linha_aviso(tip)}")
            elif sobrecarregam(perna, tip):
                texto = f"⚖️ <b>Sobrecarga em {perna.get('jogador')}</b> — chegou no Águas Profundas:\n{linha_aviso(tip)}"
            if texto:
                break
        if not texto:
            continue
        responder_tip(o["tipster"], o["msg_id"], texto)
        log.info(f"Águas: post {tip['msg_id']} avisado em {chave}")


_ARQ_FEITAS = PASTA / "aguas_conferidas.json"  # tips da Cúpula já conferidas (o registro roda 2x: texto e print)


def checar_novas(tipster, msg_id):
    """Depois do registro de uma tip nova da Cúpula: confere cada aposta dela (bilhete "5722#1"...) uma vez só."""
    if not AVISOS_REPETICAO_GRUPO:
        return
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
