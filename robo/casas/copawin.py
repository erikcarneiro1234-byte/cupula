"""26/12 (dono: "wncopa.com ... bem parecida com bullsw"; autorizado pelo diretor da CopaWin, pelo proxy dele como a 1win):
mesma plataforma da Bullsw -> este arquivo é o casas/bullsw.py com o endereço da CopaWin. Navegador "copawin" (com proxy)."""
import base64
import json
import re

URL = "https://wncopa.com/"


def cartao(url):
    """link do post -> custom_id do cartão (ou None)."""
    m = re.search(r"[?&]peixe=w\.([A-Za-z0-9_\-+/=]+)", url or "")
    if not m:
        return None
    try:
        b = m.group(1)
        d = json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode())
        d = d if isinstance(d, list) else [d]
        cs = [str(x.get("c")) for x in d if isinstance(x, dict) and x.get("c")]
        if len(cs) == 1:
            return cs[0]
        # 26/12 (Hull x Liverpool "não achei o link do cartão"): link de JOGO bullsw.com/match/<id>?peixe=w.<[{"n": nome do
        # mercado, "m", "k": lado, "l": linha, "o"}]> -> "j<id>|<nome do mercado>|<k>_<l>" (é o data-selection do botão)
        mj = re.search(r"/match/(\d+)", url or "")
        ss = [x for x in d if isinstance(x, dict) and x.get("n") and x.get("k")]
        if mj and len(ss) == 1 and len(d) == 1:
            x = ss[0]
            sel = str(x["k"]) + (f"_{float(x['l']):g}" if x.get("l") not in (None, "") else "")
            if sel in ("home", "away") and re.match(r"Handicap Asi[áa]tico", x["n"]):
                sel += "_0"   # 31/12 (Crewe (0) do Bika): o gerador do link some com a linha quando ela é 0
            return f"j{mj.group(1)}|{x['n']}|{sel}"
        return None
    except Exception:
        return None


JS_JOGO = r"""async ([nome, sel]) => {
  const sl = ms => new Promise(r => setTimeout(r, ms));
  // 27/12 (cartões do Man United x Sunderland): link novo traz a seleção pelo NOME ("Menos de 5"); o botão é
  // data-selection="opt_Menos de 5" / data-selection-name="Menos de 5"
  // 31/12: linha 0 pode vir como home_0, home_0.0, home_-0 ou só "home" com o 0 escrito no botão
  const z = sel.match(/^(home|away)_0$/), zero = (b, v) => z && (new RegExp('^' + z[1] + '_[+-]?0(\\.0+)?$').test(v || '')
      || (v === z[1] && /(^|[^\d.,])[+-]?0([.,]0+)?(?![\d.,])/.test(b.innerText || '')));
  const acha = () => [...document.querySelectorAll('button.odd-btn')].filter(b => b.getAttribute('data-market-name') === nome
      && [b.getAttribute('data-selection'), String(b.getAttribute('data-selection') || '').replace(/^opt_/, ''),
          b.getAttribute('data-selection-name')].some(v => v === sel || zero(b, v)));
  if (!acha().length) {
    const h = [...document.querySelectorAll('button.mkt-acc-header')].find(e => ((e.querySelector('.mkt-acc-title') || {}).innerText || '').trim() === nome);
    if (h && !/\bopen\b/.test(h.parentElement.className || '')) { h.click(); await sl(2500); }
  }
  const bs = acha();
  if (bs.length !== 1) return {n: bs.length, tem: [...document.querySelectorAll('button.odd-btn')].filter(b => b.getAttribute('data-market-name') === nome)
      .slice(0, 12).map(b => b.getAttribute('data-selection'))};
  bs[0].scrollIntoView({block: 'center'}); bs[0].setAttribute('data-bot-alvo', '1');
  return {n: 1, odd: bs[0].getAttribute('data-odds'), txt: (bs[0].innerText || '').replace(/\n/g, ' ')}; }"""


