"""
Tira "fotos" do Painel.html (Visão geral, Bancas, Em aberto) no tamanho de tela de celular,
para o bot mandar no Telegram — no iPhone o arquivo .html não roda a parte interativa.
Usa o Edge do Windows em modo invisível.
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

import painel

# navegador invisível que tira as fotos: Chrome (o Edge parou de funcionar invisível em 01/10/2026); Edge fica de reserva
NAVEGADORES = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
EDGE = next((n for n in NAVEGADORES if Path(n).exists()), NAVEGADORES[-1])
PASTA_FOTOS = Path(tempfile.gettempdir()) / "painel_fotos"
ABAS = {"geral": "Visão geral", "bancas": "Bancas", "abertas": "Em aberto"}


def _cortar_fundo(caminho):
    """Tira a faixa vazia que sobra embaixo da página."""
    img = Image.open(caminho).convert("RGB")
    fundo = Image.new("RGB", img.size, img.getpixel((img.width - 1, img.height - 1)))
    caixa = ImageChops.difference(img, fundo).getbbox()
    if caixa:
        img = img.crop((0, 0, img.width, min(img.height, caixa[3] + 40)))
    img.save(caminho)


def tirar_fotos(largura=500, altura=9000):  # o Edge invisível não desenha com menos de 500 px
    painel.gerar_painel()
    PASTA_FOTOS.mkdir(exist_ok=True)
    perfil = PASTA_FOTOS / "perfil_navegador"  # perfil separado: não mexe no seu navegador
    url_base = painel.DESTINO.resolve().as_uri() + "?foto"
    fotos = []
    for aba, nome in ABAS.items():
        saida = PASTA_FOTOS / f"painel_{aba}.png"
        saida.unlink(missing_ok=True)
        subprocess.run([
            EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
            f"--user-data-dir={perfil}", f"--window-size={largura},{altura}", "--force-device-scale-factor=2",
            "--virtual-time-budget=6000", f"--screenshot={saida}", f"{url_base}#{aba}",
        ], timeout=90, capture_output=True)
        if saida.exists():
            _cortar_fundo(saida)
            fotos.append((nome, saida))
    return fotos


def dividir(caminho, altura_max=2200):
    """Corta a imagem em partes (o Telegram reduz fotos muito compridas e fica ilegível).
    Corta sempre numa faixa só de fundo, para não partir um cartão no meio."""
    img = Image.open(caminho).convert("RGB")
    cinza = img.convert("L")

    fundo = cinza.getpixel((5, img.height - 5))  # cor do fundo da página

    def linha_vazia(y, so_fundo):
        # linha de uma cor só na parte central = espaço entre cartões
        mini, maxi = cinza.crop((70, y, img.width - 70, y + 1)).getextrema()
        return maxi - mini <= 2 and (not so_fundo or abs(mini - fundo) <= 2)

    def achar_corte(topo):
        # 1º tenta o fundo da página; se não achar, um espaço dentro de uma caixa (lista de apostas)
        for so_fundo in (True, False):
            for y in range(topo + altura_max, topo + altura_max // 2, -1):
                if linha_vazia(y, so_fundo) and linha_vazia(y - 6, so_fundo):
                    return y
        return topo + altura_max

    partes, topo = [], 0
    while img.height - topo > altura_max:
        corte = achar_corte(topo)
        partes.append(img.crop((0, topo, img.width, corte)))
        topo = corte
    partes.append(img.crop((0, topo, img.width, img.height)))
    saidas = []
    for i, parte in enumerate(partes, 1):
        destino = caminho.with_name(f"{caminho.stem}_{i}.png")
        parte.save(destino)
        saidas.append(destino)
    return saidas


if __name__ == "__main__":
    for nome, f in tirar_fotos():
        print(nome, f, Image.open(f).size)
