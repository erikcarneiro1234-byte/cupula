"""
Descobre de qual grupo (tipster) veio cada aposta, cruzando com as tips guardadas em tips.json.

Critérios: mesma casa + times em comum (tratando português/inglês e apelidos) + data do jogo compatível.
Quando o mesmo jogo saiu em mais de um grupo (ambígua), usa o detalhe da tip aberta no mini-app
(link exato da aposta e mercado) para escolher; sem detalhe, vale a tip publicada mais perto da aposta.
Sem tip compatível: "Própria".
"""
import re
import unicodedata
from datetime import date, datetime, timedelta

import leitor_tips

PROPRIA = "Própria"

# seleções: português (sem acento) -> inglês, como as casas escrevem
PAISES = {
    "polonia": "poland", "romenia": "romania", "alemanha": "germany", "espanha": "spain", "franca": "france",
    "inglaterra": "england", "italia": "italy", "holanda": "netherlands", "paises baixos": "netherlands",
    "belgica": "belgium", "suica": "switzerland", "austria": "austria", "croacia": "croatia", "servia": "serbia",
    "grecia": "greece", "turquia": "turkey turkiye", "russia": "russia", "ucrania": "ukraine", "suecia": "sweden",
    "noruega": "norway", "dinamarca": "denmark", "finlandia": "finland", "escocia": "scotland",
    "pais de gales": "wales", "irlanda do norte": "northern ireland", "irlanda": "ireland", "islandia": "iceland",
    "hungria": "hungary", "republica tcheca": "czechia czech", "tchequia": "czechia czech", "eslovaquia": "slovakia",
    "eslovenia": "slovenia", "bulgaria": "bulgaria", "albania": "albania", "macedonia do norte": "north macedonia",
    "macedonia": "macedonia", "bosnia": "bosnia", "letonia": "latvia", "lituania": "lithuania", "estonia": "estonia",
    "bielorrussia": "belarus", "moldavia": "moldova", "georgia": "georgia", "armenia": "armenia",
    "azerbaijao": "azerbaijan", "cazaquistao": "kazakhstan", "chipre": "cyprus", "luxemburgo": "luxembourg",
    "ilhas faroe": "faroe", "brasil": "brazil", "uruguai": "uruguay", "paraguai": "paraguay", "colombia": "colombia",
    "equador": "ecuador", "bolivia": "bolivia", "mexico": "mexico", "estados unidos": "usa united states",
    "canada": "canada", "panama": "panama", "japao": "japan", "coreia do sul": "korea republic south korea",
    "coreia": "korea", "australia": "australia", "arabia saudita": "saudi arabia", "ira": "iran", "iraque": "iraq",
    "catar": "qatar", "egito": "egypt", "marrocos": "morocco", "argelia": "algeria", "tunisia": "tunisia",
    "nigeria": "nigeria", "gana": "ghana", "camaroes": "cameroon", "costa do marfim": "ivory coast cote d'ivoire",
    "africa do sul": "south africa", "mauritania": "mauritania", "somalia": "somalia", "ilhas virgens britanicas":
    "british virgin islands", "trinidad e tobago": "trinidad tobago", "nova zelandia": "new zealand",
    "jordania": "jordan", "emirados arabes": "uae emirates", "india": "india", "tailandia": "thailand",
}
# eventos fora do esporte (política etc.)
EVENTOS = {"eleicao": "election", "eleicoes": "election", "camara": "chamber", "senado": "senate",
           "presidente": "president", "governador": "governor", "brasil": "brazil brazilian"}
# termos de mercado em português -> como as casas escrevem
MERCADOS = {
    "mais de": "over", "menos de": "under", "acima de": "over", "abaixo de": "under", "empate": "tie draw",
    "ambas marcam": "both teams score", "ambas equipes marcam": "both teams score", "sim": "yes", "nao": "no",
    "1o tempo": "1st half first", "primeiro tempo": "1st half first", "2o tempo": "2nd half second",
    "handicap": "spread", "vencedor": "winner", "vitoria": "win", "pontos": "points", "escanteios": "corners",
    "cartoes": "cards", "gols": "goals", "rebotes": "rebounds", "assistencias": "assists", "recepcoes": "receptions",
    "jardas": "yards", "corridas": "runs", "entradas": "innings", "5 entradas": "first 5 innings",
    "touchdown": "touchdown", "cestas de 3": "threes", "arremessos de 3": "threes",
}
# palavras que aparecem em muitos times/mercados e não identificam nada
VAZIAS = set("""fc cf sc ac cd ca club clube de da do dos das la el los the of and vs x will win on spread total
points point goals goal over under yes no sim nao half 1st 2nd first second team result moneyline game match
city united real state sporting atletico athletic deportivo internacional national nacional women w u21 u20 u19
1h 2h by more than less exactly tie draw empate is scored be there any run runs innings inning""".split())


