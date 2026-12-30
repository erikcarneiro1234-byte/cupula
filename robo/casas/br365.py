"""28/12 (dono: "pode ligar de todas e deixa no jeito pro painel também"): tips de MERCADO NORMAL do Peixe na BR365.
O link do Peixe (br365.xyz/sports?peixe=a.<id>) não diz a seleção -> acha pelo texto da tip:
  1. jogo: busca da própria BR365 (/sports-native-api/api/v2/events/search?q=) pelos nomes dos times;
  2. odd: lista de mercados do jogo (/sports-native-api/api/v2/events/<id>) traduzindo a tip do Peixe (REGRAS abaixo);
     só segue com UMA odd certa (mercado + linha + lado iguais); mercado que não sei = "ainda não ensinado";
  3. clica o botão da odd na página do jogo (mesmos botões OddBoxButton da Betou) e confere o bilhete em barra
     (o mesmo das superodds da BR365, casas/plataforma.py).
Nunca aposta aqui: br365_ponte.py decide (modo teste/real em br365_modo.txt)."""
import re
import unicodedata
from difflib import SequenceMatcher

from casas import plataforma as P

BASE = "https://br365.xyz"
API = "/sports-native-api/api/v2"


# ------------------------------------------------------------------ texto
def norm(s):
    s = (s or "").replace("—", "-").replace("–", "-").replace("º", "o").replace("ª", "a")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    return re.sub(r"\s+", " ", s).strip()


def chave(s):
    return re.sub(r"[^a-z0-9.+\-()]", "", norm(s))


def _num(s):
    return float(norm(s).replace(",", "."))


def _fmt(v):
    return f"{v:g}"


def parecido(a, b):
    a, b = chave(re.sub(r"\((f|w)\)|\bfc\b|\bsc\b|\bcf\b", "", norm(a))), chave(re.sub(r"\((f|w)\)|\bfc\b|\bsc\b|\bcf\b", "", norm(b)))
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


# ------------------------------------------------------------------ a tip do Peixe
RE_LADO = re.compile(r"^(.*?)\s*\b(mais|menos) de\s+(\d+(?:[.,]\d+)?)\s*$", re.I)
RE_HC = re.compile(r"^(.*?)\s*\(([+-]?\d+(?:[.,]\d+)?)\)\s*$")


def ler_pick(pick):
    """'LA Lakers mais de 111,5 - Total de pontos do time (c/ prorrog.)' -> dict. Múltipla (' / ') = None."""
    if not pick or " / " in pick:
        return None
    partes = [p.strip() for p in pick.split(" - ")]
    if len(partes) < 2:
        return None
    sel, merc = partes[0], partes[1]
    per = partes[2] if len(partes) > 2 else ""
    d = {"sel": sel, "merc": norm(merc), "per": norm(per), "subj": None, "lado": None, "num": None, "hc": None}
    m = RE_LADO.match(sel)
    if m:
        d.update(subj=m.group(1).strip() or None, lado=m.group(2).lower(), num=_num(m.group(3)))
        return d
    m = RE_HC.match(sel)
    if m:
        d.update(subj=m.group(1).strip(), hc=_num(m.group(2)))
        return d
    d["subj"] = sel
    return d


# período do Peixe -> começo do nome do mercado na BR365
PERIODO = {"": "", "1o tempo": "1o tempo - ", "2o tempo": "2o tempo - ", "1o quarto": "primeiro quarto - "}

# mercados de jogador (basquete): Peixe -> nome na BR365 (sem o "(incluindo Prorrogação)")
JOGADOR = {
    "pontos": "pontos mais de/menos de", "total de pontos": "pontos mais de/menos de",
    "assistencias": "assistencias mais de/menos de", "total de assistencias": "assistencias mais de/menos de",
    "rebotes": "rebotes mais de/menos de", "total de rebotes": "rebotes mais de/menos de",
    "cestas de 3": "3pt conseguidos mais de/menos de", "total de arremessos de 3 pontos convertidos": "3pt conseguidos mais de/menos de",
    "pontos + rebotes + assistencias": "pontos - rebotes- assistencias mais de/menos de",
    "total de pontos + assistencias + rebotes": "pontos - rebotes- assistencias mais de/menos de",
    "pontos + rebotes": "pontos-rebotes mais de/menos de", "pontos + assistencias": "pontos-assistencias mais de/menos de",
    "rebotes + assistencias": "rebotes-assistencias mais de/menos de",
    "roubos de bola": "roubos mais de/menos de", "roubos + tocos": "bloqueios-roubos mais de/menos de",
    "total de roubos + tocos": "bloqueios-roubos mais de/menos de",
    "duplo-duplo": "para fazer um duplo duplo", "triplo-duplo": "para anotar um triple double",
}
PRORROG = " (incluindo prorrogacao)"


