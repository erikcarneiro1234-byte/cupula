"""20/12/2026 (dono: "pode montar a leitura dos prints com o Codex"): roda NO PC. Busca no servidor os prints em dúvida
(fila_codex.py) e lê cada um com o Codex CLI (assinatura do ChatGPT do dono, sem créditos da API do Claude).

Liga sozinho com o PC (AutoInicio). Log em codex_leitor.log. Só lê imagem e devolve JSON: o Codex roda sem shell,
sem internet e em pasta vazia.
"""
import base64
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

SERVIDOR = "ubuntu@163.176.75.30"
CHAVE = str(Path.home() / ".ssh" / "vps_bot")
PASTA = Path(__file__).resolve().parent
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
logging.basicConfig(filename=PASTA / "codex_leitor.log", level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(message)s")
log = logging.getLogger("codex_leitor")
_vagas = threading.Semaphore(6)   # 29/12 (dono: "nao existe FILA pros clientes"): 2 -> 6 leituras ao mesmo tempo


def _codex():
    npm = Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
    return str(npm) if npm.exists() else shutil.which("codex.exe") or shutil.which("codex")


def _ssh():
    for c in (r"C:\Windows\System32\OpenSSH\ssh.exe", shutil.which("ssh")):
        if c and Path(c).exists():
            return c
    raise SystemExit("ssh não encontrado")


def _ler(p):
    """Um pedido -> dict lido pelo Codex (ou {} se não deu)."""
    with tempfile.TemporaryDirectory() as pasta:
        img = Path(pasta) / f"print.{p.get('ext') or 'png'}"
        img.write_bytes(base64.standard_b64decode(p["img"]))
        texto = (p.get("sistema") or "") + "\n\n" + (p.get("pergunta") or "") + \
            "\n\nResponda SOMENTE com o objeto JSON (sem texto antes/depois, sem ```)."
        cmd = [_codex(), "exec", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
               "-c", 'model_reasoning_effort="low"', "-c", 'web_search="disabled"',
               "--disable", "shell_tool", "--disable", "unified_exec", "-i", str(img), "-"]
        ini = time.time()
        r = subprocess.run(cmd, input=texto.encode("utf-8"), capture_output=True, cwd=pasta, timeout=110,
                           creationflags=SEM_JANELA)
        out = r.stdout.decode("utf-8", "replace")
        try:
            x = json.loads(out[out.index("{"):out.rindex("}") + 1])
        except ValueError:
            log.info(f"{p['id']}: sem JSON (código {r.returncode}, {time.time() - ini:.0f} s) {r.stderr.decode('utf-8', 'replace')[-200:]}")
            return {}
        log.info(f"{p['id']}: lido em {time.time() - ini:.0f} s")
        return x if isinstance(x, dict) else {}


def _atender(p):
    with _vagas:
        try:
            x = _ler(p)
        except Exception as ex:
            log.info(f"{p.get('id')}: falhou ({type(ex).__name__}: {ex})")
            x = {}
        if not x:
            return
        subprocess.run([_ssh(), "-T", "-i", CHAVE, "-o", "BatchMode=yes", SERVIDOR,
                        f"cd /opt/cupula && sudo -n venv/bin/python fila_codex.py responder {p['id']}"],
                       input=json.dumps(x, ensure_ascii=False).encode("utf-8"), capture_output=True, timeout=30,
                       creationflags=SEM_JANELA)


def main():
    if not _codex():
        raise SystemExit("Codex CLI não instalado (npm install -g @openai/codex)")
    espera = 5
    while True:
        log.info("conectando ao servidor")
        ini = time.time()
        try:
            proc = subprocess.Popen([_ssh(), "-T", "-i", CHAVE, "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30",
                                     SERVIDOR, "cd /opt/cupula && sudo -n venv/bin/python fila_codex.py vigiar"],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    creationflags=SEM_JANELA)
            for linha in proc.stdout:
                try:
                    p = json.loads(linha)
                except ValueError:
                    continue
                log.info(f"{p.get('id')}: pedido recebido")
                threading.Thread(target=_atender, args=(p,), daemon=True).start()
            proc.wait()
        except Exception as ex:
            log.info(f"conexão caiu ({type(ex).__name__}: {ex})")
        espera = 5 if time.time() - ini > 120 else min(espera * 2, 300)
        time.sleep(espera)


if __name__ == "__main__":
    main()
