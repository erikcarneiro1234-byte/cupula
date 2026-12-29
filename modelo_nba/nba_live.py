"""22/12 (dono: "já monta o aviso do live pra HOJE, tem 2 jogos ao vivo, vamos testar devagar"): LIVE da NBA, SÓ AVISO
(o robô não aposta nada daqui). A cada 30 s lê o placar ao vivo (Basketball Monster: minutos e faltas de cada um) e avisa quando:
  1) FALTAS: titular com 2 faltas no 1º quarto, 3 no 2º, 4 no 3º ou 5 no 4º -> o técnico tira -> reservas ganham minutos (Mais);
  2) LAVADA: 4º quarto (ou fim do 3º) com 20+ de diferença -> titulares descansam (Menos) e reservas jogam (Mais);
  3) LESÃO NO JOGO: canal de lesões diz "won't return / questionable to return" -> colegas ganham minutos.
Mostra as linhas AO VIVO da Ivibet de quem ganha/perde minutos. Ainda sem conta de valor: grava tudo em live.jsonl para medir
se a Ivibet demora a ajustar (no fim do jogo confere se o Mais/Menos de cada linha avisada bateu)."""
import collections, json, re, threading, time
from datetime import datetime
from pathlib import Path
import bmonster as B

AQUI = Path(__file__).resolve().parent; ARQ = AQUI / "live.jsonl"
FALTA_MIN = 4   # 28/12 (dono): só o aviso de 3 faltas no 2º quarto (levantamento 22-27/12: 2 faltas no 1º perdeu +0,3 min em média, 4 no 3º +0,4, 5 no 4º -0,7; 3 no 2º perdeu +4,9).
# 22/12 (dono): faltas só valem com 4+ min no quarto (perto do intervalo o titular fica em quadra: Doncic 3ª falta a 2:47)
FALTA = {2: 3}; LAVADA = 20; CADA = 4   # 22/12 (dono: "tinha que ser instantâneo"): placar a cada 8 s
EV_LIVE = .10   # o modelo do live é mais grosseiro que o do pré-jogo: só aposta com folga
ARQ_AL = AQUI / "live_alertas.jsonl"   # o robô do PC lê este (nba_ponte, /live real|teste)
STATS = ("PTS", "REB", "AST", "PRA"); NOME_ST = {"PTS": "pontos", "REB": "rebotes", "AST": "assist.", "PRA": "pts+reb+ast"}
N = {}; ARQ_JA = AQUI / "live_ja.json"
try: JA = {tuple(x) for x in json.loads(ARQ_JA.read_text(encoding="utf-8"))}   # não repete aviso depois de reiniciar
except Exception: JA = set()


