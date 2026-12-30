"""26/12 (dono, parceria com a 1win liberada pela diretoria): aposta na 1win pelo link da tip do Peixe (Águas / Caçador).
O link do post traz o cupom compartilhado (?sharebet=CODIGO): abre o cupom já com a seleção. A conta é em USDC (o R$ do
topo é a mesma carteira em reais) -> o valor vai em dólar, pela cotação do dia. Navegador "1win" do robô, pelo proxy do dono."""
import re
from urllib.parse import urlparse, parse_qs

BASE = "https://1win.com/pt"


def link_cupom(url):
    """link do post (r1weurp.com/..., espelhos) -> https://1win.com/pt/betting/...?sharebet=X (o login é do 1win.com)."""
    u = urlparse(url)
    if "/betting/" not in u.path:
        return None
    sb = (parse_qs(u.query).get("sharebet") or [None])[0]
    if not sb:
        return None
    caminho = re.sub(r"^/(?:pt|en|es)(?=/)", "", u.path)
    return f"{BASE}{caminho}?sharebet={sb}"


JS_CUPOM = r"""() => {
  const raiz = document.querySelector('[data-scope=Betslip]');
  const topo = raiz ? raiz.parentElement : null;
  const carteira = topo ? [...topo.querySelectorAll('*')].map(e => (e.children.length === 0 ? (e.innerText||'') : '')).find(t => /^(USDC|USDT|USD|BRL|R\$)\s/.test(t.trim())) : null;
  if (!raiz) return {ok: false, motivo: 'cupom não apareceu'};
  const tx = raiz.innerText || '';
  const fechar = [...raiz.querySelectorAll('button')].filter(b => !(b.innerText||'').trim());
  const input = [...raiz.querySelectorAll('input')].find(i => /quantia|valor|stake/i.test(i.placeholder||'')) || raiz.querySelector('input');
  const fazer = [...raiz.querySelectorAll('button')].find(b => /fazer uma aposta|apostar/i.test(b.innerText||''));
  const aba = [...raiz.querySelectorAll('button')].find(b => /_selected/.test(b.className||'') && /simples|m[uú]ltipla|s[ée]rie/i.test(b.innerText||''));
  return {ok: true, texto: tx.slice(0, 1500), carteira: (carteira||'').trim(), aba: aba ? aba.innerText.trim() : null,
          tem_input: !!input, valor: input ? input.value : null, fazer: fazer ? !fazer.disabled : null};
}"""


def odds_do_cupom(texto):
    """odds das seleções no cupom (linhas que são só um número tipo 1.65)."""
    return [float(x) for x in re.findall(r"(?m)^\s*(\d{1,3}\.\d{1,3})\s*$", texto or "")]


def num_br(s):
    s = str(s).strip().replace("\xa0", " ")
    s = re.sub(r"[^\d.,]", "", s)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s) if s else None


async def ler(page):
    return await page.evaluate(JS_CUPOM)


async def _goto(page, url, tentativas=3):
    """26/12: o proxy do dono às vezes recusa (ERR_INVALID_AUTH_CREDENTIALS / ERR_FAILED): tenta de novo."""
    for n in range(tentativas):
        try:
            return await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            if n == tentativas - 1 or not re.search(r"ERR_|Timeout", repr(e)):
                raise
            print("1win goto, tento de novo:", repr(e)[:80])
            await page.wait_for_timeout(5000)


def link_jogo(url):
    """26/12: o Caçador às vezes manda só o link do JOGO (sem ?sharebet) -> https://1win.com/pt/betting/match/..."""
    u = urlparse(url)
    if "/betting/match/" not in u.path:
        return None
    return BASE + re.sub(r"^/(?:pt|en|es)(?=/)", "", u.path)


JS_GRUPOS = r"""() => [...document.querySelectorAll('[data-scope=ListGroup]')].map(g => ({
  t: ((g.querySelector('[class*=_title_]') || {}).innerText || '').trim(),
  b: [...g.querySelectorAll('button')].map(b => (b.innerText || '').trim())}))"""

