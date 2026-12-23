"""
Seu privado no bot AUTOMAÇÃO (@relatorio_erik_bot), não no @CupulaTips_Bot (que já tem as dezenas de ofertas da
Cloudbet) — pedido do usuário, 03/11/2026:
 1. ❓ tip que o bot não entendeu (antes ficava calado: só faltava o 👾)
 2. ⏳ pendências: tip aberta muito depois do jogo, "conferir", jogo não encontrado
 3. ✏️ correção respondendo a mensagem de resultado no tópico 📊 Resultados ("red", "odd 2.55", "1u")
O servidor só MANDA por esse bot (quem lê as mensagens dele é o bot_telegram.py do PC: dois leitores brigam). As suas
respostas são lidas pela SUA conta (a mesma que lê o grupo), por isso são respostas de texto e não botões.
"""
import html
import json
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone

import requests

import cupula
import resultados as r

ARQ = cupula.PASTA / "cupula_privado.json"
MARCA = "🏛"  # toda mensagem daqui começa com isso: o bot do PC ignora as respostas a elas
_trava = threading.Lock()
STATUS_FRAC = {"green": 1, "meio_green": 0.5, "devolvida": 0, "meio_red": -0.5, "red": -1}
NOME_STATUS = {"green": "✅ GREEN", "meio_green": "✅ MEIO GREEN", "devolvida": "↩️ DEVOLVIDA", "meio_red": "❌ MEIO RED",
               "red": "❌ RED"}


def _token():
    return cupula._env("AUTOMACAO_BOT_TOKEN")


def bot_id():
    return int(_token().split(":")[0])


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"msgs": {}, "avisadas": {}, "ultimo_privado": None, "ultimo_resultados": None}


def _gravar(e):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARQ)


FILA_BOTOES = ARQ.with_name("cupula_botoes.jsonl")  # cliques nos botões (o PC recebe e escreve aqui pelo ssh)
BOTOES_PENDENTE = [[("✅ Green", "g"), ("❌ Red", "r"), ("↩️ Devolvida", "d")], [("🗑 Não é aposta", "apagar"), ("⏰ Esperar", "esperar")]]
BOTOES_NAO_LIDA = [[("🙈 Não é aposta (ignorar)", "ignorar")]]


def enviar(texto, item=None, responder_a=None, silencioso=False, botoes=None, links=None, teclado=None):
    """Manda no seu privado pelo AUTOMAÇÃO; 'item' fica guardado para quando você responder a esta mensagem.
    (No privado o número da mensagem é um para o bot e outro para você: a resposta é ligada pelo código "ref #...".)"""
    ref = None
    if item:
        ref = uuid.uuid4().hex[:6]
        texto += f"\n\n<i>ref #{ref}</i>"
    dados = {"chat_id": cupula._env("TELEGRAM_CHAT_ID"), "text": f"{MARCA} {texto}", "parse_mode": "HTML",
             "disable_web_page_preview": True, "disable_notification": silencioso}
    if responder_a:
        dados.update(reply_to_message_id=responder_a, allow_sending_without_reply=True)
    if botoes and ref:  # botões (04/11): o clique chega no bot do PC, que repassa para cá (FILA_BOTOES)
        dados["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": f"pv:{ref}:{a}"} for t, a in linha]
                                                     for linha in botoes]}
    elif teclado:  # 23/12: painel de botões fixo embaixo do campo de texto (o clique vira mensagem sua: o servidor lê 24h)
        dados["reply_markup"] = {"keyboard": [[{"text": t} for t in linha] for linha in teclado], "resize_keyboard": True,
                                 "is_persistent": False, "one_time_keyboard": True}   # 23/12 (dono): escondido, abre pelo Menu/⌨
    elif links:  # 16/12: botões de link [(texto, url), ...] (ex.: "📌 Ver a tip" do aviso de aposta automática)
        dados["reply_markup"] = {"inline_keyboard": [[{"text": t, "url": u}] for t, u in links if u]}
    resp = requests.post(f"https://api.telegram.org/bot{_token()}/sendMessage", json=dados, timeout=25).json()
    if not resp.get("ok"):
        raise RuntimeError(f"AUTOMAÇÃO: {resp.get('description')}")
    if item:
        with _trava:
            e = _ler()
            e["msgs"][ref] = item
            _gravar(e)
    return resp["result"]["message_id"]


