"""22/12 (dono): ponte do painel NBA (modelo do servidor, cupula-nba) com o robô.
Cada aviso novo do modelo NBA que for de jogo da IVIBET (código "i...") vira aposta na conta PRINCIPAL da Ivibet,
com as MESMAS travas do EV+: odd do bilhete >= justa (+2%) e >= 1,60, jogo de hoje/amanhã, nunca a mesma aposta duas vezes
(nem em outra casa), valor = ¼ de Kelly (o "Vale" do painel).
MODO TESTE por padrão (nba_modo.txt): só monta o bilhete e avisa. Quem liga o real é o DONO, com /nba real.
Os avisos vêm do arquivo alertas.jsonl do servidor (lido por ssh, como o Track)."""
import asyncio
import json
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import ev_autotracker as EV

PASTA = Path(__file__).resolve().parent
ARQ_MODO = PASTA / "nba_modo.txt"
ARQ_MODO_LIVE = PASTA / "live_modo.txt"   # 22/12: LIVE da NBA (nba_live.py do servidor) tem modo próprio: /live real|teste (o DONO liga)
_ult_pre = [0.0]
FRESCO_LIVE = 90                           # no live a odd anda em segundos: aviso com mais de 90 s não é pego
ESTADO = PASTA / "nba_estado.json"      # avisos já tratados: NUNCA liberar de novo (aposta real repetiria)
INTERVALO = 3   # 22/12: no servidor a leitura é local; o pré-jogo também quase na hora
FRESCO = 15 * 60                          # aviso com mais de 15 min não é pego (a odd já andou)
STAT = {"PTS": ("pontos", "Pontos"), "REB": ("rebotes", "Rebotes"), "AST": ("assistencias", "Assistências"),
        "3PT": ("cestas_3", "Cestas de 3"), "PRA": ("pts_reb_ast", "Pts+Reb+Ast"), "PR": ("pts_reb", "Pts+Reb"),
        "PA": ("pts_ast", "Pts+Ast"), "RA": ("reb_ast", "Reb+Ast")}
IVI_LIGA = 1008918
BRT = timezone(timedelta(hours=-3))
# 23/12 (dono: "sim, faz isso"): avisos de jogo da BOTA FICHA (código só com números) também viram aposta (conta principal),
# com as mesmas travas; se a outra casa (Ivibet/Bota) paga mais na MESMA linha, aposta na outra.
MK_BOTA = {"PTS": "jogador_pontos", "REB": "jogador_rebotes", "AST": "jogador_assist", "3PT": "jogador_3pts", "PRA": "jogador_pra",
           "PR": "jogador_pontos_rebotes", "PA": "jogador_pontos_assist", "RA": "jogador_assist_rebotes"}
FOTOS = Path("/opt/cupula/modelo_nba/fotos.json")


# 26/12 (dono: "faz os 5 itens"): Ivibet -52% em 13 apostas do modelo (Caleb Martin 2x, Brandon Williams @16) -> só aviso
IVI_PAUSADA = True


def _casa(a):   # 23/12: jogo "k..." = Betako
    g = str(a.get("g", ""))
    return "ivibet" if g.startswith("i") else "betako" if g.startswith("k") else "botaficha"


NOME_CASA = {"ivibet": "Ivibet", "betako": "Betako", "botaficha": "Bota Ficha"}


