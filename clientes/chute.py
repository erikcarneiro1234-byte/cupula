"""31/12 (Victor: "Quero add a chutedasorte"; "Os grupos ja enviam ela"): leitura das tips da Chute da Sorte (br-chutedasorte.com).

O link da tip do Peixe traz a aposta: /matches/106155?peixe=y.BASE64([{"j":106155,"k":"c|handicap|away|1.5","o":2.17}])
  c|mercado|lado|linha  = mercado comum (total_goals, ht_total_goals, 1x2, handicap, asian_handicap...)
  n|título|seleção|linha = o mercado pelo nome escrito na casa (jogador, "Total de gols Asiático"...)
No handicap a linha do link é SEMPRE a do mandante: "away|1.5" = visitante -1,5. Mandante/visitante são os da CASA e podem vir trocados na tip (Girino 6437: a tip põe o
Victoriaville primeiro e o link diz away) -> o time vale pelo nome. O link só vale se bater com o 📌 da tip."""
import base64
import json
import re
import unicodedata

CASA_RE = r"(?:br[\s\-]*)?chute\s*da\s*sorte(?:\.\w+)?"
_LINK = re.compile(r"br-chutedasorte\.\w+/matches/(\d+)\?(?:\S*?[?&;])?peixe=(y\.[\w\-]+)")


def chave(u):
    """link da tip -> "jogo?y.CODIGO", ou None."""
    m = _LINK.search(u or "")
    return f"{m.group(1)}?{m.group(2)}" if m else None


def _sem(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", s)).strip()


def _num(s):
    try:
        return float(str(s).replace(",", ".").replace("+", ""))
    except ValueError:
        return None


def selecao(sb):
    """-> {"e", "tipo", "merc", "lado", "linha", "odd"} (linha do handicap já do lado apostado), ou None."""
    m = re.fullmatch(r"(\d+)\?y\.([\w\-]+)", sb or "")
    if not m:
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(m.group(2) + "=" * (-len(m.group(2)) % 4)))
        if len(d) != 1 or str(d[0]["j"]) != m.group(1):   # múltipla, ou o código é de outro jogo
            return None
        tipo, merc, lado, linha = str(d[0]["k"]).split("|")
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    if tipo not in ("c", "n"):
        return None
    n = _num(linha) if linha else None
    if linha and n is None:
        return None
    if tipo == "c" and "handicap" in merc:
        if n is None or lado not in ("home", "away"):
            return None
        n = -n + 0.0 if lado == "away" else n
    return {"e": m.group(1), "tipo": tipo, "merc": merc, "lado": lado, "linha": n, "odd": _num(d[0].get("o"))}


def _time_da_tip(pick, times):
    """0 = mandante, 1 = visitante, None = não sei (a tip tem que começar pelo nome do time)."""
    p = _sem(re.split(r"\s*(?:\([+\-]?\d|\s-\s)", pick)[0])
    bate = [i for i, x in enumerate(times) if p and p == _sem(x)]
    return bate[0] if len(bate) == 1 else None


def confere(s, jogo, pick):
    """o link e o texto da tip dizem a mesma aposta? -> None (sim) ou o motivo."""
    times = [x.strip() for x in re.split(r"\s+x\s+", jogo or "")]
    p = _sem(pick)
    if s["tipo"] == "c" and s["lado"] in ("home", "away", "draw"):
        if s["lado"] == "draw":
            if not p.startswith("empate"):
                return "o link é no empate e a tip não"
        else:
            if len(times) != 2:
                return "não li os dois times"
            i = _time_da_tip(pick, times)
            if i is None:
                return "o time da tip não é nenhum dos dois do jogo"
            s["time"], s["outro"] = times[i], times[1 - i]   # na casa, o botão é conferido pelo NOME do time
        if "handicap" in s["merc"]:
            m = re.search(r"\(([+\-]?\d+(?:[.,]\d+)?)\)", pick or "")
            if not m or _num(m.group(1)) != s["linha"]:
                return "a linha do handicap do link não é a da tip"
        elif re.search(r"\([+\-]?\d+(?:[.,]\d+)?\)", pick or ""):
            return "a tip é handicap e o link não"
    elif s["linha"] is not None:
        m = re.search(r"\b(mais|menos) de (\d+(?:[.,]\d+)?)", pick or "", re.I)
        lado = "mais" if re.match(r"over|mais", s["lado"], re.I) else "menos" if re.match(r"under|menos", s["lado"], re.I) else None
        if not m or not lado or m.group(1).lower() != lado or _num(m.group(2)) != s["linha"]:
            return "o mais/menos ou a linha do link não é a da tip"
        if s["tipo"] == "n" and (j := re.match(r"(.+?) \(", s["merc"])) and not p.startswith(_sem(j.group(1)) + " "):
            return "o jogador do link não é o da tip"
    else:
        return "mercado que ainda não sei conferir"
    if bool(re.search(r"1.? tempo|1.? metade", _sem(pick))) != bool(re.match(r"ht_|h1_", s["merc"]) or re.search(r"1.? (?:tempo|metade)", _sem(s["merc"]))):
        return "tempo do jogo (1º tempo ou jogo todo) diferente no link e na tip"
    if re.search(r"\b(?:[2-4]o? (?:tempo|quarto|periodo)|1o? (?:quarto|periodo))\b", p) and s["tipo"] == "c":
        return "período que ainda não sei conferir"
    return None


