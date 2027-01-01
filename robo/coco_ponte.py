"""23/12 (dono): tips da CocoBet do Águas Profundas e do Caçador Futebol -> aposta na CocoBet (conta principal).

Lê /opt/cupula/peixe_posts.json (o leitor de tips da Cúpula guarda ali os posts dos canais do Peixe; no Caçador guarda também
o texto de dentro do ABRIR TIP). Regras do dono:
- valor = SEMPRE o do grupo: campo 💰 (Caçador "1,25u"; Águas "US$x (R$y)" com unidade do canal R$100, ou "x%"),
  1u = R$50 (a conta do dono na CocoBet é em REAL; dólar só se o bilhete mostrar USD);
- APORTE/SOBRECARGA: o 💰 desses posts já é só a DIFERENÇA ("o campo apenas COMPLETA o que já temos") -> aposta só ele;
- odd do bilhete >= odd justa do post (se o post não tiver justa: >= odd da tip - 2%) e >= 1,60 na simples;
- nunca a mesma tip duas vezes. Modo em coco_modo.txt (/coco real · /coco teste)."""
import asyncio
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import config
import ev_autotracker as EV
import track_link
from casas import cocobet as CB
from casas import botaficha as BF   # 23/12: BotaFicha também (mesmos canais)

PASTA = Path(__file__).parent
ARQ_POSTS = Path("/opt/cupula/peixe_posts.json")
ARQ_EST = PASTA / "coco_estado.json"
ARQ_MODO = PASTA / "coco_modo.txt"
MODOS = {"cocobet": PASTA / "coco_modo.txt", "botaficha": PASTA / "bota_modo.txt"}
NOME_CASA = {"cocobet": "CocoBet", "botaficha": "Bota ficha"}
EMOJI = {"cocobet": "🥥", "botaficha": "🦅"}
CANAIS = {-1002455542600: "Peixe", -1003680547854: "Cac fut", -1003859161625: "American", -1003939908146: "Girino"}   # 30/12 (dono: "liga todas as minhas contas no American Dream"; no Track é "American")   # Águas Profundas · Caçador Futebol (28/12 dono: no Track e nos avisos é "Cac fut")
UNIDADE = 50.0


def _un(t):   # 26/12 (dono): R$100 por unidade, props R$50
    import ev_autotracker as _E
    return _E.unidade(texto=t.get("pick"))
FRESCO = 30 * 60          # post com mais de 30 min: não pega
ESPERA_ABRIR = 10 * 60    # Caçador: espera o ABRIR TIP aparecer por até 10 min
CONTA = "principal"


def modo(casa="cocobet"):
    try:
        m = MODOS[casa].read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo(m, casa="cocobet"):
    MODOS[casa].write_text(m, encoding="utf-8")


def _num(s):
    return float(str(s).replace(".", "").replace(",", ".")) if re.search(r",\d", str(s)) else float(str(s).replace(",", "."))


def unidades(texto):
    """Valor do grupo em unidades do dono (1u = 1% = R$50). APORTE/SOBRECARGA = só a diferença (dono, 23/12):
    - 💰 em unidades ("0,75u", Caçador): o post diz que esse campo já "COMPLETA o que já temos" -> usa ele;
    - 💰 em reais (Águas): no APORTE os reais não batem com o texto -> diferença "valeria X" - "já temos Y";
      fora do APORTE: R$ / 100 (unidade do canal R$100)."""
    campos = re.findall(r"^[^\S\n]*💰\ufe0f?[ \t]*:?[ \t]*(.*)$", texto, re.M)
    c = campos[-1].strip() if campos else ""
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:u|%)", c, re.I)
    if m:
        return _num(m.group(1))
    if not campos:   # 23/12: post sem os ícones (SOBRECARGA do Águas): "US$8,65 (R$49,00)" sozinho na linha
        m = re.search(r"(?m)^\W*US\$\s*[\d.,]+\s*\(R\$\s*([\d.]+,\d{2})\)\s*$", texto)
        if m:
            return _num(m.group(1)) / 100
    ja = re.search(r"j[áa] temos\s*(\d+(?:[.,]\d+)?)\s*(?:u|%)", texto, re.I)
    vale = re.search(r"valeria\s*(\d+(?:[.,]\d+)?)\s*(?:u|%)", texto, re.I)
    if ja and vale:
        return round(max(0.0, _num(vale.group(1)) - _num(ja.group(1))), 2)
    m = re.search(r"R\$\s*([\d.]+,\d{2})", c)
    if m:
        return _num(m.group(1)) / _unid_canal(texto, _num(m.group(1)))
    return None


def _unid_canal(texto, reais):
    """29/12 (dono: "a unidade do girino é 10 reais"): o Águas usa R$100 por 1% (🛑 1,10% = R$110) e o Girino R$10
    (🛑 1,57% = R$15,70). Pelos reais ÷ 🛑%: perto de 10 -> R$10; senão R$100 (como antes)."""
    st = re.search(r"🛑\ufe0f?\s*(\d+(?:[.,]\d+)?)\s*%", texto or "")
    lim = re.search(r"🚦[^\n]*R\$\s*([\d.]+,\d{2})", texto or "")
    if lim and abs(_num(lim.group(1)) - reais) < 0.01:
        return 100.0   # o 💰 é o LIMITE da casa (superodd R$50 do Águas), não a stake do grupo
    if st and _num(st.group(1)):
        r = reais / _num(st.group(1))
        if 7 <= r <= 13:
            return 10.0
    return 100.0


ARQ_PRINCIPAL = PASTA / "principal_feito.json"
CASAS_PRINCIPAIS = {"bullsw": "Bullsw", "copawin": "CopaWin", "copa win": "CopaWin", "1win": "1win", "1 win": "1win"}
ESPERA_PRINCIPAL = 240   # s: quanto a ALT espera a casa principal (automatizada) terminar


def marcar_principal(chave, casa, apostou, res):
    """26/12: a casa principal do post (Bullsw/CopaWin/1win) terminou -> a ALT (CocoBet/BotaFicha) só vai se ela NÃO apostou."""
    try:
        d = json.loads(ARQ_PRINCIPAL.read_text(encoding="utf-8")) if ARQ_PRINCIPAL.exists() else {}
    except Exception:
        d = {}
    d = {k: v for k, v in d.items() if time.time() - v.get("t", 0) < 3 * 86400}
    d[chave] = {"casa": casa, "apostou": bool(apostou), "res": res, "t": time.time()}
    ARQ_PRINCIPAL.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def principal_de(chave):
    try:
        return json.loads(ARQ_PRINCIPAL.read_text(encoding="utf-8")).get(chave)
    except Exception:
        return None