def fixar(msg_id):
    """16/12 (dono): fixa a mensagem no privado do AUTOMAÇÃO (aposta feita pela API, igual aos avisos Ivibet no Track)."""
    try:
        requests.post(f"https://api.telegram.org/bot{_token()}/pinChatMessage", timeout=25,
                      json={"chat_id": cupula._env("TELEGRAM_CHAT_ID"), "message_id": msg_id, "disable_notification": True})
    except Exception as ex:
        cupula.log.error(f"AUTOMAÇÃO: fixar {msg_id} falhou ({type(ex).__name__}: {ex})")


def enviar_arquivo(caminho, legenda):
    with open(caminho, "rb") as f:
        resp = requests.post(f"https://api.telegram.org/bot{_token()}/sendDocument", timeout=120,
                             data={"chat_id": cupula._env("TELEGRAM_CHAT_ID"), "caption": f"{MARCA} {legenda}",
                                   "disable_notification": True}, files={"document": f}).json()
    if not resp.get("ok"):
        raise RuntimeError(f"AUTOMAÇÃO: {resp.get('description')}")


def _link(msg_id, topico=None):
    """Link para a mensagem no grupo (t.me/c/...)."""
    base = str(abs(int(cupula.GRUPO)))
    base = base[3:] if base.startswith("100") else base
    return f"https://t.me/c/{base}/{str(msg_id).split('#')[0]}"


def _e(x):
    return html.escape(str(x or ""))


# ---------------------------------------------------------------- 1. tip que o bot não entendeu

# parece aposta: unidades, odd, ou print de bilhete
PARECE_APOSTA = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?\s*(?:u\b|%|unidades?\b)|@\s*\d+[.,]\d+|\bodds?\b|cota[cç][aãoõ]|ganho poss|"
                           r"retorno|pagamento|potential|payout|to win|bet ?slip|m[uú]ltipla|\bsimples\b|aposta|"
                           r"\b(?:over|under|mais de|menos de|acima|abaixo)\b", re.I)
UNIDADE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?\s*(?:u\b|%|unidades?\b)", re.I)
NUMERO_DE_APOSTA = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?\s*(?:u\b|%|unidades?\b)|@\s*\d+[.,]\d+|(?<![\d.,])[1-9]\d?[.,]\d{2}(?![\d.,])",
                              re.I)
# não é aposta: resultado/resumo/conversa do tipster
NAO_E_APOSTA = re.compile(r"\bgreen\b|\bred\b|✅|❌|lucro|resultado|lista de entradas|total de entradas|entradas no total|"
                          r"\bbom dia\b|\bboa noite\b|(?<![\w.,])[+-]\s?\d+(?:[.,]\d+)?\s?u\b", re.I)
# print que não é bilhete: calendário/planilha de lucros, calculadora, confirmação do bot de apostas, bilhete já liquidado
PRINT_NAO_E_APOSTA = re.compile(r"calend[aá]rio de lucros|bankroll|calculadora de valor|odd justa|burguer|hamburguer|"
                                r"\bPEGOU:|\bganhou\b|\bperdeu\b|\bperdida\b", re.I)


def _quem_le():
    """Com o Claude no limite de uso, não promete "em 1–2 minutos" (29/11)."""
    try:
        import autolidas
        quando = autolidas.em_limite()
    except Exception:
        quando = None
    if quando:
        return f"\nA leitura automática pelo Claude está fora do ar {quando} (limite de uso): ficou na lista de não lidas.\n"
    return "\nNão precisa fazer nada: em 1–2 minutos o Claude lê e registra sozinho.\n"


