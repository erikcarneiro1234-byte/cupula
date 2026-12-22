"""22/12 (dono: "já monta o aviso do live pra HOJE, tem 2 jogos ao vivo, vamos testar devagar"): LIVE da NBA, SÓ AVISO
(o robô não aposta nada daqui). A cada 30 s lê o placar ao vivo (Basketball Monster: minutos e faltas de cada um) e avisa quando:
  1) FALTAS: titular com 2 faltas no 1º quarto, 3 no 2º, 4 no 3º ou 5 no 4º -> o técnico tira -> reservas ganham minutos (Mais);
  2) LAVADA: 4º quarto (ou fim do 3º) com 20+ de diferença -> titulares descansam (Menos) e reservas jogam (Mais);
  3) LESÃO NO JOGO: canal de lesões diz "won't return / questionable to return" -> colegas ganham minutos.
Mostra as linhas AO VIVO da Ivibet de quem ganha/perde minutos. Ainda sem conta de valor: grava tudo em live.jsonl para medir
se a Ivibet demora a ajustar (no fim do jogo confere se o Mais/Menos de cada linha avisada bateu)."""
import json, re, threading, time
from datetime import datetime
from pathlib import Path
import bmonster as B

AQUI = Path(__file__).resolve().parent; ARQ = AQUI / "live.jsonl"
FALTA = {1: 2, 2: 3, 3: 4, 4: 5}; LAVADA = 20; CADA = 30
STATS = ("PTS", "REB", "AST", "PRA"); NOME_ST = {"PTS": "pontos", "REB": "rebotes", "AST": "assist.", "PRA": "pts+reb+ast"}
N = {}; ARQ_JA = AQUI / "live_ja.json"
try: JA = {tuple(x) for x in json.loads(ARQ_JA.read_text(encoding="utf-8"))}   # não repete aviso depois de reiniciar
except Exception: JA = set()


def _q(status):
    """('2nd 05:12') -> (quarto, minutos que faltam no quarto). None se não está rolando."""
    m = re.search(r"(1st|2nd|3rd|4th|OT)\D*(\d{1,2}):(\d{2})", status or "")
    if not m: return None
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


def _bloco(nome, p, odds, lado, rot):
    nn = N["nn"]; L = _linhas(odds, nn(nome))
    tem = " · ".join(f"{NOME_ST[s]} {_feito(p, s)} → {lado} {str(l).replace('.', ',')} @{x[lado]:.2f}".replace(".", ",", 1)
                     for s, (l, x) in L.items())
    return f"• <b>{nome}</b> ({rot}, {_mn(p.get('MIN')):.0f} min, {_num(p.get('PF'))} falta{'s' if _num(p.get('PF')) != 1 else ''}): " + (tem or "sem linha ao vivo na Ivibet"), \
        [dict(n=nome, stat=s, linha=l, lado=lado, odd=x[lado], feito=_feito(p, s)) for s, (l, x) in L.items()]


def _jogo_ivi(times):
    return next((g for g, j in list(N["JOGOS"].items()) if g[0] == "i" and sorted(j["times"]) == sorted(times)), None)


def _avisar(r, g, motivo, ganham, perdem):
    try: odds = N["ler_jogo_ivi"](g)
    except Exception as e: N["log"]("live ivibet:", e); odds = {}
    q = _q(r["status"]); j = N["JOGOS"][g]
    cab = f"🔴 <b>NBA AO VIVO</b> · Ivibet · {j['nome']}\n{r['status']} · {r['fora']} {r['pts_fora']} x {r['pts_casa']} {r['casa']}\n{motivo}"
    L, reg = [cab], []
    if ganham:
        L.append("\n📈 <b>Ganham minutos (Mais):</b>")
        n0 = len(L)
        for nome, p, rot in ganham:
            t, x = _bloco(nome, p, odds, "Mais", rot)
            if x and len(L) - n0 < 3: L.append(t); reg += x   # só quem tem linha ao vivo na Ivibet
        if len(L) == n0: L.append("• nenhum reserva tem linha ao vivo na Ivibet agora")
    if perdem:
        L.append("\n📉 <b>Perdem minutos (Menos):</b>")
        for nome, p, rot in perdem: t, x = _bloco(nome, p, odds, "Menos", rot); L.append(t); reg += x
    L.append(f"\n🧪 Teste do live: só aviso, robô não aposta. Odds ao vivo lidas às {datetime.now():%H:%M:%S}.")
    N["enviar"]("\n".join(L), links=[("Abrir o jogo na Ivibet", N["link"](g))])
    with open(ARQ, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(t=time.time(), g=g, jogo=j["nome"], times=[r["fora"], r["casa"]], status=r["status"], q=q, motivo=motivo, linhas=reg), ensure_ascii=False) + "\n")
    N["log"]("live aviso:", j["nome"], motivo, len(reg), "linhas")