def u_da_alt(texto, casa):
    """'🔁 ALT BotaFicha @1.78 · 1.0u' do ABRIR TIP -> (odd, u) que o Peixe dá para aquela casa."""
    rx = r"bota\s*ficha" if casa == "botaficha" else r"coco\s*bet|my\s*stake"
    m = re.search(r"(?mi)^\W*ALT\s+(?:" + rx + r")\s*@\s*([\d.,]+)\s*·\s*([\d.,]+)\s*u", texto or "")
    return (_num(m.group(1)), _num(m.group(2))) if m else (None, None)


def ler(texto):
    """post (+ ABRIR TIP) -> dict ou None se não é tip da CocoBet; {"esperar": True} se é CocoBet mas falta o link."""
    # 23/12 (dono): MyStake é clone da CocoBet (mesmos jogos e seleções, mesmos números) -> tip da MyStake também vai na CocoBet
    casa = re.search(r"(?mi)^\W*(coco\s*bet|my\s*stake|bota\s*ficha)\b", texto or "")
    alt = None
    if not casa:
        # 24/12 (dono): tip de outra casa com "ALTS: BotaFicha" -> pega na BotaFicha (acha jogo e seleção pelo texto)
        a = re.search(r"(?mi)^\W*ALTS?:\s*(.+)$", texto or "")
        if not (a and re.search(r"bota\s*ficha", a.group(1), re.I)):
            return None
        orig = re.search(r"(?m)^\W*🏠\ufe0f?\s*(.+)$", texto)
        alt = orig.group(1).strip() if orig else "outra casa"
        if not re.search(r"(?m)^\W*📌", texto):
            return {"esperar": True}   # falta o texto do ABRIR TIP
        casa = re.match(r"(bota ficha)", "bota ficha")
    links = re.findall(r"https?://\S+", texto)
    if "bota" in casa.group(1).lower():
        cs = "botaficha"
        link = next((u for u in links if "botaficha" in u.lower()), None)
        sels = BF.selecoes(link) if link else []
        if alt and not sels:
            sels = [("alt", "alt")]   # sem o link da ALT no ABRIR TIP: acha pelo nome   # resolvido na hora (BF.achar), com a página aberta
    else:
        cs = "cocobet"
        link = next((u for u in links if "cocob" in u.lower() or "cocoaff" in u.lower()), None) \
            or next((u for u in links if "mystake" in u.lower()), None)
        sels = CB.selecoes(link) if link else []
    if not sels:
        return {"esperar": True}
    odd = re.search(r"(?m)^\W*🏷\ufe0f?\s*([\d.,]+)\s*$", texto)
    justa = re.search(r"(?i)odd justa:?\s*([\d.,]+)", texto)
    jogo = re.search(r"(?m)^\W*🆚\ufe0f?\s*(.+)$", texto)
    pick = re.search(r"(?m)^\W*📌\ufe0f?\s*(.+)$", texto)
    if not (jogo and pick):   # 23/12: post sem ícones -> pela posição (casa, jogo, esporte, pick, odd)
        ls = [re.sub(r"^[^\wÀ-ú(]+", "", l).strip() for l in texto.splitlines()]
        ls = [l for l in ls if l]
        j = next((n for n, l in enumerate(ls) if re.search(r"\s(?:x|vs\.?)\s", l, re.I)), None)
        if j is not None and len(ls) > j + 3:
            jogo = jogo or re.match(r"(.+)", ls[j])
            pick = pick or re.match(r"(.+)", ls[j + 2])
            if not odd:
                odd = next((re.match(r"([\d.,]+)", l) for l in ls[j + 3:j + 6] if re.fullmatch(r"\d+(?:[.,]\d+)?", l)), None)
    return {"sels": sels, "odd": _num(odd.group(1)) if odd else None, "justa": _num(justa.group(1)) if justa else None,
            "u": unidades(texto), "jogo": jogo.group(1).strip() if jogo else "?", "pick": pick.group(1).strip() if pick else "?",
            "aporte": bool(re.search(r"\b(aporte|sobrecarga)\b", texto, re.I)),
            "casa_tip": alt or ("MyStake" if "stake" in casa.group(1).lower() else NOME_CASA[cs]), "casa": cs, "alt": bool(alt),
            "principal": CASAS_PRINCIPAIS.get(re.sub(r"\s+", " ", (alt or "").lower()).strip()) if alt else None,
            "alt_odd_u": u_da_alt(texto, cs) if alt else (None, None)}


_dol = {}


def dolar():
    dia = datetime.now(timezone(timedelta(hours=-3))).date()
    if dia in _dol:
        return _dol[dia]
    try:
        r = requests.get("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoDolarPeriodo(dataInicial=@a,dataFinalCotacao=@b)"
                         f"?@a='{dia - timedelta(days=10):%m-%d-%Y}'&@b='{dia:%m-%d-%Y}'&$format=json", timeout=10).json()["value"]
        _dol[dia] = round(float(r[-1]["cotacaoVenda"]), 4)
    except Exception:
        return max(_dol.values()) if _dol else None
    return _dol[dia]


def _estado():
    try:
        return json.loads(ARQ_EST.read_text(encoding="utf-8"))
    except Exception:
        return None


def _salvar(e):
    ARQ_EST.write_text(json.dumps(e), encoding="utf-8")


GIRINO, AGUAS = -1003939908146, -1002455542600


def repetida_do_aguas(p, t, posts):
    """01/01/2027 (Erik: Girino no robo dele): o Girino reposta tip do Aguas ~15 min depois. Mesmo jogo e mesma selecao no
    Aguas nas 24 h anteriores -> chave do post do Aguas (nao aposta de novo); senao None. APORTE segue a regra dele."""
    if p.get("canal") != GIRINO or t.get("aporte"):
        return None
    n = lambda v: re.sub(r"\s+", " ", v or "").strip().lower()
    campo = lambda tx, ic: n(m.group(1)) if (m := re.search(r"(?m)^\W*" + ic + r"\ufe0f?\s*(.+)$", tx or "")) else ""
    meu = (campo(p.get("texto"), "🆚"), campo(p.get("texto"), "📌"))
    if not all(meu):
        return None
    for k, o in posts.items():
        if o.get("canal") != AGUAS or (campo(o.get("texto"), "🆚"), campo(o.get("texto"), "📌")) != meu:
            continue
        try:
            dif = (datetime.fromisoformat(p["data"]) - datetime.fromisoformat(o["data"])).total_seconds()
        except Exception:
            continue
        if 0 <= dif <= 86400:
            return k
    return None


