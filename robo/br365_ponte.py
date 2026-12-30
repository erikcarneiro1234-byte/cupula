"""28/12 (dono: "pode ligar de todas e deixa no jeito pro painel também" / "começa pela br365"): tip de MERCADO NORMAL
do Peixe (Águas, Girino, Caçador) na BR365 -> aposta na conta BR365 principal do dono (navegador "principal", a mesma
das superodds). O link do Peixe não traz a seleção: casas/br365.py acha o jogo e a odd pelo texto da tip.
Mesmas regras da 1win/CocoBet (onewin_ponte.py): valor do grupo (1u = R$50; APORTE/SOBRECARGA = só a diferença),
odd do bilhete >= justa (sem justa: odd da tip - 2%) e >= 1,60; nunca a mesma tip duas vezes; post de até 30 min.
Conta em R$. Modo em br365_modo.txt (/br365 real · /br365 teste), começa TESTE."""
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import config
import coco_ponte as CP
import ev_autotracker as EV
import onewin_ponte as OW
import track_link
import re
from casas import br365 as B

PASTA = Path(__file__).parent
ARQ_EST = PASTA / "br365_estado.json"
ARQ_MODO = PASTA / "br365_modo.txt"
CONTA = "principal"
CASA = "br365"
UNIDADE = 50.0


def _un(t):   # 26/12 (dono): R$100 por unidade, props R$50
    import ev_autotracker as _E
    return _E.unidade(texto=t.get("pick"))
ODD_MIN = 1.60
TRATAR_MAX_S = 5 * 60
CASA_RE = r"br\s*365(?:\.\w+)?"


def modo():
    try:
        m = ARQ_MODO.read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo(m):
    ARQ_MODO.write_text(m, encoding="utf-8")


def _link(u):
    """link do Peixe da BR365 -> chave (o id do Peixe); a seleção sai do texto da tip."""
    m = re.search(r"br365\.\w+/\S*?[?&]peixe=([\w.\-]+)", u or "")
    return ("b" + m.group(1)) if m else None


def ler(texto):
    # 30/12 (09:57: 4 superodds do Águas recusadas com a odd do mercado comum): post de SUPERODD (🚦 Limite da aposta) não é
    # mercado normal -> fica para o caminho das superodds (o link aponta a seleção turbinada, que o texto não acha)
    if re.search(r"🚦|Limite da aposta", texto or ""):
        return None
    t = OW.ler(texto, CASA_RE, _link)
    if t and not t.get("esperar") and " / " in (t.get("pick") or ""):
        return None   # múltipla: ainda não
    return t


def _estado():
    try:
        return json.loads(ARQ_EST.read_text(encoding="utf-8"))
    except Exception:
        return None


def _salvar(e):
    ARQ_EST.write_text(json.dumps(e), encoding="utf-8")


_atual = {"k": None}


def _log(canal, t, res):
    try:   # 26/12 (dono: "tinha mais alts, poderia ter pego em alguma das outras"): a CocoBet/BotaFicha só vai na ALT
        #   se a casa principal NÃO apostou -> resultado desta casa por post em principal_feito.json
        if _atual["k"]:
            CP.marcar_principal(_atual["k"], "BR365", str(res).lstrip().startswith("✅") and modo() == "real", str(res)[:120])
    except Exception as e:
        print("principal_feito:", repr(e))
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | BR365 {modo()} | {CP.CANAIS.get(canal)} | {t.get('jogo')} | {t.get('pick')} | "
                    f"odd {t.get('odd')} justa {t.get('justa')} | {res}\n".replace("\n📒", " 📒").replace("\n🏦", " 🏦").replace("\n👍", " 👍"))
    except Exception:
        pass


