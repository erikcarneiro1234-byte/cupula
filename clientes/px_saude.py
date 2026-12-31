"""31/12/2026 (Bika, 1win 12:28 e 13:41): o proxy do cliente estava no ar, mas recusava a 1win por minutos (CONNECT 424), e a gente só
descobria quando a tip chegava. De 5 em 5 min o robô confere se o proxy de cada cliente chega nas casas ligadas dele (só abre e fecha a
conexão segura: não abre a página, não usa a conta). 4 falhas seguidas (~1,5 min) = avisa o cliente, no máximo uma vez a cada 6 h."""
import asyncio
import base64
import ssl
import time
from urllib.parse import urlparse

CADA_S, REPETE_S, FALHAS, DE_NOVO_S = 300, 30, 4, 6 * 3600
NEUTRO = "www.gstatic.com"
avisado = {}   # (cliente, casa ou "*") -> quando


contexto = ssl.create_default_context   # o teste troca


async def _direto(host, espera):
    """o certificado do site é aceito sem proxy? Se nem assim for, o defeito é do site (ou desta máquina), não do proxy."""
    w = None
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(host, 443, ssl=contexto()), espera)
        return True
    except Exception:
        return False
    finally:
        if w:
            w.close()


async def _tls(r, w, host):
    """31/12 17:35 (Bika): o proxy respondia 200 e derrubava a conexão logo depois. Só vale se o aperto de mão do site completar.
    Confere o certificado: o filtro do proxy (Cisco Umbrella, 31/12 18:14) troca o site por uma página dele."""
    ctx = contexto()
    ent, sai = ssl.MemoryBIO(), ssl.MemoryBIO()
    o = ctx.wrap_bio(ent, sai, server_hostname=host)
    while True:
        try:
            o.do_handshake()
            return True
        except ssl.SSLWantReadError:
            pass
        if sai.pending:
            w.write(sai.read())
            await w.drain()
        b = await r.read(16384)
        if not b:
            return False
        ent.write(b)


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
        if ln.split()[1:2] != [b"200"]:
            return False
        while (await asyncio.wait_for(r.readline(), espera)).strip():   # resto do cabeçalho
            pass
        return await asyncio.wait_for(_tls(r, w, host), espera)
    except ssl.SSLCertVerificationError:
        return not await _direto(host, espera)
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