_GENERICO = {"fc", "sc", "cf", "ac", "fk", "sk", "cd", "club", "clube", "de", "do", "da", "the", "afc", "if", "bk", "sv", "cs"}


def _tok(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z0-9]+", s) if w not in _GENERICO}


def _lado(nome, casa, fora):
    """o time da seleção é o 1º (0) ou o 2º (1) do jogo? None se não der para saber."""
    n = _tok(nome)
    a, b = len(n & _tok(casa)), len(n & _tok(fora))
    if (nome or "").strip().lower() == (casa or "").strip().lower():
        return 0
    if (nome or "").strip().lower() == (fora or "").strip().lower():
        return 1
    return 0 if a > b else 1 if b > a else None


def _num(s):
    try:
        return float(str(s).replace(",", "."))
    except Exception:
        return None


def _rotulo(b):
    """texto do botão "Abaixo De 2.5\n2.19" -> ("Abaixo De 2.5", 2.19)."""
    ls = [l.strip() for l in (b or "").splitlines() if l.strip()]
    if len(ls) < 2 or not re.fullmatch(r"\d+(?:\.\d+)?", ls[-1]):
        return None, None
    return " ".join(ls[:-1]), float(ls[-1])


def achar_selecao(grupos, pick, jogo, slug="", odd_tip=None):
    """pick do Peixe ("Gicumbi FC - Resultado final (1X2) - 1º tempo") -> (grupo, botão, descrição) na página do jogo
    da 1win, ou (None, None, motivo). Só mercados simples conhecidos; qualquer dúvida = não acha (não aposta)."""
    if " / " in (pick or ""):
        return None, None, "tip com mais de uma seleção (múltipla) — só com o cupom pronto"
    partes = [p.strip() for p in (pick or "").split(" - ")]
    ht = len(partes) >= 3 and re.fullmatch(r"1[ºo°]\s*tempo", partes[-1], re.I)
    if ht:
        partes.pop()
    if len(partes) < 2:
        return None, None, f"não entendi a seleção {pick!r}"
    mercado, sel = partes[-1], " - ".join(partes[:-1])
    jm = re.split(r"\s+(?:x|vs\.?)\s+", jogo or "", maxsplit=1, flags=re.I)
    casa, fora = (jm + [""])[:2] if len(jm) == 2 else (None, None)
    # nomes dos times na 1win: do 1X2 (1º e 3º botão); senão do link (gicumbi-vs-etincelles)
    nomes = None
    for g in grupos:
        if re.match(r"(Resultado do tempo regulamentar|Resultado do jogo|1X2)$", g["t"], re.I):
            r = [_rotulo(b)[0] for b in g["b"]]
            r = [x for x in r if x]
            if len(r) == 3 and re.fullmatch(r"empate", r[1], re.I):
                nomes = (r[0], r[2])
                break
    if not nomes and slug:
        m = re.match(r"(.+?)-vs-(.+?)-\d+$", slug)
        if m:
            nomes = (m.group(1).replace("-", " "), m.group(2).replace("-", " "))
    if not nomes or not casa:
        return None, None, "não li os times do jogo"

    def time_de(t):
        lado = _lado(t, casa, fora)
        if lado is None:   # o post às vezes usa o nome da 1win
            lado = _lado(t, nomes[0], nomes[1])
        return None if lado is None else nomes[lado]

    suf = r"\. 1º tempo" if ht else ""
    titulos, teste = None, None
    ou = re.fullmatch(r"(?:(.+?)\s+)?(mais|menos) de ([\d.,]+)", sel, re.I)
    if re.match(r"resultado final", mercado, re.I):
        titulos = r"1º tempo\. Resultado do jogo" if ht else r"(Resultado do tempo regulamentar|Resultado do jogo|1X2)"
        alvo = "Empate" if re.fullmatch(r"empate", sel, re.I) else time_de(sel)
        teste = lambda r, o: alvo and r.lower() == alvo.lower()
    elif re.match(r"total de gols do jogo$", mercado, re.I) and ou and not ou.group(1):
        titulos = r"Totais( asiáticos)?" + suf
        lado, linha = ("Acima" if ou.group(2).lower() == "mais" else "Abaixo"), _num(ou.group(3))
        teste = lambda r, o: (m := re.fullmatch(r"(Acima|Abaixo) De ([\d.]+)", r, re.I)) and m.group(1).lower() == lado.lower() \
            and abs(float(m.group(2)) - linha) < 1e-6
    elif re.match(r"total de gols do time$", mercado, re.I) and ou and ou.group(1):
        nm = time_de(ou.group(1))
        if not nm:
            return None, None, f"não sei de qual time é {ou.group(1)!r}"
        titulos = re.escape(nm) + r" total" + suf
        lado, linha = ("Acima" if ou.group(2).lower() == "mais" else "Abaixo"), _num(ou.group(3))
        teste = lambda r, o: (m := re.fullmatch(r"(Acima|Abaixo) De ([\d.]+)", r, re.I)) and m.group(1).lower() == lado.lower() \
            and abs(float(m.group(2)) - linha) < 1e-6
    elif re.match(r"handicap de gols$", mercado, re.I) and (hm := re.fullmatch(r"(.+?)\s*\(([+-]?[\d.,]+)\)", sel)):
        nm, linha = time_de(hm.group(1)), _num(hm.group(2))
        if not nm:
            return None, None, f"não sei de qual time é {hm.group(1)!r}"
        titulos = r"Handicap( asiático)?" + suf
        teste = lambda r, o: (m := re.fullmatch(r"(.+?)\s+([+-]?\d+(?:\.\d+)?)", r)) and m.group(1).lower() == nm.lower() \
            and abs(float(m.group(2)) - linha) < 1e-6
    elif re.match(r"ambas marcam$", mercado, re.I) and re.fullmatch(r"sim|n[ãa]o", sel, re.I):
        titulos = r"Ambas (as )?(equipes|equipas )?(marcam|v[ãa]o marcar)" + suf
        alvo = "sim" if sel.lower() == "sim" else "não"
        teste = lambda r, o: r.lower().replace("nao", "não") == alvo
    elif re.match(r"empate anula", mercado, re.I):
        titulos = r"(Empate anula( a aposta)?|Vencedor sem empate|Sem empate)" + suf
        alvo = time_de(sel)
        teste = lambda r, o: alvo and r.lower() == alvo.lower()
    if not titulos:
        return None, None, f"mercado {mercado!r} ainda não automatizado na página do jogo"
    achou = []
    for gi, g in enumerate(grupos):
        if not re.fullmatch(titulos, g["t"], re.I):
            continue
        for bi, b in enumerate(g["b"]):
            r, o = _rotulo(b)
            if r and teste(r, o):
                achou.append((gi, bi, f"{g['t']} · {r} @ {o}"))
    if not achou:
        return None, None, f"não achei {sel!r} ({mercado}{' 1º tempo' if ht else ''}) na página do jogo da 1win"
    if len({a[2] for a in achou}) > 1 and odd_tip and len({a[2].rsplit(" @ ", 1)[0] for a in achou}) == 1:
        # 28/12 (Leek x Alfreton, Caçador): o mesmo "Totais · Acima De 3.0" aparece 2 vezes com odds diferentes (1,89 e
        # 1,87) -> só o que tem a odd da tip; nenhum ou mais de um com ela = continua recusando
        mesma = [a for a in achou if (o := _num(a[2].rsplit(" @ ", 1)[1])) and abs(o - odd_tip) < 0.005]
        if len(mesma) == 1:
            return mesma[0]
    if len({a[2] for a in achou}) > 1:
        return None, None, "achei mais de uma opção parecida: " + " | ".join(a[2] for a in achou[:3])
    return achou[0]