def ler(texto, OP):
    """leitor da Chute da Sorte para o apostador.LEITORES: dict, None ou {"esperar": True}."""
    t = OP.ler(texto or "", CASA_RE, chave)
    if not t or t.get("esperar"):
        return t
    s = selecao(t.get("sb"))
    if not s:
        return None
    if mot := confere(s, t.get("jogo"), t.get("pick")):
        print(f"chute da sorte: {mot}: {t.get('jogo')} | {t.get('pick')} | {s}", flush=True)
        return None
    return dict(t, ch=s)


# ------------------------------------------------------------------ bilhete
# Página do jogo (vista em 31/12, sem conta): a própria página recebe /api/matches/ID, e cada seleção traz "canonical" {market, outcome,
# line} = o código do link da tip. Isso diz o mercado certo (no hóquei há "tempo regular" e "inclui tempo extra" com a mesma linha).
# Na tela: div.market > button.odd-pickable[title="Mais de 6"]; fora de div.market há odds de OUTROS jogos (lista do lado).
# O título pode vir com o selo "CA" (Criar aposta) colado: não faz parte do nome.
# Bilhete: aside.slip. Sem conta o botão é "Gerar pré-bilhete" (não é aposta): só clica quando ele diz Apostar.
BASE = "https://br-chutedasorte.com"
NOME = "Chute da Sorte"
FORA_CONTA = "a Chute da Sorte não está logada (conecte de novo no painel) — não apostei"


def mercados(d):
    """todos os mercados ({name, selections}) da resposta do jogo, onde quer que estejam."""
    if isinstance(d, dict):
        if isinstance(d.get("selections"), list) and d.get("name"):
            yield d
        else:
            for x in d.values():
                yield from mercados(x)
    elif isinstance(d, list):
        for x in d:
            yield from mercados(x)


def achar(dados, s, pick):
    """seleção da tip na resposta do jogo -> ({"mercado", "sel", "linha", "odd"}, None) ou (None, motivo)."""
    bruta = None if s["linha"] is None else (-s["linha"] + 0.0 if s["tipo"] == "c" and s["lado"] == "away" and "handicap" in s["merc"] else s["linha"])
    out = []
    for m in mercados(dados):
        for x in m["selections"]:
            c, n = x.get("canonical") or {}, _num(x.get("line")) if x.get("line") is not None else None
            if s["tipo"] == "c":
                cl = _num(c.get("line")) if c.get("line") is not None else None
                ok = c.get("market") == s["merc"] and c.get("outcome") == s["lado"] and cl == bruta
            else:
                ok = m["name"] == s["merc"] and x.get("name") == s["lado"] and n == s["linha"]
            if ok:
                out.append({"mercado": m["name"], "sel": str(x.get("name") or ""), "linha": n, "odd": _num(x.get("price"))})
    if not out:
        return None, "🚫 a linha não está mais na Chute da Sorte — pulei"
    if len({(o["mercado"], o["sel"], o["linha"]) for o in out}) > 1:
        return None, "achei mais de um mercado para a mesma tip na Chute da Sorte — não arrisquei"
    a = out[0]
    if s.get("time"):   # mandante/visitante da casa: o nome do time tem que ser o da tip
        w = lambda z: {p for p in _sem(z).split() if len(p) > 2}
        if len(w(a["sel"]) & w(s["time"])) <= len(w(a["sel"]) & w(s["outro"])):
            return None, f"o time do link na casa é {a['sel']} e a tip é {s['time']} — não apostei"
    if s["tipo"] == "c" and "handicap" in s["merc"] and a["linha"] != s["linha"]:
        return None, "a linha do handicap na casa não é a da tip — não apostei"
    if re.search(r"prorrog|tempo extra|overtime", pick or "", re.I) and re.search(r"tempo regular", a["mercado"], re.I):
        return None, "a tip conta a prorrogação e o mercado da casa não — não apostei"
    return a, None


