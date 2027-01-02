"""30/12: clique de apostar da MyStake/CocoBet (robo/casas/cocobet.py + clientes/apostador._coco) contra um bilhete de mentira.
Não abre casa nenhuma. Uso: python testes/clientes_mystake_odd.py [chromium] [cocobet.py a testar]"""
import ast
import asyncio
import importlib.util
import re
import sys
import time
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQ = sys.argv[2] if len(sys.argv) > 2 else str(RAIZ / "robo" / "casas" / "cocobet.py")
sp = importlib.util.spec_from_file_location("cocobet", ARQ)
CB = importlib.util.module_from_spec(sp)
sp.loader.exec_module(CB)
FONTE = (RAIZ / "clientes" / "apostador.py").read_text(encoding="utf-8")
arv = ast.parse(FONTE)
arv.body = [n for n in arv.body if getattr(n, "name", None) in {"_mystake", "_coco", "_odd_ok", "_gs", "_max_da_casa", "_aceita_menos", "_sem_promo", "_so_a_tip", "_ve_bilhete", "_ate", "_ler_ate", "_fecha_promo"} or getattr(getattr(n, "targets", [None])[0], "id", None) in ("_RE_MAX", "BIL_ANT", "_JOGOS_BIL")]
ns = {"NAV": {}, "clicou": lambda: None, "nao_entrou": lambda: None, "functools": __import__("functools"), "math": __import__("math"), "re": re, "asyncio": asyncio, "time": time, "CB": CB, "BF": None, "Path": Path, "importlib": importlib, "ODD_MIN": 1.6, "ODD_ACIMA": 1.4,
      "SALDO_PAG": {}, "NOME": {}, "CP": types.SimpleNamespace(dolar=lambda: 5.0), "_r": lambda v: f"R$ {v:.2f}"}
exec(compile(arv, "apostador", "exec"), ns)
MS = ns["MS"] = ns["_mystake"]()

# casa: some = o botão some enquanto processa e o bilhete esvazia; muda = a casa pede para aceitar a odd nova uma vez;
# muda_some = depois de aceitar, o botão some e nada mais acontece; muda_entra = aceitar já põe a aposta;
# entrou_fica = o 1º clique já entrou (saldo caiu), mas o bilhete continua montado e pede para aceitar a odd
HTML = """<body style="margin:0"><div id=topo>R$ 220.00</div><div id=b style="position:absolute;left:1000px;width:300px">
<div>Minhas Apostas</div><div id=c><div>1</div><div>Kalev - Riga</div><div>2</div><div>Zelli - Burgos</div>
<input value=""><div>TOTAL</div><div>3.46</div><div>GANHOS</div><div>172.90 BRL</div><button id=ap onclick="ap_()">APOSTAR</button>
<div>LIMPAR</div>FIXO</div></div><script>window.n=0;const modo="MODO";let mudou=0;
function fim(){c.innerHTML='<div>Nenhuma aposta selecionada</div>';topo.innerText='R$ 170.00'}
function ap_(){n++;if(modo=='some'||modo=='some_aviso'||mudou){ap.remove();setTimeout(fim,1500);if(modo=='some_aviso')c.insertAdjacentHTML('beforeend','<div><span>Aceitar Alterações</span></div>');return}
ap.disabled=true;const a=document.createElement('button');a.innerText='Aceitar Alterações';ap.after(a);
if(modo=='entrou_fica')topo.innerText='R$ 170.00';
a.onclick=()=>{a.remove();if(modo=='muda_entra'){fim();return}if(modo=='muda_some'){ap.remove();return}mudou=1;ap.disabled=false}}</script>"""
FIXO = "<div><span onclick='window.mexeu=1'>Aceitar alterações de odds</span></div>"


