"""
Vigia do bot do Telegram: mantém o bot_telegram.py rodando e o religa se ele cair.
Grava o motivo de cada queda em bot_quedas.log (o erro que o próprio bot não consegue registrar).

É isto que o "Ligar bot Telegram.vbs" (inicialização do Windows) abre.
"""
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent
QUEDAS = PASTA / "bot_quedas.log"
SINAL_VIGIA = PASTA / ".vigia_ativo"


def ja_tem_vigia():
    return SINAL_VIGIA.exists() and time.time() - SINAL_VIGIA.stat().st_mtime < 90


def main():
    if ja_tem_vigia():
        return  # já existe um vigia rodando
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    while True:
        SINAL_VIGIA.write_text(datetime.now().isoformat())
        inicio = time.time()
        # o bot anterior caiu (ou é a 1ª vez): apaga o sinal de vida dele, senão o novo acha que ainda tem outro rodando
        (PASTA / ".bot_telegram_ativo").unlink(missing_ok=True)
        with open(QUEDAS, "a", encoding="utf-8") as erros:
            proc = subprocess.Popen([str(pythonw), str(PASTA / "bot_telegram.py")], cwd=PASTA,
                                    stdout=subprocess.DEVNULL, stderr=erros)
            while proc.poll() is None:  # enquanto o bot roda, o vigia só avisa que está vivo
                SINAL_VIGIA.write_text(datetime.now().isoformat())
                time.sleep(30)
            durou = int(time.time() - inicio)
            if durou > 5:  # saída imediata = outra cópia do bot já rodando; não é queda
                erros.write(f"\n[{datetime.now():%d/%m %H:%M:%S}] bot parou (código {proc.returncode}) "
                            f"depois de {durou // 60} min; religando em 20 s\n")
        time.sleep(20)


if __name__ == "__main__":
    main()
