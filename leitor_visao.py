"""
Leitura do print do bilhete com o Claude (visão), no lugar do Tesseract quando ele falha — pedido do usuário, 03/11/2026.
O Tesseract erra o que mais importa (odd 2.55 lida como 2.99, "PSG" sumindo, escudo virando "O"); o Claude lê o bilhete
como uma pessoa e devolve cada seleção organizada. Usos:
 1. tip que a leitura normal não entendeu: monta a tip pelo que o Claude leu (antes de te perguntar no privado);
 2. tip registrada a partir de um print: confere a odd com a leitura do Claude; se não bater, te pergunta no privado.
Sem ANTHROPIC_API_KEY no .env, fica desligado (tudo segue como antes).
Cada print é lido uma vez: o resultado fica em "<print>.visao.json".
"""
import base64
import json
import re
from pathlib import Path

import cupula
import resultados as r

MODELO = "claude-opus-5-5"

ESQUEMA = {
    "type": "object",
    "properties": {
        "e_bilhete": {"type": "boolean", "description": "true se a imagem é um bilhete/cupom/cartão de aposta"},
        "casa": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "casa de apostas, se der para saber"},
        "tipo": {"type": "string", "enum": ["simples", "multipla", "criar_aposta", "nao_sei"]},
        "liquidado": {"type": "boolean", "description": "true se o bilhete já mostra ganhou/perdeu/devolvido"},
        "selecoes": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "esporte": {"type": "string", "description": "futebol, basquete, tenis, hoquei, futebol_americano, volei, mma, outro"},
                "time_casa": {"type": "string", "description": "mandante, como escrito no print ('' se não aparece)"},
                "time_fora": {"type": "string", "description": "visitante, como escrito no print ('' se não aparece)"},
                "data_hora": {"type": "string", "description": "dd/mm hh:mm do jogo, se aparecer; senão ''"},
                "mercado": {"type": "string", "description": "nome do mercado exatamente como no print"},
                "selecao": {"type": "string", "description": "a escolha exatamente como no print (ex.: 'Mais de 2,5', 'Barcelona', 'PSG (+0,5)')"},
                "jogador": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "nome do jogador, se for aposta de jogador"},
                "odd": {"anyOf": [{"type": "number"}, {"type": "null"}], "description": "odd da seleção, se aparecer"},
            },
            "required": ["esporte", "time_casa", "time_fora", "data_hora", "mercado", "selecao", "jogador", "odd"],
            "additionalProperties": False,
        }},
        "odd_total": {"anyOf": [{"type": "number"}, {"type": "null"}],
                      "description": "a odd do bilhete (na múltipla/criar aposta, a odd final; se houver odd riscada e odd nova/turbinada, a NOVA)"},
        "valor_apostado": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        "retorno": {"anyOf": [{"type": "number"}, {"type": "null"}], "description": "ganho/retorno possível"},
        "duvidas": {"type": "string", "description": "o que ficou ilegível ou ambíguo ('' se nada)"},
    },
    "required": ["e_bilhete", "casa", "tipo", "liquidado", "selecoes", "odd_total", "valor_apostado", "retorno", "duvidas"],
    "additionalProperties": False,
}

INSTRUCOES = (
    "Você lê prints de bilhetes de aposta esportiva (casas brasileiras e internacionais: 99play, CopaWin, Stake, "
    "Cloudbet, 1win, GiroCerto, Overtime, BC.Game etc.). Extraia o que o bilhete mostra, sem inventar: copie nomes de "
    "times, jogadores, mercados e seleções como estão escritos. Números com vírgula decimal viram ponto (2,55 -> 2.55). "
    "Ignore contadores que não são odd (ex.: '27.342 pessoas apostaram'), saldo, botões e propaganda. Se a odd aparece "
    "riscada e ao lado uma odd maior (turbinada/super odd), a odd do bilhete é a nova. Em 'criar aposta' (várias seleções "
    "do mesmo jogo) repita o jogo em cada seleção. Se algo estiver ilegível, deixe vazio/null e diga em 'duvidas'.")


