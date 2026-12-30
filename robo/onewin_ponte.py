"""26/12 (dono: "vamos fazer o mesmo procedimento ... na 1win ... pegar tips do Peixe Caçador Futebol e do Águas profundas";
parceria com a 1win, "a direção liberou"): tip da 1win do Águas Profundas e do Caçador Futebol -> aposta na conta 1win do
dono, no navegador "1win" do robô (pelo proxy dele; login = cookies do perfil dele).

Mesmas regras da CocoBet (coco_ponte.py): valor = o do grupo (1u = 1% = R$50; APORTE/SOBRECARGA = só a diferença),
odd do cupom >= justa do post (sem justa: >= odd da tip - 2%) e >= 1,60 na simples; nunca a mesma tip duas vezes; post
de no máximo 30 min. A conta é em USDC: R$ do grupo / dólar do dia. Modo em onewin_modo.txt (/1win real · /1win teste)."""
import asyncio
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import config
import coco_ponte as CP
import ev_autotracker as EV
import track_link
from casas import onewin as W

PASTA = Path(__file__).parent
ARQ_EST = PASTA / "onewin_estado.json"
ARQ_MODO = PASTA / "onewin_modo.txt"
CONTA = "1win"
CASA = "1win"
UNIDADE = 50.0


def _un(t):   # 26/12 (dono): R$100 por unidade, props R$50
    if t.get("un"):   # 29/12: tips do Padovan/Lemos (tips_1win): unidade fixa
        return float(t["un"])
    import ev_autotracker as _E
    return _E.unidade(texto=t.get("pick"))
ODD_MIN_SIMPLES = 1.60
TRATAR_MAX_S = 5 * 60


def modo():
    try:
        m = ARQ_MODO.read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo(m):
    ARQ_MODO.write_text(m, encoding="utf-8")


CASA_RE = r"1\s*win(?:\.com)?"


def _link_1win(u):
    m = re.search(r"sharebet=([\w-]+)", u)
    if m and "/betting/" in u:
        return m.group(1)
    m = re.search(r"/betting/match/[\w/-]*?-(\d{6,})(?:[?#]|$)", u)   # 26/12: só o link do jogo (sem cupom)
    return ("j" + m.group(1)) if m else None


def ler(texto, casa_re=CASA_RE, chave_link=_link_1win):
    """post (+ ABRIR TIP) -> dict, None (não é tip da casa) ou {"esperar": True} (é da casa mas falta o link).
    26/12: serve também para a Bullsw (bullsw_ponte passa casa_re e chave_link)."""
    texto = texto or ""
    casa = re.search(r"(?m)^\W*🏠\ufe0f?\s*(.+)$", texto)
    if casa:
        if not re.fullmatch(casa_re, casa.group(1).strip(), re.I):
            return None
    else:   # post sem ícones (SOBRECARGA do Águas): a casa é a 1ª linha que não é aviso
        ls = [re.sub(r"^[^\wÀ-ú(]+", "", l).strip() for l in texto.splitlines()]
        ls = [l for l in ls if l and not re.match(r"(sobrecarga|aporte)\b", l, re.I)]
        if not ls or not re.fullmatch(casa_re, ls[0], re.I):
            return None
    link = next((u for u in re.findall(r"https?://\S+", texto) if chave_link(u)), None)
    if not link:
        return {"esperar": True}
    odd = re.search(r"(?m)^\W*🏷\ufe0f?\s*([\d.,]+)\s*$", texto)
    justa = re.search(r"(?i)odd justa:?\s*([\d.,]+)", texto)
    jogo = re.search(r"(?m)^\W*🆚\ufe0f?\s*(.+)$", texto)
    pick = re.search(r"(?m)^\W*📌\ufe0f?\s*(.+)$", texto)
    if not (jogo and pick):
        ls = [re.sub(r"^[^\wÀ-ú(]+", "", l).strip() for l in texto.splitlines()]
        ls = [l for l in ls if l]
        j = next((n for n, l in enumerate(ls) if re.search(r"\s(?:x|vs\.?)\s", l, re.I)), None)
        if j is not None and len(ls) > j + 3:
            jogo = jogo or re.match(r"(.+)", ls[j])
            pick = pick or re.match(r"(.+)", ls[j + 2])
            if not odd:
                odd = next((re.match(r"([\d.,]+)", l) for l in ls[j + 3:j + 6] if re.fullmatch(r"\d+(?:[.,]\d+)?", l)), None)
    return {"link": link, "odd": CP._num(odd.group(1)) if odd else None, "justa": CP._num(justa.group(1)) if justa else None,
            "u": CP.unidades(texto), "jogo": jogo.group(1).strip() if jogo else "?", "pick": pick.group(1).strip() if pick else "?",
            "aporte": bool(re.search(r"\b(aporte|sobrecarga)\b", texto, re.I)), "sb": chave_link(link)}


