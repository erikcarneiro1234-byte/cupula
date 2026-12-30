"""
Resultados das tips da Cúpula (TODAS as tips de todos os tópicos, na casa e na odd em que foram enviadas).

  registrar(tipster, msg_id, texto, ocr)  -> guarda a tip (chamado pelo cupula.py quando a tip chega)
  conferir()                              -> a cada 5 min: quando o jogo acaba, marca green/red/devolvida
  - green/red/devolvida: o @CupulaTips_Bot posta no tópico "📊 Resultados" do grupo (só isso, sem andamento)
  - não deu para conferir sozinho: vai para você no privado, em silêncio, com botões ✅ ❌ ↩️

Fonte do resultado: ESPN (placar, 1º tempo, escanteios, cartões e estatísticas de jogador). Não tem nada a ver
com a Cloudbet: a tip é conferida como foi enviada (casa, odd, unidades).
"""
import base64
import copy
import difflib
import html
import json
import logging
import math
import pickle
import re
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import cupula

ARQ = Path(__file__).with_name("cupula_tips.json")
# mensagem que é a MESMA tip já registrada (repostada no tópico) -> a tip registrada; o privado não pergunta dela (29/11:
# 7 triplas da CopaWin repostadas pelo Envios caíram nas não lidas em 7 dias, ex. 22577 = 22511)
COPIAS = {}
ESPN = "https://site.api.espn.com/apis/site/v2/sports"
ESPORTES = {"basketball": ["basketball/nba", "basketball/wnba", "basketball/mens-college-basketball"],
            "hockey": ["hockey/nhl"], "football": ["football/nfl", "football/college-football"], "soccer": ["soccer/all"]}
log = logging.getLogger("resultados")


# ---------------- arquivo ----------------

BANCO_TIPS = True  # 03/12: True = tips no banco SQLite (cupula_tips.db, banco.py); o JSON vira exportação. Ligar/desligar
#                     só com o serviço PARADO (desligar: rode antes exportar_tips(forcar=True) com ele ainda ligado).
_BANCO = None


def _banco():
    global _BANCO
    if _BANCO is None or _BANCO.json != ARQ:  # (testes trocam r.ARQ)
        _BANCO = __import__("banco").Colecao(ARQ, "tips", padrao={"topico": None, "tips": {}})
    return _BANCO


def assinatura_tips():
    """Muda sempre que as tips mudam (o painel usa para se regerar), nos dois modos."""
    return ("db", _banco().versao()) if BANCO_TIPS else ARQ.stat().st_mtime_ns


def exportar_tips(forcar=False):
    """Banco ligado: regrava o cupula_tips.json (backup/scripts) se mudou. Desligado: nada a fazer."""
    if BANCO_TIPS:
        return _banco().exportar_json(forcar=forcar)
    return False


def _ler():
    """Lê as tips. Arquivo existe mas não deu para ler (sendo trocado bem nessa hora): tenta de novo; se não der, ERRO —
    nunca devolve "nenhuma tip" (03/11: a leitura vazia foi gravada por cima e sobraram 8 tips de ~1050)."""
    # 15/11 (servidor lento): o arquivo (4 MB) era relido a cada chamada (~0,2 s cada). Agora fica uma cópia na memória
    # enquanto o arquivo não muda (data/tamanho/inode) e cada chamada recebe uma cópia independente (pickle, ~2x mais
    # rápido que reler o JSON) — quem mexe na cópia sem gravar não afeta os outros, como antes.
    if BANCO_TIPS:
        return _banco().ler()
    import time
    for tentativa in range(6):
        try:
            sig = _assinatura()
            with _CACHE_TRAVA:
                if _CACHE["sig"] == sig and _CACHE["bytes"] is not None:
                    return pickle.loads(_CACHE["bytes"])
            d = json.loads(ARQ.read_text(encoding="utf-8"))
            with _CACHE_TRAVA:
                _CACHE.update(sig=sig, bytes=pickle.dumps(d, protocol=5), n=len(d.get("tips") or {}))
            return d
        except FileNotFoundError:
            if tentativa == 5:
                return {"topico": None, "tips": {}}  # (primeira vez: ainda não existe)
        except Exception:
            if tentativa == 5:
                raise
        time.sleep(0.3)


_CACHE = {"sig": None, "bytes": None, "n": None}
_CACHE_TRAVA = __import__("threading").Lock()


def _assinatura():
    st = ARQ.stat()
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def _gravar(d):
    if BANCO_TIPS:  # grava só as tips que mudaram (a trava de "apagar muitas" fica no banco.py)
        _banco().gravar(d)
        return
    # trava: gravar MUITO menos tips do que tem no arquivo é sinal de leitura errada -> não grava (e avisa no log)
    try:
        sig = _assinatura()
        with _CACHE_TRAVA:
            no_arquivo = _CACHE["n"] if _CACHE["sig"] == sig and _CACHE["n"] is not None else None
        if no_arquivo is None:
            no_arquivo = len(json.loads(ARQ.read_text(encoding="utf-8")).get("tips") or {})
    except Exception:
        no_arquivo = 0
    if no_arquivo > 50 and len(d.get("tips") or {}) < no_arquivo * 0.9 - 20:
        log.error(f"Resultados: NÃO gravei: ia ficar {len(d.get('tips') or {})} tips de {no_arquivo} (leitura incompleta?)")
        raise RuntimeError("gravação das tips recusada: ia apagar muitas tips")
    # sem recuo: o gravador rápido do Python (0,2 s em vez de 0,8 s para 4 MB)
    __import__("seguro").gravar_json(ARQ, d, ensure_ascii=False)
    with _CACHE_TRAVA:  # a próxima leitura relê o arquivo (seguro mesmo com outro processo gravando junto)
        _CACHE.update(sig=None, bytes=None, n=None)


def _norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def _num(t):
    return float(str(t).replace(",", "."))


# ---------------- entender a tip (qualquer mercado) ----------------

CASAS = {"girocerto": "GiroCerto", "99play": "99play", "stake": "Stake", "cloudbet": "Cloudbet", "cldbt": "Cloudbet", "cloud": "Cloudbet",  # SolciaNBA: "Cloud / 1.5u / Min. @1.87 Stake @1.89"
         "1win": "1win", "1wiksm": "1win", "bet25": "Bet25",
         "polymarket": "Polymarket", "kalshi": "Kalshi", "melbet": "Melbet", "fairpari": "Fairpari", "db-bet": "Dbbet",
         "shuffle": "Shuffle", "gurubets": "Gurubets", "copawn": "CopaWin", "copawin": "CopaWin", "wncopa": "CopaWin", "velvetspin": "Velvetspin", "betaro": "Betaro", "mystake": "MyStake", "betazo": "Betazo", "granawin": "Granawin",
         "betano": "Betano", "bet365": "Bet365", "auge.bet": "Augebet", "augebet": "Augebet", "pinnacle": "Pinnacle",
         "betfair": "Betfair", "superbet": "Superbet", "novibet": "Novibet", "sportingbet": "Sportingbet", "estrelabet": "Estrelabet",
         "betnacional": "Betnacional", "kto.": "KTO", "7games": "7Games", "br4bet": "Br4bet", "dbbet": "Dbbet",
         "luckvolt": "LuckVolt", "bingoemcasa": "BingoEmCasa", "copawin": "CopaWin", "overtimemarkets": "Overtime",
         "bc.game": "BC.Game", "bcgame": "BC.Game", "thunderpick": "Thunderpick", "gamdom": "Gamdom",
         "finta.win": "Fintabet", "fintabet": "Fintabet", "golazo": "Golazo", "oddsturbo": "Oddsturbo", "betonline": "Betonline", "betgreen": "Betgreen", "ingoem": "BingoEmCasa",
         # 02/12: link do Lemos "br365.io/sports?shareCode=..." ficava sem casa
         "br365": "BR365", "futamina": "Futamina", "campeonbet": "Campeonbet", "betfury": "Betfury", "chutedasorte": "ChuteDaSorte", "ivi-betwins": "Ivibet", "ivibet": "Ivibet", "froggybet": "Froggybet", "froggy bet": "Froggybet",
         # 16/12 (dono: "padronizar o nome das casas"): trunfo / trunfobet / trunfo bet / trunfo.pt = Trunfobet; odds turbo; copa win
         "trunfo": "Trunfobet", "odds turbo": "Oddsturbo", "copa win": "CopaWin",
         # 26/12: link botaficha.bet num print com "Retorno potencial" virava CopaWin (pelo layout); + Bullsw
         "botaficha": "BotaFicha", "bota ficha": "BotaFicha", "bullsw": "Bullsw"}
NBA_TIMES = ["Atlanta Hawks", "Boston Celtics", "Brooklyn Nets", "Charlotte Hornets", "Chicago Bulls", "Cleveland Cavaliers",
             "Dallas Mavericks", "Denver Nuggets", "Detroit Pistons", "Golden State Warriors", "Houston Rockets", "Indiana Pacers",
             "LA Clippers", "Los Angeles Clippers", "Los Angeles Lakers", "Memphis Grizzlies", "Miami Heat", "Milwaukee Bucks",
             "Minnesota Timberwolves", "New Orleans Pelicans", "New York Knicks", "Oklahoma City Thunder", "Orlando Magic",
             "Philadelphia 76ers", "Phoenix Suns", "Portland Trail Blazers", "Sacramento Kings", "San Antonio Spurs",
             "Toronto Raptors", "Utah Jazz", "Washington Wizards"]
STATS_JOGADOR = [  # (padrão, chave) — combinações antes das simples
    # futebol americano (07/11 Envios 9011 "Herbert - Total de jardas em passes", 9440 "Geno Smith - Total de tentativas de passe")
    (r"jardas (?:de |em )?passes?|passing yards|pass(?:ing)? yds", "PASS_YDS"),
    # 08/11 2% 10643 "Nix, BO - Total de passes para touchdown"
    (r"passes? (?:para|de) touchdowns?|passing touchdowns?|pass(?:ing)? tds?\b", "PASS_TD"),
    (r"tentativas? de passes?|pass(?:ing)? attempts?", "PASS_ATT"),
    (r"passes? complet\w*|pass(?:ing)? completions?", "PASS_CMP"),
    # Águas (16/11): "Cam Ward mais de 0.5 - Total de interceptações", "DJ Moore 1+ - Touchdowns" (fazer 1 TD na partida,
    # correndo ou recebendo), "Chris Boswell mais de 1.5 - Total de field goals"
    (r"intercepta\w*|interceptions?", "INT"),
    (r"field goals?", "FGM"),
    (r"turnovers?|perdas? de (?:bola|posse)|\btov\b", "TOV"),
    (r"\btouchdowns?\b|anytime td", "ANY_TD"),
    # Stake traduz "rushing" como "invasão" (08/11 Oca 10891 "Jonathan Taylor Abaixo 16.5 Tentativas de Invasão" virou total)
    (r"tentativas? de (?:invas\w*|corridas?)|rushing attempts?|rush(?:ing)? att\w*|\bcarries\b", "RUSH_ATT"),
    (r"jardas (?:de |em |por )?(?:corridas?|invas\w*)|rushing yards|rush(?:ing)? yds", "RUSH_YDS"),
    # NFL "Maior recepção - Pat Bryant: Menos de 16.5 jardas" / "maior corrida" (27/11): a MAIS LONGA (coluna LONG da ESPN)
    (r"maior recep\w*|recep\w* mais longa|longest reception", "REC_LONG"),
    (r"maior corrida|corrida mais longa|longest rush", "RUSH_LONG"),
    (r"jardas (?:de |em )?recep\w*|jardas recebidas|receiving yards|rec(?:eiving)? yds", "REC_YDS"),
    # alvos de passe (08/11 Oca 10870 "CeeDee Lamb DAL Targets" virou total de pontos)
    (r"\btargets?\b|\balvos?\b", "TGT"),
    # futebol (365scores: estatísticas do jogador + mapa de chutes)
    # gol de um jeito ("marcará de cabeça/de fora da área/de pênalti", 27/11): é GOL, não chute — narração da ESPN
    (r"marca\w*\W{0,3}(de )?cabe[cç]a|gols? de cabe[cç]a|cabe[cç]ada|\bheader\b", "G_CAB"),
    (r"marca\w*\W{0,3}(de )?fora da [aá]rea|gols? de fora da [aá]rea", "G_FORA"),
    (r"marca\w*\W{0,3}(de )?p[eê]nalti|gols? de p[eê]nalti", "G_PEN"),
    (r"(chutes?|finaliza\w*|remates?)\W{0,3}(de )?fora da area", "SH_FORA"),
    (r"(chutes?|finaliza\w*|remates?)\W{0,3}(de )?dentro da area", "SH_DENTRO"),
    (r"(chutes?|finaliza\w*|remates?) para fora", "SH_OFF"),
    (r"faltas? cometidas?|fouls? committed", "FC"), (r"faltas? sofridas?|fouls? (drawn|suffered)", "FS"),
    # basquete: faltas do jogador (ESPN "PF"); só vale com esporte basquete (no futebol "faltas" segue sem registrar)
    (r"\bfaltas?\b|\bfouls?\b", "PF"),
    # 25/12 Track 14942 (Cloudbet NFL "Total de tackles + assistências de Dillon Thieneman"): tackles sozinhos + assistidos
    (r"tackles?(?:\s*[+&]\s*|\s+e\s+|\s+and\s+|\s+)(?:assist\w*|ast\b)", "TCK"),
    (r"desarmes?|tackles?|placage(?:m|ns)", "TKL"), (r"impedimentos?|offsides?", "OFF"),
    (r"triplo[- ]?duplo|triple[- ]?double", "TD"), (r"duplo[- ]?duplo|double[- ]?double", "DD"),
    # (99play: "Pts-Reb-Ast", "Pts-Reb", "Pts-Ast", "Reb-Ast")
    # em inglês (Cloudbet/Oca, 05/11 8167: "Total Assists + Rebounds" virava só rebotes)
    (r"points?(?:\W{1,5}|\s+and\s+)(rebounds?|assists?)(?:\W{1,5}|\s+and\s+)(rebounds?|assists?)", "PRA"),
    (r"points?(?:\W{1,5}|\s+and\s+)rebounds?", "PR"), (r"points?(?:\W{1,5}|\s+and\s+)assists?", "PA"),
    (r"rebounds?(?:\W{1,5}|\s+and\s+)assists?|assists?(?:\W{1,5}|\s+and\s+)rebounds?", "RA"),
    # 21/12 Lemos 45503 (Futamina/Giro Certo): "Pontos do jogador + rebotes" virava só REB, "Pontos do jogador +
    # assistências" / "Pontos e Assistências" só AST e "Pontos, assistências do jogador + rebotes" (= PRA) só PA
    (r"pontos(?: do jogador)?[\s+,]+(?:rebotes|assist\w*)(?: do jogador)?[\s+,]+(?:e )?(?:rebotes|assist\w*)", "PRA"),
    (r"pontos do jogador[\s+]+rebotes|pontos e rebotes", "PR"), (r"pontos do jogador[\s+]+assist|pontos e assist", "PA"),
    (r"rebotes do jogador[\s+]+assist|assist\w* do jogador[\s+]+rebotes", "RA"),
    (r"p\s*\+\s*r\s*\+\s*a|pontos\s*\+?\s*(rebotes|assist\w*)\s*\+?\s*(rebotes|assist\w*)|pra\b|pts\W{0,3}reb\W{0,3}ast", "PRA"),
    (r"p\s*\+\s*r\b|pontos\s*\+?\s*rebotes|pts\W{0,3}reb\b", "PR"), (r"p\s*\+\s*a\b|pontos\s*\+?\s*assist|pts\W{0,3}ast", "PA"),
    (r"r\s*\+\s*a\b|rebotes\s*\+?\s*assist|assist\w*\s*\+?\s*rebotes|reb\W{0,3}ast", "RA"),
    (r"tentativas? de lances? livres?|lances? livres? tentad|free throws? attempt|\bfta\b", "FTA"),
    (r"lances? livres?|free throws?|\bftm\b", "FTM"),
    # 18/12 Track 11799 "Tentativas de arremessos de 2 pontos" (Tre Jones Mais de 6.5): tentativas ANTES das cestas de 3
    (r"tentativas? de (?:arremessos?|cestas?|bolas?) de 3|(?:arremessos?|cestas?|bolas?) de 3 (?:pontos )?tentad|three[- ]point\w* attempt|\b3pa\b", "3PA"),
    (r"tentativas? de (?:arremessos?|cestas?) de 2|(?:arremessos?|cestas?) de 2 (?:pontos )?tentad|two[- ]point\w* attempt|\b2pa\b", "2PA"),
    (r"(?:arremessos?|cestas?) de 2 (?:pontos )?(?:convertid|feit)|two[- ]point\w* made|\b2pm\b", "2PM"),
    (r"tentativas? de arremessos?(?! de)|arremessos? (?:de quadra )?tentados|field goals? attempted|\bfga\b", "FGA"),
    (r"bolas? de 3|cestas? de 3|arremessos? de 3|3\s*pt|3[- ]point|three|tres convertid", "3PM"),  # Stake: "Três Convertidos"
    (r"remates? (a|à) baliza|finaliza\w* (no|ao|a) gol|chutes? no gol", "SOT"),  # futebol: no gol
    (r"chutes? ao gol|chutes? a gol|shots? on (goal|target)|\bsog\b", "SOG"),
    # futebol: finalizações/remates (todas); "chutes" sozinho também (03/11: Oca Alisson/Lisbie/Maximiliano não eram lidas)
    (r"remate|finaliza|total de chutes|\bshots?\b|\bchutes?\b", "SH"),
    # 23/12 Track 14071 (Cloudbet "Total de Roubos + Tocos"): os dois somados; antes virava só roubos
    # (_norm tira o "+": "roubos + tocos" chega como "roubos tocos")
    (r"(?:roubos?|roubadas?)(?: de bola)?(?:\s*[+&]\s*|\s+e\s+|\s+)(?:tocos?|bloqueios?)\b|\b(?:tocos?|bloqueios?)(?:\s*[+&]\s*|\s+e\s+|\s+)(?:roubos?|roubadas?)|"
     r"steals?(?:\s*[+&]\s*|\s+and\s+|\s+)blocks?|blocks?(?:\s*[+&]\s*|\s+and\s+|\s+)steals?", "SB"),
    (r"rebot|rebound", "REB"), (r"assist", "AST"), (r"roubo|roubada|steal", "STL"), (r"toco|bloqueio|block", "BLK"),
    (r"\bgols?\b|goals?", "G"), (r"ponto|point|\bpts\b", "PTS"), (r"recep", "REC"), (r"defesa|save", "SV"),
    # abreviações por último (06/11 Lucxs 9034 "Scoot Henderson — Mais de 2.5 ast" não era lida)
    (r"\bast\b", "AST"), (r"\breb\b", "REB"),
]


APELIDOS = {"galo": "Atletico Mineiro", "galao": "Atletico Mineiro", "raposa": "Cruzeiro", "timao": "Corinthians",
            "mengao": "Flamengo", "verdao": "Palmeiras", "porco": "Palmeiras", "peixe": "Santos", "vascao": "Vasco",
            "fogao": "Botafogo", "colorado": "Internacional", "imortal": "Gremio", "furacao": "Athletico Paranaense",
            "coxa": "Coritiba", "flu": "Fluminense", "leao": "Fortaleza", "vozao": "Ceara", "massa bruta": "Bragantino",
            "tigre": "Criciuma", "dourado": "Cuiaba", "papao": "Paysandu"}


MESES = {m: i + 1 for i, m in enumerate(("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
                                          "setembro", "outubro", "novembro", "dezembro"))}


def _data_do_print(texto):
    """'31 de outubro, 21:00' / '30 Ago 08:30' / 'dom 1 nov | 15:00' / '30/10 - 20h' / 'Hoje · 19:00' ->
    '2026-10-31T21:00:00' (horário de Brasília). Mês abreviado e sem ano: regra do SharkTrack (ano atual)."""
    n = _norm(texto)
    hoje = datetime.now(timezone(timedelta(hours=-3)))
    abrev = {m[:3]: i for m, i in MESES.items()}
    # o print costuma vir lido 2x: vale a data com hora de verdade ("07:00"), não a mal lida ("0/:00" viraria 00:00)
    certas = [x for x in re.finditer(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")\b\W{0,4}(\d{1,2}):(\d{2})\b",
                                     unicodedata.normalize("NFKD", (texto or "").lower()).encode("ascii", "ignore").decode())]
    if m := (certas[0] if certas else re.search(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")\b\D{0,4}(\d{1,2}) (\d{2})\b", n)):
        dia, mes, hh, mm = int(m.group(1)), MESES[m.group(2)], int(m.group(3)), int(m.group(4))
    elif m := re.search(r"\b(\d{1,2})\s+(?:de\s+)?(" + "|".join(abrev) + r")[a-zç]*\.?(?:\s+\d{4})?[^\d:]{0,6}(\d{1,2}):(\d{2})\b",
                        texto or "", re.I):  # com ":" na hora — "1 set 6 4" do tênis não é setembro
        dia, mes, hh, mm = int(m.group(1)), abrev[m.group(2).lower()], int(m.group(3)), int(m.group(4))
    elif m := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\s*(?:-|às|as|,)?\s*(\d{1,2})(?:[:h](\d{2})|h)", texto or ""):
        dia, mes, hh, mm = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0)
    elif m := re.search(r"\b(hoje|amanha)\b\D{0,4}(\d{1,2}) (\d{2})\b", n):
        d = hoje + timedelta(days=1 if m.group(1) == "amanha" else 0)
        dia, mes, hh, mm = d.day, d.month, int(m.group(2)), int(m.group(3))
    else:
        return None
    if not (1 <= mes <= 12 and 0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    ano = hoje.year + (1 if mes < hoje.month - 6 else 0)
    try:
        return datetime(ano, mes, dia, hh, mm).isoformat()
    except ValueError:
        return None


def _parece_time(nome):
    """Nome de time/jogador de verdade (não "1,91", "Cotações totais", "Simples", "ABERTO")."""
    n = _norm(nome)
    return len(re.findall(r"[a-z]", n)) >= 3 and not re.search(
        r"cotac|simples|aberto|total|aposta|pagamento|ganho|valor|resultado|vencedor|handicap|mais de|menos de|"
        r"acima de|abaixo de|\bover\b|\bunder\b|cloudbet|\bstake\b|pending|to return|\btoday\b|\bhoje\b|\bamanha\b", n)


def _limpa_time(nome):
    """'CR Vasco da Gama RJ' -> 'Vasco da Gama'; 'CR Flamen... x' -> 'Flamen' (print cortado)."""
    n = re.sub(r"(\.{2,}|…).*$", "", nome or "").strip()
    # o "X" de fechar do print da Stake/1win (o OCR às vezes lê "xX": 05/11 "KAA Gent xX" — o time não batia com o
    # "KAA Gent total" e os cartões DO TIME viraram cartões do jogo; "Sabah Baku FK xX" não achava o jogo)
    n = re.sub(r"\s+x{1,2}$", "", n, flags=re.I).strip()
    n = re.sub(r"^\W*ao\s?vivo\s+", "", n, flags=re.I).strip()  # "Aovivo AEK Atenas" (selo da Stake; 04/11 2% 7427)
    # escudo do time lido como letra solta pelo OCR (99play, 08/11 Envios 10619: "CrystalPalace “ x Y Liverpool")
    n = re.sub(r"^[B-DF-Z]\s+(?=[A-ZÀ-Ú][a-zà-ú]{2})", "", n).strip()
    # "IND Pacers Basquete": o esporte da linha de baixo grudou no nome do time
    n = re.sub(r"\s+(basquete|futebol|h[oó]quei|t[eê]nis|v[oô]lei|handebol|basketball|soccer|football)$", "", n, flags=re.I).strip()
    if m := re.match(r"^([^,]{2,30}),\s*([^,]{2,30})$", n):  # tênis: "Sierra, Solana" -> "Solana Sierra"
        n = f"{m.group(2)} {m.group(1)}"
    n = re.sub(r"^(CR|EC|SE|CA|FC|SC|AC|CD|CF|SL|AD|AA|RB|SS)\s+", "", n)
    sem_uf = re.sub(r"\s+(RJ|SP|MG|RS|PR|BA|PE|CE|GO|SC|MT|MS|PA|AM|DF|ES|AL|RN|PB|PI|MA|SE|TO|RO|AC|AP|RR|FC|SC|CF)$", "", n)
    # "Atletico GO" fica com o estado: só "Atletico" pode ser o Mineiro/Paranaense (02/11 Fortaleza x Atletico GO)
    if _norm(sem_uf) not in ("atletico", "america", "botafogo", "operario", "nacional", "ferroviario", "guarani"):
        n = sem_uf
    return n.strip() or (nome or "").strip()


def _casa_da_tip(texto):
    """Casa do 1º link/nome que aparece na mensagem (o principal); os seguintes são alternativas."""
    # o link da calculadora do Lucxs ("lucxstips.com.br/stake#f=...") não é a casa da aposta
    # (05/12: o Chimpa Chasing escreve "luckstips.com/stake#..." e "Liquidez Pinnacle"; virava casa Stake/Pinnacle)
    t = re.sub(r"https?://(?:www\.)?lu(?:cx|ck|kc|x)s?tips\S*", " ", (texto or "").lower())
    t = re.sub(r"liquidez\s+pinnacle|fair[^|\n]{0,40}pinnacle|calculadora de stake", " ", t)
    # 1win troca de domínio toda hora (1wiksm.life, 1wmsy.life...) e o link de bilhete é "/betting?sharebet=" (05/12, Erik:
    # "esse link é sempre da 1win")
    t = _LINK_1WIN.sub(" 1win ", t)
    achadas = [(t.find(chave), nome) for chave, nome in CASAS.items() if chave in t]
    if achadas:
        return min(achadas)[1]
    # só o logo no print: o "o" do LuckVolt é um raio e o OCR lê Veslt/Vistt/Vest/Veolt (25/11: sem o link ficava sem casa)
    if re.search(r"\bluck\s?v[a-z]{1,5}t\b", t):
        return "LuckVolt"
    if re.match(r"\s*poly\s*/", t):  # SolciaNBA: "Poly / 2u"
        return "Polymarket"
    return _casa_do_layout(t) or _casa_do_link(t)


_LINK_1WIN = re.compile(r"(?:https?://)?(?:www\.)?1w[a-z0-9-]{0,15}\.[a-z]{2,10}(?:/\S*)?|https?://\S*?[?&]sharebet=\S*", re.I)

# sites que aparecem nas tips e NÃO são casa de aposta (estatística, redes, encurtadores, calculadoras)
_NAO_CASA = re.compile(r"(?:^|\.)(?:t\.me|telegram|lu(?:cx|ck)s?tips|autotracker|sharktrack|flashscore|sofascore|365scores|espn|"
                       r"fotmob|fbref|transfermarkt|whoscored|footystats|oddsportal|youtube|youtu\.be|instagram|x\.com|"
                       r"twitter|facebook|tiktok|bit\.ly|tinyurl|linktr|google|wa\.me|whatsapp|discord|imgur|sslip|"
                       r"github|basketball-reference|nba\.com|statmuse|covers|actionnetwork|rotowire|pinnacle)", re.I)


def _casa_do_link(t):
    """Casa nova que o leitor ainda não conhece (05/12, Victor: "vai ter muita casa nova"): o nome do site do 1º link
    ("https://www.novacasa.bet/sports/..." -> "Novacasa") em vez de "falta a casa". Depois é só pôr o apelido em CASAS."""
    for m in re.finditer(r"https?://(?:www\.|m\.|br\.|sports?\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", t or "", re.I):
        dominio = m.group(1).lower()
        if _NAO_CASA.search(dominio) or re.fullmatch(r"[\d.]+", dominio):
            continue
        partes = dominio.split(".")
        if len(partes) >= 3 and partes[-2] in ("com", "bet", "net", "org") and len(partes[-1]) == 2:
            nome = partes[-3]  # "casa.bet.br", "casa.com.br"
        else:
            nome = partes[-2]
        if len(nome) >= 3:
            return nome[:1].upper() + nome[1:]
    return None


def _casa_do_layout(t):
    """Sem link nem nome: a casa pelo jeito do bilhete no print (26/11). Só frases que, no histórico de tips, aparecem
    numa casa e em nenhuma outra: CopaWin "Aposta: R$ 100,00 Retorno: R$ 195,00" (149 de 149), "Retorno Potencial" /
    "Seleções combinadas" (só CopaWin); 99play "Ganhos possíveis" (80 de 80). "Pagamento" (Stake e Shuffle) e "Ganho
    potencial" (Futamina, Bingo, BC.Game) NÃO decidem."""
    if re.search(r"aposta:\s*r\$\s*[\d.,]+\s*\|?\s*retorno:\s*r\$|retorno potencial|sele[cç][oõ]es combinadas", t):
        return "CopaWin"
    if re.search(r"ganhos? poss[ií]ve", t):
        return "99play"
    # 1win, bilhete branco "Aberto • Simples | Quantia da aposta / Possível vitória | BRL 300,00 -> BRL 480,00" (05/12,
    # Erik: "esse padrão de print" é sempre 1win; Torpedo Moscou x Chelyabinsk ficou "falta a casa" no Track)
    if re.search(r"quantia da aposta|poss[ií]vel vit[oó]ria", t):
        return "1win"
    return None


def _casa_do_print(ocr):
    """Casa pelo jeito do bilhete quando a legenda não diz: o da Cloudbet tem "Aposta máxima ... Retornos" (Max bet / Returns)."""
    if re.search(r"aposta m[aá]xima.{0,120}?retorn|max bet.{0,120}?returns", ocr or "", re.I | re.S):
        return "Cloudbet"
    return None


LINK_ESPORTE = {"basketball": "basketball", "ice-hockey": "hockey", "soccer": "soccer", "tennis": "tennis",
                "volleyball": "volleyball", "handball": "handball", "american-football": "football", "mma": "mma"}


def _esporte(texto):
    # o link do bilhete diz o esporte (Stake/Cloudbet: ".../sports/basketball/...")
    if m := re.search(r"/sports/(basketball|ice-hockey|soccer|tennis|volleyball|handball|american-football|mma)/", texto or ""):
        return LINK_ESPORTE[m.group(1)]
    # 23/12 Cobaias/Lucxs, link da Superbeteiros: o rodapé "Como achar: ... › Basquete › NBA (ou Hóquei › NHL) › ..." vem em
    # toda tip e fazia a de NBA virar hóquei (não liquidava). É instrução, não diz o esporte da aposta
    texto = re.sub(r"Basquete\s*›\s*NBA\s*\(\s*ou\s+H[oó]quei\s*›\s*NHL\s*\)", " ", texto or "", flags=re.I)
    t = _norm(texto)
    # ("finalização" sozinha não: "Finalizações do jogador" é chute no futebol)
    if "🥊" in texto or re.search(r"\bufc\b|\bmma\b|fight night|\bpfl\b|bellator|\bluta\b|lutador|nocaute|vence por finaliza", t):
        return "mma"
    if "🏐" in texto or re.search(r"volei|volleyball", t):  # antes do tênis: vôlei também tem "sets"
        return "volleyball"
    if "🎾" in texto or re.search(r"tenis|tennis|challenger|\batp\b|\bwta\b|\bitf\b|total sets|\bsets?\b|handicap de jogos", t):
        return "tennis"
    if re.search(r"handebol|handball|superliga", t):
        return "handball"
    # times da NHL sem nome repetido em outro esporte (15/11: print da Stake do 2% "Abaixo 2.5 Chutes | Nick Suzuki |
    # Montreal Canadiens | Colorado Avalanche", link só com betId, saía futebol e não liquidava)
    # SÓ nome completo quando o apelido existe em outro esporte (16/11: "Sydney Uni Flames x Southside Flyers" e
    # "Seton Hall x LIU Sharks" são basquete; Bruins/Hurricanes/Islanders também são universidades)
    if "🏒" in texto or re.search(r"\bnhl\b|\bkhl\b|\bmhl\b|hoquei|hockey|canadiens|avalanche|maple leafs|edmonton oilers|"
                                 r"buffalo sabres|blackhawks|jos[eé] sharks|utah mammoth|new york islanders|philadelphia flyers|"
                                 r"pittsburgh penguins|boston bruins|red wings|ottawa senators|carolina hurricanes|"
                                 r"washington capitals|nashville predators|seattle kraken|golden knights|canucks|calgary flames|"
                                 r"blue jackets|"
                                 r"dallas stars|florida panthers|winnipeg jets|new york rangers|los angeles kings|"
                                 r"st\W{0,2}louis blues|minnesota wild|tampa bay lightning|new jersey devils|anaheim ducks", t):
        return "hockey"
    if "🏈" in texto or re.search(r"\bnfl\b|futebol americano|american football|touchdowns?|field goals?|jardas|receptions|recep", t):
        return "football"
    if any(e in texto for e in ("🏀", "⛹")) or re.search(r"\bnba\b|\bwnba\b|basquete|rebot|assist|cestas", t):
        return "basketball"
    # ("gol" só como palavra: "GOLDEN State Warriors" virava futebol — 16/11 Solcia 15939 Lendeborg duplo-duplo)
    if "⚽" in texto or re.search(r"futebol|\bgols?\b|cantos|escanteios|cart(oes|ao)|cards|ambas|empate", t):
        return "soccer"
    return None


LINHA = r"(\d+(?:[.,](?:25|75|5|0))?)(?![\d])(?!\s*(?:u\b|%))"  # linha: 2 / 2.5 / 5.75 (odd tem 2 casas; "1u" é unidade)


def _linha_lado(t):
    """'mais de 2.5' / 'Over 2,5' / 'Abaixo | 1.77 | De 0.5' / '-5.75' / '+165.5' / '5+' -> (lado, linha)"""
    t = t.replace("|", " ")
    for palavras, lado in ((r"mais|acima|over|más", "over"), (r"menos|abaixo|under", "under")):
        # depois da palavra pode vir a odd do print antes da linha ("Abaixo 1.77 De 0.5")
        if m := re.search(rf"\b({palavras})\b\s*(?:\d+[.,]\d{{2,3}}\s*)?(?:de\s*)?{LINHA}", t, re.I):
            return lado, _num(m.group(2))
    for palavras, lado in ((r"mais|acima|over", "over"), (r"menos|abaixo|under", "under")):
        # linha antes da palavra: "Total 2.5 Over" / "2,5 mais"
        if m := re.search(rf"(?<![\d.,]){LINHA}\s*\)?\s*\b({palavras})\b", t, re.I):
            return lado, _num(m.group(1))
    # abreviação da Cloudbet: "O 1.5" = Over 1.5, "U 2.5" = Under 2.5 (só com a linha .5 logo depois)
    # (o OCR lê "O 1.5" como "O | 01.5": aceita espaços/barra e um 0 a mais grudado)
    if m := re.search(r"(?<![\w.])([OU])\s{0,4}0?(\d+[.,]5)(?![\d.,])", t):
        return ("over" if m.group(1) == "O" else "under"), _num(m.group(2))
    # (não "Bidu - 2+": o traço separa o nome; "2+" é Over 1.5 — regra abaixo)
    # (nem a data do bilhete: 21/12 GiroCerto "Simples - 21/12, 15:09" virava Under 21)
    if m := re.search(r"(?<![\w.])([+-])\s*(\d+(?:[.,]\d+)?)\b(?!\s*\+|\s*/\s*\d{1,2}\b)", t):
        return ("over" if m.group(1) == "+" else "under"), _num(m.group(2))
    if m := re.search(r"(?<![\d.,])(\d+[.,]5)\s*\+", t):  # "1.5+" (Cloudbet) = Over 1.5, não "5+"
        return "over", _num(m.group(1))
    if m := re.search(r"\b(\d+)\s*\+", t):
        return "over", int(m.group(1)) - 0.5
    return None, None


PARCIAL = r"\b\d+\s*[oº°]?\s*quarto|quarter|\bq[1-4]\b|\b[1-4]q\b|\bper[ií]odo\b|1st period|(?:primeiro|segundo|terceiro|quarto)\s+quarto"
QUARTOS = [(r"\b(?:1\s*[oº°]?|primeiro)\s*quarto\b|1st quarter|\bq1\b|\b1q\b|\bquarter\s*1\b", 1),
           (r"\b(?:2\s*[oº°]?|segundo)\s*quarto\b|2nd quarter|\bq2\b|\b2q\b|\bquarter\s*2\b", 2),
           (r"\b(?:3\s*[oº°]?|terceiro)\s*quarto\b|3rd quarter|\bq3\b|\b3q\b|\bquarter\s*3\b", 3),
           (r"\b(?:4\s*[oº°]?|quarto)\s*quarto\b|4th quarter|\bq4\b|\b4q\b|\bquarter\s*4\b", 4)]


def _pernas_combo(bruto):
    """Kalshi combo: "| Pascal Siakam: 10+ rebotes 28% | Pascal Siakam duplo-duplo 29% |" -> pernas (tips de jogador)."""
    pernas, vistas = [], set()
    # (legenda do Oca numa linha só: "• Fulano 10+ assists • Fulano duplo-duplo" — o "•" também separa, 11/11)
    for seg in bruto.replace("\n", "|").replace("•", "|").split("|"):
        seg = re.sub(r"\s+\d{1,2}%\s*$", "", seg.strip())
        if not re.search(r"[A-ZÀ-Ú][\w'.-]+ [A-ZÀ-Ú][\w'.-]+", seg) or re.search(r"combo|eligible|\bnba\b|contra|pays|cost", seg, re.I):
            continue
        if m := re.match(r"(.+?)\s*:?\s*(duplo[- ]?d(?:u(?:plo)?)?|double[- ]?d(?:o(?:uble)?)?|triplo[- ]?d(?:u(?:plo)?)?|triple[- ]?d(?:o(?:uble)?)?)\b", seg, re.I):  # Kalshi corta: "double do..." / "double d..." (14/11)
            dd = "TD" if re.search(r"tripl", m.group(2), re.I) else "DD"  # "Pascal Siakam duplo-duplo" = Sim
            perna = {"tipo": "jogador", "jogador": m.group(1).strip(" •·-–:"), "stat": dd, "lado": "over", "linha": 1.5 if dd == "DD" else 2.5}
        else:
            perna = entender(seg)
        if perna.get("tipo") != "jogador":
            continue
        if perna["stat"] in ("DD", "TD") and perna.get("linha") is None or (perna["stat"] in ("DD", "TD") and perna["linha"] > 3):
            perna.update(lado="over", linha=1.5 if perna["stat"] == "DD" else 2.5)  # "duplo-duplo" = Sim
        chave = (_norm(perna["jogador"]), perna["stat"], perna["lado"], perna["linha"])
        # mesmo jogador com uma letra trocada pelo OCR ("Jokić" x "Jokié", 11620) é a mesma perna
        if any(c[1:] == chave[1:] and difflib.SequenceMatcher(None, c[0], chave[0]).ratio() >= 0.85 for c in vistas):
            continue
        if chave not in vistas:
            vistas.add(chave)
            pernas.append({k: perna[k] for k in ("jogador", "stat", "lado", "linha", "tipo")})
    return pernas


def _pernas_criar_aposta(bruto):
    """Cartão "criar aposta" da CopaWin (várias seleções): "Colo Colo vence sem sofrer gols | Colo Colo vence o 1º tempo |
    Colo Colo: mais de 2.5 gols". Cada seleção vira uma perna (o jogo de cada uma é achado depois pelo time)."""
    pernas, vistas = [], set()
    for seg in re.split(r"\||\n", bruto):
        # o OCR põe o ícone da seleção como "&", "*", "»" na frente ("& Al Nassr vence o 1º tempo"): sem tirar, a mesma
        # seleção lida nas 2 passadas virava 2 pernas (02/11)
        seg = re.sub(r"^[^\wÀ-ú]+|[^\wÀ-ú]+$", "", seg.strip())
        perna = None
        if m := re.match(r"(.{3,40}?) vence sem sofrer gols?$", seg, re.I):
            perna = [{"tipo": "vencedor", "time": m.group(1)}, {"tipo": "sem_sofrer", "time": m.group(1)}]
        elif m := re.match(r"(.{3,40}?) vence o 1[ºo°]? ?tempo$", seg, re.I):
            perna = [{"tipo": "vencedor", "time": m.group(1), "periodo": "1t"}]
        elif m := re.match(r"(.{3,40}?) vence$", seg, re.I):
            perna = [{"tipo": "vencedor", "time": m.group(1)}]
        elif m := re.match(r"(.{3,40}?):\s*(mais|menos) de (\d+[.,]5) gols?$", seg, re.I):
            perna = [{"tipo": "time_total", "time": m.group(1), "lado": "over" if m.group(2).lower() == "mais" else "under",
                      "linha": _num(m.group(3))}]
        elif m := re.match(r"(mais|menos) de (\d+(?:[.,]5)?) (gols?|gois|escant\w+|cart[oõ0]es)$", seg, re.I):
            # total do JOGO ("NO BOLSO" Juventus x Napoli: "Mais de 1.5 gols | Mais de 8 escanteios"; o OCR lê "gois"/"escantelos")
            tipo = "total" if re.match(r"go", m.group(3), re.I) else "escanteios" if re.match(r"esc", m.group(3), re.I) else "cartoes"
            mais, linha = m.group(1).lower() == "mais", _num(m.group(2))
            if linha == int(linha):  # criar aposta não devolve: "mais de 8" = 9 ou mais (8.5); "menos de 8" = 7 ou menos (7.5)
                linha = linha + 0.5 if mais else linha - 0.5
            perna = [{"tipo": tipo, "lado": "over" if mais else "under", "linha": linha}]
        elif m := re.match(r"ambas (?:as equipes )?marcam:?\s*(sim|n[aã]o)?$", seg, re.I):
            perna = [{"tipo": "ambas", "sim": not (m.group(1) or "").lower().startswith("n")}]
        for x in perna or []:
            x.setdefault("periodo", "ft")
            chave = json.dumps(x, sort_keys=True)
            if chave not in vistas:
                vistas.add(chave)
                pernas.append(x)
    # o ícone do escudo lido como letra ("O Internacional vence o 1º tempo" numa passada, "Internacional" na outra):
    # fica a seleção sem a letra (03/11 Lemos 6460: "O Internacional" não achava o jogo e a múltipla não foi registrada)
    sem_letra = lambda x: dict(x, time=re.sub(r"^[A-Za-z]\s+", "", x["time"])) if x.get("time") else x
    pernas = [x for x in pernas if sem_letra(x) == x or sem_letra(x) not in pernas]
    return [sem_letra(x) if sem_letra(x) not in pernas else x for x in pernas]


def _jogo_do_time(time, tip, cartao=""):
    """[casa, fora] do único jogo de futebol do dia (365scores) em que esse time joga; None se não achar ou se tiver 2.
    cartao: texto do print — grafia diferente ("Al Qadsiah" x "Al-Qadisiya", 02/11) vale se o ADVERSÁRIO está escrito nele."""
    achados = {}
    no_cartao = " " + _norm(cartao) + " "
    for dia in _dias(tip):
        for g in _jogos365("soccer", dia):
            casa, fora = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
            try:
                ini = datetime.fromisoformat(g["startTime"])
            except Exception:
                continue
            if not _na_janela(tip, ini) or _feminino(casa) or _feminino(fora):
                continue
            for nome in (casa, fora):
                # time B / sub-23 / juvenil só se a tip disser ("Villarreal" não é "Villarreal B")
                if re.search(r"\s(b|ii|u\d{2}|sub[- ]?\d{2})$", _norm(nome)) and not re.search(r"\s(b|ii|u\d{2}|sub[- ]?\d{2})$", _norm(time)):
                    continue
                if len(_norm(nome)) < 0.6 * len(_norm(time)):
                    continue  # nome curto contido no da tip ("Villa" em "Villarreal") não serve
                # nome exato ganha de nome contido ("Internacional" x "Nacional", 03/11 Lemos 6460)
                nota = 1.01 if _norm(nome) == _norm(time) else max(_parecido(time, nome), _parecido(nome, time))
                outro = _norm(fora if nome == casa else casa)
                if 0.75 <= nota < 0.9 and len(outro) >= 5 and f" {outro} " in no_cartao:
                    nota = 0.9  # as duas pistas juntas: nome parecido + adversário certo no cartão
                if nota >= 0.9:
                    achados[g["id"]] = max(achados.get(g["id"], (0, None)), (nota, [casa, fora]), key=lambda x: x[0])
    if not achados:
        return None
    melhor = max(n for n, _ in achados.values())
    bons = [j for n, j in achados.values() if n == melhor]
    return bons[0] if len(bons) == 1 else None  # dois jogos igualmente bons: não escolhe


def _super_odd_margem(texto, ocr, recebida=None):
    """"Super Odd: Trabzonspor e Besiktas vencem por 3 ou mais gols de diferença? Sim" (24/12 Padovan All Sports 49018): cada time
    vence o SEU jogo por N+ = handicap -(N-0.5) nos dois. Só futebol, só com "Sim" na legenda, odd e unidade escritas, e só
    se cada time tem um único jogo no 365scores (e não é um contra o outro)."""
    m = re.search(r"super\s*odd:?\s*([A-ZÀ-Ú][^|:?\n]{2,30}?)\s+e\s+([A-ZÀ-Ú][^|:?\n]{2,30}?)\s+vencem\s*\|?\s*por\s+(\d)\s+ou\s+mais\s+go[li]s\s+"
                  r"de\s+diferen[cç]a", (ocr or "").replace("\n", " | "), re.I)
    cab = re.search(r"super\s*odd:\s*sim\b", texto or "", re.I)
    odd = re.search(r"@\s*(\d+[.,]\d+)", texto or "")
    un = re.search(r"(\d+(?:[.,]\d+)?)\s*u\s*@", texto or "", re.I)
    casa = re.search(r"🔗\s*([A-Za-zÀ-ú0-9][\w .-]*)", texto or "")
    if not (m and cab and odd and un and casa) or not re.search(r"futebol", texto, re.I) or int(m.group(3)) < 1 or \
            re.search(r"tempo|metade", m.group(0), re.I):
        return None
    base = {"esporte": "soccer", "recebida": recebida or datetime.now(timezone.utc).isoformat(timespec="seconds")}
    pernas = []
    for nome in (m.group(1).strip(), m.group(2).strip()):
        jogo = _jogo_do_time(nome, base, ocr or "")
        if not jogo:
            return None
        dono = max(jogo, key=lambda x: max(_parecido(nome, x), _parecido(x, nome)))
        pernas.append({"tipo": "handicap", "esporte": "soccer", "times": list(jogo), "time": dono, "periodo": "ft",
                       "handicap": -(int(m.group(3)) - 0.5)})
    if pernas[0]["times"] == pernas[1]["times"]:
        return None
    return {"tipo": "combo", "esporte": "soccer", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"], "alternativas": [],
            "casa": casa.group(1).strip(), "odd": _num(odd.group(1)), "unidades": _num(un.group(1)),
            "texto": " ".join(f"{texto or ''} {ocr or ''}".split())[:600]}


MERCADOS_COPAWIN = r"VENCEDOR \(SEM EMPATE\)|CHANCE DUPLA|HANDICAP EUROPEU DE ESCANTEIOS|HANDICAP ASI[AÁ]TICO DE ESCANTEIOS|" \
                   r"HANDICAP ASI[AÁ]TICO|HANDICAP EUROPEU|RESULTADO FINAL(?: \(90 MIN\))?|MAIS/MENOS GOLS"


def _perna_copawin(sel, mercado, casa, fora):
    """Uma seleção do cartão da CopaWin -> tip (sem odd/unidade). None se o mercado não for um destes."""
    times = [_limpa_time(re.sub(r"^\W+", "", casa).strip()), _limpa_time(fora.strip())]
    m, sel = _norm(mercado), sel.strip(" -·")
    if re.search(r"\b[2-9]\s*[ºo°]?\s*tempo", m):
        return None  # 2º tempo: não sei conferir com certeza
    base = {"esporte": "soccer", "times": times, "periodo": "1t" if re.search(r"\b1\s*[ºo°]?\s*tempo", m) else "ft"}
    hcap = re.search(r"\(\s*([+-−]?\s*\d+(?:[.,]\d+)?)\s*\)", sel)
    nome_sel = re.sub(r"\s*\(.*$", "", sel).strip()
    nome_sel = re.sub(r"\s*[^A-Za-zÀ-ú0-9 .'&/-].*$", "", nome_sel).strip()
    if "gol contra" in m:  # "Sim | Gol Contra - Palmeiras vs Remo" (05/11 Envios 8475 virou "Total de gols Under 10")
        if _norm(sel) in ("sim", "nao"):
            return dict(base, tipo="gol_contra", sim=_norm(sel) == "sim")
        return None
    if "sem empate" in m:  # "Vencedor (sem empate)": empate = aposta devolvida
        return dict(base, tipo="dnb", time=_time_citado(nome_sel, times))
    if "chance dupla" in m:
        lados = [x.strip() for x in re.split(r"\s+ou\s+", sel, flags=re.I)]
        com_empate = any(_norm(x) == "empate" for x in lados)
        alvo = next((x for x in lados if _norm(x) != "empate"), "")
        return dict(base, tipo="chance_dupla", com_empate=com_empate, time=_time_citado(alvo, times) if com_empate else None)
    if "handicap" in m and hcap:
        h = _num(hcap.group(1).replace("−", "-").replace(" ", ""))
        tipo = "handicap_escanteios" if "escanteio" in m else "handicap"
        return dict(base, tipo=tipo, time=_time_citado(nome_sel, times), handicap=h, europeu="europeu" in m)
    if "resultado final" in m or "vencedor" in m:
        if _norm(nome_sel) == "empate":
            return dict(base, tipo="empate")
        return dict(base, tipo="vencedor", time=_time_citado(nome_sel, times))
    # "Menos 11 | Total de Escanteios - Internacional vs Coritiba" (03/11 Envios 6553); linha ilegível ("Menos Ti") volta
    # sem linha e o cartão usa a outra leitura do OCR
    if re.search(r"\btotal\b|mais\W{0,2}menos gols", m) and (lado := re.match(r"(mais|menos)\b", _norm(sel))):
        tipo = "escanteios" if "escanteio" in m else "cartoes" if "cart" in m else "total" if re.search(r"\bgols?\b|^total$", m) else None
        if not tipo:
            return None
        num = re.search(r"\d+(?:[.,]\d+)?", sel)
        return dict(base, tipo=tipo, lado="over" if lado.group(1) == "mais" else "under", linha=_num(num.group(0)) if num else None)
    return None


def _cartao_copawin(texto, ocr):
    """Cartão da CopaWin (print): simples "VENCEDOR (SEM EMPATE) 1.91 | Sanjoanense | Uniao Lamas vs Sanjoanense" ou
    múltipla "Odd combinada: 3.51 | Empate ou Entebbe UPPC | Chance Dupla - BUL vs Entebbe UPPC - 1.67 | ...".
    Devolve a tip, ou None se não é um desses mercados (aí o leitor normal continua)."""
    so_texto = re.sub(r"https?://\S+", " ", texto or "")
    tip = {"casa": "CopaWin", "texto": " ".join(f"{texto or ''} {ocr or ''}".split())[:600], "alternativas": [],
           "esporte": "soccer", "periodo": "ft"}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_texto):
        tip["unidades"] = _num(m.group(1))
    if re.search(r"sele[cç][oõ]es combinadas|aposta m[uú]ltipla", ocr, re.I):
        pernas, vistas = [], set()
        for m in re.finditer(r"\|\s*\W{0,4}\s*([^|]{2,60}?)\s*\|\s*([A-Za-zÀ-ú() ]{4,60}?)\s*[-·]\s*([^|]{2,40}?)\s+vs\s+"
                             r"([^|]{2,40}?)\s*[-·]\s*\d+[.,]\d+", ocr):
            p = _perna_copawin(m.group(1), m.group(2), m.group(3), m.group(4))
            if not p:
                return None
            if p.get("tipo") in ("total", "escanteios", "cartoes", "time_total") and p.get("linha") is None:
                continue  # "Menos Ti" (OCR): a outra leitura do cartão ("Menos 11") vale (03/11 Envios 6553)
            chave = json.dumps({k: v for k, v in p.items() if k != "times"} | {"casa": _norm(p["times"][0])},
                               sort_keys=True, ensure_ascii=False)
            if chave not in vistas:
                vistas.add(chave)
                pernas.append(p)
        if len(pernas) < 2:
            return None
        if (qtd := re.search(r"(\d+)\s*sele[cç][oõ]es", ocr, re.I)) and int(qtd.group(1)) != len(pernas):
            return None  # não leu todas as seleções com certeza: não registra pela metade
        tip.update(tipo="combo", pernas=pernas, times=pernas[0]["times"])
        if m := re.search(r"odd combinada:?\s*(\d+[.,]\d+)", ocr, re.I):
            tip["odd"] = _num(m.group(1))
        return tip
    # "ESCANTEIOS — JUVENTUS 2.10 | Menos 4.5 | AZ Alkmaar vs Juventus": escanteios SÓ do time do cabeçalho
    # (03/11 Envios 6544 virou escanteios do jogo); "CARTÕES — TIME" do mesmo jeito
    if m := re.search(r"\b(escanteios|cart[oõ]es(?: amarelos)?)\s*[—–-]+\s*([^|]+?)(?:\s+\d+[.,]?\d*)?\s*\|\s*(mais|menos)\s*(?:de\s*)?"
                      r"(\d+(?:[.,]\d+)?)\s*\|\s*\W{0,3}\s*([^|]+?)\s+vs\.?\s+([^|]+?)\s*(?:\||$)", ocr, re.I):
        times = [_limpa_time(m.group(5).strip()), _limpa_time(m.group(6).strip())]
        dono = max(times, key=lambda x: max(_parecido(m.group(2), x), _parecido(x, m.group(2))))
        if max(_parecido(m.group(2), dono), _parecido(dono, m.group(2))) < 0.8:
            return None
        cartoes = m.group(1).lower().startswith("cart")
        tip.update(tipo="cartoes" if cartoes else "escanteios", time=dono, times=times, linha=_num(m.group(4)),
                   lado="over" if m.group(3).lower() == "mais" else "under")
        if cartoes and "amarel" in m.group(1).lower():
            tip["amarelos"] = True
        din = lambda x: _num(x.replace(".", "").replace(",", "."))
        ap = re.search(r"aposta:?\s*R\$\s*([\d.]+,\d{2})", ocr, re.I)
        ret = re.search(r"retorno(?: potencial)?:?\s*R\$\s*([\d.]+,\d{2})", ocr, re.I)
        if ap and ret and din(ap.group(1)):
            tip["odd"] = round(din(ret.group(1)) / din(ap.group(1)), 2)
        return tip
    # props de jogador do cartão (29/11: 6 não lidas em 7 dias): "MARCA A QUALQUER MOMENTO 2.20 | Gabriel Barbosa | & Santos
    # vs Gremio" = marca gol; "DEFESAS DO GOLEIRO 2.47 | Vanja Milinkovic-Savic 5 ou mais | & Man City vs Napoli" = Over 4.5
    defesas = re.search(r"defesas do goleiro", ocr, re.I)
    if defesas or re.search(r"marca a qualquer momento", ocr, re.I):
        jg = re.search(r"(?:^|\|)\s*[^\w|]{0,3}\s*(?:[A-Za-zÀ-ú]\s+)?([A-Z0-9À-Ú][^|&@®]{1,40}?)\s+vs\.?\s+([^|]{2,40}?)\s*(?:\||$)", ocr)
        nome_ = r"([A-ZÀ-Ú][\wÀ-ú.'’-]+(?:\s+[A-ZÀ-Ú][\wÀ-ú.'’-]+){0,3})"
        j = re.search(nome_ + r"\s+(\d{1,2})\s+ou\s+mais", ocr) if defesas else re.search(
            r"marca a qualquer momento\s*(?:\d+[.,]\d{2})?\s*\|\s*(?:\d+[.,]\d{2}\s*\|\s*)?[^\w|]{0,3}\s*" + nome_ + r"\s*(?:\||$)", ocr, re.I)
        if not (jg and j):
            return None
        nome = j.group(1).strip()
        times = [_limpa_time(jg.group(1).strip()), _limpa_time(jg.group(2).strip())]
        if any(max(_parecido(nome, x), _parecido(x, nome)) >= 0.7 for x in times):
            return None
        tip.update(tipo="jogador", jogador=nome, candidatos=[nome], times=times, stat="SV" if defesas else "G", lado="over",
                   linha=int(j.group(2)) - 0.5 if defesas else 0.5)
        odds = [_num(o) for o in re.findall(r"(?<![\d.,(-])(\d{1,2}[.,]\d{2})(?![\d.,)])", ocr) if 1.01 <= _num(o) <= 50]
        din = lambda x: _num(x.replace(".", "").replace(",", "."))
        ap = re.search(r"aposta:?\s*R\$\s*([\d.]+,\d{2})", ocr, re.I)
        ret = re.search(r"retorno(?: potencial)?:?\s*R\$\s*([\d.]+,\d{2})", ocr, re.I)
        if odds:
            tip["odd"] = odds[0]
        elif ap and ret and din(ap.group(1)):
            tip["odd"] = round(din(ret.group(1)) / din(ap.group(1)), 2)
        return tip
    mercado = re.search(MERCADOS_COPAWIN, ocr, re.I)
    jogo = re.search(r"([A-Z0-9À-Ú][^|&@®]{1,40}?)\s+vs\s+([^|]{2,40}?)\s*(?:\||$)", ocr)
    if not (mercado and jogo):
        return None
    segs = [s.strip() for s in ocr[mercado.end():].split("|")]
    sel = next((s for s in segs[1:] if re.search(r"[A-Za-zÀ-ú]{3}", s) and not re.search(MERCADOS_COPAWIN + r"|aposta|\bvs\b", s, re.I)), None)
    if not sel:
        return None
    p = _perna_copawin(re.sub(r"^\W+", "", sel), mercado.group(0), jogo.group(1), jogo.group(2))
    if not p:
        return None
    # "HANDICAP ASIÁTICO (1º TEMPO)": a aposta é do 1º tempo (01/11: Corinthians W +0 / -0.5 foram liquidadas pelo jogo todo)
    if per := re.match(r"\s*\(\s*(\d)\s*[ºo°]?\s*tempo\s*\)", ocr[mercado.end():], re.I):
        if per.group(1) != "1":
            return None  # 2º tempo: não sei conferir com certeza
        p["periodo"] = "1t"
    tip.update(p)
    odds = [_num(o) for o in re.findall(r"(?<![\d.,(-])(\d{1,2}[.,]\d{2})(?![\d.,)])", ocr) if 1.01 <= _num(o) <= 50]
    if odds:
        tip["odd"] = odds[0]
    return tip


TRADUCOES_1WIN = [(r"\bAvante,?\s*Eagles!?", "Go Ahead Eagles"),
                  # 27/11 Oca 21261: a 1win escreve "Brestois 29"/"Bretois 29" (Stade Brestois 29) e as fontes "Brest"
                  (r"\b(?:Stade\s+)?Bres?tois\s*29\b", "Brest")]


def _stat_de(txt):
    return next((k for p, k in STATS_JOGADOR if re.search(p, _norm(txt).replace(" + ", "+"))), None) or \
        ("PTS" if re.search(r"\bpontos?\b|\bpoints?\b|\bpts\b", _norm(txt)) else None)


def _nome_jogador(achados):
    """Nomes lidos várias vezes no print: prefere o com espaço ("Darryn Peterson" e não "DarrynPeterson")."""
    achados = [re.sub(r"\s+", " ", a).strip() for a in achados if a and a.strip()]
    if not achados:
        return None
    com_espaco = [a for a in achados if " " in a]
    return com_espaco[0] if com_espaco else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", achados[0])


def _ler_previsao(ocr, casa):
    """Print de jogador da Kalshi / Polymarket (SolciaNBA, 08/11) -> campos da tip, {"tipo": None} se tiver mais de uma
    aposta no print, ou None se não for esse formato.
    Kalshi: "MIA Heat x SAC Kings: Pontos | Keegan Murray: 10+" (= Over 9.5; o lado NÃO é visto depois pelo preço) e
    "BOS Celtics x MIL Bucks: Duplo-duplo | Yes - Neemias Queta". Polymarket: "Yes | Ace Bailey: Assists O/U 1.5 |
    Yes | No | 1,75 | 2,08" (Yes = Over; o O/U do título é a linha)."""
    o = " | ".join(s.strip() for s in (ocr or "").split("|"))
    nome = r"((?:[A-ZÀ-Ú][\w.'’-]*\s?){2,4})"
    if casa == "Kalshi":
        jogo = re.search(r"(?:^|\|)\s*([A-Z]{2,3}\s[\w.]+(?:\s[A-Z][\w.]+)?)\s+x\s+([A-Z]{2,3}\s[\w.]+(?:\s[A-Z][\w.]+)?)"
                         r"\s*:\s*([^|]+?)\s*(?=\||$)", o)
        if not jogo:
            return None
        mercado = jogo.group(3)
        if mercado.rstrip().endswith("+") and (cont := re.match(r"\s*\|\s*([A-Za-z]{2,12})\s*(?=\||$)", o[jogo.end():])):
            mercado += " " + cont.group(1)  # "Pts + Reb + | Ast": o OCR quebrou a linha (11169 virou Pts + Reb)
        stat = _stat_de(mercado)
        if not stat:
            return {"tipo": None}
        r = {"tipo": "jogador", "stat": stat, "times": [jogo.group(1).strip(), jogo.group(2).strip()]}
        if stat in ("DD", "TD"):
            nomes = re.findall(r"\bYes\s*[-·•]\s*" + nome.replace("{2,4}", "{1,4}") + r"(?=\s*(?:\||$))", o)
            r.update(lado="over", linha=1.5 if stat == "DD" else 2.5)
        else:
            achados = re.findall(nome + r":\s*(\d{1,2})\s*\+", o)
            nomes = [a[0] for a in achados]
            if achados:
                r.update(lado="over", linha=int(achados[0][1]) - 0.5)  # 1ª leitura: as outras às vezes trocam 10 por 18
        r["jogador"] = _nome_jogador(nomes)
        if not r["jogador"] or r.get("linha") is None:
            return {"tipo": None}
        r["candidatos"] = [r["jogador"]]
        return r
    if casa == "Polymarket":
        titulos = re.findall(r"([A-ZÀ-Ú][\w.'’ -]+?):\s*([A-Za-z][\w +]*?)\s+[O0]/U\s*(\d+(?:[.,]\d+)?)", o)
        if not titulos:
            return None
        if len({(_norm(j), _norm(s), l) for j, s, l in titulos}) > 1:
            return {"tipo": None}  # duas apostas no mesmo print (10943: Giannis O5.5 e O7.5): registro à mão
        jog, mercado, linha = titulos[0]
        stat = _stat_de(mercado)
        if not stat:
            return {"tipo": None}
        ini = o.find(f"{jog}:")
        antes = re.findall(r"(?:^|\|)\s*(Yes|No)\s*(?=\|)", o[:ini])
        lado = "under" if antes and antes[-1] == "No" else "over"
        r = {"tipo": "jogador", "jogador": jog.strip(), "candidatos": [jog.strip()], "stat": stat, "lado": lado,
             "linha": _num(linha)}
        depois = o[ini:]
        if m := re.search(r"\|\s*Yes\s*\|\s*No\s*\|\s*(\d[.,]\d{2})\s*\|\s*(\d[.,]\d{2})", depois):
            r["odd"] = _num(m.group(1) if lado == "over" else m.group(2))  # botões "Yes 1,75 | No 2,08"
        return r
    return None


# (só com a marca da separação que sobrou: "·" ou espaço duplo; "Vôlei Renata"/"Volei Guarulhos" são nomes de time)
_ESPORTE_NO_NOME = re.compile(r"^\s*(?:Basquete|Futebol americano|Futebol|H[oó]quei(?: no gelo)?|E-sports|MMA|T[eê]nis|V[oô]lei)"
                              r"(?:\s*[·|:–-]\s*|\s{2,})", re.I)


def _chimpa_chasing(texto):
    """Chimpa Chasing / Chimpa Props (tópico da Cúpula, 05/12): "🇲🇽 Mexico - Liga TDP — Grupo Sherwood x Fuerza Mazahua |
    🎯 Total de gols: Under 2.5 | 📈 Entrada: 1.9u @2.36 na Bet25 Margem Zero (odd já com a taxa de 5%) | link | 📊 Fair
    atual: @2.1312 · 💧 Liquidez Pinnacle | Calculadora: luckstips.com/stake... | 🕙 Jogo: 04/12/2026 às 22:00 BRT".
    Lia "Margem Zero" como jogador, a liga no nome do time e a casa "Pinnacle". Devolve (texto limpo, casa) ou None.
    Casa = a do link (bet25.com -> Bet25; "Margem Zero" é só a margem da casa, Victor); sem link, a 1ª palavra depois do "na"."""
    e = re.search(r"entrada:?\s*(\d+(?:[.,]\d+)?)\s*u\b\s*@\s*(\d+(?:[.,]\d+)?)\s+(?:na|no|em)\s+([^\n|(]+)", texto or "", re.I)
    if not e:
        return None
    # o texto guardado vem numa linha só: os emojis do começo de cada linha separam os pedaços
    sem_link = re.sub(r"https?://\S+|\b[\w.-]+\.(?:com|br|io|app)(?:\.br)?/\S*", " ", texto)
    pedacos = re.split(r"\s*(?:\n|[\U0001F000-\U0001FAFF☀-➿⬀-⯿←-⇿⌀-⏿]+️?)\s*", sem_link)
    pedacos = [x.strip(" |·-") for x in pedacos if x and x.strip(" |·-")]
    jogo = next((x for x in pedacos if re.search(r"\s(?:x|vs\.?|@)\s", x, re.I) and not re.match(r"entrada", x, re.I)), None)
    mercado = next((x for x in pedacos if x is not jogo and
                    not re.match(r"entrada|fair|calculadora|jogo:|liquidez|alt\b|cobaia", x, re.I) and
                    re.search(r"under|over|mais|menos|acima|abaixo|vencedor|handicap|ambas|\bml\b|:", x, re.I)), None)
    if not (jogo and mercado):
        return None
    jogo = re.split(r"\s+[—–]\s+", jogo)[-1].strip()  # tira "Mexico - Liga TDP —"
    if m := re.match(r"(.+?)\s+@\s+(.+)$", jogo):  # "Lakers @ Celtics" (fora @ casa) -> "Celtics x Lakers"
        jogo = f"{m.group(2)} x {m.group(1)}"
    mercado = re.sub(r"^tempo normal\s*·\s*", "", mercado, flags=re.I)
    mercado = " ".join(re.sub(r"(\d),(\d)", r"\1.\2", mercado).replace(":", " ").split())  # "Under 2,75" (lia linha 2)
    # "Total de gols Under 2.75" lia linha 0; "Under 2.75 gols" lê certo
    mercado = re.sub(r"^total de gols\s+(under|over|mais de|menos de)\s+(\d+(?:\.\d+)?)$", r"\1 \2 gols", mercado, flags=re.I)
    # "Handicap asiático: Deportivo Nacional 0" = empate anula (lia nada)
    if h := re.match(r"handicap(?: asi[aá]tico)?\s+(.+?)\s+[+-]?0(?:\.0)?$", mercado, re.I):
        mercado = f"Vencedor (sem empate) {h.group(1)}"
    data = next((x for x in pedacos if re.match(r"jogo:", x, re.I)), "")
    nome = " ".join(e.group(3).split()).strip(" .,-")
    # casa = o link logo depois da Entrada (os da linha "Alt:" são outras casas); sem link, o nome depois do "na"
    link = re.match(r"[^|\n]{0,120}\|\s*(https?://\S+)", texto[e.end():])
    casa = (_casa_da_tip(link.group(1)) if link else None) or _casa_da_tip(nome) or (nome.split()[0] if nome else None)
    limpo = f"{jogo}\n{mercado}\n{e.group(1).replace(',', '.')}u @{e.group(2).replace(',', '.')}\n{data}"
    return limpo, casa


def entender(texto, ocr=""):
    tip = _entender_base(texto, ocr)
    try:
        _conserta_bota_ficha(tip, f"{texto or ''} {ocr or ''}")
    except Exception:
        pass
    return tip


def _conserta_bota_ficha(tip, bruto):
    """26/12 (dono: "totalmente errado, errou no mercado, errou a casa"): print de prop da Bota Ficha
    "| E Alex Sarr — Menos de 175 Alex Sarr 1,88 | 17,5 | Pontos + rebotes do jogador |" virou jogador "Ss FICHA" (o
    logo "BOTA | FICHA" do topo) e linha 175; "(O Kyshawn George — Menos de 16,5" virou "O Kyshawn George".
    O nome certo é o que vem antes do " — Mais/Menos de" e se repete depois; a linha certa é a do campo "| 17,5 |"."""
    if not isinstance(tip, dict) or tip.get("tipo") != "jogador" or tip.get("casa") != "BotaFicha":
        return
    m = re.search(r"([A-ZÀ-Ú][\w'’.-]+(?:\s[A-ZÀ-Ú][\w'’.-]+){1,3})\s*[—–-]\s*(?:Mais|Menos) de\s*([\d.,]+)", bruto)
    if not m:
        return
    nome = m.group(1).strip()
    # tira a sujeira do OCR na frente ("E Alex Sarr", "O Kyshawn George"): fica a parte que se repete depois
    partes = nome.split()
    while len(partes) > 2 and " ".join(partes[1:]) in bruto[m.end():]:
        partes = partes[1:]
    if len(partes) >= 2 and len(partes[0]) == 1 and " ".join(partes[1:]) in bruto[m.end():]:
        partes = partes[1:]
    nome = " ".join(partes)
    j = str(tip.get("jogador") or "")
    if nome and (re.search(r"\b(FICHA|BOTA)\b", j) or j != nome and j.endswith(nome)):
        tip["jogador"] = nome
        tip["candidatos"] = [nome]
    lin = tip.get("linha")
    if isinstance(lin, (int, float)) and lin >= 10 and "," not in m.group(2) and "." not in m.group(2):
        certo = lin / 10
        if re.search(r"\|\s*" + re.escape(f"{certo:g}".replace(".", ",")) + r"\s*\|", bruto):
            tip["linha"] = certo


def _entender_base(texto, ocr=""):
    """Tip -> dict com o que é preciso para conferir. Tira o nome do esporte que grudou no time (26/11 Oca 20852: "Futebol
    americano · MIN Vikings v ATL Falcons" virou o time "Futebol americano  MIN Vikings")."""
    # bilhete da Bingo em Casa: "Total de odds 2.16 → 3.121" é a odd do bilhete, não aposta de Total (30/11 TP Props 23097
    # "ML Besiktas" virou "total" sem linha e foi para as não lidas)
    ocr = re.sub(r"\bTotal de odds\b", "Cotação", ocr or "", flags=re.I)
    # rodapé "+18 · Jogue com responsabilidade" não é linha de aposta (03/12 Envios 23292 virou "Over 18 gols")
    ocr = re.sub(r"\+\s*18\s*\W{0,3}\s*jogue com responsabilidade", " ", ocr, flags=re.I)
    if (chimpa := _chimpa_chasing(texto)) and (tip := _entender_bruto(chimpa[0], "")).get("tipo"):
        tip.update(casa=chimpa[1] or tip.get("casa"), texto=" ".join((texto or "").split())[:1500])   # 26/12: 600 cortava o link da calculadora
        if esp := _esporte(texto):
            tip["esporte"] = esp
    else:
        tip = _entender_bruto(texto, ocr)
    # leitores especiais (combo, boosts...) não procuram a casa: tenta pelo link/nome/layout antes de deixar "falta a casa"
    if isinstance(tip, dict) and tip and not tip.get("casa") and \
            (casa := _casa_da_tip(f"{texto or ''}\n{ocr or ''}") or _casa_do_print(ocr)):
        tip["casa"] = casa
    # BR365 "ODDS TURBINADAS | Primeiro gol | Santos" com legenda "Santos primeiro gol 3u ou limite 50" (02/12 Lemos
    # 23493/23259 e Santos x Botafogo): o "+15% APOSTA AUMENTADA" virava "Gols Over 15"
    leg = re.sub(r"https?://\S+", " ", texto or "")
    if re.search(r"\bprimeiro gol\b", leg, re.I) and \
            not re.search(r"marcador|jogador|1\s*[ºo°]?\s*tempo|primeiro tempo|\bht\b|\bn[aã]o\b", leg, re.I):
        cands = []
        if m := re.search(r"primeiro gol\s*\|\s*(?:\S{1,2}\s+)?([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s*\|", ocr or "", re.I):
            cands.append(m.group(1))
        if m := re.search(r"(?:^|[^\wÀ-ú])((?:[\wÀ-ú.'-]+\s+)?([\wÀ-ú.'-]+))\W{0,12}\s+primeiro gol", leg, re.I):
            cands += [m.group(1), m.group(2)]
        times, alvo = tip.get("times") if len(tip.get("times") or []) == 2 else None, None
        for c in cands:
            if times:
                alvo = _time_citado(c, times)
            elif jogo := _jogo_do_time(c.strip(), dict(tip, recebida=datetime.now(timezone.utc).isoformat()), ocr or ""):
                times, alvo = jogo, max(jogo, key=lambda x: _parecido(c, x))
            if alvo:
                break
        if alvo:
            for c in ("jogador", "candidatos", "stat", "lado", "linha", "sim", "pernas"):
                tip.pop(c, None)
            tip.update(tipo="primeiro_gol", time=alvo, times=times, esporte="soccer", periodo="ft")
    # CopaWin "TOTAL DE CARTÕES — LIVERPOOL 1.91 || Menos 1.5" com o OCR quebrado ("MANCHESTER||ciry 210", "89 Liverpool vs
    # Sunderland"): o leitor do cartão falha e o geral lia cartões do JOGO (02/12 Track 6606 cac fut e 6564 Peixe)
    if tip.get("tipo") in ("cartoes", "escanteios") and not tip.get("time") and len(tip.get("times") or []) == 2 and \
            (m := re.search(r"\b(?:escanteios|cart[oõ]es(?: amarelos)?)\s*[—–-]+\s*([A-Za-zÀ-ú][A-Za-zÀ-ú.' ]{2,30})", ocr or "", re.I)):
        cab = _norm(m.group(1)).strip()
        notas = {x: max(_parecido(cab, x), _parecido(x, cab), 1.0 if _norm(x).startswith(cab) and len(cab) >= 4 else 0)
                 for x in tip["times"]}
        dono = max(notas, key=notas.get)
        if notas[dono] >= 0.8 and sorted(notas.values())[0] < 0.6:
            tip["time"] = dono
    # Superbet "Escanteios/Cartões da Equipe": o time vem ANTES de "- Menos/Mais" (ou de "-N Cantos"), não no cabeçalho
    # (02/12 Lemos 23560 "Fluminense -4.5 Cantos | ... Fluminense - Menos de 4.5 | Escanteios da Equipe" virou do JOGO)
    if tip.get("tipo") in ("cartoes", "escanteios") and not tip.get("time") and len(tip.get("times") or []) == 2 and \
            re.search(r"da equipe|do time|da casa\b|do visitante|cart[oõ]es da|escanteios da", f"{texto or ''} {ocr or ''}", re.I):
        blob = " ".join(f"{texto or ''} {ocr or ''}".split())
        # nome LIMPO do time (1-2 palavras com inicial maiúscula) logo antes da seleção "- Menos/Mais de N"
        dono = None
        for frag in re.findall(r"\b([A-ZÀ-Ú][\wÀ-ú'’]{2,19}(?:\s+[A-ZÀ-Ú][\wÀ-ú'’]{1,19})?)\s*-?\s*(?:menos|mais|under|over)\s*(?:de\s*)?\d", blob, re.I):
            palavras = {p for x in tip["times"] for p in x.split() if len(p) >= 4}
            if any(_parecido(frag, w) >= 0.85 or _parecido(w, frag) >= 0.85 for w in palavras) or \
                    any(_parecido(frag, x) >= 0.8 for x in tip["times"]):
                dono = frag.strip()
                break
        if dono:
            tip["time"] = dono
    # Stake com jogador de UM nome só ("Marllon 2+ 3,00 | Jogador placagem (incluindo prol...", 26/11 Envios 21005): o leitor
    # geral exige nome e sobrenome; aqui o formato do bilhete garante que é jogador
    if not tip.get("tipo") and tip.get("casa") == "Stake" and tip.get("times") and (m := re.search(
            r"(?:^|\|)\s*([A-ZÀ-Ú][a-zà-ú'’-]{3,20})\s+(\d{1,2})\s*\+\s*(?:\|\s*)?(?:\d+[.,]\d{2}\s*)?\|\s*Jogador\s+([a-zà-ú ]{3,30}?)\s*\(",
            ocr or "")) and (stat := _stat_de(m.group(3))) and \
            not any(_parecido(m.group(1), x) >= 0.7 for x in tip["times"]):
        tip.update(tipo="jogador", jogador=m.group(1), candidatos=[m.group(1)], stat=stat, lado="over",
                   linha=int(m.group(2)) - 0.5, periodo="ft", esporte=tip.get("esporte") or "soccer")
    # 1win, prop de jogador "Jogador. Total de chutes acima, | ODD_BOTAO 3.75 | Enis Bardhi 3 Ou Mais" (27/11 Envios 21187):
    # "3 Ou Mais" = Over 2.5; "2 Ou Menos" = Under 2.5
    if not tip.get("tipo") and tip.get("casa") == "1win" and (m := re.search(
            r"(?i:Jogador)\.\s*(?:(?i:Total de)\s+)?([a-zà-úA-ZÀ-Ú ]{3,30}?)\s+(?i:(acima|abaixo)),?\s*\|"
            r"(?:\s*ODD_BOTAO\s*[\d.,]+\s*\|)?\s*([A-ZÀ-Ú][\wÀ-ú'’.-]+(?:\s+[A-ZÀ-Ú][\wÀ-ú'’.-]+){0,3})\s+(\d{1,3})\s+(?i:Ou\s+(Mais|Menos))\b",
            ocr or "")) and (stat := _stat_de(m.group(1))) and \
            not any(_parecido(m.group(3), x) >= 0.7 for x in tip.get("times") or []):
        mais = m.group(5).lower() == "mais"
        tip.update(tipo="jogador", jogador=m.group(3), candidatos=[m.group(3)], stat=stat, lado="over" if mais else "under",
                   linha=int(m.group(4)) - 0.5 if mais else int(m.group(4)) + 0.5, periodo="ft",
                   esporte=tip.get("esporte") or "soccer")
    # Bingo em Casa (Betby), prop turbinada "Shai Gilgeous-Alexander 32+ | Brooklyn Nets vs Oklahoma City Thunder | Pontos do
    # jogador (incluindo prorrogação)" (30/11, print do Track): "32+" = Over 31.5 (o leitor geral lia "Under 2")
    if (m := re.search(r"(?:^|\|)\s*\W{0,3}([A-ZÀ-Ú][\wÀ-ú'’.-]+(?:\s+[A-ZÀ-Ú][\wÀ-ú'’.-]+){1,3})\s+(\d{1,3})\s*\+[^|]{0,4}\|"
                           r"[^|]*?\bvs\.?\s[^|]*\|[^|]{0,6}\b([a-zà-ú ]{3,25}?)\s+do\s+jogador", ocr or "", re.I)) and \
            re.search(r"pontos|rebotes|assist|cestas|bloqueios|roubos|triplos", m.group(3), re.I) and \
            (stat := _stat_de(m.group(3).lower())):  # só basquete (no futebol "chutes ao gol" já é lido certo como SOT)
        tip.update(tipo="jogador", jogador=m.group(1), candidatos=[m.group(1)], stat=stat, lado="over",
                   linha=int(m.group(2)) - 0.5, periodo="ft", esporte=tip.get("esporte") or "basketball")
    for x in [tip, *(tip.get("pernas") or [])]:
        if isinstance(x, dict) and isinstance(x.get("times"), list):
            x["times"] = [_ESPORTE_NO_NOME.sub("", n).strip() if isinstance(n, str) and _ESPORTE_NO_NOME.sub("", n).strip() else n
                          for n in x["times"]]
    # Chimpa "👌 Total de gols do Real Madrid: Under 0,5" = gols DO TIME (09/12 Chimpa 29062 virou total do jogo e o aviso da
    # Ivibet pegou o total do jogo @12)
    if isinstance(tip, dict) and tip.get("tipo") in ("total", "jogador") and len(tip.get("times") or []) == 2 and (m := re.search(
            r"Total de (?:gols|pontos|golos)\s+d[oae]s?\s+([^:\n|]{2,60}?)(?:\s*:|\s*\(?com prorroga[cç][aã]o\)?\s*:?)\s*"
            r"(Over|Under|Mais de|Menos de|Acima de|Abaixo de)\s*(\d+(?:[.,]\d+)?)",  # 19/12 "do Linz com prorrogação Menos de 34.5"
            texto or "", re.I)):
        donos = [x for x in tip["times"] if _time_citado(m.group(1), [x])]
        if len(donos) == 1:
            tip.update(tipo="time_total", time=donos[0], linha=_num(m.group(3)),
                       lado="over" if m.group(2).lower() in ("over", "mais de", "acima de") else "under")
            for k in ("jogador", "candidatos", "stat"):
                tip.pop(k, None)
    tudo = f"{texto or ''} | {ocr or ''}"
    tudo_ = " ".join(tudo.split())
    # 13/12 (dono: "leu errado", Lemos 33535 Velvet "ODDS TURBINADAS"): criar aposta com "O Mais de 2,5 -1- Total de Gols |
    # O Menos de 4,5 - Total cartões | O Mais de 8,5 - Total de escanteios" virava só "Escanteios Over 2.5" -> combo
    if isinstance(tip, dict) and tip.get("tipo") != "combo" and len(tip.get("times") or []) != 2 and \
            (j := re.search(r"\|\s*([A-ZÀ-Ú][A-ZÀ-Ú .'-]{1,40}?)\s+X\s+([A-ZÀ-Ú][A-ZÀ-Ú .'-]{1,40}?)\s*\|\s*O (?:mais|menos) de", ocr or "", re.I)):
        tip["times_ocr"] = [j.group(1).strip().title(), j.group(2).strip().title()]
    if isinstance(tip, dict) and len(tip.get("times") or tip.get("times_ocr") or []) == 2 and tip.get("tipo") != "combo":
        sels = []
        for m in re.finditer(r"\b(mais|menos) de (\d+(?:[.,]\d+)?)\s*(?:-\s*\d\s*)?-?\s*total (?:de )?(gols|golos|cart[oõ]es|escanteios|cantos)\b",
                             ocr or "", re.I):
            sel_ = (m.group(1).lower(), _num(m.group(2)), {"gols": "total", "golos": "total", "cantos": "escanteios",
                                                         "escanteios": "escanteios"}.get(m.group(3).lower(), "cartoes"))
            if sel_ not in sels:
                sels.append(sel_)
        if len({x[2] for x in sels}) == len(sels) >= 2:
            tip["times"] = tip.get("times") if len(tip.get("times") or []) == 2 else tip["times_ocr"]
            base = {"esporte": "soccer", "times": tip["times"], "periodo": "ft"}
            for k in ("lado", "linha", "time", "jogador", "candidatos", "stat", "handicap"):
                tip.pop(k, None)
            tip.update(tipo="combo", esporte="soccer", periodo="ft",
                       pernas=[dict(base, tipo=t_, lado="over" if l_ == "mais" else "under", linha=n_) for l_, n_, t_ in sels])
    if isinstance(tip, dict):
        tip.pop("times_ocr", None)
    # 09/12 (Lemos 29175, 99play) "Ambas equipes 4+ escanteios cada uma: Sim" = CADA time com 4+ escanteios (virava total
    # do jogo Over 3.5) -> combo: escanteios do time A Over 3.5 + do time B Over 3.5
    if isinstance(tip, dict) and re.search(r"ambas (?:as )?equipes\s+\d+\s*\+", tudo_, re.I) and \
            (not tip.get("times") or any(re.search(r"cada uma|ambas|^sim$|^n[aã]o$", x or "", re.I) for x in tip["times"])) and \
            (j := re.search(r"([A-ZÀ-Ú][^|\n⏰🎯💰]{1,40}?)\s+(?:x|vs\.?)\s+([A-ZÀ-Ú][^|\n⏰🎯💰]{1,40}?)\s*(?:[⏰🎯💰|\n]|$)", texto or "")):
        tip["times"] = [j.group(1).strip(), j.group(2).strip()]  # os times vinham da linha do mercado
    if isinstance(tip, dict) and len(tip.get("times") or []) == 2 and (m := re.search(
            r"ambas (?:as )?equipes\s+(\d+)\s*\+\s*(escanteios|cantos|cart[õo]es|gols)\s+cada\s+uma\W{0,3}\s*(sim|n[aã]o)?", tudo_, re.I)):
        # "Não" (Oca 11580/14298: a seleção vem solta, "Cartões: Não", "- Não") = pelo menos um NÃO chega: não sei conferir
        nao = (m.group(3) or "").lower().startswith("n") or re.search(r"(?:[:\-–]\s*|^|\s)n[aã]o\b", texto or "", re.I | re.M)
        if not nao:
            n = int(m.group(1))
            st = {"escanteios": "escanteios", "cantos": "escanteios", "gols": "time_total"}.get(m.group(2).lower(), "cartoes")
            base = {"esporte": "soccer", "times": tip["times"], "periodo": tip.get("periodo") or "ft"}
            pernas = [dict(base, tipo=st, time=x, lado="over", linha=n - 0.5) for x in tip["times"]]
            for k in ("time", "lado", "linha", "jogador", "candidatos", "stat", "sim"):
                tip.pop(k, None)
            tip.update(tipo="combo", pernas=pernas, esporte="soccer", periodo="ft")
        else:
            tip.update(tipo=None)  # "Não": não sei conferir com certeza -> não lida
    # 10/12 (Lemos 29615, Betaro/Velvet) "1 - Total de Gols | Getafe" = gols do TIME 1 (virava total do jogo)
    if isinstance(tip, dict) and tip.get("tipo") == "total" and len(tip.get("times") or []) == 2 and \
            (m := re.search(r"(?:^|\|)\s*([12])\s*-\s*total\s*de\s*gols\s*(?:\||$)", f"{texto or ''} | {ocr or ''}", re.I | re.M)):
        tip.update(tipo="time_total", time=tip["times"][int(m.group(1)) - 1])
    # 10/12 (2ª leitura achou; dono: "como pode voce errar isso?") gols/escanteios DO TIME escritos com o nome do time:
    # br365/99play "Atalanta - Total de Gols | Mais de 1,5" (Lemos 29494, Padovan 29724); 99play "1º tempo - Real Sociedad
    # total | Mais de 0,5" (Padovan 29830); Stake "1º tempo - Benfica Lisboa escanteios exatos | 4+" (Padovan 29838)
    if isinstance(tip, dict) and tip.get("tipo") in ("total", "escanteios") and not tip.get("time") and \
            len(tip.get("times") or []) == 2:
        tudo2 = f"{texto or ''} | {ocr or ''}"
        if tip["tipo"] == "total":
            m = re.search(r"(?:^|\||\d\s)\s*([A-Za-zÀ-ú][\wÀ-ú.' -]{1,40}?)\s*-\s*total de gols\s*(?:\||mais|menos|$)", tudo2, re.I | re.M) \
                or re.search(r"tempo\s*-\s*([A-Za-zÀ-ú][\wÀ-ú.' -]{1,40}?)\s+total\s*(?:\||mais|menos)", tudo2, re.I)
        else:
            m = re.search(r"(?:tempo\s*-\s*)?([A-Za-zÀ-ú][\wÀ-ú.' -]{1,40}?)\s+escanteios exatos", tudo2, re.I)
        if m and not re.fullmatch(r"\s*\d+\s*", m.group(1)):
            donos = [x for x in tip["times"] if _time_citado(m.group(1), [x])]
            if len(donos) == 1:
                tip.update(tipo="time_total" if tip["tipo"] == "total" else tip["tipo"], time=donos[0])
    # 10/12 (Cac fut, Asyut x ZED) "Gols do time par ou ímpar | Asyut Petroleum par" / "Total de gols par ou ímpar: Ímpar"
    if isinstance(tip, dict) and len(tip.get("times") or []) == 2 and \
            re.search(r"par\s*(?:ou|/)\s*[ií]mpar", f"{texto or ''} {ocr or ''}", re.I):
        tudo3 = re.sub(r"par\s*(?:ou|/)\s*[ií]mpar", " MERCADO ", f"{texto or ''} | {ocr or ''}", flags=re.I)
        sel = re.search(r"(?:^|\||\n|:)\s*([A-Za-zÀ-ú][\wÀ-ú.' -]{1,40}?)\s*[-:]?\s+(par|[ií]mpar)\s*(?:\||\n|$|@|\d)", tudo3, re.I | re.M) \
            or re.search(r"(?:^|\||\n|:)\s*()(par|[ií]mpar)\s*(?:\||\n|$|@|\d)", tudo3, re.I | re.M)
        do_time = re.search(r"gols do time|time par", tudo3, re.I)
        nome_ = (sel.group(1) if sel else "").strip()
        dono = _time_citado(nome_, tip["times"]) if nome_ else None
        generico = re.fullmatch(r"(?i)(?:(?:total|total de gols|gols|resultado)\s*)?(?:mercado)?", nome_)
        if sel and (dono or (generico and not do_time)):
            for k_ in ("lado", "linha", "jogador", "candidatos", "stat", "sim", "handicap", "pernas"):
                tip.pop(k_, None)
            tip.update(tipo="par_impar", par=sel.group(2).lower() == "par", time=dono)
    # 10/12 (Lemos 29867) "Kopenhagen x Lugano +9.0 Cantos" = Over 9 (o print da Oddsturbo mostra "Mais de | Menos de" e
    # virava Under): no Lemos o sinal da legenda é o lado (+ = mais, - = menos), sem time escrito antes da linha
    if isinstance(tip, dict) and tip.get("tipo") in ("escanteios", "cartoes") and not tip.get("time") and \
            (m := re.search(r"(?:^|\s)([+-])\s*(\d+(?:[.,]\d+)?)\s*(?:cantos|corners|cards|cart)", texto or "", re.I)) and \
            tip.get("linha") is not None and abs(_num(m.group(2)) - tip["linha"]) < 1e-9:
        tip["lado"] = "over" if m.group(1) == "+" else "under"
    # 10/12 (Lemos 29615) o OCR leu o "1,50" do bilhete como "1,90": a odd da legenda ("@1,5") que bate com
    # ganhos potenciais ÷ aposta do print vale mais que a do OCR
    if isinstance(tip, dict) and tip.get("odd") and (ml := re.search(r"@\s*(\d+(?:[.,]\d+)?)", texto or "")) and \
            (ma := re.search(r"aposta\W{0,3}R\$\s*([\d.]+,\d{2})", tudo, re.I)) and \
            (mg := re.search(r"ganhos potenciais\W{0,3}R\$\s*([\d.]+,\d{2})()", tudo, re.I)  # 10/12 (Lemos 29860): o valor DEPOIS
             or re.search(r"()R\$\s*([\d.]+,\d{2})\s*\|\s*ganhos potenciais", tudo, re.I)):  # do rótulo vem antes ("R$ 50,00 | Ganhos" era a aposta)
        leg, ap_ = _num(ml.group(1)), _num(ma.group(1).replace(".", ""))
        gan = _num((mg.group(1) or mg.group(2)).replace(".", ""))
        if ap_ and abs(gan / ap_ - leg) < 0.011 and abs(tip["odd"] - leg) > 0.011:
            tip["odd"] = leg
    # 10/12 (Chimpa 29590, achado pela 2ª leitura) "🎮 Dota 2 - DreamLeague — Yandex x 1W 👌 Vencedor: 1W 📌 ...": time que
    # começa com número ("1W") não virava time e o vencedor pegava o resto da mensagem
    if isinstance(tip, dict) and tip.get("tipo") == "vencedor" and not tip.get("times") and \
            (j := re.search(r"—\s*([^—👌\n|]+?)\s+x\s+([^—👌\n|]+?)\s*👌", texto or "")) and \
            (v := re.search(r"vencedor\s*:\s*([^📌\n|]+?)\s*📌", texto or "", re.I)):
        times = [j.group(1).strip(), j.group(2).strip()]
        quem = next((x for x in times if x.lower() == v.group(1).strip().lower()), None) or _time_citado(v.group(1), times)
        if quem:
            tip.update(times=times, time=quem)
            if re.match(r"\s*🎮", texto or ""):
                tip["esporte"] = "esports"
    # 10/12 (Chimpa 29567, achado pela 2ª leitura) tênis "Handicap de games: Dlimi -2,5" lido como handicap (de SETS
    # até 2.5 na conferência) -> handicap de games
    if isinstance(tip, dict) and tip.get("tipo") == "handicap" and tip.get("esporte") == "tennis" and \
            re.search(r"handicap de (?:games|jogos)|games handicap", tudo_, re.I) and not re.search(r"handicap de sets", tudo_, re.I):
        tip["tipo"] = "handicap_games"
    # 10/12 (Envios 29523, achado pela 2ª leitura) CopaWin "Mais/Menos Cartões - Omonia vs Celtic": o time logo depois do
    # "-" é o 1º do JOGO, não o dono da linha -> total do jogo (virava "Cartões – Omonia")
    if isinstance(tip, dict) and tip.get("tipo") in ("cartoes", "escanteios") and tip.get("time") and \
            (m := re.search(r"mais\s*/\s*menos\s+(?:cart[õo]es|escanteios|cantos)\s*-\s*([^|]+?)\s+(?:vs\.?|x)\s+", tudo_, re.I)) and \
            _time_citado(m.group(1), [tip["time"]]) and not re.search(
                r"(?:cart[õo]es|escanteios|cantos)\s+(?:d[oa]\s+)?" + re.escape(tip["time"]), tudo_.replace(m.group(0), " "), re.I):
        tip.pop("time", None)
    # 09/12 (Padovan 29276/29277, achado pela 2ª leitura) "Mais de 2.5 gols e Sim" / "Mais de 2.5 + Sim" (Combinada do
    # mesmo jogo) = total de gols + AMBAS MARCAM (virava só o total) -> combo
    if isinstance(tip, dict) and tip.get("tipo") == "total" and len(tip.get("times") or []) == 2 and (m := re.search(
            r"\b(mais|menos) de (\d+(?:[.,]\d+)?)(?: gols)?\s+(?:e|\+)\s+(sim|n[aã]o)\b", tudo_, re.I)) and \
            _num(m.group(2)) == tip.get("linha") and (m.group(1).lower() == "mais") == (tip.get("lado") == "over"):
        base = {"esporte": "soccer", "times": tip["times"], "periodo": tip.get("periodo") or "ft"}
        pernas = [dict(base, tipo="total", lado=tip["lado"], linha=tip["linha"]),
                  dict(base, tipo="ambas", sim=m.group(3).lower() == "sim")]
        for k in ("lado", "linha", "sim"):
            tip.pop(k, None)
        tip.update(tipo="combo", pernas=pernas, esporte="soccer", periodo=base["periodo"])
    # 09/12 Betaro/Velvetspin "Pagamento Antecipado com 1 Gol" (dono): o time faz o 1º gol = paga; senão vale o 1x2.
    # Time: o citado antes do mercado ("Liverpool Pagamento Antecipado...") ou a seleção "1"/"2" do bilhete
    if isinstance(tip, dict) and len(tip.get("times") or []) != 2 and re.search(r"pagamento antecipado com 1 gol", tudo_, re.I) and \
            (j := re.search(r"([A-ZÀ-Ú][^|]{1,40}?)\s+vs\.?\s+([A-ZÀ-Ú][^|]{1,40}?)\s*(?:x\s*)?\|", ocr or "")):
        tip["times"] = [j.group(1).strip(), j.group(2).strip()]
    if isinstance(tip, dict) and len(tip.get("times") or []) == 2 and re.search(r"pagamento antecipado com 1 gol", tudo_, re.I):
        dono = None
        if m := re.search(r"(?:^|[^\wÀ-ú])([A-ZÀ-Ú][\wÀ-ú.' -]{1,40}?)\s+pagamento antecipado", texto or "", re.I):
            dono = _time_citado(m.group(1).strip(), tip["times"])
        if not dono and (m := re.search(r"pagamento antecipado com 1 gol[^|]{0,15}\|\s*([12X])\b", ocr or "", re.I)):
            dono = {"1": tip["times"][0], "2": tip["times"][1]}.get(m.group(1).upper())
        for k in ("lado", "linha", "jogador", "candidatos", "stat", "sim", "pernas", "handicap"):
            tip.pop(k, None)
        tip.update(tipo="pag_antecipado" if dono else None, time=dono, esporte="soccer", periodo="ft")
    return tip


def _entender_bruto(texto, ocr=""):
    """Tip -> dict com o que é preciso para conferir. O botão azul do print (1win) é SEMPRE a odd da aposta."""
    # nomes que a 1win traduz ao pé da letra (07/11 Oca 9875 "Avante, Eagles! total" = Go Ahead Eagles; virou time "Avante")
    for de, para in TRADUCOES_1WIN:
        texto = re.sub(de, para, texto or "", flags=re.I)
        ocr = re.sub(de, para, ocr or "", flags=re.I)
    odd_overtime = None
    if "overtimemarkets" in (texto or "").lower() and ocr:
        # bilhete da Overtime: "Sucesso | Grayson Allen | Pontos | Mais de 26.5 | ... | Cota total: Pago: Pagamento: |
        # 35.00 USDC 73.43 USDC" -> "Grayson Allen Pontos Mais de 26.5" (a cota sai sem vírgula: odd = pagamento/pago)
        if p := re.search(r"Pago:?\s*\|?\s*Pagamento:?\s*\|?\s*(\d+[.,]\d{2})\s*USDC\s*\|?\s*(\d+[.,]\d{2})\s*USDC", ocr):
            if _num(p.group(1)) > 0 and 1.01 <= _num(p.group(2)) / _num(p.group(1)) <= 50:
                odd_overtime = round(_num(p.group(2)) / _num(p.group(1)), 2)
        if m := re.search(r"\|\s*([A-Z][\w.'-]+(?: [A-Z][\w.'-]+){1,3})\s*\|\s*([A-Za-zÀ-ú ]{3,30}?)\s*\|\s*"
                          r"((?:Mais|Menos) de \d+(?:[.,]\d+)?)", ocr):
            ocr = f"{m.group(1)} {m.group(2)} {m.group(3)}"
    if ocr:
        # 99play: propaganda "GANHO EXTRA : Adicione mais 1 evento(s) com odd minima de 1,35 para alcançar 2% na SUPER
        # MÚLTIPLA" não é a aposta (06/11 Oca 9206 "Graves menos 4,5" virou "Rebotes Over 1")
        ocr = re.sub(r"ganho extra.{0,200}?m[uú]ltipla|adicione mais \d+\s*evento\(?s?\)?[^|]{0,120}", " ", ocr, flags=re.I | re.S)
        # odd turbinada "1,47 » 1,70" (o OCR lê "+47 » 1,70"): fica só a nova (06/11 Oca 8982 "Thunder vence" virou Over 47)
        ocr = re.sub(r"[+]?\d{0,2}[.,]?\d{1,2}\s*[»›→⇒➜]+\s*(\d{1,2}[.,]\d{2})", r"\1", ocr)
        # Bingo em Casa, odd turbinada em colunas: "Marcador a qualquer momento | 2.25 | 3.58 | R$151.55" = vale a nova
        # (29/11 Lemos 22534 Haaland e 22560 Doncic: ficava a antiga)
        if re.search(r"bingo\s*em\s*casa|bingoemcasa", f"{texto or ''} {ocr}", re.I):
            ocr = re.sub(r"(?<![\d.,])(\d{1,3}[.,]\d{2})\s*\|\s*(\d{1,3}[.,]\d{2})(?=\s*\|\s*R\$)",
                         lambda m: m.group(2) if _num(m.group(1)) < _num(m.group(2)) < 1.8 * _num(m.group(1)) else m.group(0),
                         ocr)
        # nome grudado na linha "N+" ("Luka Doncic35+", 29/11 Lemos 22560): separa; senão vira o jogador "Luka Doncic35"
        ocr = re.sub(r"(?<=[a-zà-ú]{2})(?=\d{1,3}\s*\+)", " ", ocr)
        # Stake: o "x" de fechar do bilhete solto entre o jogador e a 2ª leitura ("Abaixo 1.5 Roubos 1,82 | Bam Adebayo |
        # x | Miami Heat - Milwaukee Bucks") virava o jogo "Bam Adebayo x Miami Heat" (18/11 SolciaNBA 16563/16606)
        if re.search(r"(?:Abaixo|Acima)\s+\d+[.,]5\b", ocr):
            ocr = re.sub(r"\|\s*[xX×]\s*\|(?=\s*[A-ZÀ-Ú][^|]{2,40}?\s-\s)", "|", ocr)
            # mercado quebrado em 2 linhas: "Abaixo 16.5 Pontos + Assistências + 1,94 | Rebotes" = Pts+Ast+Reb (14/11
            # SolciaNBA 14035 Claxton e 15/11 15319 Okongwu: o leitor via só Pontos + Assistências)
            ocr = re.sub(r"(\+)\s*(\d{1,2}[.,]\d{2})\s*\|\s*(Rebotes|Assist[eêé]ncias|Pontos)\b", r"\1 \3 \2", ocr)
    tip = _entender(texto, ocr)
    # Stake: a seleção vem em cima, antes do mercado ("@; Cincinnati Bengals 433 1,73A | Vencedor (incluindo prorr... |
    # © Washington Commanders | Cincinnati Bengals"); o leitor pegava o 1º time do jogo (23/11 2%:18815)
    if tip.get("tipo") == "vencedor" and tip.get("casa") == "Stake" and len(tip.get("times") or []) == 2 and ocr and             (sel := re.search(r"([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s+(?:\S{1,4}\s+)?\d,\d{2}\s*A?\s*\|\s*Vencedor", ocr)):
        nomes = [x for x in tip["times"] if _parecido(sel.group(1), x) >= 0.75 or _norm(sel.group(1)).endswith(_norm(x).split()[-1])]
        if len(nomes) == 1 and nomes[0] != tip.get("time"):
            tip["time"] = nomes[0]
    # BC.Game: cupom sem legenda ("© Total - 1 | RÁPIDA ... Aposta total 22.98 | GANHO POTENCIAL") é comprovante: o "Total - 1"
    # do cabeçalho virava "Total Under 1 @22.98" (24/11 Envios 19462)
    if ocr and not (texto or "").strip() and re.search(r"bc\.game", ocr, re.I) and \
            re.search(r"aposta total", ocr, re.I) and re.search(r"ganho potencial", ocr, re.I) and tip.get("unidades") is None:
        tip.pop("tipo", None)
    # BC.Game, cartão da aposta turbinada: "Dallas Mavericks | 1x2 | @ Denver Nuggets vs Dallas Mave Amanhã, 00:00" (o 2º time
    # vem cortado) -> o jogo (24/11 Envios 19463 ficou sem jogo)
    if tip.get("casa") == "BC.Game" and tip.get("tipo") == "vencedor" and tip.get("time") and not tip.get("times") and \
            (jg := re.search(r"([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s+vs\.?\s+([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\W{0,3}\s+(?:Amanh[ãa]|Hoje)\b", ocr or "")):
        a, b = jg.group(1).strip(), jg.group(2).strip()
        meu = next((i for i, x in enumerate((a, b)) if _norm(tip["time"]).startswith(_norm(x))), None)
        if meu is not None:
            nome = tip["time"].title() if tip["time"].islower() else tip["time"]
            tip["times"] = [nome, b] if meu == 0 else [a, nome]
            tip["time"] = nome
            if not tip.get("esporte") and any(_parecido(x, t) >= 0.8 for x in tip["times"] for t in NBA_TIMES):
                tip["esporte"] = "basketball"
    # cabeçalho "Builder BoosT" da Campeonbet não é jogador (29/11 TP Props 22620)
    if tip.get("tipo") == "jogador" and re.search(r"boost", tip.get("jogador") or "", re.I):
        tip.pop("tipo", None)
    # rótulo do bilhete da CopaWin não é jogador (23/11 Envios 18995)
    if tip.get("tipo") == "jogador" and _norm(tip.get("jogador") or "") == "retorno potencial":
        tip.pop("tipo", None)
    if odd_overtime:
        tip["odd"] = odd_overtime
    # Kalshi/Polymarket de jogador: leitor próprio (08/11 SolciaNBA: Polymarket "Yes" virava Under, "Pts + Reb + Ast"
    # virava Pts + Reb, "Yes - Jalen Smith" (duplo-duplo) não era lido, times "SAC Kings Pontos")
    if tip.get("casa") in ("Kalshi", "Polymarket") and ocr and (prev := _ler_previsao(ocr, tip["casa"])) is not None:
        if prev.get("tipo") is None:
            tip.update(tipo=None, jogador=None, lado=None, linha=None)
        else:
            tip.update(prev)
    # Kalshi "15+" com o lado NÃO (08/11 SolciaNBA 10900 "Kalshi / 1u / @1.852 Min. @1.818 (54c)": print "YES 47¢" ->
    # 54¢ é o NÃO = menos de 14,5; virou Over). O preço da tip (¢ ou 1/odd) longe do preço do SIM no print = NÃO
    if tip.get("casa") == "Kalshi" and tip.get("tipo") == "jogador" and tip.get("lado") == "over" and \
            tip.get("stat") not in ("DD", "TD"):
        lado_no = re.search(r"op_order_side=no\b", f"{texto or ''} {ocr or ''}")
        sim = re.search(r"\bYES\s*(\d{1,2})\s*[¢c]", ocr or "", re.I)
        preco = re.search(r"\((\d{1,2})\s*[¢c]\)", texto or "")
        preco = int(preco.group(1)) if preco else round(100 / tip["odd"]) if tip.get("odd") else None
        if lado_no or (sim and preco and abs(int(sim.group(1)) - preco) >= 3 and abs(100 - int(sim.group(1)) - preco) <= 3):
            tip["lado"] = "under"
    if tip.get("candidatos"):  # "Dollars" (botão da Kalshi) não é jogador
        tip["candidatos"] = [c for c in tip["candidatos"] if _norm(c) not in ("dollars", "dolares")] or tip["candidatos"]
    # linha do texto errada, a do bilhete certa: Lemos "Kuminga -5.5 Assists" + print da Cloudbet "U 2.5 | 2.25 | Kuminga,
    # Jonathan - Total de assistências" (02/11: ficou Under 5.5 e não viu que era a mesma aposta do Lucxs, Under 2.5)
    if tip.get("tipo") == "jogador" and tip.get("linha") is not None and ocr:
        vistas = {(("over" if l == "O" else "under"), _num(n), s) for l, n, nome, s in
                  re.findall(r"\b([OU]) ?(\d+[.,]5)\s*\|\s*\W{0,3}\s*\d+[.,]\d+\s*\|\s*([^|]+?)\s*-\s*Total de ([^|]+)", ocr)
                  if _norm(tip["jogador"]).split()[-1] in _norm(nome).split()}
        vistas = {(l, n) for l, n, s in vistas
                  if next((k for p, k in STATS_JOGADOR if re.search(p, _norm(s))), None) == tip.get("stat")}
        if len(vistas) == 1 and (v := vistas.pop())[0] == tip.get("lado") and v[1] != tip["linha"]:
            tip["linha"] = v[1]
    # 99play "Criar Aposta": "Liverpool total de impedimentos | Mais de 1,5 | Arsenal total de impedimentos | Menos de 2,5"
    # = UMA aposta com as duas seleções (01/11: só a 1ª entrou e deu green; a do Arsenal perdeu)
    if tip.get("tipo") == "estat_time" and tip.get("times") and ocr:
        sels = list(dict.fromkeys(re.findall(r"([A-ZÀ-Ú][\wÀ-ú .'-]{2,30}?) total de ([a-zà-ú ]{4,30}?)\s*\|\s*((?:Mais|Menos) de \d+(?:[.,]\d+)?)", ocr)))
        if len(sels) >= 2:
            pernas = []
            for time_sel, stat, linha in sels:
                p = _estat_do_time(f"{time_sel} total de {stat} {linha}", tip)
                if not p or p.get("tipo") != "estat_time" or not p.get("time"):
                    return dict(tip, tipo=None)  # alguma seleção não entendida: não registra pela metade
                pernas.append(dict(p, times=tip["times"], esporte="soccer"))
            tip = dict(tip, tipo="combo", pernas=pernas)
    # vôlei/tênis "1st set - total pontos Mais de 45.5": é o total DO SET, não do jogo (01/11: liquidou pelos sets 1 x 3)
    if tip.get("tipo") in ("total", "time_total", "handicap", "vencedor") and \
            (m := re.search(r"\b(?:([1-5])\s*(?:st|nd|rd|th|[ºo°])?|primeiro|segundo|terceiro)\s*set\b",
                            _norm(f"{texto or ''} {ocr or ''}"))) and \
            (tip.get("esporte") in ("volleyball", "tennis") or re.search(r"volei|volleyball|tenis|tennis", _norm(texto or ""))):
        n = m.group(1) or {"primeiro": "1", "segundo": "2", "terceiro": "3"}[re.search(r"primeiro|segundo|terceiro", m.group(0)).group(0)]
        tip["set"] = int(n)
    botoes = list(dict.fromkeys(_num(o) for o in re.findall(r"ODD_BOTAO (\d+\.\d+)", ocr or "")))
    if botoes:  # (múltipla: o botão da odd total é o maior; simples: o de cima)
        tip["odd"] = max(botoes) if tip.get("tipo") == "combo" else botoes[0]
        # o OCR troca dígitos parecidos no botão (06/11 Oca 8220: botão "5.7" lido "9.70", texto "@ 5,70"): se a odd do
        # texto só difere do botão num dígito desses, o botão é o do texto
        if (mt := re.search(r"@\s*(\d+[.,]\d+)", texto or "")) and (o_txt := _num(mt.group(1))) != tip["odd"]:
            a, b = f"{o_txt:.2f}", f"{tip['odd']:.2f}"
            trocas = [(x, y) for x, y in zip(a, b) if x != y]
            if len(a) == len(b) and len(trocas) == 1 and set(trocas[0]) in ({"5", "9"}, {"6", "8"}, {"3", "8"},
                                                                         {"1", "7"}, {"0", "8"}, {"5", "6"}):
                tip["odd"] = o_txt
    # e-sports ("🎮 Invictus Gaming vence o mapa 1 E-sports"): nenhuma fonte do bot cobre -> vai como pendência para
    # você ~3 h depois do início (03/11 Oca 6549 ficou "Vencedor" do jogo inteiro e nunca ia fechar)
    # ("futamina.com/esportes" não é e-sports: a Futamina tem leitor próprio, _bilhete_futamina, desde 11/11)
    if re.search(r"\be-?sports?\b|🎮|\b(?:lol|cs2?|csgo|dota|valorant)\b", f"{texto or ''} {ocr or ''}", re.I):
        tip["esporte"] = "esports"
        if mapa := re.search(r"\bmapa\s*(\d)|\bmap\s*(\d)", f"{texto or ''} {ocr or ''}", re.I):
            tip["mapa"] = int(mapa.group(1) or mapa.group(2))
    # 09/12 Padovan 29008 "Castellón receber mais cartões" + print "Cartões 1×2 | Castellon": o "Adicione mais 1 evento" do
    # print virava "Over 1". Mercado de quem leva MAIS, sem linha escrita na tip -> é o 1x2
    if tip.get("tipo") in ("cartoes", "escanteios") and tip.get("linha") is not None and \
            re.search(r"receber?\s+mais\s+(?:cart|escanteio)|(?:cart[aãoõ]+e?s?|escanteios?)\s*1\s*[x×]\s*2", f"{texto or ''} {ocr or ''}", re.I) and \
            not re.search(r"\b(?:mais|menos|over|under|acima|abaixo)\s+(?:de\s+)?\d", texto or "", re.I):
        tip.update(linha=None, lado=None)
    if tip.get("times") and (tip.get("tipo") in ("cartoes", "escanteios") and tip.get("linha") is None or
                             tip.get("tipo") in (None, "chance_dupla") and re.search(r"cart[aãoõ]|escanteio", f"{texto or ''} {ocr or ''}", re.I)):
        tip = _um_x_dois(tip, texto, ocr)
    # linha impossível de cartões/escanteios = o OCR grudou a odd na linha (05/11 Lemos 8322 "Acima 18, | ODD 1.80 |
    # De 1.5" virou Over 18): vale a linha do texto; sem ela, não registra
    if tip.get("tipo") in ("cartoes", "escanteios") and tip.get("linha") is not None and \
            tip["linha"] > (25 if tip["tipo"] == "escanteios" else 12) / (2 if tip.get("time") else 1):
        so_texto = _entender(texto, "") if texto else {}
        if so_texto.get("tipo") == tip["tipo"] and so_texto.get("linha") is not None and so_texto.get("lado"):
            tip.update(lado=so_texto["lado"], linha=so_texto["linha"])
        elif m := re.search(r"\bDe\s+(\d{1,2}[.,]5)\b", ocr or ""):
            tip["linha"] = _num(m.group(1))
        else:
            tip["linha"] = None
    # 99play "Cartões 1x2 | Borussia Dortmund | ... +10 +50 +100": o "+100" dos botões de valor virava a linha e o 1x2
    # nem era tentado (29/11 Lemos 22555 ficou "Cartões" sem linha); com a linha já descartada acima, tenta de novo
    if tip.get("times") and tip.get("tipo") in ("cartoes", "escanteios") and tip.get("linha") is None:
        tip = _um_x_dois(tip, texto, ocr)
    # beisebol (04/11 Envios 6690 KBO "Innings 1 a 5 - total" virou "gols" do jogo inteiro)
    tudo = f"{texto or ''} {ocr or ''}"
    if tip.get("tipo") and re.search(r"/baseball/|beisebol|baseball|\binnings?\b|\bentradas?\b", tudo, re.I) and \
            tip.get("esporte") in (None, "baseball"):
        tip["esporte"] = "baseball"
        if re.search(r"innings?\s*1\s*(?:a|-|–|to)\s*5|(?:first|1st|primeiros?)\s*5\s*(?:innings|entradas)|\bF5\b", tudo, re.I):
            tip["periodo"] = "5inn"
    # Chimpa Sniper: "🎯 PASSOU O FILTRO — NBA · Ivica Zubac Indiana Pacers @ Memphis Grizzlies Rebotes · Under 8,5 odd @1.98 ·
    # fair @1.7747 · EV +11.6% · stake 1.8u · Stake" (04/11 7486 virou jogador "O FILTRO" com 11.6u = o EV)
    # (06/11 9067 "Bolas de 3" — o "3" não passava — virou jogador "O FILTRO" com 18.5u = o EV; 8994 "— ? · Kyle Kuzma
    # Rebotes + Assistências" vem sem liga e sem times)
    stats_chimpa = {"rebotes": "REB", "pontos": "PTS", "assistências": "AST", "assistencias": "AST", "cestas de 3": "3PM",
                    "bolas de 3": "3PM", "arremessos de 3": "3PM", "roubadas de bola": "STL", "roubos de bola": "STL",
                    "roubos": "STL", "tocos": "BLK", "pontos + rebotes + assistências": "PRA", "pontos + rebotes": "PR",
                    "pontos + assistências": "PA", "rebotes + assistências": "RA", "assistências + rebotes": "RA",
                    # NHL (07/11 9972 "NHL · Claude Giroux Utah Mammoth @ Ottawa Senators Chutes ao gol · Under 1,5" virou
                    # jogador "O FILTRO" com 11.2u = o EV)
                    "chutes ao gol": "SOG", "chutes no gol": "SOG", "gols": "G", "defesas": "SV"}
    alt_stats = "|".join(re.escape(s).replace(r"\ ", r"\s*") for s in sorted(stats_chimpa, key=len, reverse=True))
    if (sn := re.search(r"PASSOU O FILTRO\s*[—-](?P<liga>[^·]*)·\s*(?P<jog>.+?)(?:\s+(?P<t1>" + "|".join(NBA_TIMES) + r")\s*@\s*(?P<t2>" +
                        "|".join(NBA_TIMES) + r"))?\s+(?P<stat>" + alt_stats + r")\s*·\s*(?P<lado>under|over|menos de|mais de)\s*"
                        r"(?P<linha>\d+(?:[.,]\d+)?)\s*odd\s*@\s*(?P<odd>\d+(?:[.,]\d+)?)"
                        r".*?stake\s*(?P<u>\d+(?:[.,]\d+)?)\s*u\b\s*·\s*(?P<casa>[\w.]+)", texto or "", re.I | re.S)):
        stat = next(v for s, v in stats_chimpa.items() if re.fullmatch(re.escape(s).replace(r"\ ", r"\s*"), sn["stat"].strip(), re.I))
        liga = sn["liga"].strip().upper()
        jog, times = sn["jog"].strip(), [sn["t1"], sn["t2"]] if sn["t1"] else None
        if not times and "@" in jog and "\n" in jog.split("@")[0]:
            # "Brayden Point\ntampa bay lightning @ minnesota wild": jogador numa linha, jogo na outra
            jog, jogo = jog.split("\n", 1)
            times = [" ".join(x.split()).title() for x in jogo.split("@", 1)]
            jog = jog.strip()
        if not times and "@" in jog:
            # outra liga: "Claude Giroux Utah Mammoth @ Ottawa Senators" -> o time de fora é o fim do pedaço antes do "@"
            # que aparece no link (slug "ottawa-senators-utah-mammoth")
            antes, t2 = (x.strip() for x in jog.split("@", 1))
            link = _norm(" ".join(re.findall(r"https?://\S+", texto or "")).replace("-", " "))
            pal = antes.split()
            for n in (3, 2, 1):  # o nome maior primeiro ("Tampa Bay Lightning", não "Bay Lightning")
                if len(pal) > n and _norm(" ".join(pal[-n:])) in link and _norm(t2) in link:
                    jog, times = " ".join(pal[:-n]), [" ".join(pal[-n:]), t2]
                    break
        tip = dict(tip, tipo="jogador", jogador=jog, candidatos=[jog], stat=stat,
                   lado="under" if sn["lado"].lower() in ("under", "menos de") else "over", linha=_num(sn["linha"]),
                   odd=_num(sn["odd"]), unidades=_num(sn["u"]), casa=CASAS.get(sn["casa"].lower(), sn["casa"]),
                   esporte={"NHL": "hockey", "NFL": "football"}.get(liga, "basketball"))
        if times:
            tip["times"] = times
        for k in ("time", "handicap", "periodo"):
            tip.pop(k, None)
        if sn["casa"].lower() == "casa":  # "· casa não identificada" -> a casa vem do link (cldbt = Cloudbet)
            tip["casa"] = "Cloudbet" if re.search(r"cldbt|cloudbet", texto or "", re.I) else None
    # print da Cloudbet de prop de jogador: "O 3.5 1.89 | RJ Barrett Total Assists" / "U 8.5 1.94 | Jarrett Allen - Total de
    # rebotes" (o OCR lê o "O" como "0": "03.5"). 04/11 Envios 6932/6941 e 2% 7535 viravam "Total de pontos".
    cb = re.search(r"(?:^|\|)\s*([OU0])\s?(\d{1,2}[.,]5)\s+(\d{1,2}[.,]\d{2})\s*\|\s*([A-Z][\w.'’-]+(?:,? [A-Z][\w.'’-]+){1,3})\s*-?\s*"
                   r"Total (?:de )?(Assists|assist[eê]ncias|Rebounds|rebotes|Points|pontos|3-Pointers Made|"
                   r"arremessos de 3 pontos convertidos|Steals|roubos de bola|roubadas de bola|Blocks|tocos|bloqueios)\b(?!\s*(?:,|&|\+|e\s|and\s))",
                   ocr or "")
    # só quando a leitura normal não achou jogador (5468/5977 "Points, Rebounds & Assists"; 7494 print com várias)
    if cb and tip.get("tipo") in (None, "total") and len(tip.get("times") or []) == 2:
        stat = {"assists": "AST", "assistências": "AST", "assistencias": "AST", "rebounds": "REB", "rebotes": "REB",
                "points": "PTS", "pontos": "PTS", "3-pointers made": "3PM", "arremessos de 3 pontos convertidos": "3PM",
                "steals": "STL", "roubos de bola": "STL", "roubadas de bola": "STL", "blocks": "BLK", "tocos": "BLK", "bloqueios": "BLK"}[cb.group(5).lower()]
        nome = cb.group(4)
        if "," in nome:  # "Mitchell, Donovan"
            nome = " ".join(reversed([x.strip() for x in nome.split(",", 1)]))
        for k in ("time", "handicap", "periodo"):
            tip.pop(k, None)
        tip.update(tipo="jogador", jogador=nome, candidatos=[nome], stat=stat, lado="under" if cb.group(1) == "U" else "over",
                   linha=_num(cb.group(2)), odd=_num(cb.group(3)), esporte=tip.get("esporte") or "basketball")
    elif cb and tip.get("tipo") == "jogador" and len(re.findall(r"Aposta m[aá]xima", ocr or "")) <= 3:
        # o PRINT manda (usuário, 05/11): mesmo jogador e mercado no bilhete da Cloudbet com outra linha/lado/odd
        # ("Holiday -3.5 Assists" + bilhete "U 4.5 1.90 | Jrue Holiday - Total de assistências") -> vale o bilhete
        nome = cb.group(4)
        if "," in nome:
            nome = " ".join(reversed([x.strip() for x in nome.split(",", 1)]))
        stat = {"assists": "AST", "assistências": "AST", "assistencias": "AST", "rebounds": "REB", "rebotes": "REB",
                "points": "PTS", "pontos": "PTS", "3-pointers made": "3PM", "arremessos de 3 pontos convertidos": "3PM",
                "steals": "STL", "roubos de bola": "STL", "roubadas de bola": "STL", "blocks": "BLK", "tocos": "BLK", "bloqueios": "BLK"}[cb.group(5).lower()]
        mesmo = _mesmo_nome(tip.get("jogador") or "", nome) or _norm(tip.get("jogador") or "") in _norm(nome).split()
        if mesmo and stat == tip.get("stat"):
            tip.update(jogador=nome, lado="under" if cb.group(1) == "U" else "over", linha=_num(cb.group(2)),
                       odd=_num(cb.group(3)))
    # Oca: "🏀 Tainan TSG GhostHawks 8.5" + print "Handicap (inc OT), Tainan TSG GhostHawks 8.5" = handicap do time
    # (sem sinal = positivo; 04/11 Oca 6783 ficou não lida)
    if not tip.get("tipo") and len(tip.get("times") or []) == 2 and re.search(r"\bhandicap\b", ocr or "", re.I) and \
            not re.search(r"\b(?:total|mais de|menos de|over|under|escanteio|cart[aã]o|cart[oõ]es|games|sets)\b", ocr or "", re.I) and \
            (m := re.match(r"\W*([A-Za-zÀ-ú][^\n\d]{1,50}?)\s+([+-]?\d+(?:[.,]5))\s*$", (texto or "").strip().split("\n")[0])):
        dono = _time_citado(m.group(1), tip["times"])
        if dono and _parecido(dono, m.group(1)) >= 0.9:
            tip.update(tipo="handicap", time=dono, handicap=_num(m.group(2)), periodo=tip.get("periodo") or "ft",
                       lado=None, linha=None)
    # "3 unidades" / "1 unidade" escrito por extenso (04/11 Envios 6740 ficou sem unidade)
    if tip.get("tipo") and tip.get("unidades") is None and \
            (m := re.search(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*unidades?\b", re.sub(r"https?://\S+", " ", texto or ""), re.I)):
        tip["unidades"] = _num(m.group(1))
    # Stake: "menos de 62.5 | Arkansas-Pine Bluff Golden Lions to..." = total de pontos DO TIME ("to..." = "total" cortado)
    # (03/11 Envios 6424 virou total do jogo)
    if tip.get("tipo") == "total" and len(tip.get("times") or []) == 2 and tip.get("casa") != "Futamina" and \
            (m := re.search(r"(?:^|\|)\s*([A-ZÀ-Ú][^|]{2,60}?)\s+to(?:tal)?\s*(?:\.{2,}|…|\||$)", ocr or "")):
        notas = [(max(_parecido(x, m.group(1)), _parecido(m.group(1), x)), x) for x in tip["times"]]
        notas.sort(reverse=True)
        if notas[0][0] >= 0.8 and notas[0][0] - notas[1][0] >= 0.05:
            tip.update(tipo="time_total", time=notas[0][1])
    # Cloudbet em português, aposta de JOGADOR (09/11 Oca 11846/11860 viraram total do jogo):
    # "Abaixo de 27.5 @ 1.82 | RJ Barrett - Total de pontos" e
    # "Acima de 10.5 @ 2.09 | Total de assistências + rebotes de Shead, Jamal"
    # e "O 8.5 | 1.90 | McConnell, T J - Total de pontos + assistências" (11/11 Lemos 12638 "Tem Cloud mantém 3u": o
    # nome saiu da legenda, "Tem Cloud") -> vale o jogador do print
    if tip.get("tipo") in ("total", None, "jogador") and ocr and (m := re.search(
            r"(?:\b(Acima|Abaixo) de|(?:^|\|)\s*([OU0])\s?)(\d+[.,]5)(?: @ ?|\s*\|\s*)\d+[.,]\d+\s*\|\s*(?:([A-ZÀ-Ú][\w.'’-]+(?:,? [A-ZÀ-Ú][\w.'’-]*){1,3}) - (Total de [^|«»]+?)"
            r"|(Total de [^|«»]+?) de ([A-ZÀ-Ú][\w.'’-]+(?: [A-ZÀ-Ú][\w.'’-]+)*, [A-ZÀ-Ú][\w.'’-]+))\s*(?:[«»|]|$)", ocr)):
        nome, stat = (m.group(4), m.group(5)) if m.group(4) else (m.group(7), m.group(6))
        nome = re.sub(r"^([^,]+),\s*(.+)$", r"\2 \1", nome.strip())
        nome = re.sub(r"^([A-Z]) ([A-Z]) ", r"\1.\2. ", nome)  # "T J McConnell" -> "T.J. McConnell"
        acima = m.group(1) == "Acima" or (m.group(2) or "").upper() in ("O", "0")
        linha = m.group(3)
        sel = f"{nome} - {stat.strip()} {'mais' if acima else 'menos'} de {linha}" + \
            (f" · {tip['times'][0]} x {tip['times'][1]}" if len(tip.get("times") or []) == 2 else "")
        p = entender(sel, "")
        if p.get("tipo") == "jogador" and p.get("stat"):
            tip.update({k: p[k] for k in ("tipo", "jogador", "candidatos", "stat", "lado", "linha") if k in p})
        elif (st := next((k for pad, k in STATS_JOGADOR if re.search(pad, _norm(stat))), None)) and \
                ("+" not in stat or st in ("PA", "PR", "RA", "PRA", "SB")):
            # ("RJ Barrett"/"T.J. McConnell": nome com sigla não é visto como jogador pelo leitor de texto)
            tip.update(tipo="jogador", jogador=nome, candidatos=[nome], stat=st,
                       lado="over" if acima else "under", linha=_num(linha))
    # "San Francisco 49ers Total (Incluindo Prolongamento) Mais De 30.5" = pontos DO TIME, não do jogo
    # (08/11 Oca 10129 e 2% 10631 viraram total do jogo)
    # (Futamina não: "Bregenz Handball total - Mais de 60.5" é do jogo; o leitor dela já decide)
    if tip.get("tipo") == "total" and len(tip.get("times") or []) == 2 and tip.get("casa") != "Futamina":
        tudo = f"{texto or ''} | {ocr or ''}"
        donos = [x for x in tip["times"] if re.search(
            r"(?:^|[|\n]|[^\w\s.,()-])\s*" + re.escape(x) + r"\s+total\b", tudo, re.I)]
        if len(donos) == 1:
            tip.update(tipo="time_total", time=donos[0])
    # 99play "Herbert Jones (NOP) mais 2,5" é de JOGADOR: sem o mercado lido, não vira total do jogo -> fica nas não lidas
    # (08/11 Oca 11262 registrou "Total Over 2.5" e deu green errado)
    if tip.get("tipo") == "total" and re.search(
            r"[A-ZÀ-Ú][\w.'’-]+(?:\s+[A-ZÀ-Ú][\w.'’-]+)+\s*\([A-Z]{2,4}\)\s*(?:mais|menos)\s*(?:de\s*)?\d",
            f"{texto or ''} | {ocr or ''}"):
        tip.update(tipo=None, lado=None, linha=None)
    # Kalshi "San Jose vs Houston: Goalscorer | Se Timo Werner: 1+" (25/11 Envios 19924): o ": Goalscorer" não é do time e o
    # ícone da chuteira vira "Se" na frente do nome (com isso o jogo não era achado)
    if tip.get("casa") == "Kalshi" and re.search(r"goalscorer", ocr or "", re.I):
        if tip.get("times"):
            tip["times"] = [re.sub(r"\s*:?\s*goalscorer\b.*$", "", x, flags=re.I).strip() for x in tip["times"]]
        if tip.get("jogador") and (w := tip["jogador"].split()) and len(w) >= 3 and len(w[0]) <= 2:
            tip["jogador"] = " ".join(w[1:])
            tip["candidatos"] = [tip["jogador"]] + [c for c in tip.get("candidatos") or [] if c != tip["jogador"]]
    # Golazo (Oca): o print mostra os DOIS botões ("Under 3.5 Over 3.5 | 1.884") e o OCR come o ponto ("Over 15 Under 15"):
    # lado e linha são os da LEGENDA (23/11: 6 tips do Oca viraram "Over"; LaPorta e Kalif Raymond Under deram red errado)
    if tip.get("tipo") == "jogador" and re.search(r"golazo", texto or "", re.I) and \
            not tip.get("lido_golazo"):  # (o _golazo_prop já conferiu lado/linha do print com o link, 29/11)
        leg = re.split(r"CALL\s*#", texto or "", flags=re.I)[0]
        lados = re.findall(r"\b(over|under|acima|abaixo|mais|menos)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)", leg, re.I)
        if len(lados) == 1:
            tip.update(lado="over" if lados[0][0].lower() in ("over", "acima", "mais") else "under", linha=_num(lados[0][1]))
        else:
            tip.update(tipo=None)  # legenda sem um lado claro: não registra (não lidas)
    return tip


def _um_x_dois(tip, texto, ocr):
    """"Cartões 1x2 | Portsmouth" (99play) / "Gremio FB Porto Alegrense RS 1,86 | Cartão 1x2" (Stake): quem leva MAIS
    cartões (ou escanteios). O time é a seleção logo antes ou logo depois do mercado (não o cabeçalho com os dois times).
    03/11: Oca 6376 e 2% 6466 ficaram "Cartões" sem linha e não foram registradas."""
    bruto = f"{ocr or ''} | {texto or ''}"
    # 1win "Chance dupla. Cartões amarelos, Empate Ou Juventus" (05/11 Lemos 8324): Juventus leva MAIS ou IGUAL
    corrido = re.sub(r"\s*\|\s*", " ", bruto)
    if dc := re.search(r"chance dupla\.?\s*(cart[aãoõ]+e?s?(?:\s+amarelos)?|escanteios?)[,.]?\s*(?:empate ou\s+([A-ZÀ-Ú][\wÀ-ú .'-]{1,40}?)|"
                       r"([A-ZÀ-Ú][\wÀ-ú .'-]{1,40}?)\s+ou empate)(?=\s*\d|\s*$|\s+[A-Z]{2,}|\s*ODD_BOTAO|\s+\|)", corrido, re.I):
        quem = _time_citado((dc.group(2) or dc.group(3)).strip(), tip["times"])
        if quem:
            esc = dc.group(1).lower().startswith("esc")
            return dict(tip, tipo="escanteios_1x2" if esc else "cartoes_1x2", time=quem, empate=False, com_empate=True,
                        amarelos=bool(re.search(r"amarelos", dc.group(1), re.I)) or None, linha=None, lado=None)
    # Oca: "1️⃣ Real Sociedad cartões · Crystal Palace x Real Sociedad 💰 1u @ 2,28" (sem linha) = Cartões 1x2: Real Sociedad
    # (26/11 Oca 20861, o print diz "Cartões 1×2 | Real Sociedad"; a seleção ficava "Cartões" sem linha e não registrava)
    if (oc := re.search(r"(?:^|\n|⃣)\s*([A-ZÀ-Ú][^\n·|\d]{1,40}?)\s+(cart[õo]es|escanteios)\s*·\s*[^\n·]+?\s+x\s+", texto or "")) and \
            not re.search(r"\b(mais|menos|over|under|acima|abaixo|handicap)\b", oc.group(0), re.I) and \
            len(quem := [x for x in tip["times"] if _time_citado(oc.group(1), [x])]) == 1:
        return dict(tip, tipo="escanteios_1x2" if oc.group(2).lower().startswith("esc") else "cartoes_1x2", time=quem[0],
                    empate=False, linha=None, lado=None)
    # Padovan "⚽ Castellón receber mais cartões" (09/12)
    if (rm := re.search(r"([A-ZÀ-Ú][^\n·|\d]{1,40}?)\s+receber?\s+mais\s+(cart[õo]es|escanteios)", texto or "")) and \
            len(quem := [x for x in tip["times"] if _time_citado(rm.group(1), [x])]) == 1:
        return dict(tip, tipo="escanteios_1x2" if rm.group(2).lower().startswith("esc") else "cartoes_1x2", time=quem[0],
                    empate=False, linha=None, lado=None)
    m = re.search(r"(cart[aãoõ]+e?s?|escanteios?)\s*1\s*[x×]\s*2|1\s*[x×]\s*2\s*(?:de\s+)?(cart[aãoõ]+e?s?|escanteios?)", bruto, re.I)
    if not m:
        return tip
    segs = [x.strip() for x in bruto.split("|")]
    pos = len(bruto[:m.start()].split("|")) - 1
    for i in (pos + 1, pos - 1, pos + 2, pos - 2):
        if not 0 <= i < len(segs):
            continue
        seg = re.sub(r"\d+[.,]\d+", " ", segs[i])
        if re.search(r"\bempate\b", seg, re.I):
            dono, empate = None, True
        else:
            citados = [x for x in tip["times"] if _time_citado(seg, [x])]
            if len(citados) != 1:
                continue
            dono, empate = citados[0], False
        mercado = (m.group(1) or m.group(2)).lower()
        return dict(tip, tipo="escanteios_1x2" if mercado.startswith("esc") else "cartoes_1x2", time=dono, empate=empate)
    return tip


# estatística de TIME no 365scores (id do /game/stats). Mais específica antes ("faltas sofridas" antes de "faltas")
STATS_TIME = [(r"faltas? sofridas?", 37, "Faltas sofridas"), (r"faltas?", 12, "Faltas"), (r"impedimentos?", 9, "Impedimentos"),
              (r"(?:chutes?|finaliza\w*|remates?) (?:no|ao|a) gol|chutes? no alvo", 4, "Chutes no gol"),
              (r"(?:chutes?|finaliza\w*) (?:de )?fora da area", 147, "Chutes de fora da área"),
              (r"(?:chutes?|finaliza\w*) (?:de )?dentro da area", 146, "Chutes de dentro da área"),
              (r"chutes?|finaliza\w*|remates?", 3, "Chutes"), (r"desarmes?|placage(?:m|ns)", 51, "Desarmes"),
              (r"defesas?", 23, "Defesas do goleiro"), (r"tiros? de meta", 14, "Tiros de meta"), (r"laterais", 15, "Laterais")]
NOME_ESTAT = {i: nome for _, i, nome in STATS_TIME}


def _estat_do_time(t, tip):
    """1x2 de estatística ("Alavés 1x2 Faltas": o Alavés tem MAIS faltas que o adversário; empate = red) e total da
    estatística do time ("RB Leipzig total de impedimentos Menos de 1,5"). Só com o time citado sem dúvida."""
    n = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    n = n.replace("\u00d7", "x")
    padroes = "|".join(f"(?:{p})" for p, _, _ in STATS_TIME)
    # 29/12: emoji/acento solto some do "n" e a posição achada nele ficava torta no "t" (o "depois" pegava o pedaço errado):
    # aqui a busca é num texto do MESMO tamanho do t
    igual = "".join((unicodedata.normalize("NFKD", c.lower()).encode("ascii", "ignore").decode() or " ")[0] for c in t.replace("\u00d7", "x"))
    if m := re.search(r"\b1\s*x\s*2\s*[-:.]?\s*(" + padroes + r")\b", igual):
        sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
        antes = re.split(r"\||\n|·|•|💰", t[:m.start()])[-1].strip(" -:")
        depois = re.split(r"\||\n|·|•|💰", t[m.end():].strip(" |-:"))[0].strip()
        # 29/12 superodd "Everton x Manchester City 1x2 chutes: Manchester City": antes do mercado vinha o JOGO e saía o Everton
        # (1º do jogo). Os dois times antes = é o jogo, não a seleção: vale só o que vem depois
        # do jogo ("Alavés x Betis Alavés 1x2 Faltas") ou depois do mercado
        jogo_antes = len(tip["times"]) == 2 and re.search(r"\s(?:x|vs?\.?|@|-)\s", antes) and \
            all(_parecido(x, antes) >= 0.6 for x in tip["times"])
        resto = ""
        if jogo_antes:
            a_, b_ = (re.escape(_norm(x)) for x in tip["times"])
            if j_ := re.search(rf"(?:{a_}\s+\S+\s+{b_}|{b_}\s+\S+\s+{a_})\b(.*)$", _norm(antes)):
                resto = j_.group(1).strip()
        for trecho in ((resto, depois) if jogo_antes else (antes, depois)):
            if re.search(r"\bempate\b", _norm(trecho)):
                return {"tipo": "estat_1x2", "estat": sid, "empate": True, "time": None}
            if trecho and (alvo := _time_citado(trecho, tip["times"])):
                return {"tipo": "estat_1x2", "estat": sid, "time": alvo}
        return None
    lado, linha = _linha_lado(t)
    if not lado or linha is None:
        return None
    for nome in tip["times"]:
        nn = re.escape(unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode())
        # "RB Leipzig total de impedimentos" / "Impedimentos. RB Leipzig total," (1win)
        if m := (re.search(nn + r"\s+total\s+de\s+(" + padroes + r")\b", n) or
                 # ("Todos os chutes. Lech Poznan total" com o time "Lech" no texto: 05/11 Lemos 8226)
                 re.search(r"\b(" + padroes + r")\.\s*(?:[\w.'-]+\s+){0,2}?" + nn + r"(?:\s+[\w.'-]+){0,2}?\s+total\b(?!\.)", n)):
            sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
            return {"tipo": "estat_time", "estat": sid, "time": nome, "lado": lado, "linha": linha}
    # 11/12 Lemos 31136 Betou "Total (mais/menos) Chutes 1 | Mais de 9,5" = do time 1 (o de casa; dono: "os chutes são
    # do Auxerre"); "... 2" = do time de fora. Antes virava chutes do jogo.
    if (m := re.search(r"\btotal \(mais/menos\) (" + padroes + r") ([12])\b(?![.,]\d)", n)) and len(tip["times"]) == 2:
        sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
        return {"tipo": "estat_time", "estat": sid, "time": tip["times"][int(m.group(2)) - 1], "lado": lado, "linha": linha}
    # 99play: "Total (mais/menos) Chutes Inter | Mais de 13,5" (do time) / "Totais chutes | Mais de 26,5" (do jogo)
    for nome in tip["times"]:
        nn = re.escape(unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode())
        # (08/12 Padovan 28164 "Total (mais/menos) Chutes RB Leipzig" com o time "Leipzig" virou jogador "Manchester RB Ee":
        # até 2 palavras antes do nome; e o texto "Mais de 14,5 chutes RB Leipzig")
        if m := (re.search(r"\btotal \(mais/menos\) (" + padroes + r") (?:[\w.'-]+ ){0,2}?" + nn + r"\b", n) or
                 re.search(r"\b(?:mais|menos) de \d+(?:[.,]\d+)? (" + padroes + r") (?:[\w.'-]+ ){0,2}?" + nn + r"\b", n)):
            sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
            return {"tipo": "estat_time", "estat": sid, "time": nome, "lado": lado, "linha": linha}
    if (m := re.search(r"\btotais (" + padroes + r")\s*(?:\||$|\n)", n)) and not re.search(r"jogador", n):
        sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
        return {"tipo": "estat_time", "estat": sid, "time": None, "lado": lado, "linha": linha}
    # 1win/velvetspin: "Finalizações no gol. Total | Menos de 10.5" (do jogo; com time no meio é do time, acima)
    # (07/11 Lemos 9371 "Paderborn x Frankfurt -10.5 SOTs" não era lida)
    if (m := re.search(r"\b(" + padroes + r")\.\s*total\s*(?:\||$|\n)", n)) and not re.search(r"jogador", n):
        sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
        return {"tipo": "estat_time", "estat": sid, "time": None, "lado": lado, "linha": linha}
    if m := re.search(r"\btotal\.?\s+(?:de\s+)?(" + padroes + r")\b", n):  # do jogo: "Total de impedimentos Over 3.5"
        sid = next(i for p, i, _ in STATS_TIME if re.fullmatch(p, m.group(1)))
        if sid in (12, 9, 51, 23, 14, 15):  # (chutes do jogo: confunde com prop de jogador; fica de fora)
            return {"tipo": "estat_time", "estat": sid, "time": None, "lado": lado, "linha": linha}
    return None


MERCADO_99 = r"handicap|total|1\s*x\s*2|chance dupla|resultado|ambas|escanteios|cart[oõ]es|chutes|impedimentos|marcador|gols|tempo|vencedor|empate"


def _sem_lixo(parte):
    """Tira o lixo do escudo/ícone que o OCR põe na frente ("6 Handicap", "@® Chance dupla", "iii LASK", "Wi) Atlético")."""
    w = parte.split()
    while w and (len(w[0]) == 1 or re.fullmatch(r"[^\wÀ-ú]+", w[0]) or re.search(r"[^\wÀ-úº°/.'-]", w[0]) and len(w[0]) <= 3
                 or re.fullmatch(r"[a-zà-ú]{2,3}", w[0]) and w[0] not in ("de", "do", "da")):
        w.pop(0)
    return " ".join(w)


def _perna_completa(p):
    """Seleção com tudo o que é preciso para conferir (sem isso o bilhete não é registrado pela metade)."""
    tipo = p.get("tipo")
    if tipo in ("vencedor", "chance_dupla", "dnb", "sem_sofrer"):
        return bool(p.get("time"))
    if tipo in ("handicap", "handicap_escanteios", "handicap_cartoes"):
        return bool(p.get("time")) and p.get("handicap") is not None
    if tipo in ("estat_1x2", "escanteios_1x2", "cartoes_1x2"):
        return bool(p.get("time") or p.get("empate"))
    if tipo in ("ambas", "empate"):
        return True
    if tipo == "gol_contra":
        return p.get("sim") is not None
    if tipo == "primeiro_td":
        return bool(p.get("jogador"))
    if tipo in ("primeiro_gol", "primeiro_cartao", "vence_tempos", "marca_tempos", "primeiro_escanteio", "classificar"):
        return bool(p.get("time"))
    if tipo == "gol_cada_tempo":
        return p.get("sim") is not None
    if tipo == "jogador":
        return bool(p.get("stat")) and p.get("lado") is not None and p.get("linha") is not None
    return tipo in ("total", "time_total", "escanteios", "cartoes", "estat_time", "total_games", "esc_janela") \
        and p.get("lado") is not None and p.get("linha") is not None


def _bilhete_campeonbet(texto, ocr):
    """Bilhete da Campeonbet na aba das apostas ("— A vs. B ABERTO | e 1x2 2.42 » 2.80 | Time | 6 Total | Mais de 2.5 |
    GOLDEN BOOST | A vs. B 08/11 • 11:30 | Cotações totais 2.80 | Valor total de aposta R$30.00"). (08/11 Envios
    10417-10435: dez bilhetes Golden Boost ficaram nas não lidas.) Criar aposta do mesmo jogo = combo com a odd do bilhete;
    "Marcador - Fulano (AJA) | Qualq. Altura" = Fulano marca. Unidades = valor do print, no máximo R$30 (limite da
    Campeonbet, regra do usuário 07/11). Alguma seleção não entendida -> None (não registra pela metade)."""
    o = ocr or ""
    if not re.search(r"golden\s*boost", o, re.I) or not re.search(r"cota[cç][oõ]es totais", o, re.I) \
            or re.search(r"\b(?:m[uú]ltipla|simples)\b", o, re.I):
        return None
    corpo = re.split(r"cota[cç][oõ]es totais", o, maxsplit=1, flags=re.I)[0]
    jogo = re.search(r"(?:^|\|)\s*([A-ZÀ-Ú][\wÀ-ú.' -]{1,40}?)\s+vs\.?\s+([A-ZÀ-Ú][\wÀ-ú.' -]{1,40}?)\s+"
                     r"(\d{2})/(\d{2})\s*\W{0,2}\s*(\d{1,2}):(\d{2})\s*\|?\s*$", corpo.strip())
    odd = re.search(r"cota[cç][oõ]es totais\s*\|?\s*(\d+[.,]\d{2})", o, re.I)
    valor = re.search(r"valor total de aposta\s*\|?\s*R\$\s*(\d+[.,]\d{2})", o, re.I)
    if not jogo or not odd or not valor:
        return None
    times = [jogo.group(1).strip(), jogo.group(2).strip()]
    dd, mm, hh, mi = (int(x) for x in jogo.group(3, 4, 5, 6))
    agora = datetime.now(BRT)
    if not (1 <= mm <= 12 and 1 <= dd <= 31 and hh < 24 and mi < 60):
        return None  # data lida errado ("19/71", 23/11)
    quando = datetime(agora.year + (mm < agora.month - 6), mm, dd, hh, mi).isoformat()
    corpo = corpo.strip()[:jogo.start()]
    corpo = re.sub(r"^.*?\bABERTO\b", "", corpo, count=1, flags=re.S)
    pernas = []
    marcadores = re.findall(r"marcador\s*-\s*([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s*\(\w{2,4}\)", corpo, re.I)
    if marcadores and not re.search(r"qual\w*\.?\s*altura", corpo, re.I):
        return None  # marcador do 1º gol/último gol: não sei conferir
    for nome in marcadores:
        pernas.append({"tipo": "jogador", "jogador": nome, "candidatos": [nome], "stat": "G", "lado": "over", "linha": 0.5,
                       "periodo": "ft"})
    corpo = re.sub(r"marcador\s*-[^|]*|qual\w*\.?\s*altura|golden\s*boost", " ", corpo, flags=re.I)
    partes = []
    for p in corpo.split("|"):
        p = re.sub(r"\d[\d.,:+-]*\s*[»›>]+\s*\d+[.,]\d{2}|[»›>]+\s*\d+[.,]\d{2}|(?<![\w.])\d+[.,]\d{2}(?![\w.])", " ", p)
        p = re.sub(r"^\W*(?:[a-z0-9&@©®]\s+)?\W*", "", p.strip()).strip(" -—'‘")
        if len(re.sub(r"\W", "", p)) >= 3:
            partes.append(p)
    if len(partes) % 2:
        return None
    for j in range(0, len(partes), 2):
        mercado, sel = partes[j], partes[j + 1]
        if not re.search(MERCADO_99, mercado, re.I) or re.search(MERCADO_99, sel, re.I) and not re.search(r"\d", sel):
            return None
        if re.fullmatch(r"1\s*x\s*2", mercado.strip(), re.I):
            # "1x2 | Chelsea": o entender pegava o 1º time do jogo (teste 08/11: virou "Vencedor: Sunderland")
            dono = _time_citado(sel, times)
            if re.fullmatch(r"\s*empate\s*", sel, re.I):
                pernas.append({"tipo": "empate", "periodo": "ft"})
            elif dono and _norm(dono) == _norm(sel):
                pernas.append({"tipo": "vencedor", "time": dono, "periodo": "ft"})
            else:
                return None
            continue
        p = entender("99play", f"{times[0]} x {times[1]} | {mercado} | {sel}")
        if p.get("tipo") == "total" and (dono := _time_citado(re.sub(r"total.*", "", mercado, flags=re.I), times)):
            p.update(tipo="time_total", time=dono)
        if not p.get("tipo") or p["tipo"] in ("combo", "vencedor", "empate") or not _perna_completa(p):
            return None
        pernas.append({c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo",
                                                           "sim", "amarelos", "com_empate", "empate", "europeu")})
    if not pernas:
        return None
    for p in pernas:
        p.setdefault("periodo", "ft")
        p.update(esporte="soccer", times=times)
    unid = round(min(30.0, _num(valor.group(1))) / cupula.UNIDADE_BRL, 2)
    base = {"esporte": "soccer", "casa": "Campeonbet", "texto": " ".join(f"{texto or ''} {o}".split())[:600],
            "alternativas": [], "times": times, "inicio": quando, "odd": _num(odd.group(1)), "unidades": unid,
            "periodo": "ft"}
    if len(pernas) == 1:
        return dict(pernas[0], **base)
    return dict(base, tipo="combo", pernas=pernas)


def _super_odds_finta2(texto, ocr):
    """Finta "SUPER ODDS" nos formatos de 29/11 (Envios 22662 e Lemos 22629 nas não lidas):
    "SUPER ODDS Odds total 2.00 | Lamine Yamal marca 2.00 | Marcadores - Deportivo La Coruna x Barcelona" = marca gol;
    "SUPER RELÂMPAGO ODDS | Ambos marcam: sim | 1.52→2.00 | Arsenal FC x Manchester | City · Hoje" = ambas (o jogo da
    legenda, "Arsenal x City", porque o OCR quebra o do print). Odd = a maior do print (a turbinada)."""
    o = ocr or ""
    if not re.search(r"\bsuper\b.{0,40}?\bodds\b", o, re.I | re.S):
        return None
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    odds = [_num(x.group(1)) for x in re.finditer(r"(?<![\d.,$])(\d{1,2}[.,]\d{2})(?![\d%,.])", o)
            if not re.search(r"R\S?\s*$", o[max(0, x.start() - 4):x.start()])]  # "R$40,00" / "RS 40,00" é valor, não odd
    odds = [x for x in odds if 1.01 <= x <= 50]
    if len(unid) != 1 or not odds:
        return None
    base = {"casa": "Fintabet", "esporte": "soccer", "periodo": "ft", "odd": max(odds), "alternativas": [],
            "unidades": _limite_unidades(texto, _num(unid[0])), "texto": " ".join(f"{texto or ''} {o}".split())[:600]}
    nome_ = r"([A-ZÀ-Ú][\wÀ-ú.'’-]+(?:\s+[A-ZÀ-Ú][\wÀ-ú.'’-]+){0,3})"
    if (j := re.search(nome_ + r"\s+marca\b", o)) and \
            (jg := re.search(r"Marcadores\s*[-·]\s*([^|]+?)\s+x\s+([^|]+?)\s*(?:\||$)", o)):
        times = [jg.group(1).strip(), re.sub(r"\s+\w$", "", jg.group(2).strip())]
        nome = j.group(1).strip()
        if any(max(_parecido(nome, x), _parecido(x, nome)) >= 0.7 for x in times):
            return None
        return dict(base, tipo="jogador", jogador=nome, candidatos=[nome], stat="G", lado="over", linha=0.5, times=times)
    if (a := re.search(r"ambos marcam\s*:?\s*(sim|n[aã]o)\b", o, re.I)) and (jg := re.search(
            r"([A-Za-zÀ-ú][\wÀ-ú .'-]{1,30}?)[^\w\n]*\s+x\s+[^\w\n]*([A-Za-zÀ-ú][\wÀ-ú .'-]{1,30}?)\s*(?:\n|$)", texto or "")):
        return dict(base, tipo="ambas", sim=_norm(a.group(1)) == "sim", times=[jg.group(1).strip(), jg.group(2).strip()])
    return None


# rebaixamento na liga (30/11 Envios 23078, 1win "Serie A. Antecipado | para ser despromovido, SC Internacional - Yes"):
# liquida pela classificação da ESPN (fim da temporada, ou antes se já estiver matematicamente decidido)
REBAIXA_LIGAS = [  # (regex do print, código ESPN, nome, quantos caem direto)
    (r"brasil\W+s[eé]rie a|brasileir[aã]o\b(?!.*s[eé]rie b)", "bra.1", "Brasileirão Série A", 4),
    (r"brasil\W+s[eé]rie b", "bra.2", "Brasileirão Série B", 4),
    (r"inglaterra|england|premier league", "eng.1", "Premier League", 3),
    (r"espanha|spain|la ?liga", "esp.1", "LaLiga", 3),
    (r"it[aá]lia|italy|serie a", "ita.1", "Serie A (Itália)", 3),
]


def _rebaixamento(texto, ocr):
    tudo = re.sub(r"\|\s*ODD_BOTAO\s*[\d.,]+\s*\|", " ", f"{ocr or ''}")
    m = re.search(r"(?:para ser despromovid[oa]|ser[aá] rebaixad[oa]|rebaixamento|to be relegated)\s*[,:-]?\s*(?:\|\s*)?"
                  r"([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s*-\s*(Yes|No|Sim|N[aã]o)\b", tudo, re.I)
    if not m:
        return None
    liga = next(((cod, nome, n) for rx, cod, nome, n in REBAIXA_LIGAS if re.search(rx, tudo, re.I)), None)
    odd = re.search(r"ODD_BOTAO\s*(\d+[.,]\d+)", ocr or "")
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not liga or not odd or len(unid) != 1:
        return None
    time_ = re.sub(r"^(?:SC|EC|SE|CR|CA|FC|AC)\s+", "", " ".join(m.group(1).split()))
    quando = None
    meses = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
             "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
    if dt := re.search(r"(\d{1,2}) de ([a-zç]+),?\s*(\d{1,2}):(\d{2})", tudo, re.I):
        if mes := meses.get(dt.group(2).lower()):
            hoje = datetime.now(timezone(timedelta(hours=-3)))
            ano = hoje.year + (1 if mes < hoje.month - 1 else 0)
            quando = datetime(ano, mes, int(dt.group(1)), int(dt.group(3)), int(dt.group(4))).isoformat()
    return {"casa": _casa_da_tip(texto) or _casa_do_print(ocr), "esporte": "soccer", "periodo": "ft", "tipo": "rebaixamento",
            "time": time_, "sim": m.group(2).lower() in ("yes", "sim"), "liga": liga[0], "liga_nome": liga[1],
            "caem": liga[2], "odd": _num(odd.group(1)), "unidades": _num(unid[0]), "alternativas": [], "inicio": quando,
            "texto": " ".join(f"{texto or ''} {ocr or ''}".split())[:600]}


def _res_rebaixamento(tip):
    """(fração, texto) quando o rebaixamento do time está decidido; None enquanto não."""
    d = _get(f"https://site.api.espn.com/apis/v2/sports/soccer/{tip['liga']}/standings", validade=600)
    ent = (((d.get("children") or [{}])[0]).get("standings") or {}).get("entries") or []
    tab = []
    for e in ent:
        st = {x.get("name"): x.get("value") for x in e.get("stats") or []}
        tab.append({"nome": e["team"].get("displayName", ""), "pts": st.get("points") or 0, "j": st.get("gamesPlayed") or 0,
                    "pos": st.get("rank") or 99})
    n = len(tab)
    if n < 10:
        return None
    notas = sorted(((max(_parecido(tip["time"], x["nome"]), _parecido(x["nome"], tip["time"])), i) for i, x in enumerate(tab)),
                   reverse=True)
    if notas[0][0] < 0.8 or (len(notas) > 1 and notas[1][0] >= notas[0][0] - 0.05):
        return ("conferir", f"{tip['time']} não achado na tabela da ESPN ({tip['liga']})")
    eu = tab[notas[0][1]]
    rodadas = 2 * (n - 1)
    caem, salvos = tip.get("caem") or 4, n - (tip.get("caem") or 4)
    falta = lambda x: max(0, rodadas - x["j"])
    if all(x["j"] >= rodadas for x in tab):
        caiu = eu["pos"] > salvos
        txt = f"{eu['nome']} terminou em {int(eu['pos'])}º ({int(eu['pts'])} pts)"
    else:
        acima_certo = sum(1 for x in tab if x is not eu and x["pts"] > eu["pts"] + 3 * falta(eu))
        podem_passar = sum(1 for x in tab if x is not eu and x["pts"] + 3 * falta(x) >= eu["pts"])
        if acima_certo >= salvos:
            caiu = True
        elif podem_passar < salvos:
            caiu = False
        else:
            return None
        txt = f"{eu['nome']} {'já rebaixado' if caiu else 'já livre do rebaixamento'} ({int(eu['pos'])}º, {int(eu['pts'])} pts)"
    tip["_fonte"] = "ESPN"
    return (1 if caiu == bool(tip.get("sim", True)) else -1), txt


def _golazo_prop(texto, ocr):
    """Golazo, prop de jogador de NBA (29/11 Envios 22635): "JORDAN GOODWIN (REBOUNDS) | U4.5 1.869 | RISCO GANHO" (o link traz
    side=under&line=4.5). Lado e linha do print têm que bater com os do link, se o link tiver."""
    o = ocr or ""
    m = re.search(r"([A-Z][A-Z.'’-]+(?:\s+[A-Z][A-Z.'’-]+){1,3})\s*\(([A-Z ]{3,30})\)[^|]*\|(?:[^|]*\|){0,3}?[^|]{0,4}?\b([OU])\s?(\d{1,3}(?:[.,]\d)?)\s+(\d[.,]\d{2,3})\b", o)
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not m or len(unid) != 1 or not (stat := _stat_de(m.group(2).lower())):
        return None
    lado, linha = ("over" if m.group(3) == "O" else "under"), _num(m.group(4))
    if (sl := re.search(r"side=(over|under)", texto or "", re.I)) and sl.group(1).lower() != lado:
        return None
    if (ln := re.search(r"line=(\d+(?:\.\d+)?)", texto or "")) and _num(ln.group(1)) != linha:
        return None
    nome = m.group(1).title()
    return {"casa": "Golazo", "esporte": "basketball", "periodo": "ft", "tipo": "jogador", "jogador": nome, "candidatos": [nome],
            "stat": stat, "lado": lado, "linha": linha, "odd": _num(m.group(5)), "unidades": _num(unid[0]), "alternativas": [],
            "lido_golazo": True,
            "texto": " ".join(f"{texto or ''} {o}".split())[:600]}


def _tp_props(texto, ocr=""):
    """TP Props (01/12/2026, "muita odd errada"): a legenda já diz tudo —
    "Labs - Filtro de Apostas feyenoord x ajax Futebol 3.5 gols + 10.5 cantos 1.5% @5.2 Limite: 100 Campeon".
    Futebol sem jogador: ML / gols / cantos / ambas, juntados por "+" (combo). Odd = a da legenda (já turbinada). Antes:
    "3.5 gols + 10.5 cantos" virava Escanteios Over 3.5, "barcelona ml + 4.5 gols" virava jogador La Coruña @2.66.
    Outro mercado -> None (segue o leitor de sempre)."""
    t = " ".join((texto or "").split())
    m = re.search(r"filtro de apostas\s+(.+?)\s+x\s+(.+?)\s+futebol\s+(.+?)\s+(\d+(?:[.,]\d+)?)\s*%\s*@\s*(\d+(?:[.,]\d+)?)", t, re.I)
    if not m:
        return None
    a = [p for p in m.group(1).split() if re.fullmatch(r"[A-Za-zÀ-ú.'-]+", p)]
    a = a if len(a) <= 2 else a[-1:]
    times = [" ".join(a), m.group(2).strip()]
    if not times[0]:
        return None
    pernas = []
    for perna in re.split(r"\s*\+\s*", m.group(3).strip().lower()):
        if x := re.fullmatch(r"ml\s+(.+)|(.+?)\s+ml", perna):
            nome = (x.group(1) or x.group(2)).strip()
            dono = _time_citado(nome, times) if _norm(nome) in (_norm(times[0]), _norm(times[1])) else None
            if not dono:
                return None
            pernas.append({"tipo": "vencedor", "time": dono})
        elif x := re.fullmatch(r"(?:(over|mais de|under|menos de)\s+)?(\d+[.,]5)\s*(gols?|cantos|escanteios)", perna):
            lado = "under" if (x.group(1) or "").startswith(("under", "menos")) else "over"
            pernas.append({"tipo": "total" if x.group(3).startswith("gol") else "escanteios", "lado": lado,
                           "linha": _num(x.group(2))})
        elif re.fullmatch(r"ambas(?:\s+marcam)?(?:\s+sim)?", perna):
            pernas.append({"tipo": "ambas", "sim": True})
        else:
            return None
    for p in pernas:
        p.update(periodo="ft", esporte="soccer", times=times)
    base = {"esporte": "soccer", "times": times, "periodo": "ft", "odd": _num(m.group(5)), "unidades": _num(m.group(4)),
            "alternativas": [], "texto": " ".join(f"{texto or ''} {ocr or ''}".split())[:600]}
    if c := re.search(r"limite:?\s*[\d.,]+\s+(campeon|bingo em casa|99play|br365|bet365)", t, re.I):
        base["casa"] = {"campeon": "Campeonbet", "bingo em casa": "Bingo em Casa", "99play": "99play", "br365": "BR365",
                        "bet365": "Bet365"}[c.group(1).lower()]
    if len(pernas) == 1:
        return dict(pernas[0], **base)
    return dict(base, tipo="combo", pernas=pernas)


def _builder_boost(texto, ocr):
    """Builder Boost da Campeonbet (29/11 TP Props 22620 virou o jogador "Builder BoosT"; 22622 virou só escanteios):
    "Internacional RS vs. Bragantino 2-66 >> 4.00 | 1x2 | Internacional RS | Total | Mais de 2.5 | 3 Ganha: R$12.00".
    Combo do mesmo jogo com a odd turbinada. O jogo é o do PRINT (a legenda do TP dizia "inter x mirassol")."""
    o = ocr or ""
    if not re.search(r"campeon", texto or "", re.I) and not re.search(r"builder\s*boo", o, re.I):
        return None
    m = re.search(r"([A-Za-zÀ-ú][^|]{1,40}?)\s+vs\.?\s+([A-ZÀ-Ú][^|]{1,40}?)\s+\d[\d.,\s-]*?(?:>>?|»|-)\s*(\d+[.,]\d{2})\s*\|"
                  r"((?:[^|]*\|){2,8}?)\s*\d{0,2}\s*Ganha:", o, re.I)
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not m or len(unid) != 1:
        return None
    partes = [re.sub(r"^\W*(?:[a-z0-9@©®]\s+)?\W*", "", s.strip()).strip() for s in m.group(4).split("|")]
    partes = [p for p in partes if len(re.sub(r"\W", "", p)) >= 2]
    if len(partes) < 4 or len(partes) % 2:
        return None
    pares = [(partes[k], partes[k + 1]) for k in range(0, len(partes), 2)]
    t1, t2 = m.group(1).strip(), m.group(2).strip()
    sel_1x2 = next((s for mk, s in pares if re.fullmatch(r"1\s*x\s*2", mk, re.I)), None)
    if sel_1x2 and max(_parecido(sel_1x2, t2), _parecido(t2, sel_1x2)) < 0.7:
        t1 = sel_1x2  # "mr mulonal RS" (OCR) = o time escolhido no 1x2
    times = [t1, t2]
    pernas = []
    for mercado, sel in pares:
        if re.fullmatch(r"1\s*x\s*2", mercado, re.I):
            dono = _time_citado(sel, times)
            if not dono:
                return None
            pernas.append({"tipo": "vencedor", "time": dono, "periodo": "ft"})
            continue
        p = entender("99play", f"{times[0]} x {times[1]} | {mercado} | {sel}")
        if p.get("tipo") == "total" and (dono := _time_citado(re.sub(r"total.*", "", mercado, flags=re.I), times)):
            p.update(tipo="time_total", time=dono)
        if not p.get("tipo") or p["tipo"] in ("combo", "vencedor", "empate") or not _perna_completa(p):
            return None
        pernas.append({c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo",
                                                           "sim", "amarelos", "com_empate", "empate", "europeu")})
    for p in pernas:
        p.setdefault("periodo", "ft")
        p.update(esporte="soccer", times=times)
    return {"tipo": "combo", "pernas": pernas, "times": times, "odd": _num(m.group(3)), "casa": "Campeonbet", "esporte": "soccer",
            "periodo": "ft", "unidades": _num(unid[0]), "alternativas": [], "texto": " ".join(f"{texto or ''} {o}".split())[:600]}


def _golden_boost(texto, ocr=""):
    """GOLDEN BOOST da Campeonbet nos formatos de 28/11 (Envios 21815-21859: ~20 viravam UMA seleção só):
    A) "Simples ABERTO | 1x2 333 » 5.20 | Manchester United | Ambas equipes marcam | Sim | GOLDEN BOOST | Manchester United vs.
       28/11 = 12:00 | Brentford"  (mercado | seleção, a odd nova depois do »)
    B) "Paderborn x Schalke 04 | Sim - Ambas equipes marcam | Mais de 9.5 - Total de escanteios | 4.00 | GOLDEN BOOST"
       (seleção - mercado). Combo do mesmo jogo com a odd do bilhete; seleção não entendida -> None."""
    t = f"{texto or ''} | {ocr or ''}"
    if not re.search(r"golden\s*boo", t, re.I):
        return None
    segs = [s.strip() for s in re.sub(r"https?://\S+", " ", t).split("|")]
    # a legenda às vezes também diz "GOLDEN BOOST BLACK FRIDAY": tenta cada ocorrência até achar o bilhete antes dela
    for i in [k for k, s in enumerate(segs) if re.search(r"golden\s*boo", s, re.I)]:
        if (r := _golden_boost_corpo(texto, t, segs[:i], segs[i:])) is not None:
            return r
        if (r := _golden_boost_c(texto, t, [x for x in segs[i + 1:] if x])) is not None:
            return r
    # o OCR estragou o "GOLDEN BOOST" do bilhete ("ESDENHOOST", 28/11 Envios 21818): o texto todo
    return _golden_boost_corpo(texto, t, segs, [])


def _golden_boost_corpo(texto, t, corpo, resto):
    # o 1º jogo "A vs. B 28/11 * 14:30" antes do GOLDEN fecha o bilhete (depois vem a 2ª leitura do OCR)
    if (k := next((k for k, s in enumerate(corpo) if re.search(r"\svs\.?\s.*\d{2}/\d{2}|\svs\.?\s*$", s)), None)) is not None:
        corpo, resto = corpo[:k], corpo[k:] + resto
    # "Ambas equipes 5.20 | marcam | Sim": o OCR quebrou o mercado
    junta = []
    for s in corpo:
        if junta and re.fullmatch(r"\W*marcam\W*", s, re.I):
            junta[-1] += " marcam"
        else:
            junta.append(s)
    corpo = junta
    num = re.compile(r"(?<![\w.])\d+[.,]\d{2}(?![\w.])")
    limpa = lambda s: re.sub(r"^\W*(?:[a-z0-9&@©®]\s+)?\W*", "", re.sub(
        r"\d[\d.,:+-]*\s*[»›>]+\s*\d+[.,]\d{2}|[»›>]+\s*\d+[.,]\d{2}|\d+-\d+[.,]\d{2}|" + num.pattern, " ", s).strip()).strip(" -—'‘’")
    pares, odd, times = [], None, None
    jb = next((re.match(r"\W*([A-ZÀ-Ú][\wÀ-ú.' ]+?)\s+x\s+([A-ZÀ-Ú][\wÀ-ú.' ]+?)\s*$", s) for s in corpo
               if re.match(r"\W*[A-ZÀ-Ú][\wÀ-ú.' ]+?\s+x\s+[A-ZÀ-Ú]", s)), None)
    if jb and any(re.search(r"\S\s+-\s+\S", s) for s in corpo):  # formato B
        times = [jb.group(1).strip(), jb.group(2).strip()]
        for s in corpo[corpo.index(jb.group(0)) + 1:] if jb.group(0) in corpo else corpo:
            if (m := re.fullmatch(r"\W*(.+?)\s*-\s*(.+?)\W*", s)) and re.search(MERCADO_99 + r"|1\s*x\s*2", m.group(2), re.I):
                pares.append((m.group(2).strip(), m.group(1).strip()))
            elif num.fullmatch(s.strip(" »>")):
                odd = _num(num.search(s).group(0))
                break  # a odd fecha o bilhete (depois vem a 2ª leitura do OCR)
    else:  # formato A
        # o bilhete começa depois de "Simples"/"ABERTO" (que às vezes vem grudado na legenda: "fair 3.82 0.4u ... Simples")
        inicio = next((k for k, s in enumerate(corpo) if re.search(r"\b(?:ABERTO|Simples)\b", s, re.I)), -1) + 1
        partes = []
        for s in corpo[inicio:]:
            if (m := num.findall(s)) and re.search(MERCADO_99 + r"|1\s*x\s*2", s, re.I):
                odd = _num(m[-1])
            if re.fullmatch(r"\W*(?:simples|aberto)(?:\s+(?:simples|aberto))?\W*", s, re.I):
                continue
            if len(re.sub(r"\W", "", limpa(s))) >= 2:
                partes.append(limpa(s))
        if len(partes) % 2:
            return None
        pares = [(partes[k], partes[k + 1]) for k in range(0, len(partes), 2)]
        for k, s in enumerate(resto):
            if m := re.search(r"([A-ZÀ-Ú][\wÀ-ú.' ]*?)\s+vs\.?\s*([A-ZÀ-Ú][\wÀ-ú.' ]*?)?\s*\d{2}/\d{2}", s):
                prox = resto[k + 1] if k + 1 < len(resto) else ""
                extra = prox if re.fullmatch(r"[A-ZÀ-Ú][\wÀ-ú.' ]{1,30}", prox or "") and \
                    not re.search(r"simples|aberto|cota[cç][oõ]es|valor total|ganho|\d", prox, re.I) else ""  # (29/11 TP 22573)
                times = [m.group(1).strip(), " ".join(x for x in ((m.group(2) or "").strip(), extra) if x)]
                break
    return _golden_pernas(texto, t, pares, times, odd)


def _golden_boost_c(texto, t, depois):
    """Formato C (30/11 TP Props 23125 "atalanta ml + 2.5 gols" virou só Over 2.5): o GOLDEN BOOST vem ANTES do jogo —
    "2/10 x | GOLDEN BOOST | Lecce vs. Atalanta 2.30 » 3.00 | 1x2 | Atalanta | Total | Mais de 2.5 | Ganha: R$60.00"."""
    k = next((k for k, s in enumerate(depois[:4]) if re.search(r"\S\s+vs\.?\s+\S", s)), None)
    if k is None:
        return None
    jogo = depois[k]
    if not (m := re.match(r"\W*(.+?)\s+vs\.?\s+(.+?)(?:\s+[\d.,:]+\s*[»›>]+.*|\s+\d+[.,]\d{2}.*)?\s*$", jogo)):
        return None
    times = [m.group(1).strip(), m.group(2).strip()]
    odds = re.findall(r"(?<![\w.])\d+[.,]\d{2}(?![\w.])", jogo)
    partes = []
    for s in depois[k + 1:]:
        if re.search(r"ganha|valor total|cota[cç]|aposta", s, re.I) or re.search(r"golden\s*boo|\d+/\d+", s, re.I):
            break
        x = re.sub(r"^\W*(?:[a-z@©®&]\s+)?\W*", "", s).strip(" -—'‘’")
        if not odds and (o := re.fullmatch(r"[»›>\s]*(\d+[.,]\d{2})", x)):
            odds = [o.group(1)]
            continue
        if len(re.sub(r"\W", "", x)) >= 2:
            partes.append(x)
    if not odds or len(partes) < 2 or len(partes) % 2:
        return None
    pares = [(partes[i], partes[i + 1]) for i in range(0, len(partes), 2)]
    return _golden_pernas(texto, t, pares, times, _num(odds[-1]))


def _golden_pernas(texto, t, pares, times, odd):
    # lixo de odd grudado no nome do time ("Barcelona 2-4.00", "Monaco 3-68 >»", 29/11 TP 22578/22612)
    times = [re.sub(r"\s+\d[\d.,:-]*\s*[»›>]*.*$", "", x or "").strip() for x in times or []]
    if not times or not all(times) or not pares or not odd or not 1.01 < odd < 100:
        return None
    pernas = []
    for mercado, sel in pares:
        if re.fullmatch(r"\W*1\s*x\s*2\W*", mercado, re.I):
            dono = _time_citado(sel, times)
            if re.fullmatch(r"\s*empate\s*", sel, re.I):
                pernas.append({"tipo": "empate", "periodo": "ft"})
            elif dono:
                pernas.append({"tipo": "vencedor", "time": dono, "periodo": "ft"})
            else:
                return None
            continue
        p = entender("99play", f"{times[0]} x {times[1]} | {mercado} | {sel}")
        if p.get("tipo") == "total" and (dono := _time_citado(re.sub(r"total.*", "", mercado, flags=re.I), times)):
            p.update(tipo="time_total", time=dono)
        if not p.get("tipo") or p["tipo"] in ("combo", "vencedor", "empate") or not _perna_completa(p):
            return None
        pernas.append({c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo",
                                                           "sim", "amarelos", "com_empate", "empate", "europeu")})
    for p in pernas:
        p.setdefault("periodo", "ft")
        p.update(esporte="soccer", times=times)
    u = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%|(?=\(vale))", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    base = {"esporte": "soccer", "casa": "Campeonbet", "texto": " ".join(t.split())[:600], "alternativas": [], "times": times,
            "odd": odd, "periodo": "ft"}
    if u:
        base["unidades"] = _num(u.group(1))
    if len(pernas) == 1:
        return dict(pernas[0], **base)
    return dict(base, tipo="combo", pernas=pernas)


def _multipla_99play(texto, ocr):
    """Bilhete da 99play ("Simples"/"Múltipla", com ou sem "CRIAR APOSTA"): cada jogo é
    "Time A x Time B [odd] | mercado | seleção [| mercado | seleção ...] | 03/11 « 14:45"; a odd do bilhete é
    ganho possível ÷ valor (= "Cotações totais"). (CR7 VIP 6028/6395/6414/6427, 02-03/11: viravam simples da 1ª seleção.)
    Simples com uma seleção -> a própria tip; senão, combo (cada seleção com o próprio jogo). Uma seleção que não der
    para entender -> None (não registra pela metade)."""
    if not re.search(r"\b(?:m[uú]ltipla|simples)\b", ocr or "", re.I) or not re.search(r"cota[cç][oõ]es totais", ocr or "", re.I):
        return None
    corpo = re.split(r"cota[cç][oõ]es totais", ocr, flags=re.I)[0]
    corpo = re.sub(r"^.*?\b(?:m[uú]ltipla|simples)\b[^|]*\|", "", corpo, count=1, flags=re.I | re.S)  # (o OCR lê o cartão 2x)
    blocos = re.split(r"\|\s*(\d{2})/(\d{2})\s*\W{0,2}\s*(\d{1,2}):(\d{2})\s*(?:\||$)", corpo)
    agora = datetime.now(BRT)
    pernas, unica = [], None
    for i in range(0, len(blocos) - 4, 5):
        partes = [_sem_lixo(p) for p in blocos[i].split("|")]
        # a odd da seleção e o "CRIAR APOSTA 1,58" não são time nem mercado
        partes = [p for p in (re.sub(r"criar aposta|(?<![\w+-])\d+[.,]\d{2}(?![\d)])", " ", x, flags=re.I).strip() for x in partes) if p]
        k = next((j for j, p in enumerate(partes) if re.search(MERCADO_99, p, re.I)), None)
        if not k or (len(partes) - k) % 2:
            return None
        limpos = [" ".join(w for w in p.split() if re.fullmatch(r"[A-Za-zÀ-ú][\wÀ-ú.'/-]*", w) and (len(w) > 1 or w == "x"))
                  for p in partes[:k]]
        times = [x.strip() for x in " x ".join(x for x in limpos if x).split(" x ") if x.strip()]
        if len(times) != 2 or "/" in " ".join(partes[:k]) and len(partes[:k]) > 2:
            return None
        dd, mm, hh, mi = (int(x) for x in blocos[i + 1:i + 5])
        if not (1 <= mm <= 12 and 1 <= dd <= 31 and hh < 24 and mi < 60):
            return None  # data lida errado ("19/71", 23/11)
        quando = datetime(agora.year + (mm < agora.month - 6), mm, dd, hh, mi).isoformat()
        for j in range(k, len(partes), 2):
            mercado, sel = partes[j].replace("°", "º"), partes[j + 1]
            if not re.search(MERCADO_99, mercado, re.I):
                return None
            if re.search(r"escanteios?\s*1\s*x\s*2|1\s*x\s*2\s*(?:de\s+)?escanteios?", mercado, re.I):
                emp = bool(re.fullmatch(r"\s*empate\s*", sel, re.I))
                dono = None if emp else _time_citado(sel, times)
                if not emp and not dono:
                    return None
                p = {"tipo": "escanteios_1x2", "time": dono, "empate": emp,
                     "periodo": "1t" if re.search(r"1\s*[º°o]?\s*tempo|1\s*[º°]", mercado, re.I) else "ft"}
            else:
                p = entender("99play", f"{times[0]} x {times[1]} | {mercado} | {sel}")
            # "1º tempo - Barcelona total | Mais de 0,5" = gols do Barcelona (não do jogo)
            if p.get("tipo") == "total" and (dono := _time_citado(re.sub(r"total.*", "", mercado, flags=re.I), times)):
                p.update(tipo="time_total", time=dono)
            if not p.get("tipo") or p["tipo"] == "combo" or not _perna_completa(p):
                return None
            unica = p
            perna = {c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim",
                                                         "amarelos", "com_empate", "empate", "europeu", "jogador", "candidatos", "stat")}
            perna.update(esporte="soccer", times=times, inicio=quando)
            pernas.append(perna)
    if not pernas:
        return None
    so_texto = re.sub(r"https?://\S+", " ", texto or "")
    if len(pernas) == 1:  # Simples de uma seleção: a própria tip
        tip = dict(unica, esporte="soccer", casa="99play", times=pernas[0]["times"], inicio=pernas[0]["inicio"],
                   texto=" ".join(f"{texto or ''} {ocr}".split())[:600])
        tip.pop("odd", None)
        tip.pop("unidades", None)
    else:
        tip = {"esporte": "soccer", "casa": "99play", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": [],
               "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"], "inicio": pernas[0]["inicio"]}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_texto):
        tip["unidades"] = _num(m.group(1))
    # "Valor total de aposta R$ 75,00 | Ganho possível R$ 187,50" -> 2.50 (o "Cotações totais 2,90" desse print estava errado)
    din = lambda x: _num(x.replace(".", "").replace(",", "."))
    achar = lambda rotulo: (re.search(rotulo + r"\s*\|?\s*R[$S]\s*([\d.]+,\d{2})", ocr, re.I)
                            or re.search(r"R[$S]\s*([\d.]+,\d{2})\s*\|\s*" + rotulo, ocr, re.I))
    valor, ganho = achar(r"valor total de aposta"), achar(r"ganho poss[ií]vel")
    if valor and ganho and din(valor.group(1)):
        tip["odd"] = round(din(ganho.group(1)) / din(valor.group(1)), 2)
    elif m := re.search(r"cota[cç][oõ]es totais\s*\|?\s*(\d+[.,]\d{2})|(\d+[.,]\d{2})\s*\|\s*cota[cç][oõ]es totais", ocr, re.I):
        tip["odd"] = _num(m.group(1) or m.group(2))
    return tip


def _handicap_estat_1win(texto, ocr):
    """1win, simples (25/11 Oca 20236 virou "FC Chutes – Under 4.5"): "Lille - FC Bayern Munchen x | Handicap asiático. Chutes, FC |
    Bayern Munchen -4.5 | ODD_BOTAO 1.85" = handicap de CHUTES do time. Escanteios e cartões têm leitor próprio."""
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)(?!\s*(?:\d|=))", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    ms = re.findall(r"([^|]{2,40}?)\s+-\s+([^|]{2,40}?)(?:\s+[xX])?\s*\|\s*Handicap(?:\s+asi[aá]tico)?\s*[.:]\s*([A-Za-zÀ-ú ]{4,30}?)\s*,\s*"
                    r"([^\d|]{2,40}?(?:\|[^\d|]{2,40}?)?)\s*([+-]?\d+(?:[.,]\d+)?)(?![\d:])", ocr or "", re.I)
    if len(unid) == 1 and not ms:  # Velvetspin (25/11 Oca 20229 virou handicap de GOLS +8.5): "Todos os chutes. Handicap | VfB Stuttgart(+8.5)"
        vs = re.findall(r"(todos os chutes|chutes|faltas|impedimentos|desarmes|laterais|finaliza[A-Za-zçõã]*)(?: no gol)?\s*\.\s*Handicap\s*\|"
                        r"\s*(?:\d+[.,]\d{1,2}\s*\|)?\s*([^|(]{2,40}?)\s*\(\s*([+-]?\d+(?:[.,]\d+)?)\s*\)", ocr or "", re.I)
        jogo = re.search(r"·\s*([^\n·|]{2,40}?)\s+[x×]\s+([^\n·|]{2,40}?)\s*(?:\n|$)", texto or "") or \
            re.search(r"\d{1,2}:\d{2},\s*([^|]{2,40}?)\s+-\s+([^|]{2,40}?)(?:\s+[xX])?\s*\|", ocr or "")
        if vs and jogo and len({(a.lower(), c) for a, _, c in vs}) == 1 and not re.search(r"chutes no gol\s*\.\s*handicap", ocr, re.I):
            ms = [(jogo.group(1), jogo.group(2), re.sub(r"^todos os ", "", vs[0][0], flags=re.I), vs[0][1], vs[0][2])]
    if len(unid) != 1 or not ms:
        return None
    casa, fora, mercado, sel, hc = ms[0]
    nm = unicodedata.normalize("NFKD", mercado.lower()).encode("ascii", "ignore").decode().strip()
    sid = next((i for pad, i, _ in STATS_TIME if re.fullmatch(pad, nm)), None)
    if sid is None or re.search(r"escanteio|cart", nm):
        return None
    casa, fora = (re.sub(r"^.*\d{1,2}:\d{2}\s*,?\s*", "", x).strip() for x in (casa, fora))
    time = _time_citado(" ".join(sel.replace("|", " ").split()).strip(" +-"), [casa, fora])
    odd = re.search(r"@\s*(\d+[.,]\d+)", texto or "") or re.search(r"ODD_BOTAO\s+(\d+[.,]\d+)", ocr)
    na_legenda = re.search(r"(?<![\w.,])([+-]\d+(?:[.,]\d+)?)", re.sub(r"https?://\S+", " ", texto or ""))
    if na_legenda and _num(na_legenda.group(1)) != _num(hc):
        return None  # sinal/linha do print não bate com a legenda: não registra
    if not time or not odd:
        return None
    return {"tipo": "estat_handicap", "estat": sid, "esporte": "soccer", "times": [casa, fora], "time": time, "handicap": _num(hc),
            "periodo": "ft", "odd": _num(odd.group(1)), "unidades": _num(unid[0]), "casa": _casa_da_tip(texto or "") or "1win",
            "alternativas": [], "texto": " ".join(f"{texto or ''} {ocr}".split())[:600]}


def _dupla_chance_cartoes(texto, ocr):
    """Velvetspin/1win, simples (25/11 Lemos 20092): "Hoje, 17:00, Atletico Madrid - Viking X | Cartões. Hipótese dupla |
    Atletico Madrid ou empate 2.35" = handicap de cartões +0.5 do time (mesma conta da casa)."""
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    achados = re.findall(r"([^|]*?)\s+-\s+([^|]*?)(?:\s+[xX])?\s*\|\s*(Cart[oõ]es(?: amarelos)?)\W{1,3}\s*Hip[oó]tese dupla[^|]*\|"
                         r"(?:\s*(?:ODD_BOTAO\s*)?\d+[.,]\d+\s*\|)?\s*([^|]+?)\s*(\d+[.,]\d{2})?\s*(?=\||$)", ocr or "", re.I)
    if len(unid) != 1 or not achados or len(re.findall(r"Hip[oó]tese dupla", ocr, re.I)) > 2:
        return None
    casa, fora, mercado, sel, odd = achados[0]
    casa = re.sub(r"^.*\d{1,2}:\d{2}\s*,?\s*", "", casa).strip()
    if any(_norm(x[3]) != _norm(sel) for x in achados):
        return None
    m = re.fullmatch(r"(?:(.+?) ou empate|empate ou (.+))", sel.strip(), re.I)
    time = _time_citado((m.group(1) or m.group(2)), [casa, fora]) if m else None
    odd = re.search(r"ODD_BOTAO\s+(\d+[.,]\d+)", ocr) or re.search(r"@\s*(\d+[.,]\d+)", texto or "") or \
        (re.search(r"(\d+[.,]\d+)", odd) if odd else None)
    if not time or not odd:
        return None
    return {"tipo": "handicap_cartoes", "esporte": "soccer", "times": [casa, fora.strip()], "time": time, "handicap": 0.5,
            "descricao_fixa": f"Dupla chance em cartões: {time} ou empate", "periodo": "ft", "odd": _num(odd.group(1)),
            "unidades": _num(unid[0]), "casa": _casa_da_tip(texto or ""), "alternativas": [], "amarelos": "amarelo" in mercado.lower(),
            "texto": " ".join(f"{texto or ''} {ocr}".split())[:600]}


def _bilhete_bcgame_marcador(texto, ocr):
    """BC.Game "Minhas apostas" (25/11 Envios 20167/20168): "28 de nov., 17:00 | Internacional » Copa Libertadores | Palmeiras
    SP vs Estudiantes de La Plata | ID da aposta: ... | BC.GAME | Marcador a qualquer momento Jose Lopez 1 | Total de odds
    ~3.3~ 4.95 | Aposta 21.77 $ | Ganho potencial 107.76 $". O print mostra pedaços de outras apostas: vale o ÚNICO bilhete
    inteiro. Odd = ganho ÷ aposta dele. Não entendeu inteiro -> None."""
    cabe = re.compile(r"([A-Za-zÀ-ú][^|]{2,40}?)\s+vs\.?\s+([A-Za-zÀ-ú][^|]{2,40}?)\s*\|\s*(?:[^|]{0,12}\|\s*)?ID da aposta[^|]*\|?"
                      r"[^|]*(?:\|[^|]*)?\|\s*Marcador a qualquer momento\s+([A-Za-zÀ-ú][A-Za-zÀ-ú.' -]{2,40}?)\s*(?:[^A-Za-zÀ-ú|][^|]{0,4}|\s[iI])?\s*\|"
                      r"([^#]{0,200})", re.I)
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if len(unid) != 1:
        return None
    achados = {}
    for m in cabe.finditer(ocr or ""):
        conta = re.search(r"Aposta\s+([\d.]+,?\d*)\s*[$S]\s*\|\s*Ganho potencial\s+([\d.]+,?\d*)\s*[$S]", m.group(4), re.I)
        data = re.findall(r"(\d{1,2}) de ([a-z]{3})[a-zç]*\.?,?\s+(\d{1,2}):(\d{2})\b(?! ABERTA)", ocr[:m.start()], re.I)
        if conta:
            achados[_norm(m.group(3)).strip()] = (m, conta, data[-1] if data else None)
    jogadores = {_norm(m.group(3)).strip() for m in cabe.finditer(ocr or "")}
    if len(achados) != 1 or jogadores != set(achados):
        return None
    m, conta, data = next(iter(achados.values()))
    aposta, ganho = float(conta.group(1).replace(",", "")), float(conta.group(2).replace(",", ""))
    if not aposta or not 1.01 < ganho / aposta < 200:
        return None
    casa, fora, nome = (x.strip() for x in m.group(1, 2, 3))
    lido = nome if " " in nome else f"Joao {nome}"
    tip = entender(f"{unid[0]}u {lido} mais de 0.5 gols · {casa} x {fora} @{ganho / aposta:.2f} bc.game", "")
    if tip.get("tipo") != "jogador" or tip.get("stat") != "G":
        return None
    if lido != nome:
        tip.update(jogador=nome, candidatos=[nome])
    tip.update(casa="BC.Game", odd=round(ganho / aposta, 2), esporte="soccer", times=[casa, fora], linha=0.5, lado="over",
               texto=" ".join(f"{texto or ''} {ocr}".split())[:600])
    if data and (mes := {k[:3]: v for k, v in MESES.items()}.get(data[1].lower())):
        hoje = datetime.now(BRT)
        quando = datetime(hoje.year, mes, int(data[0]), int(data[2]), int(data[3]))
        if quando < hoje.replace(tzinfo=None) - timedelta(days=60):
            quando = quando.replace(year=hoje.year + 1)
        tip["inicio"] = quando.isoformat()
    return tip


def _limite_unidades(texto, un):
    """"2u limite 40" / "3u ou limite 50 reais": a aposta é o limite (em R$), não a unidade (regra do usuário, 02/11)."""
    m = re.search(r"limite\s*(?:de\s*)?(?:R\$\s*)?(\d+(?:[.,]\d+)?)\s*(reais|r\$|dol\w*|usd|\$)?", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not m or not un or (m.group(2) and not re.match(r"reais|r\$", m.group(2), re.I)):
        return un
    return round(min(un, _num(m.group(1)) / cupula.UNIDADE_BRL), 2)


def _super_odds_finta(texto, ocr):
    """Finta "Super Odds Relâmpago" (25/11 Envios 20444): "Super Odds Relâmpago: Empate ou 435 2.00 x | Corinthians | Super Odds
    Relampago | Atletico Mineiro MG x Corinthians SP | ...". A seleção pode quebrar em duas partes; o número solto do meio
    é a odd riscada. Só os mercados de resultado (vencedor, chance dupla, ambas); o resto fica para a leitura do print."""
    m = re.search(r"super odds[^:|]{0,20}:\s*([^|]+?)\s*(\d+[.,]\d{2})\s*[xX]?\s*\|\s*([^|]{2,40}?)\s*\|", ocr or "", re.I)
    jogo = re.search(r"\|\s*([A-Za-zÀ-ú][^|]{1,40}?)\s+x\s+([A-Za-zÀ-ú][^|]{1,40}?)\s*\|", (ocr or "")[m.end() - 1:] if m else "")
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not m or not jogo or len(unid) != 1:
        return None
    parte = " ".join(w for w in m.group(1).split() if not re.fullmatch(r"\d+", w))
    sel = f"{parte} {m.group(3)}" if re.search(r"\bou$", parte, re.I) else parte
    sel = re.sub(r"(?i)^(empate)ou\b", r"\1 ou", sel.strip())
    if re.search(r"super odds", sel, re.I):
        return None
    casa, fora = jogo.group(1).strip(), jogo.group(2).strip()
    if re.search(r"\bou\b", sel, re.I):
        mercado = "Chance dupla"
    elif re.fullmatch(r"(sim|n[aã]o)", m.group(3).strip(), re.I) and re.search(r"ambas", parte, re.I):
        mercado, sel = "Ambas marcam", m.group(3).strip()
    elif re.fullmatch(r"empate", sel, re.I) or _time_citado(sel, [casa, fora]):
        mercado = "Resultado final"
    else:
        return None
    tip = entender(f"{casa} x {fora} | {mercado} | {sel} | @{_num(m.group(2)):.2f}", "")
    if tip.get("tipo") not in ("chance_dupla", "vencedor", "empate", "ambas"):
        return None
    tip.update(casa="Fintabet", odd=_num(m.group(2)), unidades=_limite_unidades(texto, _num(unid[0])), esporte="soccer",
               texto=" ".join(f"{texto or ''} {ocr}".split())[:600])
    return tip


def _bilhete_finta(texto, ocr):
    """Fintabet (finta.win, 23/11): "Operação simples - 1 seleção | Fernando Marcal - Mais de 1.5 | Faltas - Jogador 2.13 |
    Botafogo x São Paulo | Valor Retorno | R$ 100,00 R$ 213,00" ou "SIMPLES Odds total 1.81 | Conrad Wallem - Mais de 1.5 |
    Faltas - Jogador - Saint Louis City x Los Angeles FC". Prop de jogador de futebol: vira o texto de sempre
    ("Fulano mais de 1.5 faltas cometidas · A x B") para o leitor geral. Só simples; não entendeu inteiro -> None."""
    # o link diz quantas seleções o bilhete tem (24/11 Envios 19741: print cortado, sem a palavra "Simples" legível)
    n_link = None
    if l := re.search(r"finta\.win/\S*#ap=([\w-]+)", texto or "", re.I):
        try:
            cod = l.group(1)
            n_link = len(json.loads(base64.urlsafe_b64decode(cod + "=" * (-len(cod) % 4)))["s"])
        except Exception:
            n_link = None
    if n_link is not None and n_link != 1:
        return None
    if n_link != 1 and (not re.search(r"opera[cç][aã]o simples|\bsimples\b", ocr, re.I)
                        or re.search(r"m[uú]ltipla|combinada", ocr, re.I)):
        return None
    m = re.search(r"([A-Za-zÀ-ú][A-Za-zÀ-ú.' -]{2,40}?)\s+-\s+(mais|menos) de (\d+[.,]\d+)(?:\s+(\d+[.,]\d{2})(?:\s*x)?)?"
                  r"\s*\|\s*([A-Za-zÀ-ú ]+?)\s*-\s*jogador\b"
                  r"[^|]*?(?:\|\s*(?:\d+[.,]\d+\s*\|\s*)?)?(?:-\s*)?([A-Za-zÀ-ú.' ]+?\sx\s[A-Za-zÀ-ú.' ]+?)(?=\s*\d*\s*(?:\||$))",
                  ocr, re.I)
    if not m:
        return None
    nome, lado, linha, odd_sel, mercado, jogo = ((x or "").strip() for x in m.groups())
    mercado = mercado.lower()
    if re.fullmatch(r"faltas?", mercado):
        mercado = "faltas cometidas"  # "Faltas - Jogador" no futebol = faltas que ele comete
    odd = None
    if o := re.search(r"odds? total\s*(\d+[.,]\d+)", ocr, re.I):
        odd = _num(o.group(1))
    elif (v := re.search(r"R\$\s*([\d.]+,\d{2})\s*\|?\s*R\$\s*([\d.]+,\d{2})", ocr)):
        din = lambda x: _num(x.replace(".", "").replace(",", "."))
        odd = round(din(v.group(2)) / din(v.group(1)), 2) if din(v.group(1)) else None
    if not odd and odd_sel:  # cupom ainda sem valor ("R$ 0,00"): a odd ao lado da seleção
        odd = _num(odd_sel)
    if not odd and (o := re.search(r"-\s*jogador\s+(\d+[.,]\d{2})(?![\d.,])", ocr, re.I)):  # "Faltas - Jogador 3.37" (25/11 Envios 20155)
        odd = _num(o.group(1))
    unid = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not odd or not unid:
        return None
    # jogador de um nome só ("Vitao"): o leitor geral quer nome e sobrenome; lê com um "Joao" na frente e devolve o nome certo
    lido = nome if " " in nome else f"Joao {nome}"
    tip = entender(f"{unid.group(1)}u {lido} {lado} de {linha} {mercado} · {jogo} @{odd:.2f} fintabet", "")
    if lido != nome and tip.get("tipo") == "jogador":
        tip.update(jogador=nome, candidatos=[nome])
    if tip.get("tipo") != "jogador":
        return None
    tip.update(casa="Fintabet", odd=odd, esporte=tip.get("esporte") or "soccer", times=[x.strip() for x in jogo.split(" x ")],
               texto=" ".join(f"{texto or ''} {ocr}".split())[:600])
    return tip


def _bilhete_futamina(texto, ocr):
    """Print da Futamina: a leitura de sempre; se não der, tenta de novo com o rótulo novo do cupom convertido (16/11,
    Andershow): "1º período 1 · Mais de 1.5: Total 1 · Mais de 1.5" = total do 1º período; "Linhas do jogo Total · Menos
    de 67.5: Kadetten Schaffhausen total · ..." = total do jogo. (Converter SEMPRE estragava o 2% 12687, que já era lido.)"""
    if tip := _bilhete_futamina_1(texto, ocr):
        return tip
    novo = re.sub(r"[^|]*?(\d)\s*º\s*per[ií]odo[^|:]*:\s*Total[^|]*", r"\1º tempo - Total:", ocr or "", count=1, flags=re.I)
    novo = re.sub(r"Linhas do jogo Total[^:]*:[^|]*", "Total:", novo, count=1, flags=re.I)
    return _bilhete_futamina_1(texto, novo) if novo != ocr else None


def _bilhete_futamina_1(texto, ocr):
    """Print da Futamina (11/11; antes ia para as pendências marcado como e-sports). Dois formatos:
    - bilhete: "1º tempo - Total (mais opções): | Mais de 73.5 [235] | sax Santa Clara | nor North Texas | Hoje, 22:00 |
      FUTAMINA ... Aposta total R$ 125,00 | Ganho potencial R$ 293,75" (cada seleção = "mercado: seleção" + os 2 times);
    - histórico: "Simples - 10/11, 12:18 EM ABERTO | Menos de 144.5 [190] | Total de pontos 144.5 | Texas State x UT Rio
      Grande Valley | Cotação 1.90 | Valor apostado R$ 250,00 | Ganho potencial R$ 475,00".
    A odd é ganho ÷ valor (o OCR erra a odd do botão: "[235]", "€3"). O esporte não aparece: fica para a fonte que achar
    o jogo. Uma seleção que não der para entender -> None (não registra pela metade)."""
    # o logo sai "FUTAMINA", "FEUTAMINA", "PFUTAMINA" (2% 13111 virou "HULIGANI x FEUTAMINA", 12/11)
    # "CONFIRMANDO APOSTA AO VIVO... Jogo ao vivo: a cotação é conferida de novo" vem ANTES das seleções (Lemos 14712)
    ocr = re.sub(r"jogo ao vivo:\s*a cota[cç][aã]o[^|]*", " ", ocr or "", flags=re.I)
    corpo =re.split(r"cota[cç][aã]o\b|\w{0,2}utamina\b|\+10\b|\bapostas\b|aposta total|cota[cç][oõ]es atuais", ocr, flags=re.I)[0]
    segs = [s.strip() for s in corpo.split("|")]
    segs = [s for s in segs if len(re.findall(r"[A-Za-zÀ-ú0-9]", s)) >= 2]
    limpa_sel = lambda s: re.sub(r"\s*(?:[\[({€]|\bED\b|\bWw\b).*$|[^\wÀ-ú)+.]+$", "", _sem_lixo(s)).strip()
    selecoes = []  # (mercado, seleção, [time A, time B], "Hoje, 22:00" ou None)
    if re.search(r"\bem aberto\b|valor apostado", ocr, re.I):  # histórico
        segs = [s for s in segs if not re.search(r"\b(?:simples|m[uú]ltipla)\b.*\d|em aberto|aposta feita|apusta", s, re.I)]
        for i, s in enumerate(segs):
            if (m := re.fullmatch(r"(.+?)\s+x\s+(.+)", s)) and i >= 2:
                mercado, sel = limpa_sel(segs[i - 1]), limpa_sel(segs[i - 2])
                # "APOSTA FEITA!" com prop de jogador (Lemos 14-15/11): "8 Reed Sheppard - HOU Rockets 300) | Reb.-Ast
                # (incluindo Prorrogação) | HOU Rockets x WAS Wizards" = Reed Sheppard 8+ rebotes + assistências (Over 7.5)
                # (no segmento cru: o limpa_sel apaga o "8 " de um dígito só)
                if pj := re.fullmatch(r"(\d{1,2})\s+([A-Za-zÀ-ú'.\- ]+?)\s+-\s+[A-Z]{2,4}\s+[A-Za-zÀ-ú0-9 ]+?(?:\s+\d{2,3}\)?)?",
                                      re.sub(r"\s*\(.*$", "", segs[i - 2]).strip()):
                    nomes_est = {"pts": "pontos", "pontos": "pontos", "reb": "rebotes", "rebotes": "rebotes",
                                 "ast": "assistências", "assist": "assistências"}
                    est = [nomes_est[w] for w in re.findall(r"\b(pts|pontos|reb|rebotes|ast|assist)", segs[i - 1].lower())]
                    est = list(dict.fromkeys(est))
                    if est:
                        mercado, sel = f"{pj.group(2).strip()} {' + '.join(est)}", f"Mais de {int(pj.group(1)) - 0.5}"
                # "Ao vivo Chapecoense x Vasco da Gama": o selo de jogo ao vivo não é parte do nome (Lemos 14712)
                times = [re.sub(r"^ao vivo\s+", "", m.group(1).strip(), flags=re.I), m.group(2).strip()]
                selecoes.append((mercado, sel, times, None))
    else:  # bilhete
        hora = re.search(r"\b(hoje|amanh[aã]|\d{2}/\d{2}),?\s*(\d{1,2}):(\d{2})", corpo, re.I)
        segs = [s for s in segs if not re.search(r"\b(?:hoje|amanh[aã])\b|^\d{2}/\d{2}", s, re.I)]
        # escudo lido como sujeira antes do nome: "[x] Kadetten Schaffhausen", "4 FTC Telecom" (16/11)
        segs = [re.sub(r"^\W*(?:\[[^\]]{0,3}\]\s*|\(\d\)\s*|\d\s+(?=[A-Za-zÀ-ú]{2}))+", "", s) for s in segs]
        # cabeçalho = "mercado: seleção"; "9 coos O :" (o botão de odd lido como texto) não conta (2% 13114, 12/11)
        cab = [i for i, s in enumerate(segs) if re.search(r"(?:[A-Za-zÀ-ú)]{2}|\d)\s*:(?!\d{2})", s)]
        if not cab:
            return None
        # (o ano no fim é parte do nome: "Cantoria 2017", 14/11 Envios 14494)
        e_nome = lambda s: not re.search(r"\d|[*:\[\]€]", re.sub(r"\s(?:19|20)\d{2}$", "", s)) and \
            re.search(r"[A-Za-zÀ-ú]{3}", _sem_lixo(s) or "")
        for j, h in enumerate(cab):
            ini, fim = (0 if j == 0 else cab[j]), (cab[j + 1] if j + 1 < len(cab) else len(segs))
            nomes = [i for i in range(h + 1, fim) if e_nome(segs[i])]
            if len(nomes) < 2:
                return None
            a, b = nomes[-2:]
            cabeca = " ".join(segs[ini:a])
            mercado, sel = cabeca.split(":", 1) if ":" in cabeca else (cabeca, "")
            mercado = re.sub(r"linhas? d[oa] (?:jogo|partida)|\((?:mais|\d) op[cç][oõ]es\)", " ", _sem_lixo(mercado), flags=re.I)
            times = []
            for i in (a, b):
                nome = _sem_lixo(segs[i])
                w = nome.split()
                # "EM HBW Balingen-Weilstetten" / "DAN Dante Teramo" / "orE Ofek Shimanov": a sigla do escudo na frente
                # "na PlayTime" / "suc HULIGANI": sigla do escudo em minúscula na frente de nome de uma palavra só
                if len(w) >= 3 and len(w[0]) <= 3 or len(w) == 2 and len(w[0]) <= 3 and w[0][:1].islower():
                    nome = " ".join(w[1:])
                times.append(nome)
            selecoes.append((" ".join(mercado.split()), limpa_sel(sel), times, hora))
    # o OCR lê o mesmo bilhete 2-3 vezes ("Vencedor: CA Antoniano" x3, Envios 13379): a mesma seleção conta uma vez só
    unicas = []
    for s in selecoes:
        # (o OCR lê o nome de um jeito em cada cópia: "Xerez CD" / "yerez co" — basta um dos times bater)
        if not any(_norm(s[0]) == _norm(u[0]) and _norm(s[1]) == _norm(u[1]) and
                   any(_parecido(a, b) >= 0.6 for a in s[2] for b in u[2]) for u in unicas):
            unicas.append(s)
    selecoes = unicas
    if not selecoes:
        return None
    pernas = []
    for mercado, sel, times, hora in selecoes:
        # linha asiática dividida "0.0,-0.5" / "2.50,3.00" = a média (-0.25 / 2.75) (14/11 Envios 14482, 14510)
        meia = lambda m: f"{(_num(m.group(1)) + _num(m.group(2))) / 2:g}"
        mercado = re.sub(r"([+-]?\d+\.\d+),([+-]?\d+\.\d+)", meia, mercado)
        sel = re.sub(r"([+-]?\d+\.\d+),([+-]?\d+\.\d+)", meia, sel)
        # "Handicap -0.25: Vilanova Geltru" (o número no título, o time na seleção): vira "Handicap: Vilanova Geltru -0.25"
        if mhc := re.fullmatch(r"handicap\s+([+\-−]?\d+(?:[.,]\d+)?)", mercado.strip(), re.I):
            donos = [t for t in times if _norm(t) and _norm(sel).startswith(_norm(t))]
            if len(donos) != 1:
                return None
            mercado, sel = "Handicap", f"{donos[0]} {mhc.group(1).replace('−', '-')}"
        if not sel or not mercado or len(times) != 2 or not all(times):
            return None
        # "Total de games 8.5: Mais | 9 coos O :" (o "de 8.5" quebrou de linha e o OCR leu lixo do botão): a linha é a do mercado
        if (ml := re.search(r"(\d+[.,]5)\s*$", mercado)) and (ms := re.match(r"(mais|menos)\b(?!\s+de\s+\d)", sel, re.I)):
            sel = f"{ms.group(1)} de {ml.group(1)}"
        if re.search(r"\d", sel):  # "Total de gols 2.5 | Mais de 2.5": a linha repetida no mercado atrapalha a leitura
            mercado = re.sub(r"\s*-?\s*[+-]?\d+(?:[.,]\d+)?\s*$", "", mercado)
        # "Total de pontos | Menos de 144.5" é o total do JOGO ("pontos" sozinho o leitor toma por ponto de jogador)
        games = bool(re.search(r"total de (?:games|jogos)", mercado, re.I))
        gols = bool(re.search(r"\bgols\b", mercado, re.I))  # "Total de gols alternativo 5.5" = futebol (Lemos 14712)
        mercado = re.sub(r"total de (?:pontos|gols|games|jogos)\b", "Total", mercado, flags=re.I)
        p = _entender(f"{times[0]} x {times[1]} | {mercado} | {sel}", "")
        # "Cartões handicap asiático +0.5: Palmeiras +0.5" / "Escanteios handicap asiático +3.0: Albion FC +3.0" = handicap
        # de cartões/escanteios DO TIME (18/11 Envios 16586 virou "Cartões Over 0.5" duas vezes e deu green errado)
        mh = re.search(r"(escanteios|cantos|cart[oõ]es)\s+handicap|handicap\s+(?:asi[aá]tico\s+)?(?:de\s+)?(escanteios|cantos|cart[oõ]es)",
                       mercado, re.I)
        # (o 1º "Nome +0.5" da seleção: a cópia do OCR às vezes junta lixo do card depois, com o nome do outro time)
        hs = re.search(r"([A-Za-zÀ-ú][\wÀ-ú .'-]*?)\s*([+\-−]\d+(?:[.,]\d+)?)", sel)
        if mh and hs:
            nome_sel = _norm(hs.group(1))
            donos = [t for t in times if _norm(t) and (_norm(t) in nome_sel or _norm(t).split()[-1] in nome_sel.split())]
            dono = donos[0] if len(donos) == 1 else None  # nenhum ou os dois: não sei de quem é
            alvo = (mh.group(1) or mh.group(2)).lower()
            p = {"tipo": "handicap_cartoes" if alvo.startswith("cart") else "handicap_escanteios", "time": dono,
                 "handicap": _num(hs.group(2).replace("−", "-")), "periodo": "ft", "esporte": "soccer"}
        elif mh:
            return None
        elif re.search(r"empate anula|empate devolve", mercado, re.I):  # "Empate devolve aposta: Stade Payerne" (14/11)
            p["tipo"] = "dnb"
        elif re.fullmatch(r"empate", sel, re.I) and re.search(r"resultado|vencedor|1\s*x\s*2", mercado, re.I):
            p.update(tipo="empate", time=None)
        # "Linhas do jogo Total - Mais de 60.5: Bregenz Handball total - Mais de 60.5" é o total do JOGO (o nome do time
        # vem na seleção mesmo assim: Bregenz 34 x 35 Krems = 69 gols; 2% 12258 virou "total do Bregenz" e red). Total de
        # um time só quando o MERCADO cita o time.
        if p.get("tipo") == "time_total" and not _time_citado(re.sub(r"total.*", "", mercado, flags=re.I), times):
            p.update(tipo="total", time=None)
        elif p.get("tipo") == "total" and (dono := _time_citado(re.sub(r"total.*", "", mercado, flags=re.I), times)):
            p.update(tipo="time_total", time=dono)
        if games and p.get("tipo") == "total":  # "Total de games (2 opções)" = games do jogo de tênis
            p.update(tipo="total_games", esporte="tennis")
        if p.get("tipo") in ("vencedor", "handicap", "dnb"):  # o time é o da seleção, com o nome do jogo
            p["time"] = _time_citado(re.sub(r"\s*(?:vencedor|handicap.*|[+-]?\d.*)$", "", sel, flags=re.I), times)
        if not p.get("tipo") or p["tipo"] == "combo" or not _perna_completa(p):
            return None
        perna = {c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim", "set",
                                                     "amarelos", "com_empate", "empate", "europeu", "jogador", "candidatos", "stat")}
        # "1º set - Total de games 8.5: Mais": total do SET (na múltipla o entender() não marca o set de cada perna)
        if (ms := re.search(r"\b([1-5])\s*[ºo°]?\s*set\b", mercado, re.I)) and perna.get("tipo") in ("total", "total_games", "time_total", "handicap", "vencedor"):
            perna["set"] = int(ms.group(1))
            if perna["tipo"] == "total_games":  # games de UM set = o placar daquele set (6x4 = 10): é "total" com set
                perna["tipo"] = "total"
        # "Handicap da partida (games) -3.5" = handicap de GAMES (13/11 2% 13290/13295/13300 conferidos pelos sets: red errado)
        elif perna.get("tipo") == "handicap" and re.search(r"\((?:games|jogos)\)|handicap de (?:games|jogos)", mercado, re.I):
            perna["tipo"], games = "handicap_games", True
        # "Mapa 1 - Linha vence" (Team Spirit x FUT) = e-sports, vencedor do mapa 1 (bo3.gg desde 13/11)
        perna.update(esporte="esports" if re.search(r"\bmapa\s*[1-5I]\b", mercado, re.I) else
                     "tennis" if games else _esporte(f"{mercado} {sel}"), times=times)
        if perna.get("tipo") in ("handicap_escanteios", "handicap_cartoes"):
            perna["esporte"] = "soccer"
        if not perna["esporte"] and perna.get("tipo") == "total" and perna.get("periodo", "ft") == "ft" and \
                45 <= (perna.get("linha") or 0) <= 70:  # (1º tempo de basquete fica nessa faixa: 2% 12744 Over 73.5)
            perna["esporte"] = "handball"  # total 45 a 70 = handebol (13/11: 2% 12687 Selestat x Saran 61.5 sem esporte)
        if not perna["esporte"] and perna.get("tipo") == "jogador" and perna.get("stat") in ("PTS", "REB", "AST", "RA", "PA", "PR", "PRA"):
            perna["esporte"] = "basketball"  # "Dylan Harper - SA Spurs | Pontos (incluindo Prorrogação)" (Lemos 15180)
        if not perna["esporte"] and gols and perna.get("tipo") in ("total", "time_total"):
            perna["esporte"] = "soccer"
        if perna["esporte"] == "esports" and (mm :=re.search(r"\bmapa\s*([1-5I])\b", mercado, re.I)):
            perna["mapa"] = 1 if mm.group(1) in "Il" else int(mm.group(1))
        if hora:
            agora = datetime.now(BRT)
            dia = hora.group(1).lower()
            d = agora.date() if dia == "hoje" else agora.date() + timedelta(days=1) if dia.startswith("amanh") else \
                datetime(agora.year, int(dia[3:5]), int(dia[:2])).date()
            perna["inicio"] = datetime(d.year, d.month, d.day, int(hora.group(2)), int(hora.group(3))).isoformat()
        pernas.append(perna)
    # o OCR lê o card 2-3 vezes com o nome de um time diferente em cada ("EM Aruba" / "Aruba" / "aruba"): a mesma seleção
    # é uma só (14/11 Envios 14506/14557, 18/11 16586 viraram "múltipla" de pernas iguais, sem odd)
    sem = lambda p: {c: v for c, v in p.items() if c not in ("times", "inicio")}
    grupos = []  # [cópias da mesma seleção]
    for p in pernas:
        g = next((g for g in grupos if sem(p) == sem(g[0]) and any(_parecido(a, b) >= 0.6 for a in p["times"] for b in g[0]["times"])), None)
        if g:
            g.append(p)
        else:
            grupos.append([p])
    # os nomes que mais se repetem entre as cópias (14/11 Envios 14632: uma cópia leu "Skive FH x Mary.")
    pernas = []
    for g in grupos:
        contagem = {}
        for p in g:
            chave = tuple(_norm(x) for x in p["times"])
            contagem[chave] = contagem.get(chave, 0) + 1
        melhor = max(contagem.values())
        pernas.append(next(p for p in g if contagem[tuple(_norm(x) for x in p["times"])] == melhor))
    # card SIMPLES (sem "aposta total/ganho") com 2 seleções diferentes = cópias do OCR que não bateram (14/11 Envios 14482:
    # "Vilanova Geltru -0.25" + "VIL. -0.25"): não é múltipla; na dúvida não registra
    if len(pernas) > 1 and not re.search(r"aposta total|ganho (?:potencial|total)|valor apostado|m[uú]ltipla", ocr, re.I):
        return None
    base = {"casa": "Futamina", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": []}
    if len(pernas) == 1:
        tip = dict(pernas[0], **base)
    else:
        esp = "esports" if any(p["esporte"] == "esports" for p in pernas) else pernas[0]["esporte"]
        tip = dict(base, tipo="combo", pernas=pernas, periodo="ft", times=pernas[0]["times"], esporte=esp)
        if pernas[0].get("inicio"):
            tip["inicio"] = pernas[0]["inicio"]
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    din = lambda x: _num(x.replace(".", "").replace(",", "."))
    valor = re.search(r"(?:valor apostado|aposta total)\s*\|?\s*R[$S]\s*([\d.]+,\d{2})", ocr, re.I)
    ganho = re.search(r"ganho (?:potencial|total)\s*\|?\s*R[$S]\s*([\d.]+,\d{2})", ocr, re.I)
    if valor and ganho and din(valor.group(1)):
        tip["odd"] = round(din(ganho.group(1)) / din(valor.group(1)), 3)  # 188,50/100 = 1.885 (a cotação do print)
    elif len(pernas) == 1 and (botoes := {b for b in re.findall(r"(?:^|[\[|])\s*([1-9]\d{2})\s*(?=[\]|)]|$)", ocr)
                                          if 101 <= int(b) <= 999}) and len(botoes) == 1:
        # card simples (sem valor/ganho): a odd é o botão laranja, que o OCR lê sem o ponto ("[178]", "| 196 |")
        tip["odd"] = int(botoes.pop()) / 100
    if not tip.get("odd"):
        return None  # card sem a odd legível: não registra pela metade (vai para as não lidas)
    return tip


def _corridas_futamina(texto, ocr):
    """NFL na Futamina/Giro Certo (27/12 Lemos 51668): "Corridas do jogador: Bhayshul Tuten Mais de 13.5" = corridas
    TENTADAS (RUSH_ATT); "Jardas corridas do jogador" = RUSH_YDS. A legenda do admin dizia "MÚLTIPLA ... Dallas Cowboys
    vence", mas o print é SIMPLES (os 2 times são só o jogo). Só vale se o print tiver essa única seleção, com o mesmo
    jogador e a mesma linha da legenda; outro mercado no print = não registra."""
    prop = r"\b(jardas\s+)?corridas do jogador:\s*"
    m = re.search(prop + r"([A-Za-zÀ-ú'.\- ]+?)\s+(mais|menos) de (\d+[.,]5)\b", " ".join((texto or "").split()), re.I)
    jogo = re.search(r"🏈\s*([^\n]+?)\s+x\s+([^\n]+)", texto or "")
    odd = re.search(r"@\s*(\d+[.,]\d+)", texto or "")
    uni = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*u\b", texto or "")
    if not (m and jogo and odd and uni and ocr):
        return None
    times, nome, linha = [jogo.group(1).strip(), jogo.group(2).strip()], m.group(2).strip(), _num(m.group(4))
    plano = " ".join(ocr.replace("|", " ").split())
    cabs = re.findall(prop + r"([A-Za-zÀ-ú'.\-]+)", plano, re.I)
    lados = re.findall(r"\b(mais|menos) de (\d+(?:[.,]\d+)?)", plano, re.I)
    if not cabs or not lados or len(re.findall(r"[A-Za-zÀ-ú)]{2}\s*:", plano)) != len(cabs) or \
            any(bool(j) != bool(m.group(1)) or _parecido(n, nome.split()[0]) < 0.7 for j, n in cabs) or \
            any(l.lower() != m.group(3).lower() or _num(v) != linha for l, v in lados) or \
            not all(_norm(t) in _norm(plano) for t in times) or \
            re.search(r"vencedor|resultado|moneyline|handicap|spread|\btotal\b|\d+\s*sele[cç]", plano, re.I):
        return None
    return {"esporte": "football", "casa": "Futamina", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": [],
            "unidades": _num(uni.group(1)), "odd": _num(odd.group(1)), "times": times, "tipo": "jogador", "jogador": nome,
            "candidatos": [nome], "stat": "RUSH_YDS" if m.group(1) else "RUSH_ATT",
            "lado": "over" if m.group(3).lower() == "mais" else "under", "linha": linha, "periodo": "ft"}


def _multipla_girocerto(texto, ocr):
    """Bilhete da GiroCerto ("Multipla - 9 seleções | Gols no 1° tempo 0.5 1.17 | Mais de 0.5 | Galatasaray x VfB Stuttgart
    | ... | Cotacao total 5.323"): cada seleção é "mercado [odd] | seleção | Time A x Time B" (CR7 VIP 6407, 03/11).
    Uma seleção que não der para entender -> None."""
    if not re.search(r"m[uú]ltipla\s*-\s*\d+\s*sele", ocr or "", re.I) or not re.search(r"cota[cç][aã]o total", ocr or "", re.I):
        return None
    corpo = re.split(r"cota[cç][aã]o total", ocr, flags=re.I)[0].replace("1°", "1º").replace("2°", "2º")
    sels = re.findall(r"([^|]+?)\s*(?:\d+\.\d{2})?\s*\|\s*((?:mais|menos) de \d+[.,]\d+)\s*\|\s*([^|]+?\sx\s[^|]+?)\s*(?=\||$)", corpo, re.I)
    m = re.search(r"m[uú]ltipla\s*-\s*(\d+)\s*sele", ocr, re.I)
    if len(sels) < 2 or int(m.group(1)) != len(sels):
        return None
    pernas = []
    for mercado, sel, jogo in sels:
        mercado = re.sub(r"^.*?(?:em aberto|sele[cç][oõ]es)\s*", "", mercado.strip(), flags=re.I)
        times = [x.strip() for x in jogo.split(" x ")]
        p = entender("", f"{times[0]} x {times[1]} | {mercado} | {sel}")
        if not p.get("tipo") or p["tipo"] == "combo" or not _perna_completa(p) or len(times) != 2:
            return None
        if re.search(r"1º tempo", mercado) and p.get("periodo") != "1t":
            return None
        perna = {c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim",
                                                     "amarelos", "com_empate", "empate", "europeu", "jogador", "candidatos", "stat")}
        perna.update(esporte="soccer", times=times)
        pernas.append(perna)
    tip = {"esporte": "soccer", "casa": "GiroCerto", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": [],
           "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"]}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    if m := re.search(r"cota[cç][aã]o total\s*\|?\s*(\d+[.,]\d+)|(\d+[.,]\d+)\s*\|\s*cota[cç][aã]o total", ocr, re.I):
        tip["odd"] = _num(m.group(1) or m.group(2))
    return tip


def _multipla_luckvolt(texto, ocr, recebida=None):
    """Bilhete da LuckVolt ("Multipla - 3 seleções | 04/11/2026, 09:21 | o Real Madrid 1.22 | Resultado final |
    AEK Athens FC x Real Madrid Hoje, 14:45 | ... | Apostado Odd Retorno possível | R$ 150,00 1.75 R$ 263,06").
    A data do topo é quando a APOSTA foi feita; o jogo é o "Hoje, 14:45". (CR7 VIP 6812, 04/11: virou simples
    "AEK vence" e foi ligada ao jogo Sub-19 das 9h.) Uma seleção que não der para entender -> None."""
    if not re.search(r"m[uú]ltipla\s*-\s*\d+\s*sele", ocr or "", re.I) or not re.search(r"retorno poss[ií]vel", ocr or "", re.I):
        return None
    corpo = re.split(r"aposte tamb[eé]m|apostado\s+odd", ocr, maxsplit=1, flags=re.I)[0]  # (o OCR lê o cartão 2x)
    sels = re.findall(r"\|\s*\W{0,2}\w?\s+([^|]+?)\s+(\d+[.,]\d{2})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?\s+x\s+[^|]+?)\s+"
                      r"(hoje|amanh[ãa]|\d{2}/\d{2}(?:/\d{2,4})?),?\s*(\d{1,2}:\d{2})", corpo, re.I)
    m = re.search(r"m[uú]ltipla\s*-\s*(\d+)\s*sele", ocr, re.I)
    if len(sels) < 2 or int(m.group(1)) != len(sels):
        return None
    base = datetime.fromisoformat(recebida).astimezone(BRT) if recebida else datetime.now(BRT)
    pernas = []
    for sel, odd, mercado, jogo, dia, hora in sels:
        times = [x.strip() for x in re.split(r"\s+x\s+", jogo, maxsplit=1)]
        p = entender("", f"{times[0]} x {times[1]} | {mercado} | {sel}")
        if not p.get("tipo") or p["tipo"] == "combo" or not _perna_completa(p) or len(times) != 2:
            return None
        if p.get("time") and _nota_nome(p["time"], sel) < 0.8:
            return None  # o time escolhido tem que ser o da seleção
        d = base.date() + timedelta(days=1) if dia.lower().startswith("amanh") else base.date() if dia.lower() == "hoje" else \
            datetime(int(dia[6:]) if len(dia) > 5 else base.year, int(dia[3:5]), int(dia[:2])).date()
        perna = {c: v for c, v in p.items() if c in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim",
                                                     "amarelos", "com_empate", "empate", "europeu", "jogador", "candidatos", "stat")}
        perna.update(esporte="soccer", times=times, odd=_num(odd),
                     inicio=datetime.combine(d, datetime.strptime(hora, "%H:%M").time()).isoformat())
        pernas.append(perna)
    tip = {"esporte": "soccer", "casa": "LuckVolt", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": [],
           "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"], "inicio": pernas[0]["inicio"]}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    produto = 1.0
    for x in pernas:
        produto *= x["odd"]
    if m := re.search(r"R\$\s*[\d.,]+\s+(\d+[.,]\d{2,3})\s+R\$", ocr):
        tip["odd"] = _num(m.group(1))
    tip["odd"] = tip.get("odd") or round(produto, 2)
    if abs(tip["odd"] - produto) > 0.05 * produto:
        return None  # odd total não bate com as seleções: leitura duvidosa
    return tip


def _tripla_copawin(texto, ocr):
    """Tripla do 1º tempo da CopaWin pelo PRINT, quando o link não é de bilhete (25/11 Envios 20185, /match/...): "3 SELEÇÕES
    COMBINADAS 1.56 | Barcelona | Vencedor do 1º Tempo - Sabah FC vs Barcelona - 1.20 | Não | Ambas Marcam (1º Tempo) - ... |
    Barcelona | Primeiro a Marcar - ...". Odd = a do topo. As três seleções inteiras e do mesmo jogo, ou None."""
    topo = re.search(r"3\s*sele[cç][oõ]es combinadas\s*\|?\s*(\d+[.,]\d{2})(?!\d)", ocr or "", re.I) or         re.search(r"odd combinada:?\s*(\d+[.,]\d{2})(?!\d)", ocr or "", re.I)
    unid = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not (topo or re.search(r"3\s*sele[cç][oõ]es combinadas\W{0,3}\s*\w{2,4}\s+ajustada", ocr or "", re.I)) or len(unid) != 1:
        return None
    # OCR que quebra a linha ("Marseille vs Levski | Sofia", "FC Salzburg vs | Ararat Armenia") e lê "1º" como "T°" (26/11 Envios 20845/20848)
    ocr = re.sub(r"\s+vs\.?\s*\|\s*", " vs ", ocr or "", flags=re.I)
    ocr = re.sub(r"(Marca o )[TlI|](?=[º°ª])", r"\g<1>1", ocr, flags=re.I)
    # nome do time cortado pela linha: "(1º Tempo) - Union Saint | Gilloise vs ..." e "vs Lech | Poznan - 1.33" (26/11 Envios 20850)
    ocr = re.sub(r"((?:\)|\bGol)\s*-\s*[^|]+?)\s*\|\s*(?=[^|]+?\s+vs\s)", r"\1 ", ocr, flags=re.I)
    ocr = re.sub(r"(\s+vs\s+[^|]+?)\s*\|\s*([^|\d\W][^|]*?\s+-\s+\d)", r"\1 \2", ocr, flags=re.I)
    ant = r"(?:^|\||\d[.,]\d{2}\s)\W*([A-Za-zÀ-ú0-9][^|]*?)\W*\|(?:\s*[^\w|]{0,4}\s*\|)?\s*[^\w|]{0,3}\s*"
    jogo = r"\s*[-·]\s*([^|]+?)\s+vs\.?\s+([^|]+?)\s*(?:\||-\s*\||[-·]\s*\d)"
    v = re.search(ant + r"(?:Vencedor do|Resultado \(?)\s*1[º°ª\W]{0,2}\s*Tempo\)?" + jogo, ocr, re.I)
    a = re.search(ant + r"Ambas(?: as Equipes)? Marcam\s*\(1[º°ª\W]{0,2}\s*Tempo\)" + jogo, ocr, re.I)
    g = re.search(ant + r"(?:Primeiro a Marcar|Qual Time Marca o 1[º°ª\W]{0,2} Gol)" + jogo, ocr, re.I)
    sn = (_norm(a.group(1)).split() or [""])[-1] if a else ""  # "o Não": o "o" é o ícone lido pelo OCR
    if not (v and a and g) or sn not in ("nao", "sim"):
        return None
    if not topo:  # "3 SELEÇÕES COMBINADAS Odd ajustada" sem o número (23/11 Envios 18996): 1 + 68% do lucro do produto
        odds = [re.match(r"(\d+[.,]\d{2})(?!\d)", ocr[m.end() - 1:]) for m in (v, a, g)]
        if not all(odds):
            return None
        produto = _num(odds[0].group(1)) * _num(odds[1].group(1)) * _num(odds[2].group(1))
        topo = re.match(r"(.*)", f"{1 + 0.68 * (produto - 1):.2f}")
    times = [v.group(2).strip(), v.group(3).strip()]
    mesmo = lambda x, y: _parecido(x, y) >= 0.8 or (len(_norm(x)) >= 4 and _norm(y).startswith(_norm(x)))  # "Levski" | "Sofia"
    if any(not mesmo(m.group(2), times[0]) or not mesmo(m.group(3), times[1]) for m in (a, g)):
        return None
    t1, t2 = _time_citado(v.group(1), times), _time_citado(g.group(1), times)
    if not t1 or not t2:
        return None
    base = {"esporte": "soccer", "times": times}
    return {"tipo": "combo", "pernas": [dict(base, periodo="1t", tipo="vencedor", time=t1),
                                        dict(base, periodo="1t", tipo="ambas", sim=sn == "sim"),
                                        dict(base, periodo="ft", tipo="primeiro_gol", time=t2)],
            "periodo": "ft", "times": times, "odd": _num(topo.group(1)), "casa": "CopaWin", "esporte": "soccer", "alternativas": [],
            "unidades": _num(unid[0]), "texto": " ".join(f"{texto or ''} {ocr}".split())[:600]}


def _vencedor_luckvolt(texto, ocr):
    """Simples da LuckVolt de VENCEDOR (08/12 Envios 28320 "Brondby Sub-21 2.08 | Resultado final | Fulham Sub-21 x Brondby
    Sub-21 Hoje, 16:00" virou Fulham; 28301 "Frederikshavn 2.35 | Vencedor (com prorrogação) | Herlev x Frederikshavn" virou
    o jogo "Odd x Retorno possível"). A seleção vem ANTES da odd; o mercado logo depois; o jogo depois do mercado."""
    sels = re.findall(r"(?:^|\|)\s*([^|]{2,60}?)\s+(\d+[.,]\d{2})\s*\|\s*(resultado final|vencedor(?:\s*\(com prorroga\w*\))?)"
                      r"\s*\|\s*([^|]+?\s+x\s+[^|]+?)\s*\|?\s*(?:hoje|amanh[ãa]|\d{2}/\d{2}(?:/\d{2,4})?),?\s*\d{1,2}:\d{2}",
                      ocr or "", re.I)
    limpa = lambda x: re.sub(r"^[^\wÀ-ú]*(?:(?!FC\b|SC\b|AC\b|CD\b|CF\b|SV\b|FK\b|NK\b|AS\b|US\b|SL\b)(?:[A-Za-z]{1,2}|\d{1,3})[^\w\s]+\s*)?",
                             "", x.strip()).strip()
    achadas = set()
    for sel, odd, mercado, jogo in sels:
        times = [limpa(x) for x in re.split(r"\s+x\s+", jogo, maxsplit=1)]
        if len(times) != 2 or not all(len(_norm(x)) >= 3 for x in times):
            continue
        sel = limpa(sel)
        if re.fullmatch(r"empate|x|draw", _norm(sel)):
            achadas.add(("empate", None, _num(odd), mercado.lower()[:3], tuple(times)))
            continue
        notas = [_parecido(sel, x) for x in times]
        i = max(range(2), key=lambda k: notas[k])
        if notas[i] < 0.75 or notas[1 - i] >= notas[i] - 0.15:
            continue
        achadas.add(("vencedor", times[i], _num(odd), mercado.lower()[:3], tuple(times)))
    if len({(a[0], a[1], a[2]) for a in achadas}) != 1:
        return None  # nenhuma ou mais de uma aposta diferente (o OCR lê o mesmo cartão 2x)
    tipo, dono, odd, mercado, times = sorted(achadas)[0]
    tip = {"tipo": tipo, "times": list(times), "odd": odd, "periodo": "ft", "casa": "LuckVolt", "alternativas": [],
           "texto": " ".join(f"{texto or ''} {ocr}".split())[:600]}
    if dono:
        tip["time"] = dono
    if mercado == "res":  # "Resultado final" (com empate) = futebol; "Vencedor (com prorrogação)" fica para o vínculo achar
        tip["esporte"] = "soccer"
    elif tipo == "empate":
        return None
    return tip


def _jogador_luckvolt(texto, ocr):
    """Simples da LuckVolt de PROP de jogador (14/12 Envios 35673 "o Danny Wolf - 7+ 2.69 | Rebotes do jogador | Detroit
    Pistons x Brooklyn Nets Hoje, 21:00": o leitor geral pegava o logo "Luck Vest Aberta" como jogador e a hora em que a
    aposta foi feita como a do jogo). "N+" = Over N-0,5. Só com uma leitura só (o OCR lê o cartão 2x)."""
    sels = re.findall(r"(?:^|\|)\s*(?:[o©°•@]\s+)?([A-ZÀ-Ú][\wÀ-ú'.\-]+(?:\s+[A-ZÀ-Úa-zà-ú][\wÀ-ú'.\-]+){0,3})\s*[-–:]\s*(\d{1,3})\+"
                      r"\s*\|?\s*(\d+[.,]\d{2})?\s*\|?\s*(\d+[.,]\d{2})?\s*\|\s*([^|]*?do jogador)\s*\|\s*"
                      r"([^|]+?\s+x\s+[^|]+?)\s*\|?\s*((?i:hoje|amanh[ãa])|\d{2}/\d{2}(?:/\d{2,4})?),?\s*(\d{1,2}:\d{2})", ocr or "")
    limpa = lambda x: re.sub(r"^[^\wÀ-ú]*(?:(?!FC\b|SC\b|AC\b|CD\b|CF\b|SV\b|FK\b|NK\b|AS\b|US\b|SL\b)(?:[A-Za-z]{1,2}|\d{1,3})[^\w\s]*\s+)?",
                             "", x.strip()).strip()
    achadas = set()
    for nome, n, o1, o2, mercado, jogo, dia, hora in sels:
        stat = _stat_de(mercado.lower())
        times = tuple(limpa(x) for x in re.split(r"\s+x\s+", jogo, maxsplit=1))
        if not stat or len(times) != 2 or not all(len(_norm(x)) >= 3 for x in times) or \
                re.search(r"luck|aberta|cupom|apostad|retorno", nome, re.I):
            continue
        achadas.add((nome.strip(), int(n), _num(o1 or o2) if (o1 or o2) else None, stat, times, dia.lower(), hora))
    if len({(a[0], a[1], a[3]) for a in achadas}) != 1:
        return None
    odds = {a[2] for a in achadas if a[2]}
    nome, n, _, stat, times, dia, hora = sorted(achadas, key=lambda a: a[2] is None)[0]
    tip = {"tipo": "jogador", "jogador": nome, "stat": stat, "lado": "over", "linha": n - 0.5, "times": list(times),
           "odd": max(odds) if len(odds) == 1 else None, "periodo": "ft", "casa": "LuckVolt", "alternativas": [],
           "texto": " ".join(f"{texto or ''} {ocr}".split())[:600]}
    if stat in ("REB", "AST", "PTS", "PRA", "PR", "PA", "RA", "3PM", "STL", "BLK", "DD", "TD", "FTM", "FTA", "PF",
                "3PA", "2PA", "2PM", "FGA"):
        tip["esporte"] = "basketball"
    feita = re.search(r"aposta\s+simples\s*\|\s*(\d{2})/(\d{2})/(\d{4}),?\s*\d{1,2}:\d{2}", ocr or "", re.I)
    if feita and dia in ("hoje", "amanhã", "amanha"):
        d0 = datetime(int(feita.group(3)), int(feita.group(2)), int(feita.group(1))) + timedelta(days=0 if dia == "hoje" else 1)
        h, mi = map(int, hora.split(":"))
        tip["inicio"] = d0.replace(hour=h, minute=mi).isoformat(timespec="seconds")
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    return tip


def _gols_time_luckvolt(texto, ocr):
    """Simples da LuckVolt com total de gols de UM time (03/12 Envios 23926/23901: "Aposta simples | ... | o Mais de 0.5 |
    2.00 | Gols do AnkaragucU | (RO Ankaragiicii x Gençlerbirligi S.K. | Hoje, 12:00 | Apostado Odd ..."). O leitor
    genérico achava que "Apostado Odd"/"Luck Veslt Aberta" era um JOGADOR marcando gol. Sem certeza do time -> None."""
    if not re.search(r"aposta\s+simples", ocr or "", re.I):
        return None
    # 06/12 (Envios 27153): "Total de gols do Anaheim Ducks - 3º período" (hóquei: período vira "quarto" 1-3)
    # 07/12 (Envios 27379): "Cartões do Sassuolo" (e "Escanteios do X") = cartões/escanteios do TIME; o leitor genérico
    # pegava "Odd x Retorno possivel" como o jogo
    sels = re.findall(r"(mais|menos)\s+de\s+(\d+(?:[.,]\d+)?)\s*\|?\s*(\d+[.,]\d{2})\s*\|\s*(?:total\s+de\s+)?"
                      r"(gols|cart(?:õ|o)es|escanteios)\s+d[oa]\s+"
                      r"([^|]+?)(?:\s*[-–·]\s*(\d)\s*[º°o]?\s*(per[ií]odo|tempo))?\s*\|\s*"
                      r"([^|]+?\s+x\s+[^|]+?)\s*\|?\s*(?:hoje|amanh[ãa]|\d{2}/\d{2}(?:/\d{2,4})?),?\s*\d{1,2}:\d{2}", ocr, re.I)
    if not sels or len({(s[0].lower(), s[1], s[2], s[3].lower()[:4], _norm(s[4]), s[5], s[6].lower()) for s in sels}) != 1:
        return None  # nenhuma ou mais de uma aposta diferente (o OCR lê o mesmo cartão 2x: igual não conta)
    lado, linha, odd, mercado, dono_txt, num_per, qual_per, jogo = sels[0]
    mercado = mercado.lower()
    hoquei = bool(num_per) and qual_per.lower().startswith("per")
    if hoquei and not mercado.startswith("gol"):
        return None
    if num_per and (not 1 <= int(num_per) <= 3 or not hoquei and num_per != "1"):
        return None  # período fora de 1-3 / 2º tempo do futebol: sem conferência
    limpa = lambda x: re.sub(r"^[^\wÀ-ú]*(?:(?!FC\b|SC\b|AC\b|CD\b|CF\b|SV\b|FK\b|NK\b|AS\b|US\b|SL\b)(?:[A-Za-z]{1,2}|\d{1,3})[^\w\s]*\s+)?",
                             "", x.strip()).strip()
    times = [limpa(x) for x in re.split(r"\s+x\s+", jogo, maxsplit=1)]
    if len(times) != 2 or not all(len(_norm(x)) >= 3 for x in times):
        return None
    notas = [_parecido(dono_txt, x) for x in times]
    i = max(range(2), key=lambda k: notas[k])
    if notas[i] < 0.6 or notas[1 - i] >= notas[i] - 0.15:
        return None  # não dá para saber de qual time são os gols
    tip = {"tipo": "time_total", "time": times[i], "times": times, "lado": "over" if lado.lower() == "mais" else "under",
           "linha": _num(linha), "odd": _num(odd), "periodo": "ft", "esporte": "soccer", "casa": "LuckVolt", "alternativas": [],
           "texto": " ".join(f"{texto or ''} {ocr}".split())[:600]}
    if not mercado.startswith("gol"):
        tip["tipo"] = "escanteios" if mercado.startswith("esc") else "cartoes"
    if hoquei:
        tip.update(esporte="hockey", quarto=int(num_per))
    elif num_per:
        tip["periodo"] = "1t"
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    return tip


def _multipla_copawin_v3(texto, ocr):
    """Múltipla da CopaWin no layout de dez/2026 (wncopa.com): "9 SELECOES COMBINADAS 89.82 | o Athletico-PR 1.53 |
    Resultado Final (90 min) : Athletico-PR vs Sao | Paulo | o Bahia 1.95 | Resultado Final (90 min) - Bahia vs
    Atletico-MG | ... | Odds total (correlação ajustada) 89.82 | Valor apostado R$ 30,00". O 2º time às vezes quebra de
    linha ("Sao | Paulo"). 03/12 Envios 23292 virou "Total de gols Over 18" (o "+18 Jogue com responsabilidade" do
    rodapé). Uma seleção que não der para entender, ou o nº de seleções não bater -> None (não registra pela metade)."""
    o = ocr or ""
    topo = re.search(r"(\d+)\s*sele[cç][oõ]es combinadas\s*\|?\s*(\d+[.,]\d{2})(?!\d)", o, re.I)
    if not topo or not re.search(r"odds? total", o, re.I):
        return None
    qtd, odd = int(topo.group(1)), _num(topo.group(2))
    corpo = re.split(r"\|\s*odds? total", o[topo.end():], maxsplit=1, flags=re.I)[0]  # 1ª leitura do OCR
    pedacos = [p.strip() for p in corpo.split("|") if p.strip()]
    cab = re.compile(r"^\W{0,3}\s*(?:[oe]\s+)?([^\d|]{2,50}?)\s+(\d+[.,]\d{2})$")  # "o Athletico-PR 1.53" ("o"/"e" = bolinha)
    sels, i = [], 0
    while i < len(pedacos):
        mc = cab.match(pedacos[i])
        if not mc or i + 1 >= len(pedacos):
            i += 1
            continue
        mm = re.match(r"(.+?)\s*[·:\-]\s*(.+?)\s+vs\.?(?:\s+(.*))?$", pedacos[i + 1])  # "Bragantino vs" | "Fluminense"
        if not mm:
            return None
        b, j = (mm.group(3) or "").strip(), i + 2
        while j < len(pedacos) and not cab.match(pedacos[j]):  # 2º time quebrado na linha de baixo
            b = f"{b} {pedacos[j]}".strip()
            j += 1
        sels.append((mc.group(1).strip(), mm.group(1).strip(), mm.group(2).strip(), b, _num(mc.group(2))))
        i = j
    if len(sels) != qtd or qtd < 2:
        return None
    pernas = []
    for sel, mercado, a, b, od in sels:
        times = [a, b]
        if re.search(r"resultado final|vencedor da partida|\b1x2\b", mercado, re.I) and \
                not re.search(r"tempo|sem empate|chance dupla|dupla", mercado, re.I):
            if _norm(sel) == "empate":
                p = {"tipo": "empate", "periodo": "ft"}
            elif dono := _time_citado(sel, times):
                p = {"tipo": "vencedor", "time": dono, "periodo": "ft"}
            else:
                return None
        else:
            p = entender("copawin", f"{a} x {b} | {mercado} | {sel}")
            if not p.get("tipo") or p["tipo"] == "combo" or not _perna_completa(p):
                return None
            p = {k: v for k, v in p.items() if k in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim",
                                                     "amarelos", "com_empate", "empate", "europeu", "jogador", "candidatos",
                                                     "stat")}
            if re.search(r"1º\s*tempo|1\s*tempo", mercado, re.I):
                p["periodo"] = "1t"
        p.update(esporte="soccer", times=times, odd=od)
        pernas.append(p)
    tip = {"esporte": "soccer", "casa": "CopaWin", "texto": " ".join(f"{texto or ''} {o}".split())[:600], "alternativas": [],
           "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"], "odd": odd}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    return tip


def _multipla_copawin_lista(texto, ocr):
    """Múltipla da CopaWin em lista ("Aposta Múltipla | Odd combinada: 2.14 | 2 SELEÇÕES COMBINADAS | Lion City |
    Vencedor (sem empate) - Lion City vs Adelaide United - 1.53 | Empate ou Flamengo W | Chance Dupla (1º Tempo) - Bahia W
    vs Flamengo W - 1.40 | Aposta R$ 225,00 | Retorno Potencial R$ 481,95"). Envios Cúpula 6534, 03/11.
    Uma seleção que não der para entender -> None (não registra pela metade)."""
    if not re.search(r"odd combinada", ocr or "", re.I):
        return None
    corpo = re.split(r"\|\s*(?:aposta\s*)?R\$", ocr, maxsplit=1, flags=re.I)[0]  # (o OCR lê o cartão 2x: fica a 1ª)
    sels = re.findall(r"\|\s*[^\w|]{0,3}\s*([^|]+?)\s*\|\s*([^|]+?)\s+-\s+([^|]+?)\s+vs\.?\s+([^|]+?)\s+-\s+(\d+[.,]\d+)\s*(?=\||$)", corpo)
    m = re.search(r"(\d+)\s*sele[cç][oõ]es", corpo, re.I)
    if len(sels) < 2 or (m and int(m.group(1)) != len(sels)):
        return None
    pernas = []
    for sel, mercado, a, b, _ in sels:
        mercado = mercado.replace("°", "º")
        times = [a.strip(), b.strip()]
        if re.search(r"vencedor\s*\(?sem empate|empate anula", mercado, re.I):
            # "Vencedor (sem empate) | Lion City": a palavra "empate" fazia virar aposta no empate
            dono = _time_citado(sel, times)
            p = {"tipo": "dnb", "time": dono, "periodo": "ft"} if dono else {}
        else:
            p = entender("copawin", f"{times[0]} x {times[1]} | {mercado} | {sel.strip()}")
        if not p.get("tipo") or p["tipo"] == "combo" or not _perna_completa(p):
            return None  # ("Menos Ti" lido pelo OCR: o leitor do cartão usa a 2ª leitura, "Menos 11")
        if re.search(r"1º\s*tempo|1\s*tempo", mercado, re.I):
            p["periodo"] = "1t"
        perna = {k: v for k, v in p.items() if k in ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim",
                                                     "amarelos", "com_empate", "empate", "europeu", "jogador", "candidatos", "stat")}
        perna.update(esporte="soccer", times=times)
        pernas.append(perna)
    tip = {"esporte": "soccer", "casa": "CopaWin", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": [],
           "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"]}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    if m := re.search(r"odd combinada:?\s*(\d+[.,]\d+)", ocr, re.I):
        tip["odd"] = _num(m.group(1))
    return tip


PAISES_PT = ("Albânia", "Alemanha", "Andorra", "Argentina", "Armênia", "Austrália", "Áustria", "Azerbaijão", "Bélgica",
             "Bielorrússia", "Bósnia", "Brasil", "Bulgária", "Cazaquistão", "Chile", "Chipre", "Colômbia", "Croácia",
             "Dinamarca", "Escócia", "Eslováquia", "Eslovênia", "Espanha", "Estônia", "Equador", "Estados Unidos", "Finlândia",
             "França", "Gales", "Geórgia", "Gibraltar", "Grécia", "Holanda", "Hungria", "Ilhas Faroe", "Inglaterra", "Irlanda",
             "Irlanda do Norte", "Islândia", "Israel", "Itália", "Japão", "Kosovo", "Letônia", "Liechtenstein", "Lituânia",
             "Luxemburgo", "Macedônia do Norte", "Malta", "Marrocos", "México", "Moldávia", "Montenegro", "Noruega", "Paraguai",
             "Peru", "Polônia", "Portugal", "Romênia", "Rússia", "San Marino", "Sérvia", "Suécia", "Suíça", "Tchéquia",
             "Turquia", "Ucrânia", "Uruguai", "Venezuela")


def _multipla_cloudbet(texto, ocr):
    """Múltipla da Cloudbet em português ("7 Confrontos @ 195 | ... | [8] Arménia v Chipre oO | Arménia @ 3.55 |
    Match Odds Period First Halt | ... | Rep. Checa v Espanha | Acima 3.25 @ 2.09 | Total Goals"). Envios Cúpula
    13073/13078 (Bika, 12/11). O OCR lê o bilhete 2-3 vezes, cada vez com erros diferentes ("itáxa"/"trata v França",
    "Sim E 1.43", "Acima 3.5 O 216"): cada perna vale por votação entre as leituras, e o nome de seleção é corrigido
    pela lista de países. Odd = produto das seleções. Uma perna que não der para entender -> None."""
    import difflib
    from collections import Counter
    m = re.search(r"(\d+)\s*confrontos\s*[@©O]", ocr or "", re.I)
    if not m:
        return None
    n = int(m.group(1))
    leituras = re.split(r"\d+\s*confrontos\s*[@©O]", ocr, flags=re.I)[1:]
    sem_ac = lambda s: unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()

    def pais(nome):
        nome = re.sub(r"^rep(?:[uú]blica)?\.?\s*(?:checa|tcheca)$", "Tchéquia", nome.strip(), flags=re.I)
        melhor = max(PAISES_PT, key=lambda p: difflib.SequenceMatcher(None, sem_ac(p), sem_ac(nome)).ratio())
        return melhor if difflib.SequenceMatcher(None, sem_ac(melhor), sem_ac(nome)).ratio() >= 0.7 else None

    lidas = []  # por leitura: [(time A, time B, seleção, odd, mercado)]
    for lt in leituras:
        segs = [s.strip() for s in lt.split("|")]
        pernas, i = [], 0
        while i < len(segs) - 2:
            jogo = re.search(r"([A-Za-zÀ-ú][\wÀ-ú. ]*?)\s+v\s+([A-Za-zÀ-ú][\wÀ-ú. ]*?)(?:\s+[\W oO]{1,3})?$",
                             re.sub(r"^\W*(?:\[\d\]|\w{0,2}\W?\))\s*", "", segs[i]))
            j = i + 1
            while j < len(segs) and re.fullmatch(r"\W{0,2}", segs[j]):  # "©" sozinho entre o jogo e a seleção
                j += 1
            sel = re.fullmatch(r"(.*?\S)\s+[^\w\s]{0,2}[@OoE©]?[^\w\s]{0,2}\s*(\d[.,]?\d{1,2})", segs[j]) if jogo and j < len(segs) - 1 else None
            if jogo and sel and re.search(r"total|teams|odds", segs[j + 1], re.I):
                odd = sel.group(2).replace(",", ".")
                odd = float(odd if "." in odd else odd[0] + "." + odd[1:])
                pernas.append((jogo.group(1), jogo.group(2), sel.group(1), odd, segs[j + 1].lower()))
                i = j + 2
            else:
                i += 1
        if len(pernas) == n:
            lidas.append(pernas)
    if not lidas:
        return None
    pernas = []
    for k in range(n):
        votos = lambda c: Counter(x[k][c] for x in lidas)
        a = next((p for nome, _ in votos(0).most_common() if (p := pais(nome))), None)
        b = next((p for nome, _ in votos(1).most_common() if (p := pais(nome))), None)
        sel = next((s for s, _ in votos(2).most_common() if not re.search(r"[©@]", s)), None)
        odd = votos(3).most_common(1)[0][0]
        merc = votos(4).most_common(1)[0][0]
        if not (a and b and sel) or not 1.01 <= odd <= 50:
            return None
        times = [a, b]
        primeiro_t = bool(re.search(r"first\s*ha", merc))
        if re.search(r"total", merc) and (mt := re.fullmatch(r"(acima|abaixo|over|under)\s*(\d+(?:[.,]\d+)?)", sel, re.I)):
            p = {"tipo": "total", "lado": "over" if mt.group(1).lower() in ("acima", "over") else "under", "linha": _num(mt.group(2))}
        elif re.search(r"both\s*teams", merc) and re.fullmatch(r"sim|n[aã]o|yes|no", sel, re.I):
            p = {"tipo": "ambas", "sim": sel.lower() in ("sim", "yes")}
        elif re.search(r"match\s*odds", merc):
            if re.fullmatch(r"empate|draw", sel, re.I):
                p = {"tipo": "empate"}
            elif dono := (pais(sel) if pais(sel) in times else None):
                p = {"tipo": "vencedor", "time": dono}
            else:
                return None
        else:
            return None
        p.update(periodo="1t" if primeiro_t else "ft", esporte="soccer", times=times, odd=odd)
        pernas.append(p)
    tip = {"esporte": "soccer", "casa": "Cloudbet", "texto": " ".join(f"{texto or ''} {ocr}".split())[:600], "alternativas": [],
           "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"]}
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or "")):
        tip["unidades"] = _num(m.group(1))
    produto = 1.0
    for x in pernas:
        produto *= x["odd"]
    tip["odd"] = round(produto, 2)
    # confere com o "N Confrontos @ X" do topo (arredondado pela Cloudbet: 195, 12.8)
    topo = re.search(r"confrontos\s*[@©O]\s*(\d+(?:[.,]\d+)?)", ocr, re.I)
    if topo and abs(_num(topo.group(1)) - produto) > 0.03 * produto + 0.06:
        return None
    return tip


PRIMEIRO_TD_RE = (r"\bprimeir[oa]\s+(?:jogador\s+a\s+(?:marcar|fazer)\s+(?:um\s+|o\s+)?)?(?:touchdown|td)\b|"
                  r"\b(?:first|1st)\s+(?:touchdown|td)\b|\b1\s*[ºo°]\s+(?:touchdown|td)\b")


def _marcos_jogador(bruto, tip):
    """GiroCerto/Fut365 (21/12 Lemos 45662-45673): bilhete "15 Julian Champagnie | Pontos do jogador — marcos (incluindo
    Prorrogação) | MIL Bucks x SA Spurs" = 15+ pontos (over 14.5). O número vem ANTES do nome, sem "+". Só bilhete simples e
    com as leituras do OCR iguais."""
    if not re.search(r"\bmarcos\b", bruto) or re.search(r"m[uú]ltipla\s*-\s*\d", bruto, re.I):
        return None
    nome = r"[A-ZÀ-Ú][\w'’.-]+(?: [A-ZÀ-Ú][\w'’.-]+){1,3}"
    achados = {}
    for m in re.finditer(rf"(?:^|[|\n])\s*(\d{{1,2}})\s+({nome})[^|\n]{{0,30}}\|\s*([^|\n]{{3,60}}?)\s+do jogador\s*[—–-]+\s*marcos"
                         r"[^|\n]*(?:\|\s*([^|\n]{3,40}?)\s+x\s+([^|\n]{3,40}?)\s*(?=\||\n|$))?", bruto):
        stat = next((k for p, k in STATS_JOGADOR if re.search(p, _norm(m.group(3)).replace(" + ", "+"))), None)
        achados.setdefault((int(m.group(1)), _norm(m.group(2)), stat), m)
    if len(achados) != 1:
        return None
    (n, _, stat), m = next(iter(achados.items()))
    if not stat or not n:
        return None
    novo = dict(tip, tipo="jogador", jogador=m.group(2), candidatos=[m.group(2)], stat=stat, lado="over", linha=n - 0.5)
    if m.group(4):
        novo["times"] = [m.group(4).strip(), m.group(5).strip()]
    return novo


def _entender(texto, ocr=""):
    """Tip -> dict com o que é preciso para conferir. Sem dado suficiente, devolve parcial (vai para 'conferir')."""
    # o nome do canal encaminhado ("📍 2% - Alts · ver original 👤 Andershow") não é unidade: "2%" ≠ 2u
    texto = re.sub(r"\b2\s*%\s*-\s*Alts\b|👤\s*\S+", " ", texto or "", flags=re.I)  # "👤 2%" = autor, não unidade
    bruto = f"{texto or ''}\n{ocr or ''}"
    if re.search(r"copawn|copawin|wncopa", bruto, re.I) and ocr and (mv := _multipla_copawin_v3(texto, ocr)):
        return mv
    if re.search(r"luckvolt|luck\s*v\w{1,3}t\b", bruto, re.I) and ocr and (gt := _gols_time_luckvolt(texto, ocr)):
        return gt
    if re.search(r"luckvolt|luck\s*v\w{1,3}t\b", bruto, re.I) and ocr and (jl := _jogador_luckvolt(texto, ocr)):
        return jl
    if re.search(r"luckvolt|luck\s*v\w{1,3}t\b", bruto, re.I) and ocr and (vl := _vencedor_luckvolt(texto, ocr)):
        # o leitor geral acha bem os nomes dos times (o OCR põe lixo antes: "TERY Ceske Budejovice"), mas não o time
        # apostado: daqui só sai QUAL time; o jogo do bilhete só vale se o geral pegou um jogo sem pé nem cabeça
        geral = _entender_geral(texto, ocr)
        ts = geral.get("times") or []
        if geral.get("tipo") in ("vencedor", "empate") and len(ts) == 2 and \
                not re.search(r"\b(?:odd|retorno|apostado|possivel)\b", _norm(" ".join(ts))):
            if vl["tipo"] == "empate":
                return dict(geral, tipo="empate", time=None, odd=geral.get("odd") or vl["odd"])
            notas = [_parecido(vl["time"], x) for x in ts]
            k = max(range(2), key=lambda j: notas[j])
            if notas[k] >= 0.6 and notas[1 - k] < notas[k] - 0.15:
                return dict(geral, tipo="vencedor", time=ts[k])
            return geral
        return vl
    r = _entender_geral(texto, ocr)
    if mc := _marcos_jogador(bruto, r):
        return mc
    if r.get("tipo") == "jogador" and r.get("stat") == "ANY_TD" and re.search(PRIMEIRO_TD_RE, bruto, re.I):
        # 21/12: "primeiro jogador a marcar touchdown" não é touchdown a qualquer momento
        if re.search(r"d[oa] (?:time|equipe)|team", bruto, re.I):
            return dict(r, tipo=None)
        return dict({k: v for k, v in r.items() if k not in ("stat", "lado", "linha")}, tipo="primeiro_td")
    if r.get("tipo") == "total" and r.get("linha") is not None and not r.get("times") and \
            (m := re.search(r"(?:^|[|\n])\s*([A-ZÀ-Ú][a-zà-ú'.\-]+(?: [A-ZÀ-Ú][a-zà-ú'.\-]+){1,3})\s+(?:mais|menos|over|under)"
                            r"(?: de)?\s+" + re.escape(f"{r['linha']:g}") + r"\b", texto or "")) and \
            not re.search(r"\b(?:total|gols?|pontos|mais|menos|escanteios|cart[õo]es)\b", m.group(1), re.I):
        # 14/12 (dono: "puxou o mercado errado"): Trunfopt "Tari Eason mais 2.5" (roubos, o mercado não veio no texto)
        # virou TOTAL DO JOGO 2.5 e deu green no 3x2 do 1º quarto. Nome de jogador + linha sem estatística = não lida
        return dict(r, tipo=None, jogador=m.group(1))
    if r.get("tipo") in ("total", "time_total", "handicap", "vencedor", "empate") and not r.get("quarto") and \
            (mp := re.search(r"\b([1-3])\s*[º°o]\s*\|?\s*per[ií]odo", f"{texto or ''} {ocr or ''}", re.I)) and \
            r.get("esporte") in ("hockey", None, "soccer") and not re.search(r"\btempo\b", f"{texto or ''} {ocr or ''}", re.I):
        # 14/12 (dono: "isso é no 2° periodo, o jogo nem chegou lá ainda"): LuckVolt "Total de gols do Utah Mammoth - 2º |
        # período" (o OCR quebrou a linha) virou total do JOGO INTEIRO. Período do hóquei = "quarto" 1-3
        return dict(r, esporte="hockey", quarto=int(mp.group(1)), periodo="ft")
    return r


def _entender_geral(texto, ocr=""):
    texto = re.sub(r"\b2\s*%\s*-\s*Alts\b|👤\s*\S+", " ", texto or "", flags=re.I)
    bruto = f"{texto or ''}\n{ocr or ''}"
    if re.search(r"copawn|copawin", bruto, re.I) and ocr and (lista := _multipla_copawin_lista(texto, ocr)):
        return lista
    if re.search(r"copawn|copawin", bruto, re.I) and ocr and (cartao := _cartao_copawin(texto, ocr)):
        return cartao
    if re.search(r"wncopa", bruto, re.I) and ocr and \
            re.search(r"marca a qualquer momento|defesas do goleiro|mais/menos gols", ocr, re.I) and \
            not re.search(r"sele[cç][oõ]es combinadas|aposta m[uú]ltipla", ocr, re.I) and (cartao := _cartao_copawin(texto, ocr)):
        return cartao  # domínio novo (wncopa.com): props de jogador e "MAIS/MENOS GOLS" no cartão simples (29/11)
    if re.search(r"copawn|copawin", bruto, re.I) and len(pernas := _pernas_criar_aposta(bruto)) >= 2:
        tip = {"esporte": "soccer", "casa": "CopaWin", "texto": " ".join(bruto.split())[:600], "alternativas": [],
               "tipo": "combo", "pernas": pernas, "periodo": "ft"}
        if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", texto or ""):
            tip["unidades"] = _num(m.group(1))
        # "27.342 PESSOAS APOSTARAM NESSA TURBINADA" é quantidade de gente, não odd (Lemos 5360 saiu @27.342)
        ocr = re.sub(r"\d+[.,]\d{3}(?=[\s|()O@®©]*(?:pessoas|apost))", " ", ocr or "", flags=re.I)
        if m := re.search(r"@\s*(\d+[.,]\d+)", texto or ""):
            tip["odd"] = _num(m.group(1))
        elif m := re.search(r"\bodd\s*:?\s*(\d{1,2}[.,]\d{2})(?![\d.,])", texto or "", re.I):
            tip["odd"] = _num(m.group(1))  # legenda "Odd 2.55 pro bragantino": o OCR leu a odd grande como 2.99/2.95
        elif m := re.search(r"(\d{1,2}[.,]\d{2})\s*\|?\s*(?:turbinada|exclusiva|super ?odd)", ocr or "", re.I):
            tip["odd"] = _num(m.group(1))  # a odd nova (a riscada vem antes)
        elif m := re.search(r"(?:turbinada|exclusiva|super ?odd)\s*\|?\s*(\d{1,2}[.,]\d{2})(?![\d.,])", ocr or "", re.I):
            tip["odd"] = _num(m.group(1))  # "ODD TURBINADA 6.34"
        elif odds := [_num(o) for o in re.findall(r"(?<![\d.,:/$])(\d{1,2}[.,]\d{2,3})(?![\d.,:/])", ocr or "")
                      if 1.01 <= _num(o) <= 50 and not cupula._parece_data(o)]:
            tip["odd"] = odds[-1]  # "NO BOLSO": "1.99 › 2.22" (riscada antes da nova); sem riscada, a única do cartão
        # os jogos do cartão: "Pakhtakor vs Al Nassr || Fortaleza vs Atletico GO" (cada perna procura o seu)
        tip["jogos"] = []
        for a, b in re.findall(r"([A-ZÀ-Ú][\wÀ-ú.'-]*(?: [\wÀ-ú.'-]+){0,3}?)\s+(?:vs\.?|[x×«])\s+([A-ZÀ-Ú][\wÀ-ú.'-]*(?: [\wÀ-ú.'-]+){0,3}?)"
                               r"(?=\s*(?:\|\||\||$))", ocr or ""):
            jogo = [a.strip(), b.strip()]  # "Atletico GO": a UF ajuda a achar o clube (_canon)
            if jogo not in tip["jogos"]:
                tip["jogos"].append(jogo)
        return tip
    # (só futebol: 2% 6326 "Basketball Lowen Braunschweig | 1° tempo - handicap" é basquete e segue a leitura de sempre)
    if re.search(r"99play", bruto, re.I) and _esporte(bruto) in (None, "soccer") and not re.search(r"basket|basquete", bruto, re.I):
        if tip := _multipla_99play(texto, ocr):
            return tip
        # bilhete de várias seleções que não deu para entender inteiro: não registra (a leitura antiga pegava só um
        # pedaço: CR7 VIP 6378 "Yamal / Kane" virou Under 3 gols; 6381/6395 viraram simples da 1ª seleção)
        cab = re.search(r"\b(m[uú]ltipla|simples)\b(.*?)cota[cç][oõ]es totais", ocr or "", re.I | re.S)
        if cab and (cab.group(1).lower().startswith("m") or re.search(r"criar aposta|\sx\s[^|]+/", cab.group(2), re.I)):
            return {"esporte": "soccer", "casa": "99play", "texto": " ".join(bruto.split())[:600], "alternativas": []}
    # 99play, tênis: "= Lukas Neumayer 1,80 | © Ritschard, Alexander | Handicap de jogos | Lukas Neumayer (+3,5) | 17/11 ...
    # | Cotações totais 1,80" (16/11 2%:15736 virou handicap de "ver original tava 1 83...")
    if ocr and (hg := re.search(r"handicap de (?:jogos|games)\s*\|\s*([^|(]+?)\s*\(\s*([+-]?\d+(?:[.,]\d+)?)\s*\)", ocr, re.I)):
        antes = [s.strip() for s in ocr[:hg.start()].split("|") if s.strip()][-2:]
        # (tira a odd "1,80" e o símbolo do escudo ANTES de desinverter "Ritschard, Alexander")
        limpa = lambda s: re.sub(r"^([^,]+),\s*(.+)$", r"\2 \1", re.sub(r"^\W+|\s*\d+[.,]\d+\s*$", "", s).strip()).strip()
        jogadores = [limpa(s) for s in antes]
        alvo = _sem_lixo(hg.group(1)).strip()
        odd = re.search(r"cota[cç][oõ]es totais\s*\|?\s*(\d+[.,]\d{2})", ocr, re.I) or re.search(r"(\d+[.,]\d{2})", ocr[:hg.start()])
        un = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or ""))
        if len(jogadores) == 2 and all(_parece_time(j) for j in jogadores) and \
                any(_parecido(alvo, j) >= 0.8 for j in jogadores) and odd:
            return {"tipo": "handicap_games", "esporte": "tennis", "casa": _casa_da_tip(bruto) or "99play", "times": jogadores,
                    "time": next(j for j in jogadores if _parecido(alvo, j) >= 0.8), "handicap": _num(hg.group(2)),
                    "periodo": "ft", "odd": _num(odd.group(1)), "unidades": _num(un.group(1)) if un else None,
                    "texto": " ".join(bruto.split())[:600], "alternativas": []}
    # (16/11 2%:15736: links da 99play E da Futamina com o print da 99play ("Cotações totais") -> não é bilhete da Futamina)
    if re.search(r"handicap", ocr or "", re.I) and (tip := _handicap_estat_1win(texto, ocr)):
        return tip
    if re.search(r"primeiro a marcar|marca o [1TlI][º°ª\W]{0,2} gol", ocr or "", re.I) and (tip := _tripla_copawin(texto, ocr)):
        return tip
    if re.search(r"cart[oõ]es", ocr or "", re.I) and re.search(r"hip[oó]tese dupla", ocr or "", re.I) and \
            (tip := _dupla_chance_cartoes(texto, ocr)):
        return tip
    if re.search(r"ID da aposta", ocr or "", re.I) and re.search(r"marcador a qualquer momento", ocr or "", re.I) and \
            (tip := _bilhete_bcgame_marcador(texto, ocr)):
        return tip
    if re.search(r"golazo", bruto, re.I) and ocr and (tip := _golazo_prop(texto, ocr)):
        return tip  # prop de NBA da Golazo no formato "NOME (REBOUNDS) | U4.5 1.869" (29/11)
    if re.search(r"finta\.win|fintabet", bruto, re.I) and ocr:
        # bilhete da Fintabet: só a operação SIMPLES; o resto não registra (vai para as não lidas)
        return _bilhete_finta(texto, ocr) or _super_odds_finta(texto, ocr) or _super_odds_finta2(texto, ocr) or {"casa": "Fintabet", "texto": " ".join(bruto.split())[:600], "alternativas": []}
    if re.search(r"futamina", bruto, re.I) and ocr and not re.search(r"cota[cç][oõ]es totais", ocr, re.I):
        # bilhete que não deu para entender inteiro: não registra (o leitor geral lia "+1.5" como -10)
        return _bilhete_futamina(texto, ocr) or _corridas_futamina(texto, ocr) or {"casa": "Futamina", "texto": " ".join(bruto.split())[:600], "alternativas": []}
    if re.search(r"cldbt|cloudbet", bruto, re.I) and re.search(r"\d+\s*confrontos\s*[@©O]", ocr or "", re.I):
        # múltipla da Cloudbet: ou entende todas as pernas, ou fica nas não lidas
        return _multipla_cloudbet(texto, ocr) or {"esporte": "soccer", "casa": "Cloudbet", "texto": " ".join(bruto.split())[:600], "alternativas": []}
    if re.search(r"girocerto|giro", bruto, re.I) and (tip := _multipla_girocerto(texto, ocr)):
        return tip
    if re.search(r"luckvolt|luck visit", bruto, re.I) and re.search(r"m[uú]ltipla\s*-\s*\d+\s*sele", ocr or "", re.I):
        # múltipla da LuckVolt: ou entende todas as seleções, ou não registra (nada de simples da 1ª seleção)
        return _multipla_luckvolt(texto, ocr) or \
            {"esporte": "soccer", "casa": "LuckVolt", "texto": " ".join(bruto.split())[:600], "alternativas": []}
    # "MÚLTIPLA (mesmo jogo)" / "criar aposta" com as seleções em tópicos:
    # "Dallas Mavericks x Houston Rockets\n • Tari Eason Acima 6.5 Rebotes\n • Tari Eason Acima 11.5 Pontos\n💰 1,5u @ 3,55"
    # -> UMA aposta (combo), não simples
    so_txt = re.sub(r"https?://\S+", " ", texto or "")
    topicos = [l.strip(" •·-\t") for l in so_txt.splitlines() if re.match(r"\s*[•·]\s*\S", l)]
    if len(topicos) >= 2 and re.search(r"m[uú]ltipla|criar aposta|mesmo jogo|bet ?builder|combinada", so_txt, re.I):
        jogo = re.search(r"^\s*([^\n•·💰]+?)\s+(?:x|vs\.?)\s+([^\n•·💰]+?)\s*$", so_txt, re.M)
        pernas = []
        for sel in topicos:
            p = entender(sel, "")
            if p.get("tipo") != "jogador":
                pernas = []
                break
            pernas.append({k: p[k] for k in ("tipo", "jogador", "candidatos", "stat", "lado", "linha") if k in p})
        if pernas:
            tip = {"esporte": _esporte(bruto) or "basketball", "casa": _casa_da_tip(bruto), "texto": " ".join(bruto.split())[:600],
                   "alternativas": [], "tipo": "combo", "pernas": pernas, "periodo": "ft"}
            if jogo:
                tip["times"] = [_limpa_time(jogo.group(1)), _limpa_time(jogo.group(2))]
            if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_txt):
                tip["unidades"] = _num(m.group(1))
            if m := re.search(r"@\s*(\d+[.,]\d+)", so_txt):
                tip["odd"] = _num(m.group(1))
            return tip
    # criar aposta de jogador (99play): "Pope PHI mais 2,5 + Pope PHI mais 7,5" e no print, para cada seleção,
    # "Rebotes (incluindo Prorrogação) | Kentavious Caldwell-Pope (PHI) mais | 2,5" -> combo de props
    if re.search(r"(?:mais|menos|over|under)\s*\d+[.,]?\d*\s*\+\s*\S", texto or "", re.I) or \
            len(re.findall(r"\([A-Z]{2,4}\)\s*(?:mais|menos)", ocr or "")) >= 2 or \
            (re.search(r"\s\+\s[A-ZÀ-Ú]", texto or "") and len(re.findall(r"\b(?:mais|menos)\b", texto or "", re.I)) >= 2):
        pernas, vistas = [], set()
        for m in re.finditer(r"([A-Za-zÀ-ú0-9 +-]{4,40}?)\s*(?:\(incluindo[^)|]*\)?)?\s*\|\s*(?:\S{1,2}\s*\|\s*)?"
                             r"([A-ZÀ-Ú][\w'.-]+(?: [A-ZÀ-Ú][\w'.-]+){1,3})\s*\([A-Z]{2,4}\)\s*(mais|menos)\s*\|?\s*(\d+(?:[.,]\d+)?)",
                             ocr or ""):
            stat = next((k for padrao, k in STATS_JOGADOR if re.search(padrao, _norm(m.group(1)))), None)
            if not stat:
                continue
            perna = {"tipo": "jogador", "jogador": m.group(2), "stat": stat,
                     "lado": "over" if m.group(3).lower() == "mais" else "under", "linha": _num(m.group(4))}
            # o OCR lê o print 2 vezes ("Georges Niang" e "Genes Niang"): mesmo mercado e mesmo sobrenome = a mesma seleção
            # (02/11: aposta simples da 99play virou "combo" de 2 pernas iguais e não foi registrada)
            chave = (_norm(perna["jogador"]).split()[-1], stat, perna["lado"], perna["linha"])
            if chave not in vistas:
                vistas.add(chave)
                pernas.append(perna)
        if len(pernas) < 2:
            # sem as seleções no print: pelo texto, "Dean Wade mais 4,5 pontos incluindo prorrogação + Dean Wade mais 4,5
            # rebotes incluindo prorrogação" -> cada lado do " + " é uma seleção (precisa ter jogador e mercado nos dois)
            linha1 = re.sub(r"https?://\S+", " ", texto or "").strip().splitlines()[0] if (texto or "").strip() else ""
            lados = re.split(r"\s\+\s(?=[A-ZÀ-Ú])", linha1)
            if len(lados) >= 2:
                pernas = []
                for lado_txt in lados:
                    # cada seleção vai só até o fim dela (o resto da mensagem/print tem outros mercados)
                    lado_txt = re.split(r"\s(?:basquete|futebol|h[oó]quei|t[eê]nis|v[oô]lei)\s*·|💰|\||🔗|🔒|criar aposta",
                                        lado_txt, flags=re.I)[0]
                    p = entender(lado_txt.strip(" 🏀⛹️‍♂️"), "")
                    if p.get("tipo") != "jogador" or p.get("lado") is None or p.get("linha") is None:
                        pernas = []
                        break
                    pernas.append({k: p[k] for k in ("tipo", "jogador", "candidatos", "stat", "lado", "linha") if k in p})
        if len(pernas) >= 2:
            tip = {"esporte": _esporte(bruto) or "basketball", "casa": _casa_da_tip(bruto), "texto": " ".join(bruto.split())[:600],
                   "alternativas": [], "tipo": "combo", "pernas": pernas, "periodo": "ft"}
            so_texto = re.sub(r"https?://\S+", " ", texto or "")
            if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_texto):
                tip["unidades"] = _num(m.group(1))
            if m := re.search(r"@\s*(\d+[.,]\d+)", so_texto):
                tip["odd"] = _num(m.group(1))
            if m := re.search(r"·\s*([\wÀ-ú.' -]{3,40}?)\s+(?:x|vs\.?)\s+([\wÀ-ú.'-]+(?: [\wÀ-ú.'-]+){0,3}?)\s*(?:💰|\||$)", so_texto):
                tip["times"] = [m.group(1).strip(), m.group(2).strip()]
            return tip
    # múltipla da 1win ("dupla"): um bloco "Esporte • País • Liga | Time A | Time B | data | mercado | odd" por seleção
    blocos = re.split(r"(?=(?:^|\|)\s*[A-ZÀ-Ú][\wÀ-ú]+\s*[•«]\s*[^|]{2,40}[•«][^|]{2,60}\|)", ocr or "")
    blocos = [b.strip(" |") for b in blocos if re.match(r"\s*\|?\s*[A-ZÀ-Ú][\wÀ-ú]+\s*[•«]", b)]
    if len(blocos) >= 2:
        pernas = []
        for b in blocos:
            p = entender("", b)
            if not p.get("tipo") or p.get("tipo") == "combo" or not p.get("times"):
                pernas = []
                break
            perna = {k: v for k, v in p.items() if k in ("tipo", "esporte", "times", "time", "lado", "linha", "handicap",
                                                         "periodo", "jogador", "stat", "sim", "amarelos", "inicio")}
            # o OCR repete o mesmo cartão (02/11: Al Quwa Al Jawiya escanteios U2.5, simples, virou "combo" de 2 pernas iguais)
            if perna not in pernas:
                pernas.append(perna)
        # cópia do cartão com a linha ilegível ("Acima De | As €o", 05/11 Envios 8313 = simples que virou múltipla de 2 e
        # não bateu como repetida): some se outra perna do MESMO jogo e mercado está completa; sem isso, não é múltipla
        com_linha = ("total", "time_total", "escanteios", "cartoes", "estat_time")
        incompleta = lambda p: p.get("tipo") in com_linha and (p.get("lado") is None or p.get("linha") is None)
        mesmo = lambda p, q: p.get("tipo") == q.get("tipo") and sorted(map(_norm, p.get("times") or [])) == sorted(map(_norm, q.get("times") or []))
        if any(incompleta(p) for p in pernas):
            pernas = [p for p in pernas if not (incompleta(p) and any(mesmo(p, q) and not incompleta(q) for q in pernas))]
            if any(incompleta(p) for p in pernas):
                pernas = []
        if len(pernas) >= 2:
            tip = {"esporte": pernas[0].get("esporte"), "casa": _casa_da_tip(bruto), "texto": " ".join(bruto.split())[:600],
                   "alternativas": [], "tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"]}
            so_texto = re.sub(r"https?://\S+", " ", texto or "")
            if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_texto):
                tip["unidades"] = _num(m.group(1))
            if m := re.search(r"(?:odd|@)\s*(\d+[.,]\d+)", so_texto, re.I):  # "dupla odd 3.86"
                tip["odd"] = _num(m.group(1))
            return tip
    if re.search(r"markets? combo|kalshi\.com/combos", bruto, re.I):
        tip = {"esporte": _esporte(bruto) or "basketball", "casa": "Kalshi", "texto": " ".join(bruto.split())[:600],
               "alternativas": [], "tipo": "combo", "pernas": _pernas_combo(bruto), "periodo": "ft"}
        if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", texto or ""):
            tip["unidades"] = _num(m.group(1))
        if m := re.search(r"@\s*(\d+[.,]\d+)", texto or ""):
            tip["odd"] = _num(m.group(1))
        if m := re.search(r"\|\s*(?:NBA|NHL|NFL)?\s*\|?\s*([A-Z]{2,3} [A-Z][\w.]+(?: [A-Z][\w.]+)?) (?:contra|vs\.?|at|@) ([A-Z]{2,3} [A-Z][\w.]+(?: [A-Z][\w.]+)?)", bruto):
            tip["times"] = [m.group(1), m.group(2)]
        elif m := re.search(r"kalshi\.com/combos/games/([a-z-]+?)-at-([a-z-]+?)/", bruto):
            tip["times"] = [m.group(1).replace("-", " ").title(), m.group(2).replace("-", " ").title()]
        if len(tip["pernas"]) < 2:
            tip["tipo"] = None  # combo sem as pernas entendidas: não registra
        return tip
    # regra do usuário (30/10): o LINK só serve para achar o jogo quando os times não aparecem na tip (e para saber a casa
    # e o esporte). Mercado, lado, linha, sinal, jogador, odd e data saem SÓ do texto e do print — nunca do link
    # ("ligue-1" virou handicap -1; o link do Lucxs traz "&side=under&line=1.5")
    original = texto or ""
    tip = {"esporte": _esporte(bruto), "casa": _casa_da_tip(bruto) or _casa_do_print(ocr), "texto": " ".join(bruto.split())[:600],
           "alternativas": _alternativas(original)}
    texto = re.sub(r"https?://\S+", " ", original)
    bruto = f"{texto}\n{ocr or ''}"
    t = " ".join(bruto.split())
    quarto = next((q for padrao, q in QUARTOS if re.search(padrao, t, re.I)), None)
    if re.search(PARCIAL, t, re.I) and not quarto:
        return tip  # mercado de período sem saber qual: não dá para conferir com certeza
    if quarto:
        # pontos / cestas de 3 de JOGADOR num quarto: a ESPN dá o lance a lance (quem marcou e em que quarto)
        tip["quarto"] = quarto
        # Cloudbet "Quarter 1 - Devin Booker Total Points" (05/11 Oca 8427/8441): tira o "Quarter 1 -" da frente do nome
        texto = re.sub(r"\bquarter\s*[1-4]\s*-\s*", " ", texto, flags=re.I)
        ocr = re.sub(r"\bquarter\s*[1-4]\s*-\s*", " ", ocr or "", flags=re.I)
        bruto = f"{texto}\n{ocr or ''}"
        t = " ".join(bruto.split())
    # unidades: "1,25u" / "1.5%" / "Entrada: 1,45u"
    if m := re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*([uU]\b|%)", texto or ""):  # "1U" também
        tip["unidades"] = _num(m.group(1))
        # "link-da-stake 1.70 (0.75u)" + "1u" sozinho (06/11 2%:8743): a unidade entre parênteses depois da odd é da
        # casa alternativa; vale a da linha sozinha
        if re.match(r"\s*\)", texto[m.end():]) and re.search(r"\d[.,]\d+\s*\(\s*$", texto[:m.start()]) and \
                (s := re.search(r"(?m)^\s*(\d+(?:[.,]\d+)?)\s*[uU]\s*$", texto)):
            tip["unidades"] = _num(s.group(1))
    # odd principal: "Entrada: 1,45u @2,02" (Lucxs) > odd do print > 1ª "@x" do texto
    if m := re.search(r"Entrada:\s*[\d.,]+\s*u\s*@\s*([\d.,]+)", texto or ""):
        tip["odd"] = _num(m.group(1))
    elif m := re.search(r"\d+(?:[.,]\d+)?\s*u\s*@\s*(\d+[.,]\d+)", texto or ""):
        tip["odd"] = _num(m.group(1))  # "💰 3u @ 1,50" (Oca do índio): a odd principal vem colada nas unidades
    elif ocr and (od := cupula.ler_imagem("", ocr)) and od.get("odd_tip"):
        tip["odd"] = od["odd_tip"]
    elif m := next((x for x in re.finditer(r"@\s*(\d+[.,]\d+)", texto or "")
                    # "@1.71" de "ou stake 0.75% @1.71" é da casa ALTERNATIVA: não é a odd principal
                    if not any(a["odd"] == _num(x.group(1)) for a in tip["alternativas"])), None):
        tip["odd"] = _num(m.group(1))
    # Kalshi simples: "Dollars $1 | ... $283.59 available | ... | $5.22 | Max payout" -> odd = pagamento ÷ valor
    # (05/11 Lemos 2035 Cedric Coward 20+ ficou sem odd)
    if not tip.get("odd") and ocr and re.search(r"max payout", ocr, re.I) and \
            (v := re.search(r"Dollars\s*\$\s*(\d+(?:\.\d+)?)", ocr)) and (p := re.search(r"available\b.*?\$\s*(\d+\.\d{2})", ocr, re.S)):
        if 1.01 < (odd := _num(p.group(1)) / _num(v.group(1))) < 100:
            tip["odd"] = round(odd, 2)
    # jogo: "NBA — X @ Y" / "X x Y" / "X vs Y" (texto) ou times no print
    if m := re.search(r"(?:NBA|NHL|NFL|WNBA)\s*[—–-]\s*(.+?)\s+(?:@|vs\.?|x)\s+([^\n|👌📌⚠🔗💰]+)", bruto):
        tip["times"] = [m.group(1).strip(), m.group(2).strip()]
    elif m := re.search(r"·\s*([\wÀ-ú.' -]{3,40}?)\s+(?:x|vs\.?)\s+([\wÀ-ú.'-]+(?: [\wÀ-ú.'-]+){0,3}?)(?=\s*(?:$|\n|[^\wÀ-ú.' -]))",
                        texto or "", re.M):
        tip["times"] = [m.group(1).strip(), m.group(2).strip()]  # Oca do índio: "Basquete · Pelicans x Kings"
    elif m := re.search(r"(?:V[oô]lei|Basquete|Futebol|MMA|T[eê]nis|Handebol|H[oó]quei)\s*·\s*([\wÀ-ú.' ()]{3,40}?)\s+-\s+"
                        r"([\wÀ-ú.' ()]{3,40}?)\s*$", texto or "", re.M):
        tip["times"] = [m.group(1).strip(), m.group(2).strip()]  # Oca: "Vôlei · Haro Rioja f - CV Sayre Mayser GC f" (07/11 9443)
    elif m := re.search(r"^\s*([^\n|@]{3,40}?)\s+(?:x|vs\.?|v)\s+([^\n|]{3,40})$", texto or "", re.M):
        tip["times"] = [re.sub(r"[^\w .'-]", "", m.group(1)).strip(), re.sub(r"[^\w .'-]", "", m.group(2)).strip()]
    leitura = ocr or (texto if (texto or "").count("|") >= 3 else "")  # às vezes o texto do print veio junto da legenda
    if not tip.get("times") and leitura:
        # print: "Futebol • Espanha • Taça do Rei | Atlético Calatayud | Osasuna | 29 de outubro..." (o OCR às vezes lê • como «)
        partes = [p.strip().replace("«", "•") for p in leitura.split("|") if p.strip()]
        # o "•" da liga ("Futebol • Espanha"), não o da data/hora ("29/10 • 23:00" da 99play)
        # (16/11 1win 2%:15759: "Aberto « Simples" vinha antes de "Hóquei no Gelo « Rússia « KHL" -> prefere o trecho com 2+
        # "•", que é esporte • país • liga)
        sem_hora = lambda p: not re.search(r"\d{1,2}/\d{1,2}|\d{1,2}:\d{2}", p)
        i = next((k for k, p in enumerate(partes) if p.count("•") >= 2 and sem_hora(p)), None)
        if i is None:
            i = next((k for k, p in enumerate(partes) if "•" in p and sem_hora(p)), None)
        nomes = [re.sub(r"[^\w .'-]", "", x).strip() for x in partes[i + 1:i + 3]] if i is not None else []
        if (len(nomes) != 2 or not all(_parece_time(x) for x in nomes)) and ocr and not _jogo_do_link(original):
            # 99play (link "shareCode", sem o jogo): "@ ® LAGalaxy x AustinFC @ x | Total cartoes" — o pedaço do print
            # é SÓ "Time x Time" (o OCR gruda as palavras e põe símbolos em volta)
            separa = lambda x: re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", x).strip()
            for p in [p.strip() for p in ocr.split("|")]:
                pal = re.sub(r"[^\w .'-]", " ", p).split()
                while pal and len(pal[0]) <= 2 and not pal[0][:1].isupper():
                    pal.pop(0)
                while pal and len(pal[-1]) <= 2 and not pal[-1][:1].isupper():
                    pal.pop()
                if m := re.fullmatch(r"([A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,2}) (?:x|vs\.?) ([A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,2})",
                                     " ".join(pal)):
                    nomes = [separa(m.group(1)), separa(m.group(2))]
                    break
        if len(nomes) == 2 and all(_parece_time(x) for x in nomes):
            tip["times"] = nomes
            liga = partes[i] if i is not None else ""
            tip["esporte"] = tip["esporte"] or ("soccer" if re.search(r"futebol|soccer", liga, re.I) else
                                                "basketball" if re.search(r"basquete", liga, re.I) else
                                                "hockey" if re.search(r"h[oó]quei", liga, re.I) else None)
    if not tip.get("odd") and ocr:  # odd do print: número com 2-3 casas que não é data
        # (nem handicap com sinal/parênteses: "Brazil (-4.25) 2.21" virou odd 4.25 — 16/11 Envios 15519)
        odds = [_num(o) for o in re.findall(r"(?<![\d.,:/$+\-−(])(\d{1,2}[.,]\d{2,3})(?![\d.,:/)])", ocr)
                if 1.01 <= _num(o) <= 50 and not cupula._parece_data(o)]
        if odds:
            tip["odd"] = odds[0]
        # odd aumentada (regra do SharkTrack): "4.20 › 5.32" / "1,20 → 1,50" — a riscada vem antes; vale a nova
        if m := re.search(r"(\d{1,2}[.,]\d{2})\s*[›>→»⇒➜]\s*(\d{1,2}[.,]\d{2})", ocr):
            if 1.01 <= _num(m.group(2)) <= 50:
                tip["odd"] = _num(m.group(2))
    if not tip.get("odd") and tip["alternativas"]:
        tip["odd"] = tip["alternativas"][0]["odd"]  # sem odd da casa principal (nem texto nem print): a da alternativa
    tip["slug"] = _jogo_do_link(original)  # o link do bilhete diz o jogo: ".../46977765-vasco-da-gama-flamengo" (só o jogo)
    times_do_link = False
    if not tip.get("times") and tip["slug"] and " x " in tip["slug"]:
        tip["times"] = tip["slug"].split(" x ", 1)
        times_do_link = True
    # "🔒 Fecha hoje às 22:00" (Oca) é quando a CALL fecha, não o início do jogo (04/11 Oca 6316: NFL do dia 05)
    sem_fecha = re.sub(r"🔒?\s*fecha[^|\r\n]*", " ", f"{texto or ''} {ocr or ''}", flags=re.I)
    # Futamina "Simples - 10/11, 12:08 EM ABERTO" / "Múltipla - 2 - 10/11, 18:16" = hora em que a APOSTA foi feita (11/11)
    sem_fecha = re.sub(r"(?:simples|m[uú]ltipla(?:\s*-\s*\d+)?)\s*-\s*\d{1,2}/\d{1,2},\s*\d{1,2}:\d{2}", " ", sem_fecha, flags=re.I)
    if not tip.get("inicio") and (dh := _data_do_print(sem_fecha)):
        tip["inicio"] = dh
    if tip.get("times"):  # apelidos ("Galão x Raposa") -> nome do clube; tira "CR ... RJ" e o "..." do print cortado
        tip["times"] = [APELIDOS.get(_norm(_limpa_time(x)), _limpa_time(x)) for x in tip["times"]]
    if m := re.search(r"Jogo:\s*(\d{2})/(\d{2})/(\d{4})\s*às\s*(\d{1,2}):(\d{2})", texto or ""):
        tip["inicio"] = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), int(m.group(4)), int(m.group(5))).isoformat()

    # mercado de JOGADOR: Lucxs "👌 Fulano — Rebotes: Over 4,5" / Lemos "Holiday +3.5 Assists" / print "Fulano - Mais de 6.5"
    if m := re.search(r"👌\s*(.+?)\s*[—–]\s*(.+?):\s*([^\n]+)", texto or ""):
        jogador, stat_txt, resto = m.group(1), m.group(2), m.group(3)
        # Lucxs às vezes manda o nome da Cloudbet invertido ("👌 Randle, Julius — Rebotes"): o box score não achava o
        # jogador e a tip ficava aberta (11/11 Lucxs 12813/12844/12867)
        jogador = re.sub(r"^\s*([^,]+?),\s*([^,]+?)\s*$", r"\2 \1", jogador)
    elif m := re.match(r"\s*([A-Za-zÀ-ú'.\- ]{3,40}?)\s*([+-])\s*(\d+(?:[.,]\d+)?)\s+([A-Za-zÀ-ú0-9+ ]+)", (texto or "").splitlines()[0] if texto else ""):
        jogador, stat_txt, resto = m.group(1), m.group(4), f"{m.group(2)}{m.group(3)}"
        if any(p in _norm(stat_txt) for p in ("gol", "canto", "escanteio", "cart", "card", "handicap")) and not re.search(r"[a-z]{3,} [a-z]{3,}", _norm(jogador)):
            jogador = None  # "-5.75 Gols" é total do jogo, não jogador
    elif (m := re.search(r"\b([A-Z][A-Z0-9 +&-]{2,30}?)\s+-\s+([A-Z][A-Z'.-]+(?: [A-Z][A-Z'.-]+){0,2}),\s*([A-Z])\b(?![a-z])(.*)", bruto, re.S)) \
            and next((k for p, k in STATS_JOGADOR if re.search(p, _norm(m.group(1)))), None):
        jogador = f"{m.group(3)} {m.group(2).title()}"
        stat_txt, resto = m.group(1), m.group(4)
    else:
        jogador, stat_txt, resto = None, t, t
    stat = next((k for p, k in STATS_JOGADOR if re.search(p, _norm(stat_txt).replace(" + ", "+"))), None)
    if stat == "PF" and tip.get("esporte") != "basketball":
        stat = None
    lado, linha = _linha_lado(resto)
    if jogador and stat and lado:
        tip.update(tipo="jogador", jogador=jogador.strip(), stat=stat, lado=lado, linha=linha)
        return tip
    # outros formatos (prints e texto corrido): "Mitchell, Donovan - Total de rebotes" / "Isaiah Stewart Total Rebounds"
    # / "Jrue Holiday POR mais 3,5 rebotes" / "Abaixo 4.5 Rebotes | 2,21 | Desmond Bane" / "U 10.5 @ 2.06"
    stat = next((k for p, k in STATS_JOGADOR if re.search(p, _norm(t).replace(" + ", "+"))), None)
    if stat == "PF" and tip.get("esporte") != "basketball":
        stat = None
    lado, linha = _linha_lado(t)
    if not lado and (c := cupula.odd_do_print(t)):
        lado, linha = c["lado"], c["linha"]
    # print da Cloudbet: "MIN Timberwolves v LA Clippers" / "TB Buccaneers | dom 1 nov | ATL Falcons"
    # (o print vale mais que o link: o tipster às vezes cola o link de OUTRO jogo)
    if not tip.get("times") or times_do_link:
        if m := re.search(r"\b([A-Z]{2,3} [A-Z][\w.]+(?: [A-Z][\w.]+)?) v ([A-Z]{2,3} [A-Z][\w.]+(?: [A-Z][\w.]+)?)", bruto):
            tip["times"] = [m.group(1), m.group(2)]
        elif m := re.search(r"\b([A-Z]{2,3} [A-Z][\w.]+) \| (?:seg|ter|qua|qui|sex|s[aá]b|dom)\w* \d{1,2} \w{3,4}\.? \|\s*(?:\S{1,3} )?([A-Z]{2,3} [A-Z][\w.]+)", bruto):
            tip["times"] = [m.group(1), m.group(2)]
        elif re.search(r"cloudbet|cldbt", bruto, re.I):
            # bilhete compartilhado da Cloudbet: "MIN Timberwolves Tomorrow | 4 MIL Bucks 10:00 PM" / "LALakers 11:00 PM |
            # TOR Raptors Today" (sem o "v"; 02/11 McDaniels ficou sem jogo e o painel não mostrava a tip no dia do jogo)
            vistos = []
            for sig, nome in re.findall(r"(?<![A-Za-z])([A-Z]{2,3}) ?([A-Z][a-z]{2,}(?: (?!Today|Tomorrow|Starting)[A-Z][a-z]+)?)"
                                        r"(?=\s*(?:\||Today|Tomorrow|Starting|\d{1,2}:\d{2}|$))", bruto):
                time = f"{sig} {nome}"
                if time not in vistos:
                    vistos.append(time)
            if len(vistos) == 2:
                tip["times"] = vistos
    if not tip.get("times") and (m := re.search(r"\d{1,2}:\d{2}[^|\d]{0,6}\|\s*([A-ZÀ-Ú][\w .'-]{2,40}?)\s*\|\s*([A-ZÀ-Ú][\w .'-]{2,40}?)\s*(?:\||$)",
                                                  re.sub(r"https?://\S+", " ", bruto))):
        # bilhete da Stake: "Sex., 30 De Out. 21:00 | Minnesota Timberwolves | Los Angeles Clippers |"
        if all(_parece_time(x) for x in (m.group(1), m.group(2))):
            tip["times"] = [_limpa_time(m.group(1)), _limpa_time(m.group(2))]
    # (só bilhete da Stake: no cartão da CopaWin "17:15/20:00 | BRASIL - COPA DO BRASIL | FRANÇA - LIGUE 1" virava jogo)
    if not tip.get("times") and (tip.get("casa") == "Stake" or re.search(r"stake", bruto, re.I)) and tip.get("casa") != "CopaWin" and \
            (m := re.search(r"\d{1,2}:\d{2}[^|\d]{0,6}\|\s*(?:\([^)|]{0,3}\)\s*)?[^|A-ZÀ-Ú]{0,6}([A-ZÀ-Ú][\wÀ-ú .,'-]{2,40}?)\s*\|"
                                                  r"\s*(?:\([^)|]{0,3}\)\s*)?[^|A-ZÀ-Ú]{0,6}([A-ZÀ-Ú][\wÀ-ú .,'-]{2,40}?)\s*(?:\||$)",
                                                  re.sub(r"https?://\S+", " ", bruto))):
        # Stake (tênis) com o ícone/bandeira lido como lixo antes do nome e "Sobrenome, Nome":
        # "Qua., 04 De Nov. 07:10 a | 53 Mdlulwa, Wozuko | (=) Noma Akugue Noha |" (03/11: 2% 6506/6509 sem jogo)
        desvira = lambda x: " ".join(reversed([y.strip() for y in x.split(",", 1)])) if "," in x else x
        nomes = [_limpa_time(desvira(m.group(1))), _limpa_time(desvira(m.group(2)))]
        if all(_parece_time(x) for x in nomes):
            tip["times"] = nomes
    # cabeçalho da 1win "Futebol • Brasil • Brasileirão | Palmeiras | Remo | 5 de novembro, 19:30" com o OCR lendo "•" como
    # "e" e o "5" como "o" (05/11 2% 8442 ficou sem jogo)
    if not tip.get("times") and (m := re.search(
            r"(?:futebol|basquete|t[eê]nis|h[oó]quei|v[oô]lei)\s*[•«e·]\s*[^|]{2,70}\|\s*([A-ZÀ-Ú][\wÀ-ú .'&-]{1,40}?)\s*\|"
            r"\s*([A-ZÀ-Ú][\wÀ-ú .'&-]{1,40}?)\s*\|\s*\w{1,2} de [a-zç]+,\s*\d{1,2}:\d{2}", leitura or "", re.I)):
        nomes = [_limpa_time(m.group(1)), _limpa_time(m.group(2))]
        if all(_parece_time(x) for x in nomes):
            tip["times"] = nomes
    if not tip.get("times") and (m := re.search(r"(?:^|\||@|\s)\s*([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s+(?:x|vs)\s+"
                                                  r"([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s*(?:\d{1,2}:\d{2}|\||$)",
                                                  re.sub(r"https?://\S+", " ", leitura or ""))):
        # print de casa: "Corinthians x Mirassol 20:00" / "Newcastle Jets vs Wellington Phoenix"
        if all(_parece_time(x) for x in (m.group(1), m.group(2))):
            tip["times"] = [_limpa_time(m.group(1)), _limpa_time(m.group(2))]
    if not tip.get("times") and leitura:  # print "CR Vasco da Gama RJ - CR Flamen..." (Stake; às vezes com o "x" de fechar)
        # (tênis: "Julia Riera - Sierra, Solana x" — sobrenome, nome com vírgula)
        # (o print pode vir logo depois da unidade da legenda: "0.75u Krueger, Mitchell - Darwin Blanch | x |")
        if m := re.search(r"(?:^|\||\d{1,2}h|\d(?:[.,]\d+)?u)\s*([A-ZÀ-Ú][\w .,'-]{2,40}?)\s+-\s+([A-ZÀ-Ú][\w .,'-]{2,40}?)(?:\.{2,}|…)?\s*(?:x\s*)?(?:\||$)",
                          re.sub(r"https?://\S+", " ", leitura)):
            nomes = [_limpa_time(m.group(1)), _limpa_time(m.group(2))]
            if all(_parece_time(x) for x in nomes):  # "Acima de Abaixo de" não é time
                tip["times"] = nomes
    # nome invertido da Cloudbet ("Mitchell, Davion Total de rebotes") -> "Davion Mitchell"
    desinvertido = re.sub(r"\b([A-ZÀ-Ú][\w'.-]+(?: Jr\.?)?),\s*([A-ZÀ-Ú][a-zà-ú'.-]+)\b(?=\s+(?:-\s*)?(?:Total|Pontos|Rebotes|Assist|\d))",
                          r"\2 \1", bruto)
    candidatos = _nomes(desinvertido, tip.get("times"))
    # 99play: "Cooper Flagg (DAL) mais 34,5" — o jogador é o nome antes da sigla do time entre parênteses
    if m := re.search(r"([A-ZÀ-Ú][\w'.-]+(?: [A-ZÀ-Ú][\w'.-]+){1,3})\s*\([A-Z]{2,4}\)\s*(?:mais|menos|over|under|acima|abaixo)", bruto):
        candidatos = [m.group(1)] + [c for c in candidatos if c != m.group(1)]
    if stat in ("DD", "TD") and lado and linha is not None and linha < 1:
        # Stake "Acima 0.5 Duplo-Duplo" = fazer o duplo-duplo (16/11 Solcia 15939 virou total do jogo Over 0.5): aqui DD
        # conta as estatísticas com 10+, então Acima 0.5 = Over 1.5 (TD: 2.5); Abaixo 0.5 = Under
        linha = 1.5 if stat == "DD" else 2.5
    if stat in ("DD", "TD") and (lado is None or linha is None or linha > 3):
        # "Caleb Wilson para fazer um Duplo Duplo": é sim/não, sem linha -> Sim = 2 (ou 3) estatísticas com 10+
        nao = re.search(r"\bn[aã]o\b|\bno\b|não fazer", t, re.I)
        lado, linha = ("under" if nao else "over"), (1.5 if stat == "DD" else 2.5)
    if tip.get("esporte") == "soccer" and stat == "SOG":
        stat = "SOT"  # "chutes ao gol" no futebol = chutes no alvo
    if stat in STATS_365_SO:
        tip["esporte"] = "soccer"
    if stat in ("SH", "SOT") and tip.get("esporte") in (None, "hockey") and not re.search(r"hoquei|nhl|🏒", _norm(bruto) + bruto) \
            and _esporte(bruto) != "hockey":  # (times da NHL no print também valem: 2% 14352 Suzuki, 15/11)
        tip["esporte"] = "soccer"
    if stat == "SH" and tip.get("esporte") == "hockey":
        stat = "SOG"  # "Chutes" de jogador no hóquei = chutes ao gol (coluna "S" da ESPN)
    # estatística de TIME (1x2 de faltas, impedimentos do time...) antes de prop de jogador
    if tip.get("times") and (est := _estat_do_time(re.sub(r"https?://\S+", " ", t), tip)):
        tip.update(est)
        return tip
    if stat and lado and candidatos and tip.get("esporte") in ("basketball", "hockey", "football", "soccer", None) and \
            (tip.get("esporte") != "soccer" or stat in ("SH", "SOT", "G", "AST") + tuple(STATS_365_SO)):
        # "Anthony Davis WAS" / "Jrue Holiday POR": a sigla do time no fim não é parte do nome (III, IV, Jr ficam)
        candidatos = [re.sub(r"\s(?!(?:II|III|IV|JR|SR)$)[A-Z]{2,3}$", "", c) for c in candidatos]
        # o mercado não é nome ("Acima 0.5 Duplo-Duplo | 4,05 | Yaxel Lendeborg": "Duplo-Duplo" vinha antes do jogador)
        candidatos = [c for c in candidatos if not re.search(r"duplo|triplo|double|acima|abaixo|\btotal\b", c, re.I)]
        # 21/12 Lemos 45503/45449: "Giro Certo" (a casa) e "Baixar Ww" (botão do bilhete) vinham antes do jogador
        candidatos = [c for c in candidatos if not re.search(r"^giro ?certo$|^(?:baixar|compartilhar|repetir)\b", c.strip(), re.I)]
        # o nome de um dos times não é jogador ("Caicedo desarmes ... Chelsea x Manchester United")
        candidatos = [c for c in candidatos if not any(_parecido(c, x) >= 0.85 or _norm(c) == _norm(x) for x in tip.get("times") or [])
                      and not re.search(r"\s[x×]\s\W{0,3}" + re.escape(c) + r"|" + re.escape(c) + r"\W{0,3}\s[x×]\s", bruto)
                      and not re.search(r"\b[A-Z]{2,3} " + re.escape(c) + r"\b", bruto)]  # "POR Trail Blazers" = time
        if not candidatos:
            return tip
        if tip.get("quarto") and stat not in ("PTS", "3PM"):
            tip.pop("quarto")
            return tip  # rebote/assistência num quarto: o lance a lance não dá com certeza -> não registra
        tip.update(tipo="jogador", jogador=candidatos[0], candidatos=candidatos, stat=stat, lado=lado, linha=linha)
        return tip
    # MMA "Jose Henrique Souza vence por KO/TKO/DQ no round 3" (06/11 Oca 8529 virou só "Vencedor"): vence, por um dos
    # métodos, E a luta acaba naquele round
    if tip.get("esporte") == "mma" and \
            (m := re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+vence\s+(?:por|by)\s+([\w/, ]+?)\s+(?:no|in)\s+round\s*([1-5])\b", t, re.I)):
        conv = {"ko": "KO/TKO", "tko": "KO/TKO", "nocaute": "KO/TKO", "dq": "DQ", "desqualificacao": "DQ"}
        metodos = []
        for x in re.split(r"[^\w]+", _norm(m.group(2))):
            if x in ("", "ou", "or", "e"):
                continue
            v = conv.get(x) or ("finalização" if re.match(r"submiss|finaliza", x) else "decisão" if re.match(r"decis|pontos", x)
                                else None)
            if not v:
                metodos = []
                break
            if v not in metodos:
                metodos.append(v)
        if metodos:
            nome = m.group(1).strip(" •·-")
            tip.update(tipo="vence_round", time=(_time_citado(nome, tip["times"]) if tip.get("times") else None) or nome,
                       round=int(m.group(3)), metodo=metodos, periodo="ft")
        return tip
    # estatística (de jogador) que o bot não confere: "Chutes - fora da área (Matheus Cunha)" NÃO é total de gols.
    # Sem certeza do mercado -> não registra
    # MMA "Nina Milosevic por finalização" (06/11 Oca 8616) não é finalização (chute) de futebol
    sem_metodo = re.sub(r"\b(?:por|by) finaliza\w*", " ", _norm(bruto)) if tip.get("esporte") == "mma" else _norm(bruto)
    if re.search(r"\bchutes?\b|finaliza|remate|fora da area|dentro da area|desarme|placage|\bfaltas?\b|impedimento|\bpasses?\b|"
                 r"cruzamento|drible|intercepta|\btoques?\b|tackle|\bfouls?\b|offside", sem_metodo):
        return tip

    # mercados de TIME / JOGO
    n = _norm(t)
    # (Stake/Shuffle: "1ª parte - cantos handicap" = 1º tempo; 02/11 Benfica -1.5 foi conferido pelo jogo todo)
    periodo = "1t" if re.search(r"\b(ht|1 ?t|1o tempo|1º tempo|primeiro tempo|1st half|first half)\b|\b1\s*[ªºa°]?\s*parte\b|"
                                r"\bprimeira parte\b", t, re.I) else "ft"
    # Shuffle "2ª Parte 3.10 | Parte Mais Produtiva" (05/11 2% 8444): a metade com mais pontos/gols (não é aposta do 2º tempo)
    if re.search(r"parte mais produtiva|metade mais produtiva|tempo mais produtivo|highest scoring half", t, re.I):
        if m := re.search(r"\b([12])\s*[ªºa°]?\s*(?:parte|metade|tempo)\b|\b(empate|igual)\b", t, re.I):
            tip.update(periodo="ft", tipo="metade_produtiva", escolha=m.group(1) or "empate")
        return tip
    # CopaWin "GOL CONTRA 10.00 | Sim" (05/11 Envios 8473 virava "Total de gols"): sai gol contra no jogo?
    if re.search(r"\bgol contra\b|\bown goal\b", t, re.I):
        if m := re.search(r"(?:gol contra|own goal)\W{0,6}(?:\d+[.,]\d+\s*\|?\s*)?(sim|n[aã]o|yes|no)\b", t, re.I):
            tip.update(esporte="soccer", periodo="ft", tipo="gol_contra", sim=_norm(m.group(1)) in ("sim", "yes"))
        return tip
    # 99play "Vitor Roque — Qualq. Altura | Marcador" (05/11 Envios 8474): o jogador marca a qualquer momento = gols Over 0.5
    if re.search(r"qualq\w*\.?\s*altura|a qualquer momento|anytime", t, re.I) and re.search(r"marcador|marca|scorer|gol", t, re.I):
        if m := re.search(r"([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s*[—–-]+\s*[Qq]ualq", t) or \
                re.search(r"([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s+(?:marca|para marcar) a qualquer momento", t) or \
                re.search(r"(?:^|\|)\s*[^\w|]{0,3}\s*([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s*\|\s*[^|]{3,80}?\s(?:vs\.?|x)\s"
                          r"[^|]{3,80}?\|\s*(?:[xX]\s*\|\s*)?Marcador a qualquer momento\s*\|\s*\d{1,3}[.,]\d{2}\s*\|\s*R\$", ocr or "") or \
                (re.search(r"@\s*\d+[.,]\d{1,2}", texto or "") and (m4 := re.search(
                    r"(?:^|\|)\s*[^\w|]{0,3}\s*([A-ZÀ-Ú][\wÀ-ú.'-]+(?: [A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s*\|\s*[^|]{3,80}?\s(?:vs\.?|x)\s"
                    r"[^|]{3,80}?\|\s*(?:[xX]\s*\|\s*)?Marcador a qualquer momento\s*\|", ocr or "")) and
                 _norm(m4.group(1)).split()[-1] in _norm(texto or "").split() and m4):
            # ^ odd torta no Tesseract ("225 mM 3.98", 29/11 TP 22664): a legenda traz a odd e o jogador
            # ^ Bingo em Casa "Erling Haaland | Arsenal FC vs Manchester City FC | X | Marcador a qualquer momento | 3.58 |
            # R$151.55" (29/11 Lemos 22534). Só com a odd limpa: o Tesseract lê a turbinada torta ("+20 21.97" = 1.97)
            nome = m.group(1).strip()
            tip.update(esporte="soccer", periodo="ft", tipo="jogador", jogador=nome, candidatos=[nome], stat="G",
                       lado="over", linha=0.5)
        return tip
    # 1win "Primeiro cartão, Palmeiras" (05/11 2% 8442 não foi lida): o time que leva o 1º cartão
    if re.search(r"primeiro cart[aã]o", t, re.I):
        m = re.search(r"primeiro cart[aã]o\s*[,:-]\s*([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s*(?:\||\d|$)", t, re.I)
        alvo = _time_citado(m.group(1), tip["times"]) if m and tip.get("times") else None
        if alvo:
            tip.update(esporte="soccer", periodo="ft", tipo="primeiro_cartao", time=alvo)
        return tip
    if periodo == "ft" and re.search(r"\b2\s*[ªºa°]?\s*parte\b|\bsegunda parte\b|\b2[ºo]? tempo\b|\bsegundo tempo\b|2nd half|second half",
                                     t, re.I):
        return tip  # 2º tempo: não sei conferir com certeza -> não registra
    tip["periodo"] = periodo
    # "All Boys marca primeiro" / 1win "O time que marcar o primeiro gol, CA Todos os Meninos" (= All Boys traduzido)
    if periodo == "ft" and (tip.get("esporte") in ("soccer", None)) and \
            (m := re.search(r"([A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s+(?:marca primeiro|marcar? o primeiro gol|faz o primeiro gol)\b", t)):
        tip["esporte"] = "soccer"
        alvo = _time_citado(m.group(1), tip.get("times")) if tip.get("times") else None
        if not alvo:  # nome traduzido no print (1win): o jogo do time pelo 365scores
            jogo = _jogo_do_time(m.group(1).strip(), dict(tip, recebida=datetime.now(timezone.utc).isoformat()))
            if jogo:
                tip["times"], alvo = jogo, max(jogo, key=lambda x: _parecido(m.group(1), x))
        if alvo:
            tip["tipo"], tip["time"] = "primeiro_gol", alvo
        return tip
    # MMA, método de vitória: "Renato Moicano By Submission | Winning method" / "Erosa, Julian por submissão | Método vencedor"
    if re.search(r"winning method|metodo (?:de )?vit|metodo vencedor", n) and \
            (m := re.search(r"([A-Za-zÀ-ú.,' -]{3,40}?)\s+(?:by|por)\s+(submission|submiss\w*|finaliza\w*|ko|tko|ko/tko|"
                            r"nocaute|decision|decis\w*|pontos)\b", t, re.I)):
        bruto_metodo = _norm(m.group(2))
        metodo = "finalização" if re.match(r"submiss|finaliza", bruto_metodo) else \
            "decisão" if re.match(r"decis|pontos", bruto_metodo) else "KO/TKO"
        nome = m.group(1).strip(" ,|")
        if "," in nome:  # "Erosa, Julian" -> "Julian Erosa"
            nome = " ".join(reversed([x.strip() for x in nome.split(",", 1)]))
        tip["esporte"] = "mma"
        if not tip.get("times") and (v := re.search(r"([A-Z][\w.'-]+(?: [A-Z][\w.'-]+){1,3}) v ([A-Z][\w.'-]+(?: [A-Z][\w.'-]+){1,3})", t)):
            tip["times"] = [v.group(1), v.group(2)]  # Cloudbet: "Renato Moicano v Tom Nolan"
        lutador = (_time_citado(nome, tip["times"]) if tip.get("times") else None) or nome
        # Stake múltipla "Damian Pinas Por KO | Método vencedor | Damian Pinas E 1 | Vencedor e rondas exatas" (08/12 Padovan
        # All Sports 27962): vence por KO E no round 1 -> vence_round; round de outro lutador ou ilegível -> não registra
        if re.search(r"vencedor e rondas? exatas?|winner (?:and|&) exact rounds?", n):
            r_ = re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+[Ee&]\s+(?:round\s*)?([1-5])\s*\|\s*vencedor e rondas? exatas?", t, re.I)
            if not r_ or _norm(r_.group(1).strip(" |")) != _norm(nome):
                return tip
            tip.update(tipo="vence_round", time=lutador, round=int(r_.group(2)), metodo=[metodo], periodo="ft")
            return tip
        tip["tipo"], tip["time"], tip["metodo"] = "metodo", lutador, metodo
        return tip
    # Stake "Jose Delano KO ou Pontos | Forma da Vitória (Hipótese Dupla)" (05/11 Oca 8381 virou "Total"): vence por um
    # dos dois métodos
    if re.search(r"forma da vit", n) and \
            (m := re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+(ko|tko|ko/tko|nocaute|finaliza\w*|submiss\w*|pontos|decis\w*)\s+ou\s+"
                            r"(ko|tko|ko/tko|nocaute|finaliza\w*|submiss\w*|pontos|decis\w*)\b", t, re.I)):
        conv = lambda x: "finalização" if re.match(r"submiss|finaliza", _norm(x)) else \
            "decisão" if re.match(r"decis|pontos", _norm(x)) else "KO/TKO"
        nome = m.group(1).strip(" ,|")
        tip["esporte"] = "mma"
        tip["tipo"], tip["metodo"] = "metodo", [conv(m.group(2)), conv(m.group(3))]
        tip["time"] = (_time_citado(nome, tip["times"]) if tip.get("times") else None) or nome
        return tip
    if tip.get("esporte") == "mma":
        if re.search(r"\btotal\b|rounds?|assaltos?", n):
            tip["tipo"], tip["lado"], tip["linha"] = "rounds", *_linha_lado(t)
            return tip
        # Cloudbet "Patrizi 1.74 | To Win Fight" (06/11 2%:8743): o lutador vem antes da odd
        if luta := re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+\d+[.,]\d+\s*\|\s*to win fight\b", t, re.I):
            tip["tipo"], tip["time"] = "vencedor", _time_citado(luta.group(1).strip(), tip.get("times"))
            return tip
        if re.search(r"venc|vencedor|winner|moneyline|resultado", n):
            antes = re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+vence\b", t, re.I)
            trecho = antes.group(1) if antes else re.split(r"venc\w*|vencedor|resultado", t, flags=re.I)[-1]
            tip["tipo"], tip["time"] = "vencedor", _time_citado(trecho, tip.get("times"))
            return tip
    # 1xBet e parecidas (regra do SharkTrack): "1"/"2" = mandante/visitante. W1/W2 (P1/P2) = vencedor;
    # "Total 1 Over 21.5" / "Individual Total 2 (25.5) Under" / "Time 1 - Mais de 1.5" = total DO TIME; "Handicap 2 (-1.5)"
    if tip.get("times") and len(tip["times"]) == 2:
        num = r"([12])(?![\d.,ºo°])"
        if m := re.search(r"\bhandicap\s*" + num + r"\s*\(?\s*([+-]?\d+(?:[.,]\d+)?)", t, re.I):
            tip["tipo"], tip["time"], tip["handicap"] = "handicap", tip["times"][int(m.group(1)) - 1], _num(m.group(2))
            return tip
        if m := re.search(r"\b(?:individual\s+)?total\s*" + num + r"|\b(?:time|equipe|team)\s*" + num, t, re.I):
            tip["time"] = tip["times"][int(m.group(1) or m.group(2)) - 1]
            if not re.search(r"escanteio|cantos?\b|corners?|cart(oes|ao)|cards?\b", n):
                resto = t[m.end():]
                tip["tipo"], (tip["lado"], tip["linha"]) = "time_total", _linha_lado(resto + " " + t[:m.start()])
                if p := re.match(r"\s*\(\s*(\d+(?:[.,]\d+)?)\s*\)", resto):  # "Total 1 (110.5) Over": a linha é a do parêntese
                    tip["linha"] = _num(p.group(1))
                return tip
        elif m := re.search(r"(?<![\w-])[WP]([12])(?![\w.,])", t):
            tip["tipo"], tip["time"] = "vencedor", tip["times"][int(m.group(1)) - 1]
            return tip
    if tip.get("esporte") in ("tennis", "volleyball") and (m := re.search(r"haver[aá] (?:um )?(\d)\s*[ºo°]? set", t, re.I)):
        # "Haverá um 4º set: não" = o jogo acaba antes do 4º set (Under 3.5); "sim" = Over 3.5
        nao = re.search(r"\bn[aã]o\b", t, re.I)
        tip["tipo"], tip["lado"], tip["linha"] = "total_sets", "under" if nao else "over", int(m.group(1)) - 0.5
        return tip
    if tip.get("esporte") in ("tennis", "volleyball") and re.search(r"sets? exatos?|n[uú]mero exato de sets|exact sets", n + " " + _norm(t)):
        # Stake: "3 1,89 | Sets exatos" = o jogo termina com exatamente 3 sets
        # (ícone lido como letra na frente: "w 3 2,32 | Sets exatos", 05/11 2% 8191)
        # (09/11 2% 11785: "Gwangju Soopers - IBK Altos | 3 | 1,70 | Sets exatos" e "| 3 | Sets exatos | 100 |")
        m = re.search(r"(?<![\d.,])(\d)\s+\d+[.,]\d{2}\s*\|\s*sets? exatos?", t, re.I) or \
            re.search(r"\|\s*(\d)\s*\|\s*(?:\d+[.,]\d{2}\s*\|\s*)?sets? exatos?", t, re.I) or \
            re.search(r"sets? exatos?\D{0,6}(\d)\b", t, re.I)
        tip["tipo"], tip["lado"], tip["linha"] = "total_sets", "exato", int(m.group(1)) if m else None
        return tip
    if tip.get("esporte") in ("tennis", "volleyball") and re.search(r"total (de )?sets|sets", n) and \
            not re.search(r"handicap de sets|sets? handicap", n):  # (handicap de sets: logo abaixo)
        tip["tipo"], tip["lado"], tip["linha"] = "total_sets", *_linha_lado(t)
        # o OCR da Shuffle come o ponto: "Mais De 25 | Total Sets" = 2.5 (11/11: 2%:12110 Over "25" com 3 sets virou RED)
        if tip["linha"] is not None and 10 <= tip["linha"] < 60 and tip["linha"] % 10 == 5:
            tip["linha"] = tip["linha"] / 10
        return tip
    if tip.get("esporte") == "tennis" and re.search(r"handicap de (jogos|games)|games handicap", n):
        if m := re.search(r"\(\s*([+-]?\d+(?:[.,]\d+)?)\s*\)", t):
            tip["tipo"], tip["handicap"] = "handicap_games", _num(m.group(1))
            # o jogador escrito logo antes do "(": "Krueger, Mitchell - Darwin Blanch | x | Krueger, Mitchell (4.5)"
            colado = _limpa_time(re.split(r"\||\s[x×]\s|\s-\s", t[:m.start()])[-1].strip())
            tip["time"] = (_time_citado(colado, tip.get("times")) if tip.get("times") and colado else None) \
                or _time_citado(t[:m.start()], tip.get("times")) or _time_citado(t, tip.get("times"))
        return tip
    # "Levski Sofia (2.5) | Handicap de sets" (Stake, vôlei/tênis): handicap no placar de SETS (o placar do vôlei já é em
    # sets); sem sinal = positivo, como a Stake mostra (04/11 Envios 6700 virou "Total de sets")
    if re.search(r"handicap de sets|sets? handicap", n) and tip.get("times") and \
            (m := re.search(r"([A-ZÀ-Ú][^|()]{1,40}?)\s*\(\s*([+-]?\d+(?:[.,]\d+)?)\s*\)", t)):
        dono = _time_citado(m.group(1), tip["times"])
        if dono:
            tip.update(tipo="handicap", time=dono, handicap=_num(m.group(2)), periodo="ft", lado=None, linha=None)
            return tip
    # "Total jogos" (Stake em português) sem esporte identificado = total de games do tênis (03/11: 2% 6506 ficou "Total")
    if (tip.get("esporte") == "tennis" or tip.get("esporte") is None and re.search(r"\btotal jogos\b", n)) and \
            re.search(r"total (de )?(jogos|games)", n):
        tip["esporte"] = "tennis"
        tip["tipo"], tip["lado"], tip["linha"] = "total_games", *_linha_lado(t)
        return tip
    # Cloudbet em português (08/11 Lemos 10613): "10-25 Probabilidade De Cartão Na Partida" = "10-25 Booking Match odds"
    if re.search(r"booking|pontos de cart|probabilidade de cart", n) and tip.get("times"):
        # Cloudbet "10-25 Booking Match odds": qual time leva mais PONTOS DE CARTÃO (amarelo 10, vermelho 25); empate perde
        if re.search(r"match odds|1x2|vencedor|resultado|winner|probabilidade de cart", n):
            # (Cloudbet em português: "9) REN @3.21 | ..." = escudo lido como "9)" e "@" antes da odd)
            sigla = re.search(r"(?:^|\||\d\)\s)\s*([A-Z]{2,4}|Draw|Empate)\s*(?:\||@?\s*\d)", leitura or t)
            alvo = None
            if sigla and sigla.group(1).lower() in ("draw", "empate"):
                alvo = "empate"
            elif sigla:  # "NFO" = Nottingham Forest: as letras da sigla aparecem em ordem no nome, começando pela 1ª
                s = sigla.group(1).lower()
                cabem = [x for x in tip["times"] if _norm(x).startswith(s[0]) and re.search(".*".join(s), _norm(x).replace(" ", ""))]
                alvo = cabem[0] if len(cabem) == 1 else None
            if alvo:
                tip["tipo"], tip["time"] = "booking_vencedor", alvo
        else:
            tip["tipo"], (tip["lado"], tip["linha"]) = "booking_total", _linha_lado(t)
        return tip
    if re.search(r"escanteio|cantos?\b|corners?", n) or re.search(r"cart(oes|ao)|cards?\b", n):
        tip["tipo"] = "escanteios" if re.search(r"escanteio|cantos?\b|corners?", n) else "cartoes"
        if re.search(r"handicap|\bhcap\b|\bah\b", n) and tip.get("times") and \
                (m := re.search(r"(?<![\w.])([+-]\s*\d+(?:[.,]\d+)?)", t)):
            # HANDICAP de escanteios/cartões: (do time) − (do adversário) + handicap. Não é total!
            tip["tipo"] = "handicap_" + tip["tipo"]
            tip["handicap"] = _num(m.group(1).replace(" ", ""))
            antes = re.split(r"\||\n|\s[x×]\s|\s-\s|[^\w\s().'-]", t[:m.start()])[-1]
            tip["time"] = (_time_citado(antes, tip["times"]) if antes.strip(" (") else None) or _time_citado(t, tip["times"])
            return tip
        # 17/12 (Padovan 39994, dono: "isso aqui foi green, voce leu errado"): "AS Mónaco FC -2.5 cantos na 1ª parte" (Stake)
        # = HANDICAP de escanteios do Mônaco, não Under 2.5 do jogo. Só com UM time logo antes do sinal (no Lemos o jogo vem
        # antes: "Kopenhagen x Lugano +9.0 Cantos" = Over 9)
        if tip.get("times") and (m := re.search(r"(?<![\w.])([+-]\s*\d+(?:[.,]\d+)?)\s*(?:cantos|escanteios|corners)\b", t, re.I)):
            antes = re.split(r"[|\n·•]|\s[x×]\s|\bvs\.?\s", t[:m.start()])[-1]
            if not re.search(r"\s[x×]\s|\bvs\b", t[max(0, m.start() - 80):m.start()].split("·")[-1].split("|")[-1], re.I) and \
                    antes.strip() and (alvo_ := _time_citado(antes, tip["times"])):
                tip["tipo"] = "handicap_" + tip["tipo"]
                tip["handicap"], tip["time"] = _num(m.group(1).replace(" ", "")), alvo_
                return tip
        tip["lado"], tip["linha"] = _linha_lado(t)
        if tip["tipo"] == "cartoes" and re.search(r"amarel|yellow", n):
            tip["amarelos"] = True  # "Cartões amarelos": o vermelho não conta
        # do TIME, não do jogo: "Escanteios. Al-Shamal SC total, Abaixo De 3.5" (1win) / "Escanteios do Flamengo"
        if tip.get("times") and (m := re.search(r"(?:escanteios?|cantos?|corners?|cart[õo]es|cards?)\.?\s*(?:d[oa]\s+)?"
                                                r"([A-Za-zÀ-ú0-9.' -]{3,40}?)\s*(?:total|,|\||over|under|mais|menos|acima|abaixo)",
                                                t, re.I)):
            alvo = max(tip["times"], key=lambda x: _parecido(x, m.group(1)))
            if _parecido(alvo, m.group(1)) >= 0.85 or _parecido(m.group(1), alvo) >= 0.85:
                tip["time"] = alvo
        # 10/12 (Lemos 29794, dono: "NAO PODE ERRAR mais leitura da 1win"): a 1ª menção era "Cards 2,25u" (legenda) e o OCR
        # enfiou a odd no meio da linha da 1win: "Cartoes amarelos. Bayer 04 Leverkusen 225. | ODD_BOTAO 2.25 | total, Acima
        # De 1.5". Reserva: TODAS as menções, só quando o "total," vem logo depois do nome (tirando a odd do meio)
        if tip.get("times") and not tip.get("time"):
            for m in re.finditer(r"(?:escanteios?|cantos?|corners?|cart[õo]es(?: amarelos)?|cards?)\.\s*([A-Za-zÀ-ú0-9.' -]{3,40}?)"
                                 r"(?:\s+\d+(?:[.,]\d+)?\.?)?[\s|]*(?:ODD_BOTAO\s+\d+(?:[.,]\d+)?[\s|]*)?total\s*,\s*(?:acima|abaixo|mais|menos)\s+de\s+(\d+(?:[.,]\d+)?)", t, re.I):
                if tip.get("linha") is None or abs(_num(m.group(2)) - tip["linha"]) > 1e-9:
                    continue  # 17564: o print tinha o total do JOGO 4.5 (a aposta) e o do La Coruña 2.5: só a linha da tip
                alvo = max(tip["times"], key=lambda x: _parecido(x, m.group(1)))
                if _parecido(alvo, m.group(1)) >= 0.85 or _parecido(m.group(1), alvo) >= 0.85:
                    tip["time"] = alvo
                    break
        # "Manchester City total, Acima De 1.5" (o OCR quebrou "Cartões amarelos. Manchester | City total" em duas linhas)
        if tip.get("times") and not tip.get("time"):
            citados = [x for x in tip["times"] if re.search(re.escape(x) + r"\s+total\b(?!\.)", t, re.I)]
            if len(citados) == 1:
                tip["time"] = citados[0]
    elif re.search(r"ambas", n):
        tip["tipo"], tip["sim"] = "ambas", not re.search(r"\bnao\b|\bno\b", n)
    elif re.search(r"handicap|\(\s*[+-]\d", n + t):
        sem_link = re.sub(r"https?://\S+", " ", t)  # "ligue-1" do link não é handicap -1
        # Stake: "Le Havre AC (2)" = Le Havre +2 (sem sinal é positivo); "(-1.5)" / "(+0.5)"
        def perto(trecho):  # o nome colado no "(" ("Krueger, Mitchell (4.5)" -> Mitchell Krueger)
            trecho = _limpa_time(re.split(r"\||\s[x×]\s|\s-\s", trecho)[-1])
            notas = {x: max(_parecido(x, trecho), _parecido(trecho, x)) for x in tip["times"]}
            melhor = max(notas, key=notas.get)
            return melhor if notas[melhor] >= 0.6 and list(notas.values()).count(notas[melhor]) == 1 else None
        # LuckVolt (08/12 Envios 28074): "Sporting CP Sub-19 O 2.08 x | Handicap asiático" = time, linha (o "O" é o zero) e
        # odd colados, antes do mercado. Lia "Roma Sub-19 +0" (o outro time)
        if tip.get("times") and (m := re.search(r"([A-Za-zÀ-ú][\w .'-]{2,40}?)\s+([+-]?\d+(?:[.,]\d+)?|O)\s+\d+[.,]\d+\s*x?\s*\|\s*handicap asi",
                                                sem_link, re.I)) and (alvo := perto(m.group(1))):
            tip["tipo"], tip["handicap"], tip["time"] = "handicap", 0.0 if m.group(2) == "O" else _num(m.group(2)), alvo
        # 1win: "Handicap, FC Zhenys 0" (o OCR lê o zero como "O"); handicap 0 = empate devolve
        elif tip.get("times") and (m := re.search(r"handicap,\s*([^|]{2,40}?)\s+([+-]?\d+(?:[.,]\d+)?|O)\s*(?:\||$)", sem_link, re.I)) \
                and (alvo := perto(m.group(1))):
            tip["tipo"], tip["handicap"], tip["time"] = "handicap", 0.0 if m.group(2) == "O" else _num(m.group(2)), alvo
        elif tip.get("times") and (m := re.search(r"([A-Za-zÀ-ú][\w .,'-]{2,40}?)\s*\(\s*([+-]?\d+(?:[.,]\d+)?)\s*\)", sem_link)) \
                and (alvo := perto(m.group(1))):
            tip["tipo"], tip["handicap"], tip["time"] = "handicap", _num(m.group(2)), alvo
        elif m := re.search(r"(?<![\w.])([+-]\s*\d+(?:[.,]\d+)?)", sem_link):
            t = sem_link
            tip["tipo"], tip["handicap"] = "handicap", _num(m.group(1).replace(" ", ""))
            # o time é o escrito logo antes da linha ("Goyang x Samsung Thunders Samsung (+2.5)" -> Samsung),
            # não o primeiro do jogo
            antes = re.split(r"\||\n|\s[x×]\s|\s-\s|🇰🇷|[^\w\s().'-]", t[:m.start()])[-1]
            tip["time"] = _time_citado(antes, tip.get("times")) if antes.strip(" (") else None
            tip["time"] = tip["time"] or _time_citado(t, tip.get("times"))
    elif re.search(r"nao marc", n):
        tip["tipo"], tip["lado"], tip["linha"], tip["time"] = "time_total", "under", 0.5, _time_citado(t, tip.get("times"))
    # (\b: o "under" de "Oklahoma City THUNDER vence" virava total — 06/11 Oca 8982)
    elif re.search(r"\btotal\b|gols?\b|pontos\b|\bover\b|\bunder\b|mais de|menos de|acima|abaixo", n):
        lado, linha = _linha_lado(t)
        tip["tipo"], tip["lado"], tip["linha"] = "total", lado, linha
        # "Acima 3.5 Assistências · 76ers x Heat" (25/11 Oca 20131: o nome do jogador só no print) é prop de JOGADOR, não total
        # do jogo (deu green com 6 pontos no começo do jogo): sem o jogador, não registra
        if re.search(r"assist|rebot|recep|jardas|roubo|toco|bloqueio|cestas? de 3|tr[eê]s convertid|desarme|placage|faltas", n) and                 not re.search(r"total de (pontos|gols)|pontos do jogo", n):
            tip.pop("tipo"), tip.pop("lado"), tip.pop("linha")
        # total de UM time só quando o nome vem colado no "total" ("Atlético Calatayud total, Abaixo de 0.5");
        # "Auriense x La Coruña | -5.75 Gols" é o total do JOGO
        # (com a vírgula da 1win: "Palmeiras\nTotal de gols" é o 2º time do jogo seguido do mercado do JOGO)
        antes = re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+total\s*,", t, re.I)
        alvo = None
        if antes and tip.get("times"):
            cand = max(tip["times"], key=lambda x: _parecido(x, antes.group(1)))
            alvo = cand if _parecido(cand, antes.group(1)) >= 0.85 else None
        if alvo:
            tip["tipo"], tip["time"] = "time_total", alvo
    elif re.search(r"chance dupla|dupla chance|double chance", n) and tip.get("times"):
        sel = re.search(r"(empate|[A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s+ou\s+(empate|[A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s*(?:\||\d|$)", t, re.I)
        if sel:
            lados = [x.strip() for x in sel.groups()]
            com_empate = any(x.lower() == "empate" for x in lados)
            time_sel = next((x for x in lados if x.lower() != "empate"), None)
            tip["tipo"], tip["com_empate"] = "chance_dupla", com_empate
            tip["time"] = _time_citado(time_sel, tip["times"]) if com_empate else None  # sem empate: os dois times
    elif re.search(r"empate sem aposta|empate anula|empate dev\w{1,4}ve|draw no bet|sem empate", n):
        # Stake "43 Como 1907 3,65 | Empate sem aposta" (05/11 2% 8207 virou aposta no EMPATE): vencedor, empate devolve
        sel = re.search(r"(?:^|\|)[^A-Za-zÀ-ú|]*([A-Za-zÀ-ú][^|]{2,40}?)\s+\S?\s*\d+[.,]\d{2}\s*\|\s*(?:empate sem aposta|empate anula|"
                        r"draw no bet)", t, re.I)
        # CopaWin "VENCEDOR (SEM EMPATE) 1.73 | Arsenal Sarandi | & Comunicaciones vs Arsenal Sarandi": a seleção é o
        # pedaço logo depois da odd (14/11 Envios 14501 pegou o 1º time do jogo e deu red no lugar de green)
        depois = re.search(r"sem empate\)?\s*\d+[.,]\d{2}\s*\|\s*([A-Za-zÀ-ú][^|&]{2,40}?)\s*\|", t, re.I)
        nome = sel.group(1).strip() if sel else depois.group(1).strip() if depois else \
            re.split(r"empate sem aposta|empate anula|empate dev\w{1,4}ve|draw no bet|sem empate", t, flags=re.I)[-1]
        tip["tipo"], tip["time"] = "dnb", _time_citado(nome, tip.get("times")) if tip.get("times") else None
        if not tip["time"] and sel and not tip.get("times"):
            tip["time"] = _limpa_time(nome)
        if not tip["time"]:  # sem saber o time: não registra (nada de chute)
            tip.pop("tipo"), tip.pop("time")
    elif re.search(r"\bempate\b|\bdraw\b", n):
        tip["tipo"] = "empate"
    elif re.search(r"venc|resultado final|resultado do tempo regulamentar|resultado da partida|moneyline|\bml\b|winner|"
                   r"vencedor|match odds|\b1x2\b", n):  # (1win: "Resultado do tempo regulamentar, União Omaha")
        antes = re.search(r"([A-Za-zÀ-ú.' -]{3,40}?)\s+vence\b", t, re.I)  # "Sacramento Kings vence"
        # Stake: "Real Madrid CF v 2,05 | 1x2" = a seleção vem ANTES da odd e do "1x2" (04/11 2% 7427 virou o AEK, o 1º do jogo)
        if not antes and (sel := re.search(r"(?:^|\|)\s*([A-Za-zÀ-ú][^|]{2,40}?)\s+\S?\s*\d+[.,]\d{2}\s*\|\s*1x[2z]\b", t, re.I)) \
                and _time_citado(sel.group(1), tip.get("times")):
            antes = sel
        # 99play: "Crystal Palace x Liverpool | Liverpool | 1x2 | +48 >> 1.70" = a seleção é o pedaço logo antes do "1x2"
        # (08/11 Envios 10619 virou "Vencedor: Crystal Palace", o 1º do jogo)
        if not antes and (sel := re.search(r"\|\s*([A-Za-zÀ-ú][^|]{2,40}?)\s*\|\s*1x2\s*\|", t, re.I)) \
                and " x " not in sel.group(1).lower() and _time_citado(sel.group(1), tip.get("times")):
            antes = sel
        # 10/12 (Lemos 29860, Betaro/Velvet; dono: "como pode voce errar isso?"): "Juventus Vencedor do encontro" = a seleção
        # vem ANTES do mercado (lia o que vinha depois: "Haoel Beer Sheva", o 1º do jogo)
        if not antes and (sel := re.search(r"([A-Za-zÀ-ú][\wÀ-ú.' -]{2,40}?)\s+vencedor do encontro\b", t, re.I)) \
                and _time_citado(sel.group(1), tip.get("times")):
            antes = sel
        trecho = antes.group(1) if antes else re.split(r"venc\w*|resultado final|resultado do tempo regulamentar", t, flags=re.I)[-1]  # "Vencerá a partida, X"
        tip["tipo"], tip["time"] = "vencedor", _time_citado(trecho, tip.get("times"))
        if not tip["time"] and tip.get("times") and "|" in t:
            # print: "Hamilton Hammers 1,97 | Vencedor (incluindo..." / "Resultado do tempo regulamentar, | FC Brest"
            partes = [x.strip() for x in t.split("|")]
            for i, x in enumerate(partes):
                if re.search(r"venc|resultado|moneyline|winner", _norm(x)):
                    for viz in partes[i + 1:i + 2] + partes[max(i - 1, 0):i]:
                        tip["time"] = _time_citado(re.sub(r"\d+[.,:]\d+", "", viz), tip["times"])
                        if tip["time"]:
                            break
                    break
    return tip


NAO_NOME = {"total", "mais", "menos", "over", "under", "acima", "abaixo", "pontos", "rebotes", "assistencias", "simples",
            "primeiro", "segundo", "terceiro", "quarto", "tempo", "periodo",
            "aberto", "futebol", "basquete", "hoquei", "nba", "nhl", "nfl", "jogadores", "jogador", "resumo", "apostas",
            "aposta", "maxima", "para", "ganhar", "retornar", "selecoes", "pendente", "cotacoes", "valor", "ganho",
            "possivel", "stake", "cloudbet", "play", "rebounds", "points", "assists", "made", "pointers", "concluido",
            "incluindo", "prorrogacao", "qui", "qua", "out", "de", "do", "da", "entrada", "fair", "jogo", "brt",
            "tres", "convertidos", "convertidas",  # Stake: "Abaixo 2.5 Três Convertidos" (cestas de 3)
            "chutes", "chute", "gol"}  # CopaWin: "O CHUTES NO GOL DO JOGADOR — 4.50 | Agustin Giay 1+"


def _nomes(texto, times=None):
    """Possíveis nomes de jogador no texto/print (conferidos depois no box score). "Sobrenome, Nome" vira "Nome Sobrenome"."""
    achados = []
    # (09/11 Oca 11759 "Johnson, Cameron mais de 1.5 assistências": seguido de mais/menos também)
    for m in re.finditer(r"\b([A-ZÀ-Ú][\w'.-]+),\s*([A-ZÀ-Ú][\w'.-]+)\b(?=\s*(?:-|\d|\||$|(?:mais|menos|over|under|acima|abaixo)\b))", texto):
        achados.append(f"{m.group(2)} {m.group(1)}")
    # DeAndre, De'Andre; "DJ Moore", "RJ Barrett", "AJ Dybantsa", "OG Anunoby" (09/11 Oca 10050 virou total do jogo)
    for m in re.finditer(r"\b((?:[A-Z]J|OG|[A-ZÀ-Ú][a-zà-ú'.]*(?:[A-Z][a-zà-ú'.]+)?)(?:[- ][A-ZÀ-Ú][\w'.]+){1,2})", texto):
        nome = m.group(1).strip()
        partes = re.split(r"(?<=\S)[ ](?=\S)", nome)
        # "Karlo Matkovic Total Rebounds": o nome vai até a 1ª palavra que não é de nome ("Total")
        corte = next((i for i, p in enumerate(partes) if _norm(p) in NAO_NOME), len(partes))
        if corte < len(partes):
            if corte < 2:
                continue
            nome = " ".join(partes[:corte])
        palavras = [_norm(p) for p in re.split(r"[ -]", nome)]
        if any(p in NAO_NOME for p in palavras):
            continue
        if times and any(_parecido(nome, x) >= 0.8 or _parecido(_ultimo(x), nome) >= 0.9 for x in times):
            continue  # é nome de time
        achados.append(nome)
    vistos, saida = set(), []
    for n in achados:
        if _norm(n) not in vistos:
            vistos.add(_norm(n))
            saida.append(n)
    return saida[:6]


def _time_citado(trecho, times):
    """Qual dos dois times aparece no trecho (aproximado)."""
    if not times:
        return _norm(trecho).strip()[:40] or None
    melhor = max(times, key=lambda x: _parecido(x, trecho))
    return melhor if _parecido(melhor, trecho) >= 0.6 else None


# seleções: a tip vem em português ("Tchéquia x Espanha") e o Flashscore usa inglês ("Czech Republic - Spain"): 12/11 os
# escanteios/cartões de Tchéquia x Espanha e San Marino x Bielorrússia ficaram em aberto. Chaves já normalizadas (_norm).
PAIS_EN = {"republica checa": "czech republic", "republica tcheca": "czech republic", "rep checa": "czech republic",
           "tchequia": "czech republic", "chequia": "czech republic", "checa": "czech republic",
           "irlanda do norte": "northern ireland", "macedonia do norte": "north macedonia", "ilhas faroe": "faroe islands",
           "estados unidos": "usa", "coreia do sul": "south korea", "arabia saudita": "saudi arabia",
           "africa do sul": "south africa", "costa do marfim": "ivory coast", "nova zelandia": "new zealand",
           "albania": "albania", "alemanha": "germany", "armenia": "armenia", "austria": "austria",
           "azerbaijao": "azerbaijan", "belgica": "belgium", "bielorrussia": "belarus", "bosnia": "bosnia",
           "bulgaria": "bulgaria", "cazaquistao": "kazakhstan", "chipre": "cyprus", "colombia": "colombia",
           "croacia": "croatia", "dinamarca": "denmark", "escocia": "scotland", "eslovaquia": "slovakia",
           "eslovenia": "slovenia", "espanha": "spain", "estonia": "estonia", "finlandia": "finland", "franca": "france",
           "gales": "wales", "georgia": "georgia", "grecia": "greece", "holanda": "netherlands", "paises baixos": "netherlands",
           "hungria": "hungary", "inglaterra": "england", "irlanda": "ireland", "islandia": "iceland", "italia": "italy",
           "japao": "japan", "letonia": "latvia", "lituania": "lithuania", "luxemburgo": "luxembourg", "moldavia": "moldova",
           "marrocos": "morocco", "mexico": "mexico", "noruega": "norway", "polonia": "poland", "romenia": "romania",
           "russia": "russia", "servia": "serbia", "suecia": "sweden", "suica": "switzerland", "turquia": "turkey",
           "ucrania": "ukraine", "brasil": "brazil", "paraguai": "paraguay", "uruguai": "uruguay", "equador": "ecuador",
           "camaroes": "cameroon", "egito": "egypt", "tunisia": "tunisia", "argelia": "algeria", "catar": "qatar"}
_PAIS_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, PAIS_EN), key=len, reverse=True)) + r")\b")


def _pais_en(n):
    """nome já normalizado -> com o país em inglês ("ze espanha" -> "ze spain")."""
    return _PAIS_RE.sub(lambda m: PAIS_EN[m.group(1)], n)


def _parecido(nome, texto):
    """Quanto 'nome' parece 'texto' (0 a 1). Guarda o resultado (28/11: comparar cada tip aberta com todos os jogos do dia,
    a cada rodada, era o que mais gastava CPU no servidor e deixava o bot lento)."""
    if not isinstance(nome, str) or not isinstance(texto, str):
        return _parecido_calc(nome, texto)
    return _parecido_memo(nome, texto)


@__import__("functools").lru_cache(maxsize=500000)
def _parecido_memo(nome, texto):
    return _parecido_calc(nome, texto)


def _parecido_calc(nome, texto):
    a, t = _pais_en(_norm(nome)).replace(" ", ""), _pais_en(_norm(texto)).replace(" ", "")
    if not a or not t:
        return 0
    # "America MG" = "América Mineiro" / "Atletico GO" = "Atlético Goianiense" (o estado fica no nome ambíguo)
    if m := re.match(r"(.+\s)(mg|go|pr)$", _norm(nome)):
        extenso = (m.group(1) + {"mg": "mineiro", "go": "goianiense", "pr": "paranaense"}[m.group(2)]).replace(" ", "")
        if extenso in t:
            return 1.0
    if a in t:
        return 1.0
    if len(t) >= 6 and a.startswith(t):
        return 0.95  # 'Grêmio FBPA' na tip, 'Grêmio' na fonte (o nome da fonte é o começo do da tip)
    n = len(a)
    return max((difflib.SequenceMatcher(None, a, t[i:i + n]).ratio() for i in range(0, max(1, len(t) - n + 1))), default=0)


CAMPOS_PERNA_COMBO = ("tipo", "time", "lado", "linha", "handicap", "periodo", "sim", "amarelos", "estat", "empate",
                      "com_empate", "europeu", "metodo", "jogador", "candidatos", "stat", "quarto", "round", "mapa")


def _linhas_mercado(texto):
    """Linhas "+4.5 Cards 2u" / "+2.5 Cards Espanhol 1,75u" (Lemos): [(sinal, linha, mercado, time, unidades)].
    Só cartões/escanteios/chutes; menos de 2 linhas = não é esse caso."""
    achadas = []
    # (26/11 Lemos 20887: o time também vem ANTES: "Creta +1.5 Cards 1u")
    for m in re.finditer(r"(?im)^[ \t]*(?:([A-ZÀ-Ú][^\n\d+-]{1,30}?)[ \t]+)?([+-])\s?(\d+(?:[.,]\d+)?)\s+(cards?|cart[õo]es|escanteios|corners?|sots?|chutes)\b"
                         r"[ \t]*([^\n\d]*?)[ \t]*(\d+(?:[.,]\d+)?)\s*u\s*$", texto or ""):
        time = (m.group(1) or "").strip() or m.group(5).strip()
        achadas.append((m.group(2), m.group(3).replace(",", "."), m.group(4), time, m.group(6).replace(",", ".")))
    return achadas


def _linha_odd_por_ordem(ocr, n, i, time):
    """Quando a odd não aparece logo depois da linha (o OCR quebra "Acima | De 25"): a i-ésima seleção do print da 1win
    leva o i-ésimo botão azul (ODD_BOTAO), desde que haja um botão por linha da legenda; a linha do time vem do print
    ("OFI Creta total, Acima De 2.5"). -> (linha do print ou None, odd) ou None."""
    leitura = ocr or ""
    botoes = []
    for m in re.finditer(r"ODD_BOTAO\s*(\d+[.,]\d{2})", leitura):
        v = m.group(1).replace(",", ".")
        if v not in botoes:
            botoes.append(v)
    if len(botoes) != n:
        return None
    linha = None
    if time and (tm := re.search(re.escape(time) + r"\s+total", leitura, re.I)):
        ls = {f"{a}.{b}" for a, b in re.findall(r"(?:acima|abaixo)\W*de\s*(\d{1,2})[.,]?(5)(?!\d)", leitura[tm.end():tm.end() + 60], re.I)}
        if len(ls) != 1:
            return None
        linha = ls.pop()
    return linha, botoes[i - 1]


def _odd_secao(ocr, sinal, linha, time):
    """Odd de "Acima/Abaixo De <linha>" no print da 1win: na seção do time ("Cartões amarelos. Espanhol total") ou na do
    jogo ("Total. Cartões amarelos", antes de qualquer seção de time). None se não achar UMA só."""
    if not ocr:
        return None
    secao = ocr
    tm = re.search(re.escape(time) + r"\s+total", ocr, re.I) if time else None
    if time:
        if not tm:
            return None
        secao = ocr[tm.end():]
        if prox := re.search(r"\.\s*total\b|\btotal\.", secao, re.I):
            secao = secao[:prox.start()]
    elif primeiro := re.search(r"\.\s*[\wÀ-ú ]{3,30}\s+total\b", ocr, re.I):
        secao = ocr[:primeiro.start()]
    lado = r"acima|mais" if sinal == "+" else r"abaixo|menos"
    odds = {m.group(1) for m in re.finditer(r"(?:" + lado + r")\s*de\s*" + re.escape(linha) + r"\s*\|?\s*(\d+[.,]\d{2})(?!\d)",
                                            secao, re.I)}
    return odds.pop().replace(",", ".") if len(odds) == 1 else None


def _ou_mais_menos(s):
    """"Kyle Kuzma 2.5 ou menos assistências" -> "Kyle Kuzma Menos de 2.5 assistências" (Oca 14966, 16/11) e
    "Bey, Saddiq Abaixo de 5.5 rebotes" -> "Saddiq Bey Abaixo de 5.5 rebotes" (Oca 15539: nome da Cloudbet ao contrário)."""
    s = re.sub(r"(\d+(?:[.,]\d+)?)\s+ou\s+(menos|mais)\b", lambda m: f"{m.group(2).capitalize()} de {m.group(1)}", s or "",
               flags=re.I)
    return re.sub(r"(?m)^(\s*(?:•\s*)?)([A-ZÀ-Ú][\w'.-]+(?:\s(?:Jr\.?|Sr\.?|II|III|IV))?),\s*([A-ZÀ-Ú][\w'.-]+)"
                  r"(?=\s+(?i:acima|abaixo|mais|menos|over|under|\d|-|·))",
                  lambda m: f"{m.group(1)}{m.group(3)} {m.group(2)}", s)


def _leitura_alt(msg_id):
    """Texto do print desta mensagem pelo 2º leitor (leitor2/RapidOCR), se o print existe ("" se não)."""
    base = str(msg_id).split("#")[0]
    arq = cupula.PASTA / "cupula_prints" / f"{base}.jpg"
    if not base.isdigit() or not arq.exists():
        return ""
    try:
        import leitor2
        return leitor2.ler(arq)
    except Exception as ex:
        log.error(f"Resultados: 2º leitor {msg_id}: {ex}")
        return ""


def _linhas_print(ocr):
    """[(lado, linha, odd)] do print da Cloudbet, na ordem e sem repetir: "O 2.5 @ 1.94" / "U 1.5 @ 2.25". O OCR lê o
    "O" como "0" ("02.5 @ 1.94") e às vezes perde o ponto ("U15 @ 2.25" = 1.5: linha de prop termina em .5)."""
    achados = []
    # (16/11: a tabela da Cloudbet vem sem o "@": "O 17.5 | 1.82" / "017.5 1.82" — ESCADA do Oca 15682 não foi lida)
    for m in re.finditer(r"(?<![\w.,])([OU0])\s?(\d{1,2}(?:[.,]\d)?)\s*(?:@|\|)?\s*(\d{1,2}[.,]\d{2})(?![\d.,])", ocr or ""):
        lin = m.group(2).replace(",", ".")
        if "." not in lin and len(lin) == 2 and lin.endswith("5"):
            lin = f"{lin[0]}.5"
        item = ("Menos de" if m.group(1) == "U" else "Mais de", lin, _num(m.group(3)))
        if item not in achados:
            achados.append(item)
    return achados


# Linhas que NÃO existem para o mercado do jogo inteiro (03/12, auditoria das 6.089 tips: 24 leituras assim, todas erradas
# — "total de gols 52.5", "total 0.5" no hóquei e "total 3.5" na NFL eram props de jogador lidas como total do jogo; e
# "Over 18 gols" era o "+18" do rodapé). Só vale para o jogo todo (sem tempo/quarto/set). (mínimo, máximo)
LINHAS_POSSIVEIS = {("total", "soccer"): (0.5, 9.5), ("time_total", "soccer"): (0.5, 6.5),
                    ("escanteios", "soccer"): (1.5, 25.5), ("cartoes", "soccer"): (0.5, 15.5),
                    ("total", "hockey"): (2.5, 12.5), ("time_total", "hockey"): (0.5, 7.5),
                    ("total", "football"): (20, 110), ("time_total", "football"): (3, 60)}


def _linha_impossivel(tip, esporte=None):
    """Motivo (texto) se a linha/odd da tip (ou de alguma perna da múltipla) não pode existir; None se está ok."""
    for p in [tip] + list(tip.get("pernas") or []):
        es = p.get("esporte") or esporte or tip.get("esporte")
        lim = LINHAS_POSSIVEIS.get((p.get("tipo"), es))
        if lim and p.get("linha") is not None and (p.get("periodo") or "ft") == "ft" and not p.get("quarto") \
                and not p.get("set") and not (lim[0] <= p["linha"] <= lim[1]):
            return f"{p['tipo']} de {es} com linha {p['linha']:g} (possível: {lim[0]:g} a {lim[1]:g})"
    if tip.get("tipo") != "combo" and (tip.get("odd") or 0) > 200:
        return f"odd @{tip['odd']:g} numa simples"
    # múltipla de jogos DIFERENTES com a odd de cada perna: o produto tem que bater com a odd total (regra do usuário).
    # Aceita casa que turbina (odd até ~1,6x o produto) ou arredonda; mesmo jogo não entra (a casa ajusta a correlação).
    ps = tip.get("pernas") or []
    jogos = {tuple(sorted(_norm(x) for x in (p.get("times") or []))) for p in ps}
    if tip.get("tipo") == "combo" and tip.get("odd") and len(ps) >= 2 and all(p.get("odd") for p in ps) \
            and len(jogos) == len(ps) and all(jogos):
        prod = 1.0
        for p in ps:
            prod *= p["odd"]
        if not 0.6 <= prod / tip["odd"] <= 1.05:
            return f"produto das odds das pernas {prod:.2f} não bate com a odd da múltipla @{tip['odd']:g}"
    return None


def _registrar_combo(tipster, chave_msg, pernas, unidades, odd, texto, recebida):
    """Grava a múltipla de várias simples (de jogos diferentes) como uma tip combo."""
    if motivo := _linha_impossivel({"tipo": "combo", "pernas": pernas, "odd": odd,
                                    "esporte": (pernas or [{}])[0].get("esporte")}):
        log.info(f"Resultados: múltipla {tipster}:{chave_msg}: {motivo} — não registro (leitura errada?)")
        return
    with cupula._trava:
        d = _ler()
        chave = f"{tipster}:{chave_msg}"
        if chave in d["tips"]:
            return
        d["tips"][chave] = {"tipo": "combo", "pernas": pernas, "times": pernas[0].get("times"),
                            "esporte": pernas[0].get("esporte"), "unidades": unidades, "odd": odd, "periodo": "ft",
                            "casa": _casa_da_tip(texto or ""), "texto": " ".join((texto or "").split())[:600],
                            "alternativas": [], "tipster": tipster, "msg_id": chave_msg, "status": "aberta",
                            "recebida": recebida or datetime.now(timezone.utc).isoformat(timespec="seconds")}
        _gravar(d)
    log.info(f"Resultados: múltipla registrada {chave} -> {len(pernas)} seleções @{odd}")
    _marcar_registrada(tipster, chave_msg)
    if recebida is None and any(p.get("tipo") == "jogador" for p in pernas):
        import threading
        threading.Thread(target=avisar_lesao, args=(chave,), daemon=True).start()


def _multipla_1win(ocr):
    """Bilhete de múltipla da 1win (jogos diferentes no mesmo print):
    "Manchester City - Brighton e Hove Albion x | Cartões amarelos. Manchester City total, Acima De 1.5 | ODD_BOTAO 2.47 |
    AFC Bournemouth - Leeds United x | ... | ODD_BOTAO 6.93" (ou a aba Eventos: "Futebol • ... | Hull City | Cidade de
    Ipswich | 31 de outubro, 12:00 | ..."). -> (pernas, odd final, nº de jogos). Só vale se o produto das odds das seleções
    bater com a odd final; senão pernas = None (é múltipla, mas sem certeza)."""
    o = ocr or ""
    nome = r"([A-ZÀ-Ú][\wÀ-ú .'&-]{2,45}?)"
    cabecas = sorted([(m.start(), m.end(), m.group(1), m.group(2)) for m in re.finditer(
        r"(?:^|\|)\s*" + nome + r"\s+-\s+" + nome + r"\s*(?:\.{2,}|…)?\s*[xX]{1,2}\s*(?=\||$)", o)] +
        [(m.start(), m.end(), m.group(1), m.group(2)) for m in re.finditer(
            r"(?:futebol|basquete|t[eê]nis|h[oó]quei)[^|]{0,60}\|\s*" + nome + r"\s*\|\s*" + nome +
            r"\s*\|\s*\d{1,2} de \w+,\s*\d{1,2}:\d{2}", o, re.I)])
    # ("Cidade de Ipswich" = Ipswich Town traduzido pela 1win; "lpswich" = I lido como l)
    limpa = lambda x: re.sub(r"^Cidade de\s+", "", re.sub(r"\bl(?=[bcdfghjkmnpqrstvwxz])", "I",
                                                         _limpa_time(re.sub(r"\s+[xX]{1,2}$", "", x.strip()))))
    jogos = {}
    for i, (ini, fim, a, b) in enumerate(cabecas):
        a, b = limpa(a), limpa(b)
        if not (_parece_time(a) and _parece_time(b)):
            continue
        seg = o[fim:cabecas[i + 1][0] if i + 1 < len(cabecas) else len(o)]
        seg = re.split(r"cota[cç][oõ]es finais|adicione \d|poss[ií]vel vit|quantia|b[oô]nus|valor da aposta", seg, flags=re.I)[0]
        chave = tuple(sorted((_norm(a), _norm(b))))
        botao = re.search(r"ODD_BOTAO (\d+\.\d+)", seg)
        mercado = re.sub(r"ODD_BOTAO \d+\.\d+|\b(?:aberto|ganhou|perdeu|devolvid\w*|evento \d*)\b", " ", seg, flags=re.I)
        if botao:
            mercado = mercado.replace(botao.group(1), " ")
        mercado = " ".join(mercado.replace("|", " ").split())
        # o OCR repete o cartão e às vezes come uma letra ("AFC Ajax | X" lido "AFC Aja" + "x", 05/11 Oca 8234 = simples
        # que virou "múltipla de 2 jogos"): os dois nomes quase iguais a um jogo já visto E o mesmo mercado = MESMO jogo
        inicio_merc = lambda x: " ".join(re.findall(r"[a-z]{3,}", _norm(x)))[:28]
        chave = next((k for k in jogos if chave not in jogos and inicio_merc(jogos[k][1]) == inicio_merc(mercado)
                      and min(max(_parecido(x, y), _parecido(y, x)) for x, y in zip(k, chave)) >= 0.9), chave)
        if chave not in jogos or (not jogos[chave][3] and botao):
            jogos[chave] = ([a, b], mercado, ini, _num(botao.group(1)) if botao else None)
    if len(jogos) < 2:
        return None, None, len(jogos)
    botoes = [_num(x) for x in re.findall(r"ODD_BOTAO (\d+\.\d+)", o)]
    final = (_num(m.group(1)) if (m := re.search(r"(\d+[.,]\d{2})\s*\|?\s*cota[cç][oõ]es finais", o, re.I)) else
             max(botoes) if botoes else None)
    pernas, produto = [], 1.0
    for times, mercado, _, odd in sorted(jogos.values(), key=lambda j: j[2]):
        p = entender(f"{mercado} · {times[0]} x {times[1]}", "")
        if not p.get("tipo") or p["tipo"] in ("combo", "jogador") or not odd or \
                (p["tipo"] in ("total", "time_total", "escanteios", "cartoes", "estat_time")
                 and (p.get("lado") is None or p.get("linha") is None)):
            return None, final, len(jogos)
        produto *= odd
        pernas.append(dict({k: v for k, v in p.items() if k in (
            "tipo", "time", "lado", "linha", "handicap", "periodo", "sim", "amarelos", "estat", "empate",
            "com_empate", "europeu")}, times=times, esporte=p.get("esporte") or "soccer"))
    if not final or abs(produto - final) / final > 0.02:
        return None, final, len(jogos)
    return pernas, final, len(jogos)


_ESCADA_RE = re.compile(r"([A-ZÀ-Ú][\wÀ-ú.'-]+(?:\s+[A-ZÀ-Ú][\wÀ-ú.'-]+){0,3})\s+(\d+)\s*\+\s*([A-Za-zÀ-ú ]{3,30}?)\s+"
                        r"(\d+(?:[.,]\d+)?)\s*u\b")


def _escada(texto):
    """[(jogador, N, mercado, unidades)] quando o post traz 2+ linhas "Fulano N+ Mercado Xu" do MESMO jogador e nenhuma
    outra unidade solta (senão não é escada)."""
    sem_link = re.sub(r"https?://\S+", " ", texto or "")
    itens = _ESCADA_RE.findall(sem_link)
    unidades = re.findall(r"(?<![\d.,])\d+(?:[.,]\d+)?\s*u\b", sem_link, re.I)
    if len(itens) < 2 or len(unidades) != len(itens) or len({_norm(i[0]) for i in itens}) != 1 \
            or len({(i[1], _norm(i[2])) for i in itens}) != len(itens):
        return []
    return itens


def _linha_escada(item, link, ocr):
    """(texto, ocr) de UMA linha da escada: o pedaço do print com essa linha ("Erick Pulga 3+ | Jogo | Chutes | 3.6")."""
    nome, n, mercado, u = item
    m = re.search(re.escape(nome) + rf"\s*{n}\s*\+\s*\|[^&]*?\|\s*(\d+[.,]\d+)", ocr or "", re.I)
    odd = f" @{_num(m.group(1)):.2f}" if m and 1 < _num(m.group(1)) < 200 else ""  # "3.6" (1 casa) o leitor não pega
    return f"{nome} {n}+ {mercado} {u}u{odd}\n{link}".strip(), (m.group(0) if m else "")


def _dupla_lemos(texto, ocr, msg_id=None):
    """Dupla do Lemos (pedido do usuário, 16/11): "Donovan Mitchell +4.5 Rebotes e Jerami Grant +1.5 Cestas de 3 🏀 /
    2u na Dupla / link / Grant individual vale 2,5u ..." + print da Cloudbet "Parlay efetuado ... O 4.5 @ 2.20 |
    Mitchell, Donovan - Total De Rebotes | O 1.5 @ 1.92 | Grant, Jerami - Total De Arremessos De 3 Pontos Convertidos".
    Vale SÓ a dupla: as 2 seleções (nome e mercado do print, lado/linha conferidos com o texto), odd = produto das odds
    das seleções, unidade = a de "Xu na Dupla" (as "individual vale" não contam). -> (pernas, odd, unidades) ou None."""
    un = re.search(r"(\d+(?:[.,]\d+)?)\s*u\s+na\s+dupla", texto or "", re.I) or \
        (_texto_dupla(texto) and re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*u\b(?!\w)(?!.{0,12}\bind)",
                                           re.sub(r"https?://\S+", " ", texto or ""), re.I))
    if not un:
        return None
    # 18/11: 8 duplas de 16-17/11 ficaram de fora (OCR leu "3.9" no lugar de "3.5", a odd da dupla "3.00"/"S77", o formato
    # "U 12.5 @ 2.01 | Total De Assistências + Rebotes De Scottie Barnes"): tenta o 1º leitor, o 2º (RapidOCR) e os dois
    alt = _leitura_alt(msg_id) if msg_id is not None else ""
    for fonte in dict.fromkeys(f for f in (ocr, alt, f"{ocr or ''} | {alt}") if f and f.strip()):
        r = _dupla_lemos_de(texto, fonte, f"{ocr or ''} | {alt}", un)
        if r:
            return r
    log.info(f"Resultados: dupla {msg_id} sem as 2 seleções/odd confirmadas no print — fica para conferir")
    return None


def _texto_dupla(texto):
    """ "Tatum -7.5 Rebotes e Edey -7.5 Rebotes🏀 1,25u" (dupla do Lemos SEM o "na Dupla"; 16/11 virou simples do Tatum)."""
    return bool(re.search(r"[+-]\s*\d{1,3}(?:[.,]\d)?\s+[A-Za-zÀ-ú][^\n]{0,40}?\s+e\s+[A-ZÀ-Ú][\wÀ-ú.'-]*(?:\s+[A-ZÀ-Ú][\wÀ-ú.'-]*)?\s*[+-]\s*\d",
                          texto or ""))


def _bilhete_betazo(texto, ocr):
    """Bilhete da Betazo (22/11): "Arthur 1.5 2.63 | Player Fouls. Total | Werder Bremen - Hamburger SV" / "Johnson,
    Jalen7.5 2.00 | Assistência - Total | Atlanta Hawks - Charlotte Hornets". A Betazo não escreve o lado: é SEMPRE Over
    (usuário, 22/11). -> tip de jogador pronta ou None."""
    o = " ".join((ocr or "").split())
    m = re.search(r"([A-ZÀ-Ú][\wÀ-ú.'-]*(?:,?\s*[A-ZÀ-Ú][\wÀ-ú.'-]*){0,3}?)\s*(\d{1,2}[.,]5)\s+(\d{1,2}[.,]\d{2})\b"
                  r"(?:[^|]*\|)*?\s*([^|]*?\bTotal\b[^|]*?)\s*\|\s*([^|]+?)\s+[-–]\s+([^|]+?)\s*(?:\||$)", o)
    if not m:
        return None
    nome, linha, odd, mercado, a, b = (x.strip() for x in m.groups())
    if "," in nome:  # "Johnson, Jalen" -> "Jalen Johnson"
        sob, pre = [x.strip() for x in nome.split(",", 1)]
        nome = f"{pre} {sob}"
    # odd que mudou no bilhete ("Odds changed 2.58 → 2.63"): vale a nova, que é a do botão
    if ch := re.search(r"odds changed\s*(\d+[.,]\d+)\s*\W{1,3}\s*(\d+[.,]\d+)", o, re.I):
        odd = ch.group(2)
    times = [re.sub(r"\s+(?:BA|PR|SP|RJ|MG|RS|SC|GO|CE|PE)$", "", x).strip() for x in (a, b)]
    esporte = "basketball" if any(_parecido(x, t) >= 0.8 for x in times for t in NBA_TIMES) else \
        (_esporte(f"{texto} {mercado}") or "soccer")
    stat = _stat_de(mercado)
    if esporte == "soccer" and stat == "PF":
        stat = "FC"  # "Player Fouls" no futebol = faltas cometidas
    un = re.search(r"(?<![\d.,@])(\d+(?:[.,]\d+)?)\s*u\b", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not stat or not un:
        return None
    return {"tipo": "jogador", "esporte": esporte, "times": times, "jogador": nome, "candidatos": [nome], "stat": stat,
            "lado": "over", "linha": _num(linha), "periodo": "ft", "odd": _num(odd), "unidades": _num(un.group(1)),
            "casa": "Betazo", "alternativas": []}


def _oca_handicaps(texto, ocr):
    """Oca "🏐 2 INDIVIDUAIS + MÚLTIPLA · 2 jogos / 1️⃣ Perugia -8.5 · LPR Piacenza x Perugia 💰 1,5u @ 1,85 / 2️⃣ Olympiacos BC
    -3.5 · AS Karditsas x Olympiacos BC 💰 2u @ 2,01 / 🎯 Múltipla de 2 💰 0,5u @ 3,72" (22/11 18253 ficou nas não lidas: o
    leitor só conhecia props de jogador). Esporte e "1º quarto" vêm do print ("Basquete • Grécia ... Handicap. 1º quarto,
    Olympiacos BC"). -> ([tips], (unidades, odd) da múltipla ou None) ou None."""
    t = " ".join((texto or "").split())
    if not re.search(r"INDIVIDUAIS", t) or not ocr:
        return None
    pernas = re.findall(r"[1-9]\ufe0f?\u20e3\s*([A-ZÀ-Ú][^·💰]{1,40}?)\s+([+-]\d+(?:[.,]\d+)?)\s*·\s*([^·💰]+?)\s+(?:x|v|vs)\s+([^·💰]+?)\s*"
                        r"💰\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+[.,]\d+)", t)
    if len(pernas) < 2 and not re.search(r"\b1 INDIVIDUAL", t):
        return None
    o = " ".join(ocr.split())
    tips = []
    for time, hc, a, b, un, odd in pernas:
        time, a, b = time.strip(), a.strip(), b.strip()
        if _norm(time) not in (_norm(a), _norm(b)):
            return None
        # o bloco do print desse jogo: o esporte vem antes dos times; o "1º quarto" no mercado dele
        i = o.find(f"{a}")
        bloco = o[max(0, i - 80):i + 260] if i >= 0 else ""
        # (até o próximo jogo do print: "Basquete • Grécia" depois do vôlei não é desse bloco)
        if prox := re.search(r"(?:v[oô]lei|basquete|futebol|t[eê]nis|h[oó]quei)\s*\W{1,3}\s*[A-ZÀ-Ú]", bloco[90:], re.I):
            bloco = bloco[:90 + prox.start()]
        esporte = "volleyball" if re.search(r"v[oô]lei", bloco[:120], re.I) else \
            "basketball" if re.search(r"basquete", bloco[:120], re.I) else None
        if not esporte or not re.search(r"handicap", bloco, re.I):
            return None
        tip = {"tipo": "handicap", "esporte": esporte, "times": [a, b], "time": time, "handicap": _num(hc),
               "periodo": "ft", "odd": _num(odd), "unidades": _num(un), "casa": _casa_da_tip(texto or ""), "alternativas": []}
        if q := re.search(r"handicap[.,]?\s*(\d)\s*[º°o]\s*quarto", bloco, re.I):
            tip["quarto"] = int(q.group(1))
        elif re.search(r"quarto|tempo|set\b", bloco, re.I) and esporte == "basketball":
            return None  # parcial que não entendi
        tips.append(tip)
    mult = re.search(r"m[uú]ltipla de \d+\s*💰\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+[.,]\d+)", t, re.I)
    return tips, ((_num(mult.group(1)), _num(mult.group(2))) if mult else None)


def _multipla_lemos(texto, ocr, msg_id=None):
    """Múltipla do Lemos SÓ com o print (18/11: "Quádrupla @16.6🏀 0,25u link Individuais já postadas" + Parlay da Cloudbet
    "2 Seleções @ 3.81 | O 2.5 | Jordan Walsh - Total de rebotes | O 4.5 | Gordon, Aaron - ... | U 3.5 @ 2.05 | Pascal Siakam
    - ..."; virou simples do Walsh com a linha do Gordon). Vale só a múltipla (as individuais já foram postadas à parte):
    as N seleções do print, odd = a do texto (pedido do usuário), confirmada pelo Para ganhar / Aposta ($166.36 / $10.00)
    ou pelo produto das odds. -> (pernas, odd, unidades) ou None."""
    m = re.match(r"\W*(dupla|tripla|qu[aá]drupla|qu[ií]ntupla|m[uú]ltipla)\s*@\s*(\d+(?:[.,]\d+)?)", texto or "", re.I)
    un = re.search(r"(?<![\d.,@])(\d+(?:[.,]\d+)?)\s*u\b(?!\w)", re.sub(r"https?://\S+", " ", texto or ""), re.I)
    if not m or not un:
        return None
    tipo = _norm(m.group(1))
    n = {"dupla": 2, "tripla": 3, "quadrupla": 4, "quintupla": 5}.get(tipo)
    odd_txt = _num(m.group(2))
    alt = _leitura_alt(msg_id) if msg_id is not None else ""
    tudo = f"{ocr or ''} | {alt}"
    dinheiro = [_num(x) for x in re.findall(r"\$\s?(\d{1,6}(?:[.,]\d{2}))", tudo)]
    razoes = {g / a for a in dinheiro for g in dinheiro if a and g > a and 1.3 < g / a < 500}
    for fonte in dict.fromkeys(f for f in (ocr, alt, tudo) if f and f.strip()):
        sels = _sels_parlay(fonte)
        if (n and len(sels) != n) or len(sels) < 2:
            continue
        pernas = []
        for nome, mercado, lado, linha, odd in sels:
            stat = _stat_de(mercado)
            if not stat or len(nome.split()) < 2:
                break
            pernas.append({"tipo": "jogador", "esporte": _esporte(f"{texto} {mercado}") or "basketball", "times": None,
                           "jogador": nome, "candidatos": [nome], "stat": stat, "lado": lado, "linha": linha,
                           "periodo": "ft", "odd": odd})
        else:
            prod = 1
            for s_ in sels:
                prod *= s_[4] or 0
            if any(abs(r - odd_txt) / odd_txt < 0.005 for r in razoes) or (prod and abs(prod - odd_txt) / odd_txt < 0.005):
                return pernas, odd_txt, _num(un.group(1))
    log.info(f"Resultados: múltipla {msg_id} sem as seleções/odd confirmadas no print — fica para conferir")
    return None


def _sels_parlay(ocr):
    """As seleções do print do parlay da Cloudbet: [(nome, mercado, lado, linha, odd ou None)]."""
    sels = []
    # formato com o mercado antes: "U 12.5 @ 2.01 | Total De Assistências + Rebotes De Scottie Barnes" -> "Scottie Barnes -
    # Total De Assistências + Rebotes"
    ocr = re.sub(r"\|\s*(Total De [^|]+?)\s+De\s+([A-ZÀ-Ú][^|,]+?(?:,\s*[A-Za-zÀ-ú'.\- ]+?)?)\s*(?=\||$)",
                 lambda m: f"| {m.group(2).strip()} - {m.group(1).strip()} ", ocr or "")
    # "O 4.5 @ 2.20 | Mitchell, Donovan - Total De Rebotes" (o OCR às vezes troca o "@" por "O"/"(O" e lê "U3.5" grudado)
    # e "2 Seleções @ 5.04 | U1.5 | Toumani Camara - Total de assistências" (sem a odd de cada seleção: vale a do bilhete)
    for m in re.finditer(r"(?<![\w.])([OU0])\s?(\d{1,3}[.,]5)\s*(?:(?:@|\(?O|0)\s*(\d{1,2}[.,]\d{2})\s*)?\|"
                         r"(?:\s*[^|]{0,6}\|)*?\s*(?:[^|]{0,5}?[)»>]\s*)?[^|A-Za-zÀ-ú]{0,4}([A-Za-zÀ-ú'.\- ]+?(?:,\s*[A-Za-zÀ-ú'.\- ]+?)?)\s*-\s*(Total [^|]+)",
                         ocr or "", re.I):
        lado = "under" if m.group(1).upper() == "U" else "over"
        linha, odd = _num(m.group(2)), (_num(m.group(3)) if m.group(3) else None)
        # escudo do time lido como letras soltas antes do nome ("yp Ball, Lamelo", "à Tristan Da Silva"): fora
        # ("Y Henderson, Scoot" virou "Scoot Y Henderson": letra maiúscula sozinha também sai)
        nome = re.sub(r"^(?:[a-zà-ú]{1,2}\s+|[A-Z]\s+(?=[A-ZÀ-Ú]))+", "", m.group(4).strip())
        if "," in nome:  # Cloudbet: "Sobrenome, Nome"
            sob, pre = [x.strip() for x in nome.split(",", 1)]
            nome = f"{pre} {sob}"
        # o OCR lê o print 2x: a mesma seleção não conta de novo (mesmo lado/linha e mesma odd ou mesmo sobrenome;
        # Tatum U7.5 e Edey U7.5 são 2)
        sobre = _norm(nome).split()[-1:] if nome.strip() else []
        if any(s_[2] == lado and s_[3] == linha and ((odd and s_[4] == odd) or _norm(s_[0]).split()[-1:] == sobre)
               for s_ in sels):
            continue
        sels.append((nome, m.group(5).strip(), lado, linha, odd))
    return sels


def _dupla_lemos_de(texto, ocr, tudo, un):
    sels = _sels_parlay(ocr)
    if len(sels) != 2:
        return None
    # o texto do Lemos tem as mesmas 2 linhas com o lado ("+" = Over, "-" = Under)
    do_texto = [("over" if s_ == "+" else "under", _num(l)) for s_, l in re.findall(r"([+-])\s*(\d{1,3}(?:[.,]\d)?)\s+[A-Za-zÀ-ú]", texto or "")]
    pernas = []
    for nome, mercado, lado, linha, odd in sels:
        if (lado, linha) not in do_texto:
            return None
        # o nome e o mercado vêm prontos do print: o leitor geral confundia "Tristan Da Silva" com time
        stat = _stat_de(mercado)
        if not stat or len(nome.split()) < 2:
            return None
        esporte = _esporte(f"{texto} {mercado}") or "basketball"
        pernas.append({"tipo": "jogador", "esporte": esporte, "times": None, "jogador": nome, "candidatos": [nome],
                       "stat": stat, "lado": lado, "linha": linha, "periodo": "ft", "odd": odd})
    # conferência da odd: o "Para ganhar / Aposta" do bilhete ($179.40 / $50.00 = 3.588) é a prova mais firme
    dinheiro = [_num(x) for x in re.findall(r"\$\s?(\d{1,6}(?:[.,]\d{2}))", tudo or "")]
    razoes = {round(g / a, 4) for a in dinheiro for g in dinheiro if a and g > a and 1.3 < g / a < 60}
    if sels[0][4] and sels[1][4]:
        produto = sels[0][4] * sels[1][4]
        odd = round(produto, 2)
        # o print traz a odd da dupla ("4.22"; a Cloudbet CORTA a 3ª casa: 1.88 x 1.84 = 3.4592 aparece "3.45", e o OCR às
        # vezes lê "3:45"): tem que bater com o produto (senão alguma odd foi mal lida)
        opcoes = {f"{odd:.2f}", f"{int(produto * 100 + 1e-9) / 100:.2f}"}
        if not any(re.search(r"(?<![\d.,:])" + o.replace(".", "[.,:]") + r"(?![\d])", tudo or "") for o in opcoes) and \
                not any(abs(r - produto) / produto < 0.004 for r in razoes):
            return None
    else:
        # sem as odds de cada seleção: a do bilhete ("2 Seleções @ 5.04"), confirmada pelo Para ganhar / Aposta
        tot = [_num(x) for x in re.findall(r"\d\s*Sele[cç][oõ]es\s*@\s*\|?\s*(\d{1,3}[.,]\d{2})", tudo or "", re.I)]
        # (bilhete ainda não feito, "Para retornar: $0.00": vale se "2 Confrontos @ X" diz a mesma odd)
        conf = [_num(x) for x in re.findall(r"\d\s*Confrontos\s*@\s*(\d{1,3}[.,]\d{2})", tudo or "", re.I)]
        if not tot or not (any(abs(r - tot[0]) / tot[0] < 0.004 for r in razoes) or tot[0] in conf):
            return None
        odd = tot[0]
    return pernas, odd, _num(un.group(1))


_ESPORTE_EMOJI = {"🏀": "basketball", "🏈": "football", "⚽": "soccer", "🏒": "hockey"}
_PALAVRA_ESPORTE = r"\s*(?:Basquete|Futebol americano|Futebol|H[oó]quei(?: no gelo)?|E-sports|MMA|T[eê]nis|V[oô]lei)\s*$"


def _oca_call(texto, ocr, alt=""):
    """Tip do Oca no formato novo (18/11): "🏀 Matisse Thybulle - Total de roubadas de bola Basquete · LA Lakers x CHA Hornets
    💰 1u @ 1,78 🔗 Cldbt 🔒 Fecha ... CALL #890", "🏀 2 INDIVIDUAIS · 2 jogos 1️⃣ Podziemski, Brandin - Total de ... · DAL
    Mavericks x GS Warriors 💰 1,5u @ 1,94 2️⃣ ..." e "🏈 ESCADA · HOU Texans v IND Colts Futebol americano 1️⃣ Laquon
    Treadwell - Total de recepções 💰 2u @ 2,10 2️⃣ ...". Jogador, mercado, jogo, unidade e odd vêm da legenda; o lado e a
    linha (que a legenda às vezes não traz) vêm do print, na seleção com AQUELA odd e o sobrenome do jogador logo depois
    ("015 O 178 | Matisse Thybulle - ..." / "Acimade2.5@1.94 | Podziemski,Brandin - ..."), conferidos nos 2 leitores.
    -> [tips de jogador] (uma por aposta) ou None (falta alguma coisa: não registra nada)."""
    t = texto or ""
    if not re.search(r"\b(?:CALL|INDIVIDUAIS|ESCADA)\s*#\d", t) or re.search(r"M[UÚ]LTIPLA|\bDUPLA\b|COMBO", t, re.I):
        return None
    t = re.sub(r"🔗.*", "", t, flags=re.S)  # link/fechamento/número da call
    esporte = next((e for k, e in _ESPORTE_EMOJI.items() if k in t[:6]), None) or _esporte(t)
    partes = re.split(r"[1-9]\ufe0f?\u20e3", t)
    cabeca, pernas_txt = (partes[0], partes[1:]) if len(partes) > 1 else ("", [t])
    # (a legenda vem em várias linhas: "ESCADA · HOU Texans v IND Colts\nFutebol americano")
    cabeca, pernas_txt = " ".join(cabeca.split()), [" ".join(x.split()) for x in pernas_txt]
    jogo_cab = re.search(r"·\s*(.+?\s+(?:x|v|vs)\s+.+?)\s*$", cabeca.strip())
    fontes = [f for f in (alt, ocr) if f and f.strip()]
    tips = []
    for perna in pernas_txt:
        perna = re.sub(r"^\s*[^\w(]+", "", perna).strip()
        mu = re.search(r"💰\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+[.,]\d+)", perna, re.I)
        if not mu:
            return None
        un, odd = _num(mu.group(1)), _num(mu.group(2))
        corpo = perna[:mu.start()].strip()
        jg = re.search(r"·\s*(.+?\s+(?:x|v|vs)\s+.+?)\s*$", corpo)
        jogo = jg.group(1) if jg else (jogo_cab.group(1) if jogo_cab else None)
        if jg:
            corpo = corpo[:jg.start()]
        jogo = re.sub(_PALAVRA_ESPORTE, "", jogo or "", flags=re.I).strip()
        times = [x.strip() for x in re.split(r"\s+(?:x|v|vs)\s+", jogo, maxsplit=1)] if jogo else []
        corpo = re.sub(_PALAVRA_ESPORTE, "", corpo.strip(" ·"), flags=re.I).strip()
        lado = linha = None
        # o lado/linha escrito na legenda ("Over 8.5", "U 2.5", "acima de 10.5", "Mais de 2.5", "0 7.5") sai do texto
        lin = list(re.finditer(r"(?<![\w.])(Over|Under|Acima de|Abaixo de|Mais de|Menos de|[OU0])\s*(\d{1,3}[.,]5)(?![\d])", corpo, re.I))
        if len(lin) > 1:
            return None
        if lin:
            w = lin[0].group(1).lower()
            lado, linha = ("under" if w[0] == "u" or w.startswith(("abaixo", "menos")) else "over"), _num(lin[0].group(2))
            corpo = (corpo[:lin[0].start()] + " " + corpo[lin[0].end():]).strip()
            corpo = re.sub(r"\s+", " ", corpo)
        if m := re.match(r"(.+?)\s+-\s+(Total .+)$", corpo, re.I):
            nome, mercado = m.group(1), m.group(2)
        elif m := re.match(r"(Total de .+?)\s+de\s+([A-ZÀ-Ú][^,]+,\s*.+)$", corpo):
            mercado, nome = m.group(1), m.group(2)
        elif m := re.match(r"(.+?)\s+(Total .+)$", corpo):
            nome, mercado = m.group(1), m.group(2)
        elif m := re.match(r"([A-ZÀ-Ú][\w.'-]*,?(?:\s+[A-ZÀ-Ú][\w.'-]*,?){1,3})\s+([a-zà-ú].*)$", corpo):
            nome, mercado = m.group(1), m.group(2)
        else:
            return None
        if "," in nome:  # Cloudbet: "Sobrenome, Nome"
            sob, pre = [x.strip() for x in nome.split(",", 1)]
            nome = f"{pre} {sob}"
        nome = re.sub(r"\s+[A-Z]{2,3}$", "", nome.strip())  # sigla do time grudada: "Ausar Thompson DET"
        stat = _stat_de(mercado)
        # mercado do TIME ("CIN Bengals - Total de pontos", "Atlético Mineiro - Total de chutes"): não é jogador
        if any(_parecido(nome, x) >= 0.7 or _norm(x) in _norm(nome) or _norm(nome) in _norm(x) for x in times) or \
                re.match(r"[A-Z]{2,3}\s", nome):
            return None
        # nome de jogador: só palavras com maiúscula (e "da/de/Jr."): "Jamal acima de 10.5 Shead" não
        if not stat or len(times) != 2 or not 2 <= len(nome.split()) <= 4 or re.search(r"\d", nome) or \
                any(not (w[0].isupper() or w.lower() in ("da", "de", "do", "dos", "van", "von", "le", "la", "di", "del")) for w in nome.split()):
            return None
        # lado/linha no print: "(O|U|Acima de|Abaixo de) linha" + a odd desta aposta, com o sobrenome logo depois
        o = f"{odd:.2f}"
        odd_re = o[0] + r"[.,]?" + o[2:] if odd < 10 else o.replace(".", r"[.,]?")
        sobre = re.sub(r"\W", "", _norm(nome.split()[-1]))
        achados = set()
        for f in fontes:
            for m in re.finditer(r"(?<![\w.])(Acima\s*de|Abaixo\s*de|Aba[il1]xo\s*de|[OU0])\s?(\d{1,3}[.,]?5)\s*\|?\s*(?:[@O5E©0]\s*)?\|?\s*@?\s*"
                                 + odd_re + r"(?!\d)", f, re.I):
                depois = re.sub(r"\W", "", _norm(f[m.end():m.end() + 140]))
                if sobre not in depois:
                    continue
                l_ = m.group(2) if re.search(r"[.,]", m.group(2)) else f"{m.group(2)[:-1]}.5"
                achados.add(("under" if m.group(1)[0].upper() in "UA" and m.group(1)[:2].lower() != "ac" else "over", _num(l_)))
        if lado is None:
            if len(achados) != 1:
                return None
            lado, linha = achados.pop()
        elif achados and achados != {(lado, linha)}:
            return None  # a legenda e o print discordam
        tips.append({"tipo": "jogador", "esporte": esporte or "basketball", "times": times, "jogador": nome,
                     "candidatos": [nome], "stat": stat, "lado": lado, "linha": linha, "periodo": "ft", "odd": odd,
                     "unidades": un, "casa": _casa_da_tip(texto or ""), "alternativas": []})
    return tips or None


def _multipla_craques_lucxs(texto):
    """Formato recorrente do Lucxs PROPS: cada jogador da lista marca um gol."""
    if "macacada com os craques do dia" not in texto.lower():
        return None
    precos = re.findall(r"(?im)^📌\s*Múltipla:\s*@(\d+(?:[.,]\d+)?)\s+na\s+([^(\n|·]+)", texto)
    stakes = re.findall(r"(?im)^[ \t]*(\d+(?:[.,]\d+)?)u\s+(tripla|quadra|quádrupla|quíntupla|sêxtupla)\b", texto)
    # 25/12 (dono: "vai ler nao?" — macacada de 4 sem a linha "1u quadra"): sem a stake escrita vale 1u (as anteriores
    # assim, 42774/42811, entraram com 1u) e o tamanho da múltipla é o número de jogadores 👌
    linhas = [l.strip() for l in texto.splitlines() if l.strip().startswith("👌")]
    if len(precos) != 1 or len(stakes) > 1 or (not stakes and not 2 <= len(linhas) <= 8):
        return None
    odd, casa = precos[0]
    if stakes:
        un, formato = stakes[0]
        n = {"tripla": 3, "quadra": 4, "quádrupla": 4, "quíntupla": 5, "sêxtupla": 6}[formato.lower()]
    else:
        un, n = "1", len(linhas)
    if len(linhas) != n or _num(odd) <= 1 or _num(un) <= 0 or not casa.strip():
        return None
    pernas = []
    for l in linhas:
        m = re.fullmatch(r"👌\s*([^()]+?)\s*\((.+?) x (.+?) · \d\d/\d\d \d\d:\d\d\)(?: · ⚑ bate pênalti)? · nota \d+", l)
        if not m:
            return None
        nome, mandante, visitante = m.groups()
        if any(p["jogador"] == nome for p in pernas):
            return None
        pernas.append(dict(tipo="jogador", esporte="soccer", periodo="ft", jogador=nome, candidatos=[nome],
                           times=[mandante, visitante], stat="G", linha=0.5, lado="over"))
    return dict(tipo="combo", esporte="soccer", periodo="ft", pernas=pernas, times=pernas[0]["times"],
                casa=casa.strip(), odd=_num(odd), unidades=_num(un), alternativas=[])


def _legenda_props(tipster, texto, ocr=""):
    """A linha principal define a odd e a unidade. Não usar saldos do print ou alternativas."""
    if tipster not in ("Lemos", "Lucxs PROPS") or not texto:
        return None
    base = dict(tipo="jogador", periodo="ft", lado="over", alternativas=[])
    if tipster == "Lucxs PROPS":
        if "macacada com os craques do dia" in texto.lower():
            return _multipla_craques_lucxs(texto)
        jogos = re.findall(r"(?im)^[ \t]*⚽️?[^\n]*?[—–][ \t]*([^\n]+?) +x +([^\n]+)$", texto)
        nomes = re.findall(r"(?im)^[ \t]*👌[ \t]*([^\n]+?)\s*[—–-]\s*marca a qualquer momento[ \t]*$", texto)
        entradas = re.findall(r"(?im)^[ \t]*📌[ \t]*Entrada:\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+(?:[.,]\d+)?)\s+na\s+([^|\n(]+)", texto)
        if not (len(jogos) == len(nomes) == len(entradas) == 1):
            return None
        nome = nomes[0].strip()
        un, odd, casa = entradas[0]
        base.update(esporte="soccer", stat="G", linha=0.5, times=[x.strip() for x in jogos[0]])
        if m := re.search(r"Jogo:\s*(\d\d/\d\d/\d{4}) às (\d\d:\d\d) BRT", texto, re.I):
            try:
                base["inicio"] = datetime.strptime(" ".join(m.groups()), "%d/%m/%Y %H:%M").isoformat()
            except ValueError:
                return None
    else:
        if not re.search(r"(?im)^🏠\s*Kalshi[ \t]*$", texto) or not re.search(r"(?im)^👤\s*INDIVIDUAL[ \t]*$", texto):
            return None
        jogos = re.findall(r"(?im)^🏀[ \t]*([^\n]+?) +x +([^\n]+)$", texto)
        nomes = re.findall(r"(?im)^([\w.'’ -]+?)\s+TD[ \t]*$", texto)
        entradas = re.findall(r"(?im)^🎯\s*@\s*(\d+(?:[.,]\d+)?)\s*\|\s*💰\s*(\d+(?:[.,]\d+)?)u\b", texto)
        if not (len(jogos) == len(nomes) == len(entradas) == 1):
            return None
        curto = nomes[0].strip()
        candidatos = {m.strip() for m in re.findall(r"(?i)\b(" + re.escape(curto) + r"(?: +[\w.'’-]+){0,3})[ :]+triple[ -]+dou\w*", ocr or "")}
        if len(candidatos) != 1:
            return None
        nome = candidatos.pop()
        if len(nome.split()) < 2:
            return None
        odd, un = entradas[0]
        casa = "Kalshi"
        base.update(esporte="basketball", stat="TD", linha=2.5, times=[x.strip() for x in jogos[0]])
    if not nome or not casa.strip() or _num(un) <= 0 or _num(odd) <= 1:
        return None
    return dict(base, jogador=nome, candidatos=[nome], casa="Kalshi" if casa.strip().lower() == "kalshi" else casa.strip(),
                odd=_num(odd), unidades=_num(un))


def registrar(tipster, msg_id, texto, ocr="", recebida=None, tip_pronta=None):
    """Guarda a tip (só mensagens que parecem tip: têm unidades/% ou odd + mercado).
    tip_pronta: a tip já montada (leitura do print com visão, leitor_visao.py) — pula a leitura do texto/OCR."""
    if not texto and not ocr:
        return
    # "🔁 Alternativa adicionada à entrada acima: Stake @2,17" (Lucxs) começa com 🔁 como o aviso do bot: vem ANTES do filtro
    # (02/11: a alternativa do Kuminga foi descartada e não apareceu como a mesma aposta)
    if re.search(r"alternativa adicionada", texto or "", re.I):
        return _registrar_alternativa(tipster, msg_id, texto, recebida)
    # dupla do Lemos ("2u na Dupla" + print do parlay da Cloudbet): só a dupla vale (16/11). Sem o print ainda (1ª passada,
    # só o texto) não registra nada: antes virava simples do 1º jogador
    # 18/11: "Tatum -7.5 Rebotes e Edey -7.5 Rebotes🏀 1,25u" (sem o "na Dupla") + print do parlay também é dupla
    # 18/11: "Quádrupla @16.6🏀 0,25u ... Individuais já postadas" + print do parlay: só a múltipla, pernas do print
    if tipster == "Lemos" and re.match(r"\W*(?:dupla|tripla|qu[aá]drupla|qu[ií]ntupla|m[uú]ltipla)\s*@\s*\d", texto or "", re.I) \
            and (not ocr or re.search(r"parlay|combinada|\d\s*sele[cç][oõ]es\s*@", ocr, re.I)):
        if not ocr or tip_pronta is not None:
            return
        mult = _multipla_lemos(texto, ocr, msg_id)
        if mult:
            pernas, odd, unidades = mult
            _registrar_combo(tipster, str(msg_id), pernas, unidades, odd, texto, recebida)
            import threading
            threading.Thread(target=vincular, args=(f"{tipster}:{msg_id}",), daemon=True).start()
        return
    if re.search(r"\d\s*u\s+na\s+dupla\b", texto or "", re.I) or (
            tipster == "Lemos" and _texto_dupla(texto) and
            (not ocr or re.search(r"parlay|combinada|\d\s*sele[cç][oõ]es\s*@", ocr, re.I))):
        if not ocr or tip_pronta is not None:
            return
        dupla = _dupla_lemos(texto, ocr, msg_id)
        if dupla:
            pernas, odd, unidades = dupla
            _registrar_combo(tipster, str(msg_id), pernas, unidades, odd, texto, recebida)
            import threading
            threading.Thread(target=vincular, args=(f"{tipster}:{msg_id}",), daemon=True).start()
        return
    # Chimpa Sniper: só "🎯 PASSOU O FILTRO" é tip (pedido do usuário, 06/11). O bot dele EDITA a mensagem para
    # "✅ GREEN +2.66u — ..." depois do jogo: isso (e qualquer outra coisa) não entra
    if tipster == "Chimpa Sniper" and not re.match(r"\W*passou o filtro", texto or "", re.I):
        return
    # mensagens do PRÓPRIO bot/da conta no tópico (📈 odd maior, 🔁 aposta repetida) não são tip
    if re.search(r"essa bet voltou|aposta repetida", texto or "", re.I) or (texto or "").lstrip().startswith(("📈", "🔁")) \
            or re.match(r"\s*(✅|❌|↩️)\s*(MEIO )?(GREEN|RED|DEVOLVIDA)\b", texto or ""):  # o resultado postado pelo bot/conta
        return
    # print da confirmação do bot de apostas ("✅ PEGOU: Fulano — Rebotes Over 6.5 | Casa: Fairpari | ... | Bilhete: 9000...")
    # com comentário em cima é aviso, não tip (02/11: Lucxs "a bet ta on po..." virou tip do jogador "V PEGOU")
    if re.search(r"\bPEGOU:.{0,300}?\bBilhete:", f"{texto or ''} {ocr or ''}", re.S):
        return
    # resumo do dia ("Lista de entradas — ... Total de entradas 65.15u / 36 entradas no total"): aviso, não tip
    # (02/11: Lemos 5913 virou tip do "Davis O2.5")
    # SolciaNBA "Daily Recap - Nov. 9th | Analysis: 12 | P/L: +4.21u" também (11585 em 09/11 e 12209 em 10/11 viraram tip)
    if re.search(r"lista de entradas|total de entradas|entradas no total|daily recap|\bP/L:\s*[+-]", texto or "", re.I):
        return
    # anúncio de grupo/planilha (18/11: Lucxs "lancei na hubla, um grupo... planilha com todas as entradas" + print do
    # painel do modelo dele virou tip do jogador "Entradas Lucro"): convite de grupo/planilha sem unidade não é tip
    if re.search(r"t\.me/\+|docs\.google\.com/spreadsheets|planilha com todas", texto or "", re.I) and \
            not re.search(r"(?<![\d.,])\d+(?:[.,]\d+)?\s*(?:u\b|%)", re.sub(r"https?://\S+", " ", texto or ""), re.I):
        return
    # print do rastreador de odds ("Best preferred 2.50 at Bet365 - (+12.4% vs fair)", "PRICES BY BOOK", "MOVEMENTS | TIME
    # FAIR PRICE MAX BET") que o Envios manda junto da tip: é a análise, não a aposta (12/11: 13330 virou 59u, 13481/13487/
    # 13489 viraram tips com time "tennis itf men..." e jogador "Pinnacle"; a tip de verdade é a mensagem seguinte)
    # (legenda com unidade "2u" continua sendo lida: aí pode ser a tip com o print da análise)
    if re.search(r"best preferred .{0,40}\bvs fair|prices by book|book\W+price\W+vs fair|fair\W+price\W+max\W*bet",
                 f"{texto or ''} {ocr or ''}", re.I | re.S) and \
            not re.search(r"\d\s*u\b", re.sub(r"https?://\S+", " ", texto or ""), re.I):
        return
    # SÓ o link, sem unidade nem texto: é o link da tip que o tipster manda junto (Oca 08/11 10588/10780, 09/11 11798
    # viraram tips duplicadas com o mercado errado), não aposta nova
    if not (ocr or "").strip() and re.fullmatch(r"\s*(?:https?://\S+\s*)+", texto or ""):
        return
    if tip_pronta is None and "#" not in str(msg_id):
        tip_pronta = _legenda_props(tipster, texto, ocr)
    # bilhete pelo LINK (CopaWin / Cloudbet compartilhado): jogo, mercado, linha e odd exatos, sem OCR (04/11). Só com UM
    # link de bilhete e UMA unidade na mensagem (várias = várias apostas no mesmo post: segue a leitura normal)
    if tip_pronta is None and "#" not in str(msg_id) and ocr is not None and \
            len(re.findall(r"(?:copawnbr|wncopa)\.com/b/|/shared/sports/bets/", texto or "", re.I)) == 1 and \
            max(len(re.findall(r"(?<![\d.,])\d+(?:[.,]\d+)?\s*" + un, re.sub(r"https?://\S+", " ", texto or ""), re.I))
                for un in (r"u\b", "%")) <= 1:  # "3u <link> 2.06 - 3,61%" = uma aposta só (23/11 Envios 18995)
        import bilhete
        pelo_link = bilhete.tip_do_link(texto)
        # link de OUTRO bilhete: o print mostra outro jogo (24/11 Envios 19415: link do Johor DT, print do Shanghai Port x
        # Buriram -> virava cópia da tripla do Johor e a tip do print sumia nas não lidas): vale o print
        jogos_print = re.findall(r"([A-ZÀ-Ú][^|·]{1,40}?)\s+vs\.?\s+([A-ZÀ-Ú][^|·]{1,40}?)\s*(?:[-·|]|$)", ocr or "")
        # (só print da própria CopaWin: 25/11 Envios 20251 era print da Gamdom com o link da CopaWin de outra aposta)
        if pelo_link and pelo_link.get("times") and jogos_print and \
                re.search(r"sele[cç][oõ]es combinadas|odd combinada|copawin|wncopa|pega esse bilhete", ocr or "", re.I) and not any(
                max(_parecido(a, b), _parecido(b, a)) >= 0.75 for j in jogos_print for a in j for b in pelo_link["times"]):
            log.info(f"Bilhete {tipster}:{msg_id}: link de outro jogo ({pelo_link['times']}) x print {jogos_print[0]}: vale o print")
            pelo_link = None
        if pelo_link:
            lido = entender(texto, ocr)
            pelo_link["unidades"] = lido.get("unidades")
            pelo_link["texto"] = " ".join(f"{texto or ''} {ocr or ''}".split())[:600]
            # múltipla da CopaWin com "Odd combinada: 80.00 · Odd ajustada" no print: a casa reduziu a odd e o link só tem
            # as odds de cada seleção (05/11 Envios 8475: 10 x 10 = 100, apostado a 80) -> vale a do print
            # (23/11 Envios 19002/18921: "3 SELEÇÕES COMBINADAS 4.62" / "ODD TOTAL | 3.86" — mesmo jogo, a casa reduz)
            if pelo_link.get("tipo") == "combo" and (oc := re.search(
                    r"(?:odd combinada:?|odd total(?:\s*\|[^|\d]{0,14}){0,3}\|?|ajustada\)|\d+\s*sele[çc][õo]es combinadas\s*\|?)\s*(\d+[.,]\d{2})(?!\d)",
                    ocr or "", re.I)) and pelo_link["odd"] * 0.65 < _num(oc.group(1)) < pelo_link["odd"]:
                pelo_link["odd"] = _num(oc.group(1))
            # só "Odd ajustada" (sem o número): retorno / aposta do print (24/11 Envios 19400: 321,19 / 123 = 2,61)
            elif pelo_link.get("tipo") == "combo" and re.search(r"odd ajustada", ocr or "", re.I) and (ra := re.search(
                    r"Aposta\s*R\$\s*([\d.]+,\d{2})\s*\|\s*Retorno Potencial\s*R\$\s*([\d.]+,\d{2})", ocr or "", re.I)):
                ap, rt = (float(x.replace(".", "").replace(",", ".")) for x in ra.groups())
                if ap and pelo_link["odd"] * 0.65 < rt / ap < pelo_link["odd"]:
                    pelo_link["odd"] = round(rt / ap, 2)
            elif pelo_link.get("tipo") == "combo":
                # não deu para ler a odd ajustada (24/11 Envios 18920/19563/19653/19658/19866): na tripla do mesmo jogo
                # (1º tempo + ambas não + 1º gol) a CopaWin paga 1 + 68% do lucro do produto (39 bilhetes conferidos)
                ps = pelo_link.get("pernas") or []
                if sorted((x.get("tipo") or "", x.get("periodo") or "") for x in ps) ==                         [("ambas", "1t"), ("primeiro_gol", "ft"), ("vencedor", "1t")] and                         len({tuple(x.get("times") or ()) for x in ps}) == 1:
                    pelo_link["odd"] = round(1 + 0.68 * (pelo_link["odd"] - 1), 2)
            if lido.get("tipo") and lido.get("odd") and abs(lido["odd"] - pelo_link["odd"]) > 0.02:
                log.info(f"Bilhete {tipster}:{msg_id}: odd do link {pelo_link['odd']} x print {lido['odd']} (vale o link)")
            log.info(f"Bilhete {tipster}:{msg_id}: lido pelo link -> {descricao(pelo_link)} @{pelo_link['odd']}")
            tip_pronta = pelo_link
    # Oca "🥊 MÚLTIPLA (mesmo jogo)\n\nRaposo, Mitch - Marcos Degli\n • Marcos Degli Por KO\n • Menos de 2.5\n\n💰 0,25u @ 4,30"
    # (05/11 8245 virou só "Degli por KO"): UMA tip combo com as seleções do mesmo jogo; odd = a do bilhete (criar
    # aposta não é produto). Alguma seleção não entendida -> não registra
    if tip_pronta is None and "#" not in str(msg_id) and \
            (mj := re.search(r"m[uú]ltipla\s*\(\s*mesmo jogo\s*\)\s*\n+\s*([^\n•]+?)\s*\n((?:\s*•[^\n]+(?:\n|$))+)", texto or "", re.I)):
        # (Kalshi em português: "GS Warriors contra HOU Rockets", 11/11 Oca 12626/12630 ficaram nas não lidas)
        lados = re.split(r"\s+(?:-|x|vs\.?|contra)\s+", mj.group(1).strip(), maxsplit=1)
        inv = lambda x: " ".join(reversed([y.strip() for y in x.split(",", 1)])) if "," in x else x.strip()
        mu = re.search(r"💰\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+(?:[.,]\d+)?)", texto or "")
        mma = "🥊" in (texto or "") or re.search(r"\b(mma|ufc)\b", texto or "", re.I)
        pernas = []
        if len(lados) == 2 and mu:
            times = [inv(lados[0]), inv(lados[1])]
            for sel in re.findall(r"•\s*([^\n]+)", mj.group(2)):
                s = sel.strip()
                if mma and re.search(r"\b(?:por|by)\s+(?:ko|tko|ko/tko|nocaute|finaliza\w*|submiss\w*|decis\w*)\b", s, re.I):
                    s += " | Método vencedor"
                if mma and re.fullmatch(r"(?:menos|mais) de \d+(?:[.,]\d+)?|(?:under|over) \d+(?:[.,]\d+)?", s, re.I):
                    s += " Total"
                # "Marcos Degli e 2" = vence no round 2 ("Damian Pinas E 1": 08/12 Padovan All Sports 27962 não registrava)
                vr = re.fullmatch(r"(.+?)\s+e\s+([1-5])", s, re.I) if mma else None
                if vr and (quem := _time_citado(vr.group(1), times)):
                    pernas.append({"tipo": "vence_round", "time": quem, "round": int(vr.group(2)), "periodo": "ft",
                                   "times": times, "esporte": "mma"})
                    continue
                p = entender(("🥊 " if mma else "") + f"{s} · {times[0]} x {times[1]}", "")
                if not p.get("tipo") or p["tipo"] == "combo" or \
                        (p["tipo"] in ("total", "rounds", "time_total", "escanteios", "cartoes", "jogador")
                         and (p.get("lado") is None or p.get("linha") is None)):
                    pernas = []
                    break
                pernas.append(dict({k: v for k, v in p.items() if k in CAMPOS_PERNA_COMBO}, times=times,
                                   esporte=p.get("esporte") or ("mma" if mma else None)))
        if pernas and len(pernas) >= 2:
            _registrar_combo(tipster, msg_id, pernas, _num(mu.group(1)), _num(mu.group(2)), texto, recebida)
            log.info(f"Resultados: {tipster}:{msg_id} múltipla do mesmo jogo -> {len(pernas)} seleções")
        else:
            log.info(f"Resultados: {tipster}:{msg_id} múltipla do mesmo jogo sem entender todas as seleções: não registro")
        return
    # betfury/Betby "MÚLTIPLAS ... COMBO BOOST": prebuilt de 2+ jogos "<A> vs <B> | 1x2 <seleção>" (02/12 Envios 23469
    # virou a simples errada "Real Sociedad" @1.08 — o 1.08 é só o "Prebuilt X1.08" da promo; a odd real é a "Cotação À N").
    # Com 2+ pernas: ou lê a múltipla certa ou deixa nas não lidas; nunca registra como simples (regra: não registrar incerto).
    if tip_pronta is None and "#" not in str(msg_id) and re.search(r"combo boost|m[uú]ltiplas", f"{texto or ''} {ocr or ''}", re.I):
        bruto = " ".join(f"{texto or ''} {ocr or ''}".split())
        legs = re.findall(r"([A-ZÀ-Ú][\wÀ-ú.'& -]{1,40}?)\s+vs\.?\s+([A-ZÀ-Ú][\wÀ-ú.'& -]{1,40}?)\s*\|\s*1x2\s+"
                          r"([A-ZÀ-Ú0-9][\wÀ-ú.'& -]{1,40}?)\s*(?=[àÀ]\s*\||\|)", bruto)
        if len(legs) >= 2:
            od = re.search(r"cota[çc][aã]o\s*\+?\d*\s*[àÀa]\s*(\d+[.,]\d{2,3})(?!\d)", bruto, re.I)
            un = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*u\b", re.sub(r"https?://\S+", " ", texto or ""), re.I)
            pernas, vistos, ok = [], set(), bool(od)
            for a, b, sel in legs:
                a, b, sel = a.strip(), b.strip(), sel.strip()
                if (a, b) in vistos:
                    continue
                vistos.add((a, b))
                time = _time_citado(sel, [a, b])  # a seleção tem que bater com um dos dois times; empate -> None -> não registra
                if not time:
                    ok = False
                    break
                pernas.append({"tipo": "vencedor", "time": time, "times": [a, b], "periodo": "ft", "esporte": "soccer"})
            if ok and len(pernas) >= 2:
                _registrar_combo(tipster, msg_id, pernas, _num(un.group(1)) if un else None, _num(od.group(1)), texto, recebida)
                log.info(f"Resultados: {tipster}:{msg_id} combo boost betfury -> {len(pernas)} jogos @{_num(od.group(1))}")
            else:
                log.info(f"Resultados: {tipster}:{msg_id} combo boost sem entender todas as seleções/odd: não registro")
            return
    # 22/11: bilhete da Betazo (sem o lado: sempre Over)
    if tip_pronta is None and "#" not in str(msg_id) and ocr and re.search(r"betazo", f"{texto or ''}", re.I) and \
            (bz := _bilhete_betazo(texto, ocr)):
        tip_pronta = bz
    # 22/11: handicaps de TIME no formato "INDIVIDUAIS" (vôlei por pontos, basquete do 1º quarto) + a múltipla deles
    if tip_pronta is None and tipster == "Oca do indio" and "#" not in str(msg_id) and ocr and \
            (hs := _oca_handicaps(texto, ocr)) and hs[0]:
        simples, mult = hs
        for i, c in enumerate(simples, 1):
            registrar(tipster, f"{msg_id}#{i}", texto, "", recebida, tip_pronta=c)
        if mult and len(simples) >= 2:
            pernas = [{k: v for k, v in c.items() if k not in ("odd", "unidades", "casa", "alternativas")} for c in simples]
            _registrar_combo(tipster, f"{msg_id}#M", pernas, mult[0], mult[1], texto, recebida)
            with cupula._trava:
                d = _ler()
                if f"{tipster}:{msg_id}#M" in d["tips"]:
                    d["tips"][f"{tipster}:{msg_id}#M"]["casa"] = simples[0].get("casa")
                    _gravar(d)
        return
    partes = re.split(r"\s*([1-9])️?⃣\s*", texto or "")
    if len(partes) >= 5 and "#" not in str(msg_id) and tip_pronta is None:
        # "3 INDIVIDUAIS + MÚLTIPLA": 1️⃣ ... 2️⃣ ... 3️⃣ ... -> uma tip para cada aposta simples (a múltipla não entra)
        cabeca = partes[0]
        # 07/11 Oca 9441/9442: "Mikal Bridges - Total de assistências" sem lado/linha na legenda; o lado e a linha só no
        # print da Cloudbet ("O 2.5 @ 1.94"). Liga pela odd (simples) ou pela ordem + produto das odds (múltipla).
        do_print = _linhas_print(ocr)
        # 16/11: o Tesseract perde o ponto ("U05@191" = U 0.5 @ 1.91, Giannis do Oca 15666 ficou sem registrar); o 2º
        # leitor (RapidOCR) lê esses números certo -> vale a lista dele quando ela acha mais linhas
        if ocr:
            do_alt = _linhas_print(_leitura_alt(msg_id))
            if len(do_alt) > len(do_print):
                do_print = do_alt
        sem_lado = lambda s: not re.search(r"\b(mais|menos|over|under|acima|abaixo)\b|\d\s*\+|\b[ou]\s?\d", s, re.I)
        # "MÚLTIPLA de 4 jogos" (e "DUPLA"/"TRIPLA", 16/11: o Oca vai mandar duplas): UMA aposta com todas as seleções
        if re.search(r"(?:m[uú]ltipla|dupla|tripla) de \d+ jogos|^\W*(?:dupla|tripla)\b", cabeca.strip(), re.I) \
                and not re.search(r"individua", cabeca, re.I):
            # "MÚLTIPLA de 2 jogos: 1️⃣ A x B • Fulano mais 4,5 pontos + Fulano mais 4,5 rebotes 2️⃣ C x D • ... 💰 0,25u @ 26,10"
            # -> UMA aposta (todas as seleções de todos os jogos); as partes NÃO são simples
            pernas = []
            usadas = []  # (lado, linha, odd) do print usados nas seleções sem lado
            jogo_ant = None
            for i in range(1, len(partes) - 1, 2):
                seg = _ou_mais_menos(re.split(r"💰|🔗|🔒", partes[i + 1])[0])
                # "Paris x Mónaco" / "Paris vs Mónaco" / "Paris - Mónaco" (1win, 01/11) / "UTA Jazz v SA Spurs" (Cloudbet,
                # 16/11: a MÚLTIPLA de 4 jogos do Oca 15047 não era lida)
                jogo = re.match(r"\s*([^\n•]+?)\s+(?:x|vs\.?|v|-)\s+([^\n•]+?)\s*(?:\n|•)", seg)
                selecoes = " ".join(seg.split("•", 1)[-1].split()) if "•" in seg else ""
                if not jogo and not selecoes:
                    # 05/11 Oca 8167 (Bet Builder): "1️⃣ Bet Builder" é cabeçalho; "3️⃣ Collin Gillespie Total Rebounds Under 3.5"
                    # (sem jogo) é mais uma seleção do jogo da parte de cima
                    if re.fullmatch(r"\s*(bet builder|criar aposta|construtor de apostas)\s*", seg, re.I):
                        continue
                    if jogo_ant and entender(seg.strip(), "").get("tipo") == "jogador":
                        jogo, selecoes = jogo_ant, " ".join(seg.split())
                if jogo:
                    jogo_ant = jogo
                # (" + " separa seleções, mas "Assists + Rebounds" é UM mercado)
                selecoes = re.sub(r"(?i)\b(points|pontos|rebounds|rebotes|assists|assist\w*)\s\+\s(?=(points|pontos|rebounds|rebotes|assists|assist\w*)\b)",
                                  r"\1+", selecoes)
                for sel in [s for s in re.split(r"\s\+\s?", selecoes) if s.strip()]:
                    if not jogo:
                        pernas = []
                        break
                    if sem_lado(sel) and len(usadas) < len(do_print):
                        usadas.append(do_print[len(usadas)])
                        sel = f"{sel} {usadas[-1][0]} {usadas[-1][1]}"
                    times = [jogo.group(1).strip(), jogo.group(2).strip()]
                    # resultado exato ("Minas 0-3": placar casa-fora do jogo, como a Shuffle mostra; 27/11 Oca 21202)
                    if (ex := re.fullmatch(r"\s*(.+?)\s+(\d{1,2})\s*[-x:]\s*(\d{1,2})\s*", sel)) and \
                            (quem := _time_citado(ex.group(1), times)):
                        casa_, fora_ = int(ex.group(2)), int(ex.group(3))
                        eh_casa = _nota_nome(quem, times[0]) >= _nota_nome(quem, times[1])
                        pernas.append({"tipo": "placar_exato", "time": quem, "periodo": "ft", "times": times,
                                       "gols_time": casa_ if eh_casa else fora_, "gols_outro": fora_ if eh_casa else casa_,
                                       "esporte": _esporte(texto) or "soccer"})
                        continue
                    p = entender(sel.strip(), "")
                    if p.get("tipo") != "jogador":
                        if not any(_norm(x) in _norm(sel) for x in times) and not re.match(r"\s*total\b", sel, re.I):
                            pernas = []  # nem jogador nem cita o jogo: não sei o que é -> não registra
                            break
                        # mercado de jogo/time ("Southampton - QPR Total. Cartões amarelos, Acima De 3.5"): lê com o jogo junto
                        s = sel.strip()
                        # texto sem o mercado ("Nijmegen total, Acima De 1.5") e o print diz qual é ("Cartões amarelos.
                        # Nijmegen total, Acima De 1.5"): vale o do print (05/11 Oca 8233 virou gols do time)
                        sem_mercado = not re.search(r"cart|escanteio|canto|falta|chute|finaliza|impedimento|gol|ponto|set|game", _norm(s))
                        if sem_mercado and re.search(r"\btotal\b", s, re.I) and not ocr:
                            pernas = []  # 1ª leitura (só texto): espera o print dizer o mercado
                            break
                        # (o OCR quebra a linha: "Cartoes amarelos. Mjallby AIF | total, Acima De 1.5", 05/11 Oca 8239)
                        if sem_mercado and \
                                (mp := re.search(r"([A-Za-zÀ-ú ]{4,30})\.[\s|]*" + r"[\s|]+".join(
                                    map(re.escape, re.split(r"\s+total\b", s, flags=re.I)[0].split()))
                                                 + r"[\s|]+total\b", ocr or "", re.I)):
                            s = f"{mp.group(1).strip()}. {s}"
                        elif sem_mercado and re.search(r"\btotal\b", s, re.I):
                            pernas = []  # "Time total, Acima De 1.5" sem dizer o mercado: gols? cartões? não chuta
                            break
                        p = entender(f"{s} · {times[0]} x {times[1]}", "")
                        if not p.get("tipo") or p["tipo"] in ("combo", "jogador") or \
                                (p["tipo"] in ("total", "time_total", "escanteios", "cartoes", "estat_time")
                                 and (p.get("lado") is None or p.get("linha") is None)):
                            pernas = []  # alguma seleção não entendida: não registra a múltipla pela metade
                            break
                        pernas.append(dict({k: v for k, v in p.items() if k in (
                            "tipo", "time", "lado", "linha", "handicap", "periodo", "sim", "amarelos", "estat", "empate",
                            "com_empate", "europeu")}, times=times,
                            # ⚽ no post manda ("CS U Craiova" virava esports, 05/11 Oca 8244)
                            esporte="soccer" if "⚽" in (texto or "") else p.get("esporte") or _esporte(texto) or "soccer"))
                        continue
                    if p.get("lado") is None or p.get("linha") is None or not p.get("stat"):
                        pernas = []  # seleção de jogador sem linha (só no print, que ainda não foi lido): espera
                        break
                    pernas.append(dict({k: p[k] for k in ("tipo", "jogador", "candidatos", "stat", "lado", "linha") if k in p},
                                       times=times, esporte=_esporte(texto) or "basketball"))
                if not pernas:
                    break
            m = re.search(r"💰\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+(?:[.,]\d+)?)", texto or "")
            if usadas and m and (len(usadas) != len(do_print) or
                                 abs(math.prod(u[2] for u in usadas) - _num(m.group(2))) > 0.02 * _num(m.group(2))):
                log.info(f"Resultados: {tipster}:{msg_id} linhas do print não batem com a múltipla: não registro")
                pernas = []
            if pernas and m:
                _registrar_combo(tipster, f"{msg_id}#M", pernas, _num(m.group(1)), _num(m.group(2)), texto, recebida)
            return
        pernas = []
        casa = (re.search(r"🔗[^🔒\n]*", texto or "") or [""])[0]  # "🔗 99play": a casa vale para cada simples
        for i in range(1, len(partes) - 1, 2):
            pedaco = _ou_mais_menos(re.split(r"🎯\s*m[uú]ltipla|🔗|🔒", partes[i + 1], flags=re.I)[0]) + "\n" + casa
            # sem lado/linha na legenda: a linha do print com a MESMA odd (só se for uma)
            if sem_lado(pedaco.split("💰")[0]) and (oc := re.search(r"💰\s*[\d.,]+\s*u\s*@\s*(\d+[.,]\d+)", pedaco)):
                certas = [x for x in do_print if abs(x[2] - _num(oc.group(1))) < 0.005]
                if len(certas) == 1:
                    pedaco = re.sub(r"\s·\s", f" {certas[0][0]} {certas[0][1]} · ", pedaco, count=1) \
                        if "·" in pedaco.split("💰")[0] else pedaco.replace("💰", f"{certas[0][0]} {certas[0][1]}\n💰", 1)
            # "INDIVIDUAIS #1358-1360": cada simples é uma CALL do Oca (25/11 20497: o Claxton da #1360 sumia como cópia da
            # CALL #1356, mandada antes com outra odd e outra unidade)
            if (faixa := re.search(r"INDIVIDUAIS\s*#\s*(\d+)\s*-\s*(\d+)", texto or "")) and \
                    int(faixa.group(2)) - int(faixa.group(1)) + 1 == (len(partes) - 1) // 2:
                pedaco += f"\nCALL #{int(faixa.group(1)) + (i - 1) // 2}"
            registrar(tipster, f"{msg_id}#{partes[i]}", f"{cabeca}\n{pedaco}", "", recebida)
            p = entender(f"{cabeca}\n{pedaco}", "")
            # (só perna completa: 07/11 Oca 9848#M virou "Total de gols + Total de gols" sem lado/linha)
            if p.get("tipo") and not (p["tipo"] in ("total", "time_total", "escanteios", "cartoes", "estat_time")
                                      and (p.get("lado") is None or p.get("linha") is None)):
                pernas.append({k: v for k, v in p.items() if k in ("tipo", "esporte", "times", "time", "lado", "linha", "handicap",
                                                                  "periodo", "jogador", "candidatos", "stat", "sim", "quarto",
                                                                  "estat", "empate")})
        # "🎯 Múltipla de 3 💰 0,5u @ 5,26": a múltipla das simples acima também é uma tip (green só se todas baterem)
        if (m := re.search(r"m[uú]ltipla de \d+\s*💰?\s*(\d+(?:[.,]\d+)?)\s*u\s*@\s*(\d+(?:[.,]\d+)?)", partes[-1], re.I)) \
                and len(pernas) >= 2 and len(pernas) == (len(partes) - 1) // 2:
            _registrar_combo(tipster, f"{msg_id}#M", pernas, _num(m.group(1)), _num(m.group(2)), texto, recebida)
        return
    if tip_pronta is None and "#" not in str(msg_id) and ocr and (rb := _rebaixamento(texto, ocr)):
        log.info(f"Resultados: {tipster}:{msg_id} rebaixamento -> {descricao(rb)} @{rb['odd']} {rb['unidades']:g}u")
        tip_pronta = rb
    if ocr and re.search(r"ODD_BOTAO", ocr) and tip_pronta is None:
        pernas, final, n_jogos = _multipla_1win(ocr)
        if n_jogos >= 2:  # múltipla da 1win: UMA aposta; nunca a 1ª seleção como simples
            m = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", re.sub(r"https?://\S+", " ", texto or ""))
            if pernas and m:
                _registrar_combo(tipster, msg_id, pernas, _num(m.group(1)), final, f"{texto}\n{ocr}", recebida)
            else:
                log.info(f"Resultados: múltipla 1win {tipster}:{msg_id} sem certeza de todas as seleções: não registro")
            return
    if "#" not in str(msg_id) and ocr and tip_pronta is None and (sels := _varias_cloudbet(texto, ocr)) is not None:
        if not sels:
            log.info(f"Resultados: {tipster}:{msg_id} tem várias apostas no print e não consegui casar todas: não registro")
            return
        mult = sels.pop() if sels[-1][0] == "multipla" else None
        pernas = []
        for i, (txt_sel, u, odd) in enumerate(sels, 1):  # cada seleção do print vira uma tip (msg#1, #2...)
            # (o print é da Cloudbet: se a legenda não tem o link — 02/11 2%:5708 ficou "sem casa" — a casa é ela)
            casa_txt = "" if _casa_da_tip(texto) else "\n🔗 Cloudbet"
            registrar(tipster, f"{msg_id}#{i}", f"{txt_sel}\n{u:g}u @{odd:.2f}\n{re.sub(r'(?s)ou stake.*', '', texto or '')}{casa_txt}",
                      "", recebida)
            p = entender(txt_sel, "")
            if p.get("tipo") == "jogador":
                pernas.append({k: p[k] for k in ("tipo", "esporte", "times", "jogador", "candidatos", "stat", "lado", "linha") if k in p})
        if mult and len(pernas) == len(sels) >= 2:  # a múltipla das simples acima (green só se todas baterem)
            _registrar_combo(tipster, f"{msg_id}#M", pernas, mult[1], mult[2], texto + ("" if _casa_da_tip(texto) else "\n🔗 Cloudbet"),
                             recebida)
        elif mult:
            log.info(f"Resultados: múltipla {tipster}:{msg_id} sem certeza de todas as seleções: não registro")
        return
    # Lemos, 2+ apostas de jogo/time no mesmo post (07/11 9397: "+4.5 Cards 2u" = cartões do JOGO e "+2.5 Cards Espanhol
    # 1,75u" = do Espanhol; virou uma só, com a odd errada): cada linha é uma tip (msg, msg#2...); a odd vem do print,
    # na seção certa ("Total. Cartões amarelos" = jogo; "Cartões amarelos. Espanhol total" = do time)
    if tip_pronta is None and "#" not in str(msg_id) and len(sep := _linhas_mercado(texto)) >= 2:
        jogo = re.search(r"(?m)^[^\n]*\S\s+x\s+\S[^\n]*$", texto or "")
        link = " ".join(re.findall(r"https?://\S+", texto or ""))
        amarelos = " amarelos" if re.search(r"cart\w*\s+amarelos", ocr or "", re.I) else ""
        ocr_todo = ocr  # (a 1ª linha zera o ocr abaixo: as outras ainda precisam dele)
        for i, (sinal, linha, mercado, time, u) in enumerate(sep, 1):
            odd = _odd_secao(ocr_todo, sinal, linha, time)
            if not odd and (lo := _linha_odd_por_ordem(ocr_todo, len(sep), i, time)):
                # o print (a aposta de verdade) manda na linha: 26/11 Lemos 20887 "Creta +1.5" e o bilhete "Acima De 2.5" @2.17
                linha, odd = lo[0] or linha, lo[1]
            merc = "Cartões" + amarelos if re.match(r"card|cart", mercado, re.I) else mercado
            txt = f"{jogo.group(0) if jogo else ''}\n{sinal}{linha} {merc}{' ' + time + ' total' if time else ''} {u}u" \
                  + (f" @{odd}" if odd else "") + f"\n{link}"
            if i == 1:
                texto, ocr = txt, ""
            else:
                registrar(tipster, f"{msg_id}#{i}", txt, "", recebida)
    # escada do mesmo jogador num post só ("Erick Pulga 2+ Chutes 2u Erick Pulga 3+ Chutes 1u Erick Pulga 4+ Chutes 0,5u",
    # 05/11 Lemos 8478: só a 2+ foi registrada): cada linha é uma tip (msg, msg#2, msg#3), com a odd daquela linha no print
    if tip_pronta is None and "#" not in str(msg_id) and len(escada := _escada(texto)) >= 2:
        link = " ".join(re.findall(r"https?://\S+", texto or ""))
        for i, (txt, ocr_linha) in enumerate((_linha_escada(e, link, ocr) for e in escada), 1):
            if i == 1:
                texto, ocr = txt, ocr_linha if ocr else ocr
            else:
                registrar(tipster, f"{msg_id}#{i}", txt, ocr_linha if ocr else ocr, recebida)
    # "ODD TURBINADA 1.79 | Hammarby vence | SK Rapid vence | Hammarby vs Elfsborg || SK Rapid vs Wolfsberger AC"
    # (06/11 Envios 8835 virou só "Hammarby vence"): múltipla de vencedores, cada um no seu jogo; odd = a do bilhete
    if tip_pronta is None and ocr and (jg := re.search(r"([^|&®]+?\s+vs\.?\s+[^|&®]+?(?:\s*\|\|\s*[^|&®]+?\s+vs\.?\s+[^|&®]+?)+)\s*\|", ocr)):
        jogos = [re.split(r"\s+vs\.?\s+", j.strip(), maxsplit=1) for j in jg.group(1).split("||")]
        prim = ocr[:ocr.find(jg.group(1))]
        vencem = re.findall(r"(?:^|\|)\s*\W{0,3}\s*([A-ZÀ-Ú][^|]{1,40}?)\s+vence\s*(?=\|)", prim)
        odd_b = re.search(r"odd(?: turbinada)?\s*\|?\s*(\d+[.,]\d{2})", prim, re.I)
        pernas = []
        for v in vencem:
            dono = [j for j in jogos if len(j) == 2 and _time_citado(v.strip(), [x.strip() for x in j])]
            if len(dono) != 1:
                pernas = []
                break
            times = [x.strip() for x in dono[0]]
            pernas.append({"tipo": "vencedor", "time": _time_citado(v.strip(), times), "periodo": "ft", "times": times,
                           "esporte": _esporte(f"{texto or ''} {ocr}") or "soccer"})  # (o ⚽ vira "®" no OCR)
        if len(pernas) >= 2 and len(pernas) == len(jogos) and odd_b:
            lido = entender(texto, "")
            base = {"tipo": "combo", "pernas": pernas, "periodo": "ft", "times": pernas[0]["times"], "odd": _num(odd_b.group(1)),
                    "unidades": lido.get("unidades"), "casa": lido.get("casa"), "alternativas": []}
            if all(p["esporte"] for p in pernas) and base["unidades"] is not None:
                tip_pronta = base
            else:
                log.info(f"Resultados: múltipla de vencedores {tipster}:{msg_id} sem esporte/unidade certos: não registro")
                return
    # bilhete Golden Boost da Campeonbet (08/11 Envios 10417-10435 ficaram nas não lidas)
    if tip_pronta is None and "#" not in str(msg_id) and ocr and (cb := _bilhete_campeonbet(texto, ocr)):
        log.info(f"Resultados: {tipster}:{msg_id} bilhete Campeonbet -> {descricao(cb)} @{cb['odd']} {cb['unidades']:g}u")
        tip_pronta = cb
    # GOLDEN BOOST nos formatos de 28/11 (~20 tips viravam UMA seleção só): "1x2 5.20 | Time | Ambas equipes marcam | Sim" e
    # "Sim - Ambas equipes marcam | Mais de 9.5 - Total de escanteios | 4.00"
    if tip_pronta is None and "#" not in str(msg_id) and (gb := _golden_boost(texto, ocr)) and gb.get("unidades"):
        log.info(f"Resultados: {tipster}:{msg_id} Golden Boost -> {descricao(gb)} @{gb['odd']} {gb['unidades']:g}u")
        tip_pronta = gb
    # Builder Boost da Campeonbet (29/11 TP Props 22620/22622 viravam uma seleção só / jogador "Builder BoosT")
    if tip_pronta is None and "#" not in str(msg_id) and ocr and (bb := _builder_boost(texto, ocr)):
        log.info(f"Resultados: {tipster}:{msg_id} Builder Boost -> {descricao(bb)} @{bb['odd']} {bb['unidades']:g}u")
        tip_pronta = bb
    # TP Props: a legenda diz o jogo, a aposta, a odd e a unidade (01/12: gols + cantos viravam só escanteios)
    if tip_pronta is None and "#" not in str(msg_id) and (tp := _tp_props(texto, ocr)):
        log.info(f"Resultados: {tipster}:{msg_id} TP Props -> {descricao(tp)} @{tp['odd']} {tp['unidades']:g}u")
        tip_pronta = tp
    # "Super Odd: A e B vencem por 3 ou mais gols de diferença?" (24/12 Padovan All Sports 49018)
    margem = _super_odd_margem(texto, ocr, recebida) if tip_pronta is None and "#" not in str(msg_id) and ocr else None
    if margem:
        log.info(f"Resultados: {tipster}:{msg_id} super odd de margem -> {descricao(margem)} @{margem['odd']} {margem['unidades']:g}u")
        tip_pronta = margem
    # Oca no formato "CALL #" (18/11: Thybulle, Luka, Murray e as "2 INDIVIDUAIS"/"ESCADA" foram para as não lidas): a
    # legenda diz jogador/mercado/odd/unidade e o print a linha
    # (só quando o leitor de sempre não deu conta: aposta de jogador única ele já lê certo — 284 de 302 iguais)
    if tip_pronta is None and tipster == "Oca do indio" and "#" not in str(msg_id) and ocr and \
            (calls := _oca_call(texto, ocr, _leitura_alt(msg_id))) and \
            (len(calls) > 1 or entender(texto, ocr).get("tipo") != "jogador"):
        if len(calls) == 1:
            tip_pronta = calls[0]
        else:
            for i, c in enumerate(calls, 1):
                registrar(tipster, f"{msg_id}#{i}", texto, "", recebida, tip_pronta=c)
            return
    tip = dict(tip_pronta) if tip_pronta else entender(texto, ocr)
    # 13/12 (dono: "pq nao leu????", Lemos 34615 Futamina): o print tinha o bilhete 3x e o OCR embaralhado derrubava a
    # leitura; o texto sozinho trazia a prop inteira (jogador, mercado, linha, odd, stake). Sem tipo com o print e prop
    # COMPLETA só pelo texto -> vale o texto
    if not tip_pronta and ocr and not tip.get("tipo"):
        so_texto = entender(texto, "")
        if so_texto.get("tipo") == "jogador" and so_texto.get("jogador") and so_texto.get("stat") and so_texto.get("lado") \
                and so_texto.get("linha") is not None and so_texto.get("odd") and so_texto.get("unidades"):
            log.info(f"Resultados: {tipster}:{msg_id} o print atrapalhou a leitura; vale a prop do texto")
            tip = so_texto
    # odd que só o 2º leitor enxerga (16/11 Shuffle 2%:15753: o "2.85" do canto do print não saiu no Tesseract): vale se
    # ele vê UMA odd só no print (todas as leituras do mesmo número)
    if ocr and tip.get("tipo") and tip.get("tipo") != "combo" and not tip.get("odd") and not tip_pronta:
        alt_odds = {_num(o) for o in re.findall(r"(?<![\d.,:/$])(\d{1,2}[.,]\d{2})(?![\d.,:/%])", _leitura_alt(msg_id))
                    if 1.01 <= _num(o) <= 50}
        if len(alt_odds) == 1:
            tip["odd"] = alt_odds.pop()
            log.info(f"Resultados: {tipster}:{msg_id} odd {tip['odd']} lida pelo 2º leitor")
    if tip.get("tipo") == "combo" and tip.get("casa") == "CopaWin" and not tip_pronta:
        base = dict(tip, recebida=recebida or datetime.now(timezone.utc).isoformat(timespec="seconds"))
        jogos = tip.pop("jogos", None) or []
        for perna in tip["pernas"]:
            if not perna.get("times"):
                perna["times"] = _jogo_do_time(perna.get("time") or "", base, ocr) if perna.get("time") else None
            if not perna.get("times") and perna.get("time"):
                # o 365 não decidiu (02/11: "Fortaleza" = Brasil e Colômbia): o jogo escrito no próprio cartão
                no_cartao = [j for j in jogos if any(_norm(x) == _norm(perna["time"]) or _parecido(perna["time"], x) >= 0.85
                                                     for x in j)]
                if len(no_cartao) == 1:
                    perna["times"] = no_cartao[0]
            if not perna.get("times") and not perna.get("time") and len(jogos) == 1:
                perna["times"] = jogos[0]  # total do jogo ("Mais de 1.5 gols") num cartão de um jogo só
            if perna.get("times") and perna.get("time") and _norm(perna["time"]) not in [_norm(x) for x in perna["times"]]:
                # "Al Qadsiah vence" no jogo "Al Gharafa x Al-Qadisiya": o time com o nome da fonte (acha o lado certo)
                perna["time"] = max(perna["times"], key=lambda x: max(_parecido(perna["time"], x), _parecido(x, perna["time"])))
        if any(not p.get("times") for p in tip["pernas"]):
            log.info(f"Resultados: combo {tipster}:{msg_id} sem o jogo de alguma seleção: não registro")
            return
        tip["times"] = tip["pernas"][0]["times"]
    if not tip.get("times") and tip.get("tipo") not in (None, "jogador"):
        tip.setdefault("times", None)
    # só é tip se tem MERCADO reconhecido; resumo do dia ("Lemos Tips 28/10: -1,09u"), aviso, "bom dia" e link sozinho
    # ficam de fora (e não vão para o "conferir" no privado)
    # promoção da casa ("Super odd na LuckVolt: Manchester City vence a 10.00! Aposte R$ 1,00 e receba R$ 10,00"): não é tip
    # (CR7 VIP 6792, 04/11)
    if re.search(r"super\s*odd|promo[cç][aã]o rel[aâ]mpago|aposta m[aá]xima de R\$\s*1[,.]00|mensagem de teste|teste do encaminhador", f"{texto or ''} {ocr or ''}", re.I) \
            and not margem and not (tip.get("casa") == "Fintabet" and tip.get("tipo") and tip.get("unidades")):  # Super Odds da Finta (29/11)
        return
    # print de ERRO da casa pedindo ajuda ("A odd da múltipla (1,65) ficou abaixo do mínimo de 1,70... Revise o bilhete",
    # 26/11 Envios 20858 "alguem ajuda?"): não é tip
    if re.search(r"ficou abaixo do m[ií]nimo|revise o bilhete", f"{texto or ''} {ocr or ''}", re.I):
        log.info(f"Resultados: {tipster}:{msg_id} é print de erro da casa, não tip")
        return
    # balanço/arte de resultados ("ATUALIZAÇÕES MÉTODO CUPULA ... Triplas CopaWin - resultado parcial | Greens Reds Em aberto
    # Saldo registrado | 9 30 6 -16,1", 24/11 Envios 19903 virou tip de jogador @4.62): não é tip
    if re.search(r"greens?\W{0,5}reds?\W{0,5}(?:em aberto|saldo)|resultado parcial|saldo registrado|atualiza[cç][oõ]es m[eé]todo",
                 f"{texto or ''} {ocr or ''}", re.I):
        log.info(f"Resultados: {tipster}:{msg_id} é balanço de resultados, não tip")
        return
    # fechamento do mês ("Lemos Tips - RESULTADO FINAL OUTUBRO 2026 · 417 APOSTAS · +96.06u · 14.78% ROI") também não (02/11)
    if not tip.get("tipo") or re.search(r"tips \d{2}/\d{2}|dia finalizado|greens?\b.*reds?\b|resultado final (?:de )?[a-z]+ \d{4}|\b\d+ apostas\b.*\broi\b",
                                        t_norm := _norm(texto or ""), re.I):
        return
    # TRAVA (04/11 Envios 6923/6926: prop de jogador da Cloudbet virou "Total de pontos Under 1.5" e deu red ao vivo no 8x6):
    # total de pontos de basquete com linha baixa não existe -> é prop de jogador que o leitor não entendeu
    if tip["tipo"] in ("total", "time_total") and tip.get("esporte") == "basketball" and not tip.get("set") and             not tip.get("quarto") and (tip.get("linha") or 999) < (40 if tip["tipo"] == "total" else 15):
        log.info(f"Resultados {tipster}:{msg_id}: total de basquete com linha {tip.get('linha')} — não registro (prop?)")
        return
    # handebol com legenda "⚽ Futebol" (19/12 Padovan All Sports 42868/42869/42870 Linz x Atzgersdorf na LuckVolt:
    # "Total de gols (com prorrogação) Menos de 62.5", "Total de gols do Linz Menos de 34.5", "Handicap +7.5"): linha de
    # gols que não existe no futebol = handebol
    if tip.get("esporte") == "soccer" and (tip.get("periodo") or "ft") == "ft" and not tip.get("pernas") and (
            (tip["tipo"] == "total" and 40 <= (tip.get("linha") or 0) <= 75) or
            (tip["tipo"] == "time_total" and 18 <= (tip.get("linha") or 0) <= 40) or
            (tip["tipo"] == "handicap" and abs(tip.get("handicap") or 0) >= 5.5 and
             re.search(r"com prorroga", f"{texto or ''} {ocr or ''}", re.I))):
        tip["esporte"] = "handball"
    if motivo := _linha_impossivel(tip):
        log.info(f"Resultados {tipster}:{msg_id}: {motivo} — não registro (leitura errada?)")
        return
    if tip["tipo"] != "jogador" and not (tip.get("times") or tip.get("time")):
        return  # mercado de time/jogo sem dizer qual jogo: não tem como conferir
    if tip["tipo"] in ("total", "time_total", "escanteios", "cartoes", "total_sets", "total_games") and             (tip.get("linha") is None or tip.get("lado") is None):
        return  # total sem linha/lado entendidos: não registra (evita conferir errado)
    if tip.get("unidades") is None and not tip.get("odd"):
        return
    # "🚧 Limite da casa: aposte até R$ 50,00": a aposta é o limite, não a unidade indicada (pedido do usuário, 02/11:
    # Oca "2u" no Parma só passava R$ 50 = 1u)
    if tip.get("unidades") and (m := re.search(r"limite da casa:?\s*aposte at[eé]\s*R\$\s*(\d+(?:\.\d{3})*(?:,\d+)?)", texto or "", re.I)):
        maximo = round(_num(m.group(1).replace(".", "")) / cupula.UNIDADE_BRL, 2)
        if 0 < maximo < tip["unidades"]:
            tip.update(unidades_tip=tip["unidades"], unidades=maximo)
    # Lemos "3u ou limite 50" / "0,85u ou 50 reais" (02/12 Santos primeiro gol ficou 3u = R$150): a aposta é o limite em R$
    if tip.get("unidades") and not tip.get("unidades_tip") and (m := re.search(
            r"\d+(?:[.,]\d+)?\s*u\s+ou\s+(?:limite\s*(?:de\s*)?(?:R\$\s*)?(\d+(?:[.,]\d+)?)(?![\d.,]|\s*(?:d[oó]l|usd|\$|%|u\b))"
            r"|(?:R\$\s*)?(\d+(?:[.,]\d+)?)\s*reais"  # "3,5u ou limite 20 dólares ou 111 reais" = R$ 111
            r"|limite\s*\d+(?:[.,]\d+)?\s*(?:d[oó]l\w*|usd|\$)\s*(?:ou|\(|=)\s*(?:R\$\s*)?(\d+(?:[.,]\d+)?)\s*(?:reais|r\$))",
            " ".join((texto or "").split()), re.I)):
        maximo = round(_num(m.group(1) or m.group(2) or m.group(3)) / cupula.UNIDADE_BRL, 2)
        if 0 < maximo < tip["unidades"]:
            tip.update(unidades_tip=tip["unidades"], unidades=maximo)
    # 07/12 Envios 27379 "vale 1.5u, mas só passa 100 reais nesse mercado" = R$100 = 1u (unidade R$100)
    if tip.get("unidades") and not tip.get("unidades_tip") and (m := re.search(
            r"(?:s[oó]|somente|apenas)\s+(?:passa|aceita|entra|deixa)\s+(?:at[eé]\s+)?(?:R\$\s*)?(\d+(?:[.,]\d+)?)\s*(?:reais|r\$|conto)"
            r"|(?:passa|aceita|entra|deixa)\s+(?:s[oó]|somente|apenas)\s+(?:at[eé]\s+)?(?:R\$\s*)?(\d+(?:[.,]\d+)?)\s*(?:reais|r\$|conto)",
            " ".join((texto or "").split()), re.I)):
        maximo = round(_num(m.group(1) or m.group(2)) / cupula.UNIDADE_BRL, 2)
        if 0 < maximo < tip["unidades"]:
            tip.update(unidades_tip=tip["unidades"], unidades=maximo)
    # TP Props "10% @1.91 Limite 59.93" (01/12 Bayern ficou 10u): a aposta é o limite em R$ (regra do usuário de 02/11)
    if tip.get("unidades") and not tip.get("unidades_tip") and re.search(r"filtro de apostas", texto or "", re.I) and \
            (m := re.search(r"@\s*\d+(?:[.,]\d+)?\s+limite:?\s*(\d+(?:[.,]\d+)?)(?!\s*(?:dol|usd|\$))", " ".join((texto or "").split()), re.I)):
        maximo = round(_num(m.group(1)) / cupula.UNIDADE_BRL, 2)
        if 0 < maximo < tip["unidades"]:
            tip.update(unidades_tip=tip["unidades"], unidades=maximo)
    # 21/11: Lemos "Flamengo ML 4u ou limite 10 dol (59 reais)" = R$ 59 (1.18u); 2% "até 4.00% (considerado 0.59%)" = 0.59u
    if tip.get("unidades") and not tip.get("unidades_tip"):
        if m := re.search(r"limite[^()\n]{0,25}\(\s*R?\$?\s*(\d+(?:[.,]\d+)?)\s*(?:reais|R\$)?\s*\)", texto or "", re.I):
            maximo = round(_num(m.group(1)) / cupula.UNIDADE_BRL, 2)
            if 0 < maximo < tip["unidades"]:
                tip.update(unidades_tip=tip["unidades"], unidades=maximo)
        elif m := re.search(r"considerad[oa]\s*(\d+(?:[.,]\d+)?)\s*%", texto or "", re.I):
            if 0 < _num(m.group(1)) < tip["unidades"]:
                tip.update(unidades_tip=tip["unidades"], unidades=_num(m.group(1)))
    # valor da aposta no PRINT menor que a unidade indicada = foi o que a casa deixou: vale o do print (pedido do usuário,
    # 07/11: Envios 9525 "2,95%" com "Valor total de aposta R$ 50,00" no print da 99play = 1u)
    if tip.get("unidades") and not tip.get("unidades_tip") and \
            (m := re.search(r"(?:valor (?:total )?d[ae] aposta|(?<!\w)aposta(?! m[aá]x))\s*:?\s*\|?\s*R\$\s*(\d[\d.,]*)", f"{texto or ''}\n{ocr or ''}", re.I)):
        bruto = m.group(1).rstrip(".,")
        if "," in bruto:
            bruto = bruto.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", bruto):
            bruto = bruto.replace(".", "")
        try:
            no_print = round(float(bruto) / cupula.UNIDADE_BRL, 2)
        except ValueError:
            no_print = 0
        # (R$ 1,00 no print é bilhete de teste para mostrar a odd — 21/11 Envios 17121 "3u" virou 0.02u: abaixo de R$ 10
        # não vale como aposta)
        if 0.2 <= no_print < tip["unidades"]:
            log.info(f"Resultados: {tipster}:{msg_id} aposta no print R$ {bruto} = {no_print:g}u (indicada {tip['unidades']:g}u)")
            tip.update(unidades_tip=tip["unidades"], unidades=no_print)
    # print da TELA DO MERCADO (os dois lados: "Más de 5.5 Puntos 2.150 | Menos de 5.5 Puntos 1.653") sem unidade = aviso,
    # não bilhete (06/11 Lemos 8598 virou Over 5.5 do Maluach)
    if tip.get("unidades") is None and (ms := re.findall(
            r"\b(?:m[aá]s|mais|over|acima)\s*(?:de\s*)?(\d+[.,]5)\b.{0,60}?\b(?:menos|under|abaixo)\s*(?:de\s*)?(\d+[.,]5)\b",
            ocr or "", re.I | re.S)) and any(a.replace(",", ".") == b.replace(",", ".") for a, b in ms):
        log.info(f"Resultados: {tipster}:{msg_id} é print do mercado (os dois lados) sem unidade: aviso, não registro")
        return
    if tip.get("unidades") is None and not tip.get("casa") and (texto or "").strip():
        # legenda sem unidade e sem casa = conversa sobre a aposta, não bilhete ("ML na pinna 3.16 passando 200 euro" +
        # print da Pinnacle com a linha inteira virou "Empate"; "pesquisem o nome do jogador..."). Print sozinho continua
        log.info(f"Resultados: {tipster}:{msg_id} sem unidade e sem casa (comentário): não registro")
        return
    with cupula._trava:
        d = _ler()
        chave = f"{tipster}:{msg_id}"
        rec_velha = ja_avisou = None
        if chave in d["tips"]:
            velha = d["tips"][chave]
            # 2ª passada, com o print: o PRINT manda (pedido do usuário, 05/11: "opte pelo print, ele já diz muitas
            # informações"). Se a leitura com o print dá outro mercado/time/linha/lado, a tip é refeita por ela — só
            # enquanto aberta e sem resultado postado, e nunca trocando prop de jogador por total (OCR ruim)
            mercado = lambda x: (x.get("tipo"), x.get("stat"), _norm(x.get("time") or ""), bool(x.get("amarelos")),
                                 x.get("periodo") or "ft", x.get("lado"), x.get("linha"), x.get("handicap"),
                                 _norm(x.get("jogador") or ""), x.get("quarto"), x.get("set"), str(x.get("metodo") or ""))
            refaz = ocr and velha["status"] == "aberta" and not velha.get("msg_resultado") and velha.get("tipo") != "combo" \
                and tip.get("tipo") not in (None, "combo") and mercado(tip) != mercado(velha) \
                and not (velha.get("tipo") == "jogador" and tip.get("tipo") != "jogador") \
                and not (velha.get("tipo") == "jogador" == tip.get("tipo") and not _mesmo_nome(velha.get("jogador") or "", tip.get("jogador") or "")
                         and _norm(velha.get("jogador") or "") not in _norm(tip.get("jogador") or ""))
            if refaz:
                log.info(f"Resultados: {chave} refeita pelo print: {descricao(velha)} -> {descricao(tip)}")
                antiga = d["tips"].pop(chave)
                rec_velha = antiga["recebida"]
                ja_avisou = antiga.get("msg_repetida")
                if antiga.get("alternativas") and not tip.get("alternativas"):
                    tip["alternativas"] = antiga["alternativas"]
            else:
                if ocr and velha["status"] == "aberta" and tip.get("odd") and tip.get("odd") != velha.get("odd") \
                        and tip.get("tipo") == velha.get("tipo"):
                    velha["odd"] = tip["odd"]  # 2ª passada com o print: odd principal do print (a do texto era alternativa)
                    _gravar(d)
                # o jogo do PRINT vale mais que o do link (06/11 Lemos 9167: print "CLE Cavaliers v PHI 76ers" com o link
                # do Pelicans x Timberwolves -> ficou no jogo errado e não avisou a repetida)
                tt, tv = tip.get("times") or [], velha.get("times") or []
                if ocr and velha["status"] == "aberta" and not velha.get("msg_resultado") and len(tt) == 2 and len(tv) == 2 \
                        and tip.get("tipo") == velha.get("tipo") and " x ".join(tt) != (tip.get("slug") or "") \
                        and _nota_times(velha, tt[0], tt[1]) < 0.8:
                    log.info(f"Resultados: {chave} jogo do print {tt} no lugar de {tv} (link de outro jogo)")
                    velha["times"] = tt
                    velha.pop("vinculo", None)
                    velha.pop("vinculo_tentado", None)
                    novo = dict(velha)
                    reps = [o for o in d["tips"].values() if o["tipster"] != tipster and _na_janela_repetida(
                        o, datetime.fromisoformat(velha["recebida"]), so_antes=True) and _mesma_aposta(o, novo)]
                    if reps and not velha.get("msg_repetida"):
                        velha["repetida_de"] = [f"{o['tipster']}:{o['msg_id']}" for o in reps]
                    _gravar(d)
                    if reps and not velha.get("msg_repetida") and recebida is None:
                        _avisar_repetida(tipster, msg_id, reps)
                    import threading
                    threading.Thread(target=vincular, args=(chave,), daemon=True).start()
                return
        # (handicap e período contam: Corinthians W +0 e -0.5 no 1º tempo são apostas diferentes; e as pernas da múltipla:
        # 02/11 "Al Nassr + Fortaleza 1º tempo" sumiu como cópia de "Al Nassr + Atalanta + Benfica", mesmo 1º jogo)
        pernas_ass = lambda x: tuple(sorted(json.dumps({c: p.get(c) for c in ("tipo", "time", "jogador", "stat", "lado", "linha",
                                                                              "handicap", "periodo")}, sort_keys=True)
                                            for p in x.get("pernas") or []))
        assinatura = (tip.get("tipo"), _norm(tip.get("jogador") or ""), tip.get("stat"), tip.get("lado"), tip.get("linha"),
                      tuple(sorted(_norm(x) for x in tip.get("times") or [])), _norm(tip.get("time") or ""),
                      tip.get("handicap"), tip.get("periodo") or "ft", pernas_ass(tip),
                      tip.get("set"), tip.get("quarto"))  # 10/12 Chimpa 29606: "1º set · Vencedor" ≠ vencedor do jogo
        rec = datetime.fromisoformat(recebida) if recebida else datetime.now(timezone.utc)
        call = _call(texto)
        # Oca: a mesma aposta com OUTRO "CALL #n" é uma call nova (ele conta as duas): registra e avisa como repetida (02/11:
        # Benfica -1.5 1ª parte CALL #28 @1.89 Shuffle e CALL #66 @1.85 Stake — a #66 sumia como cópia)
        outra_call = lambda o: bool(call and _call(o.get("texto")) and _call(o.get("texto")) != call)
        # ...mas a mesma aposta, mesma casa e mesma odd mandada de novo em poucos minutos é a MESMA (11/11 Oca 12575 "CALL
        # #546" e 12576 "CALL #6", 1 min depois, Tsz Fu Wong @3.75 99play: contou 2x)
        for outra in d["tips"].values():
            if outra["tipster"] == tipster and outra_call(outra) and tip.get("odd") and outra.get("odd") == tip["odd"] \
                    and (outra.get("casa") or "") == (tip.get("casa") or "") \
                    and abs((datetime.fromisoformat(outra["recebida"]) - rec).total_seconds()) < 15 * 60 \
                    and _mesma_aposta(outra, tip):
                log.info(f"Resultados: {tipster}:{msg_id} = {outra['tipster']}:{outra['msg_id']} mandada de novo (outra CALL): não duplica")
                return
        for outra in d["tips"].values():  # mesma tip mandada de novo no tópico (cópia/encaminhada): não duplica
            if outra_call(outra):
                continue
            mesma = (outra.get("tipo"), _norm(outra.get("jogador") or ""), outra.get("stat"), outra.get("lado"), outra.get("linha"),
                     tuple(sorted(_norm(x) for x in outra.get("times") or [])), _norm(outra.get("time") or ""),
                     outra.get("handicap"), outra.get("periodo") or "ft", pernas_ass(outra),
                     outra.get("set"), outra.get("quarto")) == assinatura
            # prop de jogador: o mesmo jogador/mercado/linha basta (o 2º print pode ter os times escritos diferente)
            mesma = mesma or (tip.get("tipo") == "jogador" and outra.get("tipo") == "jogador" and outra.get("stat") == tip.get("stat")
                              and outra.get("lado") == tip.get("lado") and outra.get("linha") == tip.get("linha")
                              and _mesmo_nome(outra.get("jogador") or "", tip.get("jogador") or ""))
            # 16/12 (dono: "planilha tudo, mesmo repetida em outra casa: pega na Velvet e completa na Betaro, só passa R$50
            # em cada"): superodd em OUTRA casa é aposta nova, não cópia
            outra_casa = (tip.get("superodd") or outra.get("superodd")) and tip.get("casa") and outra.get("casa") \
                and _norm(tip["casa"]).replace(" ", "") != _norm(outra["casa"]).replace(" ", "")
            if outra["tipster"] == tipster and abs((datetime.fromisoformat(outra["recebida"]) - rec).total_seconds()) < 12 * 3600 \
                    and mesma and not outra_casa:
                COPIAS[f"{tipster}:{str(msg_id).split('#')[0]}"] = f"{outra['tipster']}:{outra['msg_id']}"
                log.info(f"Resultados: {tipster}:{msg_id} = {outra['tipster']}:{outra['msg_id']} (mesma tip de novo): não duplica")
                _marcar_registrada(tipster, msg_id)  # 16/12 (dono): a repetida também ganha o 👾 (está no painel, como cópia)
                # 10/12 (dono: 👍 na superodd repetida não planilhou; o Track roda em outro serviço e não vê o COPIAS):
                # guarda na tip original a mensagem repetida, com a casa e a odd dela
                cop = {"msg": str(msg_id).split('#')[0], "casa": tip.get("casa"), "odd": tip.get("odd")}
                if cop not in (outra.get("copias") or []):
                    outra.setdefault("copias", []).append(cop)
                    _gravar(d)
                if re.search(r"\balt\b|alternativ", texto or "", re.I):
                    # "CloudBet alt quem quiser @1.72": outra casa para a MESMA tip — entra como alternativa, não muda a principal
                    alt = {"casa": tip.get("casa") or "?", "odd": tip.get("odd"),
                           "hora": rec.astimezone(BRT).strftime("%H:%M")}
                    if alt["odd"] and alt not in (outra.get("alternativas") or []):
                        outra.setdefault("alternativas", []).append(alt)
                        _gravar(d)
                        log.info(f"Resultados: alternativa {alt['casa']} @{alt['odd']:g} anexada a {outra['tipster']}:{outra['msg_id']}")
                    return
                if tip.get("odd") and (outra.get("odd") or 0) < tip["odd"] and outra["status"] == "aberta":
                    outra["odd"] = tip["odd"]  # mandou de novo com odd maior (ex.: print da Cloudbet a 1.90): fica a maior
                    if (not outra.get("times") or not all(_parece_time(x) for x in outra["times"])) and tip.get("times"):
                        outra["times"] = tip["times"]
                    _gravar(d)
                return
        repetidas = [o for o in d["tips"].values()
                     if (o["tipster"] != tipster or outra_call(o))
                     and _na_janela_repetida(o, rec, so_antes=True)
                     and _mesma_aposta(o, tip)]
        # só o apelido ("Bam -3.5 Assists") e a mesma aposta já registrada com o nome cheio: fica o nome e o jogo dela
        # (08/11 Lemos 11189 "Bam" foi ligado a Timberwolves x Jazz e deu green; era o Bam Adebayo, Heat x Kings)
        if tip.get("tipo") == "jogador" and " " not in (tip.get("jogador") or " ").strip() and \
                (orig := next((o for o in repetidas if " " in (o.get("jogador") or "").strip()), None)):
            tip = dict(tip, jogador=orig["jogador"], candidatos=[orig["jogador"]])
            if not tip.get("times"):
                tip.update({k: orig[k] for k in ("times", "slug", "inicio", "vinculo", "esporte") if orig.get(k)})
        # 12/12: casas alternativas de qualquer nome (Lucxs Props); 13/12: soma às que o leitor já achou (só achava a Stake
        # e os clones "Mesma odd (clones): Roobet | link · BC.Game | link" ficavam de fora)
        if alts := _alternativas_lista(texto, tip.get("casa"), tip.get("odd")):
            ja = list(tip.get("alternativas") or [])
            ja += [a for a in alts if not any(_norm_casa(a["casa"]) == _norm_casa(x.get("casa")) for x in ja)]
            tip = dict(tip, alternativas=ja)
        d["tips"][chave] = dict(tip, tipster=tipster, msg_id=msg_id, status="aberta",
                                recebida=recebida or rec_velha or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                repetida_de=[f"{o['tipster']}:{o['msg_id']}" for o in repetidas] or None)
        _gravar(d)
    log.info(f"Resultados: tip registrada {chave} -> {tip.get('tipo')} {tip.get('jogador') or tip.get('times')}")
    _marcar_registrada(tipster, msg_id)
    if repetidas and recebida is None and not ja_avisou:  # só para tip nova (não nas recuperadas nem refeita já avisada)
        _avisar_repetida(tipster, msg_id, repetidas)
    import threading  # já deixa a partida identificada em todas as fontes (sem atrasar o aviso de repetida)
    threading.Thread(target=vincular, args=(chave,), daemon=True).start()
    if recebida is None and tip.get("tipo") == "jogador":  # jogador questionável/fora: avisa na hora
        threading.Thread(target=avisar_lesao, args=(chave,), daemon=True).start()


# apelidos de jogador que os tipsters usam (03/11: "Wemby" não achava "Victor Wembanyama" no box score)
APELIDOS_JOGADOR = {"wemby": "Victor Wembanyama", "sga": "Shai Gilgeous-Alexander", "kat": "Karl-Anthony Towns",
                    "ad": "Anthony Davis", "jjj": "Jaren Jackson Jr.", "giannis": "Giannis Antetokounmpo"}


def _mesmo_nome(a, b):
    """'Zion' = 'Zion Williamson'; 'Holiday' = 'Jrue Holiday'; nomes completos têm que bater.
    'Larry Nance' = 'Larry Nance Jr.' (Jr./Sr./II/III/IV no fim não contam)."""
    a, b = APELIDOS_JOGADOR.get(_norm(a), a), APELIDOS_JOGADOR.get(_norm(b), b)
    sufixo = {"jr", "sr", "ii", "iii", "iv"}
    pa = [x for x in _norm(a).split() if x not in sufixo] or _norm(a).split()
    pb = [x for x in _norm(b).split() if x not in sufixo] or _norm(b).split()
    if not pa or not pb:
        return False
    if len(pa) == 1 or len(pb) == 1:
        curto, longo = (pa, pb) if len(pa) == 1 else (pb, pa)
        return curto[0] in (longo[0], longo[-1])
    return pa[-1] == pb[-1] and pa[0][0] == pb[0][0]


def _sobrenome_parecido(a, b):
    """Só um sobrenome escrito e ele começa com o sobrenome do outro (ou o contrário): 'Camarada' ~ 'Toumani Camara'.
    Só usado junto com outra prova (mesmo jogo / único no box score)."""
    pa, pb = _norm(a).split(), _norm(b).split()
    if not pa or not pb or (len(pa) != 1 and len(pb) != 1):
        return False
    x, y = pa[-1], pb[-1]
    curto, longo = sorted((x, y), key=len)
    return len(curto) >= 5 and longo.startswith(curto) and len(longo) - len(curto) <= 3


def _na_janela_repetida(o, rec, so_antes=False):
    """Tip "o" conta para aposta repetida: mandada até 24 h antes (ou depois, se so_antes=False) — ou ainda ABERTA e
    mandada até 7 dias antes (05/11: Mark Andrews do Oca era de 03/11, jogo NFL de 05/11, e o 2% não ganhou o aviso)."""
    dt = (rec - datetime.fromisoformat(o["recebida"])).total_seconds()
    if (0 <= dt < 24 * 3600) if so_antes else (abs(dt) < 24 * 3600):
        return True
    return 0 <= dt < 7 * 86400 and o.get("status") == "aberta"


def _mesma_aposta(a, b):
    """Mesma aposta, na mesma linha, no mesmo jogo (tipsters diferentes, casas/odds podem ser diferentes)."""
    if a.get("tipo") != b.get("tipo") or a.get("lado") != b.get("lado") or a.get("periodo", "ft") != b.get("periodo", "ft") \
            or a.get("set") != b.get("set") or a.get("quarto") != b.get("quarto"):  # 10/12: 1º set ≠ jogo
        return False
    if a.get("tipo") == "combo":  # combo só é o mesmo com as mesmas pernas
        pernas = lambda x: sorted(json.dumps({k: (_norm(v) if k in ("jogador", "time") else v) for k, v in p.items()
                                              if k != "times"}, sort_keys=True) for p in x.get("pernas") or [])
        return pernas(a) == pernas(b)
    if (a.get("linha") is None) != (b.get("linha") is None) or (a.get("linha") is not None and abs(a["linha"] - b["linha"]) > 0.001):
        return False
    # prop de jogador com o NOME COMPLETO igual: é a mesma aposta mesmo com os times diferentes (06/11 2%:9020#2 Evan
    # Mobley ficou com o jogo da outra perna da múltipla e não avisou repetida — o jogador só joga um jogo no dia)
    # (06/11 Lemos 9167 "Mobley" com o link de OUTRO jogo: só o sobrenome basta — melhor um aviso a mais que um a menos)
    nome_cheio = a["tipo"] == "jogador" and a.get("stat") == b.get("stat") and \
        _mesmo_nome(a.get("jogador") or "", b.get("jogador") or "")
    if a.get("times") and b.get("times") and len(a["times"]) == 2 and len(b["times"]) == 2 and not nome_cheio:
        if _nota_times(a, b["times"][0], b["times"][1]) < 0.8:
            return False
    if a["tipo"] == "jogador":
        # no MESMO jogo (times dos dois batendo), "Camarada" (apelido/erro do tipster) = "Toumani Camara"
        mesmo_jogo = bool(a.get("times") and b.get("times") and len(a["times"]) == 2 and len(b["times"]) == 2)
        return a.get("stat") == b.get("stat") and (_mesmo_nome(a.get("jogador") or "", b.get("jogador") or "") or
                                                  (mesmo_jogo and _sobrenome_parecido(a.get("jogador") or "", b.get("jogador") or "")))
    if not (a.get("times") and b.get("times")):
        return False
    if a["tipo"] in ("escanteios", "cartoes") and bool(a.get("time")) != bool(b.get("time")):
        return False  # escanteios do time ≠ escanteios do jogo
    if a["tipo"] in ("vencedor", "time_total") or a["tipo"].startswith("handicap") or a.get("time"):
        if _parecido(a.get("time") or "", b.get("time") or "") < 0.8:
            return False
        if a["tipo"].startswith("handicap") and a.get("handicap") != b.get("handicap"):
            return False
    if a["tipo"] == "ambas" and a.get("sim", True) != b.get("sim", True):
        return False
    return True


CASAS_ALT = r"(99play|99|stake|cloudbet|shuffle|fairpari|dbbet|db-bet|melbet|polymarket|poly|kalshi|1win|granawin|betano|bet365|velvetspin|copawin|gurubets)"
NOME_CASA = {"99": "99play", "99play": "99play", "poly": "Polymarket", "polymarket": "Polymarket", "db-bet": "Dbbet",
             "dbbet": "Dbbet", "1win": "1win", "bet365": "Bet365", "copawin": "CopaWin"}


def _alternativas(texto):
    """Outras casas citadas na tip: "🔁 Alt: Stake @1,98 (1,1u) | Fairpari @3,90 (2,05u)" (Lucxs) /
    "Stake @2.06 0,67u" e "99 @2.15 1,3u" (Lemos). A casa principal (a do 1º link/nome) fica de fora."""
    t = texto or ""
    principal = (_casa_da_tip(t) or "").lower()
    saida = []
    # (2%: "ou stake 0.75% @1.71" — as unidades antes da odd)
    for m in re.finditer(CASAS_ALT + r"\s*(?:(\d+(?:[.,]\d+)?)\s*[u%]\s*)?@\s*(\d+[.,]\d+)\s*\(?\s*(\d+(?:[.,]\d+)?)?", t, re.I):
        chave = m.group(1).lower()
        nome = NOME_CASA.get(chave, m.group(1).title())
        if nome.lower() == principal and not re.search(r"\balt\b", t[:m.start()], re.I):
            continue
        u = m.group(2) or m.group(4)
        if not any(a["casa"] == nome for a in saida):
            saida.append({"casa": nome, "odd": _num(m.group(3)), "unidades": _num(u) if u else None})
    return saida


def _alternativas_lista(texto, principal=None, odd=None):
    """12/12 (Lucxs Props): linhas "🔁 Mesma odd (clones): BC.Game @3,6 | link · Rainbet @3,6 | link" e
    "🔁 Alt: Cloudbet @3,49 (1,35u) | link" com QUALQUER casa (o _alternativas só conhece algumas). Do texto inteiro (o
    'texto' guardado na tip é cortado em 600 letras).
    13/12: clones SEM odd ("Mesma odd (clones): Roobet | link · BC.Game | link") = a odd da entrada (odd); "FroggyBet
    (Betou, 99Play) @2,3 (3,3u)" = as 3 casas com essa odd."""
    saida = []

    def poe(nome, o, u):
        nome = nome.strip(" .-")
        nome = NOME_CASA.get(nome.lower(), nome)
        if not nome or re.fullmatch(r"[\d.,]+\s*u|\d+", nome, re.I) or not re.search(r"[A-Za-z]", nome) or o is None:
            return
        if principal and _norm_casa(nome) == _norm_casa(principal):
            return
        if not any(_norm_casa(a["casa"]) == _norm_casa(nome) for a in saida):
            saida.append({"casa": nome, "odd": o, "unidades": u})

    for linha in (texto or "").splitlines():
        if not re.search(r"🔁|\balt\s*:|clones?\)?\s*:", linha, re.I) or re.search(r"alternativa adicionada", linha, re.I):
            continue
        clones = bool(re.search(r"mesma odd|clones?\)?\s*:", linha, re.I))
        limpa = re.sub(r"https?://\S+", " | ", linha)
        limpa = re.sub(r"🔁|\b(?:mesma odd\s*\(clones?\)|alt)\s*:", " | ", limpa, flags=re.I)
        for pedaco in re.split(r"\s*[|·•]\s*", limpa):
            pedaco = pedaco.strip()
            if not pedaco:
                continue
            m = re.fullmatch(r"([A-Za-z0-9][\w.\- ]{0,24}?)\s*(?:\(([^)@]{1,60})\))?\s*(?:@\s*(\d+(?:[.,]\d+)?))?"
                             r"\s*(?:\(\s*(\d+(?:[.,]\d+)?)\s*u\b[^)]{0,60}\))?", pedaco)  # 16/12: "(2,15u, com substituição)"
            if not m or not (m.group(3) or clones) or not m.group(3) and not re.match(r"[A-Z0-9]", m.group(1)):
                continue
            o = _num(m.group(3)) if m.group(3) else odd
            u = _num(m.group(4)) if m.group(4) else None
            for nome in [m.group(1)] + (re.split(r"\s*[,/]\s*", m.group(2)) if m.group(2) else []):
                poe(nome, o, u)
    return saida


def _norm_casa(c):
    return re.sub(r"[^a-z0-9]", "", str(c or "").lower())


def _registrar_alternativa(tipster, msg_id, texto, recebida=None):
    """'🔁 Alternativa adicionada à entrada acima: Shuffle @1,89 (0,75u)' -> anexa a casa à tip original do mesmo tipster."""
    m = re.search(r"alternativa adicionada[^:]*:\s*([\w-]+)\s*@\s*(\d+[.,]\d+)\s*\(?\s*(\d+(?:[.,]\d+)?)?", texto or "", re.I)
    if not m:
        return
    linhas = (texto or "").splitlines()
    corpo = "\n".join(linhas[1:]) if linhas else ""
    tip = entender(corpo)
    if not tip.get("tipo"):
        return
    rec = datetime.fromisoformat(recebida) if recebida else datetime.now(timezone.utc)
    alt = {"casa": NOME_CASA.get(m.group(1).lower(), m.group(1).title()), "odd": _num(m.group(2)),
           "unidades": _num(m.group(3)) if m.group(3) else None, "hora": rec.astimezone(BRT).strftime("%H:%M")}
    with cupula._trava:
        d = _ler()
        for o in sorted(d["tips"].values(), key=lambda o: o["recebida"], reverse=True):
            if o["tipster"] == tipster and 0 <= (rec - datetime.fromisoformat(o["recebida"])).total_seconds() < 24 * 3600 \
                    and _mesma_aposta(o, tip):
                alts = o.get("alternativas") or []
                if not any(a["casa"].lower() == alt["casa"].lower() for a in alts):
                    alts.append(alt)
                    o["alternativas"] = alts
                    _gravar(d)
                    log.info(f"Resultados: alternativa {alt['casa']} @{alt['odd']} anexada a {tipster}:{o['msg_id']}")
                return


def possiveis_repetidas(tipster, texto, ocr, recebida=None):
    """Tip que o bot NÃO conseguiu ler: as tips abertas de OUTROS tipsters (últimas 36 h) cujo jogador ou os dois times
    aparecem no texto/print. Vai no aviso de "não lida" para não pegar aposta repetida sem saber (05/11: 2% 8483
    Wiggins/Portis = Lucxs, e ninguém avisou porque o print não foi lido)."""
    bruto = _norm(f"{texto or ''} {ocr or ''}")
    if not bruto.strip():
        return []
    try:
        rec = datetime.fromisoformat(recebida) if recebida else datetime.now(timezone.utc)
    except ValueError:
        rec = datetime.now(timezone.utc)
    achadas = []
    for chave, o in _ler()["tips"].items():
        if o.get("tipster") == tipster or o.get("status") != "aberta":
            continue
        try:
            if abs((rec - datetime.fromisoformat(o["recebida"])).total_seconds()) > 36 * 3600:
                continue
        except (KeyError, ValueError):
            continue
        pernas = o.get("pernas") or [o]
        bate, nota = False, 0
        for p in pernas:
            if p.get("jogador"):
                partes = [x for x in _norm(p["jogador"]).split() if len(x) >= 4]
                bate = bool(partes) and all(re.search(rf"\b{re.escape(x)}\b", bruto) for x in partes[-2:])
            elif p.get("times") or o.get("times"):
                ts = [_norm(_limpa_time(x)) for x in (p.get("times") or o.get("times") or [])]
                palavra = lambda x: max((w for w in x.split() if len(w) >= 4), key=len, default="")
                bate = len(ts) == 2 and all(palavra(x) and re.search(rf"\b{re.escape(palavra(x))}\b", bruto) for x in ts)
            if bate:
                # mesma linha escrita no print/texto ("3.5" / "3,5") e aposta simples primeiro
                if p.get("linha") is not None:
                    num = re.escape(f"{p['linha']:g}").replace(r"\.", "[.,]")
                    if re.search(r"(?<![\d.,])" + num + r"(?!\d)", bruto):
                        nota += 2
                nota += 0 if o.get("pernas") else 1
                break
        if bate:
            hora = datetime.fromisoformat(o["recebida"]).astimezone(BRT).strftime("%H:%M")
            achadas.append((nota, f"{o['tipster']} às {hora}: {descricao(o)}"))
    achadas.sort(key=lambda x: -x[0])
    return [x for _, x in achadas[:5]]


AVISOS_REPETICAO_GRUPO = False  # 20/12: manter detecção interna sem avisos no grupo


def repetida_texto(tipster, msg_id):
    """Para o aviso da Cloudbet no privado: "🔁 Aposta repetida — Lucxs às 15:55 (Stake @2.07)" ou "" se não é repetida."""
    if not AVISOS_REPETICAO_GRUPO:
        return ""
    d = _ler()
    t = d["tips"].get(f"{tipster}:{msg_id}")
    if not t:
        return ""
    rec = datetime.fromisoformat(t["recebida"])
    outras = [o for o in d["tips"].values() if o is not t and o["tipster"] != tipster
              and _na_janela_repetida(o, rec) and _mesma_aposta(o, t)]
    if not outras:
        return ""
    partes = []
    for o in sorted(outras, key=lambda o: o["recebida"]):
        hora = datetime.fromisoformat(o["recebida"]).astimezone(BRT).strftime("%H:%M")
        casa = " ".join(x for x in (o.get("casa") or "", f"@{o['odd']:g}" if o.get("odd") else "") if x)
        unid = f", aposta feita com {o['unidades']:g}u" if o.get("unidades") is not None else ""
        partes.append(f"{o['tipster']} às {hora}" + (f" ({casa}{unid})" if casa else (f" ({unid[2:]})" if unid else "")))
    return "🔁 <b>Aposta repetida</b> — também mandada por: " + "; ".join(partes)


# ---------------- Lesões (ESPN): jogador da tip questionável / fora -> aviso no tópico na hora ----------------
LIGA_LESAO = {"basketball": "basketball/nba", "hockey": "hockey/nhl", "football": "football/nfl"}
STATUS_LESAO = {"out": "🚫 FORA DO JOGO", "injured reserve": "🚫 FORA (lista de lesionados)", "suspension": "🚫 SUSPENSO",
                "doubtful": "⚠️ DUVIDOSO", "questionable": "⚠️ QUESTIONÁVEL", "day-to-day": "⚠️ DIA A DIA (pode não jogar)"}


_CBS_LIGA = {"basketball/nba": "nba", "football/nfl": "nfl", "hockey/nhl": "nhl"}


def _lesoes_cbs(liga):
    """25/12 (dono): a ESPN dá 403 ao servidor desde a mudança (16/11) -> lista de lesões da CBS Sports (página pública),
    no MESMO formato da ESPN: [{displayName: time, injuries: [{athlete:{displayName}, status, date, shortComment}]}].
    Status: "Expected to be out ..."/"Out ..." = Out; "Game Time Decision" = Questionable; Doubtful/Probable como vierem."""
    sig = _CBS_LIGA.get(liga)
    if not sig:
        return []
    chave = ("cbs", sig)
    agora = datetime.now().timestamp()
    if chave in _cache and agora - _cache[chave][0] < 300:
        return _cache[chave][1]
    r = _sessao().get(f"https://www.cbssports.com/{sig}/injuries/", timeout=25,
                      headers={"User-Agent": H365["User-Agent"]})
    r.raise_for_status()
    out = []
    ano = datetime.now(BRT).year
    for bloco in r.text.split('data-component="tableDefault"')[1:]:
        mt = re.search(r'class="TeamName"><a href="/' + sig + r'/teams/[A-Z]+/([a-z0-9-]+)/"', bloco)
        if not mt:
            continue
        time_nome = " ".join(w.upper() if len(w) <= 2 and w != "of" else w.capitalize() for w in mt.group(1).split("-"))
        les = []
        for tr in re.findall(r'<tr class="TableBase-bodyTr">(.*?)</tr>', bloco, re.S):
            nome = re.search(r'CellPlayerName--long"><span[^>]*><a [^>]*>([^<]+)</a>', tr)
            tds = [" ".join(re.sub(r"<[^>]+>", " ", x).split()) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if not nome or len(tds) < 5:
                continue
            txt = html.unescape(tds[-1])
            st = ("Out" if re.search(r"\bout\b", txt, re.I) else "Questionable" if re.search(r"game time|questionable", txt, re.I)
                  else "Doubtful" if re.search(r"doubtful", txt, re.I) else "Day-To-Day" if re.search(r"probable|day", txt, re.I) else "")
            mu = re.search(r"out until at least ([A-Z][a-z]{2}) (\d{1,2})", txt)
            if st == "Out" and mu:   # "fora até pelo menos 24/12" e hoje já é 25/12: pode voltar hoje -> não é certeza
                try:
                    ate = datetime.strptime(f"{mu.group(1)} {mu.group(2)} {ano}", "%b %d %Y").date()
                    hoje = datetime.now(BRT).date()
                    if ate < hoje and (hoje - ate).days < 200:
                        st = "Day-To-Day"
                except ValueError:
                    pass
            quando = None
            md = re.search(r"([A-Z][a-z]{2}) (\d{1,2})$", tds[2])
            if md:
                try:
                    d = datetime.strptime(f"{md.group(1)} {md.group(2)} {ano}", "%b %d %Y")
                    if d.date() > datetime.now(BRT).date() + timedelta(days=1):
                        d = d.replace(year=ano - 1)
                    quando = d.replace(hour=12).isoformat() + "Z"
                except ValueError:
                    pass
            les.append({"athlete": {"displayName": html.unescape(nome.group(1).strip())}, "status": st,
                        "date": quando, "shortComment": f"{html.unescape(tds[3])}: {txt} (CBS Sports)"})
        out.append({"displayName": time_nome, "injuries": les})
    _cache[chave] = (agora, out)
    return out


def _lista_lesoes(liga, validade=600):
    """Lista de lesões no formato da ESPN: ESPN; se ela recusar (403 no servidor), a da CBS Sports."""
    try:
        return _get(f"{ESPN}/{liga}/injuries", None, validade=validade).get("injuries") or []
    except Exception:
        return _lesoes_cbs(liga)


def _lesao(jogador, times, esporte):
    """(status em português, data, comentário) se o jogador está na lista de lesões da ESPN; None se não está/sem certeza."""
    liga = LIGA_LESAO.get(esporte or "basketball")
    if not liga or not jogador:
        return None
    lista = _lista_lesoes(liga, 600)
    achados = []
    for time in lista:
        for i in time.get("injuries") or []:
            nome = (i.get("athlete") or {}).get("displayName") or ""
            if _mesmo_nome(jogador, nome):
                achados.append((time.get("displayName") or "", nome, i))
    if times and len(times) == 2:  # o jogador tem que ser de um dos times do jogo (nome igual em outro time não conta)
        achados = [a for a in achados if any(_parecido(x, a[0]) >= 0.6 or _ultimo(x) == _ultimo(a[0]) or
                                             _norm(x) in _norm(a[0]) for x in times)]
    if len({a[1] for a in achados}) != 1:
        return None
    _, nome, i = achados[0]
    status = STATUS_LESAO.get((i.get("status") or "").lower())
    if not status:
        return None
    quando = ""
    if i.get("date"):
        quando = datetime.fromisoformat(i["date"].replace("Z", "+00:00")).astimezone(BRT).strftime("%d/%m %H:%M")
    return nome, status, quando, (i.get("shortComment") or "").strip()


AVISO_LESAO = False  # 09/11: o usuário pediu para tirar os avisos "jogador fora/questionável" de todos os tópicos


def avisar_lesao(chave):
    """Tip de jogador (ou múltipla com jogador) que acabou de chegar: se algum jogador está questionável/fora na ESPN,
    responde a tip no tópico."""
    if not AVISO_LESAO:
        return
    import html
    t = _ler()["tips"].get(chave)
    if not t:
        return
    pernas = [t] if t.get("tipo") == "jogador" else [dict(p, times=p.get("times") or t.get("times"), esporte=p.get("esporte") or t.get("esporte"))
                                                   for p in t.get("pernas") or [] if p.get("tipo") == "jogador"]
    import lesoes
    ini = (t.get("vinculo") or {}).get("inicio")  # dia do jogo nos EUA ("listed out Saturday" = jogo de sábado)
    dia = datetime.fromisoformat(ini).astimezone(timezone(timedelta(hours=-5))).strftime("%A") if ini else None
    antes = t.get("lesao_avisada") or ""
    linhas, marcas, liberados = [], [], 0
    for p in pernas:
        try:
            r = _lesao(p.get("jogador"), p.get("times"), p.get("esporte"))
        except Exception as ex:
            log.error(f"lesões ESPN: {ex}")
            r = None
        # canais @NBAInjuries e @nba_injurynews: só com nome completo (sobrenome sozinho pode ser outro)
        c = lesoes.status_canal(_mesmo_nome, p["jogador"], p.get("times"), dia) \
            if (p.get("esporte") or "basketball") == "basketball" and len((p.get("jogador") or "").split()) >= 2 else None
        if c and c[1] in ("probable", "disponivel", "titular"):
            # o canal é do dia e mais novo que a ESPN: liberado. Só fala se já tinha avisado esse jogador
            nome = c[0]
            marcas.append(f"{_norm(nome)}=ok")
            if any(_mesmo_nome(m.split("=")[0], nome) for m in antes.split("|") if "=" in m and not m.endswith("=ok")):
                st = {"titular": "✅ TITULAR CONFIRMADO", "probable": "✅ PROVÁVEL (deve jogar)"}.get(c[1], "✅ LIBERADO para jogar")
                linhas.append(f"<b>{html.escape(nome)}</b>: {st} ({c[3]})")
                liberados += 1
            continue
        if not r and not c:
            continue
        nome = (r or c)[0]
        # curto (pedido do usuário): uma situação só (a do canal, que é a do dia; senão a da ESPN) + as fontes
        status = STATUS_LESAO.get(c[1], c[1]) if c else r[1]
        fontes = " e ".join(f for f, ok in ((c and c[3], c), ("ESPN", r)) if ok)
        linhas.append(f"<b>{html.escape(nome)}</b>: {status} ({fontes})")
        marcas.append(f"{_norm(nome)}={c[1] if c else ''}/{r[1] if r else ''}")
    if not linhas:
        if marcas and antes and "|".join(marcas) != antes and all(m.endswith("=ok") for m in marcas):
            with cupula._trava:
                d = _ler()
                if chave in d["tips"]:
                    d["tips"][chave]["lesao_avisada"] = "|".join(marcas)
                    _gravar(d)
        return
    marca = "|".join(marcas)
    with cupula._trava:  # já avisou com essa mesma situação: não repete (só avisa de novo se mudar)
        d = _ler()
        if chave not in d["tips"] or d["tips"][chave].get("lesao_avisada") == marca:
            return
        d["tips"][chave]["lesao_avisada"] = marca
        _gravar(d)
    tipster, msg_id = t["tipster"], t["msg_id"]
    if "#" in str(msg_id):
        msg_id = int(str(msg_id).split("#")[0])
    cab = "✅ <b>Atualização — jogador liberado</b>" if liberados == len(linhas) else "🚑 <b>Atenção — jogador questionável/fora</b>"
    texto = (f"{cab}: {html.escape(descricao(t))}\n" + "\n".join(linhas))
    topico = next((tid for tid, nome in cupula.TOPICOS.items() if nome == tipster), None)
    dados = {"chat_id": cupula.GRUPO, "parse_mode": "HTML", "disable_web_page_preview": True, "text": texto,
             "reply_parameters": {"message_id": msg_id, "allow_sending_without_reply": True}}
    if topico:
        dados["message_thread_id"] = topico
    try:
        enviada = cupula._api("sendMessage", **dados)
        if (enviada.get("reply_to_message") or {}).get("message_id") != msg_id:
            # tip postada por outro bot: o bot não consegue responder -> vai pela conta, como resposta à tip
            if pela_conta := cupula.responder_no_grupo(msg_id, texto):
                try:
                    cupula._api("deleteMessage", chat_id=cupula.GRUPO, message_id=enviada["message_id"])
                except Exception:
                    pass
                enviada = {"message_id": pela_conta}
        with cupula._trava:  # guarda o nº do aviso (para editar/apagar depois)
            d = _ler()
            if chave in d["tips"]:
                d["tips"][chave]["msg_lesao"] = enviada.get("message_id")
                _gravar(d)
        log.info(f"Resultados: aviso de lesão em {chave}: {len(linhas)} jogador(es)")
    except Exception as ex:
        log.error(f"aviso de lesão {chave}: {ex}")


def checar_lesoes_abertas():
    """Notícia/relatório novo de lesão: confere as tips de jogador abertas de HOJE com jogo ainda não começado."""
    agora = datetime.now(timezone.utc)
    hoje = agora.astimezone(BRT).date()
    for chave, t in list(_ler()["tips"].items()):
        if t["status"] != "aberta" or datetime.fromisoformat(t["recebida"]).astimezone(BRT).date() != hoje:
            continue
        if t.get("tipo") != "jogador" and not any(p.get("tipo") == "jogador" for p in t.get("pernas") or []):
            continue
        ini = (t.get("vinculo") or {}).get("inicio")
        if ini and datetime.fromisoformat(ini).astimezone(timezone.utc) <= agora:
            continue  # jogo já começou
        avisar_lesao(chave)


def _call(texto):
    """Nº da call do Oca ("CALL #66") ou None."""
    m = re.search(r"\bCALL\s*#\s*(\d+)", texto or "", re.I)
    return int(m.group(1)) if m else None


def _cabecalho_repetida(tipster, msg_id):
    """'🔁 Aposta repetida: Darius Garland – Assistências Under 7.5 (Timberwolves x Clippers)\n' — diz QUAL é a aposta."""
    import html
    t = _ler()["tips"].get(f"{tipster}:{msg_id}") or {}
    aposta = descricao(t) if t.get("tipo") else ""
    jogo = " x ".join(t.get("times") or [])
    return ("🔁 <b>Aposta repetida</b>" + (f": <b>{html.escape(aposta)}</b>" if aposta else "")
            + (f" ({html.escape(jogo)})" if jogo else "") + "\n")


STATS_CLOUDBET = ["Total de pontos", "Total de rebotes", "Total de assistências", "Total de arremessos de 3 pontos convertidos",
                  "Total de recepções", "Total de jardas de recepção", "Total de roubos de bola", "Total de tocos",
                  # combinados (04/11 2%:7511 "Total de pontos + assistências" virou "Total de assistências")
                  "Total de pontos + assistências", "Total de pontos + rebotes", "Total de pontos + rebotes + assistências",
                  "Total de assistências + rebotes", "Total de rebotes + assistências"]


def _varias_cloudbet(texto, ocr):
    """2%: legenda "1.5% 2.00% 1.25%" + print da Cloudbet com 3 apostas ("U 2.5 2.35 | Jase Richardson - Total de rebotes |
    ... | U 1.5 1.97 | Franz Wagner - Total de arremessos de 3 pontos convertidos | ... | 03.5 2.25 | Jordan Walsh - ...").
    None = não é esse caso (1 unidade só); [] = várias, mas sem casar uma a uma; senão [(texto da aposta, unidades, odd)]."""
    # (sem o cabeçalho do encaminhamento "📍 2% - Alts · ver original / 👤 2%": o "2%" ali é o nome, não unidade)
    sem_cab = "\n".join(l for l in (texto or "").splitlines() if not l.lstrip().startswith(("📍", "👤")))
    principal = re.split(r"\bou stake\b|\balt\b|\bstake\b", re.sub(r"https?://\S+", " ", sem_cab), flags=re.I)[0]
    # "0.25% - Tripla @10": a múltipla de todas as apostas do print, não mais uma simples (02/11: 4 unidades x 3 apostas
    # e nada foi registrado)
    multipla = None
    # (sem a odd — "0.25% - Múltipla", 02/11 2%:5765 — a odd é o produto das seleções)
    if m := re.search(r"(?<![\d.,@])(\d+(?:[.,]\d+)?)\s*%\s*[-–—]?\s*(?:dupla|tripla|qu[aá]drupla|m[uú]ltipla|mult\b\.?)(?:\s*@\s*(\d+(?:[.,]\d+)?))?",
                      principal, re.I):
        multipla = (_num(m.group(1)), _num(m.group(2)) if m.group(2) else None)
        principal = principal[:m.start()] + principal[m.end():]
    # "0.25% - @9.29" sem a palavra (16/11 2%:15718: 3 simples + a múltipla delas; nada foi registrado)
    elif m := re.search(r"(?<![\d.,@])(\d+(?:[.,]\d+)?)\s*%\s*[-–—]?\s*@\s*(\d+(?:[.,]\d+)?)", principal):
        multipla = (_num(m.group(1)), _num(m.group(2)))
        principal = principal[:m.start()] + principal[m.end():]
    # as unidades JUNTAS, uma atrás da outra ("1.5% 2.00% 1.25%"); "Stake @1.95 / 1.25%" é alternativa, não conta
    seq = re.search(r"(?<![\d.,@])((?:\d+(?:[.,]\d+)?\s*%\s+){1,5}\d+(?:[.,]\d+)?\s*%)", principal)
    if not seq:
        return None
    unidades = [_num(x) for x in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", seq.group(1))]
    # (o OCR lê "Hornets" como "Homets": o jogo não era achado — 02/11, 2%:5633)
    ocr = re.sub(r"\bHomets\b", "Hornets", ocr)
    # cada aposta é do jogo escrito LOGO ACIMA dela (02/11 2%:5825: 4 apostas de 3 jogos ficaram todas em DEN x POR)
    jogos = [(j.start(), j.group(1), j.group(2)) for j in re.finditer(
        r"([A-Z]{2,3} ?[A-Z0-9][\w.'-]+(?: [A-Z][\w.'-]+)?) v ([A-Z]{2,3} [A-Z0-9][\w.'-]+(?: [A-Z][\w.'-]+)?)", ocr)]
    vistos, sels = set(), []
    # tela "2 Confrontos" da Cloudbet (16/11 2%:15722/15751): "U3.5 @ 1.98" / "U3.5 O 1.98" (o @ lido como O) e o mercado
    # ANTES do nome ("Total de assistências + rebotes de Mitchell, Davion") -> o formato de sempre
    ocr = re.sub(r"(?<![\w.,])([OU0])\s?(\d+[.,]5)\s*(?:@|\(?O|©)\s*(\d{1,2}[.,]\d{2})(?!\d)", r"\1\2 \3", ocr)
    ocr = re.sub(r"\|\s*(Total\s+de\s+[^|]+?)\s+de\s+([A-Z][\w.'-]+(?: [A-Z][\w.'-]+)?,\s*[A-Z][\w.'-]+)\s*(?=\||$)",
                 r"| \2 - \1 ", ocr)
    # (09/11 2% 11850: "| 06.5 | 2.20 | Jefferson, Justin - ..." com barra entre a linha e a odd; "Totalderecepcées")
    for m in re.finditer(r"(?:^|\|)\s*([OU0])?\s*\|?\s*0?(\d+[.,]5|\d{1,2}5(?=\s))\s*\|?\s+(\d{1,2}[.,]\d{2}|[1-9]\d{2}(?=\s*\|))\s*\|\s*([A-Z][\w.'-]+(?:,? [A-Z][\w.'-]+){1,3})"
                         r"\s+-\s+(Total\s*de\s*[^|]+?)\s*(?:\bf\w?\b|\||$)", ocr):
        lado, linha, odd, nome, stat = m.groups()
        if not re.search(r"[.,]", linha):  # o OCR comeu o ponto: "025 1.88" = O 2.5 (a linha da prop sempre termina em .5)
            linha = f"{linha[:-1]}.5"
        if re.fullmatch(r"\d{3}", odd):  # o OCR comeu o ponto da odd: "04.5 213" = O 4.5 @2.13 (05/11 2%:8153)
            odd = f"{odd[0]}.{odd[1:]}"
        nome = re.sub(r"^([^,]+),\s*(.+)$", r"\2 \1", nome)  # Cloudbet: "Mitchell, Donovan" -> "Donovan Mitchell"
        if nome in vistos:
            continue  # o OCR repete o print
        vistos.add(nome)
        if not lado:
            return []
        # o OCR estraga o mercado ("Total de assisiindas $F", "Total de botes"): o nome da Cloudbet mais parecido
        limpo = " ".join(re.findall(r"[A-Za-zÀ-ú]{2,}|\b3\b", stat))
        certo = difflib.get_close_matches(_norm(limpo), [_norm(s) for s in STATS_CLOUDBET], n=1, cutoff=0.75)
        if certo:
            stat = next(s for s in STATS_CLOUDBET if _norm(s) == certo[0])
        if stat.count("+") != len(re.findall(r"\+|\b(?:mais|e)\s+(?=pontos|rebotes|assist)", m.group(5))):
            return []  # mercado combinado lido pela metade (ou o contrário): não registra (sem chute)
        jogo = next(((a, b) for pos, a, b in reversed(jogos) if pos < m.start()), None)
        texto_sel = f"{nome} - {stat} {'mais' if lado in 'O0' else 'menos'} de {linha}" + (f" · {jogo[0]} x {jogo[1]}" if jogo else "")
        if entender(texto_sel, "").get("tipo") != "jogador":
            return []  # alguma aposta não entendida como prop de jogador: não registra nenhuma (sem chute)
        sels.append((texto_sel, _num(odd)))
    if len(vistos) < 2:
        # o print tem UMA aposta: caminho normal. Mas a legenda com 2+ unidades ("2.00% 1.5%") diz que são 2+ apostas: o
        # leitor não achou as outras (05/11 2%:8153/8160 odd "213", 7608 Stake) -> não registra pela metade (vai p/ não lidas)
        return [] if len(unidades) >= 2 else None
    if len(sels) != len(unidades):
        return []
    if multipla and multipla[1] is None:
        multipla = (multipla[0], round(math.prod(o for _, o in sels), 2))
    # (+ ("multipla", unidades, odd) no fim, quando a legenda tem "0.25% - Tripla @10")
    return [(t, u, o) for (t, o), u in zip(sels, unidades)] + ([("multipla",) + multipla] if multipla else [])


REACAO_REGISTRO = "👾"  # pedido do usuário (31/10): marca silenciosa na tip = "o bot leu e está no painel"


def remarcar_recentes(minutos=20):
    """Ao ligar: põe de novo o 👾 nas tips registradas nos últimos minutos. A reação sai numa linha de execução própria e
    morria se o serviço reiniciasse logo depois de registrar (25/11 Lucxs 20380, Kel'el Ware, ficou sem 👾)."""
    import time
    limite = (datetime.now(timezone.utc) - timedelta(minutes=minutos)).isoformat()
    feitas = set()
    for t in list(_ler()["tips"].values()):
        base = str(t.get("msg_id", "")).split("#")[0]
        if (t.get("recebida") or "") < limite or not base.isdigit() or base in feitas or t.get("tipster") in SEM_POST:
            continue
        feitas.add(base)
        try:
            cupula._api("setMessageReaction", chat_id=cupula.GRUPO, message_id=int(base),
                        reaction=[{"type": "emoji", "emoji": REACAO_REGISTRO}])
        except Exception:
            pass
        time.sleep(0.2)


def _marcar_registrada(tipster, msg_id):
    """Reage 👾 na mensagem da tip (sem mensagem nova no grupo: não notifica os membros). Tip de outro bot (2%): o bot
    não enxerga a mensagem -> reage pela conta."""
    base = str(msg_id).split("#")[0]
    if not base.isdigit():
        return
    import threading

    def reagir():
        try:
            cupula._api("setMessageReaction", chat_id=cupula.GRUPO, message_id=int(base),
                        reaction=[{"type": "emoji", "emoji": REACAO_REGISTRO}])
        except Exception:
            topico = next((tid for tid, nome in cupula.TOPICOS.items() if nome == tipster), None)
            cupula.reagir_no_grupo(int(base), REACAO_REGISTRO, topico)  # só depois que o usuário ler
    threading.Thread(target=reagir, daemon=True).start()


def _avisar_repetida(tipster, msg_id, repetidas):
    """O @CupulaTips_Bot responde a tip no tópico: já foi enviada por outro tipster (com as casas alternativas)."""
    if not AVISOS_REPETICAO_GRUPO:
        return
    linhas = []
    for o in sorted(repetidas, key=lambda o: o["recebida"]):
        hora = datetime.fromisoformat(o["recebida"]).astimezone(BRT).strftime("%H:%M")
        principal = " ".join(x for x in (o.get("casa") or "", (f"@{o['odd']:g}" if o.get("odd") else "")) if x)
        alts = [f"{a['casa']} @{a['odd']:g}" + (f" ({a['hora']})" if a.get("hora") else "") for a in (o.get("alternativas") or [])]
        # a unidade que o outro tipster mandou: dá para ver se ainda "sobra" para completar a aposta
        unid = f" · aposta feita com <b>{o['unidades']:g}u</b>" if o.get("unidades") is not None else ""
        linhas.append(f"• <b>{o['tipster']}</b> às {hora}" + (f" — {principal}" if principal else "") + unid
                      + (f" · <b>alternativa:</b> {', '.join(alts)}" if alts else ""))
    topico = next((tid for tid, nome in cupula.TOPICOS.items() if nome == tipster), None)
    resp = int(str(msg_id).split("#")[0])  # bilhete com várias apostas ("5722#1"): responde a mensagem 5722 (02/11: dava 400)
    dados = {"chat_id": cupula.GRUPO, "parse_mode": "HTML", "disable_web_page_preview": True,
             "text": _cabecalho_repetida(tipster, msg_id) + "já enviada por:\n" + "\n".join(linhas),
             "reply_parameters": {"message_id": resp, "allow_sending_without_reply": True}}
    if topico:
        dados["message_thread_id"] = topico
    # 10/12 (dono): um "📌" por grupo que já mandou, que leva direto à tip (igual ao "📌 Ver a tip" dos resultados)
    botoes, vistos_ = [], set()
    for o in sorted(repetidas, key=lambda o: o["recebida"]):
        m_ = str(o.get("msg_id") or "").split("#")[0]
        if o.get("tipster") in vistos_ or not m_.isdigit() or int(m_) <= 0:
            continue
        vistos_.add(o.get("tipster"))
        botoes.append([{"text": f"📌 {o['tipster']}", "url": f"https://t.me/c/{str(abs(cupula.GRUPO))[3:]}/{m_}"}])
    if botoes:
        dados["reply_markup"] = {"inline_keyboard": botoes}
    try:
        enviada = cupula._api("sendMessage", **dados)
        if (enviada.get("reply_to_message") or {}).get("message_id") != resp:
            # a tip foi postada por OUTRO BOT (o "📍 2% - Alts"): o Telegram não deixa um bot responder mensagem de bot,
            # e o aviso ficou solto no tópico. Manda de novo pela conta do usuário, como RESPOSTA à tip (mesmo padrão)
            pela_conta = cupula.responder_no_grupo(resp, dados["text"])
            if pela_conta:
                try:
                    cupula._api("deleteMessage", chat_id=cupula.GRUPO, message_id=enviada["message_id"])
                except Exception:
                    pass
                enviada = {"message_id": pela_conta}
        with cupula._trava:  # guarda o nº da mensagem: dá para editar/apagar o aviso se a tip for corrigida depois
            d = _ler()
            if f"{tipster}:{msg_id}" in d["tips"]:
                d["tips"][f"{tipster}:{msg_id}"]["msg_repetida"] = enviada.get("message_id")
                _gravar(d)
        log.info(f"Resultados: {tipster}:{msg_id} é repetida de {[o['tipster'] for o in repetidas]}")
    except Exception as ex:
        log.error(f"Resultados: aviso de repetida falhou -> {ex}")


# ---------------- ESPN ----------------

_cache = {}
# aba "Ao vivo" do painel (09/11: o usuário pediu de 2 em 2 s): só nessa linha de execução o placar/estatística do jogo
# (summary da ESPN, jogo/estatística do 365scores) vale no máximo VIVO_VALIDADE s; as listas grandes seguem como estão
_VIVO = __import__("threading").local()
VIVO_VALIDADE = 2  # (16/11: era 3; máquina nova aguenta o painel ao vivo mais rápido)


def _get(url, params=None, validade=120):
    chave = (url, json.dumps(params, sort_keys=True))
    agora = datetime.now().timestamp()
    if getattr(_VIVO, "rapido", False) and ("/summary" in url or "/game/" in url):
        validade = min(validade, VIVO_VALIDADE)
        # várias tips do mesmo jogo ao mesmo tempo (buscas em paralelo): uma busca só, as outras esperam e usam o cache
        with _TRAVAS_LOCK:
            trava = _TRAVAS.setdefault(chave, __import__("threading").Lock())
        with trava:
            if chave in _cache and datetime.now().timestamp() - _cache[chave][0] < validade:
                return _cache[chave][1]
            return _get_rede(url, params, chave)
    if chave in _cache and agora - _cache[chave][0] < validade:
        return _cache[chave][1]
    return _get_rede(url, params, chave)


_TRAVAS, _TRAVAS_LOCK = {}, __import__("threading").Lock()


_SESSOES = __import__("threading").local()


def _sessao():
    """Conexão reaproveitada, UMA para o bot inteiro (28/11: o bot abria uma conexão HTTPS nova a cada busca e o "aperto de
    mão" da criptografia era o que mais gastava CPU no servidor; por linha de execução não bastava, elas duram pouco)."""
    global _SESSAO_GLOBAL
    if _SESSAO_GLOBAL is None:
        with _TRAVA_SESSAO:
            if _SESSAO_GLOBAL is None:
                s = requests.Session()
                s.mount("https://", requests.adapters.HTTPAdapter(pool_connections=30, pool_maxsize=60))
                _SESSAO_GLOBAL = s
    return _SESSAO_GLOBAL


_SESSAO_GLOBAL = None
_TRAVA_SESSAO = __import__("threading").Lock()


_BLOQUEADO = {}  # host -> até quando não tentar (site que nos bloqueou com 403/429)
BLOQUEIO_PAUSA = 600


def _get_rede(url, params, chave):
    agora = datetime.now().timestamp()
    # 03/12: a ESPN (Akamai) bloqueia o IP do servidor com 403 e o bot tentava de novo a cada busca — 82% da CPU do bot ia
    # em refazer conexão HTTPS só para levar 403 (servidor com carga 16 em 4 núcleos, atrasando tudo). Site que bloqueou:
    # 10 min sem tentar (aí testa de novo sozinho). NÃO contorna o bloqueio, só para de insistir.
    host = url.split("/")[2] if "://" in url else url
    if _BLOQUEADO.get(host, 0) > agora:
        raise requests.HTTPError(f"{host} bloqueado (403/429), pausa até {datetime.fromtimestamp(_BLOQUEADO[host]):%H:%M}")
    # 14/12 (dono liberou: "pode liberar o bot"): a API oficial da NHL recusa (429) quem se apresenta como "python-requests";
    # com o de navegador responde
    hd = {"User-Agent": H365["User-Agent"]} if host.endswith("nhle.com") else None
    r = _sessao().get(url, params=params, timeout=25, headers=hd)
    if r.status_code in (403, 429):
        # 365scores é a fonte principal de resultado: pausa curta (1 min); 429 (devagar) também; 403 dos outros: 10 min
        pausa = 60 if r.status_code == 429 or "365scores" in host else BLOQUEIO_PAUSA
        if _BLOQUEADO.get(host, 0) < agora:
            log.info(f"Resultados: {host} respondeu {r.status_code}: {pausa // 60} min sem tentar")
        _BLOQUEADO[host] = agora + pausa
    r.raise_for_status()
    dados = r.json()
    # 365scores às vezes dá "encerrado" (statusGroup 4) com placar -1 x -1 para jogo ATRASADO que nem começou (06/11
    # Hammarby x Elfsborg: RED e GREEN errados às 15:22, o jogo começou 15:40). Placar negativo = não acabou
    for g in ([dados.get("game")] if isinstance(dados, dict) and isinstance(dados.get("game"), dict) else []) + \
            (dados.get("games") or [] if isinstance(dados, dict) and isinstance(dados.get("games"), list) else []):
        if isinstance(g, dict) and g.get("statusGroup") == 4 and any(
                isinstance((g.get(c) or {}).get("score"), (int, float)) and (g.get(c) or {}).get("score") < 0
                for c in ("homeCompetitor", "awayCompetitor")):
            g["statusGroup"] = 1
            g["_placar_invalido"] = True
        # jogo INTERROMPIDO/suspenso (26/11 Besiktas x Beer Sheva) vem como "encerrado": não acabou, pode voltar -> espera
        if isinstance(g, dict) and g.get("statusGroup") == 4 and re.search(r"interromp|suspens|interrupt", g.get("statusText") or "", re.I):
            g["statusGroup"] = 1
    _cache[chave] = (agora, dados)
    return _cache[chave][1]


def _jogos(esporte, dia):
    saida = []
    for caminho in ESPORTES.get(esporte, []):
        try:
            params = {"dates": dia.strftime("%Y%m%d"), "limit": 400}
            for e in _get(f"{ESPN}/{caminho}/scoreboard", params).get("events", []):
                saida.append((caminho, e))
        except Exception:
            continue
    return saida


def _dias(tip):
    base = datetime.fromisoformat(tip["inicio"]) if tip.get("inicio") else \
        datetime.fromisoformat(tip["recebida"]).astimezone(timezone(timedelta(hours=-3))).replace(tzinfo=None)
    if tip.get("esporte") == "football" and not tip.get("inicio"):
        # NFL: tip de sexta para o jogo de domingo/segunda (o time só joga 1 vez por semana: 5 dias é seguro)
        return [base + timedelta(days=i) for i in (0, 1, 2, 3, 4, -1)]
    if tip.get("esporte") == "mma" and not tip.get("inicio"):
        return [base + timedelta(days=i) for i in (0, 1, 2, 3, 4, 5, 6, 7, -1)]
    return [base, base + timedelta(days=1), base - timedelta(days=1)]  # o dia da tip primeiro (ESPN usa a data dos EUA)


NHL_API = "https://api-web.nhle.com/v1"
NHL_STAT = {"G": "goals", "AST": "assists", "PTS": "points", "SOG": "sog", "SV": "saves", "BLK": "blockedShots"}


HOQUEI_365 = {"G": 1, "AST": 2, "PTS": 3, "SOG": 5, "SV": 8, "BLK": 17}


def _jogador_365_hoquei(tip):
    """Prop de hóquei pelo 365scores (escalação com números). O 365 omite o número que é zero (chutes, pontos...): quem
    jogou (tem tempo de gelo) e não tem o número = 0. Ao vivo só com folga de 1, como a NHL."""
    tipo = HOQUEI_365.get(tip.get("stat"))
    if tipo is None or tip.get("periodo", "ft") != "ft":
        return None
    g = _achar365(tip)
    if not g:
        return None
    g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=60)["game"]
    if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
        return 0, "jogo cancelado/adiado"
    if g.get("statusGroup") not in (3, 4):
        return None
    fim = g["statusGroup"] == 4
    achados = [m for m in g.get("members") or [] if any(_mesmo_nome(c, m.get(campo) or "")
               for c in [tip["jogador"], *(tip.get("candidatos") or [])] for campo in ("name", "shortName"))]
    if len({m["id"] for m in achados}) != 1:
        return ("conferir", f"jogador {tip['jogador']} não encontrado no 365scores") if fim else None
    jid, nome = achados[0]["id"], achados[0]["name"]
    linha = next((x for lado in ("homeCompetitor", "awayCompetitor")
                  for x in (g[lado].get("lineups") or {}).get("members") or [] if x.get("id") == jid), None)
    st = {x.get("type"): x.get("value") for x in (linha or {}).get("stats") or []}
    gelo = str(st.get(7) or st.get(11) or "")
    jogou = gelo not in ("", "0", "0:00", "00:00")
    if not jogou:
        return (0, f"{nome} não jogou (devolvida)") if fim else None
    if tipo == 3 and st.get(3) is None:
        valor = float(st.get(1) or 0) + float(st.get(2) or 0)
    else:
        valor = float(st.get(tipo) or 0)
    if not fim:   # 23/12 (dono: "pode marcar red assim que passar a linha"): sem folga; reconferir_ao_vivo() revisa no fim
        d = _cedo(tip["lado"], tip["linha"], valor)
        return (d, f"{valor:g} (ao vivo, 365scores)") if d is not None else None
    return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g} ({nome}, 365scores)"


def _jogador_nhl(tip):
    """Prop de jogador da NHL pela API oficial da liga (api-web.nhle.com): jogo pelo dia (horário do leste) e pelos times,
    jogador pelo nome completo do elenco do jogo (rosterSpots), número no boxscore. None = ainda não dá para decidir."""
    campo = NHL_STAT.get(tip.get("stat"))
    if not campo or tip.get("periodo", "ft") != "ft" or tip.get("quarto") or len(tip.get("times") or []) != 2:
        return None
    ini = (tip.get("vinculo") or {}).get("inicio") or tip.get("inicio")
    try:
        d = datetime.fromisoformat(str(ini))
    except (TypeError, ValueError):
        return None
    d = (d if d.tzinfo else d.replace(tzinfo=BRT)).astimezone(timezone(timedelta(hours=-5)))
    jogo = None
    for dia in (d.date(), d.date() - timedelta(days=1), d.date() + timedelta(days=1)):
        for g in _get(f"{NHL_API}/score/{dia.isoformat()}", validade=120).get("games") or []:
            nomes = [_norm((g.get(x) or {}).get("name", {}).get("default", "")) for x in ("homeTeam", "awayTeam")]
            if all(n and any(n in _norm(t) for t in tip["times"]) for n in nomes):
                jogo = g
                break
        if jogo:
            break
    if not jogo:
        return None
    estado = jogo.get("gameState")
    if estado in ("FUT", "PRE") or not estado:
        return None
    gid = jogo["id"]
    box = _get(f"{NHL_API}/gamecenter/{gid}/boxscore", validade=60)
    pbp = _get(f"{NHL_API}/gamecenter/{gid}/play-by-play", validade=300)
    nomes = {r["playerId"]: f"{r['firstName']['default']} {r['lastName']['default']}" for r in pbp.get("rosterSpots") or []}
    linhas = [x for lado in ("homeTeam", "awayTeam") for grupo in ("forwards", "defense", "goalies")
              for x in ((box.get("playerByGameStats") or {}).get(lado) or {}).get(grupo) or []]
    achou = []
    for nome in [tip["jogador"]] + [c for c in tip.get("candidatos") or [] if c != tip["jogador"]]:
        achou = [x for x in linhas if _norm(nomes.get(x["playerId"], "")) == _norm(nome)
                 or _parecido(nome, nomes.get(x["playerId"], "")) >= 0.9]
        if not achou and len(_norm(nome).split()) >= 2:  # mesmo sobrenome e mesma inicial, se for um só no jogo
            p = _norm(nome).split()
            achou = [x for x in linhas if (q := _norm(nomes.get(x["playerId"], "")).split()) and len(q) >= 2
                     and q[-1] == p[-1] and q[0][0] == p[0][0]]
        if len(achou) == 1:
            break
    if len(achou) != 1:
        return ("conferir", "jogador não encontrado no boxscore da NHL") if estado in ("FINAL", "OFF") else None
    x = achou[0]
    if campo not in x:
        return "conferir", f"estatística {tip['stat']} não disponível na NHL"
    valor = float(x.get(campo) or 0)
    txt = f"{valor:g} ({nomes.get(x['playerId'], tip['jogador'])}, NHL)"
    if estado in ("FINAL", "OFF"):
        if str(x.get("toi") or "00:00") in ("00:00", "0:00"):
            return 0, "jogador não jogou (devolvida)"
        return _liquidar(tip["lado"], tip["linha"], valor), txt
    # ao vivo: só o que já está decidido, com folga de 1 (a liga corrige número no meio do jogo, igual à ESPN)
    dec = _cedo(tip["lado"], tip["linha"], valor)   # 23/12 (dono): sem folga; reconferir_ao_vivo() revisa no fim
    return (dec, f"{valor:g} (ao vivo, NHL)") if dec is not None else None


def _achar_jogo(tip):
    """(caminho, evento, resumo) do jogo da tip; por times, ou procurando o jogador nos jogos do dia."""
    v = tip.get("vinculo") or {}
    if v.get("espn"):  # jogo já identificado quando a tip chegou
        caminho, eid = v["espn"]
        try:
            resumo = _get(f"{ESPN}/{caminho}/summary", {"event": eid}, validade=60)
            comp = resumo["header"]["competitions"][0]
            e = {"id": eid, "status": comp["status"], "competitions": [comp], "date": comp.get("date", ""),
                 "name": " x ".join(c["team"].get("displayName", "") for c in comp.get("competitors", []))}
            tip.setdefault("_jogo_inicio", datetime.fromisoformat(comp["date"].replace("Z", "+00:00")).astimezone(BRT)
                           .strftime("%d/%m %H:%M") if comp.get("date") else None)
            return caminho, e, resumo
        except Exception:
            pass
    return _achar_jogo_busca(tip)


def _achar_jogo_busca(tip):
    esportes = [tip["esporte"]] if tip.get("esporte") in ESPORTES else list(ESPORTES)
    # prop de jogador SEM o jogo e com nome completo: primeiro pelo TIME ATUAL do jogador na ESPN (nome completo igual).
    # Procurar o nome nos box scores de todos os jogos do dia achava homônimo: 17/11 Lemos 16281 "Scoot Henderson" virou
    # "Shelton Henderson" de Miami x Rider (universitário; mesmo sobrenome e mesma inicial) e deu green errado
    if not tip.get("times") and not tip.get("slug") and tip.get("tipo") == "jogador" and \
            len(_norm(tip.get("jogador") or "").split()) >= 2:
        achado = _jogo_pelo_time_do_jogador(tip, esportes)
        if achado[0]:
            return achado
    cands, vistos = [], set()
    for esporte in esportes:
        for dia in _dias(tip):
            for caminho, e in _jogos(esporte, dia):
                if e["id"] in vistos:
                    continue
                vistos.add(e["id"])
                try:
                    ini = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if not _na_janela(tip, ini):
                    continue  # nunca jogo que já passou há dias nem do mês que vem
                nomes = [c["team"].get("displayName", "") + " " + c["team"].get("shortDisplayName", "")
                         for c in e["competitions"][0]["competitors"]]
                if ((tip.get("times") and len(tip["times"]) == 2) or tip.get("slug")) and len(nomes) == 2:
                    cands.append(((caminho, e), nomes[0], nomes[1], ini))  # os DOIS times têm que bater
                elif not tip.get("times") and tip.get("tipo") == "jogador" and esporte in ("basketball", "hockey", "football"):
                    resumo = _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=300)
                    if _stats_da_tip(resumo, tip):
                        cands.append(((caminho, e, resumo), None, None, ini))
    if tip.get("times") or tip.get("slug"):
        escolhido, ini = _escolher(tip, cands)
        if not escolhido and tip.get("tipo") == "jogador":
            # times mal lidos ("NBA Jogo All Star", 04/11 Envios 6740 Okongwu): acha o jogo pelo time do jogador
            return _jogo_pelo_time_do_jogador(tip, esportes)
        if not escolhido:
            return None, None, None
        tip.setdefault("_jogo_inicio", ini.astimezone(BRT).strftime("%d/%m %H:%M"))
        return escolhido[0], escolhido[1], None
    if not cands:
        return _jogo_pelo_time_do_jogador(tip, esportes) if tip.get("tipo") == "jogador" else (None, None, None)
    ref = _referencia(tip)[0]
    cands.sort(key=lambda c: abs((c[3] - ref).total_seconds()))  # jogador em mais de um jogo: o mais próximo da tip
    tip.setdefault("_jogo_inicio", cands[0][3].astimezone(BRT).strftime("%d/%m %H:%M"))
    return cands[0][0]


def _time_do_jogador(nome, caminho):
    """id/nome do time ATUAL do jogador na ESPN (busca por nome). Só com nome completo igual e um único jogador na liga."""
    liga = caminho.split("/")[-1]
    limpa = lambda x: _norm(re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", x or "", flags=re.I)).strip()
    alvo = limpa(nome)

    def buscar(q):
        try:
            itens = _get("https://site.web.api.espn.com/apis/common/v3/search",
                         {"query": q, "limit": 10, "type": "player"}, validade=6 * 3600).get("items", [])
        except Exception:
            return []
        saida = []
        for it in itens:
            if it.get("league") != liga or it.get("isActive") is False:
                continue
            times = [r.get("core", {}) for r in it.get("teamRelationships") or [] if r.get("type") == "team"]
            if len(times) == 1 and times[0].get("id"):
                saida.append((str(times[0]["id"]), times[0].get("displayName"), it.get("displayName", "")))
        return saida

    exatos = {x for x in buscar(nome) if limpa(x[2]) == alvo}
    if len(exatos) == 1:
        return exatos.pop()
    if exatos:
        return None
    # nome escrito errado pelo tipster/OCR (05/11: Oca "Yaxel Lendeberg" = Yaxel Lendeborg, "Coilin Gillespie" = Collin
    # Gillespie; pedido do usuário: sem jogo na tip, achar pelo jogador): procura pelo sobrenome e pelo 1º nome e aceita
    # UM jogador da liga com o outro pedaço muito parecido (mesma inicial)
    partes = alvo.split()
    if len(partes) < 2:
        return None
    primeiro, ultimo = partes[0], partes[-1]
    parecido = lambda a, b: difflib.SequenceMatcher(None, a, b).ratio()
    cands = set()
    for x in buscar(ultimo) + buscar(primeiro):
        p = limpa(x[2]).split()
        if len(p) < 2 or p[0][:1] != primeiro[:1]:
            continue
        if (p[-1] == ultimo and parecido(p[0], primeiro) >= 0.7) or (p[0] == primeiro and parecido(p[-1], ultimo) >= 0.8):
            cands.add(x)
    if len(cands) == 1:
        achado = cands.pop()
        log.info(f"Resultados: jogador '{nome}' = {achado[2]} ({achado[1]}) — nome parecido na ESPN")
        return achado
    return None


def _jogo_pelo_time_do_jogador(tip, esportes):
    """Prop de jogador sem jogo achado (times ausentes ou mal lidos): procura o time do jogador na ESPN e o jogo desse
    time na janela da tip (pedido do usuário, 04/11). Dois jogos do time na janela = não escolhe."""
    if not tip.get("jogador"):
        return None, None, None
    cands = {}
    for esporte in esportes:
        if esporte not in ("basketball", "hockey", "football"):
            continue
        for dia in _dias(tip):
            for caminho, e in _jogos(esporte, dia):
                time = _time_do_jogador(tip["jogador"], caminho)
                if not time:
                    continue
                comp = (e.get("competitions") or [{}])[0].get("competitors", [])
                if time[0] not in [str(c.get("team", {}).get("id")) for c in comp]:
                    continue
                try:
                    ini = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if _na_janela(tip, ini):
                    cands[e["id"]] = (caminho, e, ini, [c.get("team", {}).get("displayName") for c in comp], time[2])
    if len(cands) != 1:
        return None, None, None
    caminho, e, ini, nomes, nome_certo = next(iter(cands.values()))
    if nome_certo and _norm(nome_certo) != _norm(tip["jogador"]):
        tip["candidatos"] = [nome_certo] + [c for c in tip.get("candidatos") or [] if c != nome_certo]
        tip["jogador"] = nome_certo  # o nome certo da ESPN (o box score acha o jogador)
    tip.setdefault("_jogo_inicio", ini.astimezone(BRT).strftime("%d/%m %H:%M"))
    if len(nomes) == 2 and all(nomes):
        tip["_times_jogador"] = nomes
    log.info(f"Resultados: {tip.get('tipster')}:{tip.get('msg_id')} jogo pelo time do jogador {tip['jogador']} -> {nomes}")
    return caminho, e, None


def _linha_jogador_futebol(resumo, nome):
    """Futebol (ESPN 'rosters'): {SH, SOT, G, AST, _dnp} do jogador."""
    achados = []
    for time in resumo.get("rosters") or []:
        for p in time.get("roster") or []:
            nome_a = p["athlete"].get("displayName", "")
            if _norm(nome_a) == _norm(nome) or _parecido(nome, nome_a) >= 0.9 or \
                    (len(nome.split()) == 1 and _ultimo(nome_a) == _ultimo(nome)):
                st = {x.get("name"): x.get("value") for x in p.get("stats") or []}
                achados.append((nome_a, {"SH": st.get("totalShots"), "SOT": st.get("shotsOnTarget"), "G": st.get("totalGoals"),
                                         "AST": st.get("goalAssists"),
                                         "_dnp": not (p.get("starter") or (st.get("subIns") or 0) > 0 or (st.get("appearances") or 0) > 0),
                                         # começou no banco: casas como a BC.Game DEVOLVEM a prop (05/11 Erick Pulga, Lemos 8478)
                                         "_reserva": not p.get("starter"),
                                         # saiu de campo (substituído/expulso): os números dele não mudam mais
                                         "_saiu": (("substituído aos " + next((pl["clock"]["displayValue"] for pl in p.get("plays") or []
                                                                               if pl.get("substitution")), "")).strip()
                                                   if p.get("subbedOut") else ("expulso" if (st.get("redCards") or 0) > 0 else None)),
                                         # substituição segura: quem entrou no lugar dele (ESPN "subbedOutFor")
                                         "_entrou": p.get("subbedOutFor") if p.get("subbedOut") else None}))
    if len({a[0] for a in achados}) != 1:
        return None
    s = achados[0][1]
    if isinstance(s.get("_entrou"), dict):  # {"athlete": {"displayName": ...}}
        s["_entrou"] = (s["_entrou"].get("athlete") or {}).get("displayName") or s["_entrou"].get("displayName")
    if s.get("_entrou"):
        for time in resumo.get("rosters") or []:
            for p in time.get("roster") or []:
                if _norm(p["athlete"].get("displayName", "")) == _norm(s["_entrou"] if isinstance(s["_entrou"], str) else ""):
                    st = {x.get("name"): x.get("value") for x in p.get("stats") or []}
                    s["_sub"] = {"nome": p["athlete"]["displayName"], "SH": st.get("totalShots"), "SOT": st.get("shotsOnTarget"),
                                 "G": st.get("totalGoals"), "AST": st.get("goalAssists")}
    return s


def _stats_da_tip(resumo, tip):
    """Estatísticas do jogador da tip (tenta cada nome possível lido no print; fixa o que achar)."""
    futebol = bool(resumo.get("rosters")) and not (resumo.get("boxscore") or {}).get("players")
    for nome in [tip["jogador"]] + [c for c in tip.get("candidatos", []) if c != tip["jogador"]]:
        nome = APELIDOS_JOGADOR.get(_norm(nome), nome)  # "Wemby" -> "Victor Wembanyama"
        s = _linha_jogador_futebol(resumo, nome) if futebol else _linha_jogador(resumo, nome)
        if s:
            tip["jogador"] = nome
            return _so_do_quarto(resumo, nome, s, tip["quarto"]) if tip.get("quarto") else s
    # "Camarada" (escrito assim pelo tipster) -> o ÚNICO jogador do jogo com sobrenome parecido ("Toumani Camara")
    nomes = {a["athlete"].get("displayName", "") for time in (resumo.get("boxscore") or {}).get("players", [])
             for g in time.get("statistics", []) for a in g.get("athletes", [])} |             {p["athlete"].get("displayName", "") for time in resumo.get("rosters") or [] for p in time.get("roster") or []}
    parecidos = [n for n in nomes if n and _sobrenome_parecido(tip["jogador"], n)]
    if len(parecidos) == 1:
        s = _linha_jogador_futebol(resumo, parecidos[0]) if futebol else _linha_jogador(resumo, parecidos[0])
        if s:
            tip["jogador"] = parecidos[0]
            return _so_do_quarto(resumo, parecidos[0], s, tip["quarto"]) if tip.get("quarto") else s
    return None


def _so_do_quarto(resumo, nome, s, quarto):
    """Pontos, cestas de 3, assistências e rebotes do jogador SÓ naquele quarto, pelo lance a lance da ESPN (quem marcou /
    pegou o rebote = 1º participante; quem deu a assistência = 2º). 21/12 (Track 12850): assistência e rebote entraram;
    só valem se a soma do lance a lance no jogo todo bate com o box score do jogador (senão "--" = sem número)."""
    ids = {a["athlete"]["id"] for time in (resumo.get("boxscore") or {}).get("players", []) for g in time.get("statistics", [])
           for a in g.get("athletes", []) if _norm(a["athlete"].get("displayName", "")) == _norm(nome)
           or _parecido(nome, a["athlete"].get("displayName", "")) >= 0.9}
    if len(ids) != 1:
        return None
    jid = ids.pop()
    pts = tres = 0
    for x in resumo.get("plays") or []:
        if x.get("scoringPlay") and (x.get("period") or {}).get("number") == quarto and x.get("participants") \
                and x["participants"][0].get("athlete", {}).get("id") == jid:
            pts += x.get("scoreValue") or 0
            tres += 1 if x.get("scoreValue") == 3 else 0
    conta = {"AST": [0, 0], "REB": [0, 0]}  # [no quarto, no jogo todo]
    for x in resumo.get("plays") or []:
        quem = [p.get("athlete", {}).get("id") for p in x.get("participants") or []]
        frase = str(x.get("text") or "").lower()
        for st, foi in (("AST", x.get("scoringPlay") and len(quem) > 1 and quem[1] == jid and "assist" in frase),
                        ("REB", "rebound" in frase and quem and quem[0] == jid)):
            if foi:
                conta[st][1] += 1
                conta[st][0] += 1 if (x.get("period") or {}).get("number") == quarto else 0
    outros = {st: str(q) if str(s.get(st)) == str(tot) else "--" for st, (q, tot) in conta.items()}
    # quarto ainda não terminou: o número só pode subir (Over passou = green; Under só no fim do quarto/jogo)
    # o resto da linha (minutos, se jogou) continua o do jogo; só pontos, cestas de 3, assistências e rebotes viram os do quarto
    # (tentativas de arremesso do quarto não dá para saber: FG em branco deixa 3PA/2PA/2PM/FGA sem número)
    return dict(s, PTS=str(pts), FG="--", FT="--", STL="--", BLK="--", TO="--", **{"3PT": f"{tres}-0"}, **outros)


# palavra final que muitos clubes têm: sozinha não identifica o time ("Lion City" ≠ "Polokwane City", 03/11 Envios 6534)
SUFIXOS_COMUNS = {"city", "united", "town", "fc", "sc", "cf", "club", "clube", "athletic", "atletico", "sport", "sporting",
                  "rovers", "wanderers", "county", "albion", "esporte", "futebol", "esportivo", "real", "deportivo", "w", "f"}


# palavras que não identificam o time (04/11: "Aquila Basket Trento" parecia mais "Basket Napoli" do que "Trento")
PALAVRAS_GENERICAS = {"basket", "basketball", "pallacanestro", "bc", "bk", "kk", "ssd", "volley", "team", "fc", "sc", "cf",
                      "club", "clube", "afc"}


def _nota_nome(time, nome):
    """Quanto o time da tip parece o nome da fonte, nos dois sentidos ("Trento" está em "Aquila Basket Trento") e sem as
    palavras genéricas (basket, fc, club...)."""
    def limpo(x):
        return " ".join(p for p in _norm(x).split() if p not in PALAVRAS_GENERICAS) or _norm(x)
    if not time or not nome:
        return 0
    # só no sentido "nome da fonte dentro do da tip" ("Paris FC" na tip não pode virar "Paris" dentro de "Paris Saint-Germain")
    return max(_parecido(time, nome),
               _parecido(limpo(nome), limpo(time)) if len(limpo(nome).replace(" ", "")) >= 4 else 0,
               _bate_abrev(time, _abrev_tenis(nome)))  # "Yexin Ma" = "Ma Y."


def _alvo_do_placar(tip, nomes):
    """Nome (da fonte) do time da aposta; por eliminação quando a fonte usa o nome do patrocinador
    (04/11: "Aquila Basket Trento" = "Dolomiti Energia Trento", adversário "Napoli" = "Napoli Basket")."""
    time = tip.get("time")
    if not time or len(nomes) != 2:
        return None
    alvo = max(nomes, key=lambda n: _nota_nome(time, n))
    if _nota_nome(time, alvo) >= 0.6:
        return alvo
    outros = [x for x in (tip.get("times") or []) if _nota_nome(time, x) < 0.9]
    if len(outros) == 1 and len(tip.get("times") or []) == 2:
        notas = [_nota_nome(outros[0], n) for n in nomes]
        if max(notas) >= 0.8 and min(notas) < 0.6:
            return nomes[notas.index(min(notas))]
    return None


def _ultimo(nome):
    p = _norm(nome).split()
    return p[-1] if p else ""


def _ultimo_time(nome):
    """Última palavra do nome do TIME, se ela identifica o clube (não "City", "United", "FC"...)."""
    u = _ultimo(nome)
    return "" if u in SUFIXOS_COMUNS else u


def _linha_jogador(resumo, nome):
    """{rótulo: valor} das estatísticas do jogador no box score (nome completo ou sobrenome único)."""
    achados = []
    for time in (resumo.get("boxscore") or {}).get("players", []):
        for grupo in time.get("statistics", []):
            for a in grupo.get("athletes", []):
                nome_a = a["athlete"].get("displayName", "")
                if _norm(nome_a) == _norm(nome) or _parecido(nome, nome_a) >= 0.9 or \
                        (len(nome.split()) == 1 and _ultimo(nome_a) == _ultimo(nome)):
                    s = dict(zip(grupo.get("labels", []), a.get("stats", [])))
                    # NFL: "YDS" existe em passe, corrida e recepção -> guarda também "passing:YDS" etc.
                    s.update({f"{grupo.get('name')}:{k}": v for k, v in list(s.items())} if grupo.get("name") else {})
                    achados.append((nome_a, s, a.get("didNotPlay")))
    nomes = {x[0] for x in achados}
    if not nomes:
        # erro de leitura do print ("Anfemee" = "Anfernee": o OCR lê "rn" como "m"): mesmo sobrenome e mesma inicial,
        # desde que seja UM jogador só no jogo
        p = _norm(nome).split()
        for time in (resumo.get("boxscore") or {}).get("players", []):
            for grupo in time.get("statistics", []):
                for a in grupo.get("athletes", []):
                    q = _norm(a["athlete"].get("displayName", "")).split()
                    if len(p) >= 2 and len(q) >= 2 and q[-1] == p[-1] and q[0][0] == p[0][0]:
                        achados.append((a["athlete"]["displayName"], dict(zip(grupo.get("labels", []), a.get("stats", []))),
                                        a.get("didNotPlay")))
        nomes = {x[0] for x in achados}
    if len(nomes) != 1:
        return None
    stats = {}
    for _, s, dnp in achados:
        stats.update(s)
        stats["_dnp"] = stats.get("_dnp") or dnp
    return stats


def _zero_se_jogou_nfl(stats):
    """NFL: o jogador está no box score (em QUALQUER tabela: defesa, times especiais...) mas não na da estatística = 0.
    (16/11: Roschon Johnson, Under 16.5 jardas de corrida, só fez 2 tackles nos times especiais -> 0 jardas, não "sem
    número")"""
    if stats.get("_dnp"):
        return None
    return 0.0 if any(":" in str(k) for k in stats) else None


def _valor_stat(stats, stat):
    if "SH" in stats and "SOT" in stats:  # futebol (já vem com as chaves certas)
        if stat == "GA":  # gol OU assistência (07/12): soma os dois
            g, a = stats.get("G"), stats.get("AST")
            return float(g) + float(a) if g is not None and a is not None else None
        x = stats.get(stat)
        return float(x) if x is not None else None

    def v(rot):
        x = stats.get(rot)
        if x in (None, "", "--"):
            return None
        return float(str(x).split("-")[0]) if "-" in str(x) and rot in ("3PT", "FG", "FT") else float(x)
    simples = {"PTS": "PTS", "REB": "REB", "AST": "AST", "STL": "STL", "BLK": "BLK", "3PM": "3PT", "TOV": "TO",
               "SOG": "S", "G": "G", "SV": "SV", "REC": "REC", "PF": "PF"}
    # hóquei: a coluna "S" da ESPN é a de chutes ao gol (bate com a Stake: Dobson 2, Hutson 1); a "SOG" vem sempre 0
    # NFL: recepções SEMPRE da tabela de recepção — a de fumbles também tem "REC" (bola recuperada) e sobrescrevia
    # (09/11: DJ Moore 4 recepções lido como 0)
    if stat == "REC" and v("receiving:REC") is not None:
        return v("receiving:REC")
    if stat in simples:
        return v(simples[stat]) if v(simples[stat]) is not None else v({"SOG": "SOG", "REC": "R"}.get(stat, ""))
    if stat in ("PASS_YDS", "RUSH_YDS", "REC_YDS"):  # NFL: a coluna YDS do grupo certo
        x = stats.get({"PASS_YDS": "passing", "RUSH_YDS": "rushing", "REC_YDS": "receiving"}[stat] + ":YDS")
        return float(x) if x not in (None, "", "--") else _zero_se_jogou_nfl(stats)
    if stat in ("REC_LONG", "RUSH_LONG"):  # NFL: a mais longa (coluna LONG); não teve nenhuma = 0
        x = stats.get(("receiving" if stat == "REC_LONG" else "rushing") + ":LONG")
        return float(x) if x not in (None, "", "--") else _zero_se_jogou_nfl(stats)
    if stat == "TGT":  # NFL: coluna TGTS (alvos) do grupo de recepção
        x = stats.get("receiving:TGTS")
        return float(x) if x not in (None, "", "--") else _zero_se_jogou_nfl(stats)
    if stat == "RUSH_ATT":  # NFL: coluna CAR (corridas) do grupo de corrida
        x = stats.get("rushing:CAR")
        return float(x) if x not in (None, "", "--") else _zero_se_jogou_nfl(stats)
    if stat == "ANY_TD":  # NFL: touchdown do jogador = TDs correndo + recebendo (16/11, Águas "DJ Moore 1+ - Touchdowns")
        tds = [stats.get(f"{g}:TD") for g in ("rushing", "receiving")]
        tds = [float(x) for x in tds if x not in (None, "", "--")]
        if tds:
            return sum(tds)
        return _zero_se_jogou_nfl(stats)
    if stat == "INT":  # NFL: interceptações lançadas (coluna INT do grupo de passe)
        x = stats.get("passing:INT")
        return float(x) if x not in (None, "", "--") else None
    if stat == "TCK":  # NFL: tackles + assistências = coluna TOT do grupo de defesa
        x = stats.get("defensive:TOT")
        return float(x) if x not in (None, "", "--") else None
    if stat == "FGM":  # NFL: field goals convertidos ("FG": "2/3")
        x = stats.get("kicking:FG")
        if x in (None, "", "--") or "/" not in str(x):
            return None
        return float(str(x).split("/")[0])
    if stat == "PASS_TD":  # NFL: coluna TD do grupo de passe
        x = stats.get("passing:TD")
        return float(x) if x not in (None, "", "--") else None
    if stat in ("PASS_ATT", "PASS_CMP"):  # NFL: "C/ATT" = "22/34"
        x = stats.get("passing:C/ATT")
        if x in (None, "", "--") or "/" not in str(x):
            return None
        return float(str(x).split("/")[1 if stat == "PASS_ATT" else 0])
    if stat in ("FTA", "FTM"):  # "FT": "5-7" = 5 convertidos de 7 tentados
        x = stats.get("FT")
        if x in (None, "", "--") or "-" not in str(x):
            return None
        feitos, tentados = str(x).split("-")[:2]
        return float(tentados if stat == "FTA" else feitos)
    if stat in ("FGA", "3PA", "2PA", "2PM"):  # 18/12: "FG": "5-12" e "3PT": "1-4" (convertidos-tentados) da ESPN
        fg, tr = stats.get("FG"), stats.get("3PT")
        if any(x in (None, "", "--") or "-" not in str(x) for x in (fg, tr)):
            return None
        (fgm, fga), (tpm, tpa) = [[float(y) for y in str(x).split("-")[:2]] for x in (fg, tr)]
        return {"FGA": fga, "3PA": tpa, "2PA": fga - tpa, "2PM": fgm - tpm}[stat]
    if stat in ("DD", "TD"):  # duplo/triplo-duplo: quantas de pontos, rebotes, assistências, roubos e tocos chegaram a 10
        vals = [v(p) for p in ("PTS", "REB", "AST", "STL", "BLK")]
        return None if None in vals[:3] else float(sum(1 for x in vals if x is not None and x >= 10))
    partes = {"PRA": ("PTS", "REB", "AST"), "PR": ("PTS", "REB"), "PA": ("PTS", "AST"), "RA": ("REB", "AST"),
              "SB": ("STL", "BLK")}[stat]
    vals = [v(p) for p in partes]
    return None if None in vals else sum(vals)


# ---------------- conferir ----------------

def _liquidar(lado, linha, valor):
    """over/under com linha (.25/.75 = metade em cada linha). Devolve fração ganha: 1, 0.5, 0, -0.5, -1."""
    if valor is None or linha is None or lado is None:
        return None
    if lado == "exato":  # "sets exatos 3": só green se for exatamente esse número
        return 1 if valor == linha else -1
    frac = round(linha * 4) % 4
    linhas = [linha - 0.25, linha + 0.25] if frac in (1, 3) else [linha]
    total = 0
    for l in linhas:
        if valor == l:
            r = 0
        else:
            r = 1 if (valor > l) == (lado == "over") else -1
        total += r
    return total / len(linhas)


def _placar(e, periodo, caminho):
    comp = e["competitions"][0]
    times = {}
    for c in comp["competitors"]:
        if periodo == "1t":
            ls = c.get("linescores") or []
            if not ls:
                return None
            v = float(ls[0].get("value", 0)) if "soccer" in caminho else sum(float(x.get("value", 0)) for x in ls[:2])
        else:
            v = float(c.get("score", 0))
        times[c["team"].get("displayName", "")] = v
    return times


# ---------------- 365scores (placar, períodos, sets, escanteios e cartões de quase todos os esportes) ----------------

S365 = "https://webws.365scores.com/web"
H365 = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"}
SPORT365 = {"soccer": [1], "basketball": [2], "tennis": [3], "hockey": [4], "handball": [5], "volleyball": [8], "baseball": [7],
            "cricket": [],  # o 365scores não tem críquete: só Flashscore
            None: [1, 2, 3, 4, 5, 6, 7, 8]}
P365 = "appTypeId=5&langId=31&timezoneName=America/Sao_Paulo&userCountryId=21"


def _jogos365(esporte, dia):
    saida = []
    for sid in SPORT365.get(esporte, SPORT365[None]):
        d = dia.strftime("%d/%m/%Y")
        try:
            j = _get(f"{S365}/games/allscores/?{P365}&sports={sid}&startDate={d}&endDate={d}", None)
            saida += j.get("games", [])
        except Exception:
            continue
    return saida


BRT = timezone(timedelta(hours=-3))


def _referencia(tip):
    """(horário de referência, folga antes, folga depois): com horário do jogo na tip, ±3 h; senão, o jogo tem que
    começar entre 4 h antes da tip (tip ao vivo) e 60 h depois. Nunca jogo de dias atrás nem do mês que vem."""
    if tip.get("inicio"):
        return datetime.fromisoformat(tip["inicio"]).replace(tzinfo=BRT), timedelta(hours=3), timedelta(hours=3)
    if tip.get("esporte") == "football":
        return datetime.fromisoformat(tip["recebida"]), timedelta(hours=4), timedelta(days=4, hours=12)  # NFL: 1 jogo/semana
    if tip.get("esporte") == "mma":  # luta: o lutador só luta uma vez no mês; tip sai dias antes (04/11 Oca 6646, luta 07/11)
        return datetime.fromisoformat(tip["recebida"]), timedelta(hours=4), timedelta(days=7)
    # 60 h: tip mandada à noite para jogo da Ásia de depois de amanhã de manhã (03/11 Envios 6534: Lion City x Adelaide, 05/11)
    return datetime.fromisoformat(tip["recebida"]), timedelta(hours=4), timedelta(hours=60)


def _na_janela(tip, inicio_jogo):
    if inicio_jogo is None:
        return False
    ref, antes, depois = _referencia(tip)
    return ref - antes <= inicio_jogo <= ref + depois


SIGLAS_UF = {"mg": "mineiro", "pr": "paranaense", "go": "goianiense", "rj": "", "sp": "", "rs": "", "ba": "", "pe": "",
             "ce": "", "sc": "", "mt": "", "ms": "", "pa": "", "am": "", "df": ""}


def _canon(nome):
    """'Atlético-MG' = 'Atletico Mineiro'; 'Athletico-PR' = 'Athletico Paranaense'; tira 'Futebol', 'Basquete'..."""
    n = _norm(re.sub(r"^\s*(futebol|basquete|hoquei|hóquei|tenis|tênis|handebol|volei|vôlei)\s+", "", nome or "", flags=re.I))
    p = n.split()
    if len(p) >= 2 and p[-1] in SIGLAS_UF:
        p = p[:-1] + ([SIGLAS_UF[p[-1]]] if SIGLAS_UF[p[-1]] else [])
    n = " ".join(p)
    return SIGLAS_CLUBES.get(n, n)


# nome curto que as fontes usam -> nome completo (as duas formas viram a mesma coisa na comparação)
SIGLAS_CLUBES = {"psg": "paris saint germain", "paris sg": "paris saint germain", "man utd": "manchester united",
                 "man united": "manchester united", "man city": "manchester city", "inter": "inter milan",
                 "internazionale": "inter milan", "bayern": "bayern munich", "bayern munchen": "bayern munich",
                 "atletico madrid": "atletico de madrid", "atl madrid": "atletico de madrid", "spurs": "tottenham",
                 "wolves": "wolverhampton", "newcastle utd": "newcastle", "nottm forest": "nottingham forest",
                 "sporting cp": "sporting", "sporting lisbon": "sporting", "rb leipzig": "leipzig",
                 # 1win x 365scores (05/11 Oca 8235/8236 ficaram sem jogo): "Red Star" sozinho NÃO (é o Red Star FC francês)
                 "crvena zvezda": "estrela vermelha", "fk crvena zvezda": "estrela vermelha",
                 "red star belgrade": "estrela vermelha", "inter clube de escaladas": "inter escaldes",
                 "inter club d escaldes": "inter escaldes", "inter club descaldes": "inter escaldes",
                 # vôlei polonês: Verva Varsóvia hoje se chama Projekt Warszawa (05/11 2% 8191)
                 "verva varsovia": "projekt warszawa", "verva warszawa": "projekt warszawa",
                 "projekt varsovia": "projekt warszawa",
                 # 1win x 365scores (05/11 Oca 8244: "CS U Craiova - Egnatia Rrogozhine" = "CS Universitatea Craiova x KF Egnatia")
                 "cs u craiova": "universitatea craiova", "u craiova": "universitatea craiova",
                 "cs universitatea craiova": "universitatea craiova", "egnatia rrogozhine": "egnatia",
                 "kf egnatia": "egnatia",
                 "sabah masazir": "sabah", "sabah fk": "sabah", "sabah baku": "sabah", "sabah baku fc": "sabah", "sabah baku fk": "sabah",
                 "napoles": "napoli", "ssc napoles": "napoli", "ssc napoli": "napoli"}  # BingoEmCasa (25/11 Raphinha sem jogo)


GENERICAS = {"club", "clube", "city", "united", "real", "sport", "sporting", "atletico", "esporte", "women", "region",
             "team", "dinamo", "dynamo", "fc", "sc", "ac", "cd", "ec", "afc", "cf", "fk", "sk", "hc", "bc", "vc", "volley"}


def _palavra_no_link(nome, slug):
    """1 se uma palavra própria do time (3+ letras, não genérica) está no link — com erro de grafia ('Yugra'/'Ugra')."""
    import difflib
    palavras = slug.split()
    for w in _norm(nome).split():
        if len(w) < 3 or w in GENERICAS:
            continue
        if w in palavras or (len(w) >= 4 and any(difflib.SequenceMatcher(None, w, p).ratio() >= 0.85 for p in palavras)):
            return 1.0
    return 0


def _feminino(s):
    """Time/jogo feminino: "(F)" no fim do nome (365scores/Flashscore), "W", "Women", "Feminino", "Femenino"."""
    return _feminino_c(s or "")


@__import__("functools").lru_cache(maxsize=100000)
def _feminino_c(s):  # 19/12 (dono: "tá tudo muito lento"): era refeito para cada um dos milhares de jogos do dia, por tip
    return bool(re.search(r"\(\s*[fw]\s*\)|\bwomen\b|\bfemini|\bfemeni|\bladies\b|\s[wf]$", s.strip(), re.I))


def _abrev_tenis(nome):
    """"Ma Y." / "Bohrer Martins C." / "Dellien Velasco M. A." (Flashscore/365 no tênis) -> (sobrenome, iniciais)."""
    m = re.fullmatch(r"\s*(.+?)\s+((?:[A-Z]\.\s*)+)", nome or "")
    return (_norm(m.group(1)).split(), re.sub(r"[^A-Z]", "", m.group(2)).lower()) if m else None


def _bate_abrev(nome_tip, abrev):
    """"Yexin Ma" x "Ma Y." = 1 (13/11: 2% 12747 nunca achou o jogo: "Ma" é curto demais para comparar). O sobrenome
    tem que ser palavras inteiras do nome da tip e a 1ª inicial, a de outra palavra (também na ordem asiática)."""
    if not abrev:
        return 0
    sob, ini = abrev
    p = _norm(nome_tip or "").split()
    for i in range(len(p) - len(sob) + 1):
        if p[i:i + len(sob)] == sob:
            resto = p[:i] + p[i + len(sob):]
            if resto and ini and resto[0][0] == ini[0]:
                return 1.0
    return 0


def _nota_times(tip, casa, fora):
    # dica do usuário (30/10): "(F)" no fim do time = time feminino. Jogo feminino só serve para tip feminina e vice-versa
    tip_fem = _feminino(" ".join(tip.get("times") or [])) or _feminino(tip.get("texto")) or \
        any(_feminino(x) for x in (tip.get("times") or [])) or bool(re.search(r"\bwomen|femini", tip.get("slug") or ""))
    # (tênis não: jogadora é uma pessoa só, e as fontes não marcam "(F)" — o link da Stake diz "women-singles")
    if tip.get("esporte") != "tennis" and (_feminino(casa) or _feminino(fora)) != tip_fem:
        return 0
    # tênis: duplas ("Podoroska N./Gomez M.") só para tip de duplas — a tip de simples não pode cair no jogo de duplas
    # (futebol não: "Bodo/Glimt" no print, "Bodo Glimt" no 365scores — CR7 VIP 6407/6414, 03/11)
    if tip.get("esporte") != "soccer" and ("/" in casa or "/" in fora) != any("/" in x for x in (tip.get("times") or [])):
        return 0
    abrev = {_canon(casa): _abrev_tenis(casa), _canon(fora): _abrev_tenis(fora)}
    casa, fora = _canon(casa), _canon(fora)
    originais = dict(zip([_canon(x) for x in tip.get("times") or []], tip.get("times") or []))
    tip = dict(tip, times=[_canon(x) for x in tip["times"]]) if tip.get("times") else tip
    # 23/12 Track 14190: 'Minas Tenis Clube MG' / 'SC Corinthians Paulista' na tip, 'Minas' / 'Corinthians' no 365scores
    # (o nome curto da fonte dentro do nome longo da tip; só times, os dois têm que bater)
    dentro = lambda t, n: 0.85 if tip.get("esporte") not in ("tennis", "mma") and len(nn := _norm(n).replace(" ", "")) >= 5 \
        and nn in _norm(t).replace(" ", "") else 0
    nota = lambda t, n: max(_parecido(_ultimo_time(t), n) if len(_ultimo_time(t)) > 3 else 0, _parecido(t, n),
                            _bate_abrev(originais.get(t, t), abrev.get(n)), dentro(t, n))
    n = 0
    if tip.get("times") and len(tip["times"]) == 2:
        n = max(min(nota(tip["times"][0], casa), nota(tip["times"][1], fora)),
                min(nota(tip["times"][0], fora), nota(tip["times"][1], casa)))
    elif tip.get("slug"):
        n = 0.6  # só o link: ele decide abaixo
    if tip.get("slug") and " x " not in tip["slug"]:
        # link da Stake ("vasco da gama flamengo"): os dois times do jogo têm que estar no link
        # (só palavra com 4+ letras: "(F)" de time feminino virava "f" e batia com qualquer link)
        ult = lambda x: _parecido(u, tip["slug"]) if len(_norm(u := _limpa_time(x.split(" ")[-1]))) >= 4 else 0
        no_link = min(max(ult(casa), _parecido(casa, tip["slug"]), _palavra_no_link(casa, tip["slug"])),
                      max(ult(fora), _parecido(fora, tip["slug"]), _palavra_no_link(fora, tip["slug"])))
        # o link é da própria aposta: com os DOIS times do jogo nele, vale mesmo se o nome do print for outro
        # ("Ural Ufa" no print, "Dinamo Ural" no 365scores; link "dinamo-ural-ufa-gazprom-ugra-surgut")
        n = max(n, no_link) if n >= 0.6 or no_link >= 1 else n
    return n


def _jogo_do_link(texto):
    """Times pelo link do bilhete. Stake: '/46977765-vasco-da-gama-flamengo' -> 'vasco da gama flamengo' (sem saber onde
    termina um time); 1win: 'union-omaha-vs-chattanooga-red-wolves-42298732' -> 'union omaha x chattanooga red wolves';
    Cloudbet: o nº do evento -> nome do jogo na própria Cloudbet ('NO Pelicans x SAC Kings')."""
    t = texto or ""
    if m := re.search(r"1win\.\w+/\S*?match/\S*?/([a-z0-9-]+?)-vs-([a-z0-9-]+?)-\d+", t):
        return f"{m.group(1).replace('-', ' ')} x {m.group(2).replace('-', ' ')}"
    if m := re.search(r"stake\.\w+(?:/\S*?)?/sports/\S+?/\d+-([a-z0-9-]+)", t):
        return m.group(1).replace("-", " ")
    # Shuffle: ".../76841656-giovannini-luisina-vs-geerlings-martinez-ariana?tab=..." (16/11 2%:15753, tênis)
    if m := re.search(r"shuffle\.\w+/\S*?/\d+-([a-z0-9-]+?)-vs-([a-z0-9-]+?)(?=[?#\s]|$)", t):
        return f"{m.group(1).replace('-', ' ')} x {m.group(2).replace('-', ' ')}"
    if m := re.search(r"cloudbet\.com/\S*?/(\d{6,})", t):
        try:
            nome = cupula._detalhe(int(m.group(1))).get("name") or ""
            if " v " in nome:
                return nome.replace(" v ", " x ")
        except Exception:
            pass
    return None


# "Racing Club Res." = reservas (05/11 Envios 8362: Barracas x Racing de amanhã foi para o jogo das reservas de hoje)
BASE_RE = r"\b(?:sub|u)[- ]?(?:1\d|2[0-3])\b|femin|women|reserv|\bres\b"


_ESCOLHA_VIVO = {}


def _escolher(tip, candidatos):
    """Na aba "Ao vivo" (de 2 em 2 s) guarda o jogo escolhido: comparar os nomes com a lista toda levava ~20 s por
    rodada (09/11). Mesma tip + mesma lista de jogos = mesma escolha; a lista muda (Flashscore a cada 2 min) = escolhe de novo."""
    if not getattr(_VIVO, "rapido", False):
        return _escolher_jogo(tip, candidatos)
    chave = (json.dumps({c: tip.get(c) for c in ("times", "slug", "inicio", "esporte", "recebida", "texto", "periodo")},
                        sort_keys=True, default=str),
             hash(tuple((str(c), str(f), str(ini)) for _, c, f, ini in candidatos)))
    if chave not in _ESCOLHA_VIVO:
        if len(_ESCOLHA_VIVO) > 2000:
            _ESCOLHA_VIVO.clear()
        jogo, ini = _escolher_jogo(tip, candidatos)
        _ESCOLHA_VIVO[chave] = next((i for i, x in enumerate(candidatos) if x[0] is jogo), None) if jogo is not None else None
    i = _ESCOLHA_VIVO[chave]
    return (candidatos[i][0], candidatos[i][3]) if i is not None else (None, None)


def _escolher_jogo(tip, candidatos):
    """candidatos: [(jogo, casa, fora, início)]. Os dois times batendo (≥ 0,8), dentro da janela; o mais parecido e,
    empatando, o de horário mais próximo da tip. Dois jogos igualmente bons em horários diferentes: não escolhe."""
    ref = _referencia(tip)[0]
    # jogo de base/feminino/reserva só se a tip disser (03/11: Barcelona x Aston Villa da Champions foi para o Sub-19 das 12:00)
    base = BASE_RE
    if not re.search(base, f"{' '.join(tip.get('times') or [])} {tip.get('texto') or ''}", re.I):
        candidatos = [x for x in candidatos if not re.search(base, f"{x[1]} {x[2]}", re.I)]
    bons = [(round(_nota_times(tip, c, f), 2), abs((ini - ref).total_seconds()), j, ini)
            for j, c, f, ini in candidatos if _na_janela(tip, ini)]
    bons = [b for b in bons if b[0] >= 0.8]
    if not bons:
        return None, None
    bons.sort(key=lambda b: (-b[0], b[1]))
    if len(bons) > 1 and bons[0][0] == bons[1][0] and abs(bons[0][1] - bons[1][1]) > 3600 and \
            bons[0][2] is not bons[1][2] and bons[1][1] < 6 * 3600:
        log.info(f"Resultados: dois jogos possíveis para {tip.get('times')}, não escolho")
        return None, None
    return bons[0][2], bons[0][3]


def _achar365(tip):
    if (tip.get("vinculo") or {}).get("365"):  # jogo já identificado quando a tip chegou
        try:
            g = _get(f"{S365}/game/?{P365}&gameId={tip['vinculo']['365']}", None, validade=60)["game"]
            tip.setdefault("_jogo_inicio", datetime.fromisoformat(g["startTime"]).astimezone(BRT).strftime("%d/%m %H:%M"))
            return g
        except Exception:
            pass
    if not (tip.get("times") and len(tip["times"]) == 2) and not tip.get("slug"):
        return None
    vistos, cands = set(), []
    for dia in _dias(tip):
        for g in _jogos365(tip.get("esporte"), dia):
            if g["id"] in vistos:
                continue
            vistos.add(g["id"])
            try:
                ini = datetime.fromisoformat(g["startTime"])
            except Exception:
                ini = None
            cands.append((g, g["homeCompetitor"]["name"], g["awayCompetitor"]["name"], ini))
    jogo, ini = _escolher(tip, cands)
    if jogo:
        tip["_jogo_inicio"] = ini.astimezone(BRT).strftime("%d/%m %H:%M")
    return jogo


def _cedo(lado, linha, valor):
    """Decidido antes do fim? Over que já passou da linha = green; Under que já estourou = red (o número só sobe)."""
    if None in (lado, linha, valor):
        return None
    if lado == "exato":
        return -1 if valor > linha else None  # passou do número exato: não volta
    teto = linha + 0.25 if round(linha * 4) % 4 in (1, 3) else linha
    if valor > teto:
        return 1 if lado == "over" else -1
    return None


def _do_time365(tip, g, estat):
    """Estatística do 365scores conta para a tip? Escanteios/cartões DO TIME: só a linha do time da tip."""
    if not tip.get("time"):
        return True  # do jogo: os dois times
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    alvo = casa if _parecido(tip["time"], casa["name"]) >= _parecido(tip["time"], fora["name"]) else fora
    return estat.get("competitorId") == alvo["id"]


def _primeiro_gol(tip, g, fim=True):
    """"X marca o primeiro gol" pelos eventos do 365scores (gols em ordem). 0 x 0 no fim / gol contra primeiro = conferir."""
    gols = sorted((e for e in g.get("events") or [] if (e.get("eventType") or {}).get("id") == 1), key=lambda e: e.get("order") or 0)
    if not gols:
        return ("conferir", "terminou sem gols: confira a regra da casa para 'primeiro gol'") if fim else None
    e = gols[0]
    # CopaWin: gol contra vale como gol do time beneficiado (24/11 Envios 19654, green no bilhete); a fonte já dá o
    # lance para o time beneficiado. Outras casas: conferir
    if tip.get("casa") != "CopaWin" and re.search(r"own|contra", _norm((e.get("eventType") or {}).get("subTypeName") or "")):
        return "conferir", f"o 1º gol foi contra ({e.get('gameTimeDisplay')}): confira na casa"
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    alvo = casa if _parecido(tip.get("time") or "", casa["name"]) >= _parecido(tip.get("time") or "", fora["name"]) else fora
    quem = casa if e.get("competitorId") == casa["id"] else fora if e.get("competitorId") == fora["id"] else None
    if not quem:
        return "conferir", "não deu para saber quem marcou o 1º gol"
    return (1 if quem["id"] == alvo["id"] else -1), f"1º gol: {quem['name']} aos {e.get('gameTimeDisplay')}"


def _primeiro_cartao(tip, g, fim=True):
    """"Primeiro cartão: X" pelos eventos do 365scores (amarelo ou vermelho, em ordem). Sem cartão no fim = conferir."""
    cartoes = sorted((e for e in g.get("events") or [] if (e.get("eventType") or {}).get("id") in (2, 3)),
                     key=lambda e: e.get("order") or 0)
    if not cartoes:
        return ("conferir", "terminou sem cartões: confira a regra da casa para 'primeiro cartão'") if fim else None
    e = cartoes[0]
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    alvo = casa if _parecido(tip.get("time") or "", casa["name"]) >= _parecido(tip.get("time") or "", fora["name"]) else fora
    quem = casa if e.get("competitorId") == casa["id"] else fora if e.get("competitorId") == fora["id"] else None
    if not quem:
        return "conferir", "não deu para saber quem levou o 1º cartão"
    # dois cartões no mesmo minuto para times diferentes: a ordem do 365 pode não ser a da casa
    mesmo_min = [x for x in cartoes if x.get("gameTimeDisplay") == e.get("gameTimeDisplay") and x.get("competitorId") != e.get("competitorId")]
    if mesmo_min:
        return "conferir", f"cartões dos dois times aos {e.get('gameTimeDisplay')}: confira quem foi o 1º"
    return (1 if quem["id"] == alvo["id"] else -1), f"1º cartão: {quem['name']} aos {e.get('gameTimeDisplay')}"


def _escanteios_janela(tip):
    """17/12 (superodd Velvet/Betaro "15 minutos - 1 total de escanteios batidos de 0:00 a 14:59: Mais de 0,5"):
    escanteios (do time, ou do jogo) até o minuto ate_min, pela narração da ESPN ("Corner, Al Hilal. Conceded by ...").
    O minuto da ESPN é o "15'" de 14:00-14:59 -> conta os minutos 1..ate_min."""
    caminho, e, resumo = _achar_jogo(tip)
    if not e or "soccer" not in (caminho or ""):
        return None
    estado = e["status"]["type"].get("state")
    if estado == "pre":
        return None
    resumo = resumo or _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=60)
    narr = sorted(resumo.get("commentary") or [], key=lambda c: c.get("sequence") or 0)
    if not narr:
        return ("conferir", "ESPN sem narração do jogo") if estado == "post" else None
    ate = int(tip.get("ate_min") or 15)

    def minuto(c):
        m = re.match(r"\s*(\d+)", (c.get("time") or {}).get("displayValue") or "")
        return int(m.group(1)) if m else None
    passou = estado == "post" or any((minuto(c) or 0) > ate for c in narr)
    comps = e["competitions"][0].get("competitors") or []
    nomes = [c["team"].get("displayName", "") for c in comps]
    alvo = max(nomes, key=lambda n: _parecido(tip.get("time") or "", n)) if tip.get("time") and nomes else None
    n = 0
    for c in narr:
        mm = re.match(r"\s*Corner,\s*(.+?)\.\s*Conceded", c.get("text") or "")
        if not mm or (minuto(c) or 99) > ate:
            continue
        if alvo:
            dono = max(nomes, key=lambda x: _parecido(mm.group(1), x))
            if _parecido(mm.group(1), dono) < 0.6:
                return "conferir", f"escanteio de '{mm.group(1)}' (não sei de qual time)"
            if dono != alvo:
                continue
        n += 1
    linha, lado = float(tip["linha"]), tip.get("lado")
    if lado == "over" and n > linha:
        return 1, f"{n} escanteio(s) até os {ate} min"
    if not passou:
        return None
    if n == linha:
        return 0, f"{n} escanteio(s) até os {ate} min"
    return (1 if (n > linha) == (lado == "over") else -1), f"{n} escanteio(s) até os {ate} min"


def _primeiro_td(tip):
    """21/12 (Track 13104 Betonline "Kenneth Walker First Touchdown Scorer"): 1º touchdown do jogo pelos lances do 365scores
    (evento 16, em ordem; playerId = quem marcou, o passador vem em extraPlayers). A ESPN bloqueia o servidor. Red só com o
    jogador na tabela de estatísticas (jogou); se não aparece = conferir (a casa costuma devolver)."""
    g = _achar365(tip)
    if not g:
        return None
    g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=60)["game"]
    if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
        return "conferir", "jogo cancelado/adiado"
    if g.get("statusGroup") not in (3, 4):
        return None
    fim = g["statusGroup"] == 4
    lances = sorted(g.get("events") or [], key=lambda e: e.get("order") or 0)
    k = next((i for i, e in enumerate(lances) if (e.get("eventType") or {}).get("id") == 16), None)
    if k is None:
        return ("conferir", "terminou sem touchdown: confira a regra da casa") if fim else None
    if not fim and k == len(lances) - 1:
        return None  # acabou de sair: espera o próximo lance (a revisão do vídeo pode anular)
    membros = {m.get("id"): m for m in g.get("members") or []}
    autor = membros.get(lances[k].get("playerId"))
    if not autor:
        return ("conferir", "365scores não diz quem marcou o 1º touchdown") if fim else None
    eh = lambda m: any(_mesmo_nome(tip["jogador"], m.get(c) or "") for c in ("name", "shortName"))
    txt = f"1º touchdown: {autor.get('name')}"
    if eh(autor):
        return 1, txt
    ids = {m["id"] for m in membros.values() if eh(m)}
    if len(ids) != 1:
        return ("conferir", f"{tip['jogador']} não encontrado no 365scores ({txt})") if fim else None
    if not _tem_id([(g[l].get("lineups") or {}).get("playersStatistics") for l in ("homeCompetitor", "awayCompetitor")],
                   next(iter(ids))):
        return ("conferir", f"não sei se {tip['jogador']} jogou ({txt})") if fim else None
    return -1, txt


def _tem_id(x, jid):
    """O id do jogador aparece em algum lugar da tabela de estatísticas do 365scores?"""
    if isinstance(x, dict):
        return any(k in ("id", "playerId", "athleteId", "entityId") and v == jid or _tem_id(v, jid) for k, v in x.items())
    return isinstance(x, list) and any(_tem_id(v, jid) for v in x)


def _primeiro_escanteio(tip):
    """08/12 (superodd br365 "1º escanteio: Sevilla"): pela narração da ESPN ("Corner, Malaga. Conceded by ..."),
    em ordem. O 365scores não tem escanteio nos lances. Saiu o 1º = decidido; acabou sem escanteio = conferir."""
    caminho, e, resumo = _achar_jogo(tip)
    if not e or "soccer" not in (caminho or ""):
        return None
    estado = e["status"]["type"].get("state")
    if estado == "pre":
        return None
    resumo = resumo or _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=60)
    narr = sorted(resumo.get("commentary") or [], key=lambda c: c.get("sequence") or 0)
    esc = [(m.group(1), (c.get("time") or {}).get("displayValue") or "")
           for c in narr if (m := re.match(r"\s*Corner,\s*(.+?)\.\s*Conceded", c.get("text") or ""))]
    if not esc:
        if estado == "post":
            return ("conferir", "sem escanteio na narração da ESPN") if narr else ("conferir", "ESPN sem narração do jogo")
        return None
    quem, minuto = esc[0]
    # 28/12 br365 "1º tempo - primeiro escanteios: Porto": se o 1º do jogo só saiu no 2º tempo, a regra da casa não é certa
    if tip.get("periodo") == "1t" and int((re.match(r"\d+", minuto) or [99])[0]) > 45:
        return "conferir", f"sem escanteio no 1º tempo (o 1º foi aos {minuto or '?'})"
    comps = e["competitions"][0].get("competitors") or []
    nomes = [c["team"].get("displayName", "") for c in comps]
    if len(nomes) != 2:
        return "conferir", "não achei os times na ESPN"
    alvo = max(nomes, key=lambda n: _parecido(tip.get("time") or "", n))
    dono = max(nomes, key=lambda n: _parecido(quem, n))
    if _parecido(quem, dono) < 0.6 or _parecido(tip.get("time") or "", alvo) < 0.6:
        return "conferir", f"1º escanteio: '{quem}' aos {minuto} (não sei de qual time)"
    return (1 if dono == alvo else -1), f"1º escanteio: {dono} aos {minuto}"


def _gol_contra(tip, g, fim=True):
    """"Gol contra: Sim/Não" pelos eventos do 365scores (gol com subtipo "Gol Contra")."""
    contra = [e for e in g.get("events") or [] if (e.get("eventType") or {}).get("id") == 1
              and re.search(r"contra|own", _norm((e.get("eventType") or {}).get("subTypeName") or ""))]
    if contra:
        return (1 if tip.get("sim") else -1), f"gol contra aos {contra[0].get('gameTimeDisplay')}"
    if not fim:
        return None
    return (-1 if tip.get("sim") else 1), "sem gol contra no jogo"


def _metade_produtiva(tip):
    """Basquete "Parte mais produtiva": pontos do 1º tempo (Q1+Q2) x 2º tempo (Q3+Q4) pela ESPN. Prorrogação ou empate
    = conferir (a regra muda de casa para casa)."""
    if tip.get("esporte") not in ("basketball", None):
        return None
    caminho, e, resumo = _achar_jogo(tip)
    if not e:
        return None
    if e["status"]["type"].get("state") != "post":
        return None
    comps = (resumo or {}).get("header", {}).get("competitions", [{}])[0].get("competitors", [])
    try:
        quartos = [[float(x.get("displayValue") or x.get("value")) for x in c.get("linescores") or []] for c in comps]
    except (TypeError, ValueError):
        return "conferir", "sem o placar de cada quarto"
    if len(quartos) != 2 or any(len(q) < 4 for q in quartos):
        return "conferir", "sem o placar de cada quarto"
    if any(len(q) > 4 for q in quartos):
        return "conferir", "teve prorrogação: confira na casa se conta no 2º tempo"
    t1 = sum(q[0] + q[1] for q in quartos)
    t2 = sum(q[2] + q[3] for q in quartos)
    txt = f"1º tempo {t1:g} pontos x 2º tempo {t2:g}"
    if t1 == t2:
        return ("conferir", f"{txt}: empate, confira na casa") if tip.get("escolha") != "empate" else (1, txt)
    melhor = "1" if t1 > t2 else "2"
    return (1 if tip.get("escolha") == melhor else -1), txt


def _entradas_365(g):
    """{n: (casa, fora)} das entradas já jogadas (365scores: "1ª Entrada"...; -1 = ainda não jogada)."""
    saida = {}
    for st in g.get("stages") or []:
        m = re.match(r"(\d+)ª Entrada", st.get("name") or "")
        h, a = st.get("homeCompetitorScore"), st.get("awayCompetitorScore")
        if m and h is not None and a is not None and h >= 0 and a >= 0:
            saida[int(m.group(1))] = (float(h), float(a))
    return saida


def _cinco_entradas(tip):
    """Beisebol, innings 1 a 5: decide quando a 6ª entrada começou (ou o jogo acabou)."""
    g = _achar365(tip)
    if not g:
        return None
    if re.search(r"adiad|cancel|abandon", g.get("statusText") or "", re.I):
        return 0, "jogo cancelado/adiado"
    ent = _entradas_365(g)
    acabou = g.get("statusGroup") == 4
    if not all(i in ent for i in range(1, 6)) or not (acabou or 6 in ent or
                                                     re.search(r"(?:[6-9]|1\d)ª", g.get("statusText") or "")):
        if acabou:
            return "conferir", "o 365scores não tem o placar das 5 primeiras entradas"
        return None
    h, a = sum(ent[i][0] for i in range(1, 6)), sum(ent[i][1] for i in range(1, 6))
    home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
    tip.setdefault("_jogo_inicio", datetime.fromisoformat(g["startTime"]).astimezone(BRT).strftime("%d/%m %H:%M"))
    return _liquidar_placar(tip, {home: h, away: a}, f"{home} {h:g} x {a:g} {away} (innings 1 a 5)")


def _placar_90(g):
    """24/12 (Goztepe 0x0 nos 90 min, Corum fez aos 97' na prorrogação): placar do tempo normal no 365scores. Durante a
    prorrogação o estágio "Fim dos 90 Minutos" diz 0x0, mas depois do jogo ele passa a mostrar o placar FINAL (0x1). Com
    prorrogação: final menos os gols da prorrogação (lances de gol do estágio dela). None = sem prorrogação ou não sei."""
    est = {s.get("name"): s for s in g.get("stages") or []}
    f90 = est.get("Fim dos 90 Minutos")
    if not f90 or f90.get("homeCompetitorScore") is None:
        return None
    pr = est.get("Prorrogação")
    if not pr:
        return float(f90["homeCompetitorScore"]), float(f90["awayCompetitorScore"])
    hid, aid = g["homeCompetitor"].get("id"), g["awayCompetitor"].get("id")
    fh = float((est.get("Atual") or pr).get("homeCompetitorScore") or 0)
    fa = float((est.get("Atual") or pr).get("awayCompetitorScore") or 0)
    gols = [e for e in g.get("events") or [] if (e.get("eventType") or {}).get("id") == 1]
    if not gols and fh + fa > 0:
        return None   # sem os lances não dá para separar
    eh = sum(1 for e in gols if e.get("stageId") == pr.get("id") and e.get("competitorId") == hid)
    ea = sum(1 for e in gols if e.get("stageId") == pr.get("id") and e.get("competitorId") == aid)
    return fh - eh, fa - ea


def _cedo365(tip, g):
    """Jogo ao vivo no 365scores: liquida o que já não tem volta."""
    if tip.get("periodo") == "1t" and g.get("sportId") == 1 and tip.get("tipo") in (
            "total", "time_total", "vencedor", "dnb", "chance_dupla", "ambas", "empate", "handicap", "sem_sofrer"):
        # futebol, aposta do 1º TEMPO: o intervalo já passou -> decide pelo placar do intervalo, sem esperar o jogo
        # acabar (04/11 Envios 6451: Seoul 0x0 no 1º tempo e o red só sairia no fim do jogo)
        est = {st.get("name"): (st.get("homeCompetitorScore"), st.get("awayCompetitorScore")) for st in g.get("stages") or []}
        iv = est.get("Intervalo")
        # decide assim que o 1º tempo ACABA: status "Intervalo" ou já no 2º tempo (pedido do usuário, 04/11)
        segundo = re.search(r"interv", g.get("statusText") or "", re.I) or \
            ((g.get("gameTime") or 0) >= 47 and not re.search(r"1º tempo|primeiro tempo", g.get("statusText") or "", re.I))
        if iv and None not in iv and min(iv) >= 0 and segundo:
            home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
            r = _liquidar_placar(tip, {home: float(iv[0]), away: float(iv[1])},
                                 f"{home} {iv[0]:g} x {iv[1]:g} {away} (1º tempo)")
            return r if r and isinstance(r[0], (int, float)) else None
        return None
    if tip.get("periodo") == "1t" and g.get("sportId") == 2 and tip.get("tipo") in (
            "total", "time_total", "vencedor", "handicap"):
        # 14/12 (dono: "isso ja acabou o HT, precisa liquidar", Howard x Towson NCAA Under 63.5 1º tempo): basquete do
        # 1º tempo decide no intervalo. Universitário = "Primeiro Tempo" terminado; NBA etc. = Q1 e Q2 terminados
        est = {st.get("name"): st for st in g.get("stages") or []}
        pt, q1, q2 = est.get("Primeiro Tempo"), est.get("Q1"), est.get("Q2")
        if pt and pt.get("isEnded"):
            iv = (pt.get("homeCompetitorScore"), pt.get("awayCompetitorScore"))
        elif q1 and q2 and q2.get("isEnded"):
            iv = (q1.get("homeCompetitorScore"), q2.get("homeCompetitorScore"), q1.get("awayCompetitorScore"),
                  q2.get("awayCompetitorScore"))
            iv = None if None in iv or min(iv) < 0 else (iv[0] + iv[1], iv[2] + iv[3])
        else:
            iv = None
        if iv and None not in iv and min(iv) >= 0:
            home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
            r = _liquidar_placar(tip, {home: float(iv[0]), away: float(iv[1])},
                                 f"{home} {iv[0]:g} x {iv[1]:g} {away} (1º tempo)")
            return r if r and isinstance(r[0], (int, float)) else None
        # 23/12 (dono, Seton Hall x St. John's "Menos de 35.5" do time no 1º tempo com 42 já feitos): com o 1º tempo ROLANDO,
        # Over que já passou / Under que já estourou decide na hora (o placar só sobe)
        if tip.get("tipo") in ("total", "time_total") and (pp := _placar_parcial(tip, g)):
            home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
            r = _liquidar_placar(tip, {home: pp[0], away: pp[1]}, f"{home} {pp[0]:g} x {pp[1]:g} {away} (1º tempo)")
            if r and isinstance(r[0], (int, float)) and \
                    ((tip.get("lado") == "over" and r[0] > 0) or (tip.get("lado") == "under" and r[0] < 0)):
                return r[0], r[1] + " (ao vivo)"
        return None
    if tip.get("set") and tip.get("tipo") in ("total", "handicap", "vencedor", "time_total"):
        # aposta de UM set (vôlei/tênis): o set seguinte começou -> aquele set acabou, decide já
        # (07/11 Oca 9443 "1º set Over 45.5": 25x23 e o green só sairia no fim do jogo)
        est = {st.get("name"): (st.get("homeCompetitorScore"), st.get("awayCompetitorScore")) for st in g.get("stages") or []}
        s, prox = est.get(f"{tip['set']}º set"), est.get(f"{tip['set'] + 1}º set")
        if s and prox and None not in s and None not in prox and min(s) >= 0 and min(prox) >= 0:
            home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
            r = _liquidar_placar(tip, {home: float(s[0]), away: float(s[1])},
                                 f"{home} {s[0]:g} x {s[1]:g} {away} ({tip['set']}º set)")
            return r if r and isinstance(r[0], (int, float)) else None
        return None
    if tip.get("periodo") in ("1t", "5inn") or tip.get("set"):
        return None
    tipo = tip.get("tipo")
    if tipo == "primeiro_gol":  # saiu o 1º gol: já está decidido
        r = _primeiro_gol(tip, g, fim=False)
        return r if r and isinstance(r[0], (int, float)) else None
    if tipo == "pag_antecipado":  # o time fez o 1º gol: pago na hora (senão espera o fim)
        r = _primeiro_gol(tip, g, fim=False)
        return (1, f"pagamento antecipado: {r[1]}") if r and isinstance(r[0], (int, float)) and r[0] > 0 else None
    if tipo == "primeiro_cartao":  # saiu o 1º cartão: já está decidido
        r = _primeiro_cartao(tip, g, fim=False)
        return r if r and isinstance(r[0], (int, float)) else None
    if tipo == "gol_contra":  # saiu gol contra: já está decidido
        r = _gol_contra(tip, g, fim=False)
        return r if r and isinstance(r[0], (int, float)) else None
    h, a = g["homeCompetitor"].get("score"), g["awayCompetitor"].get("score")
    if h is None or a is None or h < 0 or a < 0:
        return None
    home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
    # 24/12 (dono: "esse jogo foi pra PRORROGAÇÃO. Normalmente nenhuma casa conta a prorrogação"; Goztepe 0x0 nos 90 min,
    # Corum fez aos 97' e o "Corum Menos de 0.5" virou red ao vivo): futebol com o placar "Fim dos 90 Minutos" = o jogo das
    # casas já acabou -> liquida tudo por esse placar (o gol da prorrogação não conta)
    f90 = _placar_90(g) if g.get("sportId") == 1 else None
    if f90 and min(f90) >= 0 and tipo != "classificar" \
            and not re.search(r"prorroga|classific|\bpassa\b", f"{tip.get('mercado') or ''} {tip.get('texto') or ''}", re.I):
        r = _liquidar_placar(tip, {home: float(f90[0]), away: float(f90[1])},
                             f"{home} {f90[0]:g} x {f90[1]:g} {away} (90 min; a prorrogação não conta)")
        return r if r and isinstance(r[0], (int, float)) else None
    txt = f"{home} {h:g} x {a:g} {away} (ao vivo)"
    if tipo == "total":
        d = _cedo(tip.get("lado"), tip.get("linha"), h + a)
    elif tipo == "time_total":
        alvo_home = _parecido(tip.get("time") or "", home) >= _parecido(tip.get("time") or "", away)
        d = _cedo(tip.get("lado"), tip.get("linha"), h if alvo_home else a)
    elif tipo == "ambas":
        d = (1 if tip.get("sim", True) else -1) if h > 0 and a > 0 else None
    elif tipo == "sem_sofrer":  # "X vence sem sofrer gols": o adversário marcou = já perdeu
        alvo_home = _parecido(tip.get("time") or "", home) >= _parecido(tip.get("time") or "", away)
        d = -1 if (a if alvo_home else h) > 0 else None
    elif tipo in ("escanteios", "cartoes"):
        st = _stats365(g, 60)
        nomes = ("Escanteios",) if tipo == "escanteios" else \
            ("Cartões amarelos",) if tip.get("amarelos") else ("Cartões amarelos", "Cartões vermelhos")
        vals = [float(x["value"]) for x in st if x.get("name") in nomes and str(x.get("value", "")).replace(".", "").isdigit()
                and _do_time365(tip, g, x)]
        if not vals:
            return None
        d, txt = _cedo(tip.get("lado"), tip.get("linha"), sum(vals)), f"{sum(vals):g} {tipo} (ao vivo)"
    elif tipo in ("total_sets", "total_games"):
        sets = [(s["homeCompetitorScore"], s["awayCompetitorScore"]) for s in g.get("stages") or []
                if re.match(r"\d+º set", s.get("name") or "") and (s.get("homeCompetitorScore") or -1) >= 0]
        # sets que JÁ EXISTEM: os terminados + o que está em andamento com ponto marcado (o 4º set começou = o jogo tem
        # pelo menos 4 sets: "Sets exatos 3"/Under 3.5 já perderam; Over 3.5 já ganhou)
        v = len([s for s in g.get("stages") or [] if re.match(r"\d+º set", s.get("name") or "")
                 and (s.get("isEnded") or (s.get("homeCompetitorScore") or 0) + (s.get("awayCompetitorScore") or 0) > 0)]) \
            if tipo == "total_sets" else sum(x + y for x, y in sets)
        d, txt = _cedo(tip.get("lado"), tip.get("linha"), v), f"{v:g} {'sets' if tipo == 'total_sets' else 'games'} (ao vivo)"
    else:
        return None
    return (d, txt) if d is not None else None


def _divergencia_cartoes(tip, g, total):
    # Lances podem incluir comissão técnica. Usar só como sinal de revisão.
    if not tip.get("lado") or tip.get("linha") is None or tip.get("periodo", "ft") != "ft":
        return None
    times = {g["homeCompetitor"]["id"], g["awayCompetitor"]["id"]}
    tipos = {"cartão amarelo"} if tip.get("amarelos") else {"cartão amarelo", "cartão vermelho"}
    n = sum(1 for e in g.get("events") or [] if e.get("competitorId") in times and
            ((e.get("eventType") or {}).get("name") or "").lower() in tipos and _do_time365(tip, g, e))
    if n <= total or _liquidar(tip["lado"], tip["linha"], total) == _liquidar(tip["lado"], tip["linha"], n):
        return None
    inicio = g.get("startTime") or (tip.get("vinculo") or {}).get("inicio")
    if inicio and datetime.now(timezone.utc) - datetime.fromisoformat(inicio.replace("Z", "+00:00")).astimezone(timezone.utc) < timedelta(hours=3):
        return ("aguardar",)
    return "conferir", f"Cartões: {total:g} na estatística e {n} nos lances"


def _resultado365(tip):
    """Mercados de jogo/time pelo 365scores. None = não achou o jogo (tenta a ESPN); ('aguardar',) = não acabou."""
    g = _achar365(tip)
    if not g:
        return None
    g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=120)["game"]
    if tip.get("quarto") and tip.get("tipo") in ("total", "time_total", "handicap", "vencedor", "empate", "dnb"):
        # 14/12 (dono: "isso é no 2° periodo"): aposta de UM período (hóquei P1-P3) / quarto (basquete Q1-Q4): só o
        # placar daquele período, decidido quando o período seguinte começa (ou o jogo acaba); Over que passou e Under
        # que estourou dentro do período já decidem
        q = int(tip["quarto"])
        est = {x.get("name"): x for x in g.get("stages") or []}
        pre = "P" if f"P{q}" in est else "Q"
        s_, prox = est.get(f"{pre}{q}"), est.get(f"{pre}{q + 1}")
        sc = lambda x: ((x or {}).get("homeCompetitorScore"), (x or {}).get("awayCompetitorScore"))
        if not s_ or None in sc(s_) or min(sc(s_)) < 0:
            if g.get("statusGroup") == 4:
                return "conferir", f"placar do {q}º período não disponível"
            return ("aguardar",)
        home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
        h, a_ = (float(v) for v in sc(s_))
        nome_p = f"{q}º período" if pre == "P" else f"{q}º quarto"
        r = _liquidar_placar(tip, {home: h, away: a_}, f"{nome_p}: {home} {h:g} x {a_:g} {away}")
        acabou = g.get("statusGroup") == 4 or s_.get("isEnded") or \
            (prox and None not in sc(prox) and min(sc(prox)) >= 0)
        if acabou:
            return r
        if r and isinstance(r[0], (int, float)) and tip.get("tipo") in ("total", "time_total") and \
                ((tip.get("lado") == "over" and r[0] > 0) or (tip.get("lado") == "under" and r[0] < 0)):
            return r[0], r[1] + " (ao vivo)"
        return ("aguardar",)
    if g.get("statusGroup") != 4:
        if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
            return 0, "jogo cancelado/adiado"
        if g.get("statusGroup") == 3:  # ao vivo: Over que passou da linha / Under que estourou já está decidido
            return _cedo365(tip, g) or ("aguardar",)
        return ("aguardar",)
    home, away = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
    estagio = {s.get("name"): (s.get("homeCompetitorScore"), s.get("awayCompetitorScore")) for s in g.get("stages") or []}
    ft = (_placar_90(g) if g.get("sportId") == 1 and "Fim dos 90 Minutos" in estagio else None) \
        or estagio.get("Fim dos 90 Minutos") or (g["homeCompetitor"].get("score"), g["awayCompetitor"].get("score"))
    if g.get("sportId") == 1 and "Prorrogação" in estagio:
        tip["_prorrog"] = True   # 24/12: o Flashscore soma a prorrogação -> a conferência com ele não vale aqui
    if tip.get("periodo") == "1t":
        ft = estagio.get("Intervalo") or estagio.get("Primeiro Tempo") or (estagio.get("Q1") and estagio.get("Q2") and
                                           (estagio["Q1"][0] + estagio["Q2"][0], estagio["Q1"][1] + estagio["Q2"][1]))
        if not ft:
            return "conferir", "placar do 1º tempo não disponível"
    if tip.get("set"):  # "1st set - total pontos": o placar (em pontos/games) daquele set
        s = estagio.get(f"{tip['set']}º set")
        if not s or s[0] is None or s[0] < 0:
            return "conferir", f"placar do {tip['set']}º set não disponível"
        ft = s
    placar = {home: float(ft[0]), away: float(ft[1])}
    txt = f"{home} {ft[0]:g} x {ft[1]:g} {away}" + (f" ({tip['set']}º set)" if tip.get("set") else "")
    tipo = tip.get("tipo")
    sets = [(s["homeCompetitorScore"], s["awayCompetitorScore"]) for s in g.get("stages") or []
            if re.match(r"\d+º set", s.get("name") or "") and (s.get("homeCompetitorScore") or -1) >= 0]
    if tipo == "classificar":  # 10/12 "Palmeiras para qualificar" (Copa Intercontinental): quem passa de fase, com
        # prorrogação/pênaltis/agregado -> o 365scores marca o time com isQualified; sem essa marca = conferir (nada de chute)
        q = [g["homeCompetitor"].get("isQualified"), g["awayCompetitor"].get("isQualified")]
        if q.count(True) != 1:
            return "conferir", f"365scores não diz quem se classificou ({txt})"
        alvo_home = _parecido(tip.get("time") or "", home) >= _parecido(tip.get("time") or "", away)
        return (1 if q[0 if alvo_home else 1] else -1), f"{home if q[0] else away} se classificou ({txt})"
    if _abandonado(tip, float(ft[0]), float(ft[1])):
        frac, motivo = _liquidar_abandonado(tip, float(ft[0]) + float(ft[1]), sum(x + y for x, y in sets))
        return frac, f"{motivo} ({txt})" if frac != "conferir" else motivo
    if tipo == "total_sets":
        return _liquidar(tip.get("lado"), tip.get("linha"), len(sets)), f"{len(sets)} sets ({txt})"
    if tipo in ("total_games", "handicap_games"):
        if not sets:
            return "conferir", "games dos sets não disponíveis"
        gh, ga = sum(s[0] for s in sets), sum(s[1] for s in sets)
        if tipo == "total_games":
            return _liquidar(tip.get("lado"), tip.get("linha"), gh + ga), f"{gh + ga:g} games"
        alvo_home = _parecido(tip.get("time") or "", home) >= _parecido(tip.get("time") or "", away)
        dif = (gh - ga) if alvo_home else (ga - gh)
        return _liquidar("over", -tip["handicap"], dif), f"games {gh:g} x {ga:g}"
    if tipo in ("booking_vencedor", "booking_total"):
        # pontos de cartão: amarelo 10, vermelho 25 (por time, no 365scores)
        st = _stats365(g, 300)
        casa, fora = g["homeCompetitor"], g["awayCompetitor"]
        pts = {casa["id"]: 0.0, fora["id"]: 0.0}
        achou = False
        for x in st:
            if x.get("name") in ("Cartões amarelos", "Cartões vermelhos") and x.get("competitorId") in pts \
                    and str(x.get("value", "")).replace(".", "").isdigit():
                pts[x["competitorId"]] += float(x["value"]) * (10 if x["name"] == "Cartões amarelos" else 25)
                achou = True
        if not achou:
            return "conferir", "cartões por time não disponíveis"
        resumo = f"pontos de cartão: {casa['name']} {pts[casa['id']]:g} x {pts[fora['id']]:g} {fora['name']} ({txt})"
        if tipo == "booking_total":
            return _liquidar(tip.get("lado"), tip.get("linha"), sum(pts.values())), resumo
        if tip.get("time") == "empate":
            return (1 if pts[casa["id"]] == pts[fora["id"]] else -1), resumo
        alvo, outro = (casa, fora) if _parecido(tip.get("time") or "", casa["name"]) >= _parecido(tip.get("time") or "", fora["name"]) \
            else (fora, casa)
        return (1 if pts[alvo["id"]] > pts[outro["id"]] else -1), resumo
    if tipo in ("handicap_escanteios", "handicap_cartoes"):
        st = _stats365(g, 300)
        nome = "Escanteios" if tipo == "handicap_escanteios" else "Cartões amarelos"
        por_time = {x.get("competitorId"): float(x["value"]) for x in st
                    if x.get("name") == nome and str(x.get("value", "")).replace(".", "").isdigit()}
        # Velvetspin conta o VERMELHO como 2 cartões no handicap de cartões (21/11 Lemos 17776: Hoffenheim -1 com
        # 2 amarelos + 1 vermelho x 2 amarelos do Frankfurt = 4 x 2, a casa pagou green)
        if tipo == "handicap_cartoes" and tip.get("casa") in ("Velvetspin", "Betgreen"):
            for x in st:
                if x.get("name") == "Cartões vermelhos" and str(x.get("value", "")).replace(".", "").isdigit() \
                        and x.get("competitorId") in por_time:
                    por_time[x["competitorId"]] += 2 * float(x["value"])
            nome = "Cartões (vermelho = 2, regra da Velvetspin)"
        casa, fora = g["homeCompetitor"], g["awayCompetitor"]
        if casa["id"] not in por_time or fora["id"] not in por_time:
            return "conferir", f"{nome.lower()} por time não disponíveis"
        alvo, outro = (casa, fora) if _parecido(tip.get("time") or "", casa["name"]) >= _parecido(tip.get("time") or "", fora["name"]) \
            else (fora, casa)
        # 28/12 CopaWin "Handicap europeu de cartões": o VERMELHO também conta. Nas 13 apostas marcadas à mão, só os amarelos erravam
        # 2 (Track 9784 e 12246) e com o vermelho batem todas, valendo 1 ou 2. Os dois pesos discordam = conferir
        if tipo == "handicap_cartoes" and tip.get("casa") == "CopaWin" and tip.get("europeu"):
            verm = {x.get("competitorId"): float(x["value"]) for x in st
                    if x.get("name") == "Cartões vermelhos" and str(x.get("value", "")).replace(".", "").isdigit()}
            va, vo = verm.get(alvo["id"], 0.0), verm.get(outro["id"], 0.0)
            txt_c = f"cartões: {alvo['name']} {por_time[alvo['id']]:g} amarelos + {va:g} vermelhos x " \
                    f"{por_time[outro['id']]:g} amarelos + {vo:g} vermelhos {outro['name']}"
            ganhou = {por_time[alvo["id"]] + k * va - por_time[outro["id"]] - k * vo + tip["handicap"] > 0 for k in (1, 2)}
            if len(ganhou) > 1:
                return "conferir", txt_c + " (depende de quanto a casa conta o vermelho)"
            return (1 if ganhou.pop() else -1), txt_c
        dif = por_time[alvo["id"]] - por_time[outro["id"]]
        if tip.get("europeu") and dif + tip["handicap"] == 0:
            return -1, f"{nome.lower()}: {alvo['name']} {por_time[alvo['id']]:g} x {por_time[outro['id']]:g} {outro['name']} (empate no handicap europeu)"
        return _liquidar("over", -tip["handicap"], dif), \
            f"{nome.lower()}: {alvo['name']} {por_time[alvo['id']]:g} x {por_time[outro['id']]:g} {outro['name']} ({txt})"
    if tipo in ("escanteios", "cartoes"):
        st = _stats365(g, 300)
        nomes = ("Escanteios",) if tipo == "escanteios" else \
            ("Cartões amarelos",) if tip.get("amarelos") else ("Cartões amarelos", "Cartões vermelhos")
        vals = [float(x["value"]) for x in st if x.get("name") in nomes and str(x.get("value", "")).replace(".", "").isdigit()
                and _do_time365(tip, g, x)]
        if not vals:
            return "conferir", f"{tipo} não disponíveis"
        if tipo == "cartoes" and (revisao := _divergencia_cartoes(tip, g, sum(vals))):
            return revisao
        rot = "escanteios" if tipo == "escanteios" else "cartões"
        por_time = {}  # de cada time, para não confundir com o placar de gols
        for x in st:
            if x.get("name") in nomes and str(x.get("value", "")).replace(".", "").isdigit():
                por_time[x.get("competitorId")] = por_time.get(x.get("competitorId"), 0) + float(x["value"])
        ch, cf = g["homeCompetitor"]["id"], g["awayCompetitor"]["id"]
        fs = _cantos_cartoes_fs_jogo(tip, g)
        # números diferentes mas o MESMO resultado nas duas fontes (05/11 Estrela Vermelha: 365 2x4, Flashscore 2x5 e as
        # duas tips eram green): decide; só espera se o resultado muda conforme a fonte
        if fs and ch in por_time and cf in por_time and (por_time[ch], por_time[cf]) != fs and tip.get("lado"):
            if tip.get("time"):
                eh_casa = _parecido(tip["time"], g["homeCompetitor"]["name"]) >= _parecido(tip["time"], g["awayCompetitor"]["name"])
                val_fs = fs[0] if eh_casa else fs[1]
            else:
                val_fs = fs[0] + fs[1]
            if _liquidar(tip["lado"], tip.get("linha"), sum(vals)) == _liquidar(tip["lado"], tip.get("linha"), val_fs):
                fs = None
        if fs and ch in por_time and cf in por_time and (por_time[ch], por_time[cf]) != fs:
            # 365 e Flashscore discordam: logo após o apito um deles ainda não atualizou -> espera (até 3 h do início)
            inicio = (tip.get("vinculo") or {}).get("inicio")
            if not inicio or datetime.now(timezone.utc) - datetime.fromisoformat(inicio) < timedelta(hours=3):
                log.info(f"Resultados: {tipo} 365 {por_time[ch]:g}x{por_time[cf]:g} ≠ Flashscore {fs[0]:g}x{fs[1]:g}: aguardando")
                return ("aguardar",)
            return "conferir", f"{rot}: 365scores {por_time[ch]:g} x {por_time[cf]:g} e Flashscore {fs[0]:g} x {fs[1]:g}"
        detalhe =f"{home} {por_time[ch]:g} x {por_time[cf]:g} {away} · " if ch in por_time and cf in por_time else ""
        return _liquidar(tip.get("lado"), tip.get("linha"), sum(vals)), \
            f"{sum(vals):g} {rot} ({detalhe}placar {ft[0]:g} x {ft[1]:g})"
    if tipo == "primeiro_gol":
        r = _primeiro_gol(tip, g)
        return (r[0], f"{r[1]} ({txt})") if isinstance(r[0], (int, float)) else r
    if tipo == "primeiro_cartao":
        r = _primeiro_cartao(tip, g)
        return (r[0], f"{r[1]} ({txt})") if isinstance(r[0], (int, float)) else r
    if tipo == "gol_contra":
        r = _gol_contra(tip, g)
        return (r[0], f"{r[1]} ({txt})") if isinstance(r[0], (int, float)) else r
    return _liquidar_placar(tip, placar, txt)


# ---------------- Flashscore (3ª fonte: ligas pequenas, juvenis, ITF...) ----------------

FS = "https://local-global.flashscore.ninja/2/x/feed/f_{esporte}_{dia}_3_pt_1"
SPORTFS = {"soccer": [1], "tennis": [2], "basketball": [3], "hockey": [4], "handball": [7], "volleyball": [12], "cricket": [13],
           None: [1, 3, 4, 2, 7, 12]}


def _jogosFS(esporte, dia):
    """Jogos do dia no Flashscore: [{id, casa, fora, fim, placar, partes}] (partes = 1º/2º tempo ou sets)."""
    hoje = datetime.now(timezone(timedelta(hours=-3))).date()
    desloc = (dia.date() - hoje).days
    if not -7 <= desloc <= 7:
        return []
    saida = []
    for sid in SPORTFS.get(esporte, SPORTFS[None]):
        try:
            texto = _feed_fs(sid, desloc)
        except Exception:
            continue
        # 19/12 (dono: "tá tudo muito lento"): a lista (~1 MB) era desmontada de novo a cada tip a cada segundo (aba Ao
        # vivo): desmonta 1x por download e entrega cópias
        ja = _fs_lido.get((sid, desloc))
        if ja and ja[0] is texto:
            saida += [dict(g) for g in ja[1]]
            continue
        n0 = len(saida)
        liga = ""
        for rec in texto.split("~"):
            if rec.startswith("ZA÷"):   # 28/12: cabeçalho da liga ("ICELAND: Premier League") vem antes dos jogos dela
                liga = rec[3:].split("¬", 1)[0]
                continue
            if not rec.startswith("AA÷"):
                continue
            c = dict(p.split("÷", 1) for p in rec.split("¬") if "÷" in p)
            partes = [(c.get(a), c.get(b)) for a, b in (("BA", "BB"), ("BC", "BD"), ("BE", "BF"), ("BG", "BH"), ("BI", "BJ"))]
            inicio = datetime.fromtimestamp(int(c["AD"]), tz=timezone.utc) if c.get("AD", "").isdigit() else None
            saida.append({"id": c.get("AA"), "casa": c.get("AE", ""), "fora": c.get("AF", ""), "fim": c.get("AB") == "3",
                          "inicio": inicio,
                          "placar": (c.get("AG"), c.get("AH")), "partes": partes, "esporte": sid, "vencedor": c.get("AS"),
                          "liga": liga, "fase": c.get("AC"), "minuto": c.get("BX")})
        _fs_lido[(sid, desloc)] = (texto, [dict(g) for g in saida[n0:]])
    return saida


_fs_lido = {}  # (esporte, dia) -> (texto baixado, jogos já desmontados)

# 28/12 (dono: "pq a logo do esporte ainda aparece como troféu?" / "o timer tem que aparecer em tudo"): jogo só do Flashscore
# no Ao vivo do Track -> esporte pelo nº da lista, liga pelo cabeçalho e relógio pela fase (AC) + minuto (BX)
FS_ESP = {1: "soccer", 2: "tennis", 3: "basketball", 4: "hockey", 7: "handball", 12: "volleyball"}
FS_FASE = {"12": "1º tempo", "38": "intervalo", "13": "2º tempo", "6": "prorrogação", "7": "pênaltis",
           "22": "1º quarto", "23": "2º quarto", "24": "3º quarto", "25": "4º quarto", "46": "intervalo",
           "14": "1º período", "15": "2º período", "16": "3º período", "8": "set 1", "9": "set 2", "10": "set 3",
           "11": "set 4", "17": "set 1", "18": "set 2", "19": "set 3", "20": "set 4", "21": "set 5"}


def _fs_liga(j):
    lg = j.get("liga") or ""
    return lg.split(": ", 1)[1] + f" ({lg.split(':', 1)[0].title()})" if ": " in lg else lg


def _fs_relogio(j):
    f, m = FS_FASE.get(str(j.get("fase") or "")), str(j.get("minuto") or "").strip()
    if f and m.isdigit() and "intervalo" not in f:
        return f"{f} · {m}'"
    return f or (f"{m}'" if m.isdigit() else "ao vivo")


_cache_fs = {}


def _feed_fs(sid, desloc):
    """Lista do dia no Flashscore (~1 MB): baixada no máximo a cada 2 min e compartilhada por todas as tips."""
    chave = (sid, desloc)
    agora = datetime.now().timestamp()
    if chave not in _cache_fs or agora - _cache_fs[chave][0] > 120:
        r = requests.get(FS.format(esporte=sid, dia=desloc), headers={"User-Agent": H365["User-Agent"], "x-fsign": "SW9D1eZo"},
                         timeout=25)
        _cache_fs[chave] = (agora, r.text)
    return _cache_fs[chave][1]


def _acharFS(tip):
    """(jogo, início) no Flashscore; com vínculo, procura só o jogo guardado (no dia dele)."""
    v = tip.get("vinculo") or {}
    if v.get("fs") and v.get("inicio"):
        dia = datetime.fromisoformat(v["inicio"]).astimezone(BRT).replace(tzinfo=None)
        # jogo adiado para o dia seguinte continua com o mesmo id (13/11: Gailis x Bohrer Martins, 11/11 -> 12/11)
        for g in (g for d in (dia, dia + timedelta(days=1), dia - timedelta(days=1)) for g in _jogosFS(tip.get("esporte"), d)):
            if g["id"] == v["fs"]:
                if g.get("inicio"):  # o post do resultado mostra "📅 Jogo dd/mm hh:mm"
                    tip.setdefault("_jogo_inicio", g["inicio"].astimezone(BRT).strftime("%d/%m %H:%M"))
                return g, g["inicio"]
    if not (tip.get("times") and len(tip["times"]) == 2) and not tip.get("slug"):
        return None, None
    vistos, cands = set(), []
    for dia in _dias(tip):
        for g in _jogosFS(tip.get("esporte"), dia):
            if g["id"] in vistos:
                continue
            vistos.add(g["id"])
            cands.append((g, g["casa"], g["fora"], g["inicio"]))
    achado = _escolher(tip, cands)
    if achado and achado[0]:
        return achado
    # 10/12 (Chimpa 29695 "CSK VVS Samara x Dizel Penza" = "CSK VVS x Dizel" no Flashscore, nomes cortados; ficou sem
    # liquidar): com o horário da tip, o jogo que começa na mesma hora (±20 min) em que CADA time tem uma palavra (3+
    # letras, sem "FC/SC/...") em comum com o da tip. Um jogo só.
    if tip.get("inicio") and len(tip.get("times") or []) == 2:
        try:
            ini = datetime.fromisoformat(tip["inicio"])
            ini = ini if ini.tzinfo else ini.replace(tzinfo=BRT)
        except (ValueError, TypeError):
            return achado
        comuns = {"fc", "sc", "cf", "ac", "afc", "fk", "sk", "hc", "club", "clube", "cd", "ca", "de", "do", "da", "del",
                  "la", "el", "al", "the", "united", "city", "real", "sporting", "atletico", "sub", "u19", "u20", "u21", "u23"}
        pal = lambda n: {w for w in _norm(n or "").split() if len(w) >= 3 and w not in comuns}
        a_, b_ = pal(tip["times"][0]), pal(tip["times"][1])
        if a_ and b_:
            bons = {g["id"]: (g, g["inicio"]) for g, h, f, i in cands if i and abs((i - ini).total_seconds()) <= 1200
                    and ((a_ & pal(h) and b_ & pal(f)) or (a_ & pal(f) and b_ & pal(h)))}
            if len(bons) == 1:
                return next(iter(bons.values()))
    return achado


def _set_fs(tip):
    """Vencedor/total/handicap/total do jogador de UM set pelo Flashscore (partes = games de cada set)."""
    jogo, ini = _acharFS(tip)
    if not jogo:
        return None
    n, partes = tip["set"], jogo.get("partes") or []
    s = partes[n - 1] if len(partes) >= n else (None, None)
    seguinte = partes[n] if len(partes) > n else (None, None)
    if None in s or "" in s or not (jogo["fim"] or None not in seguinte):
        if jogo["fim"]:
            return "conferir", f"o {n}º set não foi jogado/terminado (desistência?)"
        return None  # o set ainda não acabou
    h, a = float(s[0]), float(s[1])
    txt = f"{n}º set: {jogo['casa']} {h:g} x {a:g} {jogo['fora']}"
    if jogo["fim"] and not (len(partes) > n and None not in seguinte) and max(h, a) < 6:
        return "conferir", txt + " (set incompleto: desistência?)"
    tipo = tip.get("tipo")
    alvo_casa = _nota_nome(tip.get("time") or "", jogo["casa"]) >= _nota_nome(tip.get("time") or "", jogo["fora"])
    if tipo == "vencedor" and tip.get("time"):
        return (1 if (h > a) == alvo_casa else -1), txt
    if tipo in ("total", "total_games") and not tip.get("time"):
        return _liquidar(tip.get("lado"), tip.get("linha"), h + a), txt
    if tipo == "time_total" and tip.get("time"):
        return _liquidar(tip.get("lado"), tip.get("linha"), h if alvo_casa else a), txt
    if tipo in ("handicap", "handicap_games") and tip.get("time") and tip.get("handicap") is not None:
        return _liquidar("over", -tip["handicap"], (h - a) if alvo_casa else (a - h)), txt
    return None


def _lances_fs(jogo_id):
    """(placar do 1º tempo, gols em ordem [(minuto, 1 casa/2 fora, contra?)]) pelos lances do Flashscore; None = sem lances."""
    t = requests.get(f"https://global.flashscore.ninja/401/x/feed/df_sui_1_{jogo_id}",
                     headers={"User-Agent": H365["User-Agent"], "x-fsign": "SW9D1eZo"}, timeout=25).text
    m = re.search(r"AC÷1º tempo¬IG÷(\d+)¬IH÷(\d+)", t)
    if not m:
        return None
    gols = []
    for lance in t.split("~III÷")[1:]:
        # o gol traz o placar novo (INX/IOX); gol anulado vem noutro registro (IIIX)
        lance = lance.split("~")[0]
        c = re.search(r"¬IA÷([12])¬IB÷([^¬]+)", lance)
        if c and "¬INX÷" in lance and "¬IOX÷" in lance:
            gols.append((c.group(2), int(c.group(1)), bool(re.search(r"IK÷gol contra", lance, re.I))))
    return (m.group(1), m.group(2)), gols


def _primeiro_gol_fs(tip):
    """"X marca o 1º gol" pelos lances do Flashscore (jogo que o 365scores não achou). None = não dá."""
    jogo, _ = _acharFS(tip)
    if not jogo or not jogo["fim"]:
        return None
    lf = _lances_fs(jogo["id"])
    if not lf or None in jogo["placar"] or len(lf[1]) != sum(int(x) for x in jogo["placar"]):
        return None  # lances incompletos
    if not lf[1]:
        return "conferir", "terminou sem gols: confira a regra da casa para 'primeiro gol'"
    minuto, quem, contra = lf[1][0]
    if contra and tip.get("casa") != "CopaWin":
        return "conferir", f"o 1º gol foi contra ({minuto}): confira na casa"
    alvo = 1 if _parecido(tip.get("time") or "", jogo["casa"]) >= _parecido(tip.get("time") or "", jogo["fora"]) else 2
    return (1 if quem == alvo else -1), f"1º gol: {jogo['casa'] if quem == 1 else jogo['fora']} aos {minuto}"


def _resultadoFS(tip):
    jogo, ini = _acharFS(tip)
    if not jogo:
        return None
    tip.setdefault("_jogo_inicio", ini.astimezone(BRT).strftime("%d/%m %H:%M"))
    if not jogo["fim"]:
        return ("aguardar",)
    if None in jogo["placar"]:
        return "conferir", "placar não disponível"
    h, a = float(jogo["placar"][0]), float(jogo["placar"][1])
    tipo = tip.get("tipo")
    if tipo in ("total_sets", "total_games", "handicap_games") or jogo["esporte"] == 2:
        sets = [(float(x), float(y)) for x, y in jogo["partes"] if x not in (None, "") and y not in (None, "")]
        if _abandonado(tip, h, a):
            return _liquidar_abandonado(tip, h + a, sum(x + y for x, y in sets))
        if tipo == "total_sets":
            return _liquidar(tip.get("lado"), tip.get("linha"), len(sets)), f"{len(sets)} sets"
        if tipo in ("total_games", "handicap_games"):
            gh, ga = sum(s[0] for s in sets), sum(s[1] for s in sets)
            if tipo == "total_games":
                return _liquidar(tip.get("lado"), tip.get("linha"), gh + ga), f"{gh + ga:g} games"
            alvo_casa = _parecido(tip.get("time") or "", jogo["casa"]) >= _parecido(tip.get("time") or "", jogo["fora"])
            return _liquidar("over", -tip["handicap"], (gh - ga) if alvo_casa else (ga - gh)), f"games {gh:g} x {ga:g}"
    if tip.get("periodo") == "1t":
        p1 = jogo["partes"][0]
        # basquete vem em quartos: 1º tempo = Q1 + Q2 (04/11 Trento pegou só o Q1). Universitário (NCAA) tem 2 TEMPOS:
        # aí o 1º tempo é a 1ª parte (23/11: Q1+Q2 lá seria o jogo inteiro)
        if jogo.get("esporte") == 3 and len([x for x in jogo["partes"] if None not in x and "" not in x]) >= 4:
            q1, q2 = jogo["partes"][0], jogo["partes"][1]
            p1 = (None, None) if None in q1 or None in q2 else (float(q1[0]) + float(q2[0]), float(q1[1]) + float(q2[1]))
        if (None in p1 or "" in p1) and jogo.get("esporte") == 1 and (lf := _lances_fs(jogo["id"])):
            p1 = lf[0]  # a lista do dia veio sem o 1º tempo: placar do intervalo nos lances (24/11 Envios 19540/19563)
        if None in p1 or "" in p1:
            return "conferir", "placar do 1º tempo não disponível"
        h, a = float(p1[0]), float(p1[1])
    if tipo in ("escanteios", "cartoes", "handicap_escanteios", "handicap_cartoes", "booking_vencedor", "booking_total"):
        return None  # o Flashscore (lista) não tem escanteios/cartões
    return _liquidar_placar(tip, {jogo["casa"]: h, jogo["fora"]: a}, f"{jogo['casa']} {h:g} x {a:g} {jogo['fora']}")


def _abandonado(tip, sets_casa, sets_fora):
    """Tênis/vôlei "terminado" sem ninguém ganhar os sets necessários = desistência / W.O. / abandono."""
    precisa = 3 if tip.get("esporte") == "volleyball" else 2
    return tip.get("esporte") in ("tennis", "volleyball") and max(sets_casa, sets_fora) < precisa


def _liquidar_abandonado(tip, sets_completos, games):
    """Jogo abandonado (regra da Stake/casas): aposta já decidida antes do abandono vale; o resto é ANULADO (devolvida).
    Vencedor: cada casa tem uma regra -> conferir."""
    tipo, lado, linha = tip.get("tipo"), tip.get("lado"), tip.get("linha")
    aviso = f"jogo abandonado (desistência/W.O.) com {sets_completos:g} set(s) completo(s)"
    if tipo == "total_sets" and linha is not None and sets_completos > linha:
        return (1 if lado == "over" else -1), aviso + " — já estava decidida"
    if tipo == "total_games" and linha is not None and games > linha:
        return (1 if lado == "over" else -1), aviso + " — já estava decidida"
    if tipo == "vencedor":
        return "conferir", aviso + ": confira a regra da casa para o vencedor"
    return 0, aviso + " — anulada pela casa"


def _liquidar_placar(tip, placar, txt):
    """Vencedor, empate, handicap, total, total do time, ambas — a partir do placar {time: gols/pontos}."""
    tipo, nomes = tip.get("tipo"), list(placar)
    total = sum(placar.values())
    if tip.get("tipo") == "sem_sofrer":  # "X vence sem sofrer gols": o adversário não marcou
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        outro = [n for n in nomes if n != alvo][0]
        return (1 if placar[outro] == 0 else -1), txt
    if tipo == "total":
        return _liquidar(tip.get("lado"), tip.get("linha"), total), txt
    if tipo == "dnb":  # vencedor (sem empate): empate devolve
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        outro = [n for n in nomes if n != alvo][0]
        frac = 1 if placar[alvo] > placar[outro] else 0 if placar[alvo] == placar[outro] else -1
        return frac, " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "chance_dupla":
        a, b = list(placar.values())
        if not tip.get("com_empate"):  # "Time A ou Time B": só perde no empate
            return (1 if a != b else -1), " x ".join(f"{v:g}" for v in placar.values())
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        outro = [n for n in nomes if n != alvo][0]
        return (1 if placar[alvo] >= placar[outro] else -1), " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "par_impar":  # 10/12 (Cac fut "Gols do time par ou ímpar: Asyut Petroleum par"): 0 é par
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n)) if tip.get("time") else None
        n_ = placar[alvo] if alvo else sum(placar.values())
        return (1 if (n_ % 2 == 0) == bool(tip.get("par")) else -1), txt
    if tipo == "faixa_gols":  # 16/12 superodd Betaro/Velvet "Multi-gols: 1-4" = total de gols entre 1 e 4 (inclusive)
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n)) if tip.get("time") else None
        n_ = placar[alvo] if alvo else sum(placar.values())
        return (1 if tip["gols_min"] <= n_ <= tip["gols_max"] else -1), txt
    if tipo == "ambas":
        return (1 if all(v > 0 for v in placar.values()) == tip.get("sim", True) else -1), txt
    if tipo == "empate":
        v = list(placar.values())
        return (1 if v[0] == v[1] else -1), txt
    alvo = _alvo_do_placar(tip, nomes)
    if not alvo:
        return "conferir", "não sei de qual time é a aposta"
    outro = next(n for n in nomes if n != alvo)
    if tipo == "vencedor":
        return (1 if placar[alvo] > placar[outro] else -1), txt
    if tipo == "placar_exato":  # "Minas 3-0" (sets/gols do time da aposta x do adversário), 27/11 Oca 21202
        if tip.get("placares"):  # 17/12 Padovan 39810 Br365 "Multiresultados: 0:4, 0:5 ou 0:6": ganha se der qualquer um
            return (1 if [placar[alvo], placar[outro]] in [[float(a), float(b)] for a, b in tip["placares"]] else -1), txt
        return (1 if (placar[alvo], placar[outro]) == (tip.get("gols_time"), tip.get("gols_outro")) else -1), txt
    if tipo == "time_total":
        return _liquidar(tip.get("lado"), tip.get("linha"), placar[alvo]), txt
    if tipo == "handicap":
        if tip.get("europeu") and placar[alvo] - placar[outro] + tip["handicap"] == 0:
            return -1, txt  # europeu: "empate no handicap" é outra opção da casa -> perde
        return _liquidar("over", -tip["handicap"], placar[alvo] - placar[outro]), txt
    return "conferir", "mercado não reconhecido"


def _achar_luta(tip):
    """(evento, luta) no card do UFC (ESPN): os dois lutadores da tip, na janela de horário."""
    if not (tip.get("times") and len(tip["times"]) == 2):
        return None, None
    cands = []
    for dia in _dias(tip):
        try:
            sb = _get(f"{ESPN}/mma/ufc/scoreboard", {"dates": dia.strftime("%Y%m%d")})
        except Exception:
            continue
        for ev in sb.get("events", []):
            for c in ev.get("competitions", []):
                nomes = [x.get("athlete", {}).get("displayName", "") for x in c.get("competitors", [])]
                if len(nomes) != 2:
                    continue
                try:
                    ini = datetime.fromisoformat((c.get("date") or ev["date"]).replace("Z", "+00:00"))
                except Exception:
                    continue
                cands.append(((ev, c), nomes[0], nomes[1], ini))
    vistos, unicos = set(), []
    for x in cands:
        if x[0][1].get("id") not in vistos:
            vistos.add(x[0][1].get("id"))
            unicos.append(x)
    escolhido, ini = _escolher(tip, unicos)
    if not escolhido:
        return None, None
    tip.setdefault("_jogo_inicio", ini.astimezone(BRT).strftime("%d/%m %H:%M"))
    return escolhido


def _resultado_luta(tip):
    """UFC: vencedor e total de rounds (Under 2.5 = acabou antes de 2:30 do 3º round). Ao vivo: Over já batido."""
    ev, c = _achar_luta(tip)
    if not c:
        return None
    tip["_fonte"] = "ESPN"
    st = c.get("status", {})
    tipo_st = st.get("type", {})
    rnd = int(st.get("period") or 0)
    m = re.match(r"(\d+):(\d{2})", st.get("displayClock") or "")
    seg = int(m.group(1)) * 60 + int(m.group(2)) if m else 0
    rounds = (rnd - 1) + seg / 300 if rnd else 0  # tempo de luta em rounds (5 min cada)
    lut = {x.get("athlete", {}).get("displayName", ""): x for x in c.get("competitors", [])}
    nomes = list(lut)
    if not tipo_st.get("completed"):
        if tip.get("tipo") == "rounds" and tipo_st.get("state") == "in":
            d = _cedo(tip.get("lado"), tip.get("linha"), rounds)
            if d is not None:
                return d, f"round {rnd} {st.get('displayClock', '')} (ao vivo)"
        return None
    vencedor = next((n for n, x in lut.items() if x.get("winner")), None)
    fim = f"{tipo_st.get('detail') or tipo_st.get('shortDetail') or ''} · round {rnd} {st.get('displayClock', '')}".strip(" ·")
    if tip.get("tipo") == "rounds":
        return _liquidar(tip.get("lado"), tip.get("linha"), rounds), fim
    if tip.get("tipo") == "vence_round":
        # Stake "Marcos Degli e 2 | Vencedor e rondas exatas": ele vence E a luta acaba no round N (05/11 Oca 8251)
        if not vencedor:
            return -1, f"sem vencedor · {fim}"
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        if _nota_nome(tip.get("time") or "", alvo) < 0.6:
            return "conferir", "não sei qual lutador é a aposta"
        if alvo != vencedor:
            return -1, f"venceu {vencedor} · {fim}"
        return (1 if rnd == tip.get("round") else -1), f"{vencedor} venceu no round {rnd} · {fim}"
    if tip.get("tipo") == "vencedor":
        if not vencedor:
            return 0, f"sem vencedor (empate/sem resultado) · {fim}"
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        if _nota_nome(tip.get("time") or "", alvo) < 0.6:
            return "conferir", "não sei qual lutador é a aposta"
        return (1 if alvo == vencedor else -1), f"venceu {vencedor} · {fim}"
    return "conferir", "mercado de luta não reconhecido"


def _resultado_combo(tip):
    """Combo: red assim que UMA perna perde (mesmo ao vivo); green quando TODAS batem; perna devolvida -> conferir."""
    res, textos = [], []
    for perna in tip["pernas"]:
        p = dict(tip, **perna)
        p.pop("pernas", None)
        if perna.get("times") and perna["times"] != tip.get("times"):
            p.pop("vinculo", None)  # outro jogo (múltipla de 2 jogos): procura o jogo da perna
        r = _resultado(p)
        if r and r[0] == -1:
            return -1, f"{descricao(p)}: {r[1]}"
        res.append(r)
        if not (r and isinstance(r[0], (int, float))):
            textos.append("")
        elif perna.get("stat") in ("DD", "TD"):
            textos.append(f"{perna['jogador']} {NOME_STAT[perna['stat']].lower()} {'✅' if r[0] > 0 else '❌'}")
        elif perna.get("tipo") == "jogador":
            textos.append(f"{perna['jogador']} {NOME_STAT.get(perna['stat'], perna['stat']).lower()} {r[1]}")
        else:  # perna de time/jogo (múltipla): "Total de gols Under 57.5: 52 (A 27 x 25 B)"
            textos.append(f"{descricao(p)}: {r[1]}")
    if any(r is None or not isinstance(r[0], (int, float)) for r in res):
        conferir = next((r for r in res if r and r[0] == "conferir"), None)
        return conferir if conferir and all(r is not None for r in res) else None
    if all(r[0] == 1 for r in res):
        return 1, " · ".join(textos)
    return "conferir", "perna devolvida no combo (conferir a regra da Kalshi)"


# estatísticas do jogador no 365scores (tipo -> chave nossa); SH_FORA/SH_DENTRO saem do mapa de chutes
STATS_365 = {"SH": 3, "SOT": 4, "SH_OFF": 5, "FC": 42, "FS": 37, "TKL": 39, "OFF": 9, "SV": 23, "G": 27, "AST": 26}
STATS_365_SO = ("SH_FORA", "SH_DENTRO", "SH_OFF", "FC", "FS", "TKL", "OFF")  # só o 365 tem (a ESPN não)
# área no mapa de chutes do 365 (% do campo; "side" = distância do próprio gol, o gol atacado é 100; "line" = largura):
# 16,5 m de fundo em 105 m -> 84,3; 40,3 m de largura em 68 m -> 20,4 a 79,6. Chute perto da linha da área = conferir
AREA_FUNDO, AREA_LADOS, AREA_MARGEM = 84.3, (20.4, 79.6), 1.5


# 10/12 (dono: "por que não está aparecendo os props no ao vivo"): a ESPN bloqueia o servidor (403) quase o dia todo
# desde 02/12 e as props de basquete ficavam "não encontradas" (centenas). O 365scores tem o box score do basquete
# (escalação com as estatísticas de cada jogador): vira a 2ª fonte, no MESMO formato da ESPN (as contas são as mesmas)
B365 = {1: "MIN", 2: "PTS", 17: "REB", 18: "AST", 19: "STL", 21: "BLK", 5: "FG", 9: "3PT", 13: "FT", 20: "TO", 22: "PF"}


def _box365_basquete(tip):
    """(jogo do 365scores, estatísticas do jogador no formato da ESPN) para prop de basquete. (None, None) = não achou.
    Estatísticas None com o jogo achado = o jogador não está na escalação."""
    if tip.get("quarto"):
        return None, None  # pontos de um quarto: o 365 não separa
    cand = []
    g = _achar365(tip)
    if g:
        cand.append(g["id"])
    else:  # sem os times na tip: o jogo do dia em que o jogador está escalado
        for dia in _dias(tip):
            for x in _jogos365("basketball", dia):
                try:
                    ini = datetime.fromisoformat(x["startTime"])
                except Exception:
                    continue
                if x.get("statusGroup") in (3, 4) and _na_janela(tip, ini) and x["id"] not in cand:
                    cand.append(x["id"])
    nomes = [tip["jogador"], *(tip.get("candidatos") or [])]
    for gid in cand[:20]:
        g = _get(f"{S365}/game/?{P365}&gameId={gid}", None, validade=30)["game"]
        if g.get("sportId") != 2:
            continue
        membros = [m for m in g.get("members") or [] if any(_mesmo_nome(n, m.get(c) or "") for n in nomes for c in ("name", "shortName"))]
        if len({m["id"] for m in membros}) != 1:
            if len(cand) == 1:
                return g, None
            continue
        jid = membros[0]["id"]
        linha = next((x for lado in ("homeCompetitor", "awayCompetitor")
                      for x in (g[lado].get("lineups") or {}).get("members") or [] if x.get("id") == jid), None)
        st = {B365[x["type"]]: str(x.get("value")).replace("/", "-") for x in (linha or {}).get("stats") or [] if x.get("type") in B365}
        tip["jogador"] = membros[0]["name"]
        if not st.get("MIN"):
            st["MIN"] = "0"  # na escalação sem estatística = não entrou
        return g, st
    return None, None


def _jogador_365_basquete(tip):
    """Prop de basquete pelo 365scores (quando a ESPN não responde). Mesmas regras da ESPN: ao vivo só com folga de 1
    além da linha; no fim, não jogou = devolvida."""
    g, st = _box365_basquete(tip)
    if not g:
        return None
    if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
        return 0, "jogo cancelado/adiado"
    if g.get("statusGroup") not in (3, 4):
        return None
    fim = g["statusGroup"] == 4
    if st is None:
        return ("conferir", f"jogador {tip['jogador']} não encontrado no 365scores") if fim else None
    jogou = st.get("MIN") not in ("0", "", "00:00", "0:00", None)
    valor = _valor_stat(st, tip["stat"]) if jogou else None
    if not fim:
        # 10/12 (dono: "liquide sempre ao vivo as que derem green"): Over que passou da linha = green na hora
        d = _cedo(tip["lado"], tip["linha"], valor) if valor is not None else None   # 23/12 (dono): sem folga no Under
        return (d, f"{valor:g} (ao vivo)") if d is not None else None
    if not jogou:
        return 0, "jogador não jogou (devolvida)"
    if valor is None:
        return "conferir", f"estatística {tip['stat']} não disponível no 365scores"
    return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g}"


def _tackles_365(tip):
    """25/12 Track 14942: tackles + assistências na NFL pelo 365scores (a ESPN dá 403 ao servidor): coluna "Total Tackles"
    da tabela de defesa, só se bate com Solo + Assists. Ao vivo só com folga de 1; fora da tabela no fim = conferir."""
    g = _achar365(tip)
    if not g:
        return None
    g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=60)["game"]
    if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
        return 0, "jogo cancelado/adiado"
    if g.get("sportId") != 6 or g.get("statusGroup") not in (3, 4):
        return None
    fim = g["statusGroup"] == 4
    ids = {m["id"] for m in g.get("members") or [] if m.get("id") and _mesmo_nome(tip["jogador"], m.get("name") or "")}
    linhas = [{c.get("columnNum"): str(c.get("value")) for c in row.get("values") or []}
              for lado in ("homeCompetitor", "awayCompetitor")
              for tab in ((g[lado].get("lineups") or {}).get("playersStatistics") or {}).get("tables") or []
              if tab.get("categoryId") == 6 for row in tab.get("rows") or [] if row.get("playerId") in ids]
    if len(ids) != 1 or len(linhas) != 1:
        return ("conferir", f"tackles de {tip['jogador']} não encontrados no 365scores") if fim else None
    n = [linhas[0].get(c) or "" for c in (19, 52, 20)]
    if not all(re.fullmatch(r"\d+", x) for x in n) or int(n[0]) != int(n[1]) + int(n[2]):
        return ("conferir", "tackles do 365scores não batem (total x solo + assistências)") if fim else None
    valor = float(n[0])
    if not fim:
        d = _cedo(tip["lado"], tip["linha"], valor - 1)
        return (d, f"{valor:g} (ao vivo)") if d is not None else None
    return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g}"


def _jogador_365(tip):
    """Prop de jogador de futebol pelo 365scores. None = ainda não dá; ('conferir', motivo) se não tem certeza."""
    g = _achar365(tip)
    if not g:
        return None
    g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=60)["game"]
    if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
        return 0, "jogo cancelado/adiado"
    if g.get("statusGroup") not in (3, 4):
        return None
    # (também pelo apelido: "Vitão" é "Vitor Fernandes" no 365scores, 25/11)
    achados = [m for m in g.get("members") or [] if any(_mesmo_nome(c, m.get(campo) or "") for c in [tip["jogador"], *(tip.get("candidatos") or [])]
                                                         for campo in ("name", "shortName"))]
    if len({m["id"] for m in achados}) != 1:
        return ("conferir", f"jogador {tip['jogador']} não encontrado no 365scores") if g["statusGroup"] == 4 else None
    jid, nome = achados[0]["id"], achados[0]["name"]
    tip["jogador"] = nome
    linha_up = next((x for lado in ("homeCompetitor", "awayCompetitor")
                     for x in (g[lado].get("lineups") or {}).get("members") or [] if x.get("id") == jid), None)
    st = {s.get("type"): s.get("value") for s in (linha_up or {}).get("stats") or []}
    minutos = str(st.get(30) or "").strip("'")
    # liga sem números de jogador (stats vazios): jogou = titular (status 1) ou entrou (tem "substitution")
    jogou_sem_num = bool(linha_up) and not st and (linha_up.get("status") == 1 or bool(linha_up.get("substitution")))
    if g["statusGroup"] == 4 and (not linha_up or minutos in ("", "0")) and not jogou_sem_num:
        return 0, f"{nome} não jogou (devolvida)"
    stat = tip["stat"]
    if stat in ("SH_FORA", "SH_DENTRO"):
        chutes = [e for e in (g.get("chartEvents") or {}).get("events") or [] if e.get("playerId") == jid]
        dentro = lambda e: e["side"] >= AREA_FUNDO and AREA_LADOS[0] <= e["line"] <= AREA_LADOS[1]
        na_linha = [e for e in chutes if abs(e["side"] - AREA_FUNDO) < AREA_MARGEM and AREA_LADOS[0] - AREA_MARGEM <= e["line"] <= AREA_LADOS[1] + AREA_MARGEM
                    or e["side"] >= AREA_FUNDO - AREA_MARGEM and min(abs(e["line"] - AREA_LADOS[0]), abs(e["line"] - AREA_LADOS[1])) < AREA_MARGEM]
        certos = [e for e in chutes if e not in na_linha]
        valor = sum(1 for e in certos if dentro(e) == (stat == "SH_DENTRO"))
        total = st.get(3)
        if g["statusGroup"] == 4 and total is not None and float(total) != len(chutes):
            return "conferir", f"mapa de chutes incompleto ({len(chutes)} no mapa, {total} chutes de {nome})"
        if na_linha:
            if g["statusGroup"] == 3:
                return None
            # chute em cima da linha da área: só decide se o resultado é o mesmo contando ele de qualquer jeito
            if len({_liquidar(tip["lado"], tip["linha"], valor + k) for k in range(len(na_linha) + 1)}) > 1:
                return "conferir", f"chute de {nome} em cima da linha da área (mapa do 365scores)"
        valor += sum(1 for e in na_linha if dentro(e) == (stat == "SH_DENTRO"))
    elif stat == "GA":  # gol OU assistência (07/12): o 365 só lista o que aconteceu -> sem nenhum dos dois, a ESPN decide
        nums = [re.match(r"\s*(\d+(?:\.\d+)?)", str(st.get(STATS_365[s]))) if st.get(STATS_365[s]) is not None else None for s in ("G", "AST")]
        if not any(nums):
            if g["statusGroup"] == 3 and minutos not in ("", "0"):
                tip["_valor365"] = 0.0
            return None
        valor = sum(float(n.group(1)) for n in nums if n)
    elif stat == "G" and jogou_sem_num:
        # 14/12 (dono: "isso aqui ja bateu", Gonçalo Moreira, Benfica B x Vizela): liga sem números de jogador no
        # 365scores -> gols pelos lances (gol dele; gol contra não conta)
        valor = float(sum(1 for e in g.get("events") or [] if (e.get("eventType") or {}).get("id") == 1
                          and e.get("playerId") == jid and not re.search(r"contra|own", _norm((e.get("eventType") or {}).get("subTypeName") or ""))))
    else:
        if STATS_365.get(stat) is not None and st.get(STATS_365[stat]) is None and minutos not in ("", "0"):
            tip["_valor365"] = 0.0  # em campo e sem a estatística: o 365scores só lista o que já aconteceu (aba ao vivo)
        if STATS_365.get(stat) is None or (v := st.get(STATS_365[stat])) is None:
            return ("conferir", f"estatística {stat} não disponível no 365scores") if g["statusGroup"] == 4 else None
        # "2/5 (40%)" = certos/tentados (24/11 Envios 19443, desarmes): só decide se os dois números dão o mesmo resultado
        fr = re.match(r"\s*(\d+)\s*/\s*(\d+)", str(v))
        if fr:
            certos_, total_ = float(fr.group(1)), float(fr.group(2))
            if not (stat == "TKL" and tip.get("casa") == "BingoEmCasa") and g["statusGroup"] == 4 and _liquidar(tip["lado"], tip["linha"], certos_) != _liquidar(tip["lado"], tip["linha"], total_):
                return "conferir", f"{nome}: {certos_:g} certos de {total_:g} tentados (a casa pode contar um ou outro)"
            valor = certos_
            if stat == "TKL" and tip.get("casa") == "BingoEmCasa":
                valor = total_  # a casa conta os tentados (24/11 Olivera 2/5 no 3+: green no bilhete do usuário)
        else:
            # "1(1Pen.)" = 1 gol, de pênalti (25/11 Dembélé 20041: dava erro e só liquidaria no fim do jogo)
            num = re.match(r"\s*(\d+(?:\.\d+)?)", str(v))
            if not num:
                return ("conferir", f"{nome}: número não entendido ({v})") if g["statusGroup"] == 4 else None
            valor = float(num.group(1))
    extra = ""
    if _casa_sub_segura(tip.get("casa")):
        # 14/12 (dono: ChuteDaSorte tem substituição segura): saiu -> o número de quem ENTROU no lugar dele soma
        # (no 365scores o reserva que entrou tem "substitution": {"playerId": <quem saiu>})
        sub = next((x for lado in ("homeCompetitor", "awayCompetitor") for x in (g[lado].get("lineups") or {}).get("members") or []
                    if (x.get("substitution") or {}).get("playerId") == jid), None)
        if sub:
            nm = next((m["name"] for m in g.get("members") or [] if m.get("id") == sub.get("id")), None)
            t2 = dict(tip, jogador=nm, candidatos=[], casa=None)
            try:
                _jogador_365(t2)
            except Exception:
                pass
            v2 = t2.get("_valor365")
            if v2 is None and g["statusGroup"] == 4:
                return "conferir", f"{nome} saiu e não achei o número de {nm} (substituição segura)"
            if v2:
                valor += v2
            extra = f" ({nome} + {nm} {v2 or 0:g}, substituição segura)"
    tip["_valor365"] = valor
    if g["statusGroup"] == 3:  # ao vivo: Over que já passou da linha está decidido
        d = _cedo(tip["lado"], tip["linha"], valor)
        return (d, f"{valor:g} (ao vivo){extra}") if d is not None else None
    return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g}{extra}"


# ---------------- Goal.com (3ª fonte de placar do futebol: quando 365scores e Flashscore não acham o jogo) ----------------
GOAL = "https://www.goal.com/br"
TIPOS_SO_PLACAR = ("vencedor", "empate", "dnb", "chance_dupla", "handicap", "total", "time_total", "ambas", "sem_sofrer", "par_impar", "faixa_gols")


def _goal_dados(url, validade=120):
    """__NEXT_DATA__ da página do Goal.com (o site é Next.js: os dados do jogo vêm em JSON dentro do HTML)."""
    chave = ("goal", url)
    agora = datetime.now().timestamp()
    if chave in _cache and agora - _cache[chave][0] < validade:
        return _cache[chave][1]
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
    r.raise_for_status()
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, re.S)
    dados = json.loads(m.group(1))["props"]["pageProps"]["content"] if m else {}
    _cache[chave] = (agora, dados)
    return dados


def _achar_goal(tip):
    """O jogo da tip no Goal.com (página de resultados do dia, horário de Brasília). Só se for um jogo, sem dúvida."""
    if len(tip.get("times") or []) != 2:
        return None
    ref = _referencia(tip)[0].astimezone(BRT)
    dias = sorted({(ref + timedelta(days=k)).strftime("%Y-%m-%d") for k in (-1, 0, 1)})
    achados = {}
    for dia in dias:
        try:
            jogos = [m for c in _goal_dados(f"{GOAL}/resultados/{dia}", 300).get("liveScores") or [] for m in c.get("matches") or []]
        except Exception as ex:
            log.error(f"Goal.com {dia}: {ex}")
            continue
        so_base = re.search(BASE_RE, f"{' '.join(tip.get('times') or [])} {tip.get('texto') or ''}", re.I)
        for m in jogos:
            nomes = [m["teamA"].get("name") or "", m["teamB"].get("name") or ""]
            if not so_base and re.search(BASE_RE, " ".join(nomes), re.I):
                continue  # 04/11 CR7 VIP 6812: AEK x Real Madrid foi para o "AEK Athens U19" pelo Goal.com
            bate = lambda a, b: _norm(a) == _norm(b) or _parecido(a, b) >= 0.85 or _parecido(b, a) >= 0.85
            if all(any(bate(x, n) for n in nomes) for x in tip["times"]) and \
                    _na_janela(tip, datetime.fromisoformat(m["startDate"].replace("Z", "+00:00"))):
                achados[m["id"]] = m
    return list(achados.values())[0] if len(achados) == 1 else None


def _resultadoGoal(tip):
    """Placar pelo Goal.com, só para mercados que dependem só do placar. None = não achou / não acabou."""
    if tip.get("esporte") not in ("soccer", None) or tip.get("tipo") not in TIPOS_SO_PLACAR:
        return None
    m = _achar_goal(tip)
    if not m:
        return None
    if m.get("status") in ("POSTPONED", "CANCELLED", "CANCELED", "ABANDONED", "SUSPENDED"):
        return 0, "jogo cancelado/adiado (Goal.com)"
    if m.get("status") != "RESULT":
        return None
    j = _goal_dados(f"{GOAL}/partida/{m['link']['slug']}/{m['id']}", 600).get("match") or {}
    p = j.get("halfTime") if tip.get("periodo") == "1t" else (j.get("fullTime") or j.get("score"))
    if not p or p.get("teamA") is None or p.get("teamB") is None:
        return None
    casa, fora = m["teamA"]["name"], m["teamB"]["name"]
    h, a = float(p["teamA"]), float(p["teamB"])
    return _liquidar_placar(tip, {casa: h, fora: a}, f"{casa} {h:g} x {a:g} {fora}")


def _estat365(tip):
    """Estatística de time pelo 365scores (/game/stats): total do time/jogo ou 1x2 (quem tem mais)."""
    if tip.get("periodo") == "1t":
        return None
    g = _achar365(tip)
    if not g:
        return None
    g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=60)["game"]
    if re.search(r"adiad|cancel|abandon", (g.get("statusText") or ""), re.I):
        return 0, "jogo cancelado/adiado"
    if g.get("statusGroup") not in (3, 4):
        return None
    fim = g["statusGroup"] == 4
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    st = _stats365(g, 60)
    val = {}
    for s in st:
        if s.get("id") == tip["estat"] and s.get("competitorId") in (casa["id"], fora["id"]):
            if (par := _num365(s.get("value"))) is not None:
                val[s["competitorId"]] = par
    nome = NOME_ESTAT.get(tip["estat"], "estatística")
    if len(val) != 2:
        return ("conferir", f"{nome.lower()} por time não disponíveis no 365scores") if fim else None
    (h1, h2), (a1, a2) = val[casa["id"]], val[fora["id"]]
    r1 = _liquidar_estat(tip, casa["name"], fora["name"], h1, a1, fim)
    if (h1, a1) == (h2, a2) or not fim:
        return r1  # ao vivo vale o menor (certos): Over que já passou / Under que já estourou estão decididos de qualquer jeito
    # "5/8 (62%)" = certos/tentados (08/12 Padovan 28459, desarmes PSG: lia "7/7 (100%)" como 77100 e deu RED ao vivo)
    r2 = _liquidar_estat(tip, casa["name"], fora["name"], h2, a2, fim)
    if r1 and r2 and r1[0] == r2[0]:
        return r1[0], f"{r1[1]} certos ({h2:g} x {a2:g} tentados)"
    return "conferir", f"{nome.lower()}: {h1:g} x {a1:g} certos, {h2:g} x {a2:g} tentados (a casa pode contar um ou outro)"


def _num365(v):
    """Valor de estatística do 365scores -> (certos, tentados); número simples -> (n, n); None se não entende.
    "5/8 (62%)" -> (5, 8) (antes virava 5862: tirava tudo que não era dígito)."""
    v = str(v if v is not None else "")
    if m := re.match(r"\s*(\d+)\s*/\s*(\d+)", v):
        return float(m.group(1)), float(m.group(2))
    if m := re.match(r"\s*(\d+(?:\.\d+)?)", v):
        return float(m.group(1)), float(m.group(1))
    return None


# mesma estatística no Flashscore (feed df_st_1_<jogo>: "SD" = id da estatística; SH = casa, SI = fora)
ESTAT_FS = {12: "21", 9: "17", 3: "34", 4: "13", 147: "463", 146: "461", 23: "19", 14: "20", 15: "18"}


def _estatFS(tip):
    """Estatística de time pelo Flashscore (jogo inteiro ou 1º tempo). Só com o jogo terminado."""
    sd = ESTAT_FS.get(tip.get("estat"))
    if not sd:
        return None
    jogo, _ = _acharFS(tip)
    if not jogo or not jogo["fim"]:
        return None
    r = requests.get(f"https://local-global.flashscore.ninja/2/x/feed/df_st_1_{jogo['id']}",
                     headers={"User-Agent": H365["User-Agent"], "x-fsign": "SW9D1eZo"}, timeout=25)
    secao = "1st Half" if tip.get("periodo") == "1t" else "Match"
    for bloco in re.split(r"(?:^|~)SE÷", r.text)[1:]:
        if not bloco.startswith(secao + "¬"):
            continue
        for rec in bloco.split("~"):
            c = dict(x.split("÷", 1) for x in rec.split("¬") if "÷" in x)
            if c.get("SD") == sd and re.fullmatch(r"\d+", c.get("SH", "")) and re.fullmatch(r"\d+", c.get("SI", "")):
                return _liquidar_estat(tip, jogo["casa"], jogo["fora"], float(c["SH"]), float(c["SI"]), True)
        return "conferir", f"{NOME_ESTAT.get(tip['estat'], 'estatística').lower()} não disponível no Flashscore"
    return None


def _cantos_cartoes_1t(tip):
    """Escanteios/cartões do 1º TEMPO (total, do time ou handicap) pelo Flashscore ("1st Half" do df_st_1).
    O 365scores e a ESPN só têm o jogo inteiro: NÃO servem para o 1º tempo. Só com o 1º tempo terminado."""
    jogo, _ = _acharFS(tip)
    if not jogo and (tip.get("vinculo") or {}).get("365"):  # "United" -> nome completo do 365 ("Manchester United")
        g = _get(f"{S365}/game/?{P365}&gameId={tip['vinculo']['365']}", None, validade=600)["game"]
        jogo, _ = _acharFS(dict(tip, times=[g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]]))
    if not jogo:
        return None
    partes = jogo.get("partes") or []
    t1 = tip.get("periodo") == "1t"
    acabou_1t = t1 and len(partes) > 1 and None not in partes[1]
    if t1 and not jogo["fim"] and not acabou_1t and (tip.get("vinculo") or {}).get("365"):
        # 10/12 (dono: "jogos já foram pro intervalo e não liquidou as de HT"): ao vivo o Flashscore não traz o placar
        # por tempo; o relógio do 365scores diz se o 1º tempo acabou (intervalo ou já no 2º tempo)
        try:
            g = _get(f"{S365}/game/?{P365}&gameId={tip['vinculo']['365']}", None, validade=60)["game"]
            st = g.get("statusText") or ""
            acabou_1t = g.get("statusGroup") == 3 and bool(
                re.search(r"interv", st, re.I) or ((g.get("gameTime") or 0) >= 47
                                                   and not re.search(r"1º tempo|primeiro tempo", st, re.I)))
        except Exception:
            pass
    if not jogo["fim"] and not acabou_1t:
        return None  # o 1º tempo (ou o jogo) ainda não acabou
    secao = "1st Half" if t1 else "Match"  # (1x2 de escanteios do jogo inteiro também vem daqui)
    r = requests.get(f"https://local-global.flashscore.ninja/2/x/feed/df_st_1_{jogo['id']}",
                     headers={"User-Agent": H365["User-Agent"], "x-fsign": "SW9D1eZo"}, timeout=25)
    tipo = tip["tipo"]
    escanteio = tipo in ("escanteios", "handicap_escanteios", "escanteios_1x2", "corrida_esc")
    sds = ("16",) if escanteio else ("23",) if tip.get("amarelos") or tipo == "handicap_cartoes" else ("23", "22")
    nome = "escanteios" if escanteio else "cartões"
    val = {}
    for bloco in re.split(r"(?:^|~)SE÷", r.text)[1:]:
        if not bloco.startswith(secao + "¬"):
            continue
        for rec in bloco.split("~"):
            c = dict(x.split("÷", 1) for x in rec.split("¬") if "÷" in x)
            if c.get("SD") in sds and re.fullmatch(r"\d+", c.get("SH", "")) and re.fullmatch(r"\d+", c.get("SI", "")):
                val[c["SD"]] = (float(c["SH"]), float(c["SI"]))
    if "16" not in val and "23" not in val:
        return ("conferir", f"{nome}{' do 1º tempo' if t1 else ''} não disponíveis no Flashscore") if jogo["fim"] else None
    if "22" in sds and "22" not in val:
        val["22"] = (0.0, 0.0)  # vermelho não aparece quando não teve
    h, a = sum(v[0] for v in val.values()), sum(v[1] for v in val.values())
    txt = f"{nome}{' no 1º tempo' if t1 else ''}: {jogo['casa']} {h:g} x {a:g} {jogo['fora']}"
    alvo_casa = _parecido(tip.get("time") or "", jogo["casa"]) >= _parecido(tip.get("time") or "", jogo["fora"])
    if tipo in ("escanteios_1x2", "cartoes_1x2"):  # quem leva mais (empate = só quem apostou no empate ganha)
        def ganhou(h, a):
            if tip.get("empate"):
                return 1 if h == a else -1
            if tip.get("com_empate"):  # dupla chance "Empate ou Arsenal" (04/11 Lemos 7013/7017/7020)
                return 1 if (h >= a if alvo_casa else a >= h) else -1
            return 1 if (h > a if alvo_casa else a > h) else -1
        r1 = ganhou(h, a)
        if tipo == "cartoes_1x2" and val.get("22", (0, 0)) != (0.0, 0.0):
            # teve vermelho: cada casa conta de um jeito (vermelho = 1 ou 2 cartões; o amarelo antes do vermelho...).
            # Só decide se só os amarelos, vermelho = 1 e vermelho = 2 dão o mesmo resultado
            # (12/11 Lemos 13180 Tchéquia 1 vermelho x Espanha 2 amarelos: 99play contou 2 x 2 = red).
            am, vm = val.get("23", (0.0, 0.0)), val["22"]
            if ganhou(*am) != r1 or ganhou(am[0] + 2 * vm[0], am[1] + 2 * vm[1]) != r1:
                return "conferir", txt + " (teve cartão vermelho: confira a regra da casa)"
        return r1, txt
    if tipo == "corrida_esc":
        # 16/12 superodd Velvet "1° tempo - corrida aos 3 escanteios: Atlético": quem chega primeiro a N escanteios. Pelo
        # total decide quando só um time chegou (ou o time apostado não chegou); os dois chegaram = a ordem decide: conferir
        meu, outro = (h, a) if alvo_casa else (a, h)
        if meu < tip["n"]:
            return -1, txt
        if outro < tip["n"]:
            return 1, txt
        return "conferir", txt + f" (os dois chegaram a {tip['n']}: confira quem chegou primeiro)"
    if tipo in ("handicap_escanteios", "handicap_cartoes"):
        dif = (h - a) if alvo_casa else (a - h)
        if tip.get("europeu") and dif + tip["handicap"] == 0:
            return -1, txt + " (empate no handicap europeu)"
        return _liquidar("over", -tip["handicap"], dif), txt
    v = (h if alvo_casa else a) if tip.get("time") else h + a
    return _liquidar(tip.get("lado"), tip.get("linha"), v), txt


def _cantos_cartoes_fs_jogo(tip, g):
    """(casa, fora) de escanteios/cartões do JOGO INTEIRO no Flashscore, para conferir o 365scores (que no apito
    final às vezes ainda não tem o último escanteio). None = Flashscore sem o jogo/sem a estatística."""
    try:
        jogo, _ = _acharFS(dict(tip, times=[g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]]))
        if not jogo or not jogo["fim"]:
            return None
    except Exception:
        return None
    return _fs_estat(jogo["id"], tip)


def _fs_estat(jogo_id, tip):
    """(casa, fora) de escanteios/cartões do jogo no Flashscore (também ao vivo). None = sem a estatística."""
    try:
        r = requests.get(f"https://local-global.flashscore.ninja/2/x/feed/df_st_1_{jogo_id}",
                         headers={"User-Agent": H365["User-Agent"], "x-fsign": "SW9D1eZo"}, timeout=25)
    except Exception:
        return None
    esc = tip["tipo"] in ("escanteios", "handicap_escanteios")
    sds = ("16",) if esc else ("23",) if tip.get("amarelos") or tip["tipo"] == "handicap_cartoes" else ("23", "22")
    val = {}
    for bloco in re.split(r"(?:^|~)SE÷", r.text)[1:]:
        if not bloco.startswith("Match¬"):
            continue
        for rec in bloco.split("~"):
            c = dict(x.split("÷", 1) for x in rec.split("¬") if "÷" in x)
            if c.get("SD") in sds and re.fullmatch(r"\d+", c.get("SH", "")) and re.fullmatch(r"\d+", c.get("SI", "")):
                val[c["SD"]] = (float(c["SH"]), float(c["SI"]))
    if sds[0] not in val:
        return None
    return sum(v[0] for v in val.values()), sum(v[1] for v in val.values())


def _liquidar_estat(tip, casa, fora, h, a, fim):
    nome = NOME_ESTAT.get(tip["estat"], "estatística")
    txt = f"{nome.lower()}{' (1º tempo)' if tip.get('periodo') == '1t' else ''}: {casa} {h:g} x {a:g} {fora}"
    casa = {"name": casa}
    fora = {"name": fora}
    if tip["tipo"] == "estat_time":
        if tip.get("time"):
            alvo_casa = _parecido(tip["time"], casa["name"]) >= _parecido(tip["time"], fora["name"])
            v = h if alvo_casa else a
        else:
            v = h + a
        if not fim:
            d = _cedo(tip["lado"], tip["linha"], v)
            return (d, f"{txt} (ao vivo)") if d is not None else None
        return _liquidar(tip["lado"], tip["linha"], v), txt
    if not fim:
        return None  # 1x2: só no fim
    if tip.get("empate"):
        return (1 if h == a else -1), txt
    alvo_casa = _parecido(tip["time"], casa["name"]) >= _parecido(tip["time"], fora["name"])
    meu, outro = (h, a) if alvo_casa else (a, h)
    if tip["tipo"] == "estat_handicap":  # "Todos os chutes. Handicap: Lens (+7.5)" (25/11)
        return _liquidar("over", -tip["handicap"], meu - outro), txt
    return (1 if meu > outro else -1), txt  # empate na estatística = perde (1x2 tem o "X")


CASAS_SUB_SEGURA = {"Cloudbet", "CopaWin", "ChuteDaSorte"}  # props de jogador com "substituição segura" (usuário, 01/11; ChuteDaSorte 14/12)


def _casa_sub_segura(casa):
    """14/12: a casa vem escrita de vários jeitos ("Br-chutedasorte", "Chute da sorte", "ChuteDaSorte")."""
    n = re.sub(r"[^a-z0-9]", "", str(casa or "").lower())
    n = n[2:] if n.startswith("br") and n[2:] in {re.sub(r"[^a-z0-9]", "", c.lower()) for c in CASAS_SUB_SEGURA} else n
    return n in {re.sub(r"[^a-z0-9]", "", c.lower()) for c in CASAS_SUB_SEGURA}


def _sub_segura(tip, stats):
    """(valor de quem entrou, nome) se a casa tem substituição segura e o jogador foi substituído; senão None."""
    sub = (stats or {}).get("_sub")
    if not _casa_sub_segura(tip.get("casa")) or not sub:
        return None
    v = _valor_stat(sub, tip["stat"])
    return (v, sub["nome"]) if v is not None else None


def _metodo_espn(tip):
    """Método da vitória na ESPN (UFC): o lance "Unofficial Winner Kotko/Submission/Decision" da luta. None = não achou."""
    try:
        dia = datetime.fromisoformat(tip["recebida"]).astimezone(timezone(timedelta(hours=-5)))
        dias = [dia, dia + timedelta(days=1)]
        if tip.get("inicio"):  # luta em outro dia ("jogo é dia 07")
            x = datetime.fromisoformat(tip["inicio"])
            x = (x if x.tzinfo else x.replace(tzinfo=BRT)).astimezone(timezone(timedelta(hours=-5)))
            dias += [x - timedelta(days=1), x, x + timedelta(days=1)]
        for d in dict.fromkeys(y.date() for y in dias):
            for e in _get(f"{ESPN}/mma/ufc/scoreboard", {"dates": d.strftime("%Y%m%d")}, validade=600).get("events") or []:
                for c in e.get("competitions") or []:
                    nomes = [(x.get("athlete") or {}).get("displayName") or "" for x in c.get("competitors") or []]
                    if not any(_mesmo_nome(tip.get("time") or "", n) for n in nomes):
                        continue
                    for det in c.get("details") or []:
                        txt = _norm((det.get("type") or {}).get("text") or "")
                        if txt.startswith("unofficial winner"):
                            return "KO/TKO" if re.search(r"kotko|ko|tko|knockout", txt) else \
                                "finalização" if re.search(r"submission", txt) else \
                                "decisão" if re.search(r"decision", txt) else \
                                "DQ" if re.search(r"disqualif|\bdq\b", txt) else None
    except Exception as ex:
        log.error(f"Resultados: método MMA na ESPN -> {ex}")
    return None


# e-sports (13/11): bo3.gg (CS2, Valorant, LoL, Dota 2, R6, MLBB). O HLTV bloqueia o servidor (Cloudflare); a API do
# bo3.gg é aberta e tem o placar da série e de cada mapa (12/11 Procyon 1 x 2 tao toma, Spirit x FUT mapa 1).
BO3 = "https://api.bo3.gg/api/v1"
BO3_JOGOS = (1, 3, 4, 2, 7, 8)  # CS2, LoL, Dota 2, Valorant, R6, MLBB
_bo3_cache = {}


def _bo3_get(caminho, validade=600):
    agora = datetime.now().timestamp()
    if caminho in _bo3_cache and agora - _bo3_cache[caminho][0] < validade:
        return _bo3_cache[caminho][1]
    r = requests.get(BO3 + caminho, headers=H365, timeout=25)
    r.raise_for_status()
    _bo3_cache[caminho] = (agora, r.json())
    return _bo3_cache[caminho][1]


def _bo3_nome(n):
    n = _norm(n or "").replace("-", " ")
    n = re.sub(r"\b(team|esports?|e sports|gaming|gg|club|clan)\b", " ", n)
    n = re.sub(r"\s(lol|cs2?|dota2?|valorant|val)\s*$", "", " " + n)  # slug "top-esports-lol", "spirit-vs-fut-cs2"
    return " ".join(n.split())


def _bo3_igual(a, b):
    a, b = _bo3_nome(a), _bo3_nome(b)
    if not a or not b:
        return 0
    return max(_parecido(a, b), _parecido(b, a)) if min(len(a), len(b)) >= 3 else float(a == b)


def _bo3_partida(tip):
    """A partida do bo3.gg da tip: os 2 times batem e começou perto do horário da tip (ou depois de recebida)."""
    times = tip.get("times") or []
    if len(times) != 2:
        return None
    ini = (tip.get("vinculo") or {}).get("inicio") or tip.get("inicio")
    if ini:
        x = datetime.fromisoformat(ini)
        ref = x if x.tzinfo else x.replace(tzinfo=BRT)
        # "inicio" da tip às vezes é a hora da APOSTA (Futamina "Simples - 10/11, 12:09"; jogo 11/11 03:30)
        de, ate = ref - timedelta(hours=8), ref + timedelta(hours=8 if (tip.get("vinculo") or {}).get("inicio") else 48)
    else:
        ref = datetime.fromisoformat(tip["recebida"])
        de, ate = ref - timedelta(hours=8), ref + timedelta(hours=72)
    melhor, fim = None, {}
    for disc, pagina in ((d, p) for d in BO3_JOGOS for p in range(10)):  # sem o filtro a API só lista CS2
        if fim.get(disc):
            continue
        lista = _bo3_get(f"/matches?page%5Blimit%5D=100&page%5Boffset%5D={pagina * 100}&sort=-start_date"
                         f"&filter%5Bmatches.status%5D%5Bin%5D=finished&filter%5Bmatches.discipline_id%5D%5Beq%5D={disc}")["results"]
        for m in lista:
            quando = datetime.fromisoformat(m["start_date"])
            if not (de <= quando <= ate) or "-vs-" not in m["slug"]:
                continue
            a, b = re.sub(r"-\d{2}-\d{2}-\d{4}$", "", m["slug"]).split("-vs-", 1)
            s = max((_bo3_igual(times[0], a) + _bo3_igual(times[1], b)), (_bo3_igual(times[0], b) + _bo3_igual(times[1], a)))
            if s >= 1.7 and (not melhor or s > melhor[0] or s == melhor[0] and abs(quando - ref) < abs(melhor[1] - ref)):
                melhor = (s, quando, m["slug"])
        if not lista or datetime.fromisoformat(lista[-1]["start_date"]) < de:
            fim[disc] = True
    return _bo3_get(f"/matches/{melhor[2]}?scope=show-match&with=games,teams", 300) if melhor else None


def _resultado_bo3(tip):
    """Vencedor (série ou mapa N), handicap (mapas na série; rounds no mapa N) e total (mapas; rounds no mapa N).
    None = não achou a partida (ou não é mercado que o bo3.gg resolve)."""
    tipo = tip.get("tipo")
    if tipo not in ("vencedor", "handicap", "total") or tip.get("jogador"):
        return None
    m = _bo3_partida(tip)
    if not m or m.get("status") != "finished":
        return None
    t1, t2 = m["team1"]["name"], m["team2"]["name"]
    s1, s2 = m.get("team1_score") or 0, m.get("team2_score") or 0
    alvo = None
    if tip.get("time"):
        c1, c2 = _bo3_igual(tip["time"], t1), _bo3_igual(tip["time"], t2)
        if max(c1, c2) < 0.8 or abs(c1 - c2) < 0.15:
            return "conferir", f"bo3.gg: não sei se \"{tip['time']}\" é {t1} ou {t2}"
        alvo = 1 if c1 > c2 else 2
    mapa = tip.get("mapa")
    if mapa:
        g = next((g for g in m.get("games") or [] if g.get("number") == mapa), None)
        if not m.get("games") and tipo == "vencedor" and alvo:  # LoL: o bo3.gg não tem cada mapa, só o placar
            if (s1 if alvo == 1 else s2) == 0:
                return -1, f"{t1} {s1} x {s2} {t2}: não venceu nenhum mapa"
            if (s2 if alvo == 1 else s1) == 0:
                return 1, f"{t1} {s1} x {s2} {t2}: venceu todos os mapas"
        if not g or g.get("status") != "finished":
            return "conferir", (f"bo3.gg: mapa {mapa} não jogado" if m.get("games") else
                                f"bo3.gg não tem o placar de cada mapa") + f" ({t1} {s1} x {s2} {t2})"
        venc = 1 if _bo3_igual(g["winner_clan_name"], t1) >= _bo3_igual(g["winner_clan_name"], t2) else 2
        r1, r2 = (g["winner_clan_score"], g["loser_clan_score"]) if venc == 1 else (g["loser_clan_score"], g["winner_clan_score"])
        mapa_nome = (g.get("map_name") or "").replace("de_", "").title()
        txt = f"mapa {mapa}{' (' + mapa_nome + ')' if mapa_nome else ''}: {t1} {r1} x {r2} {t2}"
        if tipo == "vencedor":
            return (1 if venc == alvo else -1), txt
        if tipo == "handicap" and alvo:
            dif = (r1 - r2) if alvo == 1 else (r2 - r1)
            return _liquidar("over", -tip["handicap"], dif), txt + " (rounds)"
        if tipo == "total" and tip.get("linha") is not None and not tip.get("time"):
            return _liquidar(tip.get("lado"), tip["linha"], r1 + r2), txt + " (rounds)"
        return None
    txt = f"{t1} {s1} x {s2} {t2} (bo{m.get('bo_type') or '?'})"
    if tipo == "vencedor" and alvo:
        return (1 if (s1 > s2) == (alvo == 1) else -1), txt
    if tipo == "handicap" and alvo and abs(tip.get("handicap") or 0) <= 2.5:  # mais que 2.5 = rounds: só com o mapa
        dif = (s1 - s2) if alvo == 1 else (s2 - s1)
        return _liquidar("over", -tip["handicap"], dif), txt + " (mapas)"
    if tipo == "total" and tip.get("linha") is not None and tip["linha"] <= 4.5 and not tip.get("time"):
        return _liquidar(tip.get("lado"), tip["linha"], s1 + s2), txt + " (mapas)"
    return None


# 25/12 (dono): o bo3.gg dá 403 ao servidor desde 19/12 -> GosuGamers (páginas públicas de resultados; o robots.txt
# permite /<jogo>/matches): só a SÉRIE (vencedor, handicap e total de mapas). Mapa a mapa fica para o bo3.gg/o dono.
GOSU = "https://www.gosugamers.net"
GOSU_JOGOS = ("counterstrike", "dota2", "lol", "valorant")
_gosu_cache = {}


def _gosu_get(caminho, validade=600):
    agora = time.time()
    if caminho in _gosu_cache and agora - _gosu_cache[caminho][0] < validade:
        return _gosu_cache[caminho][1]
    r = _sessao().get(GOSU + caminho, timeout=25, headers={"User-Agent": H365["User-Agent"]})
    txt = r.text if r.status_code == 200 else ""
    _gosu_cache[caminho] = (agora, txt)
    if len(_gosu_cache) > 300:
        for k in sorted(_gosu_cache, key=lambda k: _gosu_cache[k][0])[:150]:
            _gosu_cache.pop(k, None)
    return txt


def _gosu_texto(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", h)).split())


def _resultado_gosu(tip):
    tipo = tip.get("tipo")
    if tipo not in ("vencedor", "handicap", "total") or tip.get("jogador"):
        return None
    mapa = tip.get("mapa")
    if mapa and tipo != "vencedor":
        return None
    times = tip.get("times") or []
    if len(times) != 2:
        return None
    ini = (tip.get("vinculo") or {}).get("inicio") or tip.get("inicio")
    if ini:
        x = datetime.fromisoformat(ini)
        ref = x if x.tzinfo else x.replace(tzinfo=BRT)
        de, ate = ref - timedelta(hours=8), ref + timedelta(hours=8 if (tip.get("vinculo") or {}).get("inicio") else 48)
    else:
        ref = datetime.fromisoformat(tip["recebida"])
        de, ate = ref - timedelta(hours=8), ref + timedelta(hours=72)
    if datetime.now(timezone.utc) - de > timedelta(days=6):
        return None
    cands = []
    for jogo in GOSU_JOGOS:
        for pag in range(1, 4):
            h = _gosu_get(f"/{jogo}/matches/results" + (f"?page={pag}" if pag > 1 else ""))
            if not h:
                break
            for cam in dict.fromkeys(re.findall(r'href="(/' + jogo + r'/tournaments/[^"]+/matches/\d+-([a-z0-9-]+?)-vs-([a-z0-9-]+))"', h)):
                c, a, b = cam
                sc = max(_bo3_igual(times[0], a) + _bo3_igual(times[1], b), _bo3_igual(times[0], b) + _bo3_igual(times[1], a))
                if sc >= 1.7:
                    cands.append((sc, c))
    melhor = None
    for sc, c in sorted(set(cands), reverse=True)[:6]:
        t = _gosu_texto(_gosu_get(c, 1800))
        m = re.search(r"(.+?) VS Best of (\d) (\d+) : (\d+) (\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2}) (.+)", t)
        if not m:
            continue
        try:
            quando = datetime.strptime(m.group(5), "%d %b %Y, %H:%M").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if not (de - timedelta(hours=2) <= quando <= ate):
            continue
        s1, s2 = int(m.group(3)), int(m.group(4))
        bo = int(m.group(2))
        if max(s1, s2) < bo // 2 + 1:   # série não terminou
            continue
        slug = c.rsplit("/", 1)[-1].split("-", 1)[1]
        t1, t2 = slug.split("-vs-", 1)
        if not melhor or sc > melhor[0]:
            melhor = (sc, t1.replace("-", " ").title(), t2.replace("-", " ").title(), s1, s2, bo)
    if not melhor:
        return None
    _, t1, t2, s1, s2, bo = melhor
    txt = f"{t1} {s1} x {s2} {t2} (bo{bo}) · GosuGamers"
    alvo = None
    if tip.get("time"):
        c1, c2 = _bo3_igual(tip["time"], t1), _bo3_igual(tip["time"], t2)
        if max(c1, c2) < 0.8 or abs(c1 - c2) < 0.15:
            return None
        alvo = 1 if c1 > c2 else 2
    if mapa:  # 26/12 Track 15252: só há o placar da série. bo1 1x0 / bo3 2x0 = o mesmo time venceu cada mapa jogado (bo5 fica
        # de fora: a final pode começar 1x0 por vantagem). Com 2x1 ou mapa não jogado não dá para saber: pendente
        if alvo and bo in (1, 3) and min(s1, s2) == 0 and max(s1, s2) == bo // 2 + 1 and mapa <= max(s1, s2):
            return (1 if (s1 > s2) == (alvo == 1) else -1), txt + f": o vencedor levou todos os mapas (mapa {mapa})"
        return None
    if tipo == "vencedor" and alvo:
        return (1 if (s1 > s2) == (alvo == 1) else -1), txt
    if tipo == "handicap" and alvo and abs(tip.get("handicap") or 0) <= 2.5:
        dif = (s1 - s2) if alvo == 1 else (s2 - s1)
        return _liquidar("over", -tip["handicap"], dif), txt + " (mapas)"
    if tipo == "total" and tip.get("linha") is not None and tip["linha"] <= 4.5 and not tip.get("time"):
        return _liquidar(tip.get("lado"), tip["linha"], s1 + s2), txt + " (mapas)"
    return None


def _resultado(tip):
    """(fração, texto) quando o jogo acabou; None se ainda não dá; ('conferir', motivo) se não tem como.
    TRAVA (26/11 Besiktas x Hapoel Beer Sheva, jogo INTERROMPIDO: o 365scores deu "encerrado" com placar -1 x -1 e saíram
    dois RED no grupo): placar negativo nunca é resultado -> espera."""
    res = _resultado_bruto(tip)
    # 28/12 (dono: "NAO DEIXE COISA PENDENTE"): print com o nome invertido ("Sabonis, Domantas", "Porter Michael" da
    # Thunderpick) não achava o jogador no 365scores ("Domantas Sabonis") e a aposta ficava pendente para sempre
    if tip.get("tipo") == "jogador" and tip.get("jogador") and res and res[0] == "conferir" and "encontrad" in str(res[1]) \
            and (inv := _nome_invertido(tip["jogador"])):
        res2 = _resultado_bruto(dict(tip, jogador=inv, candidatos=[inv]))
        if res2 and res2[0] != "conferir":
            res = res2
    if res is None and tip.get("tipo") != "combo":   # 25/12 (dono): ScoreMondo como fonte reserva (jogo que as outras não têm)
        try:
            import scoremondo
            res = scoremondo.resultado(tip, _liquidar_placar)
        except Exception as ex:
            log.error(f"Resultados: ScoreMondo falhou ({type(ex).__name__}: {ex})")
    if tip.get("tipo") == "jogador" and tip.get("esporte") == "basketball" and not tip.get("quarto") and \
            (res is None or (res[0] == "conferir" and "encontrad" in str(res[1])) or (isinstance(res[0], (int, float)) and "ao vivo" not in str(res[1]))):
        try:
            res = _com_bmonster(tip, res)
        except Exception as ex:
            log.error(f"Resultados: Basketball Monster falhou ({type(ex).__name__}: {ex})")
    if res and isinstance(res[0], (int, float)) and re.search(r"(?<![\w.])-\d+(?:[.,]\d+)?\s*x\s*-?\d|placar\s*-\d|x\s*-\d", str(res[1])):
        log.info(f"Resultados: placar negativo ({str(res[1])[:80]}): jogo sem resultado ainda, espero")
        return None
    return res


def _nome_invertido(n):
    """'Sabonis, Domantas' -> 'Domantas Sabonis'; 'Porter Michael' -> 'Michael Porter'; 'Oubre Kelly Jr.' -> 'Kelly Oubre Jr.'"""
    n = str(n or "").strip()
    if "," in n:
        a, b = n.split(",", 1)
        return f"{b.strip()} {a.strip()}" if a.strip() and b.strip() else None
    ps = n.split()
    suf = [ps.pop()] if ps and _norm(ps[-1]).strip(".") in ("jr", "sr", "ii", "iii", "iv") else []
    return " ".join([ps[1], ps[0]] + suf) if len(ps) == 2 else None


def _bmonster(tip):
    """(fração, texto) da prop da NBA pelo Basketball Monster com o jogo TERMINADO; None se não achou/não terminou."""
    import bmonster
    dias = []
    ini = (tip.get("vinculo") or {}).get("inicio") or tip.get("inicio")
    if ini:  # 19/12: com o horário do jogo, só o dia dele (o da véspera já deu red antes do jogo começar)
        try:
            dias = [bmonster.dia_eua(ini)]
        except Exception:
            dias = []
    for d in ([] if dias else _dias(tip)):
        try:
            x = bmonster.dia_eua(d.isoformat() if hasattr(d, "isoformat") else d)
        except Exception:
            continue
        for dd in (x, x - timedelta(days=1), x + timedelta(days=1)):
            if dd not in dias:
                dias.append(dd)
    g, st = None, None
    for nome in [tip["jogador"], *(tip.get("candidatos") or [])]:
        g, st = bmonster.stats_jogador(nome, dias[:3], _mesmo_nome, tip.get("times"))
        if st:
            break
    if not st or not g.get("final"):
        return None
    if st.get("MIN") in ("0", "", "0:00", "00:00", None):
        return 0, "jogador não jogou (devolvida)"
    valor = _valor_stat(st, tip["stat"])
    if valor is None:
        return None
    return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g}"


def _com_bmonster(tip, res):
    """17/12 (dono: "pode ligar como fonte reserva"): Basketball Monster nas props da NBA.
    - sem resultado pela ESPN/365scores (fora do ar, bloqueio) e o BM tem o jogo terminado: vale o BM;
    - ESPN e BM decidiram diferente (a ESPN corrige estatística depois: 16/12 Derrick Jones Jr. 0 -> 1 toco): desempata
      com o 365scores; sem desempate, espera (até 8 h depois do início; aí vale a ESPN, como antes)."""
    bm = _bmonster(tip)
    if bm is None:
        return res
    if res is None or res[0] == "conferir":   # 28/12: jogador "não encontrado" no 365scores e o BM tem: vale o BM
        log.info(f"Resultados: {tip.get('jogador')} {tip.get('stat')} pelo Basketball Monster (outras fontes sem resultado)")
        tip["_fonte"] = "Basketball Monster"
        return bm
    if bm[0] == res[0]:
        tip["_fonte"] = f"{tip.get('_fonte') or 'ESPN'} + Basketball Monster"
        return res
    fonte = tip.get("_fonte") or "ESPN"
    r3 = None
    if "365" not in fonte:
        try:
            r3 = _jogador_365_basquete(dict(tip))
        except Exception:
            r3 = None
    if r3 and isinstance(r3[0], (int, float)) and "ao vivo" not in str(r3[1]):
        if r3[0] == bm[0]:
            log.info(f"Resultados: {tip.get('jogador')} {tip.get('stat')}: {fonte} {res[1]} x Basketball Monster {bm[1]} "
                     f"(365scores {r3[1]}) -> vale o Basketball Monster")
            tip["_fonte"] = "Basketball Monster + 365scores"
            return bm[0], f"{bm[1]} (Basketball Monster e 365scores; {fonte} dizia {res[1]})"
        if r3[0] == res[0]:
            tip["_fonte"] = f"{fonte} + 365scores"
            return res
    try:
        ini = datetime.fromisoformat(str(tip.get("inicio") or tip.get("recebida")).replace("Z", "+00:00"))
        ini = ini if ini.tzinfo else ini.replace(tzinfo=timezone(timedelta(hours=-3)))
        velho = datetime.now(timezone.utc) - ini > timedelta(hours=8)
    except Exception:
        velho = True
    if velho:
        return res
    log.info(f"Resultados: {tip.get('jogador')} {tip.get('stat')}: {fonte} {res[1]} x Basketball Monster {bm[1]}: espero as fontes baterem")
    return None


GOL_JEITO = {"G_CAB": (r"\bheader\b|\bheaded\b", "de cabeça"),
             "G_FORA": (r"outside the box|from long range|from distance|more than \d+ yards", "de fora da área"),
             "G_PEN": (r"\bpenalty\b", "de pênalti")}


def _gol_jeito(tip):
    """"Fulano marcará de cabeça / de fora da área / de pênalti" (27/11): gols do jogador pela narração da ESPN ("Goal! ...
    Jarell Quansah (Bayer 04 Leverkusen) left footed shot from the centre of the box"). Gol contra não conta. Jogador que não
    entrou em campo = conferir (a casa costuma devolver)."""
    caminho, e, _ = _achar_jogo(tip)
    if not e or "soccer" not in (caminho or ""):
        return None
    estado = e["status"]["type"].get("state")
    if estado == "pre":
        return None
    s = _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=60)
    padrao, nome_jeito = GOL_JEITO[tip["stat"]]
    elenco = {p["athlete"].get("displayName", "") for t in s.get("rosters") or [] for p in t.get("roster") or []}
    nomes = [n for n in elenco if _parecido(tip["jogador"], n) >= 0.85 or _sobrenome_parecido(tip["jogador"], n)]
    if len(nomes) != 1:
        return ("conferir", f"{tip['jogador']} não encontrado no jogo (ESPN)") if estado == "post" else None
    nome = nomes[0]
    gols = [k for k in s.get("keyEvents") or [] if k.get("scoringPlay") and "own goal" not in (k.get("text") or "").lower()
            and ((k.get("participants") or [{}])[0].get("athlete") or {}).get("displayName") == nome]
    n = sum(1 for k in gols if re.search(padrao, k.get("text") or "", re.I))
    txt = f"{nome}: {n} gol(s) {nome_jeito} ({len(gols)} no total)"
    cedo = _cedo(tip.get("lado"), tip.get("linha"), n)
    if estado != "post":
        return (cedo, txt + " (ao vivo)") if cedo else None
    return _liquidar(tip.get("lado"), tip.get("linha"), n), txt


_SO_UMA = {}  # resultado decidido por uma fonte só -> quando (espera a 2ª confirmar)
SO_UMA_ESPERA = 1200
SEM_FS = {"escanteios", "cartoes", "handicap_escanteios", "handicap_cartoes", "booking_vencedor", "booking_total", "estat_time"}


def _resultado_criquete(tip):
    """22/12 Track 13574 (1win "Melbourne Renegades - Hobart Hurricanes", Vencedor): só o vencedor, pelo campo do Flashscore que
    diz quem ganhou (AS), nunca pela conta das corridas (chuva muda o alvo; empate vai para o super over). Sem vencedor
    (abandonado, sem resultado) = conferir, a casa costuma devolver."""
    if tip.get("tipo") != "vencedor":
        return "conferir", "no críquete só confiro o vencedor"
    jogo, _ini = _acharFS(tip)
    if not jogo or not jogo["fim"]:
        return None
    txt = f"{jogo['casa']} {jogo['placar'][0]} x {jogo['placar'][1]} {jogo['fora']}"
    if any(re.search(r"\sW$", jogo[k]) for k in ("casa", "fora")) and \
            not re.search(r"\bW\b|\bwomen\b|femin|\(F\)", " ".join(tip.get("times") or []), re.I):
        return "conferir", f"só achei o jogo feminino ({txt})"
    alvo = _alvo_do_placar(tip, [jogo["casa"], jogo["fora"]])
    if not alvo:
        return "conferir", "não sei de qual time é a aposta"
    if jogo.get("vencedor") not in ("1", "2"):
        return "conferir", f"jogo de críquete sem vencedor ({txt}): confira a regra da casa"
    tip["_fonte"] = "Flashscore"
    return (1 if alvo == jogo["casa" if jogo["vencedor"] == "1" else "fora"] else -1), txt


def _resultado_bruto(tip):
    if tip.get("esporte") == "cricket" and tip.get("tipo") != "combo":
        return _resultado_criquete(tip)
    if tip.get("tipo") == "rebaixamento":
        return _res_rebaixamento(tip)
    if tip.get("tipo") == "pag_antecipado":
        # 09/12 Betaro "Pagamento Antecipado com 1 Gol" (dono): o time faz o 1º gol do jogo -> paga na hora (green);
        # senão vale o resultado final do time (1x2)
        r1 = _resultado_bruto(dict(tip, tipo="primeiro_gol"))
        if isinstance(r1, tuple) and len(r1) == 2 and isinstance(r1[0], (int, float)) and r1[0] > 0:
            return 1, f"pagamento antecipado: {r1[1]}"
        r2 = _resultado_bruto(dict(tip, tipo="vencedor", tres_vias=True))
        if isinstance(r2, tuple) and len(r2) == 2 and isinstance(r2[0], (int, float)):
            if r2[0] <= 0 and isinstance(r1, tuple) and r1[0] == "conferir" and "sem gols" not in str(r1[1]):
                return r1  # 1º gol contra / sem saber quem marcou: pode ter sido do time
            return r2[0], (f"{r2[1]} · {r1[1]}" if isinstance(r1, tuple) and len(r1) == 2 and r1[0] != "conferir" else r2[1])
        return r2
    # duplo/triplo-duplo: o valor conferido é QUANTAS estatísticas chegaram a 10, então "Acima 0.5" (= fazer) é Over 1.5 /
    # Over 2.5 (25/11 Solcia 19947: Jokic 18/11/5 = 2 deu GREEN com a linha 0.5 gravada)
    if tip.get("stat") in ("DD", "TD") and tip.get("linha") is not None and tip["linha"] < 1:
        tip = dict(tip, linha=1.5 if tip["stat"] == "DD" else 2.5)
    # 22/11 (Oca 18253): handicap/total de PONTOS no vôlei ("Perugia -8.5": o de sets vai até 2.5) e handicap/total/
    # vencedor de um QUARTO no basquete ("Olympiacos -3.5 no 1º quarto"): os pontos de cada set/quarto vêm do Flashscore
    pontos_volei = tip.get("esporte") == "volleyball" and (
        (tip.get("tipo") == "handicap" and abs(tip.get("handicap") or 0) > 2.5) or
        (tip.get("tipo") == "total" and (tip.get("linha") or 0) > 10))
    if tip.get("tipo") == "jogador" and tip.get("stat") in GOL_JEITO:
        tip["_fonte"] = "ESPN"
        return _gol_jeito(tip)
    if tip.get("tipo") in ("vence_tempos", "marca_tempos", "gol_cada_tempo"):  # futebol "Vence os dois tempos" (29/11) / "Time para marcar
        # em ambos os tempos" (04/12, superodd 99play): placar de cada tempo pelo Flashscore
        jogo, _ini = _acharFS(tip)
        if not jogo:
            return None
        # 28/12 superodd 99play "Ambos os tempos mais de 0.5" (gol_cada_tempo): gol de qualquer time em cada tempo, sem time na tip
        cada = tip["tipo"] == "gol_cada_tempo"
        alvo = jogo["casa"] if cada else _alvo_do_placar(tip, [jogo["casa"], jogo["fora"]])
        if not alvo:
            return ("conferir", "não sei de qual time é a aposta") if jogo["fim"] else None
        if not jogo["fim"]:
            return None
        i = 0 if alvo == jogo["casa"] else 1
        # 1º tempo: placar do intervalo (lista do dia ou lances); 2º tempo = final − intervalo
        p1 = (jogo.get("partes") or [(None, None)])[0]
        if (None in p1 or "" in p1) and (lf := _lances_fs(jogo["id"])):
            p1 = lf[0]
        if None in p1 or "" in p1 or None in jogo["placar"] or "" in jogo["placar"]:
            return "conferir", "placar de cada tempo não disponível"
        t1 = (float(p1[0]), float(p1[1]))
        t2 = (float(jogo["placar"][0]) - t1[0], float(jogo["placar"][1]) - t1[1])
        if min(t2) < 0:
            return "conferir", "placar de cada tempo não bate"
        tip["_fonte"] = "Flashscore"
        txt = f"{jogo['casa']} x {jogo['fora']}: 1º tempo {t1[0]:g} x {t1[1]:g} · 2º tempo {t2[0]:g} x {t2[1]:g}"
        if cada:
            return (1 if all(sum(p) >= 1 for p in (t1, t2)) == (tip.get("sim") is not False) else -1), txt
        if tip["tipo"] == "marca_tempos":
            marcou = all(p[i] >= 1 for p in (t1, t2))
            return (1 if marcou == (tip.get("sim") is not False) else -1), txt
        if tip.get("um"):  # 08/12 "vencer UM dos tempos": vence pelo menos um
            return (1 if any(p[i] > p[1 - i] for p in (t1, t2)) else -1), txt
        return (1 if all(p[i] > p[1 - i] for p in (t1, t2)) else -1), txt
    # (27/11: quarto também no futebol americano — "Total do 1º quarto", "1º quarto 1x2: Empate")
    # (29/11: total do TIME num quarto do basquete — "Total de pontos do time da casa - 1º quarto")
    quarto = tip.get("quarto") if tip.get("esporte") in ("basketball", "football", "hockey") and \
        tip.get("tipo") in ("handicap", "total", "vencedor", "empate", "time_total", "dnb") else None  # dnb: 18/12 Track 11949
    # futebol americano: quarto (também total do TIME no quarto) e total do time no 1º tempo (1º + 2º quartos), 27/11
    q_nfl = [tip["quarto"]] if tip.get("esporte") == "football" and tip.get("quarto") and \
        tip.get("tipo") in ("handicap", "total", "vencedor", "empate", "time_total", "dnb") else \
        [1, 2] if tip.get("esporte") == "football" and tip.get("periodo") == "1t" and tip.get("tipo") == "time_total" else None
    if q_nfl:  # placar de cada quarto pela ESPN (linescores)
        caminho, e, _ = _achar_jogo(tip)
        if not e:
            return None
        cs = e["competitions"][0]["competitors"]
        estado = e["status"]["type"].get("state")
        ls = [[float(x.get("value", 0)) for x in c.get("linescores") or []] for c in cs]
        ult = max(q_nfl)
        if any(len(x) < ult for x in ls) or (estado != "post" and min(len(x) for x in ls) <= ult):
            return ("conferir", "placar do quarto não disponível") if estado == "post" else None
        nomes = [c["team"].get("displayName") for c in cs]
        # os DOIS times têm que bater (27/11: "Fresno State x Oregon State" achou "San José State x North Dakota State")
        tt = tip.get("times") or []
        if len(tt) != 2 or not any(min(_nota_nome(tt[0], nomes[i]), _nota_nome(tt[1], nomes[1 - i])) >= 0.6 for i in (0, 1)):
            return None
        h, a = (sum(ls[i][q - 1] for q in q_nfl) for i in (0, 1))
        tip["_fonte"] = "ESPN"
        quando = f"{q_nfl[0]}º quarto" if len(q_nfl) == 1 else "1º tempo"
        return _liquidar_placar(tip, {nomes[0]: h, nomes[1]: a}, f"{quando}: {nomes[0]} {h:g} x {a:g} {nomes[1]}")
    if pontos_volei or quarto:
        jogo, _ini = _acharFS(tip)
        if not jogo:
            return None
        partes = [(float(x), float(y)) for x, y in jogo.get("partes") or [] if x not in (None, "") and y not in (None, "")]
        if quarto:
            if len(partes) < quarto or (not jogo["fim"] and len(partes) <= quarto):
                return ("conferir", "placar do quarto não disponível") if jogo["fim"] else None
            if tip.get("esporte") == "basketball" and len(partes) < 4:
                # universitário masculino (NCAA) é em 2 TEMPOS: a 1ª parte seria o 1º tempo, não o 1º quarto (29/11)
                return ("conferir", "jogo sem placar por quarto (2 tempos?)") if jogo["fim"] else None
            h, a = partes[quarto - 1]
            txt = f"{quarto}º {'período' if tip.get('esporte') == 'hockey' else 'quarto'}: {jogo['casa']} {h:g} x {a:g} {jogo['fora']}"
        else:
            if not jogo["fim"]:
                return None
            h, a = sum(x[0] for x in partes), sum(x[1] for x in partes)
            txt = f"pontos: {jogo['casa']} {h:g} x {a:g} {jogo['fora']} (sets {jogo['placar'][0]} x {jogo['placar'][1]})"
        tip["_fonte"] = "Flashscore"
        return _liquidar_placar(tip, {jogo["casa"]: h, jogo["fora"]: a}, txt)
    if tip.get("esporte") == "tennis" and tip.get("tipo") == "handicap" and not tip.get("set") and \
            abs(tip.get("handicap") or 0) > 2.5:  # handicap de sets vai até 2.5: mais que isso é de GAMES (13/11)
        tip["tipo"] = "handicap_games"
    if tip.get("esporte") == "esports" and tip.get("tipo") != "combo":
        try:
            r = _resultado_bo3(tip)
        except Exception as ex:
            log.error(f"bo3.gg: {ex}")
            r = None
        if r is not None:
            tip["_fonte"] = "bo3.gg"
            return r
        try:   # 25/12: bo3.gg bloqueado -> GosuGamers (só a série)
            r = _resultado_gosu(tip)
        except Exception as ex:
            log.warning(f"GosuGamers: {type(ex).__name__}: {ex}")
            r = None
        if r is not None:
            tip["_fonte"] = "GosuGamers"
            return r
        if tip.get("mapa"):  # 26/12: as fontes seguintes só têm o placar da série: um mapa sem confirmação fica pendente
            return None
    if tip.get("tipo") == "metodo":
        # MMA "vence por finalização/KO/decisão": as fontes só dizem quem venceu. Perdeu (ou empate) = red;
        # venceu = você confere o método (não liquida sem certeza)
        r = _resultado(dict(tip, tipo="vencedor"))
        if not isinstance(r, tuple) or len(r) != 2 or not isinstance(r[0], (int, float)):
            return r
        if r[0] <= 0:
            return -1, f"{tip.get('time')} não venceu ({r[1]})"
        metodo = _metodo_espn(tip)
        # "metodo" pode ser lista: "Degli by TKO/KO, DQ or Decision" (dupla chance de método) = ["KO/TKO", "DQ", "decisão"]
        aceitos = tip.get("metodo") if isinstance(tip.get("metodo"), list) else [tip.get("metodo")]
        if metodo:
            return (1 if metodo in aceitos else -1), f"{tip.get('time')} venceu por {metodo}"
        return "conferir", f"{tip.get('time')} venceu ({r[1]}): confira se foi por {' / '.join(map(str, aceitos))}"
    if tip.get("tipo") == "vence_round" and tip.get("metodo"):
        # "vence por KO/TKO/DQ no round 3" (06/11 Oca 8529): round certo E método certo (decisão também acaba no round 3)
        r = _resultado({k: v for k, v in tip.items() if k != "metodo"})
        if not isinstance(r, tuple) or len(r) != 2 or not isinstance(r[0], (int, float)) or r[0] <= 0:
            return r
        metodo = _metodo_espn(tip)
        aceitos = tip["metodo"] if isinstance(tip["metodo"], list) else [tip["metodo"]]
        if metodo:
            return (1 if metodo in aceitos else -1), f"{r[1]} · por {metodo}"
        return "conferir", f"{r[1]}: confira se foi por {' / '.join(map(str, aceitos))}"
    if tip.get("periodo") == "5inn":  # beisebol "innings 1 a 5": só o 365scores tem o placar de cada entrada
        tip["_fonte"] = "365scores"
        return _cinco_entradas(tip)
    if tip.get("tipo") == "metade_produtiva":  # pontos de cada quarto: ESPN
        tip["_fonte"] = "ESPN"
        return _metade_produtiva(tip)
    if tip.get("tipo") == "classificar":  # 10/12 "Palmeiras para qualificar": quem passou (isQualified do 365scores)
        tip["_fonte"] = "365scores"
        r = _resultado365(tip)
        return None if r in (None, ("aguardar",)) else r
    if tip.get("tipo") == "primeiro_td":  # 21/12: lances do 365scores
        tip["_fonte"] = "365scores"
        return _primeiro_td(tip)
    if tip.get("tipo") == "primeiro_escanteio":  # 08/12: narração da ESPN
        tip["_fonte"] = "ESPN"
        return _primeiro_escanteio(tip)
    if tip.get("tipo") == "esc_janela":  # 17/12: escanteios de 0:00 a X:59 (narração da ESPN)
        tip["_fonte"] = "ESPN"
        return _escanteios_janela(tip)
    if tip.get("tipo") in ("primeiro_gol", "primeiro_cartao", "gol_contra"):  # ordem/tipo dos lances: só o 365scores
        tip["_fonte"] = "365scores"
        r = _resultado365(tip)
        if r is None and tip["tipo"] == "primeiro_gol":
            r = _primeiro_gol_fs(tip)
            tip["_fonte"] = "Flashscore" if r is not None else None
        return None if r in (None, ("aguardar",)) else r
    if tip.get("set"):  # total/handicap/vencedor de UM set: placar de cada set no 365scores; senão no Flashscore
        tip["_fonte"] = "365scores"
        r = _resultado365(tip)
        if r is None:  # tênis ITF/Challenger que o 365 não tem (13/11: 2% 12571, 13114 abertas 2 dias)
            r = _set_fs(tip)
            tip["_fonte"] = "Flashscore" if r is not None else None
        return None if r in (None, ("aguardar",)) else r
    if tip.get("tipo") in ("estat_time", "estat_1x2", "estat_handicap"):
        # 365scores e Flashscore: as duas têm que bater; se só uma tem o jogo/estatística, vale ela
        decidido = lambda x: isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], (int, float))
        rs = []
        for fonte, f in (("365scores", _estat365), ("Flashscore", _estatFS)):
            try:
                rs.append((fonte, f(dict(tip))))
            except Exception as ex:
                log.error(f"{fonte} estatística: {ex}")
                rs.append((fonte, None))
        (f1, r1), (f2, r2) = rs
        if decidido(r1) and decidido(r2):
            if r1[0] != r2[0]:
                return "conferir", f"as fontes não batem (365scores: {r1[1]} / Flashscore: {r2[1]})"
            tip["_fonte"] = "365scores + Flashscore"
            return r1
        for fonte, r in ((f1, r1), (f2, r2)):
            if decidido(r):
                tip["_fonte"] = fonte
                return r
        return r1 if r1 is not None and r2 is None else r2 if r2 is not None and r1 is None else \
            (r1 if r1 and r1[0] == "conferir" and r2 and r2[0] == "conferir" else None)
    if tip.get("tipo") == "jogador" and tip.get("stat") in STATS_365_SO:
        tip["_fonte"] = "365scores"
        return _jogador_365(tip)
    if tip.get("tipo") in ("escanteios_1x2", "cartoes_1x2", "corrida_esc") or             tip.get("periodo") == "1t" and tip.get("tipo") in ("escanteios", "cartoes", "handicap_escanteios", "handicap_cartoes"):
        tip["_fonte"] = "Flashscore"  # 365scores/ESPN contam o jogo inteiro
        return _cantos_cartoes_1t(tip)
    if tip.get("esporte") == "mma" and tip.get("tipo") != "combo":  # múltipla de luta: cada seleção pelo caminho dela
        return _resultado_luta(tip)
    if tip.get("tipo") == "combo":
        return _resultado_combo(tip)
    if tip.get("tipo") != "jogador":
        try:
            r = _resultado365(tip)
        except Exception as ex:
            log.error(f"365scores: {ex}")
            r = None
        tip["_fonte"] = "365scores" if r is not None else None
        decidido = lambda x: isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], (int, float))
        r2 = None
        if r is None or decidido(r):  # 2ª fonte: confirma o 365scores (ou substitui, se ele não achou o jogo)
            try:
                r2 = _resultadoFS(dict(tip))
            except Exception as ex:
                log.error(f"Flashscore: {ex}")
        if r is None:
            r, tip["_fonte"] = r2, ("Flashscore" if r2 is not None else None)
        if r is None:  # nem 365scores nem Flashscore acharam o jogo: tenta o Goal.com (só placar)
            try:
                r = _resultadoGoal(tip)
            except Exception as ex:
                log.error(f"Goal.com: {ex}")
                r = None
            tip["_fonte"] = "Goal.com" if r is not None else None
        elif decidido(r) and not decidido(r2) and r2 != ("aguardar",) and tip.get("tipo") not in SEM_FS:
            # (12/12: escanteios/cartões/estatística do jogo inteiro o Flashscore NUNCA tem -> não espera os 20 min; a
            # espera fica na memória e zera a cada reinício: as múltiplas da MyStake ficavam pendentes e o dono liquidava)
            # (30/11, pedido do usuário: "conferência com 2 fontes") só o 365scores decidiu: espera até 20 min o Flashscore
            # confirmar antes de postar; se ele não tiver o jogo mesmo, vale o 365scores
            k = json.dumps([tip.get("tipster"), tip.get("msg_id"), tip.get("tipo"), tip.get("time"), tip.get("linha"),
                            tip.get("times"), tip.get("inicio")], default=str)
            primeira = _SO_UMA.setdefault(k, time.time())
            if time.time() - primeira < SO_UMA_ESPERA:
                return None
            log.info(f"Resultados: só o 365scores tem {tip.get('times')} ({r[1]}): vale ele depois de {SO_UMA_ESPERA // 60} min")
        elif decidido(r) and decidido(r2):
            if r[0] != r2[0] and tip.get("_prorrog") and not re.search(r"prorroga|classific", str(tip.get("mercado") or ""), re.I):
                log.info(f"Resultados: {tip.get('times')} teve prorrogação: vale o 365scores (90 min) {r[1]}; Flashscore (com a prorrogação) {r2[1]}")
                r = (r[0], r[1] + " · 90 min, a prorrogação não conta")
            elif r[0] != r2[0]:
                log.error(f"Resultados: fontes divergem {tip.get('times')}: 365 {r[1]} / Flashscore {r2[1]}")
                return "conferir", f"as fontes não batem (365scores: {r[1]} / Flashscore: {r2[1]})"
            tip["_fonte"] = "365scores + Flashscore"
        if r is not None:
            return None if r == ("aguardar",) else r
        if tip.get("esporte") in ("tennis", "handball"):
            return None  # a ESPN não tem esses
    # 14/12 (dono: "liga o site da nhl pras props de hoquei"): a ESPN bloqueou o servidor (403 desde 03/12) e as props
    # da NHL ficavam abertas -> API oficial da NHL
    # + 365scores como 2ª fonte (mesmos números da NHL, conferido jogador por jogador): as duas decidiram diferente =
    # conferir; a NHL fora do ar = vale o 365scores
    if tip.get("tipo") == "jogador" and tip.get("esporte") == "hockey":
        try:
            rn = _jogador_nhl(tip)
        except Exception as ex:
            log.error(f"Resultados: NHL falhou ({type(ex).__name__}: {ex})")
            rn = None
        try:
            r3 = _jogador_365_hoquei(dict(tip))
        except Exception as ex:
            log.error(f"Resultados: 365scores hóquei falhou ({type(ex).__name__}: {ex})")
            r3 = None
        ok = lambda r: r is not None and r[0] != "conferir"
        if ok(rn) and ok(r3) and rn[0] != r3[0]:
            return "conferir", f"as fontes não batem (NHL: {rn[1]} / 365scores: {r3[1]})"
        if ok(rn):
            tip["_fonte"] = "NHL + 365scores" if ok(r3) else "NHL"
            return rn
        if ok(r3):
            tip["_fonte"] = "365scores"
            return r3
        if rn is not None:
            tip["_fonte"] = "NHL"
            return rn
    caminho, e, resumo = _achar_jogo(tip)
    tip["_fonte"] = "ESPN"
    if not e:
        # prop de jogador de futebol que a ESPN não tem (26/11 Sonko, Gent x Crvena Zvezda: 2 chutes no 1º tempo e não
        # fechava): o 365scores decide (ao vivo só o que já está decidido, como o Over que passou da linha)
        if tip.get("tipo") == "jogador" and tip.get("esporte") in ("soccer", None):
            try:
                r365 = _jogador_365(tip)
            except Exception:
                r365 = None
            if r365 is not None:
                tip["_fonte"] = "365scores"
                return r365
        if tip.get("tipo") == "jogador" and tip.get("esporte") == "football" and tip.get("stat") == "TCK":
            try:
                r365 = _tackles_365(tip)
            except Exception:
                r365 = None
            if r365 is not None:
                tip["_fonte"] = "365scores"
                return r365
        if tip.get("tipo") == "jogador" and tip.get("esporte") == "basketball":
            try:
                r365 = _jogador_365_basquete(tip)
            except Exception:
                r365 = None
            if r365 is not None:
                tip["_fonte"] = "365scores"
                return r365
        return None  # ainda não está na ESPN (ou não achou): tenta de novo; em 48 h vai para conferir
    estado = e["status"]["type"]
    if not estado.get("completed"):
        if estado.get("state") == "in" and tip.get("tipo") == "jogador":  # ao vivo: prop que já passou da linha
            resumo = _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=60)
            stats = _stats_da_tip(resumo, tip)
            if (stats or {}).get("_reserva"):
                return None  # começou no banco: a casa pode devolver -> não decide ao vivo (vai para você no fim)
            valor = _valor_stat(stats, tip["stat"]) if stats else None
            saiu = (stats or {}).get("_saiu")
            if not saiu and "basketball" in caminho and str((stats or {}).get("PF")) == "6":
                saiu = "excluído com 6 faltas"
            if saiu and valor is not None and (sub := _sub_segura(tip, stats)):
                valor, saiu = valor + sub[0], None  # quem entrou ainda está jogando: segue ao vivo com a soma
            if saiu and valor is not None:
                # jogador fora do jogo (Stake não tem substituição segura em props): resultado já é final
                return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g} ({saiu})"
            # a ESPN corrige estatística no meio do jogo (31/10: Markkanen 7 rebotes ao vivo -> 6 no final): só decide
            # ao vivo com folga de 1 além da linha; no fim do jogo reconferir_ao_vivo() confere de novo
            # 10/12 (dono: "liquide sempre ao vivo as que derem green"): basquete, Over que passou da linha = green na hora
            # 23/12 (dono: "pode marcar red assim que passar a linha e, após 10 minutos do jogo finalizado, revise as stats"):
            # basquete sem folga também no Under; o fim do jogo + 10 min é revisado em reconferir_ao_vivo()
            folga = 0 if "basketball" in caminho else 1
            d = _cedo(tip["lado"], tip["linha"], valor - folga) if valor is not None else None
            if d is not None:
                return d, f"{valor:g} (ao vivo)"
            # futebol: sem a folga, mas a ESPN e o 365scores já mostram a linha batida = decide (07/11 Envios 9862 Zenon
            # Over 0.5 chutes no gol: 1 chute no 1º tempo e ficava esperando o fim do jogo)
            sem_folga = _cedo(tip["lado"], tip["linha"], valor) if valor is not None else None
            if sem_folga is not None and "soccer" in caminho:
                try:
                    r365 = _jogador_365(dict(tip))
                except Exception:
                    r365 = None
                if r365 and r365[0] == sem_folga:
                    return sem_folga, f"{valor:g} (ao vivo · ESPN e 365scores)"
        return None
    if estado.get("name") in ("STATUS_CANCELED", "STATUS_POSTPONED"):
        return 0, "jogo cancelado/adiado"
    tipo = tip.get("tipo")
    if tipo == "jogador":
        resumo = resumo or _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=300)
        stats = _stats_da_tip(resumo, tip)
        if not stats:
            return "conferir", "jogador não encontrado no box score"
        # não jogou = devolvida. Basquete: minutos (MIN); hóquei: tempo de gelo (TOI); futebol americano: só o "didNotPlay"
        if "basketball" in caminho:
            nao_jogou = stats.get("MIN") in ("0", "--", None)
        elif "hockey" in caminho:
            nao_jogou = stats.get("TOI") in ("0:00", "--", None)
        else:
            nao_jogou = False
        if stats.get("_dnp") or nao_jogou:
            return 0, "jogador não jogou (devolvida)"
        if stats.get("_reserva"):
            # começou no banco (05/11 Erick Pulga: deu GREEN e a BC.Game devolveu): cada casa tem a sua regra -> pergunta
            return "conferir", f"{tip['jogador']} começou no banco — veja se a casa devolveu (BC.Game devolve; a Bingo já PAGOU reserva que marcou: 25/11 Dembélé)"
        valor = _valor_stat(stats, tip["stat"])
        if valor is None:
            return "conferir", f"estatística {tip['stat']} não disponível"
        if sub := _sub_segura(tip, stats):  # substituição segura: soma quem entrou no lugar dele
            return _liquidar(tip["lado"], tip["linha"], valor + sub[0]), \
                f"{valor + sub[0]:g} ({tip['jogador']} {valor:g} + {sub[1]} {sub[0]:g}, substituição segura)"
        return _liquidar(tip["lado"], tip["linha"], valor), f"{valor:g}"
    placar = _placar(e, tip.get("periodo", "ft"), caminho)
    if not placar:
        return "conferir", "placar do período não disponível"
    nomes = list(placar)
    total = sum(placar.values())
    if tipo == "total":
        return _liquidar(tip.get("lado"), tip.get("linha"), total), f"{' x '.join(f'{v:g}' for v in placar.values())}"
    if tipo in ("escanteios", "cartoes"):
        resumo = _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=300)
        chaves = ("wonCorners",) if tipo == "escanteios" else ("yellowCards",) if tip.get("amarelos") else ("yellowCards", "redCards")
        try:
            v = sum(float(x["displayValue"]) for t in resumo["boxscore"]["teams"] for x in t["statistics"] if x["name"] in chaves
                    and (not tip.get("time") or _parecido(tip["time"], t["team"]["displayName"]) >= 0.8))  # do time
        except Exception:
            return "conferir", f"{tipo} não disponíveis"
        return _liquidar(tip.get("lado"), tip.get("linha"), v), f"{v:g} {tipo}"
    if tipo == "dnb":  # vencedor (sem empate): empate devolve
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        outro = [n for n in nomes if n != alvo][0]
        frac = 1 if placar[alvo] > placar[outro] else 0 if placar[alvo] == placar[outro] else -1
        return frac, " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "chance_dupla":
        a, b = list(placar.values())
        if not tip.get("com_empate"):  # "Time A ou Time B": só perde no empate
            return (1 if a != b else -1), " x ".join(f"{v:g}" for v in placar.values())
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n))
        outro = [n for n in nomes if n != alvo][0]
        return (1 if placar[alvo] >= placar[outro] else -1), " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "par_impar":  # 10/12: 0 é par
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n)) if tip.get("time") else None
        n_ = placar[alvo] if alvo else sum(placar.values())
        return (1 if (n_ % 2 == 0) == bool(tip.get("par")) else -1), " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "faixa_gols":  # 16/12 "Multi-gols: 1-4"
        alvo = max(nomes, key=lambda n: _nota_nome(tip.get("time") or "", n)) if tip.get("time") else None
        n_ = placar[alvo] if alvo else sum(placar.values())
        return (1 if tip["gols_min"] <= n_ <= tip["gols_max"] else -1), " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "ambas":
        ambas = all(v > 0 for v in placar.values())
        return (1 if ambas == tip.get("sim", True) else -1), " x ".join(f"{v:g}" for v in placar.values())
    if tipo == "empate":
        vals = list(placar.values())
        return (1 if vals[0] == vals[1] else -1), " x ".join(f"{v:g}" for v in vals)
    alvo = _alvo_do_placar(tip, nomes)
    if not alvo:
        return "conferir", "não sei de qual time é a aposta"
    outro = next(n for n in nomes if n != alvo)
    if tipo == "vencedor":
        return (1 if placar[alvo] > placar[outro] else -1), f"{placar[alvo]:g} x {placar[outro]:g}"
    if tipo == "time_total":
        return _liquidar(tip.get("lado"), tip.get("linha"), placar[alvo]), f"{alvo} {placar[alvo]:g}"
    if tipo == "handicap":
        dif = placar[alvo] - placar[outro]
        # handicap +h no time = ganha se dif + h > 0; vira over/under de (−h) na diferença
        if tip.get("europeu") and dif + tip["handicap"] == 0:
            return -1, f"{placar[alvo]:g} x {placar[outro]:g} (empate no handicap europeu)"
        return _liquidar("over", -tip["handicap"], dif), f"{placar[alvo]:g} x {placar[outro]:g}"
    return "conferir", "mercado não reconhecido"


NOME_STAT = {"PF": "Faltas", "PTS": "Pontos", "REB": "Rebotes", "AST": "Assistências", "3PM": "Cestas de 3", "SOG": "Chutes ao gol",
             "SH": "Finalizações (remates)", "SOT": "Chutes no gol",
             "G": "Gols", "GA": "Gols + Assistências", "PRA": "Pontos + Rebotes + Assistências", "PR": "Pontos + Rebotes", "PA": "Pontos + Assistências",
             "RA": "Rebotes + Assistências", "STL": "Roubos de bola", "BLK": "Tocos", "SB": "Roubos + Tocos", "REC": "Recepções", "SV": "Defesas",
             "DD": "Duplo-duplo", "TD": "Triplo-duplo",
             "SH_FORA": "Chutes de fora da área", "SH_DENTRO": "Chutes de dentro da área", "SH_OFF": "Chutes para fora",
             "FC": "Faltas cometidas", "FS": "Faltas sofridas", "TKL": "Desarmes", "TCK": "Tackles + assistências", "OFF": "Impedimentos", "FTA": "Tentativas de lance livre", "FTM": "Lances livres convertidos", "FGA": "Arremessos tentados", "3PA": "Tentativas de 3 pontos", "2PA": "Tentativas de 2 pontos", "2PM": "Cestas de 2 convertidas",
             "PASS_YDS": "Jardas de passe", "PASS_ATT": "Tentativas de passe", "PASS_CMP": "Passes completos", "PASS_TD": "Passes para touchdown", "ANY_TD": "Touchdowns", "TOV": "Perdas de bola", "INT": "Interceptações lançadas", "FGM": "Field goals",
             "RUSH_YDS": "Jardas de corrida", "RUSH_ATT": "Tentativas de corrida", "TGT": "Alvos (targets)", "REC_YDS": "Jardas de recepção",
             "REC_LONG": "Maior recepção (jardas)", "RUSH_LONG": "Maior corrida (jardas)", "G_CAB": "Gols de cabeça",
             "G_FORA": "Gols de fora da área", "G_PEN": "Gols de pênalti"}


def tripla_ht(t):
    """Método HT (25/11): vencedor do 1º tempo + ambas marcam não no 1º tempo + primeiro a marcar, do MESMO jogo."""
    ps = t.get("pernas") or []
    return t.get("tipo") == "combo" and len(ps) == 3 and         sorted((str(p.get("tipo")), p.get("periodo") or "ft") for p in ps) == [("ambas", "1t"), ("primeiro_gol", "ft"), ("vencedor", "1t")]         and not any(p.get("sim") for p in ps) and len({tuple(p.get("times") or t.get("times") or ()) for p in ps}) == 1


def descricao(t):
    """A aposta em português, curta: "Jrue Holiday – Assistências Over 3.5" / "Total de gols Under 5.75" """
    if t.get("descricao_fixa"):  # mercado que o bot não monta sozinho (liquidado à mão; 09/11 Oca 11580)
        return t["descricao_fixa"]
    lado = {"over": "Over", "under": "Under"}.get(t.get("lado"), "")
    linha = f" {lado} {t['linha']:g}" if t.get("linha") is not None and lado else ""
    per = " (1º tempo)" if t.get("periodo") == "1t" else " (innings 1 a 5)" if t.get("periodo") == "5inn" else \
        f" ({t['set']}º set)" if t.get("set") else \
        f" ({t['quarto']}º {'período' if t.get('esporte') == 'hockey' else 'quarto'})" if t.get("quarto") and t.get("tipo") != "jogador" else ""
    tipo = t.get("tipo")
    # futebol: linha inteira (3.0) ou de quarto (2.25/2.75) é ASIÁTICA (no número exato devolve/meio) — tem que ficar claro
    asiatica = lambda x: x is not None and (x % 0.5 != 0 or x % 1 == 0)
    if t.get("esporte") in ("soccer", None) and tipo in ("total", "time_total", "escanteios", "cartoes") and \
            linha and asiatica(t.get("linha")):
        linha += " (asiática)"
    if t.get("esporte") in ("soccer", None) and tipo == "handicap" and not t.get("europeu") and asiatica(t.get("handicap", 0)):
        per += " (asiático)"
    if tipo == "combo":
        return "Combo: " + " + ".join(descricao(dict(p, esporte=p.get("esporte") or t.get("esporte"))) for p in t.get("pernas") or [])
    if tipo == "sem_sofrer":
        return f"{t.get('time')} sem sofrer gols"
    if tipo == "jogador":
        if t.get("quarto"):
            return f"{t['jogador']} – {NOME_STAT.get(t['stat'], t['stat'])} no {t['quarto']}º quarto{linha}"
        if t.get("stat") in ("DD", "TD"):
            return f"{t['jogador']} – {NOME_STAT[t['stat']]}"
        return f"{t['jogador']} – {NOME_STAT.get(t['stat'], t['stat'])}{linha}"
    total = {"soccer": "Total de gols", "basketball": "Total de pontos", "hockey": "Total de gols",
             "handball": "Total de gols", "tennis": "Total", "baseball": "Total de corridas"}.get(t.get("esporte"), "Total")
    return {
        "total": f"{total}{linha}{per}",
        "time_total": f"{total} – {t.get('time') or ''}{linha}{per}",
        "escanteios": f"Escanteios{' – ' + t['time'] if t.get('time') else ''}{linha}{per}",
        "cartoes": f"Cartões{' amarelos' if t.get('amarelos') else ''}{' – ' + t['time'] if t.get('time') else ''}{linha}{per}",
        "ambas": f"Ambas marcam: {'Sim' if t.get('sim', True) else 'Não'}{per}",
        "corrida_esc": f"Corrida aos {t.get('n')} escanteios: {t.get('time') or ''}{per}",
        "faixa_gols": f"Gols{' – ' + t['time'] if t.get('time') else ''}: entre {t.get('gols_min')} e {t.get('gols_max')}{per}",
        "par_impar": f"Gols{' – ' + t['time'] if t.get('time') else ''}: {'par' if t.get('par') else 'ímpar'}{per}",
        "empate": f"Empate{per}", "vencedor": f"Vencedor{' do mapa ' + str(t['mapa']) if t.get('mapa') else ''}: {t.get('time') or ''}{per}",
        "primeiro_gol": f"{t.get('time') or ''} marca o 1º gol",
        "pag_antecipado": f"{t.get('time') or ''} vence (pagamento antecipado com 1 gol)",
        "classificar": f"{t.get('time') or ''} se classifica",
        "primeiro_cartao": f"Primeiro cartão: {t.get('time') or ''}",
        "primeiro_td": f"{t.get('jogador') or ''} marca o 1º touchdown",
        "primeiro_escanteio": f"Primeiro escanteio: {t.get('time') or ''}{per}",
        "gol_cada_tempo": f"Gol nos dois tempos (mais de 0.5 em cada): {'Não' if t.get('sim') is False else 'Sim'}",
        "esc_janela": f"Escanteios{' – ' + t['time'] if t.get('time') else ''} até os {t.get('ate_min')} min{linha}",
        "gol_contra": f"Gol contra no jogo: {'Sim' if t.get('sim') else 'Não'}",
        "vence_tempos": f"{t.get('time') or ''} vence " + ("um dos tempos" if t.get("um") else "os dois tempos"),
        "marca_tempos": f"{t.get('time') or ''} marca nos dois tempos: {'Não' if t.get('sim') is False else 'Sim'}",
        "metade_produtiva": "Parte mais produtiva: " + {"1": "1º tempo", "2": "2º tempo"}.get(t.get("escolha"), "empate"),
        "metodo": f"{t.get('time') or ''} vence por " + (" / ".join(t["metodo"]) if isinstance(t.get("metodo"), list)
                                                           else t.get("metodo") or "?"),
        "dnb": f"Vencedor (sem empate): {t.get('time') or ''}{per}",
        "escanteios_1x2": f"1x2 Escanteios: {'Empate' if t.get('empate') else t.get('time') or ''}{per}",
        "cartoes_1x2": (f"Dupla chance Cartões{' amarelos' if t.get('amarelos') else ''}: {t.get('time') or ''} ou empate{per}"
                        if t.get("com_empate") else f"1x2 Cartões: {'Empate' if t.get('empate') else t.get('time') or ''}{per}"),
        "estat_1x2": f"1x2 {NOME_ESTAT.get(t.get('estat'), '')}: {'Empate' if t.get('empate') else t.get('time') or ''}",
        "estat_handicap": f"Handicap de {NOME_ESTAT.get(t.get('estat'), '').lower()} {t.get('time') or ''} {t.get('handicap') or 0:+g}",
        "estat_time": f"{NOME_ESTAT.get(t.get('estat'), '')}{' – ' + t['time'] if t.get('time') else ' (jogo)'}{linha}",
        "chance_dupla": (f"Chance dupla: {t.get('time') or ''} ou empate{per}" if t.get("com_empate")
                         else f"Chance dupla: sem empate{per}"),
        "handicap": f"Handicap {t.get('time') or ''} {t.get('handicap', 0):+g}{per}",
        "booking_vencedor": f"Mais pontos de cartão: {t.get('time') or ''}" if t.get("time") != "empate" else "Pontos de cartão: empate",
        "booking_total": f"Pontos de cartão{linha}",
        "handicap_escanteios": f"Handicap de escanteios {t.get('time') or ''} {t.get('handicap', 0):+g}{per}",
        "handicap_cartoes": f"Handicap de cartões {t.get('time') or ''} {t.get('handicap', 0):+g}{per}",
        "total_sets": f"Sets exatos: {t.get('linha')}" if t.get("lado") == "exato" else f"Total de sets{linha}", "total_games": f"Total de games{linha}",
        "handicap_games": f"Handicap de games {t.get('time') or ''} {t.get('handicap', 0):+g}",
        "rounds": f"Total de rounds{linha}",
        "rebaixamento": f"{t.get('time') or ''} rebaixado ({t.get('liga_nome') or t.get('liga') or ''}): {'Sim' if t.get('sim', True) else 'Não'}",
        "placar_exato": f"Resultado exato: {t.get('time') or ''} " + (" ou ".join(f"{a}-{b}" for a, b in t["placares"]) if t.get("placares")
                                                                       else f"{t.get('gols_time', '?')}-{t.get('gols_outro', '?')}"),
        "vence_round": f"{t.get('time') or ''} vence" + (f" por {' / '.join(t['metodo']) if isinstance(t['metodo'], list) else t['metodo']}"
                                                         if t.get("metodo") else "") + f" no round {t.get('round')}",
    }.get(tipo, (t.get("texto") or "")[:80])


def _texto_resultado(t):
    emoji = {"green": "✅ GREEN", "red": "❌ RED", "devolvida": "↩️ DEVOLVIDA", "meio_green": "✅ MEIO GREEN",
             "meio_red": "❌ MEIO RED"}[t["status"]]
    aposta = descricao(t)
    u = t.get("unidades")
    pl = t.get("pl_u")
    import html
    return (f"{emoji} · <b>{html.escape(t['tipster'])}</b>\n"
            + (f"{html.escape(' x '.join(t['times']))}\n" if t.get("times") else "")
            + f"<b>{html.escape(aposta)}</b>\n"
            + f"Resultado: <b>{html.escape(str(t.get('placar', '')))}</b>\n"
            + ((f"📅 Jogo {t['jogo_inicio']}" + (f" · {t['fonte']}" if t.get("fonte") else "") + "\n") if t.get("jogo_inicio") else "")
            + (f"@{t['odd']:g}" if t.get("odd") else "") + (f" · {t['casa']}" if t.get("casa") else "")
            + (f" · {u:g}u → <b>{pl:+.2f}u</b>" if u is not None and pl is not None else ""))


def _status(frac):
    return {1: "green", 0.5: "meio_green", 0: "devolvida", -0.5: "meio_red", -1: "red"}[frac]


def _pl(t, frac):
    u, odd = t.get("unidades"), t.get("odd")
    if u is None:
        return None
    if frac > 0:
        return round(u * frac * ((odd or 1) - 1), 2) if odd else None
    return round(u * frac, 2)


def botao_tip(t):
    """Botão "📌 Ver a tip" na mensagem do resultado (08/12, pedido do dono): leva à mensagem da tip no grupo.
    Vai em todo envio E edição (editMessageText sem reply_markup apaga o botão)."""
    m = str((t or {}).get("msg_id") or "").split("#")[0]
    if not m.isdigit() or int(m) <= 0:
        return {}
    return {"reply_markup": {"inline_keyboard": [[{"text": "📌 Ver a tip",
                                                   "url": f"https://t.me/c/{str(abs(cupula.GRUPO))[3:]}/{m}"}]]}}


RESULTADO_NA_TIP = False  # 30/10 noite: o grupo preferiu o tópico 📊 Resultados separado (não responder a tip)


def _postar(t):
    """Green/red no tópico 📊 Resultados. (Com RESULTADO_NA_TIP=True: como RESPOSTA à mensagem da tip, no tópico do
    tipster; tip postada por outro bot (2%) vai pela conta do usuário — o Telegram não deixa bot responder bot.)"""
    msg = int(str(t["msg_id"]).split("#")[0]) if str(t.get("msg_id", "")).split("#")[0].isdigit() else None
    if not RESULTADO_NA_TIP:
        msg = None  # vai para o tópico 📊 Resultados (abaixo)
    topico = next((tid for tid, nome in cupula.TOPICOS.items() if nome == t.get("tipster")), None)
    if not msg:  # tip sem mensagem no grupo (ex.: registrada à mão): vai para o tópico 📊 Resultados, como antes
        d = _ler()
        if not d.get("topico"):
            return False
        r = cupula._api("sendMessage", chat_id=cupula.GRUPO, message_thread_id=d["topico"], text=_texto_resultado(t),
                        parse_mode="HTML", disable_web_page_preview=True, **botao_tip(t))
        return r.get("message_id")
    dados = {"chat_id": cupula.GRUPO, "text": _texto_resultado(t), "parse_mode": "HTML", "disable_web_page_preview": True,
             "reply_parameters": {"message_id": msg, "allow_sending_without_reply": True}}
    if topico:
        dados["message_thread_id"] = topico
    r = cupula._api("sendMessage", **dados)
    if (r.get("reply_to_message") or {}).get("message_id") != msg:
        pela_conta = cupula.responder_no_grupo(msg, dados["text"])
        if pela_conta:
            try:
                cupula._api("deleteMessage", chat_id=cupula.GRUPO, message_id=r["message_id"])
            except Exception:
                pass
            return pela_conta
    return r.get("message_id")


def criar_topico():
    """Cria o tópico "📊 Resultados" (o @CupulaTips_Bot precisa ser admin com 'Gerenciar tópicos')."""
    d = _ler()
    if d.get("topico"):
        return d["topico"]
    r = cupula._api("createForumTopic", chat_id=cupula.GRUPO, name="📊 Resultados")
    d["topico"] = r["message_thread_id"]
    _gravar(d)
    cupula._api("sendMessage", chat_id=cupula.GRUPO, message_thread_id=d["topico"], parse_mode="HTML",
                text="📊 <b>Resultados das tips da Cúpula</b>\nAqui entram só as tips liquidadas (green/red), "
                     "conferidas na casa e na odd em que foram enviadas.")
    return d["topico"]


_lesoes = {"em": 0, "fora": {}}


def _fora_nba():
    """{nome normalizado: comentário} dos jogadores da NBA marcados como OUT na ESPN (atualiza a cada 5 min).
    (O RotoWire bloqueia acesso automático; a ESPN traz o mesmo status: Out / Day-To-Day / Questionable.)"""
    import time as _t
    if _t.time() - _lesoes["em"] > 300:
        fora = {}
        for time in _lista_lesoes("basketball/nba", 300):
            for i in time.get("injuries") or []:
                comentario = i.get("shortComment") or ""
                # "Out" com comentário dizendo que vai jogar ("expected to play", Cameron Johnson 30/10) não conta
                if (i.get("status") or "").lower() == "out" and not re.search(
                        r"expected to play|will play|is available|cleared to play|probable|questionable|game-time|"
                        r"will return|set to return|expected to return", comentario, re.I):
                    fora[_norm(i.get("athlete", {}).get("displayName", ""))] = comentario
        _lesoes.update(em=_t.time(), fora=fora)
    return _lesoes["fora"]


def anular_fora_do_jogo():
    """Tip de jogador da NBA cujo jogador está OUT na ESPN, a partir de 45 min antes do jogo: devolvida já (sem esperar
    o fim do jogo). Questionable/Day-To-Day não mexe — só 'Out'."""
    agora = datetime.now(timezone.utc)
    try:
        fora = _fora_nba()
    except Exception as ex:
        log.error(f"Resultados: lesões da ESPN -> {ex}")
        return
    if not fora:
        return
    for chave, t in list(_ler()["tips"].items()):
        if t["status"] != "aberta" or t.get("tipo") != "jogador" or t.get("esporte") != "basketball":
            continue
        ini = (t.get("vinculo") or {}).get("inicio")
        if not ini or datetime.fromisoformat(ini).astimezone(timezone.utc) - agora > timedelta(minutes=45):
            continue
        # 25/12: a lista de lesões é a de HOJE -> só vale para o jogo de agora (até 3 h depois do início). Tip antiga sem
        # resultado (Lemos 41335, jogo de 18/12) foi anulada pela lesão de 25/12 e postada no grupo
        if agora - datetime.fromisoformat(ini).astimezone(timezone.utc) > timedelta(hours=3):
            continue
        # nome completo tem que ser IGUAL ("Jarace Walker" ≠ "Jabari Walker"); só sobrenome ("Sengun"): um único jogador fora
        sufixo = {"jr", "sr", "ii", "iii", "iv"}
        limpo = lambda s: " ".join(x for x in _norm(s).split() if x not in sufixo)
        nome = limpo(t.get("jogador") or "")
        if len(nome.split()) >= 2:
            achados = [n for n in fora if limpo(n) == nome]
        else:
            achados = [n for n in fora if nome and nome in limpo(n).split()]
        if len(achados) != 1:
            continue
        achado = achados[0]
        with cupula._trava:
            d = _ler()
            t2 = d["tips"].get(chave)
            if not t2 or t2["status"] != "aberta":
                continue
            t2.update(status="devolvida", placar=f"{t2.get('jogador')} fora do jogo (ESPN: Out) — aposta anulada",
                      pl_u=0.0, liquidada_em=agora.isoformat(timespec="seconds"), fonte="ESPN (lesões)",
                      jogo_inicio=datetime.fromisoformat(ini).astimezone(BRT).strftime("%d/%m %H:%M"))
            _gravar(d)
        log.info(f"Resultados: {chave} devolvida — {t.get('jogador')} OUT na ESPN ({fora[achado][:80]})")
    postar_fila()


_vinculando = set()  # tips sem jogo sendo procuradas agora (no máximo 3 ao mesmo tempo)
_vinc_tentado_mem = {}  # 19/12: chave -> última procura sem achar o jogo (só na memória, ver vincular)


def _ultima_procura(chave, t):
    """Quando o jogo desta tip foi procurado pela última vez (gravado na tip ou só na memória); nunca = bem antes."""
    q = [_vinc_tentado_mem[chave]] if chave in _vinc_tentado_mem else []
    if t.get("vinculo_tentado"):
        q.append(datetime.fromisoformat(t["vinculo_tentado"]))
    return max(q, default=datetime(2000, 1, 1, tzinfo=timezone.utc))
_conferida_mem = {}  # chave -> última conferência sem resultado (só na memória: não regrava o arquivo a cada 25 s)


def conferir():
    """Confere as tips abertas cujo jogo já deve ter acabado."""
    anular_fora_do_jogo()
    agora = datetime.now(timezone.utc)
    d = _ler()
    a_conferir = []
    for chave, t in list(d["tips"].items()):
        if t["status"] != "aberta":
            continue
        try:  # volta longa (muitos jogos acabando juntos): mostra ao vigia que está andando, senão ele reinicia o serviço
            (cupula.PASTA / "batimento.txt").write_text(datetime.now().isoformat(timespec="seconds"))
        except Exception:
            pass
        recebida = datetime.fromisoformat(t["recebida"])
        v = t.get("vinculo") or {}
        # tip sem jogo ligado (o servidor reiniciou no meio, fonte fora do ar...): tenta de novo a cada 10 min,
        # mesmo antes do jogo — não espera a hora do jogo para descobrir que não achou
        # (em paralelo: 07/11 cada volta levava ~15 min tentando achar jogo de tip sem vínculo, e o GREEN do Espanyol W
        # Envios 9236 ficou esperando)
        if not v and chave not in _vinculando and len(_vinculando) < 3 and \
                agora - _ultima_procura(chave, t) > timedelta(minutes=10):
            _vinculando.add(chave)

            def _vinc(c=chave):
                try:
                    vincular(c)
                finally:
                    _vinculando.discard(c)
            import threading
            threading.Thread(target=_vinc, daemon=True).start()
            continue
        # múltipla de jogos diferentes: o vínculo/início é só do 1º jogo; a outra perna pode acabar antes e já dar red
        # (04/11 Envios 6451: Seoul perdeu o 1º tempo às 7h e o bot esperava o Tlaxcala das 22h). Confere a cada 2 min.
        varios_jogos = t.get("tipo") == "combo" and len({tuple(p.get("times") or []) for p in t.get("pernas") or []}) > 1
        conferida = _conferida_mem.get(chave) or t.get("conferida_em")
        if varios_jogos:
            if conferida and agora - datetime.fromisoformat(conferida) < timedelta(minutes=2):
                continue
        elif t.get("inicio") and datetime.fromisoformat(t["inicio"]).replace(tzinfo=timezone(timedelta(hours=-3))) > agora:
            continue  # jogo ainda não começou
        elif v.get("inicio") and datetime.fromisoformat(v["inicio"]) > agora:
            continue  # jogo (já identificado) ainda não começou
        # (28/11, servidor lento: toda tip com jogo começado era conferida a cada 25 s, até 48 h depois) jogo rolando/recém
        # acabado: 25 s; mais de 4 h do início (NFL com prorrogação passa de 3 h) sem resultado: a cada 5 min; mais de 12 h ou esperando você ("conferir"): 15 min
        espera = timedelta(seconds=25)
        try:
            ini = datetime.fromisoformat(v["inicio"]) if v.get("inicio") else None
            if ini and not ini.tzinfo:
                ini = ini.replace(tzinfo=timezone(timedelta(hours=-3)))
        except ValueError:
            ini = None
        if t.get("pedido_conferir") or (ini and agora - ini > timedelta(hours=12)):
            espera = timedelta(minutes=15)
        elif ini and agora - ini > timedelta(hours=4):
            espera = timedelta(minutes=5)
        if conferida and agora - datetime.fromisoformat(conferida) < espera:
            continue
        if not t.get("tipo"):
            continue  # (antigo) sem mercado: não é tip
        a_conferir.append((chave, t, v, recebida))
    # 16/11 (máquina nova): os resultados das tips são buscados AO MESMO TEMPO (antes um por vez: numa noite com 40 tips
    # abertas a última esperava todas); a gravação continua uma por vez, com a trava, na ordem em que cada uma chega
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _buscar(item):
        chave, t = item[0], item[1]
        try:
            return _resultado(t)
        except Exception as ex:
            log.error(f"Resultados {chave}: {ex}")
            return None
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="conferir") as ex_:
        futuros = {ex_.submit(_buscar, item): item for item in a_conferir}
        for fut in as_completed(futuros):
            chave, t, v, recebida = futuros[fut]
            try:
                (cupula.PASTA / "batimento.txt").write_text(datetime.now().isoformat(timespec="seconds"))
            except Exception:
                pass
            try:
                _aplicar_conferencia(chave, t, v, recebida, fut.result(), agora)
            except Exception as ex:
                log.error(f"Resultados {chave}: gravar resultado -> {ex}")
    try:
        reconferir_ao_vivo()
    except Exception as ex:
        log.error(f"Resultados: reconferência falhou ({ex})")


def _aplicar_conferencia(chave, t, v, recebida, r, agora):
    """Grava o que a conferência achou para uma tip (mesma regra de antes, agora fora do laço)."""
    if True:
        _conferida_mem[chave] = agora.isoformat(timespec="seconds")
        if r is None:
            # 48 h depois do INÍCIO do jogo (se conhecido): tip de NFL mandada na quinta para o jogo de domingo
            # virava "não encontrada" antes de o jogo acontecer (01/11)
            base = datetime.fromisoformat(v.get("inicio_ultimo") or v["inicio"]) if v.get("inicio") else recebida
            if agora - base <= timedelta(hours=48):
                # sem resultado ainda: NÃO regrava o arquivo (4 MB) só para marcar a hora (14/11: dezenas de gravações
                # por minuto seguravam a trava e o aviso da Cloudbet saía minutos depois da tip)
                return
        with cupula._trava:
            d2 = _ler()
            t2 = d2["tips"].get(chave)
            if not t2 or t2["status"] != "aberta":
                return  # mudou enquanto o resultado era buscado (corrigida/liquidada à mão): não mexe
            t2["conferida_em"] = agora.isoformat(timespec="seconds")
            if r is None:
                t2["status"] = "nao_encontrada"  # jogo não achado na ESPN: fica fora, sem te incomodar
                _gravar(d2)
                return
            frac, info = r
            if frac == "conferir":
                # (28/11: regravar as tips de 6,8 MB a cada rodada só para anotar a hora era o maior gasto de CPU do
                # servidor; o aviso "conferir" já não se repete sozinho)
                _mandar_conferir(chave, t2, info)
                return
            t2.update(status=_status(frac), placar=info, pl_u=_pl(t2, frac), liquidada_em=agora.isoformat(timespec="seconds"),
                      jogo_inicio=t.get("_jogo_inicio"), fonte=t.get("_fonte"))
            _gravar(d2)
        log.info(f"Resultados: {chave} {t2['status']} ({info})")
        postar_fila()  # posta (com intervalo seguro); o que não sair agora fica na fila


def reconferir_ao_vivo():
    """Tip decidida ANTES do fim do jogo ("(ao vivo)", jogador excluído/saiu): com o jogo terminado, confere de novo
    com o número final (a fonte corrige estatística: 31/10 Markkanen 7 rebotes ao vivo, 6 no final). Se mudou, corrige
    a tip e edita a mensagem do resultado."""
    agora = datetime.now(timezone.utc)
    for chave, t in list(_ler()["tips"].items()):
        if t["status"] in ("aberta", "nao_encontrada") or t.get("reconferida") or not t.get("liquidada_em") \
                or not re.search(r"\(ao vivo\)|excluído|substituído|\(saiu|lesionad", str(t.get("placar") or "")):
            continue
        if agora - datetime.fromisoformat(t["liquidada_em"]) > timedelta(hours=12):
            continue
        ultima = _conferida_mem.get("re:" + chave) or t.get("reconferida_em")
        if ultima and agora - datetime.fromisoformat(ultima) < timedelta(minutes=5):
            continue
        try:
            (cupula.PASTA / "batimento.txt").write_text(datetime.now().isoformat(timespec="seconds"))
        except Exception:
            pass
        tip = {k: v for k, v in t.items() if not k.startswith("_")}
        tip.update(status="aberta")
        try:
            r = _resultado(tip)
        except Exception as ex:
            log.error(f"Resultados: reconferir {chave}: {ex}")
            r = None
        final = r is not None and r[0] != "conferir" and not re.search(r"\(ao vivo\)|excluído|substituído|\(saiu|lesionad", str(r[1]))
        _conferida_mem["re:" + chave] = agora.isoformat(timespec="seconds")
        if not final:
            continue  # jogo ainda não acabou: tenta na próxima volta (sem regravar o arquivo)
        # 23/12 (dono: "após 10 minutos do jogo finalizado, revise as stats pra ver se foram corrigidas"): o número final
        # só vale 10 min depois de o jogo acabar (a fonte corrige logo depois do apito)
        fim_visto = _conferida_mem.setdefault("fim:" + chave, agora.isoformat(timespec="seconds"))
        if agora - datetime.fromisoformat(fim_visto) < timedelta(minutes=10):
            continue
        with cupula._trava:
            d = _ler()
            t2 = d["tips"].get(chave)
            if not t2:
                continue
            t2["reconferida_em"] = agora.isoformat(timespec="seconds")
            if not final:  # jogo ainda não acabou (ou sem número final): tenta na próxima volta
                _gravar(d)
                continue
            t2["reconferida"] = True
            mudou = _status(r[0]) != t2["status"]
            if mudou:
                log.error(f"Resultados: {chave} CORRIGIDA {t2['status']} -> {_status(r[0])} ({t2['placar']} -> {r[1]})")
                t2.update(status=_status(r[0]), placar=r[1], pl_u=_pl(t2, r[0]))
            _gravar(d)
        if mudou and t2.get("msg_resultado") not in (None, True):
            try:
                cupula._api("editMessageText", chat_id=cupula.GRUPO, message_id=t2["msg_resultado"], parse_mode="HTML",
                            text=_texto_resultado(t2), disable_web_page_preview=True, **botao_tip(t2))
            except Exception as ex:
                log.error(f"Resultados: não consegui editar o resultado corrigido de {chave} -> {ex}")


SEM_POST = {"2%"}  # 25/11: o 2% saiu da Cúpula — as abertas liquidam (painel/planilhas), mas o resultado não vai para o grupo


def postar_fila():
    """Posta no tópico os resultados ainda não postados, 1 a cada 3 s; se o Telegram limitar (429), espera e tenta
    na próxima rodada — nenhum green/red se perde.
    19/12 (serviço cupula-resultados): só UM processo/linha posta por vez (flock em postar.lock, sem esperar): se outro
    já está postando, este sai — o outro posta tudo (nunca o mesmo resultado 2x no grupo)."""
    try:
        import fcntl
    except ImportError:
        return _postar_fila()
    f = open(Path(__file__).resolve().parent / "postar.lock", "a")
    try:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return None
        return _postar_fila()
    finally:
        f.close()


def _postar_fila():
    import time
    # 30/12 (servidor no limite: _ler = cópia inteira das ~19 mil tips, era o que mais gastava aqui): só LÊ -> cópia
    # compartilhada (ler_consulta); a gravação abaixo continua relendo com _ler() dentro da trava
    _so_ler = (lambda: _banco().ler_consulta()) if BANCO_TIPS else _ler
    d = _so_ler()
    recente = (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat()
    # devolvida também vai (jogador fora do jogo, jogo abandonado), mas só as recentes: as antigas não viram spam no grupo
    pendentes = sorted((k for k, t in d["tips"].items() if t["status"] not in ("aberta", "nao_encontrada")
                        and (t["status"] != "devolvida" or (t.get("liquidada_em") or "") >= recente)
                        and not t.get("msg_resultado") and t.get("liquidada_em") and t.get("tipster") not in SEM_POST),
                       key=lambda k: d["tips"][k]["liquidada_em"])
    for chave in pendentes:
        t = _so_ler()["tips"][chave]
        if t.get("msg_resultado"):  # (outro processo postou entre a lista e agora)
            continue
        try:
            (cupula.PASTA / "batimento.txt").write_text(datetime.now().isoformat(timespec="seconds"))
        except Exception:
            pass
        try:
            if t.get("msg_reaberta"):  # 19/12: resultado errado reaberto -> EDITA a mensagem antiga (nada de msg nova)
                cupula._api("editMessageText", chat_id=cupula.GRUPO, message_id=t["msg_reaberta"], parse_mode="HTML",
                            text=_texto_resultado(t), disable_web_page_preview=True, **botao_tip(t))
                msg = t["msg_reaberta"]
            else:
                msg = _postar(t)
        except requests.HTTPError as ex:
            if t.get("msg_reaberta") and "not modified" in str(getattr(ex.response, "text", "")):
                with cupula._trava:
                    d3 = _ler()
                    d3["tips"][chave]["msg_resultado"] = d3["tips"][chave].pop("msg_reaberta")
                    _gravar(d3)
                continue
            espera = 30
            try:
                espera = int(ex.response.json().get("parameters", {}).get("retry_after", 30))
            except Exception:
                pass
            log.error(f"Resultados: Telegram pediu para esperar {espera} s ({len(pendentes)} na fila)")
            time.sleep(min(espera, 60))
            return
        except Exception as ex:
            log.error(f"Resultados: não consegui postar {chave} -> {ex}")
            return
        with cupula._trava:
            d3 = _ler()
            d3["tips"][chave]["msg_resultado"] = msg or True
            d3["tips"][chave].pop("msg_reaberta", None)
            _gravar(d3)
        time.sleep(3)


def _mandar_conferir(chave, t, motivo):
    """Não deu para conferir sozinho: manda para você no privado do AUTOMAÇÃO (03/11: no @CupulaTips_Bot se perdia no
    meio das ofertas da Cloudbet); você responde g / r / d."""
    with cupula._trava:
        d = _ler()
        if d["tips"][chave].get("pedido_conferir"):
            return
        d["tips"][chave]["pedido_conferir"] = True
        d["tips"][chave]["motivo_conferir"] = motivo
        _gravar(d)
    try:
        import privado
        privado.avisar_pendencia(chave, d["tips"][chave], motivo)
        with privado._trava:
            e = privado._ler()
            e["avisadas"][f"pend:{chave}"] = {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "vezes": 1}
            privado._gravar(e)
        return
    except Exception as ex:
        log.error(f"Resultados: conferir {chave} no AUTOMAÇÃO falhou ({ex}); vai pelo @CupulaTips_Bot")
    # 21/11: o @CupulaTips_Bot no privado do usuário fica SÓ com os avisos do vigia do Victor (pedido dele): sem a
    # reserva pelo bot (o "conferir" vai pelo AUTOMAÇÃO; se ele falhar, fica no log e na lista de pendências)
    log.info(f"Resultados: conferir {chave} ({motivo}) — sem aviso pelo @CupulaTips_Bot")
    return
    curto = uuid.uuid5(uuid.NAMESPACE_URL, chave).hex[:10]
    with cupula._trava:
        d = _ler()
        d.setdefault("curtos", {})[curto] = chave
        _gravar(d)
    cupula._mandar(f"📝 <b>Conferir tip – {t['tipster']}</b> ({motivo})\n{t.get('texto', '')[:300]}",
                   [{"text": "✅ Green", "callback_data": f"rs:green:{curto}"},
                    {"text": "❌ Red", "callback_data": f"rs:red:{curto}"},
                    {"text": "↩️ Devolvida", "callback_data": f"rs:devolvida:{curto}"}])


def tratar_botao(cq):
    """Botões ✅ ❌ ↩️ do 'conferir': liquida e posta no tópico Resultados."""
    dados = cq.get("data") or ""
    _, status, curto = dados.split(":", 2)
    d = _ler()
    chave = d.get("curtos", {}).get(curto)
    if not chave or d["tips"][chave]["status"] != "aberta":
        cupula._api("answerCallbackQuery", callback_query_id=cq["id"], text="Já resolvida.")
        return
    frac = {"green": 1, "red": -1, "devolvida": 0}[status]
    t = d["tips"][chave]
    t.update(status=status, placar="conferido manualmente", pl_u=_pl(t, frac),
             liquidada_em=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    _gravar(d)
    cupula._api("answerCallbackQuery", callback_query_id=cq["id"], text=f"Marcada como {status}")
    if status != "devolvida":
        try:
            _postar(t)
        except Exception as ex:
            log.error(f"Resultados: não consegui postar {chave} -> {ex}")
    msg = cq.get("message") or {}
    try:
        cupula._api("editMessageText", chat_id=cupula._chat(), message_id=msg["message_id"], parse_mode="HTML",
                    text=(msg.get("text") or "") + f"\n\n→ {status.upper()}")
    except Exception:
        pass


_RELOGIO = {}  # relógio de cada jogo na rodada atual do ao vivo (o mesmo para todas as tips do jogo)


def ao_vivo_dados(barras=None, partidas=None, extras=None):
    """{chave da tip: situação agora} das tips abertas com jogo em andamento (painel público, aba "Ao vivo").
    barras (dict): recebe {chave: {valor, linha, lado, rotulo}} das apostas com linha (barra igual à da bet365).
    partidas (dict): recebe {chave: {id, liga, relogio, casa:{nome, placar, logo}, fora:{...}}} (aba agrupada por jogo).
    extras (dict): outras apostas a acompanhar junto, {chave: tip} (prints do Cúpula Track)."""
    saida = {}
    agora_utc = datetime.now(timezone.utc)
    _RELOGIO.clear()
    fila = []
    # 29/12 (dono: "o bot tá lento"): as tips eram relidas inteiras (~23 MB) a cada rodada de 1 s; agora a leitura só de
    # consulta (a mesma enquanto o banco não muda) e cópia só das tips que entram na rodada
    tips = _banco().ler_consulta()["tips"] if BANCO_TIPS else _ler()["tips"]
    for chave, t in [*tips.items(), *(extras or {}).items()]:
        if t["status"] != "aberta":
            continue
        if not t.get("vinculo"):
            continue  # sem jogo ligado: procurar leva até 40 s por tip e a aba parava minutos (05/11)
        ini = (t.get("vinculo") or {}).get("inicio")
        if ini and datetime.fromisoformat(ini).astimezone(timezone.utc) > agora_utc:
            continue  # ainda não começou: nem consulta as fontes
        t = copy.deepcopy(t)
        fila.append((chave, t, dict(t)))
    # as fontes em paralelo (09/11: uma de cada vez eram ~20 buscas e a rodada levava 8 s; a aba é de 2 em 2 s)
    rapido = getattr(_VIVO, "rapido", False)

    def _uma(item):
        _VIVO.rapido = rapido
        return _situacao_ao_vivo(item[2])
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(12) as ex:  # (16/11: 6 -> 12, máquina nova com 4 processadores)
        situacoes = list(ex.map(_uma, fila))
    for (chave, t, copia), situacao in zip(fila, situacoes):
        if situacao:
            saida[chave] = situacao
            if partidas is not None and copia.get("_partida"):
                partidas[chave] = copia["_partida"]
            if barras is not None and copia.get("_vs"):
                barras[chave] = dict(copia["_vs"], tipo="vs")
            elif barras is not None and copia.get("_valor") is not None and t.get("linha") is not None and t.get("lado") in ("over", "under"):
                rotulo = NOME_STAT.get(t.get("stat"), t.get("stat")) if t.get("tipo") == "jogador" else \
                    {"total": "Gols" if t.get("esporte") in ("soccer", None) else "Corridas" if t.get("esporte") == "baseball" else "Pontos", "time_total": "Gols do time" if t.get("esporte") in ("soccer", None) else "Pontos do time",
                     "escanteios": "Escanteios", "cartoes": "Cartões"}.get(t["tipo"], NOME_ESTAT.get(t.get("estat"), ""))
                barras[chave] = {"valor": copia["_valor"], "linha": t["linha"], "lado": t["lado"], "rotulo": rotulo}
    return saida


def _stats365(g, validade=60):
    """Estatísticas do jogo no 365scores. 10/12 (dono: "jogos ao vivo que não estão contando os cartões. presta atenção!"):
    a estatística de cartões atrasa (AZ x Sturm aos 31': lances com 3 amarelos, estatística 0) -> os cartões de cada time
    são o MAIOR entre a estatística e a contagem dos lances ("Cartão Amarelo"/"Cartão Vermelho")."""
    st = _get(f"{S365}/game/stats/?{P365}&games={g['id']}", None, validade=validade).get("statistics", []) or []
    if g.get("statusGroup") != 3:  # só AO VIVO (no fim vale a estatística: cartão da comissão técnica pode estar nos lances)
        return st
    try:
        ev = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=validade).get("game", {}).get("events") or []
    except Exception:
        return st
    conta = {}
    for e in ev:
        nome = ((e.get("eventType") or {}).get("name") or "").lower()
        tipo = "Cartões vermelhos" if "vermelho" in nome else "Cartões amarelos" if "amarelo" in nome else None
        if tipo and e.get("competitorId") is not None:
            conta[(tipo, e["competitorId"])] = conta.get((tipo, e["competitorId"]), 0) + 1
    if not conta:
        return st
    st = [dict(x) for x in st]
    vistos = set()
    for x in st:
        ch = (x.get("name"), x.get("competitorId"))
        if ch in conta:
            vistos.add(ch)
            atual = _num365(x.get("value"))
            if atual is None or conta[ch] > atual[0]:
                x["value"] = str(conta[ch])
    for (tipo, cid), n in conta.items():  # o 365 ainda nem pôs a linha de cartões
        if (tipo, cid) not in vistos:
            st.append({"name": tipo, "competitorId": cid, "value": str(n)})
    return st


def _estat_ao_vivo(t, g):
    """Escanteios/cartões/faltas... de cada time agora (365scores): 'faltas: Rayo Vallecano 10 x 12 Celta Vigo'.
    Aposta do 1º tempo: o 365 só tem o jogo inteiro -> diz 'no jogo'."""
    tipo = t.get("tipo")
    if tipo in ("escanteios", "handicap_escanteios", "escanteios_1x2"):
        nomes, rotulo = ("Escanteios",), "escanteios"
    elif tipo in ("cartoes", "handicap_cartoes", "cartoes_1x2"):  # (1x2 de cartões: 08/11 sem barra nem contagem)
        nomes, rotulo = (("Cartões amarelos",), "amarelos") if t.get("amarelos") or tipo == "handicap_cartoes" else \
            (("Cartões amarelos", "Cartões vermelhos"), "cartões")
    elif tipo in ("estat_time", "estat_1x2", "estat_handicap"):
        nomes, rotulo = None, NOME_ESTAT.get(t.get("estat"), "estatística").lower()
    else:
        return None
    casa, fora = g["homeCompetitor"], g["awayCompetitor"]
    val = {casa["id"]: 0.0, fora["id"]: 0.0}
    achou = False
    for s in _stats365(g, 30):
        if s.get("competitorId") in val and (s.get("name") in nomes if nomes else s.get("id") == t.get("estat")):
            if (par := _num365(s.get("value"))) is not None:
                val[s["competitorId"]] += par[0]
                achou = True
    if not achou:
        return None
    h, a = val[casa["id"]], val[fora["id"]]
    # 09/12 (dono: "cadê a contagem dos cantos?" num Under 3.5 do 1º tempo aos 21'): enquanto o 2º tempo não começou, o
    # número do jogo É o do 1º tempo -> barra e contagem normais
    ainda_1t = t.get("periodo") == "1t" and (g.get("gameTime") if isinstance(g.get("gameTime"), (int, float)) else 99) <= 45 \
        and not re.search(r"2|segundo|second", g.get("statusText") or "", re.I)
    _marcar_barra(t, casa["name"], fora["name"], h, a, ainda_1t)
    no_jogo = " no 1º tempo" if ainda_1t else " no jogo" if t.get("periodo") == "1t" else ""
    return f"{rotulo}{no_jogo}: {casa['name']} {h:g} x {a:g} {fora['name']} (total {h + a:g})"


def _marcar_barra(t, casa, fora, h, a, ainda_1t=False):
    """Valor da barra do painel. Over/Under: o total (ou o do time). Handicap (05/11, pedido do usuário): os do time
    contra o que ele precisa passar = os do adversário menos o handicap ("Copenhagen -2.5": 3 x 0 -> precisa de mais de 2,5)."""
    if t.get("periodo") == "1t" and not ainda_1t:
        return  # o 365 só tem o jogo inteiro (no 1º tempo ainda vale: ver _estat_ao_vivo)
    tipo = t.get("tipo")
    # 29/12: nos dois sentidos ("Sport Lisboa e Benfica" parecia mais "Sporting CP" que "Benfica" e a barra virava do lado errado)
    do_casa = lambda: max(_parecido(t.get("time") or "", casa), _parecido(casa, t.get("time") or "")) >= \
        max(_parecido(t.get("time") or "", fora), _parecido(fora, t.get("time") or ""))
    if tipo in ("escanteios", "cartoes", "estat_time"):
        t["_valor"] = (h if do_casa() else a) if t.get("time") else h + a
    elif tipo in ("handicap_escanteios", "handicap_cartoes") and t.get("time") and t.get("handicap") is not None:
        # barra "um contra o outro" (pedido do usuário, 05/11): casa x fora, e o time da aposta com o handicap
        t["_vs"] = {"casa": casa, "fora": fora, "h": h, "a": a, "alvo": "casa" if do_casa() else "fora",
                    "handicap": t["handicap"], "europeu": bool(t.get("europeu")),
                    "rotulo": "Escanteios" if tipo == "handicap_escanteios" else "Cartões amarelos"}
    elif tipo in ("cartoes_1x2", "escanteios_1x2", "estat_1x2") and t.get("time") and not t.get("empate"):
        # 1x2 de estatística (pedido do usuário, 08/11): a mesma barra "um contra o outro"; empate perde (handicap 0,
        # europeu), "time ou empate" (dupla chance) = +0,5
        t["_vs"] = {"casa": casa, "fora": fora, "h": h, "a": a, "alvo": "casa" if do_casa() else "fora",
                    "handicap": 0.5 if t.get("com_empate") else 0, "europeu": True, "um_x_dois": True,
                    "rotulo": "Escanteios" if tipo == "escanteios_1x2" else
                    ("Cartões amarelos" if t.get("amarelos") else "Cartões") if tipo == "cartoes_1x2" else
                    NOME_ESTAT.get(t.get("estat"), "Estatística")}


_NFL_COLUNAS = {
    "REC": (3, 10), "REC_YDS": (3, 11), "TGT": (3, 45), "REC_LONG": (3, 13),
    "PASS_CMP": (1, 1), "PASS_ATT": (1, 2), "PASS_YDS": (1, 3), "PASS_TD": (1, 4),
    "TCK": (6, 19), "INT": (1, 5), "RUSH_ATT": (2, 6), "RUSH_YDS": (2, 7), "RUSH_LONG": (2, 9),
}


def _barras_nfl(t, g):
    barras = []
    for p in (t.get("pernas") or [t]):
        stat, nome = p.get("stat"), p.get("jogador")
        if (p.get("tipo") != "jogador" or not nome or stat not in _NFL_COLUNAS
                or p.get("linha") is None or p.get("lado") not in ("over", "under")
                or p.get("quarto") or t.get("quarto") or p.get("periodo", t.get("periodo") or "ft") != "ft"
                or (p.get("times") and t.get("times") and p["times"] != t["times"])):
            continue
        cat, col = _NFL_COLUNAS[stat]
        ids = {m["id"] for m in g.get("members") or [] if m.get("id") and _norm(m.get("name") or "") == _norm(nome)}
        valor = None
        if len(ids) == 1:
            for lado in ("homeCompetitor", "awayCompetitor"):
                dados = ((g[lado].get("lineups") or {}).get("playersStatistics") or {})
                for tabela in dados.get("tables") or []:
                    if tabela.get("categoryId") != cat:
                        continue
                    for row in tabela.get("rows") or []:
                        if row.get("playerId") in ids:
                            for cell in row.get("values") or []:
                                if cell.get("columnNum") == col and re.fullmatch(r"-?\d+", str(cell.get("value"))):
                                    valor = int(cell["value"])
        barras.append(dict(valor=valor, linha=p["linha"], lado=p["lado"], rotulo=nome + " · " + NOME_STAT.get(stat, stat)))
    return barras


def _placar_parcial(t, g):
    """(casa, fora, rótulo) só do 1º tempo / do quarto ou período da aposta, com o jogo rolando (365scores); None = não sei."""
    try:
        if not any(re.match(r"Q\d|P\d|Primeiro Tempo|Intervalo", x.get("name") or "") for x in g.get("stages") or []):
            g = _get(f"{S365}/game/?{P365}&gameId={g['id']}", None, validade=60)["game"]
        est = {x.get("name"): x for x in g.get("stages") or []}
        ok = lambda v: v is not None and v >= 0
        sc = lambda x: (float(x["homeCompetitorScore"]), float(x["awayCompetitorScore"])) if x and \
            ok(x.get("homeCompetitorScore")) and ok(x.get("awayCompetitorScore")) else None
        if t.get("quarto"):
            q = int(t["quarto"])
            pre = "P" if f"P{q}" in est or t.get("esporte") == "hockey" else "Q"
            v = sc(est.get(f"{pre}{q}"))
            return (*v, f"{q}º período" if pre == "P" else f"{q}º quarto") if v else None
        if g.get("sportId") == 1:  # futebol: placar do intervalo, ou o placar atual enquanto o 1º tempo rola
            if v := sc(est.get("Intervalo")):
                return (*v, "1º tempo")
            if re.search(r"1º tempo|primeiro tempo", g.get("statusText") or "", re.I) or (g.get("gameTime") or 99) <= 45:
                return (float(g["homeCompetitor"].get("score") or 0), float(g["awayCompetitor"].get("score") or 0), "1º tempo")
            return None
        if v := sc(est.get("Primeiro Tempo")):  # basquete universitário
            return (*v, "1º tempo")
        q1, q2 = sc(est.get("Q1")), sc(est.get("Q2")) or (0.0, 0.0)
        return (q1[0] + q2[0], q1[1] + q2[1], "1º tempo") if q1 else None
    except Exception:
        return None


def _situacao_ao_vivo(t):
    """'3 até agora · Q3 5:21' / 'Flamengo 1 x 0 Palmeiras · 67'' — ou None se o jogo não está em andamento."""
    agora = None
    try:
        if t.get("tipo") == "jogador":
            caminho, e, _ = _achar_jogo(t)
            if e and e["status"]["type"].get("state") == "in":
                s = _stats_da_tip(_get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=30), t)
                v = _valor_stat(s, t["stat"]) if s else None
                if s and s.get("_dnp") and v is None:
                    situacao = "não entrou em jogo até agora (se não jogar, a aposta é devolvida)"
                elif s and s.get("_saiu"):
                    situacao = f"{v:g} — {s['_saiu']} (final para ele)" if v is not None else s["_saiu"]
                else:
                    if v is None and "soccer" in caminho:  # a ESPN não tem desarmes/faltas/chutes no gol do jogador: 365scores
                        try:
                            c365 = dict(t)
                            _jogador_365(c365)
                            v = c365.get("_valor365")
                        except Exception:
                            v = None
                    situacao = f"{v:g} até agora" if v is not None else "sem estatística ainda"
                # mesmo relógio para todas as tips do mesmo jogo na rodada (04/11: Sennecke 0:34 numa e 0:46 na outra);
                # vem do summary (cache de 30 s), mais novo que o scoreboard (120 s)
                if e["id"] not in _RELOGIO:
                    try:
                        sm = _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=30)
                        _RELOGIO[e["id"]] = sm["header"]["competitions"][0]["status"]["type"]["shortDetail"]
                    except Exception:
                        _RELOGIO[e["id"]] = e["status"]["type"].get("shortDetail", "")
                agora = situacao + f" · {_RELOGIO[e['id']]}"
                try:  # aba "Ao vivo" por partida (pedido do usuário, 11/11): placar e escudos do jogo
                    sm = _get(f"{ESPN}/{caminho}/summary", {"event": e["id"]}, validade=30)
                    cs = {c.get("homeAway"): c for c in sm["header"]["competitions"][0]["competitors"]}
                    lado = lambda c: {"nome": c["team"].get("displayName"), "placar": c.get("score"),
                                      "logo": ((c["team"].get("logos") or [{}])[0].get("href")) or c["team"].get("logo")}
                    t["_partida"] = {"id": f"espn{e['id']}", "liga": caminho.split("/")[-1].upper(), "relogio": _RELOGIO[e["id"]],
                                     "casa": lado(cs["home"]), "fora": lado(cs["away"])}
                except Exception:
                    pass
                if v is not None:
                    t["_valor"] = v  # barra do painel
        # prop de jogador de futebol que a ESPN não tem (26/11 Sonko, Gent x Crvena Zvezda, sumia da aba): placar e número
        # do jogador pelo 365scores
        # (10/12: e de basquete quando a ESPN está bloqueada)
        if agora is None and (t.get("tipo") != "jogador" or t.get("esporte") in ("soccer", None, "basketball", "football")):
            g = _achar365(t)
            if g and g.get("statusGroup") == 3:
                if g.get("sportId") != 1 and g.get("statusText") and ("365", g.get("id")) not in _RELOGIO:
                    # 14/12 (dono: "tem que mostrar em qual QUARTO do jogo está"): basquete/hóquei = período + relógio
                    # ("3º Quarto · 05:12"; no intervalo o relógio vem 00:00 e fica só "Intervalo")
                    rl = (g.get("gameTimeDisplay") or "").strip()
                    _RELOGIO[("365", g.get("id"))] = g["statusText"] + (f" · {rl}" if rl and rl not in ("00:00", "0'") and
                                                                        not re.search(r"interv|fim", g["statusText"], re.I) else "")
                agora = (f"{g['homeCompetitor']['name']} {g['homeCompetitor'].get('score', 0):g} x "
                         f"{g['awayCompetitor'].get('score', 0):g} {g['awayCompetitor']['name']} · "
                         f"{_RELOGIO.setdefault(('365', g.get('id')), g.get('gameTimeDisplay') or '')}")
                h, a = g["homeCompetitor"].get("score", 0) or 0, g["awayCompetitor"].get("score", 0) or 0
                logo = lambda c: (f"https://imagecache.365scores.com/image/upload/f_png,w_64,h_64,c_limit,q_auto:eco,"
                                  f"d_Competitors:default1.png/v1/Competitors/{c['id']}") if c.get("id") else None
                t["_partida"] = {"id": f"365{g.get('id')}", "liga": g.get("competitionDisplayName") or "",
                                 "relogio": _RELOGIO[("365", g.get("id"))],
                                 "casa": {"nome": g["homeCompetitor"]["name"], "placar": h, "logo": logo(g["homeCompetitor"])},
                                 "fora": {"nome": g["awayCompetitor"]["name"], "placar": a, "logo": logo(g["awayCompetitor"])}}
                # 23/12 (dono: "é possível colocar esse mapinha aqui na 365 scores?"): link da página do jogo para o Track
                # embutir (o 365 só olha o nº da liga e dos times no endereço; os nomes podem ser qualquer coisa)
                _esp = {1: "football", 2: "basketball", 3: "tennis", 4: "hockey", 5: "handball", 6: "american-football",
                        7: "baseball", 8: "volleyball", 9: "rugby"}.get(g.get("sportId"))
                _ids = sorted(x for x in (g["homeCompetitor"].get("id"), g["awayCompetitor"].get("id")) if x)
                if _esp and g.get("competitionId") and len(_ids) == 2:
                    t["_partida"]["link365"] = (f"https://www.365scores.com/pt-br/{_esp}/match/liga-{g['competitionId']}/"
                                                f"jogo-{_ids[0]}-{_ids[1]}-{g['competitionId']}#id={g.get('id')}")
                if t.get("esporte") == "football" and t.get("tipo") in ("combo", "jogador"):
                    try:
                        props = _barras_nfl(t, g)
                        if props:
                            t["_partida"]["barras_jogador"] = props
                            if t["tipo"] == "jogador":
                                t["_valor"] = props[0]["valor"]
                    except (KeyError, TypeError, ValueError, AttributeError):
                        log.warning("Track: formato inesperado nas estatísticas NFL")
                elif t.get("tipo") == "jogador":
                    v = None
                    try:
                        c365 = dict(t)
                        if t.get("esporte") == "basketball":
                            _, st = _box365_basquete(c365)
                            v = _valor_stat(st, t["stat"]) if st and st.get("MIN") not in ("0", "", None) else \
                                (0.0 if st else None)
                        else:
                            _jogador_365(c365)
                            v = c365.get("_valor365")
                    except Exception:
                        pass
                    agora = (f"{v:g} até agora · " if v is not None else "sem estatística ainda · ") + agora
                    if v is not None:
                        t["_valor"] = v
                if t.get("periodo") == "5inn":
                    ent = _entradas_365(g)
                    h5, a5 = sum(ent[i][0] for i in ent if i <= 5), sum(ent[i][1] for i in ent if i <= 5)
                    agora += f" · innings 1 a 5: {h5:g} x {a5:g}"
                    if t.get("tipo") == "total":
                        t["_valor"] = h5 + a5
                elif (t.get("periodo") == "1t" or t.get("quarto")) and t.get("tipo") in ("total", "time_total") and \
                        (pp := _placar_parcial(t, g)):
                    # 23/12 (dono: "tem que contar também os mercados de tempos"): barra do 1º tempo / quarto / período
                    if t["tipo"] == "total":
                        t["_valor"] = pp[0] + pp[1]
                    elif t.get("time"):
                        casa_n, fora_n = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
                        t["_valor"] = pp[0] if _parecido(t["time"], casa_n) >= _parecido(t["time"], fora_n) else pp[1]
                    agora += f" · {pp[2]}: {pp[0]:g} x {pp[1]:g}"
                elif t.get("periodo") != "1t" and not t.get("quarto") and t.get("tipo") == "total":
                    t["_valor"] = h + a  # barra do painel: gols/pontos até agora
                elif t.get("periodo") != "1t" and not t.get("quarto") and t.get("tipo") == "time_total" and t.get("time"):
                    casa_n, fora_n = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
                    t["_valor"] = h if _parecido(t["time"], casa_n) >= _parecido(t["time"], fora_n) else a
                # tênis/vôlei: o placar de cada set ("sets 6-4, 2-3 · 2º set")
                sets = [f"{s['homeCompetitorScore']:g}-{s['awayCompetitorScore']:g}" for s in g.get("stages") or []
                        if re.match(r"\d+º set", s.get("name") or "") and (s.get("homeCompetitorScore") or -1) >= 0]
                if sets and t.get("tipo") == "handicap" and t.get("time") and t.get("esporte") == "volleyball" and \
                        t.get("handicap") is not None and abs(t["handicap"]) <= 2.5:
                    # 09/12 (dono: "cadê a contagem dos sets?"): handicap de sets do vôlei = barra sets x sets
                    casa_n, fora_n = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
                    t["_vs"] = {"casa": casa_n, "fora": fora_n, "h": h, "a": a, "handicap": t["handicap"], "europeu": False,
                                "alvo": "casa" if _parecido(t["time"], casa_n) >= _parecido(t["time"], fora_n) else "fora",
                                "rotulo": "Sets"}
                if sets:
                    agora = agora.rstrip(" ·") + f" · sets {', '.join(sets)}" + (f" · {g['statusText']}" if g.get("statusText") else "")
                if est := _estat_ao_vivo(t, g):
                    agora = agora.rstrip(" ·") + f" · {est}"
            elif not g or g.get("statusGroup") not in (3, 4):
                # jogo só no Flashscore (ligas menores): começou, não acabou e tem placar = ao vivo
                # 29/12 (dono: "tem um monte de jogo ao vivo que não aparece"; Shenzhen x Ningbo, CBA): o 365scores tinha o jogo
                # mas parado em "Programação" (hora errada, sem cobertura ao vivo) enquanto o Flashscore já estava no 3º quarto
                j, ini = _acharFS(t)
                if j and not j.get("fim") and ini and ini <= datetime.now(timezone.utc) and None not in j.get("placar", (None,)):
                    agora = f"{j['casa']} {j['placar'][0]} x {j['placar'][1]} {j['fora']} · ao vivo (Flashscore)"
                    t["_partida"] = {"id": f"fs{j['id']}", "liga": _fs_liga(j), "relogio": _fs_relogio(j),
                                     "esporte": FS_ESP.get(j.get("esporte")),
                                     "casa": {"nome": j["casa"], "placar": j["placar"][0]},
                                     "fora": {"nome": j["fora"], "placar": j["placar"][1]}}
                    # 28/12 (dono: "cadê as barras de contagem?" — basquete da Islândia só no Flashscore): total do jogo e do time
                    try:
                        ph, pa = float(j["placar"][0]), float(j["placar"][1])
                        if t.get("periodo") not in ("1t",) and not t.get("quarto") and t.get("tipo") == "total":
                            t["_valor"] = ph + pa
                        elif t.get("periodo") not in ("1t",) and not t.get("quarto") and t.get("tipo") == "time_total" and t.get("time"):
                            t["_valor"] = ph if _parecido(t["time"], j["casa"]) >= _parecido(t["time"], j["fora"]) else pa
                    except (TypeError, ValueError):
                        pass
                    # escanteios/cartões ao vivo também pelo Flashscore (05/11 AZ x Juventus ficava sem barra)
                    if t.get("tipo") in ("escanteios", "cartoes", "handicap_escanteios", "handicap_cartoes") and                             (hv := _fs_estat(j["id"], t)):
                        rot = "escanteios" if "escanteios" in t["tipo"] else "cartões"
                        agora += f" · {rot}: {j['casa']} {hv[0]:g} x {hv[1]:g} {j['fora']} (total {hv[0] + hv[1]:g})"
                        _marcar_barra(t, j["casa"], j["fora"], hv[0], hv[1])
    except Exception as ex:
        log.error(f"ao vivo: {ex}")
    return agora.rstrip(" ·") if agora else agora


def ao_vivo_texto():
    """Comando "ao vivo" no @CupulaTips_Bot: tips abertas com jogo em andamento, por grupo, com o placar/estatística."""
    linhas = []
    for t in [dict(x) for x in _ler()["tips"].values() if x["status"] == "aberta"]:
        agora = _situacao_ao_vivo(t)
        if agora:
            extra = " · ".join(x for x in ((f"@{t['odd']:g}" if t.get("odd") else ""), t.get("casa") or "",
                                           (f"{t['unidades']:g}u" if t.get("unidades") else "")) if x)
            import html
            jogo = " x ".join(t.get("times") or [])
            linhas.append((t["tipster"], f"• <b>{html.escape(descricao(t))}</b>" + (f"\n   {html.escape(jogo)}" if jogo else "")
                           + f"\n   {html.escape(agora)}" + (f"\n   {html.escape(extra)}" if extra else "")))
    if not linhas:
        return ["📺 Nenhuma tip da Cúpula com jogo em andamento agora."]
    # padrão do usuário: UMA mensagem por grupo, com o nome do grupo no topo (divide se passar do limite do Telegram)
    import html
    por_grupo = {}
    for grupo, l in linhas:
        por_grupo.setdefault(grupo, []).append(l)
    partes = []
    for grupo in sorted(por_grupo):
        cab = f"📺 <b>{html.escape(grupo)}</b> — {len(por_grupo[grupo])} ao vivo"
        atual = cab
        for l in por_grupo[grupo]:
            if len(atual) + len(l) + 2 > 3800:
                partes.append(atual)
                atual = cab + " (continuação)"
            atual += "\n\n" + l
        partes.append(atual)
    return partes


def relatorio_noturno():
    """Todo dia ~00:30: lista no privado (sem som) as tips com mais de 8 h ainda sem resultado — nada fica parado calado."""
    agora = datetime.now(BRT)
    if not (agora.hour == 0 and agora.minute >= 30):
        return
    d = _ler()
    if d.get("relatorio_dia") == agora.date().isoformat():
        return
    pendentes = []
    for t in d["tips"].values():
        if t["status"] != "aberta":
            continue
        if datetime.now(timezone.utc) - datetime.fromisoformat(t["recebida"]) < timedelta(hours=8):
            continue
        if t.get("inicio") and datetime.fromisoformat(t["inicio"]).replace(tzinfo=BRT) > agora - timedelta(hours=3):
            continue  # jogo ainda vai acontecer / acabou de acontecer
        jogo = " x ".join(t.get("times") or []) or "jogo não identificado"
        pendentes.append(f"• <b>{t['tipster']}</b> · {descricao(t)} ({jogo})")
    with cupula._trava:
        d = _ler()
        d["relatorio_dia"] = agora.date().isoformat()
        _gravar(d)
    if pendentes and False:  # 21/11: desligado a pedido do usuário (o bot fica só com os avisos do Victor)
        cupula._mandar(f"🗒️ <b>Tips ainda sem resultado ({len(pendentes)})</b>\nNão achei o jogo ou o resultado nas fontes. "
                       "Se quiser, confira estas na mão:\n\n" + "\n".join(pendentes[:60]))



def _achar365_nome_trocado(tip, ini):
    """Jogo que o Flashscore achou e o 365scores escreve com as palavras trocadas ("Asyut Petroleum" = "Petrol Asyut",
    24/11 Envios 19610): mesmo horário, um time IGUAL e o outro com uma palavra igual de 5+ letras. Só se for único."""
    times = [_norm(x).strip() for x in tip.get("times") or []]
    if len(times) != 2 or not ini.tzinfo:
        return None
    pal = lambda x: {w for w in x.split() if len(w) >= 5}
    achados = {}
    for dia in _dias(tip):
        for g in _jogos365(tip.get("esporte"), dia):
            try:
                if abs((datetime.fromisoformat(g["startTime"]) - ini).total_seconds()) > 60:
                    continue
            except Exception:
                continue
            c, f = (_norm(g[x]["name"]).strip() for x in ("homeCompetitor", "awayCompetitor"))
            if any(a == x and pal(b) & pal(y) for a, b in (times, times[::-1]) for x, y in ((c, f), (f, c))):
                achados[g["id"]] = g
    return next(iter(achados.values())) if len(achados) == 1 else None


def _achar_mais_tarde(tip):
    """Jogo de 2 a 6 dias à frente (25/11 Envios 20098: tip na quarta, Nottingham x Chelsea na sexta, ficava sem data):
    os dois times batendo bem, depois da tip, e UM só confronto desses na semana. -> "2026-11-27T17:00:00" (Brasília)."""
    if tip.get("inicio") or len(tip.get("times") or []) != 2 or tip.get("esporte") not in SPORT365 or not tip.get("esporte"):
        return None
    rec = datetime.fromisoformat(tip["recebida"])
    texto = f"{' '.join(tip['times'])} {tip.get('texto') or ''}"
    achados = {}
    for i in range(2, 7):
        for g in _jogos365(tip["esporte"], rec.astimezone(BRT) + timedelta(days=i)):
            c, f = g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]
            if (re.search(BASE_RE, f"{c} {f}", re.I) and not re.search(BASE_RE, texto, re.I)) or _nota_times(tip, c, f) < 0.9:
                continue
            achados[g["id"]] = g.get("startTime")
    if len(achados) != 1 or not next(iter(achados.values())):
        return None
    return datetime.fromisoformat(next(iter(achados.values()))).astimezone(BRT).replace(tzinfo=None).isoformat(timespec="seconds")


def vincular(chave):
    """Assim que a tip chega: acha a partida em TODAS as fontes e guarda os códigos (365scores, Flashscore, ESPN) e o
    horário. Na hora do jogo o bot vai direto nela, sem procurar de novo."""
    d = _ler()
    t = d["tips"].get(chave)
    if not t or t.get("vinculo") or t["status"] != "aberta":
        return
    tip = dict(t)
    v = {}
    if tip.get("tipo") == "rebaixamento":  # não tem jogo: confere pela tabela a partir da data do print (última rodada)
        with cupula._trava:
            d2 = _ler()
            if chave in d2["tips"]:
                ini = tip.get("inicio") or datetime.now().isoformat(timespec="seconds")
                d2["tips"][chave]["vinculo"] = {"inicio": datetime.fromisoformat(ini).replace(
                    tzinfo=timezone(timedelta(hours=-3))).isoformat(), "liga": tip.get("liga")}
                _gravar(d2)
        return
    if tip.get("tipo") == "jogador" and not tip.get("times"):
        # tip sem o jogo ("1️⃣ Josh Cuevas 1.5+ recepções"): outra tip do MESMO jogador, mandada perto (2 dias), já tem o jogo
        rec = datetime.fromisoformat(tip["recebida"])
        def mesmo_jogador(a, b):  # "Pope" = "Kentavious Caldwell-Pope" (sobrenome, até com hífen); "Maluach" = "Khaman Maluach"
            a, b = _norm(a), _norm(b)
            if not a or not b:
                return False
            if a == b:
                return True
            curto, longo = sorted((a, b), key=len)
            return " " not in curto and len(curto) >= 4 and curto in longo.split()
        # só jogo que ainda não começou quando a tip chegou (ou começou há pouco: ao vivo): o de ONTEM do mesmo jogador
        # não serve (31/10: "Simons -2.5 rebotes" pegou 76ers x Knicks de ontem em vez de 76ers @ Hornets de hoje)
        irmas = [o for o in d["tips"].values() if o is not t and o.get("times") and (o.get("vinculo") or {}).get("inicio")
                 and mesmo_jogador(o.get("jogador") or "", tip.get("jogador") or "")
                 and abs((datetime.fromisoformat(o["recebida"]) - rec).total_seconds()) < 2 * 86400
                 and datetime.fromisoformat(o["vinculo"]["inicio"]) > rec - timedelta(hours=3)]
        irma = min(irmas, key=lambda o: datetime.fromisoformat(o["vinculo"]["inicio"])) if irmas else None
        if irma:
            with cupula._trava:
                d2 = _ler()
                if chave in d2["tips"]:
                    d2["tips"][chave].update(times=irma["times"], vinculo=irma["vinculo"],
                                             vinculo_tentado=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                    _gravar(d2)
            log.info(f"Resultados: {chave} sem jogo -> mesmo jogo da tip {irma['tipster']}:{irma['msg_id']} ({irma['times']})")
            return
    if tip.get("tipo") == "combo" and any(p.get("tipo") == "jogador" and not p.get("times") for p in tip.get("pernas") or []):
        # múltipla de props sem o jogo (05/11 Oca 8231#M "Yaxel Lendeberg + Coilin Gillespie"): cada perna acha o jogo
        # pelo jogador (nome corrigido pela ESPN) e a múltipla fica com o jogo da 1ª perna
        pernas = [dict(p) for p in tip["pernas"]]
        for p in pernas:
            if p.get("tipo") == "jogador" and not p.get("times"):
                busca = dict(p, recebida=tip["recebida"], tipster=tip.get("tipster"), msg_id=tip.get("msg_id"))
                try:
                    _, e, _ = _achar_jogo_busca(busca)
                except Exception as ex:
                    log.error(f"Resultados: perna de {chave} -> {ex}")
                    e = None
                if e and busca.get("_times_jogador"):
                    p.update(times=busca["_times_jogador"], jogador=busca["jogador"], candidatos=busca.get("candidatos") or [busca["jogador"]])
        if all(p.get("times") for p in pernas if p.get("tipo") == "jogador"):
            with cupula._trava:
                d2 = _ler()
                if chave in d2["tips"]:
                    d2["tips"][chave].update(pernas=pernas, times=d2["tips"][chave].get("times") or pernas[0]["times"])
                    _gravar(d2)
            tip = dict(tip, pernas=pernas, times=tip.get("times") or pernas[0]["times"])
            log.info(f"Resultados: {chave} pernas com o jogo pelo jogador -> {[p['times'] for p in pernas]}")
    try:
        if tip.get("times") or tip.get("slug"):
            g = _achar365(tip)
            if not g and tip.get("esporte") in SPORT365 and tip.get("tipo") != "jogador" and len(tip.get("times") or []) == 2:
                # esporte lido errado (05/11: 99play de NBA/vôlei virou "soccer"/"tennis" e ficou aberta sem jogo): procura
                # nos OUTROS esportes; só corrige se o jogo aparece em UM esporte só (Real x Barcelona tem futebol e basquete)
                achados = [(e, x) for e in SPORT365 if e and e != tip["esporte"]
                           if (x := _achar365(dict(tip, esporte=e, vinculo=None)))]
                if len(achados) == 1:
                    log.info(f"Resultados: {chave} esporte {tip['esporte']} -> {achados[0][0]} (jogo achado só lá)")
                    tip = dict(tip, esporte=achados[0][0])
                    g = achados[0][1]
                    v["_esporte_certo"] = achados[0][0]
            if g:
                v["365"], v["inicio"] = g["id"], g.get("startTime")
                # nome cortado no print ("Los Ang..."): usa o nome completo do jogo achado (senão a ESPN não acha)
                cheios = [g["homeCompetitor"]["name"], g["awayCompetitor"]["name"]]
                novos = list(tip["times"]) if len(tip.get("times") or []) == 2 else None
                for i, nome in enumerate(novos or []):
                    pref = _norm(nome).strip()
                    alvo = next((c for c in cheios if len(pref) >= 3 and _norm(c).startswith(pref) and len(_norm(c)) > len(pref)
                                 and re.search(re.escape(nome.strip()) + r"\s*(\.\.\.|…)", tip.get("texto") or "")), None)
                    if alvo:
                        novos[i] = alvo
                if novos and novos != tip["times"]:
                    tip = dict(tip, times=novos)
                    v["_cheios"] = novos
                v["_esporte"] = {1: "soccer", 2: "basketball", 3: "tennis", 4: "hockey", 5: "handball", 8: "volleyball"}.get(g.get("sportId"))
            jogo, ini = _acharFS(tip)
            if jogo:
                v["fs"] = jogo["id"]
                v.setdefault("inicio", ini.isoformat() if ini else None)
                if not v.get("365") and ini and (g365 := _achar365_nome_trocado(tip, ini)):
                    v["365"] = g365["id"]
                v["_esporte"] = v.get("_esporte") or {1: "soccer", 2: "tennis", 3: "basketball", 4: "hockey", 7: "handball",
                                                      12: "volleyball"}.get(jogo.get("esporte"))
        if tip.get("esporte") in ESPORTES or tip.get("tipo") == "jogador":
            caminho, e, _ = _achar_jogo_busca(tip)
            if e:
                v["espn"] = [caminho, e["id"]]
                v.setdefault("inicio", datetime.fromisoformat(e["date"].replace("Z", "+00:00")).isoformat())
                if tip.get("_times_jogador"):  # times mal lidos: vale o jogo do time do jogador
                    v["_cheios"] = tip["_times_jogador"]
                elif not tip.get("times"):  # achou pelo jogador: os times vêm do próprio jogo (painel mostra a partida)
                    nomes = [c.get("team", {}).get("displayName") for c in (e.get("competitions") or [{}])[0].get("competitors", [])]
                    if len(nomes) == 2 and all(nomes):
                        v["_times"] = nomes
        if tip.get("tipo") == "combo" and v.get("inicio"):
            # múltipla com perna em OUTRO jogo: guarda o início do último jogo — o prazo de 48 h para "não encontrada" conta
            # dele (02/11: BUL x Entebbe de 31/10 + Fortaleza de 02/11 virou "não encontrada" antes de o Fortaleza jogar)
            inis = [datetime.fromisoformat(v["inicio"])]
            for p in tip.get("pernas") or []:
                if p.get("times") and p["times"] != tip.get("times"):
                    g = _achar365({k: x for k, x in dict(tip, **p).items() if k not in ("pernas", "vinculo")})
                    if g and g.get("startTime"):
                        inis.append(datetime.fromisoformat(g["startTime"]))
            if max(inis) > inis[0]:
                v["inicio_ultimo"] = max(inis).isoformat()
    except Exception as ex:
        log.error(f"Resultados: vincular {chave} -> {ex}")
    if not v.get("inicio") and tip.get("tipo") != "combo":
        try:
            depois = _achar_mais_tarde(tip)
        except Exception as ex:
            depois = None
            log.error(f"Resultados: vincular {chave} (mais tarde) -> {ex}")
        if depois:  # com a data, a busca normal acha o jogo em todas as fontes
            with cupula._trava:
                d = _ler()
                if chave in d["tips"]:
                    d["tips"][chave]["inicio"] = depois
                    _gravar(d)
            log.info(f"Resultados: {chave} é de {depois}")
            return vincular(chave)
    # 19/12 (dono: "tá tudo muito lento"): tentativa SEM achar o jogo fica só na memória. Gravar "vinculo_tentado" a cada
    # 10 min de ~80 tips sem jogo eram ~8 gravações/min, e cada uma fazia os 3 serviços relerem as 14 mil tips (0,8 s).
    _vinc_tentado_mem[chave] = datetime.now(timezone.utc)
    if not v.get("inicio"):
        return
    with cupula._trava:
        d = _ler()
        if chave in d["tips"]:
            d["tips"][chave]["vinculo_tentado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            if v.get("inicio"):
                if v.get("_times") and not d["tips"][chave].get("times"):
                    d["tips"][chave]["times"] = v["_times"]
                if v.get("_cheios"):
                    d["tips"][chave]["times"] = v["_cheios"]
                v.pop("_times", None)
                v.pop("_cheios", None)
                d["tips"][chave]["vinculo"] = v
                if not d["tips"][chave].get("esporte") and v.get("_esporte"):
                    d["tips"][chave]["esporte"] = v["_esporte"]  # link genérico: o esporte vem da fonte que achou o jogo
                v.pop("_esporte", None)
                if v.get("_esporte_certo"):
                    d["tips"][chave]["esporte"] = v["_esporte_certo"]
                v.pop("_esporte_certo", None)
                if tip.get("jogador") and tip["jogador"] != d["tips"][chave].get("jogador"):
                    d["tips"][chave]["jogador"] = tip["jogador"]  # nome confirmado no box score
            _gravar(d)
    if v.get("inicio"):
        log.info(f"Resultados: {chave} vinculada -> {v}")


def aplicar_votos(ids, votos):
    """Reações na tip: mais 👎 que 👍 depois de 5 min = a odd caiu abaixo da justa e ninguém pegou -> a tip sai do painel
    e não é conferida (status "descartada"; pedido do usuário, 03/11). Se depois os 👍 passarem, ela volta.
    ids: {nº da mensagem: [chaves]}; votos: {nº da mensagem: (👍, 👎)}."""
    with cupula._trava:
        d = _ler()
        mudou = False
        for mid, chaves in ids.items():
            gostei, nao = votos.get(mid, (0, 0))
            for k in chaves:
                t = d["tips"].get(k)
                if not t:
                    continue
                # 18/12 (dono: "dei like aq agora e nao planilhou"): 2 👎 x 1 👍 descartava e o 👍 do dono (aposta no Track)
                # ficava esperando para sempre. Com algum 👍 alguém pegou: não descarta (e a descartada volta).
                if t["status"] == "aberta" and nao > gostei and not gostei:
                    t.update(status="descartada", motivo_descarte=f"{nao} 👎 x {gostei} 👍")
                    mudou = True
                    log.info(f"Resultados: {k} descartada ({nao} 👎 x {gostei} 👍)")
                elif t["status"] == "descartada" and t.get("motivo_descarte") and (nao <= gostei or gostei):
                    t["status"] = "aberta"
                    t.pop("motivo_descarte", None)
                    mudou = True
                    log.info(f"Resultados: {k} voltou ({nao} 👎 x {gostei} 👍)")
        if mudou:
            _gravar(d)
