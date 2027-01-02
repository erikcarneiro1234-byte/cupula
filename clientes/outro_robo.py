"""02/01/2027 (Erik ligou a Thunderpick no painel e tem também o robô próprio em /opt/robo): os dois leem os mesmos grupos e um não via a
aposta do outro -> a mesma tip podia ir na Thunderpick (painel) e na Bota Ficha (robô dele). Aqui o robô do painel dá a vez ao outro.
Só vale para o cliente que é o dono do robô próprio (mesmo Telegram do config.TRACK_USUARIO); para os outros não faz nada.
Só lê arquivos; nunca abre o cupula_track.db. Na dúvida de leitura, deixa passar (igual ao dupla.py)."""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROBO = Path("/opt/robo")
CUPULA = Path("/opt/cupula")
JANELA_H = 48


def tem_outro(cid, TG, CP):
    try:
        return str((TG.quem(cid) or {}).get("id") or "") == str(CP.config.TRACK_USUARIO)
    except Exception:
        return False


def _de_pe():
    """o robô próprio grava a saúde 1x por minuto; parado há mais de 5 min = não conta com ele"""
    try:
        return time.time() - float(json.loads((CUPULA / "robo_saude.json").read_text(encoding="utf-8"))["t"]) < 300
    except Exception:
        return False


def _canal_ligado(canal):
    """lido do arquivo no ar, não do módulo já carregado: o Erik liga e desliga grupo lá sem este serviço reiniciar"""
    try:
        m = re.search(r"(?m)^CANAIS\s*=\s*\{([^}]*)\}", (ROBO / "coco_ponte.py").read_text(encoding="utf-8"))
        return bool(m) and str(canal) in m.group(1)
    except Exception:
        return False


def pega_la(texto, canal, pontes):
    """nome da casa em que o robô próprio aposta ESTE post, ou None. pontes = {nome: módulo da ponte}"""
    if not texto or not _canal_ligado(canal) or not _de_pe():
        return None
    for nome, M in pontes.items():
        try:
            t = M.ler(texto)
            if not t:
                continue
            cs = t.get("casa") if nome == "CocoBet" else None    # a ponte da CocoBet cuida também da Bota Ficha
            if not cs and nome == "CocoBet":                     # ainda sem o link: descobre pelo texto
                cs = "cocobet" if re.search(r"(?mi)^\W*(coco\s*bet|my\s*stake)\b", texto) else "botaficha"
            if (M.modo(cs) if cs else M.modo()) == "real":
                return "Bota Ficha" if cs == "botaficha" else nome
        except Exception as e:
            print("outro robô, leitura da tip:", repr(e)[:120], flush=True)
    return None


def _valor(v):
    import dupla
    return dupla._brl(v)


def ajustar(t, valor, chave, config):
    """-> (quanto ainda pode ir, motivo ou None), pelo que já está no Track do dono: mesma linha só completa; outra linha do mesmo lado não vai."""
    jogo, pick = t.get("jogo") or "", t.get("pick") or ""
    try:
        aps = json.loads((CUPULA / "cupula_track.json").read_text(encoding="utf-8")).get("apostas") or {}
    except Exception as e:
        print("outro robô, Track:", repr(e)[:120], flush=True)
        return valor, None
    corte, ja = datetime.now(timezone.utc) - timedelta(hours=JANELA_H), 0.0
    alvo = chave(jogo, pick)
    for b in aps.values():
        if str(b.get("usuario")) != str(config.TRACK_USUARIO) or b.get("excluida") or b.get("status") == "excluida":
            continue
        try:
            cr = datetime.fromisoformat(b["criada"])
            if (cr if cr.tzinfo else cr.replace(tzinfo=timezone.utc)) < corte:
                continue
            if chave(b.get("jogo"), b.get("aposta")) == alvo:
                ja += _valor(b.get("valor"))
        except Exception:
            continue
    if ja:
        falta = round(valor - ja, 2)
        return (falta, f"você já tinha R$ {ja:.2f} nessa aposta, só completei") if falta >= 5 else (0.0, f"você já tem R$ {ja:.2f} nessa aposta no seu Track")
    if " / " in f"{jogo} {pick}":       # múltipla: só a igual conta (o dupla.py compara só o primeiro jogo)
        return valor, None
    try:
        import dupla
        v, mot = dupla.ajustar(jogo, pick, "", valor)
        return (v, re.sub(r"^🔁\s*", "", mot)) if mot else (valor, None)
    except Exception as e:
        print("outro robô, linha:", repr(e)[:120], flush=True)
        return valor, None
