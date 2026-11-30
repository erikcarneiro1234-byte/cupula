"""OddsCup num serviço só dele (30/11/2026): fora do processo do bot ele não divide o processador com o resto e a volta fica
em ~30 s (dentro do bot chegava a 74 s e o painel mostrava preço de 5 min). systemd: cupula-oddscup.service
(instalar: sudo venv/bin/python oddscup_servico.py --instalar)."""
import logging
import subprocess
import sys
from pathlib import Path

UNIDADE = """[Unit]
Description=OddsCup (painel EV+ da Cupula)
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/opt/cupula
ExecStart=/opt/cupula/venv/bin/python /opt/cupula/oddscup_servico.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
"""

if __name__ == "__main__":
    if "--instalar" in sys.argv:
        Path("/etc/systemd/system/cupula-oddscup.service").write_text(UNIDADE)
        subprocess.run(["systemctl", "daemon-reload"])
        subprocess.run(["systemctl", "enable", "--now", "cupula-oddscup"])
        print("serviço ligado")
    else:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
        import oddscup
        oddscup._laco()
