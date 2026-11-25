"""
Cúpula Track (25/11/2026): planilha de cada membro, pelo bot @CupulaTrack_bot.
👍 numa tip do grupo = planilha na hora (odd/casa da tip, valor = unidades x unidade da pessoa); tirou o 👍 = sai, se ainda
estiver pendente. Recibo silencioso no privado com os botões de ajuste. O resultado acompanha a tip (e as correções dela).
Em teste: só quem está em LIBERADOS. O bot NUNCA escreve no grupo (só no privado de quem tocou em Começar).
Chave em track_token.txt (não vai para o git); dados em cupula_track.json.
"""
import html
import json
import logging
import secrets
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import cupula
import resultados as r
import seguro

PASTA = Path(__file__).resolve().parent
ARQ = PASTA / "cupula_track.json"
CHAVE = PASTA / "track_token.txt"
# painel de cada um: site/track/<segredo>/ (endereço impossível de adivinhar; /novolink troca). Só leitura.
SITE = PASTA / "site" / "track"
MODELO = PASTA / "track_modelo.html"
URL = "https://150-230-229-46.sslip.io/track/"
LIBERADOS = {1358662817}  # em teste
ESPERA_TIP = 48 * 3600  # 👍 em mensagem ainda não lida: espera a tip ser registrada
BRT = timezone(timedelta(hours=-3))
CASAS = ["CopaWin", "Cloudbet", "Stake", "99play", "1win", "Kalshi", "LuckVolt", "BingoEmCasa", "Shuffle", "Velvetspin",
         "BC.Game", "Golazo"]
FRACAO = {"green": 1, "meio_green": 0.5, "devolvida": 0, "meio_red": -0.5, "red": -1}
NOME_STATUS = {"pendente": "⏳ Pendente", "green": "✅ Green", "meio_green": "✅ Meio green", "devolvida": "↩️ Devolvida",
               "meio_red": "❌ Meio red", "red": "❌ Red"}
log = logging.getLogger("track")
_trava = threading.RLock()
_digitando = {}  # usuário -> (id da aposta ou None, campo): o próximo texto dele responde isso


def _api(metodo, **dados):
    """A exceção do requests traz a chave na URL: nunca deixar ela subir para o log."""
    try:
        resp = requests.post(f"https://api.telegram.org/bot{CHAVE.read_text().strip()}/{metodo}", json=dados,
                             timeout=20 + dados.get("timeout", 0)).json()
    except Exception as ex:
        raise RuntimeError(f"Telegram {metodo}: {type(ex).__name__}") from None
    if not resp.get("ok"):
        raise RuntimeError(f"Telegram {metodo}: {resp.get('description')}")
    return resp["result"]


def _ler():
    if not ARQ.exists():
        return {"usuarios": {}, "apostas": {}, "espera": {}, "seq": 0}
    return json.loads(ARQ.read_text(encoding="utf-8"))


def _gravar(d):
    seguro.gravar_json(ARQ, d, ensure_ascii=False)
    try:
        _gerar(d)
    except Exception as ex:
        log.error(f"Track: painel falhou ({type(ex).__name__}: {ex})")


_paginas = {}  # usuário -> o que já está na página (só regrava quando muda)


def _gerar(d):
    for u, us in d["usuarios"].items():
        if not us.get("segredo"):
            continue
        campos = ("descricao", "jogo", "tipster", "esporte", "inicio", "criada", "casa", "odd", "valor", "status")
        ap = [{c: b.get(c) for c in campos} for b in d["apostas"].values() if b["usuario"] == u and not b.get("excluida")]
        atual = us["segredo"] + json.dumps(ap, ensure_ascii=False)
        if _paginas.get(u) == atual and (SITE / us["segredo"] / "index.html").exists():
            continue
        # "<" escapado: texto de tip não fecha o <script>
        dados = json.dumps({"apostas": ap, "gerado": _agora()}, ensure_ascii=False).replace("<", "\\u003c")
        pasta = SITE / us["segredo"]
        pasta.mkdir(parents=True, exist_ok=True)
        tmp = pasta / "index.tmp"
        tmp.write_text(MODELO.read_text(encoding="utf-8").replace("__DADOS__", dados), encoding="utf-8")
        tmp.replace(pasta / "index.html")
        _paginas[u] = atual


def _rs(v):
    return f"R${v:,.2f}".replace(",", "x").replace(".", ",").replace("x", ".")


