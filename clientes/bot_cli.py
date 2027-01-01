"""29/12/2026 (dono: "cada cliente precisa ter um menu desses aqui, pra ele ativar e desativar a casa que ele quiser"):
bot da Cúpula Auto (@Cupulauto_bot; token em /opt/clientes/bot_cliente.json, 600). O cliente liga o bot pelo painel
(link t.me/Cupulauto_bot?start=<código de uso único>) e a partir daí:
- recebe cada aposta do robô dele (avisar(), chamado pelo robo_cli);
- /menu: botões na mensagem com as casas conectadas (🟢 ligada / ⚪ desligada = a mesma chave do painel), pausar/voltar o
  robô e o resumo de hoje.
Serviço: cupula-clientes-bot (/opt/robo/venv/bin/python /opt/clientes/bot_cli.py)."""
import hashlib
import json
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import perdidas as PD   # 01/01: tips que chegaram com o robô pausado

PASTA = Path("/opt/clientes")
DB = PASTA / "clientes.db"
BRT = timezone(timedelta(hours=-3))
ON, OFF = "🟢", "⚪"
SUPORTE = ("💬 Dúvida, feedback ou viu algo diferente? Fale com o suporte no privado do Telegram: @Erikkkke "
           "(https://t.me/Erikkkke). Atendemos pelo menos 15 horas por dia.")
NOME = {"cocobet": "🥥 CocoBet", "botaficha": "🦅 Bota Ficha", "1win": "🟠 1win", "bullsw": "🐂 Bullsw", "copawin": "🏆 CopaWin",
        "br365": "🟣 BR365", "99play": "🟣 99play", "betou": "🔵 Betou", "ivibet": "🟢 Ivibet", "betako": "🟡 Betako",
        "luckvolt": "🍀 LuckVolt", "cloudbet": "☁️ Cloudbet", "golazo": "🟦 Golazo", "kalshi": "🎲 Kalshi",
        "chutedasorte": "🍀 Chute da Sorte"}


def _token():
    return json.loads((PASTA / "bot_cliente.json").read_text(encoding="utf-8"))["token"]


def tg(metodo, **dados):
    return requests.post(f"https://api.telegram.org/bot{_token()}/{metodo}", json=dados, timeout=40).json()


def db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c


def criar():
    with db() as c:
        for col in ("tg_chat text", "bot_cod text"):
            try:
                c.execute(f"alter table clientes add column {col}")
            except sqlite3.OperationalError:
                pass
        c.execute("create table if not exists entradas(cod text primary key, cliente integer, vence real)")
        c.execute("create table if not exists sessoes(chave text primary key, cliente integer, criado real)")


def cliente_do_chat(chat):
    with db() as c:
        r = c.execute("select * from clientes where tg_chat=?", (str(chat),)).fetchone()
    return dict(r) if r else None


def avisar(cid, texto, silencioso=False, responder=None, botoes=None):
    """manda no Telegram do cliente (se ele ligou o bot). Nunca levanta erro. -> id da mensagem (ou None).
    30/12: responder=id -> sai como resposta àquela mensagem (ex.: "entrou" respondendo o aviso "CONFIRA NA CASA")."""
    try:
        with db() as c:
            r = c.execute("select tg_chat from clientes where id=?", (cid,)).fetchone()
        if r and r["tg_chat"]:
            extra = {"reply_parameters": {"message_id": int(responder), "allow_sending_without_reply": True}} if responder else {}
            if botoes:   # 01/01: a lista das tips da pausa
                extra["reply_markup"] = {"inline_keyboard": botoes}
            j = tg("sendMessage", chat_id=int(r["tg_chat"]), text=texto[:4000], parse_mode="HTML", disable_web_page_preview=True,
                   disable_notification=bool(silencioso), **extra)
            return ((j or {}).get("result") or {}).get("message_id")
    except Exception as e:
        print("bot avisar:", repr(e)[:150], flush=True)
    return None


PAINEL_URL = "https://150-230-229-46.sslip.io/cliente/"
ENTRADA_MIN = 10


def codigo_entrada(cid):
    """30/12 (Bika: no celular não tem como entrar sem o link): código de uso único, vale 10 min; guarda só o sha256."""
    cod = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(8))
    with db() as c:
        c.execute("delete from entradas where cliente=? or vence<?", (cid, time.time()))
        c.execute("insert into entradas values(?,?,?)", (hashlib.sha256(cod.encode()).hexdigest(), cid, time.time() + ENTRADA_MIN * 60))
    return cod


def mandar_entrada(cli):
    cod = codigo_entrada(cli["id"])
    return tg("sendMessage", chat_id=int(cli["tg_chat"]), parse_mode="HTML", disable_web_page_preview=True, protect_content=True,
              text=f"🔑 <b>Entrar no painel</b>\n\nO seu código: <code>{cod[:4]}-{cod[4:]}</code>\n\n• Digite ele na página de entrada do painel, no Safari ou no Chrome; ou\n"
                   f"• toque no botão abaixo para abrir já dentro.\n\nVale {ENTRADA_MIN} minutos e serve uma vez só. Não passe para ninguém: quem tem o código entra na sua conta.",
              reply_markup={"inline_keyboard": [[{"text": "Abrir o painel", "url": f"{PAINEL_URL}#entrar={cod}"}]]})