async def abrir_jogo(page, url, pick, jogo, espera_s=30, odd_tip=None):
    """link só do jogo: abre a página, acha o mercado da tip e clica -> mesmo retorno do abrir()."""
    alvo = link_jogo(url)
    if not alvo:
        return False, "link da 1win sem cupom nem jogo", None, {}
    await _goto(page, alvo)
    grupos = []
    for _ in range(espera_s // 2):
        await page.wait_for_timeout(2000)
        try:
            grupos = await page.evaluate(JS_GRUPOS)
        except Exception:
            continue
        if len(grupos) >= 2:
            break
    if not grupos:
        return False, "a página do jogo abriu sem mercados (jogo saiu da casa?)", None, {}
    await limpar(page)
    gi, bi, desc = achar_selecao(grupos, pick, jogo, urlparse(alvo).path.rstrip("/").split("/")[-1], odd_tip)
    if gi is None:
        return False, desc, None, {}
    print("1win jogo:", desc)
    await page.locator("[data-scope=ListGroup]").nth(gi).locator("button").nth(bi).click(timeout=10000)
    ok, msg, odd, info = await _esperar_cupom(page, espera_s)
    if ok:
        info["selecao"] = desc
    return ok, msg, odd, info


async def abrir(page, url, espera_s=30, pick=None, jogo=None, odd_tip=None, n_sel=1):
    """abre o cupom compartilhado -> (ok, msg, odd, info). Sem ?sharebet: vai pela página do jogo (abrir_jogo)."""
    alvo = link_cupom(url)
    if not alvo:
        if pick and link_jogo(url):
            return await abrir_jogo(page, url, pick, jogo, espera_s, odd_tip)
        return False, "link da 1win sem o código do cupom (sharebet)", None, {}
    await _goto(page, alvo)
    return await _esperar_cupom(page, espera_s, n_sel)


async def _esperar_cupom(page, espera_s=30, n_sel=1):
    info = {}
    for _ in range(espera_s // 2):
        await page.wait_for_timeout(2000)
        try:
            info = await ler(page)
        except Exception:
            continue
        if info.get("ok") and odds_do_cupom(info.get("texto")) and info.get("tem_input"):
            break
    if not info.get("ok"):
        return False, info.get("motivo") or "cupom não abriu", None, info
    odds = odds_do_cupom(info.get("texto"))
    if not odds:
        if re.search(r"entrar|login", (await page.evaluate("document.body.innerText.slice(0,300)")) or "", re.I) and \
                not re.search(r"ID \d{6,}", await page.evaluate("document.body.innerText.slice(0,400)")):
            return False, "a 1win está deslogada", None, info
        return False, "o cupom abriu vazio (a seleção saiu da casa?)", None, info
    if n_sel > 1 and len(odds) == n_sel + 1:
        # 29/12 (Padovan 12:16 "3 seleções" numa dupla; Lemos "Quadra Cards" "5 seleções"): a odd TOTAL da múltipla também é
        # uma linha só com número -> tira a que é o produto das outras (múltipla = produto das seleções)
        import math
        for k in range(len(odds)):
            resto = odds[:k] + odds[k + 1:]
            if abs(math.prod(resto) - odds[k]) <= max(0.02, odds[k] * 0.02):
                odds = resto
                break
    if len(odds) > 1 and len(odds) != n_sel:
        return False, (f"o cupom veio com {len(odds)} seleções e a tip tem {n_sel}" if n_sel > 1
                       else f"o cupom veio com {len(odds)} seleções (a tip é simples)"), None, info
    if len(odds) > 1:   # 29/12 (dono: "automatiza múltipla da 1win também, o padovan manda bastante dessas")
        if not re.search(r"m[uú]ltipla", info.get("aba") or "", re.I):
            try:
                await page.locator("[data-scope=Betslip] button", has_text=re.compile(r"^\s*M[uú]ltipla", re.I)).first.click(timeout=5000)
                await page.wait_for_timeout(1500)
                info = await ler(page)
            except Exception:
                pass
        if not re.search(r"m[uú]ltipla", info.get("aba") or "", re.I):
            return False, f"o cupom tem {len(odds)} seleções mas não consegui deixar na aba Múltipla", None, info
        if re.search(r"suspens|bloquead|indispon", info.get("texto") or "", re.I):
            return False, "alguma seleção da múltipla está suspensa na 1win agora", None, info
        total = 1.0
        for o in odds:
            total *= o
        # odd da múltipla = produto das seleções; o "Possível vitória" (onewin_ponte confere valor x odd, 2%) garante que a
        # casa está pagando isso mesmo
        return True, "", round(total, 2), info
    if re.search(r"suspens|bloquead|indispon", info.get("texto") or "", re.I):
        return False, "mercado suspenso na 1win agora", None, info
    return True, "", odds[0], info


def saldo_usd(info):
    c = (info or {}).get("carteira") or ""
    return num_br(c) if re.match(r"(USDC|USDT|USD)\s", c) else None


async def por_valor(page, usd):
    campo = page.locator("[data-scope=Betslip] input").first
    try:
        await campo.click(timeout=8000)
    except Exception:   # 26/12 (Hull x Liverpool, 30 s no clique): algo na frente do campo -> foca direto
        try:
            await page.keyboard.press("Escape")
            await campo.click(timeout=4000, force=True)
        except Exception:
            await campo.evaluate("e => e.focus()")
    await campo.fill("")
    await campo.type(f"{usd:.2f}", delay=40)
    await page.wait_for_timeout(1200)
    v = await campo.input_value()
    print(f"1win: campo valor = {v!r} (queria {usd:.2f})")
    try:
        return abs(num_br(v) - usd) < 0.011
    except Exception:
        return False


def ganho(info):
    m = re.search(r"Poss[íi]vel vit[óo]ria\s*\n?\s*(?:USDC|USDT|USD|R\$|BRL)?\s*([\d.,]+)", (info or {}).get("texto") or "", re.I)
    return num_br(m.group(1)) if m else None


async def limpar(page):
    """tira as seleções do cupom (o X de cada item; senão a lixeira ao lado de Simples/Múltipla/Série)."""
    for _ in range(5):
        try:
            info = await ler(page)
            if not odds_do_cupom(info.get("texto")):
                return True
            # 26/12: a lixeira (trash.svg) ao lado de Simples/Múltipla/Série esvazia o cupom; pode pedir confirmação
            await page.locator("[data-scope=Betslip] button:has([style*='trash.svg'])").first.click(timeout=5000, force=True)
            await page.wait_for_timeout(800)
            conf = page.locator("button", has_text=re.compile(r"^\s*(Sim|Limpar|Excluir|Remover|Confirmar|OK)\s*$", re.I))
            if await conf.count():
                await conf.first.click(timeout=3000, force=True)
            await page.wait_for_timeout(1000)
        except Exception as e:
            print("1win limpar:", repr(e)[:120])
            await page.wait_for_timeout(1000)
    return False


async def apostar(page):
    """clica em "Fazer uma aposta" e espera a confirmação -> (ok, msg)."""
    botao = page.locator("[data-scope=Betslip] button", has_text=re.compile(r"Fazer uma aposta", re.I)).first
    await botao.click()
    for _ in range(15):
        await page.wait_for_timeout(1000)
        try:
            t = await page.evaluate("document.body.innerText")
        except Exception:
            continue
        if re.search(r"aposta (foi )?(aceita|feita|realizada|registrada)|sua aposta|bet (accepted|placed)", t, re.I):
            return True, "a 1win confirmou"
        if m := re.search(r"(saldo insuficiente|fundos insuficientes|cota[cç][aã]o (mudou|alterada)|odds? (mudou|mudaram)|limite[^\n]{0,60}|erro[^\n]{0,60})", t, re.I):
            return False, f"a 1win recusou: {m.group(1)[:90]}"
    return False, "cliquei em Fazer uma aposta mas não veio a confirmação (contei como feita? CONFIRA NA CASA)"