def _num(texto):
    t = (texto or "").lower().replace("r$", "").replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if 0 < v < 1e7 else None  # (nan e infinito também ficam de fora)


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- contas
def _lucro(b):
    """Lucro em R$ da aposta já decidida; None se pendente ou faltando valor/odd."""
    f = FRACAO.get(b["status"])
    if f is None or not b.get("valor"):
        return None
    if f > 0:
        return round(b["valor"] * f * (b["odd"] - 1), 2) if b.get("odd") else None
    return round(b["valor"] * f, 2)


def _da_tip(b, t):
    """Copia da tip o que a pessoa não mudou à mão. O valor usa a unidade que ela tinha ao planilhar."""
    novo = {"descricao": r.descricao(t), "jogo": " x ".join(t.get("times") or []), "tipster": t.get("tipster"),
            "esporte": t.get("esporte"), "inicio": (t.get("vinculo") or {}).get("inicio") or t.get("inicio"),
            "casa": t.get("casa"), "odd": t.get("odd"),
            "valor": round(t["unidades"] * b["unidade"], 2) if t.get("unidades") else None,
            "status": t.get("status") if t.get("status") in FRACAO else "pendente"}
    mudou = [k for k, v in novo.items() if k not in b["mao"] and b.get(k) != v]
    b.update({k: novo[k] for k in mudou})
    return mudou


# ---------------------------------------------------------------- recibo
def _texto(b):
    e = html.escape
    linhas = ["🗑 <b>Excluída</b>" if b.get("excluida") else f"<b>{NOME_STATUS[b['status']]}</b>", f"📌 <b>{e(b['descricao'])}</b>"]
    if b.get("jogo"):
        linhas.append(f"🆚 {e(b['jogo'])}")
    if b.get("inicio"):
        try:
            i = datetime.fromisoformat(b["inicio"])
            linhas.append(f"🗓 {(i.astimezone(BRT) if i.tzinfo else i):%d/%m %H:%M}")
        except ValueError:
            pass
    linhas.append(f"🏠 {e(b['casa'])}" if b.get("casa") else "🏠 ⚠️ falta a casa")
    linhas.append(f"🏷 Odd {b['odd']:g}" if b.get("odd") else "🏷 ⚠️ falta a odd")
    linhas.append(f"💵 {_rs(b['valor'])}" if b.get("valor") else "💵 ⚠️ falta o valor")
    linhas.append(f"🗣 {e(b.get('tipster') or '')}")
    lucro = _lucro(b)
    if lucro is not None and not b.get("excluida"):
        linhas.append(f"📊 <b>{'+' if lucro > 0 else '-' if lucro < 0 else ''}{_rs(abs(lucro))}</b>")
    return "\n".join(linhas)


def _botoes(i, b, parte=None, t=None):
    def bt(txt, *acao):
        return {"text": txt, "callback_data": ":".join(map(str, acao))}
    if b.get("excluida"):
        return [[bt("↩️ Desfazer exclusão", "volta", i)]]
    if parte == "casa":
        lista = []
        for a in (t or {}).get("alternativas") or []:
            if a.get("casa") and a["casa"] not in lista:
                lista.append(a["casa"])
        lista += [c for c in CASAS if c not in lista]
        bs = [bt(c, "c", i, c[:30]) for c in lista[:12]]
        return [bs[k:k + 3] for k in range(0, len(bs), 3)] + [[bt("✏️ Outra", "dig", i, "casa"), bt("⬅️ Voltar", "menu", i)]]
    if parte == "status":
        bs = [bt(NOME_STATUS[s], "s", i, s) for s in ("green", "red", "meio_green", "meio_red", "devolvida", "pendente")]
        return [bs[0:2], bs[2:4], bs[4:6], [bt("🔄 Seguir a Cúpula", "s", i, "auto"), bt("⬅️ Voltar", "menu", i)]]
    return [[bt("✏️ Odd", "dig", i, "odd"), bt("💰 Valor", "dig", i, "valor"), bt("🏠 Casa", "casa", i)],
            [bt("📊 Resultado", "res", i), bt("🗑 Excluir", "del", i)]]


def _mandar(u, texto, botoes=None):
    dados = {"chat_id": int(u), "text": texto, "parse_mode": "HTML", "disable_notification": True,
             "link_preview_options": {"is_disabled": True}}
    if botoes:
        dados["reply_markup"] = {"inline_keyboard": botoes}
    return _api("sendMessage", **dados)