def regras(d, times):
    """-> lista de (chave do mercado, teste do rótulo). times = [nome casa, nome fora] da BR365."""
    m, per, subj, lado, num, hc = d["merc"], d["per"], d["subj"], d["lado"], d["num"], d["hc"]
    if per not in PERIODO:
        return []
    pre = PERIODO[per]
    c_prorrog = "(c/ prorrog.)" in m
    base = m.replace(" (c/ prorrog.)", "").strip()
    time_i = None
    if subj:
        sims = [parecido(subj, t) for t in times]
        if max(sims) >= 0.75 and abs(sims[0] - sims[1]) > 0.1:
            time_i = sims.index(max(sims))
    T = times[time_i] if time_i is not None else None
    tot = (lambda r: chave(r) == chave(f"{lado} de {_fmt(num)}")) if lado and num is not None else None
    out = []

    def add(nomes, teste):
        for n in nomes:
            out.append((chave(n), teste))

    # ---- totais do jogo
    if base in ("total de pontos do jogo", "total de gols do jogo", "total de escanteios do jogo", "total de cartoes do jogo") and not subj and tot:
        if base == "total de pontos do jogo":
            add([pre + "total" + ("" if pre else PRORROG)], tot)
        elif base == "total de gols do jogo":
            add([pre + "total de gols"] + ([] if pre else ["total" + PRORROG, "total de gols" + PRORROG]), tot)
        elif base == "total de escanteios do jogo":
            add([pre + "total de escanteios"], tot)
        else:
            add([pre + "total cartoes"], tot)
    # ---- totais do time
    elif base in ("total de pontos do time", "total de gols do time", "total de escanteios do time") and T and tot:
        if base == "total de pontos do time":
            add([pre + f"{T} total"] if pre else [f"{T} pontos totais" + PRORROG], tot)
        elif base == "total de gols do time":
            add([pre + f"{T} total"] if pre else [f"{T} - total de gols", f"{T} total" + PRORROG, f"{T} pontos totais" + PRORROG,
                                                      f"{T} total (mais/menos) (incluindo prorrogacao e disputa de penaltis)"], tot)
        else:
            add([] if pre else [f"{T} - total de escanteios"], tot)
    # ---- handicap
    elif base in ("handicap de pontos", "handicap de gols", "handicap de escanteios") and T and hc is not None:
        alvo = chave(f"{T} ({'+' if hc > 0 else ''}{_fmt(hc)})")
        alvos = {alvo} | ({chave(f"{T} (0)"), chave(f"{T} (+0)"), chave(f"{T} (-0)")} if hc == 0 else set())
        teste = lambda r: chave(r) in alvos
        if base == "handicap de escanteios":
            add([] if pre else ["escanteios handicap"], teste)
        elif base == "handicap de pontos" or c_prorrog:
            add([pre + "handicap"] if pre else ["handicap" + PRORROG], teste)
        else:
            add([pre + "handicap"], teste)
    # ---- vencedor
    elif base in ("resultado final (1x2)",) and subj:
        alvo = "empate" if norm(subj) == "empate" else (T and chave(T))
        if alvo:
            add([pre + "1x2"] if pre else ["vencedor do encontro"], lambda r: chave(r) == chave(alvo))
    elif base in ("vencedor (sem empate)", "empate anula") and T:
        teste = lambda r: chave(r) == chave(T)
        if pre:
            add([pre + "empate devolve aposta"], teste)
        elif base == "empate anula":
            add(["empate devolve aposta"], teste)
        else:
            add(["vencedor" + PRORROG], teste)
    elif base == "chance dupla" and subj:
        s = norm(subj)
        if s.endswith(" ou empate"):
            ti = [parecido(s[:-10], t) for t in times]
            if max(ti) >= 0.75:
                alvo = f"{times[ti.index(max(ti))]} ou empate"
                add([pre + "chance dupla"] if pre else ["chance dupla"], lambda r: chave(r) == chave(alvo))
    elif base == "ambas marcam" and norm(subj) in ("sim", "nao"):
        add([pre + "ambas equipes marcam"] if pre else ["ambas equipes marcam"], lambda r: chave(r) == chave(subj))
    # ---- jogador (basquete)
    elif base in JOGADOR and subj and not pre and T is None:
        nome = JOGADOR[base]
        if "duplo" in nome or "triple" in nome:
            if lado == "mais" and num == 0.5:
                add([nome + PRORROG], lambda r: re.fullmatch(re.escape(chave(subj)) + r"\([a-z]{2,4}\)", chave(r)) is not None)
        elif tot:
            fim = chave(f"{lado} {_fmt(num)}")
            add([nome + PRORROG, nome + "  (incluindo prorrogacao)"],
                lambda r: chave(r).startswith(chave(subj) + "-") and chave(r).endswith(fim))
    return out