def _fotos():
    try:
        return json.loads(FOTOS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gemeo(a, fotos=None):
    """o mesmo jogo na outra casa: (g, nome, odd da mesma linha e lado ou None, idade da leitura em s)."""
    fotos = fotos if fotos is not None else _fotos()
    eu = fotos.get(str(a["g"])) or {}
    times = sorted(eu.get("times") or [])
    melhor = None   # 23/12: com 3 casas (Ivibet, Bota Ficha, Betako), a que paga mais na mesma linha
    for g, x in fotos.items():
        if g[0] == str(a["g"])[0] or g[0] == "x" or sorted(x.get("times") or []) != times or not times:
            continue
        odd = next((r[3] if a["lado"] == "Mais" else r[4] for r in x.get("o") or []
                    if r[0] == a["n"] and r[1] == a["stat"] and abs(float(r[2]) - float(a["linha"])) < 1e-6), None)
        c = (g, x.get("nome"), odd, time.time() - float(x.get("t") or 0))
        if melhor is None or (odd or 0) > (melhor[2] or 0):
            melhor = c
    return melhor


def modo():
    try:
        m = ARQ_MODO.read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo(m):
    ARQ_MODO.write_text(m, encoding="utf-8")


def modo_live():
    try:
        m = ARQ_MODO_LIVE.read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo_live(m):
    ARQ_MODO_LIVE.write_text(m, encoding="utf-8")


def _modo(a):
    return modo_live() if a.get("live") else modo()


def _estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return None


def _salvar(e):
    corte = time.time() - 4 * 86400
    ESTADO.write_text(json.dumps({k: v for k, v in e.items() if v > corte}), encoding="utf-8")


def _ler_avisos(arq="alertas.jsonl"):
    local = Path("/opt/cupula/modelo_nba") / arq   # 22/12: o robô agora roda no próprio servidor -> lê o arquivo direto (sem ssh)
    if local.exists():
        out = []
        for ln in local.read_text(encoding="utf-8", errors="ignore").splitlines()[-60:]:
            try:
                out.append(json.loads(ln))
            except Exception:
                pass
        return out
    r = subprocess.run(["ssh", "-n", "-i", str(Path.home() / ".ssh" / "vps_bot"), "-o", "ConnectTimeout=8", "-o", "BatchMode=yes",
                        config.TRACK_SERVIDOR, f"tail -n 60 /opt/cupula/modelo_nba/{arq} 2>/dev/null; true"],
                       capture_output=True, text=True, encoding="utf-8", timeout=40, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError(f"ssh: {r.stderr.strip()[:150]}")
    out = []
    for ln in r.stdout.splitlines():
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return out


def chave(a):
    return ("L|" if a.get("live") else "") + f"{a.get('g')}|{a.get('n')}|{a.get('stat')}|{a.get('linha')}|{a.get('lado')}"


def _nome_ivi(a):
    fotos = _fotos(); times = sorted((fotos.get(str(a["g"])) or {}).get("times") or [])
    return next((x.get("nome") for g, x in fotos.items() if g[0] == "i" and times and sorted(x.get("times") or []) == times), None)


def item(a):
    """Aviso do modelo -> item no formato do AutoTracker (o resto do robô já sabe apostar nesse formato)."""
    nome = " ".join(w.capitalize() for w in str(a["n"]).split())
    st_at, st_nome = STAT.get(a["stat"], (a["stat"].lower(), a["stat"]))
    lado = "over" if a["lado"] == "Mais" else "under"
    ini = datetime.fromisoformat(a["ini"]).replace(tzinfo=BRT).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    bota = _casa(a) == "botaficha"
    jogo = a.get("jogo")
    if _casa(a) != "ivibet" or a.get("jogo_ivi"):   # o nome da Ivibet vale para "nunca repetir" e "2 por lado" nas casas
        jogo = a.get("jogo_ivi") or _nome_ivi(a) or jogo
    url = (f"https://botaficha.bet/esportes/odds/jogo/{a['g']}?aba=jogadores" if bota else
           f"https://betako.space/esportes?jogo={a['g'][1:]}&boletim={a.get('sel') or ''}" if _casa(a) == "betako" else
           f"https://ivi-betwins.com/pt/{'live' if a.get('live') else 'prematch'}/basketball/{IVI_LIGA}/{a['g'][1:]}")
    return {"id": "nba:" + chave(a), "casa": _casa(a), "url": url,
            "jogo": jogo, "inicio": ini, "chave": ["prop", st_at, str(a["n"]), float(a["linha"])], "lado": lado,
            "aposta_top": f"{nome} — {st_nome}", "aposta_sel": f"{a['lado']} de {a['linha']}",
            "mercado": f"{nome} — {st_nome}: {a['lado']} de {a['linha']} ({'🔴 AO VIVO, já fez ' + str(a.get('feito')) + ' · ' if a.get('live') else 'modelo NBA: '}{', '.join(a.get('pq') or [])})",
            "odd": a.get("odd"), "justa": a.get("justa"), "ev": a.get("ev") or 0, "esporte": "basquete"}


JS_PROP = r"""([g, mk, n, lado, linha]) => {
  const f = x => (x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z ]/g, ' ').replace(/\s+/g, ' ').trim();
  for (const b of document.querySelectorAll(`button[data-evento-id="${g}"][data-combo-chave^="${mk}|"]`)) {
    const m = (b.dataset.rotulo || '').match(/^(.+?) — (Mais|Menos) de ([\d,]+)$/);
    if (!m || m[2] !== lado || parseFloat(m[3].replace(',', '.')) !== linha) continue;
    const a1 = f(m[1]), a2 = f(n);
    /* 25/12 (dono: "acabei de pegar" — modelo "Cam Johnson", Bota Ficha "Cameron Johnson"): mesmo sobrenome e o 1º nome
       de um começa o do outro (Cam/Cameron, Nic/Nicolas, Herb/Herbert) também vale */
    const p1 = a1.split(' '), p2 = a2.split(' ');
    const apelido = p1.length > 1 && p2.length > 1 && p1.slice(1).join(' ') === p2.slice(1).join(' ') && p1[0].length >= 3 && p2[0].length >= 3
      && (p1[0].startsWith(p2[0]) || p2[0].startsWith(p1[0]));
    if (a1 === a2 || a1.includes(a2) || a2.includes(a1) || apelido) return [b.dataset.selectionId, parseFloat(b.dataset.odd), b.disabled || b.getAttribute('aria-disabled') === 'true'];
  }
  return null;
}"""


async def apostar_bota(bot, a, i, real):
    """23/12: prop da NBA na Bota Ficha (conta principal). (ok, msg, stake, odd)"""
    from casas import botaficha as BF
    page = await bot.obter_pagina(EV.CONTA, "botaficha")
    await page.goto(BF.BASE + str(a["g"]) + "?aba=jogadores", wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(3000)
    if not await BF.logado(page):
        return False, "Bota Ficha da principal não está logada"
    if await BF.itens(page) and not await BF.limpar(page):
        return False, "o bilhete tinha seleções antigas e não consegui limpar"
    achou = await page.evaluate(JS_PROP, [str(a["g"]), MK_BOTA.get(a["stat"], "?"), str(a["n"]), a["lado"], float(a["linha"])])
    if not achou:
        return False, "não achei a linha na Bota Ficha (tirou ou mexeu a linha)"
    sid, odd_pag, travada = achou
    if travada:
        return False, "linha suspensa na Bota Ficha"
    await page.evaluate("sid => document.querySelector(`button[data-selection-id=\"${sid}\"]`).click()", sid)
    for _ in range(20):
        await page.wait_for_timeout(300)
        if await BF.itens(page):
            break
    its = await BF.itens(page)
    if len(its) != 1:
        await BF.limpar(page)
        return False, "a seleção não entrou no bilhete da Bota Ficha"
    odd = float(its[0].get("odd") or odd_pag)
    minimo = max(EV.ODD_MIN, i["justa"] * (1 + EV.EV_MIN_BILHETE))
    if odd + 1e-9 < minimo:
        await BF.limpar(page)
        return False, f"Bota Ficha paga @{odd} agora, abaixo da justa (precisa de @{round(minimo, 3)})"
    stake = round(EV.unidades(odd, i["justa"]) * EV.UNIDADE_PROP, 2)
    if EV._CAP_U.get() is not None:   # 23/12: teto de 4u no jogo
        stake = min(stake, round(EV._CAP_U.get() * EV.UNIDADE_PROP, 2))
    if stake <= 0:
        await BF.limpar(page)
        return False, "sem valor na odd de agora"
    mx = BF.maximo(await BF.texto_slip(page))
    if mx and mx < stake:
        stake = round(mx, 2)
    sd = await BF.saldo(page)
    if sd is not None and sd + 1e-9 < stake:
        await BF.limpar(page)
        return False, f"💸 saldo da Bota Ficha R$ {sd:.2f}, precisa de R$ {stake:.2f}"
    if not await BF.por_valor(page, stake):
        await BF.limpar(page)
        return False, "não consegui escrever o valor no bilhete da Bota Ficha — NÃO apostei"
    if not real:
        await BF.limpar(page)
        return True, f"🧪 TESTE: bilhete montado e conferido na Bota Ficha, R$ {stake:.2f} @ {odd} — NÃO apostei", stake, odd
    ok, msg = await BF.apostar(page)
    if not ok and "contei como feita" in msg:
        return True, f"R$ {stake:.2f} @ {odd} · ⚠️ {msg}", stake, odd
    if not ok:
        await BF.limpar(page)
    return ok, (f"R$ {stake:.2f} @ {odd} · {msg}" if ok else msg), stake, odd


def _sel_bk(g, a):
    """id da seleção da Betako para o link do cupom: lê a página pública do jogo (o modelo guarda só as odds)."""
    try:
        import urllib.request, re as _re
        h = urllib.request.urlopen(urllib.request.Request(f"https://betako.space/esportes?jogo={g[1:]}", headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read().decode("utf-8").replace('\\"', '"')
        nome = EV._sem(a["n"]).split()
        mk = {"PTS": "Pontos do jogador", "REB": "Rebotes do jogador", "AST": "Assistências do jogador", "3PT": "Cestas de 3 do jogador",
              "PRA": "Pontos + rebotes + assistências do jogador", "PR": "Pontos + rebotes do jogador",
              "PA": "Pontos + assistências do jogador", "RA": "Assistências + rebotes do jogador"}.get(a.get("stat"))
        m = mk and _re.search(r'"name":"' + _re.escape(mk) + r' \(incluindo Prorrogação\)","outcomes":\[([^\]]*)\]', h)
        if not m:
            return None
        h = m[1]
        for q in _re.finditer(r'\{"id":"([^"]+)","key":[^,]*,"label":"(?:Mais|Menos) de","pick":"(.+?) (Mais|Menos) de ([\d.]+)"', h):
            if q[3] == a["lado"] and abs(float(q[4]) - float(a["linha"])) < 1e-6 and all(w in EV._sem(q[2]) for w in nome if len(w) > 2):
                return q[1]
    except Exception as e:
        print("sel betako:", repr(e))
    return None


TETO_TIME_U = 5.0   # 23/12 (dono: "pode fazer o teto de 5u por time"): props do mesmo time no mesmo jogo (a mesma notícia mexe em todos)
ARQ_TIME = PASTA / "nba_time_u.json"


def _time_k(a, i):
    # 23/12 (dono: "pode fazer assim"): o teto de 5u por time conta só as apostas na MESMA direção (overs x unders)
    # 23/12 (dono): o ao vivo é outra informação (faltas/lavada/lesão): conta à parte, com teto próprio de 4u
    return ("L|" if a.get("live") else "") + EV._jogo_k(i.get("jogo")) + "|" + str(a.get("time") or "") + "|" + str(a.get("lado") or "Mais")


TETO_TIME_LIVE_U = 4.0
LIVE_FORTE_EV, LIVE_FORTE_U = 0.15, 3.0


def _time_u():
    try:
        d = json.loads(ARQ_TIME.read_text(encoding="utf-8"))
        d = {(k if k.count("|") >= 2 else k + "|Mais"): v for k, v in d.items()}   # as antigas (sem direção) eram overs
        return {k: v for k, v in d.items() if time.time() - v.get("t", 0) < 2 * 86400}
    except Exception:
        return {}


def _time_soma(a, i, u):
    d = _time_u(); k = _time_k(a, i)
    d[k] = {"t": time.time(), "u": round(float((d.get(k) or {}).get("u") or 0) + u, 2)}
    ARQ_TIME.write_text(json.dumps(d), encoding="utf-8")


SO_MODELO_U = 1.0   # 23/12: stake das apostas só pelo modelo (sem Pinnacle/FanDuel)


async def tratar(bot, a, est):
    EV._CAP_U.set(None)   # 23/12: o limite do teto vale só para a aposta em que foi calculado
    # 23/12: a outra casa paga mais na MESMA linha (leitura de menos de 5 min)? aposta lá
    if not a.get("live"):
        gm = _gemeo(a)
        if gm and gm[2] and gm[3] < 300 and gm[2] > float(a.get("odd") or 0) + 0.005 and not (gm[0][0] == "i" and IVI_PAUSADA and not a.get("live")):
            de = NOME_CASA[_casa(a)]
            ivi = a.get("jogo") if _casa(a) == "ivibet" else (gm[1] if gm[0][0] == "i" else _nome_ivi(a))
            sel = None
            if gm[0][0] == "k":   # a seleção da Betako (link do cupom) vem na leitura do modelo
                sel = _sel_bk(gm[0], a)
            a = dict(a, g=gm[0], odd=gm[2], jogo=gm[1], jogo_ivi=ivi, sel=sel,
                     troca=f"a {NOME_CASA[_casa(dict(g=gm[0]))]} paga @{gm[2]} (a {de} @{a.get('odd')})")
    if _casa(a) == "betako" and not a.get("sel"):
        a = dict(a, sel=await asyncio.to_thread(_sel_bk, a["g"], a))
    i = item(a)
    casa = _casa(a)
    real = _modo(a) == "real"
    tag = "🔴 LIVE→robô" if a.get("live") else "🏀 NBA→robô"
    motivo = EV.regras_do_dono(i)
    # 28/12 (dono: "libera"): a pausa vale só para o pré-jogo (ao vivo: 6 apostas, +R$ 12,88; pré: 9, -R$ 645,50)
    if not motivo and casa == "ivibet" and IVI_PAUSADA and not a.get("live"):
        motivo = "Ivibet pausada no pré-jogo do modelo NBA (26/12: -52% em 13 apostas; ao vivo segue liberado)"
    # 23/12 (dono: "pegou 2 vezes a mesma aposta", Boozer AST Menos 3.5: aviso da Ivibet e da Bota Ficha 20 s depois, as duas
    # viraram aposta na Bota Ficha): a mesma linha (jogo + jogador + estatística + linha + lado) nunca de novo, em nenhuma casa
    if not motivo and real and (jf := EV.ja_feita(i)):
        print(f"NBA: já apostei {i.get('aposta_top')} {i.get('aposta_sel')} ({jf.get('casa')}) — pulo")
        return
    # 23/12 (dono: "35 -> 35 minutos? COM CERTEZA ta errado... e não foi só ela"): (1) a projeção do modelo tem que
    # estar do lado da aposta (Brandon Williams: projeção 15,1 pts e apostou Mais de 25,5 @16); (2) justa só estimada
    # pela progressão (linha alternativa sem odd da FanDuel/Pinnacle) não vira aposta; (3) sem mudança de minutos, não
    if not motivo and not a.get("live"):
        pj, ln, ld = a.get("proj"), a.get("linha"), a.get("lado")
        fo = a.get("fontes") or []
        if pj is not None and ln is not None and ((ld == "Mais" and pj <= ln) or (ld == "Menos" and pj >= ln)):
            motivo = f"a projeção do modelo ({pj:g}) está do outro lado da linha {ln:g}"
        elif len(fo) > 4 and fo[4]:
            motivo = "justa só estimada pela progressão (linha alternativa) — não aposto"
        elif a.get("min0") and a.get("min1") and abs(float(a["min1"]) - float(a["min0"])) < 1.5:
            motivo = f"minutos não mudam ({float(a['min0']):.0f} → {float(a['min1']):.0f})"
    if motivo and "progressão" in motivo:
        # 23/12 (dono: "liga o modo sombra das linhas alternativas"): não aposta, só anota para medir CLV e resultado
        # (avaliar com ~50-100 linhas; se o CLV médio for positivo, liberar com metade da stake)
        try:
            with open(PASTA / "sombra_alt.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"quando": datetime.now().isoformat(timespec="seconds"), "casa": casa, "g": a.get("g"),
                                    "jogo": i.get("jogo"), "ini": a.get("ini"), "n": a.get("n"), "stat": a.get("stat"),
                                    "linha": a.get("linha"), "lado": a.get("lado"), "odd": a.get("odd"), "justa": a.get("justa"),
                                    "ev": a.get("ev"), "proj": a.get("proj"), "fontes": a.get("fontes"), "pq": a.get("pq"),
                                    "u": EV.unidades_bilhete(a.get("odd") or 0, a.get("justa") or 0)}, ensure_ascii=False) + "\n")
        except Exception as e:
            print("sombra_alt:", repr(e))
        # 23/12 (dono: "libera as linhas alternativas com metade da stake indicada"): continua anotando e aposta a metade
        alt_meia = round(max(0.25, EV.unidades_bilhete(a.get("odd") or 0, a.get("justa") or 0) / 2), 2)
        motivo = None
        if a.get("min0") and a.get("min1") and abs(float(a["min1"]) - float(a["min0"])) < 1.5:
            motivo = f"minutos não mudam ({float(a['min0']):.0f} → {float(a['min1']):.0f})"
        tag += " ½ linha alternativa"
    else:
        alt_meia = None
    if motivo:
        await bot.avisar(EV.texto(i, tag + " (não peguei)", f"❌ {motivo}"), html=True)
        return
    # 23/12 (dono: "liberar umas unidades a mais pra se aposta ao vivo tiver MUITO VALOR"): ao vivo com EV >= 15% até 3u
    ao_vivo_forte = a.get("live") and float(a.get("ev") or 0) >= LIVE_FORTE_EV
    teto = EV.teto_estoura(i, max_prop=LIVE_FORTE_U if ao_vivo_forte else None)   # 23/12 (dono): teto de 4u por jogo
    if teto:
        await bot.avisar(EV.texto(i, tag + " (não peguei)", f"❌ {teto}"), html=True)
        return
    if a.get("time"):
        ja_t = float((_time_u().get(_time_k(a, i)) or {}).get("u") or 0)
        teto_t = TETO_TIME_LIVE_U if a.get("live") else TETO_TIME_U
        falta_t = round(teto_t - ja_t, 2)
        if falta_t < 0.25:
            await bot.avisar(EV.texto(i, tag + " (não peguei)", f"❌ já tenho {ja_t:g}u em props do {a['time']} ({'mais' if str(a.get('lado') or 'Mais') == 'Mais' else 'menos'}) nesse jogo — teto de {teto_t:g}u por time{' no ao vivo' if a.get('live') else ''}"), html=True)
            return
        EV._CAP_U.set(min(EV._CAP_U.get() or falta_t, falta_t))
    if alt_meia:
        EV._CAP_U.set(min(EV._CAP_U.get() or alt_meia, alt_meia))
    if a.get("so_modelo"):   # 23/12 (dono: "meio termo"): sem Pinnacle/FanDuel, valor só pelo modelo -> no máximo 1u
        EV._CAP_U.set(min(EV._CAP_U.get() or SO_MODELO_U, SO_MODELO_U))
        tag += " 🧠 só modelo"
    async with bot.travas_conta.setdefault((EV.CONTA, casa), asyncio.Lock()):
        try:
            r = await (apostar_bota(bot, a, i, real) if casa == "botaficha" else
                       EV.apostar_betako(bot, i, teste=not real) if casa == "betako" else EV.apostar_ivibet(bot, i, real=real))
        except Exception as e:
            r = (False, f"erro: {e!r}"[:200])
        if a.get("troca"):
            r = (r[0], a["troca"] + " · " + r[1]) + tuple(r[2:])
        if not r[0] and "não achei" in r[1] and a.get("viz") and casa == "ivibet":
            # 22/12 (Barrett 15,5): a Ivibet tirou/mexeu a linha do aviso -> tenta a vizinha mais perto, com a justa dela
            tentou = []
            for nl, p in sorted(a["viz"].items(), key=lambda kv: abs(float(kv[0]) - float(a["linha"]))):
                a2 = dict(a, linha=float(nl), justa=round(1 / p, 3))
                i2 = item(a2)
                if EV.regras_do_dono(dict(i2, odd=max(1.6, a2["justa"]))) or EV.teto_estoura(i2):
                    continue
                try:
                    r2 = await EV.apostar_ivibet(bot, i2, real=real)
                except Exception as e:
                    r2 = (False, f"erro: {e!r}"[:200])
                tentou.append(f"{nl} (justa {a2['justa']})")
                if r2[0]:
                    a, i, r = a2, i2, (r2[0], f"linha {nl} no lugar da do aviso (sumiu da Ivibet) · justa {a2['justa']} · " + r2[1]) + tuple(r2[2:])
                    break
                if "não achei" not in r2[1]:
                    tentou[-1] += f": {r2[1][:60]}"
            else:
                if tentou:
                    r = (False, r[1] + "\nTentei as vizinhas: " + "; ".join(tentou))
    ok, msg = r[0], r[1]
    extra = ("✅ " if ok else "❌ ") + msg
    if ok and real:
        EV.marcar_feita(i, casa, r[2] if len(r) > 2 else None)
        try:
            if a.get("time") and len(r) > 2 and r[2]:
                _time_soma(a, i, float(r[2]) / EV.UNIDADE_PROP)
        except Exception as e:
            print("teto time:", repr(e))
        try:
            extra += f"\n📒 Track: aposta {await EV.planilhar(i, r[2], r[3], tipster='Modelo NBA Live' if a.get('live') else 'Modelo NBA')}"
        except Exception as e:
            extra += f"\n⚠️ NÃO consegui planilhar no Track ({e}). Planilhe na mão."
        bot.rodada["aposta"] = True
        try:
            if casa == "ivibet":
                extra += "\n" + await EV.linha_saldos(bot, "ivibet")
            elif casa == "betako":
                sbk, _ = await EV._bk_saldo(await bot.obter_pagina(bot.CONTA_BK, "betako"))
                if sbk is not None:
                    extra += f"\n🏦 Saldo Betako: R$ {sbk:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            else:   # 23/12 (dono: "sempre me mostrar o saldo das casas ao apostar, em TODAS"): Bota Ficha também
                from casas import botaficha as BF
                pg = await bot.obter_pagina(EV.CONTA, "botaficha")
                await pg.wait_for_timeout(2500)
                sdb = await BF.saldo(pg)
                if sdb is not None:
                    extra += f"\n🏦 Saldo Bota Ficha: R$ {sdb:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception as e:
            print("saldos:", repr(e))
    try:
        with open(PASTA / "ev_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M')} | {'LIVE' if a.get('live') else 'NBA'} {_modo(a)} | {i['jogo']} | {i['aposta_top']}: {i['aposta_sel']} | odd {i['odd']} justa {i['justa']} | {extra}\n".replace("\n📒", " 📒"))
    except Exception:
        pass
    await bot.avisar(EV.texto(i, tag + (" 🧪 TESTE" if not real else "") if ok else tag + " (não peguei)", extra), html=True)


async def refazer(bot, txt):
    """23/12 (dono: "pega" respondendo o aviso do Kalkbrenner): acha o aviso do modelo pelo jogador + linha + casa do texto
    e trata de novo (odd e justa conferidas de novo na casa; tetos valem)."""
    nt = EV._sem(txt)
    nums = {x.replace(",", ".") for x in re.findall(r"\d+[.,]\d", txt)}
    cands = []
    for a in reversed(await asyncio.to_thread(_ler_avisos)):
        if EV._sem(a.get("n", "")) in nt and f"{float(a.get('linha', -1)):g}" in {f"{float(x):g}" for x in nums} \
                and EV._sem(NOME_CASA.get(_casa(a), "")) in nt:
            cands.append(a)
    if not cands:
        return await bot.avisar("⚠️ Não achei esse aviso do modelo NBA para tentar de novo (já saiu da lista recente).")
    a = dict(cands[0], quando=datetime.now().isoformat(timespec="seconds"))
    await bot.avisar(f"🔁 Tentando de novo: {a['n'].title()} {a['lado']} {a['linha']:g} ({NOME_CASA.get(_casa(a), '')})")
    await tratar(bot, a, _estado() or {})


async def laco(bot):
    await asyncio.sleep(40)
    aviso_erro, falhas = 0.0, 0
    while True:
        try:
            if bot.ligado and getattr(config, "NBA_PONTE_LIGADA", True):
                if time.time() - _ult_pre[0] >= INTERVALO:   # pré-jogo a cada 30 s; o LIVE a cada volta (~4 s)
                    _ult_pre[0] = time.time(); avisos = await asyncio.to_thread(_ler_avisos)
                else:
                    avisos = []
                avisos += [dict(a, live=True) for a in await asyncio.to_thread(_ler_avisos, "live_alertas.jsonl")]
                falhas = 0
                est = _estado()
                if est is None:   # 1ª vez: tudo o que já existe fica como visto (não pega aviso velho)
                    _salvar({chave(a): time.time() for a in avisos})
                    est = _estado() or {}
                # 29/12 (dono: "temos que se adiantar a casa"): LIVE primeiro e o de maior EV antes (Bassey: o PRA de 14% travou o PTS de 19%)
                avisos.sort(key=lambda a: (0 if a.get("live") else 1, -float(a.get("ev") or 0)))
                for a in avisos:
                    k = chave(a)
                    g = str(a.get("g", ""))
                    if k in est or not (g.startswith("i") or g.startswith("k") or (g.isdigit() and not a.get("live"))):   # 23/12: "k" = Betako (pré e ao vivo)
                        continue
                    est[k] = time.time()
                    _salvar(est)   # antes de apostar: nunca tenta duas vezes o mesmo aviso
                    try:
                        idade = time.time() - datetime.fromisoformat(a["quando"]).replace(tzinfo=BRT).timestamp()
                    except Exception:
                        idade = 1e9
                    if idade > (FRESCO_LIVE if a.get("live") else FRESCO):
                        continue
                    await tratar(bot, a, est)
        except Exception as e:
            print("NBA ponte:", repr(e))
            falhas += 1   # 22/12: uma falha solta do ssh não é problema (tenta de novo em 30 s); avisa só com 5 seguidas
            if falhas >= 5 and time.time() - aviso_erro > 3600:
                aviso_erro = time.time()
                await bot.avisar(f"⚠️ Ponte NBA: não consegui ler os avisos do servidor ({e}).")
        await asyncio.sleep(3)   # 22/12: live quase instantâneo (o pré-jogo continua a cada 30 s)