def _recibo(d, i, parte=None):
    """Manda o recibo ou atualiza o que já foi mandado."""
    b = d["apostas"][i]
    t = r._ler()["tips"].get(b["tip"]) if parte == "casa" else None
    teclado = _botoes(i, b, parte, t)
    try:
        if b.get("msg"):
            _api("editMessageText", chat_id=int(b["usuario"]), message_id=b["msg"], text=_texto(b), parse_mode="HTML",
                 reply_markup={"inline_keyboard": teclado})
        else:
            b["msg"] = _mandar(b["usuario"], _texto(b), teclado)["message_id"]
    except Exception as ex:
        if "not modified" not in str(ex):
            log.error(f"Track: recibo {i} falhou ({ex})")


# ---------------------------------------------------------------- 👍
def _criar(d, u, chave, t):
    """Uma aposta por pessoa e tip. Devolve o id, ou None se ela já tem."""
    for b in d["apostas"].values():
        if b["usuario"] == u and b["tip"] == chave and not b.get("excluida"):
            return None
    d["seq"] += 1
    i = str(d["seq"])
    b = d["apostas"][i] = {"usuario": u, "tip": chave, "criada": _agora(), "mao": [], "status": "pendente",
                           "unidade": d["usuarios"][u]["unidade"]}
    _da_tip(b, t)
    return i


def _msg(t):
    """Nº da mensagem da tip ("20118#1" = uma das várias apostas da mensagem 20118)."""
    return str((t or {}).get("msg_id")).split("#")[0]


def _tentar(d, u, msg_id, tips):
    """👍 de alguém numa mensagem: planilha as tips dela. False = ainda não tem tip (fica esperando)."""
    us = d["usuarios"].get(u)
    if not us or not us.get("unidade"):
        return False
    achei = [(k, t) for k, t in tips.items() if _msg(t) == str(msg_id) and t.get("status") != "descartada"]
    for k, t in achei:
        if t.get("status") in FRACAO:  # já terminou: pode ser só um "curti"
            _mandar(u, f"Essa tip já terminou, então não planilhei:\n📌 <b>{html.escape(r.descricao(t))}</b>",
                    [[{"text": "📥 Planilhar mesmo assim", "callback_data": f"velha:{k}"}]])
            continue
        i = _criar(d, u, k, t)
        b = d["apostas"].get(i) if i else None
        if b and (us.get("recibo", True) or not (b.get("casa") and b.get("odd") and b.get("valor"))):
            _recibo(d, i, None if b.get("casa") else "casa")
    return bool(achei)


def _reacao(x):
    if x["chat"]["id"] != cupula.GRUPO or not x.get("user"):
        return
    u = str(x["user"]["id"])
    if int(u) not in LIBERADOS:
        return

    def tem(lista):
        return any(e.get("emoji") == "👍" for e in lista)
    antes, agora = tem(x["old_reaction"]), tem(x["new_reaction"])
    msg = x["message_id"]
    with _trava:
        d = _ler()
        if agora and not antes:
            if not _tentar(d, u, msg, r._ler()["tips"]):
                d["espera"][f"{u}:{msg}"] = time.time()
        elif antes and not agora:
            if any(e.get("emoji") == "👾" for e in x["new_reaction"]):
                return  # o 👾 do bot (sai pela conta do dono) troca a reação: não é a pessoa tirando o 👍
            d["espera"].pop(f"{u}:{msg}", None)
            tips = r._ler()["tips"]
            for i, b in d["apostas"].items():
                if b["usuario"] == u and not b.get("excluida") and b["status"] == "pendente" and \
                        _msg(tips.get(b["tip"])) == str(msg):
                    b["excluida"] = _agora()
                    if b.get("msg"):
                        _recibo(d, i)
        else:
            return
        _gravar(d)


# ---------------------------------------------------------------- privado
def _resumo(d, u):
    meus = [b for b in d["apostas"].values() if b["usuario"] == u and not b.get("excluida")]
    fim = [b for b in meus if _lucro(b) is not None]
    lucro, apostado = sum(_lucro(b) for b in fim), sum(b["valor"] for b in fim)
    pend = [b for b in meus if b["status"] == "pendente"]
    txt = (f"📊 <b>Sua planilha</b>\nDecididas: {len(fim)} · apostado {_rs(apostado)}\n"
           f"Lucro: <b>{'-' if lucro < 0 else '+' if lucro > 0 else ''}{_rs(abs(lucro))}</b>")
    if apostado:
        txt += f" · ROI {lucro / apostado * 100:+.1f}%".replace(".", ",")
    txt += f"\nPendentes: {len(pend)} · {_rs(sum(b.get('valor') or 0 for b in pend))}"
    falta = [b for b in meus if not (b.get("valor") and b.get("odd"))]
    return txt + (f"\n⚠️ {len(falta)} sem odd ou valor (fora da conta)" if falta else "")


