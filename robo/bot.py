"""Bot de super odds: lê os grupos do Telegram (pela sua conta) e aposta nas casas, em uma ou várias contas.

Rodar:  python bot.py
Comandos (mande nas suas Mensagens Salvas do Telegram):
  /parar  /iniciar  /status  /ultimas 15  /diagnostico
"""
import asyncio
import re
import sys
import time
import csv
import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from playwright.async_api import async_playwright
from telethon import TelegramClient, events, functions, types
from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl

import config
PASTA_ROBO = __import__("pathlib").Path(__file__).resolve().parent
from parser_msg import parse, norm
from casas import plataforma
import track_link

PASTA = Path(__file__).parent
try:   # 22/12: o modo das superodds escolhido pelo dono (/super) vale por cima do config.py
    _m = (PASTA / "super_modo.txt").read_text(encoding="utf-8").strip()
    if _m in ("real", "teste"):
        config.MODO = _m
    SUPER_DESLIGADO = _m == "off"   # 26/12 (dono: "pode desativar todos os avisos de superodds ... nao vou mais pegar eles")
except Exception:
    SUPER_DESLIGADO = False
ESTADO = PASTA / "estado.json"
HISTORICO = PASTA / "apostas.csv"

load_dotenv(PASTA / ".env")
client: TelegramClient = None  # criado dentro do main() (Python 3.14 exige)

fila: asyncio.Queue = asyncio.Queue()
ligado = True
pw = None
contextos = {}         # nome da conta -> navegador
paginas = {}           # (conta, casa) -> aba
pausadas = set()       # "conta/casa" sem saldo
meu_id = None
simulado = {}          # modo teste: quanto já "pegou" de cada aposta (só na memória)


# ---------------------------------------------------------------- contas
def contas():
    """Lista de contas do config (se não houver CONTAS, só a principal)."""
    lista = getattr(config, "CONTAS", None) or [{"nome": "principal", "casas": "todas"}]
    return [c for c in lista if c.get("ativa", True)]


def perfil_da_conta(nome):
    # a conta "principal" usa a pasta antiga, para não precisar logar de novo
    return PASTA / "perfil_navegador" if nome == "principal" else PASTA / "perfis" / nome


def conta_usa_casa(conta, casa):
    casas = conta.get("casas", "todas")
    return casas == "todas" or casa in [norm(c).replace(" ", "") for c in casas]


def chave_conta(so, conta):
    return so.chave() if conta["nome"] == "principal" else f'{so.chave()}|{conta["nome"]}'


def rotulo(conta):
    return "" if len(contas()) == 1 else f'[{conta["nome"]}] '


# ---------------------------------------------------------------- estado
def carregar_estado():
    hoje = datetime.now().strftime("%Y-%m-%d")
    if ESTADO.exists():
        e = json.loads(ESTADO.read_text(encoding="utf-8"))
        if e.get("data") == hoje:
            return e
        feitas = e.get("feitas", [])[-1500:]  # guarda as últimas para não repetir de ontem
    else:
        feitas = []
    gasto = dict(list(e.get("gasto", {}).items())[-500:]) if ESTADO.exists() else {}
    return {"data": hoje, "feitas": feitas, "por_casa": {}, "gasto": gasto}


def salvar_estado(e):
    ESTADO.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")


def desmarcar(chave):
    e = carregar_estado()
    if chave in e["feitas"]:
        e["feitas"].remove(chave)
        salvar_estado(e)


def registrar_csv(so, res, conta, modo):
    novo = not HISTORICO.exists()
    with HISTORICO.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["data_hora", "modo", "casa", "jogo", "mercado", "lado", "odd", "justa", "valor", "ok", "id", "detalhe", "conta"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), modo, so.casa, so.jogo, so.mercado, so.lado,
                    str(so.odd).replace(".", ","), str(so.justa or "").replace(".", ","),
                    str(res.valor or "").replace(".", ","), "sim" if res.ok else "não", res.aposta_id or "", res.msg,
                    conta["nome"]])


# 23/12 (dono: "quero todos os avisos de automações num lugar só"): os avisos vão para o privado do AUTOMAÇÃO
# (@relatorio_erik_bot), junto com os da Cúpula. O robô não tem o token do AUTOMAÇÃO: deixa o aviso na fila e o serviço
# cupula (avisos_robo.py) manda. Os comandos (/super, /ev, /coco...) também valem escritos lá.
FILA_AUT = Path("/opt/cupula/fila_robo")
BOT_AUT = "relatorio_erik_bot"
SILENCIO = ("❌", "🚫", "⏭", "🧪", "💸", "🔑", "⚠️ Casa", "🎯 EV+ (não peguei)")


