"""23/12/2026 (dono: "quero todos os avisos de automações num lugar só... hoje alguns chegam no AUTOMAÇÕES, outros no
MENSAGENS SALVAS, tá uma bagunça"): o robô de apostas (/opt/robo: superodds, EV+, NBA, Cocobet, BotaFicha) não tem o
token do AUTOMAÇÃO. Ele deixa cada aviso em fila_robo/*.json e este laço manda pelo privado do AUTOMAÇÃO.
Os comandos do robô (/super, /ev, /coco...) escritos no AUTOMAÇÃO vão para /opt/robo/comandos_fila/ (o robô executa).
"""
import html
import json
import threading
import time
from pathlib import Path

import cupula
import privado

FILA = cupula.PASTA / "fila_robo"
CMD = Path("/opt/robo/comandos_fila")
ROBO_CMDS = ("/super", "/ev", "/nba", "/live", "/coco", "/bota", "/luck", "/kalshi", "/chasing", "/saldos", "/status", "/parar", "/iniciar", "/ultimas",
             "/diagnostico", "/refazer", "/1win", "/bulls", "/copa",
             "/p1win", "/j7")   # 26/12: + 1win e Bullsw (o dono mandou /1win real aqui); 29/12: /p1win (1win do Padovan/Lemos), /j7 (Jogada7)
_th = {"t": None}


def comando(txt):
    """Comando do robô escrito no AUTOMAÇÃO -> fila do robô. True = era do robô."""
    t = (txt or "").strip()
    if t.lower().split(" ")[0] == "/dd":   # 24/12: duplo/triplo-duplo da Kalshi (serviço cupula-dd, não é o robô)
        dd = Path("/opt/cupula/modelo_nba/dd/comandos")
        dd.mkdir(exist_ok=True)
        tmp = dd / f"{time.time():.6f}.tmp"
        tmp.write_text(t, encoding="utf-8")
        tmp.replace(tmp.with_suffix(".txt"))
        return True
    if not t.lower().startswith(ROBO_CMDS):
        return False
    CMD.mkdir(exist_ok=True)
    tmp = CMD / f"{time.time():.6f}.tmp"
    tmp.write_text(t, encoding="utf-8")
    tmp.replace(tmp.with_suffix(".txt"))
    return True


def resposta(alvo_txt, txt):
    """23/12 (dono: responder o aviso de saldo com "coloquei saldo / agora tem saldo / botei saldo" e o robô tentar de
    novo): resposta com "saldo" a um aviso da Cocobet/BotaFicha que falhou por saldo -> o robô refaz aquela tip.
    True = tratei."""
    import re
    if not re.search(r"saldo|deposit|\bpega|tenta|de novo|refaz|aposta", txt or "", re.I):
        return False
    # 23/12 (dono respondeu "tenta pegar de novo" num aviso da Betako): aviso EV+ (não peguei) -> o robô procura a linha
    # na lista do AutoTracker pelo link + o 📌 e tenta de novo (odd e justa conferidas de novo)
    if re.search(r"EV\+ \(não peguei\)", alvo_txt or "") and not re.search(r"✅", alvo_txt or ""):
        m = re.search(r"https?://\S+", alvo_txt or "")
        pin = re.search(r"📌\s*([^\n]+)", alvo_txt or "")
        if m:
            comando(f"/refazer_ev {m.group(0)} || {pin.group(1) if pin else ''}")
            privado.enviar("🔁 Beleza, vou tentar essa de novo (se a linha ainda estiver no AutoTracker; odd e justa conferidas de novo).",
                           silencioso=True)
            return True
    # 23/12 (dono respondeu "pega" no aviso do modelo NBA do Kalkbrenner): aviso NBA sem ✅ -> o robô acha o aviso pelo
    # jogador + linha + casa e tenta de novo (odd, justa e tetos conferidos de novo)
    if re.search(r"NBA", alvo_txt or "") and re.search(r"\bpega|tenta|de novo|refaz", txt or "", re.I) and not re.search(r"✅", alvo_txt or ""):
        comando("/refazer_nba " + " ".join((alvo_txt or "").split())[:700])
        privado.enviar("🔁 Beleza, vou tentar essa de novo (odd, justa e tetos conferidos de novo).", silencioso=True)
        return True
    # aviso da Cocobet/BotaFicha que NÃO apostou (saldo, odd, seleção...) -> o dono manda tentar de novo
    # 23/12: "não confirmou ... (contei como feita)" tem ✅ mas pode não ter entrado (a casa recusou) -> o "pega" também vale
    if not re.search(r"(coco\s*bet|bota\s*ficha)", alvo_txt or "", re.I) or not re.search(r"❌|erro na tip|não achei o link|não confirmou", alvo_txt or "") \
            or (re.search(r"✅", alvo_txt or "") and "não confirmou" not in (alvo_txt or "")):
        return False
    m = re.search(r"t\.me/c/(\d+)/(\d+)", alvo_txt or "")
    if not m:
        return False
    comando(f"/refazer -100{m.group(1)}:{m.group(2)}")
    privado.enviar("🔁 Beleza, vou tentar essa aposta de novo com o saldo novo (a odd e a justa são conferidas de novo).",
                   silencioso=True)
    return True