def checar_nao_entendida(tipster, msg_id, texto, ocr, recebida=None):
    """Depois da última tentativa de registro: mensagem do tipster que parece aposta e não virou tip -> te pergunta."""
    try:
        base = str(msg_id).split("#")[0]
        tips = r._ler()["tips"]
        if f"{tipster}:{base}" in tips or any(k.startswith(f"{tipster}:{base}#") for k in tips):
            return
        if copia := getattr(r, "COPIAS", {}).get(f"{tipster}:{base}"):  # a mesma tip repostada (29/11)
            r.log.info(f"Privado: {tipster}:{base} é a mesma tip de {copia}: não pergunto")
            return
        bruto = f"{texto or ''}\n{ocr or ''}"
        if tipster == "Chimpa Sniper" and not re.match(r"\W*passou o filtro", texto or "", re.I):
            return  # Chimpa: só "🎯 PASSOU O FILTRO" é tip (o resto é resultado/aviso do bot dele)
        # print da calculadora COM "✅ TEM VALOR ... Stake: 0,28%" junto do bilhete é aposta (06/11 Envios 9043 Baralhas
        # marcar @10 ficou sem registrar e sem pergunta)
        calc_com_stake = re.search(r"tem valor|stake:?\s*\d+(?:[.,]\d+)?\s*%", ocr or "", re.I) and \
            not re.search(r"calend[aá]rio de lucros|bankroll|\bPEGOU:|\bganhou\b|\bperdeu\b|\bperdida\b", ocr or "", re.I)
        if not PARECE_APOSTA.search(bruto) or NAO_E_APOSTA.search(texto or "") or \
                (PRINT_NAO_E_APOSTA.search(ocr or "") and not calc_com_stake):
            return
        # 03/11 (5 de 19 "não lidas" eram conversa): precisa de um número de aposta (unidade, @odd ou odd 1,95)...
        if not NUMERO_DE_APOSTA.search(bruto):
            return
        # ...e não é pergunta curta sem unidade ("Vcs tem freebet tb?", "Isso é ml simples?") nem o "♻️ Essa bet voltou"
        # "🔁 Alternativa adicionada à entrada acima" é outra casa da tip anterior (05/11: 4 do Lucxs viraram "não lidas")
        if re.search(r"essa bet voltou|^\s*♻|alternativa adicionada", texto or "", re.I) or \
                ((texto or "").strip().endswith("?") and len(texto) < 150 and not UNIDADE.search(texto)):
            return
        chave = f"{tipster}:{base}"
        with _trava:
            e = _ler()
            if chave in e["avisadas"]:
                return
            e["avisadas"][chave] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            _gravar(e)
        legenda = " ".join((texto or "").split())[:350]
        lido = " ".join((ocr or "").split())[:250]
        # o bot não leu: mesmo assim avisa se PARECE repetida de outro tipster (05/11: aposta repetida pega sem aviso)
        try:
            repetidas = r.possiveis_repetidas(tipster, texto, ocr, recebida)
        except Exception:
            repetidas = []
        aviso_rep = ("\n⚠️ <b>Pode ser repetida de:</b>\n" + "\n".join(f"• {_e(x)}" for x in repetidas) + "\n") if repetidas else ""
        # 03/11: o usuário NÃO escreve a aposta (toma tempo demais). A tip fica na lista de "não lidas" e o Claude corrige o
        # leitor e registra todas de uma vez quando o usuário pedir. Sem som: é só para ele saber.
        enviar(f"❓ <b>Não consegui ler</b> · {_e(tipster)} · <a href=\"{_link(base)}\">abrir mensagem</a>\n"
               + (f"<i>{_e(legenda)}</i>\n" if legenda else "")
               + aviso_rep
               + _quem_le() +
               "Se não for aposta, toque no botão (ou responda <code>ignorar</code>).",
               silencioso=not repetidas, botoes=BOTOES_NAO_LIDA,  # com possível repetida: com som
               item={"tipo": "nao_entendi", "tipster": tipster, "msg_id": base, "texto": texto or "",
                     "ocr": (ocr or "")[:3000],
                     "recebida": recebida or datetime.now(timezone.utc).isoformat(timespec="seconds")})
        r.log.info(f"Privado: perguntei sobre {chave} (não entendida)")
    except Exception as ex:
        r.log.error(f"Privado: não entendida {tipster} {msg_id}: {ex}")


