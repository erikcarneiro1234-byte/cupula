"""Segunda leitura de toda tip nova (09/12/2026, melhoria 1: "você NÃO PODE ler errado").

O leitor por regras (resultados.entender) registra a tip; logo depois o Claude lê a MESMA mensagem (legenda + OCR + print)
sem ver a leitura das regras:
- Haiku concorda -> segue normal;
- Haiku discorda -> o Sonnet lê de novo; se ele concordar com as regras, segue normal (era erro do Haiku);
- os dois discordam -> a tip ganha "divergente" (o que o Claude leu) e os avisos que dependem da leitura (Ivibet, outras
  casas) NÃO saem; a lista (divergencias.json, testes/divergencias.py) é o que o Claude Code corrige no leitor em lote.
O Claude não decidindo (dúvida, não é aposta, sem resposta) não trava nada: só fica anotado.
10/12 (dono: "sim, só em últimos casos iguais a esse"): quando o Haiku E o Sonnet leram a MESMA coisa, diferente das regras
(uma tip só na mensagem, uma aposta só lida, jogo ainda não começou), a tip passa a ser a leitura do Claude (o mercado; odd,
unidade, casa e jogo continuam os das regras, menos múltipla nova, que leva a odd do Claude). Fica "trocada_2a" na tip e
na lista (divergencias.json) para o Claude Code conferir e ensinar o leitor. No dia 10/12 o Claude acertou 13 de 14.
"""
import base64
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

import resultados as r

PASTA = Path(__file__).resolve().parent
ARQ = PASTA / "divergencias.json"
log = logging.getLogger("cupula")
_trava = threading.Lock()


def _conteudo(t):
    texto = (f"Tipster: {t.get('tipster')}.\n<legenda>\n{t.get('texto') or ''}\n</legenda>\n"
             f"<ocr_do_print>\n{(t.get('ocr') or '')[:2500]}\n</ocr_do_print>\n"
             "Se há imagem, ela vale mais que o OCR. Devolva o JSON.")
    c = []
    arq = PASTA / "cupula_prints" / f"{str(t.get('msg_id')).split('#')[0]}.jpg"
    if arq.exists():
        bruto = arq.read_bytes()
        tipo = "image/png" if bruto[1:4] == b"PNG" else "image/webp" if bruto[8:12] == b"WEBP" else "image/jpeg"
        c.append({"type": "image", "source": {"type": "base64", "media_type": tipo,
                                              "data": base64.standard_b64encode(bruto).decode()}})
    c.append({"type": "text", "text": texto})
    return c


def _perna(p, times):
    """O que muda o resultado (sem odd/unidade/nomes exatos): o time vira o índice dele no jogo."""
    tm = p.get("time")
    if tm and times:
        tm = r._time_citado(tm, times) or tm
        tm = times.index(tm) if tm in times else r._norm(tm)
    lado = p.get("lado")
    return (p.get("tipo"), r._norm(p.get("jogador") or "")[-6:], p.get("stat"), p.get("estat"), lado,
            float(p["linha"]) if p.get("linha") is not None else None,
            float(p["handicap"]) if p.get("handicap") is not None else None,
            p.get("sim"), p.get("periodo") or "ft", tm, p.get("quarto"))  # (set: o esquema do Claude não tem)


def _chaves(t, times):
    return sorted(map(str, (_perna(p, times) for p in (t.get("pernas") or [t]))))


def _ler_com(modelo, t):
    import autolidas as A
    # 18/12 (dono: "pq nao consegue pegar na hora?"): o Haiku levou 57 s numa tip do Chimpa e o robô esperou; a odd caiu de
    # 2,1 para 1,89. Normal é ~7 s: passou de 15 s = "não decidiu" e segue com a leitura das regras (igual a hoje).
    resp = A.api_json(modelo, A.INSTRUCOES, _conteudo(t), A.ESQUEMA, prazo=15)
    if not resp or resp.get("situacao") != "aposta":
        return None, (resp or {}).get("situacao") or "sem resposta"
    lidas = []
    for a in resp.get("apostas") or []:
        um = A._montar({"apostas": [a]})
        if um:
            lidas += um
    return (lidas or None), ("mercado sem suporte" if not lidas else "")


def _bate(t, lidas):
    times = t.get("times") or []
    minha = _chaves(t, times)
    return any(_chaves(x, times) == minha for x in lidas)


