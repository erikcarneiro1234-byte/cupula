"""25/12 (dono: "o victor fez o painel ... liga ele dentro do nosso track e ativa a automação pra pegar as PROPS DE NBA que
chegarem no painel").

Painel do Victor (Cloudflare Worker): WebSocket /ws, manda {"t":"oi","chave":<link do dono>} e recebe {"t":"estado", ...,
"apostas":[{id, criada(ms), link (bilhete da Bota Ficha), selecoes:[{jogador,lado,linha,mercado,jogo,hora,odd}], odd, stake(u),
resultado, marcas}], "pct": <% de tolerância na odd>, "nova": <id da que acabou de chegar>}.

Só PROPS DE NBA (todas as seleções "(NBA)" com jogador). Aposta na Bota Ficha da conta principal: abre o link do bilhete (a
casa põe as seleções no cupom), lê as seleções, monta de novo pelo casas/botaficha.py, confere odd >= odd mínima do painel
(odd do Victor - pct%), valor = stake x R$100 (máximo da casa / saldo), aposta, planilha no Track (tipster "Victor") e marca
"Peguei" no painel. Modo em victor_modo.txt (real/teste/desligado)."""
import asyncio
import json
import math
import re
import time
from pathlib import Path

import config
import ev_autotracker as EV
import track_link
from casas import botaficha as BF

PASTA = Path(__file__).parent
ARQ_MODO = PASTA / "victor_modo.txt"
ARQ_EST = PASTA / "victor_estado.json"
URL_WS = "wss://painel-bf.victormartinsjackson.workers.dev/ws"
ORIGEM = "https://painel-bf.victormartinsjackson.workers.dev"
CHAVE = "84e25c1131ad5e6396721a80828cc5d601889373638ea511"   # o link do dono (Erik)
UNIDADE = 100.0   # 26/12 (dono: "ele vai deixar unidade de 100 como padrão lá pra ele. Deixa como padrão pra mim também") — vale só pras apostas do Victor
FRESCA = 15 * 60          # aposta com mais de 15 min no painel: não pega
TIPSTER = "Victor"
CONTA = "principal"
_ws = [None]


_TESTE = [False]


def modo():
    if _TESTE[0]:
        return "teste"
    try:
        m = ARQ_MODO.read_text().strip().lower()
        return m if m in ("real", "teste", "desligado") else "real"
    except Exception:
        return "real"


def _est():
    try:
        return json.loads(ARQ_EST.read_text(encoding="utf-8"))
    except Exception:
        return {"vistas": {}}


def _salvar(e):
    corte = time.time() - 7 * 86400
    e["vistas"] = {k: v for k, v in e["vistas"].items() if v > corte}
    ARQ_EST.write_text(json.dumps(e), encoding="utf-8")


def _e_prop_nba(a):
    sels = a.get("selecoes") or []
    return bool(sels) and all("(NBA)" in (s.get("jogo") or "") and (s.get("jogador") or "").strip() for s in sels)


def _f2(v):
    return f"{float(v):.2f}".replace(".", ",")


def _cab(a, u):
    sels = a.get("selecoes") or []
    linhas = [f"🏠 <b>Bota Ficha</b> 🦅 · painel do Victor" + (f" · múltipla de {len(sels)}" if len(sels) > 1 else "")]
    for s in sels:
        linhas += [f"🆚 {s.get('jogo', '').replace(' (NBA)', '')} · {s.get('hora', '')}",
                   f"📌 {s.get('jogador')} — {' '.join(x for x in (s.get('lado'), s.get('linha')) if x)} {s.get('mercado', '')}"]
    linhas += [f"🏷️ {_f2(a['odd'])}", f"🔴 {u:g}u".replace(".", ","), f"💰 R$ {_f2(u * UNIDADE)}", f"🔗 {a.get('link')}"]
    return "\n".join(linhas)


async def _marcar_painel(aid, peguei=True):
    w = _ws[0]
    try:
        if w is not None:
            await w.send(json.dumps({"t": "marcar", "id": aid, "peguei": peguei}))
            return True
    except Exception:
        pass
    return False


