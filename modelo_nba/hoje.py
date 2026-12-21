import io, contextlib, json, re, unicodedata, html, sys
with contextlib.redirect_stdout(io.StringIO()): exec(open("modelo.py", encoding="utf-8").read())
def nn(s):
    s = unicodedata.normalize("NFKD", html.unescape(s)).encode("ascii", "ignore").decode().lower().replace("nicolas claxton", "nic claxton"); return re.sub(r"\b(jr|sr|ii|iii|iv)\b|[^a-z ]", "", s).strip().replace("  ", " ")
TM = dict(zip("Hawks|Celtics|Nets|Hornets|Bulls|Cavaliers|Mavericks|Nuggets|Pistons|Warriors|Rockets|Pacers|Clippers|Lakers|Grizzlies|Heat|Bucks|Timberwolves|Pelicans|Knicks|Thunder|Magic|76ers|Suns|Blazers|Kings|Spurs|Raptors|Jazz|Wizards".split("|"), "ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOR NYK OKC ORL PHI PHO POR SAC SAS TOR UTA WAS".split()))
st = {}
lc = json.load(open("lc.json", encoding="utf-8"))
for x in sorted(lc["noticias"], key=lambda x: x["data"]):
    if x["data"] >= "2026-12-21T02" or (x["data"] >= "2026-12-20T18" and re.search("Monday|week|season|days", x["texto"])): st[nn(x["nome"])] = x["status"]
h = open("inj.html", encoding="utf-8").read(); bm = {}
for lin in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S):
    c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", lin, re.S)]
    if len(c) >= 3: bm[nn(c[0])] = c
if "-i" in sys.argv: print(len(bm), list(bm.items())[:6])
od, nomes = {}, {}
for l in open("bf_odds.jsonl", encoding="utf-8"):
    x = json.loads(l)
    if "tudo" in x: od[x["jogo"]] = x["tudo"]; nomes[x["jogo"]] = x["nome"]
    elif "mudou" in x:
        for k, (_, v) in x["mudou"].items(): od[x["jogo"]].pop(k, None) if v is None else od[x["jogo"]].__setitem__(k, v)
MK = {"jogador_pontos": "PTS", "jogador_rebotes": "REB", "jogador_assist": "AST", "jogador_3pts": "3PT", "jogador_pra": "PRA", "jogador_pontos_rebotes": "PR", "jogador_pontos_assist": "PA", "jogador_rebotes_assist": "RA", "jogador_assist_rebotes": "RA"}
if "-i" in sys.argv: print(sorted({k.split("|")[0] for o in od.values() for k in o}))

saida = []; res = []
for k, c in bm.items():
    tx = c[-1]; 
    if re.search(r"Dec\. 21|Monday", tx) and re.search(r"\bOUT\b|not play|ruled out", tx, re.I): st[k] = "out"
    elif c[5] == "Out" and "Dec. 20" not in tx: st.setdefault(k, "out")
    elif re.search(r"Dec\. 21|Monday", tx) and re.search(r"Questionable", tx, re.I): st.setdefault(k, "questionable")
    elif re.search(r"Dec\. 21|Monday", tx) and re.search(r"Doubtful", tx, re.I): st.setdefault(k, "doubtful")
TIT = {}
lu = [json.loads(l)["lineups"] for l in open("bf_odds.jsonl", encoding="utf-8") if '"lineups"' in l][-1]
tk = [x.strip() for x in lu.split("|")]; quem = None
for i, x in enumerate(tk):
    m = re.match(r"([A-Z]{3}) @ ([A-Z]{3})\b", x)
    if m: quem = m.groups()
    elif x in ("PG", "SG", "SF", "PF", "C") and quem:
        ns = [y for y in tk[i + 1:i + 9] if y]; k = []
        for y in ns:
            if y in ("PG", "SG", "SF", "PF", "C") or " @ " in y: break
            if len(y) > 3 and " " in y: k.append(y)
        for q, y in zip(quem, k[:2]): TIT.setdefault(q, []).append(nn(y))
