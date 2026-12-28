"""Props da NBA por desfalque na Bota Ficha (21/12/2026, dono: "quero que esteja funcionando pros jogos de hoje já").
SÓ AVISA no privado do AUTOMAÇÃO, nunca aposta. Serviço cupula-nba.
Notícia nova (canais de lesão que a Cúpula já lê + lesões e titulares do Basketball Monster) -> quem ganha minutos (modelo.py) ->
parte da linha que a casa tinha ANTES da notícia, soma só o efeito do desfalque e compara com a odd de AGORA."""
import collections, contextlib, html, io, json, os, re, sys, threading, time, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

AQUI = Path(__file__).resolve().parent; os.chdir(AQUI); sys.path.insert(0, "/opt/cupula")
LESOES = Path("/opt/cupula/lesoes_canal.json"); CASA = "https://botaficha.bet/esportes/odds"; BM = "https://basketballmonster.com/"
GANHO_USO = .06   # 21/12 (Wembanyama fora): titular de 30+ min não ganha minuto, ganha arremesso; +6% de produção esperada também conta
AVISO_DIRETO = False   # 23/12 (dono: "pq sempre vem um aviso primeiro e depois a aposta?"): o robô já manda o aviso com o resultado
SO_MODELO_EV = 0.08   # 23/12: aviso só pelo modelo (sem Pinnacle/FanDuel)
ODD_MIN = 1.60   # 22/12 (dono: "nada de odd abaixo de 1.60"): nem avisa
# 28/12 (fechamento dos 7 dias, 450 avisos): odd 2,20+ acertou 15% para 22% esperados (-22,6u em 61) e EV acima de 20% deu
# -5,2u em 73 (a casa quase sempre sabe algo). Sem esses dois: 319 avisos, +17,6u (ROI +5,5%). Os cortados vão para descartados.jsonl
ODD_MAX, EV_MAX = 2.20, 0.20


def corte(bons, g, j):
    fica = []
    for x in bons:
        pq = "odd alta" if x["odd"] >= ODD_MAX else "EV alto demais" if x.get("ev", 0) > EV_MAX else None
        if not pq: fica.append(x); continue
        try:
            with open(AQUI / "descartados.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(g=g, quando=datetime.now().isoformat(timespec="seconds"), jogo=j["nome"], ini=j["ini"].isoformat(), motivo=pq, **x), ensure_ascii=False, default=str) + "\n")
        except Exception: pass
    return fica
EV_MIN, GANHO_MIN, ESPERA = .07, 2.0, 180   # EV para avisar; minutos a mais/menos; minutos seguindo cada notícia
USO = {"PTS": .29, "AST": .25}             # produção por minuto sem o companheiro (uso.py: só pontos e assistências se confirmaram)
NOME = {"PTS": "pontos", "REB": "rebotes", "AST": "assistências", "3PT": "cestas de 3", "PRA": "pts+reb+ast", "PR": "pts+reb", "PA": "pts+ast", "RA": "reb+ast"}
MK = {"jogador_pontos": "PTS", "jogador_rebotes": "REB", "jogador_assist": "AST", "jogador_3pts": "3PT", "jogador_pra": "PRA",
      "jogador_pontos_rebotes": "PR", "jogador_pontos_assist": "PA", "jogador_assist_rebotes": "RA"}
TM = dict(zip("Hawks|Celtics|Nets|Hornets|Bulls|Cavaliers|Mavericks|Nuggets|Pistons|Warriors|Rockets|Pacers|Clippers|Lakers|Grizzlies|Heat|Bucks|Timberwolves|Pelicans|Knicks|Thunder|Magic|76ers|Suns|Blazers|Kings|Spurs|Raptors|Jazz|Wizards".split("|"),
              "ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOR NYK OKC ORL PHI PHO POR SAC SAS TOR UTA WAS".split()))
APELIDO = {"nicolas claxton": "nic claxton", "bones highland": "bones hyland", "brook robert lopez": "brook lopez", "cameron johnson": "cam johnson",
           "tre isiah jones": "tre jones", "deuce mcbride": "miles mcbride"}
PESO = {"questionable": .5, "doubtful": .2, "probable": .9}  # estava em dúvida: a casa já tinha descontado parte
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
trava = threading.Lock()
sys.path.insert(1, "/opt/cupula")
import mercado


class site:   # trocado pelo site_nba quando roda de verdade (nos ensaios não faz nada)
    ABERTURA = {}
    movimento = noticia = gravar = dia_novo = staticmethod(lambda *a: None)


def log(*a): print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def nn(s):
    s = unicodedata.normalize("NFKD", html.unescape(s)).encode("ascii", "ignore").decode().lower().replace("-", " ")
    s = re.sub(r"\s+", " ", re.sub(r"\b(jr|sr|ii|iii|iv)\b|[^a-z ]", "", s)).strip()
    return APELIDO.get(s, s)


# ---- notícias ----
def status(pag, texto_canais):
    st, hoje = {}, datetime.now(timezone.utc) - timedelta(hours=10); ontem = hoje - timedelta(days=1)
    dn, on, dm = hoje.strftime("%A"), ontem.strftime("%A"), f"{hoje:%b}. {hoje.day}"
    ini = (hoje.replace(hour=0, minute=0) + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M"); ont = (ontem + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M")
    for lin in re.findall(r"<tr[^>]*>(.*?)</tr>", pag, re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", lin, re.S)]
        if len(c) < 7: continue
        k, tx = nn(c[0]), c[-1]; h = re.search(rf"{re.escape(dm)}\)|{dn}", tx)
        if h and re.search(r"\bOUT\b|not play|ruled out", tx): st[k] = "out"
        elif c[5] == "Out": st[k] = "questionable" if f"{ontem:%b}. {ontem.day})" in tx and "game" in tx else "out"  # fora só no jogo de ontem: não sei de hoje
        elif h:
            m = re.search(r"Questionable|Doubtful|Probable", tx)
            if m: st[k] = m.group(0).lower()
    for x in sorted(json.loads(texto_canais)["noticias"], key=lambda x: x["data"]):  # canais por cima: chegam antes
        d, tx = x["data"], x["texto"]
        if (d >= ini and on not in tx) or (d >= ont and dn in tx) or (d >= ont and re.search(r"weeks?\b|season|\d+ days", tx)): st[nn(x["nome"])] = x["status"]
    return st


def titulares(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S); h = h[h.find("Verified Lineup"):]
    tk = [x.strip() for x in re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", h)).replace("&#160;", "").split("|")]; tk = [x for x in tk if x]
    T, quem, P = {}, None, ("PG", "SG", "SF", "PF", "C")
    for i, x in enumerate(tk):
        m = re.match(r"([A-Z]{3}) @ ([A-Z]{3})\b", x)
        if m: quem = m.groups()
        elif x in P and quem:
            k = []
            for y in tk[i + 1:i + 9]:
                if y in P or " @ " in y: break
                if len(y) > 3 and " " in y: k.append(y)
            if len(k) >= 2:
                for q, y in zip(quem, k): T.setdefault(q, []).append(nn(y))
    return {t: v for t, v in T.items() if len(v) == 5}


# ---- odds ----
# 21/12 13h29: a Bota Ficha respondeu 403 ao servidor (10 páginas a cada 3 min + ensaios = pesado demais). Regra da casa: NÃO contornar
# (nem outro endereço, nem outro navegador). Com 403, para tudo e só confere 1 página por hora; liberando, volta bem mais leve.
class Bloqueio(Exception): pass


BLOQ = dict(desde=None, tenta=0.0); ARQ_BLOQ = AQUI / "bloqueio.json"   # guardado: reiniciar o serviço não bate de novo na porta


def ler_bloqueio():
    try: BLOQ.update(json.loads(ARQ_BLOQ.read_text()))
    except Exception: pass


def guardar_bloqueio(): ARQ_BLOQ.write_text(json.dumps(BLOQ))
VOLTA = 1200   # s entre leituras de todos os jogos (era 180)


def casa(url):
    if BLOQ["desde"] and time.time() < BLOQ["tenta"]: raise Bloqueio("esperando")
    r = S.get(url, timeout=30)
    if r.status_code in (401, 403, 429, 503):
        if not BLOQ["desde"]: BLOQ["desde"] = time.time(); log("CASA BLOQUEOU", r.status_code)
        BLOQ["tenta"] = time.time() + 3600; guardar_bloqueio(); raise Bloqueio(str(r.status_code))
    r.raise_for_status()
    if BLOQ["desde"]: log("casa voltou a responder"); BLOQ["desde"] = None; guardar_bloqueio()
    return r.text


def lista():
    h = casa(CASA + "?esporte=basquete"); o = {}; nba = "|".join(TM)
    for b in h.split("<article")[1:]:
        m = re.search(r'/esportes/odds/jogo/(\d+)"[^>]*aria-label="Ver todos os mercados de ([^"]+)"', b); q = re.search(r"(Hoje|Amanh\S+|\d\d/\d\d)\s*<b>(\d\d):(\d\d)</b>", b)
        if not m or not q or not re.fullmatch(rf".*({nba}) x .*({nba})", html.unescape(m[2])): continue
        ag = datetime.now(); d = ag.date() if q[1] == "Hoje" else ag.date() + timedelta(days=1)
        if q[1][0].isdigit() or datetime(d.year, d.month, d.day, int(q[2]), int(q[3])) > (ag - timedelta(hours=6)).replace(hour=6, minute=0) + timedelta(days=1): continue  # só a rodada de hoje
        o[m[1]] = dict(nome=html.unescape(m[2]), ini=datetime(d.year, d.month, d.day, int(q[2]), int(q[3])), times=[TM[next(k for k in TM if x.endswith(k))] for x in html.unescape(m[2]).split(" x ")])
    return o


def ler_jogo(g):
    h = casa(f"{CASA}/jogo/{g}"); o = {}
    for m in re.finditer(r'<button[^>]*data-combo-chave="(jogador_[^"|]+)\|\d+"[^>]*>', h):
        if m[1] not in MK or "disabled" in m[0].split(">")[0].replace("aria-disabled=\"false\"", ""): continue
        a = dict(re.findall(r'data-(odd|rotulo)="([^"]*)"', m[0])); r = re.match(r"(.+?) — (Mais|Menos) de ([\d,]+)$", html.unescape(a.get("rotulo", "")))
        if r: o.setdefault((nn(r[1]), MK[m[1]], float(r[3].replace(",", "."))), {})[r[2]] = float(a["odd"])
    return {k: v for k, v in o.items() if len(v) == 2}


# 22/12 (dono: "as odds sempre tão desatualizadas, faz alguma coisa"): com a Bota Ficha bloqueada, a casa do modelo passa a ser a
# Ivibet, pela mesma API aberta que a página dela usa (o ivibet.py da Cúpula já lê assim). Jogo da Ivibet = código "i" + id.
IVI_API = "https://platform.ivi-betwins.com/api"; IVI_LIGA = 1008918
IVI_MK = {981: "PTS", 217: "REB", 1014: "AST", 751: "3PT", 2602: "PRA", 3236: "PR", 3235: "PA", 3237: "RA"}   # total "jogador: mais/menos de X"
IVI_DEGRAU = {398: "PTS", 1057: "REB", 743: "AST", 94: "3PT"}   # "Fulano 15+" = Mais de 14,5 (só o lado do Mais)
IVI_VOLTA = 15   # 22/12 (dono: "ler as odds da Ivibet o maior tempo possível"): cada jogo a cada ~15 s (API aberta, 1 pedido por jogo)
USA_BOTAFICHA = False   # 22/12 (dono: "esquece a Bota Ficha, vamos focar na Ivibet"): nenhum pedido à Bota Ficha
# 23/12 (dono: "sim, faz isso"): a Bota Ficha voltou a responder -> lida JUNTO com a Ivibet (não substitui), bem leve:
# lista de jogos a cada 10 min, cada jogo a cada 5 min (2 min com notícia de desfalque). 403 de novo = para sozinha (Bloqueio).
BOTA_JUNTO = True; BOTA_LISTA, BOTA_VOLTA, BOTA_QUENTE = 600, 300, 120
BOTA_NOTICIA = 45   # 23/12 (dono: "as linhas se mexem pouco tempo após a notícia"): o jogo da notícia a cada 45 s nos primeiros 15 min


def ivi(params):
    r = S.get(IVI_API + "/event/list", params=params, timeout=25); r.raise_for_status(); d = r.json()
    if d.get("status") != "ok": raise RuntimeError(f"Ivibet: {d.get('error') or d.get('code')}")
    return d["data"]


def lista_ivi():
    d = ivi({"period": 0, "status_in": 0, "limit": 150, "main": 1, "relations": ["competitors"], "sportId_eq": 2, "leagueId_eq": IVI_LIGA, "oddsExists_eq": 1, "lang": "pt"})
    comp = {c["id"]: c["name"] for c in d["relations"].get("competitors") or []}; o = {}; ag = datetime.now()
    for e in d["items"]:
        if e.get("leagueId") != IVI_LIGA: continue
        nomes = [comp.get(e["competitor1Id"], ""), comp.get(e["competitor2Id"], "")]
        ts = [next((TM[k] for k in TM if x.endswith(k)), None) for x in nomes]
        if None in ts: continue
        ini = datetime.fromisoformat(e["time"]).replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=-3))).replace(tzinfo=None)
        if ini > (ag - timedelta(hours=6)).replace(hour=6, minute=0) + timedelta(days=1): continue   # só a rodada de hoje
        o[f"i{e['id']}"] = dict(nome=" x ".join(nomes), ini=ini, times=ts)
    return o


