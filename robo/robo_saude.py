"""28/12 (dono: "sim, coloca no lugar da Central"): a cada minuto grava /opt/cupula/robo_saude.json para o painel
"Saúde do robô" do Track: saldos (último lido e desde quando a leitura falha), login da CocoBet/BotaFicha, bloqueio da
Betako e se o navegador dela está de pé. Só leitura: não abre página nem mexe em aposta."""
import asyncio
import json
import sys
import time
from pathlib import Path

ARQ = Path("/opt/cupula/robo_saude.json")


def foto(bot):
    import ev_autotracker as EV
    cp = sys.modules.get("coco_ponte")
    try:
        bk = EV.bk_bloqueio() or None
    except Exception:
        bk = None
    try:
        nav = bool(bot.bk_pc_ok())
    except Exception:
        nav = None
    return {"t": time.time(), "casas": [[k, n] for k, n in bot.CASAS_AUTO],
            "saldos": {k: list(v) for k, v in EV.SALDOS.items()},
            "falha": dict(getattr(bot, "SALDO_FALHA", {})),
            "login": dict(getattr(cp, "_login_ok", {}) or {}) if cp else {},
            "betako": {"bloqueio": bk, "navegador": nav}, "unidade": EV.UNIDADE}


async def laco(bot):
    await asyncio.sleep(20)
    ult = time.time() - 2 * 3600 + 180   # 1ª leitura dos saldos 3 min depois de ligar; depois a cada 2 h (sem mensagem)
    while True:
        if time.time() - ult > 2 * 3600 and not bot._lendo["v"]:
            ult = time.time()
            asyncio.create_task(bot.saldos(silencioso=True))
        try:
            tmp = ARQ.with_suffix(".tmp")
            tmp.write_text(json.dumps(foto(bot), ensure_ascii=False, default=str), encoding="utf-8")
            tmp.replace(ARQ)
        except Exception as e:
            print("saúde:", repr(e)[:150])
        await asyncio.sleep(60)
