"""31/12 (Soler, MyStake): janela "Presente Recebido" por cima da página. Página de mentira com as posições da foto (1920x1080). Não abre casa.
Uso: python testes/clientes_janela_promo.py [chromium]"""
import ast, asyncio, importlib.util, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sp = importlib.util.spec_from_file_location("cocobet", RAIZ / "robo/casas/cocobet.py")
CB = importlib.util.module_from_spec(sp); sp.loader.exec_module(CB)
LIMPAR0 = CB.limpar
arv = ast.parse((RAIZ / "clientes/apostador.py").read_text(encoding="utf-8"))
arv.body = [x for x in arv.body if getattr(x, "name", "") in ("_mystake", "_fecha_promo", "_sem_promo") or getattr(getattr(x, "targets", [None])[0], "id", "") in ("JS_PROMO", "MS")]
ns = {"re": re, "CB": CB, "Path": Path, "importlib": importlib}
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
        await b.close()
    sys.exit(1 if falhas else 0)

asyncio.run(main())