async def abrir(b, M, modo, fixo):
    pg = await b.new_page(viewport={"width": 1600, "height": 900})
    r = {"TOTAL": "Total de cotas", "GANHOS": "Possíveis ganhos", "APOSTAR": "Apostar", "LIMPAR": "Limpar Betslip"} if M is MS else \
        {"TOTAL": "Probabilidades Totais", "GANHOS": "Ganhos Possíveis", "APOSTAR": "Fazer Aposta", "LIMPAR": "Limpar Boletim"}
    h = HTML.replace("MODO", modo).replace("FIXO", FIXO if fixo else "")
    for k, v in r.items():
        h = h.replace(k, v)
    await pg.set_content(h)
    return pg


async def caso(b, nome, M, modo, fixo, quer_ok, quer_txt, cliques):
    pg = await abrir(b, M, modo, fixo)
    try:
        ok, msg = await M.apostar(pg, 3.39)
    except Exception as e:
        ok, msg = None, repr(e)
    n, mexeu = await pg.evaluate("[window.n, !!window.mexeu]")
    certo = ok is quer_ok and quer_txt in msg and n == cliques and not mexeu
    print("ok  " if certo else "ERRO", nome, "->", ok, msg, "| cliques:", n, "| mexeu na opção:", mexeu, flush=True)
    await pg.close()
    return certo


async def caso_coco(b, nome, saldos, quer_ok, quer, nao):
    """o _coco inteiro, com o clique sem confirmação e o saldo lido (ou não) depois."""
    pg = await b.new_page()
    M = types.SimpleNamespace(BASE="https://x/br/sportsbook/prematch/match/", ULT_ODD=[None])

    async def f(v):
        return v
    seq = iter(saldos)
    M.montar = lambda p, s: f((True, "", 3.46))
    M.saldo = lambda p: f(next(seq, None))
    M.por_valor = lambda p, v: f(True)
    M.texto_slip = lambda p: f("Possíveis ganhos\n173.00 BRL")
    M.limpar = lambda p: f(True)
    M.apostar = lambda p, m: f((False, "a odd mudou para 3.46 e não consegui aceitar (RuntimeError) — NÃO apostei"))
    falso = types.SimpleNamespace(evaluate=pg.evaluate, wait_for_timeout=lambda ms: f(None), reload=lambda **k: f(None), goto=lambda *a, **k: f(None))
    esp = dict(ns, MS=M)
    exec(compile(arv, "apostador", "exec"), esp)
    esp["MS"] = M
    ok, msg, *_ = await esp["_coco"](falso, "mystake", {"sels": [("1", "2"), ("3", "4")], "n_sel": 2, "odd": 3.46}, 50.0, True, 3.39)
    certo = ok is quer_ok and quer in msg and (not nao or nao not in msg)
    print("ok  " if certo else "ERRO", nome, "->", ok, msg, flush=True)
    await pg.close()
    return certo


