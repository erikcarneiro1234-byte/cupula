"""21/12 (dono): pega as apostas da aba "Apostas EV+" do AutoTracker, só na conta PRINCIPAL.

- Lê a lista e os FILTROS da conta dele no site (mesmo navegador principal do bot, logado no AutoTracker):
  o que passa aqui é o mesmo "Vendo N" da tela dele.
- Casas: Betou (aposta pelo link de bilhete do AutoTracker), Futamina, Ivibet (sem EMPATE), Bota Ficha.
  Casa que o bot ainda não sabe apostar: só avisa (com link, justa e valor).
- REGRA DO DONO: odd da casa abaixo da justa = NUNCA pega. O bot confere a odd NO BILHETE contra a justa.
- Valor: ¼ Kelly do AutoTracker em unidades (1u = 1% = R$50), recalculado com a odd do bilhete.
- Toda aposta feita: aviso nas Mensagens Salvas + aposta no Cúpula Track.
"""
import asyncio
import json
import contextvars
_CAP_U = contextvars.ContextVar("cap_u", default=None)
_OVR = contextvars.ContextVar("ev_ovr", default=None)   # 24/12: {"u", "min", "modo"} das apostas do Chasing em outras casas
import math
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import track_link
from casas import plataforma as P
from casas import ivibet as IV

PASTA = Path(__file__).parent
ESTADO = PASTA / "ev_estado.json"
CASAS = getattr(config, "EV_CASAS", {"betou": "Betou", "futamina": "Futamina", "ivibet": "Ivibet", "botaficha": "Bota ficha", "betako": "Betako"})
APOSTA_SOZINHO = {"betou", "ivibet", "betako", "luckvolt", "kalshi", "botaficha", "futamina", "jogada7"}   # 29/12: + Jogada7 (TESTE em jogada7_modo.txt)   # 28/12: + Futamina (clone da Betako, Chrome robo-futnav)   # 24/12: BotaFicha (dono: "pq nao pegou sozinho")   # 24/12: Kalshi pela API (kalshi_modo.txt)   # 24/12: LuckVolt pela API do site (luck_modo.txt)
CASAS.setdefault("luckvolt", "LuckVolt")
CASAS.setdefault("jogada7", "Jogada7")   # 29/12: dono autorizado pelo admin da Jogada7
# CASAS.setdefault("bet25", "Bet25")   # 27/12 (dono: "pode tirar a bet25 dos nossos avisos, parei de usar ela")
CASAS.pop("bet25", None)
CASAS.setdefault("kalshi", "Kalshi")   # 23/12: Betako (mesmas odds da Futamina, sem Cloudflare)          # as outras: só aviso, até o bot aprender o bilhete delas
UNIDADE = 50.0         # 29/12 (dono: "troque todas as minhas unidades que estão em 100 e volte pra 50"); era 100 desde 26/12 (dono: "aumente a unidade do nosso bot de automação pra 100, menos o que for props! props mantém 50")
UNIDADE_PROP = 50.0    # props de jogador seguem 1u = R$50
_PROP_TXT = re.compile(r"\b(jogador|player|assist|rebote|rebound|triplos?|cestas de 3|3 pontos convertid|pontos \+|pts \+|"
                       r"chutes? (ao|no) gol|finaliza|desarmes|anytime|a qualquer momento|marcar? (um )?gol|double double|"
                       r"triple double|duplo.duplo|triplo.duplo|strikeouts|rushing|passing|receiving|aces\b)"
                       r"|\b(mais|menos|over|under) (de )?([1-5]?\d)[.,]5 (pontos|pts|points|pra|pa|pr)\b", re.I)   # menos de 60 pontos = jogador


def e_prop(i=None, texto=None):
    """26/12: aposta em prop de jogador? (unidade R$50; o resto é R$100)."""
    if i:
        if i.get("familia") == "props" or _jogador(i.get("aposta_top")) or _jogador(i.get("mercado")):
            return True
        texto = texto or f"{i.get('aposta_top') or ''} {i.get('mercado') or ''}"
    return bool(texto and (_jogador(texto) or _PROP_TXT.search(str(texto))))


def unidade(i=None, texto=None):
    """R$ de 1u para essa aposta: 50 nas props, 100 no resto (26/12)."""
    return UNIDADE_PROP if e_prop(i, texto) else UNIDADE
ODD_MIN = 1.60                      # 21/12 (dono): só odd >= 1.60
EV_MIN_BILHETE = 0.02               # 23/12 (dono): "pula se tiver menos de 2% de EV" no bilhete (antes 0: bastava passar da justa)
CONTA = "principal"
INTERVALO = 45

JS = """async(tk)=>{const t=tk||(localStorage.jwt_token||localStorage.auth_token||'').replace(/^"|"$/g,'');
const h={headers:{authorization:'Bearer '+t}};
const a=await fetch('https://api.autotracker.app.br/oportunidades',h); const c=await fetch('https://api.autotracker.app.br/oportunidades/config',h);
if(a.status!==200||c.status!==200) return {erro:a.status+'/'+c.status};
return {itens:(await a.json()).itens, cfg:await c.json()}}"""


_tk_srv = [None, 0.0]


def _exp_tk(t):
    try:
        import base64
        p_ = t.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p_ + "=" * (-len(p_) % 4))).get("exp") or 0
    except Exception:
        return 0


def _token_servidor():
    """23/12 (dono: "eu ja renovei pelo nosso favorito do google"): o login mais novo entre o do favorito do Chrome
    (/opt/cupula/autotracker_token.txt) e o da tela do servidor"""
    tks = [t for t in (_token_favorito(), _token_tela()) if t and _exp_tk(t) > time.time()]
    return max(tks, key=_exp_tk) if tks else None


def _token_favorito():
    import subprocess
    try:
        if Path("/opt/cupula/autotracker_token.txt").exists():
            t = Path("/opt/cupula/autotracker_token.txt").read_text(encoding="utf-8").strip()
        else:
            t = subprocess.run(["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-i", str(Path.home() / ".ssh" / "vps_bot"),
                                config.TRACK_SERVIDOR, "cat /opt/cupula/autotracker_token.txt"],
                               capture_output=True, text=True, timeout=60).stdout.strip()
        return t if t.count(".") == 2 else None
    except Exception:
        return None


def _token_tela():
    """lê o login do AutoTracker feito na tela do servidor (/opt/robo, conta principal)"""
    import subprocess
    try:
        o = subprocess.run(["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-i", str(Path.home() / ".ssh" / "vps_bot"),
                            config.TRACK_SERVIDOR, "cd /opt/robo && timeout 90 venv/bin/python at_token_srv.py"],
                           capture_output=True, text=True, timeout=120)
        t = o.stdout.strip()
        return t if o.returncode == 0 and t.count(".") == 2 else None
    except Exception:
        return None


ARQ_MODO = PASTA / "ev_modo.txt"   # escrito pelo comando /ev do dono (vale por cima do config.py)


def modo():
    if (o := _OVR.get()) is not None:   # 24/12: aposta do Chasing (modo do /chasing)
        return o["modo"]
    try:
        m = ARQ_MODO.read_text(encoding="utf-8").strip()
        if m in ("real", "teste"):
            return m
    except Exception:
        pass
    return getattr(config, "EV_MODO", "teste")


def trocar_modo(m):
    ARQ_MODO.write_text(m, encoding="utf-8")


