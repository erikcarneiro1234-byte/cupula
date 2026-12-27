"""Dados do site de NBA (/track/nba/): site.json, refeito sozinho pelo nba_vivo.py. Junta jogos, desfalques, quem cresce, props com link,
movimento das linhas, avisos com placar ao vivo, e manda o balanço quando o último jogo acaba."""
import collections, json, threading, time
from datetime import datetime, timedelta
from pathlib import Path
import bmonster as B
AQUI = Path(__file__).resolve().parent; N, ABERTURA, DEF, BOX = {}, {}, {}, {}
DIARIO = dict(noticias=[], movimentos=[], balanco=None); ULT = [0, ""]


def _arq(): return AQUI / f"diario_{N['DIA'][0]}.json"


def _guardar(): _arq().write_text(json.dumps(dict(DIARIO, abertura={g: [[*k, v["Mais"], v["Menos"]] for k, v in o.items()] for g, o in ABERTURA.items()}), ensure_ascii=False), encoding="utf-8")


def ligar(g):
    N.update(g)
    try:
        d = json.loads(_arq().read_text(encoding="utf-8")); ABERTURA.update({q: {(n, s, L): {"Mais": a, "Menos": b} for n, s, L, a, b in v} for q, v in d.pop("abertura", {}).items()}); DIARIO.update(d)
    except Exception: pass
    # defesa: o que cada time cede por jogo nos últimos 15 (e a posição na liga: 1 = quem mais cede)
    ced = collections.defaultdict(list)
    for d, t, a, box, dif in N["jogos"]: ced[a].append({k: sum(p[k] for p in box.values()) for k in ("PTS", "REB", "AST", "3PT")})
    med = {t: {k: sum(x[k] for x in v[-15:]) / len(v[-15:]) for k in v[0]} for t, v in ced.items()}
    for k in ("PTS", "REB", "AST", "3PT"):
        for i, t in enumerate(sorted(med, key=lambda t: -med[t][k])): DEF.setdefault(t, {})[k] = [round(med[t][k], 1), i + 1]
    pag = Path("/opt/cupula/site/track/nba"); pag.mkdir(parents=True, exist_ok=True); (pag / "index.html").write_text((AQUI / "site.html").read_text(encoding="utf-8"), encoding="utf-8")
    threading.Thread(target=_placar, daemon=True).start(); threading.Thread(target=_rotacoes, daemon=True).start()


def dia_novo(): DIARIO.update(noticias=[], movimentos=[], balanco=None); ABERTURA.clear(); BOX.clear()


def _rotacoes():   # times de hoje primeiro; se a API estiver fora, tenta de novo em 30 min, até 20 vezes por dia (o serviço religa às 7h)
    time.sleep(120); import rotacao
    for _ in range(20):
        try:
            if rotacao.atualizar([t for j in N["JOGOS"].values() for t in j["times"]]): return
        except Exception as ex: N["log"]("rotacao:", type(ex).__name__, ex)
        time.sleep(1800)


def _principal(o):   # linha mais equilibrada de cada jogador/estatística
    p = {}
    for (n, s, L), v in o.items():
        if not v["Mais"] or not v["Menos"]: continue   # linha alternativa (só Mais)
        d = abs(v["Mais"] - v["Menos"])
        if (n, s) not in p or d < p[(n, s)][0]: p[(n, s)] = (d, L, v["Mais"], v["Menos"])
    return p


def movimento(g, ant, novo):
    a, b = _principal(ant), _principal(novo)
    for k in a.keys() & b.keys():
        if a[k][1] != b[k][1]: DIARIO["movimentos"].append(dict(t=time.time(), g=g, n=k[0], s=k[1], de=a[k][1], para=b[k][1], odd=b[k][2]))
    DIARIO["movimentos"] = DIARIO["movimentos"][-250:]


def _fonte(n, para):
    """22/12: de onde veio a notícia e quanto demoramos. Canal de lesões (hora da mensagem) ou Basketball Monster."""
    try:
        cs = [x for x in json.loads(N["LESOES"].read_text(encoding="utf-8"))["noticias"] if N["nn"](x["nome"]) == n and x["status"] == para]
        if cs:
            x = max(cs, key=lambda x: x["data"]); tm = datetime.fromisoformat(x["data"]).timestamp()
            if time.time() - tm < 6 * 3600: return dict(fonte=x.get("canal") or "canal", t_msg=tm, atraso=round(time.time() - tm))
    except Exception: pass
    return dict(fonte="Basketball Monster")


