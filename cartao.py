"""Cartão único por tip no grupo (09/12/2026, melhoria 5: "muita mensagem no grupo").

Antes cada aviso respondia a tip numa mensagem própria ("📈 Odd maior na Ivibet", "🔎 Mesma aposta em outras casas").
Agora o 1º aviso responde a tip e os seguintes EDITAM essa mesma resposta, acrescentando a sua parte; a vigia da Ivibet
edita só a parte dela. O 👍 no cartão (track._curtir_outras) planilha na casa de maior odd e o recibo traz um botão por casa.
"""
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQ = Path(__file__).resolve().parent / "cartoes.json"
ORDEM = ("ivibet", "outras")
_trava = threading.Lock()


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(d):
    lim = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    d = {k: v for k, v in d.items() if v.get("quando", "") >= lim}
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQ)


def _montar(secoes):
    return "\n\n".join(secoes[s] for s in ORDEM if secoes.get(s))


# 14/12 (dono: "nos grupos do Lucsx são muitas bets por dia, as vezes eu não vejo que chegou"): cada aviso novo de odd
# (Ivibet / outras casas) também vai, pelo bot da Cúpula, para o grupo "🔔 Avisos de odd" do dono, que tem som próprio.
# O cartão no grupo continua igual e o 👍 continua sendo dado lá (o link abre o cartão).
AVISOS = -1005679784116


ESPORTE = {"soccer": ("⚽", "Futebol"), "basketball": ("🏀", "Basquete"), "hockey": ("🏒", "Hóquei"),
           "football": ("🏈", "Futebol americano"), "tennis": ("🎾", "Tênis"), "volleyball": ("🏐", "Vôlei"),
           "mma": ("🥊", "MMA"), "handball": ("🤾", "Handebol"), "esports": ("🎮", "eSports"), "baseball": ("⚾", "Beisebol"),
           "cricket": ("🏏", "Críquete")}


def _padrao(chave, texto):
    """14/12 (dono: "não sei qual é o jogo, não sei direito o mercado"): bloco fixo no padrão dos avisos de superodd —
    casa, jogo, esporte, mercado, odd, stake, data, liga. Casa/odd/stake = os da tip original."""
    import html
    import re
    import resultados as R
    from datetime import datetime, timezone, timedelta
    t = R._ler()["tips"].get(chave) or {}
    m = re.search(r"(?:<a [^>]*>([^<]+)</a>|(Ivibet))\s*<b>@(\d+(?:\.\d+)?)</b>", texto)
    # 14/12 (dono: "a original era na froggybet, voce mandou a original como se fosse a campeon"): o bloco é a TIP
    # original (casa, odd e stake dela); as outras casas ficam no aviso embaixo. Sem casa na tip: a 1ª do aviso
    if t.get("casa") and t.get("odd"):
        casa, odd, m = t["casa"], float(t["odd"]), None
    else:
        casa, odd = ((m.group(1) or m.group(2)), float(m.group(3))) if m else (t.get("casa"), t.get("odd"))
    e = html.escape
    ln = [f"🏠 <b>{e(str(casa or '?'))}</b>"]
    if t.get("times"):
        ln.append(f"🆚 <b>{e(' x '.join(t['times']))}</b>")
    emo, nome = ESPORTE.get(t.get("esporte"), ("🎯", t.get("esporte") or ""))
    if nome:
        ln.append(f"{emo} {e(nome)}")
    if t:
        ln.append(f"📌 <b>{e(R.descricao(t))}</b>")
    if odd:
        ln.append(f"🏷️ <b>{odd:g}</b>" + (f"  (tip @{t['odd']:g})" if t.get("odd") and abs(t["odd"] - odd) > 1e-9 else ""))
    st = None if not m else re.search(r"(?:Apostar|→)\s*<b>(\d+(?:,\d+)?u)</b>", texto)  # stake do aviso (sem casa na tip)
    if st or t.get("unidades"):
        u_txt = st.group(1) if st else format(t['unidades'], 'g') + 'u'
        try:  # 16/12 (dono): o valor em reais da unidade dele junto, como no aviso do Peixe ("0,67u (R$ 33,50)")
            import cupula
            rs = f" (R$ {float(u_txt[:-1].replace(',', '.')) * cupula.UNIDADE_BRL:.2f})".replace(".", ",")
        except Exception:
            rs = ""
        ln.append(f"💰 <b>{u_txt}</b>{rs}")
    ini = (t.get("vinculo") or {}).get("inicio") or t.get("inicio")
    try:
        d = datetime.fromisoformat(str(ini).replace("Z", "+00:00"))
        d = (d if d.tzinfo else d.replace(tzinfo=timezone(timedelta(hours=-3)))).astimezone(timezone(timedelta(hours=-3)))
        ln.append(f"📅 {d:%d/%m/%Y %Hh%M}")
    except (TypeError, ValueError):
        pass
    if t.get("liga") and not str(t["liga"]).isdigit():
        ln.append(f"🏆 {e(str(t['liga']))}")
    return "\n".join(ln) + "\n"