def escolher(d, ev):
    """lista de mercados do jogo -> (mercado, odd) único ou (None, motivo)."""
    times = [c["name"] for c in ev.get("competitors") or []][:2]
    if len(times) < 2:
        return None, "o jogo na BR365 não tem os dois times"
    rs = regras(d, times)
    if not rs:
        return None, "mercado ainda não ensinado na BR365"
    achados = []
    for mk in ev.get("markets") or []:
        k = chave(mk["name"])
        for kk, teste in rs:
            if k == kk:
                for o in mk.get("odds") or []:
                    if teste(o["label"]):
                        achados.append((mk, o))
    vistos = {o["id"]: (mk, o) for mk, o in achados}
    if not vistos and " mais " in f" {norm(d.get('lado') or '')} ":
        # 28/12 (Harden 3PT 1,5 / Jokić AST 7,5): linha fora do "Mais de/Menos de" fica na escada só de "mais"
        # ("3pt conseguidos (incluindo Prorrogação)", "Assistências (incluindo Prorrogação)")
        esc = [(kk.replace("maisdemenosde", ""), t) for kk, t in rs if "maisdemenosde" in kk]
        for mk in ev.get("markets") or []:
            k = chave(mk["name"])
            for kk, teste in esc:
                if k == kk:
                    for o in mk.get("odds") or []:
                        if teste(o["label"]):
                            vistos[o["id"]] = (mk, o)
    if not vistos:
        return None, "essa linha não está na BR365"
    if len(vistos) > 1:
        return None, f"achei {len(vistos)} linhas parecidas na BR365 — NÃO arrisquei"
    mk, o = next(iter(vistos.values()))
    if o.get("status") not in (0, None):
        return None, "a BR365 está com essa linha suspensa"
    return (mk, o), f"{mk['name']} : {o['label']} @{o['price']}"


# ------------------------------------------------------------------ BR365 (dentro da página)
JS_GET = "async (u) => { const r = await fetch(u); if (!r.ok) return {erro: r.status}; return await r.json(); }"


