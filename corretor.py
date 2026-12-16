"""Correção por frase no AUTOMAÇÃO (11/12, pedido do dono: "ele precisa entender QUALQUER COMANDO DE CORREÇÃO que eu der,
assim como eu mando pra você").

Mensagem solta no AUTOMAÇÃO (texto, print, mensagem encaminhada) ou resposta a uma mensagem do bot -> o Claude procura a
tip/aposta, TESTA a mudança numa cópia (refaz a conferência) e manda a PROPOSTA (antes -> depois). Só aplica com o "sim"
(ou o botão). Outra resposta = ajuste da proposta (a conversa continua de onde parou).
"""
import base64
import copy
import json
import re
import threading
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cupula
import resultados as r

MODELO = "claude-opus-5-5"
CONVERSAS = cupula.PASTA / "corretor_conversas"
PEDIDOS = cupula.PASTA / "cupula_pedidos_claude.jsonl"  # o que precisa de código (ensinar o leitor): o Claude do PC lê
FRAC = {"green": 1, "meio_green": 0.5, "devolvida": 0, "meio_red": -0.5, "red": -1}
LIQUIDACAO = ("placar", "pl_u", "liquidada_em", "conferida_em", "reconferida", "reconferida_em", "fonte", "manual")
SIM = {"sim", "s", "ss", "pode", "confirma", "confirmo", "ok", "aplica", "aplicar", "manda", "isso", "certo", "beleza", "blz",
       "yes", "y", "faz", "faca", "pode aplicar", "sim pode", "pode sim"}
NAO = {"nao", "n", "cancela", "cancelar", "deixa", "esquece", "nada", "para"}
_fila = []  # mensagens soltas esperando juntar (texto + encaminhada chegam separadas)
_trava = threading.Lock()


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.,@/+-]+", " ", s)).strip()


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(txt):
    r.log.info(f"Corretor: {txt}")


# --------------------------------------------------------------------------------------------- caminhos "a.b.0.c"

def _partes(caminho):
    return [int(p) if p.isdigit() else p for p in str(caminho).split(".")]


def _por(obj, caminho, valor):
    ps = _partes(caminho)
    for p in ps[:-1]:
        if isinstance(obj, list):
            obj = obj[p]
        else:
            obj = obj.setdefault(p, {})
    if isinstance(obj, list):
        obj[ps[-1]] = valor
    else:
        obj[ps[-1]] = valor


def _tirar(obj, caminho):
    ps = _partes(caminho)
    try:
        for p in ps[:-1]:
            obj = obj[p]
        if isinstance(obj, list):
            obj.pop(ps[-1])
        else:
            obj.pop(ps[-1], None)
    except (KeyError, IndexError, TypeError):
        pass


# --------------------------------------------------------------------------------------------- ferramentas do Claude

def _quando(x):
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _resumo_tip(k, t):
    try:
        desc = r.descricao(t)
    except Exception:
        desc = t.get("tipo")
    return {"chave": k, "tipster": t.get("tipster"), "recebida": t.get("recebida"), "aposta": desc,
            "times": t.get("times"), "status": t.get("status"), "odd": t.get("odd"), "unidades": t.get("unidades"),
            "casa": t.get("casa"), "placar": t.get("placar"), "tipo": t.get("tipo")}


def _resumo_aposta(i, b):
    return {"id": i, "usuario": b.get("usuario"), "criada": b.get("criada"), "jogo": b.get("jogo"), "mercado": b.get("mercado"),
            "aposta": b.get("aposta"), "casa": b.get("casa"), "odd": b.get("odd"), "valor": b.get("valor"),
            "status": b.get("status"), "tipster": b.get("tipster"), "tip": b.get("tip"), "excluida": bool(b.get("excluida")),
            "tem_leitura": bool(b.get("leitura"))}


