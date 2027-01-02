"""29/12/2026 (dono: "vou vender o 1° produto hoje"; "todas as casas precisam ficar PERFEITAS rodando"): aposta das tips para
cada cliente da Cúpula Auto, com a SESSÃO DELE (perfil que ele conectou no painel, /opt/clientes/c<ID>/perfis/<casa>) e o
PROXY DELE, usando os mesmos módulos de casa do robô do dono (/opt/robo/casas) — nada do dono é tocado (nem Track, nem conta).

- candidatos(texto): lê a tip com os mesmos leitores do robô do dono (coco_ponte, onewin_ponte, bullsw_ponte, copawin_ponte,
  br365_ponte) + 99play e Betou (mesma plataforma da BR365) -> lista [(casa, t)] na ordem: casa da tip, depois a ALT.
- executar(cli, casa, t, brl, real): abre a casa na sessão do cliente, monta o bilhete, confere odd (>= justa ou odd -2%,
  simples >= 1,60), saldo e valor; TESTE = limpa sem apostar; REAL = aposta e confere pelo saldo se entrou.
Um Chrome por (cliente, casa), aberto só quando precisa; fecha com 10 min parado ou quando o painel pede a casa
(arquivo .fechar no perfil)."""
import chute as CH               # 31/12 (Victor): Chute da Sorte (leitura da tip e bilhete)
import apelido as AP              # 31/12: começo do e-mail de cada conta
import login_casa as LC        # 31/12 (Victor): entrar de novo com o login salvo
import asyncio
import datetime
import contextvars
import functools
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROBO = Path("/opt/robo")
sys.path.insert(0, str(ROBO))
_cwd = os.getcwd()
os.chdir(ROBO)
import coco_ponte as CP          # noqa: E402
import onewin_ponte as OP        # noqa: E402
import bullsw_ponte as BP        # noqa: E402
import copawin_ponte as WP       # noqa: E402
import br365_ponte as RP         # noqa: E402
from casas import cocobet as CB, botaficha as BF, onewin as W, bullsw as BU, copawin as CW, plataforma as P   # noqa: E402


def _mystake():
    """30/12 (dono: "adiciona a MYSTAKE também pros clientes"): a MyStake é o clone da CocoBet (mesmos números de jogo e de
    seleção, mesmo site) -> o mesmo módulo casas/cocobet com o endereço da MyStake."""
    spec = importlib.util.spec_from_file_location("cocobet_mystake", CB.__file__)
    m = importlib.util.module_from_spec(spec)
    # 30/12 (Soler/Bika, Galatasaray/Mens Sana: "não li a odd total"): o bilhete da MyStake é outra versão (sportsbookv4) com
    # outros nomes: "Total de cotas" (= Probabilidades Totais), "Apostar" (= Fazer Aposta), "Limpar Betslip" (= Limpar Boletim)
    src = Path(CB.__file__).read_text(encoding="utf-8")
    for velho, novo in (('"Probabilidades Totais" in t', 're.search(r"Probabilidades Totais", t)'),
                        ("Probabilidades Totais", "(?:Probabilidades Totais|Total de cotas)"),
                        ("Fazer Aposta|Nenhuma aposta selecionada", "Fazer Aposta|Nenhuma aposta selecionada|Limpar Betslip"),
                        ("Limpar Boletim", "Limpar (?:Boletim|Betslip)"),
                        ("^\\\\s*Fazer Aposta\\\\s*$", "^\\\\s*(?:Fazer Aposta|Apostar)\\\\s*$"),
                        ("^\\s*Fazer Aposta\\s*$", "^\\s*(?:Fazer Aposta|Apostar)\\s*$"),
                        ('name=re.compile(r"Fazer Aposta"', 'name=re.compile(r"^\\s*(?:Fazer Aposta|Apostar)\\s*$"')):
        src = src.replace(velho, novo)
    exec(compile(src, CB.__file__ + " (MyStake)", "exec"), m.__dict__)
    m.BASE = "https://mystake.win/br/sportsbook/prematch/match/"   # 30/12: a mystake.com bloqueia (Cloudflare 403); os links do grupo usam a .win
    return m


JS_PROMO = r"""()=>{
const RX=/Presente|Jogar Jogo|free\s?(?:spin|bet)s?|(?:rodada|giro)s? gr[áa]tis|parab[ée]ns|b[ôo]nus|roleta|promo[çc]|cashback|recompensa|raspadinha|\bgiros?\b|oferta|resgat/i;
const NAO=/c[óo]digo|senha|password|verifica|cloudflare|captcha|fazer login|sess[ãa]o|documento|limite|confirmar|aceitar altera|aposta (?:foi )?(?:realizada|aceita|feita)|bilhete|responsible|jogo respons|turbinad|super\s?odd/i;
const mx=innerWidth/2, my=innerHeight/2, R=e=>e.getBoundingClientRect();
const cima=(e,x,y)=>{const t=document.elementFromPoint(x,y);return !!t&&(e.contains(t)||t.contains(e))};
// solta por cima da página (fixa, ou marcada como janela) e curta: a coluna dos jogos também fala em bônus
const solta=e=>{for(let c=e;c&&c!==document.body&&c!==document.documentElement;c=c.parentElement){const k=getComputedStyle(c);
  if(k.position==='fixed'||(k.position==='absolute'&&+k.zIndex>=10)||c.tagName==='DIALOG'||/dialog/.test(c.getAttribute('role')||'')||/modal|popup|dialog/i.test(c.getAttribute('class')||''))
    return (c.innerText||'').length<=1500} return false};
const t0=document.elementFromPoint(mx,my);
const js=[];
for(let e=t0;e&&e!==document.body&&e!==document.documentElement;e=e.parentElement){const b=R(e);
  if(b.width>=250&&b.width<=1100&&b.height>=150&&b.left<mx&&b.right>mx&&b.top<my&&b.bottom>my&&(e.innerText||'').trim()&&solta(e)) js.push(e)}
const todo=js.map(e=>e.innerText).sort((a,b)=>b.length-a.length)[0]||'';
if(!js.length) return null;
// janela com botão de odd = é a própria aposta (superodd), não é propaganda
const odd=js.some(e=>[...e.querySelectorAll('button,[role=button],[class*=odd]')].some(b=>/^\s*\d{1,3}[.,]\d{2}\s*$/.test(b.textContent||'')));
if(odd||NAO.test(todo)||!RX.test(todo)) return '?'+todo.replace(/\s+/g,' ').replace(/\S+@\S+|\d/g,'#').slice(0,90);
const cx=js.sort((a,b)=>R(a).width*R(a).height-R(b).width*R(b).height);
for(const marcado of [1,0]) for(const c of cx){const q=R(c);
  const xs=[...c.querySelectorAll('button,a,i,span,svg,div,img')].filter(e=>{const b=R(e),x=b.left+b.width/2,y=b.top+b.height/2;
    const h=e.getAttribute('href'), m=`${e.getAttribute('class')||''} ${e.id||''} ${e.getAttribute('aria-label')||''}`, t=(e.textContent||'').trim();
    return b.width>=8&&b.width<=60&&b.height>=8&&b.height<=60&&q.right-x<=90&&y-q.top<=90&&t.length<=1&&!(h&&h!=='#')&&cima(e,x,y)
      &&(!marcado||/close|fechar|dismiss/i.test(m)||/[×✕✖xX]/.test(t))});
  if(xs.length) return xs[xs.length-1]}
return 'sem x'}"""


JS_FECHAR = """x => { for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'])
    x.dispatchEvent(new (t[0] === 'p' ? PointerEvent : MouseEvent)(t, {bubbles: true, cancelable: true, composed: true, view: window})); }"""


async def _fecha_promo(page, mouse=True, onde=""):
    """31/12 (Soler, MyStake 20:22, 22:42 e 23:34): a janela "Parabéns · Presente Recebido 20 freespins" cobre a página e nenhum clique chega
    no bilhete (o erro saía como "seleções antigas"). Fecha só no × dela: nunca "Jogar Jogo". -> True se fechou.
    01/01 (Soler, 3 tips): a MyStake trocou por "Sport Reload Bonus 35%" e a CopaWin do Bika abriu a roleta "Giro Grátis Diário" -> vale qualquer
    janela de promoção. Código, senha, limite, confirmação: não toca, só escreve no registro o que estava na tela.
    mouse=False (vigia_janelas, junto com a aposta): fecha pelo JS, para não mexer no mouse no meio de um clique."""
    ditas = page.__dict__.setdefault("_janelas_ditas", set()) if hasattr(page, "__dict__") else set()
    fechou = False
    for fr in list(getattr(page, "frames", None) or []):
        for _ in range(3):   # (pode vir outra atrás)
            try:
                h = await asyncio.wait_for(fr.evaluate_handle(JS_PROMO), 5)
                x = h.as_element()
                if x is None:
                    if (v := await h.json_value()) and v not in ditas:
                        ditas.add(v)
                        print("janela de promoção na tela e não achei o ×" if v == "sem x" else f"janela por cima da página que não conheço: {v[1:]}", onde, flush=True)
                    break
                await (x.click(timeout=3000) if mouse else x.evaluate(JS_FECHAR))
                fechou = True
                print(f"fechei a janela de promoção da casa {onde}".strip(), flush=True)
                await page.wait_for_timeout(700)
            except Exception as e:
                if mouse:
                    print("janela de promoção:", repr(e)[:150], flush=True)
                break
    return fechou


async def vigia_janelas(page, k):
    """01/01 (Victor: "ele tem que aprender a fechar os bagulho"): em TODAS as casas, enquanto o robô monta a aposta, fecha a janela de
    promoção que aparecer. Depois do clique em apostar não toca em nada (o recibo também é uma janela)."""
    try:
        while True:
            await asyncio.sleep(1.5)
            n = NAV.get(k)
            if not n or n.get("page") is not page or not n.get("ocupado") or page.is_closed():
                return
            if not (CLIQUE.get() or {}).get("c"):
                await _fecha_promo(page, mouse=False, onde=f"({k[1]}, cliente {k[0]})")
    except Exception as e:
        print("vigia_janelas:", repr(e)[:120], flush=True)


def _vigiar(page, k):
    """começa o vigia desta ida e para o da ida anterior (ele olha o "já cliquei" da aposta dele)."""
    n = NAV[k]
    if n.get("vj"):
        n["vj"].cancel()
    n["vj"] = asyncio.create_task(vigia_janelas(page, k))


BIL_ANT = {}   # conta -> (números dos jogos, nomes dos jogos no bilhete) da última aposta montada na CocoBet/MyStake
_JOGOS_BIL = re.compile(r"(?m)^\d+\n([^\n]+ - [^\n]+)$")


async def _ate(page, ler, seg):
    """02/01 (Soler, CocoBet com o proxy lento): espera ler() dar resposta por até seg segundos; recarregar antes disso só faz começar de novo."""
    for n in range(int(seg * 2)):
        if (v := await ler(page)) not in (None, ""):
            return v
        await page.wait_for_timeout(500)
    return await ler(page)


async def _ler_ate(page, M, seg, sobra=0):
    """saldo do topo esperando a página carregar. Zero com a conta devendo ter dinheiro = saldo ainda carregando: não conta como lido."""
    async def ler(pg):
        v = await M.saldo(pg)
        return None if v == 0 and sobra > 0.5 else v
    return await _ate(page, ler, seg)


async def _ve_bilhete(page, m):
    """texto do bilhete; vazio de verdade = a casa escreve isso na tela (CocoBet "Nenhuma aposta selecionada", MyStake "Nenhuma cota selecionada",
    que o leitor do dono não conhece e devolve ''). '' = ainda não carregou."""
    if tx := await m.texto_slip(page):
        return tx
    for fr in list(getattr(page, "frames", None) or []):
        try:
            if re.search(r"Nenhum[ao]? \w+ selecionad[ao]", await fr.evaluate("document.body.innerText"), re.I):
                return "Nenhuma aposta selecionada"
        except Exception:
            pass
    return ""


def _so_a_tip(m, montar):
    """02/01 (Soler, CocoBet 10:33 e 11:26): página ainda em branco contava como bilhete vazio e a aposta ANTERIOR ficava no bilhete (mesmo nº de
    seleções -> passava). Agora só monta depois de VER o bilhete vazio, e recusa bilhete com os jogos da aposta anterior."""
    def dono(page):
        return next((k for k, n in NAV.items() if n.get("page") is page), id(page))

    async def _montar(page, sels, *a, **k):
        for vez in range(2):
            page._montando, page._sem_tela = True, False
            try:
                r = await montar(page, sels, *a, **k)
            finally:
                page._montando = False
            if page._sem_tela:
                return False, "a página da casa não carregou a tempo e não vi se o bilhete estava vazio — não apostei", None
            if not r[0]:
                return r
            ids, jogos = {j for j, _ in sels}, _JOGOS_BIL.findall(str(r[1]))
            ant = BIL_ANT.get(dono(page))
            if not (ant and jogos and ant[0] != ids and sorted(ant[1]) == sorted(jogos)):
                BIL_ANT[dono(page)] = (ids, jogos)
                return r
            print(f"bilhete ainda com os jogos da aposta anterior ({vez + 1}ª vez): {jogos}", flush=True)
        await m.limpar(page)
        return False, "o bilhete ficou com os jogos da aposta anterior — não apostei", None
    return _montar


def _sem_promo(m):
    """CocoBet/MyStake/CopaWin/Bullsw: fecha a janela de promoção antes de mexer no bilhete. Só na cópia dos clientes (o casas/cocobet do dono fica igual)."""
    limpar, por_valor, apostar = m.limpar, m.por_valor, m.apostar

    async def _limpar(page):
        montando = getattr(page, "_montando", False)
        if montando and not await _ate(page, lambda pg: _ve_bilhete(pg, m), 40):   # em branco não é vazio
            page._sem_tela = True
            return False
        for _ in range(3):
            await _fecha_promo(page)
            ok = await limpar(page) or (await _fecha_promo(page) and await limpar(page))
            if not ok or not montando:
                return ok
            await page.wait_for_timeout(2000)   # o bilhete guardado pode voltar logo depois de a página abrir
            if "Nenhuma aposta selecionada" in await _ve_bilhete(page, m):
                return True
        return False

    async def _por_valor(page, v):
        await _fecha_promo(page)
        try:
            return await por_valor(page, v)
        except Exception:   # a janela apareceu no meio: ainda não cliquei em apostar
            if not await _fecha_promo(page):
                raise
            return await por_valor(page, v)

    async def _apostar(page, *a):
        """01/01 (CocoBet 15:04 e 20:20, clientes 4 e 5): a casa diz "Odds Changed" com a odd velha no bilhete, ou o botão vira "Aceitar
        Alterações" antes do clique. Diz "não consegui aceitar": o _coco confere o saldo e, se NÃO entrou, monta de novo com a odd de agora."""
        await _fecha_promo(page)
        page._viu_odd = False
        try:
            r = await apostar(page, *a)
        except RuntimeError as e:
            if "não está visível/clicável" not in str(e):
                raise
            return False, "o botão de apostar não apareceu (a odd deve ter mudado) e não consegui aceitar — NÃO apostei"
        if not r[0] and "não confirmou" in str(r[1]) and page._viu_odd:
            return False, "a odd mudou na hora do clique, não consegui aceitar e a casa não confirmou. CONFIRA NA CASA (contei como feita)."
        return r
    if ler := getattr(m, "texto_slip", None):   # (só CocoBet/MyStake)
        async def _texto_slip(page):
            tx = await ler(page)
            if re.search(r"odds? changed", tx or "", re.I):
                page._viu_odd = True
            return tx
        m.texto_slip = _texto_slip
        m.montar = _so_a_tip(m, m.montar)
    m.limpar, m.por_valor, m.apostar = _limpar, _por_valor, _apostar
    return m


MS = _sem_promo(_mystake())
CB = _sem_promo(CB)


def _linha_zero(mod):
    """31/12 (Crewe (0) do Bika): o gerador do link da Bullsw/CopaWin some com a linha do Handicap Asiático quando ela é 0 -> cópia do
    módulo só para os clientes (o robô e o leitor do dono seguem com o original): completa a linha e aceita os jeitos de escrever 0
    (home_0, home_0.0, home_-0, ou "home" com o 0 no botão). Quem confere se a tip diz "(0)" é o _bullsw."""
    src = Path(mod.__file__).read_text(encoding="utf-8")
    trocas = (('''            return f"j{mj.group(1)}|{x['n']}|{sel}"''',
               '''            sel += "_0" if sel in ("home", "away") and re.match(r"Handicap Asi[áa]tico", x["n"]) else ""
            return f"j{mj.group(1)}|{x['n']}|{sel}"'''),
              ("  const acha = () => [", r"""  const z = sel.match(/^(home|away)_0$/), zero = (b, v) => z && (new RegExp('^' + z[1] + '_[+-]?0(\\.0+)?$').test(v || '')
      || (v === z[1] && /(^|[^\d.,])[+-]?0([.,]0+)?(?![\d.,])/.test(b.innerText || '')));
  const acha = () => ["""),
              (".includes(sel));", ".some(v => v === sel || zero(b, v)));"),
              ("return {n: bs.length};", "return {n: bs.length, tem: [...document.querySelectorAll('button.odd-btn')].filter(b => b.getAttribute('data-market-name') === nome)"
                                         ".slice(0, 12).map(b => b.getAttribute('data-selection'))};"),
              ('''    if r.get("n") != 1:\n''', '''    if r.get("n") != 1:\n        print("não achei no jogo:", URL, nome, sel, r, flush=True)\n'''))
    for velho, novo in trocas:
        if src.count(velho) != 1:   # o arquivo do dono mudou: fica o original (e o teste clientes_bullsw_linha0 acusa)
            print(f"linha 0: {mod.__name__} mudou, uso o original", flush=True)
            return mod
        src = src.replace(velho, novo)
    m = importlib.util.module_from_spec(importlib.util.spec_from_file_location(mod.__name__.split(".")[-1] + "_clientes", mod.__file__))
    exec(compile(src, mod.__file__ + " (clientes)", "exec"), m.__dict__)
    return m


BU, CW = _sem_promo(_linha_zero(BU)), _sem_promo(_linha_zero(CW))


def _recusa(nome_casa, msg):
    """30/12 (Thunderpick do Soler: "not enough balance to place a bet"): recusa por falta de saldo vira 💸 (pausa a casa e
    avisa o cliente, como as outras faltas de saldo); o resto continua ❌."""
    if re.search(r"not enough balance|insufficient (?:funds|balance)|saldo insuficiente|sem saldo", msg or "", re.I):
        return f"💸 sem saldo na {nome_casa} (a casa recusou: {(msg or '')[:100]})"
    return f"❌ a {nome_casa} recusou: {(msg or '')[:140]}"
os.chdir(_cwd)

PASTA = Path(os.environ.get("CLIENTES_PASTA", "/opt/clientes"))
DISPLAY = ":120"
PARADO_MIN = 10
ESTACIONAR_S = 90   # 30/12: navegador parado há 90 s -> página em branco (CPU)
MAX_CHROME = int(os.environ.get("CLIENTES_MAX_CHROME", "12"))   # 29/12 (dono: a odd tem que pegar para TODOS; demora do robô nunca): era 4
ODD_MIN = 1.6
NOME = {"mystake": "MyStake", "cocobet": "CocoBet", "botaficha": "Bota Ficha", "1win": "1win", "bullsw": "Bullsw", "copawin": "CopaWin",
        "br365": "BR365", "99play": "99play", "betou": "Betou", "thunderpick": "Thunderpick",
        "velvetspin": "Velvet", "betaro": "Betaro", "trunfobet": "Trunfo", "jogou": "Jogou",
        "chutedasorte": "Chute da Sorte"}   # 31/12 (Victor)


