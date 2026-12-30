"""29/12 (dono: "ve se consegue automatizar essa aqui. ela tem superodds e apostas de EV+, apita no autotracker" /
"tenho autorização da jogada7, pode montar! falei com o administrador já"). Conta do dono, logada no Chrome da Betako do
servidor (robo-bknav, perfil betako_srv) em jogada7.com.br. Começa em TESTE (jogada7_modo.txt); o DONO liga com /j7 real.

Página do jogo (/matches/<id>): cada mercado é um div.market com o título ("Caleb Martin (Dallas Mavericks) Roubos",
"Handicap de pontos", "1° Metade - Total de pontos") e botões button.odd-pickable[title="Mais de 2.5"]. Cupom: .slip-clear
(Limpar), .slip-tab (Simples/Múltipla), input "0,00", "Retorno potencial R$ X", .slip-place (botão de apostar); saldo em
.wallet-balance; "Minhas apostas (N em aberto)" no topo (confirma que a aposta entrou)."""
import json
import re
import time
import unicodedata
from pathlib import Path

BASE = "https://jogada7.com.br"
ARQ_MODO = Path(__file__).resolve().parent.parent / "jogada7_modo.txt"


def modo():
    try:
        m = ARQ_MODO.read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo(m):
    ARQ_MODO.write_text(m, encoding="utf-8")


def url_jogo(u):
    m = re.search(r"/matches/(\d+)", str(u or ""))
    return f"{BASE}/matches/{m.group(1)}" if m else None


def _sem(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.+\- ]", " ", s)).strip()


# props do AutoTracker -> nomes do mercado na Jogada7 (ela mistura português e inglês)
STATS = {
    "roubos": ["roubos", "steals"],
    "tocos": ["bloqueios", "blocks", "tocos"],
    "cestas_3": ["arremessos de 3 pontos convertidos", "three point made", "three-point made"],
    "pts_ast": ["pontos e assistencias", "points and assists"],
    "pts_reb": ["pontos e ressaltos", "points and rebounds", "pontos e rebotes"],
    "reb_ast": ["assistencias e ressaltos", "assists and rebounds", "assistencias e rebotes"],
    "pts_reb_ast": ["pontos assistencias e ressaltos", "points assists and rebounds", "pontos assistencias e rebotes"],
    "pontos": ["pontos", "points"],
    "rebotes": ["ressaltos", "rebounds", "rebotes"],
    "assistencias": ["assistencias", "assists"],
}


