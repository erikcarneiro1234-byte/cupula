"""Bot de superodds do PC -> Cúpula Track (21/12/2026, dono: "faz o bot marcar as contas no Track").

O bot do PC (C:\\bot_superodds_amigo) aposta a superodd em várias contas e deixa um pedido em robo_fila/<id>.json (por ssh):
{"u", "msg", "casa", "contas": [ids das contas no Track], "quando"}. Este laço roda DENTRO do cupula-track (a mesma
trava das outras gravações) e marca a aposta nessas contas, igual a tocar as contas na 🎯 Central: cria a aposta se
ainda não existe, ou junta as contas na que já existe. b["robo"] = contas que o bot marcou (o bot desconta isso para não
contar duas vezes o que ele mesmo pegou).
"""
import json
import logging
import os
import threading
import time

import track as T

log = logging.getLogger("track_robo")
PASTA = T.PASTA / "robo_fila"
FEITOS = PASTA / "feitos"
ESPERA_TIP = 300  # a tip entra no Track alguns segundos depois do post; desiste em 5 min


def _achar(msg):
    """(chave, origem) da superodd da mensagem msg do Envios (original ou cópia em outra casa)."""
    alvo = f"Envios Cúpula:{msg}"
    for k, t in T.r._ler()["tips"].items():
        if not t.get("superodd"):
            continue
        if k.split("#")[0] == alvo:
            return k, ""
        for c in t.get("copias") or []:
            if str(c.get("msg")) == str(msg):
                return k, f"{t.get('tipster')}:{c.get('msg')}"
    return None


def aplicar(p):
    """Marca as contas. Devolve o id da aposta; None = a tip ainda não está no Track."""
    achou = _achar(int(p["msg"]))
    if not achou:
        return None
    chave, origem = achou
    u, novas = str(p["u"]), [str(x) for x in p.get("contas") or []]
    with T._trava:
        d = T._ler()
        us = d["usuarios"][u]
        casa = next((c.get("casa") for c in T.r._ler()["tips"][chave].get("copias") or []
                     if origem and f"{T.r._ler()['tips'][chave].get('tipster')}:{c.get('msg')}" == origem), None) \
            or T.r._ler()["tips"][chave].get("casa")
        ativas = {c["id"] for c in T.contas_da_casa(us, casa) if c.get("ativa", True)}
        novas = [x for x in novas if x in ativas]  # só conta ativa da casa da superodd
        if not novas:
            raise ValueError(f"nenhuma conta ativa da {casa} no pedido")
        b = i = None
        for k, x in d["apostas"].items():
            if x["usuario"] == u and x["tip"] == chave and not x.get("excluida") and (x.get("tip_origem") or "") == origem:
                i, b = k, x
                break
        if b is None:
            i = T.pegar_superodd(d, u, chave, origem, novas)
            b = d["apostas"][i]
        else:
            T.marcar_contas(b, list(dict.fromkeys(T.ids_da_aposta(us, b) + novas)))
        b["robo"] = sorted(set(b.get("robo") or []) | (set(novas) & set(b.get("conta_lista") or [])))
        # 21/12 (Golden Boost limite R$30): entrou menos que o limite por conta -> desconto guardado (marcar_contas
        # recalcula do zero: contas x limite), aplicado sempre depois de marcar
        c = T._contas(b)
        if p.get("valor_novas") is not None and c:
            b["robo_desconto"] = round((b.get("robo_desconto") or 0) + max(0.0, len(novas) * c[1] - float(p["valor_novas"])), 2)
        if b.get("robo_desconto") and c:
            b["valor"] = round(len(b.get("conta_lista") or []) * c[1] - b["robo_desconto"], 2)
        T._gravar(d)
    log.info(f"Track robô: superodd {chave} {origem} -> aposta {i}, contas {b.get('conta_lista')} (robô {b['robo']})")
    return i


def aplicar_saldos(p):
    """21/12 (dono: "deixe alterado o saldo certo lá no Track"): saldo lido no site de cada conta -> Bancas > conta
    (igual a corrigir o saldo à mão: a conta recomeça daqui; aposta aberta antes não é descontada de novo)."""
    u, feitos = str(p["u"]), []
    with T._trava:
        d = T._ler()
        for x in p["saldos"]:
            try:
                T.mov_banca(d, u, "saldo", x["casa"], round(float(x["valor"]), 2), conta=str(x["conta"]))
                feitos.append(x["conta"])
            except ValueError as ex:
                log.error(f"Track robô: saldo {x} não gravado ({ex})")
        T._gravar(d)
    log.info(f"Track robô: saldo de {len(feitos)} contas atualizado")
    return f"{len(feitos)} saldos"


def aplicar_nova(p):
    """21/12 (dono): aposta da aba EV+ do AutoTracker feita pelo bot do PC -> aposta nova no Track (igual ao "Nova" do painel).
    p["nova"] = {jogo, mercado, aposta, odd, valor, casa, esporte, inicio, tipster}; p["ev_id"] evita planilhar 2 vezes."""
    import track_web as W
    u, c, ev_id = str(p["u"]), dict(p["nova"]), str(p.get("ev_id") or "")
    with T._trava:
        d = T._ler()
        if ev_id:
            for i, b in d["apostas"].items():
                if b.get("usuario") == u and b.get("ev_id") == ev_id and not b.get("excluida"):
                    return i
        # 29/12 (dono: "começa a dar LIKE nas tips do lemos e do padovan que voce pegar"): tip da Cúpula apostada pelo robô
        # fica ligada à tip -> o 👍 que o robô dá pela conta do dono acha esta aposta e não cria outra (_criar)
        tip = str(p.get("tip") or "") or None
        if tip:
            for i, b in d["apostas"].items():
                if b.get("usuario") == u and b.get("tip") == tip and not b.get("excluida"):
                    return i
        b = {"usuario": u, "tip": tip, "criada": T._agora(), "mao": [], "status": "pendente",
             "unidade": d["usuarios"][u].get("unidade")}
        W._mexer(b, c, d["usuarios"][u])
        if ev_id:
            b["ev_id"] = ev_id
        b["origem"] = "AutoTracker EV+"
        d["seq"] += 1
        i = str(d["seq"])
        d["apostas"][i] = b
        T._gravar(d)
    log.info(f"Track robô: aposta EV+ {i} ({c.get('casa')} {c.get('aposta')})")
    return i


def _laco():
    PASTA.mkdir(exist_ok=True)
    FEITOS.mkdir(exist_ok=True)
    while True:
        for f in sorted(PASTA.glob("*.json")):
            try:
                p = json.loads(f.read_text(encoding="utf-8"))
                i = aplicar_saldos(p) if "saldos" in p else aplicar_nova(p) if "nova" in p else aplicar(p)
                if i is None and time.time() - float(p.get("quando") or 0) < ESPERA_TIP:
                    continue  # tenta de novo na próxima volta
                p["resultado"] = i or "tip não achada"
            except Exception as ex:
                log.error(f"Track robô: {f.name} falhou ({type(ex).__name__}: {ex})")
                p = {"erro": f"{type(ex).__name__}: {ex}", "arquivo": f.read_text(encoding="utf-8", errors="replace")[:2000]}
            (FEITOS / f.name).write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
            os.remove(f)
        for f in sorted(FEITOS.glob("*.json"))[:-500]:  # guarda os 500 últimos
            os.remove(f)
        time.sleep(2)


def ligar():
    threading.Thread(target=_laco, daemon=True, name="track_robo").start()
