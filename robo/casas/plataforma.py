"""Executor para as casas da plataforma "evox" (99play, VelvetSpin, Betou, Betaro, BR365, Trunfobet...).

As classes têm sufixo aleatório (ex.: match_card__Ba8bK), por isso usamos só o começo do nome.
"""
import math
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from playwright.async_api import Page, TimeoutError as PWTimeout

import config
from parser_msg import SuperOdd, norm, num_odd

# ------------------------------------------------------------------ layouts dos cards
# A ordem importa: o primeiro layout que tiver seção E cards na página é o usado.
LAYOUTS = [
    {   # 99play, VelvetSpin
        "nome": "A",
        "secao": 'section[aria-labelledby="match-offers-title"]',
        "card": 'section[aria-labelledby="match-offers-title"] article',
        "odd": 'div[class*="match_price__"] > b',
        "botao": 'button[class*="match_cta__"]',
    },
    {   # Betou
        "nome": "B",
        "secao": 'section[aria-label*="Super Odds"]',
        "card": 'section[aria-label*="Super Odds"] article.turbinadas-card',
        "odd": 'strong.turbinadas-new-odd',
        "botao": 'button.turbinadas-action',
    },
    {   # Betaro (e parecidas)
        "nome": "D",
        "secao": 'section[aria-label*="Super Odds"]',
        "card": 'section[aria-label*="Super Odds"] article',
        "odd": 'button b',
        "botao": 'button:has(b)',
    },
    {   # VelvetSpin (visual novo, 21/12): o card inteiro é um botão
        "nome": "E",
        "secao": 'section[aria-label*="Super Odds"]',
        "card": 'section[aria-label*="Super Odds"] button[aria-pressed]:has(s)',
        "odd": 's + b',
        "botao": ':scope',
    },
    {   # BR365 — bilhete numa barra embaixo
        "nome": "C",
        "secao": 'section[aria-label="Aposta aumentada"]',
        "card": 'section[aria-label="Aposta aumentada"] article',
        "odd": 'button b',
        "botao": 'button:has(b)',
        "barra": True,
    },
]

# ------------------------------------------------------------------ bilhete normal
SLIP = '[class*="BetSlipContainer"]'          # área do bilhete (as peças são checadas com :visible)
SEL = {
    "slip_odd": f'{SLIP} [class*="BetSlipSelectionBox"] [class*="OddValue-sc-"]:visible',
    "slip_stake": f'{SLIP} input[class*="StakeInput-sc-"]:visible',
    "slip_total": f'{SLIP} [class*="TotalsValue-sc-"]:visible',
    "slip_limpar": f'{SLIP} button[class*="ClearAllButton"]:visible',
    "slip_remover": f'{SLIP} button[class*="RemoveSelectionButton"]:visible',
    "botao_apostar": f'{SLIP} button[class*="PlaceBetButton-sc-"]:visible',
    "slip_conteudo": f'{SLIP} [class*="BetSlipSelectionBox"]:visible, {SLIP} [class*="BetSlipEmpty"]:visible',
    "slip_cabecalho": '[class*="BetSlipHeaderContainer"]:visible',
    "recibo": '[class*="BetSlipBetReceiptContainer"]',
}

# ------------------------------------------------------------------ bilhete em barra (BR365)
ENG = '[data-evox-betslip-engine] '
BARRA = '[data-evox-native-betslip="bar"]'

JS_SET_VALOR = """(el, v) => {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  el.focus(); set.call(el, v);
  el.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
  el.dispatchEvent(new Event('change', {bubbles: true, composed: true}));
  el.blur();
}"""

# 21/12 (Golden Boost Doncic: limite R$30 e o bot mandou R$50 -> "O valor de sua aposta ...")
RE_LIMITE = re.compile(r"valor d[ae] sua aposta|aposta m[aá]xima|valor m[aá]ximo|excede o (limite|m[aá]ximo)|acima do (limite|m[aá]ximo)|stake m[aá]xim", re.I)
RE_SEM_SALDO = re.compile(r"saldo\s+insuficiente|insufficient|sem saldo|saldo n[aã]o (é )?suficiente|deposite", re.I)
RE_ERRO = re.compile(r"(saldo[^.\n]{0,60}|erro[^.\n]{0,80}|limite[^.\n]{0,80}|n[aã]o (foi )?poss[ií]vel[^.\n]{0,80}|indispon[ií]vel[^.\n]{0,60}|suspens[ao][^.\n]{0,60})", re.I)