def buscar(palavras="", tipster="", dias=3, status="", tipo="", onde="ambos", usuario="dono"):
    """Tips (e apostas do Track) dos últimos N dias que têm TODAS as palavras."""
    import ivibet_peixe
    import track as T
    limite = datetime.now(timezone.utc) - timedelta(days=max(0.1, min(float(dias or 3), 90)))
    ps = [p for p in _norm(palavras).split() if len(p) >= 2]
    saida = {}
    if onde in ("tips", "ambos"):
        achadas = []
        for k, t in r._ler()["tips"].items():
            q = _quando(t.get("recebida"))
            if q and q < limite:
                continue
            if tipster and _norm(tipster) not in _norm(t.get("tipster")):
                continue
            if status and t.get("status") != status:
                continue
            if tipo and t.get("tipo") != tipo:
                continue
            if ps:
                try:
                    desc = r.descricao(t)
                except Exception:
                    desc = ""
                alvo = _norm(" ".join([k, " ".join(t.get("times") or []), t.get("texto") or "", desc, str(t.get("placar") or ""),
                                       t.get("casa") or "", t.get("time") or "", t.get("jogador") or ""]))
                if not all(p in alvo for p in ps):
                    continue
            achadas.append((t.get("recebida") or "", k, t))
        achadas.sort(reverse=True)
        saida["tips"] = [_resumo_tip(k, t) for _, k, t in achadas[:25]]
        saida["tips_total"] = len(achadas)
    if onde in ("track", "ambos"):
        dono = ivibet_peixe.DONO
        achadas = []
        for i, b in T._ler()["apostas"].items():
            if usuario == "dono" and b.get("usuario") != dono:
                continue
            q = _quando(b.get("criada"))
            if q and q < limite:
                continue
            if status and b.get("status") != status:
                continue
            if ps:
                alvo = _norm(" ".join(str(b.get(c) or "") for c in ("jogo", "mercado", "aposta", "descricao", "casa", "tipster",
                                                                     "tip", "placar")) + " " + i)
                if not all(p in alvo for p in ps):
                    continue
            achadas.append((b.get("criada") or "", i, b))
        achadas.sort(reverse=True)
        saida["apostas_track"] = [_resumo_aposta(i, b) for _, i, b in achadas[:25]]
        saida["apostas_total"] = len(achadas)
    return saida


def ver(onde, id):
    """A tip (ou aposta do Track) inteira, com todos os campos."""
    if onde == "tip":
        t = r._ler()["tips"].get(id)
        if not t:
            return {"erro": f"tip {id} não existe"}
        t = copy.deepcopy(t)
        if len(t.get("texto") or "") > 3000:
            t["texto"] = t["texto"][:3000] + "…"
        try:
            t["_descricao"] = r.descricao(t)
        except Exception:
            pass
        return t
    import track as T
    b = T._ler()["apostas"].get(str(id))
    if not b:
        return {"erro": f"aposta {id} não existe"}
    b = copy.deepcopy(b)
    if b.get("leitura") and len(b["leitura"].get("texto") or "") > 2000:
        b["leitura"]["texto"] = b["leitura"]["texto"][:2000] + "…"
    return b


def _conferir_copia(t):
    """Refaz a conferência numa cópia: (status, placar) se o jogo acabou; senão o que está acontecendo."""
    c = copy.deepcopy(t)
    c["status"] = "aberta"
    for f in LIQUIDACAO:
        c.pop(f, None)
    try:
        res = r._resultado(c)
    except Exception as ex:
        return {"erro_conferindo": f"{type(ex).__name__}: {ex}"}
    if res and res[0] != "conferir":
        return {"resultado": r._status(res[0]), "placar": str(res[1]), "pl_u": r._pl(c, res[0])}
    out = {"resultado": None, "motivo": str(res[1]) if res else "jogo não terminou ou não achei o jogo nas fontes"}
    try:
        out["ao_vivo"] = r._situacao_ao_vivo(copy.deepcopy(c))
    except Exception:
        pass
    return out