def alvo(i):
    """item do AutoTracker -> (tipo, dados) para o JS achar o botão, ou (None, motivo)."""
    ch = i.get("chave") or []
    esp = str(i.get("esporte") or "")
    sel = str(i.get("aposta_sel") or "").strip()
    if not ch:
        return None, "sem a chave do mercado"
    if ch[0] == "prop":
        if esp != "basquete":
            return None, "props só de basquete na Jogada7 (por enquanto)"
        nomes = STATS.get(ch[1])
        if not nomes or len(ch) < 4:
            return None, f"prop '{ch[1]}' ainda não ensinada na Jogada7"
        jogador = str(i.get("aposta_top") or "").split(" — ")[0].strip()
        return "prop", {"jogador": _sem(jogador), "stats": [_sem(x) for x in nomes], "sel": _sem(sel)}
    tipo = ch[0]
    times = [t.strip() for t in str(i.get("jogo") or "").split(" x ")]
    if esp == "basquete":
        tit = {"ah": ["handicap de pontos"], "total": ["total de pontos"], "ml2": ["vencedor do jogo"],
               "ah_1h": ["1 metade - handicap de pontos"], "total_1h": ["1 metade - total de pontos"],
               "ah_q1": ["1 quarto - pontos de handicap", "1 quarto - handicap de pontos"], "total_q1": ["1 quarto - total de pontos"],
               "ml3_rt": ["resultado da partida tempo regular"]}.get(tipo)
    elif esp == "hoquei":   # 29/12: títulos da Jogada7 no hóquei
        tit = {"ml3_rt": ["resultado da partida tempo regular"], "ml2": ["vencedor do jogo inclui tempo extra"],
               "ah_rt": ["handicap de gols tempo regular"], "total_rt": ["total de gols tempo regular"],
               "ah_p1": ["1 periodo - handicap de gols"], "total_p1": ["1 periodo - total de gols"]}.get(tipo)
    elif esp == "futebol":   # 29/12: escanteios a Jogada7 não tem (292 mercados no Tottenham x Brighton, nenhum de cantos)
        if "cantos" in tipo and tipo not in ("tt_home_cantos", "tt_away_cantos", "ml3_cantos", "total_cantos"):
            return None, f"escanteios '{tipo}' ainda não ensinado na Jogada7"
        tit = {"ml3": ["resultado final"], "ml3_rt": ["resultado final"],
               "total": ["total de gols no jogo", "total de gols asiatico"], "total_rt": ["total de gols no jogo", "total de gols asiatico"],
               "ah": ["handicap de gols asiatico", "handicap de gols"], "ah_rt": ["handicap de gols asiatico", "handicap de gols"],
               "ml3_1h": ["1 tempo - resultado"], "total_1h": ["1 tempo - total de gols", "1 tempo - total de gols asiatico"],
               "ah_1h": ["1 tempo - handicap asiatico de gols", "1 tempo - handicap de gols"]}.get(tipo)
        if tipo in ("tt_home_cantos", "tt_away_cantos") and len(times) == 2:   # 29/12: aba "Escanteios e cartões"
            dono = times[0] if tipo == "tt_home_cantos" else times[1]
            return "time", {"titulos": ["escanteios"], "time": _sem(dono), "sel": _sem(sel), "fim": "total", "aba": "Escanteios e cart"}
        if tipo == "ml3_cantos":
            return "sel", {"titulos": ["resultado de escanteios"], "sel": "x" if _sem(sel) == "empate" else _sem(sel), "aba": "Escanteios e cart"}
        if tipo == "total_cantos":
            return "sel", {"titulos": ["total de escanteios"], "sel": _sem(sel), "aba": "Escanteios e cart"}
    else:
        return None, f"na Jogada7 o bot ainda não aposta {esp or 'esse esporte'} (pegue na mão)"
    if tipo in ("tt_home", "tt_away") and len(times) == 2 and esp == "basquete":
        dono = times[0] if tipo == "tt_home" else times[1]
        return "time", {"titulos": ["total de pontos da"], "time": _sem(dono), "sel": _sem(sel)}
    if not tit:
        return None, f"mercado '{tipo}' ainda não ensinado na Jogada7"
    if tipo.startswith("ah"):
        m = re.match(r"(.+?)\s*([+-]?\d+(?:\.\d+)?)$", sel)
        if not m:
            return None, "linha do handicap não lida"
        n = float(m.group(2))
        return "hcap", {"titulos": tit, "time": _sem(m.group(1)), "linha": ("0" if n == 0 else f"{n:+g}")}
    if tipo == "ml3_rt":
        return "sel", {"titulos": tit, "sel": _sem(sel)}
    return "sel", {"titulos": tit, "sel": _sem(sel)}


