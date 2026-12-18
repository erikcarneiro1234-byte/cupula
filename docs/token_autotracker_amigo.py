"""Renovar o token do AutoTracker com 1 toque (o jeito que a gente faz). Só Python, sem instalar nada.

COMO FUNCIONA
  O AutoTracker não tem rota para renovar o token (ele vence em ~24 h). O token fica guardado no navegador quando você
  está logado no site (Local Storage, chave "jwt_token"). Um favorito do Chrome lê esse token e manda para este
  servidor, que testa e grava em autotracker_token.txt. O seu robô lê o token desse arquivo a cada chamada.

PASSO A PASSO
  1. Troque SENHA abaixo por uma senha longa e aleatória (ex.: 32 letras e números).
  2. Rode no seu servidor:  python3 token_autotracker_amigo.py   (porta 8765; ponha atrás de um https, ex.: Caddy/Nginx)
  3. Crie um favorito no Chrome. Nome: "Token AutoTracker". URL: o código abaixo NUMA LINHA SÓ, trocando
     SEU-SERVIDOR e SUA-SENHA:

javascript:(()=>{const t=localStorage.getItem('jwt_token')||localStorage.getItem('auth_token');if(!t){alert('Entre no AutoTracker primeiro');return}window.open('https://SEU-SERVIDOR/autotracker-token.html#SUA-SENHA.'+encodeURIComponent(t),'_blank')})()

  4. Todo dia: abra https://www.autotracker.app.br logado e toque no favorito. Abre uma aba dizendo até quando o token vale.

  - O token vai depois do "#": essa parte o navegador NÃO manda ao servidor na URL (não fica em log). A página pega o
    token dali, apaga da barra de endereço e manda por POST.
  - A senha impede que outra pessoa mande um token falso para o seu robô.

NO SEU ROBÔ
  token = open("autotracker_token.txt").read().strip()
  requests.get("https://api.autotracker.app.br/oportunidades", headers={"Authorization": f"Bearer {token}"})
"""
import base64
import datetime
import hmac
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

SENHA = "TROQUE-POR-UMA-SENHA-LONGA"
ARQ = "autotracker_token.txt"
PORTA = 8765

PAGINA = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Token AutoTracker</title><body style="font:18px sans-serif;padding:20px">Enviando...
<script>
var h = location.hash.slice(1); history.replaceState(null, '', location.pathname);
var i = h.indexOf('.');
fetch('/api/autotracker-token', {method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({chave: h.slice(0, i), token: decodeURIComponent(h.slice(i + 1))})})
 .then(r => r.json())
 .then(j => document.body.textContent = j.ok ? '✅ Token ok, vale até ' + j.vale_ate : '❌ Erro: ' + j.erro)
 .catch(e => document.body.textContent = '❌ Sem conexão com o servidor');
</script>"""


def validade(token):
    """Data em que o token vence (campo exp, dentro do próprio token)."""
    meio = token.split(".")[1]
    exp = json.loads(base64.urlsafe_b64decode(meio + "=" * (-len(meio) % 4)))["exp"]
    return datetime.datetime.fromtimestamp(exp, datetime.timezone.utc)


def receber(chave, token):
    if not hmac.compare_digest(str(chave), SENHA):
        time.sleep(2)  # senha errada: atrasa quem estiver tentando adivinhar
        return {"ok": False, "erro": "senha errada"}
    token = str(token or "").strip()
    if not token.startswith("eyJ") or token.count(".") != 2:
        return {"ok": False, "erro": "isso não parece um token"}
    try:  # testa numa rota leve antes de gravar
        r = requests.get("https://api.autotracker.app.br/oportunidades/superodds", timeout=20,
                         headers={"Authorization": f"Bearer {token}", "User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            return {"ok": False, "erro": f"o AutoTracker recusou o token (HTTP {r.status_code})"}
    except requests.RequestException as ex:
        return {"ok": False, "erro": f"não consegui testar ({type(ex).__name__})"}
    tmp = ARQ + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(token)
    os.chmod(tmp, 0o600)
    os.replace(tmp, ARQ)
    vence = validade(token).astimezone(datetime.timezone(datetime.timedelta(hours=-3)))
    return {"ok": True, "vale_ate": vence.strftime("%d/%m %H:%M")}


class Servidor(BaseHTTPRequestHandler):
    def _responder(self, codigo, corpo, tipo):
        dados = corpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if self.path.split("?")[0] == "/autotracker-token.html":
            return self._responder(200, PAGINA, "text/html; charset=utf-8")
        self._responder(404, "não achei", "text/plain; charset=utf-8")

    def do_POST(self):
        if self.path != "/api/autotracker-token":
            return self._responder(404, "{}", "application/json")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            p = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
            res = receber(p.get("chave"), p.get("token"))
        except Exception as ex:
            res = {"ok": False, "erro": type(ex).__name__}
        self._responder(200, json.dumps(res, ensure_ascii=False), "application/json; charset=utf-8")

    def log_message(self, *a):  # não grava as requisições no terminal
        pass


if __name__ == "__main__":
    print(f"Esperando o token em http://0.0.0.0:{PORTA}/autotracker-token.html")
    ThreadingHTTPServer(("0.0.0.0", PORTA), Servidor).serve_forever()
