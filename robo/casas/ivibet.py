import time
"""21/12: Ivibet (ivibet4.com -> ivi-betwins.com), aposta normal da aba EV+ do AutoTracker, conta principal.

Segurança (o AutoTracker já chamou o handicap EUROPEU da Ivibet de asiático, 10/12):
- só mercados de jogo inteiro com nome inequívoco na Ivibet: "1x2", "Vencedor...", "Total" (linha .5), "Asian Handicap";
- o bilhete da Ivibet tem de mostrar o MESMO mercado e a MESMA seleção, com uma seleção só;
- o campo de valor vem preenchido (R$130): o bot troca e confere o "Ganho potencial" = valor x odd.
"""
import re
import time
from pathlib import Path
import unicodedata

from casas import plataforma as P

MARCA = r"""([titulos, sel]) => {
  document.querySelectorAll('[data-bot-alvo]').forEach(e => e.removeAttribute('data-bot-alvo'));
  const nz = x => (x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
  const ok = t => titulos.some(x => x.endsWith('*') ? nz(t).startsWith(nz(x.slice(0, -1))) : nz(t) === nz(x));
  // sel "~nome|fim": jogador (Ivibet escreve "Sobrenome, Nome"): mesmo conjunto de palavras do nome + mesmo final
  const toks = x => nz(x).replace(/[.,']/g, ' ').split(' ').filter(Boolean).sort().join(' ');
  // 23/12 (dono: "ta aqui, como voce não ta achando??"): a Ivibet escreve "Southerastern Louisiana Lions" (erro dela) ->
  // aceita até ~1 letra a cada 12 de diferença no NOME, com os MESMOS números (linha/handicap) e nada de mais/menos trocado
  const lev = (a, b) => { const d = Array.from({length: b.length + 1}, (_, j) => j);
    for (let i = 1; i <= a.length; i++) { let p = d[0]; d[0] = i;
      for (let j = 1; j <= b.length; j++) { const t = d[j]; d[j] = Math.min(d[j] + 1, d[j - 1] + 1, p + (a[i - 1] === b[j - 1] ? 0 : 1)); p = t; } }
    return d[b.length]; };
  const quase = (x, y) => { x = nz(x); y = nz(y); const nums = s => (s.match(/[+-]?\d+(?:\.\d+)?/g) || []).join(',');
    if (nums(x) !== nums(y)) return false; const lx = x.replace(/[^a-z]/g, ''), ly = y.replace(/[^a-z]/g, '');
    if (Math.min(lx.length, ly.length) < 8) return false;
    return lev(lx, ly) <= Math.max(1, Math.floor(Math.min(lx.length, ly.length) / 12)); };
  // 26/12 (Suíça x Noruega, Letónia x R. Checa — Mundial sub-20): a Ivibet escreve "U20 Noruega"; a página já é a do jogo -> ignora a idade
  // 27/12 (LA Clippers -3.5 e -5.5): a tip diz "LA Clippers", a Ivibet "Los Angeles Clippers"
  const si = x => nz(x).replace(/\b(u|sub[ -]?)(1[5-9]|2[0-3])\b/g, ' ').replace(/(^|\s)(la|l\.a\.)\s+(?=clippers|lakers|galaxy|kings|rams|chargers|dodgers|angels|sparks|fc)/g, '$1los angeles ').replace(/\s+/g, ' ').trim();
  const exato = txt => !sel.startsWith('~') && (nz(txt) === nz(sel) || si(txt) === si(sel));
  const casa = txt => { if (!sel.startsWith('~')) return nz(txt) === nz(sel) || si(txt) === si(sel) || quase(si(txt), si(sel));
    const [nome, fimS] = sel.slice(1).split('|'); const t = nz(txt), f = nz(fimS);
    return t.endsWith(f) && toks(t.slice(0, t.length - f.length)) === toks(nome); };
  // 27/12 (Lakers total 110.5 na página e "não achei"): o título pode vir com o nome do time num <span> dentro -> vale o
  // elemento MAIS INTERNO com o título inteiro (sem filho que também tenha), não só o que não tem filhos
  const ts = [...document.querySelectorAll('span,div,p,h1,h2,h3,h4,h5')].filter(e => ok(e.textContent.trim())
    && ![...e.children].some(c => ok(c.textContent.trim())) && e.textContent.trim().length < 120);
  for (const t of ts) {
    let box = t;
    for (let k = 0; k < 6 && box; k++) { box = box.parentElement; if (box && box.querySelector('[role=button]')) break; }
    if (!box) continue;
    const bts = [...box.querySelectorAll('[role=button]')];
    const b = bts.find(b => exato(b.innerText.split('\n')[0])) || bts.find(b => casa(b.innerText.split('\n')[0]));
    if (b) { b.setAttribute('data-bot-alvo', '1'); b.scrollIntoView({block: 'center'}); return t.textContent.trim() + ' : ' + b.innerText.replace(/\n/g, ' | '); }
  }
  return null; }"""

MOSTRAR = r"""(titulos) => { let n = 0;
  const nz = x => (x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
  const ok = t => titulos.some(x => x.endsWith('*') ? nz(t).startsWith(nz(x.slice(0, -1))) : nz(t) === nz(x));
  [...document.querySelectorAll('span,div,p,h1,h2,h3,h4,h5')].filter(e => ok(e.textContent.trim()) && ![...e.children].some(c => ok(c.textContent.trim()))).forEach(t => {
    let box = t; for (let k = 0; k < 12 && box; k++) { box = box.parentElement; if (box && /mostrar tudo/.test(nz(box.innerText))) break; }
    if (!box) return; const m = box.querySelector('[data-test=marketRowsToggle][aria-expanded=false]') || [...box.querySelectorAll('button,*')].find(e => nz(e.textContent) === 'mostrar tudo');
    if (m) { m.click(); n++; } });
  return n; }"""

# 23/12 (dono: "precisa clicar em MOSTRAR TUDO, todas as vezes"): abre todos os mercados recolhidos da aba
ABRIR_TUDO = r"""() => { let n = 0;
  const nz = x => (x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
  const tg = [...document.querySelectorAll('[data-test=marketRowsToggle][aria-expanded=false]')];
  if (tg.length) { tg.forEach(e => { e.click(); n++; }); return n; }
  // sem o data-test: só o elemento mais interno com o texto (clicar o pai e o filho fecharia de novo)
  [...document.querySelectorAll('button,span,div,a')].filter(e => nz(e.textContent) === 'mostrar tudo'
    && ![...e.querySelectorAll('*')].some(f => nz(f.textContent) === 'mostrar tudo')).forEach(e => { e.click(); n++; });
  return n; }"""