# marca o botão (data-bot-alvo) e devolve o texto do mercado; abre "Mostrar todos" do mercado se a linha não está à vista
JS_MARCAR = r"""async ([tipo, d]) => {
  const sl = ms => new Promise(r => setTimeout(r, ms));
  const nz = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9.+\- ]/g, ' ').replace(/\s+/g, ' ').trim();
  document.querySelectorAll('[data-bot-alvo]').forEach(e => e.removeAttribute('data-bot-alvo'));
  const titulo = m => nz((m.innerText || '').split('\n')[0].replace(/[°º]/g, ''));
  const toks = s => nz(s).split(' ').filter(w => w.length > 1 && !/^(jr|sr|ii|iii)$/.test(w));
  const mesmoJog = (t, j) => { const a = toks(j); return a.length && a.every(w => t.includes(w)); };
  const okMerc = m => { const t = titulo(m);
    if (tipo === 'prop') { const raw = (m.innerText || '').split('\n')[0]; const a = raw.indexOf('('), k = raw.indexOf(')');
      if (a < 0 || k < a) return false;
      return mesmoJog(nz(raw.slice(0, a)), d.jogador) && d.stats.includes(nz(raw.slice(k + 1))); }
    if (tipo === 'time') return d.titulos.some(x => t.startsWith(x)) && toks(d.time).every(w => t.includes(w)) && (!d.fim || t.endsWith(d.fim));
    return d.titulos.includes(t); };
  const okBot = b => { const t = nz(b.getAttribute('title') || '');
    if (tipo === 'hcap') { const m = t.match(/^(.+?)\s*([+-]?\d+(?:\.\d+)?)$/); if (!m) return false;
      const n = parseFloat(m[2]); const l = n === 0 ? '0' : (n > 0 ? '+' : '') + n;
      return l === d.linha && toks(d.time).some(w => m[1].includes(w)); }
    return t === d.sel; };
  // 29/12: "Resultado final · PAGAMENTO ANTECIPADO · 2 GOLS" é outra aposta (odd menor) com o mesmo título: fica de fora
  const ms = [...document.querySelectorAll('div.market')].filter(m => !/pagamento antecipado/i.test((m.innerText || '').split('\n').slice(0, 3).join(' '))).filter(okMerc);
  for (let volta = 0; volta < 2; volta++) {
    for (const m of ms) {
      const b = [...m.querySelectorAll('button.odd-pickable')].find(okBot);
      if (b) { b.setAttribute('data-bot-alvo', '1'); b.scrollIntoView({block: 'center'});
        return {ok: true, mercado: (m.innerText || '').split('\n')[0], sel: b.getAttribute('title'), txt: (b.innerText || '').replace(/\n/g, ' ')}; }
    }
    if (volta === 0) { let n = 0; for (const m of ms) { const x = m.querySelector('button.show-all') || [...m.querySelectorAll('button,a,span')].find(e => /^mostrar todos$/i.test((e.innerText || '').trim())); if (x) { x.click(); n++; } }
      if (!n) break; await sl(1500); }
  }
  return {ok: false, n_merc: ms.length};
}"""

JS_CUPOM = r"""() => {
  const q = s => document.querySelector(s);
  const t = (document.body.innerText || '');
  const i = t.lastIndexOf('Bilhete');
  const slip = i >= 0 ? t.slice(i, i + 900) : '';
  const bets = q('a.topbar-bets'); const ab = bets ? (bets.getAttribute('aria-label') || '') : '';
  const inp = [...document.querySelectorAll('input')].find(x => (x.placeholder || '') === '0,00');
  const place = q('.slip-place');
  return {slip, saldo: (q('.wallet-balance') || {}).innerText || null, abertas: (ab.match(/\((\d+) em aberto\)/) || [])[1] || null,
          logado: !!q('.wallet-balance'), valor: inp ? inp.value : null, tem_input: !!inp,
          botao: place ? (place.innerText || '').trim() : null, botao_ok: place ? !place.disabled : null};
}"""


def num_br(s):
    s = re.sub(r"[^\d.,]", "", str(s or ""))
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def n_selecoes(c):
    m = re.search(r"Bilhete\s*\n\s*(\d+)\s*/\s*\d+", c.get("slip") or "")
    return int(m.group(1)) if m else 0


def odd_cupom(c):
    """odd da seleção no cupom: o número logo depois do nome da seleção (1ª linha só com número tipo 2.70)."""
    s = (c.get("slip") or "").split("Simples", 1)[-1]
    m = re.search(r"(?m)^\s*(\d{1,3}\.\d{2})\s*$", s)
    return float(m.group(1)) if m else None


def retorno(c):
    m = re.search(r"Retorno potencial\s*\n?\s*R\$\s*([\d.,]+)", c.get("slip") or "")
    return num_br(m.group(1)) if m else None


async def ler(page):
    return await page.evaluate(JS_CUPOM)


async def limpar(page):
    for _ in range(3):
        c = await ler(page)
        if not n_selecoes(c):
            return True
        try:
            await page.locator(".slip-clear").first.click(timeout=4000)
        except Exception:
            try:
                await page.locator(".slip-remove").first.click(timeout=4000)
            except Exception:
                pass
        await page.wait_for_timeout(1200)
    return not n_selecoes(await ler(page))