async def _do_link(page, n):
    """Confere o cupom que o link do bilhete montou. (ok, texto do cupom|motivo, odd)"""
    import re
    try:   # aviso "Ative os avisos" tapa o bilhete
        await page.get_by_text(re.compile(r"^\s*Agora n[ãa]o\s*$")).first.click(timeout=1500)
    except Exception:
        pass
    its = await BF.itens(page)
    if len(its) != n:
        return False, f"o cupom ficou com {len(its)} seleções, o painel tem {n}", None
    if n > 1:
        try:
            await page.get_by_text(re.compile(r"^\s*M[úu]ltipla\s*$")).first.click(timeout=5000)
            await page.wait_for_timeout(1200)
        except Exception:
            return False, "não consegui trocar o bilhete para Múltipla", None
    await page.wait_for_timeout(1000)
    t = await BF.texto_slip(page)
    its = await BF.itens(page)
    if any(x.get("suspensa") for x in its):
        return False, "seleção suspensa no bilhete", None
    odd = BF._odd_total(t)
    prod = 1.0
    for x in its:
        prod *= float(x.get("odd") or 0)
    if not odd:
        return False, "não li a odd do bilhete", None
    if abs(odd - prod) > 0.03 * prod:
        return False, f"odd do bilhete {odd} não bate com o produto das seleções {prod:.2f}", odd
    return True, t, odd