JS_MARCAR = r"""(a) => {
  document.querySelectorAll('[data-robo-alvo]').forEach(e => e.removeAttribute('data-robo-alvo'));
  const nz = s => (s || '').replace(/°/g, 'º').replace(/\s+/g, ' ').trim();
  const certo = b => { const t = nz(b.getAttribute('title')); if (a.linha === null) return t === nz(a.sel);
    const m = t.match(/^(.*?)\s*([+-]?\d+(?:[.,]\d+)?)$/); return !!m && m[1] === nz(a.sel) && parseFloat(m[2].replace(',', '.')) === a.linha; };
  const ms = [...document.querySelectorAll('div.market')].filter(m => { const h = m.querySelector('.market-head > span:not(.ca-badge)') || m.querySelector('.market-head'); return h && nz(h.textContent) === nz(a.mercado); });
  const bs = ms.flatMap(m => [...m.querySelectorAll('button.odd-pickable')]).filter(certo);
  if (bs.length === 1) { bs[0].setAttribute('data-robo-alvo', '1'); bs[0].scrollIntoView({block: 'center'}); return {n: 1}; }
  let abriu = 0;
  if (!bs.length) ms.forEach(m => m.querySelectorAll('button.show-all, .market-head[aria-expanded=false]').forEach(x => { x.click(); abriu++; }));
  return {n: bs.length, ms: ms.length, abriu};
}"""
JS_BILHETE = r"""() => {
  const q = (s, e) => { let x = (e || document).querySelector(s); if (x) { x = x.cloneNode(true); x.querySelectorAll('.ca-badge').forEach(c => c.remove()); } return x ? (x.textContent || '').replace(/\s+/g, ' ').trim() : null; };
  const vis = e => !!e && e.offsetParent !== null;
  const s = document.querySelector('aside.slip'), i = s && s.querySelector('.slip-pick-row input'), b = s && s.querySelector('.slip-place');
  const k = s && s.querySelector('a.slip-pick-match'), ab = document.querySelector('a.topbar-bets');
  return {n: s ? s.querySelectorAll('.slip-pick-row').length : 0, sel: q('.slip-pick-label', s || document.createElement('i')), mercado: s && q('.slip-pick-market', s),
    odd: s && q('.slip-price-num', s), jogo: k ? k.getAttribute('href') : null, valor: i ? i.value : null, campo: vis(i), retorno: s && q('.slip-return dd', s),
    botao: b ? (b.textContent || '').replace(/\s+/g, ' ').trim() : null, ligado: !!b && !b.disabled, texto: s ? (s.innerText || '') : '',
    fora: vis(document.querySelector('button.account-signin')), saldo: q('.wallet-balance'),
    abertas: ((ab && ab.getAttribute('aria-label') || '').match(/\((\d+) em aberto\)/) || [])[1] || null,
    avisos: [...document.querySelectorAll('[role=alert],[role=status],[role=dialog],[class*=toast]')].filter(vis).map(e => (e.innerText || '').trim()).filter(Boolean).join('\n')};
}"""


def reais(s):
    m = re.search(r"\d[\d.]*(?:,\d{1,2})?", str(s or ""))
    return float(m.group(0).replace(".", "").replace(",", ".")) if m else None


async def limpar(page):
    for _ in range(3):
        if not (await page.evaluate(JS_BILHETE))["n"]:
            return True
        await page.evaluate("() => { const b = document.querySelector('aside.slip .slip-clear') || document.querySelector('aside.slip .slip-remove'); if (b) b.click(); }")
        await page.wait_for_timeout(1000)
    return not (await page.evaluate(JS_BILHETE))["n"]