def _cfg(cli):
    return json.loads(cli.get("config") or "{}")


def _casas(cid, admin):
    with db() as c:
        rs = [dict(r) for r in c.execute("select * from casas where cliente=? and estado='ok'", (cid,))]
    return [r for r in rs if r.get("liberada") or admin]


def _hoje(cid):
    d0 = datetime.now(BRT).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    with db() as c:
        rs = [dict(r) for r in c.execute("select status, valor, resultado, lucro from apostas where cliente=? and quando>=?", (cid, d0))]
    feitas = [r for r in rs if r["status"] in ("feita", "teste")]
    luc = sum(r["lucro"] or 0 for r in feitas)
    return f"{len(feitas)} apostas · R$ {sum(r['valor'] or 0 for r in feitas):.2f} · lucro R$ {luc:.2f}".replace(".", ",")


def _texto(cli, aviso=""):
    cf = _cfg(cli)
    modo = "🟢 REAL (aposta de verdade)" if cf.get("modo") == "real" else "🧪 TESTE (monta o bilhete, não aposta)"
    est = "⏸️ PAUSADO" if cf.get("pausado") else "▶️ rodando"
    return ((aviso + "\n\n") if aviso else "") + (f"🤖 <b>Cúpula Auto · {cli['nome']}</b>\nRobô: {est} · {modo}\n"
                                                   f"Hoje: {_hoje(cli['id'])}\n\n{ON} apostando nessa casa · {OFF} desligada\n"
                                                   "Toque numa casa para ligar/desligar.")


def _teclado(cli):
    cs = _casas(cli["id"], cli["admin"])
    bts = [{"text": f"{ON if r.get('ativa', 1) != 0 else OFF} {NOME.get(r['casa'], r['casa'])}", "callback_data": f"c:{r['casa']}"} for r in cs]
    linhas = [bts[i:i + 2] for i in range(0, len(bts), 2)]
    if not cs:
        linhas = [[{"text": "Nenhuma casa conectada: conecte no painel", "callback_data": "x"}]]
    pausado = _cfg(cli).get("pausado")
    linhas.append([{"text": "▶️ Voltar a apostar" if pausado else "⏸️ Pausar o robô", "callback_data": "p"},
                   {"text": "🔄 Atualizar", "callback_data": "x"}])
    linhas.append([{"text": "🔑 Entrar no painel neste aparelho", "callback_data": "e"}])
    return {"inline_keyboard": linhas}


def menu(cli, aviso=""):
    tg("sendMessage", chat_id=int(cli["tg_chat"]), text=_texto(cli, aviso), parse_mode="HTML", reply_markup=_teclado(cli))


def _evento(cid, texto):
    try:
        with db() as c:
            c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)", (time.time(), cid, texto))
    except Exception:
        pass


def toque_perdidas(cq, cli, d):
    _, sim, lote = (d.split(":") + ["", ""])[:3]
    if sim == "s" and _cfg(cli).get("pausado"):
        return tg("answerCallbackQuery", callback_query_id=cq["id"], text="O robô está pausado. Volte a apostar no /menu e toque aqui de novo.", show_alert=True)
    with db() as c:
        n = PD.responder(c, cli["id"], lote if lote.isdigit() else 0, sim == "s")
    tg("answerCallbackQuery", callback_query_id=cq["id"], text="" if n else "Essa lista já foi respondida")
    m = cq["message"]
    tg("editMessageReplyMarkup", chat_id=m["chat"]["id"], message_id=m["message_id"], reply_markup={"inline_keyboard": []})
    if n:
        _evento(cli["id"], f"lista da pausa: {'mandou pegar' if sim == 's' else 'deixou passar'} {n} tip(s)")
        tg("sendMessage", chat_id=m["chat"]["id"], text=(f"✅ Indo atrás {'dela' if n == 1 else f'das {n}'}, uma de cada vez. Te aviso o resultado de cada uma." if sim == "s"
                                                          else "👌 Deixei passar. Sigo só com as tips novas."))


