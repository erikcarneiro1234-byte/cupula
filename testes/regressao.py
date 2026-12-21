"""
Teste de regressão da leitura das tips (roda NO SERVIDOR): relê todas as tips guardadas com o código de uma pasta e grava
o que entendeu de cada uma. O atualizar_servidor.sh roda com o código atual (/opt/cupula) e com o novo, e compara.
Uso: python regressao.py <pasta do código> <saída.json>
"""
import json
import multiprocessing
import os
import sys

sys.path.insert(0, sys.argv[1])
sys.path.append("/opt/cupula")
import resultados as r  # noqa: E402

DADOS = "/opt/cupula/cupula_tips.json"
PRINTS = "/opt/cupula/cupula_prints"

tips = json.load(open(DADOS, encoding="utf-8"))["tips"]


def reler(lote):
    saida = {}
    for chave, t in lote:
        texto = t.get("texto") or ""
        try:  # 1) só o texto guardado
            n = r.entender(texto, "")
            saida[f"{chave} [texto]"] = [r.descricao(n), n.get("odd")] if n.get("tipo") else None
        except Exception as ex:
            saida[f"{chave} [texto]"] = f"ERRO {ex}"
        base = str(t.get("msg_id")).split("#")[0]
        arq = f"{PRINTS}/{base}.jpg.txt"
        if "#" in str(t.get("msg_id")) or not os.path.exists(arq):
            continue
        ocr = open(arq, encoding="utf-8").read()
        i = texto.find(ocr[:30])
        legenda = texto[:i].strip() if i > 0 else ""
        try:  # 2) legenda + OCR do print (como chega do Telegram)
            n = r.entender(legenda, ocr)
            saida[f"{chave} [print]"] = [r.descricao(n), n.get("odd"), n.get("times"), n.get("casa")] if n.get("tipo") else None
        except Exception as ex:
            saida[f"{chave} [print]"] = f"ERRO {ex}"
    return saida


# 21/12: 2 processos por versão (o servidor tem 4 núcleos; as tips são independentes): metade do tempo, mesmas tips
itens = list(tips.items())
lotes = [itens[i:i + 100] for i in range(0, len(itens), 100)]
saida = {}
with multiprocessing.get_context("fork").Pool(2) as pool:
    for parte in pool.imap(reler, lotes):
        saida.update(parte)

json.dump(saida, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
