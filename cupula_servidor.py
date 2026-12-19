"""
Servidor (VPS Oracle, São Paulo): roda 24 h só a parte da Cúpula -> Cloudbet.
  - lê os tópicos da Cúpula (tempo real + conferência a cada 2 s) com um login do Telegram SÓ do servidor
  - manda as ofertas com botão pelo @CupulaTips_Bot e aposta quando você aperta ✅
  - responde as tips no grupo quando a Cloudbet paga mais
O PC continua com o painel, a planilha e o bot pessoal (@relatorio_erik_bot).

1ª vez (login do Telegram por QR Code, sem passar código para ninguém):
  python cupula_servidor.py --login   -> o @CupulaTips_Bot te manda um QR; escaneie em
                                         Telegram > Configurações > Dispositivos > Conectar dispositivo
"""
import asyncio
import io
import logging
import sys
import threading
import time
from datetime import datetime

import cupula

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(cupula.PASTA / "cupula_servidor.log", encoding="utf-8"),
                              logging.StreamHandler()])
logging.getLogger("telethon").setLevel(logging.WARNING)
log = logging.getLogger("servidor")
TRACK_SEPARADO = True  # 10/12: Track em serviço próprio (cupula-track); False = volta a rodar aqui
# 19/12 (dono: "faz agora"): conferência de resultados, aba Ao vivo e painel público num serviço próprio
# (cupula-resultados, resultados_servidor.py): este processo (que lê e planilha as tips e aposta) usava 1 núcleo só e
# ficava 70-95% ocupado com eles -> o robô levava 5-8 s para apostar (0,5 s sozinho). False = volta tudo para cá.
RESULTADOS_SEPARADO = True
cupula.trava_entre_processos()  # os dois serviços gravam as mesmas tips
__import__("alarme").ligar()  # 09/12: erro repetido -> aviso no privado AUTOMAÇÃO


def _foto(png, legenda):
    import requests
    token = cupula._env("CUPULA_BOT_TOKEN")
    requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", data={"chat_id": cupula._chat(), "caption": legenda},
                  files={"photo": ("qr.png", png, "image/png")}, timeout=30).raise_for_status()


def _esperar_texto(limite=300):
    """Próxima mensagem de texto sua para o @CupulaTips_Bot (apagada em seguida: é a senha)."""
    fim, offset = time.time() + limite, None
    while time.time() < fim:
        for u in cupula._api("getUpdates", offset=offset, timeout=25):
            offset = u["update_id"] + 1
            m = u.get("message") or {}
            if str(m.get("chat", {}).get("id")) == cupula._chat() and m.get("text"):
                cupula._api("getUpdates", offset=offset, timeout=0)
                try:
                    cupula._api("deleteMessage", chat_id=cupula._chat(), message_id=m["message_id"])
                except Exception:
                    pass
                return m["text"].strip()
    return None


async def _login():
    import os
    import qrcode
    from telethon import TelegramClient
    from telethon.errors import SessionPasswordNeededError
    cliente = TelegramClient(str(cupula.SESSAO), int(cupula._env("TG_API_ID")), cupula._env("TG_API_HASH"))
    await cliente.connect()
    if await cliente.is_user_authorized():
        log.info("Login do Telegram já feito")
        await cliente.disconnect()
        return
    cupula._mandar("🔐 <b>Login do servidor na sua conta do Telegram</b>\nVou mandar um QR Code. No celular: "
                   "Telegram → Configurações → Dispositivos → <b>Conectar dispositivo</b> e escaneie.\n"
                   "O QR troca a cada 30 s; é só escanear o mais novo.")
    qr = await cliente.qr_login()
    for _ in range(20):
        img = qrcode.make(qr.url)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        _foto(buf.getvalue(), "Escaneie este QR (vale ~30 s)")
        try:
            await qr.wait(timeout=30)
            break
        except asyncio.TimeoutError:
            await qr.recreate()
        except SessionPasswordNeededError:
            cupula._mandar("🔑 Sua conta tem <b>verificação em duas etapas</b>. Mande aqui a senha "
                           "(eu apago a mensagem na hora e ela não fica salva).")
            senha = _esperar_texto()
            if not senha:
                raise RuntimeError("senha não recebida")
            await cliente.sign_in(password=senha)
            break
    if not await cliente.is_user_authorized():
        cupula._mandar("⚠️ Login não concluído. Rode de novo.")
        raise RuntimeError("login não concluído")
    eu = await cliente.get_me()
    cupula._mandar(f"✅ Servidor conectado na sua conta ({eu.first_name}). Agora ele lê a Cúpula 24 h.")
    log.info("Login do Telegram concluído")
    await cliente.disconnect()