def _sem(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


def _estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _salvar(e):
    agora = time.time()
    e = {k: v for k, v in e.items() if agora - v.get("t", agora) < 3 * 86400}
    ESTADO.write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")


FEITAS = PASTA / "ev_feitas.json"   # 21/12 (dono): a mesma aposta nunca em duas casas


def chave_aposta(jogo, mercado, sel):
    """mesmo jogo + mercado + linha + lado (o AutoTracker usa os mesmos nomes em todas as casas)."""
    f = lambda x: re.sub(r"[^a-z0-9.+-]", "", _sem(x))
    return f"{f(jogo)}|{f(mercado)}|{f(sel)}"


MAX_POR_LADO = 2   # 22/12 (dono): no máximo 2 apostas no mesmo jogo e mesmo lado (linhas diferentes contam juntas)


def grupo(jogo, mercado, sel):
    """jogo + lado: o time apostado (vencedor/handicap de qualquer linha e tempo) ou, em mais/menos, o mercado + a direção
    (props: o jogador + a direção, qualquer estatística)."""
    f = lambda x: re.sub(r"[^a-z0-9]", "", _sem(re.sub(r"\([^)]*\)", "", str(x or ""))))
    j, sl = f(jogo), _sem(sel).strip()
    m = re.match(r"(mais|menos|over|under)\b", sl)
    if m:
        return f"{j}|{f(re.split(r'\s+[—–-]\s+', str(mercado or ''))[0])}|{'mais' if m.group(1) in ('mais', 'over') else 'menos'}"
    for t in str(jogo or "").split(" x "):
        if t.strip() and f(t) and f(t) in f(sel):
            return f"{j}|{f(t)}"
    return f"{j}|{f(mercado)}|{f(sel)}"


def no_mesmo_lado(i):
    g = grupo(i.get("jogo"), i.get("aposta_top"), i.get("aposta_sel"))
    return [v for v in _feitas().values() if v.get("grupo") == g]


def _feitas():
    try:
        return json.loads(FEITAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


# 24/12 (dono: "nao passou do ponto?"): cada casa escreve o time de um jeito ("Qingdao Eagles" na Betako, "Qingdao Guoxin
# Haitian Eagle" na Ivibet) -> a MESMA aposta (Menos de 176.5) saiu nas duas e cada uma tinha o seu teto. Agora o jogo é o
# mesmo se os DOIS lados batem: nome igual, um contido no outro, ou uma palavra marcante em comum (cidade/apelido).
_GENERICAS = {"club", "clube", "sport", "sports", "esporte", "team", "basket", "basketball", "football",
              "futebol", "real", "atletico", "athletic", "royal", "red", "blue", "white", "black", "new", "the", "de", "da",
              "do", "del", "women", "feminino", "reserves", "under", "academy", "youth", "kings", "stars"}


def _lados(jogo):
    j = re.sub(r"\([^)]*\)", "", str(jogo or ""))
    partes = re.split(r"\s+(?:x|vs\.?|@|-)\s+", j, maxsplit=1, flags=re.I)
    return partes if len(partes) == 2 else None


def _palavras_time(nome):
    # (plural vira singular: "Eagles" = "Eagle")
    return {re.sub(r"s$", "", w) for w in re.findall(r"[a-z0-9]+", _sem(nome)) if len(w) >= 4 and w not in _GENERICAS}


def mesmo_jogo(a, b):
    if not a or not b:
        return False
    if _jogo_k(a) == _jogo_k(b):
        return True
    la, lb = _lados(a), _lados(b)
    if not la or not lb:
        return False
    def lado(x, y):
        kx, ky = _jogo_k(x), _jogo_k(y)
        if kx == ky or (min(len(kx), len(ky)) >= 5 and (kx in ky or ky in kx)):
            return True
        px, py = _palavras_time(x), _palavras_time(y)   # as marcantes do nome menor TODAS no maior ("Manchester City" ≠ "United")
        menor, maior = sorted((px, py), key=len)
        return bool(menor) and menor <= maior
    return lado(la[0], lb[0]) and lado(la[1], lb[1])


def ja_feita(i):
    d = _feitas()
    k = chave_aposta(i.get("jogo"), i.get("aposta_top"), i.get("aposta_sel"))
    if k in d:
        return d[k]
    resto = k.split("|", 1)[1] if "|" in k else None   # mesmo mercado + linha + lado num jogo escrito de outro jeito
    for kk, v in d.items():
        if resto and kk.split("|", 1)[-1] == resto and v.get("jogo") and time.time() - v.get("t", 0) < 36 * 3600 \
                and mesmo_jogo(v["jogo"], i.get("jogo")):
            return v
    return None



# 23/12 (dono: "3u jogador, 4u jogo, 8u total"): props somam por jogador (todas as estatísticas juntas: são quase a mesma
# aposta); vencedor/handicap/total/total do time somam nos mercados do jogo; e o jogo todo no máximo 8u
TETO_JOGADOR_U, TETO_MERC_U, TETO_JOGO_U = 3.0, 4.0, 8.0
MAX_PROP_U = 2.0   # 23/12 (dono: "2u por aposta e 3u por jogador"): uma linha sozinha não come o teto do jogador
_JOGO_RE = re.compile(r"^(handicap|total|vencedor|resultado|ambas|dupla|empate|moneyline|1x2|escanteio|cart|gols|intervalo|margem|par\b|impar|primeiro|ultimo|corrida|tempo|quarto|set\b|game|mapa|placar|spread)")


def _jogo_k(jogo):
    # 24/12 (dono: "como pode ter tanta sobrecarga?" — 1º tempo do Clippers x Warriors com 8u): a Betou/Ivibet escrevem
    # "LA Clippers" e a Betako "Los Angeles Clippers" -> eram 2 jogos diferentes e cada um tinha o seu teto de 4u
    j = re.sub(r"\([^)]*\)", "", str(jogo or ""))
    j = re.sub(r"(^|\s|x\s)(?:LA|L\.A\.)\s+(?=Clippers|Lakers|Galaxy|Kings|Rams|Chargers|Dodgers|Angels|Sparks|FC)",
               lambda m: m.group(1) + "Los Angeles ", j, flags=re.I)
    return re.sub(r"[^a-z0-9]", "", _sem(j))


def _jogador(top):
    """nome do jogador (sem espaços) se o mercado é prop ("Fulano — Pontos"); None = mercado do jogo."""
    partes = re.split(r"\s+[—–]\s+", str(top or ""))
    if len(partes) < 2:
        return None
    s = _sem(partes[0]).strip()
    if not s or _JOGO_RE.match(s):
        return None
    return re.sub(r"[^a-z0-9]", "", s)


def u_no_jogo(i):
    """(total do jogo, mercados do jogo, {jogador: u}) já apostados: o que ficou guardado (u) ou, nas antigas, o ✅ do ev_log."""
    j = _jogo_k(i.get("jogo"))
    gu, gm, gj = 0.0, 0.0, {}
    for v in _feitas().values():
        ps = str(v.get("grupo", "")).split("|")
        if ps[0] != j and not (v.get("jogo") and time.time() - v.get("t", 0) < 36 * 3600
                               and mesmo_jogo(v["jogo"], i.get("jogo"))):   # 24/12: o mesmo jogo com outro nome
            continue
        u = float(v.get("u") or 0); gu += u
        if len(ps) < 3 or _JOGO_RE.match(ps[1]):
            gm += u
        else:
            gj[ps[1]] = gj.get(ps[1], 0) + u
    lu, lm, lj = 0.0, 0.0, {}
    try:
        for ln in (PASTA / "ev_log.txt").read_text(encoding="utf-8", errors="ignore").splitlines()[-3000:]:
            p = ln.split(" | ")
            if len(p) > 3 and "✅" in ln and "TESTE" not in ln and any(_jogo_k(x) == j for x in p[1:4]):
                m = re.search(r"✅[^R]*R\$\s*([\d.]+,\d\d|[\d.]+)", ln)
                if m:
                    jg = _jogador(p[3].split(":")[0]) if len(p) > 3 else None
                    un = UNIDADE_PROP if (jg or (ln[3:5] == "12" and ln[:11] < "26/12 09:20") or _PROP_TXT.search(p[3])) else \
                        (100.0 if ln[3:5] == "12" and ln[:11] < "29/12 20:50" else UNIDADE)   # 26/12 a 29/12 a unidade era R$100
                    u = float(m.group(1).replace(".", "").replace(",", ".") if "," in m.group(1) else m.group(1)) / un
                    lu += u
                    if jg:
                        lj[jg] = lj.get(jg, 0) + u
                    else:
                        lm += u
    except Exception:
        pass
    return round(max(gu, lu), 2), round(max(gm, lm), 2), {k: round(max(gj.get(k, 0), lj.get(k, 0)), 2) for k in set(gj) | set(lj)}


ARQ_TETO_JOGOS = PASTA / "teto_jogos.json"   # 24/12 (dono: "pode passar até 6u nesse jogo"): [{"times": [...], "u": 6, "ate": "AAAA-MM-DD"}]


def _teto_merc(i):
    """teto dos mercados do jogo: 4u, ou o que o dono liberou para esse jogo (teto_jogos.json, até a data)."""
    try:
        lst = json.loads(ARQ_TETO_JOGOS.read_text(encoding="utf-8"))
    except Exception:
        return TETO_MERC_U
    j = _sem(i.get("jogo"))
    hoje = time.strftime("%Y-%m-%d")
    for x in lst:
        if x.get("ate", "9999") >= hoje and all(_sem(t) in j for t in x.get("times") or ["?"]):
            return float(x["u"])
    return TETO_MERC_U


def mesmo_mercado(i):
    """26/12 (dono: "pegou SETE apostas do mesmo mercado... não pode acontecer jamais"; depois: "pode colocar a de 2 linhas,
    mas libera os dois lados mesmo assim. Se der valor do outro lado, não tem problema. É EV+ IGUAL!"): apostas já feitas no
    MESMO jogo e MESMO mercado (título com o tempo: "Handicap asiático — 1º tempo"; prop = jogador + estatística), qualquer
    linha, lado ou casa, nas últimas 36 h."""
    f = lambda x: re.sub(r"[^a-z0-9.+-]", "", _sem(x))
    m = f(i.get("aposta_top"))
    if not m:
        return []
    out = []
    for k, v in _feitas().items():
        ps = k.split("|")
        if len(ps) < 3 or ps[1] != m or time.time() - v.get("t", 0) > 36 * 3600:
            continue
        if ps[0] == f(i.get("jogo")) or (v.get("jogo") and mesmo_jogo(v["jogo"], i.get("jogo"))):
            out.append(dict(v, sel=ps[2]))
    return out


def _linha_valor(sel):
    """quanto MELHOR para quem aposta (maior = melhor): handicap -7.5 > -9.5; mais de 2.5 > mais de 3.5; menos de 3.5 > 2.5."""
    s = re.sub(r"[^a-z0-9.+-]", "", _sem(sel))
    n = re.findall(r"[+-]?\d+(?:\.\d+)?", s)
    if not n:
        return None
    x = float(n[-1])
    return -x if s.startswith(("mais", "over")) else x


def _regra_mercado(i):
    """(motivo, teto_u): no máximo 2 apostas por jogo e mercado. Do outro lado: pode (EV+ igual). Do mesmo lado: só com
    linha MELHOR que a primeira, e as duas juntas no máximo o valor de uma aposta cheia (3u; prop 2u)."""
    ja = mesmo_mercado(i)
    if not ja:
        return None, None
    if len(ja) >= 2:
        return "já tenho 2 apostas nesse mercado desse jogo (" + ", ".join(f"{v.get('casa')} {v.get('sel')}" for v in ja) + ") — máximo 2", None
    v = ja[0]
    if v.get("grupo") != grupo(i.get("jogo"), i.get("aposta_top"), i.get("aposta_sel")):
        return None, None   # outro lado
    a, b = _linha_valor(v.get("sel")), _linha_valor(i.get("aposta_sel"))
    if a is None or b is None or b <= a:
        return f"já tenho {v.get('sel')} ({v.get('casa')}) nesse mercado — do mesmo lado, a 2ª só com linha melhor", None
    cheia = MAX_PROP_U if _jogador(i.get("aposta_top")) else MAX_U
    falta = round(cheia - float(v.get("u") or 0), 2)
    if falta < 0.25:
        return f"já tenho {v.get('u')}u em {v.get('sel')} nesse mercado — as 2 linhas juntas no máximo {cheia:g}u", None
    return None, falta


def teto_estoura(i, odd=None, max_prop=None):
    """texto do motivo se bateu um teto (None = pode). Se a nova passaria do teto, a stake fica limitada ao que falta
    (dono 23/12: "faça apostar 1.75, pra completar o teto") — vale para a aposta seguinte nesta tarefa."""
    _CAP_U.set(None)
    motivo_m, cap_m = _regra_mercado(i)
    if motivo_m:
        return motivo_m
    tot, merc, jogs = u_no_jogo(i)
    jg = _jogador(i.get("aposta_top"))
    if jg:
        ja = jogs.get(jg, 0); falta_l, nome = TETO_JOGADOR_U - ja, f"{ja:g}u nesse jogador — teto de {TETO_JOGADOR_U:g}u por jogador"
    else:
        tm = _teto_merc(i)
        ja = merc; falta_l, nome = tm - ja, f"{ja:g}u nos mercados desse jogo — teto de {tm:g}u"
    # 23/12 (dono: "não importa a quantidade de unidades NO JOGO quando a aposta é em PROPS"): prop não conta o teto do jogo
    falta_t = TETO_JOGO_U - tot if not jg else 99.0
    falta = round(min(falta_l, falta_t), 2)
    if jg:
        falta = min(falta, max_prop or MAX_PROP_U)   # 23/12: ao vivo com valor muito alto pode até 3u
    if falta < 0.25:
        return "já tenho " + (nome if falta_l <= falta_t else f"{tot:g}u nesse jogo — teto de {TETO_JOGO_U:g}u no jogo")
    _CAP_U.set(min(falta, cap_m) if cap_m is not None else falta)
    return None


def marcar_feita(i, onde, stake=None):
    d, agora = _feitas(), time.time()
    d = {k: v for k, v in d.items() if agora - v.get("t", agora) < 4 * 86400}
    k = chave_aposta(i.get("jogo"), i.get("aposta_top"), i.get("aposta_sel"))
    u = round(float(stake or 0) / unidade(i), 2) + float((d.get(k) or {}).get("u") or 0)
    d[k] = {"t": agora, "casa": onde, "u": u, "jogo": i.get("jogo"),   # 24/12: o nome do jogo (casas escrevem diferente)
        "grupo": grupo(i.get("jogo"), i.get("aposta_top"), i.get("aposta_sel"))}
    FEITAS.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


JANELA_H = 4   # 27/12: só jogos que começam em até 4 h


def filtrar(itens, cfg):
    """Mesmos filtros da aba dele (conferido: dá o mesmo "Vendo N" da tela)."""
    f = cfg.get("filtros") or {}
    off, lig = set(cfg.get("casas_off") or []), set(cfg.get("casas_ligadas") or [])
    fam = [x.partition(":") for x in str(f.get("fFam") or "").split(",") if x]
    ev_min, n_min = float(f.get("fEv") or 0) / 100, int(f.get("fN") or 0)
    conf_min = int(f.get("fConf") or 0)
    odd_min, odd_max = float(f.get("fOddMin") or 0), float(f.get("fOddMax") or 0)
    agora = datetime.now(timezone.utc)
    saida = []
    for i in itens:
        if i.get("casa") in off or (lig and i.get("casa") not in lig):
            continue
        if (i.get("ev") or 0) < ev_min or (i.get("n_sharps") or 0) < n_min or (i.get("confianca") or 0) < conf_min:
            continue
        if i.get("suspeito") and not f.get("fSus"):
            continue
        if fam and not any(a == i.get("familia") and (not b or b == i.get("lado") or (b == "outros" and i.get("lado") not in ("over", "under")))
                           for a, _, b in fam):
            continue
        odd = i.get("odd") or 0
        if (odd_min and odd < odd_min) or (odd_max and odd > odd_max):
            continue
        try:
            ini = datetime.fromisoformat(i["inicio"])
            # 27/12 (dono: "somente de jogos até 4 horas pra frente. Não pegue NBA de manhã"): jogo mais longe fica para depois
            if ini <= agora or (not i.get("ao_vivo") and ini - agora > timedelta(hours=JANELA_H)):
                continue
        except Exception:
            continue
        saida.append(i)
    return saida


LIQ_MIN_PIN = 250   # 29/12 (dono): mínimo de liquidez (MAX) da Pinnacle; à tarde: "a partir de 1.500 REAIS... 250 dólares ou mais já está legal"


ARQ_BLOQ = Path(__file__).resolve().parent / "ev_bloq_liq.json"


def _contar_bloq(i, mot):
    """29/12 (dono: "veja quantas tips a menos a gente deixou de fazer depois que limitamos a liquidez da pinna"):
    guarda cada aposta (casa que o robô pega sozinho) barrada só pela regra da Pinnacle, uma vez por id."""
    try:
        d = json.loads(ARQ_BLOQ.read_text(encoding="utf-8")) if ARQ_BLOQ.exists() else {}
        if i["id"] in d:
            return
        d[i["id"]] = {"t": time.strftime("%d/%m %H:%M"), "casa": i.get("casa"), "jogo": i.get("jogo"), "mercado": i.get("mercado"),
                      "odd": i.get("odd"), "justa": i.get("justa"), "ev": i.get("ev"), "liq": liq_pin(i), "motivo": mot}
        ARQ_BLOQ.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print("bloq liq:", repr(e))


def regras_do_dono(i):
    """None = pode; texto = por que não pega."""
    if i.get("casa") not in CASAS:
        return "casa fora da lista"
    if i.get("casa") == "luckvolt" and luck_modo() == "desligado":
        return "LuckVolt desligada (dono parou de usar)"
    if i.get("casa") == "ivibet" and (i.get("lado") == "draw" or "empate" in _sem(i.get("aposta_sel"))):
        return "Ivibet: empate não pega"
    if not i.get("justa") or (i.get("odd") or 0) < i["justa"]:
        return "odd abaixo da justa"
    # 29/12 (dono: "IMPORTANTISSIMO: jamais pegue apostas do autotracker que tiverem menos de 500$ de liquidez na Pinnacle"
    # — o "MAX $200" em vermelho): limite da Pinnacle < US$500 = não pega (limitação de conta e valor duvidoso)
    lim_pin = [float(x.get("limite")) for x in (i.get("sharps") or [])
               if x.get("nome") == "pinnacle" and isinstance(x.get("limite"), (int, float))]
    if "sharps" in i and not any(x.get("nome") == "pinnacle" for x in (i.get("sharps") or [])):   # (só AutoTracker: o modelo NBA não tem sharps)
        return "sem a Pinnacle na referência"   # 29/12 (dono: "sim, bloqueia também as sem Pinnacle")
    if "sharps" in i and not lim_pin:
        return "liquidez da Pinnacle desconhecida"
    if lim_pin and max(lim_pin) < LIQ_MIN_PIN:
        return f"liquidez da Pinnacle só US${max(lim_pin):g} (mínimo US${LIQ_MIN_PIN})"
    if (i.get("odd") or 0) < ODD_MIN:
        return "odd abaixo de 1.60"
    # 21/12 (dono): só jogo de HOJE ou AMANHÃ (horário de Brasília), nunca mais longe; sem data = não pega
    try:
        brt = timezone(timedelta(hours=-3))
        dia = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00")).astimezone(brt).date()
        if (dia - datetime.now(brt).date()).days > 1:
            return "jogo depois de amanhã"
    except Exception:
        return "sem data do jogo"
    return None


MAX_U = 3.0   # 22/12 (dono): "não faça apostas de valor maior que 3%" — teto de 3u (R$150) em toda aposta do robô (EV+, NBA, live)


def _sem_acento(x):
    return "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c))


def unidades(odd, justa):
    """¼ Kelly em unidades (1u = 1%), arredondado para baixo de 0,25 em 0,25 — igual à coluna Stake(u) do AutoTracker."""
    if not odd or not justa or odd <= 1 or odd < justa:
        return 0.0
    ev = odd / justa - 1
    return min(MAX_U, math.floor(ev / (odd - 1) / 4 * 100 * 4 + 1e-9) / 4)


def _min_ev(i):
    """odd mínima do bilhete: justa +2% (EV+) ou, numa aposta do Chasing, a fair da calculadora do Lucxs."""
    if (o := _OVR.get()) is not None:
        return max(ODD_MIN, o["min"])
    return max(ODD_MIN, i["justa"] * (1 + EV_MIN_BILHETE))


def unidades_bilhete(odd, justa):
    if (o := _OVR.get()) is not None:   # 24/12: Chasing -> stake da calculadora do Lucxs
        return o["u"]
    """23/12 (dono: "qual o problema? acabei de fazer a aposta na mão"): odd do bilhete caiu mas segue acima da justa e o
    ¼ Kelly arredondou para 0u (2,20 x justa 2,19) -> pega com o mínimo de 0,25u em vez de desistir."""
    u = unidades(odd, justa)
    u = u if u > 0 or not odd or not justa or odd < justa else 0.25
    c = _CAP_U.get()   # 23/12 (dono): perto do teto de 4u no jogo, aposta só o que completa
    return min(u, c) if c is not None and u > 0 else u


def _fmt(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


ESPORTE_TXT = {"futebol": "⚽ Futebol", "soccer": "⚽ Futebol", "basquete": "🏀 Basquete", "basketball": "🏀 Basquete",
               "tenis": "🎾 Tênis", "tennis": "🎾 Tênis", "hoquei": "🏒 Hóquei", "hockey": "🏒 Hóquei", "volei": "🏐 Vôlei",
               "futebol_americano": "🏈 Futebol americano", "beisebol": "⚾ Beisebol", "baseball": "⚾ Beisebol"}


def liq_pin(i):
    """29/12: MAX (liquidez) da Pinnacle nessa linha, em US$ (None = sem Pinnacle ou sem o número)."""
    v = [float(x["limite"]) for x in (i.get("sharps") or []) if x.get("nome") == "pinnacle" and isinstance(x.get("limite"), (int, float))]
    return max(v) if v else None


def txt_liq(i):
    if "sharps" not in i:
        return ""
    v = liq_pin(i)
    if v is None:
        return "💧 Pinnacle: sem liquidez informada" if any(x.get("nome") == "pinnacle" for x in i["sharps"]) else "💧 sem Pinnacle"
    return f"💧 Liquidez Pinnacle: US$ {v:,.0f}".replace(",", ".")


def texto(i, linha1, extra=""):
    """23/12 (dono: "deixar os avisos da automação com o padrão do Peixe Esperto"): uma informação por linha, com ícone."""
    u = unidades_bilhete(i.get("odd"), i.get("justa"))   # 23/12: aviso nunca com 0u (mínimo 0,25u se passa da justa)
    if i.get("u_fixo") is not None:   # 28/12 (dono: "nao era 0.25u?"): Chasing/Lemos = a stake da tip, não o ¼ Kelly
        u = float(i["u_fixo"])
    esp = ESPORTE_TXT.get(str(i.get("esporte") or "").lower())
    try:
        brt = timezone(timedelta(hours=-3))
        dt = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00")).astimezone(brt).strftime("%d/%m/%Y %Hh%M")
    except Exception:
        dt = ""
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",")
    linhas = [f"🏠 <b>{CASAS.get(i['casa'], i['casa'])}</b> · {linha1}", f"🆚 {i.get('jogo')}", esp or "",
              f"📌 {i.get('mercado')}", f"🏷️ {f2(i.get('odd'))} · justa {f2(i.get('justa'))}",
              f"📈 EV {i.get('ev', 0) * 100:.1f}%".replace(".", ","), txt_liq(i), f"🔴 {u:g}u".replace(".", ","),
              f"💰 R$ {_fmt(u * unidade(i))}", f"📆 {dt}" if dt else "", f"🏆 {i.get('liga')}" if i.get("liga") else ""]
    return "\n".join(x for x in linhas if x) + (f"\n{extra}" if extra else "") + f"\n🔗 {link(i)}"


def quando(i):
    """22/12 (dono): data e hora do jogo no aviso, horário de Brasília ("hoje 23:00", "amanhã 14:30", "24/12 20:00")."""
    try:
        brt = timezone(timedelta(hours=-3))
        d = datetime.fromisoformat(str(i.get("inicio")).replace("Z", "+00:00")).astimezone(brt)
        n = (d.date() - datetime.now(brt).date()).days
        return f"{'hoje' if n == 0 else 'amanhã' if n == 1 else d.strftime('%d/%m')} {d:%H:%M}"
    except Exception:
        return ""


def link(i):
    if i.get("casa") == "betou":
        return f"https://betou.fun/sports#/event/{i.get('evento_id')}"
    return (i.get("bilhete") or {}).get("link") or i.get("url")


DK_STAT = {"pontos": "PTS", "rebotes": "REB", "assistencias": "AST", "cestas_3": "3PT", "pts_reb_ast": "PRA",
           "pts_reb": "PR", "pts_ast": "PA", "reb_ast": "RA"}
_dk_env = [0.0]


def _dk_indice(itens):
    """22/12 (dono: "DraftKings como 3ª fonte da justa"): a DraftKings bloqueia fora dos EUA; o AutoTracker já traz a justa dela
    nas props da NBA. Só linha com as DUAS odds (sem estimativa). Chave: nome (palavras em ordem) | estatística | linha."""
    o = {}
    for i in itens:
        ch = i.get("chave") or []
        if len(ch) < 4 or ch[0] != "prop" or i.get("esporte") != "basquete" or ch[1] not in DK_STAT:
            continue
        for sh in i.get("sharps") or []:
            j = sh.get("justas") or {}
            if sh.get("nome") == "draftkings" and not sh.get("alt") and len(sh.get("odds") or {}) == 2 and j.get("over") and j.get("under"):
                k = f"{' '.join(sorted(str(ch[2]).split()))}|{DK_STAT[ch[1]]}|{float(ch[3])}"
                o[k] = {"over": j["over"], "under": j["under"], "t": sh.get("t_origem") or time.time()}
    return o


def _dk_enviar(o):
    import subprocess
    subprocess.run(["ssh", "-i", str(Path.home() / ".ssh" / "vps_bot"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes",
                    config.TRACK_SERVIDOR, "cat > /opt/cupula/modelo_nba/dk_justas.tmp && mv /opt/cupula/modelo_nba/dk_justas.tmp /opt/cupula/modelo_nba/dk_justas.json"],
                   input=json.dumps({"t": time.time(), "linhas": o}), text=True, capture_output=True, timeout=40)


class Leitor:
    def __init__(self, bot):
        self.bot = bot
        self.pagina = None

    async def _pag(self):
        if self.pagina is None or self.pagina.is_closed():
            ctx = self.bot.contextos.get(CONTA) or await self.bot.abrir_navegador(CONTA)
            self.pagina = await ctx.new_page()
            await self.pagina.goto("https://www.autotracker.app.br/oportunidades", wait_until="domcontentloaded", timeout=60000)
            await self.pagina.wait_for_timeout(4000)
        return self.pagina

    async def lista(self):
        g = await self._pag()
        r = await g.evaluate(JS, _tk_srv[0] or None)
        if r.get("erro") and time.time() - _tk_srv[1] > 60:   # 22/12: login do PC venceu -> usa o login feito na tela do servidor
            _tk_srv[1] = time.time()
            novo = await asyncio.to_thread(_token_servidor)
            if novo:
                _tk_srv[0] = novo
                r = await g.evaluate(JS, novo)
        if r.get("erro"):
            self.pagina = None
            raise RuntimeError(f"AutoTracker respondeu {r['erro']} (login/token vencido?)")
        try:   # 22/12: cópia da última lista crua (o Claude confere o que veio)
            (PASTA / "ev_ultima_lista.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
        except Exception:
            pass
        if time.time() - _dk_env[0] > 120:   # justa da DraftKings para o modelo NBA, a cada 2 min
            _dk_env[0] = time.time()
            try:
                await asyncio.to_thread(_dk_enviar, _dk_indice(r["itens"]))
            except Exception as e:
                print("DK:", repr(e))
        return filtrar(r["itens"], r["cfg"])


JS_BETOU_CLICA = r"""async ([cab, rot]) => {
  const nz = x => (x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
  let all = []; const walk = r => { for (const e of r.querySelectorAll('*')) { all.push(e); if (e.shadowRoot) walk(e.shadowRoot); } };
  walk(document);
  const todos = all.find(e => e.tagName === 'BUTTON' && nz(e.textContent) === 'todos');
  if (todos) { todos.click(); await new Promise(r => setTimeout(r, 2500)); all = []; walk(document); }
  for (const b of all.filter(e => /OddBoxButton/.test((e.className || '').toString()))) {
    let m = b, h = '';
    for (let k = 0; k < 8 && m; k++) { m = m.parentElement;
      const hh = m && [...m.querySelectorAll('*')].find(x => /MarketHeader|MarketTitle|MarketName/i.test((x.className || '').toString()));
      if (hh) { h = nz(hh.textContent); break; } }
    // cab terminando em "*" = começo do nome; senão o nome inteiro (sem o "BB" do fim)
    if (cab.endsWith('*') ? !h.startsWith(cab.slice(0, -1)) : h.replace(/bb$/, '').trim() !== cab) continue;
    const o = b.querySelector('[class*="OddValue"]'); const ot = nz(o ? o.textContent : '');
    let lab = nz(b.textContent); if (ot && lab.endsWith(ot)) lab = lab.slice(0, lab.length - ot.length).trim();
    if (lab === nz(rot)) { b.click(); return h + ' : ' + lab + ' @' + ot; }
  }
  return null; }"""


async def _betou_clicar(page, i):
    """23/12 (dono: "nesses casos não consegue pegar a aposta montando manualmente?"): o link do AutoTracker (código de
    reserva da Betou) às vezes não põe nada no bilhete -> clica a linha na página do jogo (aba Todos). Só basquete, jogo
    inteiro (vencedor, handicap, total): é o formato que conferi na página. A conferência do bilhete continua igual."""
    ch, lado = list(i.get("chave") or []), i.get("lado")
    esp = i.get("esporte")
    if not ch:
        return None
    vg = lambda v: f"{v:g}".replace(".", ",")
    md = lambda: f"{'mais' if lado == 'over' else 'menos'} de {vg(float(ch[1]))}"
    if esp == "basquete":
        if ch[0] in ("ml", "ml2") and lado in ("home", "away"):
            cab, rot = "vencedor (incluindo*", "1" if lado == "home" else "2"
        elif ch[0] == "ah" and len(ch) > 1 and lado in ("home", "away"):
            v = float(ch[1]) if lado == "home" else -float(ch[1])
            cab, rot = "handicap (incluindo*", f"{'1' if lado == 'home' else '2'} {('+' if v > 0 else '') + vg(v) if v else '0'}"
        elif ch[0] == "total" and len(ch) > 1 and lado in ("over", "under"):
            cab, rot = "total (incluindo*", md()
        else:
            return None
    elif esp == "futebol":   # 23/12 (dono: "faz o clique na Betou funcionar no futebol também"): os mercados que vi na página
        if ch[0] in ("ml3", "ml3_rt") and lado in ("home", "away", "draw"):
            cab, rot = "vencedor do encontro", {"home": "1", "away": "2", "draw": "empate"}[lado]
        elif ch[0] in ("total", "total_rt") and len(ch) > 1 and lado in ("over", "under"):
            cab, rot = "total de gols", md()
        elif ch[0] in ("btts", "btts_rt") and lado in ("yes", "no"):
            cab, rot = "ambas equipes marcam", "sim" if lado == "yes" else "nao"
        else:
            return None
    else:
        return None
    for _ in range(5):   # a página da Betou demora a mostrar os mercados
        try:
            r = await page.evaluate(JS_BETOU_CLICA, [cab, rot])
            if r:
                return r
        except Exception as e:
            print("betou clicar:", repr(e))
        await page.wait_for_timeout(3000)
    return None


async def apostar_betou(bot, i, stake_u_max=None, u_fixo=None, minimo=None, real=None):
    """(24/12: u_fixo/minimo/real = Chasing -> Betou: stake da calculadora do Lucxs, mínimo = fair, modo do /chasing)"""
    """Abre o link de bilhete do AutoTracker na Betou (já traz a seleção), confere tudo e aposta (ou só monta, no teste)."""
    page = await bot.obter_pagina(CONTA, "betou")
    if not await P._limpar_bilhete(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar"
    await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(5000)
    await P.fechar_popups(page)
    s, logada = await P.ler_saldo(page)
    if not logada:
        return False, "Betou da principal não está logada"
    await P._abrir_bilhete(page)
    try:
        await page.wait_for_selector(P.SEL["slip_odd"], timeout=8000)
    except Exception:
        cl = await _betou_clicar(page, i)
        if not cl:
            return False, "🚫 essa linha não está mais na Betou (o link veio vazio e a página do jogo não tem essa linha, só a principal) — pulei"
        print("betou: cliquei na página:", cl)
        await page.wait_for_timeout(2000)
        await P._abrir_bilhete(page)
        try:
            await page.wait_for_selector(P.SEL["slip_odd"], timeout=8000)
        except Exception:
            return False, f"o link não colocou a aposta e o clique na página ({cl}) também não"
    caixas = page.locator(P.SLIP + ' [class*="BetSlipSelectionBox"] [class*="OddValue-sc-"]:visible')
    if await caixas.count() != 1:
        await P._limpar_bilhete(page)
        return False, f"o bilhete ficou com {await caixas.count()} seleções — limpei"
    txt = _sem(await P._txt(page, P.SLIP + ' [class*="BetSlipSelectionBox"]'))
    sel = _sem(i.get("aposta_sel"))
    nums = re.findall(r"\d+(?:\.\d+)?", sel.replace(",", "."))
    pal = [w for w in re.findall(r"[a-z]{4,}", sel) if w not in ("mais", "menos", "over", "under")]
    txt_n = txt.replace(",", ".")
    if any(n not in txt_n for n in nums) or (pal and not any(w in txt for w in pal)):
        await P._limpar_bilhete(page)
        return False, f"a seleção no bilhete não confere com a aposta ({txt[:90]})"
    odd = P._odd_txt(await page.locator(P.SEL["slip_odd"]).first.inner_text())
    lim = minimo if minimo is not None else _min_ev(i)
    if odd is None or odd < lim - 1e-9:
        await P._limpar_bilhete(page)
        return False, f"odd no bilhete {odd} abaixo do mínimo {lim:.3f} — NÃO peguei"
    u = u_fixo if u_fixo is not None else unidades_bilhete(odd, i["justa"])
    stake = round(u * unidade(i), 2)
    if stake <= 0:
        await P._limpar_bilhete(page)
        return False, "stake 0 com a odd do bilhete"
    if s is not None and s < stake:
        await P._limpar_bilhete(page)
        return False, f"saldo R$ {_fmt(s)}, precisa de R$ {_fmt(stake)}"
    campo = page.locator(P.SEL["slip_stake"]).first
    await P.clicar(page, campo)
    await campo.fill("")
    await campo.type(P._fmt_valor(stake), delay=40)
    await page.wait_for_timeout(500)
    total = P._odd_txt(await P._txt(page, P.SEL["slip_total"]))
    for _ in range(3):   # 26/12 (Istanbul Utku, Betou "valor no bilhete (None)"): o total às vezes demora a aparecer
        if total is not None:
            break
        await page.wait_for_timeout(800)
        total = P._odd_txt(await P._txt(page, P.SEL["slip_total"]))
    if total is None or abs(total - stake) > 0.01:
        await P._limpar_bilhete(page)
        if total is not None and total < stake:   # 23/12 (dono): "quando a betou limitar assim pode pular, só me avise"
            return False, f"🚫 a Betou limitou esse jogo a R$ {_fmt(total)} (pedi R$ {_fmt(stake)}) — pulei"
        return False, f"valor no bilhete ({total}) diferente do pedido ({stake})"
    if not (real if real is not None else modo() == "real"):
        await page.wait_for_timeout(800)
        await P._limpar_bilhete(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, R$ {_fmt(stake)} @ {odd} — NÃO apostei"
    await P.clicar(page, page.locator(P.SEL["botao_apostar"]).first)
    so = type("SO", (), {"casa": "betou", "odd": odd})()
    r = await P._esperar_resultado(page, so, stake, odd, P.SLIP, P._limpar_bilhete)
    if r.ok and s is not None:
        SALDOS["betou"] = (round(s - stake, 2), time.time())
    return r.ok, (f"R$ {_fmt(stake)} @ {odd}" + (f" · ID {r.aposta_id}" if r.aposta_id else "")) if r.ok else r.msg, stake, odd


# ---- 23/12 (dono: "vamos automatizar essa aqui também"): Betako ----
# O link do AutoTracker (…/esportes?jogo=X&boletim=SEL) põe a seleção exata no cupom (.sb-slip), igual à Betou.
BK_SLIP = ".sb-slip"
BETAKO_PRONTA = True    # 23/12: logada no robô (saldo no topo, botão .betslip-cta "APOSTAR")


async def _bk_txt(page, sel):
    # 23/12 (tênis Gschiel: cupom lido vazio "()"): lê todos os elementos (innerText ou textContent), com 2 tentativas
    for _ in range(3):
        try:
            t = await page.evaluate("s => [...document.querySelectorAll(s)].map(e => (e.innerText || e.textContent || '')).join(' ')", sel)
            t = (t or "").replace("\n", " ").strip()
            if t:
                return t
        except Exception:
            pass
        await page.wait_for_timeout(1000)
    return ""


def _bk_guardar(txt, i):
    try:
        (PASTA / f"bk_erro_{time.strftime('%d%m_%H%M%S')}.txt").write_text(f"{i.get('jogo')} | {i.get('aposta_top')}: {i.get('aposta_sel')} | {i.get('url')}\n\n{txt}", encoding="utf-8")
    except Exception:
        pass


async def _bk_limpar(page, casa="betako"):
    if casa == "futamina":   # 28/12: lixeira "Limpar boletim", sem confirmação
        try:
            b = page.locator(BK_SLIP + ' button[aria-label="Limpar boletim"]')
            if await b.count():
                await b.first.click(timeout=4000)
                await page.wait_for_timeout(800)
            return await page.locator(BK_SLIP + " .sb-sel").count() == 0
        except Exception:
            return False
    try:
        b = page.locator(BK_SLIP + ' button[aria-label="Remover todas as seleções"], ' + BK_SLIP + ' button[title="Remover todas as seleções"]')
        if await b.count():
            await b.first.click(timeout=4000)
            await page.wait_for_timeout(800)
            for t in ("Confirmar", "Sim", "Remover"):   # se pedir confirmação
                c = page.get_by_role("button", name=re.compile(rf"^\s*{t}\s*$", re.I))
                if await c.count():
                    await c.first.click(timeout=2000)
                    break
        return await page.locator(BK_SLIP + " .betslip-x").count() == 0
    except Exception:
        return False


async def _bk_saldo(page):
    """(R$, logada). Logada = o cupom/cabeçalho não pede para entrar."""
    t = await page.evaluate("() => document.body.innerText")
    logada = not re.search(r"ENTRAR PARA APOSTAR", t) and not re.search(r"\n\s*CADASTRE-SE\s*\n\s*ENTRAR\s*\n", t)
    m = re.search(r"(?:saldo|carteira)[^\dR]{0,30}R\$\s*([\d.]+,\d{2})", t, re.I) or re.search(r"R\$\s*([\d.]+,\d{2})", t[:600])
    return (float(m.group(1).replace(".", "").replace(",", ".")) if m else None), logada


ARQ_BK_BLOQ = PASTA / "bk_bloqueio.json"   # 28/12: a Betako (Cloudflare) bloqueou o endereço do servidor (403) — NÃO contornamos


def bk_bloqueio():
    try:
        return json.loads(ARQ_BK_BLOQ.read_text(encoding="utf-8"))
    except Exception:
        return {}


def bk_pausada():
    """True = a Betako está bloqueando e ainda não deu 1 h da última tentativa (não bate na porta à toa)."""
    b = bk_bloqueio()
    espera = 900 if b.get("tipo") == "verificacao" else 3600   # 28/12: verificação: confere se o dono já passou; 30/12: 5->15 min (cada nova tentativa abria outro jogo na aba e reiniciava a verificação que o dono estava fazendo)
    return bool(b.get("desde")) and time.time() - float(b.get("tentou") or 0) < espera


async def _bk_ve_bloqueio(bot, page):
    """Confere se a página é o bloqueio do Cloudflare. Marca/desmarca o estado e avisa 1 vez quando bloqueia e quando volta."""
    async def _ler():
        try:
            return ((await page.title()) + " " + (await page.evaluate("document.body ? document.body.innerText.slice(0, 300) : ''"))).lower()
        except Exception:
            return ""
    _CF = ("um momento", "just a moment", "verificação de segurança", "verify you are human", "you have been blocked", "attention required")
    tl = await _ler()
    for _ in range(12):   # 28/12 (Al Khaleej 09:41): a tela "Um momento…" do Cloudflare passa sozinha em ~3 s -> espera até 30 s
        if not any(x in tl for x in _CF):
            break
        await page.wait_for_timeout(2500)
        tl = await _ler()
    b = bk_bloqueio()
    if any(x in tl for x in ("um momento", "just a moment", "verificação de segurança", "verify you are human")):
        # 28/12 (dono: "passar o cloudfare manualmente sempre que você pedir"): pede pelo celular, 1 vez a cada 30 min
        b.update(desde=b.get("desde") or time.time(), tentou=time.time(), tipo="verificacao")
        if time.time() - float(b.get("pediu") or 0) > 1800:
            b["pediu"] = time.time()
        ARQ_BK_BLOQ.write_text(json.dumps(b), encoding="utf-8")
        if b["pediu"] == b["tentou"]:
            try:
                import subprocess
                subprocess.run("W=$(DISPLAY=:99 xdotool search --name 'betako|Um momento' | tail -1); [ -n \"$W\" ] && DISPLAY=:99 xdotool windowraise $W",
                               shell=True, timeout=10)
            except Exception:
                pass
            await bot.avisar("🛡️ A Betako pediu a verificação do Cloudflare. Abra a tela e toque em \"Confirme que é humano\":\n"
                             "https://150-230-229-46.sslip.io/tela/vnc.html?path=tela/websockify&autoconnect=1&resize=off")
        return True
    if "you have been blocked" in tl or "attention required" in tl:
        primeira = not b.get("desde")
        b.update(desde=b.get("desde") or time.time(), tentou=time.time())
        ARQ_BK_BLOQ.write_text(json.dumps(b), encoding="utf-8")
        if primeira:
            await bot.avisar("🚫 A Betako bloqueou o servidor (proteção Cloudflare, erro 403). Não vou contornar: paro de tentar e "
                             "confiro 1 vez por hora; quando liberar, aviso e volto a apostar lá.")
        return True
    if b.get("desde"):
        ARQ_BK_BLOQ.unlink(missing_ok=True)
        await bot.avisar("✅ A Betako liberou o servidor de novo: voltei a apostar lá.")
    return False


async def apostar_betako(bot, i, teste=False):
    if i.get("casa") == "futamina":   # 28/12: a Futamina é clone da Betako (mesma página e cupom)
        r = await _apostar_bk(bot, i, teste, "futamina")
        return (r[0], str(r[1]).replace("Betako", "Futamina"), *r[2:])
    return await _apostar_bk(bot, i, teste, "betako")


async def _apostar_bk(bot, i, teste, casa):
    # 28/12: a Futamina tem o mesmo site, mas o cupom com outros nomes (.sb-sel / .sb-pill / button.sb-place)
    FT = casa == "futamina"
    X, ODDS, CTA = (".sb-sel", ".sb-pill", "button.sb-place") if FT else (".betslip-x", ".betslip-bar__odds", "button.betslip-cta")
    if casa == "betako" and bk_pausada():   # 30/12: verificação/bloqueio pendente: não abre jogo na aba (reiniciava a verificação que o dono estava fazendo)
        return False, "🛡️ a Betako está pedindo a verificação do Cloudflare — NÃO tentei (abra a tela)"
    page = await bot.obter_pagina(bot.CONTA_FT if casa == "futamina" else bot.CONTA_BK, casa)   # 28/12: Chrome do servidor
    n = 0
    for tent in range(2):   # 23/12: 1ª aposta real veio com o cupom vazio (a página demorou) -> espera mais e tenta de novo
        if tent:
            await page.goto("about:blank")
        try:
            await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
        except Exception as e:   # 26/12 (Kelly Oubre 18:42): a Betako não carregou em 40 s uma vez -> tenta de novo
            if tent or "Timeout" not in repr(e):
                raise
            print("betako: página não carregou em 40 s, tentando de novo")
            continue
        if casa == "betako" and await _bk_ve_bloqueio(bot, page):
            return False, "🚫 a Betako está bloqueando o servidor (Cloudflare) — NÃO tentei"
        if casa == "futamina" and re.search(r"Just a moment|Um momento|Confirme que é humano|Sorry, you have been blocked", await page.title() + (await page.evaluate("() => document.body.innerText.slice(0, 400)"))):
            return False, "🛡️ a Futamina pediu a verificação do Cloudflare — NÃO tentei (abra a tela)"
        for _ in range(15):
            await page.wait_for_timeout(1000)
            n = await page.locator(BK_SLIP + f" {X}").count()
            if n:
                break
        if n:
            await page.wait_for_timeout(1500)
            n = await page.locator(BK_SLIP + f" {X}:visible").count() or await page.locator(BK_SLIP + f" {X}").count()
            break
    s, logada = await _bk_saldo(page)
    if not logada:
        return False, "Betako da principal não está logada"
    if n != 1:
        await _bk_limpar(page, casa)
        return False, (f"o cupom ficou com {n} seleções — limpei" if n else "a seleção não entrou no cupom (a linha saiu ou mudou na Betako)")
    txt = _sem(await _bk_txt(page, BK_SLIP))
    nome = [w for w in re.findall(r"[a-z]{4,}", _sem(i.get("aposta_sel"))) if w not in ("mais", "menos", "over", "under")]
    if nome and not any(w in txt for w in nome) and i.get("familia") not in ("total",):
        _bk_guardar(txt, i)
        await _bk_limpar(page, casa)
        return False, f"a seleção no cupom não confere com a aposta ({txt[:160]})"
    nums = re.findall(r"\d+(?:\.\d+)?", _sem(i.get("aposta_sel")).replace(",", "."))
    # 29/12 (Paulistano -0.5 1º tempo, 09:36): a Betako põe o handicap -0.5 como "handicap 1x2 0.0" do mesmo time
    # (vencer = mesma aposta); só -0.5 <-> 0.0 de 3 vias (o +0.5 seria vencer OU empatar: outra aposta)
    if re.search(r"(?<![\d.])-0\.5\b", _sem(i.get("aposta_sel")).replace(",", ".")) and re.search(r"handicap 1x2 0\.0\b", txt):
        nums = []
    # 29/12 (Elitzur Ashkelon +0.5 1º tempo, 13:42): o +0.5 asiático = "chance dupla: <time> ou empate" (vencer ou empatar)
    m_dc = re.search(r"([a-z0-9 .'-]{3,60}?) ou empate", txt)
    if re.search(r"(?<![\d.])\+0\.5\b", _sem(i.get("aposta_sel")).replace(",", ".")) and "chance dupla" in txt and m_dc \
            and nome and any(w in m_dc.group(1)[-30:] for w in nome):
        nums = []
    if any(n_ not in txt.replace(",", ".") for n_ in nums):
        _bk_guardar(txt, i)
        await _bk_limpar(page, casa)
        return False, f"a linha no cupom não confere com a aposta ({txt[:160]})"
    odd = P._odd_txt(await _bk_txt(page, BK_SLIP + f" {ODDS}"))
    if odd is None or odd < _min_ev(i):
        await _bk_limpar(page, casa)
        return False, f"odd no cupom {odd} abaixo da justa (+2%) {i['justa']:.3f} — NÃO peguei"
    stake = round(unidades_bilhete(odd, i["justa"]) * unidade(i), 2)
    if stake <= 0:
        await _bk_limpar(page, casa)
        return False, "stake 0 com a odd do cupom"
    if s is not None and s < stake:
        await _bk_limpar(page, casa)
        return False, f"saldo R$ {_fmt(s)}, precisa de R$ {_fmt(stake)}"
    campo = page.locator(BK_SLIP + ' input[placeholder="0,00"]:visible').first
    if not await campo.count():   # cupom recolhido (dock): abre
        try:
            await page.locator(".betslip-bar:visible").first.click(timeout=4000)
            await page.wait_for_timeout(1200)
        except Exception:
            pass
    if not await campo.count():
        await _bk_limpar(page, casa)
        return False, "não achei o campo de valor do cupom da Betako"
    try:
        await campo.scroll_into_view_if_needed(timeout=3000)
        await campo.click(timeout=3000)
    except Exception:   # algo na frente do campo: escreve direto
        await campo.evaluate("e => e.focus()")
    async def _escrever(valor):
        await campo.fill("")
        await campo.type(f"{valor:.2f}".replace(".", ","), delay=40)
        await page.wait_for_timeout(700)
        return P._odd_txt(await campo.input_value())
    v = await _escrever(stake)
    if v is None:   # 29/12: ao vivo o cupom às vezes se redesenha e o campo volta vazio: escreve de novo uma vez
        await page.wait_for_timeout(1500)
        if not await campo.count():
            await _bk_limpar(page, casa)
            return False, "o cupom da Betako se fechou ao digitar o valor (ao vivo) — NÃO apostei"
        v = await _escrever(stake)
    if v is None or abs(v - stake) > 0.01:
        await _bk_limpar(page, casa)
        return False, f"valor no cupom ({v}) diferente do pedido ({stake})"
    bt = page.locator(BK_SLIP + f" {CTA}:visible").first   # 23/12: há um cupom escondido (dock) com outro botão
    if FT:   # a Futamina vem com "Aceitar qualquer cotação": troca para "só cotações maiores"
        try:
            dd = page.locator(BK_SLIP + " .sb-dd__btn").first
            if await dd.count() and "maiores" not in _sem(await dd.inner_text()):
                await dd.click(timeout=3000)
                await page.wait_for_timeout(500)
                await page.get_by_role("option", name=re.compile(r"só cotações maiores", re.I)).first.click(timeout=3000)
                await page.wait_for_timeout(400)
            if "maiores" not in _sem(await dd.inner_text()):
                await _bk_limpar(page, casa)
                return False, "não consegui marcar 'aceitar só cotações maiores' no cupom — NÃO apostei"
        except Exception as e:
            await _bk_limpar(page, casa)
            return False, f"não consegui marcar 'aceitar só cotações maiores' ({e!r})"[:200]
    if teste or modo() != "real" or not BETAKO_PRONTA:
        hab = await bt.is_enabled() if await bt.count() else None
        await _bk_limpar(page, casa)
        return True, f"🧪 TESTE: cupom montado e conferido, R$ {_fmt(stake)} @ {odd} (saldo {s}, botão apostar {'ativo' if hab else hab}) — NÃO apostei", stake, odd
    # 25/12 (dono, Grimes ao vivo "cliquei em Apostar mas a Betako não confirmou": "ele fica fechado, mas se voce ficar de
    # olho ele logo volta"): no ao vivo a Betako tranca o mercado por alguns segundos. Espera destrancar (até 60 s) e clica de
    # novo (até 3 vezes). Antes de cada novo clique confere o saldo: se caiu o valor da aposta, a anterior entrou (não repete).
    # 25/12 (Kumamoto x Saitama, "trancado" com o botão ativo): era a Betako avisando "o valor máximo por aposta para a sua
    # conta é R$ 50,00" (pedi R$ 92,50) -> igual à Betou/Ivibet: limitou, pula e avisa
    # 26/12 (dono, Kobe Sanders R$ 87,50 com limite R$ 50: "quando der o limite de 50 reais da conta, pode passar os 50
    # reais"): com o limite da conta, aposta o limite (o aviso às vezes só aparece depois de um instante ou do clique)
    nota_lim = ""

    async def _limite():
        nonlocal stake, nota_lim
        lim = re.search(r"valor maximo por aposta[^\d]{0,40}r\$\s*([\d.]+,\d{2})", _sem(await _bk_txt(page, BK_SLIP)))
        if not lim:
            return None
        mx = P._odd_txt(lim.group(1).replace(".", ""))
        if not mx or mx <= 0 or mx >= stake - 0.01:
            return None
        v2 = await _escrever(mx)
        if v2 is None or abs(v2 - mx) > 0.01:
            await _bk_limpar(page, casa)
            return f"a Betako limitou a R$ {lim.group(1)} e não consegui escrever esse valor — NÃO apostei"
        nota_lim = f" (limite da conta: pedi R$ {_fmt(stake)})"
        stake = mx
        return ""
    await page.wait_for_timeout(1500)
    r_lim = await _limite()
    if r_lim:
        return False, r_lim
    fim = time.time() + 60
    _trancado = r"suspens|bloquead|indispon|fechad|trancad|travad"
    for tent in range(3):
        while True:
            pronto = await bt.count() and await bt.is_enabled() and not re.search(_trancado, _sem(await _bk_txt(page, BK_SLIP)))
            if pronto or time.time() > fim:
                break
            await page.wait_for_timeout(1000)
        if not pronto:
            break
        if tent:
            s2, _ = await _bk_saldo(page)
            if s is not None and s2 is not None and s2 <= s - stake + 0.01:
                SALDOS[casa] = (s2, time.time())
                return True, f"R$ {_fmt(stake)} @ {odd}{nota_lim} (o saldo caiu: a aposta entrou)", stake, odd
            if not await page.locator(BK_SLIP + f" {X}").count():
                return False, "cliquei em Apostar, o cupom esvaziou mas o saldo não caiu. CONFIRA NA CASA."
        r_lim = await _limite()
        if r_lim:
            return False, r_lim
        try:
            await bt.click(timeout=6000)
        except Exception:   # algo na frente do botão: clica pelo próprio elemento
            await bt.evaluate("e => e.click()")
        for _ in range(30):
            await page.wait_for_timeout(500)
            t = await page.evaluate("() => document.body.innerText")
            if re.search(r"saldo insuficiente|fundos insuficientes", t, re.I):
                return False, "💸 SALDO INSUFICIENTE — NÃO entrou"
            if re.search(r"(odd|cota[çc][ãa]o)s? (mudou|mudaram|alterad)|aceitar (as )?altera", t, re.I):
                await _bk_limpar(page, casa)
                return False, "a odd mudou na hora — NÃO apostei"
            if re.search(r"aposta (foi )?(feita|realizada|aceita|confirmada)|sucesso|confirmando", t, re.I):
                # 26/12 (Poeltl REB 6.5 ao vivo, R$ 37,50): a Betako mostra o bilhete "CONFIRMANDO" e só depois aceita ou
                # RECUSA ("O mercado foi suspenso durante a confirmação. O valor voltou para o seu saldo") — e a odd do bilhete
                # pode ser outra (2.05 lida, 1.87 no bilhete). Espera a resposta final (até 40 s) antes de dizer que entrou.
                fim_c = time.time() + 40; t2 = t
                while time.time() < fim_c:
                    t2 = await page.evaluate("() => document.body.innerText")
                    if re.search(r"recusad|suspenso durante a confirma|valor voltou para o seu saldo|n[ãa]o foi aceita", t2, re.I):
                        await _bk_limpar(page, casa)
                        return False, "a Betako RECUSOU na confirmação (mercado suspenso, o valor voltou para o saldo) — NÃO entrou"
                    if not re.search(r"confirmando", t2, re.I):
                        break
                    await page.wait_for_timeout(1000)
                else:
                    # 26/12 (Daniss Jenkins ao vivo): ficou "CONFIRMANDO" e depois o cupom voltou com a seleção "Suspensa" e o botão
                    # APOSTAR de novo -> não entrou. Confere pelo saldo, limpa o cupom (senão a próxima aposta vira múltipla) e avisa.
                    s2, _ = await _bk_saldo(page)
                    if s is not None and s2 is not None and s2 <= s - stake + 0.01:
                        SALDOS[casa] = (s2, time.time())
                        return True, f"R$ {_fmt(stake)} @ {odd}{nota_lim} (demorou a confirmar, mas o saldo caiu: a aposta entrou)", stake, odd
                    await _bk_limpar(page, casa)
                    return False, ("a Betako ficou 40 s confirmando e não aceitou (o saldo não caiu"
                                   + (", a seleção ficou suspensa" if re.search(r"suspens", t2, re.I) else "") + ") — NÃO entrou")
                # 28/12 (Lemos McFadden @2.15): a lista "Minhas apostas" tem OUTRAS apostas — a 1ª "Simples" era o Ferro Carril
                # @1.72 e o Track ficou com a odd errada. Só vale o bloco que tem a seleção desta aposta.
                odd_b = None
                alvo = _sem_acento(str(i.get("aposta_sel") or "")).lower()
                for bloco in re.split(r"(?=Simples\s*R\$)", t2):
                    m_o = re.match(r"Simples\s*R\$\s*[\d.,]+\s*(?:[A-ZÇÃÕÉ ]+\s*)?(\d+[.,]\d+)", bloco)
                    if m_o and alvo and alvo in _sem_acento(bloco[:400]).lower():
                        odd_b = P._odd_txt(m_o.group(1))
                        break
                nota_o = ""
                if odd_b and odd and 0.005 < abs(odd_b - odd) < 0.6:   # longe demais = é outro bilhete da lista
                    nota_o = f" (odd do bilhete @{odd_b}, a lida era @{odd})"; odd = odd_b
                if s is not None:
                    SALDOS[casa] = (round(s - stake, 2), time.time())
                return True, f"R$ {_fmt(stake)} @ {odd}{nota_lim}{nota_o}", stake, odd
    s2, _ = await _bk_saldo(page)
    if s is not None and s2 is not None and s2 <= s - stake + 0.01:
        SALDOS[casa] = (s2, time.time())
        return True, f"R$ {_fmt(stake)} @ {odd}{nota_lim} (o saldo caiu: a aposta entrou)", stake, odd
    if await page.locator(BK_SLIP + f" {X}").count():
        try:   # 25/12: guarda como o cupom estava (para conferir se era trancado mesmo)
            _bk_guardar(f"[trancado: botão {await bt.count()} ativo {await bt.is_enabled() if await bt.count() else None}] "
                        + _sem(await _bk_txt(page, BK_SLIP)), i)
        except Exception:
            pass
        await _bk_limpar(page, casa)
        return False, ("a Betako ficou com o mercado trancado por 1 min (ao vivo) — NÃO apostei" if not pronto else
                       "cliquei 3 vezes em Apostar e a Betako não confirmou (o cupom continua lá) — NÃO entrou")
    return False, "cliquei em Apostar mas a Betako não confirmou. CONFIRA NA CASA."


# ---- 24/12 (dono: "luckvolt, veja se dá pra automatizar"): LuckVolt pela API do próprio site (na aba logada do navegador principal) ----
# Aposta = POST /api/apostas {modo:"simples", valor, pagar:"real", aceitar:"maior", sels:[{esp, fid, m, v, h, odd}]}.
# Futebol: link /jogo/<fid> e a seleção vai SEM "esp"; outros esportes: /esportes/<esp>/<slug>-<fid>. m = código do mercado que o
# AutoTracker manda no "mapa" (luckvolt:<m>@<esporte>). v/h: testa as combinações possíveis pelo CUPOM (POST /api/cupom + GET
# /api/cupom?c=), que devolve a seleção e a odd atual SEM apostar, e fica com a que bate com a odd do AutoTracker.
# Modo próprio em luck_modo.txt (/luck real | /luck teste): começa em TESTE mesmo com o EV+ em real.
LUCK = "https://luckvolt-b3.com"
ARQ_LUCK_MODO = PASTA / "luck_modo.txt"


_LUCK_CUPONS = {"t": 0.0, "n": 0}


def luck_modo():
    try:
        m = ARQ_LUCK_MODO.read_text(encoding="utf-8").strip()
        return m if m in ("real", "desligado") else "teste"   # 26/12 (dono: "luckvolt vou parar de usar"): desligado
    except Exception:
        return "teste"


_LUCK_JS = """async (pedido) => {
  const j = async (u, corpo) => { const r = await fetch(u, corpo ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(corpo)} : {});
                                  let x = {}; try { x = await r.json(); } catch (e) {} x._status = r.status; return x; };
  if (pedido.eu) return await j('/api/eu');
  if (pedido.mercados) return await j('/api/esportes/' + pedido.mercados);
  if (pedido.times) { const x = await j('/api/af/fixtures?id=' + pedido.times); return ((x.response || [])[0] || {}).teams || {}; }
  if (pedido.evento) return await j('/api/esportes/' + pedido.evento[0] + '/' + pedido.evento[1]);   // 24/12: jogo inteiro (com as props)
  if (pedido.cupom) { const c = await j('/api/cupom', {sels: [pedido.cupom]}); if (!c.codigo) return {erro: c.erro || 'cupom inválido'};
                      return await j('/api/cupom?c=' + encodeURIComponent(c.codigo)); }
  if (pedido.apostar) return await j('/api/apostas', pedido.apostar);
  return {erro: 'pedido?'};
}"""


def _luck_lugar(i):
    """(esp ou None no futebol, fid, m) pelo link e pelo mapa do AutoTracker."""
    u = str(i.get("url") or "")
    m_ = re.search(r"/jogo/(\d+)", u)
    if m_:
        esp, fid = None, int(m_.group(1))
    else:
        m_ = re.search(r"/esportes/([a-z-]+)/[^/?#]*?-(\d+)(?:[/?#]|$)", u)
        if not m_:
            return None
        esp, fid = m_.group(1), int(m_.group(2))
    mp = re.match(r"luckvolt:([a-z0-9_]+)@", str(i.get("mapa") or ""))
    return (esp, fid, mp.group(1)) if mp else None


def _luck_linha(sel):
    n = re.search(r"([+-−]?\d+(?:[.,]\d+)?)\s*\)?\s*$", sel or "")
    return n.group(1).replace(",", ".").replace("−", "-") if n else None


def _luck_candidatos(i, esp, fid, m, mercados):
    """seleções possíveis {fid, m, v, h[, esp]} para a aposta do AutoTracker."""
    sel = _sem(i.get("aposta_sel"))
    base = {"fid": fid, "m": m, **({"esp": esp} if esp else {})}
    L = _luck_linha(i.get("aposta_sel"))
    if mercados is not None and re.match(r"e_j[a-z0-9]+_jog$", m):
        # 24/12 (dono): props de jogador do basquete. Escada "X+": "Mais de 2.5" = h "3"; "Menos de" = mercado com "u" e a mesma
        # linha; duplo-duplo (e_jdd_jog) sem linha. v = nome do jogador (tem que bater com o do AutoTracker).
        jog = _sem(re.split(r"\s+[—–-]\s+", str(i.get("aposta_top") or ""))[0])
        k = lambda s: re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", _sem(s)))
        out = []
        for mk in mercados:
            if mk.get("m") != m:
                continue
            for s in mk.get("sels") or []:
                if k(s.get("v")) != k(jog):
                    continue
                h = s.get("h")
                if h is not None and L is not None:
                    fh, fl = float(h), float(L)
                    if m.endswith("u_jog") or sel.startswith(("menos", "under")):
                        if abs(fh - fl) > 1e-6:
                            continue
                    elif not (abs(fh - (math.floor(fl) + 1)) < 1e-6 or abs(fh - fl) < 1e-6):
                        continue
                out.append(dict(base, v=s.get("v"), h=h, _odd=s.get("odd")))
        return out
    if mercados is not None:   # esportes com a lista de mercados (basquete...): as seleções reais daquele mercado
        out = []
        for mk in mercados:
            if mk.get("m") != m:
                continue
            for s in mk.get("sels") or []:
                h = s.get("h")
                if L is not None and h is not None and abs(abs(float(h)) - abs(float(L))) > 1e-6:
                    continue
                v = _sem(str(s.get("v") or ""))
                if sel.startswith(("mais", "over")) and v not in ("over",):
                    continue
                if sel.startswith(("menos", "under")) and v not in ("under",):
                    continue
                out.append(dict(base, v=s.get("v"), h=h, _odd=s.get("odd")))
        return out
    if m in ("dc", "dc1t"):   # chance dupla (o AutoTracker mostra como handicap asiático +0.5)
        lados = ["Home/Draw", "Draw/Away", "Home/Away"]
    else:
        lados = (["Over"] if sel.startswith(("mais", "over")) else ["Under"] if sel.startswith(("menos", "under")) else
                 ["Yes"] if sel in ("sim", "yes") else ["No"] if sel in ("nao", "no") else
                 ["Draw"] if sel in ("empate", "draw") else ["Home", "Away"])
    sem_linha = m in ("dnb", "dc", "dc1t", "1x2", "1t", "2t", "btts", "btts1t", "btts2t")
    hs = []
    if L is not None and not sem_linha:   # 24/12: com linha, a linha primeiro (o site limita os cupons)
        f = float(L)
        hs += [L.lstrip("+"), L, f"{f:g}", str(abs(f)), f"{f:+g}"]
        if m in ("hcp", "hcp1t"):   # handicap europeu (3 vias): a linha asiática -1.5 = europeu -1 (vence por 2+)
            hs += [f"{math.floor(f):+g}", f"{math.ceil(f):+g}", f"{math.floor(f):g}", f"{math.ceil(f):g}"]
    hs.append(None)   # empate anula / chance dupla / 1x2 não têm linha
    hs = list(dict.fromkeys(hs))
    return [dict(base, v=v, h=h) for v in lados for h in hs]


async def apostar_luckvolt(bot, i, teste=False):
    lugar = _luck_lugar(i)
    if not lugar:
        return False, "não entendi o link/mercado da LuckVolt"
    esp, fid, m = lugar
    page = await bot.obter_pagina(CONTA, "luckvolt")
    if "luckvolt" not in page.url:
        await page.goto(LUCK + "/", wait_until="domcontentloaded", timeout=40000)
        await page.wait_for_timeout(3000)
    eu = await page.evaluate(_LUCK_JS, {"eu": True})
    if not (eu or {}).get("usuario"):
        return False, "LuckVolt da principal não está logada"
    saldo = float(eu.get("saldo") or 0)
    at = float(i.get("odd") or 0)
    tol = max(0.06, 0.04 * (at or 1))
    achados = []
    if esp:   # 24/12: a lista de mercados do esporte já tem as odds -> nenhum cupom (o site limita: "Muitos cupons gerados")
        ev = await page.evaluate(_LUCK_JS, {"evento": [esp, fid]})   # 24/12: o jogo inteiro (times + props de jogador)
        mercados = (ev or {}).get("mercados") or []
        jogo = (ev or {}).get("jogo") or {}
        if not mercados:   # (sem o endereço do jogo: a lista do esporte)
            lst = await page.evaluate(_LUCK_JS, {"mercados": esp})
            mercados = ((lst or {}).get("mercados") or {}).get(str(fid)) or []
            jogo = next((g for g in (lst or {}).get("jogos") or [] if str((g.get("fixture") or {}).get("id")) == str(fid)), {})
        for c in _luck_candidatos(i, esp, fid, m, mercados):
            o = c.pop("_odd", None)
            if o:
                achados.append((c, {"s": {"odd": o}, "fx": {"teams": jogo.get("teams") or {}}}))
        if not achados:
            return False, "esse mercado/linha não está na lista da LuckVolt agora (saiu, mudou ou é prop que o robô ainda não lê)"
    else:   # futebol: cupom (POST + leitura) uma possibilidade por vez, no máximo 4 por aposta e 1 a cada 8 s
        # 24/12: o lado sai pelo NOME do time (mandante/visitante da própria casa, sem gastar cupom) -> quase sempre 1 cupom só
        tm = await page.evaluate(_LUCK_JS, {"times": fid}) or {}
        casa_n, fora_n = _sem((tm.get("home") or {}).get("name")), _sem((tm.get("away") or {}).get("name"))
        alvo = _sem(i.get("aposta_sel"))
        pal = lambda n: [w for w in re.findall(r"[a-z]{4,}", n)]
        lado_n = "Home" if casa_n and any(w in alvo for w in pal(casa_n)) else "Away" if fora_n and any(w in alvo for w in pal(fora_n)) else None
        cands = _luck_candidatos(i, esp, fid, m, None)
        if lado_n:
            quer = {"Home": ("Home", "Home/Draw"), "Away": ("Away", "Draw/Away")}[lado_n]
            cands = [c for c in cands if c["v"] in quer] or cands
        for c in cands[:12]:
            if _LUCK_CUPONS["n"] >= 4:
                break
            espera = 8 - (time.time() - _LUCK_CUPONS["t"])
            if espera > 0:
                await asyncio.sleep(espera)
            _LUCK_CUPONS["t"] = time.time(); _LUCK_CUPONS["n"] += 1
            r = await page.evaluate(_LUCK_JS, {"cupom": c})
            if "limite" in str((r or {}).get("erro") or "").lower() or "muitos cupons" in str((r or {}).get("erro") or "").lower():
                return False, "a LuckVolt pediu para esperar (muitos cupons) — tento nas próximas"
            it = ((r or {}).get("itens") or [None])[0]
            if it and it.get("s", {}).get("odd"):
                achados.append((c, it))
                if abs(float(it["s"]["odd"]) - at) <= tol:
                    break
        _LUCK_CUPONS["n"] = 0
        if not achados:
            return False, "a seleção não entrou no cupom (a linha saiu ou mudou na LuckVolt)"
    # mandante/visitante e handicap: fica a que tem a odd mais perto da do AutoTracker (e confere o time escrito)
    def pega(par):
        c, it = par
        return abs(float(it["s"]["odd"]) - float(i.get("odd") or 0))
    c, it = min(achados, key=pega)
    odd = float(it["s"]["odd"])
    # a odd do cupom tem que ser a MESMA do AutoTracker (folga pequena): senão pode ser outra seleção (o outro lado, outra linha)
    if abs(odd - float(i.get("odd") or 0)) > max(0.06, 0.04 * float(i.get("odd") or 1)):
        return False, (f"odd no cupom @{odd} diferente da do AutoTracker @{i.get('odd')} (a odd mudou ou não é a mesma seleção; "
                       f"vi {sorted(a[1]['s']['odd'] for a in achados)}) — NÃO peguei")
    times = it.get("fx", {}).get("teams") or {}
    if c["v"] == "Home/Away":
        return False, "chance dupla sem empate não corresponde a essa aposta — NÃO peguei"
    lado_t = "home" if c["v"] in ("Home", "Home/Draw") else "away" if c["v"] in ("Away", "Draw/Away") else None
    if lado_t:
        nome = (times.get(lado_t) or {}).get("name") or ""
        palavras = [w for w in re.findall(r"[a-z]{4,}", _sem(nome))]
        if palavras and not any(w in _sem(i.get("aposta_sel")) or w in _sem(i.get("mercado")) for w in palavras):
            return False, f"o time no cupom ({nome}) não confere com a aposta ({i.get('aposta_sel')}) — NÃO peguei"
    if odd < _min_ev(i):
        return False, f"odd no cupom {odd} abaixo da justa (+2%) {i['justa']:.3f} — NÃO peguei"
    stake = round(unidades_bilhete(odd, i["justa"]) * unidade(i), 2)
    if stake <= 0:
        return False, "stake 0 com a odd do cupom"
    if saldo < stake:
        return False, f"💸 saldo R$ {_fmt(saldo)}, precisa de R$ {_fmt(stake)}"
    desc = f"{c['m']} {c['v']} {c.get('h') or ''}".strip()
    if teste or modo() != "real" or luck_modo() != "real":
        return True, f"🧪 TESTE: seleção conferida pelo cupom ({desc}), R$ {_fmt(stake)} @ {odd} (saldo R$ {_fmt(saldo)}) — NÃO apostei", stake, odd
    nota = ""
    for tentativa in range(3):   # 24/12: a casa devolve a odd nova ("odds_mudaram") ou o máximo aceito ("teto"): refaz 1x cada
        r = await page.evaluate(_LUCK_JS, {"apostar": {"modo": "simples", "valor": stake, "pagar": "real", "aceitar": "maior",
                                                        "sels": [dict(c, odd=odd)]}})
        try:   # 24/12 (dono: "não tá conseguindo pegar NENHUMA"): guarda a resposta da casa para o Claude ver o motivo
            with open(PASTA / "luck_respostas.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.strftime("%d/%m %H:%M:%S"), "jogo": i.get("jogo"), "sel": dict(c, odd=odd), "r": r},
                                   ensure_ascii=False, default=str)[:4000] + "\n")
        except Exception:
            pass
        if (r or {}).get("_status") in (200, 201) and not (r or {}).get("erro"):
            aj = (r or {}).get("ajustadas") or []
            if aj:
                odd = float(aj[0].get("para") or odd)
            SALDOS["luckvolt"] = (round(saldo - stake, 2), time.time())
            return True, f"R$ {_fmt(stake)} @ {odd} ({desc}){nota}", stake, odd
        cod = (r or {}).get("codigo")
        if cod == "odds_mudaram" and tentativa < 2:
            nova = next((x.get("odd") for x in (r or {}).get("mudou") or [] if x.get("odd")), None)
            if not nova or any(x.get("fechado") for x in (r or {}).get("mudou") or []):
                return False, "a LuckVolt fechou essa linha na hora — NÃO peguei"
            nova = float(nova)
            if nova < _min_ev(i):
                return False, (f"a odd caiu na hora para @{nova} (o mínimo é a justa {i['justa']:.3f} +2% = "
                               f"{_min_ev(i):.3f}) — NÃO peguei")
            stake = round(unidades_bilhete(nova, i["justa"]) * unidade(i), 2)
            if stake <= 0 or saldo < stake:
                return False, f"a odd mudou para @{nova} e o valor ficou sem saldo/zero — NÃO peguei"
            nota += f" · a odd mudou de @{odd} para @{nova}"
            odd = nova
            continue
        if cod == "teto" and (r or {}).get("max") and tentativa < 2:
            mx = float(r["max"])
            if mx <= 0:
                return False, "a LuckVolt não aceita aposta nessa linha (teto 0)"
            nota += f" · limite da casa R$ {_fmt(mx)} (eu ia de R$ {_fmt(stake)})"
            stake = round(min(stake, mx), 2)
            continue
        break
    return False, f"a LuckVolt recusou: {(r or {}).get('erro') or r}"[:250]


# ---- 24/12 (dono: "coloquei saldo na kalshi, agora dá pra testar os EV+"): Kalshi pela API (casas/kalshi.py) ----
# Só mercados COMUNS e duplo/triplo-duplo (dono: "não queria apostar em props lá, com exceção dos DD e TD"). O AutoTracker manda o
# contrato ("TICKER:yes|no"); a odd dele já tem a taxa. Modo próprio kalshi_modo.txt (/kalshi real | /kalshi teste).
ARQ_KALSHI_MODO = PASTA / "kalshi_modo.txt"
_DOLAR = [0.0, 5.5]


def kalshi_modo():
    try:
        return "real" if ARQ_KALSHI_MODO.read_text(encoding="utf-8").strip() == "real" else "teste"
    except Exception:
        return "teste"


def kalshi_permitida(i):
    t = str((i.get("bilhete") or {}).get("contrato") or "")
    return i.get("familia") != "props" or t.startswith(("KXNBA2D", "KXNBA3D"))


def _dolar():
    if time.time() - _DOLAR[0] > 3600:
        try:
            import requests as _rq
            _DOLAR[1] = float(_rq.get("https://economia.awesomeapi.com.br/json/last/USD-BRL", timeout=15).json()["USDBRL"]["bid"])
            _DOLAR[0] = time.time()
        except Exception:
            try:   # 24/12: a awesomeapi passou a dar 429 (cota) e ficava o 5,50 fixo -> a mesma cotação que a Cloudbet usa
                import requests as _rq
                r = _rq.get("https://www.cloudbet.com/sports-data/currency-service/v2/exchange-rate.json",
                            headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()["rates"]
                _DOLAR[1] = round(float(r["BRL"]["value"]) / float(r["USDT"]["value"]), 4)
                _DOLAR[0] = time.time()
            except Exception:
                pass
    return _DOLAR[1]


async def apostar_kalshi(bot, i, teste=False):
    from casas import kalshi as KA
    contrato = str((i.get("bilhete") or {}).get("contrato") or "")
    if ":" not in contrato:
        return False, "sem o contrato da Kalshi no AutoTracker"
    if not kalshi_permitida(i):
        return False, "prop na Kalshi: o dono só quer mercados comuns e duplo/triplo-duplo"
    ticker, lado = contrato.rsplit(":", 1)
    m = await asyncio.to_thread(KA.mercado, ticker)
    if m.get("status") not in ("active", "open"):
        return False, f"o mercado da Kalshi não está aberto ({m.get('status')})"
    P = float(m.get(f"{lado}_ask_dollars") or 0)
    tam = float(m.get(f"{lado}_ask_size_fp") or 0) if lado == "yes" else float(m.get("no_ask_size_fp") or m.get("yes_bid_size_fp") or 0)
    if not 0 < P < 1:
        return False, "sem preço de venda na Kalshi agora"
    odd = round(KA.odd(P), 3)
    at = float(i.get("odd") or 0)
    if abs(odd - at) > max(0.06, 0.04 * (at or 1)) and odd < at:
        return False, f"o preço na Kalshi mudou: {P * 100:.0f}¢ = @{odd} (AutoTracker @{at}) — NÃO peguei"
    if odd < _min_ev(i):
        return False, f"@{odd} na Kalshi (com a taxa) abaixo da justa +2% {i['justa']:.3f} — NÃO peguei"
    stake = round(unidades_bilhete(odd, i["justa"]) * unidade(i), 2)
    if stake <= 0:
        return False, "stake 0 com a odd da Kalshi"
    dol = _dolar()
    contratos = int((stake / dol) / (P + KA.taxa(P)))
    if tam:
        contratos = min(contratos, int(tam))
    if contratos < 1:
        return False, f"valor pequeno demais para 1 contrato a {P * 100:.0f}¢ (ou nada à venda nesse preço)"
    s = await asyncio.to_thread(KA.saldo)
    precisa = contratos * (P + KA.taxa(P))
    if s < precisa:
        return False, f"💸 saldo Kalshi US$ {s:.2f}, precisa de US$ {precisa:.2f}"
    desc = f"{contratos} contratos {lado.upper()} a {P * 100:.0f}¢ (US$ {precisa:.2f} ≈ R$ {_fmt(precisa * dol)})"
    if teste or modo() != "real" or kalshi_modo() != "real":
        return True, f"🧪 TESTE: Kalshi conferida — {desc} @ {odd} (saldo US$ {s:.2f}) — NÃO apostei", stake, odd
    feitos, custo, oid = await asyncio.to_thread(KA.comprar, ticker, lado, contratos, P)
    if not feitos:
        return False, f"a ordem na Kalshi não executou (o preço saiu em 20 s) — NÃO entrou"
    SALDOS["kalshi"] = (round((s - custo) * dol, 2), time.time())
    parte = "" if feitos >= contratos else f" (de {contratos} pedidos: o resto não tinha nesse preço)"
    return True, f"{feitos:g} contratos {lado.upper()} a {P * 100:.0f}¢ = US$ {custo:.2f}{parte} @ {odd}", round(custo * dol, 2), odd, f"US$ {custo:.2f}"


# ---- 22/12 (dono): saldo da Ivibet e da Betou em toda mensagem de aposta feita ----
SALDOS = {}   # casa -> (R$, quando)


async def _ler_saldo_casa(bot, casa):
    if casa == "betou":
        page = await bot.obter_pagina(CONTA, "betou")
        if "betou" not in page.url:
            await page.goto("https://betou.fun/sports", wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(4000)
        s, _ = await P.ler_saldo(page)
        if s is not None:
            SALDOS["betou"] = (s, time.time())
    elif IV.ULT_SALDO and IV.ULT_SALDO[1] > SALDOS.get("ivibet", (0, 0))[1]:
        SALDOS["ivibet"] = IV.ULT_SALDO


async def linha_saldos(bot, casa_usada=None):
    """casa_usada já foi lida na hora da aposta; a outra é lida agora (Betou) ou vem do último bilhete (Ivibet)."""
    if casa_usada and casa_usada not in ("ivibet", "betou"):   # 24/12 (dono): bilhete da LuckVolt (e outras) = só o saldo dela
        v = SALDOS.get(casa_usada)
        return f"🏦 Saldo: {CASAS.get(casa_usada, casa_usada)} " + (f"R$ {_fmt(v[0])}" if v else "?")
    # 23/12 (dono: "tira o aviso de saldo da IVIBET do bilhete da Betou"): só o saldo da casa da aposta
    for casa in [c for c in ("ivibet", "betou") if c == casa_usada or casa_usada not in ("ivibet", "betou")]:
        if casa == casa_usada and casa == "betou":
            continue
        try:
            async with bot.travas_conta.setdefault((CONTA, casa), asyncio.Lock()):
                await asyncio.wait_for(_ler_saldo_casa(bot, casa), 40)
        except Exception as e:
            print("saldo", casa, repr(e))
    partes = []
    for casa, nome in (("ivibet", "Ivibet"), ("betou", "Betou")):
        if casa_usada in ("ivibet", "betou") and casa != casa_usada:
            continue
        v = SALDOS.get(casa)
        if not v:
            partes.append(f"{nome} ?")
            continue
        velho = time.time() - v[1] > 1800
        partes.append(f"{nome} R$ {_fmt(v[0])}" + (f" (às {time.strftime('%H:%M', time.localtime(v[1]))})" if velho else ""))
    return "🏦 Saldo: " + " · ".join(partes)


async def apostar_ivibet(bot, i, real=None):
    page = await bot.obter_pagina(CONTA, "ivibet")
    ok, msg, stake, odd = await IV.montar(page, i, lambda o: round(unidades_bilhete(o, i["justa"]) * unidade(i), 2), _min_ev(i))
    if not ok:
        return False, msg
    if not (modo() == "real" if real is None else real):
        await page.wait_for_timeout(800)
        await IV.limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido, R$ {_fmt(stake)} @ {odd} — NÃO apostei"
    linha = IV._linha_bilhete(await page.evaluate(IV.BILHETE))
    if not linha:
        await IV.limpar(page)
        return False, "não li a seleção no bilhete da Ivibet — NÃO apostei"
    ja = await IV.ja_apostei(page, linha)
    if ja:
        await IV.limpar(page)
        return False, f"já tenho essa aposta hoje na Ivibet ({ja}) — NÃO repeti"
    ok, msg = await IV.apostar(page, linha)
    if (ok or "contei como feita" in msg) and IV.ULT_SALDO:
        IV.ULT_SALDO = (round(IV.ULT_SALDO[0] - stake, 2), time.time())
        SALDOS["ivibet"] = IV.ULT_SALDO
    if not ok and "contei como feita" in msg:
        return True, f"R$ {_fmt(stake)} @ {odd} · ⚠️ {msg}", stake, odd   # na dúvida planilha: melhor sobrar que faltar no Track
    return ok, (f"R$ {_fmt(stake)} @ {odd} · {msg}" if ok else msg), stake, odd


async def estudar_futamina(bot, i):
    """21/12: o bot ainda não aposta na Futamina. Abre o link do bilhete no navegador principal (que já passou o
    'sou humano' do dia) e guarda o que viu, para o Claude ensinar o bilhete. NÃO clica em apostar."""
    pasta = PASTA / "estudo_futamina"
    pasta.mkdir(exist_ok=True)
    if len(list(pasta.glob("*.txt"))) >= 6:
        return
    page = await bot.obter_pagina(CONTA, "futamina")
    url = (i.get("bilhete") or {}).get("link") or i.get("url")
    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(10000)
    nome = "".join(c if c.isalnum() else "_" for c in str(i["id"]))[:80]
    await page.screenshot(path=str(pasta / f"{nome}.png"))
    corpo = await page.evaluate("document.body.innerText")
    html = await page.evaluate("document.body.outerHTML")
    (pasta / f"{nome}.txt").write_text(json.dumps(i, ensure_ascii=False, default=str) + "\n\nURL " + page.url + "\n\n" + corpo, encoding="utf-8")
    (pasta / f"{nome}.html").write_text(html, encoding="utf-8")


def _ini_brt(x):
    """22/12: o AutoTracker manda a hora em UTC ("...Z"); o Track grava como hora de Brasília -> converter antes (estava 3 h adiantado)."""
    try:
        return datetime.fromisoformat(str(x).replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=-3))).isoformat()
    except Exception:
        return x


async def planilhar(i, stake, odd, tipster="AutoTracker EV+"):
    nova = {"jogo": i.get("jogo"), "mercado": i.get("aposta_top"), "aposta": i.get("aposta_sel"), "odd": odd, "valor": stake,
            "casa": CASAS.get(i["casa"], i["casa"]), "inicio": _ini_brt(i.get("inicio")), "tipster": tipster}
    nome = await asyncio.to_thread(track_link._marcar, {"u": config.TRACK_USUARIO, "nova": nova, "ev_id": i["id"], "quando": time.time()})
    res = await asyncio.to_thread(track_link._resultado, nome, 90)   # 22/12: o Track às vezes está ocupado (conferindo print) e passa dos 25 s
    if not res or "erro" in res:
        raise RuntimeError((res or {}).get("erro") or "o Track não confirmou em 90 s")
    return res.get("resultado")


# 24/12 (dono, Lakers -9.5 1º tempo "pq nao pegou sozinho oq houve?"): BotaFicha no EV+ do AutoTracker. O link do
# AutoTracker é só o do jogo (botaficha.bet/esportes/odds/jogo/<id>); a seleção sai do id do item
# ("botaficha|<jogo>|('ah_1h', 4.5)|away") e é achada nos botões da página (casas/botaficha.py casar), como nas ALTS.
def _bf_pick(i):
    # 26/12 (Kuching x Star City, "('ml3',)"): o 1x2 vem sem linha -> a linha é opcional
    m = re.match(r"botaficha\|[^|]*\|\('([a-z0-9_]+)',\s*([-\d.]+|None)?\)\|(\w+)$", str(i.get("id") or ""))
    if not m:
        return None, f"não entendi a seleção do AutoTracker ({i.get('id')})"
    tipo, linha, lado = m.group(1), m.group(2), m.group(3)
    per = ""
    if tipo.endswith("_rt") and str(i.get("esporte") or "").lower() in ("futebol", "football", "soccer"):
        tipo = tipo[:-3]   # 26/12: futebol "tempo normal" = o Total/Handicap/1x2 normal da BotaFicha (Falkirk, Notts County)
    if tipo.endswith("_1h"):
        tipo, per = tipo[:-3], " - 1º tempo"
    elif tipo.endswith("_2h"):
        tipo, per = tipo[:-3], " - 2º tempo"
    elif re.search(r"_q[1-4]$", tipo):   # 28/12: quartos do basquete ("total_q3" = Total de pontos no 3º quarto)
        tipo, per = tipo[:-3], f" - {tipo[-1]}º quarto"
    casa, _, fora = (i.get("jogo") or "").partition(" x ")
    nome = {"home": casa, "away": fora}
    L = None if linha in (None, "None") else float(linha)
    if tipo in ("ml", "ml2", "ml3"):
        sel = "Empate" if lado == "draw" else nome.get(lado)
        return (f"{sel} - Resultado final{per}" if sel else None), (None if sel else f"lado {lado}?")
    if tipo == "ah" and L is not None and lado in nome:
        h = L if lado == "home" else -L
        return f"{nome[lado]} ({h:+g}) - Handicap{per}", None
    if tipo == "total" and L is not None and lado in ("over", "under"):
        return f"{'Mais' if lado == 'over' else 'Menos'} de {L:g} - Total{per}", None
    if tipo in ("tt_home", "tt_away") and L is not None and lado in ("over", "under"):   # 26/12 (Bulls x Pistons): total do time
        dono = nome["home" if tipo == "tt_home" else "away"]
        return (f"{dono} {'mais' if lado == 'over' else 'menos'} de {L:g} - Total de gols do time{per}" if dono else None), \
            (None if dono else "time do total não lido")
    # 28/12 (Dover x Ebbsfleet): a BotaFicha tem "Total de escanteios" (e o asiático); handicap de escanteios ela não tem
    if tipo == "total_cantos" and L is not None and lado in ("over", "under"):
        return f"{'Mais' if lado == 'over' else 'Menos'} de {L:g} - Total de escanteios{per}", None
    if tipo == "ah_cantos":
        return None, "🚫 a BotaFicha não tem handicap de escanteios — pulei"
    return None, f"mercado {tipo} ainda não ensinado para a BotaFicha no EV+"


async def apostar_botaficha(bot, i):
    from casas import botaficha as BF
    pick, mot = _bf_pick(i)
    if not pick:
        return False, mot
    page = await bot.obter_pagina(CONTA, "botaficha")
    await page.goto(i["url"], wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(3500)
    if not await BF.logado(page):
        return False, "BotaFicha da principal não está logada"
    b, mot = BF.casar(await page.evaluate(BF._JS_BOTOES), i.get("jogo"), pick)
    if not b:
        return False, mot
    minimo = _min_ev(i)
    if float(b.get("odd") or 0) + 1e-9 < minimo:
        return False, f"odd na página @{b.get('odd')} abaixo do mínimo {minimo:.3f} (justa +{EV_MIN_BILHETE * 100:g}%) — NÃO peguei"
    await BF.limpar(page)
    ok, msg, odd = await BF.montar(page, [(str(b["ev"]), str(b["sid"]))])
    if not ok:
        await BF.limpar(page)
        return False, msg
    if odd + 1e-9 < minimo:
        await BF.limpar(page)
        return False, f"odd no bilhete {odd} abaixo do mínimo {minimo:.3f} — NÃO peguei"
    stake = round(unidades_bilhete(odd, i["justa"]) * unidade(i), 2)
    if (mx := BF.maximo(msg)) and mx + 1e-9 < stake:
        stake = round(mx, 2)
    if stake <= 0:
        await BF.limpar(page)
        return False, "stake 0 com a odd do bilhete"
    saldo = await BF.saldo(page)
    if saldo is not None:
        SALDOS["botaficha"] = (round(saldo, 2), time.time())
        if saldo + 1e-9 < stake:
            await BF.limpar(page)
            return False, f"💸 saldo R$ {_fmt(saldo)}, precisa de R$ {_fmt(stake)}"
    if not await BF.por_valor(page, stake):
        await BF.limpar(page)
        return False, "não consegui escrever o valor no bilhete — NÃO apostei"
    desc = f"{b['mercado']}: {b['rotulo']}"
    if modo() != "real":
        await BF.limpar(page)
        return True, f"🧪 TESTE: bilhete montado ({desc}), R$ {_fmt(stake)} @ {odd} — NÃO apostei", stake, odd
    ok, msg2 = await BF.apostar(page)
    if not ok and "contei como feita" in msg2 and saldo is not None:
        await page.wait_for_timeout(15000)
        try:
            await page.reload(wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(3000)
        except Exception:
            pass
        s2 = await BF.saldo(page)
        if s2 is not None and s2 <= saldo - stake * 0.5:
            ok, msg2 = True, f"o saldo caiu para R$ {_fmt(s2)} (entrou)"
        elif s2 is not None:
            return False, f"a BotaFicha não confirmou e o saldo não caiu (R$ {_fmt(s2)}) — NÃO entrou"
    if not ok:
        await BF.limpar(page)
        return False, msg2
    s3 = await BF.saldo(page)
    SALDOS["botaficha"] = (round(s3 if s3 is not None else (saldo or 0) - stake, 2), time.time())
    return True, f"R$ {_fmt(stake)} @ {odd} ({desc}) · {msg2}", stake, odd


async def apostar_jogada7(bot, i, teste=False):
    """29/12: Jogada7 (conta do dono, Chrome da Betako do servidor). Modo próprio em jogada7_modo.txt (começa em TESTE)."""
    from casas import jogada7 as J7
    page = await bot.obter_pagina(bot.CONTA_BK, "jogada7")
    ok, msg, odd, c = await J7.montar(page, i)
    if not ok:
        return False, msg
    minimo = _min_ev(i)
    if odd + 1e-9 < minimo:
        await J7.limpar(page)
        return False, f"odd no cupom {odd} abaixo do mínimo {minimo:.3f} (justa +{EV_MIN_BILHETE * 100:g}%) — NÃO peguei"
    stake = round(unidades_bilhete(odd, i["justa"]) * unidade(i), 2)
    if stake <= 0:
        await J7.limpar(page)
        return False, "stake 0 com a odd do cupom"
    saldo = J7.num_br(c.get("saldo"))
    real = J7.modo() == "real" and not teste
    if saldo is not None:
        SALDOS["jogada7"] = (round(saldo, 2), time.time())
        if real and saldo + 1e-9 < stake:
            await J7.limpar(page)
            return False, f"💸 saldo R$ {_fmt(saldo)}, precisa de R$ {_fmt(stake)}"
    v = await J7.por_valor(page, stake)
    c2 = await J7.ler(page)
    ret = J7.retorno(c2)
    if v is None or abs(v - stake) > 0.01:
        await J7.limpar(page)
        return False, f"o valor não entrou certo no cupom ({v} em vez de {stake}) — NÃO apostei"
    if ret is not None and abs(ret - stake * odd) > max(0.05, stake * odd * 0.01):
        await J7.limpar(page)
        return False, f"retorno do cupom R$ {_fmt(ret)} não bate com {_fmt(stake)} × {odd} — NÃO apostei"
    desc = msg
    if not real:
        await J7.limpar(page)
        return True, f"🧪 TESTE: cupom montado ({desc}), R$ {_fmt(stake)} @ {odd}, retorno R$ {_fmt(ret or 0)} — NÃO apostei", stake, odd
    ok, msg2 = await J7.apostar(page, c2.get("abertas"))
    if not ok:
        await J7.limpar(page)
        return False, msg2
    s3 = J7.num_br((await J7.ler(page)).get("saldo"))
    SALDOS["jogada7"] = (round(s3 if s3 is not None else (saldo or 0) - stake, 2), time.time())
    return True, f"R$ {_fmt(stake)} @ {odd} ({desc}) · {msg2}", stake, odd


def trava_dupla(i):
    """28/12 (dono: "liga a trava de duplicada"): mesma linha já apostada por outro caminho (Caçador/Peixe/AutoTracker) ->
    só completa até o valor desta; mesmo lado em outra linha do mesmo jogo -> não aposta. Texto do motivo = não apostar."""
    try:
        import dupla
        k, feitas = dupla.ja_feitas(i.get("jogo"), i.get("aposta_sel"), i.get("aposta_top"))
    except Exception as e:
        print("trava dupla:", repr(e))
        return None
    if not feitas:
        return None
    outra = [f for f in feitas if f[2] is not None and k["linha"] is not None and abs(f[2] - k["linha"]) > 1e-6]
    mesma = [f for f in feitas if f not in outra]
    if outra and not mesma:
        f = outra[0]
        return f"🔁 já tem aposta do mesmo lado neste jogo em outra linha ({f[2]:g}, {f[3]}, Track {f[0]}) — NÃO repeti"
    ja_u = sum(f[1] for f in mesma) / unidade(i)
    u = unidades_bilhete(i.get("odd"), i.get("justa"))
    falta = math.floor((u - ja_u) * 4 + 1e-9) / 4
    ids = ", ".join(f"{f[0]} ({f[3]})" for f in mesma)
    if falta < 0.25:
        return f"🔁 já apostado {ja_u:g}u nessa mesma linha (Track {ids}) — NÃO repeti"
    c = _CAP_U.get()
    _CAP_U.set(min(c, falta) if c is not None else falta)
    print(f"trava dupla: {i.get('jogo')} {i.get('aposta_sel')}: já {ja_u:g}u ({ids}), completo até {falta:g}u")
    return None


def _log_dupla(i, motivo):
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | EV {i.get('casa')} | {i.get('jogo')} | {i.get('aposta_top')}: {i.get('aposta_sel')} | "
                    f"odd {i.get('odd')} justa {i.get('justa')} | {motivo}\n")
    except Exception:
        pass


async def tratar(bot, i, est):
    _CAP_U.set(None)   # 23/12: o limite do teto vale só para a aposta em que foi calculado
    motivo = regras_do_dono(i)
    if motivo:
        return
    if i.get("casa") == "kalshi" and not kalshi_permitida(i):
        return   # 24/12: props na Kalshi (menos duplo/triplo-duplo) = o dono não quer; sem aviso
    est[i["id"]] = {"t": time.time()}
    _salvar(est)
    if i["casa"] not in APOSTA_SOZINHO:
        if i["casa"] == "futamina":
            try:
                async with bot.travas_conta.setdefault((CONTA, "futamina"), asyncio.Lock()):
                    await estudar_futamina(bot, i)
            except Exception as e:
                print("estudo futamina:", repr(e))
                with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
                    f.write(f"{time.strftime('%d/%m %H:%M')} | estudo futamina: erro {e!r}\n"[:400])
        m = await bot.avisar(texto(i, "👀 EV+ (pegue na mão)", "O bot ainda não aposta nessa casa.\n👉 Reaja com qualquer emoji (menos 👎) quando pegar: eu planilho no Track."), html=True, precisa_id=True)
        if m is not None:
            mao_guardar(m.id, i)
            if i["casa"] == "futamina":
                await fixar(bot, m)
        return
    if i["casa"] == "futamina" and not bot.ft_ok():
        return   # 28/12: navegador da Futamina (robo-futnav) fora do ar
    if i["casa"] == "betako" and (not bot.bk_pc_ok() or bk_pausada()):
        return   # 28/12: a Betako vai pelo Chrome do PC do dono; PC/túnel desligado = não tenta (sem encher o AUTOMAÇÃO)
    teto = teto_estoura(i)
    if teto:
        await bot.avisar(texto(i, "🎯 EV+ (não peguei)", f"❌ {teto}"), html=True)
        return
    dup = trava_dupla(i)
    if dup:
        _log_dupla(i, dup)
        return
    async with bot.travas_conta.setdefault((CONTA, i["casa"]), asyncio.Lock()):
        try:
            r = await (apostar_ivibet(bot, i) if i["casa"] == "ivibet" else apostar_betako(bot, i) if i["casa"] in ("betako", "futamina")
                       else apostar_luckvolt(bot, i) if i["casa"] == "luckvolt"
                       else apostar_kalshi(bot, i) if i["casa"] == "kalshi"
                       else apostar_jogada7(bot, i) if i["casa"] == "jogada7"
                       else apostar_botaficha(bot, i) if i["casa"] == "botaficha" else apostar_betou(bot, i))
        except Exception as e:
            r = (False, f"erro: {e!r}"[:200])
    ok, msg = r[0], r[1]
    extra = ("✅ " if ok else "❌ ") + msg
    if ok and modo() == "real" and not str(msg).startswith("🧪"):   # 24/12: teste de uma casa (LuckVolt) nunca vira aposta no Track
        marcar_feita(i, i["casa"], r[2])
        stake, odd = r[2], r[3]
        try:
            extra += f"\n📒 Track: aposta {await planilhar(i, r[4] if len(r) > 4 else stake, odd)}"   # (Kalshi: "US$ x")
        except Exception as e:
            extra += f"\n⚠️ NÃO consegui planilhar no Track ({e}). Planilhe na mão."
        bot.rodada["aposta"] = True
        try:
            extra += "\n" + await linha_saldos(bot, i["casa"])
        except Exception as e:
            print("saldos:", repr(e))
    try:   # 21/12: registro local (o Claude lê daqui)
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | {i['casa']} | {i.get('jogo')} | {i.get('aposta_top')}: {i.get('aposta_sel')} | odd {i.get('odd')} justa {i.get('justa')} | liq {liq_pin(i)} | {extra}\n".replace("\n📒", " 📒"))
    except Exception:
        pass
    if i["casa"] == "luckvolt" and luck_modo() != "real":
        return
    if i["casa"] == "jogada7":
        from casas import jogada7 as J7
        if J7.modo() != "real":
            return   # 29/12: Jogada7 em teste: só no ev_log (o Claude resume), sem encher o AUTOMAÇÃO   # 24/12: LuckVolt em teste: só no ev_log (o Claude resume), sem encher o AUTOMAÇÃO
    await bot.avisar(texto(i, "🎯 EV+" if ok else "🎯 EV+ (não peguei)", extra), html=True)


ARQ_MAO = PASTA / "ev_mao.json"   # 22/12 (dono): avisos "pegue na mão" -> reação do dono = planilhar no Track


def _mao_ler():
    try:
        return json.loads(ARQ_MAO.read_text(encoding="utf-8"))
    except Exception:
        return {}


async def fixar(bot, m):
    """24/12 (dono: "sempre que chegar bet da futamina ou da bet25, que é as que eu pego na mão, preciso que tu fixe elas"):
    fixa o aviso no AUTOMAÇÃO (pela conta do dono); sai da fixação quando ele reage (pegou) ou depois de 36 h."""
    try:
        await bot.client.pin_message(bot.BOT_AUT, m.id, notify=False)
        d = _mao_ler()
        if str(m.id) in d:
            d[str(m.id)]["fixada"] = True
            ARQ_MAO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print("fixar aviso:", repr(e))


def mao_guardar(mid, i):
    d = _mao_ler()
    d[str(mid)] = {"peer": "aut", "i": {k: i.get(k) for k in ("id", "casa", "jogo", "aposta_top", "aposta_sel", "odd", "justa", "inicio")},
                   "stake": round(unidades_bilhete(i.get("odd"), i.get("justa")) * unidade(i), 2), "t": time.time()}
    ARQ_MAO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


async def mao_conferir(bot):
    """Reação do dono num aviso "pegue na mão" (qualquer emoji menos 👎) = pegou: planilha no Track e responde o aviso."""
    d = _mao_ler()
    for k, v in d.items():   # 24/12: aviso fixado que venceu (36 h sem reação) sai da fixação
        if v.get("fixada") and not v.get("feito") and time.time() - v["t"] >= 36 * 3600:
            try:
                await bot.client.unpin_message(bot.BOT_AUT, int(k))
            except Exception:
                pass
            v["fixada"] = False
            ARQ_MAO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    vivos = {k: v for k, v in d.items() if not v.get("feito") and time.time() - v["t"] < 36 * 3600}
    if not vivos:
        return
    msgs = []   # 23/12: avisos novos no AUTOMAÇÃO ("peer": "aut"); os antigos ficaram nas Mensagens Salvas
    for peer, ks in (("me", [k for k, v in vivos.items() if v.get("peer") != "aut"]), (bot.BOT_AUT, [k for k, v in vivos.items() if v.get("peer") == "aut"])):
        if ks:
            msgs += [m for m in await bot.client.get_messages(peer, ids=[int(k) for k in ks]) if m is not None]
    mudou = False
    for m in msgs:
        if m is None or not m.reactions:
            continue
        emo = [getattr(r.reaction, "emoticon", "") or "★" for r in m.reactions.results if r.count]
        if not emo or all(e == "👎" for e in emo):
            continue
        v = d[str(m.id)]
        try:
            nro = await planilhar(v["i"], v.get("valor_txt") or v["stake"], v["i"]["odd"], tipster=v.get("tipster") or "AutoTracker EV+ (na mão)")
            v["feito"] = nro
            txt = f"📒 Planilhado no Track: aposta {nro} · {v.get('valor_txt') or 'R$ ' + _fmt(v['stake'])} @ {v['i']['odd']}"
        except Exception as e:
            v["feito"] = "erro"
            txt = f"⚠️ Não consegui planilhar no Track ({e})"
        mudou = True
        if v.get("fixada"):
            try:
                await bot.client.unpin_message(bot.BOT_AUT, m.id)
                v["fixada"] = False
            except Exception as e:
                print("desafixar:", repr(e))
        try:
            await bot.avisar(txt + f"\n({v['i'].get('jogo')})")
        except Exception:
            pass
    if mudou:
        ARQ_MAO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


async def _mao_laco(bot):
    while True:
        try:
            await mao_conferir(bot)
        except Exception as e:
            print("EV+ na mão:", repr(e))
        await asyncio.sleep(30)


async def _vigia_login(bot):
    """23/12 (dono: "dar um jeito de renovar sozinho"): o login do AutoTracker dura 24 h e não tem renovação sem senha
    (o Claude não digita senha). Então avisa no privado 3 h e 1 h antes de vencer, e quando vencer."""
    import base64
    avisos = set()
    await asyncio.sleep(60)
    while True:
        try:
            tk = await asyncio.to_thread(_token_servidor)
            falta = None
            if tk:
                p_ = tk.split(".")[1]
                exp = json.loads(base64.urlsafe_b64decode(p_ + "=" * (-len(p_) % 4))).get("exp")
                falta = (exp - time.time()) / 3600 if exp else None
            if falta is None:
                k = ("vencido", int(time.time() // 21600))   # vencido: repete a cada 6 h
                if k not in avisos:
                    avisos.add(k)
                    await bot.avisar("🔑 <b>AutoTracker: o login VENCEU</b> — o EV+ parou de ler. Entre de novo pela tela do servidor "
                                     "(janela da conta principal, aba do AutoTracker).", html=True)
            else:
                for lim in (3, 1):
                    k = (int(exp), lim)
                    if falta <= lim and k not in avisos:
                        avisos.add(k)
                        await bot.avisar(f"🔑 <b>AutoTracker: o login vence em {falta * 60:.0f} min</b> "
                                         f"({datetime.fromtimestamp(exp):%H:%M}). Entre de novo pela tela do servidor quando puder "
                                         "(janela da conta principal, aba do AutoTracker) — leva 1 minuto.", html=True)
                        break
        except Exception as e:
            print("vigia login AutoTracker:", repr(e))
        await asyncio.sleep(900)


async def refazer(bot, arg):
    """23/12 (dono respondeu "tenta pegar de novo" num aviso EV+ (não peguei)): acha a linha na última lista do AutoTracker
    (pelo link + o texto do 📌) e tenta de novo, com odd/justa conferidas de novo. Nunca repete aposta já feita (ja_feita)."""
    url, _, pin = arg.partition(" || ")
    url, pin = url.strip(), _sem(pin)
    try:
        r = json.loads((PASTA / "ev_ultima_lista.json").read_text(encoding="utf-8"))
        itens = filtrar(r["itens"], r["cfg"])
    except Exception as e:
        await bot.avisar(f"⚠️ EV+: não consegui ler a lista do AutoTracker para refazer ({e})")
        return
    def casa_url(i):
        return url and url in {i.get("url"), i.get("url_jogo"), (i.get("bilhete") or {}).get("link")}
    cand = [i for i in itens if casa_url(i)]
    if len(cand) > 1 and pin:
        cand = [i for i in cand if _sem(i.get("aposta_sel")) and _sem(i.get("aposta_sel")) in pin] or cand
    if len(cand) != 1:
        await bot.avisar("⚠️ EV+: essa linha não está mais na lista do AutoTracker (a odd mudou ou a linha sumiu) — não refiz."
                         if not cand else f"⚠️ EV+: achei {len(cand)} linhas com esse link e não sei qual é — não refiz.")
        return
    i = cand[0]
    est = _estado()
    est.pop(i["id"], None)
    await bot.avisar(f"🔁 Tentando de novo: {i.get('jogo')} · {i.get('aposta_top')}: {i.get('aposta_sel')}")
    await tratar(bot, i, est)


async def _teste_betako(bot, lista):
    """23/12: /opt/robo/ev_teste.json {"n": N} -> monta e confere N cupons da Betako SEM apostar; resultado em ev_teste_res.json."""
    arq = PASTA / "ev_teste.json"
    if not arq.exists():
        return
    try:
        pedido = json.loads(arq.read_text(encoding="utf-8"))
        n = int(pedido.get("n") or 1)
        if pedido.get("item"):   # 23/12: testa um item dado (ex.: linha da Betako AO VIVO do modelo NBA), SEM apostar
            lista = [pedido["item"]]
        if pedido.get("itens"):   # 24/12: vários itens dados (ex.: props que os filtros do AutoTracker escondem), SEM apostar
            lista = pedido["itens"]
    except Exception:
        n = 1
    arq.unlink()
    res = []
    casa_t = (locals().get("pedido") or {}).get("casa") if isinstance(locals().get("pedido"), dict) else None
    casa_t = casa_t or "betako"
    filtro = (locals().get("pedido") or {}).get("filtro") if isinstance(locals().get("pedido"), dict) else None
    if filtro:   # 24/12: {"casa":"luckvolt","filtro":"_jog@","n":20} = só as props
        lista = [x for x in lista if filtro in str(x.get("mapa"))]   # 24/12: {"casa": "luckvolt", "n": 5}
    for i in [x for x in lista if x.get("casa") == casa_t][:n]:
        try:
            async with bot.travas_conta.setdefault((CONTA, casa_t), asyncio.Lock()):
                r = await (apostar_luckvolt(bot, i, teste=True) if casa_t == "luckvolt" else
                           apostar_betou(bot, i, real=False) if casa_t == "betou" else   # 25/12: teste da Betou, SEM apostar
                           apostar_kalshi(bot, i, teste=True) if casa_t == "kalshi" else
                           apostar_jogada7(bot, i, teste=True) if casa_t == "jogada7" else apostar_betako(bot, i, teste=True))
            res.append([i.get("jogo"), i.get("mercado"), i.get("odd"), i.get("justa"), r[1]])
        except Exception as e:
            res.append([i.get("jogo"), i.get("mercado"), repr(e)[:200]])
    (PASTA / "ev_teste_res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


async def laco(bot):
    leitor, aviso_erro = Leitor(bot), 0.0
    asyncio.create_task(_mao_laco(bot))
    asyncio.create_task(_vigia_login(bot))
    await asyncio.sleep(20)
    while True:
        try:
            if bot.ligado and getattr(config, "EV_LIGADO", True):
                est = _estado()
                lista = await leitor.lista()
                await _teste_betako(bot, lista)
                bk = {(x.get("inicio"), str(x.get("chave")), x.get("lado")) for x in lista if x.get("casa") == "betako"}
                for i in lista:
                    if i.get("casa") == "futamina" and (i.get("inicio"), str(i.get("chave")), i.get("lado")) in bk and bot.bk_pc_ok() and not bk_pausada():
                        continue   # 23/12: a mesma linha está na Betako (mesmas odds) — o robô pega lá
                    if i["id"] not in est:
                        mot = regras_do_dono(i)
                        if not mot:
                            await tratar(bot, i, est)
                        elif "Pinnacle" in mot and i.get("casa") in APOSTA_SOZINHO:
                            _contar_bloq(i, mot)
        except Exception as e:
            print("EV+:", repr(e))
            if time.time() - aviso_erro > 3600:
                aviso_erro = time.time()
                await bot.avisar(f"⚠️ EV+ do AutoTracker: não consegui ler a lista ({e}). Confira o login do AutoTracker no navegador principal.")
        await asyncio.sleep(INTERVALO)
