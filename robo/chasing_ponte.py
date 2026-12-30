"""24/12 (dono: "eu tenho um bot ali no Chasing ... que avisa quando alguma odd está maior na IVBet ... começa a puxar os
chasing de lá também e pegar para mim"). O bot da Cúpula (/opt/cupula/ivibet.py) responde a tip do Chimpa Chasing com
"📈 Odd maior na Ivibet" e deixa um pedido em /opt/cupula/fila_chasing/. Aqui o robô pega na Ivibet pela conta principal:
- odd conferida no bilhete: >= odd da tip (sem calculadora) ou >= fair da calculadora do Lucxs;
- stake = a do aviso (tip ou calculadora na odd da Ivibet), em u de R$50; teto por jogo do EV+ vale;
- só antes do jogo; aposta vai para o Track (tipster "Chimpa Chasing").
Modo em chasing_modo.txt (real/teste): /chasing real | /chasing teste no AUTOMAÇÃO."""
import asyncio
import json
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import ev_autotracker as EV
from casas import ivibet as IV

PASTA = Path(__file__).resolve().parent
FILA = Path("/opt/cupula/fila_chasing")
ARQ_MODO = PASTA / "chasing_modo.txt"
FEITOS = PASTA / "chasing_feitos.json"
ESP_URL = {"basketball": "basketball", "soccer": "football", "hockey": "ice-hockey", "volleyball": "volleyball",
           "football": "american-football", "tennis": "tennis", "handball": "handball"}


def modo():
    try:
        return ARQ_MODO.read_text().strip() or "teste"
    except Exception:
        return "teste"


def trocar_modo(m):
    ARQ_MODO.write_text("real" if m == "real" else "teste")


