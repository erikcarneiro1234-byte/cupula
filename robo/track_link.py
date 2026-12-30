import math
"""Ligação com o Cúpula Track (SÓ LEITURA): quanto já foi pego da mesma aposta e quais contas estão ativas."""
import asyncio
import json
import subprocess
import time
from pathlib import Path

import config

CONSULTA = r'''
import json, re, sys
import track as T
U, MSG = "%s", "%d"
d = T._ler(); us = d["usuarios"][U]; T._so_cache["t"] = 0
mesma = lambda x: re.sub(r"[^a-z0-9.+-]", "", f"{x['jogo']}|{x['aposta']}".lower().replace(",", "."))
L = T._so_abertas(); alvo = "Envios Cúpula:" + MSG
eu = next((x for x in L if (x["origem"] or x["chave"]).split("#")[0] == alvo), None)
if not eu:  # 21/12: superodd "descartada" pelo 👎 (odd sumiu) que voltou na casa: enxerga como aberta (só nesta leitura)
    _ler0 = T.r._ler
    def _ler1():
        d0 = _ler0(); d0 = dict(d0, tips={k: (dict(t, status="aberta") if t.get("status") == "descartada" else t) for k, t in d0["tips"].items()})
        return d0
    T.r._ler = _ler1; T._so_cache["t"] = 0
    L = T._so_abertas(); T.r._ler = _ler0
    eu = next((x for x in L if (x["origem"] or x["chave"]).split("#")[0] == alvo), None)
qual = {(x["chave"], x["origem"]): mesma(x) for x in L}
ja, usadas, robo = 0.0, [], 0.0
if eu:
    for b in d["apostas"].values():
        if b.get("usuario") != U or not b.get("tip") or b.get("excluida"):
            continue
        if qual.get((b["tip"], b.get("tip_origem") or "")) == mesma(eu):
            ja += float(b.get("valor") or 0)
            c = T._contas(b)
            robo += len(set(b.get("robo") or []) & set(b.get("conta_lista") or [])) * (c[1] if c else 50.0)
            if T.casa_padrao(b.get("casa")) == T.casa_padrao(eu["casa"]):
                usadas += T.ids_da_aposta(us, b)
ativas = [c["id"] for l in (us.get("contas") or {}).values() for c in l if c.get("ativa", True)]
print("JSON" + json.dumps({"achei": bool(eu), "mesma": mesma(eu) if eu else None, "ja": round(ja, 2), "robo": round(robo, 2),
                           "usadas": usadas, "ativas": ativas, "vale": (eu or {}).get("vale"), "justa": (eu or {}).get("justa")}))
'''


def _consultar(msg_id):
    r = subprocess.run(
        ["ssh", "-i", str(Path.home() / ".ssh" / "vps_bot"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", config.TRACK_SERVIDOR,
         "cd /opt/cupula && sudo PYTHONPATH=/opt/cupula PYTHONDONTWRITEBYTECODE=1 venv/bin/python -"],
        input=(CONSULTA % (config.TRACK_USUARIO, int(msg_id))).encode("utf-8"), capture_output=True, timeout=25,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    linha = next((l for l in r.stdout.decode("utf-8", "replace").splitlines() if l.startswith("JSON")), None)
    if not linha:
        raise RuntimeError("Track não respondeu: " + r.stderr.decode("utf-8", "replace")[-200:])
    return json.loads(linha[4:])


async def consultar(msg_id):
    """A tip entra no Track alguns segundos depois do post: tenta 3 vezes antes de dizer que não achou."""
    for i in range(3):
        d = await asyncio.to_thread(_consultar, msg_id)
        if d["achei"]:
            return d
        if i < 2:
            await asyncio.sleep(3)
    return d


def _marcar(pedido):
    nome = f"{int(time.time() * 1000)}_{pedido.get('msg', 'saldos')}_{pedido.get('casa', 'todas')}"
    nome = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in nome)   # 21/12: "Velvet Spin" (espaço) quebrava o mv
    r = subprocess.run(
        ["ssh", "-i", str(Path.home() / ".ssh" / "vps_bot"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", config.TRACK_SERVIDOR,
         f"sudo mkdir -p /opt/cupula/robo_fila && sudo tee /opt/cupula/robo_fila/{nome}.tmp >/dev/null && "
         f"sudo mv /opt/cupula/robo_fila/{nome}.tmp /opt/cupula/robo_fila/{nome}.json && echo OK"],
        input=json.dumps(pedido).encode("utf-8"), capture_output=True, timeout=25,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if b"OK" not in r.stdout:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-200:])
    return nome


def _resultado(nome, espera=25):
    """O que o Track fez com o pedido: id da aposta, "tip não achada", erro; None = ainda não processou."""
    r = subprocess.run(
        ["ssh", "-i", str(Path.home() / ".ssh" / "vps_bot"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", config.TRACK_SERVIDOR,
         f"for i in $(seq 1 {espera}); do f=/opt/cupula/robo_fila/feitos/{nome}.json; [ -f $f ] && cat $f && exit; sleep 1; done"],
        capture_output=True, timeout=espera + 20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    txt = r.stdout.decode("utf-8", "replace").strip()
    return json.loads(txt) if txt else None


async def marcar(msg_id, casa, contas_track, valor=None):
    """Pede ao Track (cupula-track) para marcar a aposta nessas contas e espera ele confirmar.
    Devolve o id da aposta no Track; erro se não conseguiu (aí o 👍 NÃO pode ir: ele criaria a aposta com todas as contas)."""
    pedido = {"u": config.TRACK_USUARIO, "msg": int(msg_id), "casa": casa, "contas": contas_track, "quando": time.time()}
    if valor is not None:   # 21/12: entrou menos que R$50 por conta (limite da casa): o Track desconta a diferença
        pedido["valor_novas"] = round(float(valor), 2)
    for i in range(3):
        try:
            nome = await asyncio.to_thread(_marcar, pedido)
            break
        except Exception:
            if i == 2:
                raise
            await asyncio.sleep(3)
    res = await asyncio.to_thread(_resultado, nome)
    if not res:
        raise RuntimeError("o Track não confirmou em 25 s")
    if not str(res.get("resultado") or "").isdigit():
        raise RuntimeError(str(res.get("resultado") or res.get("erro"))[:120])
    return res["resultado"]


def quantas_contas(vale_pct, ja, por_conta):
    """(contas, alvo em R$, falta em R$). 22/12 (dono): arredonda PARA CIMA (1,33% = R$133 -> 3 contas de R$50 = 1,5%).
    falta negativa = passou do alvo."""
    alvo = round((vale_pct or 0) * config.UNIDADE, 2)
    resta = max(0.0, round(alvo - ja, 2))
    # 22/12 (Penguins 0,04%% = R$4 virou 1 conta de R$50): só sobe quando a sobra é de MEIA conta ou mais (1,33%% -> 1,5%%)
    n = int((resta + 0.001) // por_conta)
    if resta - n * por_conta >= por_conta / 2:
        n += 1
    return n, alvo, round(resta - n * por_conta, 2)


async def gravar_saldos(saldos):
    """[{casa, conta (id no Track), valor}] -> Bancas > conta no Track (o cupula-track grava). Devolve "N saldos"."""
    nome = await asyncio.to_thread(_marcar, {"u": config.TRACK_USUARIO, "saldos": saldos, "quando": time.time()})
    res = await asyncio.to_thread(_resultado, nome)
    if not res or "erro" in res:
        raise RuntimeError((res or {}).get("erro") or "o Track não confirmou em 25 s")
    return res.get("resultado")