# ------------------------------------------------------------------ 99play e Betou = plataforma da BR365 (mesmos jogos e ids)
def _plat(nome, base, host):
    spec = importlib.util.spec_from_file_location(f"casas._plat_{nome}", str(ROBO / "casas" / "br365.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.BASE = base

    async def _api(page, caminho):
        if host not in page.url:
            await page.goto(m.BASE + "/sports", wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(3000)
        return await page.evaluate(m.JS_GET, m.API + caminho)
    m._api = _api
    return m


PLAT = {"br365": _plat("br365", "https://br365.xyz", "br365"), "99play": _plat("99play", "https://99play.io", "99play"),
        "betou": _plat("betou", "https://bettou.com", "bettou"),
        # 30/12: Velvet, Betaro e Trunfo = mesma plataforma (a API /sports-native-api responde igual à da BR365)
        "velvetspin": _plat("velvetspin", "https://velvetspin.fun", "velvetspin"),
        "betaro": _plat("betaro", "https://betarobet.com", "betarobet"),
        "trunfobet": _plat("trunfobet", "https://trunfopt.com", "trunfopt")}


def _promo_id(link):
    """link do Peixe de superodd (...?peixe=a.BASE64 de [{"t": 22490424}]...#/.../event/18349187) -> {"id", "ev"} ou None.
    "t" = o número da superodd na API de promoções da própria casa."""
    import base64
    m = re.search(r"[?&]peixe=a\.([\w\-]+)", link or "")
    if not m:
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(m.group(1) + "=" * (-len(m.group(1)) % 4)))
    except Exception:
        return None
    if not (isinstance(d, list) and len(d) == 1 and isinstance(d[0], dict) and str(d[0].get("t") or "").isdigit()):
        return None
    ev = re.search(r"/event/(\d+)", link)
    return {"id": str(d[0]["t"]), "ev": ev.group(1) if ev else None}


def _ler_promo(texto, casa_re, chave):
    """30/12 (Soler: "o bot não pegou essa última do Águas" na Betou): post de SUPERODD dos canais do Peixe -> a tip com o número da
    superodd (_promo) e o limite em R$ (_limite). Sem o número ou sem o limite em reais = None (como era)."""
    t = OP.ler(texto, casa_re, chave)
    if not t or t.get("esperar"):
        return t
    pr, lim = _promo_id(t.get("link")), re.search(r"🚦[^\n]*R\$\s*([\d.]+,\d{2})", texto)
    if not pr or not lim or not t.get("odd"):
        return None
    t.update(_promo=pr, _limite=float(lim.group(1).replace(".", "").replace(",", ".")))
    pct = re.search(r"(?m)^\W*🛑\ufe0f?\s*([\d.,]+)\s*%", texto)
    if pct and not t.get("aporte"):   # na superodd o 💰 do post é o limite da casa; o valor da tip é o 🛑
        t["u"] = float(pct.group(1).replace(",", "."))
    return t


def _ler_br365(texto):
    if re.search(r"🚦|Limite da aposta", texto or ""):
        return _ler_promo(texto, RP.CASA_RE, RP._link)
    return RP.ler(texto)


def _ler_plat(casa_re, link_re):
    def chave(u):
        m = re.search(link_re, u or "")
        return ("p" + m.group(1)) if m else None

    def ler(texto):
        if re.search(r"🚦|Limite da aposta", texto or ""):
            return _ler_promo(texto, casa_re, chave)   # 30/12: superodd (🚦): só pelo número dela na casa (o texto acharia o mercado comum)
        t = OP.ler(texto, casa_re, chave)
        if t and not t.get("esperar") and " / " in (t.get("pick") or ""):
            return None   # múltipla: ainda não
        return t
    return ler


def _tp_chave(u):
    """29/12: link da tip da Thunderpick (go.thunder.partners/...landingPage=thunderpick.io/match/ID?peixe=h.BASE64)."""
    from urllib.parse import unquote
    m = re.search(r"thunderpick\.io/match/(\d+)\?peixe=(h\.[\w\-]+)", unquote(unquote(u or "")))
    return m.group(0) if m else None


def _tp_sels(chave):
    import base64
    m = re.search(r"match/(\d+)\?peixe=h\.([\w\-]+)", chave or "")
    if not m:
        return None, []
    b = m.group(2)
    try:
        return m.group(1), json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except Exception:
        return m.group(1), []


def _ler_tp(texto):
    t = OP.ler(texto or "", r"thunder\s*pick(?:\.io)?", _tp_chave)
    if not t or t.get("esperar"):
        return t
    ev, sels = _tp_sels(t.get("sb"))
    if isinstance(sels, list) and len(sels) > 1:
        ss, mot = _tp_pernas(sels, t.get("jogo"), t.get("pick"))
        if mot:
            print(f"Thunderpick múltipla: {mot}: {t.get('jogo')} | {t.get('pick')} | {sels}", flush=True)
            return None
        return dict(t, tp=ss[0], tps=ss, n_sel=len(ss))
    if len(sels) != 1:
        return None   # link sem a seleção
    return dict(t, tp=dict(sels[0], e=ev))


def _tp_pernas(sels, jogo, pick):
    """01/01: múltipla. O link traz cada perna com o jogo dela ({"e", "m", "b", "s", "o"}); 🆚 "A x B / C x D" e 📌 "P1 / P2 - M1 / M2" (ou um
    mercado só, se for igual) na mesma ordem. -> (pernas com "pick" e "hc", None) ou (None, motivo). O que não bater com o texto não vai."""
    n = len(sels)
    if not all(isinstance(x, dict) and str(x.get("e") or "").isdigit() and x.get("m") and x.get("s") for x in sels):
        return None, "link com perna incompleta"
    if len({str(x["e"]) for x in sels}) != n:
        return None, "duas seleções do mesmo jogo"
    jogos, picks = [[y.strip() for y in re.split(r"\s+/\s+", x or "")] for x in (jogo, pick)]
    if len(jogos) != n or len(picks) < n:
        return None, f"o link tem {n} seleções e a tip mostra {len(jogos)} jogos"
    picks = picks[:n - 1] + [re.split(r"\s+-\s+", picks[n - 1])[0]]
    out = []
    for x, p in zip(sels, picks):
        hc = _tp_hc(p)
        if hc is not None or "handicap" in str(x["m"]).lower():   # a linha que vale é a escrita na tip (no link, "b" é a do mandante)
            if hc is None:
                return None, f"handicap sem a linha escrita na tip ({p})"
            x = dict(x, b=f"{hc:+g}")
        elif (m := re.search(r"\b(mais|menos) de (\d+(?:[.,]\d+)?)", p, re.I)):
            if str(x["s"]).lower() != ("over" if m.group(1).lower() == "mais" else "under") or CP._num(str(x.get("b") or "nan")) != CP._num(m.group(2)):
                return None, f"o link ({x['s']} {x.get('b')}) não é o da tip ({p})"
        out.append(dict(x, e=str(x["e"]), pick=p, hc=hc))
    return out, None


# ------------------------------------------------------------------ 30/12 (dono: "precisamos adicionar essa"): Jogou
# Plataforma própria, página em HTML puro: cada odd é um <button class="sbo-odd" data-selection-id=...>. O link da tip do
# Peixe traz a seleção: jogou.io/esportes/odds/jogo/87614?peixe=f.BASE64([{"so":390,"s":["11028778"],"e":"87614","o":3.28}])
JG = "https://jogou.io"


def _jg_chave(u):
    m = re.search(r"jogou\.io/esportes/odds/jogo/(\d+)\?peixe=(f\.[\w\-]+)", u or "")
    return m.group(0) if m else None


def _ler_jg(texto):
    import base64
    t = OP.ler(texto or "", r"jogou(?:\.io)?", _jg_chave)
    if not t or t.get("esperar"):
        return t
    m = re.search(r"jogo/(\d+)\?peixe=f\.([\w\-]+)", t.get("sb") or "")
    if not m:
        return None
    try:
        sels = json.loads(base64.urlsafe_b64decode(m.group(2) + "=" * (-len(m.group(2)) % 4)))
    except Exception:
        return None
    if len(sels) != 1 or len(sels[0].get("s") or []) != 1:
        return None   # múltipla/criar aposta: ainda não
    return dict(t, jg={"e": m.group(1), "s": str(sels[0]["s"][0]), "o": sels[0].get("o")})


async def _jg_limpar(page):
    for _ in range(3):
        if not await page.locator(".sbo-cupom-item").count():
            return True
        try:
            await page.locator("button.sbo-cupom-limpar", has_text="Limpar").first.click(timeout=3000)
        except Exception:
            try:
                await page.locator("button.sbo-cupom-item-remove").first.click(timeout=3000)
            except Exception:
                pass
        await page.wait_for_timeout(1200)
    return not await page.locator(".sbo-cupom-item").count()


async def _jg_turbo(page, sid):
    """01/01 (Bika: "identifica a odd riscada com a odd atual e fala que dropou"): a seleção com "odd turbinada" tem DOIS botões na página do jogo:
    o comum (data-odd = a odd normal, a que a casa mostra riscada) e o turbinado. -> (botão, odd, máximo em R$ ou None) ou None."""
    b = page.locator(f'button[data-super-odd-id][data-selecao-id="{sid}"]')
    for i in range(await b.count()):
        x = b.nth(i)
        try:
            if await x.get_attribute("data-super-simples") != "1" or not await x.is_enabled():
                continue
            teto = await x.get_attribute("data-teto")
            return x, float(await x.get_attribute("data-odd")), float(teto) if teto and float(teto) > 0 else None
        except (TypeError, ValueError):
            continue
    return None


async def _jg_odd_bilhete(page):
    """odd que vale no bilhete: sem a riscada (<del>), que vem antes da turbinada."""
    it = page.locator(".sbo-cupom-item-odd")
    if await it.count() != 1:
        return None
    return P._odd_txt(await it.first.evaluate("e => { const c = e.cloneNode(true); c.querySelectorAll('del, s, strike').forEach(x => x.remove()); return c.textContent; }"))


async def _jg_saldo(page):
    """saldo no topo da Jogou (tenta por ~5 s), ou None."""
    for _ in range(10):
        try:
            mm = re.search(r"SALDO\s*:?\s*R\$\s*([\d.]*\d,\d{2})", await page.evaluate("document.body.innerText"), re.I)
            if mm:
                return float(mm.group(1).replace(".", "").replace(",", "."))
        except Exception:
            pass
        await page.wait_for_timeout(500)
    return None


async def _jg_textos(page):
    """linhas do bilhete e dos avisos da casa."""
    tx = "\n".join([await P._txt(page, ".sbo-cupom-painel"), await P._txt(page, "[role=alert], [role=dialog], .toast, [class*=toast], [class*=cupom-msg], [class*=notif]")])
    return [l for l in (re.sub(r"\s+", " ", x).strip() for x in tx.splitlines()) if l]


_RE_MAX = re.compile(r"(?:limite|m[áa]x(?:im[oa])?|max(?:imum)?)\b\.?[^\d\n%]{0,40}?(\d[\d.,]*)(?!\s*(?:%|sele|\d))", re.I)


def _max_da_casa(msg):
    """valor máximo que a casa escreveu ao recusar ("limite de R$ 30,00", "(máx R$ 30.00)") -> número, ou None. Mínimo, odd e recusa
    incerta ("CONFIRA NA CASA") não valem."""
    m = str(msg or "")
    if re.search(r"confira na casa|pode ter entrado|💸|m[íi]nim|\bodds?\b", m, re.I) or not (g := _RE_MAX.search(m)):
        return None
    n = g.group(1).rstrip(".,")
    if "," in n and "." in n:
        n = n.replace(".", "").replace(",", ".") if n.rfind(",") > n.rfind(".") else n.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", n):
        n = re.sub(r"[.,]", "", n)
    try:
        return float(n.replace(",", "."))
    except ValueError:
        return None


def _cortou(total, brl):
    """a casa trocou sozinha o valor do bilhete pelo máximo dela (Betou 30/12: pus 62,50 e ficou 10,00)? -> True. Número que é só o
    começo do que foi digitado (39 -> 3) é digitação pela metade, não limite."""
    if not total or not 1 <= total < brl - 0.009:
        return False
    d = lambda v: f"{v:.2f}".replace(".", "").rstrip("0")
    return not d(brl).startswith(d(total))


async def _digita_de_novo(page, campo, brl):
    """o bilhete mostra menos que o pedido: limite da casa ou digitação pela metade? Escreve outra vez; o que ficar é o que a casa aceita."""
    await P.clicar(page, campo)
    await campo.fill("")
    await campo.type(P._fmt_valor(brl), delay=60)
    await page.wait_for_timeout(1500)
    return P._odd_txt(await P._txt(page, P.SEL["slip_total"]))


def _aceita_menos(f):
    """31/12 (Victor: "o limite é X e passa só Y: em vez de recuar o bot deve apostar e avisar"): a casa recusou com certeza e disse o máximo
    dela -> aposta de novo, uma vez, com o máximo (nunca acima do pedido; odd, saldo e seleção conferidos outra vez). O que falta vai
    para a próxima conta/clone pelo _proxima_conta, que lê o _valor_feito."""
    @functools.wraps(f)
    async def g(page, *a):
        *antes, t, brl, real, minimo = a
        r = await f(page, *a)
        mx = None if r[0] or not real else _max_da_casa(r[1])
        if mx and f.__name__ in ("_coco", "_1win", "_bullsw") and "NÃO aceitou (saldo" not in r[1]:
            return r   # nessas o texto da recusa sozinho não prova: só vai de novo se o saldo mostrou que não entrou
        if not mx:
            return r
        if u := re.match(r"US\$ (\d+(?:\.\d+)?)", str(r[3] or "")):   # carteira em dólar: o máximo também é em dólar
            mx = mx * brl / float(u.group(1)) if float(u.group(1)) else 0
        mx = math.floor(mx * 100 + 1e-6) / 100
        if not 1 <= mx < brl - 0.009:
            return r
        print(f"a casa só aceita {_r(mx)} de {_r(brl)} ({str(r[1])[:120]}): vou com o máximo dela", flush=True)
        t["_valor_feito"] = mx
        nao_entrou()
        ok, msg, odd, txt = await f(page, *antes, t, mx, real, minimo)
        if ok:
            msg = f"{msg} (a casa só aceitou {_r(mx)} de {_r(brl)}: faltaram {_r(brl - mx)})"
        return ok, msg, odd, txt
    return g


@_aceita_menos
async def _jogou(page, t, brl, real, minimo, _de_novo=False):
    txt = _r(brl)
    sel = t.get("jg") or {}
    if not sel.get("s"):
        return False, "a tip não trouxe a seleção da Jogou", None, txt
    await page.goto(f"{JG}/esportes/odds/jogo/{sel['e']}", wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(5000)
    if await page.get_by_text("Você tem 18 anos ou mais?").count() and await page.get_by_text("Você tem 18 anos ou mais?").first.is_visible():
        return False, "a Jogou está pedindo a confirmação de idade: abra a Jogou no painel (Conectar), confirme e toque em Terminei", None, txt
    if not await _jg_limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", None, txt
    bt = page.locator(f'button.sbo-odd[data-selection-id="{sel["s"]}"]')
    turbo = await _jg_turbo(page, sel["s"])
    if not await bt.count() and not turbo:
        return False, "🚫 a linha não está mais na Jogou — pulei", None, txt
    vis = page.locator(f'button.sbo-odd[data-selection-id="{sel["s"]}"] >> visible=true')   # há cópias escondidas (dicas)
    b = vis.first if await vis.count() else bt.first
    try:
        odd = float(await b.get_attribute("data-odd")) if await bt.count() else None
    except Exception:
        odd = None
    # a tip é da turbinada (odd da tip mais perto dela) ou a normal não serve -> vai na turbinada; senão, a normal, que não tem o limite menor
    if turbo and (odd is None or abs((t.get("odd") or 0) - turbo[1]) < abs((t.get("odd") or 0) - odd) or _odd_ok(odd, minimo, t)):
        b, odd = turbo[0], turbo[1]
        if turbo[2] and turbo[2] < brl - 0.009:
            brl = t["_valor_feito"] = turbo[2]
            txt = f"{_r(brl)} (máximo da odd turbinada)"
    else:
        turbo = None
    if (e := _odd_ok(odd, minimo, t)):
        return False, e, odd, txt
    info = f"{await b.get_attribute('data-mercado') or ''} · {await b.get_attribute('data-rotulo') or ''}".strip(" ·")
    try:
        await b.scroll_into_view_if_needed(timeout=5000)
        await b.click(timeout=8000)
    except Exception:
        await b.evaluate("e => e.click()")   # algo por cima do botão (aviso/banner): clica direto nele
    await page.wait_for_timeout(2500)
    if await page.locator(".sbo-cupom-item").count() != 1:
        n = await page.locator(".sbo-cupom-item").count()
        await _jg_limpar(page)
        return False, f"o bilhete ficou com {n} seleções — limpei", odd, txt
    try:   # Simples (não múltipla)
        await page.locator("button.sbo-cupom-tipo-aba", has_text="Simples").first.click(timeout=2000)
    except Exception:
        pass
    if turbo and not str(await page.locator(".sbo-cupom-item").first.get_attribute("data-item") or "").startswith("super:"):
        await _jg_limpar(page)
        return False, "a odd turbinada não entrou no bilhete da Jogou — não apostei", odd, txt
    odd_bil = await _jg_odd_bilhete(page)
    if (e := _odd_ok(odd_bil, minimo, t)):
        await _jg_limpar(page)
        return False, e, odd_bil, txt
    odd = odd_bil
    vis = page.locator("input[name=aposta] >> visible=true")
    if not await vis.count():   # bilhete recolhido: abre
        try:
            await page.locator(".sbo-cupom-topo").first.click(timeout=4000)
            await page.wait_for_timeout(1200)
        except Exception:
            pass
    if not await vis.count():
        await _jg_limpar(page)
        return False, "não achei o campo do valor no bilhete da Jogou — não apostei", odd, txt
    campo = vis.first
    try:
        await campo.click(timeout=5000)
        await campo.fill("")
        await campo.type(P._fmt_valor(brl), delay=40)
    except Exception:   # algo por cima do campo: põe o valor direto nele (o retorno abaixo confere)
        await campo.fill(P._fmt_valor(brl), force=True)
    await page.wait_for_timeout(1200)
    ret = P._odd_txt((await P._txt(page, ".sbo-cupom-retorno")).replace("Retorno potencial", ""))
    if not ret or abs(ret - brl * odd) > max(0.05, brl * odd * 0.002):
        await _jg_limpar(page)
        return False, f"o bilhete mostra retorno {ret} e esperava {brl * odd:.2f} — não apostei", odd, txt
    botao = page.locator("button.sbo-cupom-confirmar").first
    rot = (await P._txt(page, "button.sbo-cupom-confirmar")).lower()
    if "entrar" in rot or "cadastr" in rot:
        await _jg_limpar(page)
        if real:
            return False, "a Jogou não está logada (conecte de novo no painel) — não apostei", odd, txt
        return True, f"🧪 TESTE: bilhete montado e conferido ({info}), {txt} @ {odd} — não apostei (a conta não está logada)", odd, txt
    if not real:
        await _jg_limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido ({info}), {txt} @ {odd} — não apostei", odd, txt
    # 30/12 (Soler, Rice x Temple 12:24: "não confirmou em 20 s"): é a mesma plataforma da BotaFicha — o Confirmar fica
    # desligado (data-carregando) enquanto a casa confere o preço; clicar nessa hora não faz nada -> espera ligar (até 25 s)
    # 30/12 (Soler, Vechta R$ 37,50 com R$ 13,50 na conta): a Jogou não avisa falta de saldo, só não registra -> confere antes
    sd = await _jg_saldo(page)
    _gs(page, sd)
    if real and sd is not None and sd + 1e-9 < brl:
        await _jg_limpar(page)
        return False, f"💸 saldo insuficiente na Jogou: R$ {sd:.2f}, a aposta precisa de R$ {brl:.2f} — não apostei", odd, txt
    antes, _ = await _jg_abertas(page.context)
    t["_jg_antes"] = antes
    for _ in range(50):
        try:
            if await botao.is_enabled() and (await botao.get_attribute("data-carregando") or "0") == "0":
                break
        except Exception:
            pass
        await page.wait_for_timeout(500)
    else:
        await _jg_limpar(page)
        return False, "o Confirmar da Jogou ficou desligado por 25 s (a casa conferindo o preço) — NÃO apostei", odd, txt
    # 31/12 (Soler, Pacers x Magic R$ 62,50: "não apareceu em Minhas apostas" sem dizer por quê): a opção "Odd mudou até 5%" fica sempre
    # escrita no bilhete e fazia o robô ignorar a recusa da casa -> só vale o texto que APARECEU depois do clique, e ele vai para o registro
    base_tx = set(await _jg_textos(page))
    novas = []
    clicou()
    try:
        await botao.click(timeout=8000)
    except Exception:
        await botao.evaluate("b => b.click()")
    for _ in range(20):
        await page.wait_for_timeout(1000)
        for l in await _jg_textos(page):
            if l not in base_tx and l not in novas and not re.search(r"odd mudou até", l, re.I):
                novas.append(l)
        msg = " ".join(novas).lower()
        if re.search(r"aposta (feita|realizada|confirmada|registrada|aceita)|sucesso|boa sorte", msg):
            return True, f"✅ {txt} @ {odd} · {info}", odd, txt
        if re.search(r"saldo insuficiente|recusad|\berro\b|limite|máxim|odd mudou|indispon|suspens|n[ãa]o (?:foi )?poss[íi]vel", msg):
            print(f"Jogou recusou (saldo {sd}, valor {brl}): {msg[:300]}", flush=True)
            if _max_da_casa(msg):   # 31/12: vai de novo com o máximo da casa -> antes, prova que esta não entrou
                await page.wait_for_timeout(4000)
                dp, _ = await _jg_abertas(page.context)
                if antes is None or dp != antes:
                    return (True, f"✅ {txt} @ {odd} · {info} (conferida em Minhas apostas: {dp} em aberto)", odd, txt) if antes is not None and dp and dp > antes \
                        else (False, f"{_recusa('Jogou', msg)} — não consegui conferir. CONFIRA NA CASA", odd, txt)
            await _jg_limpar(page)
            return False, _recusa("Jogou", msg), odd, txt
    depois, _ = await _jg_abertas(page.context)
    if antes is not None and depois is not None and depois > antes:
        return True, f"✅ {txt} @ {odd} · {info} (conferida em Minhas apostas: {depois} em aberto)", odd, txt
    if antes is not None and depois is not None:
        await page.wait_for_timeout(8000)
        depois2, _ = await _jg_abertas(page.context)
        if depois2 is not None and depois2 > antes:
            return True, f"✅ {txt} @ {odd} · {info} (conferida em Minhas apostas: {depois2} em aberto)", odd, txt
        viu = " | ".join(novas)[:200]
        await _jg_limpar(page)
        try:
            await page.reload(wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(3000)
            sd2 = await _jg_saldo(page)
        except Exception:
            sd2 = None
        print(f"Jogou: cliquei e não entrou (saldo {sd} -> {sd2}, valor {brl}, em aberto {antes} -> {depois2}, de novo={_de_novo}); a casa mostrou: {viu!r}", flush=True)
        if sd is not None and sd2 is not None and sd - sd2 >= brl * 0.5:
            return False, "cliquei em Confirmar, a aposta não apareceu em Minhas apostas, mas o saldo caiu. CONFIRA NA CASA (pode ter entrado)", odd, txt
        if not _de_novo and depois2 == antes and sd is not None and sd2 is not None and abs(sd - sd2) < 0.011:
            return await _jogou.__wrapped__(page, t, brl, real, minimo, True)   # com certeza não entrou: monta de novo uma vez (confere odd e saldo outra vez)
        return False, "cliquei em Confirmar, mas a aposta não apareceu em Minhas apostas — não entrou" + (f" (a casa mostrou: {viu})" if viu else "") + (f". Saldo lá: {_r(sd2)}" if sd2 is not None else ""), odd, txt
    return False, "a Jogou não confirmou em 20 s — CONFIRA NA CASA (pode ter entrado)", odd, txt


@_aceita_menos
async def _chute(page, t, brl, real, minimo):
    return await CH.apostar(page, t, brl, real, minimo, sys.modules[__name__])   # 31/12: o bilhete mora em chute.py


async def _jg_abertas(ctx):
    """30/12: (nº de apostas Em aberto, texto da página) em Minhas apostas da Jogou — outra aba, só leitura. (None, '') = não li."""
    g = await ctx.new_page()
    try:
        await g.goto(JG + "/esportes/odds/minhas-apostas?aba=abertas", wait_until="domcontentloaded", timeout=30000)
        for _ in range(30):
            await g.wait_for_timeout(500)
            t = await g.evaluate("document.body.innerText")
            m = re.search(r"Em aberto\s*\n\s*(\d+)", t)
            if m:
                return int(m.group(1)), t
            if re.search(r"Em aberto\s*\n\s*Resolvidas", t):
                return 0, t
        return None, ""
    except Exception:
        return None, ""
    finally:
        try:
            await g.close()
        except Exception:
            pass


def _ler_1win(texto):
    """02/01 (Bika, Jeunesse x Zarzis / Maghreb Fez x Rabat): o leitor do dono não diz que a tip do Peixe é dupla; o cupom vinha com as 2 odds
    mais a odd total e o robô recusava ("3 seleções, a tip é simples"). Conta as partes do jogo e do pick; se não batem, fica como simples."""
    t = OP.ler(texto or "")
    if t and not t.get("esperar"):
        j, p = (len(re.split(r"\s+/\s+", str(t.get(k) or "").strip())) for k in ("jogo", "pick"))
        if j == p > 1:
            t = dict(t, n_sel=j)
    return t


LEITORES = [   # (casa, leitor). coco_ponte.ler devolve cocobet (também MyStake) ou botaficha (também ALT Bota Ficha)
    (None, CP.ler), ("1win", _ler_1win), ("bullsw", BP.ler), ("copawin", WP.ler), ("br365", _ler_br365),
    ("99play", _ler_plat(r"99\s*play(?:\.\w+)?", r"99play\.\w+/\S*?[?&]peixe=([\w.\-]+)")),
    ("betou", _ler_plat(r"bett?ou(?:\.fun|\.com)?", r"bett?ou\.\w+/\S*?[?&]peixe=([\w.\-]+)")),
    ("velvetspin", _ler_plat(r"velvet\s*(?:spin)?(?:\.\w+)?", r"velvetspin\.\w+/\S*?[?&]peixe=([\w.\-]+)")),
    ("betaro", _ler_plat(r"betaro(?:bet)?(?:\.\w+)?", r"betarobet\.\w+/\S*?[?&]peixe=([\w.\-]+)")),
    ("trunfobet", _ler_plat(r"trunfo(?:bet|pt)?(?:\.\w+)?", r"trunfo\w*\.\w+/\S*?[?&]peixe=([\w.\-]+)")),
    ("thunderpick", _ler_tp),   # 29/12 (dono: autorizada)
    ("jogou", _ler_jg),         # 30/12
    ("chutedasorte", lambda x: CH.ler(x, OP)),   # 31/12 (Victor: autorizada)
]


# 30/12 (Victor): a casa principal da tip é uma que o robô dos clientes não faz (Stake.com, Captainsbet) e a tip traz ALT numa que ele
# faz -> vai na ALT, com a odd, o valor e o link escritos para a própria ALT (antes só a ALT da Bota Ficha era aproveitada)
ALT_CASAS = (("cocobet", r"coco\s*bet", "CocoBet"), ("mystake", r"my\s*stake", "MyStake"), ("thunderpick", r"thunder\s*pick(?:\.io)?", "Thunderpick"),
             ("chutedasorte", CH.CASA_RE, "Chute da Sorte"))
_ALT_RX = re.compile(r"^\W*ALT:?\s+([^@\n]+?)\s*@\s*([\d.,]+)\s*·\s*([\d.,]+)\s*(?:u|%)\W*$", re.I)


def _alts(texto):
    """-> (lista [(casa, t)] das ALTs, esperar). esperar=True: a tip cita a ALT, mas a linha/o link dela ainda não chegou."""
    ls = (texto or "").splitlines()
    if re.search(r"\b(aporte|sobrecarga)\b", texto or "", re.I) or not re.search(r"(?mi)^\W*ALTS?\b", texto or ""):
        return [], False   # APORTE: a conta do que já temos é da casa principal
    corpo = "\n".join(x for x in ls if not re.match(r"\s*https?://|\W*ALTS?\b|\s*(?:🏠|🏷|💰|🛑|🚦)", x, re.I))
    out, citou, linhas = [], False, 0
    for i, x in enumerate(ls):
        if re.match(r"\W*ALTS?:", x, re.I) and any(re.search(rx, x, re.I) for _, rx, _ in ALT_CASAS):
            citou = True
        m = _ALT_RX.match(x)
        cs = next(((k, n) for k, rx, n in ALT_CASAS if m and re.fullmatch(rx, m.group(1).strip(), re.I)), None)
        if not cs:
            continue
        citou = True
        link = next((y.strip() for y in ls[i + 1:] if y.strip()), "")
        if not re.match(r"https?://", link):
            continue
        linhas += 1
        t = ({"thunderpick": _ler_tp, "chutedasorte": lambda x: CH.ler(x, OP)}.get(cs[0], CP.ler))(f"🏠 {cs[1]}\n{corpo}\n🏷 {m.group(2)}\n💰 {m.group(3)}u\n{link}")
        if t and not t.get("esperar") and t.get("odd") and t.get("u") and cs[0] not in [c for c, _ in out]:
            out.append((cs[0], dict(t, _alt=1)))
    return out, citou and not linhas


def candidatos(texto):
    """-> (lista [(casa, t)], esperar). esperar=True: é tip de casa que sabemos, mas o link ainda não chegou (ABRIR TIP)."""
    out, esperar = [], False
    for casa, ler in LEITORES:
        try:
            t = ler(texto or "")
        except Exception:
            t = None
        if not t:
            continue
        if t.get("esperar"):
            esperar = True
            continue
        cs = casa or t.get("casa")
        if casa is None and t.get("alt"):
            a_odd, a_u = t.get("alt_odd_u") or (None, None)
            t = dict(t, odd=a_odd or t.get("odd"), u=a_u or t.get("u"))   # 30/12 (Victor): a justa é da aposta, vale na ALT também
            out.append((cs, t))        # ALT vai por último
        else:
            out.insert(len([1 for c, x in out if not x.get("alt")]), (cs, t))
    if not out and not esperar:
        out, esperar = _alts(texto)
    # 30/12: CocoBet e MyStake são clones (mesmos números de jogo e de seleção): a tip vai na casa que o grupo mandou e, como
    # segunda opção (_par), na outra. O cliente escolhe no painel (coco_junto): "uma só" (padrão) usa a outra se não tiver a
    # casa da tip; "cada uma na sua" tira a segunda opção (robo_cli.decidir). O leitor devolve "cocobet" para as duas.
    for cs, t in list(out):
        if cs == "cocobet" and not any(c == "mystake" for c, _ in out):
            veio = "mystake" if str(t.get("casa_tip") or "").lower() == "mystake" else "cocobet"
            outra = "cocobet" if veio == "mystake" else "mystake"
            i = out.index((cs, t))
            out[i:i + 1] = [(veio, t), (outra, dict(t, _par=1))]
    return out, (esperar and not out)


# ------------------------------------------------------------------ navegadores dos clientes
_pw = {"p": None, "x": None}
NAV = {}          # (cid, casa) -> {"ctx", "page", "uso", "ocupado"}
TRAVAS = {}
LIMITE = asyncio.Semaphore(int(os.environ.get("CLIENTES_PARALELO", "8")))   # 29/12 (dono): todos os clientes ao mesmo tempo (era 2 = fila)


def base(k):
    """30/12: "betou~2" (conta 2 da Betou) -> "betou"."""
    return str(k or "").split("~")[0]


MULTI_LIVRE = {"trunfobet", "velvetspin", "betaro", "betou", "br365", "99play"}   # 30/12 (dono): casas das superodds — contas a mais SEM proxy próprio (não pegam IP, multicontas liberado pelo dono)


def n_conta(k):
    p = str(k or "").split("~")
    return int(p[1]) if len(p) > 1 and p[1].isdigit() else 1


def nome(k):
    b = NOME.get(base(k), base(k))
    return b if n_conta(k) == 1 else f"{b} · conta {n_conta(k)}"


def perfil(cid, casa):
    return PASTA / f"c{cid}" / "perfis" / casa


PONTES = {}   # proxy -> (servidor local, porta)


async def _px_local(px):
    """30/12 (Bika: "ERR_PROXY_CONNECTION_FAILED" na Bullsw): alguns proxies com senha derrubam a 1ª conexão do Chrome (que
    manda sem senha e espera o pedido de senha) -> o robô passa por uma ponte local (127.0.0.1, sem senha) que já manda a
    senha em toda conexão, igual à janela do painel. Proxy sem senha vai direto."""
    if not px.get("username"):
        return px
    k = (px["server"], px["username"], px.get("password"))
    if k not in PONTES:
        import base64
        from urllib.parse import urlparse
        up = urlparse(px["server"])
        chave = ("Proxy-Authorization: Basic " + base64.b64encode(f"{px['username']}:{px.get('password', '')}".encode()).decode()).encode()

        async def cano(a, b):
            try:
                while d := await a.read(65536):
                    b.write(d)
                    await b.drain()
            except Exception:
                pass
            finally:
                try:
                    b.close()
                except Exception:
                    pass

        async def lidar(r, w):
            try:
                cab = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 30)
                ur, uw = await asyncio.wait_for(asyncio.open_connection(up.hostname, up.port), 20)
                ls = cab.split(b"\r\n")
                uw.write(b"\r\n".join([ls[0], chave] + [x for x in ls[1:] if not x.lower().startswith(b"proxy-authorization")]))
                await uw.drain()
                await asyncio.gather(cano(r, uw), cano(ur, w))
            except Exception:
                try:
                    w.close()
                except Exception:
                    pass

        srv = await asyncio.start_server(lidar, "127.0.0.1", 0)
        PONTES[k] = (srv, srv.sockets[0].getsockname()[1])
    return {"server": f"http://127.0.0.1:{PONTES[k][1]}"}


def proxy_pw(v):
    from urllib.parse import unquote, urlparse
    v = (v or "").strip()
    if not v:
        return None
    pt = v.split(":")
    if "://" not in v and len(pt) == 4 and pt[1].isdigit():
        return {"server": f"http://{pt[0]}:{pt[1]}", "username": pt[2], "password": pt[3]}
    u = urlparse(v if "://" in v else "http://" + v)
    return {"server": f"{u.scheme}://{u.hostname}:{u.port}", "username": unquote(u.username or ""), "password": unquote(u.password or "")}


# 31/12 (vigia): a partir do clique em apostar, qualquer erro (página que caiu, por exemplo) é "CONFIRA NA CASA": nada de "não apostei",
# de ALT nem de nova tentativa. O robo_cli põe um dicionário novo por ida; clicou() anota ANTES do clique.
CLIQUE = contextvars.ContextVar("clique", default=None)


def clicou():
    d = CLIQUE.get()
    if d is not None:
        d["c"] = True


def nao_entrou():
    """a casa recusou com certeza e o robô vai montar outro bilhete (valor menor) -> a marca volta ao começo."""
    d = CLIQUE.get()
    if d is not None:
        d["c"] = False


async def foto(cli, casa, arq):
    """foto da tela da casa logo depois do erro (só para o vigia; nunca atrapalha a aposta). -> caminho ou None."""
    n = NAV.get((cli["id"], casa))
    try:
        if not n or n["page"].is_closed():
            return None
        arq.parent.mkdir(mode=0o700, exist_ok=True)
        await asyncio.wait_for(n["page"].screenshot(path=str(arq), type="jpeg", quality=45, timeout=5000), 8)
        os.chmod(arq, 0o600)
        return str(arq)
    except Exception as e:
        print("vigia foto:", type(e).__name__, flush=True)
        return None


async def reabrir(cli, casa):
    """a página caiu -> fecha o Chrome dessa conta (se ninguém está usando) para a nova tentativa abrir outro."""
    k = (cli["id"], casa)
    async with TRAVAS.setdefault(k, asyncio.Lock()):
        if k in NAV and not NAV[k].get("ocupado"):
            await fechar(k)


def _chrome_vivo(pasta):
    """a janela de conexão do painel está com esse perfil aberto? (trava do Chrome = link 'maquina-pid')"""
    try:
        alvo = os.readlink(pasta / "SingletonLock")
        os.kill(int(alvo.rsplit("-", 1)[1]), 0)
        return True
    except Exception:
        return False


async def _playwright():
    if _pw["x"] is None or _pw["x"].poll() is not None:
        _pw["x"] = subprocess.Popen(["Xvfb", DISPLAY, "-screen", "0", "1920x1080x24", "-nolisten", "tcp"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await asyncio.sleep(1.5)
    if _pw["p"] is None:
        from playwright.async_api import async_playwright
        _pw["p"] = await async_playwright().start()
    return _pw["p"]


async def _guardar_cookies(cid, casa, ctx):
    try:
        cs = await ctx.cookies()
        if cs:
            arq = perfil(cid, casa).parent / f"cookies_{casa}.json"
            tmp = arq.with_suffix(".tmp")
            tmp.write_text(json.dumps(cs), encoding="utf-8")
            os.chmod(tmp, 0o600)
            tmp.replace(arq)
    except Exception:
        pass


async def fechar(k):
    saldo_de(*k)   # 02/01: guarda o que essa página leu; sem isto a marca ficava solta e podia ir para a página de outra conta
    n = NAV.pop(k, None)
    if not n:
        return
    SALDO_PAG.pop(id(n["page"]), None)
    await _guardar_cookies(k[0], k[1], n["ctx"])
    try:
        await n["ctx"].close()
    except Exception:
        pass
    (perfil(*k) / ".robo").unlink(missing_ok=True)


def px_texto(cli, casa):
    """o proxy (como foi colado) dessa conta nessa casa, ou None. 31/12 (Victor: proxy novo do Bika só na 1win e na 99play): o proxy próprio
    da casa vem antes do principal do cliente. Conta a mais: o dela; sem ele, a mesma rede da conta principal (só nas casas que deixam)."""
    meu = (cli.get("contas_px") or {}).get(casa)
    if n_conta(casa) > 1:
        return meu if proxy_pw(meu) or base(casa) not in MULTI_LIVRE else px_texto(cli, base(casa))
    if casa in (cli.get("sem_px") or ()):   # 30/12: o cliente pode desligar o proxy por casa
        return None
    return meu if proxy_pw(meu) else cli.get("proxy")


def px_de(cli, casa):
    """o proxy que essa conta usa nessa casa ({"server", ...}), ou None."""
    return proxy_pw(px_texto(cli, casa))


async def pagina(cli, casa):
    k = (cli["id"], casa)
    n = NAV.get(k)
    for _ in range(100):   # (a faxina está levando a página para o branco: espera terminar, até 20 s)
        if not (n and n.get("estacionando")):
            break
        await asyncio.sleep(0.2)
    if n and not n["page"].is_closed():
        n["uso"] = time.time()
        n["branco"] = False
        return n["page"]
    if n:
        await fechar(k)
    pasta = perfil(*k)
    if not pasta.exists():
        raise RuntimeError(f"a {nome(casa)} não está conectada no painel")
    for _ in range(12):   # a janela de conexão do painel está aberta nessa casa: espera até 1 min
        if not _chrome_vivo(pasta):
            break
        await asyncio.sleep(5)
    else:
        raise RuntimeError("a janela de conexão dessa casa está aberta no painel")
    while len(NAV) >= MAX_CHROME:   # fecha o mais parado
        velho = min((x for x in NAV.items() if not x[1].get("ocupado")), key=lambda x: x[1]["uso"], default=None)
        if not velho:
            break
        await fechar(velho[0])
    for f in ("SingletonLock", "SingletonSocket", "SingletonCookie", ".fechar"):
        (pasta / f).unlink(missing_ok=True)
    extra = {}
    pxv = px_texto(cli, casa)
    if n_conta(casa) > 1 and base(casa) not in MULTI_LIVRE and not proxy_pw(pxv):   # 30/12: conta a mais = proxy próprio dela; sem ele não abre
        raise RuntimeError(f"a {nome(casa)} ainda não tem proxy próprio")
    if px := proxy_pw(pxv):
        extra["proxy"] = await _px_local(px)
    p = await _playwright()
    ctx = await p.chromium.launch_persistent_context(
        str(pasta), headless=False, viewport={"width": 1920, "height": 1080}, locale="pt-BR",
        env={**os.environ, "DISPLAY": DISPLAY}, args=["--no-first-run", "--disable-infobars", "--window-position=0,0"], **extra)
    try:   # cookies de sessão (CocoBet/Bota Ficha) que o Chrome apaga ao fechar
        arq = pasta.parent / f"cookies_{casa}.json"
        if arq.exists():
            salvos = json.loads(arq.read_text(encoding="utf-8"))
            atuais = {(c["name"], c["domain"], c["path"]) for c in await ctx.cookies()}
            faltam = [c for c in salvos if (c["name"], c["domain"], c["path"]) not in atuais]
            if faltam:
                await ctx.add_cookies(faltam)
    except Exception as e:
        print("cookies (restaurar):", repr(e)[:120], flush=True)
    achado = {}
    AP.escutar(ctx, achado)
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    for g in ctx.pages[1:]:
        try:
            await g.close()
        except Exception:
            pass
    (pasta / ".robo").write_text(str(os.getpid()))
    _goto_teimoso(page)
    NAV[k] = {"ctx": ctx, "page": page, "uso": time.time(), "achado": achado}
    return page


_ERR_REDE = re.compile(r"net::ERR_(HTTP_RESPONSE_CODE_FAILURE|FAILED|CONNECTION_\w+|TIMED_OUT|EMPTY_RESPONSE|NETWORK_CHANGED|"
                       r"TUNNEL_CONNECTION_FAILED|PROXY_CONNECTION_FAILED|SSL_PROTOCOL_ERROR)")


def _ivi_direto(url):
    """02/01 (Bika, "não aceita proxy, mas pegou bet"): ivibet.com só redireciona para ivi-betwins.com, e dois dos três proxies dele recusam o
    primeiro endereço (o terceiro leva ~30 s) -> vai direto no segundo, sempre no /pt: o robô lê
    os textos de lá ("BOLETIM DE APOSTAS"); no /br é "BILHETE DE APOSTAS" e o bilhete dá "? seleções" (02/01 10:34, duas tips perdidas)."""
    m = re.match(r"https?://(?:www\.)?ivibet\d*\.com(/.*)?$", str(url or ""))
    return url if not m else "https://ivi-betwins.com" + re.sub(r"^/(?:br(?=/|$)|$)", "/pt", m.group(1) or "/")


async def _ivi_montou(page, url):
    """jogo da Ivibet pelo proxy leva uns 16 s para mostrar os mercados, e o montar() espera 10: espera aqui até 20 s a mais."""
    if not re.match(r"https://ivi-betwins\.com/\w+/(?:prematch|live)/", str(url)):
        return
    for _ in range(40):
        try:
            if await page.evaluate("(t => t.length > 3000 && /mais de|menos de|vencedor|handicap/i.test(t))(document.body ? document.body.innerText : '')"):
                return
        except Exception:   # a página trocou no meio da leitura
            pass
        await asyncio.sleep(0.5)


def _goto_teimoso(page):
    """30/12 (Soler: Betou/Ivibet "erro abrindo a casa: ERR_HTTP_RESPONSE_CODE_FAILURE/ERR_FAILED", tip perdida): a casa ou o
    proxy falham por um instante -> abrir a página tenta mais 2 vezes (3 s entre elas). Só a navegação repete (a página nem
    carregou), nunca um clique de aposta."""
    if getattr(page, "_teimoso", False):
        return
    orig, recarrega = page.goto, page.reload

    def esperas(url):
        """01/01 (Soler/Bika, Ivibet ERR_FAILED 8 vezes num dia): a queda dela dura uns 30 s, e a EV+ não tem nova tentativa depois."""
        return (3, 7, 12, 15) if re.search(r"//[^/]*(?:ivibet|ivi-bet)", str(url or "")) else (3, 3)

    async def reload(**kw):
        """01/01: recarregar também repete (só a página: quem recarrega ainda não clicou em apostar, ou só está conferindo)."""
        url = page.url
        for s in (*esperas(url), None):
            try:
                return await recarrega(**kw)
            except Exception as e:
                if s is None or not _ERR_REDE.search(str(e)):
                    raise
                print(f"recarregar {url[:60]}: {str(e)[:70]} — tento de novo", flush=True)
                await asyncio.sleep(s)

    async def goto(url, **kw):
        if getattr(page, "_ja_aberta", None) == url:   # 31/12: a página já está aberta e boa (ver _1win): não recarrega
            page._ja_aberta = None
            return None
        pedido, url = url, _ivi_direto(url)
        # 31/12 (1win): quem chama também repete -> eram 9 idas (2 min e meio) com o proxy fora. Acabou de falhar 3 vezes: agora uma só
        ss = esperas(url)
        n = 1 if time.time() - getattr(page, "_falhou", 0) < 60 else len(ss) + 1
        for i in range(n):
            try:
                r = await orig(url, **kw)
                page._falhou = 0
                await _ivi_montou(page, url)
                return r
            except Exception as e:
                if i == n - 1 and _ERR_REDE.search(str(e)):
                    page._falhou = time.time()
                if i == n - 1 or not _ERR_REDE.search(str(e)):
                    raise
                print(f"abrir {str(url)[:60]}: {str(e)[:70]} — tento de novo", flush=True)
                await asyncio.sleep(ss[i])
                if i == n - 2:   # última ida: se a casa mudou de endereço, o da tip ainda leva para o novo
                    url = pedido
    page.goto, page.reload = goto, reload
    page._teimoso = True


async def faxina():
    """fecha o Chrome parado há 10 min ou que o painel pediu (o cliente quer abrir a janela de conexão)."""
    while True:
        await asyncio.sleep(5)
        for k, n in list(NAV.items()):
            if n.get("ocupado"):
                continue
            if (time.time() - n["uso"] > PARADO_MIN * 60 and not n.get("quente")) or (perfil(*k) / ".fechar").exists():
                await fechar(k)
                (perfil(*k) / ".fechar").unlink(missing_ok=True)
            elif time.time() - n.get("ck", 0) > 120:
                n["ck"] = time.time()
                await _guardar_cookies(k[0], k[1], n["ctx"])
            elif time.time() - n["uso"] > ESTACIONAR_S and not n.get("branco"):
                # 30/12 (servidor em 100% de CPU): navegador parado volta para a página em branco (igual a um recém-aberto,
                # que todas as casas já tratam); o Chrome e a sessão ficam abertos, só a página pesada da casa sai
                n["estacionando"] = True
                try:
                    await _guardar_cookies(k[0], k[1], n["ctx"])
                    await n["page"].goto("about:blank", timeout=15000)
                    n["branco"] = True
                except Exception as e:
                    print(f"estacionar {k}:", repr(e)[:100], flush=True)
                finally:
                    n["estacionando"] = False


# ------------------------------------------------------------------ aposta
def _r(v):
    return f"R$ {v:.2f}".replace(".", ",")


_SAIU_DA_CONTA = re.compile(r"não está logada.*não apostei", re.I | re.S)


async def _com_login(page, cli, casa, r, de_novo):
    """31/12 (Victor): a casa disse que a conta saiu (sempre ANTES de clicar em apostar) e o cliente salvou o login ->
    entra uma vez e refaz o bilhete uma vez. Sem login salvo, ou se não entrou, devolve o resultado de antes."""
    if r[0] or not _SAIU_DA_CONTA.search(str(r[1] or "")) or not LC.pode(cli["id"], casa):
        return r
    ok, porque = await LC.tentar(page, cli["id"], casa, P.ler_saldo)
    if ok:
        return await de_novo()
    return r if ok is None else (r[0], f"{r[1]} (tentei entrar com o login salvo: {porque})", *r[2:])


async def entrar_agora(cli, casa):
    """o cliente salvou o login no painel -> o robô entra agora (já serve de teste). -> (ok, motivo)."""
    k = (cli["id"], casa)
    async with LIMITE:
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            perfil(*k).mkdir(parents=True, exist_ok=True)
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            try:
                r = await LC.tentar(page, cli["id"], casa, P.ler_saldo)
                if r[0]:
                    await _guardar_cookies(cli["id"], casa, NAV[k]["ctx"])
                return r
            finally:
                if k in NAV:
                    NAV[k]["ocupado"] = False
                    NAV[k]["uso"] = time.time()


async def executar(cli, casa, t, brl, real):
    """-> (ok, texto, odd, valor_txt). ok=True em TESTE = bilhete montado e conferido (e limpo)."""
    k = (cli["id"], casa)
    async with LIMITE:
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            _vigiar(page, k)
            try:
                faz = lambda: _executar(page, base(casa), t, brl, real)
                return await asyncio.wait_for(_com_login(page, cli, casa, await asyncio.wait_for(faz(), 420), faz), 420)
            except asyncio.TimeoutError:
                return False, "travou no bilhete por 7 min e parei" + (" — CONFIRA NA CASA (pode ter entrado)" if real else ""), None, _r(brl)
            finally:
                if k in NAV:
                    NAV[k]["ocupado"] = False
                    NAV[k]["uso"] = time.time()


async def _executar(page, casa, t, brl, real):
    minimo = t.get("justa") or (t["odd"] * 0.98 if t.get("odd") else None)
    if not minimo:
        return False, "não li a odd da tip — não apostei", None, _r(brl)
    t.pop("_piso", None)
    if t.get("_queda") is not None and t.get("odd") and (piso := t["odd"] * (1 - t["_queda"] / 100)) > minimo:   # 01/01: tip que esperou a pausa
        minimo = t["_piso"] = piso
    if t.get("_promo") and casa in PLAT:
        return await _promo(page, casa, t, brl, real, max(minimo, t["odd"] - 0.011))
    if casa in ("cocobet", "botaficha", "mystake"):
        return await _coco(page, casa, t, brl, real, minimo)
    if casa == "1win":
        return await _1win(page, t, brl, real, minimo)
    if casa in ("bullsw", "copawin"):
        return await _bullsw(page, BU if casa == "bullsw" else CW, casa, t, brl, real, minimo)
    if casa == "thunderpick":
        return await _thunderpick(page, t, brl, real, minimo)
    if casa == "jogou":
        return await _jogou(page, t, brl, real, minimo)
    if casa == "chutedasorte":
        return await _chute(page, t, brl, real, minimo)
    if casa in ("99play", "betou", "velvetspin", "betaro", "trunfobet"):   # bilhete do lado da página (a BR365 é a barra de baixo)
        return await _plat_lateral(page, PLAT[casa], casa, t, brl, real, minimo)
    if casa in PLAT:
        return await _plat_apostar(page, PLAT[casa], casa, t, brl, real, minimo)
    return False, f"a {casa} ainda não aposta pelo robô", None, _r(brl)


ODD_ACIMA = 1.4   # até 40% acima da odd da tip


def _odd_ok(odd, minimo, t):
    if odd is None:
        return "não li a odd do bilhete"
    if t.get("odd") and odd > t["odd"] * ODD_ACIMA:   # 30/12 (Thunderpick: tip +1 @1.68, o bilhete era -1 @6.20): odd boa demais = outra linha
        return f"odd no bilhete {odd} muito acima da tip ({t['odd']}): parece outra linha — não apostei"
    if odd + 1e-9 < minimo:
        if t.get("_piso"):
            return f"odd no bilhete {odd} abaixo do que você aceita depois da pausa ({t['_queda']:g}% a menos que a da tip) — não peguei"
        return f"odd no bilhete {odd} abaixo da {'justa' if t.get('justa') else 'odd da tip -2%'} {round(minimo, 3)} — não peguei"
    if not t.get("_promo") and (t.get("n_sel") or len(t.get("sels") or [1])) == 1 and odd < (t.get("_min_cli") or ODD_MIN) - 1e-9:   # (superodd não tem odd mínima)
        return (f"odd {odd} abaixo da sua mínima {t['_min_cli']:.2f}" if t.get("_min_cli") else f"odd {odd} abaixo de 1,60") + " — não peguei"
    return None


async def _porque_sem_odd(page, M, cs):
    """30/12 (Bika: "podia melhorar a justificativa"): o bilhete ficou sem a odd total 2 vezes -> o motivo pelo que a casa mostra."""
    try:
        corpo, slip = str(await page.evaluate("document.body.innerText") or ""), str(await M.texto_slip(page) or "")
    except Exception:
        corpo, slip = "", ""
    print(f"{cs} bilhete sem a odd total: {page.url[:90]} página {corpo[:200]!r} bilhete {slip[-400:]!r}", flush=True)
    if len(corpo.strip()) < 200 or re.search(r"manuten[çc][ãa]o|maintenance|\b50[234]\b|bad gateway|service unavailable|fora do ar|temporarily unavailable", corpo[:1500], re.I):
        return f"o site da {NOME.get(cs, cs)} não carregou (fora do ar?) — não apostei"
    if re.search(r"suspens|suspended|encerrad|fechad|closed|indispon[íi]ve|unavailable|expirad", slip, re.I):
        return "essa aposta está fechada na casa agora — não apostei"
    return "não li a odd total no bilhete"


@_aceita_menos
async def _coco(page, cs, t, brl, real, minimo):
    M = BF if cs == "botaficha" else MS if cs == "mystake" else CB
    sels, nota = t["sels"], ""
    if sels == [("alt", "alt")]:
        sel, info = await BF.achar(page, t["jogo"], t["pick"])
        if not sel:
            return False, f"ALT na Bota Ficha: {info} — não apostei", None, _r(brl)
        sels, nota = [sel], f"ALT da {t.get('casa_tip')} na Bota Ficha · "
    ok, msg, odd = await M.montar(page, sels)
    if not ok and "não li a odd total" in str(msg):   # 30/12 (Bika, MyStake 19:41): ainda não cliquei em nada -> monta de novo 1 vez
        await page.wait_for_timeout(3000)
        ok, msg, odd = await M.montar(page, sels)
        if not ok and "não li a odd total" in str(msg):
            msg = await _porque_sem_odd(page, M, cs)
    if not ok:   # 30/12 (Bika, MyStake): a casa mostrou a verificação de segurança (Cloudflare) ao robô -> diz isso (nunca tenta passar)
        try:
            if re.search(r"verificação de segurança|Verifying you are human|Just a moment", await page.evaluate("document.body.innerText.slice(0,400)"), re.I):
                msg = (f"a {NOME.get(cs, cs)} pediu a verificação de segurança (Cloudflare) e o robô não passa por ela — "
                       f"aposte essa na mão ou escolha pegar as {'MyStake na CocoBet' if cs == 'mystake' else 'CocoBet na MyStake'} (aba Valores)")
        except Exception:
            pass
    if ok and (e := _odd_ok(odd, minimo, dict(t, sels=sels))):
        ok, msg = False, e
    try:
        topo = await page.evaluate("document.body.innerText.slice(0,300)")
    except Exception:
        topo = ""
    em_usd = ok and cs in ("cocobet", "mystake") and bool(re.search(r"\bUSD\b|US\$", msg)) and "R$" not in topo
    valor, txt = brl, _r(brl)
    if ok and em_usd:
        cot = await asyncio.to_thread(CP.dolar)
        if not cot:
            ok, msg = False, "bilhete em dólar e sem cotação do dólar — não apostei"
        else:
            valor = round(brl / cot, 2); txt = f"US$ {valor:.2f} ({_r(brl)})"
    if ok and cs == "botaficha" and (mx := BF.maximo(msg)) and mx + 1e-9 < valor:
        valor = brl = round(mx, 2); txt = f"{_r(brl)} (máximo da casa)"
        t["_valor_feito"] = brl
    saldo = None
    if ok:
        saldo = await _ler_ate(page, M, 10)
        _gs(page, saldo)
        if saldo is None and real:
            ok, msg = False, "não li o saldo (a conta pode ter desconectado: conecte de novo no painel) — não apostei"
        elif t.get("_saldo0") and (saldo is None or saldo <= t["_saldo0"] - valor * 0.5):   # 2ª ida: a 1ª pode ter entrado atrasada
            await M.limpar(page)
            return False, nota + "a casa falou em odd nova e o saldo caiu depois: não apostei de novo. CONFIRA NA CASA (pode ter entrado)", odd, txt
        elif saldo is not None and saldo + 1e-9 < valor:
            ok, msg = False, f"💸 saldo {saldo:.2f}, precisa de {txt}"
    if ok and not await M.por_valor(page, valor):
        ok, msg = False, "não consegui escrever o valor no bilhete — não apostei"
    if ok and cs in ("cocobet", "mystake"):   # o "Ganhos Possíveis" tem que bater com valor x odd, na moeda certa
        try:
            tg = await M.texto_slip(page)
        except Exception:
            tg = ""
        mg = re.search(r"(?:Ganhos Poss[íi]veis|Poss[íi]veis ganhos)\s*\n?\s*([\d.,]+)\s*(BRL|USD|R\$|US\$)?", tg or "", re.I)
        if not mg:
            ok, msg = False, "não consegui ler o 'Ganhos Possíveis' — não apostei"
        else:
            gp = float(mg.group(1).replace(",", ""))
            md = (mg.group(2) or "").upper().replace("R$", "BRL").replace("US$", "USD")
            esp = valor * odd
            if (md and md != ("USD" if em_usd else "BRL")) or abs(gp - esp) > max(0.5, esp * 0.02):
                ok, msg = False, f"o bilhete mostra ganho de {gp:.2f} {md or '?'} e eu esperava {esp:.2f} — não apostei"
    if not ok:
        await M.limpar(page)
        return False, nota + msg.replace("BotaFicha da principal", "a Bota Ficha").replace("da principal ", "").replace("não está logada", "não está logada (conecte de novo no painel)"), odd, txt
    if not real:
        await M.limpar(page)
        return True, nota + f"🧪 TESTE: bilhete montado e conferido, {txt} @ {odd} — não apostei", odd, txt
    if cs in ("cocobet", "mystake"):
        print(f"{cs}: vou clicar, {txt} @ {odd}, jogos no bilhete: {_JOGOS_BIL.findall(tg)}", flush=True)
    clicou()
    ok, msg2 = await (M.apostar(page, minimo) if cs in ("cocobet", "mystake") else M.apostar(page))
    velho = "não consegui aceitar" in msg2   # aviso de odd nova com o bilhete ainda na odd velha
    if ok and cs in ("cocobet", "mystake") and getattr(M, "ULT_ODD", [None])[0]:
        odd = M.ULT_ODD[0]
    if saldo is not None and (not ok or "contei como feita" in msg2):   # sem confirmação: o saldo diz se entrou
        for n in range(4):
            await page.wait_for_timeout(8000)
            try:
                if n >= 2 and cs in ("cocobet", "mystake"):   # 30/12: recarregar não trouxe o saldo -> abre a página inicial das apostas
                    await page.goto(M.BASE.split("/prematch")[0], wait_until="domcontentloaded", timeout=30000)
                else:
                    await page.reload(wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)
            except Exception:
                pass
            s2 = await _ler_ate(page, M, 30, saldo - valor)
            if s2 is not None:
                ok = s2 <= saldo - valor * 0.5
                msg2 = (f"a casa aceitou (saldo {s2:.2f})" if ok else f"a casa NÃO aceitou (saldo {s2:.2f}) — {msg2}")
                break
        else:   # 30/12 (Bika, MyStake: "NÃO apostei" e o saldo caiu R$ 50): cliquei e não li o saldo -> não dá para garantir que
            # não entrou; "CONFIRA NA CASA" também impede a ALT de apostar a mesma tip em outra casa
            try:
                print(f"{cs} saldo não lido depois do clique: {page.url[:90]} {(await page.evaluate('document.body.innerText.slice(0,300)'))!r}", flush=True)
            except Exception as e:
                print(f"{cs} saldo não lido depois do clique:", repr(e)[:150], flush=True)
            if not ok and "não entrou" not in msg2.lower():
                msg2 = (re.sub(r"\s*—?\s*NÃO apostei", "", msg2).replace(" (contei como feita)", "").replace("CONFIRA NA CASA", "").rstrip(" .")
                        + " — cliquei em apostar e não consegui conferir pelo saldo. CONFIRA NA CASA (pode ter entrado)")
    # 30/12 (Bika/Soler, CocoBet 20:00, 6,43: "Odds Changed" com o bilhete parado na odd velha, sem botão para aceitar): o saldo
    # provou que NÃO entrou -> monta de novo (vem a odd de agora, que passa pelo mesmo mínimo) e tenta mais 1 vez só
    if not ok and velho and saldo is not None and "a casa NÃO aceitou" in msg2 and not t.get("_saldo0"):
        print(f"{cs}: odd velha no bilhete ({odd}), não entrou -> monto de novo com a odd de agora", flush=True)
        return await _coco.__wrapped__(page, cs, dict(t, _saldo0=saldo), brl, real, minimo)
    if not ok:
        await M.limpar(page)
    return ok, nota + (f"✅ {txt} @ {odd} · " if ok else "❌ ") + msg2, odd, txt


_1W_RECUSA = re.compile(r"(saldo insuficiente|fundos insuficientes|cota[cç][aã]o (?:mudou|alterada)|odds? (?:mudou|mudaram)|\blimite[^\n]{0,60}|\berro\b[^\n]{0,60})", re.I)


async def _1win_clicar(page):
    """02/01 (Soler, 2 apostas): o W.apostar do dono lia "int-erro-mpido" de um jogo da página como "erro" e dizia que a casa recusou; elas
    tinham entrado. Aqui "erro" é a palavra inteira e a recusa só vale se não estava na página antes do clique. Clica uma vez só."""
    try:
        antes = {m.lower() for m in _1W_RECUSA.findall(await page.evaluate("document.body.innerText"))}
    except Exception:
        antes = set()
    await page.locator("[data-scope=Betslip] button", has_text=re.compile(r"Fazer uma aposta", re.I)).first.click()
    for _ in range(15):
        await page.wait_for_timeout(1000)
        try:
            t = await page.evaluate("document.body.innerText")
        except Exception:
            continue
        if re.search(r"aposta (foi )?(aceita|feita|realizada|registrada)|sua aposta|bet (accepted|placed)", t, re.I):
            return True, "a 1win confirmou"
        if m := next((x for x in _1W_RECUSA.findall(t) if x.lower() not in antes), None):
            return False, f"a 1win recusou: {m[:90]}"
    return False, "cliquei em Fazer uma aposta mas não veio a confirmação (contei como feita? CONFIRA NA CASA)"


@_aceita_menos
async def _1win(page, t, brl, real, minimo):
    # 30/12 (Soler e Bika: "não li o saldo da carteira"): a carteira do dono é em USDC, a dos clientes pode ser em REAIS
    # (BRL 650,89) -> carteira em reais = aposta em reais (sem cotação); em dólar = valor / cotação do dia, como antes
    cot = await asyncio.to_thread(CP.dolar)
    abre = lambda: W.abrir(page, t["link"], pick=t["pick"], jogo=t["jogo"], odd_tip=t.get("odd"), n_sel=t.get("n_sel") or 1)
    try:
        ok, msg, odd, info = await abre()
    except Exception as e:
        # 31/12 (Bika, Spartans: a página abriu devagar e o clique NA ODD travou 10 s; recarregar perdeu a tip): nada foi apostado ainda ->
        # tenta de novo na mesma página, sem recarregar. O abrir limpa o cupom antes de clicar, então não junta duas seleções
        if not re.search(r"Locator\.click: Timeout", str(e)) or not W.link_jogo(t["link"]):
            raise
        print("1win: o clique na odd travou, tento de novo na mesma página:", re.sub(r"\s+", " ", str(e))[:600], flush=True)
        page._ja_aberta = W.link_jogo(t["link"])
        try:
            ok, msg, odd, info = await abre()
        finally:
            page._ja_aberta = None
    for _ in range(8):   # 01/01 (Bika 11:50: leu R$ 0,00 com R$ 1.723 na conta e pausou a casa): o cupom abre antes de o saldo carregar
        cart = str((info or {}).get("carteira") or "").replace("\xa0", " ")
        if not ok or W.num_br(cart):
            break
        await page.wait_for_timeout(2000)
        try:
            i2 = await W.ler(page)
            info = dict(info or {}, carteira=(i2 or {}).get("carteira") or "")
        except Exception:
            pass
    em_brl = bool(re.match(r"(BRL|R\$)\s", cart))
    if em_brl:
        val, moeda, txt = round(brl, 2), "R$", _r(brl)
    else:
        if not cot:
            if ok:
                await W.limpar(page)
            return False, "sem a cotação do dólar (a carteira da 1win é em dólar) — não apostei", None, _r(brl)
        val, moeda = round(brl / cot, 2), "US$"
        txt = f"US$ {val:.2f} ({_r(brl)})"
    if ok and (e := _odd_ok(odd, minimo, t)):
        ok, msg = False, e
    saldo = None
    if ok:
        saldo = W.num_br(cart) if em_brl else W.saldo_usd(info)
        _gs(page, saldo, moeda)
        if saldo is None:
            ok, msg = False, f"não li o saldo da carteira ({cart[:20] or 'vazio'}) — a conta pode ter desconectado — não apostei"
        elif saldo + 1e-9 < val:
            ok, msg = False, f"💸 saldo {moeda} {saldo:.2f}, precisa de {txt}"
    if ok and not await W.por_valor(page, val):
        ok, msg = False, "não consegui escrever o valor no cupom — não apostei"
    if ok:
        gp = W.ganho(await W.ler(page))
        if gp is None or abs(gp - val * odd) > max(0.05, val * odd * 0.02):
            ok, msg = False, f"o cupom mostra ganho de {gp} e eu esperava {val * odd:.2f} — não apostei"
    if not ok:
        await W.limpar(page)
        return False, msg, odd, txt
    if not real:
        await W.limpar(page)
        return True, f"🧪 TESTE: cupom montado e conferido, {txt} @ {odd} — não apostei", odd, txt
    clicou()
    ok, msg2 = await _1win_clicar(page)
    if not ok or "contei como feita" in msg2:
        for _ in range(4):
            await page.wait_for_timeout(4000)
            try:
                await page.goto(W.BASE + "/betting", wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(5000)
                i2 = await W.ler(page)
                c2 = str((i2 or {}).get("carteira") or "").replace("\xa0", " ")
                s2 = (W.num_br(c2) if re.match(r"(BRL|R\$)\s", c2) else None) if em_brl else W.saldo_usd(i2)
            except Exception:
                s2 = None
            if s2 == 0 and saldo - val > 1:   # 01/01: zero de saldo ainda carregando não prova que entrou
                s2 = None
            if s2 is not None:
                ok = s2 <= saldo - val * 0.5
                _gs(page, s2, moeda)
                msg2 = f"a 1win aceitou (saldo {moeda} {s2:.2f})" if ok else f"a 1win NÃO aceitou (saldo {moeda} {s2:.2f}) — {msg2}"
                break
    if not ok:
        await W.limpar(page)
        if re.search(r"recusou: (?:cota|odd|erro)", msg2):   # 01/01: essas palavras podem ser de outro canto da página: confere na conta antes de repetir
            msg2 += " · a casa não confirmou a aposta"
    return ok, (f"✅ {txt} @ {odd} · " if ok else "❌ ") + msg2, odd, txt


@_aceita_menos
async def _bullsw(page, B, casa, t, brl, real, minimo):
    txt = _r(brl)
    # 31/12: link de handicap sem a linha = 0 (ver cartao). Só vale se a tip também diz (0)
    if re.search(r"\|Handicap[^|]*\|(?:home|away)_0$", B.cartao(t["link"]) or "") and not re.search(r"\(\s*[+-]?0(?:[.,]0+)?\s*\)", t.get("pick") or ""):
        return False, "o link não diz a linha do handicap e a tip não diz (0) — não apostei", None, txt
    ok, msg, odd, info, _ = await B.abrir(page, t["link"])
    if ok and (e := _odd_ok(odd, minimo, t)):
        ok, msg = False, e
    saldo = None
    if ok:
        saldo = B.saldo(info)
        _gs(page, saldo)
        if saldo is None:
            ok, msg = False, "não li o saldo (a conta pode ter desconectado) — não apostei"
        elif saldo + 1e-9 < brl:
            ok, msg = False, f"💸 saldo {_r(saldo)}, precisa de {txt}"
    if ok and not await B.por_valor(page, brl):
        ok, msg = False, "não consegui escrever o valor no bilhete — não apostei"
    if ok:
        r = B.retorno(await B.ler(page))
        if r is None or abs(r - brl * odd) > max(0.1, brl * odd * 0.02):
            ok, msg = False, f"o bilhete mostra retorno de {r} e eu esperava {brl * odd:.2f} — não apostei"
    if not ok:
        await B.limpar(page)
        return False, msg, odd, txt
    if not real:
        await B.limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, {txt} @ {odd} — não apostei", odd, txt
    clicou()
    ok, msg2 = await B.apostar(page)
    if not ok or "contei como feita" in msg2:
        for _ in range(4):
            await page.wait_for_timeout(4000)
            try:
                await page.goto(B.URL, wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(5000)
                s2 = B.saldo(await B.ler(page))
            except Exception:
                s2 = None
            if s2 == 0 and saldo - brl > 1:   # 01/01: zero de saldo ainda carregando não prova que entrou
                s2 = None
            if s2 is not None:
                ok = s2 <= saldo - brl * 0.5
                _gs(page, s2)   # 01/01: o painel ficava com o saldo de antes da aposta
                msg2 = f"a casa aceitou (saldo {_r(s2)})" if ok else f"a casa NÃO aceitou (saldo {_r(s2)}) — {msg2}"
                break
    if not ok:
        await B.limpar(page)
    return ok, (f"✅ {txt} @ {odd} · " if ok else "❌ ") + msg2, odd, txt


_ler_saldo_casa = P.ler_saldo
SALDO_ANTES = {}   # id(página) -> último saldo lido antes de apostar (casas da plataforma da BR365)


async def _ler_e_anotar(page):
    r = await _ler_saldo_casa(page)
    SALDO_ANTES[id(page)] = r[0]
    return r
P.ler_saldo = _ler_e_anotar


# 31/12 (vigia): superodd (P.executar) clica lá dentro -> a marca entra pelo próprio botão de apostar
_clicar_casa, _esperar_casa = P.clicar, P._esperar_resultado


async def _clicar_marcando(page, loc, *a, **k):
    if P.SEL["botao_apostar"] in repr(loc).replace('\\"', '"') or "Fazer Aposta" in repr(loc):
        clicou()
    return await _clicar_casa(page, loc, *a, **k)


async def _esperar_marcando(*a, **k):
    clicou()
    return await _esperar_casa(*a, **k)
P.clicar, P._esperar_resultado = _clicar_marcando, _esperar_marcando


async def _saldo_agora(page, casa):
    """abre a casa de novo e lê o saldo. -> (valor ou None, logada)."""
    if casa in PLAT:
        await page.goto(PLAT[casa].BASE + "/sports", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(2500)
        return await _ler_saldo_casa(page)
    if casa in ("cocobet", "mystake", "botaficha"):
        M = BF if casa == "botaficha" else MS if casa == "mystake" else CB
        await page.goto(M.BASE.split("/prematch")[0].split("/jogo/")[0], wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(5000)
        v = await _ler_ate(page, M, 30)
    elif casa == "jogou":
        await page.goto(JG + "/esportes", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(3000)
        v = await _jg_saldo(page)
    elif casa == "1win":
        await page.goto(W.BASE + "/betting", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(5000)
        i = await W.ler(page)
        c = str((i or {}).get("carteira") or "").replace("\xa0", " ")
        v = W.num_br(c) if re.match(r"(BRL|R\$)\s", c) else W.saldo_usd(i)
    else:
        B = BU if casa == "bullsw" else CW
        await page.goto(B.URL, wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(5000)
        v = B.saldo(await B.ler(page))
    return v, v is not None


async def conferir_erro(cli, casa, valor, desde, sd=None):
    """31/12 (Victor: "sempre que recarregar ele tem que tentar de novo"): a página caiu DEPOIS do clique em apostar -> abre a casa de novo e
    compara com o saldo lido antes do clique. True = entrou (caiu exatamente o valor); False = com certeza não entrou (3 leituras iguais);
    None = não dá para saber (continua "CONFIRA NA CASA", sem repetir)."""
    b, k, sd = base(casa), (cli["id"], casa), sd or saldo_de(cli["id"], casa)
    if not (b in PLAT or b in ("cocobet", "mystake", "botaficha", "1win", "bullsw", "copawin", "jogou")) or not sd or sd[2] < desde:
        return None
    folga = 0.011
    if str(sd[1]) not in ("R$", "BRL"):   # 31/12: carteira em dólar (1win): o saldo cai em dólar
        try:
            valor = float(valor) / await asyncio.to_thread(_brl_por, "USD" if "US" in str(sd[1]) else str(sd[1]))
            folga = max(0.05, valor * 0.02)
        except Exception:
            return None
    uso = (NAV.get(k) or {}).get("uso")

    async def olha():
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            if (NAV.get(k) or {}).get("uso") != uso:   # outra tip usou essa conta antes de eu pegar a vez: o saldo não prova mais nada
                return None
            await fechar(k)
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            try:
                return await _entrou_pelo_saldo(page, b, float(sd[0]), float(valor), folga=folga)
            finally:
                if k in NAV:
                    NAV[k].update(ocupado=False, uso=time.time())
    try:
        r = await asyncio.wait_for(olha(), 300)
    except Exception as e:
        r = None
        print(f"conferir depois do erro {k}:", repr(e)[:200], flush=True)
    print(f"cliente {cli['id']} {nome(casa)}: a página caiu depois do clique; pelo saldo ({sd[0]}) entrou = {r}", flush=True)
    return r


_limpar_barra_casa = P._limpar_barra


async def _limpar_barra_vendo(page):
    """31/12: bilhete com mais de uma seleção -> anota quais eram antes de limpar (para saber de onde veio a que sobra)."""
    try:
        if (q := await P._qtd_barra(page)) > 1:
            tx = re.sub(r"\s+", " ", await P._txt(page, "[data-evox-betslip-engine]") or "")
            print(f"bilhete com {q} seleções em {page.url[:80]}: {tx[:400]!r}", flush=True)
    except Exception:
        pass
    return await _limpar_barra_casa(page)
P._limpar_barra = _limpar_barra_vendo


async def _entrou_pelo_saldo(page, casa, antes, brl, esperas=(12, 15, 25), folga=0.011):
    """31/12 (Bika, BR365 conta 9: "Aposta feita" não veio, a aposta não entrou e o robô deixou R$ 50 de fora): sem a confirmação, abre a
    casa de novo e lê o saldo 3 vezes em ~1 min (a conta está reservada: o robô não aposta mais nada nela enquanto isso).
    True = caiu exatamente o valor da aposta; False = as 3 leituras iguais ao saldo de antes; None = qualquer outra coisa (não dá para saber)."""
    if antes is None:
        return None
    iguais = 0
    for s in esperas:
        await asyncio.sleep(s)
        try:
            v, logada = await _saldo_agora(page, casa)
        except Exception:
            continue
        if v is None or not logada:
            continue
        if abs(antes - v - brl) < folga:
            _gs(page, antes)
            return True
        if abs(antes - v) >= 0.011:
            return None
        iguais += 1
    return False if iguais == len(esperas) else None


async def _sem_recibo(page, casa, r, antes, brl):
    """aposta clicada sem 'Aposta feita' -> (ok, texto) depois de olhar o saldo."""
    e = await _entrou_pelo_saldo(page, casa, antes, brl)
    viu = re.sub(r"\s+", " ", str(r.msg or "").split("O que apareceu:")[-1]).strip()
    print(f"{casa}: sem recibo (R$ {brl:.2f}), pelo saldo entrou = {e}; a casa mostrou: {viu[:400]!r}", flush=True)
    if e:
        return True, f"a casa aceitou (conferi pelo saldo: caiu {_r(brl)})"
    if e is False:
        return False, f"a aposta não entrou: a casa não respondeu e o saldo continuou igual ({_r(antes)})" + (f". Ela mostrou: {m.group(0)[:80]}" if (m := re.search(r"[^.|]{0,40}m[íi]nim[^.|]{0,60}", viu, re.I)) else "")
    return False, r.msg


@_aceita_menos
async def _plat_apostar(page, M, casa, t, brl, real, minimo):
    txt = _r(brl)
    ok, msg, odd = await M.abrir(page, t["jogo"], t["pick"])
    if not ok and re.match(r"o bilhete ficou com \d+ sele", msg):   # 31/12 (Bika, Spurs 12:59: 2 seleções): nada foi clicado ainda -> já limpou, monta de novo uma vez
        print(f"{casa}: {msg}; monto de novo só com a da tip", flush=True)
        await page.goto("about:blank")   # página nova: some o que o site ainda ia devolver ao bilhete
        ok, msg, odd = await M.abrir(page, t["jogo"], t["pick"])
        if not ok and re.match(r"o bilhete ficou com \d+ sele", msg):
            msg = msg.replace(" — limpei", " (montei 2 vezes) — não apostei")
    info = msg
    if ok and (e := _odd_ok(odd, minimo, t)):
        ok, msg = False, e
    if ok:
        saldo, logada = await P.ler_saldo(page)
        _gs(page, saldo)
        if not logada and real:
            ok, msg = False, f"a {NOME[casa]} não está logada (conecte de novo no painel) — não apostei"
        elif saldo is None and real:
            ok, msg = False, "não li o saldo — não apostei"
        elif saldo is not None and saldo + 1e-9 < brl:
            ok, msg = False, f"💸 saldo {_r(saldo)}, precisa de {txt}"
    if ok and not await M.por_valor(page, brl):
        ok, msg = False, "não consegui escrever o valor no bilhete — não apostei"
    if not ok:
        await M.limpar(page)
        return False, msg.replace("BR365", NOME[casa]), odd, txt
    if not real:
        await M.limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, {txt} @ {odd} — não apostei", odd, txt
    clicou()
    r = await M.apostar(page, brl, odd)
    ok, msg2 = r.ok, (r.msg + (f" · ID {r.aposta_id}" if getattr(r, "aposta_id", None) else ""))
    if not ok and getattr(r, "tentou_apostar", False):
        ok, msg2 = await _sem_recibo(page, casa, r, saldo, brl)
    if not ok:
        await M.limpar(page)
    return ok, (f"✅ {txt} @ {odd} · " if ok else "❌ ") + msg2, odd, txt


# 30/12: SUPERODD pelo número (tip do Peixe) ou pelo jogo (superodd da Cúpula que não apareceu nos cards da página). A API de
# promoções da casa já traz a seleção pronta ("action"), a mesma que o botão do site põe no bilhete.
# casa -> (caminho da API, integração) — os mesmos do bot da Cúpula (autotracker.GOLDEN_SCAN); 99play: a padrão do site
PROMO_API = {"betou": ("/sports-native-api", "apuesterapido5"), "br365": ("/sports-native-api", "24games2"), "trunfobet": ("/sports-native-api", "24games2"),
             "velvetspin": ("/sports-native-api-apuesterapido4", "apuesterapido4"), "betaro": ("/sports-native-api-apuesterapido4", "apuesterapido4"),
             "99play": ("/sports-native-api", None)}


def _perna(d):
    """seleção + mercado da superodd, para comparar entre casas ("1,5" = "1.5")."""
    lg = d["legs"][0]
    return re.sub(r"\s+", " ", _sem(f"{lg.get('label') or ''} | {lg.get('market') or ''}").replace(",", ".")).strip()


def _lista_so(casa, ev):
    """superodds do jogo na lista pública da casa (sem login); None = a casa não respondeu."""
    try:
        import requests
        cam, integ = PROMO_API[casa]
        r = requests.get(f"{PLAT[casa].BASE}{cam}/api/v2/promotions", params={k: v for k, v in (("integration", integ), ("eventId", ev)) if v},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        d = r.json()["data"] if r.status_code == 200 else None
        return [x for x in d if len(x.get("legs") or []) == 1] if isinstance(d, list) else None
    except Exception:
        return None


def _perna_original(casa, pr):
    """31/12: a superodd na lista pública da casa da tip -> seleção + mercado, ou None."""
    return next((_perna(d) for d in _lista_so(casa, pr["ev"]) or [] if str(d.get("id")) == str(pr.get("id"))), None)


TEM_SO = {}   # (casa clone, jogo, número ou seleção) -> (quando, True/False)


def _chave_so(t):
    pr, so = t.get("_promo") or {}, t.get("_so") or {}
    ev = pr.get("ev") or next(iter(re.findall(r"/event/(\d+)", so.get("link") or "")), None)
    return ev, str(pr.get("id") or f"{so.get('lado')}|{so.get('mercado')}")


def tem_so(clone, t):
    """True/False = a casa clone tem/não tem essa superodd (visto há menos de 2 min por ver_clones); None = não sei."""
    r = TEM_SO.get((base(clone), *_chave_so(t)))
    return r[1] if r and time.time() - r[0] < 120 else None


async def ver_clones(casa, casas, t):
    """31/12 (Bika: superodd que só a 99play tinha virou 24 tentativas na Trunfo e na BR365): antes de mandar o que falta para as clones,
    olha a lista pública delas. Só diz "não tem" quando viu a superodd na casa da tip e ela não está na clone."""
    ev, num = _chave_so(t)
    if not ev or not casas or base(casa) not in PROMO_API:
        return
    ls = await asyncio.gather(*(asyncio.to_thread(_lista_so, c, ev) for c in [base(casa)] + list(casas)))
    odd, so = float(t.get("odd") or 0), t.get("_so") or {}
    if t.get("_promo"):
        orig = [d for d in ls[0] or [] if str(d.get("id")) == num]
    else:
        x = type("SO", (), {"lado": so.get("lado") or "", "mercado": so.get("mercado") or ""})()
        orig = [d for d in ls[0] or [] if abs(float(d.get("price") or 0) - odd) < 0.011 and P._mesma_aposta(d["legs"][0].get("label") or "", d["legs"][0].get("market") or "", x)]
    if len(orig) != 1:
        return
    for c, l in zip(casas, ls[1:]):
        if l is not None:
            TEM_SO[(c, ev, num)] = (time.time(), any(str(d.get("id")) == str(orig[0].get("id")) or _perna(d) == _perna(orig[0]) for d in l))
    print(f"superodd da {NOME[base(casa)]} nas clones: " + ", ".join(f"{NOME[c]} {({True: 'tem', False: 'não tem', None: '?'})[tem_so(c, t)]}" for c in casas), flush=True)


async def _promo(page, casa, t, brl, real, minimo):
    from urllib.parse import urlencode
    pr, base_url = t["_promo"], PLAT[casa].BASE
    M = _plat(casa, base_url, urlsplit(base_url).netloc)   # módulo só desta aposta: achar/pôr no bilhete trocados pelos da superodd

    async def achar(page, jogo, pick):
        await page.goto("about:blank")
        await page.goto(base_url + "/sports" + (f"#/event/{pr['ev']}" if pr.get("ev") else ""), wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(2500)
        cam, integ = PROMO_API[casa]
        q = urlencode({k: v for k, v in (("integration", integ), ("eventId", pr.get("ev"))) if v})
        r = await page.evaluate(M.JS_GET, f"{cam}/api/v2/promotions" + (f"?{q}" if q else ""))
        itens = (r or {}).get("data")
        if not isinstance(itens, list):
            return None, None, None, "a casa não abriu a lista de superodds — não apostei"
        if pr.get("id"):
            ds = [d for d in itens if str(d.get("id")) == pr["id"]]
            if not ds and pr.get("ev") and base(t.get("_casa_so") or casa) != casa:   # 31/12: na casa clone o número da superodd pode ser outro:
                orig = await asyncio.to_thread(_perna_original, base(t["_casa_so"]), pr)   # mesmo jogo, mesma odd e a mesma seleção (só se for uma)
                so = type("SO", (), {"lado": t.get("pick") or "", "mercado": ""})()
                ds = [d for d in itens if len(d.get("legs") or []) == 1 and abs(float(d.get("price") or 0) - t["odd"]) < 0.011
                      and (_perna(d) == orig if orig else P._mesma_aposta(d["legs"][0].get("label") or "", d["legs"][0].get("market") or "", so))]
        else:
            ds = [d for d in itens if len(d.get("legs") or []) == 1 and abs(float(d.get("price") or 0) - t["odd"]) < 0.011
                  and P._mesma_aposta(d["legs"][0].get("label") or "", d["legs"][0].get("market") or "", pr["so"])]
        if len(ds) != 1:
            return None, None, None, "essa superodd não está mais na casa — não apostei" if not ds else "achei mais de uma superodd parecida — não arrisquei"
        d = ds[0]
        pernas, sel = d.get("legs") or [], (d.get("action") or {}).get("selections") or []
        if len(pernas) != 1 or len(sel) != 1:
            return None, None, None, "superodd com mais de uma seleção — ainda não"
        if float(d.get("price") or 0) + 1e-9 < minimo:
            return None, None, None, f"a superodd está @{d.get('price')} e a tip era @{t['odd']} — não peguei"
        return d, {"name": pernas[0].get("market") or ""}, {"label": pernas[0].get("label") or ""}, f"{pernas[0].get('label')} · {pernas[0].get('market')}"

    async def por_no_bilhete(page, d, mk, o):
        for _ in range(20):
            if await page.evaluate("!!(window.altenarWSDK && window.altenarWSDK.toggleSelections)"):
                break
            await page.wait_for_timeout(1000)
        await page.wait_for_timeout(1500)
        await P.fechar_popups(page)
        if not await P._limpar_barra(page):
            return False, "o bilhete tinha seleções antigas e não consegui limpar"
        r = await page.evaluate("(a) => { const w = window.altenarWSDK; if (!w || !w.toggleSelections) return 'sem altenarWSDK';"
                                " w.toggleSelections(a); return 'ok'; }", d["action"])
        return (True, "pus no bilhete") if r == "ok" else (False, f"não consegui pôr no bilhete ({r})")
    M.achar, M.por_no_bilhete = achar, por_no_bilhete
    f = _plat_apostar if casa == "br365" else _plat_lateral   # (a BR365 é a barra de baixo)
    return await f(page, M, casa, t, brl, real, minimo)


@_aceita_menos
async def _plat_lateral(page, M, casa, t, brl, real, minimo):
    """99play/Betou: acha a seleção como na BR365 (API da plataforma) e usa o bilhete lateral (o mesmo das superodds)."""
    txt = _r(brl)
    ev, mk, o, info = await M.achar(page, t["jogo"], t["pick"])
    if not ev:
        return False, info.replace("BR365", NOME[casa]), None, txt
    await P._limpar_bilhete(page)
    ok, msg = await M.por_no_bilhete(page, ev, mk, o)
    if not ok:
        return False, msg, None, txt
    await page.wait_for_timeout(1500)
    await P._abrir_bilhete(page)
    for _ in range(20):
        if await P._qtd_selecoes(page) >= 1:
            break
        await page.wait_for_timeout(500)
    q = await P._qtd_selecoes(page)
    if q != 1:   # 31/12 (Bika, Betou, Igor Jesus 12:31: 0 seleções; BR365, Spurs: 2): nada foi clicado ainda -> põe a seleção de novo, uma vez
        print(f"{casa}: o bilhete ficou com {q} seleções ({info}), monto de novo só com a da tip", flush=True)
        await P._limpar_bilhete(page)
        ok, msg = await M.por_no_bilhete(page, ev, mk, o)
        if not ok:
            return False, msg, None, txt
        await page.wait_for_timeout(1500)
        await P._abrir_bilhete(page)
        for _ in range(30):
            if await P._qtd_selecoes(page) >= 1:
                break
            await page.wait_for_timeout(500)
        q = await P._qtd_selecoes(page)
    if q != 1:
        await P._limpar_bilhete(page)
        return False, ("a casa não deixou pôr essa aposta no bilhete (tentei 2 vezes) — não apostei" if q == 0
                       else f"o bilhete ficou com {q} seleções (montei 2 vezes) — não apostei"), None, txt
    menos = ""
    odd = P._odd_txt(await page.locator(P.SEL["slip_odd"]).first.inner_text())
    area = M.chave(await P._txt(page, P.SLIP))
    msg = None
    if not (M.chave(o["label"]).split("-")[-1][:25] in area or M.chave(o["label"])[:25] in area):
        msg = f"o bilhete não mostra '{o['label']}' — limpei"
    elif (e := _odd_ok(odd, minimo, t)):
        msg = e
    saldo = None
    if not msg:
        saldo, logada = await P.ler_saldo(page)
        _gs(page, saldo)
        if not logada and real:
            msg = f"a {NOME[casa]} não está logada (conecte de novo no painel) — não apostei"
        elif saldo is None and real:
            msg = "não li o saldo — não apostei"
        elif saldo is not None and saldo + 1e-9 < brl:
            msg = f"💸 saldo {_r(saldo)}, precisa de {txt}"
    if not msg:
        campo = page.locator(P.SEL["slip_stake"]).first
        await P.clicar(page, campo)
        await campo.fill("")
        await campo.type(P._fmt_valor(brl), delay=40)
        await page.wait_for_timeout(600)
        total = P._odd_txt(await P._txt(page, P.SEL["slip_total"]))
        if total and 1 <= total < brl - 0.009:   # 31/12 (Victor: "se passa só Y, aposta e avisa"): escreve de novo e vai com o máximo da casa
            antes, total = total, await _digita_de_novo(page, campo, brl)
            if total == antes:
                print(f"{casa}: a casa só aceita {_r(total)} de {_r(brl)} (o bilhete trocou o valor)", flush=True)
                menos = f" (a casa só aceitou {_r(total)} de {_r(brl)}: faltaram {_r(brl - total)})"
                brl = t["_valor_feito"] = total
                txt = _r(brl)
        if total is None or abs(total - brl) > 0.01:
            msg = f"o bilhete mostra valor {total} e eu pus {brl:.2f} — não apostei"
    if msg:
        await P._limpar_bilhete(page)
        return False, msg, odd, txt
    if not real:
        await P._limpar_bilhete(page)
        return True, f"🧪 TESTE: bilhete montado e conferido ({info}), {txt} @ {odd} — não apostei", odd, txt
    so = type("SO", (), {"casa": casa, "odd": odd})()
    clicou()
    await P.clicar(page, page.locator(P.SEL["botao_apostar"]).first)
    r = await P._esperar_resultado(page, so, brl, odd, P.SLIP, P._limpar_bilhete)
    ok, msg = r.ok, r.msg
    if not ok and getattr(r, "tentou_apostar", False):
        ok, msg = await _sem_recibo(page, casa, r, saldo, brl)
    if not ok:
        await P._limpar_bilhete(page)
    return ok, (f"✅ {txt} @ {odd} · " if ok else "❌ ") + msg + (f" · ID {r.aposta_id}" if getattr(r, "aposta_id", None) else "") + (menos if ok else ""), odd, txt


# ------------------------------------------------------------------ 29/12 (dono): EV+ automático do Elite
# ------------------------------------------------------------------ 30/12 (dono): superodds da Cúpula para os clientes
# O robô do dono grava cada superodd do grupo em /opt/robo/superodds_feed.json; aqui ela vai na conta do cliente com o
# MESMO executor do robô do dono (casas/plataforma.py: abre o link, acha o card da super odd e confere tudo).
SO_URL = {"99play": "https://99play.io/sports", "velvetspin": "https://velvetspin.fun/sports", "betou": "https://bettou.com/sports",
          "betaro": "https://betarobet.com/sports", "br365": "https://br365.xyz/sports", "trunfobet": "https://trunfopt.com/sports"}
SO_CASA = [(r"99\s*play", "99play"), (r"velvet", "velvetspin"), (r"bett?ou", "betou"), (r"betaro", "betaro"),
           (r"br\s*365", "br365"), (r"trunfo", "trunfobet")]


def so_casa(nome):
    return next((k for rx, k in SO_CASA if re.search(rx, nome or "", re.I)), None)


async def executar_so(cli, casa, d, brl, real):
    """-> (ok, texto, odd, valor_txt), como executar()."""
    from parser_msg import SuperOdd
    so = SuperOdd(casa=d.get("casa") or "", jogo=d.get("jogo") or "", liga=d.get("liga") or "", mercado=d.get("mercado") or "",
                  lado=d.get("lado") or "", odd=float(d.get("odd") or 0), odd_normal=d.get("odd_normal"), vale_pct=d.get("vale_pct"),
                  limite=d.get("limite"), justa=d.get("justa"), link=d.get("link"), tipo=d.get("tipo") or "", msg_id=d.get("msg_id"))
    k = (cli["id"], casa)
    async with LIMITE:
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            _vigiar(page, k)
            try:
                r = await asyncio.wait_for(P.executar(page, so, SO_URL[base(casa)], "real" if real else "teste", brl), 300)
                ev = re.search(r"/event/(\d+)", so.link or "")
                if real and not r.ok and not r.tentou_apostar and (mv := re.match(r"valor no bilhete \(([\d.]+)\) diferente do pedido", r.msg)) and _cortou(float(mv.group(1)), brl):
                    print(f"{casa}: a casa só aceita {mv.group(1)} de {brl} (superodd)", flush=True)   # 31/12: vai com o máximo dela
                    r = await asyncio.wait_for(P.executar(page, so, SO_URL[base(casa)], "real", float(mv.group(1))), 300)
                if not r.ok and not r.tentou_apostar and ev and base(casa) in PLAT and re.match(r"super odd não encontrada|não achei a seção", r.msg):
                    # 30/12 (Soler, Betou: 5 "super odd não encontrada" com ela no ar): os cards da página não mostram todas -> API da casa
                    t = {"jogo": so.jogo, "pick": d.get("lado") or "", "odd": so.odd, "justa": so.justa, "_promo": {"ev": ev.group(1), "so": so}}
                    rp = await asyncio.wait_for(_executar(page, base(casa), t, brl, real), 300)
                    d["_valor_feito"] = t.get("_valor_feito")
                    return rp
                if real and not r.ok and r.tentou_apostar and base(casa) in PLAT:
                    r.ok, r.msg = await asyncio.wait_for(_sem_recibo(page, base(casa), r, SALDO_ANTES.get(id(page)), brl), 120)
                    if "saldo continuou igual" in r.msg:
                        return False, "❌ " + r.msg, so.odd, _r(brl)
                msg = r.msg if r.ok or not r.tentou_apostar else r.msg + " — CONFIRA NA CASA (pode ter entrado)"
                if r.ok and not real:
                    msg = "🧪 TESTE: " + msg
                if r.ok and real and 0 < (r.valor or 0) < brl - 0.009:   # 31/12: a casa só aceitou uma parte -> Track, aviso e próxima conta com o valor certo
                    d["_valor_feito"] = r.valor
                    msg += f" (a casa só aceitou {_r(r.valor)} de {_r(brl)}: faltaram {_r(brl - r.valor)})"
                return r.ok, msg, so.odd, _r(brl)
            except asyncio.TimeoutError:
                return False, "travou no bilhete por 5 min e parei" + (" — CONFIRA NA CASA (pode ter entrado)" if real else ""), None, _r(brl)
            finally:
                if k in NAV:
                    NAV[k]["ocupado"] = False
                    NAV[k]["uso"] = time.time()


# 30/12 (dono: "precisa puxar bets em todas as casas que ele colocou"): Velvet, Betaro e Trunfo = o mesmo bilhete lateral
EV_CASAS = ("betou", "99play", "velvetspin", "betaro", "trunfobet", "botaficha", "ivibet", "br365", "1win", "betako", "jogou")   # 30/12: + BR365, 1win, Betako e Jogou (link do AutoTracker = cupom pronto)   # 30/12: + Bota Ficha e Ivibet (como o robô do dono)
EV_MAPA = {"betarobet": "betaro"}   # nome da casa na lista do AutoTracker -> nome aqui
EV_CASAS_ANTES = ("betou", "99play")    # bilhete lateral da plataforma: o link do AutoTracker já põe a seleção (próximas: BR365, Bota Ficha, Betako, Ivibet)
EV_MIN_BILHETE = 0.02                     # igual ao robô do dono: odd do bilhete >= justa +2%
EV_MAX_U = 3.0


def ev_unidades(odd, justa, u_max=EV_MAX_U):
    """¼ Kelly em unidades, de 0,25 em 0,25 (mínimo 0,25u se passa da justa), teto 3u — igual ao robô do dono."""
    import math
    if not odd or not justa or odd <= 1 or odd < justa:
        return 0.0
    u = math.floor((odd / justa - 1) / (odd - 1) / 4 * 100 * 4 + 1e-9) / 4
    return min(float(u_max), max(u, 0.25))


def _sem(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", str(s or "").lower()) if not unicodedata.combining(c))


async def executar_ev(cli, casa, i, cf, real):
    """-> (ok, texto, odd, valor). Abre o link do bilhete da linha na casa do cliente, confere seleção/odd/valor e aposta
    (TESTE: só monta e limpa). Mesma conferência do robô do dono (apostar_betou)."""
    k = (cli["id"], casa)
    async with LIMITE:
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            _vigiar(page, k)
            try:
                b = base(casa)
                f = {"botaficha": _ev_bf, "ivibet": _ev_ivi, "br365": _ev_br365, "1win": _ev_1win, "betako": _ev_bk, "jogou": _ev_jg}.get(b, _ev_plat)
                faz = lambda: f(page, b, i, cf, real)
                return await asyncio.wait_for(_com_login(page, cli, casa, await asyncio.wait_for(faz(), 300), faz), 300)
            except asyncio.TimeoutError:
                return False, "travou no bilhete por 5 min e parei" + (" — CONFIRA NA CASA (pode ter entrado)" if real else ""), None, 0
            finally:
                if k in NAV:
                    NAV[k]["ocupado"] = False
                    NAV[k]["uso"] = time.time()


def _ev_min_cli(cf):
    """02/01 (Soler, Jogou @1,57 com a mínima dele em 1,50): o bilhete das tips (Jogou, 1win) conferia 1,60 e não a mínima do EV+ do cliente."""
    return float(cf.get("ev_odd_min") or ODD_MIN)


def _ev_minimo(i, cf):
    return max(float(cf.get("ev_odd_min", ODD_MIN)), float(i["justa"]) * (1 + float(cf.get("ev_min", 2)) / 100))


def _ev_valor(odd, i, cf):
    u = ev_unidades(odd, float(i["justa"]), cf.get("ev_u_max", EV_MAX_U))
    if i.get("_u_max") is not None:   # 30/12: teto do jogador/prop (regras do robô do dono)
        u = min(u, float(i["_u_max"]))
    return u, round(min(u * float(cf["unidade"]), float(cf["teto"]), float(i.get("_valor_max") or 1e9)), 2)   # _valor_max: parte desta conta


def _ev_destino(url):
    """link do AutoTracker (api.autotracker.app.br/public/bilhete?d=...) -> o endereço da casa com o cupom pronto (302)."""
    import urllib.request
    import urllib.error

    class _Sem(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        urllib.request.build_opener(_Sem).open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            return e.headers["Location"]
    except Exception:
        pass
    return url


async def _ev_1win(page, casa, i, cf, real):
    """30/12: o link do AutoTracker da 1win vira um cupom compartilhado (?sharebet=...) -> o mesmo _1win das tips."""
    dest = await asyncio.to_thread(_ev_destino, i["url"])
    if "sharebet=" not in dest:
        return False, "o link do AutoTracker não trouxe o cupom da 1win", None, 0
    dest = re.sub(r"/betting\?", "/betting/?", dest)   # "1win.com/betting?sharebet=X": o leitor do cupom quer "/betting/"
    u, brl = _ev_valor(float(i["odd"]), i, cf)
    if brl <= 0:
        return False, "valor 0 com a odd da lista", None, 0
    t = {"_min_cli": _ev_min_cli(cf), "link": dest, "pick": i.get("mercado") or "", "jogo": i.get("jogo") or "", "odd": i.get("odd"), "n_sel": 1}
    ok, msg, odd, txt = await _1win(page, t, brl, real, _ev_minimo(i, cf))
    if ok and odd and odd > float(cf.get("ev_odd_max", 100)) + 1e-9 and not real:
        return False, f"odd {odd} acima da sua odd máxima — não peguei", odd, brl
    return ok, msg, odd, (t.get("_valor_feito") or brl) if ok else brl


async def _ev_br365(page, casa, i, cf, real):
    """30/12: o link do AutoTracker da BR365 abre o jogo com o código do bilhete (reservationCode) -> a seleção entra na
    barra de baixo; daqui para frente é o mesmo bilhete das tips da BR365."""
    M = PLAT["br365"]
    dest = await asyncio.to_thread(_ev_destino, i["url"])
    if "reservationCode=" not in dest:
        return False, "o link do AutoTracker não trouxe o bilhete da BR365", None, 0
    if "br365" not in page.url:
        await page.goto(M.BASE + "/sports", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(3000)
    await P._limpar_barra(page)
    dest = re.sub(r"^https?://[^/]+", M.BASE, dest)
    await page.goto(dest, wait_until="domcontentloaded", timeout=40000)
    for _ in range(30):
        await page.wait_for_timeout(700)
        if await P._qtd_barra(page) >= 1:
            break
    await P.fechar_popups(page)
    q = await P._qtd_barra(page)
    if q != 1:
        await P._limpar_barra(page)
        return False, ("🚫 a linha saiu da BR365 — pulei" if q == 0 else f"o bilhete ficou com {q} seleções — limpei"), None, 0
    odd = P._odd_txt(await P._txt(page, P.ENG + '[class*="OddValue-sc-"]'))
    minimo = _ev_minimo(i, cf)
    if odd is None or odd + 1e-9 < minimo:
        await P._limpar_barra(page)
        return False, f"odd no bilhete {odd} abaixo do mínimo {minimo:.3f} — não peguei", odd, 0
    if odd > float(cf.get("ev_odd_max", 100)) + 1e-9:
        await P._limpar_barra(page)
        return False, f"odd no bilhete {odd} acima da sua odd máxima — não peguei", odd, 0
    u, brl = _ev_valor(odd, i, cf)
    if brl <= 0:
        await P._limpar_barra(page)
        return False, "valor 0 com a odd do bilhete", odd, 0
    saldo, logada = await P.ler_saldo(page)
    _gs(page, saldo)
    if real and not logada:
        await P._limpar_barra(page)
        return False, "a BR365 não está logada (conecte de novo no painel) — não apostei", odd, brl
    if real and saldo is None:
        await P._limpar_barra(page)
        return False, "não li o saldo — não apostei", odd, brl
    if saldo is not None and saldo + 1e-9 < brl:
        await P._limpar_barra(page)
        return False, f"💸 saldo {_r(saldo)}, precisa de {_r(brl)}", odd, brl
    if not await M.por_valor(page, brl):
        await M.limpar(page)
        return False, "não consegui escrever o valor no bilhete — não apostei", odd, brl
    if not real:
        await M.limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, {_r(brl)} ({u:g}u) @ {odd} — não apostei", odd, brl
    clicou()
    r = await M.apostar(page, brl, odd)
    if not r.ok:
        await M.limpar(page)
    return r.ok, (f"✅ {_r(brl)} ({u:g}u) @ {odd} · " if r.ok else "❌ ") + r.msg, odd, brl


async def _ev_jg(page, casa, i, cf, real):
    """30/12: a Jogou é a mesma plataforma da Bota Ficha (mesmo id do AutoTracker, mesmos botões data-selection-id):
    acha a seleção como no EV+ da Bota Ficha e aposta pelo bilhete da Jogou (o mesmo das tips)."""
    import ev_autotracker as EVA
    pick, mot = EVA._bf_pick(dict(i, id=re.sub(r"^jogou\|", "botaficha|", str(i.get("id") or ""))))
    if not pick:
        return False, mot, None, 0
    await page.goto(i["url"], wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(5000)
    if await page.get_by_text("Você tem 18 anos ou mais?").count() and await page.get_by_text("Você tem 18 anos ou mais?").first.is_visible():
        return False, "a Jogou está pedindo a confirmação de idade: abra a Jogou no painel (Conectar), confirme e toque em Terminei", None, 0
    b, mot = BF.casar(await page.evaluate(BF._JS_BOTOES), i.get("jogo"), pick)
    if not b:
        return False, str(mot).replace("BotaFicha", "Jogou").replace("Bota Ficha", "Jogou"), None, 0
    odd = float(b.get("odd") or 0)
    minimo = _ev_minimo(i, cf)
    if odd + 1e-9 < minimo:
        return False, f"odd na página @{odd} abaixo do mínimo {minimo:.3f} — não peguei", odd or None, 0
    if odd > float(cf.get("ev_odd_max", 100)) + 1e-9:
        return False, f"odd @{odd} acima da sua odd máxima — não peguei", odd, 0
    u, brl = _ev_valor(odd, i, cf)
    if brl <= 0:
        return False, "valor 0 com a odd da página", odd, 0
    ev = str(b.get("ev") or re.sub(r"\D", "", i["url"].rstrip("/").split("/")[-1]))
    t = {"_min_cli": _ev_min_cli(cf), "jg": {"e": ev, "s": str(b["sid"]), "o": odd}, "pick": pick, "jogo": i.get("jogo") or "", "odd": odd}
    ok, msg, odd2, _ = await _jogou(page, t, brl, real, minimo)
    return ok, msg, odd2, (t.get("_valor_feito") or brl) if ok else brl


async def _ev_bk(page, casa, i, cf, real):
    """30/12: EV+ na Betako do cliente = o _apostar_bk do robô do dono (o link do AutoTracker já põe a seleção no cupom),
    com o valor/mínimo/modo do cliente. Cloudflare/bloqueio: só avisa (nunca tenta passar)."""
    import ev_autotracker as EVA
    S, X, ODDS, CTA = EVA.BK_SLIP, ".betslip-x", ".betslip-bar__odds", "button.betslip-cta"
    n = 0
    for tent in range(2):
        if tent:
            await page.goto("about:blank")
        await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
        topo = (await page.title()) + (await page.evaluate("() => document.body.innerText.slice(0, 400)"))
        if re.search(r"Just a moment|Um momento|Confirme que é humano|Sorry, you have been blocked|403 Forbidden", topo):
            return False, "🛡️ a Betako pediu a verificação/bloqueou a entrada — não tentei (abra a Betako no painel e conecte de novo)", None, 0
        for _ in range(15):
            await page.wait_for_timeout(1000)
            n = await page.locator(f"{S} {X}").count()
            if n:
                break
        if n:
            await page.wait_for_timeout(1500)
            n = await page.locator(f"{S} {X}:visible").count() or await page.locator(f"{S} {X}").count()
            break
    s, logada = await EVA._bk_saldo(page)
    _gs(page, s)
    if not logada:
        return False, "a Betako não está logada (conecte de novo no painel) — não apostei", None, 0
    if n != 1:
        await EVA._bk_limpar(page)
        return False, (f"o cupom ficou com {n} seleções — limpei" if n else "🚫 a seleção não entrou no cupom (a linha saiu ou mudou na Betako)"), None, 0
    txt = EVA._sem(await EVA._bk_txt(page, S))
    sel = EVA._sem(i.get("aposta_sel"))
    nome = [w for w in re.findall(r"[a-z]{4,}", sel) if w not in ("mais", "menos", "over", "under")]
    if nome and not any(w in txt for w in nome) and i.get("familia") not in ("total",):
        await EVA._bk_limpar(page)
        return False, f"a seleção no cupom não confere com a aposta ({txt[:120]})", None, 0
    nums = re.findall(r"\d+(?:\.\d+)?", sel.replace(",", "."))
    if re.search(r"(?<![\d.])-0\.5\b", sel.replace(",", ".")) and re.search(r"handicap 1x2 0\.0\b", txt):
        nums = []
    m_dc = re.search(r"([a-z0-9 .'-]{3,60}?) ou empate", txt)
    if re.search(r"(?<![\d.])\+0\.5\b", sel.replace(",", ".")) and "chance dupla" in txt and m_dc and nome and any(w in m_dc.group(1)[-30:] for w in nome):
        nums = []
    if any(x not in txt.replace(",", ".") for x in nums):
        await EVA._bk_limpar(page)
        return False, f"a linha no cupom não confere com a aposta ({txt[:120]})", None, 0
    odd = P._odd_txt(await EVA._bk_txt(page, f"{S} {ODDS}"))
    minimo = _ev_minimo(i, cf)
    if odd is None or odd + 1e-9 < minimo:
        await EVA._bk_limpar(page)
        return False, f"odd no cupom {odd} abaixo do mínimo {minimo:.3f} — não peguei", odd, 0
    if odd > float(cf.get("ev_odd_max", 100)) + 1e-9:
        await EVA._bk_limpar(page)
        return False, f"odd no cupom {odd} acima da sua odd máxima — não peguei", odd, 0
    u, brl = _ev_valor(odd, i, cf)
    if brl <= 0:
        await EVA._bk_limpar(page)
        return False, "valor 0 com a odd do cupom", odd, 0
    if s is not None and s + 1e-9 < brl:
        await EVA._bk_limpar(page)
        return False, f"💸 saldo {_r(s)}, precisa de {_r(brl)}", odd, brl
    if real and s is None:
        await EVA._bk_limpar(page)
        return False, "não li o saldo — não apostei", odd, brl
    campo = page.locator(S + ' input[placeholder="0,00"]:visible').first
    if not await campo.count():
        try:
            await page.locator(".betslip-bar:visible").first.click(timeout=4000)
            await page.wait_for_timeout(1200)
        except Exception:
            pass
    if not await campo.count():
        await EVA._bk_limpar(page)
        return False, "não achei o campo de valor do cupom da Betako", odd, brl
    try:
        await campo.scroll_into_view_if_needed(timeout=3000)
        await campo.click(timeout=3000)
    except Exception:
        await campo.evaluate("e => e.focus()")

    async def _escrever(v):
        await campo.fill("")
        await campo.type(f"{v:.2f}".replace(".", ","), delay=40)
        await page.wait_for_timeout(700)
        return P._odd_txt(await campo.input_value())
    v = await _escrever(brl)
    if v is None or abs(v - brl) > 0.01:
        await EVA._bk_limpar(page)
        return False, f"valor no cupom ({v}) diferente do pedido ({brl}) — não apostei", odd, brl
    lim = re.search(r"valor maximo por aposta[^\d]{0,40}r\$\s*([\d.]+,\d{2})", EVA._sem(await EVA._bk_txt(page, S)))
    if lim and (mx := P._odd_txt(lim.group(1).replace(".", ""))) and 0 < mx < brl - 0.01:   # limite da conta: vai o limite (regra do dono)
        if abs((await _escrever(mx) or 0) - mx) > 0.01:
            await EVA._bk_limpar(page)
            return False, f"a Betako limitou a R$ {lim.group(1)} e não consegui escrever esse valor — não apostei", odd, brl
        brl = mx
    bt = page.locator(f"{S} {CTA}:visible").first
    if not real:
        await EVA._bk_limpar(page)
        return True, f"🧪 TESTE: cupom montado e conferido, {_r(brl)} ({u:g}u) @ {odd} — não apostei", odd, brl
    fim = time.time() + 60
    while not (await bt.count() and await bt.is_enabled()) and time.time() < fim:
        await page.wait_for_timeout(1000)
    clicou()
    try:
        await bt.click(timeout=6000)
    except Exception:
        await bt.evaluate("e => e.click()")
    for _ in range(30):
        await page.wait_for_timeout(500)
        t = await page.evaluate("() => document.body.innerText")
        if re.search(r"saldo insuficiente|fundos insuficientes", t, re.I):
            return False, "💸 saldo insuficiente — não entrou", odd, brl
        if re.search(r"(odd|cota[çc][ãa]o)s? (mudou|mudaram|alterad)|aceitar (as )?altera", t, re.I):
            await EVA._bk_limpar(page)
            return False, "a odd mudou na hora — não apostei", odd, brl
        if re.search(r"aposta (foi )?(feita|realizada|aceita|confirmada)|sucesso|confirmando", t, re.I):
            fim_c = time.time() + 40
            while time.time() < fim_c:
                t2 = await page.evaluate("() => document.body.innerText")
                if re.search(r"recusad|suspenso durante a confirma|valor voltou para o seu saldo|n[ãa]o foi aceita", t2, re.I):
                    await EVA._bk_limpar(page)
                    return False, "a Betako recusou na confirmação (o valor voltou para o saldo) — não entrou", odd, brl
                if not re.search(r"confirmando", t2, re.I):
                    return True, f"✅ {_r(brl)} ({u:g}u) @ {odd}", odd, brl
                await page.wait_for_timeout(1000)
            s2, _ = await EVA._bk_saldo(page)
            _gs(page, s2)
            if s is not None and s2 is not None and s2 <= s - brl + 0.01:
                return True, f"✅ {_r(brl)} @ {odd} (demorou a confirmar, mas o saldo caiu: entrou)", odd, brl
            await EVA._bk_limpar(page)
            return False, "a Betako ficou 40 s confirmando e não aceitou (o saldo não caiu) — não entrou", odd, brl
    s2, _ = await EVA._bk_saldo(page)
    _gs(page, s2)
    if s is not None and s2 is not None and s2 <= s - brl + 0.01:
        return True, f"✅ {_r(brl)} @ {odd} (o saldo caiu: entrou)", odd, brl
    return False, "cliquei em Apostar mas a Betako não confirmou — CONFIRA NA CASA", odd, brl


async def _ev_bf(page, casa, i, cf, real):
    """30/12: EV+ na Bota Ficha do cliente = o apostar_botaficha do robô do dono (a seleção sai do id do item do AutoTracker),
    com o valor, o mínimo e o modo TESTE/REAL do cliente."""
    import ev_autotracker as EVA
    pick, mot = EVA._bf_pick(i)
    if not pick:
        return False, mot, None, 0
    await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(3500)
    if not await BF.logado(page):
        return False, "a Bota Ficha não está logada (conecte de novo no painel) — não apostei", None, 0
    b, mot = BF.casar(await page.evaluate(BF._JS_BOTOES), i.get("jogo"), pick)
    if not b:
        return False, mot, None, 0
    minimo = _ev_minimo(i, cf)
    if float(b.get("odd") or 0) + 1e-9 < minimo:
        return False, f"odd na página @{b.get('odd')} abaixo do mínimo {minimo:.3f} — não peguei", float(b.get("odd") or 0) or None, 0
    await BF.limpar(page)
    ok, msg, odd = await BF.montar(page, [(str(b["ev"]), str(b["sid"]))])
    if not ok:
        await BF.limpar(page)
        return False, msg, None, 0
    if odd + 1e-9 < minimo:
        await BF.limpar(page)
        return False, f"odd no bilhete {odd} abaixo do mínimo {minimo:.3f} — não peguei", odd, 0
    if odd > float(cf.get("ev_odd_max", 100)) + 1e-9:
        await BF.limpar(page)
        return False, f"odd no bilhete {odd} acima da sua odd máxima — não peguei", odd, 0
    u, brl = _ev_valor(odd, i, cf)
    if (mx := BF.maximo(msg)) and mx + 1e-9 < brl:
        brl = round(mx, 2)
    if brl <= 0:
        await BF.limpar(page)
        return False, "valor 0 com a odd do bilhete", odd, 0
    saldo = await BF.saldo(page)
    _gs(page, saldo)
    if real and saldo is None:
        await BF.limpar(page)
        return False, "não li o saldo — não apostei", odd, brl
    if saldo is not None and saldo + 1e-9 < brl:
        await BF.limpar(page)
        return False, f"💸 saldo {_r(saldo)}, precisa de {_r(brl)}", odd, brl
    if not await BF.por_valor(page, brl):
        await BF.limpar(page)
        return False, "não consegui escrever o valor no bilhete — não apostei", odd, brl
    desc = f"{b['mercado']}: {b['rotulo']}"
    if not real:
        await BF.limpar(page)
        return True, f"🧪 TESTE: bilhete montado ({desc}), {_r(brl)} ({u:g}u) @ {odd} — não apostei", odd, brl
    clicou()
    ok, msg2 = await BF.apostar(page)
    if not ok and "contei como feita" in msg2 and saldo is not None:   # como no robô do dono: confere pelo saldo
        await page.wait_for_timeout(15000)
        try:
            await page.reload(wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(3000)
        except Exception:
            pass
        s2 = await BF.saldo(page)
        _gs(page, s2)   # 02/01: o painel ficava com o saldo de antes da aposta
        if s2 is not None and s2 <= saldo - brl * 0.5:
            ok, msg2 = True, f"o saldo caiu para {_r(s2)} (entrou)"
        elif s2 is not None:
            return False, f"a Bota Ficha não confirmou e o saldo não caiu ({_r(s2)}) — não entrou", odd, brl
    if not ok:
        await BF.limpar(page)
        return False, msg2, odd, brl
    return True, f"✅ {_r(brl)} ({u:g}u) @ {odd} ({desc}) · {msg2}", odd, brl


# 02/01 (Bika, Shanghai Sharks 12:03, R$ 114,50 pelo proxy lento): a aposta não apareceu em AS MINHAS APOSTAS em 30 s e o robô marcava como
# feita, pedindo para o cliente olhar. Agora fica em dúvida e a conferência de sempre (conferir_depois) olha o histórico da conta.
IVI_DUVIDA = "cliquei em APOSTA e a Ivibet não mostrou a aposta na hora — CONFIRA NA CASA (pode ter entrado)"


def _ivi_no_historico(linhas, valor, clique):
    """linhas do histórico da conta (ivibet.ler_hist) -> True (está lá), False (não está) ou None (não dá para saber).
    clique = [hora do clique, odd do bilhete]. O fuso da página pode ser outro: compara os minutos, com até 6 h de diferença."""
    if not linhas or not clique:
        return None
    perto = False
    for l in linhas:
        try:
            if abs(float(l["valor"]) - float(valor)) >= 0.011:
                continue
            d = (datetime.datetime.fromisoformat(l["quando"]) - datetime.datetime.fromtimestamp(clique[0])).total_seconds() / 60
        except (KeyError, TypeError, ValueError):
            return None
        fuso = round((d - 2) / 60)
        if abs(fuso) > 6 or not -2 <= d - fuso * 60 <= 8:
            continue
        if fuso == 0 and clique[1] and abs(float(l["odd"]) - float(clique[1])) < 0.011:
            return True
        perto = True   # mesmo valor e mesma hora, mas a odd ou o fuso é outro
    return None if perto else False


async def _ev_ivi(page, casa, i, cf, real):
    """30/12: EV+ na Ivibet do cliente = o apostar_ivibet do robô do dono, com o valor/mínimo/modo do cliente."""
    from casas import ivibet as IV
    minimo = _ev_minimo(i, cf)
    vu = {}

    def stake_de(o):
        vu["u"], v = _ev_valor(o, i, cf)
        return v
    ok, msg, brl, odd = await IV.montar(page, i, stake_de, minimo)
    await _gs_ivi(page, IV, msg)
    if not ok:
        return False, str(msg).replace("da principal ", "").replace("não está logada", "não está logada (conecte de novo no painel)"), odd, 0
    if odd and odd > float(cf.get("ev_odd_max", 100)) + 1e-9:
        await IV.limpar(page)
        return False, f"odd no bilhete {odd} acima da sua odd máxima — não peguei", odd, brl
    if not real:
        await page.wait_for_timeout(800)
        await IV.limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, {_r(brl)} ({vu.get('u', 0):g}u) @ {odd} — não apostei", odd, brl
    linha = IV._linha_bilhete(await page.evaluate(IV.BILHETE))
    if not linha:
        await IV.limpar(page)
        return False, "não li a seleção no bilhete da Ivibet — não apostei", odd, brl
    if (ja := await IV.ja_apostei(page, linha)):
        await IV.limpar(page)
        return False, f"você já tem essa aposta hoje na Ivibet ({ja}) — não repeti", odd, brl
    i["_clique"] = [time.time(), odd]
    clicou()
    ok, msg = await IV.apostar(page, linha)
    if not ok and "contei como feita" in msg:
        return False, IVI_DUVIDA, odd, brl
    return ok, (f"✅ {_r(brl)} ({vu.get('u', 0):g}u) @ {odd} · {msg}" if ok else msg), odd, brl


CASAS_TIP_CUPULA = ("br365", "99play", "velvetspin", "betaro", "trunfobet", "betou")   # 30/12: tips dos tópicos da Cúpula
SALDO_PAG = {}   # 30/12 (dono: aviso de saldo como no robô dele): id(page) -> (valor, moeda, quando) do último saldo lido
SALDOS = {}      # (cliente, casa) -> (valor, moeda, quando)


def _gs(page, v, moeda="R$"):
    try:
        if v is not None:
            SALDO_PAG[id(page)] = (float(v), moeda, time.time())
    except Exception:
        pass


async def _gs_ivi(page, IV, msg=""):
    """02/01: lê o saldo no bilhete DESTA página. (O IV.ULT_SALDO é um só para todos os clientes: o saldo de um ia parar no painel do outro.)"""
    try:
        m = re.search(r"tem R\$ (\d+,\d\d)", str(msg)) or re.search(r"\n([\d.]+)\nR\$\nR\$\n5\n", await page.evaluate(IV.BILHETE))
        if m:
            _gs(page, float(m.group(1).replace(",", ".")))
    except Exception:
        pass


async def saldo_na_tela(page, casa):
    """02/01: página já aberta -> (valor, moeda) pela mesma leitura que o robô usa antes de apostar, ou None (a casa não tem uma)."""
    moeda = "R$"
    if casa in PLAT:
        v = (await _ler_saldo_casa(page))[0]
    elif casa in ("cocobet", "mystake", "botaficha"):
        v = await (BF if casa == "botaficha" else MS if casa == "mystake" else CB).saldo(page)
    elif casa == "jogou":
        v = await _jg_saldo(page)
    elif casa == "1win":
        i = await W.ler(page)
        c = str((i or {}).get("carteira") or "").replace("\xa0", " ")
        v = W.num_br(c) if re.match(r"(BRL|R\$)\s", c) else W.saldo_usd(i)
        moeda = "R$" if re.match(r"(BRL|R\$)\s", c) else "US$"
    elif casa in ("bullsw", "copawin"):
        B = BU if casa == "bullsw" else CW
        v = B.saldo(await B.ler(page))
    elif casa == "chutedasorte":
        v = CH.reais((await page.evaluate(CH.JS_BILHETE))["saldo"])
    else:
        return None
    return None if v is None else (float(v), moeda)


def saldo_esquece(cid, casa):
    """01/01: a leitura que acabou de vir não merece confiança (zero de saldo carregando): não vai para o painel."""
    saldo_de(cid, casa)
    SALDOS.pop((cid, casa), None)


def saldo_de(cid, casa):
    """último saldo lido dessa conta (valor, moeda, quando) ou None. A página da conta guarda o que cada bilhete leu."""
    p = (NAV.get((cid, casa)) or {}).get("page")
    if p is not None and id(p) in SALDO_PAG:
        SALDOS[(cid, casa)] = SALDO_PAG.pop(id(p))
    return SALDOS.get((cid, casa))


async def mail_de(cid, casa):
    """31/12: começo do e-mail da conta aberta no robô, ou None."""
    n = NAV.get((cid, casa)) or {}
    return await AP.da_pagina(n["page"], n.get("achado")) if n.get("page") is not None else None


async def executar_ivi(cli, casa, i, brl, real, odd_min):
    """30/12 (dono): tip da Stake que a Ivibet paga igual ou mais -> aposta na Ivibet do cliente (o mesmo caminho do robô do
    dono: chasing_ponte + casas/ivibet). O valor é o da tip (u do cliente); a odd no bilhete tem que ser >= a da Stake."""
    from casas import ivibet as IV
    k = (cli["id"], casa)
    async with LIMITE:
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            _vigiar(page, k)
            try:
                async def _vai():
                    ok, msg, v, odd = await IV.montar(page, i, lambda o: brl, odd_min)
                    await _gs_ivi(page, IV, msg)
                    if not ok:
                        return False, str(msg).replace("da principal ", "").replace("não está logada", "não está logada (conecte de novo no painel)"), odd, 0
                    if not real:
                        await page.wait_for_timeout(800)
                        await IV.limpar(page)
                        return True, f"🧪 TESTE: bilhete montado na Ivibet, {_r(brl)} @ {odd} (mínimo @{odd_min}) — não apostei", odd, brl
                    linha = IV._linha_bilhete(await page.evaluate(IV.BILHETE))
                    if not linha:
                        await IV.limpar(page)
                        return False, "não li a seleção no bilhete da Ivibet — não apostei", odd, brl
                    if (ja := await IV.ja_apostei(page, linha)):
                        await IV.limpar(page)
                        return False, f"você já tem essa aposta hoje na Ivibet ({ja}) — não repeti", odd, brl
                    i["_clique"] = [time.time(), odd]
                    clicou()
                    ok, msg = await IV.apostar(page, linha)
                    if not ok and "contei como feita" in msg:
                        return False, IVI_DUVIDA, odd, brl
                    return ok, (f"✅ {_r(brl)} @ {odd} na Ivibet (mínimo @{odd_min}) · {msg}" if ok else msg), odd, brl
                return await asyncio.wait_for(_vai(), 300)
            except asyncio.TimeoutError:
                return False, "travou no bilhete por 5 min e parei" + (" — CONFIRA NA CASA (pode ter entrado)" if real else ""), None, 0
            finally:
                if k in NAV:
                    NAV[k]["ocupado"] = False
                    NAV[k]["uso"] = time.time()


async def _ev_plat(page, casa, i, cf, real):
    unidade, teto = cf["unidade"], cf["teto"]
    n = NOME.get(casa, casa)
    if not await P._limpar_bilhete(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", None, 0
    await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(5000)
    await P.fechar_popups(page)
    saldo, logada = await P.ler_saldo(page)
    _gs(page, saldo)
    if not logada:
        return False, f"a {n} não está logada (conecte de novo no painel) — não apostei", None, 0
    await P._abrir_bilhete(page)
    try:
        await page.wait_for_selector(P.SEL["slip_odd"], timeout=8000)
    except Exception:
        return False, f"🚫 a linha saiu da {n} — pulei", None, 0
    caixas = page.locator(P.SLIP + ' [class*="BetSlipSelectionBox"] [class*="OddValue-sc-"]:visible')
    if await caixas.count() != 1:
        await P._limpar_bilhete(page)
        return False, f"o bilhete ficou com {await caixas.count()} seleções — limpei", None, 0
    txt = _sem(await P._txt(page, P.SLIP + ' [class*="BetSlipSelectionBox"]'))
    sel = _sem(i.get("aposta_sel"))
    nums = re.findall(r"\d+(?:\.\d+)?", sel.replace(",", "."))
    pal = [w for w in re.findall(r"[a-z]{4,}", sel) if w not in ("mais", "menos", "over", "under")]
    if any(x not in txt.replace(",", ".") for x in nums) or (pal and not any(w in txt for w in pal)):
        await P._limpar_bilhete(page)
        return False, f"a seleção no bilhete não confere com a aposta — limpei", None, 0
    odd = P._odd_txt(await page.locator(P.SEL["slip_odd"]).first.inner_text())
    ev_min = float(cf.get("ev_min", 2)) / 100   # o EV mínimo do cliente vale também para a odd do bilhete
    minimo = max(float(cf.get("ev_odd_min", ODD_MIN)), float(i["justa"]) * (1 + ev_min))
    if odd is None or odd + 1e-9 < minimo:
        await P._limpar_bilhete(page)
        return False, f"odd no bilhete {odd} abaixo do mínimo {minimo:.3f} (justa +{ev_min * 100:g}%) — não peguei", odd, 0
    if odd > float(cf.get("ev_odd_max", 100)) + 1e-9:
        await P._limpar_bilhete(page)
        return False, f"odd no bilhete {odd} acima da sua odd máxima — não peguei", odd, 0
    u = ev_unidades(odd, float(i["justa"]), cf.get("ev_u_max", EV_MAX_U))
    brl = round(min(u * float(unidade), float(teto)), 2)
    if brl <= 0:
        await P._limpar_bilhete(page)
        return False, "valor 0 com a odd do bilhete", odd, 0
    if real and saldo is None:
        await P._limpar_bilhete(page)
        return False, "não li o saldo — não apostei", odd, brl
    if saldo is not None and saldo + 1e-9 < brl:
        await P._limpar_bilhete(page)
        return False, f"💸 saldo {_r(saldo)}, precisa de {_r(brl)}", odd, brl
    campo = page.locator(P.SEL["slip_stake"]).first
    await P.clicar(page, campo)
    await campo.fill("")
    await campo.type(P._fmt_valor(brl), delay=40)
    await page.wait_for_timeout(600)
    total = None
    for _ in range(4):
        total = P._odd_txt(await P._txt(page, P.SEL["slip_total"]))
        if total is not None:
            break
        await page.wait_for_timeout(800)
    menos = ""
    if total and 1 <= total < brl - 0.009:   # 31/12 (Victor): a casa só aceita uma parte -> vai com ela e avisa (era "limitou esse jogo ... pulei")
        antes, total = total, await _digita_de_novo(page, campo, brl)
        if total == antes:
            menos = f" (a casa só aceitou {_r(total)} de {_r(brl)}: faltaram {_r(brl - total)})"
            u, brl = round(u * total / brl, 2), total
    if total is None or abs(total - brl) > 0.01:
        await P._limpar_bilhete(page)
        return False, f"o bilhete mostra valor {total} e eu pus {brl:.2f} — não apostei", odd, brl
    if not real:
        await page.wait_for_timeout(800)
        await P._limpar_bilhete(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, {_r(brl)} ({u:g}u) @ {odd} — não apostei", odd, brl
    clicou()
    await P.clicar(page, page.locator(P.SEL["botao_apostar"]).first)
    so = type("SO", (), {"casa": casa, "odd": odd})()
    r = await P._esperar_resultado(page, so, brl, odd, P.SLIP, P._limpar_bilhete)
    if not r.ok:
        await P._limpar_bilhete(page)
    return r.ok, (f"✅ {_r(brl)} ({u:g}u) @ {odd}" + (f" · ID {r.aposta_id}" if getattr(r, "aposta_id", None) else "") + menos) if r.ok else "❌ " + r.msg, odd, brl


async def aquecer(clis):
    """29/12 (dono: "por DEMORA do nosso bot, não pode acontecer nunca"): deixa aberto (logado, já na casa) o navegador de
    cada casa dos clientes em modo REAL — quando a tip chega, o bilhete começa na hora, sem esperar o Chrome abrir."""
    quer = [(c, casa) for c in clis if c["cfg"].get("modo") == "real" for casa in c["casas_ok"] if base(casa) in NOME]
    alvo = {(c["id"], casa) for c, casa in quer}
    for k, n in NAV.items():
        n["quente"] = k in alvo
    for c, casa in quer:
        k = (c["id"], casa)
        if k in NAV or len(NAV) >= MAX_CHROME:
            continue
        try:
            async with TRAVAS.setdefault(k, asyncio.Lock()):
                await pagina(c, casa)
                NAV[k]["quente"] = True
        except Exception as e:
            print(f"aquecer {k}:", repr(e)[:120], flush=True)


# ------------------------------------------------------------------ 29/12 (dono: "subir a Thunderpick... autorizada")
# O link da tip traz a seleção exata (mercado, linha, lado, odd). A casa tem a lista interna /api/markets/<jogo> com o id de
# cada seleção, e o botão da odd na página tem data-testid="selection-<id>". O cliente entra na conta pela janela do painel
# (passa o captcha/Cloudflare uma vez) e o robô reusa a sessão.
TP = "https://thunderpick.io"
_cambio = {}


def _brl_por(moeda):
    """quantos R$ vale 1 unidade da moeda da conta (cache de 30 min)."""
    moeda = (moeda or "BRL").upper()
    if moeda in ("BRL", "R$"):
        return 1.0
    v = _cambio.get(moeda)
    if v and time.time() - v[1] < 1800:
        return v[0]
    import urllib.request
    par = {"USD": "USD-BRL", "EUR": "EUR-BRL", "USDT": "USD-BRL", "USDC": "USD-BRL"}.get(moeda)
    if not par:
        raise RuntimeError(f"moeda da conta {moeda} sem câmbio")
    try:
        with urllib.request.urlopen(f"https://economia.awesomeapi.com.br/json/last/{par}", timeout=15) as r:
            x = float(list(json.loads(r.read()).values())[0]["bid"])
    except Exception:   # a awesomeapi dá 429 (cota) -> a mesma cotação que a Cloudbet usa (como no robô do dono)
        q = urllib.request.Request("https://www.cloudbet.com/sports-data/currency-service/v2/exchange-rate.json",
                                   headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(q, timeout=15) as r:
            rt = json.loads(r.read())["rates"]
        x = float(rt["BRL"]["value"]) / float(rt[{"USD": "USDT", "USDC": "USDC", "USDT": "USDT"}.get(moeda, moeda)]["value"])
    _cambio[moeda] = (x, time.time())
    return x


def _tp_hc(pick):
    """linha do handicap escrita na tip ("Hapoel Beer Sheva (+1) - Handicap de gols" -> 1.0) ou None."""
    m = re.search(r"\(([+-]\d+(?:[.,]\d+)?)\)", (pick or "").replace("−", "-"))
    return float(m.group(1).replace(",", ".")) if m else None


def _tp_lado_trocado(item, hc):
    """o bilhete mostra a linha com o sinal contrário ao da tip (e não mostra a certa)?"""
    if not hc:
        return False
    n = re.escape(f"{abs(hc):g}") + r"(?:\.0+)?(?![\d.])"
    tem = lambda sinal: re.search(rf"(?<![\w.]){sinal}\s?{n}", (item or "").replace("−", "-"))
    certo, contra = (r"\+", "-") if hc > 0 else ("-", r"\+")
    return bool(tem(contra) and not tem(certo))


def _tp_achar(mercados, sel):
    """seleção da tip -> (mercado, seleção) na lista da casa (nome do mercado + lado + linha iguais)."""
    try:
        linha = float(sel.get("b")) if sel.get("b") not in (None, "") else None
    except ValueError:
        linha = None
    for m in mercados:
        if m.get("name") != sel.get("m"):
            continue
        for s in m.get("selections") or []:
            if s.get("name") != sel.get("s"):
                continue
            v = s.get("total") if s.get("total") is not None else s.get("handicap")
            if linha is None or (v is not None and abs(float(v) - linha) < 1e-6):
                return m, s
    return None, None


async def _tp_txt(page, sel):
    try:
        return (await page.locator(sel).first.inner_text(timeout=3000)).strip()
    except Exception:
        return ""


def _tp_maximo(txt):
    """limite que a Thunderpick escreveu no bilhete ("Max 27", "Maximum stake: 27.00 BRL") -> número, ou None. Só vale o
    número logo depois do "max" (nada de pegar a odd ou o ganho que vêm mais para baixo)."""
    m = re.search(r"\b(?:max(?:imum)?|m[áa]xim[ao])\.?(?:[ \t]+(?:stake|bet|amount|wager|allowed|aposta|valor))*(?:[ \t]+(?:is|é))?[ \t]*:?[ \t]*"
                  r"(?:brl|usdt?|usdc|eur|r\$|us\$|\$|€)?[ \t]*(\d[\d.,]*)", txt or "", re.I)
    return CB._num(m.group(1)) or None if m else None


async def _tp_por_valor(page, item, valor, moeda, combo=False):
    """escreve o valor no bilhete da Thunderpick e confere no resumo -> (ok, resumo). Na múltipla (item = o resumo) a casa só mostra o ganho."""
    campo = item.locator('input[data-testid="amount-input"]').first
    await campo.click()
    await campo.fill("")
    await campo.type(f"{valor:.2f}", delay=40)
    await page.wait_for_timeout(1200)
    resumo = await _tp_txt(page, '[data-testid="bet-slip-summary"]')
    if combo:
        d, odd = await _tp_combo(page), None
        try:
            odd, posto = d["odd"], float(re.sub(r"[,\s]", "", d["valor"] or "") or 0)
        except (TypeError, ValueError):
            posto = 0
        ganho = valor * (odd or 0)
        return bool(odd) and abs(posto - valor) <= 0.011 and abs((d["ganho"] or 0) - ganho) <= max(0.05, ganho * 0.003), re.sub(r"\s+", " ", resumo)
    nums = [float(x.replace(",", "")) for x in re.findall(r"(\d[\d,]*\.\d{2})\s*" + moeda, resumo)]
    return bool(nums) and abs(nums[0] - valor) <= 0.011, resumo


TP_CONFLITO = '[data-testid="bet-slip-summary-conflict"]'


async def _tp_odd_agora(page, alvos):
    """odd de agora na lista da casa, multiplicada na múltipla; None = alguma linha suspensa ou fora. alvos = [(jogo, seleção)]."""
    odd = 1.0
    for ev, s in alvos:
        r = await page.evaluate("async u => (await fetch(u, {credentials: 'include'})).json()", f"/api/markets/{ev}")
        x = next((x for m in r.get("data") or [] for x in m.get("selections") or [] if str(x.get("id")) == str(s["id"]) and m.get("status") == 1), None)
        if not x or x.get("status") != 1:
            return None
        odd *= float(x["odds"])
    return odd if len(alvos) == 1 else int(odd * 100 + 1e-6) / 100   # a casa corta na 2ª casa: 1.96 x 1.31 = 2.56


async def _tp_aceitar(page, item, alvos, valor, moeda, minimo, t, g):
    """31/12 (Bika 15:46 e 30/12 19:37: "Odds have changed / Accept new odds"): a odd mudou com o bilhete montado e a casa troca o valor por um
    botão de aceitar. Só aceita se a odd de AGORA (lida na casa) ainda serve, e confere valor e odd de novo.
    -> None (não é isso), ("nao", motivo, odd), ("ok", None, odd) pronto para clicar, ("foi", None, odd) a casa já mandou a aposta ao aceitar."""
    cx = page.locator(TP_CONFLITO).first
    try:
        if not await cx.count() or not re.search(r"odds? (?:have |has )?changed|odds? (?:mudou|mudaram|alterad)", await cx.inner_text(timeout=2000), re.I):
            return None
        for _ in range(2):   # (pode mudar outra vez no meio)
            nova = await _tp_odd_agora(page, alvos)
            if nova is None:
                return "nao", "linha suspensa na Thunderpick — não apostei", None
            if (e := _odd_ok(nova, minimo, t)):
                return "nao", e, nova
            campo = item.locator('input[data-testid="amount-input"]').first
            # na múltipla o campo fica no resumo, que o aviso cobre: o valor é conferido de novo depois de aceitar
            digitado = f"{valor:.2f}" if len(alvos) > 1 and not await campo.count() else await campo.input_value(timeout=3000)
            if abs(float(re.sub(r"[,\s]", "", digitado) or 0) - valor) > 0.011:
                return "nao", "a odd mudou e o valor do bilhete também — não apostei", nova
            for k in ("post", "foi"):
                g.pop(k, None)
            g["t"] = time.time()
            g["odds"] = [*g.get("odds", []), nova]
            _tp_ouvir(page, g)
            clicou()   # não vi se aceitar também aposta: conta como clique até ter certeza de que nenhum pedido saiu
            await cx.locator("button").first.click(timeout=4000)
            await page.wait_for_timeout(2000)
            if g.get("foi"):
                return "foi", None, nova
            nao_entrou()
            if await cx.count():
                continue
            certo, resumo = await _tp_por_valor(page, item, valor, moeda, len(alvos) > 1)
            na = (await _tp_combo(page))["odd"] if len(alvos) > 1 else P._odd_txt(await _tp_txt(page, f'[data-testid="selection-odds-{alvos[0][1]["id"]}"]'))
            if await cx.count():
                continue
            if (e := _odd_ok(na, minimo, t)):
                return "nao", e, na
            print(f"Thunderpick: a odd mudou para {na} e ainda serve; aceitei", flush=True)
            return ("ok", None, na) if certo else ("nao", f"o bilhete mostra {resumo[:80]!r} e eu pus {valor:.2f} {moeda} — não apostei", na)
        return "nao", "a odd ficou mudando no bilhete — não apostei", nova
    except Exception as e:
        print("Thunderpick aceitar a odd nova:", repr(e)[:200], flush=True)
        if g.get("foi"):
            return "foi", None, None
        return "nao", "a odd mudou e a casa não deixou confirmar a nova — não apostei", None


async def _tp_no_bilhete(page):
    """números das seleções que estão no bilhete, mesmo com o painel dele fechado (a casa guarda em thp.betSlip) -> lista, ou None."""
    try:
        r = await page.evaluate("""() => { const x = localStorage.getItem('thp.betSlip'); return x ? (JSON.parse(x).ids || []).map(String) : null; }""")
        return r if isinstance(r, list) else None
    except Exception:
        return None


async def _tp_painel(page):
    """31/12 (Bika, Garland: 3 vezes "0 seleções"): a casa lembra se o painel do bilhete ficou fechado ou em outra aba. Fechado, a seleção
    entra mas não aparece na tela: o robô achava que não tinha entrado e o clique seguinte TIRAVA. Abre o painel antes de tudo."""
    botao = page.locator('[data-testid="bet-slip-submit-button"]')
    for _ in range(3):
        if await botao.count() and await page.locator('[data-testid="bet-slip-summary"]').count():
            return True
        for lado in ("vertical", "horizontal"):
            aba = page.locator(f'[data-testid="bet-slipTab-{lado}"]')
            try:
                if await aba.count() and await aba.first.is_visible():
                    await aba.first.click(timeout=3000)
                    await page.wait_for_timeout(1200)
                    break
            except Exception as e:
                print("Thunderpick: painel do bilhete:", repr(e)[:100], flush=True)
    return bool(await page.locator('[data-testid="bet-slip-summary"]').count())


async def _tp_limpar(page):
    """30/12 (Soler: "o bilhete tinha seleções antigas e não consegui limpar", 2 tips perdidas): um clique no "remover todas"
    às vezes não basta (o botão some com 1 seleção, ou o bilhete demora) -> até 5 voltas: remover todas, senão o × de cada uma."""
    for _ in range(5):
        await _tp_painel(page)
        dels = page.locator('[data-testid^="delete-button-"]')
        if not await dels.count():
            if not await _tp_no_bilhete(page):
                return True
            await page.wait_for_timeout(1200)   # o bilhete tem seleção e a tela ainda não mostrou
            continue
        try:
            b = page.locator('[data-testid="remove-all-button"]')
            if await b.count() and await b.first.is_visible():
                await b.first.click(timeout=3000)
            else:
                await dels.first.click(timeout=3000)
        except Exception:
            try:
                await dels.first.click(timeout=3000, force=True)
            except Exception:
                pass
        await page.wait_for_timeout(1200)
    vazio = lambda ids, na_tela: na_tela == 0 and not ids
    if vazio(await _tp_no_bilhete(page), await page.locator('[data-testid^="delete-button-"]').count()):
        return True
    try:   # 01/01 (Bika, Bridges 18:17: cartão cinza, "não consegui limpar"): apaga o bilhete guardado e recarrega a página
        await page.evaluate("localStorage.removeItem('thp.betSlip')")
        await page.reload(wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(5000)
    except Exception as e:
        print("Thunderpick: recarregar para limpar o bilhete:", repr(e)[:120], flush=True)
        return False
    return vazio(await _tp_no_bilhete(page), await page.locator('[data-testid^="delete-button-"]').count())


async def _tp_mostrar(page, mid):
    """abre o quadro do mercado se estiver recolhido e o "Show more" dele (linhas alternativas ficam cortadas)."""
    try:
        if await page.evaluate("""id => {
            const q = [...document.querySelectorAll('[data-testid^="market-"]')].find(x => x.dataset.testid.slice(7).split(',').includes(id));
            if (!q) return false;
            let fez = false;
            const cab = q.querySelector(':scope > [aria-controls]');
            if (q.dataset.state === 'closed' && cab) { cab.click(); fez = true; }
            for (const b of q.querySelectorAll('button[aria-expanded="false"]'))
                if (/^(show more|mostrar mais|ver mais)$/i.test(b.textContent.trim())) { b.click(); fez = true; }
            return fez; }""", str(mid)):
            await page.wait_for_timeout(700)
    except Exception as e:
        print("Thunderpick: não abri o quadro do mercado:", repr(e)[:120], flush=True)


async def _tp_abrir(page, mercados, m, bt):
    """30/12 (Bika, rebotes do Poeltl: a linha existia e o robô não achou): a página só desenha os quadros que estão na tela, e a
    lista de jogadores tem ~28 mil px. Vai na aba do próprio mercado (groupIds da API = data-testid "51-tab"; a menor primeiro,
    "Player Rebounds" antes de "Player Props") e desce de pouco em pouco até o botão da seleção aparecer."""
    gs = [str(g) for g in m.get("groupIds") or []]
    tam = lambda g: sum(g in [str(x) for x in k.get("groupIds") or []] for k in mercados)
    for aba in sorted(gs, key=tam) + ["all"]:
        if not await page.evaluate("""a => { const t = document.querySelector(`[data-testid="${a}-tab"]`);
                                       if (!t) return false; t.click(); window.scrollTo(0, 0); return true; }""", aba):
            continue
        await page.wait_for_timeout(1800)
        for _ in range(130):
            if m.get("id"):
                await _tp_mostrar(page, m["id"])
            if await bt.count():
                return True
            if not await page.evaluate("() => { const y = scrollY; window.scrollBy(0, Math.max(300, innerHeight * 0.7)); return scrollY > y + 1; }"):
                break
            await page.wait_for_timeout(250)
        if await bt.count():
            return True
    try:   # não achou: deixa no registro o que a página mostrava, para não corrigir no escuro
        print("Thunderpick: sem o botão —", m.get("id"), m.get("name"), "grupos", gs, "abas",
              await page.evaluate("() => [...document.querySelectorAll('[data-testid$=\"-tab\"]')].map(x => x.dataset.testid + ' ' + x.innerText)"), flush=True)
    except Exception:
        pass
    return False


async def _thunderpick(page, t, brl, real, minimo):
    if t.get("tps"):
        return await _tp_multipla(page, t, brl, real, minimo)
    txt = _r(brl)
    sel = t.get("tp") or {}
    hc = _tp_hc(t.get("pick")) if "handicap" in str(sel.get("m") or "").lower() else None
    if hc is not None and str(sel.get("b") or "") != "":
        # 30/12 (Maccabi x Hapoel: tip "+1" @1.68 e o link dizia -1 -> entrou -1 @6.20 na conta do Bika): quem manda é a linha escrita na tip
        try:
            if abs(float(sel["b"]) - hc) > 1e-6:
                print(f"Thunderpick: o link diz {sel['b']} e a tip {hc:+g} — vale a tip", flush=True)
                sel = dict(sel, b=f"{hc:+g}")
        except ValueError:
            pass
    ev = str(sel.get("e") or "")
    if not ev:
        return False, "a tip não trouxe a seleção da Thunderpick", None, txt
    if "thunderpick.io" not in page.url:
        await page.goto(TP + "/sports", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
    try:
        r = await page.evaluate("async u => (await fetch(u, {credentials: 'include'})).json()", f"/api/markets/{ev}")
        mercados = r.get("data") or []
    except Exception as e:
        return False, f"não consegui ler os mercados da Thunderpick ({e!r})"[:160], None, txt
    m, s = _tp_achar(mercados, sel)
    if not s:
        return False, f"🚫 a linha '{sel.get('m')} {sel.get('s')} {sel.get('b')}' não está mais na Thunderpick — pulei", None, txt
    if m.get("status") != 1 or s.get("status") != 1:
        return False, "linha suspensa na Thunderpick — não apostei", s.get("odds"), txt
    odd = float(s["odds"])
    if (e := _odd_ok(odd, minimo, t)):
        return False, e, odd, txt
    await page.goto(f"{TP}/match/{ev}", wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(6000)
    for txt_bt in ("Decline all", "Recusar tudo"):
        try:
            await page.get_by_text(txt_bt, exact=True).click(timeout=1500)
        except Exception:
            pass
    if not await _tp_limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar", odd, txt
    bt = page.locator(f'button.odds-button[data-testid="selection-{s["id"]}"]')
    if not await bt.count():   # o mercado está em outra aba (Player Rebounds, Corners...) ou mais para baixo
        await _tp_abrir(page, mercados, m, bt)
    if not await bt.count():
        return False, "não achei o botão dessa linha na página da Thunderpick — não apostei", odd, txt
    await _tp_mostrar(page, m["id"]) if m.get("id") else None
    await bt.first.scroll_into_view_if_needed()
    await bt.first.click()
    await page.wait_for_timeout(2500)
    if await _tp_no_bilhete(page) == []:   # o clique não pegou (bilhete vazio de verdade): clica mais uma vez
        await bt.first.click()
        await page.wait_for_timeout(2500)
    await _tp_painel(page)
    item = page.locator(f'[data-testid="selection-{s["id"]}"]:not(button)').first
    for _ in range(24):   # 31/12 (Bika 18:16): a seleção certa entrou e o cartão ficou cinza, ainda carregando -> espera até 12 s
        if await page.locator('[data-testid^="delete-button-"]').count() and await item.count() or await _tp_no_bilhete(page) != [str(s["id"])]:
            break
        await page.wait_for_timeout(500)
    na_tela, dentro = await page.locator('[data-testid^="delete-button-"]').count(), await _tp_no_bilhete(page)
    if na_tela != 1 or not await item.count() or (dentro is not None and dentro != [str(s["id"])]):
        print(f"Thunderpick: bilhete errado — na tela {na_tela}, guardadas {dentro}, eu queria {s['id']} ({sel.get('m')} {sel.get('s')} {sel.get('b')})", flush=True)
        fim = "limpei" if await _tp_limpar(page) else "não consegui limpar, confira o bilhete na casa"
        n = na_tela if dentro is None else len(dentro)   # contado ANTES de limpar
        return False, (f"o bilhete ficou com {n} seleções — {fim}" if n != 1 else f"a seleção entrou no bilhete, mas não consegui conferir na tela — {fim}"), odd, txt
    odd_bil = P._odd_txt(await _tp_txt(page, f'[data-testid="selection-odds-{s["id"]}"]'))
    if (e := _odd_ok(odd_bil, minimo, t)):
        await _tp_limpar(page)
        return False, e, odd_bil, txt
    if _tp_lado_trocado(await item.inner_text(timeout=3000), hc):
        await _tp_limpar(page)
        return False, f"o bilhete mostra a linha contrária à da tip ({hc:+g}) — não apostei", odd_bil, txt
    odd = odd_bil
    ic = await item.locator('[data-testid^="currency-icon-"]').first.get_attribute("data-testid") if await item.locator('[data-testid^="currency-icon-"]').count() else ""
    moeda = (ic or "currency-icon-BRL").rsplit("-", 1)[-1]
    try:
        cambio = _brl_por(moeda)
        valor = round(brl / cambio, 2)
    except Exception as e:
        await _tp_limpar(page)
        return False, f"não converti R$ para {moeda} ({e})"[:150], odd, txt
    certo, resumo = await _tp_por_valor(page, item, valor, moeda)
    g = {"t": time.time(), "sel": s["id"], "nome": s.get("name"), "odds": [x for x in {float(s["odds"]), odd_bil} if x]}
    foi = False
    if not certo and real and (ac := await _tp_aceitar(page, item, [(ev, s)], valor, moeda, minimo, t, g)):
        if ac[0] == "nao":
            await _tp_limpar(page)
            return False, ac[1], ac[2] or odd, txt
        certo, foi, odd_bil = True, ac[0] == "foi", ac[2] or odd_bil
        odd = odd_bil
    if not certo:
        await _tp_limpar(page)
        return False, f"o bilhete mostra {resumo[:80]!r} e eu pus {valor:.2f} {moeda} — não apostei", odd, txt
    info = f"{sel.get('m')} · {sel.get('s')} {sel.get('b') or ''}".strip()
    botao = page.locator('[data-testid="bet-slip-submit-button"]').first
    rot = (await _tp_txt(page, '[data-testid="bet-slip-submit-button"]')).lower()
    if "log in" in rot or "entrar" in rot:
        await _tp_limpar(page)
        if real:
            return False, "a Thunderpick não está logada (conecte de novo no painel) — não apostei", odd, txt
        return True, f"🧪 TESTE: bilhete montado e conferido ({info}), {valor:.2f} {moeda} ≈ {txt} @ {odd} — não apostei (a conta não está logada)", odd, txt
    if not real:
        await _tp_limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido ({info}), {valor:.2f} {moeda} ≈ {txt} @ {odd} — não apostei", odd, txt
    # 31/12 (Bika, Harris 69 reais 14:18: entrou e o robô disse "não confirmou"): quem diz se entrou é a resposta da casa ao clique e, se ela
    # não vier, a lista de apostas em aberto (a mesma seleção, feita depois desta hora); a mensagem do bilhete nem sempre aparece
    t["_tpg"] = g
    if not foi:
        g["t"] = time.time()
        _tp_ouvir(page, g)
        clicou()
        await botao.click()
    tentou = limitou = False
    recusa_em = None
    for seg in range(21):
        await page.wait_for_timeout(1000)
        rp = g.get("post")
        if rp and rp["ok"]:
            await _tp_limpar(page)
            return True, f"✅ {valor:.2f} {moeda} ≈ {txt} @ {odd_bil or odd} · {info} (a casa confirmou)", odd_bil or odd, txt
        if rp and not tentou and (ac := await _tp_aceitar(page, item, [(ev, s)], valor, moeda, minimo, t, g)):   # recusou porque a odd mudou
            tentou, recusa_em = True, None
            if ac[0] == "nao":
                await _tp_limpar(page)
                return False, ac[1], ac[2] or odd, txt
            odd_bil = ac[2] or odd_bil
            if ac[0] == "ok":
                g.update(t=time.time())
                clicou()
                await botao.click(timeout=6000)
            continue
        if rp:   # recusou: dá 3 s para o bilhete mostrar o motivo (odd nova, máximo), que o robô sabe tratar abaixo
            recusa_em = seg if recusa_em is None else recusa_em
            if seg - recusa_em >= 3:
                await _tp_limpar(page)
                return False, _tp_recusou(rp), odd, txt
        msg = (await _tp_txt(page, '[data-testid="bet-slip-summary-message"]') + " " + await _tp_txt(page, "aside")).lower()
        if re.search(r"bet (was )?(placed|accepted)|aposta (feita|aceita|realizada)|success", msg):
            return True, f"✅ {valor:.2f} {moeda} ≈ {txt} @ {odd_bil or odd} · {info}", odd_bil or odd, txt
        if g.get("foi") and not rp:   # o pedido saiu e a casa ainda não respondeu: nenhum texto da tela vale como recusa
            continue
        if re.search(r"odds (have )?changed|insufficient|rejected|error|not enough|limit", msg):
            # 30/12 (Bika, Rangers x Dundee 13:46: só "please resolve errors to place a bet"): o motivo fica no próprio item
            # do bilhete -> lê e diz o motivo; odd que mudou e ainda vale = clica de novo uma vez (com a odd nova)
            try:
                det = (await item.inner_text(timeout=3000)).lower()
            except Exception:
                det = ""
            print(f"Thunderpick recusou — item: {det[:300]!r} · resumo: {msg[:200]!r}", flush=True)
            nova = P._odd_txt(await _tp_txt(page, f'[data-testid="selection-odds-{s["id"]}"]'))
            mx = _tp_maximo(det) or _tp_maximo(msg)
            if "resolve errors" in msg and not limitou and mx and mx + 1e-9 < valor and not _odd_ok(nova, minimo, t):
                # 30/12 (Bika: "Max 27"): valor acima do limite = a casa nem recebeu a aposta -> vai com o máximo dela, como na
                # Bota Ficha e na Betou (nunca mais que o pedido); uma vez só
                limitou = True
                certo, resumo = await _tp_por_valor(page, item, mx, moeda)
                aviso = await _tp_txt(page, '[data-testid="bet-slip-summary-message"]')
                if certo and "resolve errors" not in aviso.lower():
                    valor, odd_bil = mx, nova
                    t["_valor_feito"] = round(mx * cambio, 2)   # o Track e o aviso usam o que foi apostado de verdade
                    txt = f"{_r(t['_valor_feito'])} (máximo da casa; a tip pedia {_r(brl)})"
                    g.pop("post", None); g.pop("foi", None); recusa_em = None
                    try:
                        await botao.click(timeout=6000)
                    except Exception as e:   # segue olhando a resposta da casa (o clique pode ter ido)
                        print("Thunderpick clique com o máximo:", repr(e)[:120], flush=True)
                    continue
            if "resolve errors" in msg and not tentou and nova and nova != odd_bil and not _odd_ok(nova, minimo, t):
                tentou = True
                odd_bil = nova
                g["odds"].append(nova)
                g.pop("post", None); g.pop("foi", None); recusa_em = None
                try:
                    await botao.click(timeout=6000)
                    continue
                except Exception:
                    pass
            await _tp_limpar(page)
            if mx and mx + 1e-9 < valor:
                return False, f"❌ a Thunderpick recusou: valor acima do limite dela (máx {mx:.2f} {moeda})", odd, txt
            if re.search(r"suspend|closed|not available|unavailable|indispon", det + " " + msg):
                return False, "❌ a Thunderpick recusou: o mercado foi suspenso/fechado na hora", odd, txt
            if nova and odd_bil and nova != odd_bil:
                return False, f"a odd mudou na hora para {nova} (mínimo {minimo and round(minimo, 3)}) — NÃO apostei", odd, txt
            return False, _recusa("Thunderpick", (msg + " · " + det[:120]).strip()), odd, txt
    # 30/12 (Bika, KooKoo x Jokerit: entrou, mas o robô disse "não confirmou"): a Thunderpick nem sempre mostra a mensagem;
    # confere pelas apostas em aberto (o jogo e o valor aparecem lá)
    if await _tp_situacao(page, g):
        await _tp_limpar(page)
        return True, f"✅ {valor:.2f} {moeda} ≈ {txt} @ {odd_bil or odd} · {info} (conferi nas apostas em aberto)", odd_bil or odd, txt
    return False, "a Thunderpick não confirmou em 20 s — CONFIRA NA CASA (pode ter entrado)", odd, txt


# Múltipla (vista no site em 01/01/2027, sem conta e sem apostar): a seleção fica no bilhete ao trocar de jogo, mas com 2 ele continua em
# "Single" (cada uma com o seu valor!) até clicar na aba Combo; recarregar a página volta para Single. Em Combo há um campo de valor só, dentro
# do resumo, a odd total (produto, 2 casas) e o ganho. Duas do mesmo jogo = aviso em TP_CONFLITO. O clique vai pelo mesmo POST v2/wagers.
async def _tp_combo(page):
    """aba Combo do bilhete -> {"ligada", "odd", "ganho", "valor", "campos", "conflito"}."""
    return await page.evaluate(r"""() => {
      const q = s => document.querySelector(s), tx = e => (e && e.textContent || '').replace(/\s+/g, ' ').trim();
      const n = e => { const m = tx(e).replace(/[, \u00a0](?=\d{3})/g, '').match(/\d+(?:\.\d+)?(?=\D*$)/); return m ? parseFloat(m[0]) : null; };
      const g = q('[data-testid="bet-slip-total-payout"]'), i = q('[data-testid="bet-slip-summary"] input[data-testid="amount-input"]');
      return {ligada: (q('[data-testid="combo-tab"]') || {getAttribute() {}}).getAttribute('aria-selected') === 'true', odd: g && n(g.previousElementSibling), ganho: n(g),
              valor: i ? i.value : null, campos: document.querySelectorAll('input[data-testid="amount-input"]').length, conflito: tx(q('[data-testid="bet-slip-summary-conflict"]'))}; }""")


async def _tp_multipla(page, t, brl, real, minimo):
    """01/01 (Bika e Victor: 3 duplas perdidas num dia): monta a múltipla na aba Combo, confere tudo e aposta uma vez."""
    txt, ss, limpo = _r(brl), t["tps"], False

    async def para(msg, odd=None):
        if limpo:   # antes disso o bilhete ainda é o que o cliente deixou
            await _tp_limpar(page)
        return False, msg, odd, txt
    if "thunderpick.io" not in page.url:
        await page.goto(TP + "/sports", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
    listas, alvos = [], []
    for sel in ss:   # 1º só lê: nenhuma seleção entra no bilhete se faltar alguma
        try:
            r = await page.evaluate("async u => (await fetch(u, {credentials: 'include'})).json()", f"/api/markets/{sel['e']}")
            mercados = r.get("data") or []
        except Exception as e:
            return await para(f"não consegui ler os mercados da Thunderpick ({e!r})"[:160])
        m, s = _tp_achar(mercados, sel)
        nome = f"{sel.get('m')} {sel.get('s')} {sel.get('b') or ''}".strip()
        if not s:
            return await para(f"🚫 a linha '{nome}' não está mais na Thunderpick — pulei a múltipla")
        if m.get("status") != 1 or s.get("status") != 1:
            return await para(f"'{nome}' está suspensa na Thunderpick — não apostei")
        if m.get("hasCombo") is False:
            return await para(f"a Thunderpick não aceita '{nome}' em múltipla — não apostei")
        if isinstance(sel.get("o"), (int, float)) and float(s["odds"]) > sel["o"] * ODD_ACIMA:
            return await para(f"a odd de '{nome}' ({s['odds']}) está muito acima da tip ({sel['o']}): parece outra linha — não apostei")
        listas.append((mercados, m)); alvos.append((sel["e"], s))
    odd = 1.0
    for _, s in alvos:
        odd *= float(s["odds"])
    odd = int(odd * 100 + 1e-6) / 100
    if (e := _odd_ok(odd, minimo, t)):
        return await para(e, odd)
    ids = [str(s["id"]) for _, s in alvos]
    for i, ((ev, s), (mercados, m)) in enumerate(zip(alvos, listas)):
        await page.goto(f"{TP}/match/{ev}", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(6000)
        for txt_bt in () if i else ("Decline all", "Recusar tudo"):
            try:
                await page.get_by_text(txt_bt, exact=True).click(timeout=1500)
            except Exception:
                pass
        if not i and not await _tp_limpar(page):
            return False, "o bilhete tinha seleções antigas e não consegui limpar", odd, txt
        limpo = True
        bt = page.locator(f'button.odds-button[data-testid="selection-{s["id"]}"]')
        if not await bt.count():
            await _tp_abrir(page, mercados, m, bt)
        if not await bt.count():
            return await para(f"não achei o botão de '{ss[i].get('s')}' na página da Thunderpick — não apostei", odd)
        await _tp_mostrar(page, m["id"]) if m.get("id") else None
        await bt.first.scroll_into_view_if_needed()
        for _ in range(2):   # o clique só repete se a seleção não entrou mesmo (clicar de novo TIRA)
            await bt.first.click()
            await page.wait_for_timeout(2500)
            if await _tp_no_bilhete(page) != ids[:i]:
                break
        if sorted(dentro := await _tp_no_bilhete(page) or []) != sorted(ids[:i + 1]):
            print(f"Thunderpick múltipla: guardadas {dentro}, eu queria {ids[:i + 1]}", flush=True)
            return await para(f"o bilhete ficou com {len(dentro)} seleções e esperava {i + 1} — limpei", odd)
    await _tp_painel(page)
    d = {}
    for _ in range(3):
        try:
            await page.locator('[data-testid="combo-tab"]').first.click(timeout=4000)
        except Exception as e:
            print("Thunderpick múltipla, aba Combo:", repr(e)[:120], flush=True)
        await page.wait_for_timeout(1200)
        if (d := await _tp_combo(page))["ligada"]:
            break
    for _ in range(24):   # cartões cinza, ainda carregando
        if await page.locator('[data-testid^="delete-button-"]').count() == len(ids) and d["odd"]:
            break
        await page.wait_for_timeout(500)
        d = await _tp_combo(page)
    resumo = page.locator('[data-testid="bet-slip-summary"]').first
    na_tela = await page.locator('[data-testid^="delete-button-"]').count()
    if d["conflito"] and not re.search(r"odds? (?:have |has )?changed", d["conflito"], re.I):
        return await para(f"a Thunderpick não deixa juntar essas seleções ({d['conflito'][:90]}) — não apostei", odd)
    if not d["ligada"] or na_tela != len(ids) or d["campos"] > 1:   # em "Single" o valor iria em CADA seleção
        return await para(f"não consegui montar a múltipla no bilhete ({na_tela} de {len(ids)} na tela, Combo {'ligada' if d['ligada'] else 'desligada'}) — não apostei", odd)
    for (_, s), sel in zip(alvos, ss):
        item = page.locator(f'[data-testid="selection-{s["id"]}"]:not(button)').first
        if not await item.count():
            return await para("não consegui conferir as seleções no bilhete — não apostei", odd)
        if _tp_lado_trocado(await item.inner_text(timeout=3000), sel.get("hc")):
            return await para(f"o bilhete mostra a linha contrária à da tip ({sel['hc']:+g}) — não apostei", odd)
    if not d["odd"] or (not d["conflito"] and (e := _odd_ok(d["odd"], minimo, t))):
        return await para(e if d["odd"] else "não li a odd total no bilhete da Thunderpick — não apostei", d["odd"])
    odd = d["odd"]
    ic = resumo.locator('[data-testid^="currency-icon-"]').first
    moeda = ((await ic.get_attribute("data-testid") if await ic.count() else "") or "currency-icon-BRL").rsplit("-", 1)[-1]
    try:
        cambio = _brl_por(moeda)
        valor = round(brl / cambio, 2)
    except Exception as e:
        return await para(f"não converti R$ para {moeda} ({e})"[:150], odd)
    g = {"t": time.time(), "sels": ids, "nome": " ".join(str(s.get("name") or "") for _, s in alvos), "odds": [odd]}
    try:
        certo, viu = await _tp_por_valor(page, resumo, valor, moeda, True)
    except Exception as e:   # a odd mudou: a casa troca o campo pelo aviso
        certo, viu = False, repr(e)[:80]
    foi = False
    if not certo and real and (ac := await _tp_aceitar(page, resumo, alvos, valor, moeda, minimo, t, g)):
        if ac[0] == "nao":
            return await para(ac[1], ac[2] or odd)
        certo, foi, odd = True, ac[0] == "foi", ac[2] or odd
    if not certo:
        return await para(f"o bilhete mostra {viu[:80]!r} e eu pus {valor:.2f} {moeda} — não apostei", odd)
    info = " + ".join(f"{s.get('m')} · {s.get('s')} {s.get('b') or ''}".strip() for s in ss)
    botao = page.locator('[data-testid="bet-slip-submit-button"]').first
    fora = re.search(r"log in|entrar", await _tp_txt(page, '[data-testid="bet-slip-submit-button"]'), re.I)
    if not real:
        await _tp_limpar(page)
        return True, f"🧪 TESTE: múltipla montada e conferida ({info}), {valor:.2f} {moeda} ≈ {txt} @ {odd} — não apostei" + (" (a conta não está logada)" if fora else ""), odd, txt
    if fora:
        return await para("a Thunderpick não está logada (conecte de novo no painel) — não apostei", odd)
    t["_tpg"] = g
    if not foi:
        if sorted(await _tp_no_bilhete(page) or []) != sorted(ids) or not (await _tp_combo(page))["ligada"]:
            return await para("o bilhete mudou antes de apostar — não apostei", odd)
        g["t"] = time.time()
        _tp_ouvir(page, g)
        clicou()
        await botao.click()
    tentou = limitou = False
    recusa_em = None
    for seg in range(25):
        await page.wait_for_timeout(1000)
        rp = g.get("post")
        if rp and rp["ok"]:
            await _tp_limpar(page)
            return True, f"✅ {valor:.2f} {moeda} ≈ {txt} @ {odd} · {info} (a casa confirmou)", odd, txt
        if rp and not tentou and (ac := await _tp_aceitar(page, resumo, alvos, valor, moeda, minimo, t, g)):   # recusou porque a odd mudou
            tentou, recusa_em = True, None
            if ac[0] == "nao":
                return await para(ac[1], ac[2] or odd)
            odd = ac[2] or odd
            if ac[0] == "ok":
                g["t"] = time.time()
                clicou()
                await botao.click(timeout=6000)
            continue
        if rp:
            recusa_em = seg if recusa_em is None else recusa_em
            if seg - recusa_em >= 3:
                return await para(_tp_recusou(rp), odd)
            continue
        if g.get("foi"):   # o pedido saiu e a casa ainda não respondeu: nenhum texto da tela vale como recusa
            continue
        msg = re.sub(r"\s+", " ", await _tp_txt(page, '[data-testid="bet-slip-summary"]'))
        if re.search(r"resolve errors|insufficient|not enough|rejected", msg, re.I):   # a própria tela barrou: nada foi enviado
            print(f"Thunderpick múltipla recusou: {msg[:300]!r}", flush=True)
            mx = _tp_maximo(msg)
            if not limitou and mx and mx + 1e-9 < valor:
                limitou = True
                certo, _ = await _tp_por_valor(page, resumo, mx, moeda, True)
                agora = (await _tp_combo(page))["odd"]
                if certo and not _odd_ok(agora, minimo, t):
                    valor, odd = mx, agora
                    t["_valor_feito"] = round(mx * cambio, 2)   # o Track e o aviso usam o que foi apostado de verdade
                    txt = f"{_r(t['_valor_feito'])} (máximo da casa; a tip pedia {_r(brl)})"
                    await botao.click(timeout=6000)
                    continue
            nao_entrou()
            return await para(_recusa("Thunderpick", msg[:160]), odd)
    if await _tp_situacao(page, g):
        await _tp_limpar(page)
        return True, f"✅ {valor:.2f} {moeda} ≈ {txt} @ {odd} · {info} (conferi nas apostas em aberto)", odd, txt
    return False, "a Thunderpick não confirmou em 25 s — CONFIRA NA CASA (pode ter entrado)", odd, txt


TP_OUVE = {}   # id(página) -> (página, funções que estão ouvindo)


def _tp_ouvir(page, g):
    """31/12 (Bika, San Jose Barracuda 15:08): ouve a resposta que a própria casa dá ao clique (POST v2/wagers), sem pedir nada a mais.
    g["post"] = {"ok": True} aceitou, {"ok": False, "cod", "odd"} recusou. Resposta que não entendi fica só no registro. g["foi"] = o pedido saiu."""
    ehele = lambda q: q.method == "POST" and re.search(r"/v2/wagers/?(?:\?|$)", q.url)

    def saiu(q):
        if ehele(q):
            g["foi"] = True

    async def chegou(r):
        try:
            if not ehele(r.request):
                return
            try:
                d = await r.json()
            except Exception:
                d = None
            d = d if isinstance(d, dict) else {}
            rs = (d.get("data") or {}).get("responses") if isinstance(d.get("data"), dict) else None
            st = [str(x.get("status")).lower() for x in rs or [] if isinstance(x, dict)]
            er = [e for x in rs or [] if isinstance(x, dict) for e in x.get("errors") or [] if isinstance(e, dict)]
            if st and all(x == "ok" for x in st):
                g["post"] = {"ok": True}
            elif (st and all(x == "error" for x in st)) or (400 <= r.status < 500 and d.get("errorCode")):
                e = er[0] if er else d
                g["post"] = {"ok": False, "cod": e.get("errorCode"), "odd": (e.get("translationParameters") or {}).get("currentOdds")}
            print(f"Thunderpick respondeu ao clique: HTTP {r.status} {st} {json.dumps(er or d.get('errorCode'), ensure_ascii=False)[:300]}", flush=True)
        except Exception as e:
            print("Thunderpick, resposta do clique:", repr(e)[:150], flush=True)
    if (v := TP_OUVE.pop(id(page), None)) and v[0] is page:   # um clique por vez: para de ouvir o anterior
        page.remove_listener("request", v[1]); page.remove_listener("response", v[2])
    page.on("request", saiu); page.on("response", chegou)
    TP_OUVE[id(page)] = (page, saiu, chegou)


def _tp_recusou(p):
    """motivo curto da recusa que a casa respondeu (códigos BettingError do site dela)."""
    c = int(p.get("cod") or 0)
    if c == 2013:   # a mesma resposta que a casa dá a quem não entrou
        return "a Thunderpick não está logada (conecte de novo no painel) — não apostei"
    if c in (3003, 3004):
        return "❌ a Thunderpick recusou: você já tem essa mesma múltipla"
    if c in (3005, 3006):
        return "❌ a Thunderpick recusou: você chegou ao limite dela em múltiplas"
    if c in (3007, 3025, 3026, 3027):
        return "❌ a Thunderpick não aceita essa múltipla agora (jogo ao vivo, mercado ou seleções que ela não junta)"
    if c in (3019, 3031, 3008, 3034):
        return "a odd mudou na hora" + (f" para {p['odd']}" if p.get("odd") else "") + " — NÃO apostei"
    if c in (3009, 3011, 3012, 3013, 3014, 3015, 3016, 3022, 3039):
        return "❌ a Thunderpick recusou: o mercado foi suspenso/fechado na hora"
    if c in (3018, 3044):
        return "❌ a Thunderpick recusou: você já chegou ao limite dela nessa seleção"
    return f"❌ a Thunderpick recusou a aposta (motivo {c or 'não informado'})"


async def _tp_lista(page):
    """31/12 (Victor: "qdo for dnv, da vc o ok e avisa o cliente"): apostas em aberto da conta. A leitura direta dá sempre 403 (o site manda a
    sessão dele junto) -> abre a página de apostas em aberto em outra aba e lê a lista que o próprio site recebe. Só leitura.
    -> (lista, completa?) ou None (não li)."""
    aba, vistos = None, []
    try:
        aba = await page.context.new_page()
        aba.on("response", lambda r: vistos.append(f"{r.status} {r.url.split('?')[0].split('/api/')[-1][:60]}") if "wagers" in r.url and "/api/" in r.url else None)
        async with aba.expect_response(lambda x: "wagers/v2/pending" in x.url and x.ok, timeout=30000) as e:
            await aba.goto(TP + "/profile/open-bets", wait_until="domcontentloaded", timeout=40000)
        d = await (await e.value).json()
        for _ in range(3):
            if isinstance(d, dict) and isinstance(d.get("wagers"), list):
                ws = [w for w in d["wagers"] if isinstance(w, dict)]
                return ws, len(ws) >= int(d.get("totalWagersCount") or 0)
            d = d.get("data") if isinstance(d, dict) else None
        print("Thunderpick, apostas em aberto: formato que não conheço", flush=True)
    except Exception as e:
        print("Thunderpick, apostas em aberto:", repr(e)[:150], vistos[:6], flush=True)
    finally:
        if aba is not None:
            try:
                await aba.close()
            except Exception:
                pass
    return None


def _tp_quando(w):
    """hora em que a aposta foi feita (epoch) ou None."""
    v = w.get("createTime")
    try:
        if isinstance(v, (int, float)) or str(v).isdigit():
            return float(v) / (1000 if float(v) > 1e11 else 1)
        d = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)).timestamp()
    except Exception:
        return None


def _tp_bate(w, g):
    """essa aposta em aberto (nova desde o clique) é a que o robô acabou de fazer? Mesmo número de seleção, ou o mesmo nome E a mesma odd."""
    def anda(x, ch=""):
        if isinstance(x, dict):
            for c, v in x.items():
                yield from anda(v, c)
        elif isinstance(x, list):
            for v in x:
                yield from anda(v, ch)
        else:
            yield ch.lower(), str(x)
    vs = list(anda(w))
    nums = {v for c, v in vs if "selection" in c and c.endswith("id")}
    if g.get("sels"):   # múltipla: todas as seleções dela
        if all(str(x) in nums for x in g["sels"]):
            return True
    elif str(g.get("sel")) in nums:
        return True
    try:
        od = float(w.get("odds") or 0)
    except (TypeError, ValueError):
        return False
    junto = " ".join(v for _, v in vs).lower()
    ps = [p for p in re.split(r"[^\w.]+", str(g.get("nome") or "").lower()) if p]
    return bool(ps) and all(p in junto for p in ps) and any(abs(od / d - float(o)) < 0.006 for d in (1, 100, 1000) for o in g.get("odds") or [])


async def _tp_situacao(page, g):
    """True = a aposta feita depois do clique (g["t"]) está nas apostas em aberto; False = li a lista inteira e não há nenhuma aposta depois do
    clique; None = não dá para dizer."""
    if not g or not g.get("t") or (r := await _tp_lista(page)) is None:
        return None
    ws, cheia = r
    novas = [w for w in ws if (_tp_quando(w) or 0) >= g["t"] - 60]
    if any(_tp_bate(w, g) for w in novas):
        return True
    if novas or not cheia or any(_tp_quando(w) is None or _tp_bate(w, g) for w in ws):   # aposta nova que não reconheci, lista cortada ou sem hora
        print(f"Thunderpick: não dá para dizer pela lista ({len(ws)} em aberto, completa {cheia}, depois do clique {len(novas)}):",
              json.dumps((novas or ws or [None])[0], ensure_ascii=False)[:600], flush=True)
        return None
    return False


async def _tp_entrou(page, t, valor):
    """30/12: a aposta aparece no texto das apostas em aberto da Thunderpick? (jogo + valor + odd). Só lê a página; nunca clica em apostar."""
    times = [x.strip() for x in re.split(r"\s+x\s+|\s+vs\.?\s+|\s+-\s+", t.get("jogo") or "") if len(x.strip()) >= 3]
    chave = [re.sub(r"\W+", " ", x).split()[0].lower() for x in times if re.sub(r"\W+", " ", x).split()]
    odds = [f"{float(o):.2f}" for o in ((t.get("_tpg") or {}).get("odds") or [t.get("odd")]) if o]
    for nome in ("My Bets", "My bets", "Minhas apostas", "Open", "Abertas"):
        for _ in range(2):
            try:
                corpo = await page.evaluate("document.body.innerText")
            except Exception:
                return False
            # 30/12 (Bika, Durant 54,50 -> a casa mostrou 54.53 BRL): valor perto (±2%), não exato
            low = corpo.lower()
            if chave and all(k in low for k in chave[:2]):
                for mm in re.finditer(r"(\d{1,6}[.,]\d{2})\s*(?:brl|r\$)", low):
                    n = float(mm.group(1).replace(",", "."))
                    if abs(n - valor) <= max(0.30, 0.02 * valor):
                        perto = low[max(0, mm.start() - 700): mm.end() + 200]
                        # 31/12: a odd também, no pedaço mais perto (outra aposta do mesmo jogo, com o mesmo valor, não é prova)
                        if all(k in perto for k in chave[:2]) and any(o in low[max(0, mm.start() - 250): mm.end() + 120] for o in odds):
                            return True
            try:
                await page.get_by_text(nome, exact=True).first.click(timeout=2000)
                await page.wait_for_timeout(2500)
            except Exception:
                break
    return False


async def conferir_depois(cli, casa, t, valor, sd=None, sozinha=True):
    """30/12 (dono: "faz o bot avisar que pegou a bet respondendo a mensagem de aviso"): aposta que ficou em dúvida -> olha de novo na casa.
    31/12 (Victor): em todas as casas que dão para ler. 1º as apostas em aberto (Thunderpick e Jogou), senão o saldo lido antes do clique
    (sd; a Chute da Sorte olha os dois), que só vale se nada mais passou por essa conta desde então (sozinha). True = entrou, False = não entrou, None = não dá para saber."""
    b, k = base(casa), (cli["id"], casa)
    if b in ("thunderpick", "jogou", "chutedasorte"):
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            try:
                if b == "chutedasorte":
                    if not t.get("_ch_antes"):
                        return None
                    if "chutedasorte" not in page.url:
                        await page.goto(CH.BASE, wait_until="domcontentloaded", timeout=60000)
                    return await CH._entrou(page, t["_ch_antes"], float(valor))   # apostas em aberto e saldo
                if b == "jogou":
                    n, txt = await _jg_abertas(page.context)
                    times = [x.strip() for x in re.split(r"\s+x\s+", t.get("jogo") or "") if len(x.strip()) >= 3]
                    antes = t.get("_jg_antes")
                    if n is not None and antes is not None:
                        if n > antes and times and all(x.split()[0].lower() in txt.lower() for x in times):
                            return True
                        if n == antes:
                            return False
                else:
                    if "thunderpick.io" not in page.url:
                        await page.goto(TP + "/sports", wait_until="domcontentloaded", timeout=60000)
                        await page.wait_for_timeout(4000)
                    r = await _tp_situacao(page, t.get("_tpg"))
                    if r is not None:
                        return r
                    return True if await _tp_entrou(page, t, valor) else None
            finally:
                if k in NAV:
                    NAV[k].update(ocupado=False, uso=time.time())
    if b == "ivibet":
        from casas import ivibet as IV
        async with TRAVAS.setdefault(k, asyncio.Lock()):
            page = await pagina(cli, casa)
            NAV[k]["ocupado"] = True
            try:
                ls = await asyncio.wait_for(IV.historico(page), 120)
                cq = (t.get("_ivi") or {}).get("_clique")
                r = _ivi_no_historico(ls, valor, cq)
                if r is False and time.time() - cq[0] < 120:   # a aposta demora até ~1 min para aparecer no histórico
                    r = None
                print(f"cliente {cli['id']} Ivibet: olhei o histórico ({len(ls)} apostas): está lá = {r}", flush=True)
                return r
            finally:
                if k in NAV:
                    NAV[k].update(ocupado=False, uso=time.time())
    if not sd or not sozinha:
        return None
    return await conferir_erro(cli, casa, valor, 0, sd)
