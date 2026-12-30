"""24/12 (dono: "coloquei saldo na bet25 ... começar a pegar as apostas de lá automático"): tips do Chimpa Chasing na
Bet25 Margem Zero. A Bet25 barra o navegador do robô no Cloudflare (servidor E PC, "Travado em loop") e não contornamos:
fica AVISO "pegue na mão"; a reação do dono no aviso (qualquer emoji menos 👎) planilha no Track (ev_mao.json)."""
import html
import json
import time

import ev_autotracker as EV


async def tratar(bot, p):
    t = p["tip"]
    u = float(p.get("u") or 0)
    stake = round(u * EV.unidade(texto=str(t.get("mercado") or t.get("tipo") or "") + " " + str(t.get("texto") or "")[:300]), 2)
    jogo = " x ".join(t.get("times") or [])
    try:   # 24/12 (dono): a Bet25 é em dólar -> quanto apostar em US$
        dol = float(await __import__("asyncio").to_thread(EV._dolar) or 0)
    except Exception:
        dol = 0
    usd = round(stake / dol, 2) if dol and stake else None
    import re
    tx = t.get("texto") or ""
    mm = re.search(r"👌\s*(.+?)\s*📌", tx)
    merc = mm.group(1) if mm else str(t.get("mercado") or t.get("tipo") or "")
    top, _, sel = merc.partition(": ")
    m = await bot.avisar("\n".join([
        "🏠 <b>Bet25 Margem Zero</b> · 👀 Chasing (pegue na mão)",
        f"🆚 {html.escape(jogo)}",
        f"📌 {html.escape(merc)}",
        f"🏷️ @{p.get('odd_tip')} · fair {p.get('fair')}",
        f"🔴 {u:g}u".replace(".", ",") + f" · R$ {stake:.2f}".replace(".", ","),
        (f"💵 <b>Aposte US$ {usd:.2f}</b>".replace(".", ",") + f" (dólar a R$ {dol:.2f})".replace(".", ",")) if usd else "💵 US$ ? (não li o dólar)",
        "ℹ️ A Bet25 barra o navegador do robô (Cloudflare), então essa é na mão.",
        "👉 Reaja com qualquer emoji (menos 👎) quando pegar: eu planilho no Track.",
        f"🔗 {html.escape(p['link'])}"]), html=True, precisa_id=True)
    if m is not None and stake > 0:
        d = EV._mao_ler()
        d[str(m.id)] = {"peer": "aut", "tipster": p["chave"].split(":")[0], "stake": stake, "t": time.time(),
                        "valor_txt": f"US$ {usd:.2f}" if usd else None,
                        "i": {"id": "bet25|" + p["chave"], "casa": "bet25", "jogo": jogo, "aposta_top": top or merc,
                              "aposta_sel": sel or merc, "odd": p.get("odd_tip"), "justa": p.get("fair"),
                              "inicio": (str(t.get("inicio")) + "-03:00") if t.get("inicio") and "+" not in str(t.get("inicio")) else t.get("inicio")}}
        EV.ARQ_MAO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    if m is not None:
        await EV.fixar(bot, m)