def _uma_volta():
    for f in sorted(FILA.glob("*.json")):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            if time.time() - f.stat().st_mtime > 60:
                f.unlink(missing_ok=True)
            continue
        texto = str(p.get("texto") or "")
        if not p.get("html"):
            texto = html.escape(texto)
        try:
            try:
                privado.enviar(texto[:4000], silencioso=bool(p.get("silencioso")))
            except Exception as ex1:
                # 23/12: HTML que o Telegram recusa ("can't parse entities") travava a fila inteira -> vai como texto simples
                if "parse entities" not in str(ex1):
                    raise
                import re
                simples = html.unescape(re.sub(r"<[^>]*>?", "", texto))
                privado.enviar(html.escape(simples)[:4000], silencioso=bool(p.get("silencioso")))
            f.unlink(missing_ok=True)
        except Exception as ex:
            cupula.log.error(f"Avisos do robô: não mandei ({type(ex).__name__}: {ex})")
            if time.time() - float(p.get("t") or 0) > 900:   # 15 min tentando: desiste (não trava a fila)
                f.unlink(missing_ok=True)
            time.sleep(3)
            return


def _fechamento_diario():
    """23/12: às 10h, o fechamento de ontem (com os CLVs) no AUTOMAÇÃO, uma vez por dia."""
    from datetime import datetime
    agora = datetime.now()
    if agora.hour < 10:
        return
    marca = FILA.parent / "fechamento_enviado.txt"
    hoje = agora.strftime("%Y-%m-%d")
    try:
        if marca.read_text(encoding="utf-8").strip() == hoje:
            return
    except Exception:
        pass
    marca.write_text(hoje, encoding="utf-8")
    import fechamento
    privado.enviar(fechamento.ontem())


def iniciar():
    if _th["t"] and _th["t"].is_alive():
        return
    FILA.mkdir(exist_ok=True)

    def laco():
        while True:
            try:
                _uma_volta()
            except Exception as ex:
                cupula.log.error(f"Avisos do robô: {type(ex).__name__}: {ex}")
            try:
                _fechamento_diario()
            except Exception as ex:
                cupula.log.error(f"Fechamento: {type(ex).__name__}: {ex}")
            time.sleep(1)
    _th["t"] = threading.Thread(target=laco, daemon=True, name="avisos_robo")
    _th["t"].start()
    threading.Thread(target=vigiar_toques, daemon=True, name="menu_toques").start()   # 29/12: menu de botões