async def abrir_jogo(page, chave):
    """link de jogo: abre a partida, acha o botão do mercado/seleção e põe no bilhete -> mesmo retorno do abrir()."""
    mid, nome, sel = chave[1:].split("|", 2)
    await page.goto(f"{URL}match/{mid}", wait_until="domcontentloaded", timeout=60000)
    for _ in range(12):
        await page.wait_for_timeout(1500)
        if await page.locator("button.odd-btn").count():
            break
    info = await ler(page)
    if info.get("saldo") is None and re.search(r"\bENTRAR\b|\bCADASTR", await page.evaluate("document.body.innerText.slice(0,600)")):
        return False, "a CopaWin está deslogada", None, info, None
    await limpar(page)
    r = await page.evaluate(JS_JOGO, [nome, sel])
    if not r.get("n") and re.search(r"crie sua conta para ver todos os mercados", (await page.evaluate("document.body.innerText.slice(0,3000)")).lower()):
        return False, "a CopaWin/Bullsw está deslogada (a página esconde os mercados de quem não entrou)", None, info, None   # 28/12 (Al Ahly não sofre gol)
    if r.get("n") != 1:
        print("copawin jogo:", nome, sel, r)
        return False, (f"não achei {sel.replace('_', ' ')} em \"{nome}\" na página do jogo da CopaWin" if not r.get("n")
                       else f"achei {r.get('n')} botões para {sel} em \"{nome}\""), None, info, None
    odd_pag = num_br(r.get("odd") or "")
    print("copawin jogo:", nome, sel, r)
    try:
        await page.locator("[data-bot-alvo]").first.click(timeout=8000)
    except Exception as e:   # 30/12 (Soler, Fulham x Arsenal): o botão da odd achado, mas algo por cima não deixou o clique sair -> clica no próprio botão (só põe no bilhete)
        if "Timeout" not in repr(e):
            raise
        await page.locator("[data-bot-alvo]").first.evaluate("b => b.click()")
    for _ in range(8):
        await page.wait_for_timeout(700)
        info = await ler(page)
        if info.get("itens"):
            break
    if info.get("itens") != 1:
        return False, f"o bilhete ficou com {info.get('itens')} itens (queria 1)", None, info, odd_pag
    odd = odd_total(info) or odd_pag
    return True, "", odd, info, odd_pag


def num_br(s):
    s = re.sub(r"[^\d.,]", "", str(s))
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s) if s else None


JS_SLIP = r"""() => { const b = document.querySelector('#placeBetBtn'); let c = b;
  let alt = null;   // 26/12 (cartões de 2+ jogos: bilhete lido vazio): o 1º ancestral que já tem o item e o valor
  for (let i = 0; i < 15 && c && !/BILHETE DE APOSTAS/i.test(c.innerText||''); i++) {
    if (!alt && c.querySelector('.betslip-item-remove') && c.querySelector('#stakeInput')) alt = c;
    c = c.parentElement; }
  const tx = c ? c.innerText : (alt ? alt.innerText : '');
  const sal = (document.body.innerText.match(/(?:SALDO|account_balance_wallet)\s*R\$\s*([\d.]+,\d{2})/) || [])[1] || null;
  const inp = document.querySelector('#stakeInput');
  return {texto: tx.slice(0, 1500), itens: [...document.querySelectorAll('.betslip-item-remove')].filter(e => e.getBoundingClientRect().width).length, saldo: sal,
          valor: inp ? inp.value : null, pode: b ? !b.disabled : null}; }"""


async def ler(page):
    return await page.evaluate(JS_SLIP)


def odd_total(info):
    m = re.search(r"(?:Odds?|Cota[çc](?:ão|ões))\s*(?:total|totais|combinad[ao]s?)\s*:?\s*([\d.,]+)", (info or {}).get("texto") or "", re.I)
    return num_br(m.group(1)) if m else None


def retorno(info):
    tx = (info or {}).get("texto") or ""
    m = re.search(r"(?:Retorno|Ganhos?|Pr[eê]mio)\s*(?:potencia(?:l|is)|poss[ií]ve(?:l|is)|estimado|m[aá]ximo)?\s*:?\s*R\$\s*([\d.,]+)", tx, re.I)
    if not m:   # 26/12 (cartão de 2 jogos Everton/Fulham: "retorno de None"): guarda o bilhete para eu ensinar
        print("copawin: retorno não lido, bilhete:", tx[:700].replace("\n", " | "))
    return num_br(m.group(1)) if m else None


def saldo(info):
    return num_br(info["saldo"]) if (info or {}).get("saldo") else None


async def limpar(page):
    try:
        if (await ler(page)).get("itens"):
            await page.locator("#clearSlipBtn").click(timeout=5000, force=True)
            await page.wait_for_timeout(800)
            conf = page.locator("button:visible", has_text=re.compile(r"^\s*(Sim|Limpar|Confirmar|OK)\s*$", re.I))
            if await conf.count():
                await conf.first.click(timeout=3000)
                await page.wait_for_timeout(600)
        if (await ler(page)).get("itens"):   # senão o X do item
            await page.evaluate("document.querySelectorAll('.betslip-item-remove').forEach(b => b.click())")
            await page.wait_for_timeout(800)
        return not (await ler(page)).get("itens")
    except Exception as e:
        print("copawin limpar:", repr(e)[:120])
        return False


