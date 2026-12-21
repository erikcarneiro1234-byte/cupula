# TESTE (so anota, nao manda nada): noticia nova -> quem ganha minutos -> a linha da Bota Ficha ainda e a de antes?
import io, contextlib, json, re, unicodedata, html, sys, time, requests
from datetime import datetime, timedelta, timezone
with contextlib.redirect_stdout(io.StringIO()): exec(open("modelo.py", encoding="utf-8").read())
src = open("hoje.py", encoding="utf-8").read()
exec(src[src.index("def nn(s)"):src.index("st = {}")]); exec(re.search(r"^MK = .*$", src, re.M).group(0))
LC = sys.argv[1]; DISP = LIN[-1]["disp"]; CO = co
def agora_et(): return datetime.now(timezone.utc) - timedelta(hours=5)
def status(bmh):
    st, hoje = {}, agora_et(); dn, dm = hoje.strftime("%A"), f"{hoje:%b}. {hoje.day}"
    ini = (hoje.replace(hour=0, minute=0) + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M"); ont = (hoje - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    for x in sorted(json.load(open(LC, encoding="utf-8"))["noticias"], key=lambda x: x["data"]):
        d = x["data"]; ontem_dn = (hoje - timedelta(days=1)).strftime("%A")
        if (d >= ini and ontem_dn not in x["texto"]) or (d >= ont and dn in x["texto"]) or (d >= ont and re.search(r"weeks?\b|season|\d+ days", x["texto"])): st[nn(x["nome"])] = x["status"]
    for lin in re.findall(r"<tr[^>]*>(.*?)</tr>", bmh, re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", lin, re.S)]
        if len(c) < 7: continue
        k, tx = nn(c[0]), c[-1]; h = re.search(rf"{re.escape(dm)}\)|{dn}", tx)
        if h and re.search(r"\bOUT\b|not play|ruled out", tx): st[k] = "out"
        elif c[5] == "Out" and not re.search(r"\((Dec|Jan|Feb|Mar|Apr)\. \d+\)", tx): st.setdefault(k, "out")
        elif h and "Questionable" in tx: st.setdefault(k, "questionable")
        elif h and "Doubtful" in tx: st.setdefault(k, "doubtful")
    return st
def titulares(lu):
    T, tk, quem = {}, [x.strip() for x in lu.split("|")], None; P = ("PG", "SG", "SF", "PF", "C")
    for i, x in enumerate(tk):
        m = re.match(r"([A-Z]{3}) @ ([A-Z]{3})\b", x)
        if m: quem = m.groups()
        elif x in P and quem:
            k = []
            for y in [y for y in tk[i + 1:i + 9] if y]:
                if y in P or " @ " in y: break
                if len(y) > 3 and " " in y: k.append(y)
            for q, y in zip(quem, k[:2]): T.setdefault(q, []).append(nn(y))
    return T
def proj(t, st, tit):
    B, H = base(t); box = {n: dict(m=0, tit=nn(n) in tit, **{k: 0 for k in ST}) for n in B if st.get(nn(n)) not in ("out", "doubtful") and B[n]["sumiu"] <= 3}
    return {nn(l["n"]): (l["n"], min(42, max(1, l["m0"] + sum(u * v for u, v in zip(CO, X(l)))))) for l in linha(t, box)}, {nn(n): b["m"] for n, b in B.items()}
def odds():
    od, nomes, mex, lu = {}, {}, {}, ""
    for l in open("bf_odds.jsonl", encoding="utf-8"):
        try: x = json.loads(l)
        except Exception: continue
        if "lineups" in x: lu = x["lineups"]
        elif "tudo" in x: od[x["jogo"]] = dict(x["tudo"]); nomes[x["jogo"]] = x["nome"]
        elif "mudou" in x:
            for k, (_, v) in x["mudou"].items():
                mex[(x["jogo"], k)] = x["t"]
                if v is None: od[x["jogo"]].pop(k, None)
                else: od[x["jogo"]][k] = v
    return od, nomes, mex, lu
def pmais(mu, s, L): a, b = DISP[s]; return 1 - nb(mu, a * mu + b * mu * mu, int(L))
def media_da_casa(p, s, L):
    lo, hi = .05, 80
    for _ in range(40):
        m = (lo + hi) / 2
        if pmais(m, s, L) < p: lo = m
        else: hi = m
    return lo
PESO = {"questionable": .5, "doubtful": .2, "probable": .9}   # duvida: a casa ja descontou parte
def compara(t, a, d, od, nomes, mex, corte=.05):
    """a, d = (status, titulares) antes e depois da noticia; ancora = linha atual da casa"""
    (pa, B), (pd, _) = proj(t, *a), proj(t, *d); out = []
    nov = [n for n, s in d[0].items() if s == "out" and a[0].get(n) not in ("out",) and B.get(n, 0) >= 12]; w = min([PESO.get(a[0].get(n), 1) for n in nov] or [1])
    for g, nome in nomes.items():
        if t not in [TM[next(k for k in TM if x.strip().endswith(k))] for x in nome.split(" x ")]: continue
        par = collections.defaultdict(dict)
        for k, v in od[g].items():
            mk, rot = k.split("|", 1); m = re.match(r"(.+?) — (Mais|Menos) de ([\d,]+)$", rot)
            if mk in MK and m: par[(MK[mk], m[1], float(m[3].replace(",", ".")))][m[2]] = (v, mex.get((g, k)))
        for (s, n, L), o in par.items():
            q = nn(n)
            if q not in pa or q not in pd or len(o) < 2: continue
            ma, md = pa[q][1], pd[q][1]; dm = (md - ma) * w
            if abs(dm) < 2: continue
            (oa, xa), (ob, xb) = o["Mais"], o["Menos"]; pm = (1 / oa) / (1 / oa + 1 / ob); mu = media_da_casa(pm, s, L); mu2 = mu * (ma + dm) / ma; p = pmais(mu2, s, L); lado = "Mais" if dm > 0 else "Menos"
            p, od_ = (p, oa) if lado == "Mais" else (1 - p, ob); ev = p * od_ - 1
            if ev >= corte: out.append(dict(time=t, jogador=n, lado=lado, linha=L, stat=s, odd=od_, ev=round(ev, 3), justa=round(1 / p, 2), min_antes=round(ma, 1), min_depois=round(ma + dm, 1), saiu=nov, casa_mexeu=max(xa or "", xb or "") or None, jogo=nome))
    return sorted(out, key=lambda x: -x["ev"])
if __name__ == "__main__":
    if "teste" in sys.argv:   # ensaio: finge que um titular saiu agora
        od, nomes, mex, lu = odds(); T = titulares(lu); st = status(open("inj.html", encoding="utf-8").read())
        print("fora hoje:", len([1 for v in st.values() if v == "out"]), "| duvida:", [k for k, v in st.items() if v == "questionable"])
        for t, q in (("CLE", "james harden"), ("MIN", "lamelo ball"), ("SAS", "victor wembanyama")):
            r = compara(t, (st, T[t]), (dict(st, **{q: "out"}), [x for x in T[t] if x != q]), od, nomes, mex); print("\nSE", q, "SAIR:", len(r), "props")
            for x in r[:5]: print("  ", x["jogador"], x["lado"], x["linha"], x["stat"], "@", x["odd"], "justa", x["justa"], f'EV {x["ev"]:+.0%} min {x["min_antes"]}->{x["min_depois"]}')
        sys.exit()
    fim, ant, visto = time.time() + float(sys.argv[2]) * 3600, None, set()
    while time.time() < fim:
        try:
            bmh = requests.get("https://basketballmonster.com/injuries.aspx", headers={"User-Agent": "Mozilla/5.0"}, timeout=25).text; st = status(bmh); od, nomes, mex, lu = odds(); T = titulares(lu)
            if ant:
                for t in T:
                    if (st, T[t]) == (ant[0], ant[1].get(t)): continue
                    a, d = (ant[0], ant[1].get(t, T[t])), (st, T[t])
                    for x in compara(t, a, d, od, nomes, mex):
                        k = (x["jogador"], x["stat"], x["linha"], x["lado"])
                        if k not in visto: visto.add(k); open("nba_alertas.jsonl", "a").write(json.dumps(dict(t=datetime.now().isoformat(timespec="seconds"), **x), ensure_ascii=False) + "\n")
                mu = {k: (ant[0].get(k), v) for k, v in st.items() if ant[0].get(k) != v}
                if mu: print(datetime.now().isoformat(timespec="seconds"), "mudou", mu, flush=True)
            ant = (st, T)
        except Exception as ex: print(datetime.now().isoformat(timespec="seconds"), type(ex).__name__, ex, flush=True)
        time.sleep(60)
