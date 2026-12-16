"""Canal privado do PC. Credencial protegida pelo Windows por usuário."""
import os
import json
import win32api
import win32event
import win32crypt
import getpass
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

import requests

LOCAL = Path(os.environ["LOCALAPPDATA"]) / "CentralErikAI"
PERFIL = LOCAL / "perfil.bin"
BOT = "CentralErikAI_bot"


def proteger(token, dono, pasta, destino=PERFIL):
    dados = json.dumps([token, dono, pasta.name]).encode()
    blob = win32crypt.CryptProtectData(dados, "CentralErikAI", None, None, None, 1)
    destino.parent.mkdir(exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(destino)


def carregar(origem=PERFIL):
    dados = win32crypt.CryptUnprotectData(origem.read_bytes(), None, None, None, 1)[1]
    token, dono, nome = json.loads(dados)
    if not re.fullmatch("entrada-[0-9a-f]{8}", nome) or type(dono) is not int or dono <= 0:
        raise ValueError()
    return token, dono, Path(__file__).resolve().parent / "estado" / nome


def instalar():
    import win32com.client
    shell = win32com.client.Dispatch("WScript.Shell")
    caminho = Path(shell.SpecialFolders("Startup")) / "CentralErikAI.lnk"
    atalho = shell.CreateShortcut(str(caminho))
    exe = Path(sys.executable).with_name("pythonw.exe")
    args = f'-B "{Path(__file__).resolve()}" --auto'
    if caminho.exists() and (Path(atalho.TargetPath) != exe or atalho.Arguments != args):
        raise RuntimeError("Atalho já utilizado")
    atalho.TargetPath = str(exe)
    atalho.Arguments = args
    atalho.WorkingDirectory = str(Path(__file__).resolve().parent.parent)
    atalho.Save()
    assert shell.CreateShortcut(str(caminho)).Arguments == args
    print("Inicialização registrada.")

MENU = ("/status — verificar PC\n/arquivos — listar anexos recebidos nesta sessão\n"
        "/guardar — legenda para foto, PDF, imagem ou TXT até 5 MB\n"
        "/codex texto ou /claude texto — análise textual pela ponte\n"
        "/revisar texto — revisão pelo Codex\n/sair — encerrar")


def privado(m):
    usuario = m.get("from", {})
    chat = m.get("chat", {})
    return (chat.get("type") == "private" and usuario.get("id") == chat.get("id")
            and usuario.get("id", 0) > 0 and not usuario.get("is_bot", True)
            and not any(k in m for k in ("forward_origin", "via_bot", "sender_chat", "forward_date")))


def responder(m, pasta, baixar):
    texto = (m.get("text") or m.get("caption") or "").strip()
    comando, _, pedido = texto.partition(" ")
    if comando == "/status":
        return "PC conectado. Canal privado ativo."
    if comando == "/arquivos":
        return "\n".join(sorted(x.name for x in pasta.iterdir()))[:3000] or "Nenhum anexo."
    if comando == "/guardar":
        item = (m.get("photo") or [m.get("document") or {}])[-1]
        ext = {"application/pdf": ".pdf", "text/plain": ".txt", "image/jpeg": ".jpg",
               "image/png": ".png"}.get(item.get("mime_type")) if not m.get("photo") else ".jpg"
        if not ext or not 0 < item.get("file_size", 0) <= 5000000:
            return "Formato ou tamanho não permitido."
        if sum(x.stat().st_size for x in pasta.iterdir()) + item["file_size"] > 50000000:
            return "Limite de anexos da sessão atingido."
        dados = baixar(item["file_id"])
        if len(dados) != item["file_size"]:
            return "Anexo incompleto."
        nome = str(int(m["message_id"])) + ext
        with (pasta / nome).open("xb") as f:
            f.write(dados)
        return "Salvo no PC em " + pasta.name + "/" + nome
    if comando in ("/codex", "/claude", "/revisar") and pedido:
        autor = "codex" if comando == "/claude" else "claude"
        modo = "revisar" if comando == "/revisar" else "delegar"
        if len(pedido) > 1200 or not pedido.isprintable():
            return "Use uma linha com até 1200 caracteres."
        ident = "tg-" + pasta.name + "-" + str(int(m["message_id"]))
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).with_name("ponte.py")),
                            autor, modo, ident, pedido], capture_output=True, timeout=115)
        if p.returncode:
            return "Pedido bloqueado ou indisponível. Confira a franquia e o painel local."
        return p.stdout.decode("utf8").strip()[:1700]
    return MENU