async def _conta(page, tenta=12):
    """bilhete/topo depois que a casa reconheceu a conta (saldo na tela) ou mostrou o Entrar."""
    b = {}
    for _ in range(tenta):
        b = await page.evaluate(JS_BILHETE)
        if b["saldo"]:
            break
        await page.wait_for_timeout(1000)
    return b


async def _entrou(page, antes, brl):
    """depois do clique, com a página aberta de novo: True entrou, False não entrou (saldo E apostas em aberto iguais), None não sei."""
    try:
        await page.reload(wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(4000)
        d = await _conta(page)
    except Exception:
        return None
    s0, s1 = reais(antes["saldo"]), reais(d["saldo"])
    if antes["abertas"] and d["abertas"] and int(d["abertas"]) > int(antes["abertas"]):
        return True
    if s0 is None or s1 is None:
        return None
    if abs((s0 - s1) - brl) < 0.02:
        return True
    return False if abs(s0 - s1) < 0.011 and antes["abertas"] == d["abertas"] else None


async def apostar(page, t, brl, real, minimo, A):
    """A = o módulo apostador (_odd_ok, _recusa, clicou, _gs, _r, P)."""
    s, txt = t.get("ch") or {}, A._r(brl)
    if not s.get("e"):
        return False, "a tip não trouxe a seleção da Chute da Sorte", None, txt
    cam, dados = f"/api/matches/{s['e']}", None
    async with page.expect_response(lambda r: r.url.split("?")[0].endswith(cam) and r.status == 200, timeout=45000) as esp:
        await page.goto(f"{BASE}/matches/{s['e']}?aba=todos", wait_until="domcontentloaded", timeout=60000)
    dados = await (await esp.value).json()
    a, mot = achar(dados, s, t.get("pick"))
    if not a:
        return False, mot, None, txt
    if (e := A._odd_ok(a["odd"], minimo, t)):
        return False, e, a["odd"], txt
    try:
        await page.locator("div.market").first.wait_for(timeout=20000)
    except Exception:
        return False, "a página do jogo da Chute da Sorte não carregou — não apostei", a["odd"], txt
    await page.evaluate("() => { const b = document.querySelector('.cookie-notice-only'); if (b) b.click(); }")   # aviso de cookies: só os necessários
    antes = t["_ch_antes"] = await _conta(page, 12 if real else 3)
    if real and not antes["saldo"]:
        return False, FORA_CONTA if antes["fora"] else "não li o saldo na Chute da Sorte — não apostei", a["odd"], txt
    saldo = reais(antes["saldo"])
    A._gs(page, saldo)
    if real and saldo is not None and saldo + 1e-9 < brl:
        return False, f"💸 saldo insuficiente na Chute da Sorte: {A._r(saldo)}, a aposta precisa de {txt} — não apostei", a["odd"], txt
    if not await limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", a["odd"], txt
    r = {}
    for _ in range(6):   # as linhas escondidas atrás do "Mostrar todos" abrem na 1ª volta
        r = await page.evaluate(JS_MARCAR, a)
        if r["n"]:
            break
        await page.wait_for_timeout(1200)
    if r["n"] != 1:
        return False, ("achei a mesma linha duas vezes na tela — não arrisquei" if r["n"] else f"não achei \"{a['mercado']}\" na tela da Chute da Sorte — não apostei"), a["odd"], txt
    await page.evaluate("() => document.querySelector('[data-robo-alvo]').click()")   # (a odd "rola" na tela: o clique comum fica esperando)
    b = {}
    for _ in range(12):
        await page.wait_for_timeout(500)
        b = await page.evaluate(JS_BILHETE)
        if b["n"]:
            break
    if b.get("n") and not b["campo"]:   # bilhete recolhido na barra
        await page.evaluate("() => { const x = document.querySelector('aside.slip .slip-bar[aria-expanded=false]'); if (x) x.click(); }")
        await page.wait_for_timeout(1200)
        b = await page.evaluate(JS_BILHETE)

    async def para(msg, odd=None):
        await limpar(page)
        return False, msg, odd or a["odd"], txt
    if b.get("n") != 1:
        return await para(f"o bilhete ficou com {b.get('n', 0)} seleções — limpei")
    nz = lambda z: re.sub(r"\s+", " ", str(z or "").replace("°", "º")).strip()
    m = re.fullmatch(r"(.*?)\s*([+\-]?\d+(?:[.,]\d+)?)", nz(b["sel"])) if a["linha"] is not None else None
    if not str(b["jogo"] or "").split("?")[0].endswith(f"/matches/{s['e']}") or nz(b["mercado"]) != nz(a["mercado"]) \
            or (nz(b["sel"]) != nz(a["sel"]) if a["linha"] is None else not m or m.group(1) != nz(a["sel"]) or _num(m.group(2)) != a["linha"]):
        return await para(f"o bilhete mostra outra aposta ({nz(b['mercado'])}: {nz(b['sel'])}) — não apostei")
    odd, info = _num(b["odd"]), f"{nz(b['mercado'])}: {nz(b['sel'])}"
    if (e := A._odd_ok(odd, minimo, t)):
        return await para(e, odd)
    if not b["campo"]:
        return await para("não achei o campo do valor no bilhete da Chute da Sorte — não apostei", odd)
    campo = page.locator("aside.slip .slip-pick-row input").first
    try:
        await campo.click(timeout=5000)
        await campo.fill("")
        await campo.type(A.P._fmt_valor(brl), delay=40)
    except Exception:
        await campo.fill(A.P._fmt_valor(brl), force=True)
    for _ in range(8):   # o retorno sobe contando até o valor final
        await page.wait_for_timeout(700)
        b = await page.evaluate(JS_BILHETE)
        ret = reais(b["retorno"])
        if ret and abs(ret - brl * odd) <= max(0.05, brl * odd * 0.002):
            break
    else:
        return await para(f"o bilhete mostra retorno {b['retorno']} e esperava {brl * odd:.2f} — não apostei", odd)
    if b["n"] != 1 or _num(b["odd"]) != odd or abs((reais(b["valor"]) or 0) - brl) > 0.009:
        return await para("o bilhete mudou enquanto eu punha o valor — não apostei", odd)
    if not real:
        await limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido ({info}), {txt} @ {odd} — não apostei" + (" (a conta não está logada)" if b["fora"] else ""), odd, txt
    rot = str(b["botao"] or "")
    if b["fora"] or re.search(r"pr[ée].?bilhete|entrar", rot, re.I):
        return await para(FORA_CONTA, odd)
    if not b["ligado"] or not re.match(r"(fazer aposta|apostar|confirmar)\b", rot, re.I):
        print(f"chute da sorte: botão que não conheço: {rot!r} | {b['texto'][-400:]!r}", flush=True)
        return await para(f"o botão do bilhete da Chute da Sorte diz \"{rot[:60]}\" e eu não conheço — não apostei", odd)
    velho = set((b["texto"] + "\n" + b["avisos"]).splitlines())
    A.clicou()
    try:
        await page.locator("aside.slip .slip-place").first.click(timeout=8000)
    except Exception as e:   # pode ter clicado: NUNCA clica de novo
        print("chute da sorte: clique no apostar:", repr(e)[:150], flush=True)
    novas = []
    for _ in range(20):
        await page.wait_for_timeout(1000)
        try:
            d = await page.evaluate(JS_BILHETE)
        except Exception:
            continue
        novas += [l.strip() for l in (d["texto"] + "\n" + d["avisos"]).splitlines() if l.strip() and l not in velho and l.strip() not in novas]
        if antes["abertas"] and d["abertas"] and int(d["abertas"]) > int(antes["abertas"]):
            return True, f"✅ {txt} @ {odd} · {info}", odd, txt
        if re.search(r"insuficiente|recusad|\berro\b|limite|m[áa]xim|mudou|mudaram|suspens|indispon|n[ãa]o (?:foi )?poss[íi]vel", " ".join(novas), re.I):
            break
    viu = " | ".join(novas)[:300]
    e = await _entrou(page, antes, brl)
    print(f"chute da sorte: depois do clique (R$ {brl:.2f}, saldo {antes['saldo']}) entrou={e}; a casa mostrou: {viu!r}", flush=True)
    if e:
        return True, f"✅ {txt} @ {odd} · {info} (conferi pelo saldo/apostas em aberto)", odd, txt
    if e is None:
        return False, "cliquei em apostar na Chute da Sorte e não consegui conferir. CONFIRA NA CASA (pode ter entrado)", odd, txt
    await limpar(page)
    return False, A._recusa(NOME, viu or "não disse o motivo") + " — não entrou: o saldo continuou igual", odd, txt
