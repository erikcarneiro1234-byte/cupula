"""Feed de odds em tempo real da Golazo/4casters (24/12/2026, dono: "pode montar, começa só pela leitura e vamos testando").

Conecta no WebSocket wss://streaming-api.4casters.io/ com a mesma chave da API (GOLAZO_API_KEY do .env), assina tudo
("all") e guarda o livro de ofertas em memória. A cada 15 s grava golazo_feed.json:
  jogos: {gameID: jogo}; lados: {chave: {"side", "niveis": [{odds (americana), volume}], "t"}}
  stats: mensagens por tipo, última mensagem, conexões.
Por enquanto SÓ LEITURA (nada aposta por aqui). Serviço systemd cupula-gzfeed.
"""
import asyncio
import json
import logging
import os
import time
from pathlib import Path

import websockets
from dotenv import load_dotenv

PASTA = Path(__file__).resolve().parent
ARQ = PASTA / "golazo_feed.json"
URL = "wss://streaming-api.4casters.io/"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("gzfeed")

jogos, lados = {}, {}
stats = {"msgs": {}, "conexoes": 0, "ultima": 0.0, "inicio": time.time(), "ultimo_erro": None, "connectionId": None}
resume = {"token": None}


def chave_lado(s):
    t = s.get("type")
    partes = [s.get("gameID"), t]
    if "market" in s:   # 1x2 e outright: o corredor vem em market (+ yes/no)
        partes += [s.get("market"), s.get("side")]
    if t != "moneyline1x2":
        partes.append(s.get("participantID") or "")
        if "OU" in s or "total" in s:
            partes += [s.get("OU"), s.get("total")]
        if "spread" in s:
            partes.append(s.get("spread"))
    return "|".join(str(p) for p in partes)


def aplicar_snapshot(p, completo):
    if completo:   # snapshot completo da assinatura: troca tudo
        jogos.clear()
        lados.clear()
    agora = time.time()
    for g in p.get("games") or []:
        jg = g.get("game") or {}
        if jg.get("id"):
            jogos[jg["id"]] = {**jg, "mainLines": g.get("mainLines"), "t": agora}
    for sd in p.get("sides") or []:
        s = sd.get("side") or {}
        lados[chave_lado(s)] = {"side": s, "niveis": sd.get("priceLevels") or [], "t": agora}


mudou = {}   # gameID -> hora da última mudança de preço (golazo_feed_mudou.json, lido pela aposta automática)
ARQ_MUDOU = PASTA / "golazo_feed_mudou.json"


def tratar(tipo, p):
    stats["msgs"][tipo] = stats["msgs"].get(tipo, 0) + 1
    stats["ultima"] = time.time()
    if isinstance(p, dict) and p.get("resumeToken"):
        resume["token"] = p["resumeToken"]
    if tipo == "hello":
        stats["connectionId"] = (p or {}).get("connectionId")
        log.info(f"conectado ({stats['connectionId']})")
    elif tipo in ("snapshot-subscribed", "snapshot"):
        completo = not ((p.get("scope") or {}).get("resumeToken"))
        aplicar_snapshot(p, completo)
        log.info(f"{tipo}: {len(p.get('games') or [])} jogos, {len(p.get('sides') or [])} lados (completo={completo})")
    elif tipo == "sideUpdate":
        s = p.get("side") or {}
        k = chave_lado(s)
        if s.get("gameID"):
            mudou[s["gameID"]] = time.time()
        if p.get("priceLevels"):
            lados[k] = {"side": s, "niveis": p["priceLevels"], "t": time.time()}
        else:
            lados.pop(k, None)
        g = jogos.get(s.get("gameID"))
        if g is not None and p.get("mainLines") is not None:
            g["mainLines"] = p["mainLines"]
    elif tipo == "gameUpdate":
        jg = p.get("game") or {}
        if jg.get("id"):
            jogos[jg["id"]] = {**jogos.get(jg["id"], {}), **jg, "mainLines": p.get("mainLines"), "t": time.time()}
    elif tipo in ("error", "subscribeFailed"):
        stats["ultimo_erro"] = [tipo, p, time.time()]
        log.info(f"{tipo}: {p}")


def gravar():
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps({"atualizado": time.time(), "stats": stats, "jogos": jogos, "lados": lados},
                              ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ARQ)


async def gravador():
    n = 0
    while True:
        await asyncio.sleep(3)
        n += 1
        try:
            corte = time.time() - 4 * 3600
            for k in [k for k, v in mudou.items() if v < corte]:
                mudou.pop(k, None)
            tmp = ARQ_MUDOU.with_suffix(".tmp")
            tmp.write_text(json.dumps({"atualizado": time.time(), "ultima_msg": stats["ultima"], "jogos": mudou}),
                           encoding="utf-8")
            os.replace(tmp, ARQ_MUDOU)
            if n % 5 == 0:
                gravar()
        except Exception as e:
            log.info(f"gravar: {e!r}")


async def conectar():
    load_dotenv(PASTA / ".env")
    chave = os.getenv("GOLAZO_API_KEY", "").strip()
    espera = 5
    while True:
        try:
            async with websockets.connect(URL, additional_headers={"Authorization": chave}, max_size=None,
                                          open_timeout=30) as ws:
                stats["conexoes"] += 1
                espera = 5
                cmd = {"scope": "all"}
                if resume["token"]:
                    cmd["resumeToken"] = resume["token"]
                await ws.send(json.dumps(["priceFeedSubscribe", cmd]))
                async for bruto in ws:
                    try:
                        tipo, p = json.loads(bruto)
                    except Exception:
                        continue
                    tratar(tipo, p)
        except Exception as e:
            stats["ultimo_erro"] = ["conexao", repr(e)[:300], time.time()]
            log.info(f"caiu: {e!r} — reconecto em {espera}s")
            await asyncio.sleep(espera)
            espera = min(espera * 2, 120)


async def main():
    asyncio.create_task(gravador())
    await conectar()


if __name__ == "__main__":
    asyncio.run(main())
