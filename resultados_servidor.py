"""
Serviço cupula-resultados (19/12/2026; dono: "faz agora"): a parte PESADA que antes rodava junto com a leitura das tips
no cupula_servidor.py — conferência de green/red (+ postagem no grupo), aba "Ao vivo" e painel público.

Por quê: o Python usa 1 núcleo por processo; o cupula ficava 70-95% ocupado com isto e o robô de apostas levava
5-8 s (0,5 s sozinho) — a odd da Golazo caía nesse meio tempo. Agora cada serviço tem o seu núcleo.

- As tips são as mesmas (banco SQLite): a trava cupula._trava vale entre os processos (cupula.trava_entre_processos).
- Responder no grupo PELA CONTA do Telegram (só o serviço cupula tem a conexão): pela ponte em 127.0.0.1
  (cupula.ligar_ponte / CUPULA_PONTE=1).
- postar_fila tem trava própria: nunca dois processos postando (resultado repetido no grupo).
- Voltar tudo para o cupula: RESULTADOS_SEPARADO = False no cupula_servidor.py e `systemctl disable --now cupula-resultados`.
"""
import logging
import os
import threading
import time
from datetime import datetime

os.environ["CUPULA_PONTE"] = "1"  # antes de importar o cupula
import cupula  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(cupula.PASTA / "resultados_servidor.log", encoding="utf-8"),
                              logging.StreamHandler()])
log = logging.getLogger("resultados_servidor")
cupula.trava_entre_processos()
__import__("alarme").ligar()  # erro repetido -> aviso no privado AUTOMAÇÃO

BATIMENTO = cupula.PASTA / "batimento.txt"  # o bot do PC confere: parado há mais de 10 min = alarme
MOTIVO = cupula.PASTA / "reinicio_motivo_resultados.txt"


def _resultados():
    """24 h, a cada 30 s: tips da Cúpula liquidadas (ao vivo ou no fim) -> tópico 📊 Resultados."""
    import resultados
    while True:
        inicio = time.time()
        cupula.carregar_topicos()  # (lidos do grupo pelo serviço cupula)
        try:
            resultados.conferir()
            resultados.postar_fila()
            resultados.relatorio_noturno()
            BATIMENTO.write_text(datetime.now().isoformat(timespec="seconds"))
        except Exception as e:
            log.error(f"resultados: {e}")
        time.sleep(max(5, 30 - (time.time() - inicio)))


def _vigia():
    """Se a conferência ficar parada > 5 min (travou), encerra o processo: o systemd religa em 10 s."""
    time.sleep(300)
    while True:
        try:
            parado = time.time() - BATIMENTO.stat().st_mtime
        except Exception:
            parado = 0
        if parado > 300:
            log.error(f"Vigia: conferência parada há {parado:.0f} s — reiniciando o serviço")
            try:
                MOTIVO.write_text(f"a conferência de resultados ficou parada {parado / 60:.0f} min")
            except Exception:
                pass
            os._exit(1)
        time.sleep(30)


def _avisar_reinicio():
    try:
        if MOTIVO.exists():
            motivo = MOTIVO.read_text(encoding="utf-8").strip()
            MOTIVO.unlink()
            __import__("privado").enviar(f"🔄 <b>Vigia:</b> o serviço de resultados reiniciou sozinho porque {motivo}. "
                                         "Já está ligado de novo.")
    except Exception as ex:
        log.error(f"Vigia: aviso de reinício falhou ({ex})")


def main():
    try:  # medidor de CPU (só com o arquivo .diag)
        __import__("diag").ligar()
    except Exception as e:
        log.error(f"diag: {e}")
    threading.Thread(target=_resultados, daemon=True, name="resultados").start()
    threading.Thread(target=_vigia, daemon=True, name="vigia").start()
    threading.Thread(target=__import__("painel_cupula").vigiar, daemon=True, name="painel").start()  # painel público
    threading.Thread(target=__import__("painel_cupula").ao_vivo, daemon=True, name="ao_vivo").start()  # aba "Ao vivo"
    threading.Thread(target=__import__("track_print").vigiar_pernas, daemon=True, name="pernas").start()  # 29/12: resultado de cada perna
    log.info("Serviço de resultados ligado")
    _avisar_reinicio()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
