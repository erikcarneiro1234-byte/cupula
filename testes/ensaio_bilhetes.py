"""31/12 (Victor: cada erro estava sendo descoberto com dinheiro do cliente): ENSAIO — monta o bilhete das tips recentes nas casas de verdade e
para antes do botão de apostar. Navegador novo e vazio (nenhuma conta aberta, nenhum perfil de cliente), real=False, e clicou() trava se alguém
tentar passar disso. Não grava em clientes.db, não manda mensagem.
Uso no servidor dos clientes: CLIENTES_PASTA=/tmp/s/ensaio nice -n 15 /opt/venv/bin/python ensaio_bilhetes.py [pasta do apostador.py] [por casa] [horas]"""
import asyncio, json, os, re, sys, time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

PASTA = Path(os.environ.get("CLIENTES_PASTA", ""))
if not str(PASTA).startswith("/tmp/"):
    sys.exit("CLIENTES_PASTA precisa ser uma pasta em /tmp (nunca a dos clientes)")
PASTA.mkdir(parents=True, exist_ok=True)
COD = sys.argv[1] if len(sys.argv) > 1 else "/opt/clientes"
POR_CASA, HORAS = int(sys.argv[2]) if len(sys.argv) > 2 else 4, float(sys.argv[3]) if len(sys.argv) > 3 else 48
SO = set(sys.argv[4].split(",")) if len(sys.argv) > 4 else None
sys.path[:0] = [COD, "/opt/clientes"]
import apostador as A   # noqa: E402


def _nunca():
    raise SystemExit("ENSAIO: o código tentou clicar em apostar — parei tudo")


A.clicou = _nunca
FORA = re.compile(r"linha .*(?:não está mais|saiu)|saiu da|suspensa|não achei o jogo|jogo (?:já )?começou|não está mais|encerrad|odd (?:caiu|abaixo)|A odd|outra linha", re.I)
LOGIN = re.compile(r"não está logada|logad|saldo|entrar", re.I)
CF = re.compile(r"403|cloudflare|verifica|recusou a entrada|ERR_", re.I)


def tipo(pick):
    p = (pick or "").lower()
    for n, rx in (("múltipla", r" \+ .* \+ |criar aposta"), ("jogador", r"rebote|assist|pontos? .*(?:mais|menos)|(?:mais|menos).*(?:pts|pontos|rebotes|assist|chutes|finaliz|desarme|passes)|marcar|3pt|cestas"),
                  ("escanteios/cartões", r"escante|cart[ãa]o|cart[õo]es"), ("handicap", r"handicap|[+-]\d"), ("total", r"mais de|menos de|over|under"), ("vencedor", r"")):
        if re.search(rx, p):
            return n


async def main():
    posts = json.loads(Path("/opt/cupula/peixe_posts.json").read_text(encoding="utf-8"))
    fila, vistos = defaultdict(list), set()
    for p in sorted(posts.values(), key=lambda p: str(p.get("data")), reverse=True):
        try:
            if time.time() - datetime.fromisoformat(str(p["data"]).replace("Z", "+00:00")).timestamp() > HORAS * 3600:
                break
            cands, _ = A.candidatos(p.get("texto") or "")
        except Exception:
            continue
        for casa, t in cands:
            tp, ch = tipo(t.get("pick")), (casa, t.get("jogo"), t.get("pick"))
            if ch in vistos or (SO and casa not in SO):
                continue
            vistos.add(ch)
            fila[casa].append((sum(x[1] == tp for x in fila[casa]), tp, t))   # 1 de cada tipo antes de repetir tipo
    res = []
    for casa, ls in sorted(fila.items()):
        A.perfil(0, casa).mkdir(parents=True, exist_ok=True)
        feitos = 0
        for _, tp, t in sorted(ls, key=lambda x: x[0])[:POR_CASA * 4]:
            if feitos >= POR_CASA:
                break
            t = dict(t, justa=1.01)   # aqui interessa montar o bilhete, não a odd
            ini = time.time()
            try:
                ok, msg, odd, _ = await A.executar({"id": 0}, casa, t, 20.0, False)
            except Exception as e:
                ok, msg = False, f"exceção {type(e).__name__}: {str(e)[:160]}"
            c = "MONTOU" if ok else "não existe mais" if FORA.search(msg) else "casa barrou" if CF.search(msg) else "só com login" if LOGIN.search(msg) else "FALHOU"
            feitos += c != "não existe mais"
            res.append((casa, tp, c))
            print(f"{c} | {casa} | {tp} | {str(t.get('jogo'))[:45]} | {str(t.get('pick'))[:55]} | {time.time() - ini:.0f}s | {str(msg)[:170]!r}", flush=True)
            if c == "casa barrou":
                break
        await A.fechar((0, casa))
    print("RESUMO", json.dumps({casa: dict(Counter(c for k, _, c in res if k == casa)) for casa in sorted(fila)}, ensure_ascii=False), flush=True)
    os._exit(0)

asyncio.run(main())
