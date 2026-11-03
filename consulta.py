"""
Respostas dos comandos de consulta do bot (saldo, hoje, abertas), para ver tudo pelo celular.
Usa os mesmos dados do painel: planilha + saldos ao vivo (15 min) + histórico + apostas em aberto.
"""
import html
from datetime import date, datetime

import abertas
import bookmaker
import painel
import relatorio

COTACAO = 5  # dólar fixo em R$ 5,00, como no painel
ORDEM = painel.CASAS
e = html.escape


def _usd(v, sinal=False):
    s = ("+" if v >= 0 else "−") if sinal else ("−" if v < 0 else "")
    return f"{s}${abs(v):,.2f}"


def _brl(v, sinal=False):
    s = ("+" if v >= 0 else "−") if sinal else ("−" if v < 0 else "")
    return s + "R$ " + f"{abs(v) * COTACAO:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _bancas():
    """{casa: {total, aberto, disponivel, inicial_hoje, ao_vivo}} com o dia de hoje ao vivo."""
    hoje = date.today()
    linhas = painel.ler_planilha()
    saldos = abertas.ler_saldos()
    vivo_ok = (saldos["atualizado"] or "")[:10] == hoje.isoformat()
    out = {}
    for casa in ORDEM:
        da_casa = [l for l in linhas if l["casa"] == casa and l["data"] <= hoje]
        hoje_l = next((l for l in da_casa if l["data"] == hoje), None)
        s = saldos["casas"].get(casa)
        if hoje_l and hoje_l["total"] is None and vivo_ok and s:
            total, aberto, vivo = s["disponivel"] + s["aberto"], s["aberto"], True
        else:
            preenchidas = [l for l in da_casa if l["total"] is not None]
            if not preenchidas:
                continue
            total, aberto, vivo = preenchidas[-1]["total"], preenchidas[-1]["aberto"] or 0, False
        out[casa] = {"total": total, "aberto": aberto, "disponivel": total - aberto,
                     "inicial_hoje": hoje_l["inicial"] if hoje_l else None, "ao_vivo": vivo}
    return out, saldos["atualizado"] if vivo_ok else None


def texto_saldo():
    bancas, quando = _bancas()
    tot = sum(b["total"] for b in bancas.values())
    disp = sum(b["disponivel"] for b in bancas.values())
    ab = sum(b["aberto"] for b in bancas.values())
    linhas = [f"💰 <b>Saldos</b>" + (f" · ao vivo {quando[11:16]}" if quando else ""), ""]
    for casa, b in bancas.items():
        marca = "" if b["ao_vivo"] else " <i>(último fechamento)</i>"
        linhas.append(f"<b>{e(casa)}</b>{marca}\n"
                      f"   Disponível: <b>{_usd(b['disponivel'])}</b> · {_brl(b['disponivel'])}\n"
                      f"   Em aposta: {_usd(b['aberto'])} · Total: {_usd(b['total'])}")
    linhas += ["", "━━━━━━━━━━━━━━━━━━",
               f"Disponível: <b>{_usd(disp)}</b> · {_brl(disp)}",
               f"Em aposta: {_usd(ab)} · {_brl(ab)}",
               f"Banca total: <b>{_usd(tot)}</b> · {_brl(tot)}"]
    return "\n".join(linhas)


def texto_hoje():
    hoje = date.today()
    bancas, quando = _bancas()
    linhas = [f"📅 <b>Hoje, {hoje:%d/%m}</b>" + (f" · ao vivo {quando[11:16]}" if quando else ""), ""]
    total_pl = 0.0
    tab = []
    for casa, b in bancas.items():
        if b["inicial_hoje"] is None or not b["ao_vivo"]:
            continue
        pl = b["total"] - b["inicial_hoje"]
        total_pl += pl
        tab.append(f"{casa:<11}{_usd(pl, True):>9}")
    if tab:
        linhas += ["<b>P/L do dia por casa</b>", "<pre>" + e("\n".join(tab)) + "</pre>",
                   f"Total do dia: <b>{_usd(total_pl, True)}</b> · {_brl(total_pl, True)}", ""]

    apostas = [a for a in relatorio.ler_historico() if a.get("data") == hoje.isoformat()]
    ids = {(a["casa"], a["id"]) for a in apostas}
    apostas += [a for a in bookmaker.resolvidas_para_relatorio()
                if a["data"] == hoje.isoformat() and ("Bookmaker", a["id"]) not in ids]
    if apostas:
        g = sum(a["res"] == "✅" for a in apostas)
        r = sum(a["res"] == "❌" for a in apostas)
        pnl = sum(a["pnl"] for a in apostas)
        linhas.append(f"<b>Resolvidas hoje</b> · {g}✅ {r}❌ · {_usd(pnl, True)}")
        for a in sorted(apostas, key=lambda a: -a["pnl"]):
            linhas.append(f'{a["res"]} {e(a["casa"])} · {e(relatorio._curto(a["jogo"]))} · {e(relatorio._curto(a["escolha"], 22))}'
                          f'\n      <code>${a["stake"]:.2f} → {_usd(a["pnl"], True)}</code>')
    else:
        linhas.append("Nenhuma aposta resolvida hoje ainda.")
    return "\n".join(linhas)


def texto_abertas():
    quando, lista = abertas.todas()
    if not lista:
        return "Nenhuma aposta em aberto."
    hoje = date.today().isoformat()
    stake = sum(a["stake"] or 0 for a in lista)
    possivel = sum(a["possivel"] or 0 for a in lista)
    linhas = [f"🟡 <b>Em aberto: {len(lista)} apostas</b>" + (f" · {quando[11:16]}" if quando else ""),
              f"Apostado {_usd(stake)} ({_brl(stake)}) · se tudo ganhar {_usd(possivel)}", ""]
    for casa in ORDEM:
        da_casa = sorted([a for a in lista if a["casa"] == casa], key=lambda a: a.get("data_jogo") or "")
        if not da_casa:
            continue
        linhas.append(f"<b>{e(casa)}</b> · {_usd(sum(a['stake'] or 0 for a in da_casa))}")
        for a in da_casa:
            dia = a.get("data_jogo") or ""
            dia_txt = "HOJE" if dia == hoje else (f"{dia[8:10]}/{dia[5:7]}" if dia else "")
            odd = f" @{a['odd']:.2f}" if a.get("odd") else ""
            linhas.append(f"• {dia_txt} {e(relatorio._curto(a['jogo']))} · {e(relatorio._curto(a['escolha'], 26))}{odd}"
                          f"\n      <code>${a['stake']:.2f} → ${a['possivel'] or 0:.2f}</code>")
        linhas.append("")
    return "\n".join(linhas).strip()
