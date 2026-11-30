"""
Confere na Pinnacle quais jogos de futebol têm o mercado "<Time> To Win To Nil 1st Half".
Roda no PC do usuário (dois cliques em CONFERIR.bat). Usa os mesmos dados públicos que o site da Pinnacle carrega.

jogos.txt: um jogo por linha ("Ümraniyespor x Manisa"). Vazio = todos os jogos de futebol de hoje.
Resultado na tela e em resultado.txt.
"""
import json
import re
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


GENERICOS = {"maccabi", "hapoel", "ironi", "bnei", "beitar", "real", "club", "clube", "united", "utd", "city", "sporting",
             "athletic", "atletico", "deportivo", "union", "dinamo", "dynamo", "racing", "olympique", "inter", "town",
             "county", "rovers", "wanderers", "sport", "esporte", "nacional", "academy", "youth", "stade", "royal"}


def parecido(a, b):
    """'M'gladbach' ~ 'Borussia Monchengladbach', 'Forest' ~ 'Nottingham Forest', 'Paris' ~ 'Paris FC'."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    pa, pb = set(a.split()) - GENERICOS, set(b.split()) - GENERICOS  # 29/11: "Maccabi"/"Hapoel" sozinhos não bastam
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
        hora = ""  # "09:30 Blackburn x Charlton": horário da casa (aparece também no jogo que a Pinnacle não tem)
        if len(linha) > 6 and linha[2] == ":" and linha[:2].isdigit() and linha[3:5].isdigit() and linha[5] == " ":
            hora, linha = linha[:5], linha[6:].strip()
        for sep in (" x ", " X ", " vs ", " v ", " - "):
            if sep in linha:
                a, b = linha.split(sep, 1)
                jogos.append((linha, a.strip(), b.strip(), hora))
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
        for nome, a, b, hora in lista:
            achado, melhor = None, None
            # base/feminino só se a lista pedir (28/11: "Samsunspor x Genclerbirligi" pegava o jogo Sub-19 das 07:00)
            base_ok = any(x in nome.lower() for x in ("sub", " u1", " u2", " w", "women", "fem", "reserv", " ii", " b "))
            for m in jogos.values():
                t = times_de(m)
                if not (len(t) == 2 and (parecido(a, t[0]) and parecido(b, t[1]) or parecido(a, t[1]) and parecido(b, t[0]))):
                    continue
                if not base_ok and re.search(r"\bu-?\d\d\b|\bwomen\b|\breserves?\b|\(w\)| w$", " ".join(t + [(m.get("league") or {}).get("name", "")]).lower()):
                    continue
                ini = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00")).astimezone(BRT)
                if hora:  # o mais perto do horário da casa (até 3 h de diferença)
                    h, mi = map(int, hora.split(":"))
                    dif = abs((ini.hour * 60 + ini.minute) - (h * 60 + mi))
                    dif = min(dif, 1440 - dif)
                    if dif > 180:
                        continue
                    nota = (dif, m.get("startTime", ""))
                else:
                    nota = (0, m.get("startTime", ""))
                if melhor is None or nota < melhor:
                    achado, melhor = m, nota
            alvo.append((achado, nome, hora))
    else:
        for m in jogos.values():
            ini = datetime.fromisoformat(m["startTime"].replace("Z", "+00:00")).astimezone(BRT)
            if ini.date() == hoje and "corners" not in (m.get("league") or {}).get("name", "").lower():
                alvo.append((m, " x ".join(times_de(m)), ""))

    print(f"{len(jogos)} jogos na Pinnacle; conferindo {len(alvo)}...\n")
    linhas = []
    planilha = []  # linhas da planilha.csv
    curtas = []  # tela (28/11): uma linha por jogo, igual ao jogos.txt — "09:30 ✅ Blackburn x Charlton"
    for n, (m, nome, hora) in enumerate(alvo, 1):
        if n % 50 == 0:
            print(f"  ... {n} de {len(alvo)}", flush=True)
        if m is None:
            linhas.append(((hora or "99:99") + "~", f"❓ {hora + '  ·  ' if hora else ''}{nome}\n   Mercado: jogo NÃO encontrado na Pinnacle"))
            planilha.append([hora or "", nome, "", "Não está na Pinnacle", ""])
            curtas.append(((hora or "99:99") + "~" + nome, f"{hora or '--:--'} ❓ {nome}  (não tem na Pinnacle)"))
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
        planilha.append([hora or ini.strftime("%H:%M"), nome or " x ".join(t), liga,
                         "Tem" if st.startswith("✅") else "Não tem o mercado Pinna" if st.startswith("❌") else "Só " + st.split("só ", 1)[-1],
                         link(m)])
        icone = "✅" if st.startswith("✅") else "❌" if st.startswith("❌") else "⚠️ " + st.split("só ", 1)[-1] + " ·"
        curtas.append(((hora or ini.strftime("%H:%M")) + "~" + nome, f"{hora or ini.strftime('%H:%M')} {icone} {nome}"))

    curtas.sort()
    linhas.sort()
    texto = "\n\n".join(l for _, l in linhas)
    falta = [l for _, l in linhas if "❌" in l]  # o jogo existe na Pinnacle e não tem o mercado
    fora = [l for _, l in linhas if "❓" in l]  # a Pinnacle nem tem o jogo (divisões pequenas)
    resumo = f"\n\n{'=' * 60}\nSEM O MERCADO ({len(falta)}):\n\n" + ("\n\n".join(falta) if falta else "nenhum — todos têm") + \
        (f"\n\n{'=' * 60}\nJOGOS QUE A PINNACLE NÃO TEM: {len(fora)} (estão acima, no horário de cada um, com ❓)" if fora else "")
    tela = "\n".join(l for _, l in curtas)
    sem_tela = [l for _, l in curtas if "❌" in l]
    print("\n" + tela)
    print(f"\n{'=' * 60}\nSEM O MERCADO ({len(sem_tela)}):\n" + ("\n".join(sem_tela) if sem_tela else "nenhum — todos têm"))
    if fora:
        print(f"\nA Pinnacle não tem {len(fora)} desses jogos (❓).")
    (PASTA / "resultado.txt").write_text(texto + resumo + "\n", encoding="utf-8")
    (PASTA / "lista.txt").write_text(tela + "\n", encoding="utf-8")
    # planilha (28/11): importar no Google Planilhas (Arquivo > Importar > Fazer upload)
    import csv
    with open(PASTA / "planilha.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Hora", "Jogo", "Liga", "Win To Nil 1st Half", "Link Pinnacle"])
        w.writerows(sorted(planilha, key=lambda x: (x[0] or "99:99", x[1])))
    print(f"(planilha para o Google Planilhas: {PASTA / 'planilha.csv'})")
    print(f"\n(com liga e link de cada jogo: {PASTA / 'resultado.txt'})")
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