ULT_SALDO = None
BILHETE = """() => { const t = document.body.innerText; const i = t.indexOf('BOLETIM DE APOSTAS');
  const j = t.indexOf('TORNEIO DE APOSTADORES', i); return i < 0 ? '' : t.slice(i, j > i ? j : i + 1500); }"""

LIXEIRA = """() => { const h = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && /^boletim de/i.test(e.textContent.trim()))[0];
  if (!h) return null; const hr = h.getBoundingClientRect();
  const ss = [...document.querySelectorAll('svg')].map(s => [s, s.getBoundingClientRect()])
    .filter(([s, r]) => r.width > 0 && Math.abs((r.y + r.height / 2) - (hr.y + hr.height / 2)) < 25 && r.x > hr.x);
  ss.sort((a, b) => b[1].x - a[1].x); if (!ss.length) return null; const r = ss[0][1]; return [r.x + r.width / 2, r.y + r.height / 2]; }"""

CAMPO = """(v) => { const ins = [...document.querySelectorAll('input[type=text]')].filter(i => i.offsetParent && i.placeholder !== 'Pesquisar');
  if (ins.length !== 1) return 'campos: ' + ins.length; const el = ins[0];
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; el.focus(); set.call(el, v);
  el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); el.blur(); return 'ok'; }"""