def _estado():
    try:
        return json.loads(ARQ_EST.read_text(encoding="utf-8"))
    except Exception:
        return None


def _salvar(e):
    ARQ_EST.write_text(json.dumps(e), encoding="utf-8")


def _original_pega(post):
    """APORTE: a tip original foi pega? (como coco_ponte._original_pega, contando também as da 1win)."""
    ref = post.get("ref")
    if not ref:
        return None, "não achei a tip original"
    try:
        d = json.loads(Path("/opt/cupula/cupula_track.json").read_text(encoding="utf-8"))
    except Exception:
        return None, "não li o Track"
    cn, _, pid = ref.partition(":")
    fim = f"/{cn[4:] if cn.startswith('-100') else cn}/{pid}"
    for b in d.get("apostas", {}).values():
        if str(b.get("usuario")) != str(config.TRACK_USUARIO) or b.get("status") == "excluida":
            continue
        if b.get("ev_id") in (f"1win:{ref}", f"bulls:{ref}", f"coco:{ref}", f"bota:{ref}", f"copa:{ref}") or str(b.get("link_post") or "").endswith(fim) \
                or (str(b.get("aguas_post")) == pid and cn == "-1002455542600"):
            return True, "tip original já pega"
    return False, "tip original NÃO foi pega"


async def tratar(bot, chave, canal, post, t):
    try:
        return await asyncio.wait_for(_tratar(bot, chave, canal, post, t), TRATAR_MAX_S)
    except asyncio.TimeoutError:
        res = (f"❌ travou no cupom por {TRATAR_MAX_S // 60} min e parei. CONFIRA NA CASA (pode ter entrado)")
        _log(canal, t, res)
        await bot.avisar(f"🏠 <b>1win</b> · {t.get('nome') or CP.CANAIS.get(canal)}\n🆚 {t.get('jogo')}\n📌 {t.get('pick')}\n{res}\n"
                         f"🔗 {t.get('link_post') or CP._link_post(canal, post['id'])}", html=True)


_atual = {"k": None}


def _log(canal, t, res):
    try:   # 26/12 (dono: "tinha mais alts, poderia ter pego em alguma das outras"): a CocoBet/BotaFicha só vai na ALT
        #   se a casa principal NÃO apostou -> resultado desta casa por post em principal_feito.json
        if _atual["k"]:
            CP.marcar_principal(_atual["k"], "1win", str(res).lstrip().startswith("✅") and (t.get("modo") or modo()) == "real", str(res)[:120])
    except Exception as e:
        print("principal_feito:", repr(e))
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | 1WIN {t.get('modo') or modo()} | {t.get('nome') or CP.CANAIS.get(canal)} | {t.get('jogo')} | {t.get('pick')} | "
                    f"odd {t.get('odd')} justa {t.get('justa')} | {res}\n".replace("\n📒", " 📒").replace("\n🏦", " 🏦"))
    except Exception:
        pass


