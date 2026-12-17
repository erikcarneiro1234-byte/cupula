"""Integração local. Só transmite a casa e o número do evento."""
import asyncio, json, os, re, struct, sys, time, threading, sqlite3
from pathlib import Path
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent
LOCAL = Path(os.environ["LOCALAPPDATA"]) / "CupulaAbas"
SESSAO = LOCAL / "telegram.bin"
CASAS = {"99play": ["99play.io","99play.me"], "br365":["br365.io"],
         "velvetspin":["velvetspin.io","velvetspin.fun"], "betou":["betou.fun"],
         "betaro":["betarobet.com"], "trunfobet":["trunfopt.com"]}
DOMINIOS = {d: c for c, lista in CASAS.items() for d in lista}
TOPICO = 53


def evento(link):
    try:
        u = urlsplit(link)
        host = u.netloc.lower().removeprefix("www.")
        m = re.fullmatch(r"/(?:sport/[0-9]+/(?:category/[0-9]+/championship/[0-9]+/)?)?event/([0-9]{1,16})/?", u.fragment)
        if u.scheme == "https" and host in DOMINIOS and u.path.rstrip("/") == "/sports" and m:
            return DOMINIOS[host], m[1], host
    except (ValueError, TypeError, AttributeError):
        pass


def confere(msg, grupo, bot, alvo):
    r = msg.reply_to
    if (msg.chat_id != grupo or msg.sender_id != bot or msg.fwd_from or not r
            or (r.reply_to_top_id or r.reply_to_msg_id) != TOPICO):
        return False
    if not 0 <= time.time() - msg.date.timestamp() <= 86400:
        return False
    cab = msg.raw_text.splitlines()[0] if msg.raw_text else ""
    if not cab.startswith("🔥 Super Odd · "):
        return False
    casa = cab.split(" · ")[1].replace(" ", "").lower()
    if casa != alvo[0]:
        return False
    return any((evento(getattr(e, "url", "")) or ())[:2] == alvo[:2] for e in msg.entities or [])


async def telegram(alvo=None):
    import win32crypt
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.errors import SessionPasswordNeededError
    from getpass import getpass
    from dotenv import dotenv_values
    raiz = BASE.parent
    grupo = int(re.search(r"^GRUPO = (-100[0-9]+)", (raiz/"cupula.py").read_text(encoding="utf8"), re.M)[1])
    cfg = dotenv_values(raiz/".env", interpolate=False)
    from telethon.tl.types import InputPeerChannel
    from telethon.utils import resolve_id
    salvo = json.loads(win32crypt.CryptUnprotectData(SESSAO.read_bytes(),None,None,None,1)[1]) if SESSAO.exists() else {}
    sess = StringSession(salvo.get("sessao", ""))
    cli = TelegramClient(sess, int(cfg["TG_API_ID"]), cfg["TG_API_HASH"], receive_updates=False,
                         device_model="Abas locais", flood_sleep_threshold=0, request_retries=1)
    del cfg
    await cli.connect()
    try:
        if not await cli.is_user_authorized():
            if alvo or not sys.stdin.isatty():
                return False
            numero = getpass("Telefone da sua conta Telegram com +55 e DDD (oculto): ").strip()
            await cli.send_code_request(numero)
            try:
                await cli.sign_in(numero, getpass("Código recebido no Telegram (oculto): ").strip())
            except SessionPasswordNeededError:
                await cli.sign_in(password=getpass("Senha de duas etapas (oculta): "))
        if alvo is None:
            peer = None
            async for dialogo in cli.iter_dialogs(limit=300, ignore_migrated=True):
                if dialogo.id == grupo:
                    peer = dialogo.input_entity
                    break
            if not peer:
                print("Grupo não encontrado nesta conta.")
                return False
            bot = await cli.get_entity("CupulaTips_Bot")
            if not bot.bot:
                return False
            salvo = dict(sessao=sess.save(), grupo=grupo, acesso=peer.access_hash, bot=bot.id)
        else:
            if salvo["grupo"] != grupo:
                return False
            peer = InputPeerChannel(resolve_id(grupo)[0], salvo["acesso"])
        async for msg in cli.iter_messages(peer, reply_to=TOPICO, limit=100):
            if alvo is None:
                protegido = win32crypt.CryptProtectData(json.dumps(salvo).encode(),"Abas",None,None,None,1)
                SESSAO.write_bytes(protegido)
                print("Envios Cúpula acessível. Login salvo com proteção do Windows.")
                return True
            if confere(msg, grupo, salvo["bot"], alvo):
                return True
        return False
    finally:
        await cli.disconnect()


def enviar(obj):
    b = json.dumps(obj).encode()
    sys.stdout.buffer.write(struct.pack("<I",len(b))+b)
    sys.stdout.buffer.flush()


def receber():
    raw = sys.stdin.buffer.read(4)
    if len(raw)!=4:
        raise EOFError
    n = struct.unpack("<I",raw)[0]
    if not 0 < n <= 2048:
        raise ValueError
    return json.loads(sys.stdin.buffer.read(n))