def _reservas(J, time_, sem=()):
    """reservas do time que mais estão jogando HOJE (quem entra na rotação)."""
    rs = [(n, p) for n, p in J.items() if p["time"] == time_ and not p.get("titular") and n not in sem and _mn(p.get("MIN")) >= 3]
    return [(n, p, "reserva") for n, p in sorted(rs, key=lambda x: -_mn(x[1].get("MIN")))[:6]]


def rodada():
    ag = datetime.now(); js = [j for j in N["JOGOS"].values() if j["ini"] < ag]
    if not js: return
    canal = []
    try:
        canal = [x for x in json.loads(N["LESOES"].read_text(encoding="utf-8"))["noticias"]
                 if re.search(r"return", x["texto"], re.I) and time.time() - datetime.fromisoformat(x["data"]).timestamp() < 900]
    except Exception: pass
    for r in B.jogos_do_dia(B.dia_eua(min(j["ini"] for j in js).isoformat())):
        q = _q(r["status"]); g = _jogo_ivi([r["fora"], r["casa"]])
        if r["final"] or not q or not g: continue
        J = r["jogadores"]; dif = abs(int(r["pts_fora"] or 0) - int(r["pts_casa"] or 0))
        # 1) faltas
        for n, p in J.items():
            pf = _num(p.get("PF"))
            if p.get("titular") and q[0] in FALTA and pf >= FALTA[q[0]] and (g, n, "falta", q[0]) not in JA:
                JA.add((g, n, "falta", q[0]))
                _avisar(r, g, f"⚠️ <b>{n}</b> ({p['time']}, titular) com <b>{pf} faltas</b> no {q[0]}º quarto: deve ir para o banco.",
                        _reservas(J, p["time"]), [(n, p, "titular")])
        # 2) lavada
        if dif >= LAVADA and (q[0] == 4 or (q[0] == 3 and q[1] <= 3)) and (g, "lavada") not in JA:
            JA.add((g, "lavada"))
            for t in (r["fora"], r["casa"]):
                tit = [(n, p, "titular") for n, p in sorted(J.items(), key=lambda x: -_mn(x[1].get("MIN"))) if p["time"] == t and p.get("titular")][:3]
                _avisar(r, g, f"💤 <b>Lavada</b>: {dif} pontos de diferença no {q[0]}º quarto. Titulares do {t} devem descansar.", _reservas(J, t), tit)
        # 3) lesão no jogo (canal)
        for x in canal:
            n = next((n for n in J if N["nn"](n) == N["nn"](x["nome"])), None)
            if n and (g, n, "lesao") not in JA:
                JA.add((g, n, "lesao"))
                _avisar(r, g, f"🚑 {x['texto']}", _reservas(J, J[n]["time"], sem=(n,)), [])


def laco():
    while True:
        try: rodada()
        except Exception as e: N["log"]("live:", type(e).__name__, e)
        try: ARQ_JA.write_text(json.dumps([list(x) for x in JA][-500:]), encoding="utf-8")
        except Exception: pass
        time.sleep(CADA)


def ligar(g):
    N.update(g); threading.Thread(target=laco, daemon=True).start(); N["log"]("live ligado (só aviso)")
