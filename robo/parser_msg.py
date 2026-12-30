"""Lê a mensagem de super odd do Telegram e transforma em dados."""
import re
import unicodedata
from dataclasses import dataclass, field


@dataclass
class SuperOdd:
    casa: str
    jogo: str
    liga: str
    mercado: str          # ex.: "Atlanta Hawks Pontos Totais (incluindo Prorrogação)"
    lado: str             # ex.: "Menos de 111.5"
    odd: float
    odd_normal: float | None = None
    vale_pct: float | None = None
    limite: float | None = None
    justa: float | None = None
    link: str | None = None
    tipo: str = ""
    msg_id: int | None = None
    texto_original: str = field(default="", repr=False)

    def chave(self) -> str:
        """Identifica a aposta para não repetir (o mesmo sinal pode vir de vários grupos)."""
        return f"{norm(self.casa)}|{norm(self.jogo)}|{norm(self.mercado)}|{norm(self.lado)}|{self.odd:.2f}"


def norm(txt: str) -> str:
    """minúsculas, sem acento, vírgula vira ponto, espaços únicos."""
    txt = unicodedata.normalize("NFKD", txt or "")
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    txt = txt.lower().replace(",", ".")
    return re.sub(r"\s+", " ", txt).strip()


def num_odd(s: str) -> float:
    return float(s.strip().replace(",", "."))


def num_reais(s: str) -> float:
    s = s.strip()
    if "," in s:                      # 1.000,50
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):   # 1.000
        s = s.replace(".", "")
    return float(s)


_NUM = r"(\d+(?:[.,]\d+)*)"


def parse(texto: str, link: str | None = None) -> SuperOdd | None:
    """Devolve SuperOdd ou None se a mensagem não for uma super odd reconhecível."""
    if not texto:
        return None
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]

    m_casa = re.search(r"super\s*odds?\s*[·\-|:]\s*(.+)", texto, re.I)
    m_odd = re.search(r"📈\s*" + _NUM, texto)
    if not (m_casa and m_odd):
        return None
    # "Super Odd · Trunfobet · 🥇 Golden Boost" -> casa "Trunfobet", tipo "Golden Boost"
    partes = [p.strip() for p in m_casa.group(1).split("\n")[0].split("·")]
    casa = partes[0]
    tipo = re.sub(r"^[^\wÀ-ÿ]+", "", partes[1]).strip() if len(partes) > 1 else ""

    # linha do jogo: "🏀 Time A x Time B · Liga"
    jogo, liga, idx_jogo = "", "", None
    for i, l in enumerate(linhas):
        m = re.search(r"(.+?\s+(?:x|vs\.?|v)\s+.+?)\s*·\s*(.+)$", l, re.I)
        if m and "super odd" not in l.lower():
            jogo = re.sub(r"^[^\wÀ-ÿ]+", "", m.group(1)).strip()   # tira emoji do começo
            liga = m.group(2).strip()
            idx_jogo = i
            break

    # linha do mercado: primeira linha depois do jogo com "mercado: lado"
    mercado, lado = "", ""
    inicio = (idx_jogo + 1) if idx_jogo is not None else 0
    for l in linhas[inicio:]:
        if l.startswith("📈"):
            break
        if ":" in l:
            if " + " in l and l.count(":") > 1:
                return None          # múltipla: o bot só sabe apostar card simples
            mercado, lado = [p.strip() for p in l.rsplit(":", 1)]
            break
    if not (jogo and mercado and lado):
        return None

    def busca(padrao, conv):
        m = re.search(padrao, texto, re.I)
        return conv(m.group(1)) if m else None

    return SuperOdd(
        casa=casa,
        jogo=jogo,
        liga=liga,
        mercado=mercado,
        lado=lado,
        odd=num_odd(m_odd.group(1)),
        odd_normal=busca(r"normal\s*" + _NUM, num_odd),
        vale_pct=busca(r"vale\s*" + _NUM + r"\s*%", num_odd),
        limite=busca(r"limite\s*R\$\s*" + _NUM, num_reais),
        justa=busca(r"justa\s*" + _NUM, num_odd),
        link=link,
        tipo=tipo,
        texto_original=texto,
    )
