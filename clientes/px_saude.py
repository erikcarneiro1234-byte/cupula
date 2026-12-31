"""31/12/2026 (Bika, 1win 12:28 e 13:41): o proxy do cliente estava no ar, mas recusava a 1win por minutos (CONNECT 424), e a gente só
descobria quando a tip chegava. De 5 em 5 min o robô confere se o proxy de cada cliente chega nas casas ligadas dele (só abre e fecha a
conexão: não abre a página, não usa a conta). 4 falhas seguidas (~1,5 min) = avisa o cliente, no máximo uma vez a cada 6 h."""
import asyncio
import base64
import time
from urllib.parse import urlparse

CADA_S, REPETE_S, FALHAS, DE_NOVO_S = 300, 30, 4, 6 * 3600
NEUTRO = "www.gstatic.com"
avisado = {}   # (cliente, casa ou "*") -> quando


async def chega(px, host, espera=20):
    """o proxy abre conexão com o host? px = {"server", "username", "password"} -> True/False."""
    w = None
    try:
        up = urlparse(px["server"])
        r, w = await asyncio.wait_for(asyncio.open_connection(up.hostname, up.port), espera)
        aut = ""
        if px.get("username"):
            aut = "Proxy-Authorization: Basic " + base64.b64encode(f"{px['username']}:{px.get('password') or ''}".encode()).decode() + "\r\n"
        w.write(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n{aut}\r\n".encode())
        await w.drain()
        ln = await asyncio.wait_for(r.readline(), espera)
        return ln.split()[1:2] == [b"200"]
    except Exception:
        return False
    finally:
        if w:
            w.close()


async def caiu(px, host):
    """True só depois de FALHAS falhas seguidas."""
    for i in range(FALHAS):
        if i:
            await asyncio.sleep(REPETE_S)
        if await chega(px, host):
            return False
    return True


async def volta(alvos, avisar):
    """alvos = [(cliente, casa, px, host)]; avisar(cliente, casa ou "*") é chamado uma vez por episódio (6 h)."""
    async def um(cid, casa, px, host):
        if not str(px.get("server") or "").startswith("http://") or not await caiu(px, host):
            return
        k = (cid, casa if await chega(px, NEUTRO) else "*")   # "*" = o proxy inteiro está fora
        if time.time() - avisado.get(k, 0) < DE_NOVO_S:
            return
        avisado[k] = time.time()
        await avisar(*k)
    await asyncio.gather(*(um(*a) for a in {(a[0], a[1]): a for a in alvos}.values()))