async def tratar(bot, chave, canal, post, t):
    try:
        return await asyncio.wait_for(_tratar(bot, chave, canal, post, t), TRATAR_MAX_S)
    except asyncio.TimeoutError:
        res = f"❌ travou no bilhete por {TRATAR_MAX_S // 60} min e parei. CONFIRA NA CASA (pode ter entrado)"
        _log(canal, t, res)
        await bot.avisar(f"🏠 <b>BR365</b> · {CP.CANAIS.get(canal)}\n🆚 {t.get('jogo')}\n📌 {t.get('pick')}\n{res}\n"
                         f"🔗 {CP._link_post(canal, post['id'])}", html=True)


async def _tratar(bot, chave, canal, post, t):
    real = modo() == "real"
    nome = CP.CANAIS[canal]
    nota_aporte = ""
    if t.get("aporte"):
        pega, por = OW._original_pega(post)
        total = CP._total_aporte(post.get("texto"))
        if pega is False and total and total > (t["u"] or 0):
            t = dict(t, u=total, aporte=False)
            nota_aporte = f"\nℹ️ Era APORTE, mas {por}: fui no valor cheio ({total:g}u)".replace(".", ",")
        else:
            nota_aporte = f"\nℹ️ APORTE: {por}, só a diferença"
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
    cab = "\n".join([f"🏠 <b>BR365</b> · tip do {nome}" + ("" if real else " · 🧪 TESTE"),
                     f"🆚 {t['jogo']}", f"📌 {t['pick']}", f"🏷️ {f2(t['odd'])} · justa {f2(t['justa'])}",
                     (f"🔴 {t['u']:g}u".replace(".", ",") if t['u'] else "🔴 ?u") + (" (APORTE: só a diferença)" if t["aporte"] else ""),
                     (f"💰 R$ {t['u'] * _un(t):.2f}".replace(".", ",") if t['u'] else "💰 ?")]
                    + [f"📆 {m_d.group(1).strip()}" for m_d in [re.search(r"📆\s*([^\n]+)", post.get("texto") or "")] if m_d]
                    + [f"🔗 {CP._link_post(canal, post['id'])}"]) + nota_aporte
    if not t["u"] or t["u"] <= 0:
        return await bot.avisar(cab + "\n❌ não li o valor da tip — NÃO apostei", html=True)
    minimo = t["justa"] or (t["odd"] * 0.98 if t["odd"] else None)
    if not minimo:
        return await bot.avisar(cab + "\n❌ não li a odd da tip — NÃO apostei", html=True)
    brl = round(t["u"] * _un(t), 2)
    txt_valor = f"R$ {brl:.2f}".replace(".", ",")
    page = await bot.obter_pagina(CONTA, CASA)
    saldo = saldo_depois = None
    async with bot.travas_conta.setdefault((CONTA, CASA), asyncio.Lock()):
        ok, msg, odd = await B.abrir(page, t["jogo"], t["pick"])
        info = msg
        if ok and odd + 1e-9 < minimo:
            ok, msg = False, f"odd no bilhete {odd} abaixo da {'justa' if t['justa'] else 'odd da tip -2%'} {round(minimo, 3)} — NÃO peguei"
        if ok and odd < ODD_MIN:
            ok, msg = False, f"odd {odd} abaixo de 1,60 — NÃO peguei"
        if ok:
            from casas import plataforma as P
            saldo, logada = await P.ler_saldo(page)
            if saldo is not None:
                EV.SALDOS["br365"] = (saldo, time.time())
            if not logada and real:
                ok, msg = False, "a BR365 da principal não está logada — NÃO apostei"
            elif saldo is None and real:
                ok, msg = False, "não li o saldo — NÃO apostei"
            elif saldo is not None and saldo + 1e-9 < brl:
                ok, msg = False, f"💸 saldo R$ {saldo:.2f}, precisa de {txt_valor}"
        if ok and not await B.por_valor(page, brl):
            ok, msg = False, "não consegui escrever o valor no bilhete — NÃO apostei"
        if ok and not real:
            await B.limpar(page)
            res = f"🧪 TESTE: bilhete montado e conferido ({info}), {txt_valor} @ {odd} — NÃO apostei"
        elif ok:
            r = await B.apostar(page, brl, odd)
            ok, msg2 = r.ok, (r.msg + (f" · ID {r.aposta_id}" if r.aposta_id else ""))
            res = (f"✅ {txt_valor} @ {odd} · " if ok else "❌ ") + msg2
            if not ok:
                await B.limpar(page)
        else:
            await B.limpar(page)
            res = "❌ " + msg
    if ok and real:
        try:
            nome_ped = await asyncio.to_thread(track_link._marcar, {"u": config.TRACK_USUARIO, "ev_id": "br365:" + chave, "quando": time.time(),
                "nova": {"jogo": t["jogo"], "mercado": t["pick"].split(" - ", 1)[-1], "aposta": t["pick"], "odd": odd, "valor": brl,
                         "casa": "Br365", "tipster": nome}})
            r = await asyncio.to_thread(track_link._resultado, nome_ped, 90)
            res += f"\n📒 Track: aposta {r['resultado']}" if r and "erro" not in r else "\n⚠️ o Track não confirmou: confira/planilhe"
        except Exception as e:
            res += f"\n⚠️ NÃO consegui planilhar no Track ({e})"
        try:
            cur = PASTA / "coco_curtidas.json"
            try:
                d = json.loads(cur.read_text(encoding="utf-8"))
            except Exception:
                d = {}
            d = {k: v for k, v in d.items() if v > time.time() - 5 * 86400}
            d[f"{canal}:{post['id']}"] = time.time()
            cur.write_text(json.dumps(d), encoding="utf-8")
            await bot.curtir(int(post["id"]), await bot.client.get_input_entity(canal))
            res += "\n👍 curti a tip"
        except Exception as e:
            res += f"\n⚠️ não consegui dar o 👍 na tip ({e!r})"[:160]
        s3 = saldo_depois if saldo_depois is not None else (round(saldo - brl, 2) if saldo is not None else None)
        if s3 is not None:
            EV.SALDOS["br365"] = (s3, time.time())
            res += f"\n🏦 Saldo BR365: R$ {s3:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    _log(canal, t, res)
    await bot.avisar(cab + "\n" + res, html=True)


