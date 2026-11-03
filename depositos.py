"""
Depósitos e saques: dinheiro que entra/sai das casas sem ser aposta.
Não pode virar "lucro" (ou prejuízo) na variação da banca.

- depositos.json guarda cada movimentação (valor positivo = depósito, negativo = saque)
- na planilha, o saldo inicial do dia da casa ganha o valor (a fórmula vira "=...+104.32")
- o painel desconta do P/L da banca

Registrar pelo bot do Telegram: "deposito 104,32 kalshi" ou "saque 50 sx".
"""
import json
import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

PASTA = Path(__file__).parent
ARQUIVO = PASTA / "depositos.json"
CASAS = {"kalshi": "Kalshi", "sx": "Sx.bet", "poly": "Polymarket", "limitless": "Limitless",
         "predict": "Predict", "bookmaker": "Bookmaker", "overtime": "Overtime", "ot": "Overtime",
         "4casters": "4casters", "4c": "4casters", "forecasters": "4casters", "cloudbet": "Cloudbet", "cloud": "Cloudbet"}


def ler():
    if ARQUIVO.exists():
        return json.loads(ARQUIVO.read_text(encoding="utf-8"))
    return []


def _salvar(lista):
    __import__("seguro").gravar_json(ARQUIVO, lista, ensure_ascii=False, indent=1)


def casa_de(texto):
    t = (texto or "").lower()
    return next((nome for chave, nome in CASAS.items() if chave in t), None)


def registrar(casa, valor, quando=None, obs=""):
    """valor > 0 = depósito, < 0 = saque. Já tenta ajustar a planilha."""
    quando = quando or datetime.now()
    item = {"casa": casa, "valor": round(float(valor), 2), "quando": quando.isoformat(timespec="seconds"),
            "dia": quando.date().isoformat(), "obs": obs, "na_planilha": False}
    lista = ler()
    lista.append(item)
    _salvar(lista)
    ajustar_planilha()
    return item


def ajustar_planilha():
    """Soma os depósitos/saques ainda não aplicados ao saldo inicial do dia na planilha.
    Devolve quantos aplicou; se a planilha estiver aberta, tenta de novo depois (PermissionError fica para quem chamou)."""
    import atualizar_planilha as ap
    lista = ler()
    pendentes = [d for d in lista if not d.get("na_planilha")]
    if not pendentes:
        return 0
    wb = load_workbook(ap.PLANILHA)
    ws = wb["Registro"]
    aplicados = 0
    for d in pendentes:
        for linha in range(2, ws.max_row + 1):
            dia, casa = ws.cell(linha, 1).value, ws.cell(linha, 2).value
            dia = dia.date() if isinstance(dia, datetime) else dia
            if casa == d["casa"] and dia == date.fromisoformat(d["dia"]):
                c = ws.cell(linha, 3)
                if isinstance(c.value, (int, float)):
                    c.value = round(c.value + d["valor"], 2)
                elif isinstance(c.value, str) and c.value.startswith("="):
                    c.value = f'{c.value}{d["valor"]:+.2f}'  # "=IF(D6="",C6,D6+E6)+104.32"
                d["na_planilha"] = True
                aplicados += 1
                break
    wb.calculation.fullCalcOnLoad = True
    __import__("seguro").salvar_planilha(wb, ap.PLANILHA)  # PermissionError se estiver aberta
    _salvar(lista)
    return aplicados


def interpretar(texto):
    """"deposito 104,32 kalshi" / "saque 50 sx" / "/saque bookmaker 119.56" -> (casa, valor) ou None."""
    t = texto.lower().strip().lstrip("/")
    m = re.match(r"(dep[oó]sito|deposito|dep|saque|saquei|retirada)\s+(.*)", t)
    if not m:
        return None
    n = re.search(r"\$?\s*(\d[\d.,]*)", m.group(2))  # valor antes ou depois do nome da casa
    if not n:
        return None
    numero = n.group(1).rstrip(".,")
    numero = numero.replace(".", "").replace(",", ".") if "," in numero else numero
    valor = float(numero)
    casa = casa_de((m.group(2)[:n.start()] + " " + m.group(2)[n.end():]).strip())
    if not casa:
        return None
    return casa, (-valor if m.group(1).startswith(("saq", "ret")) else valor)
