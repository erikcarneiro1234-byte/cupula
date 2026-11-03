"""Leitor de texto (OCR) do próprio Windows. Devolve as linhas com a posição de cada uma."""
import asyncio
from pathlib import Path

from winrt.windows.graphics.imaging import BitmapDecoder, BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage import FileAccessMode, StorageFile


async def _ler(caminho):
    arquivo = await StorageFile.get_file_from_path_async(str(Path(caminho).resolve()))
    stream = await arquivo.open_async(FileAccessMode.READ)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    bitmap = SoftwareBitmap.convert(bitmap, BitmapPixelFormat.BGRA8)
    motor = OcrEngine.try_create_from_user_profile_languages()
    resultado = await motor.recognize_async(bitmap)
    linhas = []
    for linha in resultado.lines:
        palavras = list(linha.words)
        x = min(w.bounding_rect.x for w in palavras)
        y = min(w.bounding_rect.y for w in palavras)
        linhas.append({"texto": linha.text, "x": x, "y": y, "palavras": [(w.text, w.bounding_rect.x, w.bounding_rect.y) for w in palavras]})
    return linhas, bitmap.pixel_width, bitmap.pixel_height


def ler_imagem(caminho):
    """[{texto, x, y, palavras}], largura, altura"""
    return asyncio.run(_ler(caminho))
