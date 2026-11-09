"""
OCR no Linux (servidor): mesmo formato do ocr_windows.ler_imagem -> (linhas, largura, altura),
cada linha {"texto", "x", "y"}. Usa o Tesseract (pacotes tesseract-ocr e tesseract-ocr-por).
Lê a imagem de dois jeitos e junta (a 2ª leitura vem depois, com y deslocado):
  --psm 4  (texto em colunas: pega o texto azul da 99play)
  --psm 11 (texto solto: pega as tabelas e cupons da Cloudbet)
"""
import re

from PIL import Image
import pytesseract


def _linhas(im, psm, f, deslocamento):
    dados = pytesseract.image_to_data(im, lang="por+eng", config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
    linhas = {}
    for i, palavra in enumerate(dados["text"]):
        if not palavra.strip() or float(dados["conf"][i]) < 0:
            continue
        chave = (dados["block_num"][i], dados["par_num"][i], dados["line_num"][i])
        l = linhas.setdefault(chave, {"palavras": [], "x": dados["left"][i], "y": dados["top"][i]})
        l["palavras"].append(palavra)
        l["x"], l["y"] = min(l["x"], dados["left"][i]), min(l["y"], dados["top"][i])
    return [{"texto": " ".join(l["palavras"]), "x": l["x"] / f, "y": l["y"] / f + deslocamento} for l in linhas.values()]


def _botoes_azuis(im):
    """Caixas dos botões azuis com a odd em letra branca (1win): o Tesseract não lê branco no azul na imagem inteira."""
    from PIL import ImageChops
    r, g, b = im.convert("RGB").split()
    azul = ImageChops.subtract(b, r).point(lambda v: 255 if v > 100 else 0)
    w, h = azul.size
    conta = lambda caixa: azul.crop(caixa).histogram()[255]
    caixas, y = [], 0
    while y < h:
        if conta((0, y, w, y + 1)) > 20:
            y0 = y
            while y < h and conta((0, y, w, y + 1)) > 20:
                y += 1
            if 15 <= y - y0 <= 150:
                x = 0
                while x < w:
                    if conta((x, y0, x + 1, y)) > (y - y0) * 0.3:
                        x0 = x
                        while x < w and conta((x, y0, x + 1, y)) > (y - y0) * 0.3:
                            x += 1
                        if 30 <= x - x0 <= w // 2:
                            caixas.append((x0, y0, x, y))
                    x += 1
        y += 1
    return caixas[:8]


def _odds_dos_botoes(im):
    """Lê só o número de cada botão azul: "1.8" vira a linha "1.80" na altura do botão."""
    from PIL import ImageOps
    linhas = []
    for (x0, y0, x1, y1) in _botoes_azuis(im):
        # (o cupula manda o print ampliado 2x: margem e tamanho proporcionais ao botão, não fixos)
        mx, my = max(4, (y1 - y0) // 9), max(2, (y1 - y0) // 18)
        botao = im.crop((x0 + mx, y0 + my, x1 - mx, y1 - my)).convert("L")
        botao = botao.resize((max(1, botao.width * 60 // max(1, botao.height)), 60), Image.LANCZOS)
        for limiar in (200, 170, 225):
            rec = ImageOps.expand(botao.point(lambda v, l=limiar: 0 if v > l else 255), 30, fill=255)
            txt = pytesseract.image_to_string(rec, config="--psm 7 -c tessedit_char_whitelist=0123456789.,").strip()
            txt = txt.replace(",", ".")
            if re.fullmatch(r"\d{1,2}\.\d{1,3}", txt) and 1.01 <= float(txt) <= 50:
                # marca a odd do botão: o botão azul é SEMPRE a odd da aposta (resultados/cupula dão prioridade a ela)
                linhas.append({"texto": f"ODD_BOTAO {float(txt):.2f}", "x": x0, "y": y0})
                break
    return linhas


def ler_imagem(caminho):
    original = Image.open(caminho)
    largura, altura = original.width, original.height
    cinza = original.convert("L")  # cinza: texto colorido sai melhor
    f = 1.5  # o cupula já amplia 2x; mais 1,5x (= 3x) é o que o Tesseract lê melhor no texto em colunas
    maior = cinza.resize((int(largura * f), int(altura * f)), Image.LANCZOS)
    linhas = _linhas(maior, 4, f, 0) + _linhas(original.convert("RGB"), 11, 1, 10 * altura + 100000)
    try:
        linhas += _odds_dos_botoes(original)
    except Exception:
        pass
    import re
    if not any(re.search(r"\b\d{1,2}[.,]\d{2}\b", l["texto"]) for l in linhas):
        # nenhuma odd lida: texto claro em botão colorido (Shuffle "Under 3.5 1.90" no roxo) -> lê de novo com as cores
        # invertidas (só nesse caso, para não deixar os outros prints mais lentos)
        from PIL import ImageOps
        linhas += _linhas(ImageOps.invert(maior), 11, f, 20 * altura + 200000)
    if any(re.search(r"\([A-Z]{2,4}\)\s*(?:mais|menos)\b", l["texto"]) for l in linhas):
        # 99play jogador "Herbert Jones (NOP) mais 2,5": o mercado ("Rebotes (incluindo Prorrogação)") vem em cinza
        # claro e some; só preto x branco ele aparece (08/11 Oca 11262 virou total do jogo)
        linhas += _linhas(maior.point(lambda p: 0 if p < 200 else 255), 4, f, 30 * altura + 300000)
    return linhas, largura, altura
