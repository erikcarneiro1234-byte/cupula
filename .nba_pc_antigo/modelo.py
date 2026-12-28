import json, math, collections, sys
r = json.load(open("nba_hist.json")); ST = ["PTS","REB","AST","3PT","PRA","PR","PA","RA"]; CB = {"PRA": ("PTS","REB","AST"), "PR": ("PTS","REB"), "PA": ("PTS","AST"), "RA": ("REB","AST")}
def mn(s):
    a = str(s).split(":"); return int(a[0] or 0) + (int(a[1]) / 60 if len(a) > 1 else 0)
def val(p, k):
    if k in CB: return sum(val(p, x) for x in CB[k])
    return int(str(p[k] or 0).split("-")[0])
jogos = []
for d in sorted(r):
    for j in r[d]:
        for t in ("fora", "casa"):
            box = {n: dict(m=mn(p["MIN"]), tit=p["titular"], **{k: val(p, k) for k in ST}) for n, p in j["jogadores"].items() if p["time"] == j[t] and mn(p["MIN"]) > 0}
            jogos.append((d, j[t], j["casa" if t == "fora" else "fora"], box, abs(int(j["pts_fora"]) - int(j["pts_casa"]))))
HL, JAN = 6, 12
def pesos(k): return .5 ** (k / HL)
hist = collections.defaultdict(list)          # time -> [(d, box, usual)] em ordem
sem = collections.defaultdict(lambda: [0, 0.0]); LIN = []
def estilo(js):
    m = sum(x["m"] for x in js) or 1; return [sum(x["REB"] for x in js) / m * 36 / 8, sum(x["AST"] for x in js) / m * 36 / 5, sum(x["3PT"] for x in js) / m * 36 / 2.5]
def parec(a, b): return math.exp(-sum((x - y) ** 2 for x, y in zip(a, b)) / 1.0)
def base(time):
    """minutos de costume de cada um (media com peso nos jogos em que atuou) + estilo + ritmo por minuto"""
    H = hist[time][-JAN*2:]; o = {}
    for n in {n for _, b in H[-JAN:] for n in b}:
        js = [(len(H) - 1 - k, b[n], k) for k, (_, b) in enumerate(H) if n in b][-JAN:]
        if len(js) < 3: continue
        w = [pesos(i) for i in range(len(js))][::-1]; W = sum(w)
        o[n] = dict(m=sum(x * j[1]["m"] for x, j in zip(w, js)) / W, js=js, w=w, W=W, est=estilo([j[1] for j in js]), sumiu=len(H) - 1 - js[-1][2], n=len(js),
                    taxa={k: (sum(j[1][k] for j in js) ) / max(1, sum(j[1]["m"] for j in js)) for k in ST})
    return o, H
def linha(time, box):
    """uma linha de treino/teste por jogador que atuou"""
    B, H = base(time); out = []
    fora = {n: b for n, b in B.items() if n not in box and b["m"] >= 12 and b["sumiu"] <= 10}
    novos = {n: b for n, b in fora.items() if b["sumiu"] == 0}
    top = sorted((B[n]["m"] for n in box if n in B), reverse=True)[:10]; R = 240 - sum(top) - 8 * max(0, 10 - len(top)); S = sum(top) or 1
    for n in box:
        if n not in B: continue
        b = B[n]
        if b["m"] < 6 and not box[n]["tit"]: continue
        trate = sum(w * j[1]["tit"] for w, j in zip(b["w"], b["js"])) / b["W"]; dt = box[n]["tit"] - trate
        # minutos de titulares ausentes HOJE menos os que ja faltavam nos jogos que formaram a media dele
        def falta(aus, f): return sum(a["m"] * f(a) for a in aus)
        f1 = lambda a: 1.0; f2 = lambda a: parec(a["est"], b["est"])
        ant1 = ant2 = 0
        for w, (_, _, k) in zip(b["w"], b["js"]):
            au = [B[q] for q in B if q != n and B[q]["m"] >= 12 and q not in H[k][1]]
            ant1 += w * falta(au, f1); ant2 += w * falta(au, f2)
        ho = [a for q, a in fora.items() if q != n]
        d1, d2 = falta(ho, f1) - ant1 / b["W"], falta(ho, f2) - ant2 / b["W"]
        # com/sem direto: residuo dele nos jogos sem cada ausente
        cs = 0
        for q, a in fora.items():
            res = [j["m"] - b["m"] for _, j, k in b["js"] if q not in H[k][1]]
            cs += sum(res) / (len(res) + 4) if res else 0
        out.append(dict(n=n, m0=b["m"], d1=d1 / 40, d2=d2 / 40, cs=cs, novo=sum(a["m"] for a in novos.values()), fora=sorted(novos), dt=dt, R=R * b["m"] / S, Rp=R / 10, tit=box[n]["tit"], real=box[n], taxa=b["taxa"], nj=b["n"], js=[x[1] for x in b["js"]], banco=1 - min(1, b["m"] / 36)))
    return out
for d, t, a, box, dif in jogos:
    if len(hist[t]) >= 8:
        for l in linha(t, box): l.update(d=d, t=t, a=a, dif=dif); LIN.append(l)
    hist[t].append((d, box))
