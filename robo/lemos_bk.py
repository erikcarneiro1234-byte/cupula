"""28/12 (dono: "começar a pegar as bets do canal do Lemos ... sempre que ele mandar FUTAMINA ou GIRO CERTO, você pode pegar
a aposta na Betako, pois elas são clones" / "Você precisa ver a aposta que ele manda e procurar a mesma dentro da betako!").

Lê as tips do Lemos que a Cúpula registrou (cupula_tips.json, só leitura). Para cada tip NOVA da Futamina/Giro Certo:
  1. acha o jogo na Betako pelos times (lista do AutoTracker + páginas das ligas na Betako);
  2. abre a página do jogo (traz todos os mercados com o id de cada seleção — os mesmos ids nas três casas) e acha o MESMO
     mercado e a MESMA seleção da tip ("Recepções do jogador: Jameson Williams Menos de 4.5");
  3. manda pelo caminho do Chasing -> outras casas (chasing_ponte.tratar_outra): odd >= a da tip (e >= 1,60), stake = u da tip
     x unidade (props R$50, resto R$100), teto do jogo, Track com tipster "Lemos", aviso no AUTOMAÇÃO.
Não achou com certeza = avisa e NÃO aposta."""
import asyncio
import html as H
import json
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ev_autotracker as EV

PASTA = Path(__file__).resolve().parent
TIPS = Path("/opt/cupula/cupula_tips.json")
ESTADO = PASTA / "lemos_estado.json"
CASAS_TIP = {"futamina", "girocerto", "giro certo", "betako"}
FRESCA = 20 * 60
LIGAS = ["/esportes?liga=nba", "/esportes?liga=nfl", "/esportes?aba=proximos", "/esportes?liga=american-football-united-states-ncaa",
         "/esportes?liga=england-premier-league", "/esportes"]
RX_JOGO = re.compile(r'Todos os mercados de ([^"]+?) x ([^"]+?)" href="/esportes\?jogo=([0-9a-f-]{36})')
RX_MERC = re.compile(r'"market":\{"id":"[0-9a-f-]+","kind":"[^"]*","name":"([^"]+)","outcomes":\[(.*?)\]\}')
RX_OUT = re.compile(r'\{"id":"([0-9a-f-]{36})","key":[^,]*,"label":"[^"]*","pick":"([^"]+)","odds":([\d.]+)')


