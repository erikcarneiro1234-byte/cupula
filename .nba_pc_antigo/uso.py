import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): exec(open("modelo.py", encoding="utf-8").read())
# producao por minuto muda quando falta alguem que produz muito? testa em semanas futuras
H2 = collections.defaultdict(list); U = {}
for d, t, a, box, dif in jogos:
    if len(H2[t]) >= 8:
        hist[t] = H2[t]; B, H = base(t)
        fora = {n: b for n, b in B.items() if n not in box and b["m"] >= 12 and b["sumiu"] <= 10}
        for n in box:
            if n not in B: continue
            b = B[n]; r_ = {}
            for k in ("PTS", "REB", "AST", "3PT"):
                hoje = sum(x["taxa"][k] * x["m"] for q, x in fora.items() if q != n); ant = 0
                for w, (_, _, i) in zip(b["w"], b["js"]): ant += w * sum(x["taxa"][k] * x["m"] for q, x in B.items() if q != n and x["m"] >= 12 and q not in H[i][1])
                tot = sum(x["taxa"][k] * x["m"] for x in sorted(B.values(), key=lambda x: -x["m"])[:10]) or 1
                r_[k] = (hoje - ant / b["W"]) / tot
            U[(d, t, n)] = r_
    H2[t].append((d, box))
for k in ("PTS", "REB", "AST", "3PT"):
    f = lambda l: l["taxa"][k] * l["real"]["m"]; e = lambda l: U[(l["d"], l["t"], l["n"])][k]
    tr = [l for l in LIN if l["d"] < "2026-12-05"]; te = [l for l in LIN if l["d"] >= "2026-12-05"]
    g = lambda L: sum(f(l) * e(l) * (l["real"][k] - f(l)) for l in L) / sum((f(l) * e(l)) ** 2 for l in L)
    b = g(tr); q = [l for l in te if e(l) > .1 and l["m0"] >= 15]
    print(k, "coef treino %.2f teste %.2f" % (b, g(te)), "| com perda >10%%: n %d, ritmo de costume %.2f, com ajuste %.2f, real %.2f" % (len(q), sum(map(f, q)) / len(q), sum(f(l) * (1 + b * e(l)) for l in q) / len(q), sum(l["real"][k] for l in q) / len(q)))
