"""
Peixe Esperto x Ivibet (08/12, pedido do dono): post da STAKE nos canais do Peixe (Girino e Águas Profundas) que a Ivibet
paga IGUAL ou MAIS vira aviso no chat do dono com o Cúpula Track (o AUTOMAÇÃO tem informação demais). Só aviso: o bot
nunca aposta (pediu aposta automática e foi recusado).

Formato do post (sem os emojis): "Stake.com / A x B / Futebol / <seleção> - <mercado> / 1.51 / Limite ... ".
"""
import html
import json
import re
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ivibet

CANAIS = {-1003939908146: "Peixe Girino", -1002455542600: "Peixe Águas"}
DONO = "1358662817"  # o dono no Cúpula Track
ESPORTES = {"futebol": "soccer", "basquete": "basketball", "hoquei": "hockey", "hoquei no gelo": "hockey"}
_AVISADAS = Path(__file__).with_name("ivibet_peixe_avisadas.json")
_trava = threading.Lock()


def _n(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def _num(s):
    return float(str(s).replace(",", "."))


def ler(texto):
    """Post do Peixe -> tip no formato do bot (só Stake; futebol, basquete e hóquei) ou None."""
    linhas = [re.sub(r"^[^\wÀ-ú(+-]+", "", l).strip() for l in (texto or "").splitlines()]
    linhas = [l for l in linhas if l]
    if len(linhas) < 5 or not re.match(r"stake", linhas[0], re.I):
        return None
    jogo = re.split(r"\s+x\s+", linhas[1], maxsplit=1)
    esporte = ESPORTES.get(_n(linhas[2]))
    odd = re.fullmatch(r"(\d{1,3}[.,]\d{1,3})", linhas[4])
    if len(jogo) != 2 or not esporte or not odd or " - " not in linhas[3]:
        return None
    times = [j.strip() for j in jogo]
    sel, mercado = linhas[3].rsplit(" - ", 1)
    sel, m = sel.strip(), _n(mercado)
    tip = {"times": times, "esporte": esporte, "odd": _num(odd.group(1)), "periodo": "ft", "casa": "Stake"}
    # "... - Handicap de gols - 1º tempo": o período vem como mais um pedaço
    if re.fullmatch(r"1. tempo|1o tempo|1a? metade", m):
        if " - " not in sel:
            return None
        sel, mercado = sel.rsplit(" - ", 1)
        sel, m, tip["periodo"] = sel.strip(), _n(mercado), "1t"
    m = re.sub(r"\s*\(c/ prorrog\.?\)", "", m).strip()
    time_de = lambda s: next((t for t in times if _n(t) == _n(s)), None)
    lado_linha = re.fullmatch(r"(mais|menos) de (\d+(?:[.,]\d+)?)", _n(sel))
    com_time = re.fullmatch(r"(.+?) (mais|menos) de (\d+(?:[.,]\d+)?)", sel, re.I)
    hcp = re.fullmatch(r"(.+?)\s*\(([+-]?\d+(?:[.,]\d+)?)\)", sel)
    if m in ("resultado final (1x2)", "resultado final"):
        if _n(sel) == "empate":
            return dict(tip, tipo="empate", tres_vias=True)
        return dict(tip, tipo="vencedor", time=time_de(sel), tres_vias=True) if time_de(sel) else None
    if m.startswith("vencedor (sem empate)") or m == "empate anula":
        if not time_de(sel):
            return None
        return dict(tip, tipo="dnb" if esporte == "soccer" else "vencedor", time=time_de(sel))
    if m == "chance dupla":
        partes = [p.strip() for p in re.split(r"\s+ou\s+", sel, flags=re.I)]
        if len(partes) == 2 and "empate" in [_n(p) for p in partes]:
            dono = time_de(next(p for p in partes if _n(p) != "empate"))
            return dict(tip, tipo="chance_dupla", time=dono, com_empate=True) if dono else None
        if len(partes) == 2 and all(time_de(p) for p in partes):
            return dict(tip, tipo="chance_dupla", time=None, com_empate=False)
        return None
    if m in ("handicap de gols", "handicap de pontos", "handicap") and hcp and time_de(hcp.group(1)):
        return dict(tip, tipo="handicap", time=time_de(hcp.group(1)), handicap=_num(hcp.group(2)))
    if m == "handicap de escanteios" and hcp and time_de(hcp.group(1)):
        return dict(tip, tipo="handicap_escanteios", time=time_de(hcp.group(1)), handicap=_num(hcp.group(2)))
    if m in ("1x2 de escanteios", "1x2 de cartoes"):
        tipo = "escanteios_1x2" if "escanteio" in m else "cartoes_1x2"
        if _n(sel) == "empate":
            return dict(tip, tipo=tipo, time=None, empate=True)
        return dict(tip, tipo=tipo, time=time_de(sel), empate=False) if time_de(sel) else None
    if lado_linha:
        lado, linha = ("over" if lado_linha.group(1) == "mais" else "under"), _num(lado_linha.group(2))
        if m in ("total de gols do jogo", "total de pontos do jogo", "total de gols", "total de pontos"):
            return dict(tip, tipo="total", lado=lado, linha=linha)
        if m in ("total de escanteios do jogo", "total de escanteios"):
            return dict(tip, tipo="escanteios", lado=lado, linha=linha)
        if m in ("total de cartoes do jogo", "total de cartoes"):
            return dict(tip, tipo="cartoes", lado=lado, linha=linha)
        return None
    if com_time and time_de(com_time.group(1)):
        lado, linha = ("over" if com_time.group(2).lower() == "mais" else "under"), _num(com_time.group(3))
        dono = time_de(com_time.group(1))
        if m in ("total de gols do time", "total de pontos do time"):
            return dict(tip, tipo="time_total", time=dono, lado=lado, linha=linha)
        if m == "total de escanteios do time":
            return dict(tip, tipo="escanteios", time=dono, lado=lado, linha=linha)
    return None


def _brl(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


UNIDADE = {"Peixe Girino": 10.0}  # R$ de 1u NO POST de cada canal: o Girino escreve com 1u = R$10, os outros R$100
UNIDADE_DONO = 100.0  # a do dono é sempre R$100 (08/12: "MANTEM 100"): Girino R$10,80 = 1,08u = R$108


def _unidades(texto, nome):
    """Quanto a aposta vale na odd do post, em u (o 💰 em R$ dividido pela unidade do canal) ou None."""
    rs = re.search(r"\(R\$\s*([\d.]*\d,\d{2})\)", texto or "")
    if not rs:
        return None
    return round(float(rs.group(1).replace(".", "").replace(",", ".")) / UNIDADE.get(nome, 100.0), 2)


def _valor(u, odd_stake):
    """Linha do aviso: só o valor na odd do post (sem estimativa para a odd da Ivibet: pedido do dono, 08/12)."""
    if u is None:
        return ""
    us = f"{u:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"💰 Vale <b>{us}u</b> ({_brl(u * UNIDADE_DONO)}) @{odd_stake:g}\n"


def _ler_avisadas():
    try:
        return json.loads(_AVISADAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def checar(canal, msg_id, texto, data=None):
    """Post novo num canal do Peixe: se for da Stake e a Ivibet pagar igual ou mais, avisa o dono no Cúpula Track."""
    nome = CANAIS.get(canal, "Peixe")
    chave = f"{nome}:{msg_id}"
    tip = ler(texto)
    if not tip:
        return
    if data and data < datetime.now(timezone.utc) - timedelta(minutes=30):
        return  # post antigo (reinício): não avisa
    with _trava:
        if chave in _ler_avisadas():
            return
    try:
        achado, motivo = ivibet.procurar(tip)
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: erro {type(ex).__name__}: {ex}")
        return
    if not achado:
        ivibet._log(f"Ivibet {chave}: {motivo}")
        return
    if achado["odd"] < tip["odd"] - 1e-9:
        ivibet._log(f"Ivibet {chave}: tem, mas paga menos (@{achado['odd']} x Stake @{tip['odd']})")
        return
    with _trava:
        av = _ler_avisadas()
        if chave in av:
            return
        av[chave] = {"odd": achado["odd"], "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        limite = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
        av = {k: v for k, v in av.items() if v["quando"] >= limite}
        _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")
    import resultados
    import track as T
    maior = achado["odd"] > tip["odd"] + 1e-9
    ganho = f" (+{(achado['odd'] / tip['odd'] - 1) * 100:.1f}%)" if maior else ""
    texto_aviso = (f"{'📈 <b>Odd maior na Ivibet</b>' if maior else '🟰 <b>Mesma odd na Ivibet</b>'} · {html.escape(nome)}\n"
                   f"<b>{html.escape(resultados.descricao(tip))}</b>\n"
                   f"Ivibet <b>@{achado['odd']:g}</b> · Stake @{tip['odd']:g}{ganho}\n"
                   + _valor(_unidades(texto, nome), tip["odd"])
                   + (f"📋 Na Ivibet: <b>{html.escape(achado['mercado'])}</b>\n" if achado.get("mercado") else "")
                   + f"🔗 <a href=\"{html.escape(achado['link'])}\">{html.escape(achado['jogo'])}</a>\n"
                   + "👍 aqui = planilhar no Track")
    try:  # com som (o recibo do Track vai em silêncio; este não)
        msg = T._api("sendMessage", chat_id=int(DONO), text=texto_aviso, parse_mode="HTML",
                     link_preview_options={"is_disabled": True})
        ivibet._log(f"Ivibet {chave}: avisado no Track @{achado['odd']}")
    except Exception as ex:
        ivibet._log(f"Ivibet {chave}: aviso falhou ({ex})")
        return
    # guarda o que precisa para o 👍 no aviso virar aposta no Track (curtir())
    with _trava:
        av = _ler_avisadas()
        if chave in av:
            av[chave].update(aviso=msg["message_id"], tip=tip, u=_unidades(texto, nome), canal=nome,
                             odd_ivi=achado["odd"], jogo=achado["jogo"], inicio=achado.get("inicio"))
            _AVISADAS.write_text(json.dumps(av, ensure_ascii=False), encoding="utf-8")


def curtir(x):
    """Reação do dono no chat do Track. 👍 num aviso Ivibet do Peixe -> aposta no Track dele (casa Ivibet, odd da Ivibet,
    stake = u do post x R$100); tirar o 👍 -> exclui (se ainda pendente). True = era um aviso nosso."""
    if str((x.get("user") or {}).get("id")) != DONO or x["chat"]["id"] != int(DONO):
        return False
    with _trava:
        av = _ler_avisadas()
    chave, a = next(((k, v) for k, v in av.items() if v.get("aviso") == x["message_id"]), (None, None))
    if not a or not a.get("tip"):
        return False
    import resultados
    import track as T
    antes = any(e.get("emoji") == "👍" for e in x.get("old_reaction") or [])
    agora = any(e.get("emoji") == "👍" for e in x.get("new_reaction") or [])
    with T._trava:
        d = T._ler()
        minha = next((i for i, b in d["apostas"].items() if b.get("peixe_ivibet") == chave and not b.get("excluida")), None)
        if agora and not antes and not minha:
            tip, odd = a["tip"], a["odd_ivi"]
            inicio = None
            if a.get("inicio"):
                inicio = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")).replace(tzinfo=timezone.utc) \
                    .astimezone(T.BRT).replace(tzinfo=None).isoformat(timespec="seconds")
            desc = resultados.descricao(tip)
            mercado, aposta = T.mercado_aposta(desc)
            b = {"usuario": DONO, "tip": None, "origem": "peixe", "peixe_ivibet": chave, "criada": T._agora(), "mao": [],
                 "unidade": UNIDADE_DONO, "jogo": " x ".join(tip["times"]), "mercado": mercado, "aposta": aposta,
                 "descricao": desc, "tipster": "Peixe", "casa": "Ivibet", "odd": odd,
                 "valor": round(a["u"] * UNIDADE_DONO, 2) if a.get("u") else None, "inicio": inicio,
                 "esporte": tip.get("esporte"), "status": "pendente",
                 "leitura": dict(tip, odd=odd, casa="Ivibet", status="aberta", inicio=inicio, tipster="peixe", msg_id=0,
                                 recebida=T._agora(), unidades=a.get("u") or 1)}
            d["seq"] += 1
            i = str(d["seq"])
            d["apostas"][i] = b
            T._gravar(d)
            T._recibo(d, i)
            T._gravar(d)
            ivibet._log(f"Ivibet {chave}: 👍 do dono -> aposta {i} no Track")
        elif antes and not agora and minha and d["apostas"][minha]["status"] == "pendente":
            d["apostas"][minha]["excluida"] = T._agora()
            T._recibo(d, minha)
            T._gravar(d)
            ivibet._log(f"Ivibet {chave}: 👍 tirado -> aposta {minha} excluída")
    return True