def ler_jogo_ivi(g):
    d = ivi({"eventId_eq": g[1:], "main": 0, "relations": ["odds", "players"], "lang": "pt"}); o = {}
    pl = {p["id"]: p["name"] for p in d["relations"].get("players") or []}
    for m in (d["relations"].get("odds") or {}).get(g[1:]) or []:
        s, spec = IVI_MK.get(m["id"]), m.get("specifiers") or ""
        mp, mt = re.search(r"player=(\d+)", spec), re.search(r"total=([\d.]+)", spec)
        if not s or m.get("status") != 1 or not mp or not mt or int(mp[1]) not in pl: continue
        n = pl[int(mp[1])]; n = " ".join(reversed([x.strip() for x in n.split(",", 1)])) if "," in n else n   # "Grimes, Quentin"
        x = {("Mais" if oc["vendorOutcomeId"] == "12" else "Menos"): oc["odds"] for oc in m["outcomes"] if oc.get("active") and oc["vendorOutcomeId"] in ("12", "13")}
        if len(x) == 2: o[(nn(n), s, float(mt[1]))] = x
    for m in (d["relations"].get("odds") or {}).get(g[1:]) or []:   # 22/12 (dono: "o máximo de props"): linhas alternativas N+
        s, spec = IVI_DEGRAU.get(m["id"]), m.get("specifiers") or ""
        mp = re.search(r"playerprops:\d+:(\d+)$", spec)
        if not s or m.get("status") != 1 or not mp or int(mp[1]) not in pl: continue
        n = pl[int(mp[1])]; n = nn(" ".join(reversed([x.strip() for x in n.split(",", 1)])) if "," in n else n)
        for oc in m["outcomes"]:
            q = str(oc.get("vendorOutcomeId") or "").rsplit(":", 1)[-1]
            if oc.get("active") and q.isdigit() and int(q) >= 1: o.setdefault((n, s, int(q) - 0.5), {"Mais": oc["odds"], "Menos": None})
    return o


# 23/12 (dono: "liga a Betako ao nosso modelo NBA... está começando a sair notícias, mete marcha"): Betako (mesmo provedor
# da Futamina) lida JUNTO com Ivibet/Bota Ficha, pela página pública dela (as odds vêm no HTML). Jogo da Betako = "k" + id.
BK = "https://betako.space"; BK_LISTA, BK_VOLTA, BK_QUENTE = 600, 120, 40
BK_MK = {"Pontos do jogador": "PTS", "Rebotes do jogador": "REB", "Assistências do jogador": "AST", "Cestas de 3 do jogador": "3PT",
         "Pontos + rebotes + assistências do jogador": "PRA", "Pontos + rebotes do jogador": "PR",
         "Pontos + assistências do jogador": "PA", "Assistências + rebotes do jogador": "RA"}
