"""23/12 (dono): CocoBet — tips do Águas Profundas e do Caçador Futebol.
O link da tip (go.cocoaff.com/visit/?...landingPage=...cocobet.win/br/sportsbook/prematch/match/<jogo>?peixe=j<jogo>-<odd>,...
ou ?selectedOdds=<odd>) diz as seleções. A CocoBet põe a seleção no bilhete com ?selectedOdds=<odd> na página do jogo;
para múltipla, abre uma por vez (o bilhete junta e vai para "Vários"). Conta do dono em REAL (sem login a casa mostra dólar)."""
import re
from urllib.parse import unquote, urlsplit, parse_qs

BASE = "https://cocobet.win/br/sportsbook/prematch/match/"


def selecoes(link):
    """link da tip -> [(jogo, odd_id), ...] ou []"""
    u = unquote(unquote(link or ""))
    m = re.search(r"(?:cocobet|mystake)\.\w+/br/sportsbook/(?:prematch|live)/match/(\d+)[^\s]*", u)   # MyStake = clone: mesmos números
    if not m:
        return []
    alvo = m.group(0)
    q = parse_qs(urlsplit(alvo).query)
    if q.get("peixe"):
        out = []
        for x in q["peixe"][0].split(","):
            mm = re.fullmatch(r"j?(\d+)-(\d+)", x.strip())
            if mm:
                out.append((mm.group(1), mm.group(2)))
        if out:
            return out
    if q.get("selectedOdds"):
        return [(m.group(1), o) for o in q["selectedOdds"][0].split(",") if o.strip().isdigit()]
    return []


JS_SLIP = r"""()=>{const h=[...document.querySelectorAll('div,section,aside')].filter(e=>{const b=e.getBoundingClientRect();
return b.left>700&&b.width>230&&b.width<420&&/Ficha de apostas|Minhas Apostas/.test(e.innerText)&&/Fazer Aposta|Nenhuma aposta selecionada/.test(e.innerText)});
const el=h.sort((a,b)=>a.innerText.length-b.innerText.length)[0]; return el?el.innerText:''}"""

# 23/12: tira do bilhete só as seleções cujo jogo contém algum dos textos (clica no × da linha)
JS_TIRAR = r"""(nomes)=>{let n=0;const xs=[...document.querySelectorAll('button,span,i,svg,div')].filter(e=>{const b=e.getBoundingClientRect();
return b.left>1400&&b.width>0&&b.width<40&&b.height<40});
for(const x of xs){let c=x;for(let i=0;i<5&&c;i++){c=c.parentElement;if(c&&nomes.some(nm=>c.innerText.includes(nm))&&c.innerText.length<200){x.click();n++;break}}}
return n}"""


def _num(s):
    """'345.25', '1,234.56', '1.234,56', '3,53' -> float (o último separador é o decimal)."""
    s = (s or "").strip().rstrip(".,")
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


async def quadro(page):
    """23/12: logado, o sportsbook fica num iframe; acha o quadro que tem o bilhete (None = não achei)."""
    for fr in page.frames:
        try:
            if await fr.evaluate(JS_SLIP):
                return fr
        except Exception:
            pass
    return None


async def texto_slip(page):
    fr = await quadro(page)
    if fr is None:
        return ""
    try:
        return await fr.evaluate(JS_SLIP)
    except Exception:
        return ""


async def logado(page):
    try:
        topo = await page.evaluate("document.body.innerText.slice(0,400)")
    except Exception:
        return False
    return not re.search(r"(?m)^\s*Entrar\s*$", topo)


async def saldo(page):
    """Saldo no topo da página (conta em real: "R$  345.25"). None = não achei."""
    try:
        topo = await page.evaluate("document.body.innerText.slice(0,800)")
    except Exception:
        return None
    m = re.search(r"R\$\s*([\d.,]+)", topo)
    return _num(m.group(1)) if m else None


