"""2º leitor de prints (RapidOCR, roda na própria máquina, grátis) — pedido do usuário, 16/11/2026.

O Tesseract erra números que decidem a aposta (Roschon Johnson "U16.5" lido como "U6.5"; odd "2.17" lida como "217").
O RapidOCR acerta os números mas gruda as palavras ("SantiAldama-Totalderebotes"), então ele é CONFERENTE:
 1. tip registrada a partir de um print: a linha e a odd têm que aparecer também na leitura dele. Se não aparecem:
    - o número que ELE leu também está na leitura do Tesseract (o Tesseract leu os dois e escolheu o errado) e a legenda
      não diz o contrário -> corrige sozinho e te avisa no privado;
    - senão -> te avisa no privado ("leitura duvidosa"), sem mexer.
 2. print que o Tesseract não entendeu: tenta montar a tip com a leitura dele; só registra se o jogador/times e os
    números baterem com o que o Tesseract (ou a legenda) também leu — senão segue para as não lidas, como antes.
Cada print é lido uma vez: o texto fica em "<print>.alt.txt".
"""
import logging
import re
import threading
import unicodedata
from pathlib import Path

log = logging.getLogger("leitor2")
_motor = None
_trava = threading.Lock()


def _rapid():
    global _motor
    with _trava:
        if _motor is None:
            from rapidocr_onnxruntime import RapidOCR
            _motor = RapidOCR()
        return _motor


def ler(arquivo):
    """Texto do print pelo RapidOCR ("" se não der), linhas na ordem de leitura separadas por " | "."""
    guardado = Path(f"{arquivo}.alt.txt")
    if guardado.exists():
        return guardado.read_text(encoding="utf-8")
    try:
        res, _ = _rapid()(str(arquivo))
    except Exception as ex:
        log.error(f"2º leitor: {arquivo}: {ex}")
        return ""
    caixas = sorted(res or [], key=lambda x: (round(x[0][0][1] / 12), x[0][0][0]))
    texto = " | ".join(x[1] for x in caixas)
    try:
        guardado.write_text(texto, encoding="utf-8")
    except Exception:
        pass
    return texto