async def caso_mudou(b, nome, saldos, quer_ok, quer, apostas, botao=False, avisa=True):
    """01/01 (CocoBet 15:04/20:20): "Odds Changed" com a odd velha, ou o botão some -> saldo igual: monta de novo UMA vez."""
    async def f(v=None):
        return v
    seq, n, atual, odds = iter(saldos), [0], [0], iter([4.01, 3.99, 3.99])
    M = types.SimpleNamespace(BASE="https://x/br/sportsbook/prematch/match/", ULT_ODD=[None])

    async def montar(p, s):
        atual[0] = next(odds)
        return True, "", atual[0]

    async def texto(p):
        return f"Possíveis ganhos\n{atual[0] * 50:.2f} BRL" + ("\nOdds Changed" if avisa and n[0] == 1 else "")

    async def apostar(p, m):
        n[0] += 1
        if n[0] == 1:
            if botao:
                raise RuntimeError("botão Fazer Aposta não está visível/clicável na CocoBet — NÃO apostei")
            await M.texto_slip(p)
            return False, "cliquei em Fazer Aposta mas a CocoBet não confirmou. CONFIRA NA CASA (contei como feita)."
        return True, "aposta aceita"
    M.montar, M.texto_slip, M.apostar = montar, texto, apostar
    M.saldo, M.por_valor, M.limpar = (lambda p: f(next(seq, None))), (lambda p, v: f(True)), (lambda p: f(True))
    esp = dict(ns)
    exec(compile(arv, "apostador", "exec"), esp)
    esp["CB"] = esp["_sem_promo"](M)
    falso = types.SimpleNamespace(evaluate=lambda *a: f("R$ 220.00"), wait_for_timeout=lambda ms: f(), reload=lambda **k: f(), goto=lambda *a, **k: f(), url="x")
    ok, msg, odd, _ = await esp["_coco"](falso, "cocobet", {"sels": [("1", "2"), ("3", "4")], "n_sel": 2, "odd": 4.01}, 50.0, True, 3.9)
    certo = ok is quer_ok and quer in msg and n[0] == apostas
    print("ok  " if certo else "ERRO", nome, "->", ok, msg, odd, "| idas:", n[0], flush=True)
    return certo


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        rs = list(await asyncio.gather(
            caso_mudou(b, "CocoBet, Odds Changed com a odd velha, saldo igual: monta de novo", [220, 220, 220], True, "aceita", 2),
            caso_mudou(b, "CocoBet, botão de apostar sumiu, saldo igual: monta de novo", [220, 220, 220], True, "aceita", 2, botao=True),
            caso_mudou(b, "CocoBet, Odds Changed mas o saldo caiu: entrou, não repete", [220, 170], True, "a casa aceitou", 1),
            caso_mudou(b, "CocoBet, não confirmou e o saldo não abre: não repete", [220], False, "CONFIRA NA CASA", 1),
            caso_mudou(b, "CocoBet, botão sumiu e o saldo não abre: não repete", [220], False, "CONFIRA NA CASA", 1, botao=True),
            caso_mudou(b, "CocoBet, não confirmou sem aviso de odd: como antes", [220, 220], False, "NÃO aceitou", 1, avisa=False),
            caso_mudou(b, "CocoBet, saldo cai só na 2ª ida: não aposta de novo", [220, 220, 170], False, "saldo caiu depois", 1),
            caso(b, "MyStake, opção fixa no bilhete (Bika 13:10)", MS, "some", True, True, "esvaziou", 1),
            caso(b, "MyStake, odd mudou de verdade + opção fixa", MS, "muda", True, True, "esvaziou", 2),
            caso(b, "MyStake, odd mudou, sem opção fixa", MS, "muda", False, True, "esvaziou", 2),
            caso(b, "CocoBet, odd mudou (como antes)", CB, "muda", False, True, "esvaziou", 2),
            caso(b, "aviso aparece enquanto processa, odd igual (Bika 14:10)", MS, "some_aviso", False, True, "esvaziou", 1),
            caso(b, "CocoBet, normal", CB, "some", False, True, "esvaziou", 1),
            caso(b, "aceitar já apostou: não clica de novo", MS, "muda_entra", False, True, "esvaziou", 1),
            caso(b, "1º clique entrou e o bilhete ficou: não aposta 2x", MS, "entrou_fica", False, False, "não cliquei de novo", 1),
            caso(b, "botão sumiu depois de aceitar", MS, "muda_some", False, False, "CONFIRA NA CASA", 1),
            caso_coco(b, "saldo caiu = entrou", [220.0, 170.0], True, "aceitou (saldo 170.00)", None),
            caso_coco(b, "saldo igual = não entrou", [220.0] * 4, False, "NÃO aceitou", "pode ter entrado"),
            caso_coco(b, "saldo não lido = CONFIRA", [220.0], False, "CONFIRA NA CASA (pode ter entrado)", "NÃO apostei")))
        await b.close()
    print(f"{sum(rs)} de {len(rs)}")
    sys.exit(0 if all(rs) else 1)

asyncio.run(main())
