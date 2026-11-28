"""
Lê a aposta pelo LINK do bilhete compartilhado (04/11/2026), em vez do print (OCR erra "O 3.5" -> "03.5", "Kevin" -> "<evin").
Só páginas públicas, que abrem para qualquer um sem login, com um GET normal. Onde a casa bloqueia acesso automático
(Stake: Cloudflare) ou o bilhete só vem por API interna, fica o OCR — não forçamos nada.

  CopaWin   copawnbr.com/b/<código>              -> window.__SHARED_SLIP__ (jogo, mercado, seleção, odd)
  Cloudbet  cloudbet.com/.../shared/sports/bets/<uuid> (ou cldbt.cloud/go/...) -> __NEXT_DATA__ (mercado exato e linha)

tip_do_link(texto) -> tip pronta (mesmo formato do resultados.entender) ou None (sem link, link fora do ar, mercado que o
bot não conhece: aí segue a leitura normal).
"""
import json
import re

import requests

import resultados as r

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
CAMPOS_PERNA = ("tipo", "estat", "time", "lado", "linha", "handicap", "periodo", "sim", "amarelos", "com_empate", "empate",
                "europeu", "jogador", "candidatos", "stat", "esporte", "times")


def _pagina(url):
    resp = requests.get(url, headers={"User-Agent": UA}, timeout=20)
    resp.raise_for_status()
    return resp.text


def _perna(p):
    return {k: v for k, v in p.items() if k in CAMPOS_PERNA}


def _juntar(pernas, odd, casa, esporte):
    """Uma seleção = tip simples; várias = combo (odd total do bilhete)."""
    if len(pernas) == 1:
        tip = dict(pernas[0], odd=odd, casa=casa)
    else:
        tip = {"tipo": "combo", "pernas": [_perna(p) for p in pernas], "periodo": "ft", "times": pernas[0].get("times"),
               "odd": odd, "casa": casa}
    tip.setdefault("esporte", esporte)
    tip.setdefault("alternativas", [])
    tip["fonte_leitura"] = "link"
    return tip


# ------------------------------------------------------------------ CopaWin
def copawin(codigo):
    html = _pagina(f"https://copawnbr.com/b/{codigo}")
    m = re.search(r"window\.__SHARED_SLIP__\s*=\s*(\{.*?\});\s*</script>", html, re.S)
    if not m:
        return None
    itens = json.loads(m.group(1)).get("items") or []
    if not itens:
        return None
    pernas, odd = [], 1.0
    for it in itens:
        jogo = re.split(r"\s+vs\.?\s+", it.get("matchName") or "", maxsplit=1)
        mercado, sel = (it.get("marketName") or "").replace("°", "º"), it.get("selectionName") or ""
        o = it.get("originalOdds") or it.get("odds")
        if len(jogo) != 2 or not o or (it.get("sport") or "futebol") != "futebol":
            return None
        times = [x.strip() for x in jogo]
        # (21/11: "Total de Gols — Dominica" / "Total de Cartões — Middlesbrough" também são do TIME; viravam do jogo)
        do_time = re.match(r"\s*(?:total de\s+)?(escanteios|cart[oõ]es(?: amarelos)?|gols)\s*[—–-]+\s*(.+?)\s*$", mercado, re.I)
        lado = re.match(r"\s*(mais|menos)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*$", sel, re.I)
        # (28/11 Envios 21964: "Qual Time Marca o 1º Gol" | "Schalke" é o mesmo mercado)
        if re.fullmatch(r"\s*(?:primeiro\s+[àa]\s+marcar|qual\s+time\s+marca\s+o\s+1º\s+gol)\s*", mercado, re.I):
            # "Primeiro a Marcar" | "Basaksehir" = o time marca o 1º gol (23/11 Envios 18921 virou só "Ambas Não")
            dono = r._time_citado(sel, times)
            p = {"tipo": "primeiro_gol", "time": dono, "periodo": "ft"} if dono else {}
        elif re.fullmatch(r"\s*(?:vencedor(?: do 1º tempo)?|resultado(?: final)?(?: \(1º tempo\))?|resultado \(90 min\))\s*", mercado, re.I)                 and (dono := r._time_citado(sel, times)) and not re.fullmatch(r"\s*empate\s*", sel, re.I):
            # "Vencedor do 1º Tempo" | "Ind. del Valle" (25/11 Envios 20493: o time virou "do 1o tempo ind del valle")
            p = {"tipo": "vencedor", "time": dono, "periodo": "ft"}
        elif re.search(r"vencedor\s*\(?sem empate|empate anula", mercado, re.I):
            dono = r._time_citado(sel, times)
            p = {"tipo": "dnb", "time": dono, "periodo": "ft"} if dono else {}
        elif do_time:
            # "Escanteios — Dunkerque" | "Mais 4.5": escanteios SÓ do time (05/11 Envios 8349 virou escanteios do jogo)
            dono = max(times, key=lambda x: max(r._parecido(do_time.group(2), x), r._parecido(x, do_time.group(2))))
            certo = max(r._parecido(do_time.group(2), dono), r._parecido(dono, do_time.group(2))) >= 0.8
            if not lado or not certo:
                return None
            cartoes = do_time.group(1).lower().startswith("cart")
            gols = do_time.group(1).lower() == "gols"
            p = {"tipo": "time_total" if gols else "cartoes" if cartoes else "escanteios", "time": dono, "periodo": "ft",
                 "lado": "over" if lado.group(1).lower() == "mais" else "under", "linha": r._num(lado.group(2))}
            if cartoes and "amarel" in do_time.group(1).lower():
                p["amarelos"] = True
        elif re.search(r"handicap", mercado, re.I) and re.search(r"escanteio", mercado, re.I):
            # "Handicap Europeu de Escanteios" | "Wolfsberger AC (+4)" (05/11 Envios 8351 não foi lida)
            p = r._perna_copawin(sel, mercado, times[0], times[1]) or {}
            if not p.get("time") or p.get("handicap") is None:
                return None
            p["time"] = r._time_citado(p["time"], times) or p["time"]
        else:
            linha = f" {it['handicap']}" if it.get("handicap") not in (None, "") and str(it["handicap"]) not in sel else ""
            p = r.entender("copawin", f"{times[0]} x {times[1]} | {mercado} | {sel}{linha}")
        if not p.get("tipo") or p["tipo"] == "combo" or (p["tipo"] != "handicap_escanteios" and not r._perna_completa(p)):
            return None  # um pedaço que o bot não entende: não registra pela metade (cai na leitura do print)
        if re.search(r"1º\s*tempo", mercado, re.I):
            p["periodo"] = "1t"
        # "Resultado com Handicap (3 vias)" = handicap EUROPEU (21/11 Envios 17069: Flamengo +1 lido como asiático)
        if p.get("tipo") == "handicap" and re.search(r"3 vias|europeu", mercado, re.I):
            p["europeu"] = True
        p = dict(_perna(p), esporte="soccer", times=times)
        pernas.append(p)
        odd *= float(o)
    return _juntar(pernas, round(odd, 2), "CopaWin", "soccer")