async def _api(page, caminho):
    if "br365" not in page.url:
        await page.goto(BASE + "/sports", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(3000)
    return await page.evaluate(JS_GET, API + caminho)


def _times_do_jogo(jogo):
    p = re.split(r"\s+(?:x|vs\.?)\s+", jogo or "", maxsplit=1, flags=re.I)
    return [p[0].strip(), p[1].strip()] if len(p) == 2 else None


async def achar_jogo(page, jogo):
    tj = _times_do_jogo(jogo)
    if not tj:
        return None, "não li os times da tip"
    vistos, melhor = set(), (0, None)
    for t in tj:
        termos = sorted([w for w in re.findall(r"[A-Za-zÀ-ú0-9]{4,}", t)], key=len, reverse=True)[:2] or [t]
        for q in termos:
            r = await _api(page, "/events/search?q=" + q)
            for e in ((r or {}).get("data") or {}).get("events") or []:
                if e["id"] in vistos:
                    continue
                vistos.add(e["id"])
                cs = [c["name"] for c in e.get("competitors") or []][:2]
                if len(cs) < 2:
                    continue
                s = min(parecido(tj[0], cs[0]), parecido(tj[1], cs[1]))
                if s > melhor[0]:
                    melhor = (s, e)
        if melhor[0] >= 0.75:
            break
    if melhor[0] < 0.75:
        return None, "não achei esse jogo na BR365"
    return melhor[1], None


async def achar(page, jogo, pick):
    """-> (jogo da BR365, mercado, odd, info) ou (None, None, None, motivo)."""
    d = ler_pick(pick)
    if not d:
        return None, None, None, "não entendi a tip (múltipla ou formato novo)"
    e, erro = await achar_jogo(page, jogo)
    if not e:
        return None, None, None, erro
    r = await _api(page, f"/events/{e['id']}")
    ev = ((r or {}).get("data") or {}).get("event")
    if not ev:
        return None, None, None, "a BR365 não abriu os mercados do jogo"
    x, info = escolher(d, ev)
    if not x:
        return None, None, None, info
    return ev, x[0], x[1], info


def url_jogo(ev):
    return (f"{BASE}/sports#/sport/{ev['sportId']}/category/{ev['categoryId']}/championship/{ev['championshipId']}"
            f"/event/{ev['id']}")


JS_CLICA = r"""([cab, rot, preco]) => {
  const nz = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[—–]/g, '-').replace(/º/g, 'o')
    .toLowerCase().replace(/(\d),(\d)/g, '$1.$2').replace(/[^a-z0-9.+\-()]/g, '');
  const all = []; const walk = n => { for (const c of n.children || []) { all.push(c); if (c.shadowRoot) walk(c.shadowRoot); walk(c); } };
  walk(document);
  const achados = [];
  for (const b of all.filter(e => /OddBoxButton/.test((e.className || '').toString()))) {
    let m = b, h = '';
    for (let k = 0; k < 10 && m; k++) { m = m.parentElement;
      const hh = m && [...m.querySelectorAll('*')].find(x => x.children.length === 0 && nz(x.textContent) === cab);
      if (hh) { h = cab; break; } }
    if (h !== cab) continue;
    const t = nz(b.textContent);
    if (t.startsWith(rot) && Math.abs(parseFloat(t.slice(rot.length)) - preco) < 0.015) achados.push(b);
  }
  if (achados.length !== 1) return achados.length;
  achados[0].scrollIntoView({block: 'center'}); achados[0].click(); return 'ok';
}"""

JS_ABA = r"""(nome) => {
  const nz = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const all = []; const walk = n => { for (const c of n.children || []) { all.push(c); if (c.shadowRoot) walk(c.shadowRoot); walk(c); } };
  walk(document);
  const t = all.find(e => (e.tagName === 'BUTTON' || e.getAttribute('role') === 'tab' || e.tagName === 'A') && nz(e.textContent) === nz(nome));
  if (t) { t.click(); return true; } return false;
}"""


# 28/12: a BR365 usa a SDK da Altenar (window.altenarWSDK). É o que o próprio site chama quando se toca numa odd:
# toggleSelections({selections: [seleção], oddIds: [id]}) — a seleção montada igual ao site (função tS do site)
JS_POR = r"""([e, t, a]) => {
  const w = window.altenarWSDK; if (!w || !w.toggleSelections) return 'sem altenarWSDK';
  const [n, l] = e.competitors;
  const raw = {odd: {id: a.id, name: a.label, typeId: a.typeId, price: a.price, oddStatus: a.status, isMB: false, offers: a.offers,
      ...(a.typeId === 1 && n ? {competitorId: n.id} : a.typeId === 3 && l ? {competitorId: l.id} : {})},
    market: {id: t.id, name: t.name, typeId: t.typeId, isMB: false, sportMarketId: 0, oddIds: t.odds.map(x => x.id)},
    event: {id: e.id, name: e.name, sportId: e.sportId, catId: e.categoryId, champId: e.championshipId, startDate: e.startDate,
      status: e.live ? 1 : 0, marketIds: [t.id], competitorIds: e.competitors.map(x => x.id), isBooked: false, isParlay: false,
      hasStream: false, hasStats: false, sc: e.competitors.length, mc: 0, et: 0, rc: false, pitchers: [], extraInfo: ''},
    competitors: e.competitors.map(x => ({id: x.id, name: x.name})), championship: {id: e.championshipId, name: e.championship},
    category: {id: e.categoryId, name: e.category}, sport: {id: e.sportId, typeId: e.sportType, name: ''},
    widgetInfo: {widget: 97, page: null, tabIndex: null, tipsterId: null, suggestionType: null}};
  w.toggleSelections(JSON.parse(JSON.stringify({selections: [raw], oddIds: [a.id], boostedOddIds: [], totoCampaigns: [],
    betBuilderExplode: false, selectionView: 'sport', isCast: false, showEachWay: false, lastUpdated: new Date().toISOString()})));
  return 'ok';
}"""


async def por_no_bilhete(page, ev, mk, o):
    await page.goto(url_jogo(ev), wait_until="domcontentloaded", timeout=40000)
    for _ in range(20):
        await page.wait_for_timeout(1000)
        if await page.evaluate("!!(window.altenarWSDK && window.altenarWSDK.toggleSelections)"):
            break
    await page.wait_for_timeout(2000)
    await P.fechar_popups(page)
    if not await P._limpar_barra(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar"
    leve = {**ev, "markets": None}
    r = await page.evaluate(JS_POR, [leve, mk, o])
    return (True, "pus no bilhete") if r == "ok" else (False, f"não consegui pôr no bilhete ({r})")


def _preco_txt(p):
    return round(float(p), 2)


async def clicar(page, ev, mk, o, grupos=None):
    """abre a página do jogo e clica a odd (procura na aba do mercado se não estiver na principal)."""
    await page.goto(url_jogo(ev), wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(5000)
    await P.fechar_popups(page)
    cab, rot = chave(mk["name"]), chave(o["label"])
    abas = [None] + [g["name"] for g in grupos or [] if mk["id"] in (g.get("marketIds") or []) and g["name"] != "Principal"]
    for aba in abas:
        if aba:
            await page.evaluate(JS_ABA, aba)
            await page.wait_for_timeout(2500)
        for _ in range(3):
            r = await page.evaluate(JS_CLICA, [cab, rot, _preco_txt(o["price"])])
            if r == "ok":
                return True, f"cliquei {mk['name']} : {o['label']}" + (f" (aba {aba})" if aba else "")
            await page.wait_for_timeout(2000)
    return False, f"não achei o botão de {mk['name']} : {o['label']} na página do jogo"


async def abrir(page, jogo, pick):
    """acha e põe a tip no bilhete (barra). -> (ok, msg, odd do bilhete)."""
    ev, mk, o, info = await achar(page, jogo, pick)
    if not ev:
        return False, info, None
    ok, msg = await por_no_bilhete(page, ev, mk, o)
    if not ok:
        return False, msg, None
    for _ in range(40):
        if await P._qtd_barra(page) >= 1:
            break
        await page.wait_for_timeout(500)
    q = await P._qtd_barra(page)
    if q != 1:
        await P._limpar_barra(page)
        return False, f"o bilhete ficou com {q} seleções — limpei", None
    odd = P._odd_txt(await P._txt(page, P.ENG + '[class*="OddValue-sc-"]'))
    if odd is None:
        await P._limpar_barra(page)
        return False, "não li a odd do bilhete", None
    # confere que o bilhete tem a seleção certa (nome da linha) e a odd perto da lista (a odd pode ter mexido)
    txt = chave(await page.evaluate("""() => { const out = []; const walk = n => { for (const c of n.children || []) {
        if (c.shadowRoot) walk(c.shadowRoot); walk(c); } };
      for (const e of document.querySelectorAll('[data-evox-betslip-engine], [data-evox-native-betslip]')) out.push(e.innerText || e.textContent || '');
      return out.join(' '); }"""))
    nome_ok = chave(o["label"]).split("-")[-1][:25] in txt or chave(o["label"])[:25] in txt
    if not nome_ok:
        await P._limpar_barra(page)
        return False, f"o bilhete não mostra '{o['label']}' — limpei (bilhete: {txt[:120]})", None
    return True, info + f" · bilhete: {txt[:100]}", odd


async def por_valor(page, valor):
    campo = page.locator(P.ENG + 'input[class*="StakeInput-sc-"]').first
    await campo.evaluate(P.JS_SET_VALOR, P._fmt_valor(valor))
    await page.wait_for_timeout(700)
    total = P._odd_txt(await P._txt(page, P.ENG + '[class*="TotalsValue-sc-"]'))
    return total is not None and abs(total - valor) <= 0.01


async def limpar(page):
    return await P._limpar_barra(page)


async def apostar(page, valor, odd):
    so = type("SO", (), {"casa": "br365", "odd": odd})()
    await P.clicar(page, page.locator(P.BARRA).get_by_text("Fazer Aposta", exact=False).first)
    return await P._esperar_resultado(page, so, valor, odd, P.BARRA, P._limpar_barra)
