"""28/12: repassador local do proxy do dono (127.0.0.1:8899 -> CLOUDBET_PROXY com usuário/senha).
O Chrome da Betako (bk_nav.sh) não aceita senha no --proxy-server; aqui a senha vai no cabeçalho Proxy-Authorization.
Só escuta em 127.0.0.1."""
import asyncio
import base64
import sys

sys.path.insert(0, "/opt/robo")
from bot import proxy_1win  # noqa: E402

PX = proxy_1win()
HOST, PORTA = PX["server"].split("://")[1].rsplit(":", 1)
AUT = "Proxy-Authorization: Basic " + base64.b64encode(f"{PX['username']}:{PX['password']}".encode()).decode() + "\r\n"


async def _tubo(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


async def atender(cr, cw):
    try:
        cab = await asyncio.wait_for(cr.readuntil(b"\r\n\r\n"), 30)
    except Exception:
        cw.close()
        return
    linhas = cab.decode("latin-1").split("\r\n")
    linhas = [ln for ln in linhas if not ln.lower().startswith("proxy-authorization:")]
    novo = (linhas[0] + "\r\n" + AUT + "\r\n".join(linhas[1:])).encode("latin-1")
    try:
        ur, uw = await asyncio.wait_for(asyncio.open_connection(HOST, int(PORTA)), 30)
    except Exception:
        cw.close()
        return
    uw.write(novo)
    await uw.drain()
    await asyncio.gather(_tubo(cr, uw), _tubo(ur, cw))


async def main():
    srv = await asyncio.start_server(atender, "127.0.0.1", 8899)
    async with srv:
        await srv.serve_forever()


asyncio.run(main())