async def abrir(page, url):
    """abre o cartão do link no bilhete -> (ok, msg, odd, info, odd_pagina)."""
    c = cartao(url)
    if not c:
        return False, "link da CopaWin sem o cartão (peixe=w.)", None, {}, None
    if c.startswith("j"):
        return await abrir_jogo(page, c)
    await page.goto(URL + "#oddsTurbinadas", wait_until="domcontentloaded", timeout=60000)
    sel = f'.combined-card[data-selection="custom_{c}"]'
    for _ in range(12):
        await page.wait_for_timeout(1500)
        if await page.locator(sel).count() or await page.locator(".tcard-cta").count() > 3:
            break
    info = await ler(page)
    if info.get("saldo") is None and re.search(r"\bENTRAR\b|\bCADASTR", await page.evaluate("document.body.innerText.slice(0,600)")):
        return False, "a CopaWin está deslogada", None, info, None
    await limpar(page)
    if not await page.locator(sel).count():
        return False, "o cartão turbinado da tip não está mais na CopaWin", None, info, None
    odd_pag = num_br(await page.locator(sel).first.get_attribute("data-odds") or "")
    if await page.locator(".bl-turb-body[inert]").count():   # a seção das turbinadas vem fechada (inert)
        await page.locator("text=ODDS TURBINADAS").first.click(timeout=8000)
        await page.wait_for_timeout(1500)
    for tent in range(3):   # o clique durante a animação de abrir a seção às vezes não pega: tenta de novo
        await page.wait_for_timeout(1500)
        cta = page.locator(sel + " .tcard-cta").first
        if not await cta.count():   # 26/12: na CopaWin o cartão não tem botão: o clique no próprio cartão põe no bilhete
            cta = page.locator(sel).first
        await cta.scroll_into_view_if_needed(timeout=8000)
        await cta.click(timeout=8000)
        for _ in range(6):
            await page.wait_for_timeout(700)
            info = await ler(page)
            if info.get("itens"):
                break
        if info.get("itens"):
            break
        print(f"copawin: clique {tent + 1} no cartão {c} não pôs no bilhete")
    if info.get("itens") != 1:
        return False, f"o bilhete ficou com {info.get('itens')} itens (queria 1)", None, info, odd_pag
    odd = odd_total(info)
    if not odd and odd_pag and info.get("itens") == 1:
        # 26/12 (cartão de 4 jogos, "não li a odd no bilhete"): o bilhete não mostrou "Odds total" -> a odd do próprio
        # cartão; o "Retorno potencial" (valor x odd, 2%) confere antes de apostar
        odd = odd_pag
    if not odd:
        print("copawin: odd não lida, bilhete:", (info.get("texto") or "")[:600].replace("\n", " | "))
        return False, "não li a odd no bilhete", None, info, odd_pag
    return True, "", odd, info, odd_pag


async def por_valor(page, brl):
    campo = page.locator("#stakeInput")
    await campo.click()
    await campo.fill(f"{brl:.2f}")
    await page.wait_for_timeout(1000)
    v = await campo.input_value()
    print(f"copawin: campo valor = {v!r} (queria {brl:.2f})")
    try:
        return abs(num_br(v.replace(".", ",") if v.count(".") == 1 and "," not in v else v) - brl) < 0.011
    except Exception:
        return False


async def apostar(page):
    await page.locator("#placeBetBtn").click(timeout=8000)
    for _ in range(15):
        await page.wait_for_timeout(1000)
        try:
            t = await page.evaluate("document.body.innerText")
        except Exception:
            continue
        if re.search(r"(aposta|entrada) (foi )?(realizada|confirmada|feita|registrada|aceita)|sucesso", t, re.I):
            return True, "a CopaWin confirmou"
        if m := re.search(r"(saldo insuficiente|odds? (mudou|mudaram|alterad)[^\n]{0,40}|limite[^\n]{0,60}|indispon[ií]vel[^\n]{0,40}|erro[^\n]{0,60})", t, re.I):
            return False, f"a CopaWin recusou: {m.group(1)[:90]}"
    return False, "cliquei em CONFIRMAR APOSTA mas não veio a confirmação (contei como feita? CONFIRA NA CASA)"