AJUDA = ("Dê 👍 numa tip da Cúpula e ela entra na sua planilha. Tirou o 👍, sai.\n\n"
         "/resumo – seu lucro\n/pendentes – apostas em aberto\n/unidade 50 – valor da sua unidade\n"
         "/painel – sua planilha completa\n/novolink – troca o endereço do seu painel\n"
         "/recibo – liga/desliga o recibo de cada aposta")


def _usuario(d, pessoa):
    return d["usuarios"].setdefault(str(pessoa["id"]), {"nome": pessoa.get("first_name"), "unidade": None, "recibo": True,
                                                        "desde": _agora()})


def _texto_recebido(m):
    u, txt = str(m["from"]["id"]), (m.get("text") or "").strip()
    if int(u) not in LIBERADOS:
        _mandar(u, "O Cúpula Track ainda está em teste. Em breve abre para todos.")
        return
    cmd, _, resto = txt.partition(" ")
    with _trava:
        d = _ler()
        us = _usuario(d, m["from"])
        if cmd.startswith("/"):
            _digitando.pop(u, None)
        if cmd == "/resumo":
            _mandar(u, _resumo(d, u))
        elif cmd == "/pendentes":
            p = [b for b in d["apostas"].values() if b["usuario"] == u and not b.get("excluida") and b["status"] == "pendente"]
            linhas = [f"• {html.escape(b['descricao'][:90])} @{b.get('odd') or '?'} · "
                      f"{_rs(b['valor']) if b.get('valor') else 'sem valor'}" for b in p[-30:]]
            _mandar(u, f"⏳ <b>{len(p)} pendentes</b>\n" + "\n".join(linhas))
        elif cmd in ("/painel", "/novolink"):
            if cmd == "/novolink" and us.get("segredo"):
                shutil.rmtree(SITE / us.pop("segredo"), ignore_errors=True)
            us.setdefault("segredo", secrets.token_hex(16))
            _gravar(d)
            _mandar(u, "📈 <b>Seu painel</b> (só você tem esse endereço; não repasse)",
                    [[{"text": "Abrir painel", "web_app": {"url": f"{URL}{us['segredo']}/"}}]])
        elif cmd == "/recibo":
            us["recibo"] = not us.get("recibo", True)
            _mandar(u, "🔔 Recibos ligados." if us["recibo"] else "🔕 Recibos desligados (só aviso se faltar casa, odd ou valor).")
        elif cmd == "/unidade" and _num(resto):
            _unidade(d, u, _num(resto))
        elif cmd.startswith("/") or u not in _digitando:
            if us["unidade"] and cmd != "/unidade":
                _mandar(u, f"🏛 <b>Cúpula Track</b>\n{AJUDA}\n\nSua unidade: {_rs(us['unidade'])}")
            else:
                _digitando[u] = (None, "unidade")
                _mandar(u, "🏛 <b>Cúpula Track</b>\n\nQuanto vale <b>1 unidade</b> (1%) para você? Toque ou digite o valor:",
                        [[{"text": f"R${v}", "callback_data": f"u:{v}"} for v in (10, 25, 50, 100)]])
        else:
            i, campo = _digitando[u]
            v = txt[:30] if campo == "casa" else _num(txt)
            if not v or (campo == "odd" and v <= 1):
                _mandar(u, "Não entendi. Mande só o número, ex.: " + ("2,10" if campo == "odd" else "85,00"))
                return
            _digitando.pop(u, None)
            if campo == "unidade":
                _unidade(d, u, v)
            else:
                _mudar(d, i, campo, v)
                _mandar(u, "✅ Mudado.")
        _gravar(d)


def _unidade(d, u, v):
    d["usuarios"][u]["unidade"] = v  # vale das próximas em diante: as já planilhadas ficam com o valor que têm
    _digitando.pop(u, None)
    _mandar(u, f"✅ Sua unidade: <b>{_rs(v)}</b>\n\n{AJUDA}")


def _mudar(d, i, campo, v):
    b = d["apostas"][i]
    b[campo] = v
    if campo not in b["mao"]:
        b["mao"].append(campo)
    _recibo(d, i, None if b.get("casa") else "casa")


