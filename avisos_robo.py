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
    if base.lower() in ("/automacoes", "automacoes", "automações", "🔄 atualizar painel", "menu"):   # 23/12: "/painel" é o das bancas (bot_telegram)
        painel()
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