def _so_letras(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def _limpo(texto):
    """"O3.5" lido como "03.5" (a letra O vira zero na frente da linha) -> "O3.5"."""
    return re.sub(r"(?<![\w.,])0(\d{1,3}[.,]5)(?![\d])", r"O\1", texto or "")


def _tem_numero(texto, x):
    """O número x aparece sozinho no texto ("U16.5", "16,5", "@2.17", "2.20" = 2.2; 16.5 NÃO conta como 6.5)."""
    if x is None:
        return True
    texto = _limpo(texto)
    for alvo in {f"{x:g}", f"{x:.2f}", f"{x:.1f}"}:
        padrao = re.escape(alvo).replace(r"\.", "[.,]")
        if re.search(rf"(?<![\d.,]){padrao}(?![\d])", texto):
            return True
    return False


def _digitos_em(texto, x):
    """Os dígitos do número aparecem no texto mesmo sem a vírgula (o Tesseract lê "2.17" como "217")."""
    if x is None:
        return False
    d = f"{x:.2f}".replace(".", "").lstrip("0") if x != int(x) else str(int(x))
    d2 = f"{x:g}".replace(".", "")
    return bool(re.search(rf"(?<![\d]){re.escape(d)}(?![\d])", texto or "")) or \
        bool(re.search(rf"(?<![\d]){re.escape(d2)}(?![\d])", texto or ""))


def _linhas_ou(texto):
    """Linhas de over/under escritas no print: "U16.5", "O 3.5", "03.5" (O lido como 0), "Mais de 2,5"."""
    achadas = set()
    for m in re.finditer(r"(?<![\w.])([OU0])\s?(\d{1,3}[.,]5)(?![\d])", _limpo(texto)):
        achadas.add(float(m.group(2).replace(",", ".")))
    for m in re.finditer(r"\b(?:mais|menos|acima|abaixo|over|under)\s+(?:de\s+)?(\d{1,3}[.,]5)(?![\d])", texto or "", re.I):
        achadas.add(float(m.group(1).replace(",", ".")))
    return achadas


def conferir(tipster, msg_id, texto, ocr, arquivo):
    """Tip(s) já registradas deste print: confere linha e odd com o 2º leitor (ver o topo do arquivo)."""
    import cupula
    import privado
    import resultados as r
    alt = ler(arquivo)
    if not alt:
        return
    base = str(msg_id).split("#")[0]
    chaves = [k for k, t in r._ler()["tips"].items()
              if t.get("tipster") == tipster and str(t.get("msg_id")).split("#")[0] == base and t.get("status") == "aberta"]
    simples = [k for k in chaves if not k.endswith("#M") and r._ler()["tips"][k].get("tipo") != "combo"]
    avisos = []
    for chave in simples:
        t = r._ler()["tips"][chave]
        desc = r.descricao(t) if hasattr(r, "descricao") else chave
        # LINHA
        if t.get("linha") is not None and not _tem_numero(alt, t["linha"]) and not _tem_numero(texto, t["linha"]):
            do_alt = {x for x in _linhas_ou(alt) if x != t["linha"]}
            confirmadas = {x for x in do_alt if _tem_numero(ocr, x)}
            if len(simples) == 1 and len(confirmadas) == 1:
                nova = confirmadas.pop()
                with cupula._trava:
                    d = r._ler()
                    if chave in d["tips"] and d["tips"][chave].get("status") == "aberta":
                        d["tips"][chave].update(linha=nova, linha_corrigida_de=t["linha"])
                        r._gravar(d)
                avisos.append(f"✏️ <b>Corrigi a linha</b> de {tipster} #{base}: {desc} — {t['linha']:g} → <b>{nova:g}</b> "
                              f"(os dois leitores viram {nova:g} no print)")
                log.info(f"2º leitor: {chave} linha {t['linha']} -> {nova}")
            elif do_alt and len(simples) == 1:  # (2º leitor sem linha nenhuma, ou bilhete com várias: inconclusivo)
                avisos.append(f"⚠️ <b>Leitura duvidosa</b> em {tipster} #{base}: {desc} — o 2º leitor viu a linha "
                              f"{', '.join(f'{x:g}' for x in sorted(do_alt))} no print, não {t['linha']:g}. Confira.")
        # ODD (só a do print: se a legenda tem a odd, ela vale)
        odd = t.get("odd")
        # odd turbinada que o Tesseract não viu (verde no verde): "3.65 » 4.20" grudado "3.654.20" (24/11 Envios 19463)
        if not odd and t.get("casa") == "BC.Game" and len(simples) == 1 and not chave.endswith("#M"):
            pares = {(float(a), float(b)) for a, b in
                     re.findall(r"(?<![\d.,])(\d{1,2}\.\d{2})[^\d|]{0,3}(\d{1,2}\.\d{2})(?![\d])", alt)}
            pares = {(a, b) for a, b in pares if 1 < a < b < a * 1.6}
            if len(pares) == 1:
                odd = pares.pop()[1]
                with cupula._trava:
                    d = r._ler()
                    if chave in d["tips"] and d["tips"][chave].get("status") == "aberta" and not d["tips"][chave].get("odd"):
                        d["tips"][chave]["odd"] = odd
                        r._gravar(d)
                log.info(f"2º leitor: {chave} odd que faltava -> {odd}")
                continue
        if odd and not _tem_numero(alt, odd) and not _tem_numero(texto, odd) and not _digitos_em(alt, odd):
            odds_alt = {float(x.replace(",", ".")) for x in re.findall(r"(?<![\d.,$])(\d{1,2}[.,]\d{2})(?![\d])", alt)}
            odds_alt = {x for x in odds_alt if 1.01 <= x <= 50}
            confirmadas = {x for x in odds_alt if _tem_numero(ocr, x) or _digitos_em(ocr, x)}
            if len(simples) == 1 and len(confirmadas) == 1:
                nova = confirmadas.pop()
                with cupula._trava:
                    d = r._ler()
                    if chave in d["tips"] and d["tips"][chave].get("status") == "aberta":
                        d["tips"][chave].update(odd=nova, odd_corrigida_de=odd)
                        r._gravar(d)
                avisos.append(f"✏️ <b>Corrigi a odd</b> de {tipster} #{base}: {desc} — @{odd:g} → <b>@{nova:g}</b> "
                              f"(os dois leitores viram {nova:g} no print)")
                log.info(f"2º leitor: {chave} odd {odd} -> {nova}")
            elif odds_alt and len(simples) == 1:
                avisos.append(f"⚠️ <b>Leitura duvidosa</b> em {tipster} #{base}: {desc} — odd @{odd:g} não aparece na "
                              f"leitura do 2º leitor (viu {', '.join(f'@{x:g}' for x in sorted(odds_alt))}). Confira.")
    if avisos:
        try:
            privado.enviar("\n".join(avisos), silencioso=True)
        except Exception as ex:
            log.error(f"2º leitor: aviso no privado falhou -> {ex}")


def tentar_registrar(tipster, msg_id, texto, ocr, arquivo, recebida=None):
    """Print que não virou tip com o Tesseract: tenta com o 2º leitor. Só registra se a tip montada com ele bater com o
    que o Tesseract/legenda também viram (jogador ou times, linha e odd). Devolve True se registrou."""
    import resultados as r
    alt = ler(arquivo)
    if not alt:
        return False
    try:
        tip = r.entender(texto, alt)
    except Exception:
        return False
    # só o caso seguro (teste de 16/11 em 235 não lidas: com regra frouxa saíam múltiplas viradas tip simples, nome
    # grudado "TrevonBrazile-Totalderebotes", prop de jogador virando total do jogo): aposta SIMPLES de jogador, com
    # nome de 2+ palavras escrito igual na leitura do Tesseract/legenda, e linha, lado e odd confirmados por ela
    bruto = f"{texto or ''} {ocr or ''}"
    if re.search(r"m[uú]ltipla|tripla|dupla|escada|individuais|mesmo jogo|combinada|parlay|\bsgp\b|\d\s*jogos\b", bruto, re.I):
        return False
    if not tip or tip.get("tipo") != "jogador" or not tip.get("stat") or tip.get("linha") is None or not tip.get("odd") \
            or tip.get("lado") not in ("over", "under"):
        return False
    nome = tip.get("jogador") or ""
    palavras = [w for w in re.findall(r"[A-Za-zÀ-ú']+", nome) if len(w) >= 2]
    if len(palavras) < 2 or re.search(r"total|over|under|mais|menos|-|rushing|passing|receiving|yards|points|rebounds|assists|pontos|rebotes|assist", nome, re.I):
        return False
    apoio = f"{texto or ''} | {ocr or ''}"
    norm = lambda s: " ".join(re.findall(r"[a-z']+", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()))
    if len(re.findall(r"[A-Za-zÀ-ú]", ocr or "")) < 15:
        # o Tesseract não leu NADA do print (29/11 Lemos 22534 "" e 22560 "& 2.06"): vale o 2º leitor, desde que a
        # legenda confirme o jogador (sobrenome) e a linha ("35+" = Over 34.5; "Anytime" = marca o gol)
        linha, leg = tip["linha"], norm(texto or "")
        if norm(nome).split()[-1] not in leg.split():
            return False
        mais = tip["lado"] == "over" and linha % 1 == 0.5 and \
            re.search(rf"(?<![\d.,]){int(linha + 0.5)}\s*\+", texto or "")
        marca = tip.get("stat") == "G" and tip["lado"] == "over" and linha == 0.5 and \
            re.search(r"anytime|qualquer momento|\bmarca|para marcar|\bgol\b", texto or "", re.I)
        if not (_tem_numero(texto, linha) or mais or marca):
            return False
    else:
        if norm(nome) not in norm(apoio):
            return False  # nome lido só pelo 2º leitor (ele gruda palavras): não arrisca
        for x in (tip.get("linha"), tip.get("odd")):
            if not _tem_numero(apoio, x):
                return False
        lado_txt = r"\b(?:over|mais|acima|o)\b|\bO\s?\d" if tip["lado"] == "over" else r"\b(?:under|menos|abaixo|u)\b|\bU\s?\d"
        if not re.search(lado_txt, apoio, re.I):
            return False
    r.registrar(tipster, msg_id, texto, f"{ocr or ''} | {alt}", recebida)
    base = str(msg_id).split("#")[0]
    feita = any(t.get("tipster") == tipster and str(t.get("msg_id")).split("#")[0] == base for t in r._ler()["tips"].values())
    if feita:
        log.info(f"2º leitor: {tipster} msg {msg_id} registrada com a ajuda do 2º leitor")
    return feita