COPIAS = Path(__file__).resolve().parent / "avisos_copias.json"  # nº da cópia no grupo de avisos -> nº do cartão no grupo
_TRAVA_COPIAS = threading.Lock()


def _guardar_copia(copia, msg, chave="", secao=""):
    """14/12 (dono): o 👍 na cópia do grupo de avisos vale como 👍 no cartão do grupo (track._reacao traduz).
    Guarda também "s:chave|secao" -> cópia, para a vigia editar a odd na cópia junto com o cartão."""
    if not copia:
        return
    with _TRAVA_COPIAS:
        try:
            d = json.loads(COPIAS.read_text(encoding="utf-8"))
        except Exception:
            d = {}
        d[str(copia)] = msg
        if chave and secao:
            d[f"s:{chave}|{secao}"] = copia
        if len(d) > 3000:  # só as recentes
            d = dict(list(d.items())[-2000:])
        tmp = COPIAS.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        tmp.replace(COPIAS)


def original_da_copia(copia):
    try:
        return json.loads(COPIAS.read_text(encoding="utf-8")).get(str(copia))
    except Exception:
        return None


def _texto_copia(msg, texto, chave):
    import cupula
    import html
    link = f"https://t.me/c/{str(cupula.GRUPO)[4:]}/{msg}"
    # 14/12 (dono): "deixe CLARO E GRANDE qual grupo mandou a aposta" + "abrir no grupo" como BOTÃO
    grupo = str(chave).rsplit(":", 1)[0].strip() or "Cúpula"
    topo = f"📣 <b>{html.escape(grupo.upper())}</b>\n━━━━━━━━━━━━\n" + _padrao(chave, texto)
    return dict(chat_id=AVISOS, parse_mode="HTML", link_preview_options={"is_disabled": True},
                text=topo + "━━━━━━━━━━━━\n" + texto,
                reply_markup={"inline_keyboard": [[{"text": f"👉 Abrir no grupo · {grupo}", "url": link}]]})


def _editar_copia(msg, texto, chave, secao):
    """14/12 (dono: "atualiza a odd no grupo de aviso também"): a vigia mudou a odd -> edita a cópia também."""
    try:
        copia = json.loads(COPIAS.read_text(encoding="utf-8")).get(f"s:{chave}|{secao}")
    except Exception:
        copia = None
    if not copia:
        return
    try:
        import cupula
        cupula._api("editMessageText", message_id=copia, **_texto_copia(msg, texto, chave))
    except Exception as ex:
        if "not modified" not in str(ex):
            try:
                import cupula
                cupula.log.error(f"Cartão: editar a cópia {copia} no Avisos de odd falhou ({type(ex).__name__})")
            except Exception:
                pass


def _copiar(msg, texto, chave="", secao=""):
    def ir():
        try:
            import cupula
            m = cupula._api("sendMessage", **_texto_copia(msg, texto, chave))
            _guardar_copia(m.get("message_id"), msg, chave, secao)
        except Exception as ex:
            try:
                import cupula
                cupula.log.error(f"Cartão: cópia para Avisos de odd falhou ({type(ex).__name__}: {ex})")
            except Exception:
                pass
    threading.Thread(target=ir, daemon=True).start()


def publicar(chave, msg_tip, secao, texto):
    """Põe a parte 'secao' no cartão da tip 'chave' (responde a tip se ainda não tem cartão). Devolve o nº do cartão."""
    import cupula
    with _trava:  # a trava fica durante o envio: os dois avisos saem juntos e o 2º tem de achar o cartão do 1º
        d = _ler()
        c = d.get(chave)
        if c and c.get("msg"):
            novo = secao not in (c.get("secoes") or {})
            secoes = dict(c["secoes"], **{secao: texto})
            if not cupula.editar_no_grupo(c["msg"], _montar(secoes)):
                return None
            c["secoes"] = secoes
            _gravar(d)
            if novo:
                _copiar(c["msg"], texto, chave, secao)
            else:  # 14/12: a mesma parte mudou (odds das outras casas) -> a cópia acompanha
                threading.Thread(target=_editar_copia, args=(c["msg"], texto, chave, secao), daemon=True).start()
            return c["msg"]
        msg = cupula.responder_no_grupo(msg_tip, texto)
        if msg:
            d[chave] = {"msg": msg, "secoes": {secao: texto},
                        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            _gravar(d)
            _copiar(msg, texto, chave, secao)
        return msg


def editar(chave, secao, texto):
    """A vigia mudou uma parte (odd caiu): edita o cartão. True = editou."""
    import cupula
    with _trava:
        d = _ler()
        c = d.get(chave)
        if not c or not c.get("msg"):
            return False
        secoes = dict(c["secoes"], **{secao: texto})
        if not cupula.editar_no_grupo(c["msg"], _montar(secoes)):
            return False
        c["secoes"] = secoes
        _gravar(d)
    threading.Thread(target=_editar_copia, args=(c["msg"], texto, chave, secao), daemon=True).start()
    return True