def _forte(v):   # mudança de verdade: linha nova/tirada ou odd mexendo 0,08+ (não o tremido de cada leitura)
    a, b = v
    if not a or not b: return True
    return any(abs((a.get(l) or 0) - (b.get(l) or 0)) >= .08 for l in ("Mais", "Menos"))


def demora():
    """22/12 (dono): quanto a Ivibet leva para mexer nas props do time depois de cada notícia nossa.
    Lê odds_AAAA-MM-DD.jsonl (cada mudança de odd, lida a cada ~15 s). Devolve uma linha por notícia de jogo da Ivibet."""
    mud = []
    for f in sorted(AQUI.glob("odds_*.jsonl"))[-2:]:
        for l in f.read_text(encoding="utf-8").splitlines():
            try: x = json.loads(l); mud.append((datetime.fromisoformat(x["t"]).timestamp(), x["jogo"], {k: v for k, v in x["mudou"].items() if _forte(v)}))
            except Exception: pass
    out = []
    for nt in DIARIO["noticias"]:
        if nt.get("para") not in ("out", "doubtful") and nt.get("de") not in ("out", "doubtful"): continue
        g = next((g for g, j in N["JOGOS"].items() if g[0] == "i" and nt["time"] in j["times"]), None)
        if not g: continue
        ini = N["JOGOS"][g]["ini"].timestamp(); time_ = set(N["B_NOMES"].get(nt["time"], ())) | {nt["n"]}
        prim = next(((t, k) for t, jg, m in sorted(mud) if jg == g and nt["t"] - 30 <= t <= ini for k in m if k.split("|")[0] in time_), None)
        antes = next(((t, k) for t, jg, m in sorted(mud) if jg == g and nt["t"] - 1800 <= t < nt["t"] - 30 for k in m if k.split("|")[0] in time_), None)
        out.append(dict(n=nt["n"], time=nt["time"], para=nt["para"], t=nt["t"], fonte=nt.get("fonte"), atraso=nt.get("atraso"),
                        mexeu=round((prim[0] - nt["t"]) / 60, 1) if prim else None, primeiro=prim and prim[1], ja_tinha=bool(antes)))
    return out


def noticia(mud):
    hoje = {t: j for j in N["JOGOS"].values() for t in j["times"]}
    for n, (de, para) in mud.items():
        for t in hoje:
            if n in N["B_NOMES"].get(t, ()): DIARIO["noticias"].append(dict(t=time.time(), time=t, n=n, de=de, para=para, **_fonte(n, para))); break


def _cresce(t, q, joga):
    H = N["hist"][t][-30:]; nome = next((n for _, b in H for n in b if N["nn"](n) == q), None)
    if not nome: return None
    sem, com = [b for _, b in H if nome not in b], [b for _, b in H if nome in b]; ult10 = sum(nome in b for _, b in H[-10:]); out = []
    for n in {n for _, b in H[-4:] for n in b if N["nn"](n) in joga and N["nn"](n) != q}:
        a, c = [b[n] for b in sem if n in b], [b[n] for b in com if n in b]
        if len(c) >= 3 and a: m = lambda v, k: round(sum(x[k] for x in v) / len(v), 1); out.append(dict(n=n, sem=m(a, "m"), com=m(c, "m"), jogos=len(a), pts=[m(c, "PTS"), m(a, "PTS")]))
    return dict(jogou10=ult10, sem=len(sem), cresce=[x for x in sorted(out, key=lambda x: x["com"] - x["sem"]) if x["sem"] - x["com"] >= 1.5][:4])