def endereco(alvo, link):
    casa, numero, host = alvo
    if casa=="trunfobet" and evento(link)==alvo:
        u=urlsplit(link)
        busca="?bt-path=%2Fbets" if u.query.lower() in ("bt-path=%2fbets","bt-path=/bets") else ""
        return f"https://{host}/sports{busca}#{u.fragment}"
    return f"https://{host}/sports#/event/{numero}"


def publicar(db, alvo, link=""):
    casa, numero, host = alvo
    with db:
        db.execute("DELETE FROM avisos WHERE momento < ?",(time.time()-90,))
        if casa=="trunfobet":
            db.execute("CREATE TABLE IF NOT EXISTS rotas_trunfo(numero PRIMARY KEY,rota)")
            db.execute("DELETE FROM rotas_trunfo WHERE numero NOT IN (SELECT numero FROM avisos WHERE casa='trunfobet')")
            db.execute("INSERT OR REPLACE INTO rotas_trunfo VALUES(?,?)",(numero,endereco(alvo,link)))
        db.execute("INSERT OR IGNORE INTO avisos VALUES(?,?,?,?)",(casa,numero,host,time.time()))


def marcar(db, alvo, marca, instante):
    casa, numero, host = alvo
    if (DOMINIOS.get(host)!=casa or not re.fullmatch("[0-9]{1,16}",numero)
            or not re.fullmatch(r"(?:[a-f0-9]{64})?",marca)):
        return False
    chave = numero if casa=="99play" else casa+":"+numero
    with db:
        db.execute("DELETE FROM marcas WHERE instante < ?", (time.time()-900,))
        db.execute("""INSERT INTO marcas VALUES(?,?,?) ON CONFLICT(numero) DO UPDATE SET
                   marca=excluded.marca, instante=excluded.instante WHERE excluded.instante>marcas.instante""",
                   (chave,marca,instante))
    return True


def iniciar():
    LOCAL.mkdir(exist_ok=True)
    if sys.argv[1:] == ["--login"]:
        if not asyncio.run(telegram()):
            print("Não foi possível validar o tópico.")
            input("Enter para fechar.")
        return
    perfis = json.loads((LOCAL/"origens.json").read_text())
    papel = perfis[sys.argv[1]]
    db = sqlite3.connect(LOCAL/"fila.db")
    db.execute("CREATE TABLE IF NOT EXISTS avisos(casa,numero,host,momento,PRIMARY KEY(casa,numero))")
    db.execute("CREATE TABLE IF NOT EXISTS marcas(numero PRIMARY KEY,marca,instante)")
    if papel == "Erik":
        pedido = receber()
        alvo = evento(pedido.get("url"))
        if not alvo or not SESSAO.exists():
            enviar({"status":"login" if alvo else "ignorado"})
            return
        if "marca" in pedido:
            instante = pedido["instante"]/1000
            if abs(time.time()-instante)>60:
                return
            recente = db.execute("SELECT 1 FROM avisos WHERE casa=? AND numero=? AND momento>?",
                                 (*alvo[:2], time.time()-900)).fetchone()
            if pedido["marca"] and not recente and not asyncio.run(asyncio.wait_for(telegram(alvo),20)):
                enviar({"status":"sem aviso"})
                return
            enviar({"status":"ok" if marcar(db,alvo,pedido["marca"],instante) else "erro"})
        elif asyncio.run(asyncio.wait_for(telegram(alvo), 20)):
            publicar(db,alvo,pedido["url"])
            enviar({"status":"ok"})
        else:
            enviar({"status":"sem aviso"})
        return
    fim = threading.Event()
    def aguardar():
        try:
            sys.stdin.buffer.read(1)
        finally:
            fim.set()
    threading.Thread(target=aguardar,daemon=True).start()
    inicio = time.time()-15
    vistas = {}
    enviar({"pronto":True})
    while not fim.wait(.4):
        for numero, marca, instante in db.execute("SELECT * FROM marcas WHERE instante>?",(time.time()-900,)).fetchall():
            if vistas.get(numero) != instante:
                vistas[numero] = instante
                chave = numero if ":" in numero else "99play:"+numero
                enviar({"key":chave,"marca":marca,"ate":int((instante+900)*1000)})
        for casa, numero, host, t in db.execute("SELECT * FROM avisos WHERE momento>? ORDER BY momento",(inicio,)).fetchall():
            inicio = t
            if time.time()-t < 15 and DOMINIOS.get(host)==casa and re.fullmatch("[0-9]{1,16}",numero):
                rota=""
                if casa=="trunfobet":
                    linha=db.execute("SELECT rota FROM rotas_trunfo WHERE numero=?",(numero,)).fetchone()
                    rota=linha[0] if linha else ""
                enviar({"url":endereco((casa,numero,host),rota)})


if __name__ == "__main__":
    try:
        iniciar()
    except Exception as erro:
        if sys.argv[1:] == ["--login"]:
            print("Não foi possível concluir:",type(erro).__name__)
            input("Enter para fechar.")
        else:
            try:
                enviar({"status":"erro"})
            except Exception:
                pass
