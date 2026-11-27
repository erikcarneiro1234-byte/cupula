"""
Confere na Pinnacle quais jogos de futebol têm o mercado "<Time> To Win To Nil 1st Half".
Roda no PC do usuário (dois cliques em CONFERIR.bat). Usa os mesmos dados públicos que o site da Pinnacle carrega.

jogos.txt: um jogo por linha ("Ümraniyespor x Manisa"). Vazio = todos os jogos de futebol de hoje.
Resultado na tela e em resultado.txt.
"""
import json
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASTA = Path(__file__).resolve().parent
API = "https://guest.api.arcadia.pinnacle.com/0.1"
CHAVE = "CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R"  # chave pública que o próprio site usa (se mudar, o erro diz 401/403)
FUTEBOL = 29
BRT = timezone(timedelta(hours=-3))
MERCADO = "to win to nil 1st half"


def pegar(caminho):
    req = urllib.request.Request(API + caminho, headers={
        "X-API-Key": CHAVE, "Accept": "application/json", "Referer": "https://www.pinnacle.com/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"})
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as ex:
            if ex.code in (401, 403):
                sys.exit(f"\nA Pinnacle recusou o acesso (erro {ex.code}). Mande este print para o Claude.")
            if tentativa == 2:
                raise
        except Exception:
            if tentativa == 2:
                raise
        time.sleep(2)


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("ı", "i").replace("İ", "I").replace("ø", "o").replace("æ", "ae")).encode("ascii", "ignore").decode().lower()
    for lixo in (".", "-", "'", "’", "fc ", " fc", "sc ", " sc", "ac ", "cf ", " sk", "fk ", " fk"):
        s = s.replace(lixo, " ")
    return " ".join(s.split())