def _sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def palavras(texto):
    """Palavras que identificam o jogo, cortadas no começo (5 letras): "deputados" e "deputies" viram "deput",
    "Brasil"/"Brazilian" viram "brazi", e assim português e inglês se encontram."""
    t = _sem_acento((texto or "").lower())
    for pt, en in sorted({**PAISES, **EVENTOS}.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"\b{re.escape(pt)}\b", en, t)
    saida = set()
    for p in re.findall(r"[a-z0-9']+", t):
        if len(p) >= 3 and p not in VAZIAS and not p.isdigit():
            saida.add(p)
            if len(p) >= 7:  # só palavras longas ganham a versão cortada (curtas como France/Franco não)
                saida.add("~" + p[:5])
    return saida


def _termos_mercado(texto):
    """Palavras e números de um mercado, com o português traduzido (para comparar tip x aposta)."""
    t = _sem_acento((texto or "").lower()).replace("º", "o")
    for pt, en in sorted({**MERCADOS, **PAISES}.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"\b{re.escape(pt)}\b", en, t)
    numeros = set(re.findall(r"\d+(?:\.\d+)?", t.replace(",", ".")))
    termos = {p for p in re.findall(r"[a-z']+", t) if len(p) >= 2}
    return termos, numeros


def pontos_mercado(det, a):
    """Quanto o detalhe da tip (mini-app) combina com a aposta: link exato vale muito; depois números e termos."""
    if not det or det.get("erro"):
        return 0
    link = (det.get("link") or "").lower()
    pontos = 0
    for codigo in (a.get("id") if a.get("casa") == "Sx.bet" else None, a.get("ticker")):
        if codigo and str(codigo).lower().split("|")[0] in link:
            pontos += 100  # mesmo mercado da casa: certeza
    slug = (a.get("evento_slug") or "").lower().replace("-player-props", "")
    if slug and slug in link:
        pontos += 20  # mesmo jogo na Polymarket (o mercado decide entre as tips do jogo)
    tt, tn = _termos_mercado(det.get("mercado"))
    at, an = _termos_mercado(f'{a.get("jogo", "")} {a.get("escolha", "")} {a.get("evento", "")}')
    pontos += 5 * len(tn & an) + len(tt & at)
    if odd_igual(det, a):
        pontos += 8  # mesma odd: grupos diferentes costumam mandar a mesma aposta com odds diferentes
    if tn and an and not (tn & an):
        pontos -= 6  # linhas diferentes (ex.: 40.5 x 7.5): é outro mercado
    return pontos


def tipo_mercado(texto):
    """Tipo do mercado: ambas, handicap, total, empate, vencedor (ou None se não dá para saber)."""
    t = " " + _sem_acento((texto or "").lower()) + " "
    if any(k in t for k in ("both teams", "ambas")):
        return "ambas"
    if any(k in t for k in ("spread", "handicap", " ha ", "wins by", "vence o 1o tempo por", "vence por")):
        return "handicap"
    if any(k in t for k in ("over", "under", "o/u", "mais de", "menos de", "total")):
        return "total"
    if any(k in t for k in (" tie ", "empate", " draw ")):
        return "empate"
    if any(k in t for k in (" win", "resultado final", "moneyline", "winner", "vencedor", " vence")):
        return "vencedor"
    return None


def odd_igual(det, a, tolerancia=0.02):
    try:
        o_tip, o_ap = float(det.get("odd") or 0), float(a.get("odd_casa") or a.get("odd") or 0)  # sem a taxa da casa
    except (TypeError, ValueError):
        return False
    return bool(o_tip and o_ap) and abs(o_tip - o_ap) / o_tip <= tolerancia


