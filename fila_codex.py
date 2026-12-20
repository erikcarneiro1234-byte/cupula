"""20/12/2026 (dono: "pode montar a leitura dos prints com o Codex"): prints em dúvida lidos pelo Codex CLI do PC do dono
(assinatura do ChatGPT, sem gastar créditos da API do Claude).

O servidor não alcança o PC; é o PC que vem buscar: o codex_leitor.py (no PC) abre um ssh com `fila_codex.py vigiar`,
que fica mandando os pedidos novos (uma linha JSON cada) e marca o PC como ligado. A resposta volta por
`fila_codex.py responder ID` (JSON no stdin). Quem pede (track_print) espera até `prazo` segundos; PC desligado ou sem
resposta = None (quem chamou segue com o Sonnet, como antes).
"""
import base64
import json
import os
import secrets
import sys
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "fila_codex"
VIVO = PASTA / ".vivo"
ONLINE_S = 20  # o vigia marca a cada ~1 s; sem sinal há 20 s = PC fora


def _pasta():
    PASTA.mkdir(exist_ok=True)
    try:
        os.chmod(PASTA, 0o777)
    except OSError:
        pass


def online():
    try:
        return time.time() - VIVO.stat().st_mtime < ONLINE_S
    except OSError:
        return False


def ler(imagem, sistema, pergunta, prazo=60):
    """JSON (dict) lido pelo Codex, ou None (PC fora, demorou ou resposta ruim)."""
    if not online() or not imagem:
        return None
    _pasta()
    i = f"{int(time.time())}-{secrets.token_hex(4)}"
    mime = "png" if imagem[1:4] == b"PNG" else "webp" if imagem[8:12] == b"WEBP" else "jpg"
    pedido = PASTA / f"{i}.pedido.json"
    resp = PASTA / f"{i}.resp.json"
    tmp = PASTA / f"{i}.tmp"
    tmp.write_text(json.dumps({"id": i, "sistema": sistema, "pergunta": pergunta, "ext": mime,
                               "img": base64.standard_b64encode(imagem).decode()}), encoding="utf-8")
    tmp.replace(pedido)
    fim = time.time() + prazo
    try:
        while time.time() < fim:
            if resp.exists():
                try:
                    x = json.loads(resp.read_text(encoding="utf-8"))
                except ValueError:
                    time.sleep(0.3)
                    continue
                return x if isinstance(x, dict) and x else None
            time.sleep(0.3)
        return None
    finally:
        for f in (pedido, resp):
            try:
                f.unlink()
            except OSError:
                pass


def _vigiar():
    """Roda pelo ssh do PC: imprime cada pedido novo uma vez e marca o PC como ligado."""
    _pasta()
    vistos = set()
    while True:
        VIVO.touch()
        for f in sorted(PASTA.glob("*.pedido.json")):
            if f.name in vistos:
                continue
            try:
                txt = f.read_text(encoding="utf-8")
                json.loads(txt)
            except (OSError, ValueError):
                continue
            vistos.add(f.name)
            sys.stdout.write(txt.replace("\n", " ") + "\n")
            sys.stdout.flush()  # ssh caiu: BrokenPipeError encerra
        vistos = {n for n in vistos if (PASTA / n).exists()}
        time.sleep(1)


def _responder(i):
    if not all(c.isalnum() or c == "-" for c in i):
        sys.exit("id inválido")
    x = json.loads(sys.stdin.read() or "{}")
    if not (PASTA / f"{i}.pedido.json").exists():
        return  # quem pediu já desistiu
    tmp = PASTA / f"{i}.rtmp"
    tmp.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    tmp.replace(PASTA / f"{i}.resp.json")


if __name__ == "__main__":
    if sys.argv[1:2] == ["vigiar"]:
        try:
            _vigiar()
        except (BrokenPipeError, KeyboardInterrupt):
            pass
    elif sys.argv[1:2] == ["responder"] and len(sys.argv) > 2:
        _responder(sys.argv[2])
    else:
        sys.exit("uso: fila_codex.py vigiar | responder ID")