def _sem(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def _parecido(a, b):
    fa = {w for w in re.findall(r"[a-z0-9]{3,}", _sem(a))}
    fb = {w for w in re.findall(r"[a-z0-9]{3,}", _sem(b))}
    return len(fa & fb) / max(1, min(len(fa), len(fb)))


def item(p):
    """pedido da fila -> item no formato do AutoTracker (o que casas/ivibet.montar entende) ou (None, motivo)."""
    t, a = p["tip"], p["achado"]
    jogo = a.get("jogo") or " x ".join(t.get("times") or [])
    times = [x.strip() for x in jogo.split(" x ")]
    if len(times) != 2:
        return None, f"jogo da Ivibet não lido ({jogo})"

    def lado_time(nome):
        a0, a1 = _parecido(nome, times[0]), _parecido(nome, times[1])
        if a0 == a1:   # nome da tip x nome da Ivibet: tenta pela posição na tip
            tt = t.get("times") or []
            if len(tt) == 2 and nome in tt:
                return "home" if tt.index(nome) == 0 else "away"
            return None
        return "home" if a0 > a1 else "away"

    tipo, per = t.get("tipo"), t.get("periodo") or "ft"
    suf = "_1h" if per == "1t" else "" if per == "ft" else None
    if suf is None:
        return None, f"período {per} ainda não ligado"
    sel = ""
    if tipo == "vencedor":
        lado = lado_time(t.get("time") or "")
        chave = ["ml3" if t.get("esporte") == "soccer" else "ml2"]
        sel = t.get("time") or ""
    elif tipo == "dnb" and t.get("esporte") == "soccer":   # 29/12 (Peixe Sheffield Wed.): sem empate = handicap 0
        lado = lado_time(t.get("time") or "")
        chave = ["ah", 0.0]
        sel = f"{t.get('time')} +0"
    elif tipo == "handicap" and t.get("handicap") is not None:
        lado = lado_time(t.get("time") or "")
        chave = ["ah", float(t["handicap"])]
        sel = f"{t.get('time')} {float(t['handicap']):+g}"
    elif tipo == "total" and t.get("linha") is not None:
        lado, chave = t.get("lado"), ["total", float(t["linha"])]
        sel = f"{'Mais' if lado == 'over' else 'Menos'} de {t['linha']}"
    elif tipo == "time_total" and t.get("linha") is not None:
        ld = lado_time(t.get("time") or "")
        if not ld:
            return None, "time do total não lido"
        lado, chave = t.get("lado"), ["tt_home" if ld == "home" else "tt_away", float(t["linha"])]
        sel = f"{'Mais' if lado == 'over' else 'Menos'} de {t['linha']}"
    elif tipo == "jogador" and t.get("jogador") and t.get("linha") is not None and t.get("lado") in ("over", "under"):
        # 28/12 (dono: "inclui o Cobaias"): props de jogador -> aba "Adereços do jogador" da Ivibet (basquete e hóquei)
        k = {"SV": "defesas", "SOG": "chutes_gol", "PTS": "pontos", "REB": "rebotes", "AST": "assistencias", "3PM": "cestas_3",
             "3PT": "cestas_3", "BLK": "tocos", "STL": "roubos"}.get(str(t.get("stat")))
        if not k or (t.get("esporte") == "hockey" and k not in ("defesas", "chutes_gol", "pontos")):
            return None, f"prop ({t.get('stat')}) que a ponte do Chasing ainda não leva para a Ivibet"
        lado, chave = t["lado"], ["prop", k, float(t["linha"])]
        sel = f"{'Mais' if lado == 'over' else 'Menos'} de {t['linha']}"
        ini = a.get("inicio") or t.get("inicio")
        return {"id": f"chasing:{p['chave']}", "casa": "ivibet", "url": a["link"], "jogo": jogo, "chave": chave, "lado": lado,
                "aposta_top": f"{t['jogador']} — {t.get('stat')}", "aposta_sel": sel, "mercado": f"{t['jogador']} — {a.get('mercado') or t.get('stat')}: {sel}",
                "odd": a.get("odd"), "justa": float(p.get("odd_min") or t.get("odd")), "esporte": t.get("esporte"), "familia": "props",
                "inicio": ini, "ev": (float(a.get("odd") or 0) / float(p.get("odd_min") or t.get("odd") or 1)) - 1, "liga": None}, None
    elif tipo == "ambas":
        lado, chave = ("yes" if t.get("sim", True) else "no"), ["btts"]
        sel = "Sim" if lado == "yes" else "Não"
    else:
        return None, f"mercado ({tipo}) que a ponte do Chasing ainda não leva para a Ivibet"
    if not lado:
        return None, "não li o lado/time da aposta"
    chave[0] += suf
    ini = a.get("inicio") or t.get("inicio")
    return {"id": f"chasing:{p['chave']}", "casa": "ivibet", "url": a["link"], "jogo": jogo, "chave": chave, "lado": lado,
            "aposta_top": a.get("mercado") or tipo, "aposta_sel": sel, "mercado": f"{a.get('mercado') or tipo}: {sel}",
            "odd": a.get("odd"), "justa": float(p.get("odd_min") or t.get("odd")), "esporte": t.get("esporte"),
            "inicio": ini, "ev": (float(a.get("odd") or 0) / float(p.get("odd_min") or t.get("odd") or 1)) - 1,
            "liga": None}, None


def _feitos():
    try:
        return json.loads(FEITOS.read_text())
    except Exception:
        return {}


# 24/12 (dono: "liga todas as casas que temos automatizadas"): casa do feed -> função de aposta do EV+ (a Ivibet tem o
# caminho próprio, ivibet.py; LuckVolt e Kalshi ainda respeitam /luck e /kalshi)
CASAS_FN = {"betou": "apostar_betou", "betako": "apostar_betako", "futamina": "apostar_betako", "botaficha": "apostar_botaficha",
            "luckvolt": "apostar_luckvolt", "kalshi": "apostar_kalshi"}


async def tratar_outra(bot, p):
    """24/12 (dono: "nas apostas do Chimpa Chasing em que tem alternativas ... pode pegar em alguma das casas em que estamos
    automatizados ... poderia pegar a bet na Betou"): item do feed do AutoTracker (autotracker._robo_outras) -> Betou."""
    a, t = p["item"], p["tip"]
    justa = float(p.get("odd_min") or t.get("odd"))
    i = dict(a, justa=justa, ev=float(a["odd"]) / justa - 1)
    i.setdefault("id", f"chasing:{p['chave']}")   # o id do AutoTracker fica (a Bota Ficha lê o mercado dele; e o EV+ não repete)
    casa = a["casa"]
    cab = f"🐒 Aposta vinda do {p['chave'].split(':')[0]} → {EV.CASAS.get(casa, casa)}"   # 24/12 (dono: "avise que veio do chimpa chasing")
    try:
        ini = datetime.fromisoformat(str(i["inicio"]).replace("Z", "+00:00"))
        ini = ini if ini.tzinfo else ini.replace(tzinfo=timezone.utc)
        if ini <= datetime.now(timezone.utc):
            return await bot.avisar(EV.texto(i, cab + " (não peguei)", "❌ o jogo já começou"), html=True)
    except Exception:
        pass
    u = float(p.get("u") or 0)
    if u <= 0:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", "❌ stake 0 (abaixo da fair)"), html=True)
    # 26/12 (dono: "como você pegou essa odd 1.57? nosso mínimo é 1.60"): link da calculadora cortado deu fair 1,00 e 25u
    if float(i.get("justa") or 0) < 1.05 or float(i.get("justa") or 0) < float(i.get("odd") or 0) * 0.75:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ não li a fair direito ({i.get('justa')})"), html=True)
    if float(i.get("odd") or 0) < EV.ODD_MIN - 1e-9:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ odd @{i.get('odd')} abaixo do mínimo {EV.ODD_MIN:.2f}"), html=True)
    teto = EV.teto_estoura(i)
    if teto:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ {teto}"), html=True)
    if (cap := EV._CAP_U.get()) is not None and cap < u:
        u = cap
    real = modo() == "real" and EV.modo() == "real"
    i["u_fixo"] = u   # 28/12: o aviso mostra a stake que vai (a da tip), não o ¼ Kelly
    fn = CASAS_FN.get(casa)
    if not fn:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ {casa} ainda não ligada no Chasing"), html=True)
    async with bot.travas_conta.setdefault((EV.CONTA, casa), asyncio.Lock()):
        tok = EV._OVR.set({"u": u, "min": justa, "modo": "real" if real else "teste"})
        try:
            r = await getattr(EV, fn)(bot, i)
        except Exception as e:
            r = (False, f"erro: {e!r}"[:200])
        finally:
            EV._OVR.reset(tok)
    ok, msg = r[0], r[1]
    stake, odd = (r[2], r[3]) if len(r) > 3 else (0, None)
    extra = ("✅ " if ok else "❌ ") + msg
    if ok and real:
        i["odd"] = odd or i["odd"]
        EV.marcar_feita(i, casa, stake)
        try:
            extra += f"\n📒 Track: aposta {await EV.planilhar(i, stake, odd, tipster=p.get('tipster') or p['chave'].split(':')[0])}"
        except Exception as e:
            extra += f"\n⚠️ NÃO consegui planilhar no Track ({e}). Planilhe na mão."
        bot.rodada["aposta"] = True
        try:
            extra += "\n" + await EV.linha_saldos(bot, casa)
        except Exception:
            pass
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | CHASING {modo()} {casa} | {i['jogo']} | {i.get('mercado')} | odd {i['odd']} mín {justa} | {extra}\n".replace("\n", " ") + "\n")
    except Exception:
        pass
    await bot.avisar(EV.texto(dict(i, odd=odd or i["odd"]), cab + (" 🧪 TESTE" if ok and not real else "" if ok else " (não peguei)"), extra), html=True)


async def tratar(bot, p):
    if p.get("casa") == "outra":
        return await tratar_outra(bot, p)
    if p.get("casa") == "bet25":   # 24/12: tip do Chasing já na Bet25 Margem Zero
        import bet25_ponte
        return await bet25_ponte.tratar(bot, p)
    i, mot = item(p)
    t = p["tip"]
    cab = f"🐒 Aposta vinda do {p.get('tipster') or p['chave'].split(':')[0]} → Ivibet" + (" (Stake)" if p.get("brl") else "")
    if not i:
        return await bot.avisar(f"{cab}\n🆚 {' x '.join(t.get('times') or [])}\n❌ {mot} — NÃO peguei", html=True)
    try:
        ini = datetime.fromisoformat(str(i["inicio"]).replace("Z", "+00:00"))
        ini = ini if ini.tzinfo else ini.replace(tzinfo=timezone.utc)
        if ini <= datetime.now(timezone.utc):
            return await bot.avisar(EV.texto(i, cab + " (não peguei)", "❌ o jogo já começou"), html=True)
    except Exception:
        pass
    u = float(p.get("u") or 0)
    if p.get("brl"):   # 28/12: Peixe/Caçador (Stake -> Ivibet) mandam o valor em R$ do post
        u = round(float(p["brl"]) / EV.unidade(i), 2)
    if u <= 0:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", "❌ stake 0 (abaixo da fair)"), html=True)
    try:   # 28/12 (trava de duplicada): mesma linha já pega por outro caminho = só completa; outra linha do mesmo lado = não
        import dupla
        v_d, m_d = dupla.ajustar(i.get("jogo"), i.get("aposta_sel"), i.get("aposta_top"), round(u * EV.unidade(i), 2))
    except Exception:
        v_d, m_d = None, None
    if m_d and v_d <= 0:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", m_d), html=True)
    if m_d:
        u = round(v_d / EV.unidade(i), 2)
    # 26/12 (dono: "como você pegou essa odd 1.57? nosso mínimo é 1.60"): link da calculadora cortado deu fair 1,00 e 25u
    if float(i.get("justa") or 0) < 1.05 or float(i.get("justa") or 0) < float(i.get("odd") or 0) * 0.75:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ não li a fair direito ({i.get('justa')})"), html=True)
    if float(i.get("odd") or 0) < EV.ODD_MIN - 1e-9:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ odd @{i.get('odd')} abaixo do mínimo {EV.ODD_MIN:.2f}"), html=True)
    teto = EV.teto_estoura(i)
    if teto:
        return await bot.avisar(EV.texto(i, cab + " (não peguei)", f"❌ {teto}"), html=True)
    if (cap := EV._CAP_U.get()) is not None and cap < u:
        u = cap   # completa o teto do jogo
    real = modo() == "real" and EV.modo() == "real"
    i["u_fixo"] = u   # 28/12: o aviso mostra a stake da tip
    async with bot.travas_conta.setdefault((EV.CONTA, "ivibet"), asyncio.Lock()):
        page = await bot.obter_pagina(EV.CONTA, "ivibet")
        try:
            ok, msg, stake, odd = await IV.montar(page, i, lambda o: round(u * EV.unidade(i), 2), max(EV.ODD_MIN, i["justa"], float(p.get("odd_min_bilhete") or 0)))   # 28/12: tip antiga = só na mesma odd do aviso
            if ok and not real:
                await IV.limpar(page)
                msg = f"🧪 TESTE: bilhete montado e conferido, R$ {EV._fmt(stake)} @ {odd} — NÃO apostei"
            elif ok:
                linha = IV._linha_bilhete(await page.evaluate(IV.BILHETE))
                ja = await IV.ja_apostei(page, linha) if linha else None
                if not linha:
                    await IV.limpar(page)
                    ok, msg = False, "não li a seleção no bilhete da Ivibet — NÃO apostei"
                elif ja:
                    await IV.limpar(page)
                    ok, msg = False, f"já tenho essa aposta hoje na Ivibet ({ja}) — NÃO repeti"
                else:
                    ok2, m2 = await IV.apostar(page, linha)
                    ok = ok2 or "contei como feita" in m2
                    msg = f"R$ {EV._fmt(stake)} @ {odd} · {m2}" if ok else m2
        except Exception as e:
            ok, msg, stake, odd = False, f"erro: {e!r}"[:200], 0, None
    extra = ("✅ " if ok else "❌ ") + msg
    if ok and real:
        i["odd"] = odd or i["odd"]
        EV.marcar_feita(i, "ivibet", stake)
        try:
            extra += f"\n📒 Track: aposta {await EV.planilhar(i, stake, odd, tipster=p.get('tipster') or p['chave'].split(':')[0])}"
        except Exception as e:
            extra += f"\n⚠️ NÃO consegui planilhar no Track ({e}). Planilhe na mão."
        bot.rodada["aposta"] = True
        try:
            extra += "\n" + await EV.linha_saldos(bot, "ivibet")
        except Exception:
            pass
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | CHASING {modo()} | {i['jogo']} | {i['mercado']} | odd {i['odd']} mín {i['justa']} | {extra}\n".replace("\n", " ") + "\n")
    except Exception:
        pass
    await bot.avisar(EV.texto(dict(i, odd=odd or i["odd"]), cab + (" 🧪 TESTE" if ok and not real else "" if ok else " (não peguei)"), extra), html=True)


async def laco(bot):
    await asyncio.sleep(40)
    while True:
        try:
            if bot.ligado and FILA.exists():
                feitos = _feitos()
                for f in sorted(FILA.glob("*.json")):
                    try:
                        p = json.loads(f.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    f.rename(f.with_suffix(".lido"))
                    if p["chave"] in feitos:
                        continue
                    feitos[p["chave"]] = time.time()
                    FEITOS.write_text(json.dumps({k: v for k, v in feitos.items() if time.time() - v < 5 * 86400}))
                    try:
                        await tratar(bot, p)
                    except Exception as e:
                        await bot.avisar(f"❌ Chasing → Ivibet: erro na tip {p.get('chave')}: {e!r}"[:300])
        except Exception as e:
            print("chasing_ponte:", repr(e))
        await asyncio.sleep(2)   # 24/12 (dono: "pode reduzir esses 12 segundos"): era 10 s
