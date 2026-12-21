# grava as odds de jogador da Bota Ficha + escalações/status (só leitura) para medir quanto ela demora a mudar
import re, html, json, time, requests, sys
from datetime import datetime
UA = {"User-Agent": "Mozilla/5.0"}; FIM = time.time() + float(sys.argv[1]) * 3600; ult = {}; ultl = None
S = requests.Session(); S.headers.update(UA)
def grava(x): open("/tmp/s/bf_odds.jsonl", "a").write(json.dumps(dict(t=datetime.now().isoformat(timespec="seconds"), **x), ensure_ascii=False) + "\n")
NBA = "Hawks|Celtics|Nets|Hornets|Bulls|Cavaliers|Mavericks|Nuggets|Pistons|Warriors|Rockets|Pacers|Clippers|Lakers|Grizzlies|Heat|Bucks|Timberwolves|Pelicans|Knicks|Thunder|Magic|76ers|Suns|Blazers|Kings|Spurs|Raptors|Jazz|Wizards"
def jogos():
    h = S.get("https://botaficha.bet/esportes/odds?esporte=basquete", timeout=25).text
    r = re.findall(r'/esportes/odds/jogo/(\d+)"[^>]*aria-label="Ver todos os mercados de ([^"]+)"', h)
    return list(dict.fromkeys(i for i, n in r if re.fullmatch(rf".*({NBA}) x .*({NBA})", html.unescape(n))))
def ler(i):
    h = S.get(f"https://botaficha.bet/esportes/odds/jogo/{i}", timeout=30).text; o = {}; nome = ""
    for m in re.finditer(r'<button[^>]*data-combo-chave="(jogador_[^"|]+)\|(\d+)"[^>]*>', h):
        a = {k: html.unescape(v) for k, v in re.findall(r'data-([a-z-]+)="([^"]*)"', m.group(0))}; nome = a.get("evento", ""); o[f'{m.group(1)}|{a["rotulo"]}'] = float(a["odd"])
    return nome, o, len(h)
def lineups():
    h = S.get("https://basketballmonster.com/nbalineups.aspx", timeout=25).text
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S); i = t.find("Verified Lineup"); return re.sub(r"(\|\s*)+", "|", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", t[i:])).replace("&#160;", ""))
lig = None
while time.time() < FIM:
    ini = time.time()
    try:
        l = re.sub(r" in [\d.]+[hm]", "", lineups())
        if l != ultl: grava({"lineups": l}); ultl = l
    except Exception as ex: print("lineups", ex, flush=True)
    try: ids = jogos()
    except Exception as ex: print("lista", ex, flush=True); ids = []
    n = 0
    for i in ids[:20]:
        try:
            nome, o, tam = ler(i); n += len(o); a = ult.get(i)
            if a is None: grava({"jogo": i, "nome": nome, "tudo": o})
            else:
                mud = {k: [a.get(k), o.get(k)] for k in a.keys() | o.keys() if a.get(k) != o.get(k)}
                if mud: grava({"jogo": i, "nome": nome, "mudou": mud})
            ult[i] = o
        except Exception as ex: print(i, ex, flush=True)
        time.sleep(1.5)
    print(datetime.now().isoformat(timespec="seconds"), len(ids), "jogos", n, "odds", round(time.time() - ini), "s", flush=True)
    time.sleep(max(20, 180 - (time.time() - ini)))
