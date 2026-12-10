"""Alarme de erro repetido (09/12/2026, melhoria 4): o bot avisa no privado AUTOMAÇÃO quando a MESMA parte dá erro várias
vezes seguidas — antes quem descobria era o dono (ex.: os 👍 do Águas parados 20 min por um TypeError).

Ligado no logging (cupula_servidor.py): todo log.error passa por aqui. Erro de site de fora (403, timeout, conexão) não
conta: não é coisa que a gente conserte, e eles repetem o dia todo.
"""
import collections
import logging
import re
import threading
import time

VEZES = 5  # erros iguais...
JANELA = 600  # ...em 10 min -> alarme
SILENCIO = 3600  # o mesmo alarme no máximo 1x por hora
IGNORAR = re.compile(r"\b(?:40[0-9]|429|50[0-9]) (?:Client|Server) Error|Timeout|timed out|ConnectionError|Connection "
                     r"(?:reset|aborted|refused)|RemoteDisconnected|Max retries|Name or service|Temporary failure|"
                     r"ReadTimeout|SSLError|FloodWait|Bad Gateway|Service Unavailable|Expecting value|JSONDecodeError|bloquead|\b40[0-9]\b|\b429\b|pausa at[ée]", re.I)


def _assinatura(msg):
    """'Águas 👍: TypeError: unhashable type' e o mesmo com outro número -> a mesma assinatura."""
    s = re.sub(r"\d+", "#", msg)
    s = re.sub(r"'[^']*'|\"[^\"]*\"", "'…'", s)
    return s[:90]


class Alarme(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self._vistos = collections.defaultdict(collections.deque)
        self._avisado = {}
        self._trava = threading.Lock()
        self._dentro = threading.local()

    def emit(self, record):
        if getattr(self._dentro, "sim", False):
            return  # erro ao mandar o próprio alarme: não entra em laço
        try:
            msg = record.getMessage()
        except Exception:
            return
        if IGNORAR.search(msg):
            return
        k, agora = _assinatura(msg), time.time()
        with self._trava:
            q = self._vistos[k]
            q.append(agora)
            while q and q[0] < agora - JANELA:
                q.popleft()
            if len(q) < VEZES or agora - self._avisado.get(k, 0) < SILENCIO:
                return
            self._avisado[k] = agora
            n = len(q)
        threading.Thread(target=self._mandar, args=(msg, n), daemon=True).start()

    def _mandar(self, msg, n):
        self._dentro.sim = True
        try:
            import html
            import privado
            privado.enviar(f"🚨 <b>Erro repetido no bot</b> ({n}x em {JANELA // 60} min)\n<code>{html.escape(msg[:500])}</code>\n"
                           "O Claude precisa olhar (mande isso para ele).", silencioso=False)
        except Exception:
            pass
        finally:
            self._dentro.sim = False


def ligar():
    raiz = logging.getLogger()
    if not any(isinstance(h, Alarme) for h in raiz.handlers):
        raiz.addHandler(Alarme())