def simular(onde, id, mudar=None, remover=None):
    """Aplica numa CÓPIA e refaz a conferência: mostra como ficaria. Não grava nada."""
    mudar, remover = mudar or {}, remover or []
    if onde == "tip":
        t = r._ler()["tips"].get(id)
        if not t:
            return {"erro": f"tip {id} não existe"}
        t = copy.deepcopy(t)
        antes = r.descricao(t)
        for p, v in mudar.items():
            _por(t, p, v)
        for p in remover:
            _tirar(t, p)
        try:
            depois = r.descricao(t)
        except Exception as ex:
            return {"erro": f"a tip ficaria inválida: {type(ex).__name__}: {ex}"}
        out = {"antes": antes, "depois": depois, "status_hoje": r._ler()["tips"][id].get("status")}
        if "status" not in mudar:
            out.update(_conferir_copia(t))
        return out
    import track as T
    b = T._ler()["apostas"].get(str(id))
    if not b:
        return {"erro": f"aposta {id} não existe"}
    b = copy.deepcopy(b)
    for p, v in mudar.items():
        _por(b, p, v)
    for p in remover:
        _tirar(b, p)
    out = {"aposta_depois": _resumo_aposta(str(id), b)}
    if b.get("tip"):
        out["aviso"] = (f"aposta ligada à tip {b['tip']}: o resultado vem da tip (corrija a tip; status direto aqui "
                        "fica 'à mão' e para de seguir a tip)")
    if b.get("leitura") and "status" not in mudar:
        out.update(_conferir_copia(dict(b["leitura"], odd=b.get("odd"), unidades=1)))
    return out


def anotar_para_claude(texto):
    with _trava:
        with PEDIDOS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"quando": _agora(), "texto": texto}, ensure_ascii=False) + "\n")
    return {"ok": True}


FERRAMENTAS = [
    {"name": "buscar", "description": "Procura tips da Cúpula e/ou apostas do Cúpula Track. Palavras = TODAS precisam aparecer "
     "(times, tipster, mercado, casa, jogador; sem acento). Volta as mais recentes primeiro (até 25).",
     "input_schema": {"type": "object", "properties": {
         "palavras": {"type": "string"}, "tipster": {"type": "string"},
         "dias": {"type": "number", "description": "quantos dias para trás (padrão 3, até 90)"},
         "status": {"type": "string", "description": "aberta, green, red, devolvida, meio_green, meio_red, nao_encontrada, "
                    "descartada (tips) / pendente... (Track)"},
         "tipo": {"type": "string", "description": "tipo da tip (ex.: estat_time, jogador, total, combo) — útil para ver "
                  "exemplos do formato certo"},
         "onde": {"type": "string", "enum": ["tips", "track", "ambos"]},
         "usuario": {"type": "string", "enum": ["dono", "todos"], "description": "apostas do Track: só do dono (padrão)"}}}},
    {"name": "ver", "description": "Mostra a tip (ou a aposta do Track) inteira, com todos os campos e o texto original.",
     "input_schema": {"type": "object", "properties": {"onde": {"type": "string", "enum": ["tip", "track"]},
                                                       "id": {"type": "string"}}, "required": ["onde", "id"]}},
    {"name": "simular", "description": "Aplica a mudança numa CÓPIA e refaz a conferência do resultado (nada é gravado). "
     "Use SEMPRE antes de propor uma mudança de mercado/linha/time. Campos com caminho: 'time', 'linha', 'pernas.1.time', "
     "'leitura.linha'.",
     "input_schema": {"type": "object", "properties": {
         "onde": {"type": "string", "enum": ["tip", "track"]}, "id": {"type": "string"},
         "mudar": {"type": "object", "description": "{campo: valor novo}"},
         "remover": {"type": "array", "items": {"type": "string"}, "description": "campos a tirar"}},
         "required": ["onde", "id"]}},
    {"name": "anotar_para_claude", "description": "Anota algo que precisa de mudança no CÓDIGO (ex.: ensinar o leitor a ler um "
     "mercado/casa novo para as próximas tips). O Claude do PC lê depois. Corrija a tip agora E anote.",
     "input_schema": {"type": "object", "properties": {"texto": {"type": "string"}}, "required": ["texto"]}},
    {"name": "propor", "description": "FINAL: manda ao dono a proposta de correção (só aplica quando ele confirmar).",
     "input_schema": {"type": "object", "properties": {
         "mudancas": {"type": "array", "items": {"type": "object", "properties": {
             "onde": {"type": "string", "enum": ["tip", "track"]}, "id": {"type": "string"},
             "mudar": {"type": "object"}, "remover": {"type": "array", "items": {"type": "string"}},
             "apagar": {"type": "boolean", "description": "tip: apaga do painel (não era aposta). Track: exclui a aposta"},
             "reconferir": {"type": "boolean", "description": "refazer o resultado depois de mudar (padrão: sim, se não "
                            "mandou status)"}},
             "required": ["onde", "id"]}},
         "resumo": {"type": "string", "description": "o que vai mudar, em português simples, com antes -> depois e o "
                    "resultado que fica (curto: o dono lê no celular)"}},
         "required": ["mudancas", "resumo"]}},
    {"name": "perguntar", "description": "FINAL: pergunta ao dono quando não tem certeza (ex.: achou 2 tips possíveis).",
     "input_schema": {"type": "object", "properties": {"pergunta": {"type": "string"}}, "required": ["pergunta"]}},
    {"name": "responder", "description": "FINAL: responde sem mudar nada (era só uma pergunta, já estava certo, ou não dá).",
     "input_schema": {"type": "object", "properties": {"texto": {"type": "string"}}, "required": ["texto"]}},
]
FUNCOES = {"buscar": buscar, "ver": ver, "simular": simular, "anotar_para_claude": anotar_para_claude}


