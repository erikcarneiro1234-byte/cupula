"""
Lê o print de um bilhete da Bookmaker (OCR do Windows) e devolve os dados da aposta.
Feito para o layout do bilhete: "Single · data" / liga / times à esquerda,
mercado e escolha no meio, odd à direita, "Bet" e "Possible win" embaixo.
"""
import re
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image

import ocr_windows

STATUS = {  # palavra no canto do bilhete -> resultado
    "accepted": None, "pending": None, "open": None,
    "won": "green", "win": "green", "lost": "red", "lose": "red",
    "void": "void", "returned": "void", "refund": "void", "cashout": "cashout", "cashed": "cashout",
    "declined": "recusada", "rejected": "recusada", "canceled": "recusada", "cancelled": "recusada",
}
_NUM = r"(\d+(?:[.,]\d+)?)"


def _numero(texto):
    m = re.search(_NUM, texto.replace(" ", ""))
    return float(m.group(1).replace(",", ".")) if m else None


def data_do_jogo(texto, referencia):
    """Converte o "Today"/"Tomorrow"/"02.10" do bilhete numa data. `referencia` = dia em que o print foi mandado."""
    from datetime import timedelta
    if not texto:
        return None
    t = texto.strip().lower()
    for palavra, dias in (("today", 0), ("hoje", 0), ("tomorrow", 1), ("amanhã", 1), ("amanha", 1), ("yesterday", -1), ("ontem", -1)):
        if t.startswith(palavra):
            return referencia + timedelta(days=dias)
    m = re.search(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?", t)
    if m:
        ano = int(m.group(3)) if m.group(3) else referencia.year
        ano += 2000 if ano < 100 else 0
        try:
            return referencia.replace(year=ano, month=int(m.group(2)), day=int(m.group(1)))
        except ValueError:
            return None
    return None


MESES_PT = {m: i for i, m in enumerate("jan fev mar abr mai jun jul ago set out nov dez".split(), 1)}
MERCADOS_4C = {"moneyline": "Vencedor", "spread": "Handicap", "total": "Total", "totals": "Total",
               "run line": "Handicap", "puck line": "Handicap", "draw no bet": "Empate anula"}


def _linha_ou(token):
    """"O3.5"/"03.5"/"OL5"/"Ol.5"/"U2.5" -> "Over 3.5" etc. O OCR troca 1 por l/L/I e às vezes some o ponto
    (as linhas de prop terminam em .5: "15" -> 1.5)."""
    m = re.fullmatch(r"([OoUu0])\s*([\dlLI|]+)(?:[.,]([\dlLI|]+))?", token.strip())
    if not m:
        return None
    num = lambda x: re.sub(r"[lLI|]", "1", x or "")
    inteiro, dec = num(m.group(2)), num(m.group(3))
    if not dec and len(inteiro) >= 2 and inteiro.endswith("5"):
        inteiro, dec = inteiro[:-1], "5"
    valor = f"{inteiro}.{dec}" if dec else inteiro
    return f'{"Under" if m.group(1) in "Uu" else "Over"} {valor}'


def _titulo(texto):
    """"PHILADELPHIA 76ERS" -> "Philadelphia 76ers" (o .title() faria "76Ers"); "SanAntonio" -> "San Antonio"."""
    texto = re.sub(r"([a-z])([A-Z])", r"\1 \2", texto)
    return " ".join(p[:1].upper() + p[1:].lower() for p in texto.split())


def _tem_hora(texto):
    return bool(re.search(r"\d{1,2}[:.\-]\d{2}(?!\d)|(?<!\d)([01]\d|2[0-3])[0-5]\d(?!\d)", texto or ""))


def _data_pt(texto, hoje):
    """"21 out 21:10" / "11:43 21 out" -> datetime (ano: o mais perto de hoje)."""
    # "11:43 21 out" (hora antes da data): o OCR troca/some os separadores ("1.311 23 out", "14-2123 out",
    # "12-00 23 out"); pelos dígitos em sequência é sempre HHMM + DD
    t = re.match(r"\s*([\d:.\-\s]+?)\s*([a-zç]{3})\w*", texto.lower())
    if t and t.group(2) in MESES_PT:
        digitos = re.sub(r"\D", "", t.group(1))
        if len(digitos) in (5, 6):
            hh, mm, dd = int(digitos[:-4]), int(digitos[-4:-2]), int(digitos[-2:])
            if hh < 24 and mm < 60 and 1 <= dd <= 31:
                d = datetime(hoje.year, MESES_PT[t.group(2)], dd, hh, mm)
                if (d - datetime.combine(hoje, datetime.min.time())).days > 180:
                    d = d.replace(year=d.year - 1)
                return d
    m = re.search(r"(\d{1,2})\s+([a-zç]{3})\w*", texto.lower())
    h = re.search(r"(\d{1,2})[:.\-](\d{2})(?!\d)", texto)  # "12-00": o OCR também lê ":" como "-"  # o OCR às vezes lê "19:00" como "19.00"
    if not h:  # ... ou perde os dois-pontos: "21 out 2030" = 20:30
        h = re.search(r"(?<!\d)([01]\d|2[0-3])([0-5]\d)(?!\d)", texto)
    if not m or m.group(2) not in MESES_PT:
        return None
    d = datetime(hoje.year, MESES_PT[m.group(2)], int(m.group(1)),
                 int(h.group(1)) if h else 0, int(h.group(2)) if h else 0)
    if (d - datetime.combine(hoje, datetime.min.time())).days > 180:  # virada de ano
        d = d.replace(year=d.year - 1)
    return d


_DINHEIRO = re.compile(r"^\s*[\$9Ss5]?\s*\d+([.,][\doO]{2})?\s*$")  # "$15.00", "$15" (o $ pode virar 9)


def _candidatos_dinheiro(texto):
    """Leituras possíveis de um valor em dólar. "$25.00" -> [25.0]; "925.00" -> [925.0, 25.0] (o "$" pode ter virado 9)."""
    t = (texto or "").strip().replace("o", "0").replace("O", "0").replace(" ", "")
    if t.startswith("$"):
        cands = [_numero(t[1:])]
    else:
        cands = [_numero(t)] if re.match(r"^\d", t) else []
        if re.match(r"^[9Ss5]\d", t):
            cands.append(_numero(t[1:]))
    for c in list(cands):  # sem o ponto decimal: 2038 -> 20.38 (os centavos sempre têm 2 dígitos)
        if c is not None and c == int(c) and c >= 100:
            cands.append(c / 100)
    return [c for c in cands if c is not None]


def _risco_e_ganho(txt_risco, txt_ganho, odd_casa=None):
    """Escolhe a leitura de risco e a ganhar que combina com a odd (a ganhar ≈ risco × (odd − 1))."""
    rs, gs = _candidatos_dinheiro(txt_risco), _candidatos_dinheiro(txt_ganho)
    if not rs or not gs:
        return None, None
    pares = [(r, g) for r in rs for g in gs if r > 0]
    if odd_casa and odd_casa > 1:
        r, g = min(pares, key=lambda p: abs(p[1] / p[0] - (odd_casa - 1)))
        esperado = round(r * (odd_casa - 1), 2)
        if abs(g - esperado) > max(0.05, esperado * 0.005):
            # nenhuma leitura bate com a odd (ex.: "$2038" para $20.58): vale o risco × (odd − 1)
            g = esperado
        return r, g
    # sem odd: prefere a leitura que começou com "$"; senão a primeira (sem cortar dígito)
    return pares[0]


def ler_4casters(linhas, largura, hoje):
    """Bilhete da 4casters: "NBA MONEYLINE" / "519 Time A @520 Time B" / "21 out 21:10" / escolha + odd /
    RISCO, PARA GANHAR, CORRESPONDIDAS (hora da aposta), ID DA APOSTA."""
    textos = [l["texto"].strip() for l in linhas]

    def abaixo(rotulo, coluna_direita=False):
        r = next((l for l in linhas if l["texto"].strip().upper() == rotulo), None)
        if not r:
            return None
        cands = [l for l in linhas if l["y"] > r["y"] and abs(l["x"] - r["x"]) < largura * 0.1]
        return min(cands, key=lambda l: l["y"])["texto"].strip() if cands else None

    dados = {"texto_lido": textos, "casa": "4casters", "tipo": "Single"}
    jogo_l = next((l for l in linhas if "@" in l["texto"]), None)
    if jogo_l:
        fora, casa = [re.sub(r"^\s*\d+\s*", "", p).strip() for p in jogo_l["texto"].split("@", 1)]
        separa = lambda t: re.sub(r"([a-z])([A-Z])", r"\1 \2", t)  # "SanAntonio" -> "San Antonio"
        dados["jogo"] = f"{_titulo(fora)} × {_titulo(casa)}" if fora.isupper() else f"{separa(fora)} × {separa(casa)}"
        cab = [l for l in linhas if l["y"] < jogo_l["y"] - 5 and l["texto"].strip().upper() == l["texto"].strip()
               and len(l["texto"].strip()) > 1 and l["texto"].strip().lower() != "x"]
        if cab:
            partes = cab[-1]["texto"].split()
            dados["liga"] = partes[0]
            merc = " ".join(partes[1:]).lower()
            dados["mercado"] = next((pt for en, pt in MERCADOS_4C.items() if merc.startswith(en)), merc.title() or None)
        depois = [l for l in linhas if l["y"] > jogo_l["y"] + 10]
        data_l = next((l for l in depois if _data_pt(l["texto"], hoje)), None)
        if data_l:
            inicio = _data_pt(data_l["texto"], hoje)
            if _tem_hora(data_l["texto"]):  # sem hora lida, o painel usa o horário da tip (melhor que 00:00)
                dados["inicio"] = inicio.isoformat(timespec="minutes")
            dados["data_jogo"] = inicio.date().isoformat()
            # escolha (esquerda) e odd (direita) na linha seguinte à data
            prox = sorted([l for l in linhas if l["y"] > data_l["y"] + 10], key=lambda l: l["y"])
            esquerda = [l for l in prox if l["x"] < largura * 0.6]  # ignora restos da tela de trás na borda ("ACE")
            if esquerda:
                y = esquerda[0]["y"]
                mesma = [l for l in prox if abs(l["y"] - y) < 15]
                esq = [l for l in mesma if l["x"] < largura * 0.6]
                dir_ = [l for l in mesma if l["x"] >= largura * 0.6 and _numero(l["texto"]) is not None]
                if esq:
                    dados["escolha"] = esq[0]["texto"].strip()
                if dir_:
                    dados["odd_casa"] = _numero(dir_[0]["texto"])
    dados["stake"], dados["ganho"] = _risco_e_ganho(abaixo("RISCO"), abaixo("PARA GANHAR"), dados.get("odd_casa"))
    if dados.get("stake") and dados.get("ganho") is not None:
        dados["possivel"] = round(dados["stake"] + dados["ganho"], 2)
        dados["odd"] = round(dados["possivel"] / dados["stake"], 2)  # odd real do bilhete (risco + a ganhar)
    feita = _data_pt(abaixo("CORRESPONDIDAS") or "", hoje)
    if feita:
        dados["quando"] = feita.isoformat()
    ident = abaixo("ID DA APOSTA")
    if ident and re.fullmatch(r"[0-9a-f]{12,}", ident.lower()):
        dados["id_casa"] = ident.lower()
    junto = " ".join(textos).lower()
    dados["status"] = next((st for padrao, st in STATUS_4C if re.search(padrao, junto)), None)
    faltando = [n for n, k in [("risco", "stake"), ("para ganhar", "ganho"), ("jogo", "jogo"), ("escolha", "escolha")]
                if dados.get(k) is None]
    if faltando:
        raise ValueError("não consegui ler: " + ", ".join(faltando))
    return dados


STATUS_4C = [(r"\b(aceita|pendente|aberta|correspondida)\b", None), (r"\b(ganhou|ganha|vencedora|won)\b", "green"),
             (r"\b(perdeu|perdida|lost)\b", "red"), (r"(cancelad|anulad|\bpush\b|devolvid|\bvoid\b|reembols)", "void")]


def _cor_da_linha(img, largura, y):
    """Cor de fundo da linha da aposta: rosa = perdeu, verde = ganhou, outra (azulado/branco) = em aberto."""
    pts = [img.getpixel((int(largura * fx), int(y - dy))) for fx in (0.06, 0.08, 0.10) for dy in (10, 30, 50)
           if 0 <= y - dy < img.height]
    if not pts:
        return None
    r, g, b = (sorted(p[i] for p in pts)[len(pts) // 2] for i in range(3))
    if r > b + 15 and r > g + 10:
        return "red"
    if g > r + 10 and g >= b:
        return "green"
    return None


def _jogo_completo(jl, linhas, largura):
    """Texto do jogo, juntando a continuação da linha de baixo quando o nome quebra."""
    texto = jl["texto"]
    seguinte = [l for l in linhas if 0 < l["y"] - jl["y"] < max(60, largura * 0.045) and abs(l["x"] - jl["x"]) < largura * 0.03
                and re.fullmatch(r"[A-Za-zÀ-ú .'&-]+", l["texto"].strip())]
    if seguinte and "•" not in texto:
        texto += " " + min(seguinte, key=lambda l: l["y"])["texto"].strip()
    return texto


def ler_4casters_resultado(linhas, largura, hoje):
    """Resumo das resolvidas (uma linha por aposta, o print pode ter várias):
    "JOCK LANDALE (REBOUNDS)" / "ATLANTA HAWKS @ ORLANDO MAGIC • 20:00 21 OUT" (ou "- 20:10 23 OUT") / -14.89 / -0.12.
    1º valor = resultado, 2º = taxa; resultado + taxa = o que entrou/saiu do saldo."""
    sinal = re.compile(r"\s*[+\-−–]\s*\d+[.,]\d{2}\s*")
    num = lambda t: float(re.sub(r"[−–]", "-", t).replace(" ", "").replace(",", "."))
    saida = []
    for jl in [l for l in linhas if "@" in l["texto"]]:
        jogo_txt = re.split(r"\s*[•·]\s*|\s+-\s+(?=\d)", _jogo_completo(jl, linhas, largura))[0]
        fora, casa = [re.sub(r"^\s*\d+\s*", "", p).strip() for p in jogo_txt.split("@", 1)]
        d = {"casa": "4casters", "tipo": "resultado", "jogo": f"{_titulo(fora)} × {_titulo(casa)}",
             "texto_lido": [l["texto"] for l in linhas]}
        # nome do jogador: a linha logo acima do jogo (centralizada, não alinhada com o jogo)
        acima = [l for l in linhas if 0 < jl["y"] - l["y"] < 80 and l["x"] < largura * 0.5 and not sinal.fullmatch(l["texto"])]
        if acima:
            d["prop"] = re.sub(r"^[^A-Za-z]+", "", max(acima, key=lambda l: l["y"])["texto"]).strip().title()
        data = _data_pt(jl["texto"], hoje)
        if data:
            d["data_jogo"] = data.date().isoformat()
        # valores da MESMA linha (ficam na altura do nome, um pouco acima do jogo)
        valores = sorted([l for l in linhas if sinal.fullmatch(l["texto"]) and -80 < l["y"] - jl["y"] < 20],
                         key=lambda l: l["x"])
        if not valores:
            continue
        d["pnl"] = num(valores[0]["texto"])
        d["status"] = "green" if d["pnl"] > 0 else "red" if d["pnl"] < 0 else "void"
        if len(valores) > 1:  # 1º + 2º = resultado exato da aposta (ex.: +7.78 - 0.08 = +7.70 = o "a ganhar")
            d["liquido"] = round(d["pnl"] + num(valores[1]["texto"]), 2)
        saida.append(d)
    if not saida:
        raise ValueError("não achei o resultado no resumo da 4casters")
    return saida if len(saida) > 1 else saida[0]


def ler_4casters_lista(linhas, largura, hoje, img=None):
    """Lista "Apostas pendentes" da 4casters, uma linha por aposta:
    21:10 21 OUT | IND PACERS 1.699 / 519 IND PACERS @ 520 NOP PELICANS | $15.11 | $10.53 | ACEITA | 11:43 21 OUT.
    Devolve uma aposta por linha (o print pode ter várias)."""
    saida = []
    for jl in [l for l in linhas if "@" in l["texto"]]:
        faixa = [l for l in linhas if jl["y"] - 130 <= l["y"] <= jl["y"] + 50]  # seleção pode ocupar 2 linhas
        d = {"casa": "4casters", "tipo": "Single", "texto_lido": [l["texto"] for l in faixa]}
        fora, casa = [re.sub(r"^\s*\d+\s*", "", p).strip() for p in _jogo_completo(jl, linhas, largura).split("@", 1)]
        d["jogo"] = f"{_titulo(fora)} × {_titulo(casa)}"
        bloco = sorted([l for l in faixa if l["y"] < jl["y"] - 5 and abs(l["x"] - jl["x"]) < largura * 0.06],
                       key=lambda l: l["y"])
        sel = [l for l in bloco if re.search(r"(\d+[.,]\d+|\d{4})\s*$", l["texto"])]  # "2284" = odd sem o ponto
        if sel:
            t = " ".join(l["texto"].strip() for l in bloco if l["y"] <= sel[-1]["y"] + 5)
            # a odd da 4casters tem 3 casas ("1.699"); assim "OVER 220.5 1.952" não se confunde mesmo se o OCR grudar
            m = (re.match(r"(.*?)\s*((?<![\d.])\d{1,2}[.,]\d{3}|\d[.,]\d{3})\s*$", t)
                 or re.match(r"(.*\S)\s+(\d+[.,]\d+)\s*$", t)
                 or re.match(r"(.*\S)\s+(\d)(\d{3})\s*$", t))  # "2284" = 2.284
            if m:
                escolha = re.sub(r"^[^A-Za-z0-9]+", "", m.group(1)).strip()
                escolha = re.sub(r"^[a-z]\s+(?=[A-Z])", "", escolha)  # ícone lido como letra ("g TYRESE MAXEY")
                # prop de jogador: "JOCK LANDALE (REBOUNDS) O3.5" -> prop + linha
                prop = ""
                pm = re.match(r"(.*\))\s*(.*)$", escolha.replace(")", ") ", 1).strip() if ")" in escolha else escolha)
                if pm:
                    prop, escolha = pm.group(1).strip().title(), pm.group(2).strip()
                # "O3.5" / "U 2.5" (o OCR lê o O como 0: "03.5") -> Over 3.5 / Under 3.5
                escolha = _linha_ou(escolha) or escolha.title()
                # bilhete aberto (clicado): o cabeçalho diz "Over 2.5 1.733 | Risco $5.00 | Ganho $3.67";
                # o "Over"/"Under" escrito por extenso é mais confiável que o "O2.5" da linha (lido como "025")
                cab = next((re.match(r"\s*(Over|Under)\s*(\d+[.,]5)", l["texto"], re.I) for l in linhas
                            if "risco" in l["texto"].lower() and re.match(r"\s*(Over|Under)", l["texto"], re.I)), None)
                if cab and len(saida) == 0 and sum("@" in l["texto"] for l in linhas) == 1:
                    escolha = f'{cab.group(1).title()} {cab.group(2).replace(",", ".")}'
                escolha = f"{prop} {escolha}".strip()
                odd_txt = f"{m.group(2)}.{m.group(3)}" if m.lastindex == 3 else m.group(2)
                d["escolha"], d["odd_casa"] = escolha, float(odd_txt.replace(",", "."))
        datas = sorted([l for l in faixa if _data_pt(l["texto"], hoje)], key=lambda l: l["x"])
        if datas:
            inicio = _data_pt(datas[0]["texto"], hoje)
            d["data_jogo"] = inicio.date().isoformat()
            if _tem_hora(datas[0]["texto"]):
                d["inicio"] = inicio.isoformat(timespec="minutes")
        ordem = any(re.search(r"EXPIRA|EDITAR ORDEM", l["texto"].upper()) for l in linhas)
        if ordem:
            d["ordem"] = True  # "Ordens em aberto": a 2ª data é a EXPIRAÇÃO da ordem
        elif len(datas) > 1:
            d["quando"] = _data_pt(datas[-1]["texto"], hoje).isoformat()
        dinheiro = sorted([l for l in faixa if _DINHEIRO.match(l["texto"]) and l["x"] > largura * 0.4], key=lambda l: l["x"])
        if len(dinheiro) >= 2:
            d["stake"], d["ganho"] = _risco_e_ganho(dinheiro[0]["texto"], dinheiro[1]["texto"], d.get("odd_casa"))
        if d.get("stake"):
            d["possivel"] = round(d["stake"] + d["ganho"], 2)
            d["odd"] = round(d["possivel"] / d["stake"], 2) if d["stake"] else None
        texto = " ".join(l["texto"] for l in faixa).lower()
        d["status"] = next((s for padrao, s in STATUS_4C if re.search(padrao, texto)), None)
        cor = _cor_da_linha(img, largura, jl["y"]) if img is not None else None
        if cor:  # bilhete resolvido: o texto continua "ACEITA", o resultado está na cor da linha
            d["status"] = cor
        if d.get("odd_casa") and d.get("odd") and abs(d["odd_casa"] / d["odd"] - 1) > 0.05:
            d.pop("odd_casa")  # leitura estranha da odd: fica só a odd calculada pelo risco/a ganhar
        if all(d.get(k) is not None for k in ("stake", "ganho", "escolha")):
            saida.append(d)
    if not saida:
        raise ValueError("não consegui ler a lista da 4casters (risco, a ganhar ou escolha)")
    return saida


def ler_4casters_celular(linhas, largura, hoje, img):
    """Cartão do app no celular: seleção + odd (2 casas), jogo com "@", "20/21" (risco/a ganhar arredondados).
    Só serve para FECHAR uma aposta já registrada (a cor do cartão diz o resultado)."""
    saida = []
    for jl in [l for l in linhas if "@" in l["texto"]]:
        acima = sorted([l for l in linhas if 0 < jl["y"] - l["y"] < 320], key=lambda l: l["y"])
        texto = " ".join(l["texto"].strip() for l in acima if abs(l["x"] - jl["x"]) < largura * 0.12)
        fora, casa = [re.sub(r"^\s*\d+\s*", "", p).strip() for p in _jogo_completo(jl, linhas, largura).split("@", 1)]
        d = {"casa": "4casters", "tipo": "resultado_cor", "jogo": f"{_titulo(fora)} × {_titulo(casa)}",
             "texto_lido": [l["texto"] for l in acima]}
        pm = re.search(r"([A-Za-zÀ-ú .'-]+\([^)]*\))", texto)
        if pm:
            d["prop"] = pm.group(1).strip().title()
        ou = re.search(r"\b([OoUu0]\s*[\dlLI|]+(?:[.,][\dlLI|]+)?)\b", texto[pm.end():] if pm else texto)
        if ou:
            d["linha"] = _linha_ou(ou.group(1))
        rg = next((re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", l["texto"]) for l in acima
                   if re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", l["texto"])), None)
        if rg:
            d["stake_aprox"], d["ganho_aprox"] = int(rg.group(1)), int(rg.group(2))
        d["status"] = _cor_da_linha(img, largura, jl["y"]) if img is not None else None
        saida.append(d)
    if not saida:
        raise ValueError("não reconheci o cartão da 4casters")
    return saida


def _escolha_suspeita(escolha):
    """Leitura ruim do OCR: número enorme no lugar da linha ("13325" = U32.5) ou palavras grudadas ("TYRESEMAXEY")."""
    return bool(escolha) and bool(re.search(r"\b\d{4,}\b|[A-Za-z]{14,}", escolha))


def ler_print(caminho, hoje=None):
    """Lê com ampliação 2x; se a escolha sair suspeita, relê mais ampliado e usa a escolha da 2ª leitura."""
    r = _ler_print(caminho, hoje, esc=2)
    lista = r if isinstance(r, list) else [r]
    if any(_escolha_suspeita(d.get("escolha")) for d in lista):
        try:
            r2 = _ler_print(caminho, hoje, esc=4)
            for d in lista:
                if _escolha_suspeita(d.get("escolha")):
                    par = next((x for x in (r2 if isinstance(r2, list) else [r2])
                                if x.get("stake") == d.get("stake") and not _escolha_suspeita(x.get("escolha"))), None)
                    if par and par.get("escolha"):
                        d["escolha"] = par["escolha"]
        except Exception:
            pass
    return r


def _ler_print(caminho, hoje=None, esc=2):
    """Devolve dict com os dados ou levanta ValueError dizendo o que faltou."""
    original = Image.open(caminho).convert("RGB")
    img = original.resize((original.width * 2, original.height * 2), Image.LANCZOS)  # ampliar melhora muito o OCR
    # print pequeno: amplia mais para o OCR (2x lia "U32.5" como "13325"); as posições voltam para a escala 2x,
    # que é a usada nas regras de posição abaixo
    grande = original.resize((original.width * esc, original.height * esc), Image.LANCZOS) if esc > 2 else img
    tmp = Path(tempfile.gettempdir()) / "bookmaker_ocr.png"
    grande.save(tmp)
    linhas, largura, _ = ocr_windows.ler_imagem(tmp)
    if esc > 2:
        f = 2 / esc
        linhas = [dict(l, x=l["x"] * f, y=l["y"] * f) for l in linhas]
        largura = largura * f
    linhas = [l for l in linhas if len(l["texto"].strip()) > 1]
    linhas.sort(key=lambda l: (l["y"], l["x"]))
    textos = [l["texto"] for l in linhas]
    if any(t.strip().upper() == "RISCO" for t in textos) and any("PARA GANHAR" in t.upper() for t in textos):
        return ler_4casters(linhas, largura, hoje or datetime.now().date())
    if any("@" in t for t in textos) and sum(bool(_DINHEIRO.match(t)) for t in textos) >= 2:
        return ler_4casters_lista(linhas, largura, hoje or datetime.now().date(), img)  # lista: pode ter várias
    if any("@" in t for t in textos) and any(re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", t) for t in textos):
        return ler_4casters_celular(linhas, largura, hoje or datetime.now().date(), img)  # cartão do celular
    if any("@" in t for t in textos) and any(re.fullmatch(r"\s*[+\-−–]\s*\d+[.,]\d{2}\s*", t) for t in textos):
        return ler_4casters_resultado(linhas, largura, hoje or datetime.now().date())  # resumo da resolvida

    dados = {"texto_lido": textos}

    # cabeçalho: "Single • 30.09.2026, 11:21 PM"
    cab = next((l for l in linhas if re.search(r"\d{2}\.\d{2}\.\d{4}", l["texto"])), None)
    if cab:
        m = re.search(r"(\d{2})\.(\d{2})\.(\d{4}),?\s*(\d{1,2}):(\d{2})\s*([AP]M)?", cab["texto"], re.I)
        h, mi = int(m.group(4)), int(m.group(5))
        if m.group(6):
            h = h % 12 + (12 if m.group(6).upper() == "PM" else 0)
        dados["quando"] = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), h, mi).isoformat()
        dados["tipo"] = cab["texto"].split("•")[0].split("·")[0].strip()

    # situação (Accepted / Won / Lost ...)
    for l in linhas:
        palavra = re.sub(r"[^a-z]", "", l["texto"].lower().split()[-1]) if l["texto"].split() else ""
        if palavra in STATUS and l["x"] > largura * 0.6:
            dados["status"] = STATUS[palavra]
            break

    # liga: "Argentina • Copa Argentina • Today"
    liga = next((l for l in linhas if l is not cab and l["texto"].count("•") + l["texto"].count("·") >= 1
                 and l["x"] < largura * 0.4), None)
    if liga:
        partes = [p.strip() for p in re.split(r"[•·]", liga["texto"]) if p.strip()]
        dados["liga"] = partes[1] if len(partes) >= 3 else partes[0]
        # último pedaço = quando é o JOGO ("Today", "Tomorrow", "02.10", "02.10.2026 20:00"...)
        dados["dia_jogo_texto"] = partes[-1] if len(partes) >= 2 else None

    # "Bet" / "Possible win" e os valores logo abaixo
    def valor_abaixo(rotulo):
        r = next((l for l in linhas if l["texto"].strip().lower().startswith(rotulo)), None)
        if not r:
            return None, None
        abaixo = [l for l in linhas if l["y"] > r["y"] and abs(l["x"] - r["x"]) < largura * 0.08 and _numero(l["texto"]) is not None]
        return (_numero(abaixo[0]["texto"]) if abaixo else None), r

    dados["stake"], rot_bet = valor_abaixo("bet")
    dados["possivel"], _ = valor_abaixo("possible")

    # times: coluna da esquerda, entre a liga e o "Bet"
    y_min = liga["y"] if liga else (cab["y"] if cab else 0)
    y_max = rot_bet["y"] if rot_bet else 10 ** 9
    times = [l["texto"].strip() for l in linhas if y_min < l["y"] < y_max and l["x"] < largura * 0.45]
    dados["times"] = times

    # odd: número sozinho na coluna da direita, na altura dos times
    odds = [l for l in linhas if y_min < l["y"] < y_max and l["x"] > largura * 0.75 and re.fullmatch(r"\W*\d+[.,]\d+\W*", l["texto"].strip())]
    dados["odd"] = _numero(odds[0]["texto"]) if odds else None

    # mercado e escolha: coluna do meio (primeira linha = mercado, seguinte = escolha)
    meio = [l["texto"].strip() for l in linhas if y_min < l["y"] < y_max and largura * 0.4 <= l["x"] <= largura * 0.75]
    dados["mercado"] = meio[0] if meio else None
    dados["escolha"] = " ".join(meio[1:]) if len(meio) > 1 else None

    if dados.get("odd") is None and dados.get("stake") and dados.get("possivel"):
        dados["odd"] = round(dados["possivel"] / dados["stake"], 2)

    if dados.get("status") == "recusada":  # a casa recusou a aposta (Declined): não é aposta
        dados["jogo"] = " × ".join(times[:2])
        return dados
    faltando = [n for n, k in [("valor apostado", "stake"), ("odd", "odd"), ("times", "times"), ("escolha", "escolha")] if not dados.get(k)]
    if faltando:
        raise ValueError("não consegui ler: " + ", ".join(faltando))
    dados["jogo"] = " × ".join(times[:2]) if len(times) <= 2 else " / ".join(times)
    dados.setdefault("status", None)
    return dados


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(ler_print(sys.argv[1]), ensure_ascii=False, indent=1))