# ---------------------------------------------------------------- painel (23/12)
# Dono (mostrando o painel de botões de outro bot): "queria um painelzinho assim onde eu podia ativar e desativar as
# funções que temos hoje". Botões fixos embaixo do campo de texto do AUTOMAÇÃO: o toque vira uma mensagem SUA, que o
# servidor já lê (funciona 24h, sem o PC). 🟢 = apostando de verdade · ⚪ = desligado (o robô só avisa, não aposta).
ROBO = Path("/opt/robo")
ON, OFF = "🟢", "⚪"
FUNCOES = [   # (rótulo, tipo, chave)
    ("🚀 Superodds", "robo", "super"), ("⚽ Superodds só futebol", "arquivo", "super_so_futebol.txt"),
    ("🎯 EV+ Ivibet/Betou", "robo", "ev"), ("🏀 Modelo NBA", "robo", "nba"),
    ("📺 NBA ao vivo", "robo", "live"), ("🥥 Cocobet", "robo", "coco"),
    ("🦅 BotaFicha", "robo", "bota"), ("🟦 Golazo · tips da Cúpula", "golazo", "apostas"),
    ("🟦 Golazo · AutoTracker", "golazo", "autotracker"),
]
EXTRAS = ["💰 Saldos", "📊 Fechamento", "🔄 Atualizar painel"]


def _ligada(tipo, chave):
    try:
        if tipo == "robo":
            return (ROBO / f"{chave}_modo.txt").read_text(encoding="utf-8").strip() == "real"
        if tipo == "arquivo":
            return (ROBO / chave).exists()
        if chave == "apostas":
            import aposta_auto
            return aposta_auto.modo() == "real"
        import aposta_auto_at
        return aposta_auto_at.modo() == "real"
    except Exception:
        return False


def _teclado():
    bts = [f"{r} {ON if _ligada(t, k) else OFF}" for r, t, k in FUNCOES]
    linhas = [bts[i:i + 2] for i in range(0, len(bts), 2)]
    return linhas + [EXTRAS]


def painel(aviso=""):
    linhas = [f"{ON if _ligada(t, k) else OFF} {r}" for r, t, k in FUNCOES]
    privado.enviar((aviso + "\n\n" if aviso else "") + "⚙️ <b>Painel das automações</b>\n" + "\n".join(linhas)
                   + f"\n\n{ON} apostando de verdade · {OFF} desligado (só avisa)\nToque num botão para ligar/desligar.",
                   teclado=_teclado(), silencioso=True)


def botao(txt):
    """Toque no painel (ou "painel"). True = era do painel."""
    t = (txt or "").strip()
    base = t.removesuffix(ON).removesuffix(OFF).strip()
    if base.lower() in ("/automacoes", "automacoes", "automações", "🔄 atualizar painel", "menu", "/menu"):   # 23/12: "/painel" é o das bancas (bot_telegram)
        menu()   # 29/12 (dono): menu com botões na mensagem
        return True
    if base.lower() in ("/saldos", "saldos"):
        base = "💰 Saldos"
    if base.lower() in ("/fechamento", "fechamento"):
        base = "📊 Fechamento"
    if base == "💰 Saldos":
        comando("/saldos")
        privado.enviar("💰 Lendo os saldos de todas as casas... (chega em ~1 min)", silencioso=True)
        return True
    if base == "📊 Fechamento":
        import fechamento
        privado.enviar(fechamento.relatorio())
        return True
    for r, tipo, chave in FUNCOES:
        if base != r:
            continue
        ligar = not _ligada(tipo, chave)
        if tipo == "robo":
            comando(f"/{chave} {'real' if ligar else 'teste'}")
            time.sleep(4)   # o robô lê a fila a cada 1 s e grava o modo
        elif tipo == "arquivo":
            if ligar:
                (ROBO / chave).write_text("ligado pelo painel do AUTOMAÇÃO\n", encoding="utf-8")
            else:
                (ROBO / chave).unlink(missing_ok=True)
        else:
            import aposta_auto
            aposta_auto.comando(f"{chave} {'on' if ligar else 'off'}")
        cupula.log.info(f"Painel: {r} -> {'ligado' if ligar else 'desligado'}")
        painel(f"{ON if ligar else OFF} <b>{r}</b> {'LIGADO' if ligar else 'DESLIGADO'}")
        return True
    return False