def _sem(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()
    s = re.sub(r"\((incluindo|com) prorroga\w*\)", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.+ ]", " ", s)).strip()


def _estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return None


def _gravar(e):
    ESTADO.write_text(json.dumps(e), encoding="utf-8")


def _tips():
    try:
        return json.loads(TIPS.read_text(encoding="utf-8")).get("tips") or {}
    except Exception:
        return {}


def mercado_da_tip(t):
    """(mercado, seleção) escritos na tip ("Recepções do jogador", "Jameson Williams Menos de 4.5"); None se não tiver."""
    tx = " ".join(str(t.get("texto") or "").split())
    tx = re.sub(r"^.*?Aberto até às \d{1,2}:\d{2}", "", tx)
    tx = re.sub(r"👤\s*|\bINDIVIDUAL\b", " ", tx)
    m = re.search(r"([A-Za-zÀ-ú0-9][^:🎯🔗]{2,150}?):\s*([^🎯🔗|]{2,120}?)\s*🎯", tx)
    if not m:
        return None
    merc, sel = m.group(1).strip(), m.group(2).strip()
    for tm in t.get("times") or []:   # sobrou o nome do jogo antes do mercado
        k = merc.lower().rfind(str(tm).lower())
        if k >= 0:
            merc = merc[k + len(tm):].strip(" ·-")
    return merc, sel


def _sel_pelos_campos(t):
    if t.get("tipo") != "jogador" or not t.get("jogador") or t.get("linha") is None:
        return None
    return f"{t['jogador']} {'Mais' if t.get('lado') == 'over' else 'Menos'} de {float(t['linha']):g}"


async def _html(page, u):
    return await page.evaluate("async u => { const r = await fetch(u); return r.ok ? await r.text() : ''; }", u)


async def achar_jogo(page, times):
    """id do jogo na Betako pelos dois times."""
    nome = " x ".join(times)
    try:   # 1º: a lista do AutoTracker (ids iguais nas três casas)
        for i in json.loads((PASTA / "ev_ultima_lista.json").read_text(encoding="utf-8"))["itens"]:
            if i.get("casa") in ("betako", "futamina", "girocerto") and EV.mesmo_jogo(i.get("jogo"), nome):
                m = re.search(r"jogo=([0-9a-f-]{36})", str(i.get("url") or ""))
                if m:
                    return m.group(1), i.get("jogo")
    except Exception:
        pass
    for u in LIGAS:
        s = H.unescape((await _html(page, u)).replace('\\"', '"'))
        for a, b, jid in set(RX_JOGO.findall(s)):
            if EV.mesmo_jogo(f"{a} x {b}", nome):
                return jid, f"{a} x {b}"
    return None, None


async def achar_selecao(page, jid, merc, sel):
    """(mercado, seleção, id, odd) na página do jogo; None se não achar UMA com certeza."""
    s = (await _html(page, f"/esportes?jogo={jid}")).replace('\\"', '"')
    ach, so_sel = [], []
    for nome, outs in RX_MERC.findall(s):
        for oid, pick, odd in RX_OUT.findall(outs):
            if _sem(pick) == _sem(sel):
                so_sel.append((nome, pick, oid, float(odd)))
                if merc and (_sem(nome) == _sem(merc) or _sem(nome).startswith(_sem(merc))):
                    ach.append((nome, pick, oid, float(odd)))
    if len(ach) == 1:
        return ach[0]
    if not merc and len(so_sel) == 1:
        return so_sel[0]
    return None


async def tratar(bot, k, t):
    import chasing_ponte as CP
    # 29/12 (dono: "essas bets do lemos podem ser pegas na propria Futamina"): Futamina (Chrome robo-futnav) primeiro;
    # a Betako (clone, mesmos ids) só se o Chrome da Futamina estiver fora do ar. A busca do jogo/seleção continua na Betako:
    # a Futamina devolve 403 (proteção) para a leitura rápida da página, e os ids são os mesmos nas duas
    ft = bot.ft_ok()
    casa, base, conta = ("futamina", "https://futamina.com", bot.CONTA_FT) if ft else ("betako", "https://betako.space", bot.CONTA_BK)
    nome_casa = "Futamina" if ft else "Betako"
    cab = f"👑 Tip do Lemos ({t.get('casa')}) → {nome_casa}"
    jogo_txt = " x ".join(t.get("times") or [])
    ms = mercado_da_tip(t)
    merc, sel = ms if ms else (None, _sel_pelos_campos(t))
    if not sel or not t.get("times"):
        return await bot.avisar(f"{cab}\n🆚 {jogo_txt or '?'}\n❌ não li o mercado/jogo da tip — NÃO peguei")
    async with bot.travas_conta.setdefault((EV.CONTA, "betako"), asyncio.Lock()):
        page = await bot.obter_pagina(bot.CONTA_BK, "betako_lemos")
        await page.goto("https://betako.space/esportes", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(2500)
        jid, jogo = await achar_jogo(page, t["times"])
        achou = jid and await achar_selecao(page, jid, merc, sel)
    if not jid:
        return await bot.avisar(f"{cab}\n🆚 {jogo_txt}\n📌 {merc or ''}: {sel}\n❌ não achei esse jogo na Betako/Futamina — NÃO peguei")
    if not achou:
        return await bot.avisar(f"{cab}\n🆚 {jogo}\n📌 {merc or ''}: {sel}\n❌ não achei esse mercado/linha na Betako/Futamina — NÃO peguei")
    nome, pick, oid, odd = achou
    ini = (t.get("vinculo") or {}).get("inicio") or t.get("inicio")
    prop = t.get("tipo") == "jogador"
    item = {"id": f"lemos:{t.get('msg_id')}", "casa": casa, "jogo": jogo,
            "url": f"{base}/esportes?jogo={jid}&boletim={oid}", "url_jogo": f"{base}/esportes?jogo={jid}",
            "aposta_top": (f"{t.get('jogador')} — {nome}" if prop and t.get("jogador") else nome), "aposta_sel": pick,
            "mercado": f"{nome}: {pick}", "odd": odd, "inicio": ini, "esporte": t.get("esporte"),
            "familia": "props" if prop else None, "liga": None}
    odd_tip = float(t.get("odd") or 0) or odd
    p = {"casa": "outra", "chave": f"Lemos:{t.get('msg_id')}", "tip": t, "item": item,
         "u": float(t.get("unidades") or 0), "odd_min": odd_tip}
    if not p["u"]:
        return await bot.avisar(f"{cab}\n🆚 {jogo}\n📌 {nome}: {pick}\n❌ não li as unidades da tip — NÃO peguei")
    await CP.tratar_outra(bot, p)


async def laco(bot):
    await asyncio.sleep(40)
    while True:
        try:
            e = _estado()
            ts = {k: t for k, t in _tips().items() if k.startswith("Lemos:")}
            if e is None:   # 1ª vez: as que já existem não são novas
                _gravar({"vistas": list(ts)})
            else:
                vistas = set(e.get("vistas") or [])
                agora = datetime.now(timezone.utc)
                for k, t in ts.items():
                    if k in vistas:
                        continue
                    try:
                        rec = datetime.fromisoformat(str(t.get("recebida")).replace("Z", "+00:00"))
                    except Exception:
                        rec = agora
                    if (agora - rec).total_seconds() > FRESCA or str(t.get("casa") or "").lower() not in CASAS_TIP:
                        vistas.add(k)
                        continue
                    if not bot.bk_pc_ok() or EV.bk_pausada():
                        continue   # Betako fora do ar agora (a busca é nela): tenta na próxima volta (até a tip ficar velha)
                    vistas.add(k)
                    _gravar({"vistas": sorted(vistas)[-3000:]})
                    try:
                        await tratar(bot, k, t)
                    except Exception as ex:
                        await bot.avisar(f"👑 Tip do Lemos → Futamina\n❌ erro: {ex!r}"[:300])
                _gravar({"vistas": sorted(vistas)[-3000:]})
        except Exception as ex:
            print("lemos_bk:", repr(ex))
        await asyncio.sleep(20)