BK_SEL = {}   # (g, jogador, stat, linha, lado) -> id da seleção (vai no link ?boletim= que monta o cupom)


BK_NAV = threading.Lock()


def bk_pag(url):
    # 28/12 (dono: "nosso bot de nba ta ligado? nao pegou nenhuma bet"): a leitura simples passou a levar 403 do Cloudflare
    # -> lê pelo Chrome da Betako do robô (robo-bknav, pelo proxy do dono, autorizado pela casa): 1 aba, lê e fecha
    import subprocess
    with BK_NAV:
        p = subprocess.run(["/opt/robo/venv/bin/python", str(Path(__file__).with_name("bk_html.py")), url],
                           capture_output=True, text=True, timeout=90)
    if p.returncode == 2: raise Bloqueio("betako bloqueou o navegador")
    if p.returncode or len(p.stdout) < 5000: raise RuntimeError(f"betako pelo navegador: {p.stderr.strip()[-150:] or 'página vazia'}")
    return p.stdout.replace('\\"', '"')


def lista_bk():
    h = bk_pag(BK + "/esportes?liga=nba"); o = {}; ag = datetime.now()
    for m in re.finditer(r'aria-label="Todos os mercados de ([^"]+)" href="/esportes\?jogo=([0-9a-f-]{36})".{0,900}?betfeat__when">(\d\d)/(\d\d) (\d\d):(\d\d)<', h, re.S):
        nomes = html.unescape(m[1]).split(" x ")
        ts = [next((TM[k] for k in TM if x.strip().endswith(k)), None) for x in nomes]
        if len(ts) != 2 or None in ts: continue
        ini = datetime(ag.year, int(m[4]), int(m[3]), int(m[5]), int(m[6]))
        if ini < ag - timedelta(days=180): ini = ini.replace(year=ag.year + 1)
        if ini > (ag - timedelta(hours=6)).replace(hour=6, minute=0) + timedelta(days=1): continue   # só a rodada de hoje
        o["k" + m[2]] = dict(nome=" x ".join(nomes), ini=ini, times=ts)
    return o


def ler_jogo_bk(g):
    h = bk_pag(f"{BK}/esportes?jogo={g[1:]}"); o = {}
    for m in re.finditer(r'"name":"([^"]+?) \(incluindo Prorrogação\)","outcomes":\[([^\]]*)\]', h):
        s = BK_MK.get(m[1])
        if not s: continue
        for q in re.finditer(r'\{"id":"([^"]+)","key":[^,]*,"label":"(?:Mais|Menos) de","pick":"(.+?) (Mais|Menos) de ([\d.]+)","odds":([\d.]+)', m[2]):
            k = (nn(q[2]), s, float(q[4])); o.setdefault(k, {"Mais": None, "Menos": None})[q[3]] = float(q[5])
            BK_SEL[(g, k[0], s, k[2], q[3])] = q[1]
    return o


def coletor_bk():
    ult = 0
    while True:
        try:
            if time.time() - ult > BK_LISTA:
                n = lista_bk(); ult = time.time()
                with trava:
                    for g in [g for g, j in JOGOS.items() if g[0] == "k" and j["ini"] < datetime.now() - timedelta(hours=6)]: JOGOS.pop(g)
                    JOGOS.update({g: j for g, j in n.items() if g not in JOGOS or j["ini"] != JOGOS[g]["ini"]})
            for g, j in [(g, j) for g, j in list(JOGOS.items()) if g[0] == "k" and j["ini"] > datetime.now()]:
                if FOTOS[g] and time.time() - FOTOS[g][-1][0] < (BK_QUENTE if quente(j) else BK_VOLTA): continue
                fotografar(g); time.sleep(3)
            guardar_fotos()
        except Bloqueio as ex: log("betako bloqueou:", ex); time.sleep(600); continue
        except Exception as ex: log("betako:", type(ex).__name__, ex)
        time.sleep(10)


# 24/12 (dono: "lá eles demoram MUITO pra alterar as linhas após informações dos jogos, vai ser muito bom pro nosso método"):
# LuckVolt JUNTO com as outras, pela API aberta do site (sem login). Jogo da LuckVolt = "l" + id. Props em escada: "e_jpts_jog"
# h "20" = 20+ = Mais de 19,5; "...u_jog" = Menos de (mesma linha). Leve: lista a cada 10 min, jogo a cada 60 s (20 s com notícia).
LV = "https://luckvolt-b3.com"; LV_LISTA, LV_VOLTA, LV_QUENTE = 600, 60, 20
LV_MK = {"e_jpts_jog": ("PTS", "Mais"), "e_jptsu_jog": ("PTS", "Menos"), "e_jreb_jog": ("REB", "Mais"), "e_jrebu_jog": ("REB", "Menos"),
         "e_jast_jog": ("AST", "Mais"), "e_jastu_jog": ("AST", "Menos"), "e_j3p_jog": ("3PT", "Mais"), "e_jpra_jog": ("PRA", "Mais"),
         "e_jpr_jog": ("PR", "Mais"), "e_jpa_jog": ("PA", "Mais"), "e_jra_jog": ("RA", "Mais")}


def lv_get(cam):
    r = S.get(LV + cam, timeout=25)
    if r.status_code in (401, 403, 429, 503): raise Bloqueio(f"luckvolt {r.status_code}")
    r.raise_for_status(); return r.json()