# ---------------------------------------------------------------- menu de botões na mensagem (29/12)
# Dono (print de outro bot, botões dentro da mensagem): "eu quero ESSE TIPO DE MENU, e não o que usamos hoje em dia".
# /menu (ou "menu", "painel") manda UMA mensagem com um botão por função; o toque liga/desliga e a mensagem se atualiza.
# Os toques (callback) chegam pelo getUpdates do AUTOMAÇÃO (ninguém mais lia: os botões pv: antigos também voltam a valer).
MENU = [   # (rótulo, comando do robô, arquivo de modo em /opt/robo, valor "ligado", valor "desligado")
    ("🥥 CocoBet", "coco", "coco_modo.txt", "real", "teste"),
    ("🦅 Bota Ficha", "bota", "bota_modo.txt", "real", "teste"),
    ("🟠 1win", "1win", "onewin_modo.txt", "real", "teste"),
    ("🎯 1win Padovan/Lemos", "p1win", "tips_1win_modo.txt", "real", "teste"),
    ("🐂 Bullsw", "bulls", "bullsw_modo.txt", "real", "teste"),
    ("🏆 CopaWin", "copa", "copawin_modo.txt", "real", "teste"),
    ("🟣 BR365", "br365", "br365_modo.txt", "real", "teste"),
    ("🐵 Chasing · Ivibet", "chasing", "chasing_modo.txt", "real", "teste"),
    ("📈 EV+ AutoTracker", "ev", "ev_modo.txt", "real", "teste"),
    ("🎲 Kalshi", "kalshi", "kalshi_modo.txt", "real", "teste"),
    ("🎰 Jogada7", "j7", "jogada7_modo.txt", "real", "teste"),
    ("🍀 LuckVolt", "luck", "luck_modo.txt", "real", "teste"),
    ("🏀 Modelo NBA", "nba", "nba_modo.txt", "real", "teste"),
    ("📺 NBA ao vivo", "live", "live_modo.txt", "real", "teste"),
    ("🚀 Superodds", "super", "super_modo.txt", "real", "off"),
    ("🟦 Golazo · tips", None, "apostas", None, None),
    ("🟦 Golazo · AutoTracker", None, "autotracker", None, None),
]
MENU_FIM = [("💰 Saldos", "saldos"), ("📊 Fechamento", "fech"), ("⏸️ Parar tudo", "parar"), ("▶️ Ligar tudo", "iniciar"),
            ("🔄 Atualizar", "atu")]


def _m_ligado(i):
    r, cmd, arq, on, _ = MENU[i]
    if cmd is None:
        return _ligada("golazo", arq)
    try:
        return (ROBO / arq).read_text(encoding="utf-8").strip() == on
    except Exception:
        return False


def _m_teclado():
    bts = [{"text": f"{ON if _m_ligado(i) else OFF} {r}", "callback_data": f"mn:{i}"} for i, (r, *_) in enumerate(MENU)]
    linhas = [bts[i:i + 2] for i in range(0, len(bts), 2)]
    fim = [{"text": t, "callback_data": f"mn:{k}"} for t, k in MENU_FIM]
    return {"inline_keyboard": linhas + [fim[:2], fim[2:4], fim[4:]]}


def _m_texto(aviso=""):
    n = sum(_m_ligado(i) for i in range(len(MENU)))
    return ((aviso + "\n\n") if aviso else "") + f"⚙️ <b>Menu das automações</b> · {n} ligadas\n{ON} apostando de verdade · {OFF} só testa/avisa\n" \
        "Toque para ligar/desligar."


def _tg(metodo, **dados):
    import requests
    return requests.post(f"https://api.telegram.org/bot{privado._token()}/{metodo}", json=dados, timeout=40).json()


def menu(aviso=""):
    chat = cupula._env("TELEGRAM_CHAT_ID")
    marca = ROBO.parent / "cupula" / "menu_teclado_tirado.txt"
    if not marca.exists():   # tira o teclado antigo (botões embaixo do campo de texto), uma vez
        try:
            _tg("sendMessage", chat_id=chat, text=f"{privado.MARCA} O painel agora é o menu com botões na mensagem (/menu).",
                reply_markup={"remove_keyboard": True}, disable_notification=True)
            marca.write_text("1")
        except Exception:
            pass
    _tg("sendMessage", chat_id=chat, text=f"{privado.MARCA} " + _m_texto(aviso), parse_mode="HTML",
        reply_markup=_m_teclado(), disable_notification=True)


