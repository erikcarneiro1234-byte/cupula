"""AutoTracker (autotracker.app.br): superodds de várias casas. Posta as da 99play no tópico Envios Cúpula.
Token JWT em AUTOTRACKER_TOKEN (vence a cada 24h). Como pegar o token: docs/memoria/autotracker.md.
Só MOSTRA/avisa — nunca aposta."""
import html
import json
import logging
import time
from datetime import datetime, timezone

import requests

import cupula

log = logging.getLogger("autotracker")
API = "https://api.autotracker.app.br/oportunidades"
TOPICO_ENVIOS = 53  # tópico "Envios Cúpula" do grupo
ODD_MAX = 2.0  # só posta superodd de odd BAIXA (as boas: ~1,5). Odd alta (combos 3+) não é o que o Erik quer
ARQ = cupula.PASTA / "autotracker_99play.json"
EMOJI = {"futebol": "⚽", "basquete": "🏀", "hoquei": "🏒", "tenis": "🎾", "volei": "🏐"}

_cache = {"quando": 0.0, "ofertas": None}
_ultima_rodada = [0.0]   # posta no máximo a cada 60 s
_aviso_token = [0.0]     # avisa token vencido no máx. 1x a cada 3 h


class TokenVencido(Exception):
    pass


def _token():
    return cupula._env("AUTOTRACKER_TOKEN")


def _get(endpoint):
    t = _token()
    if not t:
        raise TokenVencido("sem AUTOTRACKER_TOKEN")
    r = requests.get(f"{API}/{endpoint}", timeout=30, headers={
        "accept": "application/json",
        "authorization": f"Bearer {t}",
        "origin": "https://www.autotracker.app.br",
        "referer": "https://www.autotracker.app.br/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/157.0.0.0"})
    if r.status_code in (401, 403):
        raise TokenVencido(str(r.status_code))
    r.raise_for_status()
    return r.json()


def superodds():
    """Todas as superodds no ar (cache de 60 s)."""
    if _cache["ofertas"] is not None and time.time() - _cache["quando"] < 60:
        return _cache["ofertas"]
    of = (_get("superodds") or {}).get("ofertas") or []
    _cache.update(quando=time.time(), ofertas=of)
    return of


def _estado():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"vistas": {}, "iniciado": False}


def _salvar(e):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(e), encoding="utf-8")
    tmp.replace(ARQ)


def _od(x):
    try:
        return f"{float(x):.2f}".replace(".", ",")
    except (TypeError, ValueError):
        return "?"


def _ini(o):
    try:
        return datetime.fromisoformat(o["inicio"].replace("Z", "+00:00"))
    except Exception:
        return None


def _repetida(o, rec):
    """Tipsters da Cúpula (Lucxs/Lemos/2%...) que já mandaram ESTA MESMA aposta na janela de repetida. Se o leitor
    não entender o mercado, não avisa (melhor faltar aviso que avisar errado)."""
    try:
        import resultados as R
        novo = [t for p in (o.get("pernas") or []) if (t := R.entender(f"{o.get('jogo', '')} - {p.get('texto', '')}")).get("tipo")]
        if not novo:
            return []
        quem = []
        for tip in R._ler().get("tips", {}).values():
            if tip.get("tipster") and tip.get("recebida") and R._na_janela_repetida(tip, rec) \
                    and any(R._mesma_aposta(tip, n) for n in novo):
                quem.append(tip["tipster"])
        return list(dict.fromkeys(quem))
    except Exception as ex:
        log.error(f"AutoTracker: _repetida falhou ({type(ex).__name__}: {ex})")
        return []


def _texto(o, quem=None):
    pernas = o.get("pernas") or []
    aposta = " + ".join(p.get("texto", "") for p in pernas) or o.get("jogo", "")
    emj = EMOJI.get(o.get("esporte"), "🎯")
    liga = o.get("liga") or ""
    jogo = html.escape(o.get("jogo", ""))
    cab = f"{emj} {jogo}" + (f" · {html.escape(liga)}" if liga else "")
    try:
        mais = f" · +{round((o.get('aumento') or 0) * 100)}%"
    except (TypeError, ValueError):
        mais = ""
    linhas = [
        "🔥 <b>Super Odd · 99play</b> (limite R$50)",
        cab,
        html.escape(aposta),
        f"📈 {_od(o.get('odd'))}  (normal {_od(o.get('normal'))}{mais})",
        f"💰 Vale <b>1u</b> (R${int(cupula.UNIDADE_BRL)})",
    ]
    if quem:
        linhas.append(f"🔁 <b>Já saiu em outro grupo</b>: {html.escape(', '.join(quem))}")
    if o.get("url"):
        linhas.append(f'🔗 <a href="{html.escape(o["url"])}">abrir na 99play</a>')
    return "\n".join(linhas)


def _avisar_token_vencido():
    if time.time() - _aviso_token[0] < 3 * 3600:
        return
    _aviso_token[0] = time.time()
    try:
        import privado
        privado.enviar("⚠️ O token do AutoTracker venceu. Me manda um novo (no navegador: F12 → Network → "
                       "<code>superodds</code> → Copy as cURL → Bloco de Notas → scp do token.txt) para voltar a "
                       "postar as superodds da 99play.")
    except Exception as ex:
        log.error(f"AutoTracker: não consegui avisar token vencido ({type(ex).__name__}: {ex})")


def postar_99play():
    """Posta no Envios Cúpula as superodds NOVAS da 99play. 1ª vez: marca as atuais como vistas, SEM postar
    (evita despejar todas de uma vez). Só posta jogos que ainda não começaram."""
    if time.time() - _ultima_rodada[0] < 60:
        return
    _ultima_rodada[0] = time.time()
    try:
        of = superodds()
    except TokenVencido:
        _avisar_token_vencido()
        return
    except Exception as ex:
        log.error(f"AutoTracker: leitura falhou ({type(ex).__name__}: {ex})")
        return

    e = _estado()
    agora = time.time()
    agora_dt = datetime.now(timezone.utc)
    e["vistas"] = {k: v for k, v in e.get("vistas", {}).items() if agora - v < 2 * 86400}
    nove = [o for o in of if o.get("casa") == "99play" and o.get("id")]
    primeira = not e.get("iniciado")

    novas = []
    for o in nove:
        nova = o["id"] not in e["vistas"]
        e["vistas"][o["id"]] = agora
        ini = _ini(o)
        odd = o.get("odd") or 99
        if nova and not primeira and ini and ini > agora_dt and odd <= ODD_MAX:
            novas.append(o)

    if primeira:
        e["iniciado"] = True
        _salvar(e)
        log.info(f"AutoTracker: 1ª vez, {len(nove)} superodds da 99play marcadas como vistas (sem postar)")
        return

    postadas = 0
    for o in novas:
        try:
            cupula._api("sendMessage", chat_id=cupula.GRUPO, message_thread_id=TOPICO_ENVIOS,
                        parse_mode="HTML", disable_web_page_preview=True, text=_texto(o, _repetida(o, agora_dt)))
            postadas += 1
            time.sleep(1.5)
        except Exception as ex:
            log.error(f"AutoTracker: falha ao postar {o.get('id')} ({type(ex).__name__}: {ex})")
    _salvar(e)
    if postadas:
        log.info(f"AutoTracker: {postadas} superodds novas da 99play postadas no Envios Cúpula")