async def por_valor(page, valor):
    campo = page.locator("input[placeholder='0,00']").first
    try:
        await campo.click(timeout=4000)
    except Exception:   # 29/12 (Maxima Roma 15:41): clique no campo deu Timeout (cupom ainda animando) -> foca pelo JS
        await page.wait_for_timeout(1000)
        await campo.evaluate("e => { e.scrollIntoView({block: 'center'}); e.focus(); }")
    await campo.fill("")
    await campo.type(f"{valor:.2f}".replace(".", ","), delay=40)
    await page.wait_for_timeout(1200)
    return num_br(await campo.input_value())


async def montar(page, i):
    """abre o jogo e põe a seleção no cupom -> (ok, msg, odd, cupom)."""
    t, d = alvo(i)
    if not t:
        return False, d, None, {}
    u = url_jogo(i.get("url"))
    if not u:
        return False, "link do jogo da Jogada7 não lido", None, {}
    await page.goto(u, wait_until="domcontentloaded", timeout=60000)
    for _ in range(20):
        await page.wait_for_timeout(1000)
        if await page.locator("div.market").count():
            break
    c = await ler(page)
    if not c.get("logado"):
        return False, "a Jogada7 está deslogada", None, c
    if n_selecoes(c) and not await limpar(page):
        return False, "o cupom tinha seleções antigas e não consegui limpar", None, c
    # 29/12: só a aba "Todos" tem todos os mercados (nos jogos europeus as outras abas mostram 2 ou 3); escanteios ficam
    # numa aba à parte ("Escanteios e cartões")
    aba = d.get("aba")
    try:
        await page.get_by_role("button", name=re.compile(rf"^\s*{aba or 'Todos'}" + ("" if aba else r"\s*$"))).first.click(timeout=5000)
    except Exception:
        try:
            await page.get_by_text(re.compile(rf"^\s*{aba or 'Todos'}" + ("" if aba else r"\s*$"))).first.click(timeout=4000)
        except Exception:
            pass
    for _ in range(8):
        await page.wait_for_timeout(1000)
        if await page.locator("div.market").count() > (5 if aba else 20):
            break
    await page.wait_for_timeout(1000)
    r = await page.evaluate(JS_MARCAR, [t, d])
    if not r.get("ok"):
        return False, ("a linha não está na Jogada7 agora" if r.get("n_merc") else "não achei esse mercado na Jogada7"), None, c
    try:
        await page.locator("[data-bot-alvo]").first.click(timeout=4000)
    except Exception:   # 29/12 (Giannis/Diabate): as odds "rolam" e o Playwright espera o botão parar; clica pelo JS
        await page.wait_for_timeout(1000)
        if not n_selecoes(await ler(page)):   # só se o 1º clique não entrou (2 cliques = tira a seleção de novo)
            await page.evaluate("() => { const b = document.querySelector('[data-bot-alvo]'); if (b) b.click(); }")
    for _ in range(10):
        await page.wait_for_timeout(700)
        c = await ler(page)
        if n_selecoes(c) == 1 and c.get("tem_input"):
            break
    if n_selecoes(c) != 1:
        await limpar(page)
        return False, f"o cupom ficou com {n_selecoes(c)} seleções — limpei", None, c
    odd = odd_cupom(c)
    if not odd:
        await limpar(page)
        return False, "não li a odd no cupom da Jogada7", None, c
    c["mercado"], c["sel"] = r.get("mercado"), r.get("sel")
    return True, f"{r.get('mercado')}: {r.get('sel')}", odd, c


async def apostar(page, abertas_antes):
    """clica no botão de apostar e confirma pelo contador "Minhas apostas (N em aberto)" -> (ok, msg)."""
    await page.locator(".slip-place").first.click(timeout=8000)
    t = ""
    for _ in range(20):
        await page.wait_for_timeout(1000)
        c = await ler(page)
        try:
            if c.get("abertas") is not None and abertas_antes is not None and int(c["abertas"]) > int(abertas_antes):
                return True, "a Jogada7 aceitou (apareceu em Minhas apostas)"
        except ValueError:
            pass
        t = await page.evaluate("document.body.innerText")
        if m := re.search(r"(saldo insuficiente|odds? (mudou|mudaram|alterad)|cota[cç][aã]o (mudou|alterad)|limite[^\n]{0,60}|"
                          r"n[aã]o (foi )?poss[ií]vel[^\n]{0,60}|erro[^\n]{0,60})", t, re.I):
            return False, f"a Jogada7 recusou: {m.group(1)[:90]}"
    return False, "cliquei em apostar mas não apareceu em Minhas apostas — CONFIRA NA CASA"