async def _tratar(bot, chave, canal, post, t):
    real = (t.get("modo") or modo()) == "real"   # 29/12: tips_1win (Padovan/Lemos) tem modo próprio
    nome = t.get("nome") or CP.CANAIS[canal]
    nota_aporte = ""
    if t.get("aporte"):
        pega, por = _original_pega(post)
        total = CP._total_aporte(post.get("texto"))
        if pega is False and total and total > (t["u"] or 0):
            t = dict(t, u=total, aporte=False)
            nota_aporte = f"\nℹ️ Era APORTE, mas {por}: fui no valor cheio ({total:g}u)".replace(".", ",")
        else:
            nota_aporte = f"\nℹ️ APORTE: {por}, só a diferença"
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
    cab = "\n".join([f"🏠 <b>1win</b> · tip do {nome}" + ("" if real else " · 🧪 TESTE"),
                     f"🆚 {t['jogo']}", f"📌 {t['pick']}", f"🏷️ {f2(t['odd'])} · justa {f2(t['justa'])}",
                     (f"🔴 {t['u']:g}u".replace(".", ",") if t['u'] else "🔴 ?u") + (" (APORTE: só a diferença)" if t["aporte"] else ""),
                     (f"💰 R$ {t['u'] * _un(t):.2f}".replace(".", ",") if t['u'] else "💰 ?")]
                    + [f"📆 {m_d.group(1).strip()}" for m_d in [re.search(r"📆\s*([^\n]+)", post.get("texto") or "")] if m_d]
                    + [f"🔗 {t.get('link_post') or CP._link_post(canal, post['id'])}"]) + nota_aporte
    if not t["u"] or t["u"] <= 0:
        return await bot.avisar(cab + "\n❌ não li o valor (💰) da tip — NÃO apostei", html=True)
    minimo = t["justa"] or (t["odd"] * 0.98 if t["odd"] else None)
    if not minimo:
        return await bot.avisar(cab + "\n❌ não li a odd da tip — NÃO apostei", html=True)
    brl = round(t["u"] * _un(t), 2)
    if not t.get("aporte") and (t.get("n_sel") or 1) == 1:   # 29/12: múltipla é outra aposta (trava só nas simples)   # 28/12 (dono: "liga a trava de duplicada"): mesma linha já pega por outro caminho = só completa
        try:
            import dupla
            v, m_dup = dupla.ajustar(t["jogo"], t["pick"], "1win", brl)
        except Exception:
            v, m_dup = brl, None
        if m_dup and v <= 0:
            return await bot.avisar(cab + f"\n{m_dup}", html=True)
        if m_dup:
            brl = v
            cab += f"\n{m_dup}"
    cot = await asyncio.to_thread(CP.dolar)
    if not cot:
        return await bot.avisar(cab + "\n❌ sem a cotação do dólar (a 1win é em USDC) — NÃO apostei", html=True)
    usd = round(brl / cot, 2)
    txt_valor = f"US$ {usd:.2f} (R$ {brl:.2f})"
    page = await bot.obter_pagina(CONTA, CASA)
    saldo = None
    async with bot.travas_conta.setdefault((CONTA, CASA), asyncio.Lock()):
        ok, msg, odd, info = await W.abrir(page, t["link"], pick=t["pick"], jogo=t["jogo"], odd_tip=t.get("odd"), n_sel=t.get("n_sel") or 1)
        if ok and odd + 1e-9 < minimo:
            ok, msg = False, f"odd no cupom {odd} abaixo da {'justa' if t['justa'] else 'odd da tip -2%'} {round(minimo, 3)} — NÃO peguei"
        if ok and odd < ODD_MIN_SIMPLES:
            ok, msg = False, f"odd {odd} abaixo de 1,60 — NÃO peguei"
        if ok:
            saldo = W.saldo_usd(info)
            if saldo is not None:
                EV.SALDOS["1win"] = (round(saldo * cot, 2), time.time())
            if saldo is None:
                ok, msg = False, f"não li o saldo da carteira ({info.get('carteira') or '?'}) — NÃO apostei"
            elif saldo + 1e-9 < usd:
                ok, msg = False, f"💸 saldo US$ {saldo:.2f}, precisa de {txt_valor}"
        if ok and not await W.por_valor(page, usd):
            ok, msg = False, "não consegui escrever o valor no cupom — NÃO apostei"
        if ok:   # o "Possível vitória" tem que bater com valor x odd (2%): senão NÃO aposta
            info = await W.ler(page)
            gp = W.ganho(info)
            if gp is None or abs(gp - usd * odd) > max(0.05, usd * odd * 0.02):
                ok, msg = False, f"o cupom mostra ganho de {gp} e eu esperava {usd * odd:.2f} — NÃO apostei"
        if ok and not real:
            await W.limpar(page)
            res = f"🧪 TESTE: cupom montado e conferido, {txt_valor} @ {odd} — NÃO apostei"
        elif ok:
            ok, msg2 = await W.apostar(page)
            if not ok or "contei como feita" in msg2:   # a confirmação não veio: o saldo diz se entrou
                for _ in range(4):
                    await page.wait_for_timeout(4000)
                    try:
                        await page.goto(W.BASE + "/betting", wait_until="domcontentloaded", timeout=40000)
                        await page.wait_for_timeout(5000)
                        s2 = W.saldo_usd(await W.ler(page))
                    except Exception:
                        s2 = None
                    if s2 is not None:
                        ok = s2 <= saldo - usd * 0.5
                        msg2 = (f"a 1win aceitou (o saldo caiu para US$ {s2:.2f})" if ok
                                else f"a 1win NÃO aceitou (saldo continua US$ {s2:.2f}) — {msg2}")
                        saldo_depois = s2
                        break
            res = (f"✅ {txt_valor} @ {odd} · " if ok else "❌ ") + msg2
            if not ok:
                await W.limpar(page)
        else:
            await W.limpar(page)
            res = "❌ " + msg
    if ok and real:
        try:
            nome_ped = await asyncio.to_thread(track_link._marcar, {"u": config.TRACK_USUARIO, "ev_id": "1win:" + chave, "quando": time.time(),
                **({"tip": t["tip_cupula"]} if t.get("tip_cupula") else {}),
                "nova": {"jogo": t["jogo"], "mercado": "1win", "aposta": t["pick"], "odd": odd, "valor": f"US$ {usd:.2f}",
                         "casa": "1win", "tipster": nome}})
            r = await asyncio.to_thread(track_link._resultado, nome_ped, 90)
            res += f"\n📒 Track: aposta {r['resultado']}" if r and "erro" not in r else "\n⚠️ o Track não confirmou: confira/planilhe"
        except Exception as e:
            res += f"\n⚠️ NÃO consegui planilhar no Track ({e})"
        try:   # anota o post (o 👍 do dono não cria outra aposta no Track) e curte pela conta dele
            if t.get("sem_curtir"):   # 29/12: tip da Cúpula (Padovan/Lemos): nada de reação no grupo
                raise StopIteration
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
        except StopIteration:
            pass
        except Exception as e:
            res += f"\n⚠️ não consegui dar o 👍 na tip ({e!r})"[:160]
        try:
            s3 = locals().get("saldo_depois")
            if s3 is None and saldo is not None:
                s3 = round(saldo - usd, 2)
            if s3 is not None:
                EV.SALDOS["1win"] = (round(s3 * cot, 2), time.time())
                res += f"\n🏦 Saldo 1win: US$ {s3:,.2f} (R$ {s3 * cot:,.2f})".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            pass
    _log(canal, t, res)
    await bot.avisar(cab + "\n" + res, html=True)