def _m_toque(cq):
    k = (cq.get("data") or "")[3:]
    msg = (cq.get("message") or {}).get("message_id")
    chat = (cq.get("message") or {}).get("chat", {}).get("id")
    aviso, nota = "", ""
    if k.isdigit() and int(k) < len(MENU):
        i = int(k)
        r, cmd, arq, on, off = MENU[i]
        ligar = not _m_ligado(i)
        _tg("answerCallbackQuery", callback_query_id=cq["id"], text=f"{r}: {'ligando' if ligar else 'desligando'}...")
        if cmd is None:
            import aposta_auto
            aposta_auto.comando(f"{arq} {'on' if ligar else 'off'}")
        else:
            comando(f"/{cmd} {on if ligar else off}")
            for _ in range(10):   # o robô lê a fila a cada 1 s e grava o modo
                time.sleep(1)
                if _m_ligado(i) == ligar:
                    break
        ok = _m_ligado(i) == ligar
        aviso = f"{ON if ligar else OFF} <b>{r}</b> {'LIGADO' if ligar else 'DESLIGADO'}" if ok else \
            f"⚠️ <b>{r}</b>: o robô não confirmou (ele está ligado?)"
        cupula.log.info(f"Menu: {r} -> {'ligado' if ligar else 'desligado'} ({'ok' if ok else 'sem confirmação'})")
    elif k == "saldos":
        _tg("answerCallbackQuery", callback_query_id=cq["id"], text="Lendo os saldos (~1 min)...")
        comando("/saldos")
        aviso = "💰 Lendo os saldos de todas as casas... (chega em ~1 min)"
    elif k == "fech":
        _tg("answerCallbackQuery", callback_query_id=cq["id"])
        import fechamento
        privado.enviar(fechamento.relatorio())
        return
    elif k in ("parar", "iniciar"):
        _tg("answerCallbackQuery", callback_query_id=cq["id"], text="Parando..." if k == "parar" else "Ligando...")
        comando(f"/{k}")
        aviso = "⏸️ Robô PARADO (não pega nenhuma aposta). ▶️ Ligar tudo para voltar." if k == "parar" else "▶️ Robô LIGADO."
    else:
        _tg("answerCallbackQuery", callback_query_id=cq["id"], text="Atualizado")
    if msg and chat:
        r = _tg("editMessageText", chat_id=chat, message_id=msg, text=f"{privado.MARCA} " + _m_texto(aviso), parse_mode="HTML",
                reply_markup=_m_teclado())
        if not r.get("ok") and "not modified" not in str(r.get("description")):
            menu(aviso)


def vigiar_toques():
    """getUpdates do AUTOMAÇÃO só com os toques nos botões (mn: = menu; pv: = botões das mensagens -> FILA_BOTOES)."""
    offset = None
    while True:
        try:
            r = _tg("getUpdates", offset=offset, timeout=25, allowed_updates=["callback_query"])
            for u in r.get("result") or []:
                offset = u["update_id"] + 1
                cq = u.get("callback_query")
                if not cq or str((cq.get("from") or {}).get("id")) != str(cupula._env("TELEGRAM_CHAT_ID")):
                    continue
                d = cq.get("data") or ""
                try:
                    if d.startswith("mn:"):
                        threading.Thread(target=_m_toque, args=(cq,), daemon=True).start()
                    elif d.startswith("pv:"):
                        _, ref, acao = d.split(":", 2)
                        with privado._trava:
                            with open(privado.FILA_BOTOES, "a", encoding="utf-8") as f:
                                f.write(json.dumps({"ref": ref, "acao": acao, "msg": (cq.get("message") or {}).get("message_id")}) + "\n")
                        _tg("answerCallbackQuery", callback_query_id=cq["id"], text="Ok")
                except Exception as ex:
                    cupula.log.error(f"Menu: toque {d}: {ex}")
            if not r.get("ok"):
                time.sleep(15)
        except Exception as ex:
            cupula.log.error(f"Menu: getUpdates: {ex}")
            time.sleep(15)