# ---------------------------------------------------------------- Turbinadas (superodds)
# 29/12 (dono: "deixa só o aviso das superodds, eu pego na mão oq quiser"): lê os cartões "Turbinada" da página inicial e
# avisa no AUTOMAÇÃO cada um que for novo. NÃO aposta.
ARQ_TURB = Path(__file__).resolve().parent.parent / "jogada7_turbinadas.json"


def ler_turbinadas(txt):
    """texto da página inicial -> [{pct, quando, jogo, sels, odd, turb}] (cartão: Turbinada / +25% / N apostas / Hoje, 16:30 /
    Time x Time / mercado / seleção ... / R$ 10 paga / R$ 26,10 / 2.09 / 2.61)."""
    L = [x.strip() for x in str(txt or "").split("\n") if x.strip()]
    out = []
    for k, x in enumerate(L):
        if x != "Turbinada" or k + 4 >= len(L):
            continue
        m = re.match(r"^\+(\d+)%$", L[k + 1])
        if not m:
            continue
        j = k + 2
        if re.search(r"apostas?$", L[j]):
            j += 1
        quando, jogo = L[j], L[j + 1]
        if " x " not in jogo:
            continue
        sels, n = [], j + 2
        while n < len(L) and not re.match(r"^R\$\s*[\d.,]+\s*paga", L[n]) and L[n] != "Turbinada" and n < j + 14:
            sels.append(L[n])
            n += 1
        if n + 3 >= len(L) or not re.match(r"^R\$\s*[\d.,]+\s*paga", L[n]):
            continue
        try:
            odd, turb = float(L[n + 2]), float(L[n + 3])
        except ValueError:
            continue
        pares = [f"{sels[a]}: {sels[a + 1]}" for a in range(0, len(sels) - 1, 2)]
        out.append({"pct": int(m.group(1)), "quando": quando, "jogo": jogo, "sels": pares, "odd": odd, "turb": turb})
    return out


def turbinadas_novas(lista):
    try:
        vistas = json.loads(ARQ_TURB.read_text(encoding="utf-8"))
    except Exception:
        vistas = {}
    novas = []
    for t in lista:
        k = f"{t['jogo']}|{'|'.join(t['sels'])}|{t['turb']}"
        if k not in vistas:
            vistas[k] = time.time()
            novas.append(t)
    vistas = {k: v for k, v in vistas.items() if time.time() - v < 4 * 86400}
    ARQ_TURB.write_text(json.dumps(vistas, ensure_ascii=False), encoding="utf-8")
    return novas


def texto_turbinada(t):
    f2 = lambda v: f"{v:.2f}".replace(".", ",")
    return "\n".join([f"🏠 <b>Jogada7</b> · 🚀 Turbinada +{t['pct']}% (pegue na mão)", f"🆚 {t['jogo']}",
                      *[f"📌 {s}" for s in t["sels"]], f"🏷️ {f2(t['odd'])} → <b>{f2(t['turb'])}</b>", f"📆 {t['quando']}",
                      f"🔗 {BASE}/"])


async def laco_turbinadas(bot):
    """a cada 15 min lê a página inicial da Jogada7 (Chrome da Betako do servidor, onde o dono está logado)."""
    import asyncio
    await asyncio.sleep(90)
    primeira = not ARQ_TURB.exists()
    while True:
        try:
            page = await bot.obter_pagina(bot.CONTA_BK, "jogada7_turb")
            await page.goto(BASE + "/", wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(8000)
            lista = ler_turbinadas(await page.evaluate("document.body.innerText"))
            novas = turbinadas_novas(lista)
            if primeira:   # 1ª vez: avisa as que já estão no ar (são poucas e o dono quer ver)
                primeira = False
            for t in novas[:15]:
                await bot.avisar(texto_turbinada(t), html=True)
            print(f"jogada7 turbinadas: {len(lista)} no ar, {len(novas)} novas")
        except Exception as e:
            print("jogada7 turbinadas:", repr(e))
        await asyncio.sleep(900)