def alertas():
    o = []
    try: linhas = (AQUI / "alertas.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError: return o
    for l in linhas:
        x = json.loads(l)
        # 22/12 (dono: "tem coisas de ontem aqui ainda"): só os jogos da rodada de hoje (a rodada vira às 7h de Brasília)
        if N["datetime"].fromisoformat(x["ini"]) >= datetime.combine(N["DIA"][0], datetime.min.time()) + timedelta(hours=7) and x.get("odd", 9) >= 1.6: o.append(x)
    for x in o:
        f = N["FOTOS"].get(x.get("g")); v = f and f[-1][1].get((x["n"], x["stat"], x["linha"])); x["agora"] = v and v[x["lado"]]
        b = BOX.get(x["time"])
        if b:
            p = b["j"].get(x["n"]); x["min"], x["val"], x["final"] = (p or {}).get("MIN"), p and sum(int(str(p[k] or 0).split("-")[0]) for k in {"PRA": ("PTS", "REB", "AST"), "PR": ("PTS", "REB"), "PA": ("PTS", "AST"), "RA": ("REB", "AST")}.get(x["stat"], (x["stat"],))), b["final"]
            if b["final"]: x["res"] = "nao_jogou" if not p or p["MIN"] in ("0", "0:00", "") else "green" if (x["val"] > x["linha"]) == (x["lado"] == "Mais") else "red"
    return o


# ---- CLV e resultado de cada aviso (22/12, dono) ----
# clv.json guarda TODOS os avisos de todos os dias: odd do aviso, odd da casa e justa (Pinnacle/FanDuel) no FECHAMENTO
# (última leitura antes do jogo começar), CLV contra os dois e o resultado. É a prova de se o modelo ganha.
ARQ_CLV = AQUI / "clv.json"
PRE = {}   # fechamento provisório dos 12 min antes do jogo


def _ch(x): return f"{x['ini'][:10]}|{x['n']}|{x['stat']}|{x['linha']}|{x['lado']}"


def ler_clv():
    try: return json.loads(ARQ_CLV.read_text(encoding="utf-8"))
    except Exception: return {}


def fechar():
    """Quando o jogo começa: grava o fechamento. Quando acaba: grava o resultado."""
    C, mudou, agora = ler_clv(), False, datetime.now()
    for x in alertas():
        k, ini = _ch(x), N["datetime"].fromisoformat(x["ini"])
        r = C.get(k)
        if r is None and ini - timedelta(minutes=12) <= agora < ini:
            # 23/12 (dono: "errarmos cada vez menos as odds justas"): nos últimos 12 min antes do jogo guarda a justa da Pinnacle/FanDuel
            # e a odd da casa a cada volta; a Bota Ficha/Betako tiram a linha quando o jogo começa e o fechamento ficava vazio
            kk = (x["n"], x["stat"], x["linha"]); q = x.get("g") and N["mercado"].valor(x["g"], kk, x["lado"], 2.0)
            f = N["FOTOS"].get(x.get("g")) or []; v = f and f[-1][1].get(kk); casa_p = v and v.get(x["lado"])
            ant = PRE.get(k) or {}
            PRE[k] = dict(justa=(q[1] if q else ant.get("justa")), casa=casa_p or ant.get("casa"),
                          t=(N["mercado"].MERC.get(x["g"]) or (0,))[0] if q else ant.get("t"))
        if r is None and ini <= agora:
            f = N["FOTOS"].get(x.get("g")) or []; ult = f[-1] if f else None
            if ult and ult[0] < N["datetime"].fromisoformat(x["quando"]).timestamp(): ult = None   # odd parada (casa bloqueada): não é fechamento
            v = ult and ult[1].get((x["n"], x["stat"], x["linha"])); casa_f = v and v.get(x["lado"])
            q = casa_f and N["mercado"].valor(x["g"], (x["n"], x["stat"], x["linha"]), x["lado"], casa_f)
            justa_f = q[1] if q else None
            pre = PRE.pop(k, None) or {}
            casa_f = casa_f or pre.get("casa")
            justa_f = justa_f or pre.get("justa")
            if not justa_f and x.get("g"):   # sem a linha da casa: a justa da Pinnacle/FanDuel do jeito que está
                q2 = N["mercado"].valor(x["g"], (x["n"], x["stat"], x["linha"]), x["lado"], 2.0); justa_f = q2[1] if q2 else None
            r = C[k] = dict(dia=x["ini"][:10], quando=x["quando"], jogo=x["jogo"], casa=N["nome_casa"](x["g"]) if x.get("g") else "", n=x["n"], stat=x["stat"],
                            linha=x["linha"], lado=x["lado"], odd=x["odd"], justa=x["justa"], ev=x["ev"], antiga=bool(x.get("odd_de")),
                            casa_fech=casa_f, justa_fech=justa_f, lido_fech=ult[0] if ult else None,
                            clv_justa=round(x["odd"] / justa_f - 1, 4) if justa_f else None,
                            clv_casa=round(x["odd"] / casa_f - 1, 4) if casa_f else None)
            mudou = True
        if r is not None and x.get("res") and r.get("res") != x["res"]:
            r.update(res=x["res"], val=x.get("val"), u=round(x["odd"] - 1, 2) if x["res"] == "green" else -1 if x["res"] == "red" else 0); mudou = True
    if mudou: ARQ_CLV.write_text(json.dumps(C, ensure_ascii=False, indent=0), encoding="utf-8")
    return C


def resumo_clv(C=None):
    """Totais de todos os dias: avisos, green/red, unidades, CLV médio e quantas bateram o fechamento."""
    L = list((C if C is not None else ler_clv()).values())
    cj = [r["clv_justa"] for r in L if r.get("clv_justa") is not None]; cc = [r["clv_casa"] for r in L if r.get("clv_casa") is not None]
    fe = [r for r in L if r.get("res") in ("green", "red")]
    return dict(n=len(L), green=sum(r["res"] == "green" for r in fe), red=sum(r["res"] == "red" for r in fe), u=round(sum(r["u"] for r in fe), 2),
                clv_justa=round(sum(cj) / len(cj), 4) if cj else None, bateu_justa=sum(c > 0 for c in cj), n_justa=len(cj),
                clv_casa=round(sum(cc) / len(cc), 4) if cc else None, bateu_casa=sum(c > 0 for c in cc), n_casa=len(cc),
                dias=len({r["dia"] for r in L}))


def _placar():
    while True:
        try: fechar()
        except Exception as ex: N["log"]("clv:", type(ex).__name__, ex)
        try:
            ag = datetime.now(); js = [j for j in N["JOGOS"].values() if j["ini"] < ag]
            if js and DIARIO["balanco"] is None:
                for r in B.jogos_do_dia(B.dia_eua(js[0]["ini"].isoformat())):
                    for lado in ("casa", "fora"): BOX[r[lado]] = dict(final=r["final"], status=r["status"], placar=[r["pts_fora"], r["pts_casa"]], j={N["nn"](n): p for n, p in r["jogadores"].items() if p["time"] == r[lado]})
                todos = list(N["JOGOS"].values())
                if len(js) == len(todos) and all(BOX.get(t, {}).get("final") for j in todos for t in j["times"]): balanco()
        except Exception as ex: N["log"]("placar:", type(ex).__name__, ex)
        time.sleep(150)


def _com_clv(A):
    C = ler_clv()
    for x in A:
        r = C.get(_ch(x))
        if r: x.update(casa_fech=r.get("casa_fech"), justa_fech=r.get("justa_fech"), clv_justa=r.get("clv_justa"), clv_casa=r.get("clv_casa"))
    return A


def _dem():
    try: return demora()[-40:][::-1]
    except Exception: return []


def balanco():
    A = alertas(); c = collections.Counter(x.get("res") for x in A); lu = sum(x["odd"] - 1 if x["res"] == "green" else -1 if x["res"] == "red" else 0 for x in A if x.get("res"))
    saiu = [x for x in DIARIO["noticias"] if x["para"] == "out"]; L = ["🏀 <b>Balanço dos avisos de NBA</b>"]
    if A:
        L.append(f"{len(A)} props avisadas: {c['green']} green, {c['red']} red" + (f", {c['nao_jogou']} não jogou" if c["nao_jogou"] else "") + f"\nCom 1u em cada: <b>{lu:+.2f}u</b>".replace(".", ","))
        L.append("\n".join(f"{'✅' if x['res'] == 'green' else '❌' if x['res'] == 'red' else '➖'} {x['n'].title()} {x['lado']} {x['linha']} {N['NOME'][x['stat']]} @{x['odd']:.2f} · deu {x['val']}" for x in A[:25]))
        v = sum(1 for x in A if x.get("odd_de"))
        if v: L.append(f"⚠️ {v} com odd antiga, sem eu conseguir confirmar na casa: esse resultado pode não ser real.")
    else: L.append(f"Nenhum aviso hoje. Desfalques anunciados depois que liguei: {len(saiu)}.")
    try:   # 22/12: resultado dos avisos do LIVE (de hoje)
        import nba_live
        L += nba_live.resumo(nba_live.conferir(BOX), time.time() - 20 * 3600)
    except Exception as ex: N["log"]("live res:", type(ex).__name__, ex)
    try:   # 22/12: demora da Ivibet e das notícias
        D_ = demora()
        if D_:
            ms = sorted(x["mexeu"] for x in D_ if x["mexeu"] is not None)
            L.append(f"⏱️ Ivibet depois das nossas {len(D_)} notícias: mexeu em {len(ms)}" + (f", mediana {ms[len(ms) // 2]:.1f} min".replace(".", ",") if ms else "")
                     + f"; não mexeu até o jogo em {sum(x['mexeu'] is None for x in D_)}; já tinha mexido antes de nós em {sum(x['ja_tinha'] for x in D_)}")
            at = [x["atraso"] for x in D_ if x.get("atraso") is not None]
            if at: L.append(f"📰 Notícias: {len(at)} vieram do canal, chegando em média {sum(at) / len(at):.0f} s depois da mensagem; {len(D_) - len(at)} do Basketball Monster")
    except Exception as ex: N["log"]("demora:", type(ex).__name__, ex)
    try:   # 22/12: CLV de hoje e o acumulado de todos os dias
        C = fechar(); hoje = {k: r for k, r in C.items() if any(_ch(x) == k for x in A)}; h, t = resumo_clv(hoje), resumo_clv(C)
        pc = lambda v: "—" if v is None else f"{v * 100:+.1f}%".replace(".", ",")
        if h["n_justa"] or h["n_casa"]: L.append(f"📈 CLV de hoje: {pc(h['clv_justa'])} contra a justa de fechamento ({h['bateu_justa']} de {h['n_justa']} bateram)"
                                                 f" · {pc(h['clv_casa'])} contra a odd da casa no fechamento ({h['bateu_casa']} de {h['n_casa']})")
        L.append(f"📚 Desde o começo ({t['dias']} dias, {t['n']} avisos): {t['green']} green, {t['red']} red, {t['u']:+.2f}u".replace(".", ",")
                 + f" · CLV médio {pc(t['clv_justa'])} (justa) e {pc(t['clv_casa'])} (casa)")
    except Exception as ex: N["log"]("clv balanço:", type(ex).__name__, ex)
    try:   # 26/12 (dono: "isso vai ser sustentável?"): CLV das apostas FEITAS por casa/mercado e a calibração do modelo
        import termometro; L += termometro.linhas()
    except Exception as ex: N["log"]("termômetro:", type(ex).__name__, ex)
    N["enviar"]("\n\n".join(L)); DIARIO["balanco"] = dict(n=len(A), green=c["green"], red=c["red"], u=round(lu, 2)); _guardar()


def _justas(g, k):   # [pinnacle, fanduel] do Mais e do Menos
    x = (N["mercado"].MERC.get(g) or (0, {}))[1].get(k) or {}
    return x.get("Mais"), x.get("Menos")


def _nossas(st, T):
    """Linhas que o método aponta, com a justa: as que valem (EV >= 3%) e as que ainda não valem (com a odd mínima)."""
    M, o, sem = N["mercado"], [], []; novos = {x["time"] for x in DIARIO["noticias"] if x["para"] == "out" and time.time() - x["t"] < 3 * 3600}
    for g, j in N["JOGOS"].items():
        f = N["FOTOS"].get(g)
        if not f or j["ini"] <= datetime.now(): continue
        P = N["metodo"](g, st, T)
        for k, v in f[-1][1].items():
            for l in ("Mais", "Menos"):
                x = N["do_metodo"](P, k, l); q = x and v[l] and M.valor(g, k, l, v[l])
                if x and not q and x["time"] in novos and x["proj"] / k[2] - 1 >= .04 and l == "Mais": sem.append(dict(g=g, n=k[0], s=k[1], L=k[2], o=v[l], time=x["time"], pq=x["pq"], proj=x["proj"]))
                if q: o.append(dict(g=g, n=k[0], s=k[1], L=k[2], l=l, o=v[l], antiga=any(q0["time"] == x["time"] and q0["t"] > f[-1][0] for q0 in DIARIO["noticias"]), ok=M.passa(q), mi=round(q[1] * (1 + M.minimo(q[2])) + .0049, 2), ev=round(q[0], 4), ju=q[1], f=q[2], time=x["time"], m0=x["m0"], m1=x["m1"], pq=x["pq"], proj=x["proj"]))
    o.sort(key=lambda x: -x["ev"]); return [x for i, x in enumerate(o) if x["ok"] or i < 40], sorted(sem, key=lambda x: -x["proj"] / x["L"])[:15]


def montar(est):
    st, T = est; o = []; hj = {(d, t): a for d, t, a, _, _ in N["jogos"]}
    for g, j in sorted(N["JOGOS"].items(), key=lambda x: x[1]["ini"]):
        times = {}; proj_ = {}
        for t in j["times"]:
            tit = T.get(t, []); pm, B_ = N["proj"](t, st, tit); J = []; proj_.update({n: (m, B_[n]["taxa"]) for n, m in pm.items()}); nomes = {N["nn"](n): n for _, b in N["hist"][t][-24:] for n in b}
            for n, b in sorted(B_.items(), key=lambda x: -pm.get(x[0], 0)):
                if n not in pm: continue
                ult = [(d, x[nomes[n]]) for d, x in N["hist"][t][-14:] if nomes[n] in x][-10:][::-1]
                J.append(dict(n=n, nome=nomes[n], m0=round(b["m"], 1), m1=round(pm[n], 1), tit=n in tit, st=st.get(n), ult=[[d[8:] + "/" + d[5:7], hj.get((d, t)), round(x["m"]), x["PTS"], x["REB"], x["AST"], x["3PT"]] for d, x in ult]))
            fora = [dict(n=n, nome=nomes.get(n, n), st=st.get(n) or "sumiu", m=round(b["m"]), **(_cresce(t, n, pm) or {})) for n, b in sorted(B_.items(), key=lambda x: -x[1]["m"]) if n not in pm and b["m"] >= 10 and st.get(n) in ("out", "doubtful")]
            duv = [dict(n=n, nome=nomes.get(n, n), st=st[n], m=round(B_[n]["m"]), **(_cresce(t, n, pm) or {})) for n in pm if st.get(n) == "questionable"]
            b = BOX.get(t); times[t] = dict(jog=J, fora=fora, duvida=duv, tit=tit, defesa=DEF.get(t), final=bool(b and b["final"]))
        f = N["FOTOS"].get(g); od = f[-1][1] if f else {}; ab = _principal(ABERTURA.get(g, {})); P = []
        for (n, s, L), v in od.items():
            if n in proj_: m, tx = proj_[n]; P.append([n, s, L, v["Mais"], v["Menos"], round(tx[s] * m, 1), ab.get((n, s), (0, None))[1], *_justas(g, (n, s, L))])
        bx = BOX.get(j["times"][0]); o.append(dict(g=g, nome=j["nome"], times=j["times"], ini=j["ini"].timestamp(), link=N['link'](g), casa=N['nome_casa'](g), lido=f[-1][0] if f else None, dados=times, props=P, placar=bx and bx["placar"], status=bx and bx["status"]))
    nossas, espera = _nossas(st, T)
    return dict(jogos=o, nossas=nossas, espera=espera, noticias=DIARIO["noticias"][-80:][::-1], demora=_dem(), movimentos=DIARIO["movimentos"][-120:][::-1], alertas=_com_clv([x for x in alertas() if not (x.get("agora") and (x["agora"] < x.get("justa", 0) or x["agora"] < 1.6))])[::-1], balanco=DIARIO["balanco"], clv=resumo_clv(), bloqueio=None if any(g[0] == 'i' for g in N['JOGOS']) else N['BLOQ']['desde'], rot=sorted(p.stem for p in (AQUI / "rot").glob("*.json")))


def gravar(est):
    if not est or not N["JOGOS"]: return
    d = montar(est); tx = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    if tx != ULT[1] or time.time() - ULT[0] > 60:
        ULT[:] = [time.time(), tx]; tmp = AQUI / "site.tmp"; tmp.write_text(json.dumps(dict(v=time.time(), d=d), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"); tmp.replace(AQUI / "site.json"); _guardar()
