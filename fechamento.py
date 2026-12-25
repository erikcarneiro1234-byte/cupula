"""23/12/2026 (dono: "cadê o fechamento do dia com os CLVs que pegamos em todas as bets que apostamos automaticamente? se
a aposta fechou positiva ou não, etc" / "monta o fechamento diário com os CLVs agora").

Relatório no privado do AUTOMAÇÃO, por robô: apostas, green/red/pendentes, apostado, lucro, ROI e o CLV de cada aposta
(odd que pegamos ÷ justa no fechamento − 1; positivo = pegamos melhor que o mercado fechou).
Sai sozinho às 10h com o dia anterior (avisos_robo.py) e quando o dono toca "📊 Fechamento" no painel (dia de hoje).
Só LÊ o Track e os registros de CLV: não grava nada.
CLV de onde: EV+ Ivibet/Betou e Modelo NBA -> aposta_pc_clv.json (Pinnacle nos 10 min antes do jogo);
Golazo · AutoTracker -> aposta_auto_at.json; Golazo · tips -> aposta_auto.json (quando tiver).
Superodds, Cocobet e BotaFicha ainda sem CLV (odd turbinada/tip de grupo: sem fechamento de mercado comparável).
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import cupula

DONO = "1358662817"
BRT = timezone(timedelta(hours=-3))
ORDEM = ["🚀 Superodds", "🎯 EV+ Ivibet/Betou", "🏀 Modelo NBA", "📺 NBA ao vivo", "🟦 Golazo · AutoTracker",
         "🟦 Golazo · tips da Cúpula", "🥥 Cocobet", "🦅 BotaFicha"]


def grupo(b):
    """Qual robô fez a aposta (None = aposta feita à mão)."""
    ev, t = str(b.get("ev_id") or ""), str(b.get("tipster") or "")
    gz = str(b.get("casa") or "").lower() in ("golazo", "cloudbet")
    if ev.startswith("coco:"):
        return "🥥 Cocobet"
    if ev.startswith("bota:"):
        return "🦅 BotaFicha"
    if t == "AutoTracker" and gz:
        return "🟦 Golazo · AutoTracker"
    if b.get("robo"):
        return "🟦 Golazo · tips da Cúpula" if gz else "🚀 Superodds"
    if t == "AutoTracker EV+":
        return "🎯 EV+ Ivibet/Betou"
    if t.startswith("Modelo NBA Live"):
        return "📺 NBA ao vivo"
    if t.startswith("Modelo NBA"):
        return "🏀 Modelo NBA"
    if t == "AutoTracker" and gz:
        return "🟦 Golazo · AutoTracker"
    return None


def _json(nome):
    try:
        return json.loads((cupula.PASTA / nome).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _clvs():
    """id da aposta no Track -> (clv, fonte)."""
    out = {}
    for k, x in _json("aposta_pc_clv.json").items():
        if x.get("clv") is not None:
            out[str(k)] = (x["clv"], x.get("fonte") or "")
    for arq in ("aposta_auto_at.json", "aposta_auto.json"):
        for x in _json(arq).values():
            if x.get("track") and x.get("clv") is not None:
                out[str(x["track"])] = (x["clv"], x.get("clv_fonte") or "")
    return out


def _rs(v):
    return f"{'+' if v > 0.004 else '-' if v < -0.004 else ''}R$ {abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(v):
    return f"{v * 100:+.1f}%".replace(".", ",")


def relatorio(dia=None):
    """dia: date (padrão: hoje, horário de Brasília). Apostas dos JOGOS desse dia (25/12; antes: criadas no dia)."""
    import track as T
    dia = dia or datetime.now(BRT).date()
    d = T._ler()
    clv = _clvs()
    gs = {}
    for i, b in d["apostas"].items():
        if b.get("usuario") != DONO or b.get("excluida"):
            continue
        # 25/12 (dono: "ontem nem teve nba e tá contando nba no fechamento"): conta pelo DIA DO JOGO (início, horário de
        # Brasília); sem início, pelo dia em que a aposta foi feita. Antes era o dia da aposta: as ao vivo da madrugada
        # (jogos da noite anterior) e as feitas na véspera do jogo caíam no dia errado
        try:
            x = datetime.fromisoformat(str(b.get("inicio") or b["criada"]))
            x = x if x.tzinfo else x.replace(tzinfo=BRT if b.get("inicio") else timezone.utc)
            criada = x.astimezone(BRT).date()
        except Exception:
            continue
        g = grupo(b)
        if criada != dia or not g:
            continue
        gs.setdefault(g, []).append((i, b))
    if not gs:
        return f"📊 <b>Fechamento {dia:%d/%m}</b>\nNenhuma aposta automática nesse dia."
    tot_ap = tot_lu = 0.0
    tot_n = tot_dec = 0
    blocos = []
    for g in ORDEM + sorted(set(gs) - set(ORDEM)):
        if g not in gs:
            continue
        l = gs[g]
        ap = sum(float(b.get("valor") or 0) for _, b in l)
        lus = [(i, b, T._lucro(b)) for i, b in l]
        dec = [x for x in lus if x[2] is not None and x[1].get("status") != "pendente"]   # 25/12: pendente não é decidida
        lu = sum(x[2] for x in dec)
        ap_dec = sum(float(b.get("valor") or 0) for _, b, _ in dec)
        verdes = sum(1 for x in dec if x[2] > 0.004)
        reds = sum(1 for x in dec if x[2] < -0.004)
        pend = len(l) - len(dec)
        tot_ap += ap; tot_lu += lu; tot_n += len(l); tot_dec += len(dec)
        linhas = [f"<b>{g}</b> — {len(l)} aposta{'s' if len(l) != 1 else ''} · ✅ {verdes} ❌ {reds}" + (f" ⏳ {pend}" if pend else ""),
                  f"   apostado {_rs(ap).lstrip('+')} · lucro <b>{_rs(lu)}</b>" + (f" (ROI {_pct(lu / ap_dec)})" if ap_dec else "")]
        med = [(i, b, clv[i]) for i, b in l if i in clv]
        if med:
            cs = [c for _, _, (c, _) in med]
            pos = sum(1 for c in cs if c > 0)
            linhas.append(f"   📏 CLV: média <b>{_pct(sum(cs) / len(cs))}</b> · {pos} fecharam a favor, {len(cs) - pos} contra"
                          + (f" · {len(l) - len(med)} sem medida" if len(l) > len(med) else ""))
            for i, b, (c, fonte) in sorted(med, key=lambda x: -x[2][0])[:12]:
                st = {"green": "✅", "red": "❌", "pendente": "⏳"}.get(b.get("status"), "↩️")
                linhas.append(f"   {'📈' if c > 0 else '📉'} {_pct(c)} {st} {str(b.get('aposta') or b.get('descricao') or '')[:38]} "
                              f"@{str(b.get('odd')).replace('.', ',')}" + (" (Golazo)" if "Golazo" in fonte else ""))
            if len(med) > 12:
                linhas.append(f"   … e mais {len(med) - 12}")
        else:
            linhas.append("   📏 CLV: sem medida" + (" (odd turbinada/tip de grupo)" if g in ("🚀 Superodds", "🥥 Cocobet", "🦅 BotaFicha")
                                                    else " (aposta ao vivo ou jogo fora da Pinnacle)"))
        blocos.append("\n".join(linhas))
    cab = (f"📊 <b>Fechamento {dia:%d/%m} — apostas automáticas</b>\n{tot_n} apostas · {tot_dec} decididas · lucro "
           f"<b>{_rs(tot_lu)}</b> · apostado {_rs(tot_ap).lstrip('+')}")
    txt = cab + "\n\n" + "\n\n".join(blocos) + ("\n\n📏 CLV = odd que pegamos ÷ justa no fechamento (Pinnacle). "
                                                "Positivo = pegamos melhor que o mercado fechou: é o sinal de que o robô tem valor.")
    return txt[:3990]


def ontem():
    return relatorio(datetime.now(BRT).date() - timedelta(days=1))