def _sistema():
    estat = ", ".join(f"{i}={n}" for i, n in r.NOME_ESTAT.items())
    stat = ", ".join(f"{k}={v}" for k, v in r.NOME_STAT.items())
    hoje = datetime.now(cupula.BRT if hasattr(cupula, "BRT") else timezone(timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M")
    return f"""Você é o assistente de correções da Cúpula (grupo de tips de apostas) e do Cúpula Track (planilha de apostas
do dono). O dono manda pelo Telegram, em português informal, o que está errado: uma tip lida errado (mercado, time, linha,
jogador, odd, unidades, casa), um resultado errado (green/red), uma tip que não era aposta, uma aposta do Track errada etc.
Às vezes vem um print ou uma mensagem encaminhada (resultado do grupo, bilhete) mostrando de qual aposta ele fala.

Agora: {hoje} (Brasília). Responda SEMPRE em português, curto e sem jargão (ele lê no celular).

Como trabalhar:
1. Ache a tip/aposta certa com buscar (use times, tipster, mercado). Na dúvida entre várias, pergunte (perguntar).
2. Veja a tip inteira (ver) e o texto original do tipster para entender o que foi lido errado.
3. Monte a correção nos MESMOS campos/formato que as tips usam (para ver exemplos de um tipo: buscar com tipo=... e ver).
4. simular a mudança: confirme que a descrição nova está certa e veja o resultado que ela daria.
5. propor (o dono confirma antes de aplicar). Se ele já disse o resultado (green/red/devolvida/meio), use mudar
   {{"status": "..."}}. Se mudou o mercado (ou o resultado foi dado errado pelas fontes), NÃO mande status: deixe
   reconferir (o resultado é refeito na hora pelas fontes; se o jogo não acabou, a tip volta a ficar aberta).
6. Se o erro é do leitor (vai se repetir nas próximas tips), corrija a tip E use anotar_para_claude explicando o padrão.

Formato das tips (campos principais): tipster, times [casa, fora], esporte (soccer, basketball, tennis, hockey...),
tipo (vencedor, total, time_total, handicap, ambas, escanteios, cartoes, handicap_escanteios, estat_time, jogador, combo...),
periodo (ft, 1t, 2t...), lado (over/under), linha, time (o time da aposta; em estat_time sem time = do jogo), handicap,
estat (estat_time: {estat}), jogador + stat (jogador: {stat}), pernas (combo: lista de seleções no mesmo formato),
odd, unidades (u), casa, status, placar, pl_u (lucro em u).
Unidade do dono = R$50 (desde 16/12/2026). Odd de múltipla = produto das odds das seleções.
Apostas do Track: jogo, mercado, aposta, casa, odd, valor (R$), status (pendente, green, red, devolvida, meio_green,
meio_red), tip (chave da tip ligada: o resultado vem dela), leitura (aposta de print: mesmo formato de tip).
Nunca invente: se não achou ou não entendeu, pergunte."""


def _cliente():
    import anthropic
    return anthropic.Anthropic(api_key=cupula._env("ANTHROPIC_API_KEY"), timeout=240.0)


def _bloco(b):
    d = b.to_dict() if hasattr(b, "to_dict") else b.model_dump(exclude_none=True)
    return d


def _rodar(msgs):
    """Laço de ferramentas até uma resposta final. Devolve (final, msgs)."""
    cliente = _cliente()
    for _ in range(20):
        resp = cliente.messages.create(model=MODELO, max_tokens=12000, system=_sistema(), tools=FERRAMENTAS,
                                       thinking={"type": "adaptive"}, messages=msgs)
        msgs.append({"role": "assistant", "content": [_bloco(b) for b in resp.content]})
        usos = [b for b in resp.content if b.type == "tool_use"]
        if not usos:
            texto = " ".join(b.text for b in resp.content if b.type == "text").strip()
            return {"tipo": "responder", "texto": texto or "Não consegui entender. Pode explicar de outro jeito?"}, msgs
        res, final = [], None
        for u in usos:
            if u.name in ("propor", "perguntar", "responder"):
                final = final or dict(u.input, tipo=u.name)
                res.append({"type": "tool_result", "tool_use_id": u.id, "content": "enviado ao dono"})
                continue
            try:
                saida = FUNCOES[u.name](**(u.input or {}))
            except Exception as ex:
                saida = {"erro": f"{type(ex).__name__}: {ex}"}
            res.append({"type": "tool_result", "tool_use_id": u.id,
                        "content": json.dumps(saida, ensure_ascii=False, default=str)[:30000]})
        msgs.append({"role": "user", "content": res})
        if final:
            return final, msgs
    return {"tipo": "responder", "texto": "Me enrolei procurando isso. Pode mandar de novo com mais detalhe?"}, msgs


# --------------------------------------------------------------------------------------------- aplicar

def _aplicar_tip(k, m):
    import privado
    if m.get("apagar"):
        return privado.aplicar(k, {"apagar": True})
    mudar, remover = m.get("mudar") or {}, m.get("remover") or []
    agora = _agora()
    with cupula._trava:
        d = r._ler()
        t = d["tips"].get(k)
        if not t:
            return f"{k}: essa tip não existe mais"
        for p, v in mudar.items():
            if p != "status":
                _por(t, p, v)
        for p in remover:
            _tirar(t, p)
        st = mudar.get("status")
        if st in FRAC:
            if t["status"] != st or not t.get("placar"):
                t["placar"] = "conferido manualmente"
            t.update(status=st, liquidada_em=t.get("liquidada_em") or agora, fonte="manual", manual=True, reconferida=True,
                     pl_u=r._pl(t, FRAC[st]))
        elif st and st != "aberta":
            t["status"] = st
        elif m.get("reconferir", True) or st == "aberta":  # ("aberta" = reabrir: refaz a conferência)
            res = _conferir_copia(t)
            if res.get("resultado"):
                for f in LIQUIDACAO:
                    t.pop(f, None)
                t.update(status=res["resultado"], placar=res["placar"], pl_u=res["pl_u"], liquidada_em=agora,
                         conferida_em=agora, fonte="correção")
            elif "erro_conferindo" not in res:
                for f in LIQUIDACAO:
                    t.pop(f, None)
                t["status"] = "aberta"
        elif t["status"] in FRAC:
            t["pl_u"] = r._pl(t, FRAC[t["status"]])
        msg = t.get("msg_resultado")
        reaberta = t["status"] not in FRAC and isinstance(msg, int)
        if reaberta:
            t.pop("msg_resultado")
        r._gravar(d)
        t = copy.deepcopy(t)
    if isinstance(msg, int):
        try:
            if reaberta:  # o resultado postado não vale mais: sai; o certo é postado quando o jogo acabar
                cupula._api("deleteMessage", chat_id=cupula.GRUPO, message_id=msg)
            else:
                cupula._api("editMessageText", chat_id=cupula.GRUPO, message_id=msg, parse_mode="HTML",
                            text=r._texto_resultado(t), disable_web_page_preview=True, **r.botao_tip(t))
        except Exception as ex:
            if "not modified" not in str(ex):
                r.log.error(f"Corretor: mensagem do resultado de {k}: {ex}")
    elif t["status"] in FRAC and msg is None:
        try:
            r.postar_fila()
        except Exception as ex:
            r.log.error(f"Corretor: postar {k}: {ex}")
    st_txt = {"aberta": "⏳ aberta (confere quando o jogo acabar)"}.get(t["status"], t["status"].upper())
    pl = f" · {t['pl_u']:+.2f}u" if t.get("pl_u") is not None and t["status"] in FRAC else ""
    return f"{r.descricao(t)} · {st_txt}{pl}"


def _aplicar_aposta(i, m):
    import track as T
    i = str(i)
    mao_campos = ("casa", "odd", "valor", "status", "inicio", "aposta", "mercado", "jogo", "tipster")
    with T._trava:
        d = T._ler()
        b = d["apostas"].get(i)
        if not b:
            return f"aposta {i}: não existe mais"
        if m.get("apagar"):
            b["excluida"] = T._agora()
        else:
            mudar = m.get("mudar") or {}
            for p, v in mudar.items():
                _por(b, p, v)
                topo = str(p).split(".")[0]
                if topo in mao_campos and topo not in b.setdefault("mao", []):
                    b["mao"].append(topo)
            for p in m.get("remover") or []:
                _tirar(b, p)
            if "status" not in mudar and b.get("leitura") and m.get("reconferir", True) and not b.get("tip") \
                    and any(str(p).startswith("leitura") for p in [*mudar, *(m.get("remover") or [])]):
                b["status"] = "pendente"  # a conferência das apostas de print refaz sozinha
                b["mao"] = [x for x in b.get("mao", []) if x != "status"]
                for f in ("placar", "liquidada", "liq_status", "conferir"):
                    b.pop(f, None)
        T._gravar(d)
        if b.get("msg"):
            try:
                T._recibo(d, i)
                T._gravar(d)
            except Exception as ex:
                r.log.error(f"Corretor: recibo {i}: {ex}")
        b = copy.deepcopy(b)
    if b.get("excluida"):
        return f"🗑 aposta {i} excluída do Track ({b.get('jogo')})"
    return f"Track {i}: {b.get('aposta')} ({b.get('mercado')}) · {b.get('casa')} @{b.get('odd')} · R$ {b.get('valor')} · {b.get('status')}"


def aplicar(mudancas):
    linhas = []
    for m in mudancas:
        try:
            linhas.append("✅ " + (_aplicar_tip(m["id"], m) if m.get("onde") == "tip" else _aplicar_aposta(m["id"], m)))
        except Exception as ex:
            r.log.exception(f"Corretor: aplicar {m}: {ex}")
            linhas.append(f"⚠️ {m.get('id')}: não consegui ({type(ex).__name__}: {ex})")
    return "\n".join(linhas)


# --------------------------------------------------------------------------------------------- conversa no Telegram

def _guardar(ref, msgs):
    CONVERSAS.mkdir(exist_ok=True)
    (CONVERSAS / f"{ref}.json").write_text(json.dumps(msgs, ensure_ascii=False, default=str), encoding="utf-8")
    for a in CONVERSAS.glob("*.json"):  # limpa as de mais de 3 dias
        try:
            if datetime.now().timestamp() - a.stat().st_mtime > 3 * 86400:
                a.unlink()
        except OSError:
            pass


def _carregar(ref):
    try:
        return json.loads((CONVERSAS / f"{ref}.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def _mandar_final(final, msgs, responder_a=None):
    import html
    import privado
    conv = uuid.uuid4().hex[:8]
    _guardar(conv, msgs)
    if final["tipo"] == "propor":
        txt = (f"✏️ <b>Correção</b>\n{html.escape(final.get('resumo') or '')}\n\n"
               "Responda <b>sim</b> para aplicar (ou diga o que mudar).")
        privado.enviar(txt, item={"tipo": "correcao", "conversa": conv, "mudancas": final.get("mudancas") or []},
                       responder_a=responder_a, botoes=[[("✅ Aplicar", "sim"), ("❌ Cancelar", "nao")]])
    elif final["tipo"] == "perguntar":
        privado.enviar(f"❓ {html.escape(final.get('pergunta') or '')}", item={"tipo": "correcao", "conversa": conv},
                       responder_a=responder_a)
    else:
        privado.enviar(f"💬 {html.escape(final.get('texto') or '')}", item={"tipo": "correcao", "conversa": conv},
                       responder_a=responder_a)
    _log(f"{final['tipo']}: {str(final.get('resumo') or final.get('pergunta') or final.get('texto'))[:150]}")


def _conteudo(textos, imagens):
    c = []
    for dados, tipo in imagens or []:
        c.append({"type": "image", "source": {"type": "base64", "media_type": tipo or "image/jpeg",
                                              "data": base64.standard_b64encode(dados).decode()}})
    c.append({"type": "text", "text": "\n\n".join(textos) or "(só a imagem)"})
    return c


def pedido(textos, imagens=(), contexto=None):
    """Pedido novo (mensagem solta ou resposta a uma mensagem que não é de correção). Roda em segundo plano."""
    import privado

    def rodar():
        try:
            ts = list(textos)
            if contexto:
                ts.insert(0, f"(o dono respondeu esta mensagem do bot:)\n{contexto}")
            final, msgs = _rodar([{"role": "user", "content": _conteudo(ts, imagens)}])
            _mandar_final(final, msgs)
        except Exception as ex:
            r.log.exception(f"Corretor: pedido {textos}: {ex}")
            try:
                privado.enviar(f"⚠️ Não consegui ver isso agora ({type(ex).__name__}). Tente de novo em instantes.")
            except Exception:
                pass
    threading.Thread(target=rodar, name="corretor", daemon=True).start()


def continuar(ref, item, texto):
    """Resposta a uma mensagem de correção: sim/não ou ajuste. Devolve o texto para mandar (ou None = vai em segundo plano)."""
    n = _norm(texto).strip(" .!")
    if item.get("mudancas") and (n in SIM or re.fullmatch(r"(?:sim|pode|ok|isso)\b.{0,20}", n)):
        if item.get("aplicada"):
            return "Essa correção já foi aplicada."
        import privado
        with privado._trava:
            e = privado._ler()
            if ref in e["msgs"]:
                e["msgs"][ref]["aplicada"] = _agora()
                privado._gravar(e)
        feito = aplicar(item["mudancas"])
        _log(f"aplicada ref {ref}: {feito[:200]}")
        return "Feito:\n" + __import__("html").escape(feito)
    if n in NAO:
        return "👍 Ok, não mudei nada."
    msgs = _carregar(item.get("conversa") or "")
    import privado

    def rodar():
        try:
            m = msgs or []
            if m and m[-1]["role"] == "user":  # (o fim é o resultado das ferramentas: o texto novo vai junto)
                m[-1]["content"] = list(m[-1]["content"]) + [{"type": "text", "text": texto}]
            else:
                m.append({"role": "user", "content": [{"type": "text", "text": texto}]})
            final, m = _rodar(m)
            _mandar_final(final, m)
        except Exception as ex:
            r.log.exception(f"Corretor: continuar {ref}: {ex}")
            try:
                privado.enviar(f"⚠️ Não consegui ver isso agora ({type(ex).__name__}). Tente de novo em instantes.")
            except Exception:
                pass
    threading.Thread(target=rodar, name="corretor", daemon=True).start()
    return ""  # ("" = em segundo plano; None faria o cupula.py abrir outro pedido)


# --------------------------------------------------------------------------------------------- juntar mensagens soltas

def na_fila(texto, imagens, quando):
    """Mensagem solta do dono (texto, print, encaminhada). Junta as que chegam em sequência (comentário + encaminhada)."""
    with _trava:
        _fila.append({"texto": texto, "imagens": list(imagens or []), "quando": quando})


def soltar_fila(espera=6):
    """Quando as mensagens pararam de chegar há 'espera' s: vira um pedido só."""
    with _trava:
        if not _fila or (datetime.now(timezone.utc) - max(x["quando"] for x in _fila)).total_seconds() < espera:
            return
        lote = list(_fila)
        _fila.clear()
    textos = [x["texto"] for x in lote if x["texto"]]
    imagens = [i for x in lote for i in x["imagens"]][:5]
    pedido(textos, imagens)