def _q(status):
    """('2nd 05:12') -> (quarto, minutos que faltam no quarto). None se não está rolando."""
    m = re.search(r"(1st|2nd|3rd|4th|OT)\D*(\d{1,2}):(\d{2})", status or "")
    if not m:   # 22/12: no último minuto a ESPN mostra só os segundos ("2nd 12.6")
        m2 = re.search(r"(1st|2nd|3rd|4th|OT)\s+(\d{1,2}(?:\.\d)?)$", status or "")
        return ({"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "OT": 5}[m2[1]], float(m2[2]) / 60) if m2 else None
    return {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "OT": 5}[m[1]], int(m[2]) + int(m[3]) / 60


def _mn(s):
    a = str(s or "0").split(":"); return int(a[0] or 0) + (int(a[1]) / 60 if len(a) > 1 else 0)


def _num(x):
    try: return int(str(x).split("-")[0])
    except Exception: return 0


def _linhas(odds, n):
    """linha principal ao vivo de cada estatística do jogador (a mais equilibrada, com Mais e Menos)."""
    o = {}
    for (q, s, L), x in odds.items():
        if q != n or s not in STATS or not x.get("Mais") or not x.get("Menos"): continue
        if s not in o or abs(x["Mais"] - x["Menos"]) < abs(o[s][1]["Mais"] - o[s][1]["Menos"]): o[s] = (L, x)
    return o


def _feito(p, s):
    return sum(_num(p.get(k)) for k in ("PTS", "REB", "AST")) if s == "PRA" else _num(p.get(s))


def _taxa(t, nome):
    """ritmo por minuto da temporada (histórico do modelo)."""
    try:
        B = N["base"](t)[0]; nn = N["nn"]
        return next((b["taxa"], b["m"]) for n, b in B.items() if nn(n) == nn(nome))
    except Exception: return None, None


def _chance(s, tx, rest, feito, L, lado):
    """P(lado) com o que ele já fez + ritmo × minutos que faltam (mesma distribuição do pré-jogo)."""
    pt = {"PRA": ("PTS", "REB", "AST")}.get(s, (s,)); mu = sum(tx[k] for k in pt) * max(0, rest); falta = L - feito
    if falta < 0: p = 1.0
    else: p = N["pmais"](mu, s, falta) if mu > 0 else 0.0
    return p if lado == "Mais" else 1 - p


def _bloco(nome, p, odds, lado, rot, rest=None):
    """rest = minutos que ele ainda deve jogar (pela situação). Com isso: projeção, justa e EV de cada linha ao vivo."""
    nn = N["nn"]; L = _linhas(odds, nn(nome)); tx, m0 = _taxa(p["time"], nome); partes, reg = [], []
    for s, (l, x) in L.items():
        f = _feito(p, s); txt = f"{NOME_ST[s]} {f} → {lado} {str(l).replace('.', ',')} @{x[lado]:.2f}".replace(".", ",", 1)
        r = dict(n=nome, stat=s, linha=l, lado=lado, odd=x[lado], feito=f, min=round(_mn(p.get("MIN")), 1), time=p["time"])
        if tx and rest is not None:
            pm = _chance(s, tx, rest, f, l, lado); pc = (1 / x[lado]) / (1 / x["Mais"] + 1 / x["Menos"])
            pr = (pm + pc) / 2   # meio a meio com a linha da casa sem margem: o modelo do live é cru, não deixa um exagero virar EV gigante
            if 0 < pm < 1:
                # 22/12: chance do modelo nas linhas vizinhas (mesmo lado). Se a Ivibet tirar a linha do aviso, o robô
                # tenta a vizinha com justa = 1 / (chance do modelo nela + o mesmo ajuste meio a meio que esta linha levou)
                r["viz"] = {str(l + d): round(min(0.97, max(0.03, pr + _chance(s, tx, rest, f, l + d, lado) - pm)), 4) for d in (-2, -1, 1, 2) if l + d > 0}
                r.update(justa=round(1 / pr, 3), ev=round(pr * x[lado] - 1, 3), proj=round(f + sum(tx[k] for k in {"PRA": ("PTS", "REB", "AST")}.get(s, (s,))) * rest, 1), rest=round(rest, 1))
                txt += f" (proj. {r['proj']:.1f}, justa {r['justa']:.2f}, EV {r['ev'] * 100:+.0f}%{' ✅' if r['ev'] >= EV_LIVE else ''})".replace(".", ",")
        partes.append(txt); reg.append(r)
    return f"• <b>{nome}</b> ({rot}, {_mn(p.get('MIN')):.0f} min, {_num(p.get('PF'))} falta{'s' if _num(p.get('PF')) != 1 else ''}" \
        + (f", deve jogar mais {rest:.0f}" if rest is not None else "") + "): " + (" · ".join(partes) or "sem linha ao vivo nas casas"), reg


def _jogo_ivi(times):
    return next((g for g, j in list(N["JOGOS"].items()) if g[0] == "i" and sorted(j["times"]) == sorted(times)), None)


def _jogo_bk(times):
    return next((g for g, j in list(N["JOGOS"].items()) if g[0] == "k" and sorted(j["times"]) == sorted(times)), None)


def _melhor(nome, p, casas, lado, rot, rest):
    """23/12 (dono: "é pra ler linhas ao vivo na betako e botaficha tbm"): o bloco do jogador na casa de maior EV (Ivibet ou
    Betako; a Bota Ficha não tem props de jogador ao vivo). Cada linha leva o código da casa (g) para o robô apostar nela."""
    best = None
    for gc, odds, nm in casas:
        t, x = _bloco(nome, p, odds, lado, rot, rest)
        for y in x: y["g"] = gc
        sc = max([y.get("ev", -9) for y in x] or [-99])
        if best is None or sc > best[0]: best = (sc, t.replace("): ", f") · {nm}: ", 1) if x else t, x)
    return best[1], best[2]


def _avisar(r, g, motivo, ganham, perdem):
    try: odds = N["ler_jogo_ivi"](g)
    except Exception as e: N["log"]("live ivibet:", e); odds = {}
    casas = [(g, odds, "Ivibet")]
    gk = _jogo_bk([r["fora"], r["casa"]])
    if gk:
        try: casas.append((gk, N["ler_jogo_bk"](gk), "Betako"))
        except Exception as e: N["log"]("live betako:", e)
    q = _q(r["status"]); j = N["JOGOS"][g]
    cab = f"🔴 <b>NBA AO VIVO</b> · {' + '.join(c[2] for c in casas)} · {j['nome']}\n{r['status']} · {r['fora']} {r['pts_fora']} x {r['pts_casa']} {r['casa']}\n{motivo}"
    L, reg = [cab], []
    if ganham:
        L.append("\n📈 <b>Ganham minutos (Mais):</b>")
        n0 = len(L)
        for nome, p, rot, rest in ganham:
            t, x = _melhor(nome, p, casas, "Mais", rot, rest)
            if x and len(L) - n0 < 3: L.append(t); reg += x   # só quem tem linha ao vivo
        if len(L) == n0: L.append("• nenhum reserva tem linha ao vivo agora")
    if perdem:
        L.append("\n📉 <b>Perdem minutos (Menos):</b>")
        for nome, p, rot, rest in perdem: t, x = _melhor(nome, p, casas, "Menos", rot, rest); L.append(t); reg += x
    bons = [x for x in reg if x.get("ev", -1) >= EV_LIVE and x["odd"] >= 1.6]
    L.append(f"\n{'🤖 Vai para o robô: ' + str(len(bons)) + ' linha(s) com EV ≥ ' + str(int(EV_LIVE * 100)) + '%' if bons else 'Nenhuma linha com valor suficiente para o robô'}. Odds ao vivo lidas às {datetime.now():%H:%M:%S}.")
    with open(ARQ_AL, "a", encoding="utf-8") as f:
        for x in bons:
            f.write(json.dumps(dict(x, g=x.get("g") or g, sel=N["BK_SEL"].get((x.get("g"), N["nn"](x["n"]), x["stat"], x["linha"], x["lado"])) if str(x.get("g"))[0] == "k" else None, jogo=j["nome"], ini=j["ini"].isoformat(), quando=datetime.now().isoformat(timespec="seconds"), pq=[re.sub(r"<[^>]+>", "", motivo)[:80]], vale=round((x["odd"] / x["justa"] - 1) / (x["odd"] - 1) / 4 * 100, 2), live=True), ensure_ascii=False) + "\n")
    N["enviar"]("\n".join(L), links=[("Abrir o jogo na Ivibet", N["link"](g))] + ([("Abrir o jogo na Betako", N["link"](gk))] if gk else []))
    with open(ARQ, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(t=time.time(), g=g, jogo=j["nome"], times=[r["fora"], r["casa"]], status=r["status"], q=q, motivo=motivo, linhas=reg), ensure_ascii=False) + "\n")
    N["log"]("live aviso:", j["nome"], motivo, len(reg), "linhas")


# ---- 22/12 (dono: "liga a rotação no live"): rot/TIME.json = segundos em quadra de cada um nos últimos jogos (rotacao.py) ----
_ROT = {}


def _rot(t):
    """últimos 10 jogos completos do time: [{nome normalizado: [[ini, fim], ...]}]"""
    f = AQUI / "rot" / f"{t}.json"
    try:
        mt = f.stat().st_mtime
        if _ROT.get(t, (0,))[0] != mt:
            js = [g for g in json.loads(f.read_text(encoding="utf-8"))["jogos"] if g.get("fim", 0) >= 2880][:10]
            _ROT[t] = (mt, [{N["nn"](n): iv for n, iv in g["t"].items()} for g in js])
        return _ROT[t][1]
    except Exception: return []


def _em(iv, a, b): return sum(max(0, min(y, b) - max(x, a)) for x, y in iv)


def _inter(A, B): return sum(max(0, min(y, d) - max(x, c)) for x, y in A for c, d in B)


def _fora(iv, fim=2880):
    o, ult = [], 0
    for x, y in sorted(iv):
        if x > ult: o.append([ult, x])
        ult = max(ult, y)
    if ult < fim: o.append([ult, fim])
    return o


def _seg(q): return (q[0] - 1) * 720 + (720 - q[1] * 60) if q[0] <= 4 else 2880


def rot_resto(t, n, a, b=2880):
    """minutos que ele costuma jogar entre os segundos a e b do jogo (média dos jogos em que jogou). None se tem pouco jogo."""
    v = [_em(g[n], a, b) / 60 for g in _rot(t) if g.get(n)]
    return sum(v) / len(v) if len(v) >= 3 else None


def substitutos(t, quem):
    """quem entra quando 'quem' (lista) senta: quanto cada colega fica MAIS em quadra com eles no banco do que com eles em quadra.
    A soma dá ~1 por jogador que sai (5 em quadra sempre). {nome normalizado: peso}"""
    w = collections.Counter()
    for n in quem:
        off = on = 0; A, B = collections.Counter(), collections.Counter()
        for g in _rot(t):
            if not g.get(n): continue
            fo = _fora(g[n]); off += sum(y - x for x, y in fo); on += sum(y - x for x, y in g[n])
            for y, iv in g.items():
                if y != n and iv: A[y] += _inter(iv, fo); B[y] += _inter(iv, g[n])
        if off and on:
            for y in A: w[y] += max(0, A[y] / off - B[y] / on)
    return w


def _resto_jogo(q):
    """minutos de jogo que faltam (sem prorrogação)."""
    return max(0, (4 - q[0]) * 12 + q[1]) if q[0] <= 4 else q[1]


def _normal(time_, nome, p, q):
    """minutos que ele jogaria daqui ao fim num jogo normal: o costume dele menos o que já jogou, no máximo o ritmo dele no que falta."""
    R = _resto_jogo(q); r = rot_resto(time_, N["nn"](nome), _seg(q)) if q[0] <= 4 else None
    if r is not None: return min(R, r)   # pela rotação dos últimos jogos (quando ele costuma estar em quadra daqui ao fim)
    _, m0 = _taxa(time_, nome); m0 = m0 or _mn(p.get("MIN")) or 15
    return max(0, min(m0 - _mn(p.get("MIN")), R * m0 / 48 * 1.3))


def _reservas(J, time_, q, extra=0.0, sem=(), quem=()):
    """quem herda os minutos de 'quem': pela rotação (substitutos); sem rotação, os reservas que mais estão jogando HOJE."""
    nn = N["nn"]; w = substitutos(time_, [nn(x) for x in quem]) if quem else {}
    cand = [(n, p) for n, p in J.items() if p["time"] == time_ and n not in sem and n not in quem and w.get(nn(n), 0) >= .08]
    if cand:
        tot = sum(w[nn(n)] for n, _ in cand)
        return [(n, p, "titular" if p.get("titular") else "reserva", _normal(time_, n, p, q) + extra * min(1, w[nn(n)] / max(tot, len(quem))))
                for n, p in sorted(cand, key=lambda x: -w[nn(x[0])])[:4]]
    rs = [(n, p) for n, p in J.items() if p["time"] == time_ and not p.get("titular") and n not in sem and _mn(p.get("MIN")) >= 3]
    rs = sorted(rs, key=lambda x: -_mn(x[1].get("MIN")))[:6]
    return [(n, p, "reserva", _normal(time_, n, p, q) + extra * (.35 if i < 2 else .1)) for i, (n, p) in enumerate(rs)]


def _placares(js):
    """22/12: ESPN ao vivo (o robô do PC manda a cada 5 s em live_box.json); se não estiver fresca, Basketball Monster (~1 min)."""
    try:
        d = json.loads((AQUI / "live_box.json").read_text(encoding="utf-8"))
        if time.time() - d["t"] < 20 and d["jogos"]: return d["jogos"]
    except Exception: pass
    return B.jogos_do_dia(B.dia_eua(min(j["ini"] for j in js).isoformat()))


def rodada():
    ag = datetime.now(); js = [j for j in N["JOGOS"].values() if j["ini"] < ag]
    if not js: return
    canal = []
    try:
        canal = [x for x in json.loads(N["LESOES"].read_text(encoding="utf-8"))["noticias"]
                 if re.search(r"return", x["texto"], re.I) and time.time() - datetime.fromisoformat(x["data"]).timestamp() < 900]
    except Exception: pass
    for r in _placares(js):
        q = _q(r["status"]); g = _jogo_ivi([r["fora"], r["casa"]])
        if r["final"] or not q or not g: continue
        J = r["jogadores"]; dif = abs(int(r["pts_fora"] or 0) - int(r["pts_casa"] or 0))
        # 1) faltas
        for n, p in J.items():
            pf = _num(p.get("PF"))
            if p.get("titular") and q[0] in FALTA and pf >= FALTA[q[0]] and q[1] >= FALTA_MIN and (g, N["nn"](n), "falta", q[0]) not in JA:
                JA.add((g, N["nn"](n), "falta", q[0]))
                nor = _normal(p["time"], n, p, q); T = _seg(q); rq = rot_resto(p["time"], N["nn"](n), T, q[0] * 720)
                perde = min(nor, (rq if rq is not None else q[1] * nor / max(1, _resto_jogo(q)) * 1.5) + (2 if q[0] <= 2 else 0))   # fica fora o resto do quarto
                _avisar(r, g, f"⚠️ <b>{n}</b> ({p['time']}, titular) com <b>{pf} faltas</b> no {q[0]}º quarto: deve ir para o banco.",
                        _reservas(J, p["time"], q, perde, quem=(n,)), [(n, p, "titular", nor - perde)])
        # 2) lavada
        if dif >= LAVADA and (q[0] == 4 or (q[0] == 3 and q[1] <= 3)) and (g, "lavada") not in JA:
            JA.add((g, "lavada"))
            for t in (r["fora"], r["casa"]):
                R = _resto_jogo(q); tit = [(n, p, "titular", min(_normal(t, n, p, q), max(0, R - 8) * .5)) for n, p in sorted(J.items(), key=lambda x: -_mn(x[1].get("MIN"))) if p["time"] == t and p.get("titular")][:3]
                ganho = sum(_normal(t, n, p, q) - x for n, p, _, x in tit)
                _avisar(r, g, f"💤 <b>Lavada</b>: {dif} pontos de diferença no {q[0]}º quarto. Titulares do {t} devem descansar.", _reservas(J, t, q, ganho, sem=[x[0] for x in tit], quem=[x[0] for x in tit]), tit)
        # 3) lesão no jogo (canal)
        for x in canal:
            n = next((n for n in J if N["nn"](n) == N["nn"](x["nome"])), None)
            if n and (g, N["nn"](n), "lesao") not in JA:
                JA.add((g, N["nn"](n), "lesao"))
                ex = _normal(J[n]["time"], n, J[n], q) * (1 if re.search(r"(won.t|will not|ruled out).{0,20}return", x["texto"], re.I) else .5)
                _avisar(r, g, f"🚑 {x['texto']}", _reservas(J, J[n]["time"], q, ex, sem=(n,), quem=(n,)), [])


# ---- 22/12 (dono: "faz a conferência de resultado dos avisos do live") ----
ARQ_RES = AQUI / "live_res.json"


def _val(p, s):
    return sum(_num(p.get(k)) for k in ("PTS", "REB", "AST")) if s == "PRA" else _num(p.get(s))


def conferir(BOX):
    """Confere os avisos do live com o placar final (BOX[time] = {final, j: {nome normalizado: estatísticas}}, do site_nba).
    Cada linha: green/red/nao_jogou + minutos previstos x jogados. Guarda em live_res.json (chave = hora|jogador|stat|linha|lado)."""
    try: R = json.loads(ARQ_RES.read_text(encoding="utf-8"))
    except Exception: R = {}
    nn = N["nn"]; novo = 0
    try: avs = [json.loads(l) for l in ARQ.read_text(encoding="utf-8").splitlines() if l.strip()]
    except Exception: avs = []
    for a in avs:
        for x in a.get("linhas") or []:
            k = f"{int(a['t'])}|{x['n']}|{x['stat']}|{x['linha']}|{x['lado']}"
            if k in R: continue
            t = x.get("time") or next((t for t in a.get("times", []) if nn(x["n"]) in (BOX.get(t) or {}).get("j", {})), None)
            bx = BOX.get(t) if t else None
            if not bx or not bx.get("final"): continue
            p = bx["j"].get(nn(x["n"]))
            if not p or _mn(p.get("MIN")) == 0: res, v, m = "nao_jogou", 0, 0
            else:
                v, m = _val(p, x["stat"]), _mn(p.get("MIN"))
                res = "green" if (v > x["linha"]) == (x["lado"] == "Mais") else "red"
            mo = a.get("motivo", ""); tipo = "faltas" if "falta" in mo else "lavada" if "Lavada" in mo else "lesão"
            R[k] = dict(t=a["t"], tipo=tipo, q=(a.get("q") or [0])[0], jogo=a.get("jogo"), motivo=re.sub(r"<[^>]+>", "", a.get("motivo", ""))[:120], n=x["n"], stat=x["stat"], linha=x["linha"],
                        lado=x["lado"], odd=x["odd"], ev=x.get("ev"), robo=x.get("ev", -1) >= EV_LIVE and x["odd"] >= 1.6, res=res, val=v,
                        min_prev=round(x["min"] + x["rest"], 1) if x.get("rest") is not None and x.get("min") is not None else None, min_real=round(m, 1))
            novo += 1
    if novo: ARQ_RES.write_text(json.dumps(R, ensure_ascii=False), encoding="utf-8")
    return R


def resumo(R, desde=0):
    """linhas de texto para o balanço: tudo o que foi avisado e só o que iria para o robô (EV >= 10%)."""
    L = [x for x in R.values() if x["t"] >= desde]
    if not L: return []
    def conta(X):
        X = [x for x in X if x["res"] in ("green", "red")]; g = sum(x["res"] == "green" for x in X)
        return len(X), g, sum(x["odd"] - 1 if x["res"] == "green" else -1 for x in X)
    n, g, u = conta(L); nr, gr, ur = conta([x for x in L if x["robo"]])
    mp = [(x["min_prev"], x["min_real"]) for x in L if x.get("min_prev") is not None and x["res"] != "nao_jogou"]
    out = [f"🔴 <b>Live</b>: {n} linhas avisadas, {g} green · 1u em cada: <b>{u:+.2f}u</b>".replace(".", ",")
           + (f"\n🤖 Só as com EV ≥ {int(EV_LIVE * 100)}% (as do robô): {nr} linhas, {gr} green · <b>{ur:+.2f}u</b>".replace(".", ",") if nr else "")]
    por = collections.defaultdict(list)   # 22/12 (dono): qual gatilho/quarto funciona
    for x in L: por[f"{x.get('tipo', '?')} no {x.get('q', 0)}º quarto"].append(x)
    if len(por) > 1:
        out.append("📊 Por gatilho: " + " · ".join(f"{k}: {conta(v)[1]}/{conta(v)[0]} green, {conta(v)[2]:+.2f}u".replace(".", ",") for k, v in sorted(por.items())))
    if mp: out.append(f"⏱️ Minutos: o modelo previu {sum(a for a, _ in mp) / len(mp):.1f}, jogaram {sum(b for _, b in mp) / len(mp):.1f} (erro médio {sum(abs(a - b) for a, b in mp) / len(mp):.1f})".replace(".", ","))
    out.append("\n".join(f"{'✅' if x['res'] == 'green' else '❌' if x['res'] == 'red' else '➖'}{'🤖' if x['robo'] else ''} {x['n']} {x['lado']} {x['linha']} {NOME_ST.get(x['stat'], x['stat'])} @{x['odd']:.2f} · deu {x['val']}"
                         + (f" · min {x['min_prev']:.0f}→{x['min_real']:.0f}" if x.get("min_prev") is not None else "") for x in sorted(L, key=lambda x: x["t"])[:25]))
    return out


def laco():
    while True:
        try: rodada()
        except Exception as e: N["log"]("live:", type(e).__name__, e)
        try: ARQ_JA.write_text(json.dumps([list(x) for x in JA][-500:]), encoding="utf-8")
        except Exception: pass
        time.sleep(CADA)


def ligar(g):
    N.update(g); threading.Thread(target=laco, daemon=True).start(); N["log"]("live ligado (só aviso)")