def main(auto):
    if auto:
        token, dono, pasta = carregar()
    else:
        if not sys.stdin.isatty() or PERFIL.exists():
            return
        print("1. Envie /sair no privado de @" + BOT + " e aguarde a janela antiga parar.")
        token = getpass.getpass("2. Cole o token desse bot aqui (oculto) e pressione Enter: ").strip()
        if not re.fullmatch(r"\d+:[\w-]{25,}", token):
            print("Formato inválido.")
            return
        dono = None
        pasta = Path(__file__).resolve().parent / "estado" / ("entrada-" + secrets.token_hex(4))
    http = requests.Session()
    http.trust_env = False

    def api(metodo, **params):
        r = http.post("https://api.telegram.org/bot" + token + "/" + metodo,
                      json=params, timeout=(6, 38), allow_redirects=False)
        r.raise_for_status()
        return r.json()["result"]

    def baixar(fid):
        caminho = api("getFile", file_id=fid)["file_path"]
        with http.get("https://api.telegram.org/file/bot" + token + "/" + caminho,
                      timeout=20, stream=True, allow_redirects=False) as r:
            r.raise_for_status()
            return r.raw.read(5000001)

    nome = api("getMe")["username"]
    if nome.casefold() != BOT.casefold() or api("getWebhookInfo")["url"]:
        print("Bot diferente ou já utilizado.")
        return
    if not auto:
        codigo = secrets.token_hex(8)
        print("3. Em até 5 minutos envie no privado de @" + nome + ": /start " + codigo)
    else:
        pasta.mkdir(parents=True, exist_ok=True)
    inicio = time.time()
    offset = 0
    while dono or time.time() - inicio < 300:
        for u in api("getUpdates", offset=offset, timeout=20, allowed_updates=["message"]):
            offset = u["update_id"] + 1
            m = u.get("message", {})
            if not privado(m) or m.get("date", 0) < int(inicio):
                continue
            uid = m["from"]["id"]
            if not dono:
                if time.time() - inicio >= 300 or m.get("text") != "/start " + codigo:
                    continue
                dono = uid
                pasta.mkdir(parents=True)
                proteger(token, dono, pasta)
                print("Vínculo salvo. Iniciando em segundo plano.")
                try:
                    api("sendMessage", chat_id=dono, text="Vínculo salvo no Windows. Teste com /status.")
                finally:
                    return
            elif uid != dono:
                continue
            elif m.get("text") == "/sair":
                return
            else:
                try:
                    resposta = responder(m, pasta, baixar)
                except Exception:
                    resposta = "Não foi possível concluir o pedido."
            api("sendMessage", chat_id=dono, text=resposta, protect_content=True,
                link_preview_options={"is_disabled": True})
    print("Código expirado. Abra Telegram.cmd novamente.")


def iniciar():
    if "--instalar" in sys.argv:
        instalar()
        return
    trava = win32event.CreateMutex(None, False, "Local\\CentralErikAI-PC")
    if win32api.GetLastError() == 183:
        print("Já existe uma instância aberta.")
        return
    try:
        if not PERFIL.exists():
            if "--auto" in sys.argv:
                return
            main(False)
            if not PERFIL.exists():
                return
        if "--auto" in sys.argv:
            while True:
                try:
                    main(True)
                    return
                except requests.RequestException as erro:
                    if erro.response is not None and erro.response.status_code in (401, 403, 409):
                        return
                    time.sleep(30)
    finally:
        win32api.CloseHandle(trava)
    subprocess.Popen([str(Path(sys.executable).with_name("pythonw.exe")), "-B",
                      str(Path(__file__).resolve()), "--auto"], creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    try:
        iniciar()
    except requests.HTTPError as erro:
        print("Telegram recusou a solicitação. Código HTTP", erro.response.status_code)
    except (Exception, KeyboardInterrupt):
        print("Canal encerrado. Verifique a conexão e o bot exclusivo.")
