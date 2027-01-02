"""31/12 (Soler, MyStake): janela "Presente Recebido" por cima da página. Página de mentira com as posições da foto (1920x1080). Não abre casa.
Uso: python testes/clientes_janela_promo.py [chromium]"""
import ast, asyncio, contextvars, importlib.util, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sp = importlib.util.spec_from_file_location("cocobet", RAIZ / "robo/casas/cocobet.py")
CB = importlib.util.module_from_spec(sp); sp.loader.exec_module(CB)
LIMPAR0 = CB.limpar
arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
arv.body = [x for x in arv.body if getattr(x, "name", "") in ("_mystake", "_fecha_promo", "_sem_promo", "_so_a_tip", "_ve_bilhete", "_ate", "_ler_ate", "vigia_janelas", "_vigiar") or getattr(getattr(x, "targets", [None])[0], "id", "") in ("JS_PROMO", "JS_FECHAR", "MS", "BIL_ANT", "_JOGOS_BIL")]
NAV, CLIQUE = {}, contextvars.ContextVar("clique", default=None)
ns = {"asyncio": asyncio, "NAV": NAV, "CLIQUE": CLIQUE, "re": re, "CB": CB, "Path": Path, "importlib": importlib}
exec(compile(arv, "apostador", "exec"), ns)
MS = ns["MS"]

BILHETE = """<div style="position:absolute;left:%dpx;top:%dpx;width:330px;height:700px"><div>Minhas Apostas</div><div id=c><div>1</div><div>Portland - Edmonton</div><div>2</div>
<div>Cardiff - Guildford</div><input placeholder=Quantia><div>Total de cotas</div><div>4.96</div><button onclick="ap=1">Apostar</button><div onclick="c.innerHTML='Nenhuma aposta selecionada'">Limpar Betslip</div></div></div>"""
JANELA = """<div id=v style="position:fixed;inset:0;background:#000a"><div style="position:absolute;left:604px;top:291px;width:713px;height:499px;background:#234">
%s<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p><div style="width:300px;height:200px;margin:auto"><p>Mythology Zeus</p><button onclick="jogou=1">Jogar Jogo</button></div><a href="/jogos">Ver todos os Jogos</a></div></div>"""
X = {"svg": '<svg onclick="v.remove()" style="position:absolute;left:666px;top:28px" width=20 height=20><path d="M0 0L20 20"/></svg>',
     "botao": '<button class="modal-close" aria-label="Fechar" onclick="v.remove()" style="position:absolute;left:660px;top:22px;width:32px;height:32px"><i>×</i></button>', "nada": ""}
falhas = 0