async def limpar(page):
    for _ in range(3):
        t = await texto_slip(page)
        if not t or "Nenhuma aposta selecionada" in t:
            return True
        try:
            await ((await quadro(page)) or page).get_by_text(re.compile(r"Limpar Boletim", re.I)).first.click(timeout=4000)
        except Exception:
            pass
        await page.wait_for_timeout(1200)
    t = await texto_slip(page)
    return not t or "Nenhuma aposta selecionada" in t


async def montar(page, sels, _de_novo=True):
    """Põe as seleções no bilhete. Devolve (ok, msg, odd_total)."""
    await page.goto(BASE + sels[0][0], wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(5000)
    if not await logado(page):
        return False, "CocoBet da principal não está logada", None
    if not await limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", None
    for i, (jogo, odd_id) in enumerate(sels, 1):
        await page.goto(f"{BASE}{jogo}?selectedOdds={odd_id}", wait_until="domcontentloaded", timeout=40000)
        for _ in range(30):   # espera ESTA seleção entrar (a odd total só vale com todas)
            await page.wait_for_timeout(500)
            t = await texto_slip(page)
            if n_selecoes(t) >= i and "Probabilidades Totais" in t:
                break
    await page.wait_for_timeout(1000)
    t = await texto_slip(page)
    m = re.search(r"Probabilidades Totais\s*\n?\s*([\d.,]+)", t)
    if not m:
        return False, "não li a odd total no bilhete (seleção encerrada?)", None
    odd = _num(m.group(1))
    if n_selecoes(t) > len(sels) and _de_novo:
        # 29/12: sobrou seleção antiga (o bilhete ainda não tinha carregado quando conferi se estava vazio): limpa e monta de novo
        await page.wait_for_timeout(1500)
        if await limpar(page):
            return await montar(page, sels, _de_novo=False)
    if n_selecoes(t) < len(sels) and _de_novo and await limpar(page):   # 30/12 (Bika, Lillehammer/SCL Tigers: só 1 de 2 entrou): monta de novo 1 vez
        return await montar(page, sels, _de_novo=False)
    if n_selecoes(t) != len(sels):
        return False, f"o bilhete ficou com {n_selecoes(t)} seleções, a tip tem {len(sels)} (alguma não entrou)", odd
    return True, t, odd


def n_selecoes(t):
    """seleções no bilhete: linha só com o número seguida da linha do jogo ("1\nTime A - Time B")."""
    return len(re.findall(r"(?m)^\d+\n[^\n]+ - [^\n]+$", t or ""))


async def por_valor(page, usd):
    """Escreve o valor (em dólar) no campo Aposta do bilhete e confere."""
    alvo = None
    fr = (await quadro(page)) or page
    for inp in await fr.locator("input:not([type=radio]):not([type=checkbox]):not([type=hidden])").all():
        try:
            b = await inp.bounding_box()
            if b and b["x"] > 900 and await inp.is_visible():
                alvo = inp
        except Exception:
            pass
    if alvo is None:
        return False
    await alvo.click()
    await alvo.fill("")
    await alvo.type(f"{usd:.2f}", delay=40)
    await page.wait_for_timeout(800)
    v = (await alvo.input_value()).replace(",", ".")
    if abs(_num(v or "0") - usd) >= 0.011:   # 2ª tentativa: apaga tudo na mão e escreve de novo
        await alvo.click()
        await alvo.press("End")
        for _ in range(12):
            await alvo.press("Backspace")
        await alvo.type(f"{usd:.2f}", delay=40)
        await page.wait_for_timeout(800)
        v = (await alvo.input_value()).replace(",", ".")
    print(f"CocoBet: campo Aposta = {v!r} (queria {usd:.2f})")
    try:
        return abs(float(v) - usd) < 0.011
    except ValueError:
        return False


ULT_ODD = [None]   # 23/12: odd aceita depois de "Odds Changed" (o Track usa essa)


async def _clicar_fazer(fr):
    try:
        await fr.get_by_role("button", name=re.compile(r"Fazer Aposta", re.I)).first.click(timeout=6000)
        return
    except Exception:
        pass
    # 29/12 09:02 (tip 75420): o 1º "Fazer Aposta" achado (div.btn.bet) não aceitou o clique em 6 s (escondido/coberto) ->
    # clica no que está VISÍVEL e, se não der, pelo JS no botão visível (mesmo caminho do "Aceitar Alterações")
    try:
        await fr.get_by_text(re.compile(r"^\s*Fazer Aposta\s*$", re.I)).locator("visible=true").last.click(timeout=5000)
        return
    except Exception:
        pass
    js = """() => { const e = [...document.querySelectorAll('button,a,div,span')].reverse().find(x => /^\\s*Fazer Aposta\\s*$/i.test(x.textContent || '') && x.offsetParent !== null);
                     if (!e) return false; const b = e.closest('button,[class*=btn]') || e;
                     if (b.disabled || /disabled|inactive|locked/i.test(b.className || '')) return false; b.click(); return true; }"""
    # 30/12 (Bika, MyStake Kalev x Riga 13:07: odd mudou, aceitei e o botão ainda estava desligado -> RuntimeError):
    # depois de aceitar a odd nova o botão volta desligado por uns segundos -> tenta por até ~8 s
    for _ in range(10):
        if await fr.evaluate(js):
            return
        await fr.wait_for_timeout(800)
    raise RuntimeError("botão Fazer Aposta não está visível/clicável na CocoBet — NÃO apostei")


RX_ODD_MUDOU = re.compile(r"aceitar (?:as )?altera|odds? changed|odds? (?:foram |foi )?(?:alterad|mudou|mudaram)|cota[çc][ãa]o (?:mudou|alterad)", re.I)


async def apostar(page, minimo=None):
    """Clica em Fazer Aposta e espera a CocoBet responder. (ok, msg)
    23/12 (Sergipe/Balikesirspor 3,81 -> 3,59, "Odds Changed" + "Aceitar Alterações"): se a odd nova ainda for >= minimo
    (justa), aceita e aposta de novo (1 vez); senão não aposta."""
    ULT_ODD[0] = None
    fr = (await quadro(page)) or page
    mesma = 0
    aceitou = 0   # 23/12: a odd mexe várias vezes seguidas (3,81 -> 3,63 -> ...): aceita até 3 vezes, sempre >= justa
    js_avisos = "[...document.querySelectorAll('[class*=toast],[class*=notif],[role=alert],[class*=modal],[class*=popup]')].map(e=>e.innerText).join(' ')"

    async def ler_tudo():
        t = await texto_slip(page)
        corpo = t
        for q in (fr, page):
            try:
                corpo += " " + await q.evaluate(js_avisos)
            except Exception:
                pass
        return t, corpo

    # 30/12 (Bika, MyStake 13:10: "a odd mudou para 3.46", a MESMA da tip, e o saldo caiu R$ 50): se a casa já escreve "aceitar
    # alterações" no bilhete ANTES do clique (opção fixa), isso não é aviso -> só conta o que aparecer a mais depois de clicar
    t0, c0 = await ler_tudo()
    fixo = len(RX_ODD_MUDOU.findall(c0))
    m0 = re.search(r"Probabilidades Totais\s*\n?\s*([\d.]+)", t0 or "")
    odd0, iguais = (float(m0.group(1)) if m0 else None), 0
    antes = await saldo(page)
    await _clicar_fazer(fr)
    for _ in range(40):
        await page.wait_for_timeout(500)
        t, corpo = await ler_tudo()
        if re.search(r"saldo insuficiente|fundos insuficientes|insufficient", corpo, re.I):
            return False, "💸 SALDO INSUFICIENTE — NÃO entrou"
        mudou = len(RX_ODD_MUDOU.findall(corpo)) > fixo
        if mudou:
            mo = re.search(r"Probabilidades Totais\s*\n?\s*([\d.]+)", t or corpo)
            nova = float(mo.group(1)) if mo else None
            if not aceitou and not iguais:   # guarda o que a casa mostrou (30/12: 3.46 e 3.2 eram as MESMAS odds do bilhete)
                print(f"CocoBet/MyStake aviso de odd: {odd0} -> {nova} (fixo {fixo}) bilhete: {(t or '')[-500:]!r}", flush=True)
            if not aceitou and nova is not None and nova == odd0 and iguais < 12:   # mesma odd = não mudou: dá ~6 s para a casa responder
                iguais += 1
                mudou = False
        if mudou:
            # 29/12 (ZED/Wealdstone 13:39 e Wealdstone/Benfica 10:12: "mudou na hora para 3.76", a MESMA odd da tip): o aviso
            # "Aceitar Alterações" fica na tela uns segundos depois do clique e contava como outra mudança -> a mesma odd que já
            # aceitei não conta de novo (no máximo 6 vezes no total)
            if aceitou and ULT_ODD[0] is not None and nova is not None and abs(nova - ULT_ODD[0]) < 1e-9 and mesma < 6 \
                    and minimo is not None and nova + 1e-9 >= minimo:
                mesma += 1
                await page.wait_for_timeout(1500)
                continue
            if aceitou >= 3 or minimo is None or nova is None or nova + 1e-9 < minimo:
                return False, f"a odd mudou na hora para {nova} (mínimo {minimo and round(minimo, 3)}) — NÃO apostei"
            try:
                # 23/12 (Tondela/Waterhouse: TimeoutError no clique): o 1º "Aceitar Alterações" achado pode estar escondido;
                # clica no que está visível e, se não der, pelo JS (no quadro e na página)
                try:
                    if fixo:   # tem uma opção fixa com o mesmo texto: só vale o que é botão de verdade (não mexe na opção da conta)
                        await fr.locator("button:visible,[class*=btn]:visible").filter(has_text=re.compile(r"^\s*Aceitar (?:as )?Altera", re.I)).first.click(timeout=4000)
                    else:
                        await fr.get_by_text(re.compile(r"^\s*Aceitar Altera", re.I)).locator("visible=true").first.click(timeout=4000)
                except Exception:
                    if fixo:
                        raise
                    js = """() => { const e = [...document.querySelectorAll('button,a,div,span')].reverse().find(x => /^\\s*Aceitar Altera/i.test(x.textContent || '') && x.offsetParent !== null);
                                     if (e) { e.click(); return true; } return false; }"""
                    if not (await fr.evaluate(js) or await page.evaluate(js)):
                        raise
            except Exception as e:
                return False, f"a odd mudou para {nova} e não consegui aceitar ({type(e).__name__}) — NÃO apostei"
            await page.wait_for_timeout(1500)
            if "Nenhuma aposta selecionada" in ((await texto_slip(page)) or ""):   # 30/12: já entrou -> nunca clica de novo
                ULT_ODD[0] = nova
                return True, "bilhete esvaziou depois de aceitar a odd (aposta aceita)"
            # 30/12: o 1º clique pode ter entrado e o bilhete continuar montado (23/12, Tondela: entrou 2x) -> se o saldo do topo
            # já caiu, não clica outra vez
            agora = await saldo(page)
            if antes is not None and agora is not None and agora < antes - 0.5:
                return False, (f"a casa falou em odd nova ({nova}), mas o saldo já caiu de {antes:.2f} para {agora:.2f}: não cliquei de novo. "
                               "CONFIRA NA CASA (contei como feita).")
            try:
                await _clicar_fazer(fr)
            except Exception as e:   # 30/12: já houve um clique antes -> não dá para dizer "NÃO apostei"
                return False, (f"a odd mudou para {nova}, aceitei e o botão de apostar sumiu ({type(e).__name__}). "
                               "CONFIRA NA CASA (contei como feita).")
            aceitou, ULT_ODD[0] = aceitou + 1, nova
            for _ in range(12):   # 29/12: espera o aviso sumir antes de olhar de novo
                await page.wait_for_timeout(500)
                if len(RX_ODD_MUDOU.findall((await texto_slip(page)) or "")) <= fixo:
                    break
            continue
        if re.search(r"aposta (foi )?(aceita|realizada|feita|confirmada)|sucesso|bet (placed|accepted)", corpo, re.I):
            return True, "aposta aceita"
        if t and "Nenhuma aposta selecionada" in t:
            return True, "bilhete esvaziou depois do clique (aposta aceita)"
        m = re.search(r"(erro[^\n]{0,80}|limite[^\n]{0,80}|n[ãa]o (foi )?poss[íi]vel[^\n]{0,80})", corpo, re.I)
        if m:
            return False, f"a casa recusou: {m.group(1)[:90]}"
    try:   # 23/12: guarda o que a casa mostrou, para eu ver por que não confirmou
        import time as _t
        from pathlib import Path as _P
        (_P(__file__).resolve().parent.parent / f"coco_erro_{_t.strftime('%d%m_%H%M%S')}.txt").write_text(corpo[:6000], encoding="utf-8")
    except Exception:
        pass
    return False, "cliquei em Fazer Aposta mas a CocoBet não confirmou. CONFIRA NA CASA (contei como feita)."


# 28/12 (dono: "TODO DIA tem resultado de cocobet ficando pra trás"): histórico "Minhas Apostas" da conta (o resultado que a
# PRÓPRIA casa deu). Só leitura. Cada aposta: status (Atual/Ganho/Perdido/...), id, dia, hora, valor, odd, retorno.
JS_HIST = r"""async()=>{const e=[...document.querySelectorAll('a,div,span,li,button')].find(x=>x.innerText&&x.innerText.trim()==='Minhas Apostas');
if(!e)return null;e.click();for(let i=0;i<20;i++){await new Promise(r=>setTimeout(r,700));if(/#\s*\d{6,}/.test(document.body.innerText))break}
return document.body.innerText}"""
_MESES = {m: i + 1 for i, m in enumerate("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split())}


def ler_hist(txt, hoje=None):
    from datetime import date, timedelta
    hoje = hoje or date.today()
    ls = [x.strip() for x in (txt or "").split("\n") if x.strip()]
    out = []
    for k, x in enumerate(ls):
        m = re.fullmatch(r"#\s*(\d{6,})", x)
        if not m or k == 0 or k + 8 >= len(ls):
            continue
        st, dia, hora = ls[k - 1], ls[k + 1], ls[k + 2]
        try:
            if dia.lower() == "hoje":
                d = hoje
            elif dia.lower() == "ontem":
                d = hoje - timedelta(days=1)
            else:
                dd, mm = dia.split()[:2]
                d = date(hoje.year, _MESES[mm.lower()], int(dd))
                if d > hoje:
                    d = date(hoje.year - 1, d.month, d.day)
            if not re.fullmatch(r"\d{1,2}:\d{2}", hora):
                continue
            # depois de "Expresso/Simples": valor, moeda, odd, retorno, moeda
            resto = ls[k + 3:k + 10]
            nums = [y for y in resto if re.fullmatch(r"[\d.,]+", y)]
            if len(nums) < 3:
                continue
            out.append(dict(id=m.group(1), status=st, quando=f"{d.isoformat()}T{hora}", tipo=ls[k + 3], valor=_num(nums[0]),
                            odd=_num(nums[1]), retorno=_num(nums[2])))
        except Exception:
            continue
    return out


async def historico(page):
    for fr in page.frames:
        try:
            if "sportsbookv4" in fr.url:
                return ler_hist(await fr.evaluate(JS_HIST))
        except Exception:
            pass
    return None