def compativel(det, a):
    """A tip aberta (mini-app) é do mesmo mercado da aposta? False só quando dá para ver que não é."""
    if not det or det.get("erro") or not det.get("mercado"):
        return True  # sem detalhe: não dá para dizer que não é
    if pontos_mercado(det, a) >= 100:
        return True  # mesmo código de mercado no link
    # Polymarket: o endereço do jogo é "liga-time-time-data" (+ "-more-markets"/"-player-props" nos mercados extras)
    jogo_aposta = re.match(r"[a-z0-9]+-.+?-\d{4}-\d{2}-\d{2}", (a.get("evento_slug") or "").lower())
    jogo_tip = re.search(r"polymarket\.com/sports/[^/]+/([a-z0-9]+-.+?-\d{4}-\d{2}-\d{2})", (det.get("link") or "").lower())
    if jogo_aposta and jogo_tip and jogo_aposta.group(0) != jogo_tip.group(1):
        return False  # o link da tip é de outro jogo (ex.: tip de Raptors x Wolves, aposta em Wolves x Cavs)
    # Kalshi: o ticker traz data + times ("KXNBAPTS-26OCT28OKCDAL-..."); o link da tip traz o mesmo trecho
    jogo_aposta = re.match(r"kx[a-z0-9]+-(\d{2}[a-z]{3}\d{2}[a-z]+)", (a.get("ticker") or "").lower())
    jogo_tip = re.search(r"kx[a-z0-9]+-(\d{2}[a-z]{3}\d{2}[a-z]+)", (det.get("link") or "").lower())
    if jogo_aposta and jogo_tip and jogo_aposta.group(1) != jogo_tip.group(1):
        return False  # ex.: tip de Dallas x Miami (26/10), aposta em OKC x Dallas (28/10)
    texto_aposta = f'{a.get("jogo", "")} {a.get("escolha", "")}'
    _, nt = _termos_mercado(det["mercado"])
    _, na = _termos_mercado(texto_aposta)
    nt, na = {n for n in nt if "." in n}, {n for n in na if "." in n}  # só as linhas (2.5, 40.5…)
    if nt and na and not (nt & na):
        return False  # linhas diferentes (229.5 x 2.5): outro mercado, mesmo se a odd coincidir
    if odd_igual(det, a):
        return True  # mesma odd da tip: é ela (mesmo que a casa dê outro nome ao mercado)
    ta, tt = tipo_mercado(texto_aposta), tipo_mercado(det["mercado"])
    if ta and tt and ta != tt:
        return False  # ex.: aposta em handicap, tip de total de gols
    if nt and not na and tt in ("total", "handicap"):
        return False  # tip de linha (Mais de 230.5) e aposta sem linha nenhuma (ex.: Double Double): outro mercado
    return not (nt and na and not (nt & na))


def _data(s):
    try:
        return date.fromisoformat(s[:10])
    except Exception:
        return None


def _quando(s):
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.astimezone()
    except Exception:
        return None


def _preparar(tips):
    por_casa = {}
    for t in tips:
        t.setdefault("_palavras", palavras(t["jogo"]))
        por_casa.setdefault(t.get("casa"), []).append(t)
    return por_casa


def candidatas(a, por_casa):
    """Tips compatíveis com a aposta, da melhor para a pior: [(pontos, distância, tip, de_outra_casa)]."""
    alvo = palavras(f'{a.get("jogo", "")} {a.get("evento", "")} {a.get("escolha", "")}')
    dia_jogo = _data(a.get("data_jogo") or "")
    if dia_jogo:
        janela = (dia_jogo - timedelta(days=1), dia_jogo + timedelta(days=1))
    else:  # aposta já resolvida sem data do jogo: o jogo foi até 3 dias antes da resolução
        res = _data(a.get("data") or "")
        janela = (res - timedelta(days=3), res + timedelta(days=1)) if res else None
    feita = _quando(a.get("feita_em") or "") if a.get("feita_em") else None

    saida = []
    mesma_casa = por_casa.get(a.get("casa"), [])
    # plano B: tip de outra casa, mas com os dois times iguais (você seguiu a tip em outra casa)
    outras = [t for c, ts in por_casa.items() if c != a.get("casa") for t in ts]
    for t, de_outra in [(t, False) for t in mesma_casa] + [(t, True) for t in outras]:
        if de_outra and saida:
            break
        dt = _data(t["data_jogo"])
        if janela and not (janela[0] <= dt <= janela[1]):
            continue
        comuns = alvo & t["_palavras"]
        if not comuns or (de_outra and len({c.lstrip("~")[:5] for c in comuns}) < 2):
            continue
        if t.get("reacao") in ("caiu", "nao_quis"):
            continue  # você reagiu dizendo que não pegou (👎 = odd caiu; outro emoji = não quis)
        postada = _quando(t["postada_em"])
        if feita and postada and postada > feita + timedelta(minutes=1):  # horários do Telegram e das casas são exatos
            continue  # tip publicada depois da aposta: não foi ela
        pontos = len({c.lstrip("~")[:5] for c in comuns}) + (0.5 if max(map(len, comuns)) >= 6 else 0)
        if t.get("reacao") == "pegou":
            pontos += 3  # você deu 👍: pegou essa tip
        distancia = abs((feita - postada).total_seconds()) if feita and postada else abs((dt - (dia_jogo or dt)).days) * 86400
        saida.append((pontos, distancia, t, de_outra))
    saida.sort(key=lambda c: (-c[0], c[1]))
    return saida


