"""31/12/2026 (Victor: "seria legal identificar o deslog antes de alguém mandar as apostas"): de tempos em tempos abre a página
inicial de cada casa ligada, com a sessão do cliente, e vê se ele continua logado. Só olha: não clica, não monta bilhete, não
tenta passar verificação de segurança. Uma conta por vez, nunca com aposta andando; se uma aposta pedir a conta, larga na hora.

conferir() -> ("logada" | "deslogada" | "nao_abriu" | "?" | "ocupada", detalhe). Na dúvida é "?", que não avisa nem pausa nada."""
import asyncio
import re
import time

A_CADA = 40 * 60      # cada conta: ~40 min (até 30% a mais, para não bater sempre no mesmo minuto)
SEGUNDOS = 15         # quanto espera a página mostrar se está logada (proxy lento mostra "Entrar" antes de reconhecer a conta)
URL = {"betou": "https://betou.fun/sports", "ivibet": "https://ivibet.com/", "cocobet": "https://cocobet.win/br/sportsbook",
       "mystake": "https://mystake.win/br/sportsbook", "botaficha": "https://botaficha.bet/esportes", "1win": "https://1win.com/pt",
       "bullsw": "https://bullsw.com/", "copawin": "https://wncopa.com/", "br365": "https://br365.xyz/sports", "99play": "https://99play.io/sports",
       "velvetspin": "https://velvetspin.fun/sports", "betaro": "https://betarobet.com/sports", "trunfobet": "https://trunfopt.com/sports",
       "jogou": "https://jogou.io/esportes/odds", "thunderpick": "https://thunderpick.io/",
       "chutedasorte": "https://br-chutedasorte.com/"}

# só o topo da página (logo, saldo, Entrar): anúncio no meio dela fala de "R$" e "depósito" com a conta fora
JS = r"""() => { const v = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.top >= 0 && r.top < 150; };
  const tx = e => (e.innerText || '').replace(/\u00a0/g, ' ').trim();
  return {botoes: [...document.querySelectorAll('button,a,[role=button]')].filter(v).map(tx).filter(t => t && t.length < 30),
          // (até 4 pedaços dentro: na CocoBet/MyStake/Thunderpick o "R$" fica separado do número)
          topo: [...document.querySelectorAll('body *')].filter(e => e.querySelectorAll('*').length <= 4 && v(e)).map(tx).filter(t => t && t.length < 40),
          corpo: (document.body ? document.body.innerText : '').slice(0, 3000)}; }"""
_FORA = re.compile(r"^(entrar|login|log in|fazer login|iniciar sess[aã]o|sign in)$", re.I)
_DENTRO = re.compile(r"^(?:saldo\s*:?\s*)?(?:R\$|BRL|USDC?|USDT|US\$)\s*\d[\d.,]*$|^\d[\d.,]*\s*(?:BRL|USDT|USDC)$|^(?:depositar|dep[oó]sito|deposit|wallet|carteira|sair|minha conta|meu perfil|saldo)$|\bID\s?:?\s?\d{6,}", re.I)
_PISTA = re.compile(r"R\$|BRL|USD|\d[.,]\d\d\b|entrar|log ?in|deposit|wallet|carteira|saldo|sair", re.I)
_PAROU = re.compile(r"verification failed|verifying you are human|just a moment|verifica[çc][ãa]o de seguran[çc]a|403 forbidden|access denied|acesso negado", re.I)
_REDE = re.compile(r"net::ERR_\w+|Timeout", re.I)


def julga(d):
    """o que o topo da página mostra -> "logada" | "deslogada" | "?"."""
    if not d or _PAROU.search(d.get("corpo") or ""):
        return "?"
    fora = any(_FORA.match(b) for b in d.get("botoes") or ())
    dentro = any(_DENTRO.search(t) for t in d.get("topo") or ())
    return "?" if fora == dentro else "logada" if dentro else "deslogada"


def pista(d):
    """para o registro quando deu "?": o que parecia saldo/botão no topo (números trocados por 9), para ensinar a casa."""
    if _PAROU.search((d or {}).get("corpo") or ""):
        return "verificação de segurança"
    vs = dict.fromkeys(re.sub(r"\s+", " ", re.sub(r"\d", "9", x)) for x in [*(d or {}).get("botoes", ()), *(d or {}).get("topo", ())] if _PISTA.search(x) and "@" not in x)
    return " | ".join(list(vs)[:8]) or "nada no topo"


async def _olhar(page, url):
    """abre a página e lê até SEGUNDOS. Logada vale na hora; deslogada só se foi assim em todas as leituras da segunda metade."""
    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    vistos = []
    for _ in range(SEGUNDOS):
        await page.wait_for_timeout(1000)
        try:
            vistos.append(julga(await page.evaluate(JS)))
        except Exception:   # a página recarregou no meio da leitura
            vistos.append("?")
        if vistos[-1] == "logada":
            return "logada"
    fim = vistos[SEGUNDOS // 2:]
    return "deslogada" if fim and all(x == "deslogada" for x in fim) else "?"


def livre(A, k):
    """ninguém está usando essa conta (aposta, limpeza, janela do painel)?"""
    tr = A.TRAVAS.get(k)
    return not (tr and tr.locked()) and not (A.NAV.get(k) or {}).get("ocupado") and not (A.perfil(*k) / ".fechar").exists() and (k in A.NAV or not A._chrome_vivo(A.perfil(*k)))


async def conferir(A, cli, casa):
    k = (cli["id"], casa)
    if not livre(A, k) or any(n.get("ocupado") for n in A.NAV.values()):
        return "ocupada", ""
    tr = A.TRAVAS.setdefault(k, asyncio.Lock())
    esperam = lambda: getattr(tr, "_waiters", None) or (A.perfil(*k) / ".fechar").exists()   # uma aposta ou a janela do painel
    async with tr:
        ja_aberta = k in A.NAV
        try:   # (abrir o Chrome não se cancela no meio: ele ficaria solto, segurando o perfil)
            page = await A.pagina(cli, casa)
        except Exception as e:
            return "?", type(e).__name__
        A.NAV[k]["ocupado"] = True

        async def vai():
            r = await _olhar(page, URL[A.base(casa)])
            if r == "deslogada":   # confere outra vez, do zero, antes de incomodar o cliente
                r = await _olhar(page, URL[A.base(casa)])
            if r == "?":
                return r, pista(await page.evaluate(JS))
            return r, ""
        tk = asyncio.create_task(vai())
        fim = time.time() + 150
        try:
            while not tk.done():
                await asyncio.wait({tk}, timeout=0.3)
                if not tk.done() and (esperam() or time.time() > fim):   # quem espera passa na frente
                    return "ocupada", ""
            return tk.result()
        except Exception as e:
            m = _REDE.search(str(e))
            return ("nao_abriu", m.group(0)) if m else ("?", type(e).__name__)
        finally:
            if not tk.done():
                tk.cancel()
                await asyncio.wait({tk}, timeout=5)
            page._falhou = 0   # a falha daqui não tira tentativa da aposta (_goto_teimoso)
            if k in A.NAV:
                if not ja_aberta and not esperam():   # abri só para olhar
                    await A.fechar(k)
                else:
                    try:   # página em branco, como a faxina deixa (e para a aposta que espera não pegar um ERR_ABORTED da ida cancelada)
                        await page.goto("about:blank", timeout=5000)
                        A.NAV[k]["branco"] = True
                    except Exception:
                        pass
            if k in A.NAV:
                A.NAV[k].update(ocupado=False, uso=time.time())