async def laco(bot):
    await asyncio.sleep(50)
    while True:
        try:
            if bot.ligado and CP.ARQ_POSTS.exists():
                posts = json.loads(CP.ARQ_POSTS.read_text(encoding="utf-8"))
                est = _estado()
                if est is None:
                    _salvar({k: time.time() for k in posts})
                    est = _estado() or {}
                agora = datetime.now(timezone.utc)
                for k, p in posts.items():
                    canal = p.get("canal")
                    if k in est or canal not in CP.CANAIS:
                        continue
                    try:
                        idade = (agora - datetime.fromisoformat(p["data"])).total_seconds()
                    except Exception:
                        idade = 1e9
                    t = ler(p.get("texto") or "")
                    if t is None or idade > CP.FRESCO:
                        est[k] = time.time(); _salvar(est)
                        continue
                    if t.get("esperar"):
                        if idade > CP.ESPERA_ABRIR:
                            est[k] = time.time(); _salvar(est)
                            await bot.avisar(f"❌ 🏠 BR365 · {CP.CANAIS[canal]}: não achei o link da tip em {CP._link_post(canal, p['id'])} — NÃO apostei")
                        continue
                    chave_c = "c:" + t["sb"]
                    if chave_c in est:
                        est[k] = time.time(); _salvar(est)
                        continue
                    est[k] = est[chave_c] = time.time(); _salvar(est)
                    try:
                        _atual["k"] = k
                        await tratar(bot, k, canal, p, t)
                        _atual["k"] = None
                    except Exception as e:
                        await bot.avisar(f"❌ 🏠 BR365: erro na tip {CP._link_post(canal, p['id'])}: {e!r}"[:300])
        except Exception as e:
            print("br365 ponte:", repr(e))
        await asyncio.sleep(5)