VISAO_LIGADA = False  # 03/12: a chave de API é só reserva para quando o login do dono bate o limite (pedido dele):
#                       esta conferência extra (Opus, sempre pela chave) fica desligada. True = volta a conferir.


def ligado():
    try:
        return VISAO_LIGADA and bool(cupula._env("ANTHROPIC_API_KEY"))
    except Exception:
        return False


def ler_bilhete(arquivo):
    """O bilhete do print, organizado (dict do ESQUEMA), ou None (desligado / erro / recusa)."""
    if not arquivo or not ligado():
        return None
    guardado = Path(f"{arquivo}.visao.json")
    if guardado.exists():
        try:
            return json.loads(guardado.read_text(encoding="utf-8"))
        except Exception:
            pass
    import anthropic
    dados = base64.standard_b64encode(Path(arquivo).read_bytes()).decode("utf-8")
    cliente = anthropic.Anthropic(api_key=cupula._env("ANTHROPIC_API_KEY"), timeout=120.0)
    try:
        resp = cliente.beta.messages.create(
            model=MODELO,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # recusa por engano do filtro de segurança: a própria API tenta outro modelo
            system=INSTRUCOES,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA}},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": dados}},
                {"type": "text", "text": "Leia este bilhete."}]}],
        )
    except anthropic.APIStatusError as ex:
        r.log.error(f"Visão {Path(arquivo).name}: API {ex.status_code} {ex.message}")
        return None
    except anthropic.APIConnectionError as ex:
        r.log.error(f"Visão {Path(arquivo).name}: sem conexão ({ex})")
        return None
    if resp.stop_reason == "refusal":
        r.log.error(f"Visão {Path(arquivo).name}: recusado")
        return None
    texto = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        bilhete = json.loads(texto)
    except ValueError:
        r.log.error(f"Visão {Path(arquivo).name}: resposta não é JSON ({resp.stop_reason})")
        return None
    guardado.write_text(json.dumps(bilhete, ensure_ascii=False), encoding="utf-8")
    r.log.info(f"Visão {Path(arquivo).name}: {bilhete.get('tipo')} · {len(bilhete.get('selecoes') or [])} seleções · "
               f"@{bilhete.get('odd_total')} · {resp.usage.input_tokens}+{resp.usage.output_tokens} tokens")
    return bilhete


ESPORTE = {"futebol": "soccer", "basquete": "basketball", "tenis": "tennis", "hoquei": "hockey",
           "futebol_americano": "football", "volei": "volleyball", "mma": "mma"}
CAMPOS_PERNA = ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim", "amarelos", "com_empate", "empate",
                "europeu", "jogador", "candidatos", "stat", "quarto", "set")


def odd_do_bilhete(b):
    """A odd que vale: retorno ÷ valor (quando os dois aparecem), senão a odd total, senão a da seleção única."""
    if b.get("valor_apostado") and b.get("retorno") and b["valor_apostado"] > 0:
        return round(b["retorno"] / b["valor_apostado"], 2)
    if b.get("odd_total"):
        return b["odd_total"]
    sels = b.get("selecoes") or []
    return sels[0].get("odd") if len(sels) == 1 else None