def conferir(tipster, msg_id):
    """Confere as tips da mensagem. Devolve as chaves das que ficaram DIVERGENTES (os avisos não saem para elas)."""
    import autolidas as A
    base = str(msg_id).split("#")[0]
    tips = {k: t for k, t in r._ler()["tips"].items() if k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#")}
    tips = {k: t for k, t in tips.items() if t.get("tipo") and t.get("status") == "aberta" and not t.get("auto")}
    if not tips:
        return set()
    ruins = set()
    lidas_h, motivo = _ler_com(A.API_HAIKU, next(iter(tips.values())))
    if lidas_h is None:
        log.info(f"2ª leitura {tipster}:{base}: Claude não decidiu ({motivo}) — segue com a leitura das regras")
        return set()
    suspeitas = [k for k, t in tips.items() if not _bate(t, lidas_h)]
    if not suspeitas:
        return set()
    lidas_s, motivo = _ler_com(A.API_SONNET, next(iter(tips.values())))
    if lidas_s is None:
        log.info(f"2ª leitura {tipster}:{base}: Haiku discordou e o Sonnet não decidiu ({motivo}) — segue")
        return set()
    for k in suspeitas:
        if _bate(tips[k], lidas_s):
            continue
        claude = " | ".join(r.descricao(x) for x in lidas_s)
        if len(tips) == 1 and len(lidas_s) == 1 and len(lidas_h) == 1 and \
                _chaves(lidas_h[0], tips[k].get("times") or []) == _chaves(lidas_s[0], tips[k].get("times") or []):
            try:
                if _trocar(k, lidas_s[0]):
                    continue
            except Exception as ex:
                log.error(f"2ª leitura {k}: troca falhou ({type(ex).__name__}: {ex})")
        ruins.add(k)
        log.info(f"2ª leitura {k}: DIVERGENTE — regras: {r.descricao(tips[k])} · Claude: {claude}")
        _marcar(k, claude)
    return ruins


MERCADO = ("tipo", "time", "lado", "linha", "handicap", "jogador", "candidatos", "stat", "estat", "sim", "periodo", "quarto",
           "pernas", "amarelos", "europeu", "com_empate", "metodo", "gols_time", "gols_outro", "set", "asiatico")


def _trocar(k, nova):
    """A tip k passa a ser a leitura do Claude (só o mercado). False = não deu para trocar com segurança (fica divergente)."""
    d = r._ler()
    t = d["tips"].get(k)
    if not t or t.get("status") != "aberta":
        return False
    if t.get("inicio"):
        try:
            ini = datetime.fromisoformat(t["inicio"])
            ini = ini if ini.tzinfo else ini.replace(tzinfo=r.BRT)
            if ini <= datetime.now(timezone.utc):
                return False  # jogo já começou: não mexe sozinho
        except (ValueError, TypeError, AttributeError):
            pass
    times = t.get("times") or []
    nova = json.loads(json.dumps(nova))
    if nova.get("tipo") != "combo":
        if nova.get("time"):
            if not times or not (dono := r._time_citado(nova["time"], times)):
                return False  # o time do Claude não é nenhum dos dois do jogo
            nova["time"] = dono
    antes = r.descricao(t)
    for c in MERCADO:
        t.pop(c, None)
    for c in MERCADO:
        if c in nova:
            t[c] = nova[c]
    if nova.get("tipo") == "combo":
        if len({tuple(p.get("times") or []) for p in nova.get("pernas") or []}) > 1:
            for c in ("times", "vinculo", "vinculo_tentado"):  # vários jogos: cada perna acha o seu
                t.pop(c, None)
        if nova.get("odd"):
            t["odd"] = nova["odd"]
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t.pop("divergente", None)
    t["trocada_2a"] = {"regras": antes, "quando": agora}
    r._gravar(d)
    depois = r.descricao(t)
    log.info(f"2ª leitura {k}: TROCADA pela leitura do Claude — regras: {antes} · agora: {depois}")
    with _trava:
        try:
            lista = json.loads(ARQ.read_text(encoding="utf-8"))
        except Exception:
            lista = {}
        lista[k] = {"regras": antes, "claude": depois, "trocada": True, "quando": agora,
                    "texto": (t.get("texto") or "")[:600], "ocr": (t.get("ocr") or "")[:600]}
        tmp = ARQ.with_suffix(".tmp")
        tmp.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ARQ)
    return True


def _marcar(k, claude):
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    d = r._ler()
    t = d["tips"].get(k)
    if t is not None:
        t["divergente"] = {"claude": claude, "quando": agora}
        r._gravar(d)
    with _trava:
        try:
            lista = json.loads(ARQ.read_text(encoding="utf-8"))
        except Exception:
            lista = {}
        lista[k] = {"regras": r.descricao(t) if t else "?", "claude": claude, "quando": agora,
                    "texto": (t or {}).get("texto", "")[:600], "ocr": (t or {}).get("ocr", "")[:600]}
        tmp = ARQ.with_suffix(".tmp")
        tmp.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ARQ)


def divergente(t):
    return bool((t or {}).get("divergente"))
