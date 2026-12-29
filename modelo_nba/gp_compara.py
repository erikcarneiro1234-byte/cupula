"""28/12 (dono: "compara em 2 semanas" / "hoje ao final do dia compara também"): picks do G-Picks (gpicks/AAAA-MM-DD.json)
x avisos do NOSSO modelo (alertas.jsonl), conferidos pelo box score da ESPN. Só lê — não aposta nem manda nada.
Uso: gp_compara.py 2026-12-28 [2026-12-29 ...]   (sem dia = todos os dias guardados)"""
import json, re, sys, unicodedata, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).parent
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
ST = {"PTS": ("pts",), "REB": ("reb",), "AST": ("ast",), "FG3M": ("3pm",), "3PT": ("3pm",), "PRA": ("pts", "reb", "ast"),
      "PR": ("pts", "reb"), "PA": ("pts", "ast"), "RA": ("reb", "ast")}
_box = {}


def nn(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", " ", s)
    return " ".join(w for w in s.split() if w not in ("jr", "sr", "ii", "iii", "iv"))


def get(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())


def conferir(time_sigla, inicio, nome, stat, linha, lado):
    """'green'/'red'/'devolvida'/None pelo Basketball Monster (mesma fonte do Track; a ESPN dá 403 ao servidor)."""
    import resultados as R
    tip = {"tipo": "jogador", "esporte": "basketball", "jogador": nome, "stat": "3PM" if stat == "FG3M" else stat,
           "linha": linha, "lado": "over" if lado.lower() in ("over", "mais") else "under", "times": [time_sigla], "inicio": inicio}
    try:
        x = R._bmonster(tip)
        if x is None and (inv := R._nome_invertido(nome)):
            x = R._bmonster(dict(tip, jogador=inv))
    except Exception:
        return None
    if not x:
        return None
    return {1: "green", -1: "red", 0: "devolvida"}.get(x[0], "meio")


def lucro(res, odd, stake):
    return {"green": stake * (odd - 1), "red": -stake}.get(res, 0.0)


def resumo(nome, lst):
    f = [x for x in lst if x["res"] in ("green", "red")]
    g = sum(x["res"] == "green" for x in f)
    u = sum(lucro(x["res"], x["odd"], x["stake"]) for x in lst)
    u1 = sum(lucro(x["res"], x["odd"], 1) for x in lst)
    st = sum(x["stake"] for x in f) or 1
    pend = sum(x["res"] is None for x in lst)
    return (f"{nome}: {len(lst)} picks · {g}-{len(f) - g}" + (f" ({100 * g / len(f):.0f}%)" if f else "") +
            f" · {u:+.2f}u com o stake dele (ROI {100 * u / st:+.1f}%) · {u1:+.2f}u a 1u cada" + (f" · {pend} sem resultado" if pend else ""))


def dia_rel(dia):
    gp = json.loads((AQUI / "gpicks" / f"{dia:%Y-%m-%d}.json").read_text())["picks"].values()
    gps = []
    for p in gp:
        st = "FG3M" if p["market"] == "FG3M" else p["market"]
        res = conferir(p["team"], p["tipoff"], p["player"], st, float(p["line"]), p["side"]) if st in ST else None
        gps.append(dict(n=nn(p["player"]), stat=st, linha=float(p["line"]), lado="over" if p["side"].upper() == "OVER" else "under",
                        odd=float(p["odds"]), stake=float(p.get("stake") or 1), res=res, prob=p.get("prob"), ev=p.get("evPct")))
    nos = []
    for l in open(AQUI / "alertas.jsonl", encoding="utf-8"):
        try:
            a = json.loads(l)
        except Exception:
            continue
        ini = str(a.get("ini") or "")
        if not ini.startswith(f"{dia:%Y-%m-%d}") and not (ini.startswith(f"{dia + timedelta(days=1):%Y-%m-%d}") and ini[11:13] < "06"):
            continue
        st = "FG3M" if a.get("stat") == "3PT" else a.get("stat")
        res = conferir(a.get("time"), ini, a["n"], st, float(a["linha"]), a["lado"]) if st in ST else None
        nos.append(dict(n=nn(a["n"]), stat=st, linha=float(a["linha"]), lado="over" if a["lado"] == "Mais" else "under",
                        odd=float(a.get("odd") or 0), stake=1.0, res=res))
    iguais = [(x, y) for x in nos for y in gps if x["n"] == y["n"] and x["stat"] == y["stat"] and x["lado"] == y["lado"]]
    contra = [(x, y) for x in nos for y in gps if x["n"] == y["n"] and x["stat"] == y["stat"] and x["lado"] != y["lado"]]
    return gps, nos, iguais, contra


def main():
    enviar = "--enviar" in sys.argv
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    if "--ontem" in sys.argv:
        args = [(datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")]
    if "--14dias" in sys.argv:
        args = sorted(p.stem for p in (AQUI / "gpicks").glob("*.json"))[-14:]
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        _main([datetime.fromisoformat(d) for d in args])
    txt = buf.getvalue()
    print(txt)
    if enviar and txt.strip():   # privado do dono no AUTOMAÇÃO, sem barulho (nada no grupo)
        import html, privado
        privado.enviar("🆚 <b>G-Picks x nosso modelo</b> (só anotado, sem apostar)\n<pre>" + html.escape(txt)[:3500] + "</pre>", silencioso=True)


def _main(dias):
    dias = dias or \
        sorted(datetime.fromisoformat(p.stem) for p in (AQUI / "gpicks").glob("*.json"))
    G, N, I, C = [], [], [], []
    for d in dias:
        gps, nos, iguais, contra = dia_rel(d)
        G += gps; N += nos; I += iguais; C += contra
        print(f"== {d:%d/%m}")
        print("  " + resumo("G-Picks", gps))
        print("  " + resumo("Nosso modelo", nos))
        for x, y in iguais:
            print(f"  = mesmo lado: {x['n']} {x['stat']} {x['lado']} (nós {x['linha']:g} @{x['odd']:.2f} {x['res'] or '?'} | ele {y['linha']:g} @{y['odd']:.2f} {y['res'] or '?'})")
        for x, y in contra:
            print(f"  ≠ lado oposto: {x['n']} {x['stat']} (nós {x['lado']} {x['linha']:g} {x['res'] or '?'} | ele {y['lado']} {y['linha']:g} {y['res'] or '?'})")
    if len(dias) > 1:
        print("== TOTAL", f"{dias[0]:%d/%m}-{dias[-1]:%d/%m}")
        print("  " + resumo("G-Picks", G))
        print("  " + resumo("Nosso modelo", N))
        print("  " + resumo("Nossos que ele também deu (mesmo lado)", [x for x, _ in I]))
        alto = [y for y in G if (y.get("ev") or 0) >= 10]
        print("  " + resumo("G-Picks só com EV ≥ 10%", alto))


if __name__ == "__main__":
    main()