def ambigua(cands):
    return len({c[2]["grupo"] for c in cands}) > 1


def faltando_detalhes(apostas, tips, limite=40):
    """Tips que precisam ser abertas no mini-app para desempatar apostas ambíguas (ainda sem detalhe)."""
    detalhes = leitor_tips.ler_detalhes()
    por_casa = _preparar(tips)
    faltam = {}
    for a in apostas:
        cands = candidatas(a, por_casa)
        # ambígua: abre todas as candidatas; senão, só a escolhida (para conferir se o mercado é o mesmo)
        for _, _, t, _ in (cands if ambigua(cands) else cands[:1]):
            if leitor_tips.chave(t) not in detalhes:
                faltam[leitor_tips.chave(t)] = t
    return list(faltam.values())[:limite]


def atribuir(apostas, tips=None):
    """apostas: dicts com casa, jogo, escolha e (data_jogo ou data) e, se tiver, feita_em, id, ticker, evento.
    Devolve lista paralela de {grupo, adm, unidades, liga, esporte, msg_id, mercado, como}."""
    if tips is None:
        tips = leitor_tips.ler_tips()["tips"]
    por_casa = _preparar(tips)
    detalhes = leitor_tips.ler_detalhes()
    saida = []
    for a in apostas:
        cands = candidatas(a, por_casa)
        if not cands:
            saida.append({"grupo": PROPRIA, "como": "sem tip"})
            continue
        escolhida, como = cands[0], "jogo"
        if ambigua(cands):
            # mesmo jogo em mais de um grupo: desempata pelo mercado da tip (mini-app)
            notas = [(pontos_mercado(detalhes.get(leitor_tips.chave(c[2])), a), i) for i, c in enumerate(cands)]
            melhor, i = max(notas, key=lambda n: (n[0], -n[1]))
            if melhor > 0:
                escolhida, como = cands[i], ("link" if melhor >= 100 else "mercado")
            else:
                como = "horário"
        if escolhida[3]:
            # tip de OUTRA casa (ex.: tip da Sx, aposta na Overtime): só vale se o mini-app confirmar que é a mesma
            # aposta (mesma odd ou mesmo mercado no link). Sem isso, é aposta própria no mesmo jogo.
            det = detalhes.get(leitor_tips.chave(escolhida[2]))
            if not (det and not det.get("erro") and (odd_igual(det, a) or pontos_mercado(det, a) >= 100)):
                saida.append({"grupo": PROPRIA, "como": "tip de outra casa sem confirmação"})
                continue
        if not compativel(detalhes.get(leitor_tips.chave(escolhida[2])), a):
            # a tip do jogo era de outro mercado: procura outra compatível; se não houver, é aposta própria
            outra = next((c for c in cands if c is not escolhida and compativel(detalhes.get(leitor_tips.chave(c[2])), a)
                          and detalhes.get(leitor_tips.chave(c[2]))), None)
            if not outra:
                saida.append({"grupo": PROPRIA, "como": "mercado diferente"})
                continue
            escolhida, como = outra, "mercado"
        _, _, t, de_outra = escolhida
        det = detalhes.get(leitor_tips.chave(t)) or {}
        saida.append({"grupo": t["grupo"], "adm": t.get("adm"), "unidades": t.get("unidades"),
                      "liga": t.get("liga"), "esporte": t.get("esporte"), "msg_id": t.get("msg_id"),
                      "data_jogo": t.get("data_jogo"), "hora_jogo": t.get("hora_jogo"),
                      "mercado": det.get("mercado"), "casa_da_tip": t.get("casa") if de_outra else None, "como": como})
    return saida