async def avisar(txt, html=False, precisa_id=False):
    """Manda o aviso no AUTOMAÇÃO. precisa_id=True: espera a mensagem aparecer e devolve ela (do lado da conta do dono),
    para ler as reações (aviso "pegue na mão")."""
    import uuid
    try:
        FILA_AUT.mkdir(exist_ok=True)
        ref = uuid.uuid4().hex[:6] if precisa_id else None
        corpo = txt + (f"\n<i>#{ref}</i>" if ref and html else f"\n#{ref}" if ref else "")
        limpo = re.sub(r"<[^>]+>", "", txt).lstrip()
        silencioso = limpo.startswith(SILENCIO) or "não peguei" in limpo.split("\n")[0].lower() or "NÃO peguei" in limpo
        nome = f"{time.time():.6f}"
        tmp = FILA_AUT / f"{nome}.tmp"
        tmp.write_text(json.dumps({"texto": corpo, "html": bool(html), "silencioso": silencioso, "t": time.time()},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(FILA_AUT / f"{nome}.json")
        if not ref:
            return None
        for _ in range(30):
            await asyncio.sleep(2)
            async for m in client.iter_messages(BOT_AUT, limit=15):
                if m.message and f"#{ref}" in m.message:
                    return m
        return None
    except Exception as e:
        print("erro ao avisar pelo AUTOMAÇÃO:", e)
        try:   # sem a fila: cai nas Mensagens Salvas, para não perder o aviso
            return await client.send_message("me", txt, parse_mode="html" if html else None)
        except Exception as e2:
            print("erro ao avisar:", e2)


async def comandos_aut():
    """Comandos escritos no AUTOMAÇÃO: o serviço cupula deixa em /opt/robo/comandos_fila/."""
    pasta = PASTA / "comandos_fila"
    pasta.mkdir(exist_ok=True)
    while True:
        for f in sorted(pasta.glob("*.txt")):
            try:
                txt = f.read_text(encoding="utf-8").strip().lower()
                f.unlink()
                if txt.startswith("/"):
                    await comando(txt)
            except Exception as e:
                print("comando do AUTOMAÇÃO:", repr(e))
        await asyncio.sleep(1)


# ---------------------------------------------------------------- telegram
def extrair_link(msg, casa):
    links = []
    texto = msg.raw_text or ""
    for ent in msg.entities or []:
        if isinstance(ent, MessageEntityTextUrl):
            links.append(ent.url)
        elif isinstance(ent, MessageEntityUrl):
            links.append(texto[ent.offset: ent.offset + ent.length])
    for linha in (msg.buttons or []):
        for b in linha:
            if getattr(b, "url", None):
                links.append(b.url)
    casa_n = norm(casa).replace(" ", "")
    for l in links:
        if casa_n in l.lower():
            return l
    return links[0] if links else None


async def mensagem_valida(msg, chat_id):
    """Aplica filtros de grupo e remetente e devolve SuperOdd (ou None)."""
    if config.GRUPOS and chat_id not in config.GRUPOS:
        return None
    if config.REMETENTES:
        permitidos = {str(r).lower().lstrip("@") for r in config.REMETENTES}
        sender = await msg.get_sender()
        usuario = (getattr(sender, "username", None) or "").lower()
        if str(msg.sender_id) not in permitidos and usuario not in permitidos:
            return None  # mensagem de outra pessoa do grupo: ignora
    so = parse(msg.raw_text, None)
    if not so:
        return None
    so.link = extrair_link(msg, so.casa)
    so.msg_id = msg.id
    return so


SO_FEED = Path(__file__).with_name("superodds_feed.json")


def _feed_so(so, editada=False):
    """30/12 (dono): cada superodd do grupo vai também para o robô dos clientes da Cúpula Auto (que não lê o grupo).
    Só grava um arquivo (as últimas 300); nunca atrapalha o robô do dono."""
    try:
        try:
            d = json.loads(SO_FEED.read_text(encoding="utf-8"))
        except Exception:
            d = []
        d.append({"msg_id": so.msg_id, "quando": time.time(), "editada": editada, "casa": so.casa, "jogo": so.jogo,
                  "liga": so.liga, "mercado": so.mercado, "lado": so.lado, "odd": so.odd, "odd_normal": so.odd_normal,
                  "vale_pct": so.vale_pct, "limite": so.limite, "justa": so.justa, "link": so.link, "tipo": so.tipo,
                  "texto": (so.texto_original or "")[:1500]})
        tmp = SO_FEED.with_suffix(".tmp")
        tmp.write_text(json.dumps(d[-300:], ensure_ascii=False), encoding="utf-8")
        tmp.replace(SO_FEED)
    except Exception as e:
        print("feed superodds:", repr(e)[:120])


async def nova_mensagem(event):
    # comandos nas Mensagens Salvas
    if event.is_private and event.chat_id == meu_id:
        txt = (event.raw_text or "").strip().lower()
        if txt.startswith("/"):
            await comando(txt)
        return
    so = await mensagem_valida(event.message, event.chat_id)
    if so:
        _feed_so(so)
        await fila.put(so)


_editadas = set()


async def mensagem_editada(event):
    """22/12 (dono: "corrige a aposta pro nosso bot pegar na quantidade que vale"): o servidor edita o post quando acha a
    justa depois (✏️ justa achada depois do post). Só nessa edição, e uma vez por post, entra na fila com o Vale novo."""
    if "justa achada depois do post" not in (event.raw_text or "") or event.message.id in _editadas:
        return
    so = await mensagem_valida(event.message, event.chat_id)
    if so and so.justa is not None and so.vale_pct:
        _editadas.add(event.message.id)
        _feed_so(so, editada=True)
        await fila.put(so)


async def processar_ultimas(n):
    """Pega as últimas n super odds de cada grupo (da mais antiga para a mais nova) e põe na fila."""
    if not config.GRUPOS:
        await avisar("Para usar /ultimas, preencha GRUPOS no config.py.")
        return
    total = 0
    for g in config.GRUPOS:
        achadas = []
        async for msg in client.iter_messages(g, limit=400):
            so = await mensagem_valida(msg, g)
            if so:
                achadas.append(so)
                if len(achadas) >= n:
                    break
        for so in reversed(achadas):
            await fila.put(so)
        total += len(achadas)
    await avisar(f"📥 {total} super odds recentes colocadas na fila (as já feitas em cada conta são puladas). "
                 f"As já encerradas vão vir como ❌.")


async def diagnostico():
    """Mostra, para as últimas mensagens de cada grupo, quem mandou e se o texto foi entendido."""
    if not config.GRUPOS:
        await avisar("GRUPOS está vazio no config.py.")
        return
    for g in config.GRUPOS:
        linhas, n, com_odd = [], 0, 0
        try:
            async for msg in client.iter_messages(g, limit=60):
                n += 1
                txt = msg.raw_text or ""
                if "super odd" not in txt.lower() and "📈" not in txt:
                    continue
                com_odd += 1
                sender = await msg.get_sender()
                usuario = getattr(sender, "username", None) or "-"
                nome = getattr(sender, "first_name", None) or getattr(sender, "title", None) or "-"
                entendeu = "sim" if parse(txt) else "NÃO"
                if len(linhas) < 5:
                    linhas.append(f"• remetente: {nome} | @{usuario} | id {msg.sender_id} | texto entendido: {entendeu}")
        except Exception as e:
            await avisar(f"🔎 Grupo {g}: erro ao ler — {e!r}")
            continue
        await avisar(f"🔎 Grupo {g}: li {n} mensagens, {com_odd} parecem super odd.\n"
                     + ("\n".join(linhas) or "(nenhuma mensagem com cara de super odd)")
                     + f"\nREMETENTES no config: {config.REMETENTES}")


async def comando(txt):
    global ligado
    if txt.startswith("/parar"):
        ligado = False
        await avisar("⏸️ Bot PARADO. Mande /iniciar para voltar.")
    elif txt.startswith("/iniciar"):
        ligado = True
        pausadas.clear()
        await avisar("▶️ Bot LIGADO (contas pausadas por saldo foram liberadas).")
    elif txt.startswith("/diagnostico"):
        await diagnostico()
    elif txt.startswith("/ultimas"):
        partes = txt.split()
        n = int(partes[1]) if len(partes) > 1 and partes[1].isdigit() else 15
        simulado.clear()
        await processar_ultimas(n)
    elif txt.startswith("/refazer_nba"):   # 23/12 (dono respondeu "pega" num aviso do modelo NBA)
        import nba_ponte
        asyncio.create_task(nba_ponte.refazer(sys.modules[__name__], txt.split(maxsplit=1)[1] if len(txt.split()) > 1 else ""))
    elif txt.startswith("/refazer_ev"):   # 23/12: resposta "tenta de novo" a um aviso EV+ (não peguei)
        import ev_autotracker
        asyncio.create_task(ev_autotracker.refazer(sys.modules[__name__], txt.split(maxsplit=1)[1] if len(txt.split()) > 1 else ""))
    elif txt.startswith("/refazer"):   # 23/12: resposta "coloquei saldo" a um aviso de saldo da Cocobet/BotaFicha
        import coco_ponte
        chave = txt.split(maxsplit=1)[1].strip() if len(txt.split()) > 1 else ""
        if chave:
            asyncio.create_task(coco_ponte.refazer(sys.modules[__name__], chave))
    elif txt.startswith("/saldos"):
        await avisar("💰 Lendo os saldos de todas as contas...")
        asyncio.create_task(saldos())
    elif txt.startswith("/kalshi"):   # 24/12: o DONO liga/desliga o real da Kalshi no EV+ (só mercados comuns e DD/TD)
        import ev_autotracker
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            ev_autotracker.ARQ_KALSHI_MODO.write_text(partes[1].lower(), encoding="utf-8")
        m = ev_autotracker.kalshi_modo()
        await avisar(f"🎲 Kalshi (EV+ do AutoTracker, só mercados comuns e duplo/triplo-duplo): modo {m.upper()}"
                     + (" — apostando de verdade" if m == "real" else " — só confere o preço, NÃO aposta")
                     + "\nPara trocar: /kalshi real  ou  /kalshi teste")
    elif txt.startswith("/chasing"):   # 24/12: tips do Chimpa Chasing com odd maior na Ivibet -> robô pega (chasing_ponte.py)
        import chasing_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            chasing_ponte.trocar_modo(partes[1].lower())
        m = chasing_ponte.modo()
        await avisar(f"🎯 Chasing → Ivibet: modo {m.upper()}"
                     + (" — apostando de verdade (conta principal)" if m == "real" else " — só monta e confere o bilhete, NÃO aposta")
                     + "\nPara trocar: /chasing real  ou  /chasing teste")
    elif txt.startswith("/luck"):   # 24/12: o DONO liga/desliga o real da LuckVolt no EV+ (o EV+ também tem que estar em real)
        import ev_autotracker
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            ev_autotracker.ARQ_LUCK_MODO.write_text(partes[1].lower(), encoding="utf-8")
        m = ev_autotracker.luck_modo()
        await avisar(f"🍀 LuckVolt (EV+ do AutoTracker): modo {m.upper()}"
                     + (" — apostando de verdade (conta da janela principal)" if m == "real" else " — só confere o cupom, NÃO aposta")
                     + "\nPara trocar: /luck real  ou  /luck teste")
    elif txt.startswith("/bota"):   # 23/12: o DONO liga/desliga o real da BotaFicha (Águas + Caçador Futebol)
        import coco_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            coco_ponte.trocar_modo(partes[1].lower(), "botaficha")
        m = coco_ponte.modo("botaficha")
        await avisar(f"🦅 BotaFicha (Águas + Caçador Futebol): modo {m.upper()}"
                     + (" — apostando de verdade (conta principal)" if m == "real" else " — só monta o bilhete, NÃO aposta")
                     + "\nPara trocar: /bota real  ou  /bota teste")
    elif txt.startswith("/copa"):   # 26/12: o DONO liga/desliga o real da CopaWin (Águas + Caçador Futebol)
        import copawin_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            copawin_ponte.trocar_modo(partes[1].lower())
        m = copawin_ponte.modo()
        await avisar(f"🏆 CopaWin (Águas + Caçador Futebol): modo {m.upper()}"
                     + ("\n✅ apostando de verdade" if m == "real" else "\n🧪 só monta o bilhete e confere, NÃO aposta")
                     + "\nPara trocar: /copa real  ou  /copa teste")
    elif txt.startswith("/br365"):   # 28/12: o DONO liga/desliga o real da BR365 (mercado normal das tips do Peixe)
        import br365_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            br365_ponte.trocar_modo(partes[1].lower())
        m = br365_ponte.modo()
        await avisar(f"🎯 BR365 (tips do Peixe, mercado normal): modo {m.upper()}"
                     + ("\n✅ apostando de verdade" if m == "real" else "\n🧪 só monta o bilhete e confere, NÃO aposta")
                     + "\nPara trocar: /br365 real  ou  /br365 teste")
    elif txt.startswith("/bulls"):   # 26/12: o DONO liga/desliga o real da Bullsw (Águas + Caçador Futebol)
        import bullsw_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            bullsw_ponte.trocar_modo(partes[1].lower())
        m = bullsw_ponte.modo()
        await avisar(f"🐂 Bullsw (Águas + Caçador Futebol): modo {m.upper()}"
                     + (" — apostando de verdade" if m == "real" else " — só monta o bilhete, NÃO aposta")
                     + "\nPara trocar: /bulls real  ou  /bulls teste")
    elif txt.startswith("/j7"):   # 29/12: o DONO liga/desliga o real da Jogada7 (EV+ do AutoTracker)
        from casas import jogada7 as J7
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            J7.trocar_modo(partes[1].lower())
        m = J7.modo()
        await avisar(f"🏠 Jogada7 (EV+ do AutoTracker): modo {m.upper()}"
                     + (" — apostando de verdade" if m == "real" else " — só monta o cupom, NÃO aposta")
                     + "\nPara trocar: /j7 real  ou  /j7 teste")
    elif txt.startswith("/p1win"):   # 29/12: o DONO liga/desliga o real das tips da 1win do Padovan e do Lemos
        import tips_1win
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            tips_1win.trocar_modo(partes[1].lower())
        m = tips_1win.modo()
        await avisar(f"🏠 1win (Padovan + Lemos, R$100/u): modo {m.upper()}"
                     + (" — apostando de verdade (em USDC, pelo dólar do dia)" if m == "real" else " — só monta o cupom, NÃO aposta")
                     + "\nPara trocar: /p1win real  ou  /p1win teste")
    elif txt.startswith("/1win"):   # 26/12: o DONO liga/desliga o real da 1win (Águas + Caçador Futebol)
        import onewin_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            onewin_ponte.trocar_modo(partes[1].lower())
        m = onewin_ponte.modo()
        await avisar(f"🏠 1win (Águas + Caçador Futebol): modo {m.upper()}"
                     + (" — apostando de verdade (em USDC, pelo dólar do dia)" if m == "real" else " — só monta o cupom, NÃO aposta")
                     + "\nPara trocar: /1win real  ou  /1win teste")
    elif txt.startswith("/coco"):   # 23/12: o DONO liga/desliga o real da CocoBet (Águas + Caçador Futebol)
        import coco_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            coco_ponte.trocar_modo(partes[1].lower())
        await avisar(f"🥥 CocoBet (Águas + Caçador Futebol): modo {coco_ponte.modo().upper()}"
                     + (" — apostando de verdade (conta principal)" if coco_ponte.modo() == "real" else " — só monta o bilhete, NÃO aposta")
                     + "\nPara trocar: /coco real  ou  /coco teste")
    elif txt.startswith("/super"):   # 22/12: o DONO liga/desliga o real das SUPERODDS pelo celular (/super real · /super teste · /super off)
        global SUPER_DESLIGADO
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            config.MODO = partes[1].lower()
            SUPER_DESLIGADO = False
            (PASTA / "super_modo.txt").write_text(config.MODO, encoding="utf-8")
        elif len(partes) > 1 and partes[1].lower() in ("off", "desligar", "desliga"):
            SUPER_DESLIGADO = True
            (PASTA / "super_modo.txt").write_text("off", encoding="utf-8")
        await avisar("⚡ Superodds: DESLIGADAS — não leio, não aposto e não aviso nada" if SUPER_DESLIGADO else
                     f"⚡ Superodds: modo {config.MODO.upper()}"
                     + (" — apostando de verdade nas contas" if config.MODO == "real" else " — só monta o bilhete, NÃO aposta"))
        await avisar("Para trocar: /super real  ·  /super teste  ·  /super off")
    elif txt.startswith("/ev"):   # 21/12: o DONO liga/desliga o real do EV+ pelo celular (/ev real · /ev teste)
        import ev_autotracker
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            ev_autotracker.trocar_modo(partes[1].lower())
        await avisar(f"🎯 EV+ do AutoTracker: modo {ev_autotracker.modo().upper()}"
                     + (" — apostando de verdade (Betou e Ivibet, conta principal)" if ev_autotracker.modo() == "real" else " — só monta o bilhete, NÃO aposta")
                     + "\nPara trocar: /ev real  ou  /ev teste")
    elif txt.startswith("/live"):   # 22/12: o DONO liga/desliga o real do LIVE da NBA (/live real · /live teste)
        import nba_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            nba_ponte.trocar_modo_live(partes[1].lower())
        await avisar(f"🔴 LIVE NBA → robô: modo {nba_ponte.modo_live().upper()}"
                     + (" — apostando de verdade na Ivibet (conta principal)" if nba_ponte.modo_live() == "real" else " — só monta o bilhete, NÃO aposta")
                     + "\nPara trocar: /live real  ou  /live teste")
    elif txt.startswith("/nba"):   # 22/12: o DONO liga/desliga o real da ponte do modelo NBA (/nba real · /nba teste)
        import nba_ponte
        partes = txt.split()
        if len(partes) > 1 and partes[1].lower() in ("real", "teste"):
            nba_ponte.trocar_modo(partes[1].lower())
        await avisar(f"🏀 Ponte NBA → robô: modo {nba_ponte.modo().upper()}"
                     + (" — apostando de verdade na Ivibet (conta principal)" if nba_ponte.modo() == "real" else " — só monta o bilhete, NÃO aposta")
                     + "\nPara trocar: /nba real  ou  /nba teste")
    elif txt.startswith("/status"):
        e = carregar_estado()
        linhas = [f"{k}: {d['n']} apostas, R$ {d['valor']:.2f}" for k, d in sorted(e["por_casa"].items())] \
            or ["nenhuma aposta hoje"]
        pausa = f"\n💸 pausadas por saldo: {', '.join(sorted(pausadas))}" if pausadas else ""
        nomes = ", ".join(c["nome"] for c in contas())
        await avisar(f"{'▶️ ligado' if ligado else '⏸️ parado'} · modo {config.MODO} · contas: {nomes}\n"
                     + "\n".join(linhas) + pausa)


# ---------------------------------------------------------------- navegador
# 28/12 (dono: "se eu entrar pelo meu navegador, e passar a verificação ... você consegue apostar por ele direto"; diretor da
# Betako autorizou a automação): a Betako vai pelo CHROME DO PC DO DONO (internet dele, verificação passada por ele), aberto
# com --remote-debugging-port=9222 num perfil próprio e ligado aqui por túnel ssh -R 9222. PC desligado = Betako parada.
CONTA_BK = "betako_pc"
# 28/12 (dono: "continuar rodando a betako 24h"): 1º o Chrome normal do SERVIDOR (serviço robo-bknav, porta 9223, pelo proxy
# do dono via robo-bkproxy); se ele não estiver no ar, o Chrome do PC (túnel, porta 9222)
BK_PORTAS = (9223, 9222)


def bk_porta():
    import socket
    for p in BK_PORTAS:
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=2):
                return p
        except OSError:
            continue
    return None


def bk_pc_ok():
    return bk_porta() is not None


# 28/12 (dono: "vamos fazer o mesmo na Futamina"): Chrome normal do servidor (robo-futnav, porta 9224, proxy do dono)
CONTA_FT = "futamina_srv"


def ft_ok():
    import socket
    try:
        with socket.create_connection(("127.0.0.1", 9224), timeout=2):
            return True
    except OSError:
        return False


_TRAVA_NAV = {}


async def abrir_navegador(nome):
    """30/12 (1win: "Opening in existing browser session"): sem fila, duas tips da mesma conta chegavam juntas e as duas
    abriam o mesmo perfil -> abre uma vez só por conta; quem chega depois usa o navegador que a primeira abriu."""
    async with _TRAVA_NAV.setdefault(nome, asyncio.Lock()):
        if contextos.get(nome):
            try:
                _ = contextos[nome].pages
                return contextos[nome]
            except Exception:
                pass
        return await _abrir_navegador(nome)


async def _abrir_navegador(nome):
    if nome in (CONTA_BK, CONTA_FT):
        nav = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{bk_porta() if nome == CONTA_BK else 9224}", timeout=15000)
        ctx = nav.contexts[0] if nav.contexts else await nav.new_context()
        # 28/12 (dono: "não é ruim deixar tantas páginas da betako abertas?"): esse Chrome fica aberto entre um reinício e
        # outro do robô e cada reinício deixava abas velhas (11 na Betako) -> ao ligar, fica só a última (a do login)
        for g in ctx.pages[:-1]:
            try:
                await g.close()
            except Exception:
                pass
        contextos[nome] = ctx
        for k in [k for k in paginas if k[0] == nome]:
            paginas.pop(k)
        return ctx
    perfil = perfil_da_conta(nome)
    perfil.mkdir(parents=True, exist_ok=True)
    extra = {}
    if nome in (CONTA_1WIN, CONTA_COPA):   # 26/12: 1win e CopaWin só pelo proxy do dono (CopaWin: autorizado pelo diretor)
        if not (px := proxy_1win()):
            raise RuntimeError(f"sem o proxy do dono para a {nome} (CLOUDBET_PROXY no .env da Cúpula)")
        extra["proxy"] = px
    ctx = await pw.chromium.launch_persistent_context(
        # 21/12: sem janela de verdade (headless) o bilhete da 99play não abre; então a janela abre normal, mas FORA da tela
        str(perfil), channel=("chrome" if os.name == "nt" else None), headless=False, viewport={"width": 1920, "height": 1080}, locale="pt-BR",
        args=[] if config.MOSTRAR_NAVEGADOR else ["--window-position=-32000,-32000"], **extra)
    contextos[nome] = ctx
    for k in [k for k in paginas if k[0] == nome]:
        paginas.pop(k)
    # 23/12 (dono: "toda vez que eu mexo no servidor alguma conta desconecta?"): CocoBet/Bota Ficha guardam o login em
    # cookie de sessão, que o Chromium apaga ao fechar -> devolve os cookies salvos (só os que não existem mais)
    try:
        arq = _arq_cookies(nome)
        if arq.exists():
            salvos = json.loads(arq.read_text(encoding="utf-8"))
            atuais = {(c["name"], c["domain"], c["path"]) for c in await ctx.cookies()}
            faltam = [c for c in salvos if (c["name"], c["domain"], c["path"]) not in atuais]
            if faltam:
                await ctx.add_cookies(faltam)
                print(f"cookies: devolvi {len(faltam)} cookies de sessão da conta {nome}")
    except Exception as e:
        print("cookies (restaurar):", repr(e))
    return ctx


def _arq_cookies(nome):
    return PASTA / f"cookies_{nome}.json"


async def guardar_cookies():
    """a cada minuto salva os cookies de cada navegador (para o login sobreviver a um reinício)."""
    while True:
        await asyncio.sleep(60)
        for nome, ctx in list(contextos.items()):
            try:
                cs = await ctx.cookies()
                if cs:
                    arq = _arq_cookies(nome)
                    tmp = arq.with_suffix(".tmp")
                    tmp.write_text(json.dumps(cs), encoding="utf-8")
                    os.chmod(tmp, 0o600)
                    os.replace(tmp, arq)
            except Exception as e:
                print("cookies (salvar):", nome, repr(e))


_vistas_soltas = {}   # 29/12: id da aba solta -> desde quando


async def faxina_abas():
    """29/12 (dono: "QUANDO FIZER UMA APOSTA PELO NAVEGADOR DO SERVIDOR, FECHA A ABA. COMO QUE TEM 69 ABAS ABERTAS?"):
    a cada 5 min fecha, em cada navegador do robô, as abas que não são a aba fixa de uma casa e estão soltas há 10+ min
    (abas de conferência que ficaram para trás, popups das casas). Não mexe na aba do AutoTracker nem nos Chromes do servidor
    em que o dono entra (Betako/Futamina)."""
    await asyncio.sleep(300)
    while True:
        try:
            fixas = {id(p) for p in paginas.values() if p is not None}
            agora, vivas, fechadas = time.time(), set(), 0
            for nome, ctx in list(contextos.items()):
                if nome in (CONTA_BK, CONTA_FT):
                    continue
                try:
                    abas = list(ctx.pages)
                except Exception:
                    continue
                for pg in abas:
                    k = id(pg)
                    if k in fixas or pg.is_closed():
                        continue
                    try:
                        if "autotracker" in (pg.url or ""):
                            continue
                    except Exception:
                        pass
                    vivas.add(k)
                    desde = _vistas_soltas.setdefault(k, agora)
                    if agora - desde >= 600 and len([x for x in abas if not x.is_closed()]) > 1:
                        try:
                            await pg.close()
                            fechadas += 1
                        except Exception:
                            pass
            for k in list(_vistas_soltas):
                if k not in vivas:
                    _vistas_soltas.pop(k, None)
            try:
                cont = {n: len([x for x in c.pages if not x.is_closed()]) for n, c in contextos.items()}
            except Exception:
                cont = {}
            print(f"faxina: abas {cont} · soltas {len(vivas)} · fechei {fechadas}")
        except Exception as e:
            print("faxina:", repr(e)[:150])
        await asyncio.sleep(300)


async def obter_pagina(nome, casa):
    """Aba da conta/casa; se o navegador daquela conta foi fechado, abre de novo."""
    for tentativa in range(2):
        pagina = paginas.get((nome, casa))
        if pagina is not None and not pagina.is_closed():
            return pagina
        try:
            ctx = contextos.get(nome) or await abrir_navegador(nome)
            pagina = await ctx.new_page()
            if nome in (CONTA_BK, CONTA_FT):   # 28/12: a janela do Chrome do PC é estreita -> layout de celular, sem o cupom do lado
                await pagina.set_viewport_size({"width": 1920, "height": 1080})
            paginas[(nome, casa)] = pagina
            return pagina
        except Exception as e:
            if "closed" in str(e).lower() and tentativa == 0:
                print(f"Navegador da conta {nome} estava fechado — abrindo de novo")
                await avisar(f"🔄 O navegador da conta {nome} tinha sido fechado. Abri de novo.")
                try:
                    await contextos[nome].close()
                except Exception:
                    pass
                contextos.pop(nome, None)
                continue
            raise


# ---------------------------------------------------------------- execução
# 21/12 (dono: "pega todas ao mesmo tempo"): cada superodd roda na hora, em paralelo. Duas travas:
# - por conta/casa: o bilhete é da conta, então uma conta monta um bilhete de cada vez;
# - por aposta (jogo + linha): a mesma aposta em duas casas vai uma depois da outra, para nunca passar da %.
travas_conta, travas_aposta, tarefas = {}, {}, set()
LIMITE_JUNTAS = asyncio.Semaphore(8)


async def _uma(so):
    async with LIMITE_JUNTAS:
        try:
            await processar(so)
        except Exception as e:
            await avisar(f"💥 Erro em {so.casa} – {so.jogo}: {e!r}\nCONFIRA NA CASA se a aposta entrou.")
        finally:
            rodada["fim"] = time.time()


# 21/12 (dono: "me dê o saldo atualizado de cada conta ao final da rodada" + "deixe alterado o saldo certo lá no Track"):
# 1 min sem superodd depois de uma rodada com aposta -> lê o saldo das contas no site, manda o resumo e grava no Track.
rodada = {"aposta": False, "fim": 0.0}
FIM_RODADA = 60
SO_ABRE = asyncio.Semaphore(8)


async def vigia_saldos():
    # 24/12 (dono: "pode parar de mandar esses avisos de saldos das contas que tinham superodds... começa a mandar
    # avisos de saldos das casas que estamos automatizando, apenas"): 3 min depois da última aposta automática
    # (o saldo de alguma casa mudou), manda o resumo das casas automáticas. As contas de superodds saíram do aviso.
    import ev_autotracker as EV
    visto = {k: v[1] for k, v in EV.SALDOS.items()}
    mudou = 0.0
    while True:
        await asyncio.sleep(10)
        if _lendo["v"]:   # a própria leitura dos saldos não conta como aposta
            visto = {k: v[1] + 5 for k, v in EV.SALDOS.items()}
            continue
        for k, v in list(EV.SALDOS.items()):
            if v[1] > visto.get(k, 0) + 1:
                if v[0] != (EV.SALDOS_AVISADO.get(k) if hasattr(EV, "SALDOS_AVISADO") else None):
                    mudou = time.time()
                visto[k] = v[1]
        if mudou and time.time() - mudou >= 180:
            mudou = 0.0
            try:
                await saldos()
            except Exception as e:
                await avisar(f"⚠️ Não consegui ler os saldos ({e!r})")


CASAS_AUTO = [("ivibet", "Ivibet"), ("betou", "Betou"), ("luckvolt", "LuckVolt"), ("betako", "Betako"), ("futamina", "Futamina"),
              ("cocobet", "CocoBet"), ("botaficha", "BotaFicha"), ("mystake", "MyStake"), ("kalshi", "Kalshi"),
              ("golazo", "Golazo"), ("cloudbet", "Cloudbet"), ("1win", "1win"), ("bullsw", "Bullsw"), ("copawin", "CopaWin")]   # 26/12 (dono): + Golazo, Cloudbet e 1win


# 24/12 (dono: "pq não manda todas de uma vez"): lê o saldo de TODAS as casas automáticas na hora, cada uma numa aba
# nova da conta principal (não mexe nas abas de aposta); o que não der para ler fica com o último saldo visto no bilhete.
SALDO_PAGINA = {
    "betou": ("https://betou.fun/sports", None),
    "ivibet": ("https://ivibet.com/", r"\n([\d.]+)\n[\s\xa0]*R\$"),   # 26/12: "1407.13\n\xa0\nR$" (às vezes demora a aparecer)
    "betako": ("https://betako.space/esportes", r"R\$\n([\d.]+,\d{2})\n"),
    "futamina": ("https://futamina.com/esportes", r"R\$\n([\d.]+,\d{2})\n"),   # 28/12
    "cocobet": ("https://cocobet.win/br/sportsbook", r"R\$\s*([\d.,]+)"),
    "botaficha": ("https://botaficha.bet/esportes", r"SALDO\s*R\$\s*([\d.]+,\d{2})"),
}


def _num_br(x):
    x = x.strip()
    if "," in x:
        x = x.replace(".", "").replace(",", ".")
    return float(x)


async def _saldo_aba(casa):
    import ev_autotracker as EV
    url, rx = SALDO_PAGINA[casa]
    async with SO_ABRE:
        if casa == "betako" and not bk_pc_ok():
            return None   # 28/12: a Betako vai pelo Chrome do PC do dono; PC desligado = sem saldo novo
        if casa == "betako" and EV.bk_pausada():
            return None   # 30/12: verificação do Cloudflare pendente: não abre página (reiniciava a verificação do dono)
        if casa == "futamina" and not ft_ok():
            return None
        cta = CONTA_BK if casa == "betako" else CONTA_FT if casa == "futamina" else EV.CONTA
        ctx = contextos.get(cta) or await abrir_navegador(cta)
        g = await ctx.new_page()
        if cta in (CONTA_BK, CONTA_FT):
            await g.set_viewport_size({"width": 1920, "height": 1080})
        try:
            await g.goto(url, wait_until="domcontentloaded", timeout=30000)
            await g.wait_for_timeout(6000)
            v = None
            for _ in range(8):   # 26/12: eram 4 (a Ivibet às vezes leva mais de 15 s para mostrar o saldo)
                try:   # a página ainda navegando ("Execution context was destroyed"): tenta de novo
                    if rx is None:
                        v, _l = await plataforma.ler_saldo(g)
                    else:
                        t = await g.evaluate("document.body.innerText.slice(0,1500)")
                        m = re.search(rx, t, re.I)
                        v = _num_br(m.group(1)) if m else None
                except Exception as e:
                    if "context was destroyed" not in str(e) and "navigat" not in str(e).lower():
                        raise
                    v = None
                if v:   # 0 nos primeiros segundos = ainda carregando (BR365/Betou)
                    return float(v)
                await g.wait_for_timeout(2500)
            return v
        finally:
            await g.close()


async def _saldo_luck():
    import ev_autotracker as EV
    async with SO_ABRE:
        ctx = contextos.get(EV.CONTA) or await abrir_navegador(EV.CONTA)
        g = await ctx.new_page()
        try:
            await g.goto(EV.LUCK + "/", wait_until="domcontentloaded", timeout=40000)
            await g.wait_for_timeout(5000)
            eu = await g.evaluate(EV._LUCK_JS, {"eu": True})
            return float(eu["saldo"]) if (eu or {}).get("usuario") and eu.get("saldo") is not None else None
        finally:
            await g.close()


_CUPULA_SALDOS = {"t": 0.0, "v": {}}


async def _saldo_cupula(casa):
    """26/12: Golazo e Cloudbet apostam pela API da Cúpula (/opt/cupula, .env de lá): lê os dois de uma vez em US$."""
    import ev_autotracker as EV
    if time.time() - _CUPULA_SALDOS["t"] > 30:
        cod = ("import aposta_auto as A, json; r = {}\n"
               "for k, f in (('golazo', A._gz_saldo), ('cloudbet', A._cb_saldo)):\n"
               "    try: r[k] = f()\n    except Exception: r[k] = None\nprint(json.dumps(r))")
        pr = await asyncio.create_subprocess_exec("/opt/cupula/venv/bin/python", "-c", cod, cwd="/opt/cupula",
                                                  env={**os.environ, "PYTHONPATH": "/opt/cupula", "PYTHONDONTWRITEBYTECODE": "1"},
                                                  stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(pr.communicate(), 50)
        _CUPULA_SALDOS.update(t=time.time(), v=json.loads(out.decode().strip().splitlines()[-1]))
    usd = _CUPULA_SALDOS["v"].get(casa)
    return None if usd is None else round(float(usd) * EV._dolar(), 2)


# 26/12 (dono, parceria com a 1win): a conta da 1win só entra pelo proxy dele (o mesmo da Cloudbet, CLOUDBET_PROXY no
# .env da Cúpula). Navegador próprio "1win" (perfis/1win) com esse proxy; login = cookies exportados do perfil dele.
CONTA_1WIN = "1win"
URL_1WIN = "https://1win.com/pt"


def proxy_1win():
    try:
        from dotenv import dotenv_values
        v = (dotenv_values("/opt/cupula/.env").get("CLOUDBET_PROXY") or "").strip()
    except Exception:
        v = ""
    if not v:
        return None
    pt = v.split(":")
    if "://" not in v and len(pt) == 4 and pt[1].isdigit():
        return {"server": f"http://{pt[0]}:{pt[1]}", "username": pt[2], "password": pt[3]}
    from urllib.parse import urlparse, unquote
    u = urlparse(v if "://" in v else "http://" + v)
    return {"server": f"{u.scheme}://{u.hostname}:{u.port}", "username": unquote(u.username or ""),
            "password": unquote(u.password or "")}


async def _saldo_1win():
    async with SO_ABRE:
        ctx = contextos.get(CONTA_1WIN) or await abrir_navegador(CONTA_1WIN)
        g = await ctx.new_page()
        try:
            for tent in range(3):   # 26/12: o proxy às vezes falha a 1ª conexão (ERR_FAILED / ERR_INVALID_AUTH_CREDENTIALS)
                try:
                    await g.goto(URL_1WIN + "/betting", wait_until="domcontentloaded", timeout=60000)
                    break
                except Exception:
                    if tent == 2:
                        raise
                    await asyncio.sleep(5)
            for _ in range(16):   # 26/12: o saldo da 1win aparece depois do resto da página (às vezes vazio por ~20 s)
                await g.wait_for_timeout(2500)
                try:
                    ts = await g.evaluate("[...document.querySelectorAll('[class*=adaptive-balance]')].map(e => e.innerText.trim())")
                except Exception:
                    continue
                for t in ts:
                    if re.fullmatch(r"[\d.\s]*\d,\d{2}", t or "") and (v := _num_br(t.replace(" ", ""))) is not None:
                        return float(v)
            return None
        finally:
            await g.close()


# 26/12 (dono): Bullsw com navegador próprio ("bullsw", perfis/bullsw); login = cookies exportados do navegador dele
CONTA_BULLS = "bullsw"
CONTA_COPA = "copawin"   # 26/12: CopaWin (mesma plataforma da Bullsw), navegador próprio com o proxy do dono


async def _saldo_copa():
    async with SO_ABRE:
        ctx = contextos.get(CONTA_COPA) or await abrir_navegador(CONTA_COPA)
        g = await ctx.new_page()
        try:
            for tent in range(3):   # o proxy às vezes falha a 1ª conexão
                try:
                    await g.goto("https://wncopa.com/", wait_until="domcontentloaded", timeout=60000)
                    break
                except Exception:
                    if tent == 2:
                        raise
                    await asyncio.sleep(5)
            for _ in range(10):
                await g.wait_for_timeout(2000)
                try:
                    t = await g.evaluate("document.body.innerText.slice(0,600)")
                except Exception:
                    continue
                if m := re.search(r"(?:SALDO|account_balance_wallet)\s*R\$\s*([\d.]+,\d{2})", t):
                    return float(_num_br(m.group(1)))
            return None
        finally:
            await g.close()


async def _saldo_bulls():
    async with SO_ABRE:
        ctx = contextos.get(CONTA_BULLS) or await abrir_navegador(CONTA_BULLS)
        g = await ctx.new_page()
        try:
            await g.goto("https://bullsw.com/", wait_until="domcontentloaded", timeout=40000)
            for _ in range(10):
                await g.wait_for_timeout(2000)
                try:
                    t = await g.evaluate("document.body.innerText.slice(0,600)")
                except Exception:
                    continue
                if m := re.search(r"SALDO\s*R\$\s*([\d.]+,\d{2})", t):
                    return float(_num_br(m.group(1)))
            return None
        finally:
            await g.close()


async def _saldo_kalshi():
    import ev_autotracker as EV
    from casas import kalshi as KA
    usd = await asyncio.to_thread(KA.saldo)
    return round(usd * EV._dolar(), 2)


async def saldos(silencioso=False):
    """24/12: saldo de todas as casas que o robô aposta sozinho, lido agora."""
    import ev_autotracker as EV
    _lendo["v"] = True
    try:
        await _saldos(silencioso)
    finally:
        _lendo["v"] = False


_lendo = {"v": False}
SALDO_FALHA = {}   # casa -> desde quando a leitura do saldo falha


async def _saldos(silencioso=False):
    import ev_autotracker as EV
    leitores = {k: (lambda k=k: _saldo_aba(k)) for k in SALDO_PAGINA}
    leitores["luckvolt"] = _saldo_luck
    leitores["kalshi"] = _saldo_kalshi
    leitores["golazo"] = lambda: _saldo_cupula("golazo")
    leitores["cloudbet"] = lambda: _saldo_cupula("cloudbet")
    leitores["1win"] = _saldo_1win
    leitores["bullsw"] = _saldo_bulls
    leitores["copawin"] = _saldo_copa

    sem = asyncio.Semaphore(3 if silencioso else 99)   # 28/12: a leitura do painel vai de 3 em 3 (as 13 juntas davam timeout)

    async def um(k):
        try:
            async with sem:
                v = await asyncio.wait_for(leitores[k](), 60)
            if v is not None:
                EV.SALDOS[k] = (round(v, 2), time.time())
                SALDO_FALHA.pop(k, None)
            else:
                SALDO_FALHA.setdefault(k, time.time())
        except Exception as e:
            SALDO_FALHA.setdefault(k, time.time())   # 28/12: painel de saúde do Track (desde quando não lê)
            print("saldo", k, repr(e))
    if not bk_pc_ok():   # 28/12: a Betako só pelo Chrome do PC do dono (túnel); desligado = não lê
        leitores.pop("betako", None)
    await asyncio.gather(*(um(k) for k in leitores))
    from casas import ivibet as IV
    if IV.ULT_SALDO and IV.ULT_SALDO[1] > EV.SALDOS.get("ivibet", (0, 0))[1]:
        EV.SALDOS["ivibet"] = IV.ULT_SALDO
    fmt = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    linhas, total = [], 0.0
    for k, nome in CASAS_AUTO:
        v = EV.SALDOS.get(k)
        if not v:
            if k in leitores:
                linhas.append(f"<b>{nome}</b> não consegui ler")
            continue
        total += v[0]
        velho = time.time() - v[1] > 1800
        linhas.append(f"<b>{nome}</b> R$ {fmt(v[0])}" + (f" (às {time.strftime('%H:%M', time.localtime(v[1]))})" if velho else ""))
    if silencioso:   # 28/12: leitura do painel de saúde (a cada 2 h), sem mensagem
        return
    EV.SALDOS_AVISADO = {k: v[0] for k, v in EV.SALDOS.items()}
    await avisar(f"💰 <b>Saldos das casas automáticas</b> ({datetime.now():%H:%M})\n" + "\n".join(linhas) + f"\n<b>Total R$ {fmt(total)}</b>", html=True)


async def _saldo_de(conta, casa):
    async with SO_ABRE, travas_conta.setdefault((conta["nome"], casa), asyncio.Lock()):
        ctx = contextos.get(conta["nome"]) or await abrir_navegador(conta["nome"])
        g = await ctx.new_page()
        try:
            await g.goto(config.CASAS[casa]["url_base"], wait_until="domcontentloaded", timeout=25000)
            await g.wait_for_timeout(1500)
            await plataforma.fechar_popups(g)
            r = await plataforma.ler_saldo(g)
            for _ in range(3):   # 23/12: a BR365 mostra R$ 0,00 por uns segundos antes do saldo carregar (leu 0 com R$ 387,50)
                if not r or r[0] != 0:
                    break
                await g.wait_for_timeout(2500)
                r = await plataforma.ler_saldo(g)
            return r
        finally:
            await g.close()


async def _saldo_livre(nome, casa):
    """23/12: saldo de uma conta numa aba nova, SEM a trava da conta (para usar de dentro de uma aposta). None = não li."""
    try:
        ctx = contextos.get(nome) or await abrir_navegador(nome)
        g = await ctx.new_page()
        try:
            await g.goto(config.CASAS[casa]["url_base"], wait_until="domcontentloaded", timeout=25000)
            await g.wait_for_timeout(1500)
            await plataforma.fechar_popups(g)
            for _ in range(4):
                r = await plataforma.ler_saldo(g)
                if r and r[0]:
                    return float(r[0])
                await g.wait_for_timeout(2500)
            return None
        finally:
            await g.close()
    except Exception as e:
        print("saldo livre:", repr(e))
        return None


async def saldos_contas():
    lista = [(c, k) for c in contas() for k in c["track"]
             if config.CASAS.get(k, {}).get("ativa") and perfil_da_conta(c["nome"]).exists()]
    rs = await asyncio.gather(*(_saldo_de(c, k) for c, k in lista), return_exceptions=True)
    por_casa, gravar, total = {}, [], 0.0
    fmt = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    for (c, k), r in zip(lista, rs):
        if isinstance(r, Exception) or r[0] is None:
            txt = "não li" if isinstance(r, Exception) or r[1] else "sem login"
        else:
            txt = fmt(r[0])
            total += r[0]
            por_casa.setdefault(k, [0.0, []])[0] += r[0]
            gravar.append({"casa": k, "conta": c["track"][k], "valor": r[0]})
        por_casa.setdefault(k, [0.0, []])[1].append(f"{c['nome']} {txt}")
    linhas = [f"<b>{k}</b> R$ {fmt(v[0])}: " + " · ".join(v[1]) for k, v in por_casa.items()]
    track = ""
    if gravar and config.MODO == "real":
        try:
            track = f"\n📒 Track atualizado: {await track_link.gravar_saldos(gravar)}"
        except Exception as e:
            track = f"\n⚠️ Não consegui atualizar o Track ({e})"
    await avisar(f"💰 <b>Saldos</b> ({datetime.now():%H:%M})\n" + "\n".join(linhas) + f"\n<b>Total R$ {fmt(total)}</b>" + track, html=True)


async def trabalhador():
    while True:
        so = await fila.get()
        t = asyncio.create_task(_uma(so))
        tarefas.add(t)
        t.add_done_callback(tarefas.discard)
        fila.task_done()


async def processar(so):
    if not ligado or SUPER_DESLIGADO:   # 26/12: /super off = não lê, não aposta e não avisa nada de superodd
        return
    nome_casa = norm(so.casa).replace(" ", "")
    # 23/12 (dono): padrão do Peixe Esperto (uma informação por linha, com ícone)
    _esp = next((e for e in ("⚽", "🏀", "🎾", "🏒", "🏐", "🏈", "⚾") if e in (so.texto_original or "")), "")
    titulo = "\n".join(x for x in [
        f"🏠 {so.casa} · 🚀 Superodd" + (f" ({so.tipo})" if so.tipo else ""), f"🆚 {so.jogo}",
        {"⚽": "⚽ Futebol", "🏀": "🏀 Basquete", "🎾": "🎾 Tênis", "🏒": "🏒 Hóquei", "🏐": "🏐 Vôlei",
         "🏈": "🏈 Futebol americano", "⚾": "⚾ Beisebol"}.get(_esp, ""),
        f"📌 {so.mercado}: {so.lado}",
        f"🏷️ {so.odd:.2f}".replace(".", ",") + (f" (normal {so.odd_normal:.2f})".replace(".", ",") if so.odd_normal else "")
        + (f" · justa {so.justa:.2f}".replace(".", ",") if so.justa else ""),
        f"🏆 {so.liga}" if so.liga else ""] if x)
    # 22/12 (dono): "nunca pegue apostas em NHL dessas aumentadas. nenhuma."
    if re.search(r"\bNHL\b|🏒", f"{so.liga} {so.texto_original}") or re.search(r"\bnhl\b|hoquei|hockey", norm(so.liga or "")):
        await avisar(f"🏒 NHL — regra do dono: não pego superodd de NHL:\n{titulo}" + links(so))
        return
    # 23/12 (dono): "NÃO PEGA nenhuma aposta superodd em basquete. pega só em futebol, até eu mandar."
    # Vale enquanto existir /opt/robo/super_so_futebol.txt (apagar o arquivo = volta a pegar tudo).
    if (PASTA_ROBO / "super_so_futebol.txt").exists():
        linha_jogo = next((l for l in (so.texto_original or "").splitlines() if so.jogo and so.jogo[:12] in l), "")
        futebol = "⚽" in linha_jogo or ("⚽" in (so.texto_original or "") and "🏀" not in (so.texto_original or ""))
        # 23/12 (dono: "pode liberar o basquete, mas SÓ NESSAS SUPERODDS que fizemos a conta"): lista casa|seleção
        try:
            _lib = [l.split("|", 1) for l in (PASTA_ROBO / "super_libera.txt").read_text(encoding="utf-8").splitlines() if "|" in l]
        except Exception:
            _lib = []
        _t = so.texto_original or ""
        liberada = any(f"Super Odd · {c.strip()}" in _t and sel.strip() in _t for c, sel in _lib)
        if not futebol and not liberada:
            await avisar(f"🚫 Só futebol (regra do dono) — não peguei:\n{titulo}" + links(so))
            return
    casa_cfg = config.CASAS.get(nome_casa)
    if not casa_cfg:
        await avisar(f"⚠️ Casa \"{nome_casa}\" não está no CASAS do config.py — pulei:\n{titulo}")
        return
    if not casa_cfg["ativa"]:
        await avisar(f"⚠️ Casa \"{nome_casa}\" está com ativa False no config.py — pulei:\n{titulo}")
        return
    trava = travas_aposta.setdefault(f"{norm(so.jogo)}|{norm(so.lado)}", asyncio.Lock())
    async with trava:
        await distribuir(so, nome_casa, casa_cfg, titulo)


def links(so):
    """21/12 (dono): link para o post original no Envios Cúpula (e para o jogo na casa), para clicar e apostar."""
    l = [f"📌 Post: https://t.me/c/{str(abs(config.GRUPOS[0]))[3:]}/{so.msg_id}"] if so.msg_id else []
    if so.link:
        l.append(f"🔗 {so.casa}: {so.link}")
    return "\n" + "\n".join(l) if l else ""


async def curtir(msg_id, chat=None):
    """22/12 (dono: "pq não tem like na bet"): dá o 👍 e CONFERE que ficou (tenta até 3 vezes)."""
    peer = chat or config.GRUPOS[0]
    for i in range(3):
        await client(functions.messages.SendReactionRequest(
            peer=peer, msg_id=msg_id, reaction=[types.ReactionEmoji(emoticon="👍")]))
        await asyncio.sleep(2 + 2 * i)
        try:
            m = await client.get_messages(peer, ids=msg_id)
            rs = m.reactions.results if m and m.reactions else []
            if any(getattr(x.reaction, "emoticon", "") == "👍" and x.chosen_order is not None for x in rs):
                return
        except Exception as erro:
            print("conferir 👍:", repr(erro))
            return
    raise RuntimeError("o 👍 não ficou no post")


def somar_gasto(chave, valor, real):
    if real:
        e = carregar_estado()
        e.setdefault("gasto", {})[chave] = round(e.get("gasto", {}).get(chave, 0) + valor, 2)
        salvar_estado(e)
    else:
        simulado[chave] = round(simulado.get(chave, 0) + valor, 2)


async def distribuir(so, nome_casa, casa_cfg, titulo):
    """Divide a superodd entre as contas da casa até fechar o "Vale X%", sem nunca passar dele."""
    por_conta = plataforma.calcular_stake(so, config.POR_CONTA)
    real = casa_cfg.get("modo", config.MODO) == "real" and config.MODO == "real"
    if so.justa is None:   # 21/12 (dono): sem a justa não aposta, só avisa
        await avisar(f"🚫 Sem justa — não peguei (se quiser, faça na mão):\n{titulo}" + links(so))
        return
    if so.vale_pct is None:
        await avisar(f"⚠️ O post não diz quanto vale — não peguei:\n{titulo}" + links(so))
        return
    try:
        tr = await track_link.consultar(so.msg_id)
    except Exception as erro:
        tr = None
        print("Track:", repr(erro))
    if real and not (tr and tr["achei"]):
        await avisar(f"⚠️ Não consegui conferir no Track o que você já pegou — por segurança não peguei:\n{titulo}" + links(so))
        return
    chave = (tr or {}).get("mesma") or f"{norm(so.jogo)}|{norm(so.mercado)}|{norm(so.lado)}"
    # o que o próprio bot pegou entra pelo registro dele (gasto); do Track sai a parte que o bot marcou lá
    ja_track = ((tr or {}).get("ja") or 0) - ((tr or {}).get("robo") or 0)
    ja = ja_track + (carregar_estado().get("gasto", {}) if real else simulado).get(chave, 0)
    n, alvo, falta = track_link.quantas_contas(so.vale_pct, ja, por_conta)
    if n < 1:
        await avisar(f"☑️ {titulo}\nVale {so.vale_pct}% = R$ {alvo:.0f}; já pego R$ {ja:.0f}. "
                     f"{'Fechado' if falta < 0.01 else f'Faltam R$ {falta:.2f}, menos que 1 conta de R$ {por_conta:.0f}'}: não peguei mais." + links(so))
        return
    usadas = set((tr or {}).get("usadas") or [])
    ativas = set(tr["ativas"]) if tr else None
    fila_contas = [c for c in contas() if nome_casa in c["track"] and c["track"][nome_casa] not in usadas
                   and (ativas is None or c["track"][nome_casa] in ativas)]
    feitas, linhas, marcar, valor_marcar = 0, [], [], 0.0
    if not fila_contas:
        linhas.append("🚫 todas as contas dessa casa já pegaram essa aposta" if usadas else "🚫 nenhuma conta ativa nessa casa")
    while feitas < n and fila_contas:
        # só dispara o que falta: mesmo se todas entrarem, fecha exatamente em n
        vez, fila_contas = fila_contas[:n - feitas], fila_contas[n - feitas:]
        rs = await asyncio.gather(*(conta_travada(so, c, nome_casa, casa_cfg, por_conta, titulo) for c in vez))
        for c, (conta_como_feita, txt) in zip(vez, rs):
            linhas.append(f"{txt}")
            if conta_como_feita:
                feitas += 1
                # 21/12: casa com limite menor (Golden Boost R$30): vale o que entrou de verdade
                ml = re.search(r"limite da casa: R\$ ([\d.]+)", txt)
                v = float(ml.group(1)) if ml else por_conta
                somar_gasto(chave, v, real)
                marcar.append(c["track"][nome_casa])
                valor_marcar += v
    sobra = round(alvo - ja - feitas * por_conta, 2)
    track_ok = ""
    if marcar and real:
        try:
            await track_link.marcar(so.msg_id, so.casa, marcar,
                                    valor=valor_marcar if valor_marcar < len(marcar) * por_conta - 0.01 else None)
            track_ok = f"\n📒 Marquei no Track: {len(marcar)} conta{'s' if len(marcar) > 1 else ''}"
            try:   # 21/12 (dono): 👍 no post do Envios = "peguei". Só DEPOIS do Track confirmar (o 👍 cria aposta)
                await curtir(so.msg_id)
                track_ok += " · 👍 no post"
            except Exception as erro:
                track_ok += f"\n⚠️ Não consegui dar o 👍 no post ({type(erro).__name__})"
        except Exception as erro:
            track_ok = (f"\n⚠️ NÃO consegui marcar no Track ({erro}) — confira no Track (ele pode marcar sozinho em alguns minutos) e marque à mão se faltar: {len(marcar)} contas. "
                        f"Não dei o 👍 (ele criaria a aposta com todas as contas)")
    elif marcar:
        track_ok = f"\n📒 (teste: no real eu marcaria {len(marcar)} conta{'s' if len(marcar) > 1 else ''} no Track)"
    await avisar(f"{'✅' if real else '🧪 TESTE'} {titulo}\nVale {so.vale_pct}% = R$ {alvo:.0f}"
                 + (f" · já tinha R$ {ja:.0f}" if ja else "") + f" → {n} conta{'s' if n > 1 else ''} de R$ {por_conta:.0f}\n"
                 + "\n".join(linhas) + f"\n{feitas} de {n} contas · R$ {feitas * por_conta:.0f}"
                 + (f"\n👉 Faltam R$ {sobra:.2f} para fechar (com você)" if sobra > 0.01 else f" · arredondei para cima (+R$ {-sobra:.0f})" if sobra < -0.01 else " · fechou certinho")
                 + ("" if tr and tr["achei"] else "\n(não achei no Track: usei só o valor do post)") + track_ok + links(so))


async def conta_travada(so, conta, nome_casa, *args):
    async with travas_conta.setdefault((conta["nome"], nome_casa), asyncio.Lock()):
        return await processar_conta(so, conta, nome_casa, *args)


async def processar_conta(so, conta, nome_casa, casa_cfg, stake, titulo):
    """(conta como feita?, texto do resumo). Na dúvida se entrou, conta como feita: nunca aposta a mais."""
    nome = conta["nome"]
    if f"{nome}/{nome_casa}" in pausadas:
        return False, f"💸 {nome}: pausada (sem saldo)"
    chave = chave_conta(so, conta)
    e = carregar_estado()
    if chave in e["feitas"]:
        return False, f"↩️ {nome}: já tinha pego"
    c = e["por_casa"].get(f"{nome}/{so.casa}", {"n": 0, "valor": 0.0})
    if c["n"] >= config.MAX_APOSTAS_DIA or c["valor"] + stake > config.MAX_VALOR_DIA:
        return False, f"🛑 {nome}: limite do dia"
    if not perfil_da_conta(nome).exists():
        return False, f"🔑 {nome}: falta fazer login"
    modo = "real" if config.MODO == "real" and (conta.get("modo") or casa_cfg.get("modo") or "real") == "real" else "teste"
    e["feitas"].append(chave)   # marca antes, para nunca apostar 2x (sem await desde a leitura)
    salvar_estado(e)
    try:
        pagina = await obter_pagina(nome, so.casa)
    except Exception as erro:
        desmarcar(chave)
        return False, f"❌ {nome}: não consegui abrir o navegador ({type(erro).__name__})"
    print(f"[{nome}] {titulo}")
    # 23/12 (dono: "não pegou nas casas que travou"): saldo antes (em outra aba, junto) para conferir depois se entrou
    t_antes = asyncio.create_task(_saldo_livre(nome, so.casa)) if modo == "real" else None
    limite = 240 if so.casa == "br365" else 120   # a BR365 é lenta (3 contas juntas passavam de 2 min)
    for tentativa in (1, 2):
        try:
            res = await asyncio.wait_for(plataforma.executar(pagina, so, casa_cfg["url_base"], modo, stake), timeout=limite)
            break
        except Exception as erro:
            try:
                await pagina.close()
            except Exception:
                pass
            paginas.pop((nome, so.casa), None)
            if modo != "real":
                desmarcar(chave)
                return False, f"❌ {nome}: {type(erro).__name__}"
            antes = None
            try:
                antes = await asyncio.wait_for(t_antes, 5) if t_antes else None
            except Exception:
                pass
            await asyncio.sleep(10)   # aposta que entrou no último segundo já desconta o saldo
            depois = await _saldo_livre(nome, so.casa)
            if antes is not None and depois is not None and depois > antes - 0.5:
                if tentativa == 1:   # não entrou: tenta de novo uma vez
                    print(f"[{nome}] travou e NÃO entrou (saldo {antes:.2f} -> {depois:.2f}): tentando de novo")
                    try:
                        pagina = await obter_pagina(nome, so.casa)
                    except Exception:
                        desmarcar(chave)
                        return False, f"❌ {nome}: travou e não entrou (saldo igual); não reabri o navegador"
                    t_antes = None
                    continue
                desmarcar(chave)
                return False, f"❌ {nome}: travou 2x e NÃO entrou (saldo igual R$ {depois:.2f})"
            if antes is not None and depois is not None and depois <= antes - stake + 1:
                return True, f"✅ {nome}: travou, mas entrou (saldo R$ {antes:.2f} → R$ {depois:.2f})"
            return True, f"⚠️ {nome}: travou — CONFIRA NA CASA se entrou (contei como feita)"
    registrar_csv(so, res, conta, modo)
    if modo == "real" and (res.ok or res.tentou_apostar):
        rodada["aposta"] = True
    if res.ok and modo == "real":
        e = carregar_estado()
        c = e["por_casa"].setdefault(f"{nome}/{so.casa}", {"n": 0, "valor": 0.0})
        c["n"] += 1
        c["valor"] += res.valor or 0
        salvar_estado(e)
        sd = ""
        try:   # 23/12 (dono: "sempre me mostrar o saldo das casas ao apostar, em TODAS")
            await pagina.wait_for_timeout(2000)
            v, _ = await plataforma.ler_saldo(pagina)
            if v is not None:
                sd = f" · 🏦 saldo R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            pass
        return True, f"✅ {nome}: R$ {res.valor:.2f} · ID {res.aposta_id or '?'}{sd}"
    if res.tentou_apostar:
        return True, f"⚠️ {nome}: {res.msg} (contei como feita)"
    desmarcar(chave)
    if res.ok:
        return True, f"🧪 {nome}: bilhete certo, R$ {res.valor:.2f}"
    if res.sem_login:
        return False, f"🔑 {nome}: não está logada"
    if res.sem_saldo:
        if modo == "real" and res.saldo is None:
            pausadas.add(f"{nome}/{nome_casa}")
        return False, f"💸 {nome}: {res.msg}"
    return False, f"❌ {nome}: {res.msg}"


async def main():
    global meu_id, client, pw
    client = TelegramClient(str(PASTA / "sessao_telegram"), int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    client.add_event_handler(nova_mensagem, events.NewMessage())
    client.add_event_handler(mensagem_editada, events.MessageEdited())
    await client.start()
    meu_id = (await client.get_me()).id
    async with async_playwright() as p:
        pw = p
        for conta in contas():
            if perfil_da_conta(conta["nome"]).exists():   # sem login ainda: não abre
                await abrir_navegador(conta["nome"])
        asyncio.create_task(trabalhador())
        asyncio.create_task(guardar_cookies())
        asyncio.create_task(faxina_abas())
        asyncio.create_task(vigia_saldos())
        asyncio.create_task(comandos_aut())
        import ev_autotracker   # 21/12: aba "Apostas EV+" do AutoTracker (conta principal)
        asyncio.create_task(ev_autotracker.laco(sys.modules[__name__]))
        import nba_ponte   # 22/12: avisos do modelo NBA (jogos da Ivibet) -> robô; TESTE até o dono mandar /nba real
        asyncio.create_task(nba_ponte.laco(sys.modules[__name__]))
        import chasing_ponte   # 24/12: Chimpa Chasing com odd maior na Ivibet (fila do bot da Cúpula)
        asyncio.create_task(chasing_ponte.laco(sys.modules[__name__]))
        import at_login   # 25/12: entra de novo no AutoTracker sozinho todo dia (token de 24 h)
        asyncio.create_task(at_login.laco(sys.modules[__name__]))
        import victor_ponte   # 25/12: painel do Victor (props de NBA na Bota Ficha)
        asyncio.create_task(victor_ponte.laco(sys.modules[__name__]))
        import lemos_bk   # 28/12: tips do Lemos (Futamina/Giro Certo) -> Betako
        asyncio.create_task(lemos_bk.laco(sys.modules[__name__]))
        import robo_saude   # 28/12: painel "Saúde do robô" do Track (/opt/cupula/robo_saude.json a cada minuto)
        asyncio.create_task(robo_saude.laco(sys.modules[__name__]))
        import coco_ponte   # 23/12: tips da CocoBet do Águas e do Caçador Futebol
        asyncio.create_task(coco_ponte.laco(sys.modules[__name__]))
        asyncio.create_task(coco_ponte.vigia_login(sys.modules[__name__]))   # 24/12: mantém o login e avisa se cair
        import onewin_ponte   # 26/12: tips da 1win do Águas e do Caçador Futebol (começa em TESTE)
        asyncio.create_task(onewin_ponte.laco(sys.modules[__name__]))
        import tips_1win   # 29/12: tips da 1win do Padovan e do Lemos (R$100/u, começa em TESTE: /p1win real)
        asyncio.create_task(tips_1win.laco(sys.modules[__name__]))
        from casas import jogada7 as J7   # 29/12: Turbinadas da Jogada7 = só aviso no AUTOMAÇÃO (dono pega na mão)
        asyncio.create_task(J7.laco_turbinadas(sys.modules[__name__]))
        import bullsw_ponte   # 26/12: odds turbinadas da Bullsw do Águas e do Caçador Futebol (começa em TESTE)
        asyncio.create_task(bullsw_ponte.laco(sys.modules[__name__]))
        import copawin_ponte   # 26/12: CopaWin (autorizado pelo diretor; pelo proxy do dono), começa em TESTE
        asyncio.create_task(copawin_ponte.laco(sys.modules[__name__]))
        import br365_ponte   # 28/12: tips de mercado normal do Peixe na BR365 (conta principal), começa em TESTE
        asyncio.create_task(br365_ponte.laco(sys.modules[__name__]))
        import espn_live   # 22/12: placar ao vivo da NBA (ESPN) a cada 5 s para o live do servidor
        pass  # 23/12: a ESPN dá 403 no servidor; o placar vem do PC (espn_pc.py, tarefa "Cupula - Placar ESPN")
        await avisar(f"🤖 Bot iniciado · modo {config.MODO.upper()} · casas: "
                     + ", ".join(k for k, v in config.CASAS.items() if v["ativa"])
                     + f"\nContas: {', '.join(c['nome'] for c in contas())}")
        if getattr(config, "PROCESSAR_ULTIMAS_AO_INICIAR", 0):
            await processar_ultimas(config.PROCESSAR_ULTIMAS_AO_INICIAR)
        print("Bot rodando. Ctrl+C para sair.")
        await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
