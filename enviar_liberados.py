"""Envia ao servidor a lista de jogos LIBERADOS (sem cadeado) da conta CopaWin do usuário (01/12/2026).

Roda no PC. A lista vem do Chrome logado (tarefa agendada do Claude: lê /api/grupo/travas + /api/events e aplica a mesma
regra do js/travas.js do site). Entrada: arquivo TSV, uma linha por jogo: id, commence_time, casa, fora, liga.
Grava /opt/cupula/copawin_liberados.json; o winnil.py refaz a planilha só com esses jogos.

Uso: python -X utf8 enviar_liberados.py copawin_liberados.tsv
"""
import json
import subprocess
import sys
import time
from pathlib import Path

CHAVE = str(Path.home() / ".ssh" / "vps_bot")
SERVIDOR = "ubuntu@163.176.75.30"
DESTINO = "/opt/cupula/copawin_liberados.json"

linhas = [l.split("\t") for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]
data = [{"id": c[0], "sport": "football", "status": "pending", "commence_time": c[1], "home_team": c[2],
         "away_team": c[3], "league": c[4] if len(c) > 4 else ""} for c in linhas if len(c) >= 4]
if not data:
    sys.exit("lista vazia: nada enviado")
corpo = json.dumps({"quando": time.time(), "data": data}, ensure_ascii=False)
cmd = f"sudo tee {DESTINO}.tmp >/dev/null && sudo mv {DESTINO}.tmp {DESTINO} && sudo chmod 644 {DESTINO}"
r = subprocess.run(["ssh", "-i", CHAVE, SERVIDOR, cmd], input=corpo.encode("utf-8"), capture_output=True)
if r.returncode:
    sys.exit("falhou: " + r.stderr.decode(errors="replace"))
print(f"enviado: {len(data)} jogos liberados")