def toque(cq):
    chat = (cq.get("message") or {}).get("chat", {}).get("id")
    cli = cliente_do_chat(chat)
    if not cli:
        return tg("answerCallbackQuery", callback_query_id=cq["id"], text="Ligue o bot pelo seu painel primeiro", show_alert=True)
    d, aviso = cq.get("data") or "", ""
    if d == "e":
        tg("answerCallbackQuery", callback_query_id=cq["id"])
        return mandar_entrada(cli)
    if d.startswith("g:"):   # 01/01: "Pegar" / "Deixar passar" da lista da pausa
        return toque_perdidas(cq, cli, d)
    if d.startswith("c:"):
        casa = d[2:]
        with db() as c:
            r = c.execute("select ativa from casas where cliente=? and casa=?", (cli["id"], casa)).fetchone()
            if r is not None:
                nova = 0 if (r["ativa"] if r["ativa"] is not None else 1) else 1
                c.execute("update casas set ativa=? where cliente=? and casa=?", (nova, cli["id"], casa))
                aviso = f"{ON if nova else OFF} <b>{NOME.get(casa, casa)}</b> {'LIGADA' if nova else 'DESLIGADA'}"
                _evento(cli["id"], f"{'ligou' if nova else 'desligou'} a {casa} pelo bot")
    elif d == "p":
        cf = _cfg(cli)
        cf["pausado"] = not cf.get("pausado")
        with db() as c:
            c.execute("update clientes set config=? where id=?", (json.dumps(cf), cli["id"]))
        aviso = "⏸️ Robô PAUSADO: não pega nenhuma aposta até você voltar." if cf["pausado"] else "▶️ Robô de volta: apostando."
        if PD.modo(cf) != "nao":
            aviso += " As tips que chegarem ficam guardadas: na volta eu vejo as que ainda dão." if cf["pausado"] else " Se chegou tip boa na pausa, já te mando."
        _evento(cli["id"], "pausou o robô pelo bot" if cf["pausado"] else "voltou o robô pelo bot")
    tg("answerCallbackQuery", callback_query_id=cq["id"])
    cli = cliente_do_chat(chat)
    r = tg("editMessageText", chat_id=chat, message_id=cq["message"]["message_id"], text=_texto(cli, aviso), parse_mode="HTML",
           reply_markup=_teclado(cli))
    if not r.get("ok") and "not modified" not in str(r.get("description")):
        menu(cli, aviso)


def mensagem(m):
    chat = m.get("chat", {}).get("id")
    if m.get("chat", {}).get("type") != "private":
        return
    t = (m.get("text") or "").strip()
    if t.startswith("/start"):
        cod = t.split(maxsplit=1)[1].strip() if len(t.split()) > 1 else ""
        if cod and cod != "entrar":
            with db() as c:
                r = c.execute("select id from clientes where bot_cod=?", (cod,)).fetchone()
                if r:
                    c.execute("update clientes set tg_chat=null where tg_chat=?", (str(chat),))
                    c.execute("update clientes set tg_chat=?, bot_cod=null where id=?", (str(chat), r["id"]))
            if r:
                _evento(r["id"], "ligou o bot do Telegram")
                return menu(cliente_do_chat(chat), "✅ Bot ligado! Aqui chegam as suas apostas, e no /menu você liga e desliga as casas.")
            return tg("sendMessage", chat_id=chat, text="Esse link já foi usado ou venceu. Abra o seu painel e toque em “Ligar o bot” de novo.")
    cli = cliente_do_chat(chat)
    if t.split(maxsplit=1)[:1] in (["/entrar"], ["/painel"]) or t.split() == ["/start", "entrar"]:   # botão da página de entrada
        if cli:
            return mandar_entrada(cli)
        return tg("sendMessage", chat_id=chat, disable_web_page_preview=True,
                  text="Este Telegram ainda não está ligado ao seu painel, então não consigo mandar o código.\n\n"
                       "Num aparelho em que o painel já abre, toque em “Ligar o bot do Telegram” na aba Início e volte aqui. "
                       f"Não tem nenhum? Peça um link novo ao suporte.\n\n{SUPORTE}")
    if not cli:
        return tg("sendMessage", chat_id=chat, text="Olá! Para usar o robô, abra o seu painel da Cúpula Auto e toque em “Ligar o bot do Telegram”."
                  f"\n\n{SUPORTE}", disable_web_page_preview=True)
    if t and not t.startswith("/"):   # 29/12 (dono): texto livre = cliente quer falar -> privado do dono
        return menu(cli, SUPORTE)
    menu(cli)


def main():
    criar()
    tg("setMyCommands", commands=[{"command": "menu", "description": "Suas casas, pausar o robô e o resumo de hoje"},
                                  {"command": "entrar", "description": "Entrar no painel neste aparelho"}])
    print("bot da Cúpula Auto ligado", flush=True)
    offset = None
    while True:
        try:
            r = tg("getUpdates", offset=offset, timeout=25, allowed_updates=["message", "callback_query"])
            for u in r.get("result") or []:
                offset = u["update_id"] + 1
                try:
                    if "callback_query" in u:
                        threading.Thread(target=toque, args=(u["callback_query"],), daemon=True).start()
                    elif "message" in u:
                        mensagem(u["message"])
                except Exception as e:
                    print("bot:", repr(e)[:200], flush=True)
            if not r.get("ok"):
                print("getUpdates:", r.get("description"), flush=True)
                time.sleep(15)
        except Exception as e:
            print("bot laço:", repr(e)[:200], flush=True)
            time.sleep(15)


if __name__ == "__main__":
    main()