def parecido(a, b):
    """'M'gladbach' ~ 'Borussia Monchengladbach', 'Forest' ~ 'Nottingham Forest', 'Paris' ~ 'Paris FC'."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    pa, pb = set(a.split()), set(b.split())
    if pa & pb and any(len(p) >= 4 for p in pa & pb):
        return True
    return any(x[:5] == y[:5] and len(x) >= 5 for x in pa for y in pb)


def slug(x):
    x = unicodedata.normalize("NFKD", (x or "").replace("ı", "i")).encode("ascii", "ignore").decode().lower()
    return "-".join("".join(c if c.isalnum() else " " for c in x).split())


def link(m):
    t = times_de(m)
    return (f"https://www.pinnacle.com/en/soccer/{slug((m.get('league') or {}).get('name'))}/"
            f"{slug(t[0])}-vs-{slug(t[1])}/{m['id']}/")


def times_de(m):
    ps = sorted(m.get("participants") or [], key=lambda p: p.get("alignment") != "home")
    return [p.get("name", "") for p in ps]


def ler_lista():
    arq = PASTA / "jogos.txt"
    if not arq.exists():
        return []
    jogos = []
    for linha in arq.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        for sep in (" x ", " X ", " vs ", " v ", " - "):
            if sep in linha:
                a, b = linha.split(sep, 1)
                jogos.append((linha, a.strip(), b.strip()))
                break
    return jogos


def main():
    print("Buscando os jogos de futebol na Pinnacle...")
    tudo = pegar(f"/sports/{FUTEBOL}/matchups?withSpecials=true&brandId=0")
    jogos, especiais = {}, {}
    for m in tudo:
        if m.get("type") == "special" or m.get("special"):
            pai = (m.get("parent") or {}).get("id") or m.get("parentId")
            desc = (m.get("special") or {}).get("description") or ""
            if pai:
                especiais.setdefault(pai, []).append(desc)
        elif m.get("type") == "matchup" and not m.get("parentId") and len(m.get("participants") or []) == 2:
            jogos[m["id"]] = m

    hoje = datetime.now(BRT).date()
    lista = ler_lista()
    alvo = []  # (horário, nome na lista, jogo da Pinnacle ou None)
    if lista:
        for nome, a, b in lista:
            achado = None
            for m in jogos.values():
                t = times_de(m)
                if len(t) == 2 and parecido(a, t[0]) and parecido(b, t[1]) or len(t) == 2 and parecido(a, t[1]) and parecido(b, t[0]):
                    if achado is None or m.get("startTime", "") < achado.get("startTime", ""):
                        achado = m
            alvo.append((achado, nome))
    else:
        for m in jogos.values():
            ini = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00")).astimezone(BRT)
            if ini.date() == hoje and "corners" not in (m.get("league") or {}).get("name", "").lower():
                alvo.append((m, " x ".join(times_de(m))))

    print(f"{len(jogos)} jogos na Pinnacle; conferindo {len(alvo)}...\n")
    linhas = []
    for m, nome in alvo:
        if m is None:
            linhas.append(("99:99", f"❓ {nome}\n   Mercado: jogo NÃO encontrado na Pinnacle"))
            continue
        ini = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00")).astimezone(BRT)
        descs = especiais.get(m["id"])
        if descs is None:  # a lista geral às vezes não traz os especiais: busca os do jogo
            try:
                rel = pegar(f"/matchups/{m['id']}/related")
                descs = [(x.get("special") or {}).get("description") or "" for x in rel if x.get("special")]
            except Exception:
                descs = []
            time.sleep(0.4)
        t = times_de(m)
        tem = {tm: any(MERCADO in d.lower() and parecido(d.lower().split(" to win")[0], tm) for d in descs) for tm in t}
        if all(tem.values()):
            st = "✅ tem (os dois times)"
        elif any(tem.values()):
            st = "⚠️ só " + " / ".join(tm for tm, v in tem.items() if v)
        else:
            st = "❌ NÃO TEM"
        liga = (m.get("league") or {}).get("name", "")
        linhas.append((ini.strftime("%H:%M"), f"⏰ {ini:%d/%m %H:%M}  ·  {' x '.join(t)}\n"
                       f"   Liga:    {liga}\n   Mercado: {st}\n   Link:    {link(m)}"))

    linhas.sort()
    texto = "\n\n".join(l for _, l in linhas)
    falta = [l for _, l in linhas if "❌" in l or "❓" in l]
    resumo = f"\n\n{'=' * 60}\nSEM O MERCADO ({len(falta)}):\n\n" + ("\n\n".join(falta) if falta else "nenhum — todos têm")
    print(texto + resumo)
    (PASTA / "resultado.txt").write_text(texto + resumo + "\n", encoding="utf-8")
    print(f"\n(salvo em {PASTA / 'resultado.txt'})")
    # Discord: mensagem acima de 2000 caracteres vira arquivo "message.txt" -> partes de até 1900, links sem prévia (<link>)
    blocos = [l.replace("Link:    https", "Link:    <https").replace("/\n", "/>\n") + (">" if l.rstrip().endswith("/") else "")
              for _, l in linhas]
    partes, atual = [], ""
    for b in blocos:
        if atual and len(atual) + len(b) + 2 > 1900:
            partes.append(atual)
            atual = ""
        atual += ("\n\n" if atual else "") + b
    if atual:
        partes.append(atual)
    sem = f"SEM O MERCADO ({len(falta)}): " + (", ".join(l.split("·", 1)[-1].split("\n")[0].strip() for l in falta) if falta else "nenhum — todos têm")
    partes.append(sem[:1900])
    corte = "\n\n" + "─" * 20 + " PARTE {} (copie daqui) " + "─" * 20 + "\n\n"
    (PASTA / "discord.txt").write_text("".join((corte.format(i + 1) if i else "") + p for i, p in enumerate(partes)) + "\n",
                                       encoding="utf-8")
    print(f"(para o Discord: {PASTA / 'discord.txt'} — {len(partes)} partes, cole uma de cada vez)")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as ex:
        print(ex)
    except Exception as ex:
        import traceback
        traceback.print_exc()
        print("\nDeu erro. Mande um print desta tela para o Claude.")
