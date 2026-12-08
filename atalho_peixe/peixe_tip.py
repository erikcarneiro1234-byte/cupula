"""Atalho Ctrl+Alt+8 (08/12, pedido do dono): com a janela "Peixe Caçador Tips" do Telegram Desktop aberta, tira o print
só dela, lê a casa e as unidades (OCR do Windows) e manda para o servidor, que põe no Cúpula Track do dono como se ele
tivesse mandado o print com a legenda "casa / Peixe Caçador / Nu". Só lê a tela que o próprio dono abriu.
Log: atalho_peixe/peixe_tip.log."""
import ctypes
import ctypes.wintypes as w
import re
import subprocess
import sys
import time
import winsound
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA.parent))
USUARIO = "1358662817"  # o dono no Cúpula Track
TIPSTER = "Peixe Caçador"
SERVIDOR = "ubuntu@163.176.75.30"
CHAVE = Path.home() / ".ssh" / "vps_bot"
DESTINO = "/opt/cupula/track_atalho"
LOG = PASTA / "peixe_tip.log"
u32 = ctypes.windll.user32


def log(txt):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%d/%m %H:%M:%S} {txt}\n")


def janela():
    """Janela visível cujo título tem "Peixe Caçador Tips" (ou "Peixe Ca... Tips")."""
    achadas = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)
    def cada(h, _):
        if u32.IsWindowVisible(h) and not u32.IsIconic(h):
            n = u32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, buf, n + 1)
            if re.search(r"peixe ca\S+ tips", buf.value, re.I):
                achadas.append(h)
        return True
    u32.EnumWindows(cada, 0)
    return achadas[0] if achadas else None


def retangulo(h):
    r = w.RECT()
    if ctypes.windll.dwmapi.DwmGetWindowExtendedFrameBounds(h, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
        u32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    h = janela()
    if not h:
        log("janela 'Peixe Caçador Tips' não está aberta")
        winsound.MessageBeep(0x10)
        return
    u32.SetForegroundWindow(h)
    time.sleep(0.4)
    from PIL import ImageGrab
    img = ImageGrab.grab(bbox=retangulo(h), all_screens=True)
    nome = f"{USUARIO}_{int(time.time() * 1000)}"
    png = PASTA / f"{nome}.png"
    img.save(png)
    casa, unidades = "?", None
    try:
        import ocr_windows
        linhas, _, _ = ocr_windows.ler_imagem(png)
        texto = "\n".join(l["texto"] for l in sorted(linhas, key=lambda l: (l["y"], l["x"])))
        if m := re.search(r"\bCASA\s+([A-Za-z0-9][\w.\- ]{1,20}?)\s*$", texto, re.I | re.M):
            casa = m.group(1).strip()
        if m := re.search(r"(?m)^\W{0,3}(\d+(?:[.,]\d+)?)\s*u\s*$", texto):
            unidades = m.group(1).replace(",", ".")
        elif m := re.search(r"STAKE.{0,40}?(\d+(?:[.,]\d+)?)\s*u\b", texto, re.I | re.S):
            unidades = m.group(1).replace(",", ".")
    except Exception as ex:
        log(f"OCR falhou: {type(ex).__name__}: {ex}")
    legenda = "\n".join([casa, TIPSTER] + ([f"{unidades}u"] if unidades else []))
    txt = PASTA / f"{nome}.txt"
    txt.write_text(legenda, encoding="utf-8")
    base = ["-i", str(CHAVE), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
    sem_janela = 0x08000000
    try:
        subprocess.run(["ssh", "-n", *base, SERVIDOR, f"mkdir -p {DESTINO}"], check=True, timeout=40, creationflags=sem_janela)
        # o .png antes: o servidor só pega o print quando o .txt já chegou
        subprocess.run(["scp", "-q", *base, str(png), f"{SERVIDOR}:{DESTINO}/"], check=True, timeout=60, creationflags=sem_janela)
        subprocess.run(["scp", "-q", *base, str(txt), f"{SERVIDOR}:{DESTINO}/"], check=True, timeout=60, creationflags=sem_janela)
        log(f"enviado {nome} ({legenda.replace(chr(10), ' / ')})")
        winsound.MessageBeep(0x40)
        png.unlink()
        txt.unlink()
    except Exception as ex:
        log(f"envio falhou: {type(ex).__name__}: {ex}")
        winsound.MessageBeep(0x10)


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:
        log(f"erro: {type(ex).__name__}: {ex}")