def _link_post(canal, mid):
    return f"https://t.me/c/{str(canal)[4:]}/{mid}"


def _total_aporte(texto):
    """'O envio de agora valeria 1,05% originalmente' -> 1.05 (u)."""
    m = re.search(r"valeria\s*(?:originalmente\s*)?(\d+(?:[.,]\d+)?)\s*(?:u|%)", texto or "", re.I)
    return _num(m.group(1)) if m else None


def _original_pega(post, t):
    """23/12 (dono): APORTE só vale se a tip original (o "neste post") foi pega; senão vai o valor cheio.
    -> (True/False/None, texto). None = não sei qual é a original."""
    ref = post.get("ref")
    try:
        d = json.loads(Path("/opt/cupula/cupula_track.json").read_text(encoding="utf-8"))
    except Exception:
        return None, "não li o Track"
    aps = [b for b in d.get("apostas", {}).values() if str(b.get("usuario")) == str(config.TRACK_USUARIO)
           and b.get("status") != "excluida"]
    if ref:
        cn, _, pid = ref.partition(":")
        fim = f"/{cn[4:] if cn.startswith('-100') else cn}/{pid}"
        for b in aps:
            if b.get("ev_id") in (f"coco:{ref}", f"bota:{ref}") or str(b.get("link_post") or "").endswith(fim) \
                    or (str(b.get("aguas_post")) == pid and cn == "-1002455542600"):
                return True, f"tip original já pega (Track {b.get('id') or '✓'})"
        return False, "tip original NÃO foi pega"
    return None, "não achei a tip original"


TRATAR_MAX_S = 5 * 60


async def tratar(bot, chave, canal, post, t):
    """26/12 (dono: "pq nao pegou isso?" — Hartlepool/Boston Utd CocoBet 01:22): o bilhete travou depois de pôr o valor e a
    tip ficou parada 9 min sem aviso nenhum. Agora, passou de 5 min, para e avisa (CONFIRA NA CASA: pode ter entrado)."""
    try:
        return await asyncio.wait_for(_tratar(bot, chave, canal, post, t), TRATAR_MAX_S)
    except asyncio.TimeoutError:
        cs = t.get("casa", "cocobet")
        res = (f"❌ travou no bilhete por {TRATAR_MAX_S // 60} min e parei. CONFIRA NA CASA (pode ter entrado); "
               f"se não entrou, responda esta mensagem com 'coloquei saldo' para eu tentar de novo")
        try:
            with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%d/%m %H:%M')} | {'COCO' if cs == 'cocobet' else 'BOTA'} {modo(cs)} | {CANAIS.get(canal)} | "
                        f"{t.get('jogo')} | {t.get('pick')} | odd {t.get('odd')} justa {t.get('justa')} | {res}\n")
        except Exception:
            pass
        await bot.avisar(f"{EMOJI.get(cs, '')} <b>{NOME_CASA.get(cs, cs)}</b> · {CANAIS.get(canal)}\n🆚 {t.get('jogo')}\n📌 {t.get('pick')}\n"
                         f"{res}\n🔗 {_link_post(canal, post['id'])}", html=True)


async def _tratar_bg(bot, chave, canal, post, t):
    try:
        await tratar(bot, chave, canal, post, t)
    except Exception as e:
        await bot.avisar(f"❌ 🥥 CocoBet/BotaFicha: erro na tip {_link_post(canal, post['id'])}: {e!r}"[:300])