def ok(nome, c, extra=""):
    global falhas
    falhas += not c
    print("ok  " if c else "ERRO", nome, extra if not c else "", flush=True)


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))

        async def abre(x, quadro=False, promo=JANELA):
            pg = await b.new_page(viewport={"width": 1920, "height": 1080})
            js = "<script>window.ap=0;window.jogou=0</script>"
            jan = promo % X[x] if x else ""
            if quadro:   # o bilhete num iframe e a janela na página de fora
                await pg.set_content(f"<body style='margin:0'><iframe style='position:absolute;left:0;top:0;width:1910px;height:1070px;border:0'></iframe>{jan}{js}")
                await pg.frames[1].set_content("<body>" + BILHETE % (1572, 190) + js)
            else:
                await pg.set_content("<body>" + BILHETE % (1572, 190) + jan + js)
            return pg
        estado = lambda pg: pg.evaluate("[!!document.getElementById('v'), jogou]")

        pg = await abre("svg")
        ok("sem o conserto a janela trava o limpar (como na foto)", await LIMPAR0(pg) is not None and (await estado(pg))[0])
        for x, q in (("svg", False), ("botao", False), ("svg", True), ("botao", True)):
            pg = await abre(x, q)
            r = await MS.limpar(pg)
            ok(f"fecha no × ({x}, iframe={q}) e limpa", r and await estado(pg) == [False, 0], (r, await estado(pg)))
            pg = await abre(x, q)
            r = await MS.por_valor(pg, 10)
            ok(f"escreve o valor ({x}, iframe={q})", r and await estado(pg) == [False, 0], (r, await estado(pg)))
        pg = await abre("nada")
        ok("sem × na janela: não clica em nada dela", await ns["_fecha_promo"](pg) is False and await estado(pg) == [True, 0])
        pg = await abre(None)
        ok("sem janela: não mexe em nada", await ns["_fecha_promo"](pg) is False and await MS.por_valor(pg, 10) and await pg.evaluate("ap") == 0)
        pg = await abre("botao", promo=JANELA.replace("Presente Recebido 20 freespins", "Digite o código enviado").replace("Jogar Jogo", "Confirmar"))
        ok("outra janela (código, aviso): deixa como está", await ns["_fecha_promo"](pg) is False and (await estado(pg))[0])
        # 01/01: a MyStake trocou a promoção e a CopaWin abriu a roleta (textos das fotos)
        novo = JANELA.replace("<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p>", "<h2>Parabéns, Fulano</h2><p>Sport Reload Bonus 35%% up to 350€/$</p><p>R$70</p><p>O bônus está pronto para ser ativado</p>") \
            .replace("Mythology Zeus", "").replace("Jogar Jogo", "Acesse a página de bônus").replace('<a href="/jogos">Ver todos os Jogos</a>', "")
        roleta = JANELA.replace("<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p>", "<h2>Giro Grátis Diário</h2>").replace("Mythology Zeus", "").replace("Jogar Jogo", "Girar").replace("Ver todos os Jogos", "Regras")
        virada = JANELA.replace("<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p>", "<p>Comece 2027 com até 200 giros! Oferta da virada até domingo</p>").replace("Mythology Zeus", "").replace("Jogar Jogo", "RESGATAR CUPOM").replace("Ver todos os Jogos", "Agora não")
        for nome, j in (("virada (Jogou)", virada), ("bônus 35%", novo), ("roleta diária", roleta)):
            for q in (False, True):
                pg = await abre("svg", q, j)
                r = await MS.por_valor(pg, 10)
                ok(f"{nome} (iframe={q}): fecha no × e escreve o valor", r and await estado(pg) == [False, 0], (r, await estado(pg)))
        for nome, texto in (("limite de depósito com a palavra bônus", "Seu limite mudou. Sem bônus"), ("verificação", "Verificação de conta: ganhe bônus"), ("aviso desconhecido", "Manutenção às 15h de fulano@x.com")):
            pg = await abre("botao", promo=JANELA.replace("<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p>", f"<p>{texto}</p>").replace("Jogar Jogo", "Ok").replace("Ver todos os Jogos", ""))
            ok(f"{nome}: não toca", await ns["_fecha_promo"](pg) is False and (await estado(pg))[0])
        pg = await abre(None)   # coluna dos jogos com banner de bônus e uma estrela no canto
        await pg.evaluate("""() => document.body.insertAdjacentHTML('beforeend', '<div style="position:absolute;left:500px;top:100px;width:900px;height:900px">Bônus de boas-vindas<button class="close" onclick="window.mexeu=1" style="position:absolute;left:860px;top:20px;width:20px;height:20px">×</button></div>')""")
        ok("coluna de jogos que fala em bônus: não toca", await ns["_fecha_promo"](pg) is False and not await pg.evaluate("!!window.mexeu"))
        # 01/01: vigia em todas as casas, junto com a aposta
        async def vigia(j, x="svg", clicou=False, ocupado=True, quadro=False):
            pg = await abre(x, quadro, j)
            CLIQUE.set({"c": clicou})
            NAV[(4, "jogou")] = dict(NAV.get((4, "jogou")) or {}, page=pg, ocupado=ocupado)
            ns["_vigiar"](pg, (4, "jogou"))
            return pg
        recibo = JANELA.replace("<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p>", "<p>Parabéns! Aposta realizada com sucesso</p>").replace("Jogar Jogo", "Ok").replace("Ver todos os Jogos", "")
        superodd = JANELA.replace("<h2>Parabéns</h2><p>Presente Recebido 20 freespins</p>", "<p>Promoção do dia: Flamengo vence</p>").replace("Jogar Jogo", "2.10").replace("Ver todos os Jogos", "")
        for nome, j, k, fecha in (("vigia: fecha sozinho (svg)", novo, {}, True), ("vigia: fecha sozinho (botão, iframe)", roleta, {"x": "botao", "quadro": True}, True),
                                  ("vigia: depois do clique em apostar não toca", novo, {"clicou": True}, False), ("vigia: aposta acabou, não toca", novo, {"ocupado": False}, False),
                                  ("vigia: recibo da aposta fica", recibo, {"x": "botao"}, False), ("vigia: janela com a odd fica", superodd, {"x": "botao"}, False)):
            pg = await vigia(j, **k)
            await asyncio.sleep(2.2)
            e = await estado(pg)
            ok(nome, e == [not fecha, 0], e)
        await vigia(novo); um = NAV[(4, "jogou")]["vj"]
        await vigia(novo, clicou=True); await asyncio.sleep(0)
        ok("aposta nova para o vigia da anterior", um.cancelled() or um.done())
        NAV[(4, "jogou")]["vj"].cancel()
        await b.close()
    sys.exit(1 if falhas else 0)

asyncio.run(main())
