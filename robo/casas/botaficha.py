"""23/12 (dono): BotaFicha (botaficha.bet) — tips do Águas Profundas e do Caçador Futebol, conta principal (só tem uma).

O link da tip traz "#peixe=f.<base64>" = [{"so":..,"s":["<selection-id>"],"e":"<evento-id>","o":<odd>}, ...] (extensão do Peixe).
Cada botão de odd do site tem data-selection-id / data-evento-id; a página do jogo é /esportes/odds/jogo/<evento-id>.
Clicar no botão põe a seleção no bilhete (guardado em localStorage "sbo_cupom_v1_bota_ficha"). Conta em REAL.
Mesma interface do casas/cocobet.py: montar, saldo, por_valor, limpar, apostar, logado, texto_slip."""
import base64
import json
import re
from urllib.parse import unquote

BASE = "https://botaficha.bet/esportes/odds/jogo/"
LS = "sbo_cupom_v1_bota_ficha"


def selecoes(link):
    """link da tip -> [(evento_id, selection_id), ...] ou []"""
    m = re.search(r"peixe=f\.([A-Za-z0-9_\-+/=]+)", unquote(link or ""))
    if not m:
        return []
    b = m.group(1).rstrip("=").replace("+", "-").replace("/", "_")
    try:
        arr = json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except Exception:
        return []
    out = []
    for x in arr if isinstance(arr, list) else []:
        for s in x.get("s") or []:
            if str(x.get("e", "")).isdigit() and str(s).isdigit():
                out.append((str(x["e"]), str(s)))
                if str(x.get("so") or "").isdigit():   # 23/12: SUPER ODD da casa ("so" = id da super odd)
                    SUPER[(str(x["e"]), str(s))] = str(x["so"])
    return out


# 23/12: tip de SUPER ODD (link com "so"): a odd turbinada só sai pelo botão da vitrine /esportes/odds
# (data-super-odd-id); o botão normal do jogo dá a odd comum (Dubai x Panathinaikos: 1,85 em vez de 2,02).
SUPER = {}