def _registrar_pela_resposta(item, texto):
    """Você escreveu a aposta: registra no lugar da mensagem original (mesmo tipster/mensagem)."""
    tipster, base = item["tipster"], item["msg_id"]
    with cupula._trava:  # você está dizendo o que é a aposta: o que eu tinha registrado errado para essa mensagem sai
        d = r._ler()
        velhas = [k for k in d["tips"] if k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#")]
        for k in velhas:
            d["tips"].pop(k)
        if velhas:
            r._gravar(d)
    # várias linhas com seleção = múltipla ("Barcelona vence o 1º tempo / LASK vence o 1º tempo / ... / @6.84 0.25u")
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    selecoes = [l for l in linhas if not re.fullmatch(r"(?:odd\s*)?[@\d.,u%\s]+", l, re.I)]
    if len(selecoes) >= 2:
        return _combo_pela_resposta(item, texto, selecoes)
    texto_tip = texto
    if not re.search(r"(?<![\w.,])\d+(?:[.,]\d+)?\s*(?:u\b|%)", texto) and \
            (m := re.search(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", item.get("texto") or "")):
        texto_tip += f" {m.group(1)}u"  # as unidades da legenda original
    r.registrar(tipster, int(base) if str(base).isdigit() else base, texto_tip, "", item.get("recebida"))
    tips = r._ler()["tips"]
    feitas = {k: t for k, t in tips.items() if k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#")}
    if not feitas:
        return None
    casa = r._casa_da_tip(f"{item.get('texto') or ''} {item.get('ocr') or ''}")
    if casa:
        with cupula._trava:
            d = r._ler()
            for k in feitas:
                if not d["tips"][k].get("casa"):
                    d["tips"][k]["casa"] = casa
            r._gravar(d)
        tips = r._ler()["tips"]
        feitas = {k: tips[k] for k in feitas}
    return feitas


CAMPOS_PERNA = ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim", "amarelos", "com_empate", "empate",
                "europeu", "jogador", "candidatos", "stat", "times")


def _combo_pela_resposta(item, texto, selecoes):
    """Múltipla escrita por você, uma seleção por linha; o jogo de cada uma sai do time (365scores + o print original)."""
    tipster, base = item["tipster"], item["msg_id"]
    recebida = item.get("recebida") or datetime.now(timezone.utc).isoformat(timespec="seconds")
    ref = {"recebida": recebida, "esporte": "soccer"}
    pernas = []
    for linha in selecoes:
        ps = r._pernas_criar_aposta(linha)
        if not ps:
            p = r.entender(linha, "")
            if not p.get("tipo") or p["tipo"] == "combo":
                return None
            ps = [{k: v for k, v in p.items() if k in CAMPOS_PERNA and v is not None}]
        for p in ps:
            if not p.get("times"):
                if not p.get("time"):
                    return None
                p["times"] = r._jogo_do_time(p["time"], ref, item.get("ocr") or "")
                if not p["times"]:
                    return None
            p.setdefault("esporte", "soccer")
            pernas.append(p)
    odd = re.search(r"@\s*(\d+[.,]\d+)|\bodd\s*(\d+[.,]\d+)", texto, re.I)
    u = re.search(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", texto) or \
        re.search(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", item.get("texto") or "")
    r._registrar_combo(tipster, int(base) if str(base).isdigit() else base, pernas, r._num(u.group(1)) if u else None,
                       r._num(odd.group(1) or odd.group(2)) if odd else None,
                       f"{item.get('texto') or ''} {item.get('ocr') or ''}", recebida)
    tips = r._ler()["tips"]
    return {k: t for k, t in tips.items() if k == f"{tipster}:{base}"} or None


# ---------------------------------------------------------------- 2. pendências

def _inicio_jogo(t):
    v = t.get("vinculo") or {}
    if v.get("inicio"):
        return datetime.fromisoformat(v["inicio"])
    if t.get("inicio"):
        x = datetime.fromisoformat(t["inicio"])
        return x if x.tzinfo else x.replace(tzinfo=timezone(timedelta(hours=-3)))
    return None


def _motivo_pendente(t, agora):
    if t.get("status") == "nao_encontrada":
        return "não achei o jogo nas fontes (a tip estava fora do painel)"
    # sem odd ou sem unidade o painel não calcula o lucro (05/11: Lemos 7625 sem odd, CR7 6812 sem unidade, achadas à
    # mão): avisa depois de 30 min (a 2ª leitura, com o print, às vezes completa), só tip dos últimos 2 dias
    if t.get("tipo") and t.get("status") in ("aberta", "green", "red", "meio_green", "meio_red") and \
            (not t.get("odd") or t.get("unidades") is None) and \
            timedelta(minutes=30) < agora - datetime.fromisoformat(t["recebida"]) < timedelta(days=2):
        falta = " e ".join(x for x, ok in (("odd", t.get("odd")), ("unidade", t.get("unidades") is not None)) if not ok)
        return f"tip sem {falta} — responda \"odd 2.10\" e/ou \"1u\" (o lucro do painel depende disso)"
    if t.get("status") != "aberta" or not t.get("tipo"):
        return None
    if t.get("pedido_conferir"):
        return t.get("motivo_conferir") or "não deu para conferir sozinho"
    ini = _inicio_jogo(t)
    for p in t.get("pernas") or []:
        if p.get("inicio"):
            x = datetime.fromisoformat(p["inicio"])
            x = x if x.tzinfo else x.replace(tzinfo=timezone(timedelta(hours=-3)))
            ini = max(ini, x) if ini else x
    if t.get("esporte") == "esports":  # bo3.gg (13/11) confere: pergunta só se em 8 h (do início ou da tip) não fechou
        desde = ini or datetime.fromisoformat(t["recebida"])
        return "e-sports: não achei o resultado no bo3.gg" if agora - desde > timedelta(hours=8) else None
    if ini and agora - ini > timedelta(hours=6):
        return f"jogo começou {ini.astimezone(r.BRT):%d/%m %H:%M} e ainda não saiu resultado"
    if not ini and agora - datetime.fromisoformat(t["recebida"]) > timedelta(hours=24):
        return "não achei o jogo (sem horário) há mais de 24 h"
    return None


AVISAR_PENDENCIAS = False  # 06/12 (Erik): "retire esses avisos, não quero corrigir nada na mão" -> autolidas.vigiar_pendentes


def pendencias():
    """A cada 10 min: tip que precisa de você -> uma mensagem por tip (de novo depois de 24 h, no máximo 3 vezes)."""
    if not AVISAR_PENDENCIAS:
        return
    agora = datetime.now(timezone.utc)
    d = r._ler()
    e = _ler()
    for chave, t in d["tips"].items():
        motivo = _motivo_pendente(t, agora)
        if not motivo:
            continue
        if t["status"] == "nao_encontrada" and agora - datetime.fromisoformat(t["recebida"]) > timedelta(days=7):
            continue  # muito antiga
        av = e["avisadas"].get(f"pend:{chave}") or {}
        if av.get("vezes", 0) >= 3 or (av.get("quando") and agora - datetime.fromisoformat(av["quando"]) < timedelta(hours=24)):
            continue
        if av.get("adiar") and agora < datetime.fromisoformat(av["adiar"]):
            continue
        try:
            avisar_pendencia(chave, t, motivo, lembrete=bool(av.get("vezes")))
        except Exception as ex:
            r.log.error(f"Privado: pendência {chave}: {ex}")
            continue
        with _trava:
            e = _ler()
            a = e["avisadas"].setdefault(f"pend:{chave}", {})
            a.update(quando=agora.isoformat(timespec="seconds"), vezes=a.get("vezes", 0) + 1)
            _gravar(e)


def avisar_pendencia(chave, t, motivo, lembrete=False):
    ini = _inicio_jogo(t)
    enviar(f"⏳ <b>{'Lembrete: ' if lembrete else ''}Pendente</b> · {_e(t.get('tipster'))} · "
           f"<a href=\"{_link(t.get('msg_id'))}\">abrir tip</a>\n"
           f"<b>{_e(r.descricao(t))}</b>\n"
           + (f"{_e(' x '.join(t['times']))}" if t.get("times") else "")
           + (f" · jogo {ini.astimezone(r.BRT):%d/%m %H:%M}" if ini else "") + "\n"
           + (f"@{t['odd']:g}" if t.get("odd") else "") + (f" · {_e(t['casa'])}" if t.get("casa") else "")
           + (f" · {t['unidades']:g}u" if t.get("unidades") is not None else "") + "\n"
           f"Motivo: {_e(motivo)}\n\n"
           "Toque no resultado. Ou responda: <code>mg</code>/<code>mr</code> meio green/red · "
           "<code>jogo dia 05</code> · correção junto: <code>g odd 2.10 1u</code>",
           item={"tipo": "pendente", "chave": chave}, botoes=BOTOES_PENDENTE)


# ---------------------------------------------------------------- comandos (privado e tópico Resultados)

def comando(texto):
    """'g', 'red', 'meio green', 'd', 'odd 2.55', '@2.55', '1u', 'apagar', 'ignorar', 'esperar' (podem vir juntos)."""
    n = r._norm(texto)
    c = {}
    if re.search(r"\b(?:apagar|excluir|nao e aposta|remover)\b", n):
        c["apagar"] = True
    if re.search(r"\b(?:ignorar|ignora)\b", n):
        c["ignorar"] = True
    if re.search(r"\b(?:esperar|espera|depois|amanha)\b", n):
        c["esperar"] = True
    if re.search(r"\bmeio\s*(?:green|g|ganhou)\b|\bmg\b", n):
        c["status"] = "meio_green"
    elif re.search(r"\bmeio\s*(?:red|r|perdeu)\b|\bmr\b", n):
        c["status"] = "meio_red"
    elif re.search(r"\b(?:green|g|ganhou|bateu|win)\b", n):
        c["status"] = "green"
    elif re.search(r"\b(?:red|r|perdeu|loss|lost)\b", n):
        c["status"] = "red"
    elif re.search(r"\b(?:devolvida|devolveu|void|anulada|anulou|reembolso|d)\b", n):
        c["status"] = "devolvida"
    # "jogo é dia 05" / "o jogo é 05/11" / "dia 5": o jogo ainda não aconteceu (04/11 Oca 6316, NFL do dia 05)
    if m := re.search(r"\b(?:dia|jogo e|e so|so)\s*(\d{1,2})(?:\s*/\s*(\d{1,2}))?\b", n):
        c["dia_jogo"] = (int(m.group(1)), int(m.group(2)) if m.group(2) else None)
        if m2 := re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})\b", texto):  # o _norm tira a "/"
            c["dia_jogo"] = (int(m2.group(1)), int(m2.group(2)))
        c.pop("status", None)
    if m := re.search(r"(?:\bodd\s*|@\s*)(\d+[.,]\d+)", texto, re.I):
        c["odd"] = r._num(m.group(1))
    if m := re.search(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:u|un|unidades?)\b", texto, re.I):
        c["unidades"] = r._num(m.group(1))
    return c


def aplicar(chave, c):
    """Aplica o comando na tip: liquida/corrige, edita a mensagem do resultado (ou deixa na fila para postar)."""
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with cupula._trava:
        d = r._ler()
        t = d["tips"].get(chave)
        if not t:
            return "essa tip não existe mais"
        if c.get("apagar"):
            d["tips"].pop(chave)
            r._gravar(d)
            if isinstance(t.get("msg_resultado"), int):
                try:
                    cupula._api("deleteMessage", chat_id=cupula.GRUPO, message_id=t["msg_resultado"])
                except Exception:
                    pass
            return f"🗑 apagada do painel: {r.descricao(t)}"
        if "odd" in c:
            t["odd"] = c["odd"]
        if "unidades" in c:
            t["unidades"] = c["unidades"]
        if c.get("status"):
            if t["status"] != c["status"] or not t.get("placar"):
                t["placar"] = "conferido manualmente"
            t.update(status=c["status"], liquidada_em=t.get("liquidada_em") or agora, fonte="manual", manual=True,
                     reconferida=True, pedido_conferir=False)
        if t["status"] in STATUS_FRAC:
            t["pl_u"] = r._pl(t, STATUS_FRAC[t["status"]])
        r._gravar(d)
    if isinstance(t.get("msg_resultado"), int):
        try:
            cupula._api("editMessageText", chat_id=cupula.GRUPO, message_id=t["msg_resultado"], parse_mode="HTML",
                        text=r._texto_resultado(t), disable_web_page_preview=True, **r.botao_tip(t))
        except Exception as ex:
            if "not modified" not in str(ex):
                r.log.error(f"Privado: não editei o resultado de {chave}: {ex}")
    elif t["status"] in STATUS_FRAC:
        try:
            r.postar_fila()
        except Exception as ex:
            r.log.error(f"Privado: postar {chave}: {ex}")
    pl = f" → {t['pl_u']:+.2f}u" if t.get("pl_u") is not None and t["status"] in STATUS_FRAC else ""
    return (f"{NOME_STATUS.get(t['status'], t['status'])} · {r.descricao(t)}"
            + (f" · @{t['odd']:g}" if t.get("odd") else "") + (f" · {t['unidades']:g}u" if t.get("unidades") is not None else "")
            + pl)


def adiar_jogo(chave, dia, mes=None):
    """"jogo é dia 05": a tip fica com o jogo naquele dia (o bot procura nas fontes perto dessa data) e a pendência só
    volta se não sair resultado até a manhã seguinte."""
    hoje = datetime.now(r.BRT)
    mes = mes or (hoje.month if dia >= hoje.day - 3 else hoje.month % 12 + 1)
    ano = hoje.year + (1 if mes < hoje.month - 6 else 0)
    try:
        quando = datetime(ano, mes, dia, 23, 0)
    except ValueError:
        return "😕 data inválida"
    with cupula._trava:
        d = r._ler()
        t = d["tips"].get(chave)
        if not t:
            return "essa tip não existe mais"
        t["inicio"] = quando.isoformat()
        for k in ("vinculo", "vinculo_tentado", "conferida_em", "pedido_conferir", "motivo_conferir"):
            t.pop(k, None)
        if t["status"] == "nao_encontrada":
            t["status"] = "aberta"
        r._gravar(d)
    with _trava:
        e = _ler()
        e["avisadas"].setdefault(f"pend:{chave}", {})["adiar"] = \
            (quando.replace(tzinfo=r.BRT) + timedelta(hours=8)).astimezone(timezone.utc).isoformat(timespec="seconds")
        _gravar(e)
    return f"📅 ok, jogo dia {dia:02d}/{mes:02d}: {r.descricao(t)}. Confiro sozinho quando acabar."


def processar_botoes():
    """Cliques nos botões (o bot do PC recebe o clique e escreve na fila): aplica como se você tivesse respondido, tira os
    botões da mensagem e escreve o resultado nela."""
    if not FILA_BOTOES.exists():
        return
    with _trava:
        linhas = FILA_BOTOES.read_text(encoding="utf-8").splitlines()
        FILA_BOTOES.unlink()
    for linha in linhas:
        try:
            c = json.loads(linha)
            acao = {"g": "g", "r": "r", "d": "d", "apagar": "apagar", "esperar": "esperar", "ignorar": "ignorar",
                    "sim": "sim", "nao": "nao"}[c["acao"]]
            txt = resposta_privado(f"ref #{c['ref']}", acao) or "essa mensagem não está mais na lista"
            r.log.info(f"Privado: botão {acao} ref {c['ref']} -> {txt[:80]}")
            if c.get("msg"):
                try:
                    requests.post(f"https://api.telegram.org/bot{_token()}/editMessageReplyMarkup", timeout=25,
                                  json={"chat_id": cupula._env("TELEGRAM_CHAT_ID"), "message_id": c["msg"],
                                        "reply_markup": {"inline_keyboard": []}})
                except Exception:
                    pass
            if txt:  # ("" = o corretor responde sozinho depois)
                enviar(txt, responder_a=c.get("msg"), silencioso=True)
        except Exception as ex:
            r.log.error(f"Privado: botão {linha[:80]}: {ex}")


def resposta_privado(texto_respondido, texto):
    """Você respondeu uma mensagem minha no AUTOMAÇÃO. Devolve o texto da confirmação (ou None se não era minha)."""
    m = re.search(r"ref #([0-9a-f]{6})", texto_respondido or "")
    item = _ler()["msgs"].get(m.group(1)) if m else None
    if not item:
        return None
    if item["tipo"] == "correcao":  # 11/12: correção por frase (corretor.py): sim/não ou ajuste
        return __import__("corretor").continuar(m.group(1), item, texto)
    c = comando(texto)
    if item["tipo"] == "nao_entendi":
        if c.get("ignorar") or c.get("apagar"):
            with _trava:
                e = _ler()
                e["msgs"][m.group(1)]["ignorada"] = True
                _gravar(e)
            return "👍 ok, não é aposta."
        feitas = _registrar_pela_resposta(item, texto)
        if not feitas:
            with _trava:
                e = _ler()
                e["msgs"][m.group(1)]["resposta"] = texto
                _gravar(e)
            return "📝 Anotei o que você escreveu; fica na lista de não lidas para o Claude corrigir."
        return "✅ Registrada:\n" + "\n".join(
            f"• {_e(r.descricao(t))}" + (f" · {_e(' x '.join(t['times']))}" if t.get("times") else "")
            + (f" · @{t['odd']:g}" if t.get("odd") else "") + (f" · {t['unidades']:g}u" if t.get("unidades") is not None else "")
            + (f" · {_e(t['casa'])}" if t.get("casa") else "") for t in feitas.values())
    if item["tipo"] == "odd":  # 🔍 a odd lida pelo Claude não bate com a registrada
        if c.get("ignorar"):
            return "👍 ok, fica a odd que estava."
        if "odd" not in c and "unidades" not in c:
            return "😕 Responda <code>odd 2.10</code> (a certa) ou <code>ignorar</code>."
        return _e(aplicar(item["chave"], {k: v for k, v in c.items() if k in ("odd", "unidades")}))
    if item["tipo"] == "pendente":
        chave = item["chave"]
        if c.get("esperar"):
            with _trava:
                e = _ler()
                e["avisadas"].setdefault(f"pend:{chave}", {})["adiar"] = (datetime.now(timezone.utc) + timedelta(hours=20)).isoformat(timespec="seconds")
                _gravar(e)
            return "⏰ ok, pergunto de novo amanhã."
        if c.get("dia_jogo"):
            return _e(adiar_jogo(chave, *c["dia_jogo"]))
        if c.get("ignorar"):
            c = {"apagar": True}
        if not (c.get("status") or c.get("apagar") or "odd" in c or "unidades" in c):
            return ("😕 Não entendi. Responda <code>g</code>, <code>r</code>, <code>d</code>, <code>mg</code>, <code>mr</code>, "
                    "<code>apagar</code>, <code>esperar</code> ou <code>jogo dia 05</code> (se o jogo ainda não aconteceu).")
        if r._ler()["tips"].get(chave, {}).get("status") == "nao_encontrada" and not c.get("status") and not c.get("apagar"):
            return "😕 Diga também o resultado (<code>g</code>, <code>r</code> ou <code>d</code>)."
        return _e(aplicar(chave, c))
    return None


def corrigir_resultado(alvo, texto):
    """Você respondeu uma mensagem de resultado no tópico 📊 Resultados: corrige a tip daquela mensagem."""
    d = r._ler()
    chave = next((k for k, t in d["tips"].items() if t.get("msg_resultado") == alvo), None)
    if not chave:
        return None
    c = comando(texto)
    if not (c.get("status") or c.get("apagar") or "odd" in c or "unidades" in c):
        return None
    return chave, aplicar(chave, c)


# ---------------------------------------------------------------- backup diário

ARQUIVOS_BACKUP = ["cupula_tips.json", "cupula_estado.json", "cupula_privado.json", "lesoes_canal.json", "cloudbet_eventos.json",
                    "cupula_track.json"]


def backup_diario():
    """1x por dia (a partir das 04:00 de Brasília): zip dos dados -> backups/ no servidor (30 dias) e cópia no seu
    privado do AUTOMAÇÃO, sem som (se o disco do servidor morrer, o último backup está no Telegram)."""
    import zipfile
    agora = datetime.now(r.BRT)
    hoje = agora.strftime("%Y-%m-%d")
    if agora.hour < 4 or _ler().get("ultimo_backup") == hoje:
        return
    pasta = cupula.PASTA / "backups"
    pasta.mkdir(exist_ok=True)
    zipado = pasta / f"cupula_{hoje}.zip"
    __import__("banco").exportar_todas(forcar=True)  # banco ligado: os JSON do backup saem do banco agora
    with zipfile.ZipFile(zipado, "w", zipfile.ZIP_DEFLATED) as z:
        for nome in ARQUIVOS_BACKUP:
            if (cupula.PASTA / nome).exists():
                z.write(cupula.PASTA / nome, nome)
    for velho in sorted(pasta.glob("cupula_*.zip"))[:-30]:
        velho.unlink()
    with _trava:
        e = _ler()
        e["ultimo_backup"] = hoje
        _gravar(e)
    tips = len(r._ler()["tips"])
    enviar_arquivo(zipado, f"Backup da Cúpula {agora:%d/%m/%Y} · {tips} tips · {zipado.stat().st_size / 1e6:.1f} MB")
    r.log.info(f"Backup: {zipado.name} feito e mandado no privado")