def mmq(X, Y, lam=3.0):
    k = len(X[0]); A = [[sum(x[i] * x[j] for x in X) + (lam if i == j else 0) for j in range(k)] + [sum(x[i] * y for x, y in zip(X, Y))] for i in range(k)]
    for i in range(k):
        p = max(range(i, k), key=lambda q: abs(A[q][i])); A[i], A[p] = A[p], A[i]
        for q in range(k):
            if q != i:
                f = A[q][i] / A[i][i]; A[q] = [u - f * v for u, v in zip(A[q], A[i])]
    return [A[i][k] / A[i][i] for i in range(k)]
X = lambda l: [1, (l["m0"] - 25) / 10, l["d1"], l["d2"], l["d1"] * l["banco"], l["d2"] * l["banco"], l["cs"], max(0, l["dt"]), max(0, l["dt"]) * l["banco"] * 3, min(0, l["dt"]), l["R"], l["Rp"], l["Rp"] * l["banco"]]
def nb(mu, var, k):  # P(X<=k) binomial negativa / poisson
    if mu <= 0: return 1.0
    if var <= mu * 1.01: var = mu * 1.01
    p = mu / var; rr = mu * p / (1 - p); lp = rr * math.log(p); s = 0
    for i in range(k + 1):
        s += math.exp(lp); lp += math.log((rr + i) / (i + 1)) + math.log(1 - p)
    return min(1, s)
dias = sorted({l["d"] for l in LIN}); CORTE = "2026-11-24"
semanas = [x for x in dias if x >= CORTE][::7]; teste = []
for i, s in enumerate(semanas):
    fim = semanas[i + 1] if i + 1 < len(semanas) else "9999"; tr = [l for l in LIN if l["d"] < s]
    co = mmq([X(l) for l in tr], [l["real"]["m"] - l["m0"] for l in tr])
    for l in tr: l["mt"] = max(1, l["m0"] + sum(a * b for a, b in zip(co, X(l))))
    disp = {}
    for k in ST:
        # var = a*mu + b*mu^2 por minimos quadrados
        z = [(l["taxa"][k] * l["mt"], (l["real"][k] - l["taxa"][k] * l["mt"]) ** 2) for l in tr]
        disp[k] = mmq([[m, m * m] for m, _ in z], [v for _, v in z], 1e-6)
    for l in LIN:
        if s <= l["d"] < fim: l["m1"] = min(42, max(1, l["m0"] + sum(a * b for a, b in zip(co, X(l))))); l["disp"] = disp; teste.append(l)
print("coef", [round(c, 2) for c in co], "treino", len(tr), "teste", len(teste))
def mae(L, k): return sum(abs(l["real"]["m"] - l[k]) for l in L) / len(L)
for nome, L in [("todos", teste), ("desfalque novo >=20 min", [l for l in teste if l["novo"] >= 20]), ("desfalque novo >=30", [l for l in teste if l["novo"] >= 30]), ("modelo +3 min", [l for l in teste if l["m1"] - l["m0"] >= 3]), ("modelo +6 min", [l for l in teste if l["m1"] - l["m0"] >= 6]), ("modelo -4 min", [l for l in teste if l["m1"] - l["m0"] <= -4]), ("+3 e desfalque novo", [l for l in teste if l["m1"] - l["m0"] >= 3 and l["novo"] >= 20])]:
    print(f'{nome}: {len(L)} | costume {sum(l["m0"] for l in L)/len(L):.1f} previsto {sum(l["m1"] for l in L)/len(L):.1f} real {sum(l["real"]["m"] for l in L)/len(L):.1f} | erro {mae(L,"m0"):.2f} -> {mae(L,"m1"):.2f}')
print("\nLinha = mediana dos jogos dele (casa que nao mexeu); modelo diz a chance de MAIS")
for filtro, F in [("com desfalque novo", lambda l: l["novo"] >= 20), ("sem desfalque novo", lambda l: l["novo"] < 12)]:
    for lo, hi in [(.5, .55), (.55, .6), (.6, .65), (.65, 1)]:
        for lado in ("mais", "menos"):
            n = g = sp = 0
            for l in teste:
                if not F(l) or l["m0"] < 15: continue
                for k in ST:
                    v = sorted(x[k] for x in l["js"]); L0 = math.floor(sum(v) / len(v)) + .5 if False else v[len(v) // 2] - .5
                    if L0 < {"PTS": 5, "REB": 2, "AST": 1, "3PT": 0}.get(k, 5): continue
                    mu = l["taxa"][k] * l["m1"]; a, b = l["disp"][k]; p = 1 - nb(mu, a * mu + b * mu * mu, int(L0)); p = p if lado == "mais" else 1 - p
                    if lo <= p < hi: n += 1; sp += p; g += (l["real"][k] > L0) == (lado == "mais")
            if n: print(f"{filtro} | {lado} | modelo {sp/n:.1%} | real {g/n:.1%} | {n}")
json.dump({"coef": co}, open("coef.json", "w"))