async def _tratar(bot, chave, canal, post, t):
    cs = t.get("casa", "cocobet")
    M = BF if cs == "botaficha" else CB
    real = modo(cs) == "real"
    nome = CANAIS[canal]
    nota_aporte = t.get("nota_principal", "")
    # 26/12 (dono): na ALT o valor é o 💰 da tip (Modena x Palermo 1,25u estava certo), não o "· 1.0u" da linha da ALT
    if t.get("aporte"):
        pega, por = _original_pega(post, t)
        total = _total_aporte(post.get("texto"))
        if not total and t["u"] and (mj := re.search(r"j[áa] temos\s*(\d+(?:[.,]\d+)?)\s*(?:u|%)", post.get("texto") or "", re.I)):
            total = round(_num(mj.group(1)) + t["u"], 2)
        if pega is False and total and total > (t["u"] or 0):
            t = dict(t, u=total, aporte=False)
            nota_aporte = f"\nℹ️ Era APORTE, mas {por}: fui no valor cheio ({total:g}u)".replace(".", ",")
        elif pega:
            nota_aporte = f"\nℹ️ APORTE: {por}, só a diferença"
        else:
            nota_aporte = f"\nℹ️ APORTE: {por} — fui só na diferença"
    # 23/12 (dono): padrão do Peixe Esperto (uma informação por linha, com ícone)
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
    cab = "\n".join([f"🏠 <b>{NOME_CASA[cs]}</b> {EMOJI[cs]} · tip do {nome}" + (" (veio como MyStake)" if t.get("casa_tip") == "MyStake" else ""),
                     f"🆚 {t['jogo']}", f"📌 {t['pick']}", f"🏷️ {f2(t['odd'])} · justa {f2(t['justa'])}",
                     (f"🔴 {t['u']:g}u".replace(".", ",") if t['u'] else "🔴 ?u") + (" (APORTE: só a diferença)" if t["aporte"] else ""),
                     (f"💰 R$ {t['u'] * _un(t):.2f}".replace(".", ",") if t['u'] else "💰 ?")]
                    # 23/12 (dono: "coloca a data do jogo aqui tbm"): o 📆 do post do Peixe
                    + [f"📆 {m_d.group(1).strip()}" for m_d in [re.search(r"📆\s*([^\n]+)", post.get("texto") or "")] if m_d]
                    + [f"🔗 {_link_post(canal, post['id'])}"]) + nota_aporte
    if not t["u"] or t["u"] <= 0:
        return await bot.avisar(cab + "\n❌ não li o valor (💰) da tip — NÃO apostei", html=True)
    brl = round(t["u"] * _un(t), 2)
    if not t.get("aporte"):   # 28/12 (dono: "liga a trava de duplicada"): mesma linha já pega por outro caminho = só completa
        try:
            import dupla
            v, m_dup = dupla.ajustar(t["jogo"], t["pick"], NOME_CASA[cs], brl)
        except Exception as e:
            v, m_dup = brl, None
        if m_dup and v <= 0:
            return await bot.avisar(cab + f"\n{m_dup}", html=True)
        if m_dup:
            brl = v
            cab += f"\n{m_dup}"
    minimo = t["justa"] or (t["odd"] * 0.98 if t["odd"] else None)
    if not minimo:
        return await bot.avisar(cab + "\n❌ não li a odd da tip — NÃO apostei", html=True)
    page = await bot.obter_pagina(CONTA, cs)
    async with bot.travas_conta.setdefault((CONTA, cs), asyncio.Lock()):
        if t["sels"] == [("alt", "alt")]:
            try:
                sel, info = await BF.achar(page, t["jogo"], t["pick"])
            except Exception as e:
                sel, info = None, f"erro procurando na BotaFicha: {e!r}"[:200]
            if not sel:
                return await bot.avisar(cab + f"\n🔁 ALT da {t['casa_tip']} → BotaFicha: {info} — NÃO apostei", html=True)
            t["sels"] = [sel]
            cab += f"\n🔁 ALT: a tip é da {t['casa_tip']}; achei na BotaFicha ({info})"
        ok, msg, odd = await M.montar(page, t["sels"])
        if ok and odd + 1e-9 < minimo:
            ok, msg = False, f"odd no bilhete {odd} abaixo da {'justa' if t['justa'] else 'odd da tip -2%'} {round(minimo, 3)} — NÃO peguei"
        if ok and len(t["sels"]) == 1 and odd < 1.6:
            ok, msg = False, f"odd {odd} abaixo de 1,60 — NÃO peguei"
        # 23/12 (dono): a conta é em REAL (saldo em R$); o bilhete diz a moeda. Dólar só se aparecer USD no bilhete
        try:
            topo = await page.evaluate("document.body.innerText.slice(0,300)")
        except Exception:
            topo = ""
        em_usd = ok and cs == "cocobet" and bool(re.search(r"\bUSD\b|US\$", msg)) and "R$" not in topo   # saldo em R$ = aposta em real
        saldo = None
        valor, txt_valor = brl, f"R$ {brl:.2f}"
        if ok and em_usd:
            cot = dolar()
            if not cot:
                ok, msg = False, "bilhete em dólar e sem cotação do dólar — NÃO apostei"
            else:
                valor = round(brl / cot, 2); txt_valor = f"US$ {valor:.2f} (R$ {brl:.2f})"
        if ok and cs == "botaficha" and (mx := BF.maximo(msg)) and mx + 1e-9 < valor:   # a casa limita o bilhete
            valor = brl = round(mx, 2); txt_valor = f"R$ {brl:.2f} (máximo da casa)"
        if ok:
            saldo = await M.saldo(page)
            if saldo is not None:   # 24/12: guarda para o aviso de saldos das casas automáticas
                EV.SALDOS[cs] = (round(saldo, 2), time.time())
            if saldo is not None and saldo + 1e-9 < valor:
                ok, msg = False, f"💸 saldo {saldo:.2f}, precisa de {txt_valor}"
        if ok and not await M.por_valor(page, valor):
            ok, msg = False, "não consegui escrever o valor no bilhete — NÃO apostei"
        if ok and cs == "cocobet":
            # 23/12 (dono: "tome cuidado pra nunca apostar os valores errados"; Antalyaspor 09:42 saiu US$ 13 = R$ 73,66 no
            # lugar de R$ 13): antes de clicar, o "Ganhos Possíveis" do bilhete tem que estar na moeda certa e bater com
            # valor x odd (2%); senão NÃO aposta
            try:
                tg = await M.texto_slip(page)
            except Exception:
                tg = ""
            mg = re.search(r"Ganhos Poss[íi]veis\s*\n?\s*([\d.,]+)\s*(BRL|USD|R\$|US\$)?", tg or "", re.I)
            moeda_ok = "USD" if em_usd else "BRL"
            if not mg:
                ok, msg = False, "não consegui ler o 'Ganhos Possíveis' para conferir o valor — NÃO apostei"
            else:
                gp = float(mg.group(1).replace(",", ""))
                md = (mg.group(2) or "").upper().replace("R$", "BRL").replace("US$", "USD")
                esperado = valor * odd
                if (md and md != moeda_ok) or abs(gp - esperado) > max(0.5, esperado * 0.02):
                    ok, msg = False, (f"o bilhete mostra ganho de {gp:.2f} {md or '?'} e eu esperava {esperado:.2f} {moeda_ok} "
                                      f"({txt_valor} @ {odd}) — valor/moeda errado, NÃO apostei")
        if ok and not real:
            await M.limpar(page)
            res = f"🧪 TESTE: bilhete montado e conferido, {txt_valor} @ {odd} — NÃO apostei"
        elif ok:
            ok, msg2 = await (M.apostar(page, minimo) if cs == "cocobet" else M.apostar(page))
            if ok and cs == "cocobet" and getattr(M, "ULT_ODD", [None])[0]:   # aceitou a odd nova (ainda acima da justa)
                odd = M.ULT_ODD[0]
                msg2 = f"odd mudou e aceitei a nova @{odd} · " + msg2
            if not ok and "contei como feita" in msg2:
                ok = True
                # 23/12 (Sergipe/Balikesirspor: não confirmou, o saldo caiu e VOLTOU = a casa recusou): confere o saldo por até
                # 90 s; se voltar ao de antes, não entrou
                if saldo is not None:
                    for _ in range(9):
                        await page.wait_for_timeout(10000)
                        try:
                            await page.reload(wait_until="domcontentloaded", timeout=30000)
                            await page.wait_for_timeout(3000)
                        except Exception:
                            pass
                        s2 = await M.saldo(page)
                        if s2 is not None and s2 > saldo - valor * 0.5:
                            ok, msg2 = False, f"a {NOME_CASA[cs]} não aceitou a aposta (o saldo voltou para R$ {s2:.2f}) — NÃO entrou"
                            break
            if not ok and cs == "cocobet" and saldo is not None and "SALDO" not in msg2:
                # 23/12 (Tondela/Waterhouse: "não consegui aceitar" mas a aposta ENTROU 2x, a 2,65 e 2,64): antes de dizer que não
                # apostou, confere o saldo; se caiu o valor da aposta, entrou (com a odd que a casa mostrou)
                for _ in range(3):
                    await page.wait_for_timeout(5000)
                    try:
                        await page.reload(wait_until="domcontentloaded", timeout=30000)
                        await page.wait_for_timeout(3000)
                    except Exception:
                        pass
                    s2 = await M.saldo(page)
                    if s2 is not None:
                        EV.SALDOS[cs] = (round(s2, 2), time.time())
                    if s2 is not None and s2 <= saldo - valor * 0.5:
                        mo = re.search(r"para ([\d.]+)", msg2)
                        if mo:
                            odd = float(mo.group(1))
                        ok, msg2 = True, f"a CocoBet aceitou (o saldo caiu para R$ {s2:.2f}) · odd {odd}"
                        break
            res = (f"✅ {txt_valor} @ {odd} · " if ok else "❌ ") + msg2
            if not ok:
                await M.limpar(page)
        else:
            await M.limpar(page)
            res = "❌ " + msg
    if ok and real:
        try:
            nome_ped = await asyncio.to_thread(track_link._marcar, {"u": config.TRACK_USUARIO, "ev_id": ("coco:" if cs == "cocobet" else "bota:") + chave, "quando": time.time(),
                "nova": {"jogo": t["jogo"], "mercado": NOME_CASA[cs], "aposta": t["pick"], "odd": odd, "valor": (f"US$ {valor:.2f}" if em_usd else f"R$ {brl:.2f}"),
                         "casa": NOME_CASA[cs], "tipster": nome}})
            r = await asyncio.to_thread(track_link._resultado, nome_ped, 90)
            res += f"\n📒 Track: aposta {r['resultado']}" if r and "erro" not in r else "\n⚠️ o Track não confirmou: confira/planilhe"
        except Exception as e:
            res += f"\n⚠️ NÃO consegui planilhar no Track ({e})"
        # 23/12 (dono: "sempre que pegar ... dê LIKE na aposta"): anota o post (o aguas_like.py da Cúpula não cria outra
        # aposta com esse 👍) e curte pela conta do dono
        try:
            cur = PASTA / "coco_curtidas.json"
            try:
                d = json.loads(cur.read_text(encoding="utf-8"))
            except Exception:
                d = {}
            corte = time.time() - 5 * 86400
            d = {k: v for k, v in d.items() if v > corte}
            d[f"{canal}:{post['id']}"] = time.time()
            cur.write_text(json.dumps(d), encoding="utf-8")
            peer = await bot.client.get_input_entity(canal)
            await bot.curtir(int(post["id"]), peer)
            res += "\n👍 curti a tip"
        except Exception as e:
            res += f"\n⚠️ não consegui dar o 👍 na tip ({e!r})"[:160]
    if ok and real:   # 23/12 (dono: "sempre me mostrar o saldo das casas ao apostar, em TODAS")
        try:
            antes = saldo
            depois = None
            for _ in range(3):
                await page.wait_for_timeout(2500)
                depois = await M.saldo(page)
                if depois is not None and (antes is None or depois < antes - 0.005):
                    break
            if depois is None or (antes is not None and depois >= antes - 0.005):
                depois = round(antes - valor, 2) if antes is not None and not em_usd else depois
            if depois is not None:
                res += f"\n🏦 Saldo {NOME_CASA[cs]}: R$ {depois:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            pass
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | {'COCO' if cs == 'cocobet' else 'BOTA'} {modo(cs)} | {nome} | {t['jogo']} | {t['pick']} | odd {t['odd']} justa {t['justa']} | {res}\n".replace("\n📒", " 📒"))
    except Exception:
        pass
    await bot.avisar(cab + "\n" + res, html=True)


