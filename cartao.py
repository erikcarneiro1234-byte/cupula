"""Cartão único por tip no grupo (09/12/2026, melhoria 5: "muita mensagem no grupo").

Antes cada aviso respondia a tip numa mensagem própria ("📈 Odd maior na Ivibet", "🔎 Mesma aposta em outras casas").
Agora o 1º aviso responde a tip e os seguintes EDITAM essa mesma resposta, acrescentando a sua parte; a vigia da Ivibet
edita só a parte dela. O 👍 no cartão (track._curtir_outras) planilha na casa de maior odd e o recibo traz um botão por casa.
"""
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQ = Path(__file__).resolve().parent / "cartoes.json"
ORDEM = ("ivibet", "outras")
_trava = threading.Lock()


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(d):
    lim = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    d = {k: v for k, v in d.items() if v.get("quando", "") >= lim}
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQ)


def _montar(secoes):
    return "\n\n".join(secoes[s] for s in ORDEM if secoes.get(s))


def publicar(chave, msg_tip, secao, texto):
    """Põe a parte 'secao' no cartão da tip 'chave' (responde a tip se ainda não tem cartão). Devolve o nº do cartão."""
    import cupula
    with _trava:  # a trava fica durante o envio: os dois avisos saem juntos e o 2º tem de achar o cartão do 1º
        d = _ler()
        c = d.get(chave)
        if c and c.get("msg"):
            secoes = dict(c["secoes"], **{secao: texto})
            if not cupula.editar_no_grupo(c["msg"], _montar(secoes)):
                return None
            c["secoes"] = secoes
            _gravar(d)
            return c["msg"]
        msg = cupula.responder_no_grupo(msg_tip, texto)
        if msg:
            d[chave] = {"msg": msg, "secoes": {secao: texto},
                        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            _gravar(d)
        return msg


def editar(chave, secao, texto):
    """A vigia mudou uma parte (odd caiu): edita o cartão. True = editou."""
    import cupula
    with _trava:
        d = _ler()
        c = d.get(chave)
        if not c or not c.get("msg"):
            return False
        secoes = dict(c["secoes"], **{secao: texto})
        if not cupula.editar_no_grupo(c["msg"], _montar(secoes)):
            return False
        c["secoes"] = secoes
        _gravar(d)
        return True
