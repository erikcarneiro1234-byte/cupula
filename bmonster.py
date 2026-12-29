"""Basketball Monster (basketballmonster.com): fonte RESERVA da NBA (17/12, dono: "pode ligar como fonte reserva").

- box score por dia (data dos EUA): minutos, pontos, cestas de 3, rebotes, assistências, roubos, tocos, turnovers, faltas
- lesões que a página mostra na coluna "Inj" (OUT, INJ 7g, GTD...)

Usado pelo resultados.py como 2ª opinião nas props da NBA (a ESPN bloqueia o servidor e às vezes corrige a estatística
depois: 16/12 Derrick Jones Jr. 0 -> 1 toco, AJ Dybantsa).
"""
import html
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

import requests

log = logging.getLogger("cupula")
URL = "https://basketballmonster.com/Boxscores.aspx"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}
_cache, _trava = {}, threading.Lock()
VALIDADE = 120  # s


def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).replace("\xa0", " ").strip()


def _ocultos(h):
    out = {}
    for m in re.finditer(r"<input[^>]*type=['\"]hidden['\"][^>]*>", h, re.I):
        tag = m.group(0)
        n = re.search(r"name=['\"]([^'\"]+)['\"]", tag)
        v = re.search(r"value=['\"]([^'\"]*)['\"]", tag)
        if n:
            out[n.group(1)] = html.unescape(v.group(1)) if v else ""
    return out


def _dia_mostrado(h):
    """Dia selecionado no calendário (a página abre no dia de hoje dos EUA)."""
    m = re.search(r"<td[^>]*background-color:(?:#666666|Silver|#CCCCCC)[^>]*>\s*<a[^>]*Calendar1','(\d+)'", h, re.I)
    return date(2000, 1, 1) + timedelta(days=int(m.group(1))) if m else None


def _baixar(dia):
    s = requests.Session()
    r = s.get(URL, headers=UA, timeout=30)
    r.raise_for_status()
    h = r.text
    # 28/12: NÃO confiar na página que abre: ela marca "hoje" no calendário mas mostra os box scores de ONTEM (pedindo
    # 28/12 vinham OKC x HOU de 27/12) -> prop de jogo de hoje saía com o jogo da véspera. Sempre pede o dia certo.
    dados = _ocultos(h)
    dados.update({"__EVENTTARGET": "ctl00$ContentPlaceHolder1$Calendar1",
                  "__EVENTARGUMENT": str((dia - date(2000, 1, 1)).days)})
    r = s.post(URL, data=dados, headers=dict(UA, Referer=URL), timeout=30)
    r.raise_for_status()
    return r.text