def _clique(c):
    u, partes = str(c["from"]["id"]), c["data"].split(":")
    aviso = None
    try:
        if int(u) not in LIBERADOS:
            return
        with _trava:
            d = _ler()
            acao = partes[0]
            if acao == "u":
                _usuario(d, c["from"])
                _unidade(d, u, float(partes[1]))
            elif acao == "velha":
                chave = ":".join(partes[1:])
                t = r._ler()["tips"].get(chave)
                i = _criar(d, u, chave, t) if t and (d["usuarios"].get(u) or {}).get("unidade") else None
                if i:
                    d["apostas"][i]["msg"] = c["message"]["message_id"]
                    _recibo(d, i)
                else:
                    aviso = "Já está na sua planilha."
            else:
                i = partes[1]
                b = d["apostas"].get(i)
                if not b or b["usuario"] != u:
                    return
                b["msg"] = c["message"]["message_id"]
                if acao == "dig":
                    _digitando[u] = (i, partes[2])
                    _mandar(u, "✏️ " + {"odd": "Digite a odd (ex.: 2,10)", "valor": "Digite o valor (ex.: 85,00)",
                                        "casa": "Digite o nome da casa"}[partes[2]])
                elif acao == "c":
                    casa = ":".join(partes[2:])
                    t = r._ler()["tips"].get(b["tip"]) or {}
                    alt = next((a for a in t.get("alternativas") or [] if a.get("casa") == casa), None)
                    if alt:  # a tip dava odd/unidade para essa casa
                        for campo, v in (("odd", alt.get("odd")), ("valor", round((alt.get("unidades") or 0) * b["unidade"], 2))):
                            if v and campo not in b["mao"]:
                                b[campo] = v
                                b["mao"].append(campo)
                    _mudar(d, i, "casa", casa)
                elif acao == "s":
                    if partes[2] == "auto":
                        b["mao"] = [m for m in b["mao"] if m != "status"]
                        st = (r._ler()["tips"].get(b["tip"]) or {}).get("status")
                        b["status"] = st if st in FRACAO else "pendente"
                        _recibo(d, i)
                    elif partes[2] in NOME_STATUS:
                        _mudar(d, i, "status", partes[2])
                elif acao in ("casa", "res", "menu"):
                    _recibo(d, i, {"casa": "casa", "res": "status"}.get(acao))
                elif acao == "del":
                    b["excluida"] = _agora()
                    _recibo(d, i)
                elif acao == "volta":
                    b.pop("excluida", None)
                    _recibo(d, i)
            _gravar(d)
    finally:
        try:
            _api("answerCallbackQuery", callback_query_id=c["id"], **({"text": aviso} if aviso else {}))
        except Exception:
            pass


# ---------------------------------------------------------------- acompanhar as tips
def _sincronizar():
    with _trava:
        d, tips, mexeu = _ler(), r._ler()["tips"], False
        for k, quando in list(d["espera"].items()):
            u, msg = k.split(":")
            if time.time() - quando > ESPERA_TIP or _tentar(d, u, int(msg), tips):
                d["espera"].pop(k)
                mexeu = True
        for i, b in d["apostas"].items():
            t = tips.get(b["tip"])
            # tip descartada (ou apagada): a aposta da pessoa continua, ela marca o resultado
            if b.get("excluida") or not t or t.get("status") == "descartada":
                continue
            if _da_tip(b, t):
                mexeu = True
                if b.get("msg"):
                    _recibo(d, i)
        if mexeu:
            _gravar(d)


def _laco_tips():
    while True:
        try:
            _sincronizar()
        except Exception as ex:
            log.error(f"Track: conferência falhou ({type(ex).__name__}: {ex})")
        time.sleep(10)


def vigiar():
    if not CHAVE.exists():
        log.error("Track: falta track_token.txt")
        return
    try:
        _api("setMyCommands", commands=[{"command": c, "description": t} for c, t in (
            ("painel", "Sua planilha completa"), ("resumo", "Seu lucro"), ("pendentes", "Apostas em aberto"),
            ("unidade", "Valor da sua unidade"), ("recibo", "Liga/desliga os recibos"), ("novolink", "Trocar o link do painel"))])
    except Exception as ex:
        log.error(f"Track: {ex}")
    threading.Thread(target=_laco_tips, daemon=True).start()
    offset = None
    while True:
        try:
            lote = _api("getUpdates", offset=offset, timeout=25,
                        allowed_updates=["message", "callback_query", "message_reaction"])
        except Exception as ex:
            log.error(f"Track: {ex}")
            time.sleep(5)
            continue
        for x in lote:
            offset = x["update_id"] + 1
            try:
                if x.get("message_reaction"):
                    _reacao(x["message_reaction"])
                elif x.get("callback_query"):
                    _clique(x["callback_query"])
                elif (x.get("message") or {}).get("chat", {}).get("type") == "private":
                    _texto_recebido(x["message"])
            except Exception as ex:
                log.error(f"Track: update falhou ({type(ex).__name__}: {ex})")