async def _js_seguro(f, js):
    try:
        return await f.evaluate(js)
    except Exception as e:
        return repr(e)[:80]


async def checar(bot):
    """23/12: o Claude deixa coco_checar.json (seleções) e o robô monta o bilhete na aba dele, SEM apostar, e conta o que viu."""
    arq = PASTA / "coco_checar.json"
    if not arq.exists():
        return
    try:
        pedido = json.loads(arq.read_text(encoding="utf-8"))
    finally:
        arq.unlink()
    if isinstance(pedido, dict) and pedido.get("ls") and not pedido.get("cookies"):
        pedido["cookies"] = []   # só o armazenamento local (o login da CocoBet fica lá também)
    if isinstance(pedido, dict) and (pedido.get("cookies") or pedido.get("ls")):   # 24/12: login feito pelo DONO no Chrome dele (o reCAPTCHA recusa o
        # navegador do robô: INVALID_V3_CODE) -> os cookies exportados dele entram no navegador principal, sem reiniciar
        r = {}
        try:
            ctx = bot.contextos.get(CONTA) or await bot.abrir_navegador(CONTA)
            mapa = {"no_restriction": "None", "unspecified": "Lax", "lax": "Lax", "strict": "Strict", "none": "None"}
            cs = []
            for c in pedido["cookies"]:
                x = {"name": c["name"], "value": c["value"], "domain": c["domain"], "path": c.get("path") or "/",
                     "secure": bool(c.get("secure")), "httpOnly": bool(c.get("httpOnly"))}
                ss = str(c.get("sameSite") or "").lower()
                if ss in mapa:
                    x["sameSite"] = mapa[ss]
                exp = c.get("expirationDate") or c.get("expires")
                if exp and float(exp) > 0:
                    x["expires"] = float(exp)
                cs.append(x)
            if cs:
                await ctx.add_cookies(cs)
            r["cookies"] = len(cs)
            async with bot.travas_conta.setdefault((CONTA, "cocobet"), asyncio.Lock()):
                pg = await bot.obter_pagina(CONTA, "cocobet")
                await pg.goto("https://cocobet.win/br/sportsbook", wait_until="domcontentloaded", timeout=40000)
                if pedido.get("ls"):   # localStorage do Chrome do dono (copy(JSON.stringify(localStorage)) no console)
                    kv = pedido["ls"] if isinstance(pedido["ls"], dict) else json.loads(pedido["ls"])
                    await pg.evaluate("kv=>{for(const k in kv) localStorage.setItem(k, kv[k])}", kv)
                    r["ls"] = len(kv)
                    await pg.reload(wait_until="domcontentloaded", timeout=40000)
                await pg.wait_for_timeout(8000)
                r["logado"] = await CB.logado(pg)
                r["saldo"] = await CB.saldo(pg)
        except Exception as e:
            r["erro"] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("p1win_teste"):   # 29/12: tip da 1win do Padovan/Lemos — monta e LIMPA (nunca aposta)
        import tips_1win
        try:
            res = await tips_1win.teste(bot, pedido["p1win_teste"])
        except Exception as e:
            res = {"erro": repr(e)[:400]}
        (PASTA / "coco_checar_res.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("ivi_teste"):   # 23/12: monta o bilhete da Ivibet e confere SEM apostar (diagnóstico)
        from casas import ivibet as IV
        it = pedido["ivi_teste"]
        res = {}
        async with bot.travas_conta.setdefault((EV.CONTA, "ivibet"), asyncio.Lock()):
            pg = await bot.obter_pagina(EV.CONTA, "ivibet")
            try:
                r = await IV.montar(pg, it, lambda o: round(EV.unidades_bilhete(o, it["justa"]) * EV.unidade(it), 2), it["justa"] * 1.02)
                res["montar"] = [str(x) for x in r]
                res["bilhete"] = (await pg.evaluate(IV.BILHETE))[:2500]
            except Exception as e:
                res["erro"] = repr(e)[:400]
            try:
                await IV.limpar(pg)
            except Exception as e:
                res["limpar"] = repr(e)[:200]
        (PASTA / "coco_checar_res.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("refazer"):   # 23/12: tenta de novo tips que falharam (a odd ainda é conferida)
        posts = json.loads(ARQ_POSTS.read_text(encoding="utf-8"))
        r = {}
        for k in pedido["refazer"]:
            p = posts.get(k)
            t = ler(p.get("texto") or "") if p else None
            if not t or t.get("esperar"):
                r[k] = "não li"; continue
            try:
                await tratar(bot, k, p["canal"], p, t)
                r[k] = "tratada"
            except Exception as e:
                r[k] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("saldos_tudo"):   # 23/12 (dono): saldo de todas as casas automáticas
        r = {}
        try:
            await bot.saldos()   # 99play/Velvet/Betaro/Betou/BR365 de todas as contas -> privado + Track
            r["robo"] = "ok"
        except Exception as e:
            r["robo"] = repr(e)
        from casas import ivibet as IV
        for casa, mod, url in (("cocobet", CB, "https://cocobet.win/br/sportsbook"), ("botaficha", BF, "https://botaficha.bet/"),
                               ("ivibet", None, "https://ivibet.com/")):
            try:
                async with bot.travas_conta.setdefault((CONTA, casa), asyncio.Lock()):
                    pg = await bot.obter_pagina(CONTA, casa)
                    if casa == "ivibet":
                        pg = await pg.context.new_page()
                        try:
                            await pg.goto(url, wait_until="domcontentloaded", timeout=40000)
                            await pg.wait_for_timeout(8000)
                            r[casa + "_txt"] = (await pg.evaluate("document.body.innerText"))[:1500]
                        finally:
                            await pg.close()
                        r[casa] = IV.ULT_SALDO
                        continue
                    await pg.goto(url, wait_until="domcontentloaded", timeout=40000)
                    await pg.wait_for_timeout(8000)
                    r[casa] = await mod.saldo(pg)
            except Exception as e:
                r[casa] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        return
    page = await bot.obter_pagina(CONTA, "cocobet")
    if isinstance(pedido, dict) and pedido.get("at_login"):   # 25/12: entra de novo no AutoTracker (token novo) na hora
        import at_login
        r = {}
        try:
            t = await at_login.renovar(bot, forcar=True)
            r = {"ok": bool(t), "exp": at_login.exp(t) if t else None}
        except Exception as e:
            r["erro"] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("abrir"):   # 24/12: abre a casa na aba da conta principal (o dono loga pela tela)
        r = {}
        try:
            pg = await bot.obter_pagina(CONTA, pedido["abrir"])
            await pg.goto(pedido["url"], wait_until="domcontentloaded", timeout=40000)
            await pg.bring_to_front()
            r["ok"] = pg.url
        except Exception as e:
            r["erro"] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("saldos"):   # 24/12: teste do aviso de saldos (manda no privado)
        try:
            await bot.saldos()
            r = {"ok": True}
        except Exception as e:
            r = {"erro": repr(e)}
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("br365_teste"):   # 28/12: BR365 — acha a tip, monta, põe o valor e LIMPA (nunca aposta)
        q = pedido["br365_teste"]
        r = {}
        try:
            from casas import br365 as B3
            g = await bot.obter_pagina(CONTA, "br365")
            async with bot.travas_conta.setdefault((CONTA, "br365"), asyncio.Lock()):
                ok, msg, odd = await B3.abrir(g, q["jogo"], q["pick"])
                r.update(ok=ok, msg=msg, odd=odd)
                if ok and q.get("valor"):
                    r["valor_ok"] = await B3.por_valor(g, float(q["valor"]))
                r["limpou"] = await B3.limpar(g)
        except Exception as e:
            r["erro"] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("copa_teste"):   # 26/12: CopaWin/Bullsw — monta o bilhete, põe o valor e LIMPA (nunca aposta)
        q = pedido["copa_teste"]
        r = {}
        try:
            import importlib
            M = importlib.import_module("casas." + q.get("casa", "copawin"))
            ctx = bot.contextos.get(q.get("conta", "copawin")) or await bot.abrir_navegador(q.get("conta", "copawin"))
            g = await ctx.new_page()
            try:
                ok, msg, odd, info, odd_pag = await M.abrir(g, q["url"])
                r.update(ok=ok, msg=msg, odd=odd, odd_pag=odd_pag, saldo=info.get("saldo"), itens=info.get("itens"))
                if ok and q.get("valor"):
                    r["valor_ok"] = await M.por_valor(g, float(q["valor"]))
                    i2 = await M.ler(g)
                    r["texto"] = (i2.get("texto") or "")[:500]
                await M.limpar(g)
                r["itens_depois"] = (await M.ler(g)).get("itens")
            finally:
                await g.close()
        except Exception as e:
            r["erro"] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("pagina_js"):   # diagnóstico (só leitura): abre a página numa aba nova e roda um JS
        q = pedido["pagina_js"]
        r = {}
        try:
            cta = q.get("conta") or CONTA   # 26/12: "conta" escolhe o navegador (ex.: bullsw, logado) — continua só leitura
            ctx = bot.contextos.get(cta) or await bot.abrir_navegador(cta)
            g = await ctx.new_page()
            try:
                await g.goto(q["url"], wait_until="domcontentloaded", timeout=40000)
                await g.wait_for_timeout(q.get("espera", 8000))
                r["res"] = await g.evaluate(q["js"])
                r["frames"] = []
                for fr in g.frames[1:]:
                    try:
                        r["frames"].append({"url": fr.url[:120], "res": await fr.evaluate(q["js"])})
                    except Exception as e:
                        r["frames"].append({"url": fr.url[:120], "erro": repr(e)[:100]})
            finally:
                await g.close()
        except Exception as e:
            r["erro"] = repr(e)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("tg_bots"):   # diagnóstico: nomes das conversas com bots
        r = []
        async for d in bot.client.iter_dialogs(limit=600):
            if getattr(d.entity, "bot", False):
                r.append(f"{d.name} @{getattr(d.entity, 'username', '')}")
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("tg_busca"):   # diagnóstico (só leitura): conversas com esse nome e as últimas msgs
        r = {}
        async for d in bot.client.iter_dialogs(limit=400):
            if pedido["tg_busca"].lower() in (d.name or "").lower() or pedido["tg_busca"].lower() in (getattr(d.entity, "username", "") or "").lower():
                msgs = []
                async for m in bot.client.iter_messages(d.entity, limit=pedido.get("n", 6)):
                    bts = [[(b.text, getattr(b, "url", None)) for b in row.buttons] for row in (m.reply_markup.rows if m.reply_markup and hasattr(m.reply_markup, "rows") else [])]
                    msgs.append({"data": str(m.date), "eu": m.out, "texto": (m.message or "")[:pedido.get("max", 400)], "botoes": bts})
                r[f"{d.name} @{getattr(d.entity, 'username', '')} {d.id}"] = msgs
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("canais"):   # confere se a conta acha os canais (para o 👍)
        r = {}
        for c in pedido["canais"]:
            try:
                r[str(c)] = repr(await bot.client.get_input_entity(int(c)))[:80]
            except Exception as e:
                r[str(c)] = "ERRO " + repr(e)[:100]
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("bota"):   # monta na BotaFicha SEM apostar
        pb = await bot.obter_pagina(CONTA, "botaficha")
        async with bot.travas_conta.setdefault((CONTA, "botaficha"), asyncio.Lock()):
            for x in pedido["bota"]:
                if len(x) > 2:   # [evento, seleção, super odd]
                    BF.SUPER[(str(x[0]), str(x[1]))] = str(x[2])
            ok, msg, odd = await BF.montar(pb, [(str(x[0]), str(x[1])) for x in pedido["bota"]])
            r = {"ok": ok, "odd": odd, "logado": await BF.logado(pb), "saldo": await BF.saldo(pb), "slip": msg[:700], "itens": len(await BF.itens(pb))}
            if ok:
                r["valor_ok"] = await BF.por_valor(pb, 5.0)
                r["slip2"] = (await BF.texto_slip(pb))[:700]
                r["botao"] = []   # 30/12: estado do Confirmar (o site novo desliga enquanto confere o preço) — só olha, não clica
                for _ in range(15):
                    r["botao"].append(await pb.evaluate("()=>{const b=document.querySelector('#sbo-cupom-confirmar');return b?[b.disabled,b.getAttribute('data-carregando'),(document.querySelector('#sbo-cupom-espera')||{}).hidden]:null}"))
                    await pb.wait_for_timeout(1000)
            await pb.screenshot(path=str(PASTA / "coco_checar.png"))
            r["limpo"] = await BF.limpar(pb)
        (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and "cocobet" not in page.url:
        await page.goto("https://cocobet.win/br/sportsbook", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(8000)
    if isinstance(pedido, dict) and pedido.get("js"):   # só leitura, para eu ver a página (diagnóstico)
        (PASTA / "coco_checar_res.json").write_text(json.dumps({"js": [await _js_seguro(f, pedido["js"]) for f in page.frames], "quadros": [f.url[:80] for f in page.frames]}, ensure_ascii=False), encoding="utf-8")
        return
    if isinstance(pedido, dict) and pedido.get("tirar"):   # só tira essas seleções do bilhete (não mexe no resto)
        if "cocobet" not in page.url:
            await page.goto("https://cocobet.win/br/sportsbook", wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(7000)
        n = 0
        for _ in range(4):
            k = await ((await CB.quadro(page)) or page).evaluate(CB.JS_TIRAR, pedido["tirar"])
            n += k
            await page.wait_for_timeout(1200)
            if not k:
                break
        await page.screenshot(path=str(PASTA / "coco_checar.png"))
        (PASTA / "coco_checar_res.json").write_text(json.dumps({"tirei": n, "slip_txt": (await CB.texto_slip(page))[:800]}, ensure_ascii=False), encoding="utf-8")
        return
    sels = [tuple(x) for x in pedido]
    async with bot.travas_conta.setdefault((CONTA, "cocobet"), asyncio.Lock()):
        ok, msg, odd = await CB.montar(page, sels)
        r = {"ok": ok, "odd": odd, "logado": await CB.logado(page), "saldo": await CB.saldo(page), "slip": msg[:600],
             "slip_txt": (await CB.texto_slip(page))[:800], "topo": (await page.evaluate("document.body.innerText.slice(0,300)"))}
        await page.screenshot(path=str(PASTA / "coco_checar.png"))
        if ok:
            r["valor_ok"] = await CB.por_valor(page, 5.0)
            r["slip2"] = (await CB.texto_slip(page))[:600]
        await CB.limpar(page)   # 24/12: era M.limpar (NameError: o diagnóstico nunca respondia)
    (PASTA / "coco_checar_res.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")


async def refazer(bot, chave):
    """23/12 (dono: "faz eu poder responder essa mensagem com 'coloquei saldo' e ele tentar de novo pegar a bet"):
    o dono responde no AUTOMAÇÃO o aviso de saldo insuficiente; tenta a mesma tip de novo (a odd e a justa são conferidas
    de novo no tratar, e a conta continua só a principal)."""
    posts = json.loads(ARQ_POSTS.read_text(encoding="utf-8"))
    p = posts.get(chave)
    t = ler(p.get("texto") or "") if p else None
    if not p or not t:
        return await bot.avisar(f"⚠️ Não achei a tip {chave} para tentar de novo.")
    if t.get("esperar"):
        return await bot.avisar(f"⚠️ A tip {_link_post(p['canal'], p['id'])} está sem o link da casa (o ABRIR TIP não foi lido). "
                                f"Tente de novo em alguns minutos.")
    ja, _ = _original_pega({"ref": chave}, t)   # nunca 2x a mesma tip
    if ja:
        return await bot.avisar(f"☑️ Essa tip já está no Track ({_link_post(p['canal'], p['id'])}) — não aposto de novo.")
    await bot.avisar(f"🔁 Tentando de novo a tip {_link_post(p['canal'], p['id'])}")
    await tratar(bot, chave, p["canal"], p, t)


# 24/12 (dono: "de novo o erro da cocobet"): o login da CocoBet caía e só se descobria quando uma tip falhava (madrugada
# inteira perdida). Agora, a cada 10 min (só com a casa livre, sem aposta rolando), abre a página da casa: mantém a sessão
# viva e, se caiu, avisa UMA vez no AUTOMAÇÃO para o dono entrar pela tela; avisa de novo quando voltar.
VIGIA_LOGIN_S = 10 * 60
_login_ok = {}


ARQ_HIST = Path("/opt/cupula/coco_historico.json")   # 28/12: lido pelo Track (track_print._coco_pela_casa) para liquidar


ARQ_HIST_IVI = Path("/opt/cupula/ivi_historico.json")   # 29/12: idem para a Ivibet
ARQ_HIST_BF = Path("/opt/cupula/bf_historico.json")   # 29/12: idem para a Bota Ficha (track_print._casa_pela_casa)


async def _guardar_hist(page, mod=None, arq=None):
    mod, arq = mod or CB, arq or ARQ_HIST
    ARQ = arq
    try:
        h = await mod.historico(page)
        if not h:
            return
        try:
            velho = json.loads(ARQ.read_text(encoding="utf-8")).get("apostas", {})
        except Exception:
            velho = {}
        lim = (datetime.now() - timedelta(days=8)).isoformat()
        novo = {k: v for k, v in velho.items() if v.get("quando", "") >= lim}
        novo.update({x["id"]: x for x in h})
        tmp = ARQ.with_suffix(".tmp")
        tmp.write_text(json.dumps({"t": time.time(), "apostas": novo}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ARQ)
    except Exception as e:
        print(f"histórico {ARQ.name}:", repr(e)[:150])


async def vigia_login(bot):
    await asyncio.sleep(90)
    while True:
        for casa, mod, url in (("cocobet", CB, "https://cocobet.win/br/sportsbook"), ("botaficha", BF, "https://botaficha.bet/esportes")):
            if modo(casa) != "real":
                continue
            trava = bot.travas_conta.setdefault((CONTA, casa), asyncio.Lock())
            if trava.locked():
                continue   # aposta acontecendo: confere na próxima
            try:
                async with trava:
                    page = await bot.obter_pagina(CONTA, casa)
                    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
                    await page.wait_for_timeout(8000)
                    ok = await mod.logado(page)
                    if ok and casa == "cocobet":
                        await _guardar_hist(page)
                    elif ok and casa == "botaficha":
                        await _guardar_hist(page, BF, ARQ_HIST_BF)
            except Exception as e:
                print(f"vigia login {casa}:", repr(e)[:150])
                continue
            antes = _login_ok.get(casa)
            _login_ok[casa] = ok
            if not ok and antes is not False:
                await bot.avisar(f"🔑 {EMOJI[casa]} {NOME_CASA[casa]} da principal DESLOGOU — entre pela tela antes da próxima tip "
                                 "(enquanto isso as tips dela não entram)")
            elif ok and antes is False:
                await bot.avisar(f"✅ {EMOJI[casa]} {NOME_CASA[casa]} da principal logada de novo")
        # 29/12: histórico da Ivibet (Conta > Histórico de apostas) para o Track liquidar pelo que a casa deu
        trava = bot.travas_conta.setdefault((EV.CONTA, "ivibet"), asyncio.Lock())
        if not trava.locked():
            try:
                from casas import ivibet as IV
                async with trava:
                    await _guardar_hist(await bot.obter_pagina(EV.CONTA, "ivibet"), IV, ARQ_HIST_IVI)
            except Exception as e:
                print("histórico ivibet:", repr(e)[:150])
        await asyncio.sleep(VIGIA_LOGIN_S)


async def laco(bot):
    await asyncio.sleep(30)
    while True:
        try:   # 27/12: um pedido de diagnóstico num navegador travado (Bullsw) segurava as tips da CocoBet -> no máximo 120 s
            await asyncio.wait_for(checar(bot), 120)
        except Exception as e:
            (PASTA / "coco_checar_res.json").write_text(json.dumps({"erro": repr(e)}), encoding="utf-8")
        try:
            if bot.ligado and ARQ_POSTS.exists():
                posts = json.loads(ARQ_POSTS.read_text(encoding="utf-8"))
                est = _estado()
                if est is None:   # 1ª vez: o que já existe fica como visto
                    _salvar({k: time.time() for k in posts})
                    est = _estado() or {}
                agora = datetime.now(timezone.utc)
                for k, p in posts.items():
                    canal = p.get("canal")
                    if k in est or canal not in CANAIS:
                        continue
                    try:
                        idade = (agora - datetime.fromisoformat(p["data"])).total_seconds()
                    except Exception:
                        idade = 1e9
                    t = ler(p.get("texto") or "")
                    if t is None or idade > FRESCO:
                        est[k] = time.time(); _salvar(est)
                        continue
                    if t.get("esperar"):
                        if idade > ESPERA_ABRIR:
                            est[k] = time.time(); _salvar(est)
                            await bot.avisar(f"❌ 🥥 CocoBet/BotaFicha · {CANAIS[canal]}: não achei o link da tip em {_link_post(canal, p['id'])} — NÃO apostei")
                        continue
                    if rep := repetida_do_aguas(p, t, posts):
                        est[k] = time.time(); _salvar(est)
                        print(f"CocoBet ponte: {k} repete {rep} do Águas — não aposto de novo")
                        continue
                    if t.get("principal"):   # 26/12: tip da Bullsw/CopaWin/1win com ALT nossa -> espera a principal terminar
                        pr = principal_de(k)
                        if pr is None and idade < ESPERA_PRINCIPAL:
                            continue
                        if pr and pr.get("apostou"):
                            est[k] = time.time(); _salvar(est)
                            print(f"CocoBet ponte: {k} a {pr['casa']} já apostou — não vou na ALT")
                            continue
                        t["nota_principal"] = (f"\n🔁 A {pr['casa']} não apostou ({pr['res'].lstrip('❌ ').strip()[:70]}) → fui na ALT"
                                               if pr else f"\n🔁 A {t['principal']} não respondeu em {ESPERA_PRINCIPAL // 60} min → fui na ALT")
                    chave_sels = ("alt:" + k + ":" if t["sels"] == [("alt", "alt")] else "") + "sels:" + t.get("casa", "cocobet") + ":" + ",".join(sorted(f"{j}-{o}" for j, o in t["sels"]))
                    if chave_sels in est:   # a mesma aposta já veio (ex.: MyStake e CocoBet do mesmo jogo)
                        est[k] = time.time(); _salvar(est)
                        continue
                    est[k] = est[chave_sels] = time.time(); _salvar(est)   # antes de apostar: nunca tenta duas vezes
                    # 30/12 (dono: "não pode ter fila"): cada tip numa tarefa própria — a da Bota Ficha não espera a da CocoBet
                    # terminar (o _tratar já trava por casa: duas tips na MESMA casa ainda vão uma depois da outra)
                    tf = asyncio.create_task(_tratar_bg(bot, k, canal, p, t))
                    bot.tarefas.add(tf); tf.add_done_callback(bot.tarefas.discard)
        except Exception as e:
            print("CocoBet ponte:", repr(e))
        await asyncio.sleep(5)