def _rever():
    """A cada minuto: ofertas da Cloudbet que estavam com o mercado fechado."""
    while True:
        try:
            cupula.rever()
        except Exception as e:
            log.error(f"rever: {e}")
        time.sleep(60)


BATIMENTO = cupula.PASTA / "batimento.txt"  # o bot do PC confere: parado há mais de 10 min = alarme


def _resultados():
    """24 h, a cada 30 s: tips da Cúpula liquidadas (ao vivo ou no fim) -> tópico 📊 Resultados."""
    import resultados
    while True:
        inicio = time.time()
        try:
            resultados.conferir()
            resultados.postar_fila()
            resultados.relatorio_noturno()
            BATIMENTO.write_text(datetime.now().isoformat(timespec="seconds"))
        except Exception as e:
            log.error(f"resultados: {e}")
        time.sleep(max(5, 30 - (time.time() - inicio)))


MOTIVO = cupula.PASTA / "reinicio_motivo.txt"  # o vigia escreve o motivo antes de derrubar o processo
LIGADO_EM = cupula.PASTA / "ligado_em.txt"  # atualizado a cada minuto: dá para saber se o bot caiu sem aviso


def _avisar_reinicio():
    """Ao ligar: se foi o vigia que derrubou (travou) ou se o bot tinha caído sem ninguém pedir (sem atualização/parada
    pelo systemd), te avisa no privado. Reinício por atualização não avisa."""
    import privado
    motivo = None
    try:
        if MOTIVO.exists():
            motivo = MOTIVO.read_text(encoding="utf-8").strip()
            MOTIVO.unlink()
    except Exception:
        pass
    if motivo:
        try:
            privado.enviar(f"🔄 <b>Vigia:</b> o bot reiniciou sozinho porque {motivo}. Já está ligado de novo.")
        except Exception as ex:
            log.error(f"Vigia: aviso de reinício falhou ({ex})")

    def marcar():
        while True:
            try:
                LIGADO_EM.write_text(datetime.now().isoformat(timespec="seconds"))
            except Exception:
                pass
            time.sleep(60)
    threading.Thread(target=marcar, daemon=True).start()


def _vigia():
    """Se a conferência ficar parada > 5 min (travou), encerra o processo: o systemd religa em 10 s."""
    import os
    time.sleep(300)
    while True:
        try:
            parado = time.time() - BATIMENTO.stat().st_mtime
        except Exception:
            parado = 0
        if parado > 300:
            log.error(f"Vigia: conferência parada há {parado:.0f} s — reiniciando o serviço")
            try:  # ao religar, o bot te avisa no privado (16/11)
                MOTIVO.write_text(f"a conferência de resultados ficou parada {parado / 60:.0f} min")
            except Exception:
                pass
            os._exit(1)
        time.sleep(30)