if "-i" in sys.argv: print(TIT)
co, disp = globals()["co"], LIN[-1].get("disp") or disp
jogs, resumo, faltam = [], {}, []
for g, nome in nomes.items():
    a, b = [TM[next(k for k in TM if x.strip().endswith(k))] for x in nome.split(" x ")]
    prev = {}
    for t in (a, b):
        B, H = base(t); box = {n: dict(m=0, tit=nn(n) in TIT.get(t, []), **{k: 0 for k in ST}) for n in B if st.get(nn(n)) not in ("out", "doubtful") and B[n]["sumiu"] <= 3}
        fora = [(n, round(x["m"]), x["sumiu"]) for n, x in B.items() if n not in box and x["m"] >= 12 and x["sumiu"] <= 10]
        LL = linha(t, box)
        for l in LL: l["m1"] = min(42, max(1, l["m0"] + sum(u * v for u, v in zip(co, X(l))))); l["t"] = t; l["novo_tit"] = l["tit"] and l["dt"] > .5; prev[nn(l["n"])] = l
        nv = [f"{n} ({m} min)" for n, m, s in fora if s == 0]; duv = [n for n in B if st.get(nn(n)) == "questionable" and B[n]["m"] >= 12]
        resumo[t] = (nv, [f"{n}" for n, m, s in fora if s], duv, sorted(((round(l["m1"] - l["m0"], 1), l["n"], round(l["m0"], 1), round(l["m1"], 1)) for l in LL), reverse=True)[:4], round(sum(l["m1"] for l in LL)))
    par = collections.defaultdict(dict)
    for k, v in od[g].items():
        mk, rot = k.split("|", 1); m = re.match(r"(.+?) — (Mais|Menos) de ([\d,]+)$", rot)
        if mk in MK and m: par[(MK[mk], m[1], float(m[3].replace(",", ".")))][m[2]] = v
    for (s, n, L), o in par.items():
        l = prev.get(nn(n))
        if not l:
            faltam.append(n); continue
        if len(o) < 2: continue
        mu = l["taxa"][s] * l["m1"]; aa, bb = disp[s]; p = 1 - nb(mu, aa * mu + bb * mu * mu, int(L)); pm = (1 / o["Mais"]) / (1 / o["Mais"] + 1 / o["Menos"])
        for lado, q, qm in (("Mais", p, pm), ("Menos", 1 - p, 1 - pm)):
            res.append(dict(ev=q * o[lado] - 1, p=q, pm=qm, odd=o[lado], n=n, t=l["t"], s=s, L=L, lado=lado, dm=l["m1"] - l["m0"], m0=l["m0"], m1=l["m1"], mu=mu, novo=l["novo"], media=l["taxa"][s] * l["m0"], ult=[x[s] for x in l["js"]][-5:], nj=l["nj"]))
json.dump(res, open("res.json", "w"))
for t, x in resumo.items(): print(t, "NOVO:", x[0], "| ja fora:", x[1], "| duvida:", x[2], "| ganham:", x[3], "| soma", x[4])
print("sem historico:", sorted(set(faltam)))
print("props", len(res) // 2, "| diferenca media modelo-casa", round(sum(abs(r["p"] - r["pm"]) for r in res) / len(res), 3), "| margem", round(sum(1 / r["odd"] for r in res) / (len(res) / 2) - 1, 3))
print("\nMAIORES GANHOS DE MINUTO, valor")
for r in sorted([r for r in res if r["novo"] >= 15 and r["dm"] >= 2 and r["lado"] == "Mais"], key=lambda r: -r["ev"])[:22]: print(f'{r["t"]} {r["n"]} {r["lado"]} {r["L"]} {r["s"]} @{r["odd"]} EV {r["ev"]:+.0%} modelo {r["p"]:.0%} casa {r["pm"]:.0%} | min {r["m0"]:.0f}->{r["m1"]:.0f} proj {r["mu"]:.1f} (costume {r["media"]:.1f}) ult {r["ult"]}')
print("\nTODOS por EV")
for r in sorted(res, key=lambda r: -r["ev"])[:15]: print(f'{r["t"]} {r["n"]} {r["lado"]} {r["L"]} {r["s"]} @{r["odd"]} EV {r["ev"]:+.0%} modelo {r["p"]:.0%} casa {r["pm"]:.0%} | min {r["m0"]:.0f}->{r["m1"]:.0f} proj {r["mu"]:.1f} n{r["nj"]} ult {r["ult"]}')
