"""
Painel público da Cúpula (pedido do usuário, 30/10/2026): todas as tips dos tópicos, com a unidade que cada tipster mandou,
o jogo, se bateu ou não e o lucro por tipster. Roda no servidor: o laço dos resultados chama gerar() a cada minuto e o
site (pasta site/) é servido na porta 80 pelo serviço cupula-painel. Os membros abrem pelo IP do servidor.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import resultados

PASTA = Path(__file__).with_name("site")
BRT = timezone(timedelta(hours=-3))
MODELO = Path(__file__).with_name("painel_cupula_modelo.html")


def _odds_cloudbet():
    """(tipster, nº da mensagem da tip) -> ofertas da Cloudbet que o bot achou para ela (a MESMA aposta, com a odd de lá)."""
    try:
        ofertas = resultados.cupula._ler().get("ofertas") or {}
    except Exception:
        return {}
    por_msg = {}
    for o in ofertas.values():
        if (o.get("mercado") or {}).get("odd"):
            por_msg.setdefault((o.get("tipster"), o.get("msg_tip")), []).append(o)
    return por_msg


def _odd_cloudbet(t, por_msg):
    """Odd da Cloudbet para a tip (pedido do usuário, 02/11: ver como cada tipster foi "na Cloudbet"). Só com certeza:
    a oferta da mesma mensagem, com o mesmo lado/linha (e jogador) quando a mensagem tem mais de uma aposta."""
    base = str(t.get("msg_id", "")).split("#")[0]
    if not base.isdigit() or t.get("tipo") == "combo":
        return None
    ofs = por_msg.get((t.get("tipster"), int(base))) or []
    if len(ofs) > 1 or "#" in str(t.get("msg_id")):
        ofs = [o for o in ofs if (o.get("tip") or {}).get("lado") == t.get("lado") and (o.get("tip") or {}).get("linha") == t.get("linha")
               and (not t.get("jogador") or resultados._mesmo_nome(t["jogador"], (o.get("tip") or {}).get("jogador") or ""))]
    return ofs[0]["mercado"]["odd"] if len(ofs) == 1 else None



def _dia(t, jogo, rec):
    """Dia em que o resultado conta no painel: o do jogo. Jogo da NBA que começa de 00:00 a 03:59 (Brasília) é da rodada
    da noite anterior e conta no dia anterior, junto com o resto (pedido do usuário, 03/11)."""
    if t.get("tipo") == "combo" and jogo:
        # múltipla com jogos em dias diferentes (pedido do usuário, 04/11): conta no dia do ÚLTIMO jogo; se uma perna perdeu
        # antes, conta no dia em que deu red
        # (o início do último jogo também fica em vinculo.inicio_ultimo: 10/11 Oca 10041, NFL de 08/11 + 09/11, ficou em 08/11)
        for p in (t.get("pernas") or []) + [{"inicio": (t.get("vinculo") or {}).get("inicio_ultimo")}]:
            try:
                d = datetime.fromisoformat(p["inicio"]) if p.get("inicio") else None
            except ValueError:
                d = None
            if d:
                jogo = max(jogo, (d if d.tzinfo else d.replace(tzinfo=BRT)).astimezone(BRT))
        if t.get("status") in ("red", "meio_red") and t.get("liquidada_em"):
            fim = datetime.fromisoformat(t["liquidada_em"]).astimezone(BRT)
            if fim.date() < jogo.date():
                jogo = fim
    if not jogo:
        return rec.strftime("%Y-%m-%d")
    espn = ((t.get("vinculo") or {}).get("espn") or [""])[0]
    nba = "nba" in espn if espn else (t.get("esporte") or resultados._esporte(t.get("texto") or "")) == "basketball"
    return (jogo - timedelta(days=1) if nba and jogo.hour < 4 else jogo).strftime("%Y-%m-%d")


NOMES_MERCADO = {"total": "Total (gols/pontos)", "time_total": "Total do time", "escanteios": "Escanteios", "cartoes": "Cartões",
                 "handicap": "Handicap", "vencedor": "Vencedor", "dnb": "Vencedor (sem empate)", "chance_dupla": "Chance dupla",
                 "ambas": "Ambas marcam", "empate": "Empate", "estat_time": "Estatística de time", "estat_1x2": "1x2 de estatística", "estat_handicap": "Handicap de estatística",
                 "escanteios_1x2": "1x2 de escanteios", "cartoes_1x2": "1x2 de cartões", "handicap_escanteios": "Handicap de escanteios",
                 "handicap_cartoes": "Handicap de cartões", "total_sets": "Total de sets", "total_games": "Total de games",
                 "handicap_games": "Handicap de games", "primeiro_gol": "Primeiro gol", "metodo": "Método de vitória",
                 "rounds": "Total de rounds", "sem_sofrer": "Sem sofrer gols", "combo": "Múltipla / criar aposta"}


def _mercado(t):
    """Mercado da tip para a análise "onde cada tipster é bom" (painel, 03/11)."""
    if t.get("tipo") == "jogador":
        return "Jogador · " + str(resultados.NOME_STAT.get(t.get("stat"), t.get("stat") or "?"))
    if resultados.tripla_ht(t):
        return "Tripla HT"
    return NOMES_MERCADO.get(t.get("tipo"), t.get("tipo") or "?")


def _link(t):
    """Link da mensagem da tip no grupo (só abre para quem é do grupo)."""
    base = str(t.get("msg_id", "")).split("#")[0]
    if not base.isdigit():
        return ""
    grupo = str(abs(int(resultados.cupula.GRUPO)))
    return f"https://t.me/c/{grupo[3:] if grupo.startswith('100') else grupo}/{base}"


def _slug(txt):
    import re, unicodedata
    s = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "jogo"


def _link_jogo(t):
    """Link direto da partida na fonte que o bot usou para ler/liquidar (pedido do usuário, 07/11).
    Ordem: link manual > fonte do resultado > ESPN (jogador) > 365scores > Flashscore."""
    if t.get("link_jogo"):
        return t["link_jogo"]
    v = t.get("vinculo") or {}
    links = {}
    if isinstance(v.get("espn"), (list, tuple)) and len(v["espn"]) == 2:  # (30/11: vínculo sem jogo ESPN derrubava o painel)
        caminho, eid = v["espn"]
        liga = caminho.split("/")[-1]
        links["espn"] = (f"https://www.espn.com/soccer/match/_/gameId/{eid}" if caminho.startswith("soccer")
                         else f"https://www.espn.com/{liga}/game/_/gameId/{eid}")
    if v.get("365"):  # o 365scores abre pelo #id (o resto do endereço é só enfeite)
        times = t.get("times") or v.get("_cheios") or v.get("_times") or []
        links["365"] = (f"https://www.365scores.com/pt-br/{t.get('esporte') or 'football'}/match/jogo-1/"
                        f"{_slug(' '.join(times))}-1-1-1#id={v['365']}")
    if v.get("fs"):
        links["fs"] = f"https://www.flashscore.com.br/jogo/{v['fs']}/"
    fonte = (t.get("fonte") or "").lower()
    ordem = (["espn"] if "espn" in fonte else ["365"] if "365" in fonte else ["fs"] if "flash" in fonte else []) + \
            (["espn", "365", "fs"] if t.get("tipo") == "jogador" else ["365", "fs", "espn"])
    return next((links[k] for k in ordem if k in links), "")


def _linha(chave, t, por_msg=None):
    rec = datetime.fromisoformat(t["recebida"]).astimezone(BRT)
    v = t.get("vinculo") or {}
    # data/hora do JOGO (Brasília): o resultado conta no dia em que o jogo aconteceu (regra do usuário, 30/10)
    jogo = None
    for valor in (v.get("inicio"), t.get("inicio")):
        if valor:
            try:
                d = datetime.fromisoformat(valor)
                jogo = (d if d.tzinfo else d.replace(tzinfo=BRT)).astimezone(BRT)
                break
            except ValueError:
                pass
    if not jogo and (m := __import__("re").match(r"(\d{2})/(\d{2}) (\d{2}):(\d{2})", t.get("jogo_inicio") or "")):
        jogo = datetime(rec.year, int(m.group(2)), int(m.group(1)), int(m.group(3)), int(m.group(4)), tzinfo=BRT)  # do post
    # a mesma partida, mesmo escrita diferente por cada tipster: o jogo identificado nas fontes (senão, os times em ordem)
    pid = (f"365:{v['365']}" if v.get("365") else f"espn:{v['espn'][1]}" if isinstance(v.get("espn"), (list, tuple)) else f"fs:{v['fs']}" if v.get("fs")
           else "times:" + " x ".join(sorted(resultados._norm(x) for x in t.get("times") or [])))
    return {
        "pid": pid,
        "id": chave, "tipster": t.get("tipster"), "quando": rec.strftime("%Y-%m-%d %H:%M"),
        "jogo": " x ".join(t.get("times") or []) or "", "aposta": resultados.descricao(t),
        # tip antiga sem esporte: tira do texto/link (o link da Stake diz "/sports/handball/...")
        "esporte": t.get("esporte") or resultados._esporte(t.get("texto") or "") or "", "casa": t.get("casa") or "", "odd": t.get("odd"), "u": t.get("unidades"),
        "status": t.get("status"), "pl": t.get("pl_u"), "placar": t.get("placar") or "",
        "jogo_em": t.get("jogo_inicio") or (jogo.strftime("%d/%m %H:%M") if jogo else ""),
        "jogo_iso": jogo.strftime("%Y-%m-%d %H:%M") if jogo else "",
        "dia": _dia(t, jogo, rec),
        # hora em que saiu o green/red, no horário de Brasília (o arquivo guarda em UTC)
        "liquidada": datetime.fromisoformat(t["liquidada_em"]).astimezone(BRT).strftime("%Y-%m-%d %H:%M") if t.get("liquidada_em") else "",
        "cb": _odd_cloudbet(t, por_msg or {}),  # odd da mesma aposta na Cloudbet (quando o bot achou)
        # painel novo (03/11): link da mensagem, quem conferiu, mercado
        "link": _link(t), "link_jogo": _link_jogo(t), "fonte": t.get("fonte") or "", "manual": bool(t.get("manual") or t.get("fonte") == "manual"),
        "conferindo": bool(t.get("pedido_conferir")) and t.get("status") == "aberta", "mercado": _mercado(t),
    }


MANIFESTO = {"name": "Painel da Cúpula", "short_name": "Cúpula", "start_url": "./", "display": "standalone",
             "background_color": "#0b0d0f", "theme_color": "#0b0d0f",
             "icons": [{"src": "icone-192.png", "sizes": "192x192", "type": "image/png"},
                       {"src": "icone-512.png", "sizes": "512x512", "type": "image/png"}]}


def _icones():
    """Ícone para "adicionar à tela inicial" (celular) e o manifesto. Feitos uma vez."""
    if (PASTA / "icone-512.png").exists():
        return
    from PIL import Image, ImageDraw, ImageFont
    for tam, nome in ((512, "icone-512.png"), (192, "icone-192.png"), (180, "apple-touch-icon.png")):
        im = Image.new("RGB", (tam, tam), "#0b0d0f")
        dr = ImageDraw.Draw(im)
        m = tam * 0.16
        dr.ellipse([m, m, tam - m, tam - m], outline="#00e676", width=max(4, tam // 22))
        try:
            fonte = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(tam * 0.42))
        except OSError:
            fonte = ImageFont.load_default()
        dr.text((tam / 2, tam / 2), "C", fill="#eef2f5", font=fonte, anchor="mm")
        im.save(PASTA / nome)
    (PASTA / "manifest.webmanifest").write_text(json.dumps(MANIFESTO, ensure_ascii=False), encoding="utf-8")


def gerar():
    d = resultados._ler()
    PASTA.mkdir(exist_ok=True)
    try:
        _icones()
    except Exception as ex:
        resultados.log.error(f"painel: ícones ({ex})")
    por_msg = _odds_cloudbet()
    linhas = [_linha(k, t, por_msg) for k, t in d["tips"].items()
              if t.get("tipo") and t.get("status") in ("aberta", "green", "red", "devolvida", "meio_green", "meio_red")]
    linhas.sort(key=lambda x: x["quando"], reverse=True)
    dados = {"tips": linhas, "atualizado": datetime.now(BRT).strftime("%d/%m/%Y %H:%M:%S")}
    PASTA.mkdir(exist_ok=True)
    texto = json.dumps(dados, ensure_ascii=False)
    # dados.json: a página aberta busca a cada poucos segundos (sem recarregar); index.html já vem com os dados de agora
    for nome, conteudo in (("dados.json", texto),
                           ("index.html", MODELO.read_text(encoding="utf-8").replace("__DADOS__", texto))):
        tmp = PASTA / f"{nome}.tmp"
        tmp.write_text(conteudo, encoding="utf-8")
        tmp.replace(PASTA / nome)  # troca de uma vez: quem abre no meio da gravação não vê arquivo pela metade


def ao_vivo(intervalo=1):  # (16/11: pausa de 3 s -> 1 s entre rodadas; uma rodada leva 0,2-1 s)
    """Aba "Ao vivo": rodada atrás de rodada (3 s de pausa), o placar/estatística de agora de cada tip com jogo em andamento (site/aovivo.json)."""
    import time
    resultados._VIVO.rapido = True  # só nesta linha de execução: placar com no máximo 3 s
    while True:
        try:
            barras, partidas = {}, {}
            try:
                extras = __import__("track_print").vivas()
            except Exception:
                extras = {}
            situacao = resultados.ao_vivo_dados(barras, partidas, extras)
            # as apostas de print são de cada membro: vão só para a planilha dele (memória), nunca para o arquivo público
            meus = {k: {"situacao": situacao.pop(k), "barra": barras.pop(k, None), "partida": partidas.pop(k, None)}
                    for k in extras if k in situacao}
            if extras:
                __import__("track_print").VIVO = meus
            # 10/12: o painel do Track roda em outro serviço (cupula-track): passa por arquivo (fora da pasta pública site/)
            tmp = PASTA.parent / "track_vivo.json.tmp"
            tmp.write_text(json.dumps(meus, ensure_ascii=False), encoding="utf-8")
            tmp.replace(PASTA.parent / "track_vivo.json")
            dados = {"situacao": situacao, "barras": barras, "partidas": partidas,
                     "atualizado": datetime.now(BRT).strftime("%H:%M:%S")}
            PASTA.mkdir(exist_ok=True)
            tmp = PASTA / "aovivo.json.tmp"
            tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            tmp.replace(PASTA / "aovivo.json")
        except Exception as ex:
            resultados.log.error(f"painel ao vivo: {ex}")
        time.sleep(intervalo)


def vigiar(intervalo=2):
    """Regera o painel assim que o arquivo das tips muda (tip nova, green/red), conferindo a cada 2 s."""
    import time
    ultimo = None
    while True:
        try:
            __import__("banco").exportar_todas()  # banco ligado: mantém cupula_tips.json/cupula_track.json em dia
            agora = resultados.assinatura_tips()
            if agora != ultimo:
                gerar()
                ultimo = agora
        except Exception as ex:
            resultados.log.error(f"painel: {ex}")
        time.sleep(intervalo)


if __name__ == "__main__":
    gerar()
    print("ok:", PASTA / "index.html")