TEXTOS_FECHAR = ["Agora não", "Agora nao", "Não, obrigado", "Nao, obrigado", "Depois", "Mais tarde", "Pular", "Fechar"]


@dataclass
class Resultado:
    ok: bool
    msg: str
    aposta_id: str | None = None
    valor: float | None = None
    tentou_apostar: bool = False
    sem_saldo: bool = False
    sem_login: bool = False
    saldo: float | None = None
    limite_max: float | None = None   # 21/12: a casa recusou por valor acima do limite; este é o máximo dela


# ------------------------------------------------------------------ utilidades
def _parecido(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def _mesmo_lado(a: str, b: str) -> bool:
    """Mesma linha e mesmo sentido: "Menos de 215,5" nunca casa com "Mais de 215.5" nem com "Menos de 9.5"."""
    def chave(t):
        t = norm(t)
        nums = sorted(float(x) for x in re.findall(r"\d+(?:\.\d+)?", t))
        sentido = [n for n, r in (("mais", r"\b(mais|over|acima)\b"), ("menos", r"\b(menos|under|abaixo)\b"),
                                  ("sim", r"\bsim\b"), ("nao", r"\bnao\b")) if re.search(r, t)]
        return nums, sentido
    return chave(a) == chave(b)


_ESTAT = {"pts": r"\b(pts|pontos|points)\b", "reb": r"\b(reb|rebotes|rebounds)\b", "ast": r"\b(ast|assistencias?|assists)\b",
          "3pt": r"\b(3 pontos|3pts?|tres pontos|bolas de 3|cestas de 3|triplos|3-?pointers?)\b", "gols": r"\bgols?\b",
          "esc": r"\bescanteios?\b", "cartao": r"\bcart(ao|oes)\b", "chute": r"\b(chutes?|finalizacoes|finalizacao)\b",
          "roubo": r"\b(roubos?|roubadas)\b", "toco": r"\b(tocos?|bloqueios?)\b", "1t": r"\b1[o°]? ?(tempo|t)\b", "2t": r"\b2[o°]? ?(tempo|t)\b"}
_COMUNS = {"mais", "menos", "over", "under", "acima", "abaixo", "sim", "nao", "de", "da", "do", "dos", "total"}


def _mesma_aposta(lado, mercado, so) -> bool:
    """Além da linha: mesmo jogador/time (todas as palavras do nome) e mesma estatística. Na dúvida, não casa."""
    if not _mesmo_lado(lado, so.lado):
        return False
    aqui, tip = norm(f"{lado} {mercado}"), norm(f"{so.lado} {so.mercado}")
    if {k for k, r in _ESTAT.items() if re.search(r, aqui)} != {k for k, r in _ESTAT.items() if re.search(r, tip)}:
        return False
    nome = re.sub(r"\([^)]*\)", " ", norm(so.lado))
    return all(re.search(rf"\b{w}\b", aqui) for w in re.findall(r"[a-z]{2,}", nome) if w not in _COMUNS)


def _odd_txt(t: str) -> float | None:
    m = re.search(r"\d+[.,]\d+", t or "")
    return num_odd(m.group(0)) if m else None


def calcular_stake(so: SuperOdd, stake_base: float = None) -> float:
    if config.STAKE_FORCADA:
        return float(config.STAKE_FORCADA)
    stake = stake_base or config.STAKE
    if so.limite:
        stake = min(stake, so.limite)
    return min(stake, config.STAKE_TETO)


def _fmt_valor(v: float) -> str:
    return str(int(v)) if v == int(v) else f"{v:.2f}".replace(".", ",")


async def _txt(page: Page, sel: str) -> str:
    loc = page.locator(sel)
    if not await loc.count():
        return ""
    return re.sub(r"\s+", " ", ((await loc.first.text_content()) or "").replace("\xa0", " ")).strip()


async def fechar_popups(page: Page):
    """Fecha banners (roleta diária, promoções etc.) que ficam na frente."""
    for _ in range(2):
        fechou = False
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass
        for txt in TEXTOS_FECHAR:
            loc = page.get_by_role("button", name=txt, exact=True).or_(page.get_by_text(txt, exact=True))
            n = await loc.count()
            for i in range(min(n, 5)):
                b = loc.nth(i)
                try:
                    if await b.is_visible():
                        await b.click(timeout=1500)
                        fechou = True
                except Exception:
                    pass
        for sel in ['[role="dialog"] button[aria-label*="echar"]', '[role="dialog"] button[aria-label*="lose"]',
                    'button[aria-label="Fechar"]', 'button[aria-label="Close"]', '[class*="modal"] button:has-text("×")']:
            loc = page.locator(sel)
            n = await loc.count()
            for i in range(min(n, 5)):
                b = loc.nth(i)
                try:
                    if await b.is_visible():
                        await b.click(timeout=1500)
                        fechou = True
                except Exception:
                    pass
        if not fechou:
            return
        await page.wait_for_timeout(500)


async def clicar(page: Page, loc):
    """Clica; se algo estiver na frente, fecha pop-ups e tenta de novo."""
    try:
        await loc.click(timeout=4000)
    except Exception:
        await fechar_popups(page)
        await loc.click(timeout=6000)


JS_SALDO = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.top >= 0 && r.top < 90; };
  let saldo = null, entrar = false;
  for (const e of document.querySelectorAll('header *, nav *, body *')) {
    if (e.children.length > 3 || !vis(e)) continue;
    const t = (e.textContent || '').replace(/\u00a0/g, ' ').trim();
    if (t.length > 40) continue;
    const m = t.match(/^(?:saldo)?\s*R\$\s*(\d[\d.]*,\d{2})$/i);
    if (m && saldo === null) saldo = m[1];
    if (/^(entrar|login|iniciar sess[aã]o)$/i.test(t)) entrar = true;
  }
  return {saldo, entrar};
}"""


async def ler_saldo(page: Page):
    """(saldo, logado). Saldo None = não consegui ler."""
    r = {"saldo": None, "entrar": False}
    for _ in range(16):
        r = await page.evaluate(JS_SALDO)
        if r["saldo"]:
            return float(r["saldo"].replace(".", "").replace(",", ".")), True
        await page.wait_for_timeout(500)
    return None, not r["entrar"]


# ------------------------------------------------------------------ cards
async def _ler_perna(perna, card) -> tuple[str, str]:
    """Devolve (lado, mercado) de uma linha do card, seja qual for o formato."""
    b = perna.locator("b")
    if await b.count():                                   # "<b>Mais de 0,5</b> · Chutes a Gol - X"  /  <b>Sim</b><span>Ambas marcam</span>
        lado = (await b.first.inner_text()).strip()
        resto = (await perna.inner_text()).strip()
        mercado = resto.replace(lado, "", 1).strip(" ·–-\n\t")
    else:
        txt = re.sub(r"\s+", " ", await perna.inner_text()).strip()
        if "–" in txt:                                    # "Mais de 0,5 – 1º tempo - 1 total"
            lado, _, mercado = txt.partition("–")
        else:
            m = re.match(r"(.+?)\s*\((.+)\)$", txt)       # "Mais de 0,5 (Chutes a Gol - X)"
            lado, mercado = (m.group(1), m.group(2)) if m else (txt, "")
        lado, mercado = lado.strip(), mercado.strip()
    if not mercado:
        h = card.locator("h3")
        if await h.count():
            mercado = (await h.first.inner_text()).strip()
    return lado, mercado


async def _achar_card(page: Page, so: SuperOdd, layout):
    """Card simples (1 linha) com a MESMA ODD da mensagem; empate → o de texto mais parecido."""
    cards = page.locator(layout["card"])
    n = await cards.count()
    vistos, mesma_odd = [], []
    alvo = f"{so.lado} {so.mercado}"
    for i in range(n):
        card = cards.nth(i)
        pernas = card.locator("ul > li")
        npernas = await pernas.count()
        if npernas == 1:
            lado, mercado = await _ler_perna(pernas.first, card)
        elif npernas == 0 and await card.locator(":scope > div > b").count():
            # Betaro simples: <div><span>Mercado</span><b>Lado</b></div>
            lado = (await card.locator(":scope > div > b").first.inner_text()).strip()
            sp = card.locator(":scope > div > span")
            mercado = (await sp.first.inner_text()).strip() if await sp.count() else ""
        elif npernas == 0 and await card.locator(":scope > b").count() == 1:
            # VelvetSpin: <button><span>Mercado</span><b>Lado</b><span><s>velha</s><b>nova</b></span></button>
            lado = (await card.locator(":scope > b").first.inner_text()).strip()
            sp = card.locator(":scope > span")
            mercado = (await sp.first.inner_text()).strip() if await sp.count() else ""
        else:
            continue
        odd_loc = card.locator(layout["odd"])
        if not await odd_loc.count():
            continue
        odd = _odd_txt(await odd_loc.last.inner_text())
        vistos.append((lado, mercado, odd))
        if odd is not None and abs(odd - so.odd) <= config.TOLERANCIA_ODD and _mesma_aposta(lado, mercado, so):
            mesma_odd.append((_parecido(f"{lado} {mercado}", alvo), card))
    if not mesma_odd:
        return None, vistos
    mesma_odd.sort(key=lambda x: x[0], reverse=True)
    if mesma_odd[0][0] >= 0.5:   # sempre exige texto parecido: só a odd igual já casou aposta errada
        return mesma_odd[0][1], vistos
    return None, vistos


async def _detectar_layout(page: Page, timeout_ms: int):
    """Espera aparecer alguma seção de super odds com cards e diz qual layout é."""
    todas = ", ".join(l["secao"] for l in LAYOUTS)
    await page.wait_for_selector(todas, timeout=timeout_ms)
    br365 = "br365" in (page.url or "")   # 22/12 (Rafael caiu no bilhete normal no BR365): lá é sempre a barra
    for _ in range(10):
        for l in LAYOUTS:
            if br365 and not l.get("barra"):
                continue
            if await page.locator(l["secao"]).count() and await page.locator(l["card"]).count():
                return l
        await page.wait_for_timeout(500)
    return None


async def _adicionar_card(page: Page, card, layout) -> Resultado | None:
    """Clica no botão da super odd. Devolve Resultado de erro (sem aposta) se não der."""
    botao = card.locator(layout["botao"]).first
    # 21/12: card da página INICIAL (Golden Boost 99play): o 1º botão abre o jogo; o da odd é o "soCta"
    cta = card.locator('button[class*="soCta"]')
    if await cta.count():
        botao = cta.first

    async def ja_no_bilhete():
        txt = ((await botao.inner_text()) or "").lower()
        return "no bilhete" in txt or (await botao.get_attribute("aria-pressed")) == "true"

    try:
        # depois de limpar o bilhete, o botão pode demorar um pouco para voltar a "Adicionar"
        for _ in range(6):
            if not await ja_no_bilhete():
                break
            await page.wait_for_timeout(500)
        if await ja_no_bilhete():
            return None          # já está no bilhete: as checagens seguintes conferem se é a única e a odd certa
        if await botao.is_disabled():
            return Resultado(False, "super odd está DESATIVADA na casa (suspensa ou jogo começando) — não apostei")
        await clicar(page, botao)
    except Exception as e:
        return Resultado(False, f"não consegui clicar na super odd ({type(e).__name__}) — não apostei")
    return None


# ------------------------------------------------------------------ fluxo principal
async def executar(page: Page, so: SuperOdd, url_base: str, modo: str = None, stake_base: float = None, _outro_end=False) -> Resultado:
    modo = modo or config.MODO
    t = config.TIMEOUT_PAGINA * 1000
    page.set_default_timeout(10000)

    destino = so.link or url_base
    if so.link:   # a tip pode vir com outro endereço da mesma casa (velvetspin.io x .fun): usa o que está logado
        destino = urlsplit(so.link)._replace(scheme="https", netloc=urlsplit(url_base).netloc).geturl()
    print(f"[{so.casa}] abrindo {destino}")
    await page.goto("about:blank")
    await page.goto(destino, wait_until="domcontentloaded", timeout=t)
    await page.wait_for_timeout(1500)
    await fechar_popups(page)

    try:
        layout = await _detectar_layout(page, t)
    except PWTimeout:
        layout = None
    card, vistos = (await _achar_card(page, so, layout)) if layout else (None, [])
    if not card and destino.rstrip("/") != url_base.rstrip("/"):
        # 21/12: a superodd pode sair da página do jogo e voltar na página INICIAL da casa (Golden Boost da 99play)
        print(f"[{so.casa}] não está na página do jogo; procurando na página inicial")
        await page.goto(url_base, wait_until="domcontentloaded", timeout=t)
        await page.wait_for_timeout(2500)
        await fechar_popups(page)
        try:
            layout2 = await _detectar_layout(page, t)
        except PWTimeout:
            layout2 = None
        if layout2:
            card2, vistos2 = await _achar_card(page, so, layout2)
            if card2:
                card, layout = card2, layout2
            else:
                vistos = vistos or vistos2
    if not layout:
        return Resultado(False, "não achei a seção de super odds na página do jogo (link não levou ao jogo ou não há super odds)")
    if not card:
        lista = "\n".join(f"  • {l} – {m} @ {o}" for l, m, o in vistos[:8]) or "  (nenhum card simples)"
        return Resultado(False, f"super odd não encontrada (encerrada?). Cards simples na página:\n{lista}")

    if config.MARGEM_MIN_SOBRE_JUSTA is not None and so.justa:
        if so.odd < so.justa * (1 + config.MARGEM_MIN_SOBRE_JUSTA):
            return Resultado(False, f"odd {so.odd} não supera a justa {so.justa} + margem")

    stake = calcular_stake(so, stake_base)
    saldo, logado = await ler_saldo(page)
    if not logado:
        # 22/12 (Viviane): a conta pode estar logada só no outro endereço da casa (velvetspin.io x .fun) -> tenta o da tip
        alt = urlsplit(so.link).netloc if so.link else ""
        if alt and not _outro_end and alt != urlsplit(url_base).netloc:
            return await executar(page, so, f"https://{alt}{urlsplit(url_base).path}", modo, stake_base, _outro_end=True)
        return Resultado(False, "não está logada", sem_login=True)
    if saldo is None:
        return Resultado(False, "não consegui ler o saldo (não arrisquei)")
    if saldo + 0.001 < stake:
        return Resultado(False, f"saldo R$ {saldo:.2f}, precisa de R$ {stake:.2f}", sem_saldo=True, saldo=saldo)
    await fechar_popups(page)
    if layout.get("barra"):
        return await _apostar_barra(page, so, card, layout, stake, modo)
    return await _apostar_normal(page, so, card, layout, stake, modo)


# ------------------------------------------------------------------ bilhete normal
async def _abrir_bilhete(page: Page):
    """Se o bilhete estiver recolhido (barra 'Boletim de apostas' embaixo), abre."""
    if await page.locator(SEL["slip_conteudo"]).count():
        return
    alvos = [page.locator(SEL["slip_cabecalho"]),
             page.get_by_text(re.compile(r"boletim de apostas|^bilhete$|cupom de apostas", re.I))]
    for loc in alvos:
        n = await loc.count()
        for i in range(min(n, 3)):
            el = loc.nth(i)
            try:
                if await el.is_visible():
                    await el.click(timeout=3000)
                    await page.wait_for_timeout(800)
                    if await page.locator(SEL["slip_conteudo"]).count():
                        return
            except Exception:
                pass


async def _qtd_selecoes(page: Page) -> int:
    return await page.locator(SEL["slip_odd"]).count()


async def _limpar_bilhete(page: Page) -> bool:
    """Esvazia o bilhete. Devolve True se ficou vazio."""
    for _ in range(4):
        await _abrir_bilhete(page)
        if await _qtd_selecoes(page) == 0:
            return True
        await fechar_popups(page)
        limpar = page.locator(SEL["slip_limpar"])
        try:
            if await limpar.count():
                await limpar.first.click(timeout=3000)
            else:
                rem = page.locator(SEL["slip_remover"])
                if await rem.count():
                    await rem.first.click(timeout=3000)
        except Exception:
            pass
        await page.wait_for_timeout(700)
    return await _qtd_selecoes(page) == 0


async def _apostar_normal(page: Page, so: SuperOdd, card, layout, stake: float, modo: str) -> Resultado:
    if not await _limpar_bilhete(page):
        return Resultado(False, "o bilhete tinha seleções antigas e não consegui limpar — desisti por segurança")

    erro = await _adicionar_card(page, card, layout)
    if erro:
        return erro
    await page.wait_for_timeout(800)
    await _abrir_bilhete(page)
    try:
        await page.wait_for_selector(SEL["slip_odd"], timeout=8000)
    except PWTimeout:
        return Resultado(False, "cliquei em Adicionar mas o bilhete não abriu")
    await page.wait_for_timeout(500)

    qtd = await _qtd_selecoes(page)
    if qtd != 1:
        await _limpar_bilhete(page)
        return Resultado(False, f"o bilhete ficou com {qtd} seleções — limpei e desisti por segurança")

    odd_slip = _odd_txt(await page.locator(SEL["slip_odd"]).first.inner_text())
    if odd_slip is None or abs(odd_slip - so.odd) > config.TOLERANCIA_ODD:
        await _limpar_bilhete(page)
        return Resultado(False, f"odd no bilhete ({odd_slip}) diferente da mensagem ({so.odd})")

    campo = page.locator(SEL["slip_stake"]).first
    await clicar(page, campo)
    await campo.fill("")
    await campo.type(_fmt_valor(stake), delay=40)
    await page.wait_for_timeout(500)
    total = _odd_txt(await _txt(page, SEL["slip_total"]))
    if total is None or abs(total - stake) > 0.01:
        await _limpar_bilhete(page)
        return Resultado(False, f"valor no bilhete ({total}) diferente do pedido ({stake})")

    if modo != "real":
        await page.wait_for_timeout(1000)
        await _limpar_bilhete(page)
        return Resultado(True, f"[TESTE] bilhete montado e conferido: R$ {stake:.2f} @ {odd_slip} — NÃO apostei", valor=stake)

    await clicar(page, page.locator(SEL["botao_apostar"]).first)
    r = await _esperar_resultado(page, so, stake, odd_slip, SLIP, _limpar_bilhete)
    if r.limite_max:   # 21/12: aposta de novo com o máximo da casa (menor que o pedido: nunca passa da %)
        novo = r.limite_max
        campo = page.locator(SEL["slip_stake"]).first
        await clicar(page, campo)
        await campo.fill("")
        await campo.type(_fmt_valor(novo), delay=40)
        await page.wait_for_timeout(600)
        total = _odd_txt(await _txt(page, SEL["slip_total"]))
        if total is None or abs(total - novo) > 0.01:
            await _limpar_bilhete(page)
            return Resultado(False, f"{r.msg}; não consegui pôr R$ {novo:.2f} (bilhete mostra {total})")
        await clicar(page, page.locator(SEL["botao_apostar"]).first)
        r = await _esperar_resultado(page, so, novo, odd_slip, SLIP, _limpar_bilhete)
        if r.ok:
            r.msg += f" (limite da casa: R$ {novo:.2f})"
    if r.limite_max is not None and not r.ok:
        await _limpar_bilhete(page)
    return r


def _odd_mudou_no_bilhete(area, odd_slip):
    """22/12 (Flagg Betou): depois do clique a superodd 2,0 virou 1,38 no bilhete ('A oferta...') e a casa espera aceitar.
    Olha a odd que está no bilhete agora (o número colado antes de 'Ganha')."""
    m = re.search(r"(\d{1,3}[.,]\d{1,3})\s*Ganha", area or "")
    if not m or not odd_slip:
        return False
    g = m.group(1)   # a linha gruda na odd ("24,5" + "1,38"): testa o número todo e as pontas
    candidatos = [_odd_txt(g[i:]) for i in range(len(g)) if g[i].isdigit() and re.match(r"\d+[.,]\d", g[i:])]
    candidatos = [c for c in candidatos if c]
    if not candidatos or any(abs(c - odd_slip) <= 0.02 for c in candidatos):
        return False
    return True


async def _esperar_resultado(page: Page, so, stake, odd_slip, area_sel, limpar_fn) -> Resultado:
    """Espera 'Aposta feita' com ID. Se aparecer erro (ex.: saldo insuficiente), avisa e limpa o bilhete."""
    fim = config.TIMEOUT_CONFIRMACAO * 1000
    passo = 500
    for _ in range(fim // passo):
        recibo = await _txt(page, SEL["recibo"])
        if recibo and re.search(r"aposta feita|ID\s*\d{5,}", recibo, re.I):
            m = re.search(r"ID\s*(\d{5,})", recibo)
            print(f"[{so.casa}] aposta feita")
            return Resultado(True, f"R$ {stake:.2f} @ {odd_slip}", aposta_id=m.group(1) if m else None,
                             valor=stake, tentou_apostar=True)
        area = await _txt(page, area_sel)
        corpo = area + " " + await _txt(page, '[role="dialog"]:visible, [class*="Toast"]:visible, [class*="toast"]:visible')
        if RE_LIMITE.search(corpo):
            mg = re.search(r"Ganha:?\s*R\$\s*([\d.,]+)", area)
            ganha = _odd_txt(mg.group(1)) if mg else None
            maxv = math.floor(ganha / odd_slip * 100) / 100 if ganha and odd_slip else None
            if maxv and maxv >= stake:
                maxv = None
            return Resultado(False, f"a casa recusou: valor acima do limite dela" + (f" (máx R$ {maxv:.2f})" if maxv else ""),
                             tentou_apostar=False, limite_max=maxv or 0.0)
        if re.search(r"cota[çc][õo]es mudaram|cota[çc][ãa]o (foi )?(alterad|mudou)|odds? (have |has )?changed|\bA oferta\b|oferta (mudou|foi alterad|expirou|n[ãa]o est)", corpo, re.I) \
                or _odd_mudou_no_bilhete(area, odd_slip):
            # 22/12: a odd mudou entre conferir e clicar; a casa pede para aceitar a mudança e NÃO aposta sozinha
            await limpar_fn(page)
            return Resultado(False, "a odd mudou na hora de apostar (a casa pediu para aceitar a nova odd) — NÃO apostei, limpei o bilhete",
                             tentou_apostar=False)
        if re.search(r"erro em repeti[çc][ãa]o de aposta|aposta repetida|duplicate bet", corpo, re.I):
            # 22/12 (Bianca 99play, Menos de 225,5): a casa recusou a aposta como repetida e NADA entrou (conferido no histórico)
            await limpar_fn(page)
            return Resultado(False, "a casa recusou (\"Erro em repetição de aposta\") — NÃO entrou. Limpei o bilhete.",
                             tentou_apostar=False)
        if RE_SEM_SALDO.search(corpo):
            await limpar_fn(page)
            return Resultado(False, "💸 SALDO INSUFICIENTE — a aposta NÃO entrou. Limpei o bilhete.",
                             tentou_apostar=False, sem_saldo=True)
        await page.wait_for_timeout(passo)

    area = await _txt(page, area_sel)
    erro = RE_ERRO.search(area)
    detalhe = erro.group(0) if erro else area[:400]
    await limpar_fn(page)
    if re.search(r"erro em repeti[çc][ãa]o de aposta|aposta repetida|duplicate bet", area, re.I):   # 22/12
        return Resultado(False, "a casa recusou (\"Erro em repetição de aposta\") — NÃO entrou. Limpei o bilhete.", tentou_apostar=False)
    return Resultado(False, f"cliquei em Fazer aposta mas não veio 'Aposta feita'. CONFIRA NA CASA.\nO que apareceu: {detalhe}",
                     tentou_apostar=True)


# ------------------------------------------------------------------ BR365 (barra)
async def _qtd_barra(page: Page) -> int:
    return await page.locator(ENG + '[class*="OddValue-sc-"]').count()


async def _limpar_barra(page: Page) -> bool:
    for _ in range(4):
        if await _qtd_barra(page) == 0:
            return True
        for sel in [ENG + 'button[class*="ClearAllButton"]', ENG + 'button[class*="RemoveSelectionButton"]',
                    BARRA + ' button[aria-label^="Remover"]', BARRA + ' button:has-text("Apagar")']:
            loc = page.locator(sel)
            if await loc.count():
                try:
                    await loc.first.dispatch_event("click")
                except Exception:
                    pass
                break
        await page.wait_for_timeout(700)
    return await _qtd_barra(page) == 0


async def _apostar_barra(page: Page, so: SuperOdd, card, layout, stake: float, modo: str) -> Resultado:
    if not await _limpar_barra(page):
        return Resultado(False, "o bilhete tinha seleções antigas e não consegui limpar — desisti por segurança")

    erro = await _adicionar_card(page, card, layout)
    if erro:
        return erro
    # 22/12 (Quickley br365: o bilhete aparecia, mas depois de 8 s; o 2º clique tirava a seleção de novo): espera com
    # paciência (até 25 s) e só clica de novo se o bilhete continuar vazio; depois espera mais 25 s
    async def _espera_barra(seg):
        for _ in range(seg * 2):
            if await _qtd_barra(page) >= 1:
                return True
            await page.wait_for_timeout(500)
        return False
    if not await _espera_barra(25):
        erro = await _adicionar_card(page, card, layout)
        if erro:
            return erro
        if not await _espera_barra(25):
            return Resultado(False, "cliquei na super odd (2 vezes) mas o bilhete (barra) não apareceu")
    await page.wait_for_timeout(500)

    qtd = await _qtd_barra(page)
    if qtd != 1:
        await _limpar_barra(page)
        return Resultado(False, f"o bilhete ficou com {qtd} seleções — limpei e desisti por segurança")

    odd_slip = _odd_txt(await _txt(page, ENG + '[class*="OddValue-sc-"]'))
    if odd_slip is None or abs(odd_slip - so.odd) > config.TOLERANCIA_ODD:
        await _limpar_barra(page)
        return Resultado(False, f"odd no bilhete ({odd_slip}) diferente da mensagem ({so.odd})")

    campo = page.locator(ENG + 'input[class*="StakeInput-sc-"]').first
    await campo.evaluate(JS_SET_VALOR, _fmt_valor(stake))
    await page.wait_for_timeout(700)
    total = _odd_txt(await _txt(page, ENG + '[class*="TotalsValue-sc-"]'))
    if total is None or abs(total - stake) > 0.01:
        await _limpar_barra(page)
        return Resultado(False, f"não consegui colocar o valor: bilhete mostra {total}, pedido {stake}")

    if modo != "real":
        await page.wait_for_timeout(1000)
        await _limpar_barra(page)
        return Resultado(True, f"[TESTE] bilhete montado e conferido: R$ {stake:.2f} @ {odd_slip} — NÃO apostei", valor=stake)

    await clicar(page, page.locator(BARRA).get_by_text("Fazer Aposta", exact=False).first)
    r = await _esperar_resultado(page, so, stake, odd_slip, BARRA, _limpar_barra)
    if r.limite_max:   # 21/12: de novo com o máximo da casa
        novo = r.limite_max
        await campo.evaluate(JS_SET_VALOR, _fmt_valor(novo))
        await page.wait_for_timeout(700)
        total = _odd_txt(await _txt(page, ENG + '[class*="TotalsValue-sc-"]'))
        if total is None or abs(total - novo) > 0.01:
            await _limpar_barra(page)
            return Resultado(False, f"{r.msg}; não consegui pôr R$ {novo:.2f} (bilhete mostra {total})")
        await clicar(page, page.locator(BARRA).get_by_text("Fazer Aposta", exact=False).first)
        r = await _esperar_resultado(page, so, novo, odd_slip, BARRA, _limpar_barra)
        if r.ok:
            r.msg += f" (limite da casa: R$ {novo:.2f})"
    if r.limite_max is not None and not r.ok:
        await _limpar_barra(page)
    return r