def lista_lv():
    d = lv_get("/api/esportes/basquete"); o = {}; ag = datetime.now()
    for j in d.get("jogos") or []:
        if (j.get("league") or {}).get("id") != 12 or ((j.get("fixture") or {}).get("status") or {}).get("short") != "NS": continue
        tm = j.get("teams") or {}; nomes = [(tm.get("home") or {}).get("name") or "", (tm.get("away") or {}).get("name") or ""]
        ts = [next((TM[k] for k in TM if x.strip().endswith(k)), None) for x in nomes]
        if len(ts) != 2 or None in ts: continue
        ini = datetime.fromisoformat(j["fixture"]["date"].replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
        if ini > (ag - timedelta(hours=6)).replace(hour=6, minute=0) + timedelta(days=1): continue   # só a rodada de hoje
        o["l" + str(j["fixture"]["id"])] = dict(nome=" x ".join(nomes), ini=ini, times=ts)
    return o


def ler_jogo_lv(g):
    d = lv_get(f"/api/esportes/basquete/{g[1:]}"); o = {}
    for mk in d.get("mercados") or []:
        st = LV_MK.get(mk.get("m"))
        if not st: continue
        for s in mk.get("sels") or []:
            if s.get("h") is None or not s.get("odd"): continue
            L = float(s["h"]) - 0.5 if st[1] == "Mais" and float(s["h"]).is_integer() else float(s["h"])
            o.setdefault((nn(s.get("v") or ""), st[0], L), {"Mais": None, "Menos": None})[st[1]] = float(s["odd"])
    return o


def coletor_lv():
    ult = 0
    while True:
        try:
            if time.time() - ult > LV_LISTA:
                n = lista_lv(); ult = time.time()
                with trava:
                    for g in [g for g, j in JOGOS.items() if g[0] == "l" and j["ini"] < datetime.now() - timedelta(hours=6)]: JOGOS.pop(g)
                    JOGOS.update({g: j for g, j in n.items() if g not in JOGOS or j["ini"] != JOGOS[g]["ini"]})
            for g, j in [(g, j) for g, j in list(JOGOS.items()) if g[0] == "l" and j["ini"] > datetime.now()]:
                if FOTOS[g] and time.time() - FOTOS[g][-1][0] < (LV_QUENTE if quente(j) else LV_VOLTA): continue
                fotografar(g); time.sleep(2)
            guardar_fotos()
        except Bloqueio as ex: log("luckvolt bloqueou:", ex); time.sleep(900); continue
        except Exception as ex: log("luckvolt:", type(ex).__name__, ex)
        time.sleep(10)


def nome_casa(g): return "Ivibet" if g[0] == "i" else "Betako" if g[0] == "k" else "LuckVolt" if g[0] == "l" else "Bota Ficha"


JOGOS, FOTOS = {}, collections.defaultdict(list)   # FOTOS[jogo] = [(hora, odds)], última ~1h15


def fotografar(g):
    o = ler_jogo_ivi(g) if g[0] == "i" else ler_jogo_bk(g) if g[0] == "k" else ler_jogo_lv(g) if g[0] == "l" else ler_jogo(g); t = time.time()
    with trava:
        ant = FOTOS[g][-1][1] if FOTOS[g] else {}
        # 22/12: leitura a cada ~15 s, mas o histórico guarda 1 foto a cada 3 min (a linha de ANTES da notícia) + a mais nova
        if len(FOTOS[g]) >= 2 and t - FOTOS[g][-2][0] < 170: FOTOS[g][-1] = (t, o)
        else: FOTOS[g].append((t, o))
        FOTOS[g][:] = FOTOS[g][-26:]
    mud = {"|".join(map(str, k)): [ant.get(k), o.get(k)] for k in ant.keys() | o.keys() if ant.get(k) != o.get(k)}
    if ant and mud: site.movimento(g, ant, o)
    site.ABERTURA.setdefault(g, o)
    if mud:
        with open(f"odds_{datetime.now():%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(dict(t=datetime.now().isoformat(timespec="seconds"), jogo=g, nome=JOGOS[g]["nome"], mudou=mud), ensure_ascii=False) + "\n")
    return o


def link(g):
    if g[0] == "i": return f"https://ivi-betwins.com/pt/prematch/basketball/{IVI_LIGA}/{g[1:]}"
    if g[0] == "k": return f"{BK}/esportes?jogo={g[1:]}"
    if g[0] == "l": return f"{LV}/esportes/basquete/jogo-{g[1:]}"
    return f"{CASA}?esporte=basquete" if g[0] == "x" else f"{CASA}/jogo/{g}?aba=jogadores"


def grade():
    """Jogos do dia pela página de escalações, para o site não ficar vazio quando a casa não responde (sem odds; o código começa com x)."""
    tx = html.unescape(re.sub(r"<[^>]+>", " ", S.get(BM + "nbalineups.aspx", timeout=25).text)); et = datetime.now(timezone.utc) - timedelta(hours=5); n = {}
    nome = {v: k for k, v in TM.items()}
    for f, c, h, m, ap in re.findall(r"\b([A-Z]{3}) @ ([A-Z]{3})\s+(\d+):(\d\d) (AM|PM) ET", tx):
        if f in nome and c in nome: n["x" + c] = dict(nome=f"{nome[c]} x {nome[f]}", times=[c, f], ini=datetime(et.year, et.month, et.day, int(h) % 12 + 12 * (ap == "PM"), int(m)) + timedelta(hours=2))
    return n


def guardar_fotos():
    (AQUI / "fotos.json").write_text(json.dumps({g: dict(nome=j["nome"], ini=j["ini"].isoformat(), times=j["times"], t=FOTOS[g][-1][0], o=[[*k, v["Mais"], v["Menos"]] for k, v in FOTOS[g][-1][1].items()]) for g, j in list(JOGOS.items()) if FOTOS[g]}), encoding="utf-8")


def ler_fotos():
    try: d = json.loads((AQUI / "fotos.json").read_text(encoding="utf-8"))
    except Exception: return
    for g, x in d.items():
        ini = datetime.fromisoformat(x["ini"])
        if ini > datetime.now() - timedelta(hours=6): JOGOS[g] = dict(nome=x["nome"], ini=ini, times=x["times"]); FOTOS[g].append((x["t"], {(n, s, L): {"Mais": a, "Menos": b} for n, s, L, a, b in x["o"]}))


def coletor():
    while True:
        ini = time.time()
        try:
            if not USA_BOTAFICHA: raise Bloqueio("desligada")   # 22/12 (dono): foco na Ivibet; a Bota Ficha não é mais consultada
            n = lista()
            with trava:
                tem = {tuple(sorted(j["times"])) for j in n.values()}   # a Bota Ficha voltou: sai a Ivibet dos mesmos jogos
                for g in [g for g, j in JOGOS.items() if g[0] == "x" or (g[0] == "i" and tuple(sorted(j["times"])) in tem) or j["ini"] < datetime.now() - timedelta(hours=6)]: JOGOS.pop(g)
                JOGOS.update({g: j for g, j in n.items() if g not in JOGOS or j["ini"] != JOGOS[g]["ini"]})  # o que já começou continua no site
        except Bloqueio:
            try:   # 22/12: Bota Ficha bloqueada -> Ivibet (troca os jogos da Bota Ficha que ainda não começaram pelos da Ivibet)
                n = lista_ivi()
                if n:
                    with trava:
                        tem = {tuple(sorted(j["times"])) for j in n.values()}
                        for g in [g for g, j in JOGOS.items() if g[0] != "i" and (g[0] == "x" or (not BOTA_JUNTO and tuple(sorted(j["times"])) in tem) or j["ini"] < datetime.now() - timedelta(hours=6))]: JOGOS.pop(g)
                        JOGOS.update({g: j for g, j in n.items() if g not in JOGOS or j["ini"] != JOGOS[g]["ini"]})
                    for g in [g for g, j in list(JOGOS.items()) if g[0] == "i" and j["ini"] > datetime.now()]:
                        try: fotografar(g)
                        except Exception as ex: log("ivibet", g, type(ex).__name__, ex)
                        time.sleep(1)
                    guardar_fotos(); time.sleep(max(5, IVI_VOLTA - (time.time() - ini))); continue
            except Exception as ex: log("ivibet:", type(ex).__name__, ex)
            try:
                if not any(j["ini"] > datetime.now() - timedelta(hours=6) for j in JOGOS.values()):
                    n = grade()
                    with trava: JOGOS.clear(); JOGOS.update(n)
                    log("grade sem a casa:", len(n), "jogos")
            except Exception as ex: log("grade:", type(ex).__name__, ex)
            time.sleep(60); continue
        except Exception as ex: log("lista:", type(ex).__name__, ex)
        for g in [g for g, j in list(JOGOS.items()) if j["ini"] > datetime.now()]:
            try: fotografar(g)
            except Bloqueio: break
            except Exception as ex: log("jogo", g, type(ex).__name__, ex)
            time.sleep(6)
        guardar_fotos()
        time.sleep(max(60, VOLTA - (time.time() - ini)))


def quente(j):
    return any(x["time"] in j["times"] and time.time() - x["t"] < 3 * 3600 for x in getattr(site, "DIARIO", {}).get("noticias", []))


def coletor_bota():
    """23/12: Bota Ficha junto com a Ivibet (jogos com código numérico). Leve: 1 página a cada ~8 s, no máximo."""
    ult_lista = 0
    while True:
        try:
            if time.time() - ult_lista > BOTA_LISTA:
                n = lista(); ult_lista = time.time()
                with trava:
                    for g in [g for g, j in JOGOS.items() if g[0] == "x" or (g[0] not in "ix" and j["ini"] < datetime.now() - timedelta(hours=6))]: JOGOS.pop(g)
                    JOGOS.update({g: j for g, j in n.items() if g not in JOGOS or j["ini"] != JOGOS[g]["ini"]})
            for g, j in [(g, j) for g, j in list(JOGOS.items()) if g[0] not in "ixk" and j["ini"] > datetime.now()]:
                if FOTOS[g] and time.time() - FOTOS[g][-1][0] < (BOTA_QUENTE if quente(j) else BOTA_VOLTA): continue
                fotografar(g); time.sleep(8)
            guardar_fotos()
        except Bloqueio: time.sleep(300); continue
        except Exception as ex: log("bota:", type(ex).__name__, ex)
        time.sleep(15)


# ---- modelo ----
def carregar_modelo():
    with contextlib.redirect_stdout(io.StringIO()): exec(compile((AQUI / "modelo.py").read_text(encoding="utf-8"), "modelo.py", "exec"), globals())
    # 24/12 (parte 3): AST/REB pelas oportunidades (potencial.py); só na projeção ao vivo, o treino acima fica igual
    import potencial
    _b0 = globals()["base"]
    def _base_pot(time_, _b0=_b0):
        B, H = _b0(time_)
        for n, b in B.items():
            b["taxa"] = potencial.ajustar(n, b["taxa"])
        return B, H
    globals()["base"] = _base_pot


def pmais(mu, s, L): a, b = LIN[-1]["disp"][s]; return 1 - nb(mu, a * mu + b * mu * mu, int(L))


def media_da_casa(p, s, L):
    lo, hi = .02, 90
    for _ in range(40):
        m = (lo + hi) / 2; lo, hi = (m, hi) if pmais(m, s, L) < p else (lo, m)
    return lo


def proj(t, st, tit):
    B, H = base(t); box = {n: dict(m=0, tit=nn(n) in tit, **{k: 0 for k in ST}) for n in B if st.get(nn(n)) not in ("out", "doubtful") and B[n]["sumiu"] <= 3}
    return {nn(l["n"]): min(42, max(1, l["m0"] + sum(u * v for u, v in zip(co, X(l))))) for l in linha(t, box)}, {nn(n): b for n, b in B.items()}


def comparar(t, a, d, antes, agora):
    """a, d = (status, titulares) antes/depois; antes, agora = odds da casa. Devolve as apostas com valor."""
    B = base(t)[0]; velho = {nn(n): "out" for n, b in B.items() if b["sumiu"] >= 2}   # não joga há 2+ jogos: a casa já sabe, não é notícia
    a, d = ({**velho, **a[0]}, a[1]), ({**velho, **d[0]}, d[1])
    (pa, B), (pd, _) = proj(t, *a), proj(t, *d); fora = lambda e, n: e[0].get(n) in ("out", "doubtful")
    sai = [n for n in B if fora(d, n) and not fora(a, n) and B[n]["m"] >= 12]; volta = [n for n in B if fora(a, n) and not fora(d, n) and B[n]["m"] >= 12]
    w = min([PESO.get(a[0].get(n), 1) for n in sai] or [1]); top = sorted(B.values(), key=lambda b: -b["m"])[:10]
    perda = {k: (sum(B[n]["taxa"][k] * B[n]["m"] for n in sai) - sum(B[n]["taxa"][k] * B[n]["m"] for n in volta)) / (sum(b["taxa"][k] * b["m"] for b in top) or 1) for k in USO}
    mu = collections.defaultdict(list)
    for (n, s, L), o in antes.items():
        if n in pa and n in pd and o["Mais"] and o["Menos"]: mu[(n, s)].append(media_da_casa((1 / o["Mais"]) / (1 / o["Mais"] + 1 / o["Menos"]), s, L))
    out = []
    for (n, s, L), o in agora.items():
        if (n, s) not in mu or fora(d, n): continue
        dm = (pd[n] - pa[n]) * w
        m0 = sum(mu[(n, s)]) / len(mu[(n, s)]); pt = CB.get(s, (s,)); tx = B[n]["taxa"]; tot = sum(tx[k] for k in pt) or 1
        m1 = m0 * (pa[n] + dm) / pa[n] * (1 + w * sum(tx[k] / tot * USO.get(k, 0) * perda.get(k, 0) for k in pt))
        if abs(dm) < GANHO_MIN and abs(m1 / m0 - 1) < GANHO_USO: continue
        lado = "Mais" if m1 > m0 else "Menos"
        if not o.get(lado): continue   # linha alternativa só tem o Mais
        p = pmais(m1, s, L); p = p if lado == "Mais" else 1 - p; ev = p * o[lado] - 1
        out.append(dict(time=t, n=n, stat=s, linha=L, lado=lado, odd=o[lado], justa=round(1 / p, 2), ev=round(ev, 3), min0=round(pa[n], 1), min1=round(pa[n] + dm, 1),
                        antes=antes.get((n, s, L), {}).get(lado), casa=round(m0, 1), proj=round(m1, 1)))
    return sorted(out, key=lambda x: -x["ev"]), sai, volta


def br(x): return f"{x:.2f}".replace(".", ",")


EST = [None]   # (status, titulares) mais novo, posto pelo vigia


def metodo(g, st, T):
    """21/12 (dono: "quero só apostas que tenham valor dentro disso", minutagem/rotação/desfalques). {(jogador, lado): {...}} de quem o nosso
    método aponta HOJE: minutos mudam >= GANHO_MIN no lado da aposta E há um motivo concreto (colega fora, colega voltando, virou/perdeu titular)."""
    out = {}
    for t in JOGOS[g]["times"]:
        tit = T.get(t, []); pm, B = proj(t, st, tit); H = hist[t]
        nomes = {nn(n): n for _, b in H[-24:] for n in b}; ult = {nn(n): b[n] for b in [H[-1][1]] for n in b}
        fora = [n for n in B if n not in pm and B[n]["m"] >= 12 and B[n]["sumiu"] <= 10]
        volta = [n for n in pm if n in tit and n in B and 1 <= B[n]["sumiu"] <= 10 and B[n]["m"] >= 12]   # só quem está na escalação de hoje: ter ficado no banco no último jogo não é "volta"
        top = sorted(B.values(), key=lambda b: -b["m"])[:10]; rec = [n for n in fora if B[n]["sumiu"] <= 3]   # ausência mais velha já está nas médias
        uso = {k: 1 + USO[k] * sum(B[n]["taxa"][k] * B[n]["m"] for n in rec) / (sum(b["taxa"][k] * b["m"] for b in top) or 1) for k in USO}
        for n, m in pm.items():
            b = B.get(n)
            if not b: continue
            if abs(m - b["m"]) < GANHO_MIN:
                # 23/12 (dono: "35 -> 35 minutos? COM CERTEZA ta errado"): sem mudança de minutos não avisa nem aposta (o caminho "só uso" saiu)
                if False and rec and m >= b["m"] - .5 and b["m"] >= 15: out[(n, "Mais")] = dict(time=t, m0=round(b["m"], 1), m1=round(m, 1), taxa=b["taxa"], uso=uso, so_uso=m / b["m"], pq=["sem " + ", ".join(nomes.get(q, q.title()) for q in sorted(rec, key=lambda q: -B[q]["m"])[:3])])
                continue
            lado = "Mais" if m > b["m"] else "Menos"; era = (ult.get(n) or {}).get("tit"); pq = []
            if lado == "Mais" and tit and n in tit and era is not None and not era: pq.append("virou titular")
            if lado == "Menos" and tit and n not in tit and era: pq.append("perdeu a vaga de titular")
            quem = [q for q in (fora if lado == "Mais" else volta) if q != n]
            if quem: pq.append(("sem " if lado == "Mais" else "volta de ") + ", ".join(nomes.get(q, q.title()) for q in sorted(quem, key=lambda q: -B[q]["m"])[:3]))
            if pq: out[(n, lado)] = dict(time=t, m0=round(b["m"], 1), m1=round(m, 1), taxa=b["taxa"], uso=uso if lado == "Mais" else {}, pq=pq,
                                         adv=next((x for x in JOGOS[g]["times"] if x != t), None), **contexto(t, JOGOS[g]))   # 24/12: defesa adversária
    return out


# 26/12 (dono: "NBA não é só matemática... análise técnica e informações"): testado na temporada (nba_hist, 6.000+ jogos de
# jogador): titular NÃO perde minutos em lavada nem no 2º jogo seguido (0,99-1,00), mas o RESERVA (12-28 min) ganha: +9,5% no
# 2º jogo em 2 dias e +3,7% quando a diferença de saldo dos times é grande (>= 7 pontos por jogo, metade para cada lado).
F_RES_B2B, F_RES_LAV = 1.095, 1.037


_HC = [0, {}]


def _HIST_CTX():
    mt = (AQUI / "nba_hist.json").stat().st_mtime
    if mt != _HC[0]: _HC[:] = [mt, json.loads((AQUI / "nba_hist.json").read_text(encoding="utf-8"))]
    return _HC[1]


def contexto(t, j):
    try:
        dia = j["ini"].date(); H = hist[t]
        b2b = bool(H) and H[-1][0] == (dia - timedelta(days=1)).isoformat()
        R = _HIST_CTX()
        def net(tm):
            v = []
            for d in sorted(R)[::-1]:
                for jj in R[d]:
                    if jj.get("final") and tm in (jj["fora"], jj["casa"]):
                        a, b = int(jj["pts_fora"]), int(jj["pts_casa"]); v.append((a - b) if jj["fora"] == tm else (b - a))
                if len(v) >= 20: break
            return sum(v) / len(v) if len(v) >= 8 else None
        o = next((x for x in j["times"] if x != t), None); a, b = net(t), net(o)
        dif = None if a is None or b is None else round((a - b) / 2 + (1.5 if j["times"][-1] == t else -1.5), 1)
        return dict(b2b=b2b, dif=dif)
    except Exception as ex:
        log("contexto", t, type(ex).__name__, ex); return {}


def do_metodo(M, k, lado):
    """A projeção também precisa estar do lado certo da linha."""
    x = M.get((k[0], lado))
    if not x: return None
    pt = CB.get(k[1], (k[1],)); f = sum(x["taxa"][q] * x["uso"].get(q, 1) for q in pt) / (sum(x["taxa"][q] for q in pt) or 1)
    if x.get("so_uso") and f * x["so_uso"] < 1 + GANHO_USO: return None
    p = x["taxa"][k[1]] * x["m1"] * f
    if x.get("adv"):   # 24/12 (post DCRACKS): o que o adversário cede, até a véspera (defesa.py)
        import defesa
        p *= sum(x["taxa"][q] * defesa.fator(x["adv"], q) for q in pt) / (sum(x["taxa"][q] for q in pt) or 1)
    if x["m0"] < 28:   # 26/12: reserva no 2º jogo seguido / jogo desequilibrado ganha minutos (ver contexto)
        fr = max(F_RES_B2B if x.get("b2b") else 1, F_RES_LAV if abs(x.get("dif") or 0) >= 3.5 else 1); p *= fr
        if fr > 1: x = dict(x, pq=list(x["pq"]) + ["reserva no 2º jogo seguido" if fr == F_RES_B2B else "jogo desequilibrado (reserva joga mais)"])
    try: pm = pmais(p, k[1], k[2]); pm = round(pm if lado == "Mais" else 1 - pm, 3)   # 26/12: chance do modelo (calibração)
    except Exception: pm = None
    return dict(x, proj=round(p, 1), p_modelo=pm) if (p > k[2]) == (lado == "Mais") else None


def fontes(x):
    v = x.get("fontes") or [None] * 4
    return " · ".join(f"{nome} {br(v[i + 2]) + ' → ' if v[i + 2] else ''}{br(v[i])}" for i, nome in enumerate(("Pinnacle", "FanDuel")) if v[i]) + (f"{' · ' if any(v[:2]) else ''}DraftKings {br(v[5])}" if len(v) > 5 and v[5] else "") + (", estimada pela progressão" if len(v) > 4 and v[4] else "") or ("🧠 só modelo, sem Pinnacle/FanDuel — 1u" if x.get("so_modelo") else "modelo")


def varrer():
    """A cada 10 min: justa de todas as linhas e aviso das que têm valor, com ou sem desfalque (só com odd lida agora)."""
    while True:
        for g, j in list(JOGOS.items()):
            try:
                if j["ini"] <= datetime.now() or not FOTOS[g]: continue
                quente = any(x["time"] in j["times"] and time.time() - x["t"] < 3 * 3600 for x in getattr(site, "DIARIO", {}).get("noticias", [])) \
                    or j["ini"] - datetime.now() < timedelta(minutes=20)   # 23/12: perto do jogo a justa a cada 3 min (fechamento do CLV)
                if time.time() - mercado.MERC.get(g, (0,))[0] < (150 if quente else mercado.CADA - 30): continue   # jogo com notícia: a cada 3 min; os outros, 10
                mercado.atualizar(g, j, FOTOS[g][-1][1], fresco=quente)
                if not EST[0]: continue
                M = metodo(g, *EST[0])
                quais = lambda o: [(v, k, l) for k, x in o.items() for l in ("Mais", "Menos") for v in [x[l] and x[l] >= ODD_MIN and mercado.valor(g, k, l, x[l])] if mercado.passa(v, k[1]) and (k[0], k[1], l, cs(g)) not in AVISADOS and do_metodo(M, k, l)]
                if not quais(FOTOS[g][-1][1]): continue
                velha = None
                if BLOQ["desde"] and g[0] not in "ik": velha, o = FOTOS[g][-1]   # casa bloqueada: avisa com a odd mínima e a hora da última odd vista
                else: o = fotografar(g); mercado.atualizar(g, j, o)
                xs = sorted(quais(o), key=lambda q: -q[0][0])
                if not xs: continue
                r = [dict(time=M[(k[0], l)]["time"], min0=M[(k[0], l)]["m0"], min1=M[(k[0], l)]["m1"], pq=M[(k[0], l)]["pq"], n=k[0], stat=k[1], linha=k[2], lado=l, odd=o[k][l], justa=v[1], ev=round(v[0], 3), fontes=v[2], vale=mercado.vale(o[k][l], v[1]),
                          **{q: w for q, w in (do_metodo(M, k, l) or {}).items() if q in ("proj", "p_modelo", "b2b", "dif")}) for v, k, l in xs]
                r = corte(r, g, j)
                if not r: continue
                txt, links = mensagem("", r, [], [], [], j, g, velha); AVISO_DIRETO and enviar(txt, links); anotar(r, g, j, [], [], velha)
            except Bloqueio: break
            except Exception as ex: log("varrer", g, type(ex).__name__, ex)
        time.sleep(180)


def cs(g): return str(g)[0] if str(g)[:1] in ("i", "k", "l") else "b"   # 23/12: casa do jogo (Ivibet / Bota Ficha) na chave dos avisados


def anotar(bons, g, j, sai, volta, velha):
    for x in bons: AVISADOS.add((x["n"], x["stat"], x["lado"], cs(g)))
    with open("alertas.jsonl", "a", encoding="utf-8") as f:
        for x in bons: f.write(json.dumps(dict(g=g, sel=BK_SEL.get((g, x["n"], x["stat"], x["linha"], x["lado"])) if str(g)[0] == "k" else None, odd_de=velha, quando=datetime.now().isoformat(timespec="seconds"), jogo=j["nome"], ini=j["ini"].isoformat(), sai=sai, volta=volta, **x), ensure_ascii=False) + "\n")
    # 28/12 (dono: "desliga as duplas"): juntar as simples arrisca tudo de uma vez -> desligado (MULT_AVISO)
    try: MULT_AVISO and multipla(g, j, {x["n"] for x in bons}, velha)
    except Exception as ex: log("multipla", type(ex).__name__, ex)


# 28/12 (dono: "a múltipla de jogador com boost de lesão"): o mesmo jogador com 2 avisos no jogo, mesmo lado, estatísticas
# diferentes e ganhando minutos/uso pela lesão. Teste de 21 a 27/12: 57 múltiplas, 25 green, +23,8u (as simples davam +17,6u
# em 319). SÓ AVISO no privado; o robô continua só com as simples. Odd = produto (a casa pode pagar menos ou não deixar combinar).
ARQ_MULT = AQUI / "multiplas.jsonl"; MULT_FEITAS = set(); MULT_AVISO = False
try:
    for _l in open(ARQ_MULT, encoding="utf-8"): _x = json.loads(_l); MULT_FEITAS.add((_x["g"], _x["n"], _x["lado"]))
except Exception: pass


def _boost(x): return bool(x.get("sai") or x.get("pq") or (x.get("min0") and x.get("min1") and x["min1"] - x["min0"] >= GANHO_MIN))


def multipla(g, j, nomes, velha=None):
    if j["ini"] <= datetime.now(): return
    por = collections.defaultdict(dict)
    for ln in open(AQUI / "alertas.jsonl", encoding="utf-8"):
        x = json.loads(ln)
        if x.get("g") != g or x.get("n") not in nomes or x.get("so_modelo") or not _boost(x): continue
        if x["odd"] >= ODD_MAX or x.get("ev", 0) > EV_MAX or (x["n"], x["lado"]) in [(n, l) for gg, n, l in MULT_FEITAS if gg == g]: continue
        d = por[(x["n"], x["lado"])]
        if x["stat"] not in d or x["ev"] > d[x["stat"]]["ev"]: d[x["stat"]] = x
    nome = lambda n: " ".join(p.capitalize() for p in n.split())
    for (n, lado), d in por.items():
        if len(d) < 2: continue
        p = sorted(d.values(), key=lambda x: -x["ev"])[:2]
        odd = p[0]["odd"] * p[1]["odd"]; justa = p[0]["justa"] * p[1]["justa"]
        L = [f"🎯 <b>NBA · Múltipla do jogador</b> (só aviso) · {nome_casa(g)}\n<b>{html.escape(j['nome'])}</b> · {j['ini']:%H:%M}",
             f"<b>{nome(n)}</b>" + (f" · {p[0]['min0']:.0f} → {p[0]['min1']:.0f} min" if p[0].get("min0") and p[0].get("min1") else "")
             + (f"\n<i>{html.escape('; '.join(p[0]['pq']))}</i>" if p[0].get("pq") else f"\n<i>❌ Fora: {html.escape(', '.join(map(nome, p[0]['sai'])))}</i>" if p[0].get("sai") else "")
             + "\n" + "\n".join(f"{i + 1}) {x['lado']} {str(x['linha']).replace('.', ',')} {NOME[x['stat']]} @{br(x['odd'])}" for i, x in enumerate(p)),
             f"Odd da múltipla: <b>@{br(odd)}</b> · justa {br(justa)} · EV +{(odd / justa - 1) * 100:.0f}%".replace(".", ","),
             "⚠️ Confira na casa: múltipla do mesmo jogador às vezes paga menos que o produto (ou não deixa combinar)."
             + (f"\n⚠️ Odds vistas às {datetime.fromtimestamp(velha):%H:%M}." if velha else "")]
        MULT_FEITAS.add((g, n, lado))
        with open(ARQ_MULT, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(g=g, n=n, lado=lado, quando=datetime.now().isoformat(timespec="seconds"), jogo=j["nome"], ini=j["ini"].isoformat(),
                                    pernas=[{k: x[k] for k in ("stat", "linha", "odd", "justa", "ev")} for x in p], odd=round(odd, 3)), ensure_ascii=False) + "\n")
        enviar("\n\n".join(L), [("Abrir as props do jogo", link(g))])
        log("multipla", n, lado, round(odd, 2))


def mensagem(t, r, sai, volta, novos_tit, j, g, velha=None):
    nome = lambda n: " ".join(p.capitalize() for p in n.split()); m = []
    if sai: m.append("❌ Fora: " + ", ".join(map(nome, sai)))
    if volta: m.append("✅ Vai jogar: " + ", ".join(map(nome, volta)))
    if novos_tit: m.append("⭐ Titular provável: " + ", ".join(map(nome, novos_tit)))
    L = [f"🏀 <b>NBA · {nome_casa(g)}</b>\n<b>{html.escape(j['nome'])}</b> · {j['ini']:%H:%M}"] + (["\n".join(m)] if m else [])
    por = collections.OrderedDict()
    for x in r: por.setdefault(x["n"], []).append(x)
    for n, xs in list(por.items())[:4]:
        L.append(f"<b>{nome(n)}</b>" + (f" · {xs[0]['min0']:.0f} → {xs[0]['min1']:.0f} min" if xs[0].get("min0") else "") + (f"\n<i>{html.escape('; '.join(xs[0]['pq']))}</i>" if xs[0].get("pq") else "") + "\n" + "\n".join(
            f"{x['lado']} {str(x['linha']).replace('.', ',')} {NOME[x['stat']]} <b>@{br(x['odd'])}</b> · justa {br(x['justa'])} ({fontes(x)}) · " + (f"vale a partir de <b>{br(x['justa'] * (1 + mercado.minimo(x.get('fontes'), x.get('stat'))))}</b>" if velha else f"EV +{x['ev'] * 100:.1f}% · 💰 Vale <b>{br(mercado.vale(x['odd'], x['justa']))}%</b>".replace(".", ",")) for x in xs[:2]))
    if velha: L.append(f"⚠️ Odds vistas às {datetime.fromtimestamp(velha):%H:%M}. Não consigo ler a casa agora: confira a linha e a odd no botão antes.")
    return "\n\n".join(L), [("Abrir as props do jogo", link(g))]


def enviar(txt, links=None):
    import privado
    return privado.enviar(txt, links=links)


PRE_EV = .10   # pré-aviso: sem a justa, só o que o modelo dá com folga


def pre_aviso(t, r, sai, j, g, visto):
    """21/12: a casa ficou poucos minutos com a odd velha e a justa só voltou 17 min depois da notícia. Este sai NA HORA, sem justa, e diz isso."""
    nome = lambda n: " ".join(p.capitalize() for p in n.split()); por = collections.OrderedDict()
    for x in r:
        if x["lado"] == "Mais" and x["ev"] >= PRE_EV and x["odd"] >= ODD_MIN: por.setdefault(x["n"], []).append(x)
    if not sai or not por: return None
    L = [f"🚨 <b>NBA · abra a casa AGORA</b>\n<b>{html.escape(j['nome'])}</b> · {j['ini']:%H:%M}\n❌ Fora: {', '.join(map(nome, sai))}"]
    for n, xs in list(por.items())[:3]:
        L.append(f"<b>{nome(n)}</b>\n" + "\n".join(f"Mais {str(x['linha']).replace('.', ',')} {NOME[x['stat']]} · projeção {str(x['proj']).replace('.', ',')} · estava <b>@{br(x['odd'])}</b> · só a partir de <b>{br(x['justa'] * (1 + PRE_EV))}</b>" for x in xs[:2]))
    L.append(f"⚠️ <b>Sem confirmação</b> da Pinnacle/FanDuel: é só o nosso modelo. Se confirmarem, mando outro aviso. Odd vista às {datetime.fromtimestamp(visto):%H:%M}.")
    return "\n\n".join(L), [("Abrir as props do jogo", link(g))]


ESTADO = AQUI / "estado.json"; AVISADOS = set()
try:   # 23/12: reinício não repete aviso (o mesmo aviso saía de novo a cada reinício do serviço)
    for _l in open(AQUI / "alertas.jsonl", encoding="utf-8"):
        _x = json.loads(_l)
        if _x.get("ini", "") > datetime.now().isoformat():
            AVISADOS.add((_x["n"], _x["stat"], _x["lado"], cs(_x.get("g", ""))))
except Exception:
    pass


def vigia():
    ant, eventos, avisados, pag, tpag, T, tsite = None, {}, AVISADOS, "", 0, {}, 0
    try:
        e = json.loads(ESTADO.read_text(encoding="utf-8"))
        if time.time() - e["t"] < 3 * 3600: ant = (e["st"], e["T"]); avisados.update(tuple(x) for x in e["avisados"])
    except Exception: pass
    while True:
        try:
            if time.time() - tpag > 60:
                r1, r2 = S.get(BM + "injuries.aspx", timeout=25), S.get(BM + "nbalineups.aspx", timeout=25)
                if r1.status_code != 200 or r1.text.count("<tr") < 20 or r2.status_code != 200: raise RuntimeError("página de lesões incompleta")  # senão os desfalques "sumiriam" e voltariam como notícia
                pag = r1.text; T = {**T, **titulares(r2.text)}; tpag = time.time()
            dia = (datetime.now(timezone.utc) - timedelta(hours=10)).date()
            if dia != DIA[0]: DIA[0] = dia; site.dia_novo(); ant, T = None, {}; avisados.clear(); eventos.clear(); tpag = 0; continue  # dia novo nos EUA: começa do zero
            st = status(pag, LESOES.read_text(encoding="utf-8")); novo = (st, T)
            if ant:
                mud = {k: [ant[0].get(k), v] for k, v in st.items() if ant[0].get(k) != v}
                if mud: log("mudou", mud); site.noticia(mud)
                for g, j in list(JOGOS.items()):
                    for t in j["times"]:
                        a, d = (ant[0], ant[1].get(t) or T.get(t, [])), (st, T.get(t, []))
                        if sorted(a[1]) == sorted(d[1]) and not any(k in B_NOMES.get(t, ()) for k in mud): continue
                        ev = eventos.get((t, g))
                        if ev: ev["d"] = d; ev["t"] = time.time()
                        else:
                            velhas = [o for q, o in FOTOS[g] if time.time() - q >= 600] or [o for _, o in FOTOS[g][:1]]
                            if velhas: eventos[(t, g)] = dict(a=a, d=d, g=g, t=time.time(), antes=velhas[-1], lido=0)
            ant = novo; EST[0] = novo
            ESTADO.write_text(json.dumps(dict(t=time.time(), st=st, T=T, avisados=[list(x) for x in list(avisados)])), encoding="utf-8")
            for tg, ev in list(eventos.items()):
                t = tg[0]; j, idade = JOGOS.get(ev["g"]), time.time() - ev["t"]
                if not j or j["ini"] <= datetime.now() or idade > ESPERA * 60: eventos.pop(tg); continue
                if time.time() - ev["lido"] < (BOTA_NOTICIA if ev["g"][0] not in "ix" and idade < 900 else 60 if idade < 300 else 90 if idade < 2400 else 300 if idade < 3600 else 900): continue   # a Pinnacle/FanDuel tiram as linhas depois da notícia: segue tentando até voltarem
                try:   # a casa: no máximo 1 página a cada 5 min (a justa é que se confere mais vezes)
                    if ev["lido"] and time.time() - FOTOS[ev["g"]][-1][0] < (20 if ev["g"][0] == "i" else BOTA_NOTICIA if idade < 900 else BOTA_QUENTE): agora, velha = FOTOS[ev["g"]][-1][1], None
                    else: agora, velha = fotografar(ev["g"]), None
                except Exception: velha, agora = FOTOS[ev["g"]][-1]   # sem leitura ao vivo: usa a última linha vista e avisa a hora dela
                ev["lido"] = time.time(); r, sai, volta = comparar(t, ev["a"], ev["d"], ev["antes"], agora)
                if sai and set(sai) - ev.setdefault("pre", set()):
                    ev["pre"] |= set(sai); pa = pre_aviso(t, r, sai, j, ev["g"], FOTOS[ev["g"]][-1][0])
                    if pa and AVISO_DIRETO: enviar(*pa)   # 23/12 (dono: "pode desligar o pré-aviso também")
                    log(t, "pre-aviso", sai)
                # 21/12 (dono): quem decide se tem valor é a Pinnacle/FanDuel na MESMA linha; o modelo só aponta quem mudou
                mercado.atualizar(ev["g"], j, agora, fresco=True); bons = []
                for x in r:
                    v = mercado.valor(ev["g"], (x["n"], x["stat"], x["linha"]), x["lado"], x["odd"])
                    if mercado.passa(v, x["stat"]) and x["ev"] > 0 and x["odd"] >= ODD_MIN and (x["n"], x["stat"], x["lado"], cs(ev["g"])) not in avisados: bons.append(dict(x, ev=round(v[0], 3), justa=v[1], fontes=v[2], vale=mercado.vale(x["odd"], v[1])))
                    # 23/12 (dono: "precisamos fazer algo no meio termo... nesses PRA aí"): logo depois da notícia a Pinnacle/FanDuel
                    # tiram as linhas; se o modelo vê valor claro (EV >= 8%, projeção 2+ acima da linha, só Mais, odd até 3) nos
                    # primeiros 30 min, avisa como "só modelo" (a ponte aposta 1u)
                    elif v is None and x["lado"] == "Mais" and x["ev"] >= SO_MODELO_EV and x.get("proj") is not None and x["proj"] - x["linha"] >= 2 \
                            and ODD_MIN <= x["odd"] < ODD_MAX and idade < 1800 and (x["n"], x["stat"], x["lado"], cs(ev["g"])) not in avisados:
                        bons.append(dict(x, so_modelo=True, fontes=None, vale=mercado.vale(x["odd"], x["justa"])))
                bons.sort(key=lambda x: -x["ev"])
                bons = corte(bons, ev["g"], j)
                if idade < 40: log(t, "sai", sai, "volta", volta, "props", len(r), "melhor", r[:1], "avisar", len(bons))
                if not bons: continue
                txt, links = mensagem(t, bons, sai, volta, [n for n in ev["d"][1] if n not in ev["a"][1]], j, ev["g"], velha); AVISO_DIRETO and enviar(txt, links)
                anotar(bons, ev["g"], j, sai, volta, velha)
        except Exception as ex: log("vigia:", type(ex).__name__, ex)
        if datetime.now().hour == 7 and time.time() - LIGOU > 7200: os._exit(0)   # o systemd religa: pega os jogos da noite
        if time.time() - tsite > 15:
            try: site.gravar(ant)
            except Exception as ex: log("site:", type(ex).__name__, ex)
            tsite = time.time()
        time.sleep(3)   # o canal de lesões é arquivo local: olhar toda hora não custa nada


LIGOU = time.time(); DIA = [(datetime.now(timezone.utc) - timedelta(hours=10)).date()]  # a rodada vira às 7h, depois do último jogo
if __name__ == "__main__":
    if "teste" not in sys.argv:
        import hist; hist.atualizar()
    carregar_modelo(); B_NOMES = {t: {nn(n) for _, b in H[-24:] for n in b} for t, H in hist.items()} if isinstance(hist, dict) else {}
    if "teste" in sys.argv:   # ensaio: finge que um titular saiu agora; só imprime
        JOGOS.update(lista()); pag = S.get(BM + "injuries.aspx", timeout=25).text; T = titulares(S.get(BM + "nbalineups.aspx", timeout=25).text)
        st = status(pag, Path(sys.argv[2]).read_text(encoding="utf-8")); print(len(JOGOS), "jogos", len(T), "times com titulares |", sum(v == "out" for v in st.values()), "fora |", {k: v for k, v in st.items() if v not in ("out", "disponivel")})
        for t, q in (("CLE", "donovan mitchell"), ("MIN", "lamelo ball"), ("SAS", "victor wembanyama"), ("NYK", "karl anthony towns")):
            g = next(g for g, j in JOGOS.items() if t in j["times"]); o = ler_jogo(g); d = (dict(st, **{q: "out"}), [x for x in T[t] if x != q]); r, sai, volta = comparar(t, (st, T[t]), d, o, o)
            print("\n-----", len(o), "linhas", len(r), "props"); print(mensagem(t, [x for x in r if x["ev"] >= EV_MIN], sai, volta, [], JOGOS[g], g)[0])
            mexeu = {k: ({"Mais": 1.45, "Menos": 2.4} if any(k[0] == x["n"] for x in r) else v) for k, v in o.items()}; print("se a casa ja mexeu:", len([x for x in comparar(t, (st, T[t]), d, o, mexeu)[0] if x["ev"] >= EV_MIN and x["lado"] == "Mais"]))
        sys.exit()
    if "avisar" in sys.argv: enviar("🏀 <b>Avisos de NBA ligados</b> (teste)\nQuando sair um desfalque e a Bota Ficha ainda não tiver mexido na linha, chega aqui com a odd, a justa e o EV.")
    log("ligado:", len(LIN), "linhas de historico"); import site_nba as site; ler_fotos(); site.ligar(globals()); import nba_live; nba_live.ligar(globals()); ler_bloqueio(); threading.Thread(target=coletor, daemon=True).start(); threading.Thread(target=varrer, daemon=True).start()
    if BOTA_JUNTO: threading.Thread(target=coletor_bota, daemon=True).start()   # 23/12
    threading.Thread(target=coletor_bk, daemon=True).start()   # 23/12: Betako
    threading.Thread(target=coletor_lv, daemon=True).start()   # 24/12: LuckVolt
    vigia()