async def tratar(bot, a, pct):
    u = float(a.get("stake") or 0)
    odd_v = float(a.get("odd") or 0)
    minimo = max(1.01, math.ceil(odd_v * (100 - float(pct or 0)) - 1e-6) / 100)
    cab = _cab(a, u)
    real = modo() == "real"
    brl = round(u * UNIDADE, 2)
    if brl < 1:
        return await bot.avisar(cab + f"\n❌ stake {u:g}u = R$ {_f2(brl)} (abaixo de R$ 1,00, o mínimo da casa) — NÃO apostei", html=True)
    link = a.get("link") or ""
    if "/bilhete/" not in link:
        return await bot.avisar(cab + "\n❌ o painel não trouxe o link do bilhete — NÃO apostei", html=True)
    ok, res, odd, valor, saldo = False, "", None, brl, None
    page = await bot.obter_pagina(CONTA, "botaficha")
    async with bot.travas_conta.setdefault((CONTA, "botaficha"), asyncio.Lock()):
        try:
            await BF.limpar(page)
            await page.goto(link, wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(6000)
            ls = await page.evaluate(f"() => localStorage.getItem('{BF.LS}')")
            itens = (json.loads(ls or "{}") or {}).get("itens") or []
            sels = [(str(i["eventoId"]), str(i["selectionId"])) for i in itens if i.get("eventoId") and i.get("selectionId")]
            if not await BF.logado(page):
                ok, msg = False, "Bota Ficha da principal não está logada"
            elif len(sels) != len(a.get("selecoes") or []):
                ok, msg = False, f"o link do bilhete pôs {len(sels)} seleções e o painel tem {len(a.get('selecoes') or [])}"
            else:   # o link do bilhete já pôs as seleções no cupom (as props ficam em aba fechada: montar() não acha o botão)
                ok, msg, odd = await _do_link(page, len(sels))
            if ok and odd + 1e-9 < minimo:
                ok, msg = False, f"odd no bilhete {odd} abaixo da mínima do painel {_f2(minimo)} — NÃO peguei"
            if ok and (mx := BF.maximo(msg)) and mx + 1e-9 < valor:
                valor = round(mx, 2)
            if ok:
                saldo = await BF.saldo(page)
                if saldo is not None:
                    EV.SALDOS["botaficha"] = (round(saldo, 2), time.time())
                    if saldo + 1e-9 < valor:
                        ok, msg = False, f"💸 saldo R$ {_f2(saldo)}, precisa de R$ {_f2(valor)}"
            if ok and not await BF.por_valor(page, valor):
                ok, msg = False, "não consegui escrever o valor no bilhete — NÃO apostei"
            if ok and not real:
                await BF.limpar(page)
                res = f"🧪 TESTE: bilhete montado e conferido, R$ {_f2(valor)} @ {odd} — NÃO apostei"
            elif ok:
                ok, msg2 = await BF.apostar(page)
                if not ok and "contei como feita" in msg2:
                    ok = True
                    if saldo is not None:   # não confirmou: se o saldo voltar, a casa recusou
                        for _ in range(9):
                            await page.wait_for_timeout(10000)
                            try:
                                await page.reload(wait_until="domcontentloaded", timeout=30000)
                                await page.wait_for_timeout(3000)
                            except Exception:
                                pass
                            s2 = await BF.saldo(page)
                            if s2 is not None and s2 > saldo - valor * 0.5:
                                ok, msg2 = False, f"a Bota Ficha não aceitou (o saldo voltou para R$ {_f2(s2)}) — NÃO entrou"
                                break
                res = (f"✅ R$ {_f2(valor)} @ {odd} · " if ok else "❌ ") + msg2
                if not ok:
                    await BF.limpar(page)
            else:
                await BF.limpar(page)
                res = "❌ " + msg
        except Exception as e:
            ok, res = False, f"❌ erro: {e!r}"[:250]
            try:
                await BF.limpar(page)
            except Exception:
                pass
    if ok and real:
        s0 = (a.get("selecoes") or [{}])[0]
        jogo = s0.get("jogo", "").replace(" (NBA)", "")
        pick = " + ".join(f"{s.get('jogador')} {' '.join(x for x in (s.get('lado'), s.get('linha')) if x)} {s.get('mercado', '')}".strip()
                          for s in a.get("selecoes") or [])
        try:
            nome_ped = await asyncio.to_thread(track_link._marcar, {"u": config.TRACK_USUARIO, "ev_id": f"victor:{a['id']}", "quando": time.time(),
                "nova": {"jogo": jogo, "mercado": "Bota ficha", "aposta": pick, "odd": odd, "valor": f"R$ {valor:.2f}",
                         "casa": "Bota ficha", "tipster": TIPSTER}})
            r = await asyncio.to_thread(track_link._resultado, nome_ped, 90)
            res += f"\n📒 Track: aposta {r['resultado']}" if r and "erro" not in r else "\n⚠️ o Track não confirmou: confira/planilhe"
        except Exception as e:
            res += f"\n⚠️ NÃO consegui planilhar no Track ({e})"
        if await _marcar_painel(a["id"], True):
            res += "\n✔️ marquei \"Peguei\" no painel"
        if saldo is not None:
            res += f"\n🏦 Saldo Bota Ficha: R$ {_f2(saldo - valor)}"
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | VICTOR {modo()} | {a.get('id')} | odd {a.get('odd')} mín {minimo} | {res}\n".replace("\n", " ") + "\n")
    except Exception:
        pass
    await bot.avisar(cab + "\n" + res, html=True)


async def laco(bot):
    import websockets
    await asyncio.sleep(60)
    espera = 2
    primeira = not ARQ_EST.exists()
    fila = asyncio.Queue()
    tp = None

    async def trabalhador():
        while True:
            a, pct = await fila.get()
            try:
                await tratar(bot, a, pct)
            except Exception as e:
                try:
                    await bot.avisar(f"❌ Painel do Victor: erro na aposta {a.get('id')}: {e!r}"[:300])
                except Exception:
                    pass
    asyncio.create_task(trabalhador())

    async def teste_manual():   # victor_teste.json = {"aposta": {...}, "pct": 0}: roda em TESTE (diagnóstico)
        while True:
            await asyncio.sleep(5)
            f = PASTA / "victor_teste.json"
            if f.exists():
                try:
                    q = json.loads(f.read_text(encoding="utf-8"))
                    f.unlink()
                    _TESTE[0] = True
                    try:
                        await tratar(bot, q["aposta"], q.get("pct") or 0)
                    finally:
                        _TESTE[0] = False
                except Exception as e:
                    print("victor teste:", repr(e)[:200])
    asyncio.create_task(teste_manual())
    while True:
        try:
            async with websockets.connect(URL_WS, origin=ORIGEM, ping_interval=20, ping_timeout=40, open_timeout=30) as w:
                _ws[0] = w
                await w.send(json.dumps({"t": "oi", "chave": CHAVE}))

                async def pinga():   # o painel do navegador manda "ping" a cada 20 s (o servidor responde "pong")
                    try:
                        while True:
                            await asyncio.sleep(20)
                            await w.send("ping")
                    except Exception:
                        pass
                tp = asyncio.create_task(pinga())
                espera = 2
                async for msg in w:
                    if msg == "pong":
                        continue
                    try:
                        m = json.loads(msg)
                    except Exception:
                        continue
                    if m.get("t") != "estado":
                        continue
                    e = _est()
                    agora_ms = m.get("agora") or time.time() * 1000
                    for a in m.get("apostas") or []:
                        aid = str(a.get("id"))
                        if aid in e["vistas"]:
                            continue
                        e["vistas"][aid] = time.time()
                        velha = agora_ms - float(a.get("criada") or 0) > FRESCA * 1000
                        if primeira or velha or a.get("resultado") or not _e_prop_nba(a) or modo() == "desligado":
                            continue
                        if (a.get("marcas") or {}).get("Erik") is True:   # o dono já pegou na mão
                            continue
                        await fila.put((a, m.get("pct") or 0))
                    _salvar(e)
                    primeira = False
        except Exception as ex:
            print("victor_ponte:", repr(ex)[:200])
        try:
            tp.cancel()
        except Exception:
            pass
        _ws[0] = None
        await asyncio.sleep(espera)
        espera = min(espera * 2, 60)