def montar_tip(b, legenda=""):
    """Bilhete lido -> tip no formato do resultados.py (simples ou combo). None se alguma seleção não for entendida."""
    if not b or not b.get("e_bilhete") or b.get("liquidado") or not b.get("selecoes"):
        return None
    from datetime import datetime
    agora = datetime.now(r.BRT)
    pernas = []
    for s in b["selecoes"]:
        jogo = f"{s['time_casa']} x {s['time_fora']}" if s.get("time_casa") and s.get("time_fora") else ""
        escolha = s["selecao"]
        if s.get("jogador") and s["jogador"].lower() not in f"{s['mercado']} {escolha}".lower():
            escolha = f"{s['jogador']} {escolha}"
        p = r.entender(b.get("casa") or "", " | ".join(x for x in (jogo, s["mercado"], escolha) if x))
        if not p.get("tipo") or p["tipo"] == "combo":
            return None
        perna = {k: v for k, v in p.items() if k in CAMPOS_PERNA and v is not None}
        perna["esporte"] = ESPORTE.get(s.get("esporte")) or p.get("esporte") or "soccer"
        if jogo:
            perna["times"] = [s["time_casa"].strip(), s["time_fora"].strip()]
        elif p.get("times"):
            perna["times"] = p["times"]
        if m := re.match(r"(\d{2})/(\d{2})\s+(\d{1,2}):(\d{2})", s.get("data_hora") or ""):
            dd, mm, hh, mi = (int(x) for x in m.groups())
            perna["inicio"] = datetime(agora.year + (mm < agora.month - 6), mm, dd, hh, mi).isoformat()
        if not perna.get("times") and perna.get("tipo") != "jogador":
            return None  # mercado de jogo sem dizer o jogo: não tem como conferir
        pernas.append(perna)
    so_texto = re.sub(r"https?://\S+", " ", legenda or "")
    u = re.search(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_texto)
    casa = r._casa_da_tip(f"{legenda} {b.get('casa') or ''}") or b.get("casa")
    if len(pernas) == 1:
        tip = dict(pernas[0], casa=casa, alternativas=[], texto=" ".join(f"{legenda} [visão] {json.dumps(b, ensure_ascii=False)}".split())[:600])
        tip.setdefault("periodo", "ft")
    else:
        tip = {"tipo": "combo", "pernas": pernas, "periodo": "ft", "casa": casa, "alternativas": [],
               "esporte": pernas[0].get("esporte"), "times": pernas[0].get("times"),
               "texto": " ".join(f"{legenda} [visão] {json.dumps(b, ensure_ascii=False)}".split())[:600]}
    if pernas[0].get("inicio"):
        tip["inicio"] = pernas[0]["inicio"]
    tip["odd"] = odd_do_bilhete(b)
    if u:
        tip["unidades"] = r._num(u.group(1))
    tip["lido_por"] = "visão"
    return tip


def registrar_pela_visao(tipster, msg_id, legenda, arquivo, recebida=None):
    """A leitura normal não registrou: tenta pelo Claude. True se registrou."""
    tip = montar_tip(ler_bilhete(arquivo), legenda)
    if not tip:
        return False
    r.registrar(tipster, msg_id, legenda or "", "", recebida, tip_pronta=tip)
    base = str(msg_id).split("#")[0]
    ok = any(k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#") for k in r._ler()["tips"])
    if ok:
        r.log.info(f"Visão: {tipster}:{msg_id} registrada pela leitura do Claude -> {r.descricao(tip)} @{tip.get('odd')}")
    return ok


def conferir_odd(tipster, msg_id, arquivo):
    """Tip registrada pelo OCR de um print: a odd bate com a que o Claude leu? Se não bater, te pergunta no privado."""
    tips = r._ler()["tips"]
    t = tips.get(f"{tipster}:{str(msg_id).split('#')[0]}")
    if not t or not t.get("odd") or t.get("lido_por") == "visão":
        return
    b = ler_bilhete(arquivo)
    odd_v = odd_do_bilhete(b) if b and b.get("e_bilhete") else None
    if not odd_v or abs(odd_v - t["odd"]) <= 0.011:
        return
    import privado
    chave = f"{tipster}:{str(msg_id).split('#')[0]}"
    with privado._trava:
        e = privado._ler()
        if f"odd:{chave}" in e["avisadas"]:
            return
        e["avisadas"][f"odd:{chave}"] = {"quando": r.datetime.now(r.timezone.utc).isoformat(timespec="seconds")}
        privado._gravar(e)
    privado.enviar(f"🔍 <b>Odd não bate</b> · {privado._e(tipster)} · <a href=\"{privado._link(msg_id)}\">abrir tip</a>\n"
                   f"<b>{privado._e(r.descricao(t))}</b>\n"
                   f"Registrei @{t['odd']:g}, mas lendo o print com mais cuidado vejo @{odd_v:g}.\n\n"
                   f"Responda <code>odd {odd_v:g}</code> para corrigir, ou <code>ignorar</code> se @{t['odd']:g} está certo.",
                   item={"tipo": "odd", "chave": chave})
