"""Roteador de links (17/12/2026, pedido do dono): o Windows manda TODO link clicado (Telegram etc.) para cá.
- Link da Stake -> abre numa aba do perfil do Mimic (Multilogin) que estiver ABERTO.
  Nunca abre o Mimic sozinho (sem o Multilogin ele sairia sem a configuração do perfil): se nenhum perfil estiver
  aberto, avisa na tela e copia o link.
- Qualquer outro link -> Chrome, como antes.
Instalar/desinstalar: instalar.ps1 (registra como navegador; depois escolha "Roteador de links" como navegador padrão).
"""
import ctypes
import re
import subprocess
import sys
from urllib.parse import urlparse

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NO_JANELA = 0x08000000  # CREATE_NO_WINDOW


def _eh_stake(url):
    """Links que vão para o Mimic: Stake e (17/12) 1win com os espelhos (1win.com/.io/.lat, 1wiksm.life, 1wpdjb.com...)."""
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host == "stake.com" or host.endswith(".stake.com") or re.fullmatch(r"stake\.[a-z.]+", host):
        return True
    return bool(re.fullmatch(r"(?:[a-z0-9-]+\.)*(?:1win\.[a-z.]+|1w[a-z]{3,6}\.[a-z]{2,6}|r1w[a-z]{3,6}\.[a-z]{2,6})", host))


def _perfis_mimic():
    """[(exe, user-data-dir)] dos perfis do Mimic abertos (processo principal, sem --type=)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
          "Where-Object { $_.CommandLine -match 'mimic' -and $_.CommandLine -notmatch '--type=' } | "
          "ForEach-Object { $_.ExecutablePath + '|' + $_.CommandLine }")
    try:
        saida = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="cp850", errors="replace",
                               timeout=20, creationflags=NO_JANELA).stdout
    except Exception:
        return []
    perfis = []
    for linha in saida.splitlines():
        exe, _, cmd = linha.partition("|")
        m = re.search(r'--user-data-dir="?([^"]+?)"?(?:\s--|\s*$)', cmd)
        if exe and m:
            perfis.append((exe.strip(), m.group(1).strip()))
    return perfis


def _copiar(texto):
    subprocess.run(["clip"], input=texto.encode("utf-16-le"), creationflags=NO_JANELA)


def _avisar(msg):
    ctypes.windll.user32.MessageBoxW(0, msg, "Roteador de links", 0x40 | 0x1000)


def abrir(url):
    if _eh_stake(url):
        perfis = _perfis_mimic()
        if perfis:
            exe, pasta = perfis[0]  # um perfil aberto (se houver vários, o primeiro)
            subprocess.Popen([exe, f"--user-data-dir={pasta}", url], creationflags=NO_JANELA)
            return
        _copiar(url)
        _avisar("Link da Stake/1win: nenhum perfil do Mimic está aberto.\n\n"
                "Abra o perfil no Multilogin e cole o link (já está copiado).")
        return
    subprocess.Popen([CHROME, "--single-argument", url])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        abrir(sys.argv[1])