def main():
    if "--login" in sys.argv:
        asyncio.run(_login())
        return
    if not cupula.SESSAO.with_suffix(".session").exists():
        log.error("Falta o login do Telegram: rode  python cupula_servidor.py --login")
        return
    threading.Thread(target=cupula.escutar, daemon=True).start()
    try:  # medidor de CPU (só com o arquivo .diag): 28/11, bot lento
        __import__("diag").ligar()
    except Exception as e:
        log.error(f"diag: {e}")
    threading.Thread(target=_rever, daemon=True).start()
    if RESULTADOS_SEPARADO:
        try:
            cupula.ligar_ponte()  # o cupula-resultados responde no grupo pela conta através deste processo
        except Exception as e:
            log.error(f"ponte: {e}")
    else:
        threading.Thread(target=_resultados, daemon=True).start()
        threading.Thread(target=_vigia, daemon=True).start()
        threading.Thread(target=__import__("painel_cupula").vigiar, daemon=True).start()  # painel público: regera na hora
        threading.Thread(target=__import__("painel_cupula").ao_vivo, daemon=True).start()  # aba "Ao vivo"
    threading.Thread(target=__import__("vigia_poly").vigiar_espn, daemon=True).start()  # vigia do Victor (lesões, 15 s)
    threading.Thread(target=__import__("vigia_poly").vigiar_odds, daemon=True).start()  # odd dos observados despencou (5 s)
    threading.Thread(target=__import__("autolidas").vigiar, daemon=True).start()  # não lidas: o Claude lê e registra sozinho
    if not TRACK_SEPARADO:  # 10/12: o Track roda no serviço cupula-track (track_servidor.py)
        threading.Thread(target=__import__("track").vigiar, daemon=True).start()  # Cúpula Track: planilha de cada membro
    threading.Thread(target=__import__("banca").vigiar, daemon=True).start()  # "Minha banca" (página do dono)
    threading.Thread(target=__import__("raiox").vigiar, daemon=True).start()  # 14/12: raio-x diário às 9h no privado
    log.info("Servidor da Cúpula ligado")
    threading.Thread(target=__import__("resultados").remarcar_recentes, daemon=True).start()  # 👾 que o reinício cortou
    _avisar_reinicio()
    offset = None
    while True:
        try:
            for u in cupula._api("getUpdates", offset=offset, timeout=25, allowed_updates=["message", "callback_query"]):
                offset = u["update_id"] + 1
                if "callback_query" in u:
                    try:
                        if (u["callback_query"].get("data") or "").startswith("rs:"):
                            import resultados
                            resultados.tratar_botao(u["callback_query"])
                        else:
                            cupula.tratar_botao(u["callback_query"])
                    except Exception as e:
                        log.exception(f"botão: {e}")
                m = u.get("message") or {}
                try:  # privado do Victor (vigia de escalação + Polymarket, 20/11)
                    import vigia_poly
                    if vigia_poly.tratar_mensagem(m):
                        continue
                except Exception as e:
                    log.exception(f"vigia: {e}")
                if str(m.get("chat", {}).get("id")) == cupula._chat() and (m.get("text") or "").lower() in ("criar topico", "/topico"):
                    import resultados
                    try:
                        cupula._mandar(f"📊 Tópico Resultados pronto (id {resultados.criar_topico()}).")
                    except Exception as e:
                        cupula._mandar(f"⚠️ Não consegui criar o tópico: {e}")
                if str(m.get("chat", {}).get("id")) == cupula._chat() and (m.get("text") or "").strip().lower() in ("ao vivo", "/aovivo", "aovivo"):
                    def responder():
                        import resultados
                        try:
                            cupula._mandar("⏳ Conferindo os jogos em andamento...")
                            for parte in resultados.ao_vivo_texto():
                                cupula._api("sendMessage", chat_id=cupula._chat(), text=parte, parse_mode="HTML",
                                            disable_web_page_preview=True)
                        except Exception as e:
                            cupula._mandar(f"⚠️ Não consegui montar a lista: {e}")
                    threading.Thread(target=responder, daemon=True).start()
                if str(m.get("chat", {}).get("id")) == cupula._chat() and (link := cupula.LINK_COMPARTILHADO.search(m.get("text") or "")):
                    try:
                        cupula._mandar(cupula.receber_link_compartilhado(
                            link.group(0), m.get("text") or "", (m.get("reply_to_message") or {}).get("message_id")))
                    except Exception as e:
                        cupula._mandar(f"⚠️ Não consegui pôr o link no grupo: {e}")
                if str(m.get("chat", {}).get("id")) == cupula._chat() and (m.get("text") or "").lower() in ("/start", "status"):
                    cupula._mandar("🟢 Servidor da Cúpula ligado: lendo as tips e mandando as ofertas da Cloudbet.")
        except Exception as e:
            log.error(f"laço: {e}")
            time.sleep(10)


if __name__ == "__main__":
    main()