def _sem(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower().strip()


def _num(x):
    x = float(x)
    return f"{x:g}" if x != int(x) else str(int(x))


ESPORTE_URL = re.compile(r"/(?:prematch|live)/(football|basketball|ice-hockey|handball|american-football|volleyball|tennis|table-tennis|"
                         r"counter-strike(?:-2)?|dota-2|league-of-legends|esport-valorant|cybersport|rainbow-six|esport-[a-z0-9-]+|call-of-duty|overwatch|starcraft|rocket-league)/")
ESPORTS = re.compile(r"counter-strike|dota-2|league-of-legends|valorant|cybersport|rainbow-six|esport|call-of-duty|overwatch|starcraft|rocket-league")

# props de jogador (basquete, aba "Adereços do jogador"): stat do AutoTracker -> nome na Ivibet
PROP_IVI = {"pontos": "pontos", "assistencias": "assistências", "rebotes": "ressaltos",
            "cestas_3": "field goals de 3 pontos", "tocos": "bloqueios", "roubos": "roubos de bola"}


PROP_NHL = {"defesas": "total saves (incl. overtime)", "chutes_gol": "total shots on goal (incl. overtime)",
            "pontos": "total pontos (incluindo prolongamento)"}   # 28/12: props de hóquei (não apagar: outra sessão editou junto)


def _ou(lado, linha):
    return f"{'mais' if lado == 'over' else 'menos'} de {_num(linha)}"


def _lt(v):
    return "0" if v == 0 else (f"+{_num(v)}" if v > 0 else f"-{_num(-v)}")


def mercado_ivibet(i):
    """(títulos possíveis na Ivibet, texto da seleção, abas a tentar) ou (None, motivo, None).
    22/12: todos os mercados conferidos na página (futebol, basquete, hóquei, handebol). Abas: a página abre na
    "Principal"; se o mercado não estiver nela, o bot passa pelas abas da lista."""
    chave, lado = i.get("chave") or [], i.get("lado")
    tipo_c = str(chave[0]) if chave else ""
    sel = str(i.get("aposta_sel") or "")
    if lado == "draw" or "empate" in _sem(sel):
        return None, "empate", None
    me = ESPORTE_URL.search(str(i.get("url") or ""))
    if not me:
        return None, "esporte que o bot ainda não aposta na Ivibet", None
    esp = me.group(1)
    times = [t.strip() for t in str(i.get("jogo") or "").split(" x ")]
    time_lado = times[0] if lado == "home" else times[1] if lado == "away" and len(times) > 1 else None
    linha = float(chave[-1]) if len(chave) > 1 and isinstance(chave[-1], (int, float)) else None

    # ---- props de jogador (basquete) ----
    if tipo_c == "prop" and esp == "ice-hockey":   # 28/12: props de hóquei (Chimpa/Cobaias): "Sobrenome, Nome: menos de 21.5"
        tit = PROP_NHL.get(str(chave[1]) if len(chave) > 1 else "")
        nome = re.split(r"\s+[—–-]\s+", str(i.get("aposta_top") or ""))[0].strip()
        if not tit or linha is None or lado not in ("over", "under") or not nome:
            return None, "prop de hóquei que o bot ainda não aposta na Ivibet", None
        return [tit], f"~{nome}|: {_ou(lado, linha)}", ["Adereços do jogador"]
    if tipo_c == "prop":
        stat = PROP_IVI.get(str(chave[1]) if len(chave) > 1 else "")
        if esp != "basketball" or not stat or linha is None or lado not in ("over", "under"):
            return None, "prop que o bot ainda não aposta na Ivibet", None
        nome = re.split(r"\s+[—–-]\s+", str(i.get("aposta_top") or ""))[0].strip()
        if not nome:
            return None, "nome do jogador não lido", None
        if lado == "over" and linha % 1 == 0.5:   # "Fulano 5+" = mais de 4.5
            return ([f"total {stat} (incluindo prolongamento)", f"Jogador {stat} (incluindo prolongamento)"],
                    [f"~{nome}|: {_ou(lado, linha)}", f"~{nome}| {int(linha + 0.5)}+"], ["Adereços do jogador"])
        return [f"total {stat} (incluindo prolongamento)"], f"~{nome}|: {_ou(lado, linha)}", ["Adereços do jogador"]

    # ---- tênis, tênis de mesa e e-sports (22/12, dono: "nada que apitar no autotracker com valor ... pode ficar de fora") ----
    # Nomes na Ivibet: tênis "Sobrenome, Nome" -> seleção "~nome|fim" (mesmas palavras, qualquer ordem).
    if esp in ("tennis", "table-tennis") or ESPORTS.search(esp):
        mv = re.fullmatch(r"(.+?)_(?:set|map|mapa)([1-5])", tipo_c)
        b, n = (mv.group(1), mv.group(2)) if mv else (tipo_c, None)
        quem = (lambda fim="": f"~{time_lado}|{fim}") if time_lado else None
        mm = re.search(r"([+-]?\d+(?:\.\d+)?)\s*(?:sets?|mapas?|maps?|jogos?|games?|rounds?|rondas?)?\s*$", sel, re.I)
        lt = f" ({_lt(float(mm.group(1)))})" if mm else None
        if esp in ("tennis", "table-tennis"):
            aba_n = ([f"{n}.º set", "1.º set" if n == "1" else "2nd set"] if esp == "tennis" else [f"{n}.º jogo"]) if n else []
            pre = f"{n}.º set - " if esp == "tennis" else f"{n}.º jogo - "
            if b in ("ml", "ml2") and quem:
                return ([f"{pre}vencedor", f"{n} set - vencedor"] if n else ["Vencedor"]), quem(), aba_n
            if b in ("total", "total_games", "total_pontos") and linha is not None and lado in ("over", "under"):
                return ([f"{pre}total jogos", f"{pre}total pontos"] if n else ["Total jogos", "Total pontos"]), _ou(lado, linha), aba_n
            if b in ("ah", "ah_games", "ah_sets", "ah_pontos") and quem and lt:
                sets = b == "ah_sets" or "set" in _sem(sel) or "set" in _sem(i.get("aposta_top"))
                tit = ([f"{pre}handicap de jogos", f"{pre}handicap de pontos"] if n else
                       (["Handicap de sets"] if sets else ["Handicap de jogos", "Handicap de pontos"]))
                return tit, quem(lt), aba_n
            if b == "total_sets" and linha is not None and lado in ("over", "under"):
                return ["Total sets"], _ou(lado, linha), ["Mercados de partida", "Outros"]
            return None, "mercado de tênis que o bot ainda não aposta na Ivibet", None
        # e-sports (CS, Dota, LoL, Valorant...): "Vencedor", "Handicap mapas", "Total mapas";
        # aba "N.º mapa": "N mapa - vencedor / handicap rondas / total rondas (incl. prolongamento)"
        aba_n = [f"{n}.º mapa"] if n else []
        if b in ("ml", "ml2") and quem:
            return ([f"{n} mapa - vencedor (incl. prolongamento)", f"{n} mapa - vencedor"] if n else ["Vencedor"]), quem(), aba_n
        if b in ("ah_maps", "ah") and not n and quem and lt:
            return ["Handicap mapas"], quem(lt), []
        if b in ("total_maps", "total") and not n and linha is not None and lado in ("over", "under"):
            return ["Total mapas"], _ou(lado, linha), []
        if b in ("ah_rounds", "ah_kills", "ah") and n and quem and lt:
            return [f"{n} mapa - handicap rondas (incl. prolongamento)", f"{n} mapa - handicap kills", f"{n} mapa - handicap"], quem(lt), aba_n
        if b in ("total_rounds", "total_kills", "total") and n and linha is not None and lado in ("over", "under"):
            return [f"{n} mapa - total rondas (incl. prolongamento)", f"{n} mapa - total kills", f"{n} mapa - total"], _ou(lado, linha), aba_n
        return None, "mercado de e-sports que o bot ainda não aposta na Ivibet", None

    # ---- vôlei (22/12): "Vencedor", "Handicap de sets", "Handicap pontos", "Total pontos", "Total sets", "<Time> total";
    #      aba "N.º set": "N.º set - vencedor / handicap de pontos / total pontos / <Time> total points" ----
    if esp == "volleyball":
        mv = re.fullmatch(r"(.+?)_set([1-5])", tipo_c)
        b, n = (mv.group(1), mv.group(2)) if mv else (tipo_c, None)
        pre, abas = (f"{n}.º set - ", [f"{n}.º set"]) if n else ("", [])
        if b in ("ml2", "ml"):
            return ([f"{pre}vencedor"] if n else ["Vencedor*"]), time_lado, abas
        if b == "total_sets" and linha is not None and lado in ("over", "under") and not n:
            return ["Total sets"], _ou(lado, linha), []
        if b == "total" and linha is not None and lado in ("over", "under"):
            return [f"{pre}total pontos"], _ou(lado, linha), abas
        if b in ("tt_home", "tt_away") and linha is not None and lado in ("over", "under"):
            dono = times[0] if b == "tt_home" else times[1] if len(times) > 1 else None
            return ([f"{pre}{dono} total points"] if n else [f"{dono} total"]), _ou(lado, linha), abas
        if b in ("ah", "ah_sets", "ah_pontos") and linha is not None and time_lado:
            mm = re.search(r"([+-]?\d+(?:\.\d+)?)\s*(?:sets?|pontos?)?\s*$", sel, re.I)
            if not mm:
                return None, "linha do handicap não lida", None
            sets = b == "ah_sets" or "set" in _sem(sel) or "set" in _sem(i.get("aposta_top"))
            tit = [f"{pre}handicap de pontos"] if n else (["Handicap de sets"] if sets else ["Handicap pontos"])
            return tit, f"{time_lado} ({_lt(float(mm.group(1)))})", abas
        return None, "mercado de vôlei que o bot ainda não aposta na Ivibet", None

    m = re.fullmatch(r"(.+?)_(q[1-4]|[12]h|p[1-3]|rt)", tipo_c)
    base, suf = (m.group(1), m.group(2)) if m else (tipo_c, "")

    # ---- tempo/quarto/período: (aba, prefixo do mercado) ----
    pre, abas = "", []
    if suf in ("q1", "q2", "q3", "q4"):
        if esp not in ("basketball", "american-football"):
            return None, "quarto só no basquete/futebol americano", None
        n = suf[1]
        pre, abas = f"{n}.º quarto - ", [f"{n}.º trimestre", "Quartos", "Totais"]
    elif suf in ("1h", "2h"):
        if esp not in ("basketball", "american-football", "football", "handball"):
            return None, "tempo que o bot ainda não conhece nesse esporte", None
        n = suf[0]
        pre, abas = f"{n}ª parte - ", [f"{n}.º tempo", "Totais", "Golos"]
    elif suf in ("p1", "p2", "p3"):
        if esp != "ice-hockey":
            return None, "período só no hóquei", None
        n = suf[1]
        pre, abas = f"{n} período - ", [f"{n}.º tempo", "Golos"]
    elif suf == "rt":
        # tempo normal: no hóquei/futebol/handebol o mercado principal da Ivibet já é tempo normal; no basquete não
        if esp == "basketball":
            return None, "basquete tempo normal: a Ivibet só tem com prorrogação", None
    else:
        # sem sufixo: hóquei "com prorrogação" (handicap/total) a Ivibet não tem; basquete = com prorrogação
        if esp == "ice-hockey" and base in ("ah", "total", "tt_home", "tt_away"):
            return None, "hóquei com prorrogação: a Ivibet só tem tempo normal", None
    # 28/12 (Porto x Nacional): a Ivibet TEM escanteios no futebol, na aba "Cantos": "Total cantos" (mais de 9.5 / menos de 9.5)
    if base == "total_cantos" and not pre and esp == "football" and linha is not None and lado in ("over", "under"):
        return ["Total cantos"], _ou(lado, linha), ["Cantos"]
    # 29/12 (dono apostou "Cantos 1x2: Swansea City" na mão: "foi só pra mostrar que tem o mercado sim"): mais escanteios 1X2
    if base == "ml3_cantos" and not pre and esp == "football" and time_lado:
        return ["Cantos 1x2", "1x2 cantos"], time_lado, ["Cantos"]
    # 29/12 (dono: "voce fala as coisas sem saber. O mercado existe e está lá!", Swansea -1.5 cantos): a Ivibet tem também
    # "Cantos handicap", "<Time> total cantos" e os do 1º tempo ("1ª parte - cantos handicap / total cantos / cantos 1x2")
    if esp == "football" and suf in ("", "rt", "1h"):
        if base == "total_cantos" and linha is not None and lado in ("over", "under"):
            return [f"{pre}total cantos"], _ou(lado, linha), ["Cantos"]
        if base == "ml3_cantos" and time_lado:
            return [f"{pre}cantos 1x2"], time_lado, ["Cantos"]
        if base == "ah_cantos" and time_lado:
            mm = re.search(r"([+-]?\d+(?:\.\d+)?)\s*$", sel)
            if mm:
                return [f"{pre}cantos handicap"], f"{time_lado} ({_lt(float(mm.group(1)))})", ["Cantos"]
        if base in ("tt_home_cantos", "tt_away_cantos") and linha is not None and lado in ("over", "under") and len(times) == 2:
            dono = times[0] if base == "tt_home_cantos" else times[1]
            return [f"{pre}{dono} total cantos"], _ou(lado, linha), ["Cantos"]
    # 30/12 (Soler, Fulham x Arsenal "Total de cartões: Menos de 3.5"): a Ivibet tem na aba "Cartões" — "Total cartões",
    # "<Time> total cartões", "Cartão 1x2" e os do 1º tempo ("1ª parte - Total cartões"); conta como a régua (amarelo 1, vermelho 2)
    if esp == "football" and suf in ("", "rt", "1h"):
        if base == "total_cartoes" and linha is not None and lado in ("over", "under"):
            return [f"{pre}total cartões"], _ou(lado, linha), ["Cartões"]
        if base in ("tt_home_cartoes", "tt_away_cartoes") and linha is not None and lado in ("over", "under") and len(times) == 2:
            dono = times[0] if base == "tt_home_cartoes" else times[1]
            return [f"{pre}{dono} total cartões"], _ou(lado, linha), ["Cartões"]
        if base == "ml3_cartoes" and time_lado:
            return [f"{pre}cartões 1x2", "Cartão 1x2"], time_lado, ["Cartões"]
    if base in ("cantos", "total_cantos", "ah_cantos", "tt_home_cantos", "tt_away_cantos") or "cantos" in tipo_c:
        return None, "escanteios: esse mercado de cantos o robô ainda não sabe apostar na Ivibet", None
    inteiro = esp in ("basketball", "american-football") and not pre   # jogo inteiro: títulos "(incluindo prolongamento)" (23/12: futebol americano também)
    ip = " (incluindo prolongamento)" if inteiro else ""

    if base in ("ml3",):
        return [f"{pre}1x2"], time_lado, abas
    if base in ("ml2", "ml"):
        if pre:
            return [f"{pre}empate anula aposta", f"{pre}empate devolve aposta"] if esp == "basketball" else None, \
                time_lado if esp == "basketball" else "vencedor de parte só no basquete", abas
        return ["Vencedor*"], time_lado, abas
    if base == "btts" and lado in ("yes", "no"):
        if esp != "football":
            return None, "ambas marcam só no futebol", None
        s2 = "sim" if lado == "yes" else "não"
        return ([f"{pre}ambas as equipas marcam", f"{pre}ambas as equipas para marcar"] if pre
                else ["Ambas as equipas para marcar"]), s2, abas
    if base == "total" and linha is not None and lado in ("over", "under"):
        if pre:
            tit = [f"{pre}total"] + ([f"{n} period - asian total"] if esp == "ice-hockey" else [])
        elif esp == "football":
            tit = ["Total", "totais asiáticos"]
        elif esp == "ice-hockey":
            tit = ["Total", "Asian total"]
        else:
            tit = [f"Total{ip}", "Total", "Total (incluindo prolongamento)"]
        return tit, _ou(lado, linha), abas + (["Golos", "Totais"] if not pre else [])
    if base in ("tt_home", "tt_away") and linha is not None and lado in ("over", "under"):
        dono = times[0] if base == "tt_home" else times[1] if len(times) > 1 else None
        if not dono:
            return None, "time do total não lido", None
        # 23/12 (dono: "eai??", Clippers 1º tempo): o AutoTracker diz "LA Clippers" e a Ivibet "Los Angeles Clippers"
        donos = [dono] + ([re.sub(r"^(?:LA|L\.A\.)\s+", "Los Angeles ", dono)] if re.match(r"(?:LA|L\.A\.)\s", dono) else [])
        return [t for d in donos for t in (f"{pre}{d} total{ip}", f"{pre}{d} total", f"{pre}{d} total (incluindo prolongamento)")], _ou(lado, linha), abas + (["Golos", "Totais"] if not pre else [])
    if base == "ah" and linha is not None and time_lado:
        mm = re.search(r"([+-]?\d+(?:\.\d+)?)\s*$", sel)
        if not mm:
            return None, "linha do handicap não lida", None
        lt = _lt(float(mm.group(1)))
        if pre and float(mm.group(1)) == 0 and esp in ("basketball", "american-football"):
            # 28/12 (Lions x Giants, 3º quarto -0): handicap 0 de parte = empate devolve; a Ivibet não tem a linha 0 no
            # handicap do quarto, mas tem o "3.º quarto - empate anula aposta" (mesma aposta)
            return [f"{pre}empate anula aposta", f"{pre}empate devolve aposta"], time_lado, abas
        if not pre and float(mm.group(1)) == 0 and esp == "football":
            # 29/12 (Peixe, Sheffield Wednesday "Vencedor (sem empate)"): handicap 0 = empate anula aposta (mesma aposta)
            return ["Empate Anula Aposta", "empate devolve aposta"], time_lado, abas
        if pre:
            tit = [f"{pre}handicap"]
        elif esp == "basketball":
            tit = ["Handicap (incluindo prolongamento)", "Asian Handicap"]
        elif esp == "football":
            tit = ["Handicap", "handicaps asiáticos"]
        else:
            tit = ["Handicap", "Asian Handicap", "Handicap (incluindo prolongamento)"]
        return tit, f"{time_lado} ({lt})", abas
    return None, "mercado que o bot ainda não aposta na Ivibet", None


async def _clicar_aba(page, nome):
    loc = page.get_by_text(re.compile(r"^\s*" + re.escape(nome) + r"\s*$", re.I))
    if not await loc.count():
        return False
    try:
        await loc.first.click(timeout=5000)
    except Exception:
        return False
    await page.wait_for_timeout(2500)
    return True


async def _achar(page, titulos, sels, abas):
    """Procura a seleção na aba aberta (Principal) e depois nas abas da lista. Devolve o texto achado ou None."""
    for k, aba in enumerate([None] + list(abas or [])):
        if aba and not await _clicar_aba(page, aba):
            continue
        try:
            if await page.evaluate(ABRIR_TUDO):
                await page.wait_for_timeout(1200)
        except Exception:
            pass
        for tentativa in range(2):
            for s in sels:
                achou = await page.evaluate(MARCA, [titulos, s])
                if achou:
                    return achou
            if tentativa == 0 and not await page.evaluate(MOSTRAR, titulos):
                break
            await page.wait_for_timeout(1500)
    return None


async def montar(page, i, stake_de_odd, justa_min):
    """Monta o bilhete e confere tudo. stake_de_odd(odd) -> valor em R$. Devolve (ok, msg, stake, odd)."""
    titulos, sel, aba = mercado_ivibet(i)
    if not titulos:
        return False, sel, 0, None
    if not sel:
        return False, "lado do time não lido", 0, None
    await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
    # 22/12 (dono: "demora MUITO"): em vez de esperar 8 s fixos, segue assim que a página do jogo mostrar os mercados
    async def _corpo():   # a Ivibet troca de endereço sozinha (ivibet4.com -> ivi-betwins.com): ler no meio da troca dá erro
        try:
            return await page.evaluate("document.body.innerText")
        except Exception:
            return ""
    for _ in range(20):
        await page.wait_for_timeout(500)
        corpo = await _corpo()
        if len(corpo) > 3000 and re.search(r"(?i)mais de|menos de|vencedor|handicap", corpo):
            break
    await page.wait_for_timeout(700)
    try:
        await page.wait_for_load_state("domcontentloaded", timeout=10000)
    except Exception:
        pass
    corpo = await _corpo() or await page.evaluate("document.body.innerText")
    if re.search(r"\bENTRAR\b|INICIAR SESS", corpo) and "AS MINHAS APOSTAS" not in corpo:
        return False, "Ivibet da principal não está logada", 0, None
    if not await limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", 0, None
    sels = sel if isinstance(sel, list) else [sel]
    achou = await _achar(page, titulos, sels, aba)
    if not achou:   # 22/12: logo depois de ligar o PC a página às vezes não termina de carregar (Chaumont 52, Samsunspor -1): recarrega e tenta de novo
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(8000)
        achou = await _achar(page, titulos, sels, aba)
    if not achou:   # 26/12 (Afan Lido 1x2, "como não? é o mercado principal!"): no teste logo depois achou -> 3ª vez, do zero
        await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
        # 29/12 (Al-Bukayriyah (0) 09:01, Al-Orouba (0) 09:05): a linha estava lá, mas em 10 s a página só tinha o menu ->
        # espera os mercados do jogo aparecerem (até 30 s) em vez de 10 s fixos
        for _ in range(60):
            await page.wait_for_timeout(500)
            if re.search(r"COTA[ÇC][ÕO]ES|\b1x2\b|Vencedor", await _corpo()):
                break
        await page.wait_for_timeout(1500)
        achou = await _achar(page, titulos, sels, aba)
    if not achou:
        try:   # 26/12 (Vikings x Commanders 1º quarto 1x2): guarda o que a página tinha, para ensinar o nome certo depois
            c2 = await _corpo()
            (Path(__file__).resolve().parent.parent / f"ivi_erro_{time.strftime('%d%m_%H%M%S')}.txt").write_text(
                f"não achei: {titulos} : {sels}\nURL {page.url}\n\n{c2[:12000]}", encoding="utf-8")
        except Exception:
            pass
        return False, f"não achei \"{sels[0].lstrip('~').replace('|', ' ')}\" no mercado {titulos[0].rstrip('*')} da Ivibet", 0, None
    # 29/12 (Sheffield Wed. "Empate Anula Aposta", Dakar -0, Sheffield +0: "o bilhete ficou com ? seleções"): o mercado vem
    # RECOLHIDO na página — o botão existe mas tem tamanho 0 e o clique não faz nada -> abre o mercado (clica no título) antes
    for _ in range(2):
        escondido = await page.evaluate("""() => { const b = document.querySelector('[data-bot-alvo]'); if (!b) return false;
            const r = b.getBoundingClientRect(); if (r.width > 0 && r.height > 0) return false;
            const m = b.closest('[data-test=fullEventMarket]'); const h = m && m.querySelector('[data-test=sport-event-table-market-header]');
            if (h) h.click(); return true; }""")
        if not escondido:
            break
        await page.wait_for_timeout(1200)
        if not await _achar(page, titulos, sels, aba):
            return False, f"a linha \"{sels[0].lstrip('~').replace('|', ' ')}\" sumiu da Ivibet na hora de clicar", 0, None
    # 29/12 (KK MZT Skopje -10.5, 10:25: Timeout 30 s no clique): a página se redesenhou e o botão marcado sumiu ->
    # marca de novo e tenta mais 2 vezes (8 s cada) antes de desistir
    for k in range(3):
        try:
            await page.locator("[data-bot-alvo]").first.click(timeout=8000)
            break
        except Exception:
            if k == 2:
                raise
            await page.wait_for_timeout(2000)
            if not await _achar(page, titulos, sels, aba):
                return False, f"a linha \"{sels[0].lstrip('~').replace('|', ' ')}\" sumiu da Ivibet na hora de clicar", 0, None
    await page.wait_for_timeout(2500)
    b = await page.evaluate(BILHETE)
    m = re.search(r"BOLETIM DE APOSTAS\s*\n\s*(\d+)", b)
    for _ in range(35):   # 23/12 (Allen Graves): o bilhete às vezes demora a aparecer ("? seleções"); 30/12 (Tofas x Slask, servidor cheio): até ~20 s
        if m:
            break
        await page.wait_for_timeout(500)
        b = await page.evaluate(BILHETE)
        m = re.search(r"BOLETIM DE APOSTAS\s*\n\s*(\d+)", b)
    if not m or m.group(1) != "1":
        await limpar(page)
        return False, f"o bilhete ficou com {m.group(1) if m else '?'} seleções — limpei", 0, None
    tit, sel = achou.split(" : ", 1)
    sel = sel.split(" | ")[0].strip()
    for _ in range(4):   # 26/12 (Al Wasl +0.25): o bilhete marcou 1 seleção mas o texto dela ainda não tinha aparecido
        if re.search(r"\d+\.\d+", b.split("AS MINHAS APOSTAS", 1)[-1][:400]):
            break
        await page.wait_for_timeout(1500)
        b = await page.evaluate(BILHETE)
    if f"{_sem(_esp(tit))} : {_sem(_esp(sel))}" not in _sem(_esp(b)) and \
            re.sub(r"\s+", "", f"{_sem(tit)}:{_sem(sel)}") not in re.sub(r"\s+", "", _sem(b)):   # 23/12 (Valmiera): nome quebrado em 2 linhas
        try:   # 23/12: guarda o bilhete para eu ver o que ele mostrou
            (Path(__file__).resolve().parent.parent / f"ivi_erro_{time.strftime('%d%m_%H%M%S')}.txt").write_text(f"esperado: {tit} : {sel}\n\n{b}", encoding="utf-8")
        except Exception:
            pass
        await limpar(page)
        return False, f"o bilhete não mostra \"{tit} : {sel}\"", 0, None
    bn = _sem(b.replace("\xa0", " ")); k = bn.find(_sem(tit))   # 22/12: lê a odd DEPOIS do título (vôlei: "Time\n1.º set - ..." dava odd 1)
    mo = re.search(re.escape(_sem(sel)) + r"\s*\n\s*(\d+(?:\.\d+)?)", bn[k:] if k >= 0 else bn)
    odd = float(mo.group(1)) if mo else None
    for _ in range(4):   # 28/12 (Enfield -1.5): a odd ainda não tinha aparecido no bilhete ("odd None"); relê antes de desistir
        if odd is not None:
            break
        await page.wait_for_timeout(1500)
        bn = _sem((await page.evaluate(BILHETE)).replace("\xa0", " ")); k = bn.find(_sem(tit))
        mo = re.search(re.escape(_sem(sel)) + r"\s*\n\s*(\d+(?:\.\d+)?)", bn[k:] if k >= 0 else bn)
        odd = float(mo.group(1)) if mo else None
    if odd is None or odd < justa_min:
        await limpar(page)
        return False, f"odd no bilhete {odd} abaixo da justa (+2%) {justa_min:.3f} — NÃO peguei", 0, odd
    stake = stake_de_odd(odd)
    if stake <= 0:
        await limpar(page)
        return False, "stake 0 com a odd do bilhete", 0, odd
    ms = re.search(r"\n([\d.]+)\nR\$\nR\$\n5\n", b)   # 22/12: saldo aparece no bilhete, antes dos botões R$ 5/10/20...
    saldo = float(ms.group(1)) if ms else None
    global ULT_SALDO
    if saldo is not None: ULT_SALDO = (saldo, time.time())   # 22/12: saldo na mensagem de aposta feita
    if saldo is not None and saldo < stake:
        await limpar(page)
        return False, f"💸 SALDO INSUFICIENTE na Ivibet: tem R$ {saldo:.2f}, a aposta pede R$ {stake:.2f} — NÃO apostei".replace(".", ","), 0, odd
    r = await page.evaluate(CAMPO, f"{stake:.2f}")
    for _ in range(3):   # 29/12 (Burton 15:40, "campos: 0"): o campo de valor ainda não tinha aparecido no bilhete
        if r == "ok":
            break
        await page.wait_for_timeout(1500)
        r = await page.evaluate(CAMPO, f"{stake:.2f}")
    if r != "ok":
        try:   # 29/12 (Toronto Marlies 17:22, 2ª vez "campos: 0"): guarda os campos da página para eu ver o que mudou
            import json
            info = await page.evaluate("""() => [...document.querySelectorAll('input')].map(i => [i.type, i.placeholder, !!i.offsetParent,
                i.className.slice(0, 40), (i.closest('[class]') || {}).className]).slice(0, 30)""")
            (Path(__file__).resolve().parent.parent / f"ivi_erro_{time.strftime('%d%m_%H%M%S')}.txt").write_text(
                f"campo de valor: {r}\nURL {page.url}\n{json.dumps(info, ensure_ascii=False)}\n\n{b[:4000]}", encoding="utf-8")
        except Exception:
            pass
        await limpar(page)
        return False, f"não achei o campo de valor ({r})", 0, odd
    await page.wait_for_timeout(1200)
    b = await page.evaluate(BILHETE)
    mg = re.search(r"Ganho potencial de\s*\n?\s*R\$\s*\n?\s*([\d.]+)", b)
    ganho = float(mg.group(1)) if mg else None
    if ganho is None and re.search(r"ACEITAR TODAS AS MUDAN|precisa de aceitar as altera", b, re.I):
        # 30/12 (Toshiba -9.5, 01:43): a odd mexeu no bilhete (2.87 -> 2.89) e a Ivibet pede "aceitar as alterações": não aceita
        # sozinho (pode ser outra odd/linha) -> limpa e diz o que foi, em vez de "valor não entrou certo"
        await limpar(page)
        return False, f"a odd mudou no bilhete da Ivibet (a casa pede para aceitar a mudança) — não apostei @ {odd}", 0, odd
    if ganho is None or abs(ganho - stake * odd) > 0.05 * max(1, stake * odd / 100) + 0.02:
        # 23/12 (Galatasaray 1º tempo, "ganho mostrado None"): guarda o bilhete para eu ver o que a casa mostrou e
        # procura aviso de limite/máximo da casa
        try:
            (Path(__file__).resolve().parent.parent / f"ivi_erro_{time.strftime('%d%m_%H%M%S')}.txt").write_text(
                f"stake {stake} odd {odd}\n\n{b[:4000]}", encoding="utf-8")
        except Exception:
            pass
        lim = re.search(r"(?i)(m[aá]xim[oa]|limite)[^\n]{0,40}?R?\$?\s*\n?\s*([\d.,]+)", b)
        await limpar(page)
        if lim:
            return False, f"a Ivibet limitou essa aposta ({lim.group(0).strip()[:60]}) — pedi R$ {stake:.2f} @ {odd} — pulei", 0, odd
        return False, f"valor não entrou certo (R$ {stake:.2f} @ {odd}: ganho mostrado {ganho}, esperado {stake * odd:.2f}) — guardei o bilhete para conferir", 0, odd
    return True, "montado", stake, odd


def _esp(t):
    return re.sub(r"\s+", " ", (t or "").replace("\xa0", " ")).strip().lower()


def _linha_bilhete(b):
    """'1.º quarto - Denver Nuggets total: menos de 29.5' (como aparece também em AS MINHAS APOSTAS)."""
    m = re.search(r"\n([^\n]+?: ?[^\n]+?)\n\s*Partilhar aposta", (b or "").replace("\xa0", " "))
    return m.group(1).replace("\xa0", " ").strip() if m else None


async def _aba(page, nome):
    loc = page.get_by_text(re.compile(r"^\s*" + re.escape(nome) + r"\s*$", re.I)).first
    try:
        await loc.click(timeout=5000)
    except Exception:   # 26/12 (Cove Rangers x Peterhead, Chasing): algo na frente da aba -> clica pelo próprio elemento
        await loc.evaluate("e => e.click()")
    await page.wait_for_timeout(2500)


async def minhas_apostas(page):
    """Lista de AS MINHAS APOSTAS: [(hora 'HH:MM', id, texto)] das apostas de HOJE. Volta para o boletim."""
    await _aba(page, "as minhas apostas")
    t = await page.evaluate("document.body.innerText")
    await _aba(page, "boletim de apostas")
    i = t.find("AS MINHAS APOSTAS")
    hoje = __import__("time").strftime("%d.%m.%Y")
    out = []
    for bloco in t[i:].split("ÚNICO")[1:]:
        if hoje not in bloco[:40]:
            continue
        mh = re.search(r"(\d\d:\d\d)", bloco)
        mi = re.search(r"ID da aposta\s*(\d+)", bloco)
        out.append((mh.group(1) if mh else "", mi.group(1) if mi else "", bloco[:400]))
    return out


async def ja_apostei(page, linha):
    """21/12: trava contra aposta repetida (já saiu a mesma 3x). True/texto se a mesma seleção já está nas apostas de hoje."""
    for h, idx, txt in await minhas_apostas(page):
        if _esp(linha) in _esp(txt):
            return f"{h} ID {idx}"
    return None


async def _nova(page, antes, linha, vezes=3):
    """29/12 (conferência com o histórico da casa: 8 apostas que o robô disse "NÃO entrou" estavam na Ivibet): aposta nova
    em AS MINHAS APOSTAS depois do clique. Prefere a que tem o texto da seleção; se o texto não bate (a Ivibet escreve
    diferente), qualquer ID novo vale — o robô aposta uma por vez nessa conta."""
    for v in range(vezes):
        try:
            novas = [(idx, txt) for _, idx, txt in await minhas_apostas(page) if idx and idx not in antes]
        except Exception as e:
            print("ivibet minhas apostas (conferir):", repr(e)[:120])
            novas = []
        if novas:
            return next((i for i, t in novas if _esp(linha) in _esp(t)), novas[0][0])
        if v < vezes - 1:
            await page.wait_for_timeout(2500)
    return None


async def apostar(page, linha):
    """Clica em APOSTA e confirma pelo AS MINHAS APOSTAS (a Ivibet não mostra aviso claro). (ok, msg)"""
    antes = {idx for _, idx, _ in await minhas_apostas(page)}
    # 23/12 (Bones Hyland ao vivo: TimeoutError de 30 s no clique): no AO VIVO a Ivibet desliga o botão APOSTA enquanto o
    # mercado está suspenso -> espera até 15 s ele voltar; se não voltar, NÃO aposta (limpa o bilhete) com motivo claro
    bt = page.get_by_role("button", name=re.compile(r"^\s*aposta\s*$", re.I)).first
    for _ in range(30):
        try:
            if await bt.is_visible() and await bt.is_enabled():
                break
        except Exception:
            pass
        await page.wait_for_timeout(500)
    try:
        await bt.click(timeout=5000)
    except Exception:
        if idx := await _nova(page, antes, linha, 2):   # 29/12: o clique podia ter ido (Yellow Submarine, Sidy Cissoko entraram)
            await limpar(page)
            return True, f"ID {idx}"
        await limpar(page)
        return False, "a Ivibet travou o botão APOSTA (mercado suspenso no ao vivo) — NÃO apostei (limpei o bilhete)"
    for k in range(20):
        await page.wait_for_timeout(1500)
        t = await page.evaluate("document.body.innerText")
        if re.search(r"saldo insuficiente|fundos insuficientes|insufficient", t, re.I):
            # 27/12 (dono: "essa bet foi apostada na Ivibet, mas o robo disse que não tinha saldo" — Valmiera -27, R$ 400):
            # a aposta ENTROU, o saldo caiu e a Ivibet mostrou o aviso no bilhete que ficou -> confere AS MINHAS APOSTAS antes
            if idx := await _nova(page, antes, linha, 4):
                await limpar(page)
                return True, f"ID {idx}"
            await limpar(page)
            return False, "💸 SALDO INSUFICIENTE — a aposta NÃO entrou (conferi AS MINHAS APOSTAS)"
        if re.search(r"cota[cç][aã]o (foi )?alterad|odds? (has )?changed|mudou", t, re.I):
            await limpar(page)
            return False, "a odd mudou na hora de apostar — NÃO apostei (limpei o bilhete)"
        if k % 3 == 2:
            try:   # 26/12: erro ao ler AS MINHAS APOSTAS depois do clique não pode parar a conferência
                lista = await minhas_apostas(page)
            except Exception as e:
                print("ivibet minhas apostas:", repr(e)[:120])
                continue
            for h, idx, txt in lista:
                if idx and idx not in antes and _esp(linha) in _esp(txt):
                    if "/live/" in page.url:   # 22/12: no AO VIVO a Ivibet mostra a aposta e só depois aceita ou RECUSA (Grimes 18222810 sumiu)
                        for _ in range(8):
                            await page.wait_for_timeout(3000)
                            ag = {x: t for _, x, t in await minhas_apostas(page)}
                            if idx not in ag or re.search(r"rejeit|recusad|cancelad|anulad", ag[idx], re.I):
                                await limpar(page)
                                return False, f"a Ivibet RECUSOU a aposta ao vivo (ID {idx} sumiu) — NÃO entrou"
                            if re.search(r"\bPendente\b", ag[idx]) and _ >= 4:
                                break
                    await limpar(page)
                    return True, f"ID {idx}"
    if idx := await _nova(page, antes, linha, 2):
        await limpar(page)
        return True, f"ID {idx}"
    return False, "cliquei em APOSTA mas não achei a aposta em AS MINHAS APOSTAS. CONFIRA NA IVIBET (contei como feita)."


def _qtd(b):
    m = re.search(r"BOLETIM DE APOSTAS\s*\n\s*(\d+)", b)
    return int(m.group(1)) if m else 0


SIM_ELIMINAR = """() => { const q = [...document.querySelectorAll('*')].find(e => e.children.length === 0 && /deseja realmente eliminar/i.test(e.textContent));
  if (!q) return null; const qr = q.getBoundingClientRect();
  const ss = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && /^\\s*sim\\s*$/i.test(e.textContent))
    .map(e => [e, e.getBoundingClientRect()]).filter(([e, r]) => r.width > 0 && r.height > 0 && Math.abs(r.y - qr.y) < 150);
  if (!ss.length) return null; ss.sort((a, b) => Math.abs(a[1].y - qr.y) - Math.abs(b[1].y - qr.y)); const r = ss[0][1];
  return [r.x + r.width / 2, r.y + r.height / 2]; }"""


async def _sim_eliminar(page):
    """22/12: o SIM da pergunta "Deseja realmente eliminar todos os resultados?" do bilhete (antes clicava no 1º "Sim"
    da página, que podia ser de um mercado)."""
    for _ in range(6):
        xy = await page.evaluate(SIM_ELIMINAR)
        if xy:
            await page.mouse.click(xy[0], xy[1])
            return True
        await page.wait_for_timeout(500)
    return False


async def limpar(page):
    """Lixeira do bilhete + "SIM". True = bilhete vazio."""
    for _ in range(2):
        if _qtd(await page.evaluate(BILHETE)) == 0:
            return True
        try:
            xy = await page.evaluate(LIXEIRA)
            if not xy:
                return False
            await page.mouse.click(xy[0], xy[1])
            await page.wait_for_timeout(800)
            await _sim_eliminar(page)
            await page.wait_for_timeout(1200)
        except Exception:
            pass
    if _qtd(await page.evaluate(BILHETE)) == 0:
        return True
    # 22/12 (dono: "é só limpar o bilhete!"): a lixeira não resolveu -> o bilhete da Ivibet fica guardado no navegador
    # (localStorage/sessionStorage); apaga só as chaves do bilhete e recarrega a página
    try:
        await page.evaluate("""() => { for (const st of [localStorage, sessionStorage]) {
            for (const k of Object.keys(st)) if (/bet|slip|coupon|boletim|cupom|selection/i.test(k)) st.removeItem(k); } }""")
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(7000)
        if _qtd(await page.evaluate(BILHETE)) == 0:
            return True
        xy = await page.evaluate(LIXEIRA)   # e mais uma vez a lixeira, com a página nova
        if xy:
            await page.mouse.click(xy[0], xy[1])
            await page.wait_for_timeout(800)
            await _sim_eliminar(page)
            await page.wait_for_timeout(1200)
    except Exception:
        pass
    return _qtd(await page.evaluate(BILHETE)) == 0


# 29/12 (dono: "pode fazer ali na Betako, Bota Ficha e Ivibet" — liquidar pelo histórico da PRÓPRIA casa): Conta >
# Histórico de apostas (tabela: #id, data, tipo, odd, valor, ganho, estado). Só leitura.
URL_HIST = "https://ivi-betwins.com/pt/cabinet/betting-history"


def ler_hist(txt):
    out = []
    pad = re.compile(r"#(\d+)\t(\d{2})\.(\d{2})\.(\d{4}),\s*(\d{2}:\d{2})\t([^\t]*)\t([\d.]+)\t\s*R\$\s*([\d.,]+)\s*\t"
                     r"(?:\s*R\$\s*([\d.,]+)\s*)?\t\s*([^\t\n]+?)\s*(?:\t|\n|$)")
    num = lambda x: float(x.replace(",", "")) if x else 0.0
    for m in pad.finditer(txt or ""):
        bid, dd, mm, aa, hm, tipo, odd, valor, ganho, st = m.groups()
        try:
            out.append(dict(id=bid, quando=f"{aa}-{mm}-{dd}T{hm}", tipo=tipo.strip(), odd=float(odd), valor=num(valor),
                            retorno=num(ganho), status=st.strip()))
        except ValueError:
            continue
    return out


async def historico(page):
    await page.goto(URL_HIST, wait_until="domcontentloaded", timeout=40000)
    t = ""
    for _ in range(40):
        await page.wait_for_timeout(1000)
        t = await page.evaluate("document.body.innerText")
        if re.search(r"#\d{6,}\t", t):
            await page.wait_for_timeout(1000)
            t = await page.evaluate("document.body.innerText")
            break
    return ler_hist(t)
