"""26/12 (dono: "isso vai ser sustentável ao longo prazo?"): termômetro do modelo NBA.
- CLV das apostas FEITAS (Track, ev_id "nba:...") contra a justa e a odd da casa no fechamento (clv.json do site_nba): é ele que diz,
  com poucas apostas, se pegamos preço bom; o green/red com 80 apostas ainda é muito sorte.
- Calibração: a chance que o modelo deu (p_modelo, guardada nos avisos desde 26/12) e a da justa x o quanto acertou.
Uso: python3 termometro.py  (texto) — o balanço do fim do dia usa linhas().
"""
import collections, json, sqlite3
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TRACK = "/opt/cupula/cupula_track.db"


def _clv():
    try: return json.loads((AQUI / "clv.json").read_text(encoding="utf-8"))
    except Exception: return {}


def _alertas():
    out = {}
    try:
        for ln in (AQUI / "alertas.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines():
            try: x = json.loads(ln)
            except Exception: continue
            if x.get("p_modelo") is not None:
                out[f"{x['quando'][:10]}|{x['n']}|{x['stat']}|{x['linha']}|{x['lado']}"] = x["p_modelo"]
    except Exception: pass
    return out


def apostas():
    """Apostas do modelo no Track (não excluídas) com o CLV do aviso correspondente."""
    C = _clv(); por = collections.defaultdict(list)
    for k, r in C.items():
        d, n, s, L, lado = k.split("|"); por[(n, s, float(L), lado)].append((d, r))
    c = sqlite3.connect(f"file:{TRACK}?mode=ro", uri=True); out = []
    for _, dd in c.execute("select chave, dados from linhas"):
        try: x = json.loads(dd)
        except Exception: continue
        e = str(x.get("ev_id") or "")
        if x.get("excluida") or not e.startswith("nba:") or x.get("tipster") != "Modelo NBA": continue
        p = e.split("|")
        try: n, s, L, lado = p[1], p[2], float(p[3]), p[4]
        except Exception: continue
        dia = str(x.get("inicio") or x.get("criada"))[:10]
        r = next((r for d, r in sorted(por.get((n, s, L, lado), []), key=lambda q: abs((int(q[0][-2:]) - int(dia[-2:])))) ), None)
        out.append(dict(casa=x.get("casa"), stat=s, lado=lado, odd=x.get("odd"), valor=x.get("valor") or 0, status=x.get("status"),
                        clv_j=r and r.get("clv_justa"), clv_c=r and r.get("clv_casa"), dia=dia))
    return out


def _m(v): return sum(v) / len(v) if v else None


def _pc(v): return "—" if v is None else f"{v * 100:+.1f}%".replace(".", ",")


def grupo(L):
    cj = [x["clv_j"] for x in L if x["clv_j"] is not None]; cc = [x["clv_c"] for x in L if x["clv_c"] is not None]
    f = [x for x in L if x["status"] in ("green", "red")]
    luc = sum(x["valor"] * (x["odd"] - 1) if x["status"] == "green" else -x["valor"] for x in f); inv = sum(x["valor"] for x in f)
    return dict(n=len(L), clv_j=_m(cj), nj=len(cj), bj=sum(v > 0 for v in cj), clv_c=_m(cc), nc=len(cc), roi=luc / inv if inv else None, fech=len(f))


def calibracao():
    """[(faixa, n, previsto, acertou)] pela chance do modelo e pela da justa."""
    C = _clv(); P = _alertas(); mod, jus = collections.defaultdict(list), collections.defaultdict(list)
    for k, r in C.items():
        if r.get("res") not in ("green", "red"): continue
        g = r["res"] == "green"
        if r.get("justa"): p = 1 / r["justa"]; jus[min(9, int(p * 10))].append((p, g))
        if k in P: p = P[k]; mod[min(9, int(p * 10))].append((p, g))
    f = lambda D: [(k / 10, len(v), _m([p for p, _ in v]), _m([g for _, g in v])) for k, v in sorted(D.items()) if v]
    return f(mod), f(jus)


def linhas():
    A = apostas(); t = grupo(A); L = []
    if not A: return L
    L.append(f"🎯 Apostas do modelo: {t['n']} · CLV {_pc(t['clv_j'])} contra a justa no fechamento ({t['bj']} de {t['nj']} bateram)"
             f" · {_pc(t['clv_c'])} contra a casa · ROI {_pc(t['roi'])} em {t['fech']} fechadas")
    for campo in ("casa", "stat"):
        by = collections.defaultdict(list)
        for x in A: by[x[campo]].append(x)
        L.append(("🏠 " if campo == "casa" else "📊 ") + " · ".join(
            f"{k} {_pc(g['clv_j'])}/{_pc(g['roi'])} ({g['n']})" for k, g in sorted(((k, grupo(v)) for k, v in by.items()), key=lambda q: -q[1]["n"])))
    mod, jus = calibracao(); n = sum(q[1] for q in mod)
    if n >= 20:
        L.append("⚖️ Calibração do modelo (previu → acertou): " + " · ".join(f"{p * 100:.0f}%→{a * 100:.0f}% ({k})" for _, k, p, a in mod if k >= 5))
    else:
        L.append(f"⚖️ Calibração do modelo: {n} avisos com a chance guardada (desde 26/12); mostro a partir de 20")
    return L


if __name__ == "__main__":
    print("\n".join(linhas()))
    mod, jus = calibracao()
    print("\njusta (previu -> acertou):"); [print(f"  {f:.1f}: {k:3}  {p * 100:4.0f}% -> {a * 100:4.0f}%") for f, k, p, a in jus]
    print("modelo:"); [print(f"  {f:.1f}: {k:3}  {p * 100:4.0f}% -> {a * 100:4.0f}%") for f, k, p, a in mod]