def _ler(h):
    jogos = []
    partes = re.split(r"<a name='([A-Z]{4,8})'>", h)
    for k in range(1, len(partes) - 1, 2):
        bloco = partes[k + 1]
        cab = re.search(r"<h3>(.*?)</h3>", bloco, re.S)
        m = re.match(r"([A-Z]{2,4})\s*(\d+)?\s*@\s*([A-Z]{2,4})\s*(\d+)?", _txt(cab.group(1))) if cab else None
        if not m:
            continue
        st = re.search(r"class=\"progress-bar[^\"]*\"[^>]*>(.*?)</div>", bloco, re.S)
        status = _txt(st.group(1)) if st else ""
        j = {"fora": m.group(1), "casa": m.group(3), "pts_fora": m.group(2), "pts_casa": m.group(4),
             "status": status, "jogadores": {},
             # (dia que já passou: o placar sem barra de andamento = terminado; 17/12 conferido em 15 e 16/12)
             "final": bool(re.search(r"\bfinal\b", status, re.I)) or (not status and bool(m.group(2)) and bool(m.group(4)))}
        for tab in re.findall(r"<table class='modern-stats-table'>(.*?)</table>", bloco, re.S):
            cols = [_txt(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", tab.split("</thead>")[0], re.S)]
            if "Name" not in cols or "pts" not in cols:
                continue
            for lin in re.findall(r"<tr[^>]*>(.*?)</tr>", tab.split("</thead>", 1)[-1], re.S):
                cel = re.findall(r"<td[^>]*>(.*?)</td>", lin, re.S)
                if len(cel) != len(cols):
                    continue
                nome = re.search(r"<a[^>]*playerinfo[^>]*>(.*?)</a>", cel[cols.index("Name")], re.S)
                if not nome:
                    continue
                v = dict(zip(cols, (_txt(c) for c in cel)))
                tr = v.get("3") or "0"
                j["jogadores"][_txt(nome.group(1))] = {
                    "time": v.get("Team"), "lesao": v.get("Inj") or "", "titular": bool(v.get("Start")),
                    "MIN": v.get("min") or "0", "PTS": v.get("pts"), "REB": v.get("reb"), "AST": v.get("ast"),
                    "STL": v.get("stl"), "BLK": v.get("blk"), "3PT": f"{tr}-{v.get('3a') or tr}", "TO": v.get("to"),
                    "PF": v.get("pf"), "_fonte": "Basketball Monster"}
        jogos.append(j)
    return jogos


def jogos_do_dia(dia):
    """Lista de jogos (com box score) do dia dos EUA. [] se não conseguiu."""
    agora = time.time()
    with _trava:
        c = _cache.get(dia)
        if c and agora - c[0] < VALIDADE:
            return c[1]
    try:
        js = _ler(_baixar(dia))
    except Exception as ex:
        log.error(f"Basketball Monster {dia}: {type(ex).__name__}: {ex}")
        js = []
    with _trava:
        _cache[dia] = (agora, js)
        if len(_cache) > 20:
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:10]:
                _cache.pop(k, None)
    return js


def dia_eua(inicio):
    """Data do jogo nos EUA (horário do leste) a partir do início em ISO/UTC."""
    ini = datetime.fromisoformat(str(inicio).replace("Z", "+00:00"))
    if ini.tzinfo is None:
        ini = ini.replace(tzinfo=timezone(timedelta(hours=-3)))  # (horário do servidor)
    return (ini.astimezone(timezone.utc) - timedelta(hours=5)).date()


def stats_jogador(nome, dias, mesmo_nome, times=None):
    """(jogo, estatísticas no formato da ESPN) do jogador nos dias dados. (None, None) = não achou ou mais de um.
    times (os da tip): só jogos em que um dos dois times bate."""
    achados = []
    for dia in dias:
        for j in jogos_do_dia(dia):
            if times and not any(time_bate(t, s) for t in times for s in (j["fora"], j["casa"])):
                continue
            # 19/12 (Tristan Da Silva under 3.5 reb, Magic x Hawks): achou o jogo da VÉSPERA do Magic (outro adversário)
            # e deu red antes do jogo começar. Com os 2 times na tip, o jogo tem que ter os DOIS.
            if times and len(times) == 2 and not all(any(time_bate(t, s) for t in times) for s in (j["fora"], j["casa"])):
                continue
            for n, st in j["jogadores"].items():
                if mesmo_nome(nome, n):
                    achados.append((j, dict(st, _nome=n)))
    return achados[0] if len(achados) == 1 else (None, None)


# sigla do Basketball Monster -> palavras que identificam o time nas tips (apelido e cidade)
TIMES = {"ATL": "hawks atlanta", "BOS": "celtics boston", "BKN": "nets brooklyn", "CHA": "hornets charlotte",
         "CHI": "bulls chicago", "CLE": "cavaliers cavs cleveland", "DAL": "mavericks mavs dallas", "DEN": "nuggets denver",
         "DET": "pistons detroit", "GSW": "warriors golden", "HOU": "rockets houston", "IND": "pacers indiana",
         "LAC": "clippers", "LAL": "lakers", "MEM": "grizzlies memphis", "MIA": "heat miami", "MIL": "bucks milwaukee",
         "MIN": "timberwolves wolves minnesota", "NOP": "pelicans orleans", "NYK": "knicks york", "OKC": "thunder oklahoma",
         "ORL": "magic orlando", "PHI": "76ers sixers philadelphia", "PHO": "suns phoenix", "POR": "blazers trail portland",
         "SAC": "kings sacramento", "SAS": "spurs antonio", "TOR": "raptors toronto", "UTA": "jazz utah", "WAS": "wizards washington"}
TIMES.update({"PHX": TIMES["PHO"], "GS": TIMES["GSW"], "SA": TIMES["SAS"], "NO": TIMES["NOP"], "NY": TIMES["NYK"],
              "BRK": TIMES["BKN"], "UTAH": TIMES["UTA"], "WSH": TIMES["WAS"]})


def time_bate(nome, sigla):
    """'Los Angeles Clippers' x 'LAC'; 'Blazers' x 'POR'."""
    import unicodedata
    n = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode().lower()
    pal = set(re.findall(r"[a-z0-9]+", n))
    return bool(pal & set((TIMES.get(sigla) or "").split())) or n.strip().upper() == sigla