# ------------------------------------------------------------------ Cloudbet
STAT_CB = [("points_rebounds_assists", "PRA"), ("points_rebounds", "PR"), ("points_assists", "PA"),
           ("rebounds_assists", "RA"), ("three_pointers", "3PM"), ("rebounds", "REB"), ("assists", "AST"),
           ("steals_blocks", "SB"), ("steals", "STL"), ("blocks", "BLK"), ("points", "PTS"), ("shots_on_goal", "SOG"),
           ("receptions", "REC"), ("saves", "SV")]
ESPORTE_CB = {"basketball": "basketball", "ice-hockey": "hockey", "american-football": "football", "soccer": "soccer"}


def cloudbet(uuid):
    html = _pagina(f"https://www.cloudbet.com/en/shared/sports/bets/{uuid}")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return None
    pos = (json.loads(m.group(1)).get("props") or {}).get("pageProps", {}).get("positionData") or {}
    sels = pos.get("selections") or []
    odd = r._num(pos.get("oddsTotal") or "")
    if not sels or not odd:
        return None
    import cloudbet as cb
    cache = cb._ler_cache()
    pernas, esporte = [], None
    for s in sels:
        url = s.get("marketUrl") or ""
        chave, _, resto = url.partition("/")
        lado, _, qs = resto.partition("?")
        params = dict(x.split("=", 1) for x in qs.split("&") if "=" in x)
        esp = ESPORTE_CB.get(chave.split(".")[0])
        ev = cb._evento(s.get("eventId"), cache)
        times = [ev.get("casa_time"), ev.get("fora")]
        if not esp or not all(times) or lado not in ("over", "under") or "total" not in params:
            return None
        esporte = esporte or esp
        if "player_props" in chave and "player_key" in params:
            stat = next((v for k, v in STAT_CB if f"_{k}_player" in chave or f"props_{k}_" in chave), None)
            jogador = re.split(r"\s+Total\b", s.get("marketName") or "", maxsplit=1)[0].strip()
            if "," in jogador:  # "Mitchell, Donovan"
                jogador = " ".join(reversed([x.strip() for x in jogador.split(",", 1)]))
            if not stat or not jogador:
                return None
            p = {"tipo": "jogador", "jogador": jogador, "candidatos": [jogador], "stat": stat}
        elif chave.endswith(".totals"):
            p = {"tipo": "total"}
        else:
            return None  # outro mercado: fica com a leitura normal
        p.update(lado=lado, linha=r._num(params["total"]), esporte=esp, times=times, periodo="ft")
        pernas.append(p)
    try:
        cb._CACHE_EVENTOS.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return _juntar(pernas, odd, "Cloudbet", esporte)


# ------------------------------------------------------------------ entrada
def tip_do_link(texto):
    """A tip lida pelo link do bilhete (o 1º link de bilhete da mensagem), ou None."""
    texto = texto or ""
    try:
        # (21/11: a CopaWin também usa wncopa.com/b/<código>; o bilhete é o mesmo no copawnbr.com)
        if m := re.search(r"(?:copawnbr|wncopa)\.com/b/([A-Z0-9]{6,12})", texto, re.I):
            return copawin(m.group(1))
        if m := re.search(r"(?:cloudbet\.com|cldbt\.cloud)/go/[\w-]+/shared/sports/bets/([0-9a-f-]{36})|"
                          r"cloudbet\.com/[\w-]+/shared/sports/bets/([0-9a-f-]{36})", texto, re.I):
            return cloudbet(m.group(1) or m.group(2))
    except Exception as ex:
        r.log.info(f"Bilhete: link não deu ({ex}); fica a leitura do print")
    return None