async def _ir(page, url):
    """29/12 (tip 8208, 11:10: "Page.goto: Timeout 40000ms" na Bota Ficha enquanto o navegador inteiro travou — todos os
    saldos deram Timeout no mesmo minuto): tenta abrir de novo uma vez antes de desistir da tip."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    except Exception as e:
        if "Timeout" not in repr(e):
            raise
        await page.wait_for_timeout(3000)
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)

async def _clicar(page, seletor):
    """Clica no botão; se estiver numa aba fechada (ex.: 1º tempo em "Tempos"), abre "Todos" e tenta de novo."""
    bt = page.locator(seletor).first
    await bt.wait_for(state="attached", timeout=15000)
    try:
        await bt.scroll_into_view_if_needed(timeout=4000)
        await bt.click(timeout=5000)
        return
    except Exception:
        pass
    try:
        await page.get_by_text(re.compile(r"^\s*Todos\s*$")).first.click(timeout=4000)
        await page.wait_for_timeout(1500)
        bt = page.locator(seletor).first
        await bt.scroll_into_view_if_needed(timeout=4000)
        await bt.click(timeout=5000)
        return
    except Exception:
        pass
    await bt.evaluate("e => e.click()")


def _num(s):
    s = (s or "").strip().rstrip(".,")
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


# painel do bilhete: o menor bloco que tem "Bilhete" e "Confirmar aposta"
JS_SLIP = r"""()=>{const h=[...document.querySelectorAll('div,section,aside,form')].filter(e=>{const t=e.innerText||'';
return /Bilhete/.test(t)&&/Confirmar aposta/i.test(t)&&t.length<4000});
const el=h.sort((a,b)=>a.innerText.length-b.innerText.length)[0]; return el?el.innerText:''}"""


async def texto_slip(page):
    try:
        return await page.evaluate(JS_SLIP)
    except Exception:
        return ""


async def itens(page):
    try:
        d = json.loads(await page.evaluate(f"localStorage.getItem('{LS}')") or "{}")
        return d.get("itens") or []
    except Exception:
        return []


async def logado(page):
    try:
        topo = await page.evaluate("document.body.innerText.slice(0,600)")
    except Exception:
        return False
    return "SALDO" in topo.upper() and not re.search(r"(?m)^\s*(Entrar|Cadastr)", topo)


async def saldo(page):
    try:
        topo = await page.evaluate("document.body.innerText.slice(0,600)")
    except Exception:
        return None
    m = re.search(r"SALDO\s*R\$\s*([\d.,]+)", topo, re.I)
    return _num(m.group(1)) if m else None


async def limpar(page):
    """esvazia o bilhete (localStorage) e recarrega a página."""
    try:
        await page.evaluate(f"""()=>{{const k='{LS}';let d={{}};try{{d=JSON.parse(localStorage.getItem(k)||'{{}}')}}catch(e){{}}
            d.itens=[];d.guardados=null;d.turbo=null;delete d.conferir;d.referencia=crypto.randomUUID();localStorage.setItem(k,JSON.stringify(d))}}""")
        await page.reload(wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(3000)
    except Exception:
        return False
    return not await itens(page)


def _odd_total(t):
    m = re.search(r"Bilhete\s*·\s*\d+\s*\n\s*Odd[^\n]*\n\s*([\d.,]+)", t) or re.search(r"(?m)^\s*Odd[^\n]*\n\s*([\d.,]+)", t)
    return _num(m.group(1)) if m else None


async def montar(page, sels):
    """Põe as seleções no bilhete. Devolve (ok, msg, odd_total)."""
    await _ir(page, BASE + sels[0][0])
    await page.wait_for_timeout(4000)
    if not await logado(page):
        return False, "BotaFicha da principal não está logada", None
    if await itens(page) and not await limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", None
    if not await itens(page):   # referência nova a cada aposta (a casa recusa referência repetida sem registrar)
        try:
            await page.evaluate(f"""()=>{{const k='{LS}';let d={{}};try{{d=JSON.parse(localStorage.getItem(k)||'{{}}')}}catch(e){{}}
                d.itens=[];delete d.conferir;d.referencia=crypto.randomUUID();localStorage.setItem(k,JSON.stringify(d))}}""")
            await page.reload(wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(2500)
        except Exception:
            pass
    try:   # aviso "Ative os avisos" tapa o bilhete
        await page.get_by_text(re.compile(r"^\s*Agora n[ãa]o\s*$")).first.click(timeout=1500)
    except Exception:
        pass
    for i, (ev, sid) in enumerate(sels, 1):
        so = SUPER.get((ev, sid))
        if so:
            await _ir(page, "https://botaficha.bet/esportes/odds")
            await page.wait_for_timeout(2500)
        elif i > 1 or ev != sels[0][0]:
            await _ir(page, BASE + ev)
        try:
            await _clicar(page, f'button[data-super-odd-id="{so}"]' if so else f'button[data-selection-id="{sid}"]')
        except Exception:
            if so:
                return False, f"a SUPER ODD {so} não está mais na vitrine da Bota Ficha (encerrou/esgotou?)", None
            return False, f"não achei a seleção {sid} na página do jogo {ev} (mercado fechou/suspenso?)", None
        for _ in range(20):
            await page.wait_for_timeout(400)
            if len(await itens(page)) >= i:
                break
    if len(await itens(page)) != len(sels):
        return False, f"o bilhete ficou com {len(await itens(page))} seleções, a tip tem {len(sels)}", None
    if len(sels) > 1:
        try:
            await page.get_by_text(re.compile(r"^\s*M[úu]ltipla\s*$")).first.click(timeout=5000)
            await page.wait_for_timeout(1200)
        except Exception:
            return False, "não consegui trocar o bilhete para Múltipla", None
    await page.wait_for_timeout(1000)
    t = await texto_slip(page)
    its = await itens(page)
    if any(x.get("suspensa") for x in its):
        return False, "seleção suspensa no bilhete", None
    odd = _odd_total(t)
    prod = 1.0
    for x in its:
        prod *= float(x.get("odd") or 0)
    if not odd:
        return False, "não li a odd do bilhete", None
    if len(sels) > 1 and abs(odd - prod) > 0.03 * prod:
        return False, f"odd do bilhete {odd} não bate com o produto das seleções {prod:.2f} (não virou múltipla?)", odd
    return True, t, odd


def maximo(t):
    m = re.search(r"Aposta m[áa]xima neste bilhete:\s*R\$\s*([\d.,]+)", t or "", re.I)
    return _num(m.group(1)) if m else None


async def por_valor(page, valor):
    """Escreve o valor (R$) no campo do bilhete e confere."""
    alvo = None
    for inp in await page.locator("input:not([type=radio]):not([type=checkbox]):not([type=hidden]):not([type=search])").all():
        try:
            b = await inp.bounding_box()
            if b and b["x"] > 1300 and b["y"] > 300 and await inp.is_visible():
                alvo = inp
        except Exception:
            pass
    if alvo is None:
        return False
    await alvo.click()
    await alvo.fill("")
    await alvo.type(f"{valor:.2f}".replace(".", ","), delay=40)
    await page.wait_for_timeout(900)
    t = await texto_slip(page)
    m = re.search(r"Retorno potencial\s*\n?\s*R\$\s*([\d.,]+)", t)
    odd = _odd_total(t) or 0
    v = (await alvo.input_value())
    print(f"BotaFicha: campo valor = {v!r} · retorno {m.group(1) if m else '?'} (queria {valor:.2f} @ {odd})")
    if m and odd:
        return abs(_num(m.group(1)) - valor * odd) <= max(0.05, 0.01 * valor * odd)
    return abs(_num(re.sub(r"[^\d.,]", "", v)) - valor) < 0.011


async def abertas(ctx):
    """Nº de apostas "Em aberto" na conta (outra aba do mesmo navegador; não mexe no bilhete). None = não li."""
    g = await ctx.new_page()
    try:
        await g.goto("https://botaficha.bet/esportes/odds/minhas-apostas?aba=abertas", wait_until="domcontentloaded", timeout=30000)
        for _ in range(30):
            await g.wait_for_timeout(500)
            t = await g.evaluate("document.body.innerText")
            m = re.search(r"Em aberto\s*\n\s*(\d+)", t)
            if m:
                return int(m.group(1))
            if re.search(r"Em aberto\s*\n\s*Resolvidas", t):
                return 0
        return None
    except Exception:
        return None
    finally:
        try:
            await g.close()
        except Exception:
            pass


async def apostar(page):
    """Clica em Confirmar aposta e espera a BotaFicha responder. (ok, msg)
    29/12 (dono: "pq tem tantas apostas na botaficha no meu tracker e na casa só tem 1"): a tela da casa esvaziava o bilhete
    e até baixava o saldo, mas o servidor NÃO registrava (16 apostas fantasmas) -> só vale se o nº de "Em aberto" subir."""
    antes = await abertas(page.context)
    ok, msg = await _apostar(page)
    if not ok:
        return ok, msg
    depois = None
    for _ in range(4):
        depois = await abertas(page.context)
        if antes is not None and depois is not None and depois > antes:
            return True, msg + f" (conferida em Minhas apostas: {depois} em aberto)"
        await page.wait_for_timeout(2500)
    if antes is None or depois is None:
        return False, "cliquei em Confirmar, mas NÃO consegui conferir em Minhas apostas — CONFIRA NA CASA (não contei como feita)"
    try:
        aviso = re.sub(r"\s+", " ", await page.evaluate("()=>{const m=document.querySelector('#sbo-cupom-msg,[id*=cupom-msg],[class*=cupom-msg]');return m?m.innerText:''}") or "")[:160]
    except Exception:
        aviso = ""
    return False, f"a BotaFicha NÃO registrou a aposta (Em aberto continuou {depois}) — NÃO entrou" + (f" | site: {aviso}" if aviso else "")


async def _apostar(page):
    # 30/12 (Waterhouse x Chapelton, "Locator.click: Timeout 6000ms ... #sbo-cupom-confirmar"): o site novo deixa o botão
    # #sbo-cupom-confirmar DESLIGADO (disabled, data-carregando) enquanto "confere o preço ao vivo" -> espera ele ligar
    # (até 25 s) e clica nele pelo id; se não ligar, não aposta e diz o que o bilhete mostra
    bt = page.locator("#sbo-cupom-confirmar")
    if await bt.count():
        for _ in range(50):
            if await bt.first.is_enabled() and (await bt.first.get_attribute("data-carregando") or "0") == "0":
                break
            await page.wait_for_timeout(500)
        else:
            try:
                aviso = re.sub(r"\s+", " ", await page.evaluate("()=>{const m=document.querySelector('#sbo-cupom-msg,[id*=cupom-msg],[class*=cupom-msg]');return m?m.innerText:''}") or "")[:120]
            except Exception:
                aviso = ""
            return False, "o botão Confirmar aposta da BotaFicha ficou desligado por 25 s (a casa conferindo o preço) — NÃO apostei" + (f" | site: {aviso}" if aviso else "")
        try:
            await bt.first.click(timeout=8000)
        except Exception as e:   # 30/12 11:31 (servidor pesado): botão ligado, mas o clique não saiu em 8 s (algo por cima/animação)
            if "Timeout" not in repr(e) or not await bt.first.is_enabled():
                raise
            print("BotaFicha: clique no Confirmar não saiu em 8 s — clico pelo próprio botão")
            await bt.first.evaluate("b => b.click()")
    else:
        try:
            await page.get_by_role("button", name=re.compile(r"Confirmar aposta", re.I)).first.click(timeout=6000)
        except Exception:
            await page.get_by_text(re.compile(r"^\s*Confirmar aposta\s*$", re.I)).first.click(timeout=6000)
    js_avisos = "[...document.querySelectorAll('[class*=toast],[class*=notif],[role=alert],[role=dialog],[class*=modal],[class*=sucesso],[class*=erro]')].map(e=>e.innerText).join(' ')"
    for _ in range(40):
        await page.wait_for_timeout(500)
        t = await texto_slip(page)
        try:
            corpo = t + " " + await page.evaluate(js_avisos)
        except Exception:
            corpo = t
        if re.search(r"saldo insuficiente|fundos insuficientes", corpo, re.I):
            return False, "💸 SALDO INSUFICIENTE — NÃO entrou"
        if re.search(r"aposta (foi )?(registrada|aceita|realizada|feita|confirmada)|bilhete (registrado|confirmado)|sucesso", corpo, re.I):
            return True, "aposta aceita"
        if not await itens(page):
            return True, "bilhete esvaziou depois do clique (aposta aceita)"
        m = re.search(r"(erro[^\n]{0,80}|limite[^\n]{0,80}|n[ãa]o (foi )?poss[íi]vel[^\n]{0,80}|odd mudou[^\n]{0,60}|suspens[^\n]{0,60})", corpo, re.I)
        if m and "Odd mudou até 5%" not in m.group(1):
            return False, f"a casa recusou: {m.group(1)[:90]}"
    return False, "cliquei em Confirmar aposta mas a BotaFicha não confirmou. CONFIRA NA CASA (contei como feita)."


# ---------------------------------------------------------------------------------------------------------------------
# 24/12 (dono: "em casos que tem ALTS ... e a gente tiver automatizado essa casa alternativa, pode pegar a aposta naquela
# casa"): tip de outra casa (ex.: Bullsw) com "ALTS: BotaFicha" -> acha o MESMO jogo (busca do site) e a MESMA seleção
# (data-mercado / data-rotulo / data-combo-chave dos botões) pelo texto do 📌 da tip.
import unicodedata

_GEN = {"club", "clube", "united", "city", "sporting", "athletic", "atletico", "deportivo", "real", "fc", "sc", "cf", "ac",
        "fk", "women", "feminino", "u19", "u20", "u21", "u23", "reserves", "ironi", "maccabi", "hapoel", "al"}


def _n(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()).strip()


def _fichas(nome):
    return {w for w in re.findall(r"[a-z0-9]{3,}", _n(nome)) if w not in _GEN}


def _parecido(a, b):
    fa, fb = _fichas(a), _fichas(b)
    if not fa or not fb:
        return 0
    comum = sum(1 for x in fa if any(x == y or (len(x) >= 5 and len(y) >= 5 and (x[:5] == y[:5])) for y in fb))
    return comum / min(len(fa), len(fb))


def _numero(s):
    m = re.search(r"([+-]?\d+(?:[.,]\d+)?)", s or "")
    return float(m.group(1).replace(",", ".")) if m else None


_MERC = [(r"^resultado final|^1x2|^vencedor da partida|^resultado$", "h2h"),
         (r"^handicap", "spreads"),
         (r"^total de gols do time|^gols do time", "tt"),
         (r"^total de gols|^gols( do jogo)?$|^total$", "totals"),
         (r"^total de escanteios|^escanteios", "corners"),
         (r"^ambas", "btts"),
         (r"nao sofre gol", "cs"),
         (r"^empate anula|sem empate", "h2h12"),
         (r"^chance dupla|^dupla chance", "dc")]


def _lado(txt, casa, fora):
    a, b = _parecido(txt, casa), _parecido(txt, fora)
    return "home" if a > b and a > 0 else "away" if b > a and b > 0 else None


def casar(botoes, jogo_tip, pick):
    """botoes: [{sid, ev, mercado, rotulo, chave, odd, evento}] de um jogo da BotaFicha; pick: "Sel - Mercado[ - 1º tempo]".
    -> (botão, None) ou (None, motivo)."""
    # 24/12: no basquete a BotaFicha usa "_h1" para o 1º QUARTO e "_tempo1" para o 1º tempo (Lakers x 76ers: spreads_h1 =
    # "Handicap no 1º quarto"). A chave passa a valer pelo NOME do mercado: quarto nunca casa; "1º tempo" = _h1.
    nb = []
    for b0 in botoes:
        b0 = dict(b0)
        mn, ch0 = _n(b0.get("mercado")), b0.get("chave") or ""
        if "quarto" in mn:
            # 28/12 (Raptors x Pelicans "Total — 3º quarto"): quarto vale pelo NOME ("Total de pontos no 3º quarto") -> _q3
            mq = re.search(r"\b([1-4])o quarto\b", mn)
            b0["chave"] = (re.sub(r"_(h1|h2|tempo1|tempo2|q\d)$", "", ch0) + f"_q{mq.group(1)}") if mq else ch0 + "#quarto"
        elif re.search(r"\b1o tempo\b", mn):
            b0["chave"] = re.sub(r"_(h1|tempo1)$", "", ch0) + "_h1"
        elif re.search(r"\b2o tempo\b", mn):
            b0["chave"] = re.sub(r"_(h2|tempo2)(_normal)?$", "", ch0) + "_h2"
        elif re.search(r"_(h1|h2|tempo1|tempo2|q\d)$", ch0):
            b0["chave"] = ch0 + "#?"   # período que o nome não confirma: não arrisca
        nb.append(b0)
    botoes = nb
    partes = [p.strip() for p in pick.split(" - ")]
    per = ""
    if len(partes) > 2 and re.match(r"^[12]\W*\s*tempo$|^[12]o tempo$", _n(partes[-1])):
        per = "_h1" if partes[-1].strip()[0] == "1" else "_h2"
        partes = partes[:-1]
    elif len(partes) > 2 and (mq := re.match(r"^([1-4])\W*\s*quarto$|^([1-4])o quarto$", _n(partes[-1]))):
        per = f"_q{mq.group(1) or mq.group(2)}"
        partes = partes[:-1]
    if len(partes) < 2:
        return None, f"não entendi o mercado da tip ({pick})"
    sel, merc = " - ".join(partes[:-1]), _n(partes[-1])
    fam = next((f for rx, f in _MERC if re.search(rx, merc)), None)
    if not fam:
        return None, f"mercado \"{partes[-1]}\" ainda não ensinado para a BotaFicha"
    ev_nome = (botoes[0].get("evento") or "") if botoes else ""
    bf_casa, _, bf_fora = ev_nome.partition(" x ")
    tc, _, tf = (jogo_tip or "").partition(" x ")
    nome_bf = {"home": bf_casa, "away": bf_fora}

    def lado_tip(txt):   # time citado na tip -> lado na BotaFicha (pelo nome na tip e pelo nome na BotaFicha)
        l1 = _lado(txt, tc, tf)
        l2 = _lado(txt, bf_casa, bf_fora)
        return l2 or l1

    s = _n(sel)
    ou = "over" if re.search(r"\b(mais|acima)\b", s) else "under" if re.search(r"\b(menos|abaixo)\b", s) else None
    linha = _numero(re.sub(r".*\b(?:mais|menos|acima|abaixo) de\b", "", s)) if ou else None

    def ou_de(rot):
        r = _n(rot)
        o = "over" if re.search(r"\b(mais|acima)\b", r) else "under" if re.search(r"\b(menos|abaixo)\b", r) else None
        return o, _numero(re.sub(r".*\b(?:mais|menos|acima|abaixo) de\b", "", r)) if o else None

    cands = []
    for b in botoes:
        ch, rot = b.get("chave") or "", b.get("rotulo") or ""
        if fam == "h2h" and ch == "h2h" + per:
            if (s == "empate" and _n(rot) == "empate") or (s != "empate" and _n(rot) != "empate" and lado_tip(sel) and
                                                         _n(rot) == _n(nome_bf[lado_tip(sel)])):
                cands.append(b)
        elif fam == "h2h12" and ch == "h2h12" + per and _n(rot) == _n(nome_bf.get(lado_tip(sel) or "", "#")):
            cands.append(b)
        elif fam == "spreads" and ch == "spreads" + per:
            m_t, m_r = re.search(r"\(([^)]*)\)", sel), re.search(r"\(([^)]*)\)", rot)
            if m_t and m_r and _numero(m_t.group(1)) is not None and _numero(m_r.group(1)) is not None \
                    and abs(_numero(m_t.group(1)) - _numero(m_r.group(1))) < 1e-9 and lado_tip(sel) \
                    and _n(rot.split("(")[0]) == _n(nome_bf[lado_tip(sel)]):
                cands.append(b)
        elif fam in ("totals", "corners") and ou:
            base = "totals" if fam == "totals" else "totals_corners"
            if ch in (base + per, base + "_asian" + per) and ou_de(rot) == (ou, linha):
                cands.append(b)
        elif fam == "tt" and ou:
            l = lado_tip(sel)
            if l and ch == f"totals_{l}{per}" and ou_de(rot) == (ou, linha):
                cands.append(b)
        elif fam == "btts" and ch == "btts" + per and _n(rot) in ("sim", "nao") and _n(rot) == ("sim" if re.search(r"\bsim\b", s) else "nao"):
            cands.append(b)
        elif fam == "cs" and not per:
            time_txt, _, resp = sel.rpartition(":")
            l = lado_tip(time_txt or sel)
            if l and ch == f"{l}_clean_sheet_yes_no" and _n(rot) == ("sim" if "sim" in _n(resp or sel) else "nao"):
                cands.append(b)
        elif fam == "dc" and ch == "double_chance" + per:
            def conj(t, nomes):
                out = set()
                for p in re.split(r"\s+ou\s+", t, flags=re.I):
                    out.add("draw" if _n(p) == "empate" else (_lado(p, *nomes) or "?"))
                return out
            if conj(sel, (tc, tf)) == conj(rot, (bf_casa, bf_fora)) and "?" not in conj(sel, (tc, tf)):
                cands.append(b)
    if not cands:
        return None, f"não achei \"{pick}\" na BotaFicha (o mercado/linha pode não existir lá)"
    sids = {b["sid"] for b in cands}
    if len(sids) > 1 and fam in ("totals", "corners"):   # 26/12 (CODM Meknès "Menos de 1.5"): o mesmo .5 no Total e no
        normal = [b for b in cands if "_asian" not in (b.get("chave") or "")]   # Total asiático -> fica com o Total normal
        if normal and linha is not None and linha % 1 == 0.5:
            cands, sids = normal, {b["sid"] for b in normal}
    if len(sids) > 1:
        return None, f"achei {len(sids)} seleções parecidas para \"{pick}\" na BotaFicha — não arrisquei"
    return cands[0], None


_JS_BOTOES = """() => [...document.querySelectorAll('button[data-selection-id]')].map(x => ({sid: x.dataset.selectionId,
    ev: x.dataset.eventoId, mercado: x.dataset.mercado, rotulo: x.dataset.rotulo, chave: x.dataset.comboChave,
    odd: parseFloat(x.dataset.odd), evento: x.dataset.evento}))"""


async def achar(page, jogo_tip, pick):
    """-> ((evento_id, selection_id), info) ou (None, motivo). Usa a busca do site (/esportes/odds/buscar?q=)."""
    tc, _, tf = (jogo_tip or "").partition(" x ")
    if not tf:
        return None, f"não entendi o jogo da tip ({jogo_tip})"
    if "botaficha.bet" not in (page.url or ""):
        await _ir(page, "https://botaficha.bet/esportes/odds")
        await page.wait_for_timeout(2500)
    melhor = None
    for t in (tc, tf):
        for termo in sorted(_fichas(t), key=len, reverse=True)[:2]:
            js = await page.evaluate("""async (q) => { const r = await fetch('/esportes/odds/buscar?q=' + encodeURIComponent(q),
                {headers: {'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest'}}); return r.ok ? await r.json() : {} }""", termo)
            for g in js.get("jogos") or []:
                c, f = (g.get("casa") or {}).get("nome", ""), (g.get("fora") or {}).get("nome", "")
                nota = max(min(_parecido(tc, c), _parecido(tf, f)), min(_parecido(tc, f), _parecido(tf, c)))
                if nota >= 0.5 and not g.get("ao_vivo") and (melhor is None or nota > melhor[0]):
                    melhor = (nota, g)
        if melhor and melhor[0] >= 0.99:
            break
    if not melhor:
        return None, f"não achei o jogo {jogo_tip} na BotaFicha"
    g = melhor[1]
    await _ir(page, BASE + str(g["id"]))
    await page.wait_for_timeout(3500)
    b, mot = casar(await page.evaluate(_JS_BOTOES), jogo_tip, pick)
    if not b:
        return None, mot
    return (str(b["ev"]), str(b["sid"])), f"{b['evento']} · {b['mercado']}: {b['rotulo']} @{b['odd']}"


# 29/12 (dono: "pode fazer ali na Betako, Bota Ficha e Ivibet" — liquidar pelo histórico da PRÓPRIA casa, como a CocoBet):
# Minhas apostas > Resolvidas. Só leitura. Cada aposta: id, quando (hora da aposta), status, valor, odd, retorno, sel, jogo.
URL_HIST = "https://botaficha.bet/esportes/odds/minhas-apostas?aba=encerradas"


def ler_hist(txt, hoje=None):
    from datetime import date
    hoje = hoje or date.today()
    out = []
    pad = re.compile(r"(Simples|M[úu]ltipla)\n[^\n]*?(\d{2})/(\d{2}), (\d{2}:\d{2})\n(.*?)\nValor\nR\$\s*([\d.,]+)\nOdd\n([\d.,]+)\n"
                     r"([^\n]+)\n([^\n]+)\nValidado em [^#\n]*#(\d+)", re.S)
    num = lambda x: float(x.replace(".", "").replace(",", ".")) if "," in x else float(x)
    for m in pad.finditer(txt or ""):
        tipo, dd, mm, hm, miolo, valor, odd, st, ret, bid = m.groups()
        try:
            d = date(hoje.year, int(mm), int(dd))
            if d > hoje:
                d = date(hoje.year - 1, int(mm), int(dd))
            r = 0.0 if ret.strip() in ("—", "-", "") else num(re.sub(r"[^\d.,]", "", ret))
            ls = [x.strip() for x in miolo.split("\n") if x.strip()]
            out.append(dict(id=bid, quando=f"{d.isoformat()}T{hm}", tipo=tipo, status=st.strip(), valor=num(valor), odd=num(odd),
                            retorno=r, sel=ls[1] if len(ls) > 1 else "", jogo=ls[5] if len(ls) > 5 else ""))
        except (ValueError, IndexError):
            continue
    return out


async def historico(page):
    await page.goto(URL_HIST, wait_until="domcontentloaded", timeout=40000)
    for _ in range(20):
        await page.wait_for_timeout(700)
        t = await page.evaluate("document.body.innerText")
        if "Validado em" in t or "Nenhuma aposta" in t:
            break
    return ler_hist(t)
