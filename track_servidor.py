"""Serviço próprio do Cúpula Track (10/12/2026, melhoria 2: "separar o bot em partes").

Antes o Track (bot @ do Track + painel na web + prints) rodava dentro do cupula_servidor.py: cada atualização do leitor
de tips reiniciava o painel junto, e um erro num travava o outro. Agora é o serviço systemd `cupula-track`.
O cupula_servidor.py não liga mais o Track (TRACK_SEPARADO). A planilha é gravada pelos dois processos (os 👍 do Águas e
da Ivibet do Peixe saem do cupula): a trava do track.py vale entre processos (flock em track.lock) e o banco grava só o
que mudou.
"""
import logging
import time

import cupula

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(cupula.PASTA / "track_servidor.log", encoding="utf-8"),
                              logging.StreamHandler()])
logging.getLogger("telethon").setLevel(logging.WARNING)
__import__("alarme").ligar()  # erro repetido -> aviso no privado AUTOMAÇÃO
log = logging.getLogger("track_servidor")


def main():
    import track
    log.info("Cúpula Track ligado (serviço próprio)")
    __import__("track_robo").ligar()  # 21/12: bot de superodds do PC marca as contas em que pegou (robo_fila/)
    track.vigiar()  # (fica no laço do bot; se sair, o systemd religa)
    time.sleep(5)


if __name__ == "__main__":
    main()