async def laco(bot):
    await asyncio.sleep(40)
    while True:
        try:
            if bot.ligado and CP.ARQ_POSTS.exists():
                posts = json.loads(CP.ARQ_POSTS.read_text(encoding="utf-8"))
                est = _estado()
                if est is None:   # 1ª vez: o que já existe fica como visto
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
                            await bot.avisar(f"❌ 🏠 1win · {CP.CANAIS[canal]}: não achei o link da tip em {CP._link_post(canal, p['id'])} — NÃO apostei")
                        continue
                    chave_sb = "sb:" + t["sb"] + ((":" + t["pick"]) if t["sb"].startswith("j") else "")   # link de jogo: jogo+seleção
                    if chave_sb in est:   # o mesmo cupom já veio (Águas e Caçador mandam a mesma)
                        est[k] = time.time(); _salvar(est)
                        continue
                    est[k] = est[chave_sb] = time.time(); _salvar(est)   # antes de apostar: nunca tenta duas vezes
                    try:
                        _atual["k"] = k
                        await tratar(bot, k, canal, p, t)
                        _atual["k"] = None
                    except Exception as e:
                        await bot.avisar(f"❌ 🏠 1win: erro na tip {CP._link_post(canal, p['id'])}: {e!r}"[:300])
        except Exception as e:
            print("1win ponte:", repr(e))
        await asyncio.sleep(5)
