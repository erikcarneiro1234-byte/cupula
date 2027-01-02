"""26/12/2026 (dono: "vai!"): robô de cada cliente da Cúpula Auto. 29/12: APOSTA com a sessão do cliente (apostador.py); teste/real = o modo do painel.

A cada 20 s lê as tips novas dos grupos que a Cúpula já lê (/opt/cupula/peixe_posts.json, gravado pela Cúpula) e, para cada
cliente ativo (assinatura em dia) com o Telegram ligado e aquele grupo escolhido no painel:
- monta a aposta com os valores DELE (💰 da tip x unidade dele, máximo por aposta, limite do dia);
- confere se a casa da tip está conectada no painel dele;
- anota em clientes.db (tabela apostas) o que faria — aparece no Início do painel. NÃO aposta (nem no modo "real" ainda:
  a aposta de verdade pela sessão do cliente é a próxima etapa).
Serviço: cupula-clientes-robo (/opt/robo/venv/bin/python /opt/clientes/robo_cli.py)."""
import json
import math
import re
import sqlite3
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pagamento as MP
import telegram_cli as TG
import ganhos as GA               # 30/12: lucro do cliente = Track dele
import apelido as AP              # 31/12: começo do e-mail de cada conta nos avisos
import px_saude as PS             # 31/12: o proxy do cliente chega nas casas dele?
import filtros as FI              # 30/12: esportes e odd que o cliente escolheu em cada casa
import apostador as A          # 29/12: aposta de verdade com a sessão do cliente
from apostador import CP
import vigia as VG                # 31/12: o que fazer com a aposta que não saiu
import sessao as SE               # 31/12: a conta continua logada? (antes de chegar a tip)
import perdidas as PD             # 01/01: tips que chegaram com o robô pausado
import outro_robo as OR          # 02/01: cliente que também tem o robô próprio (Erik): não apostar em dobro
import login_casa as LC           # 31/12: login automático (só quem salvou, só casa sem captcha)
import asyncio

PASTA = Path("/opt/clientes")
DB = PASTA / "clientes.db"
POSTS = Path("/opt/cupula/peixe_posts.json")
ESTADO = PASTA / "robo_estado.json"
BRT = timezone(timedelta(hours=-3))
CANAL_TIPSTER = {-1002455542600: "aguas", -1003939908146: "girino", -1003680547854: "cacador", -1003859161625: "cacador_ad"}
CASA_RX = [(r"coco\s*bet", "cocobet"), (r"my\s*stake", "mystake"), (r"bota\s*ficha", "botaficha"), (r"bullsw", "bullsw"), (r"copa\s*win|wncopa", "copawin"),
           (r"\b1\s*win", "1win"), (r"betako", "betako"), (r"ivibet", "ivibet"), (r"betou", "betou"), (r"luck\s*volt", "luckvolt"),
           (r"cloudbet", "cloudbet"), (r"golazo|4casters", "golazo"), (r"kalshi", "kalshi"), (r"br\s*365", "br365"),
           (r"velvet", "velvetspin"), (r"betaro", "betaro"), (r"trunfo", "trunfobet"), (r"99\s*play", "99play"), (r"jogou", "jogou"),
           (r"thunder\s*pick", "thunderpick"),   # 01/01 (Bika: "ignorou completamente"): sem ela aqui, tip sem link ou múltipla sumia calada
           (r"chute\s*da\s*sorte", "chutedasorte")]   # 30/12   # 28/12: BR365 (mercado normal)
NOME = {"mystake": "MyStake", "cocobet": "CocoBet", "botaficha": "Bota Ficha", "bullsw": "Bullsw", "copawin": "CopaWin", "1win": "1win", "betako": "Betako",
        "ivibet": "Ivibet", "betou": "Betou", "luckvolt": "LuckVolt", "cloudbet": "Cloudbet", "golazo": "Golazo", "kalshi": "Kalshi", "br365": "BR365",
        "velvetspin": "Velvet", "betaro": "Betaro", "trunfobet": "Trunfo", "99play": "99play", "jogou": "Jogou",
        "chutedasorte": "Chute da Sorte", "thunderpick": "Thunderpick"}


def db():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c


def criar():
    with db() as c:
        c.execute("""create table if not exists apostas(id integer primary key, cliente integer, quando real, post text, tipster text,
                     casa text, jogo text, pick text, odd real, u real, valor real, modo text, status text, msg text,
                     unique(cliente, post))""")
        c.execute("create table if not exists conferindo(aid integer primary key, cliente integer, casa text, dados text, quando real)")   # 31/12: apostas em dúvida que o robô está conferindo
        PD.criar(c)
        for col in ("resultado text", "lucro real"):
            try:
                c.execute(f"alter table apostas add column {col}")
            except sqlite3.OperationalError:
                pass
        try:   # 29/12: o cliente liga/desliga cada casa (menu)
            c.execute("alter table casas add column ativa integer default 1")
        except sqlite3.OperationalError:
            pass
        for col in ("saldo real", "saldo_moeda text", "saldo_t real", "sem_saldo real", "deslogada real", "bloqueada real", "sem_proxy integer default 0", "apelido text", "apelido_meu text", "sessao text", "sessao_t real", "sessao_ok real", "desl_aviso real", "saldo_ver real"):   # 30/12: aviso de saldo / sessão / proxy por casa
            try:
                c.execute(f"alter table casas add column {col}")
            except Exception:
                pass


# 30/12 (Bika: "pegou e não planilhou"): NUNCA abrir o cupula_track.db daqui, nem só para ler. /opt/cupula é a pasta do servidor principal
# montada pela rede (sshfs): a trava do SQLite não atravessa a rede e abrir o banco (WAL) refaz o arquivo -shm em uso -> gravação já feita
# sumia e o número da aposta voltava (13 linhas perdidas e quedas por SIGBUS no dia). O principal exporta o JSON ~1x por minuto: ler ele.
TRACK = Path("/opt/cupula/cupula_track.json")


def _indice_track():
    """post ("canal:msg") -> status no Track do dono (green/red/void/meio...). Só leitura."""
    ix = {}
    corte = time.time() - 40 * 86400
    for b in (json.loads(TRACK.read_text(encoding="utf-8")).get("apostas") or {}).values():
        if "ev_id" not in b and "link_post" not in b and "aguas_post" not in b:
            continue
        if b.get("excluida") or b.get("status") in (None, "pendente"):
            continue
        st = b.get("status"); ks = []
        e = str(b.get("ev_id") or "")
        m = re.match(r"(?:coco|bota|bulls|1win|copa):(-?\d+:\d+)$", e)
        if m:
            ks.append(m.group(1))
        lp = re.search(r"t\.me/c/(\d+)/(\d+)", str(b.get("link_post") or ""))
        if lp:
            ks.append(f"-100{lp.group(1)}:{lp.group(2)}")
        if b.get("aguas_post"):
            ks.append(f"-1002455542600:{b['aguas_post']}")
        for k in ks:
            ix[k] = (st, b.get("odd"))
    return ix


def resultados():
    """resultado de cada aposta do cliente. 30/12 (Soler): quem manda é a linha dela no Track DO CLIENTE (inclusive correção feita
    depois); só quem não tem a aposta no próprio Track usa o resultado da mesma tip no Track do dono."""
    with db() as c:
        aps = [dict(r) for r in c.execute("select id, cliente, post, valor, odd, resultado, lucro from apostas where status in ('teste','feita')"
                                          " and quando > ?", (time.time() - 40 * 86400,))]
    if not aps:
        return
    meu, ix, muda = GA.do_robo(), _indice_track(), []
    for a in aps:
        b = meu.get(f"cli{a['cliente']}:{a['id']}")
        if b:
            luc = GA.lucro(b)
            novo = (b.get("status"), round(luc, 2)) if luc is not None else (None, None)
        elif a["resultado"] or not (r := ix.get(a["post"])):
            continue
        else:
            luc = GA.lucro({"status": r[0], "valor": a["valor"], "odd": a["odd"] or r[1]})
            if luc is None:
                continue
            novo = (r[0], round(luc, 2))
        if novo != (a["resultado"], a["lucro"]):
            muda.append((*novo, a["id"]))
    if muda:
        with db() as c:
            c.executemany("update apostas set resultado=?, lucro=? where id=?", muda)
        print("resultados:", len(muda), flush=True)


def perdeu_hoje(cli):
    """30/12: quanto as apostas de hoje do robô já perderam (0 se está no lucro). O campo "Parar se perder no dia" existia no
    painel e nada no robô olhava para ele."""
    ini = datetime.now(BRT).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    with db() as c:
        r = c.execute("select coalesce(sum(lucro),0) from apostas where cliente=? and quando>=? and status=?",
                      (cli["id"], ini, "feita" if cli["cfg"].get("modo") == "real" else "teste")).fetchone()
    return max(0.0, -float(r[0] or 0))


def no_stop(cli):
    return perdeu_hoje(cli) >= float(cli["cfg"].get("stop") or 1e9)


async def aviso_stop(est):
    """bateu o "Parar se perder no dia" -> uma mensagem do bot por dia."""
    hoje = datetime.now(BRT).date().isoformat()
    vs = est.setdefault("stop", {})
    for x in clientes_ligados(todos=True):
        if x["cfg"].get("modo") != "real" or x["cfg"].get("pausado") or vs.get(str(x["id"])) == hoje or not no_stop(x):
            continue
        vs[str(x["id"])] = hoje
        try:
            import bot_cli
            await asyncio.to_thread(bot_cli.avisar, x["id"], f"🛑 Parei por hoje: suas apostas de hoje estão em -R$ {perdeu_hoje(x):.0f} e o seu limite de perda é "
                                          f"R$ {float(x['cfg']['stop']):.0f}. Volto à meia-noite. Para continuar hoje, aumente esse valor na aba Valores do painel.")
        except Exception as e:
            print("aviso do stop:", repr(e)[:120], flush=True)


def ler_tip(texto):
    """Tip -> {casa, jogo, pick, odd, u} (None se não for tip ou se a casa não for uma que o robô aposta)."""
    t = texto or ""
    casa_txt = re.search(r"(?m)^\W*🏠\ufe0f?\s*(.+)$", t)
    pick = re.search(r"(?m)^\W*📌\ufe0f?\s*(.+)$", t)
    if not casa_txt or not pick:
        return None
    alts = re.search(r"(?mi)^\W*ALTS?:\s*(.+)$", t)
    casa = None
    for rx, k in CASA_RX:
        if re.search(rx, casa_txt.group(1), re.I):
            casa = k
            break
    alt = alt_odd = alt_u = None
    if alts:
        for rx, k in CASA_RX:
            if re.search(rx, alts.group(1), re.I):
                alt = k
                break
        # Peixe: "ALT: CocoBet @2.55 · 0,19%" -> odd e % da própria ALT
        mo = re.search(r"@\s*([\d.,]+)", alts.group(1)); mp = re.search(r"([\d.,]+)\s*%", alts.group(1))
        alt_odd = float(mo.group(1).replace(",", ".")) if mo else None
        alt_u = float(mp.group(1).replace(",", ".")) if mp else None
    if not casa and not alt:
        return None
    jogo = re.search(r"(?m)^\W*🆚\ufe0f?\s*(.+)$", t)
    odd = re.search(r"(?m)^\W*🏷\ufe0f?\s*([\d.,]+)", t)
    u = re.findall(r"(?m)^\W*💰\ufe0f?\s*([\d.,]+)\s*u", t)
    if not u:   # canais do Peixe: "🛑 0,88%" = 0,88u (u = % da banca, como no Track)
        u = re.findall(r"(?m)^\W*🛑\ufe0f?\s*([\d.,]+)\s*%", t)
    return {"casa": casa, "alt": alt, "alt_odd": alt_odd, "alt_u": alt_u, "casa_txt": casa_txt.group(1).strip()[:30], "jogo": (jogo.group(1).strip() if jogo else "")[:120],
            "pick": pick.group(1).strip()[:160], "odd": float(odd.group(1).replace(",", ".")) if odd else None,
            "u": float(u[-1].replace(",", ".")) if u else None}


def clientes_ligados(todos=False):
    with db() as c:
        cl = [dict(r) for r in c.execute("select * from clientes")]
        cs = {}
        for r in c.execute("select * from casas"):
            cs.setdefault(r["cliente"], {})[r["casa"]] = dict(r)
    out = []
    for x in cl:
        g = json.loads(x["grupos"] or "{}").get("tg") or []
        if not todos and (not g or not TG.ligado(x["id"])):   # (todos=True: EV+ automático não precisa de grupo)
            continue
        x["canais"] = {int(gr["id"]) for gr in g}
        x["tipsters"] = {gr.get("tipster") for gr in g if gr.get("tipster")}
        x["cfg"] = {"unidade": 50, "teto": 200, "lim_dia": 1000, "stop": 300, "modo": "teste", **EV_PADRAO, **json.loads(x["config"] or "{}")}
        for _k in ("teto", "lim_dia", "stop"):   # 30/12 (Bika: teto 0 -> apostas de R$ 0): 0/vazio = sem limite
            try:
                if not float(x["cfg"].get(_k) or 0) > 0:
                    x["cfg"][_k] = 1e9
            except (TypeError, ValueError):
                x["cfg"][_k] = 1e9
        # 29/12 (dono: menu para o cliente ativar/desativar cada casa): ativa=0 = o cliente desligou a casa
        meu = cs.get(x["id"], {})
        lib = lambda k: (meu.get(A.base(k), {}).get("liberada") or x["admin"])
        # 30/12: contas a mais ("betou~2") só entram com o proxy delas cadastrado
        x["contas_px"] = {k: v.get("proxy") for k, v in meu.items() if "~" in k or v.get("proxy")}   # 31/12: a conta principal também pode ter proxy só daquela casa
        x["sem_px"] = {k for k, v in meu.items() if v.get("sem_proxy") and "~" not in k}   # 30/12: casa que o cliente abre sem o proxy
        x["casas_ok"] = {k for k, v in meu.items()
                         if v.get("estado") == "ok" and lib(k) and v.get("ativa", 1) != 0 and ("~" not in k or A.base(k) in A.MULTI_LIVRE or A.proxy_pw(v.get("proxy")))}
        x["casas_off"] = {k for k, v in cs.get(x["id"], {}).items() if v.get("estado") == "ok" and v.get("ativa", 1) == 0}
        # 30/12 (dono: aviso de saldo igual ao robô dele): casa que ficou sem saldo pausa até o cliente depositar ("Já depositei")
        # ou por SEM_SALDO_H horas (aí o robô tenta de novo e, se ainda faltar, pausa e avisa outra vez)
        x["casas_sem_saldo"] = {k for k in x["casas_ok"] if time.time() - float(meu.get(k, {}).get("sem_saldo") or 0) < SEM_SALDO_H * 3600}
        x["casas_ok"] -= x["casas_sem_saldo"]
        # 30/12 (Bullsw do Soler deslogada e o painel dizendo "conectada"): sessão que caiu pausa a casa até o cliente entrar de
        # novo (o Conectar zera) ou por SEM_SALDO_H horas (aí tenta de novo e, se ainda estiver deslogada, pausa e avisa outra vez)
        x["casas_deslogadas"] = {k for k in x["casas_ok"] if time.time() - float(meu.get(k, {}).get("deslogada") or 0) < SEM_SALDO_H * 3600}
        x["casas_ok"] -= x["casas_deslogadas"]
        # 30/12 (Bika, 99play): a casa barrou o login na verificação de segurança -> o robô só avisa a tip, com o link
        x["casas_barradas"] = {k for k, v in meu.items() if v.get("bloqueada") and v.get("estado") != "ok" and lib(k) and "~" not in k}
        out.append(x)
    return out


def ja_hoje(cid):
    ini = datetime.now(BRT).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    with db() as c:
        r = c.execute("select coalesce(sum(valor),0) from apostas where cliente=? and quando>=? and status in ('teste','feita','fila')", (cid, ini)).fetchone()
    return float(r[0] or 0)


def _chave_linha(jogo, pick):
    n = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
    return n(jogo)[:40] + "|" + n(pick)[:60]


def tem_post(cid, post):
    """o robô pegou esse post (canal:id) para o cliente?"""
    with db() as c:
        return bool(c.execute("select 1 from apostas where cliente=? and (post=? or post like ?) and status in ('teste','feita','fila')",
                              (cid, str(post), f"{post}~%")).fetchone())


def ja_tem(cid, jogo, pick=None, dias=3):
    """o cliente já tem essa linha (ou esse jogo, com pick=None) feita/testada nos últimos dias?"""
    with db() as c:
        rs = c.execute("select jogo, pick from apostas where cliente=? and quando>? and status in ('teste','feita','fila')",
                       (cid, time.time() - dias * 86400)).fetchall()
    if pick is None:
        return any(_chave_linha(r["jogo"], "")[:40] == _chave_linha(jogo, "")[:40] for r in rs)
    return any(_chave_linha(r["jogo"], r["pick"]) == _chave_linha(jogo, pick) for r in rs)


def em_duvida(cid, jogo, pick, dias=2):
    """31/12 (vigia): essa linha ficou em "CONFIRA NA CASA" (pode ter entrado)? -> a mesma tip em outro grupo não aposta por cima."""
    with db() as c:
        rs = c.execute("select jogo, pick, msg from apostas where cliente=? and quando>? and status='erro' and modo='real'",
                       (cid, time.time() - dias * 86400)).fetchall()
    return any(VG.duvidosa(r["msg"]) and _chave_linha(r["jogo"], r["pick"]) == _chave_linha(jogo, pick) for r in rs)


def ja_apostado(cid, jogo, pick, dias=2):
    """R$ que o cliente já tem nessa linha, somando todas as contas e casas."""
    with db() as c:
        rs = c.execute("select jogo, pick, valor from apostas where cliente=? and quando>? and status in ('teste','feita','fila')",
                       (cid, time.time() - dias * 86400)).fetchall()
    return round(sum(float(r["valor"] or 0) for r in rs if _chave_linha(r["jogo"], r["pick"]) == _chave_linha(jogo, pick)), 2)


_PAL_COMUNS = {"mais", "menos", "pontos", "rebotes", "assistencias", "total", "jogador", "incluindo", "prorrogacao", "gols", "duplo", "fazer", "para",
               "chutes", "escanteios", "cartoes", "vencedor", "handicap", "tempo", "jogo", "time", "marcar"}


def _boost_de(x, texto=None):
    """superodd -> (nº do jogo na plataforma, odd, linhas, nomes) para comparar a do tópico da Cúpula com a dos canais do Peixe."""
    ev = re.search(r"/event/(\d+)", x.get("link") or texto or "")
    s = A._sem(f"{x.get('pick') or ''}").replace(",", ".")
    nums = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", s)} - {0.5}   # (duplo-duplo: "mais de 0,5" num, sem linha no outro)
    return (ev.group(1) if ev else None), float(x.get("odd") or 0), nums, {w for w in re.findall(r"[a-z]{4,}", s)} - _PAL_COMUNS


def _casa_do_so(r):
    """casa que o post do tópico Superodds anunciou (a aposta pode ter ido na clone)."""
    d = next((x for x in (json.loads(SO_FEED.read_text(encoding="utf-8")) if SO_FEED.exists() else []) if f"so:{x.get('msg_id')}" == str(r["post"]).split("~")[0]), None)
    return A.so_casa((d or {}).get("casa")) or A.base(r["casa"])


def ja_tem_boost(cid, t):
    """30/12: a mesma superodd chega pelo tópico Superodds e pelo Águas -> não aposta duas vezes. Superodd x superodd do
    tópico (Velvet e Betaro, por exemplo) segue como era: cada casa é uma aposta."""
    ev, odd, nums, nomes = _boost_de(dict(t, link=(t.get("_so") or t).get("link")))
    if not ev:
        return False
    with db() as c:
        rs = [dict(r) for r in c.execute("select post, tipster, pick, casa, status, modo, msg from apostas where cliente=? and quando>? and status in ('teste','feita','fila','erro')",
                                         (cid, time.time() - 2 * 86400))]
    rs = [r for r in rs if r["status"] != "erro" or (r["modo"] == "real" and VG.duvidosa(r["msg"]))]   # 31/12: a que pode ter entrado conta
    if t.get("_so"):
        # 31/12: ... menos nas clones: a da BR365 já completa na Trunfo, então a mesma postada pela Trunfo não vai de novo
        irmas = clones(A.so_casa(t["_so"].get("casa")))
        rs = [r for r in rs if not str(r["post"]).startswith("so:") or _casa_do_so(r) in irmas]
    if not rs:
        return False
    ler = lambda p, vazio: json.loads(p.read_text(encoding="utf-8")) if p.exists() else vazio
    feed, posts = {str(d.get("msg_id")): d for d in ler(SO_FEED, [])}, ler(POSTS, {})
    for r in rs:
        p = str(r["post"]).split("~")[0]
        if p.startswith("so:"):
            d = feed.get(p[3:]) or {}
            e2, o2, n2, m2 = _boost_de({"link": d.get("link"), "pick": r["pick"], "odd": d.get("odd")})
        else:
            tx = (posts.get(p) or {}).get("texto") or ""
            o = re.search(r"(?m)^\W*🏷\ufe0f?\s*([\d.,]+)", tx)
            if not re.search(r"🚦", tx) or not o:
                continue
            e2, o2, n2, m2 = _boost_de({"pick": r["pick"], "odd": o.group(1).replace(",", ".")}, tx)
        if e2 == ev and abs(o2 - odd) < 0.011 and (n2 <= nums or nums <= n2) and (nomes & m2 or not nomes or not m2):
            return True
    return False


SEM_SALDO_H = 2
TRACK_FILA = Path("/opt/cupula/robo_fila")   # 30/12 (dono: "as bets do soler não tão subindo pro Track dele")


_TRACK_US = [0.0, set()]   # (quando leu, ids de quem usa o Track)


def track_do(cli):
    """id do cliente no Cúpula Track (o mesmo Telegram) ou None. Só leitura do JSON exportado; lista guardada por 5 min (quem não está
    nela: relê no máximo 1x por minuto). Leitura que falha usa a última lista boa, para a aposta não ficar sem planilhar."""
    ids = {str(cli.get("tg_chat") or ""), str((TG.quem(cli["id"]) or {}).get("id") or "")} - {""}
    if not ids:
        return None
    idade = time.time() - _TRACK_US[0]
    if idade > 300 or (idade > 60 and not ids & _TRACK_US[1]):
        for n in range(3):
            try:
                _TRACK_US[1] = set(json.loads(TRACK.read_text(encoding="utf-8")).get("usuarios") or {})
                _TRACK_US[0] = time.time()
                break
            except Exception as e:
                print("não li o Cúpula Track:", repr(e)[:120], flush=True)
                time.sleep(0.3)
    return next((i for i in ids if i in _TRACK_US[1]), None)


def inicio_do_jogo(jogo):
    """30/12: superodd/tip de grupo não traz a hora do jogo -> procura o jogo na lista do AutoTracker (mesmos jogos das casas);
    não achou = hora da aposta (o Track não fica com a data em branco)."""
    try:
        import ev_autotracker as EVA
        for i in ([] if " / " in str(jogo) else json.loads(EV_LISTA.read_text(encoding="utf-8")).get("itens") or []):   # múltipla: não chuta a data por uma perna
            if i.get("inicio") and EVA.mesmo_jogo(i.get("jogo"), jogo):
                return EVA._ini_brt(i["inicio"])
    except Exception as e:
        print("inicio do jogo:", repr(e)[:120], flush=True)
    return datetime.now(timezone(timedelta(hours=-3))).replace(microsecond=0).isoformat()


def track_planilhar(cli, aid, casa, jogo, mercado, aposta, odd, valor, inicio, tipster):
    """aposta REAL feita pelo robô -> aposta nova no Track do cliente, pela mesma fila que o robô do dono usa no EV+
    (/opt/cupula/robo_fila, o cupula-track grava; ev_id único = nunca planilha 2 vezes)."""
    u = track_do(cli)
    if not u:
        return
    try:
        import ev_autotracker as EVA
        ini = EVA._ini_brt(inicio) if inicio else None
    except Exception:
        ini = inicio
    if not ini:
        ini = inicio_do_jogo(jogo)   # 30/12 (dono: "tudo que o bot pegou pro bika foi sem data pro tracker")
    nova = {"jogo": jogo, "mercado": mercado, "aposta": aposta, "odd": odd, "valor": round(float(valor), 2),
            "casa": A.nome(casa), "inicio": ini, "tipster": tipster}
    nome = f"{int(time.time() * 1000)}_cli{cli['id']}_{aid}"
    try:
        TRACK_FILA.mkdir(exist_ok=True)
        tmp = TRACK_FILA / f"{nome}.tmp"
        tmp.write_text(json.dumps({"u": u, "nova": nova, "ev_id": f"cli{cli['id']}:{aid}", "quando": time.time()}, ensure_ascii=False), encoding="utf-8")
        tmp.rename(TRACK_FILA / f"{nome}.json")
        print(f"cliente {cli['id']} Track: pedi a aposta {aid} ({nova['casa']} {aposta})", flush=True)
    except Exception as e:
        print(f"cliente {cli['id']} Track falhou: {e!r}"[:200], flush=True)


def _ja_no_track(cli, casa, t, odd, valor):
    """31/12 (Bika, Harris 14:18): enquanto o robô conferia, o cliente mandou o print e a aposta já foi para o Track -> não põe a segunda linha.
    (casa, odd e valor iguais, criada depois da tip, e o mesmo jogo ou jogador)."""
    try:
        u, desde = track_do(cli), float(t.get("_t1") or time.time() - 3600) - 60
        limpa = lambda x: re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFD", str(x or "").lower()).encode("ascii", "ignore").decode())
        nome_casa = limpa(A.nome(A.base(casa))).replace(" ", "")
        ps = {p for p in limpa(f"{t.get('jogo')} {t.get('pick')}").split() if len(p) >= 4} - _PAL_COMUNS
        for b in (json.loads(TRACK.read_text(encoding="utf-8")).get("apostas") or {}).values():
            if b.get("usuario") != u or b.get("excluida") or str(b.get("ev_id") or "").startswith("cli") or not b.get("odd") or not b.get("valor"):
                continue
            if datetime.fromisoformat(b["criada"]).timestamp() < desde or nome_casa not in limpa(b.get("casa")).replace(" ", ""):
                continue
            if abs(float(b["odd"]) - float(odd or 0)) < 0.011 and abs(float(b["valor"]) - float(valor)) <= max(0.5, 0.02 * float(valor)) \
                    and ps & set(limpa(f"{b.get('jogo')} {b.get('mercado')} {b.get('aposta')}").split()):
                return True
    except Exception as e:
        print("já no Track?", repr(e)[:150], flush=True)
    return False


def nomec(cli, casa):
    """31/12 (Victor: "ele não vai saber qual é a conta 2 para depositar"): "99play · joao.silva" para quem tem mais de uma conta na casa."""
    try:
        with db() as c:
            rs = {r["casa"]: dict(r) for r in c.execute("select * from casas where cliente=?", (cli["id"],)) if A.base(r["casa"]) == A.base(casa)}
        return AP.nome_conta(A.nome(casa), A.nome(A.base(casa)), rs.get(casa), len(rs) > 1)
    except Exception:
        return A.nome(casa)


async def _guardar_mail(cli, casa):
    """conta sem o começo do e-mail guardado: lê da página aberta (uma vez; depois fica no banco)."""
    try:
        with db() as c:
            r = c.execute("select apelido from casas where cliente=? and casa=?", (cli["id"], casa)).fetchone()
        if r and not r[0] and (m := await A.mail_de(cli["id"], casa)):
            with db() as c:
                c.execute("update casas set apelido=? where cliente=? and casa=?", (m, cli["id"], casa))
    except Exception as e:
        print("apelido da conta:", repr(e)[:120], flush=True)


async def _deslogou(cli, casa, porque):
    """a conta saiu da casa -> pausa e avisa UMA vez (31/12: se já estava avisada e o cliente não entrou, só renova a pausa, calado)."""
    agora = time.time()
    with db() as c:
        r = c.execute("select deslogada from casas where cliente=? and casa=?", (cli["id"], casa)).fetchone()
        novo = not (r and r["deslogada"])
        c.execute("update casas set deslogada=?, desl_aviso=case when ? then ? else desl_aviso end where cliente=? and casa=?", (agora, novo, agora, cli["id"], casa))
        if novo:
            c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)", (agora, cli["id"], f"🔑 {nomec(cli, casa)}: a sessão caiu (pausada até entrar de novo)"))
    if not novo:
        return
    try:
        import bot_cli
        await asyncio.to_thread(bot_cli.avisar, cli["id"],
            f"🔑 <b>A {nomec(cli, casa)} saiu da sua conta</b>\n{porque}\n\nPausei essa casa. Abra o painel (aba Casas), toque em "
            f"<b>Entrar de novo</b> na {nomec(cli, casa)} e entre na conta — o robô volta a apostar nela na hora.",
            datetime.now(BRT).hour < 8)   # de madrugada chega sem som
    except Exception as e:
        print("aviso sessão:", repr(e)[:120], flush=True)


_SALDO_DUVIDA = {}   # (cliente, casa) -> quando li um "sem saldo" estranho


def saldo_estranho(cli, casa, valor, res):
    """01/01 (Bika, 1win 11:50: a casa mostrou R$ 0,00 com R$ 1.723 na conta, e a casa ficou pausada): "sem saldo" com zero lido, ou com o
    saldo de antes dando de sobra -> a 1ª vez não vale (o robô lê de novo); repetiu em até 15 min, vale."""
    if "💸" not in (res or ""):
        _SALDO_DUVIDA.pop((cli["id"], casa), None)
        return False
    k, agora = (cli["id"], casa), time.time()
    with db() as c:
        r = c.execute("select saldo, saldo_moeda from casas where cliente=? and casa=?", k).fetchone()
    tinha = float(r["saldo"] or 0) if r and r["saldo_moeda"] == "R$" else 0
    zero = re.search(r"saldo[^\d]{0,40}0+[.,]00\b", res)
    if not (zero or tinha >= float(valor or 0) > 0) or agora - _SALDO_DUVIDA.get(k, 0) < 900:
        _SALDO_DUVIDA.pop(k, None)
        return False
    _SALDO_DUVIDA[k] = agora
    A.saldo_esquece(*k)
    print(f"cliente {k[0]} {A.nome(casa)}: {res[:120]} — estranho (antes tinha {tinha:.2f}); leio de novo antes de pausar a casa", flush=True)
    return True


async def saldo_depois(cli, casa, ok, real, valor, res, desde=0):
    """30/12: depois de cada bilhete -> guarda o último saldo lido da conta (painel), põe a linha 🏦 no aviso e, se faltou
    saldo (💸), pausa a casa e avisa o cliente (uma vez por pausa). -> texto extra para o aviso ('' se nada)."""
    sd = A.saldo_de(cli["id"], casa)
    if sd and sd[2] < desde:   # 02/01: leitura de outra hora não vale para esta aposta (ia para o painel como se fosse de agora)
        sd = None
    extra = ""
    if not sd and ok and real:   # a casa não mostrou o saldo no bilhete (Thunderpick): a conferência abre a casa e lê
        with db() as c:
            c.execute("update casas set saldo_ver=? where cliente=? and casa=?", (time.time(), cli["id"], casa))
    if not re.search(r"não está logad|deslogad", res or "", re.I):
        await _guardar_mail(cli, casa)
    if sd:
        v, moeda, quando = sd
        if ok and real and valor and moeda == "R$" and not re.search(r"saldo caiu|saldo R\$", res or ""):
            v = round(v - float(valor), 2)   # o saldo foi lido antes de apostar
        with db() as c:
            c.execute("update casas set saldo=?, saldo_moeda=?, saldo_t=? where cliente=? and casa=?", (v, moeda, time.time(), cli["id"], casa))
        antes = " (antes da aposta)" if real and not ok and _INCERTO.search(res or "") else ""   # 30/12: não deu para ler depois
        extra = f"🏦 Saldo na {nomec(cli, casa)}{antes}: {moeda} {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if not ok and real and re.search(r"não está logad|deslogad", res or "", re.I):
        await _deslogou(cli, casa, res)
    if "💸" in (res or "") and real:
        with db() as c:
            c.execute("update casas set sem_saldo=? where cliente=? and casa=?", (time.time(), cli["id"], casa))
            c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)", (time.time(), cli["id"], f"💸 {nomec(cli, casa)} pausada por falta de saldo"))
        try:
            import bot_cli
            await asyncio.to_thread(bot_cli.avisar, cli["id"],
                f"💸 <b>Sem saldo na {nomec(cli, casa)}</b>\n{res}\n\nPausei essa casa para não perder as próximas tips tentando. "
                f"Deposite e toque em <b>Já depositei</b> no painel (aba Casas) — ou ela volta sozinha em {SEM_SALDO_H} h.")
        except Exception as e:
            print("aviso saldo:", repr(e)[:120], flush=True)
    return extra


def contas_de(cli, casa):
    """30/12: todas as contas ligadas dessa casa (principal primeiro)."""
    return sorted((k for k in cli["casas_ok"] if A.base(k) == casa), key=A.n_conta)


PECA_MIN = 5   # menor pedaço que vai sozinho numa conta (casa recusa aposta pequena demais)


def rodizio(cid, contas):
    """contas na ordem em que devem ser usadas: a que está há mais tempo sem aposta primeiro (não gasta sempre as mesmas)."""
    if len(contas) < 2:
        return list(contas)
    with db() as c:
        ult = {r[0]: r[1] for r in c.execute("select casa, max(quando) from apostas where cliente=? and status in ('teste','feita','fila') group by casa", (cid,))}
    return sorted(contas, key=lambda k: (ult.get(k) or 0, A.n_conta(k)))


SOBRA_MIN = 20   # 31/12 (Bika, BR365: 50+50+50+10 e os R$ 10 não entraram em 3 contas): a última conta da divisão leva pelo menos isso


def junta_sobra(vals):
    """a sobra pequena da última conta é completada com um pedaço da anterior (50+50+50+10 -> 50+50+40+20). O total não muda e ninguém
    passa do limite."""
    ks = list(vals)
    if len(ks) < 2 or vals[ks[-1]] >= SOBRA_MIN:
        return vals
    a, b = ks[-2], ks[-1]
    soma = round(vals[a] + vals[b], 2)
    novo = round(min(SOBRA_MIN, max(vals[b], soma / 2)), 2)
    return {**vals, a: round(soma - novo, 2), b: novo}


def repartir(total, contas, limite=None):
    """30/12 (Bika, BR365: 0,65% entrou CHEIO em 10 contas = 6,5%; Victor: "uma conta passa 50, outra 50 e a outra 20. Não faz
    sentido nem passar em todas, nem passar picado"): o total é o da tip. Vai inteiro numa conta; se a aposta tem limite por conta,
    enche conta por conta até o limite e para quando fecha o total. Nunca passa do total. -> {conta: valor}"""
    falta, lim, out = round(float(total), 2), float(limite) if limite else 1e9, {}
    for k in contas:
        v = round(min(lim, falta), 2)
        if v <= 0:
            break
        out[k], falta = v, round(falta - v, 2)
    return junta_sobra(out)


def valores_contas(cli, casa, total, limite=None):
    """{conta: valor} da tip nas contas ligadas da casa. "cheio" = o cliente ESCOLHEU o valor cheio em cada uma (contas_modo; o
    contas_valor antigo vinha "cheio" de fábrica e não vale como escolha); mesmo assim a soma respeita o máximo por aposta."""
    cf, contas = cli["cfg"], rodizio(cli["id"], contas_de(cli, casa))
    if len(contas) > 1 and cf.get("contas_modo") == "cheio":
        v = math.floor(min(float(total), float(limite or 1e9), float(cf["teto"]) / len(contas)) * 100) / 100
        return {k: v for k in contas}
    return repartir(total, contas, limite)


# 30/12 (Bika: "a Trunfo é clone da BR365 em superodds ... vou precisar de 15 contas, essas 5 que excede ele pega na Trunfo"):
# 31/12 (Victor: "se vale 9% e tinha 4 contas na BR365, ele deveria poder passar o resto nos clones"): vale para a superodd do tópico
# da Cúpula e para a dos canais do Peixe. A ordem é a ordem em que o que falta vai; casa que não tem a superodd é pulada.
# Lista do Victor (31/12 11:33): "Trunfo = br365 / 99 NADA / Betaro = velvet". Bate com as listas públicas das casas (20 de 20 iguais em cada par).
SO_CLONES = {"br365": ["trunfobet"], "trunfobet": ["br365"], "velvetspin": ["betaro"], "betaro": ["velvetspin"]}


def clones(casa):
    """casas com a MESMA superodd, sem a própria."""
    return SO_CLONES.get(A.base(casa or ""), [])


def clones_com(casa, t):
    """clones que têm essa superodd (ou que não deu para conferir)."""
    return [c for c in clones(casa) if A.tem_so(c, t) is not False]


def nas_clones(cli, casa, t, tk=None):
    """superodd: o que não coube nas contas da casa (limite por conta) vai nas contas das casas clones, até fechar o MESMO total da tip.
    -> t com _contas/_valores/_prox das duas casas (as contas que sobram ficam na reserva: conta sem saldo -> a próxima)."""
    cf, limite = cli["cfg"], t.get("_limite") or (t.get("_so") or {}).get("limite")
    if not limite or cf.get("contas_modo") == "cheio":
        return t
    vals, so = dict(t["_valores"]), (cf.get("casas_grupo") or {}).get(str(tk or ""))
    falta = round(float(t["_total_brl"]) - sum(vals.values()), 2)
    if not sem_limite_dia(cli):
        falta = min(falta, float(cf["lim_dia"]) - ja_hoje(cli["id"]) - sum(vals.values()))
    for clone in [c for c in clones_com(t.get("_casa_so") or casa, t) if c != A.base(casa)]:
        contas = rodizio(cli["id"], contas_de(cli, clone))
        if not contas or (so and clone not in so) or not _filtrar(cf, [(clone, t)])[0]:   # (o grupo e o filtro do cliente valem na clone)
            continue
        mais = repartir(falta, contas, limite) if falta >= 0.01 else {}
        if mais:
            print(f"cliente {cli['id']} superodd: faltavam R$ {falta:.2f} na {A.nome(casa)} -> {len(mais)} conta(s) na {A.nome(clone)} (clone)", flush=True)
        vals.update(mais)
        falta = round(falta - sum(mais.values()), 2)
        t["_prox"].extend(k for k in contas if k not in mais)
    vals = junta_sobra(vals)
    return dict(t, _contas=list(vals), _valores=vals, _sem_so=set())   # _sem_so: casas onde ela não está (dividido entre as contas)


def texto_falta(t):
    """a tip não coube inteira nas contas (limite por conta) -> aviso de quanto falta e por quê, ou None."""
    tot, vals = (t or {}).get("_total_brl"), (t or {}).get("_valores") or {}
    falta = round(float(tot or 0) - sum(vals.values()), 2)
    if not vals or falta < 1:
        return None
    r2 = lambda v: f"R$ {v:.2f}".replace(".", ",")
    casas = " e ".join(dict.fromkeys(A.nome(A.base(k)) for k in vals))
    lim = _lim_tip(t)
    return (f"⚠️ <b>{re.sub('[<>&]', ' ', t.get('jogo') or '')}</b>: a tip pede {r2(tot)} e só cabem {r2(sum(vals.values()))} em {len(vals)} conta{'s' if len(vals) > 1 else ''} ({casas}"
            + (f", limite de {r2(float(lim))} por conta" if lim else "") + f"). Ficam faltando {r2(falta)}.")


async def _avisa_falta(cli, t):
    import bot_cli
    if (tx := texto_falta(t)) and cli["cfg"].get("modo") == "real":
        await asyncio.to_thread(bot_cli.avisar, cli["id"], tx)


def sem_limite_dia(cli):
    """30/12 (dono): "esses 2 dias de teste não pode ter limite ... deixa a pessoa aproveitar bastante todas as ferramentas":
    no teste grátis não vale o limite do dia (teto por aposta e stop continuam). Acabou o teste, o robô para (MP.ativo)."""
    return cli.get("plano") == "teste" and not cli.get("admin")


PAINEL_URL = "https://150-230-229-46.sslip.io/cliente/"


async def aviso_fim_teste(est):
    """30/12 (dono): no último dia do teste grátis, avisa no Telegram do cliente (bot) para renovar o plano. Uma vez por cliente."""
    from datetime import date
    hoje = date.today().isoformat()
    if datetime.now().hour < 9:
        return
    vs = est.setdefault("fim_teste", {})
    with db() as c:
        cs = [dict(r) for r in c.execute("select id, nome, plano, pago_ate, admin from clientes where plano='teste' and pago_ate=?", (hoje,))]
    for x in cs:
        k = f"{x['id']}:{hoje}"
        if x.get("admin") or k in vs:
            continue
        vs[k] = time.time()
        try:
            import bot_cli
            await asyncio.to_thread(bot_cli.avisar, x["id"],
                "⏳ <b>O seu teste grátis da Cúpula Auto termina hoje</b> (até 23h59).\n\n"
                "Amanhã o robô para de apostar. Para ele continuar pegando as tips e o EV+ sem parar, escolha o seu plano no painel "
                f"(aba Início, logo abaixo do plano):\n{PAINEL_URL}")
            with db() as c:
                c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)", (time.time(), x["id"], "⏳ avisado no Telegram: o teste grátis termina hoje"))
            print(f"aviso fim do teste: cliente {x['id']}", flush=True)
        except Exception as e:
            print("aviso fim do teste:", repr(e)[:120], flush=True)


def _lim_tip(t):
    """ "Limite da aposta" da tip em R$ (None = não veio). O do post é da casa principal: na ALT não vale."""
    return t.get("_limite") or (t.get("_so") or {}).get("limite") or (None if t.get("alt") or t.get("_alt") else t.get("_lim")) or None


def _filtrar(cf, cands):
    """30/12 (Victor): esportes e odd que o cliente escolheu em cada casa -> (candidatos que passam, motivo de quem não passou,
    (casa, tip) para alertar: só não foi porque a odd passou da máxima)."""
    bons, mot, alerta = [], None, None
    for c, t in cands:
        m, acima = FI.avaliar(cf, A.base(c), t.get("odd"), t.get("_esp"), t.get("jogo") or "", (t.get("_so") or {}).get("liga") or "", _lim_tip(t))
        if m:
            mot = mot or m
            if acima and not alerta and FI.alertar(cf, A.base(c), t.get("u")):
                alerta = (c, dict(t, _alerta=m))
        else:
            bons.append((c, t))
    return bons, mot, alerta


def unidade_de(cf, tk):
    """30/12 (dono: "tem gente que usa unidade diferente por grupo"): unidade do tipster/tópico, se o cliente pôs; senão a geral."""
    v = (cf.get("unidade_tip") or {}).get(str(tk or ""))
    return float(v) if v else float(cf["unidade"])


def decidir(cli, cands, tip, tk=None):
    """-> (status, valor, casa, msg, t). status 'fila' = vai para o bilhete (teste ou real)."""
    casa0 = (cands[0][0] if cands else None) or (tip or {}).get("casa") or (tip or {}).get("alt")
    if not MP.ativo(cli):
        return "parado", 0, casa0, "assinatura vencida — o robô está parado", None
    cf = cli["cfg"]
    # 31/12: superodd dos canais do Peixe: sem a casa dela ligada, vai na clone (como já era na do tópico da Cúpula)
    tem = {c for c, _ in cands}
    cands = [(c, dict(x, _casa_so=c) if x.get("_promo") else x) for c, x in cands]
    cands = cands + [(k, x) for c, x in cands if x.get("_promo") for k in clones_com(c, x) if k not in tem]
    # 30/12 (dono): CocoBet e MyStake (clones). auto = a casa da tip e, sem ela, a outra; cada = tip da MyStake só na MyStake,
    # da CocoBet só na CocoBet (PADRÃO); cocobet/mystake = todas as tips das duas só nessa casa
    # 30/12 (Victor): "quero que o cliente tenha a opção de ativar isso ou não" — ALT de tip cuja casa o robô não faz; padrão desligado
    alt_desl = not cf.get("alt_fora") and any(x[1].get("_alt") for x in cands)
    if alt_desl:
        cands = [x for x in cands if not x[1].get("_alt")]
    cc = cf.get("coco_casa") or "cada"   # 30/12 (dono): o padrão é cada uma na sua; as outras são alternativas
    if cc == "cada":
        cands = [x for x in cands if not x[1].get("_par")]
    elif cc in ("cocobet", "mystake") and any(c in ("cocobet", "mystake") for c, _ in cands):
        cands = [(c, dict(t, _par=0)) for c, t in cands if c not in ("cocobet", "mystake") or c == cc]
    # 30/12 (dono): casas por grupo — "no Lemos só a 1win", "no Águas todas menos Betou e 1win" (vazio = todas as casas)
    so = (cf.get("casas_grupo") or {}).get(str(tk or ""))
    if so and cands:
        fora = [c for c, _ in cands if c not in so]
        cands = [x for x in cands if x[0] in so]
        if not cands:
            quais = " / ".join(dict.fromkeys(A.NOME.get(c, c) for c in fora))
            return "sem_casa", 0, casa0, f"{quais}: você escolheu não pegar essa casa nesse grupo", None
    if cf.get("pausado"):   # 29/12: o cliente pausou pelo bot (/menu)
        return "parado", 0, casa0, "robô pausado por você (no bot: /menu → Voltar a apostar)", None
    if cands:   # 30/12 (Victor): esportes e odd por casa, do painel
        cands, mot, al = _filtrar(cf, cands)
        if not cands:
            if al and A.base(al[0]) in {A.base(k) for k in cli["casas_ok"]} and not ja_tem(cli["id"], al[1].get("jogo"), al[1].get("pick"), dias=2):
                return "filtro", 0, al[0], al[1]["_alerta"] + " · 🔔 te avisei no Telegram", al[1]
            return "filtro", 0, casa0, mot, None
    bases = {A.base(k) for k in cli["casas_ok"]}
    esc = next(((c, t) for c, t in cands if c in bases), None)
    if not esc:
        quais = " / ".join(dict.fromkeys(A.NOME.get(c, c) for c, _ in cands)) or (tip or {}).get("casa_txt") or "?"
        if any(c in cli["casas_off"] for c, _ in cands):
            return "sem_casa", 0, casa0, f"{quais}: você desligou essa casa", None
        if any(A.base(k) == c for c, _ in cands for k in cli.get("casas_sem_saldo") or ()):
            return "sem_casa", 0, casa0, f"💸 {quais}: pausada por falta de saldo (deposite e toque em Já depositei no painel)", None
        if any(A.base(k) == c for c, _ in cands for k in cli.get("casas_deslogadas") or ()):
            return "sem_casa", 0, casa0, f"🔑 {quais}: pausada porque saiu da conta (toque em Entrar de novo no painel)", None
        if any(c in (cli.get("casas_barradas") or ()) for c, _ in cands):
            return "sem_casa", 0, casa0, f"🛡️ {quais}: a casa não deixou conectar — aposte essa na mão", None
        if not cands and (tip or {}).get("casa") in bases and " / " in f"{tip.get('jogo')} {tip.get('pick')}":   # 01/01
            if tip["casa"] in ("thunderpick", "chutedasorte"):   # 01/01: estas ele faz, uma seleção por jogo e igual ao link
                return "sem_casa", 0, casa0, f"{quais}: não consegui ler essa múltipla (duas seleções do mesmo jogo, ou o link não bate com o texto) — não apostei", None
            return "sem_casa", 0, casa0, f"{quais}: é múltipla, e o robô ainda não faz múltipla nessa casa — não apostei", None
        if not cands and (tip or {}).get("casa") in {*bases, "chutedasorte"}:   # 30/12 (Soler, Betou): a casa o robô sabe; o que ele não leu foi a tip
            return "sem_casa", 0, casa0, f"{quais}: não consegui ler essa tip — não apostei", None
        if not cands:
            return "sem_casa", 0, casa0, f"{quais}: o robô ainda não aposta nessa casa" + (" (a tip tem ALT: dá para ligar na aba Valores)" if alt_desl else ""), None
        return "sem_casa", 0, casa0, f"{quais} não está conectada no seu painel", None
    casa, t = esc
    u = t.get("u")
    if not u or u <= 0:
        return "erro", 0, casa, "não li o valor (💰/🛑) da tip", None
    if t.get("aporte"):   # APORTE/SOBRECARGA = só a diferença; quem não pegou a original vai no valor cheio (regra do dono)
        # 30/12 (dono: "as regras de SOBRECARGA precisam se aplicar aos clientes também, assim como é comigo"): o total vem do
        # "valeria X%" (APORTE) ou do "Já temos X% que converge" + a diferença (SOBRECARGA); e a original já pega NÃO é repetida
        txt = t.get("_texto") or ""
        total = CP._total_aporte(txt)
        if not total and (mj := re.search(r"j[áa] temos\s*(\d+(?:[.,]\d+)?)\s*(?:u|%)", txt, re.I)):
            total = round(float(mj.group(1).replace(",", ".")) + u, 2)
        if ja_tem(cli["id"], t["jogo"], t["pick"], dias=2) or t.get("_ref_ok") or em_duvida(cli["id"], t["jogo"], t["pick"]):
            t = dict(t, nota=f"{'SOBRECARGA' if re.search(r'sobrecarga', txt, re.I) else 'APORTE'}: você já tinha a original, fui só na diferença", _total_u=total)
        elif total and total > u:
            u = total
            t = dict(t, aporte=False, nota=f"era {'SOBRECARGA' if re.search(r'sobrecarga', txt, re.I) else 'APORTE'}, mas você não tinha a original: fui no valor cheio ({total:g}u)")
    if not t.get("aporte") and ja_tem(cli["id"], t["jogo"], t["pick"], dias=2):
        return "repetida", 0, casa, "você já tem essa aposta (veio de novo em outro grupo) — não repeti", None
    if not t.get("aporte") and em_duvida(cli["id"], t["jogo"], t["pick"]):
        return "repetida", 0, casa, "essa mesma aposta ficou em dúvida antes (confira na casa se entrou) — não repeti para não dobrar", None
    if (t.get("_promo") or t.get("_so")) and not t.get("aporte") and ja_tem_boost(cli["id"], t):
        return "repetida", 0, casa, "você já tem essa superodd (veio de novo em outro grupo) — não repeti", None
    dois = not (t.get("_promo") or t.get("_so")) and OR.tem_outro(cli["id"], TG, CP)   # 02/01: superodd segue a regra dela (por conta)
    if dois:
        canal = next((c for c, n in CANAL_TIPSTER.items() if n == tk), None)
        la = OR.pega_la(t.get("_texto"), canal, {"CocoBet": CP, "1win": A.OP, "Bullsw": A.BP, "CopaWin": A.WP, "BR365": A.RP})
        if la:
            return "repetida", 0, casa, f"essa tip é do seu outro robô, na {la} — não apostei aqui para não dobrar", None
    if no_stop(cli):
        return "limite", 0, casa, f"🛑 você já perdeu R$ {perdeu_hoje(cli):.0f} hoje e pediu para parar em R$ {float(cf['stop']):.0f} (aba Valores)", None
    valor = round(min(u * unidade_de(cf, tk), float(cf["teto"])), 2)
    if t.get("_total_u"):   # 30/12 (Bika, BR365 21:29: a diferença saiu em cada conta, e ele já tinha 10x a original): o total do
        # aporte conta tudo o que já está nessa linha, em todas as contas -> só completa o que faltar, nunca mais que a diferença
        ja = ja_apostado(cli["id"], t["jogo"], t["pick"])
        falta = round(float(t["_total_u"]) * unidade_de(cf, tk) - ja, 2)
        if falta < valor - 0.01:
            valor = falta
            if valor < PECA_MIN:
                return "repetida", 0, casa, f"você já tem R$ {ja:.2f} nessa aposta, o total do aporte (somando as contas) — não apostei mais", None
    if dois and not t.get("aporte"):
        valor, mot = OR.ajustar(t, valor, _chave_linha, CP.config)
        if mot and valor < PECA_MIN:
            return "repetida", 0, casa, f"{mot} — não apostei de novo", None
        if mot:
            t = dict(t, nota=" · ".join(x for x in (t.get("nota"), mot) if x))
    if valor < 1:   # 30/12: nunca vai à casa com valor zero
        return "erro", 0, casa, "o valor da aposta deu R$ 0 (confira a unidade e o máximo por aposta na aba Valores)", None
    # superodd: nunca passa do 🚦 do post em cada conta. Tip comum: o 🚦 só reparte entre as contas de quem tem mais de uma
    vals = valores_contas(cli, casa, valor, _lim_tip(t) if len(contas_de(cli, casa)) > 1 else t.get("_limite") or (t.get("_so") or {}).get("limite"))
    t = dict(t, u=u, _valores=vals, _total_brl=valor,   # _prox: contas livres (lista dividida entre as tarefas da mesma tip)
             _prox=[] if cf.get("contas_modo") == "cheio" else [k for k in rodizio(cli["id"], contas_de(cli, casa)) if k not in vals])
    if vals and (t.get("_promo") or t.get("_so")):
        t = nas_clones(cli, casa, t, tk)
        vals = t["_valores"]
    contas, soma = list(vals), round(sum(vals.values()), 2)
    if soma < 1:
        return "erro", 0, casa, "o valor da aposta deu R$ 0 (confira os limites na aba Valores)", None
    valor = vals[contas[0]]
    if not sem_limite_dia(cli) and ja_hoje(cli["id"]) + soma > float(cf["lim_dia"]):
        return "limite", 0, casa, f"passaria do seu limite do dia (R$ {float(cf['lim_dia']):.0f})", None
    t = dict(t, _contas=contas)
    alt = " (ALT)" if t.get("alt") or t.get("_alt") or casa != cands[0][0] else ""
    nc = f" em {len(contas)} contas ({' + '.join(f'{v:g}' for v in vals.values())})" if len(contas) > 1 else ""
    onde = " + ".join(dict.fromkeys(A.NOME.get(A.base(k), k) for k in contas))   # (superodd: casa + clone)
    return "fila", valor, casa, f"⏳ indo na {onde}{alt}{nc}: R$ {soma:.2f} ({u:g}u) @ {t.get('odd') or '?'}" + (f" · 🚦 limite R$ {_lim_tip(t):g}" if _lim_tip(t) else ""), t


# 30/12 (dono: "se a casa principal deu algum problema, e tiver disponível alguma ALT em casa que o cliente tem registrado, ele
# tenta pegar pela alt e avisa"): só quando é certo que NÃO entrou na principal (nada de "CONFIRA NA CASA"/"pode ter entrado")
_INCERTO = re.compile(r"confira na casa|pode ter entrado|travou|n[aã]o confirmou", re.I)


def justa_do_texto(texto, odd):
    """30/12 (Victor: "não é se cair até 2%, é se ainda tiver na odd justa"): justa escrita na tip da Cúpula ("Odd justa: 1,80",
    "fair @1.77") -> número, ou None. Número que não combina com a odd da tip (maior que ela ou menos de 60%) não vale como justa."""
    m = re.search(r"(?i)\b(?:(?:odd\s+)?justa|fair(?:\s+odd)?)\s*[:@]?\s*@?\s*(\d{1,3}[.,]\d{1,4})\b(?!\s*%)", str(texto or ""))
    try:
        j = float(m.group(1).replace(",", "."))
        return j if 1 < j <= float(odd) and j >= float(odd) * 0.6 else None
    except (AttributeError, TypeError, ValueError):
        return None


def texto_claro(res, odd_tip=None):
    """30/12 (Victor: "não li a odd total, isso tá meio estranho: só coloca a odd caiu"): motivo curto, sem jargão nem nome de erro,
    para o painel e o Telegram (o texto inteiro fica no registro do robô). Só diz que a odd CAIU quando ela está mesmo menor que
    a da tip; quando o robô não leu a odd, diz isso. Avisos de "confira na casa" passam inteiros."""
    r = str(res or "")
    if _INCERTO.search(r):
        return re.sub(r"\s*\((?:\w+(?:Error|Exception))\)", "", r)
    f = lambda v: f"{float(v):.2f}".replace(".", ",")
    nota = (re.match(r"ℹ️ .*? · ", r) or [""])[0]
    m = re.search(r"odd (?:no bilhete |no cupom )?@?(\d+(?:\.\d+)?) abaixo d|odd mudou (?:na hora )?para (\d+(?:\.\d+)?)", r)
    if m:
        v = float(m.group(1) or m.group(2))
        if "abaixo de 1,60" in r:
            return f"{nota}❌ A odd está em {f(v)}, abaixo de 1,60. Não apostei (para aceitar menos, ponha a sua odd mínima dessa casa na aba Filtros)."
        if (mc := re.search(r"abaixo da sua mínima (\d+(?:\.\d+)?)", r)):
            return f"{nota}❌ A odd está em {f(v)}, abaixo da sua mínima ({f(mc.group(1))}). Não apostei."
        if odd_tip and v < float(odd_tip) - 1e-9:
            j = re.search(r"abaixo da justa (\d+(?:\.\d+)?)", r)
            return f"{nota}❌ A odd caiu{' abaixo da justa' if j else ''} (era {f(odd_tip)}, agora {f(v)}{f', justa {f(j.group(1))}' if j else ''}). Não apostei."
        return f"{nota}❌ A casa não confirmou a odd ({f(v)}). Não apostei."
    if re.search(r"n[ãa]o li a odd", r):
        return f"{nota}❌ Não consegui confirmar a odd. Não apostei."
    if re.search(r"^(?:ℹ️ .*? · )?erro abrindo a casa", r):
        if "net::ERR" in r:
            return f"{nota}❌ A página da casa não carregou (site ou proxy fora do ar na hora). Não apostei."
        if "Locator.click: Timeout" in r:   # 31/12: a página tinha aberto
            return f"{nota}❌ A página da casa abriu, mas o botão não respondeu. Não apostei."
        return f"{nota}❌ A página da casa não respondeu. Não apostei."
    if re.search(r"n[ãa]o li o saldo", r):
        return f"{nota}❌ Não consegui ver o seu saldo na casa (se repetir, entre de novo nela na aba Casas). Não apostei."
    return re.sub(r"\s*\((?:\w+(?:Error|Exception))\)", "", r)


def _plano_alt(cli, casa, t, ok, res):
    """principal falhou -> (aid, conta, t, valor) da tentativa na próxima casa da tip (ALT) que o cliente tem; senão None."""
    if ok or not t.get("_cands") or (_INCERTO.search(res or "") and not re.search(r"n[aã]o entrou", res or "", re.I)):
        return None
    tent = set(t.get("_tentadas") or ()) | {A.base(casa)}
    resto = [(c, x) for c, x in t["_cands"] if c not in tent]
    if not resto:
        return None
    st, v, casa2, msg, t2 = decidir(cli, resto, t.get("_tipobj"), t.get("_tipster"))
    contas = (t2 or {}).get("_contas") or [casa2]
    if st != "fila" or len(contas) != 1:
        return None
    nota = f"ALT: a {A.nome(casa)} (casa principal) não deu ({str(res)[:90]}) — fui na {A.nome(casa2)}"
    t2 = dict(t2, _tipster=t.get("_tipster"), _post=t.get("_post"), _cands=t["_cands"], _tipobj=t.get("_tipobj"), _k=t.get("_k"),
              _tentadas=tent, nota=(f"{t2['nota']} · " if t2.get("nota") else "") + nota)
    with db() as c:
        cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                        " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (cli["id"], time.time(), f"{t.get('_k')}~alt{len(tent)}", t.get("_tipster"), contas[0], t2.get("jogo") or "",
                         t2.get("pick") or "", t2.get("odd"), t2.get("u"), v, cli["cfg"]["modo"], "fila", f"↪️ {msg}"))
        aid = cur.lastrowid if cur.rowcount else None
    if not aid:
        return None
    print(f"cliente {cli['id']} ALT: {A.nome(casa)} falhou -> {A.nome(casa2)}", flush=True)
    return aid, contas[0], t2, v


def _proxima_conta(cli, casa, t, ok, res, pedido, feito):
    """30/12 (Victor): mais de uma conta na casa e a tip não fechou o total nesta -> (aid, conta, t, valor) para a próxima conta livre.
    Só em dois casos certos: a casa aceitou menos que o pedido (vai o que falta) ou a aposta com certeza não entrou porque a
    conta está sem saldo ou saiu do login (vai o mesmo valor)."""
    prox = t.get("_prox")
    if not prox:
        return None
    if ok:
        v = round(pedido - feito, 2)
        t2 = {k: x for k, x in t.items() if k not in ("_cands", "_post")}   # (o resto não vai para a ALT nem mexe no 👍)
        nota = f"faltavam R$ {v:.2f}: a {nomec(cli, casa)} só aceitou R$ {feito:.2f}"
    else:
        sem = t.get("_sem_so")
        if sem is not None and not _INCERTO.search(res or "") and re.search(r"superodd não está mais na casa|super odd não encontrada|não achei a seção", res or "", re.I):
            sem.add(A.base(casa))   # 31/12: a superodd não está nessa casa -> só as contas das clones
            t["_muda"] = A.base(casa) != A.base(t.get("_casa_so") or casa)   # (na clone não vale um aviso no Telegram: fica só no painel)
            prox[:] = [k for k in prox if A.base(k) not in sem]
            if not prox:
                return None
        elif _INCERTO.search(res or "") or not re.search(r"💸|não está logad|deslogad|não entrou: .*saldo continuou igual|montei 2 vezes|tentei 2 vezes\)", res or "", re.I):
            return None
        v, t2, nota = pedido, dict(t), f"a {nomec(cli, casa)} não deu ({str(res)[:60]})"
    if v < PECA_MIN:
        return None
    conta = prox.pop(0)
    t2.pop("_valor_feito", None)
    t2["nota"] = nota
    with db() as c:
        r = c.execute("select post, u from apostas where id=?", (t.get("_aid"),)).fetchone()
        cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                        " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (cli["id"], time.time(), f"{str(r[0]).split('~')[0]}~c{t.get('_aid')}", t.get("_tipster"), conta, t.get("jogo") or "",
                         t.get("pick") or "", t.get("odd"), r[1], v, cli["cfg"]["modo"], "fila", f"↪️ indo na {nomec(cli, conta)}: R$ {v:.2f} ({nota})"))
        aid = cur.lastrowid if cur.rowcount else None
    if not aid:
        return None
    print(f"cliente {cli['id']} próxima conta: {A.nome(casa)} -> {A.nome(conta)} R$ {v:.2f}", flush=True)
    return aid, conta, t2, v


CASA_SITE = {"99play": "https://99play.io/sports", "betou": "https://betou.fun/sports", "br365": "https://br365.xyz/sports", "1win": "https://1win.com/pt",
             "thunderpick": "https://thunderpick.io/", "ivibet": "https://ivi-betwins.com/pt", "jogou": "https://jogou.io/esportes/odds",
             "chutedasorte": "https://br-chutedasorte.com/"}


async def _na_mao(cli, casa, t, tk, limite=None):
    """30/12: a casa barrou o login desse cliente -> manda a tip no Telegram dele com o valor na unidade dele e o link."""
    import bot_cli
    import html as H
    u = float(t.get("u") or 0)
    v = min([u * unidade_de(cli["cfg"], tk), float(cli["cfg"]["teto"])] + ([float(limite)] if limite else []))
    link = str(t.get("link") or (t.get("_so") or {}).get("link") or CASA_SITE.get(casa) or "")
    f2 = lambda x: f"{float(x):.2f}".replace(".", ",") if x else "—"
    ls = [f"✋ <b>{A.nome(casa)}</b> · {H.escape(str(TG.TIPSTER.get(tk, tk or 'Cúpula Auto')))}: aposte na mão",
          f"🆚 {H.escape(t.get('jogo') or '')}", f"📌 {H.escape(t.get('pick') or '')}", f"🏷️ {f2(t.get('odd'))} · 💰 R$ {f2(v)}"]
    if link.startswith("https://"):
        ls.append(f'👉 <a href="{H.escape(link, quote=True)}">Abrir na {A.nome(casa)}</a>')
    if t.get("_alerta"):   # 30/12 (Victor): odd acima da máxima do esporte + tip maior que 1u -> só alerta, se o cliente marcou
        ls[0] = f"🔔 <b>{A.nome(casa)}</b> · {H.escape(str(TG.TIPSTER.get(tk, tk or 'Cúpula Auto')))}: odd acima da sua máxima"
        ls.append(f"Vale {f2(u)}u. O robô <b>não apostou</b>: {H.escape(re.sub(r'^🎯 fora do seu filtro nessa casa: | [(]aba Filtros[)]', '', t['_alerta']))}.")
    else:
        ls.append(f"A {A.nome(casa)} não deixou o robô conectar na sua conta, então ele só avisa.")
    await asyncio.to_thread(bot_cli.avisar, cli["id"], "\n".join(ls))


_TAREFAS = set()


def _tarefa(co):
    """30/12 (Bika: apostou e o robô não avisou, "Task was destroyed but it is pending"): o asyncio só guarda referência FRACA da
    tarefa; sem alguém segurando, o Python pode jogá-la fora no meio, depois da aposta e antes do aviso. Aqui ela fica guardada
    até acabar, e erro que ninguém pegou vai para o log."""
    tk = asyncio.create_task(co)
    _TAREFAS.add(tk)

    def fim(x):
        _TAREFAS.discard(x)
        if not x.cancelled() and x.exception():
            print("tarefa do robô caiu:", repr(x.exception())[:200], flush=True)
    tk.add_done_callback(fim)
    return tk


async def _desistir(cli, aid, casa, t, porque):
    """a nova tentativa não vale mais -> fecha a aposta com o motivo, avisa e dá o 👎."""
    import bot_cli
    import html as H
    with db() as c:
        c.execute("update apostas set msg=? where id=? and status='erro'", (f"❌ {t['_erro1']} · não tentei de novo: {porque}"[:400], aid))
    print(f"cliente {cli['id']} {A.nome(casa)}: não tentei de novo a aposta {aid}: {porque}", flush=True)
    await asyncio.to_thread(bot_cli.avisar, cli["id"], f"❌ <b>{nomec(cli, casa)}</b>: não apostei\n🆚 {H.escape(t.get('jogo') or '')}\n📌 {H.escape(t.get('pick') or '')}\n"
                            f"Não tentei de novo: {H.escape(porque)}.")
    if t.get("_post"):
        await _deslike(cli, *str(t["_post"]).rsplit(":", 1))


def _outra_igual(cid, aid, jogo, pick):
    """a linha já foi (ou está indo, ou pode ter entrado) por OUTRA tip? (as contas da mesma tip não contam: cada uma tem a sua parte)"""
    with db() as c:
        eu = c.execute("select post from apostas where id=?", (aid,)).fetchone()
        rs = c.execute("select id, post, jogo, pick, status, modo, msg from apostas where cliente=? and quando>? and id<>?", (cid, time.time() - 2 * 86400, aid)).fetchall()
    raiz = lambda p: str(p or "").split("~")[0]
    return any(_chave_linha(r["jogo"], r["pick"]) == _chave_linha(jogo, pick) and raiz(r["post"]) != raiz(eu and eu["post"])
               and (r["status"] in ("teste", "feita", "fila") or (r["status"] == "erro" and r["modo"] == "real" and VG.duvidosa(r["msg"]))) for r in rs)


def _porque_nao(novo, aid, casa, t, valor):
    """motivo para NÃO tentar de novo, ou None (tudo relido agora: pausa, casa desligada, filtro, limite, jogo, aposta repetida)."""
    if not novo or not MP.ativo(novo) or novo["cfg"].get("pausado"):
        return "o robô está parado"
    if novo["cfg"].get("modo") != "real":
        return "o robô saiu do modo real"
    if casa not in novo["casas_ok"]:
        return "essa casa foi desligada ou pausada"
    ini = t.get("_ini_ts")
    if ini and t["_t1"] < ini <= time.time():
        return "o jogo já começou"
    if not _filtrar(novo["cfg"], [(A.base(casa), t)])[0]:
        return "agora está fora do seu filtro"
    if not t.get("aporte") and _outra_igual(novo["id"], aid, t.get("jogo"), t.get("pick")):
        return "você já tem essa aposta por outra tip"
    if no_stop(novo):
        return "você chegou no seu limite de perda do dia"
    if not sem_limite_dia(novo) and ja_hoje(novo["id"]) + valor > float(novo["cfg"]["lim_dia"]):
        return "passaria do seu limite do dia"
    return None


def _ini_ts(t):
    """hora do jogo (só quando a tip ou a lista das casas traz) -> segundos, ou None."""
    try:
        d = datetime.fromisoformat(str((t.get("_ivi") or {}).get("inicio") or t.get("inicio") or "").replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=BRT)).timestamp()
    except ValueError:
        return None


async def _de_novo(cli, aid, casa, t, valor, espera=None):
    """31/12 (vigia): a aposta com certeza não entrou (parou ANTES do clique). espera = segundos até tentar de novo;
    None = saldo/login: espera até 20 min o cliente resolver no painel."""
    pega = lambda: next((x for x in clientes_ligados(todos=True) if x["id"] == cli["id"]), None)
    if espera is not None:
        await asyncio.sleep(espera)
    else:
        fim = time.time() + VG.ESPERA_CLIENTE
        while True:
            await asyncio.sleep(10)
            novo = await asyncio.to_thread(pega)
            if not novo or time.time() > fim:   # (o cliente já foi avisado quando a casa pausou)
                with db() as c:
                    c.execute("update apostas set msg=? where id=? and status='erro'", (f"❌ {t['_erro1']}"[:400], aid))
                if t.get("_post"):
                    await _deslike(cli, *str(t["_post"]).rsplit(":", 1))
                return
            if casa in novo["casas_ok"]:
                break
    try:   # pegou na mão enquanto isso (deu 👍 no post)?
        if t.get("_post") and await asyncio.wait_for(TG.reagiu(cli["id"], *str(t["_post"]).rsplit(":", 1)), 30):
            return await _desistir(cli, aid, casa, dict(t, _post=None), "você deu 👍 no post, então entendi que pegou na mão")
    except Exception as e:
        print(f"cliente {cli['id']} 👍 antes da nova tentativa:", repr(e)[:120], flush=True)
    if t.pop("_reabrir", None):
        await A.reabrir(cli, casa)
    novo = pega()   # daqui até o status 'fila' não tem espera: nenhuma outra tip entra no meio
    if porque := _porque_nao(novo, aid, casa, t, valor):
        return await _desistir(cli, aid, casa, t, porque)
    with db() as c:
        if not c.execute("update apostas set status='fila', msg='🔁 tentando de novo' where id=? and status='erro'", (aid,)).rowcount:
            return
    print(f"cliente {cli['id']} {A.nome(casa)}: tentando de novo a aposta {aid} ({t['_tent']}ª)", flush=True)
    await _rodar(novo, aid, casa, t, valor)


_AVISO_ESPERA = {}   # (cliente, casa) -> quando avisei que tem tip esperando


async def _tip_espera(cli, aid, lista, tip, tk, extra=None):
    """31/12: a tip chegou com a casa pausada (saiu da conta ou sem saldo). O cliente tem 20 min para resolver no painel; resolveu, a tip
    passa por TODAS as regras de novo (decidir) e vai. lista = [(casa, t)] como no decidir."""
    if cli["cfg"].get("modo") != "real" or not lista:
        return
    import bot_cli
    import html as H
    extra, chegou, t0 = dict(extra or {}), time.time(), lista[0][1]
    casas, post = {c for c, _ in lista}, extra.get("_post")
    minha = next((k for c, _ in lista for k in sorted(set(cli.get("casas_deslogadas") or ()) | set(cli.get("casas_sem_saldo") or ())) if A.base(k) == c), lista[0][0])
    with db() as c:
        antes = c.execute("select msg from apostas where id=?", (aid,)).fetchone()["msg"]
        c.execute("update apostas set msg=? where id=?", (f"{antes} · 🔁 se você resolver em até 20 min, eu pego essa"[:400], aid))

    async def fim(msg):
        with db() as c:
            c.execute("update apostas set msg=? where id=? and status='sem_casa'", (msg[:400], aid))
        if post:
            await _deslike(cli, *str(post).rsplit(":", 1))
    if chegou - _AVISO_ESPERA.get((cli["id"], minha), 0) > VG.ESPERA_CLIENTE:   # várias tips na mesma pausa = um aviso
        _AVISO_ESPERA[(cli["id"], minha)] = chegou
        await asyncio.to_thread(bot_cli.avisar, cli["id"], f"⏳ <b>Chegou tip na {nomec(cli, minha)}</b>\n🆚 {H.escape(t0.get('jogo') or '')}\n📌 {H.escape(t0.get('pick') or '')}\n"
                                f"Ela está pausada ({'sem saldo' if str(antes).startswith('💸') else 'saiu da conta'}). Se você resolver no painel em até 20 min, eu pego essa e as outras que chegarem. "
                                "Se for pegar na mão, dê 👍 no post para eu não repetir.")
    while True:
        await asyncio.sleep(10)
        novo = await asyncio.to_thread(lambda: next((x for x in clientes_ligados(todos=True) if x["id"] == cli["id"]), None))
        if not novo or time.time() - chegou > VG.ESPERA_CLIENTE:
            return await fim(antes)
        if casas & {A.base(k) for k in novo["casas_ok"]}:
            break
    try:
        if post and await asyncio.wait_for(TG.reagiu(cli["id"], *str(post).rsplit(":", 1)), 30):
            post = None
            return await fim("você deu 👍 no post, então entendi que pegou na mão")
    except Exception as e:
        print(f"cliente {cli['id']} 👍 antes da tip que esperava:", repr(e)[:120], flush=True)
    novo = next((x for x in clientes_ligados(todos=True) if x["id"] == cli["id"]), None)
    ini = _ini_ts(t0)
    if not novo or (ini and chegou < ini <= time.time()):
        return await fim(f"{antes} · quando você resolveu, o jogo já tinha começado")
    # daqui até gravar 'fila' não tem espera: nenhuma outra tip entra no meio
    st, valor, casa, msg, t = decidir(novo, lista, tip, tk)
    if st != "fila":
        return await fim(f"{antes} · tentei depois: {msg}")
    idas, extra = _poe_na_fila(novo, aid, t, valor, f"🔁 {msg}", msg, extra)
    print(f"cliente {cli['id']} tip que esperava a casa ({aid}): {msg}", flush=True)
    _tarefa(_avisa_falta(novo, t))
    for n, (i, conta, v) in enumerate(idas):
        _tarefa(_rodar(novo, i, conta, dict(t, _tipster=tk, _t1=chegou, **dict(extra, _post=post if not n else None)), v))


def _poe_na_fila(novo, aid, t, valor, msg1, msg, extra, agora=False):
    """tip que já tinha linha no painel (esperava a casa, ou chegou com o robô pausado) vai agora -> ([(aid, conta, valor)], extra).
    agora=True: a linha passa a contar no dia de hoje (limite do dia)."""
    contas, idas = t["_contas"], []
    if len(contas) > 1:
        extra = {k: v for k, v in extra.items() if k not in ("_cands", "_tipobj", "_k")}
    with db() as c:
        r = c.execute("select * from apostas where id=?", (aid,)).fetchone()
        for n, conta in enumerate(contas):
            v = t["_valores"].get(conta, valor)
            if not n:
                c.execute("update apostas set status='fila', casa=?, valor=?, u=?, msg=?, quando=?, modo=? where id=?",
                          (conta, v, t.get("u"), msg1, time.time() if agora else r["quando"], novo["cfg"]["modo"], aid))
                idas.append((aid, conta, v))
            else:
                cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                                " values(?,?,?,?,?,?,?,?,?,?,?,?,?)", (novo["id"], time.time(), f"{r['post']}~{n + 1}", r["tipster"], conta, r["jogo"], r["pick"],
                                                                       r["odd"], t.get("u"), v, novo["cfg"]["modo"], "fila", msg))
                if cur.rowcount:
                    idas.append((cur.lastrowid, conta, v))
    return idas, extra


# ------------------------------------------------------------------ 01/01 (Victor): tips que chegaram com o robô pausado (perdidas.py)
def _guarda_perdida(cli, aid, st, lista, **d):
    """o cliente pausou e a tip chegou: guarda para quando ele voltar. lista = [(casa, t)]; nos grupos vai o texto do post (lê de novo)."""
    if st != "parado" or not aid or not lista or not cli["cfg"].get("pausado") or PD.modo(cli["cfg"]) == "nao" or not MP.ativo(cli):
        return
    try:
        with db() as c:
            PD.guardar(c, aid, cli["id"], d if d.get("texto") else dict(d, lista=lista), d.get("quando"))
    except Exception as e:
        print(f"cliente {cli['id']} guardar tip da pausa {aid}:", repr(e)[:150], flush=True)


def _hora_na_lista(jogo):
    """superodd/tópico não traz a hora do jogo -> a da lista do AutoTracker, ou None (não chuta)."""
    try:
        import ev_autotracker as EVA
        for i in ([] if " / " in str(jogo) else json.loads(EV_LISTA.read_text(encoding="utf-8")).get("itens") or []):
            if i.get("inicio") and EVA.mesmo_jogo(i.get("jogo"), jogo):
                return _ini_ts({"inicio": i["inicio"]})
    except Exception as e:
        print("hora do jogo:", repr(e)[:120], flush=True)
    return None


async def _abre_perdida(r, cf):
    """linha da tabela -> {aid, quando, lista, tip, tk, ini, extra, ref}; lista vazia = não leio mais."""
    d = json.loads(r["dados"])
    tx, tip, k = d.get("texto"), None, d.get("k")
    if tx:
        lista, tip = A.candidatos(tx)[0], ler_tip(tx)
        for c, t in lista:
            t.update(_texto=tx, _esp=FI.esportes_do_post(tx), _lim=FI.limite_do_post(tx))
            if t.get("_promo") and clones(c):
                await A.ver_clones(c, clones(c), t)
        ini = PD.hora_do_post(tx, r["quando"])
    else:
        lista = [(c, t) for c, t in d.get("lista") or []]
        ini = _ini_ts(lista[0][1]) if lista else None
    if lista and not ini:
        ini = _hora_na_lista(lista[0][1].get("jogo"))
    q = PD.queda(cf)
    for _, t in lista:
        t.update(_queda=q, _ini_ts=ini)
        if t.get("_ivi"):   # Ivibet com odd menor que a da tip: o valor foi calculado para aquela odd -> só se ela não caiu
            t["_odd_min"] = float(t["odd"]) if t.get("_menor") else max(float(t["_odd_min"]), float(t["odd"]) * (1 - q / 100))
    return {"aid": r["aid"], "quando": r["quando"], "lista": lista, "tip": tip, "tk": d.get("tk"), "ini": ini, "ref": d.get("ref"), "post": d.get("post"),
            "extra": {"_cands": lista, "_tipobj": tip, "_k": k} if tx else {}}


async def _separa_perdidas(cli, rs):
    """as tips guardadas -> (as que dá para pegar agora, {motivo: quantas ficaram de fora}). Não grava nem aposta nada."""
    bons, fora, vistas, soma = [], {}, set(), 0.0
    for r in rs:
        p = await _abre_perdida(r, cli["cfg"])
        if not p["lista"]:
            continue
        t0 = p["lista"][0][1]
        kl = _chave_linha(t0.get("jogo"), t0.get("pick"))
        if kl in vistas:
            if not t0.get("aporte"):
                continue   # a mesma tip em outro grupo
            for _, t in p["lista"]:
                t["_ref_ok"] = True   # a original está nesta lista: o aporte é só a diferença
        st, valor, casa, msg, t = decidir(cli, p["lista"], p["tip"], p["tk"])
        mot = None
        if st == "fila":
            mot = PD.porque_nao(p["quando"], p["ini"])
            valor = round(sum(t["_valores"].values()), 2)
            if not mot and not sem_limite_dia(cli) and ja_hoje(cli["id"]) + soma + valor > float(cli["cfg"]["lim_dia"]):
                mot = "limite"
            if not mot and soma + valor > PD.TETO_U * float(cli["cfg"]["unidade"]) + 0.01:
                mot = "teto"
        elif st == "limite":
            mot = "limite"
        elif str(msg).startswith(("💸", "🔑")):
            mot = "casa"
        else:
            continue   # casa que ele não tem, filtro dele, repetida: não pegaria de qualquer jeito
        if mot:
            fora[mot] = fora.get(mot, 0) + 1
            continue
        vistas.add(kl)
        soma += valor
        bons.append(dict(p, jogo=t.get("jogo") or "", pick=t.get("pick") or "", casa=A.nome(A.base(casa)), odd=t.get("odd"), valor=valor))
    return bons, fora


_VARRENDO = set()


async def volta_perdidas():
    """o cliente voltou da pausa e tem tip guardada -> manda a lista (ou já pega, se ele escolheu assim); tocou em Pegar -> vai."""
    with db() as c:
        c.execute("delete from perdidas where quando<?", (time.time() - 3 * 86400,))
        rs = [dict(r) for r in c.execute("select * from perdidas where estado in ('espera','ir') order by quando")]
    if not rs:
        return
    import bot_cli
    CL = {x["id"]: x for x in clientes_ligados(todos=True)}
    for cid in dict.fromkeys(r["cliente"] for r in rs):
        cli = CL.get(cid)
        if not cli or cli["cfg"].get("pausado") or cid in _VARRENDO:
            continue
        meus = [r for r in rs if r["cliente"] == cid]
        if any(r["estado"] == "ir" for r in meus):
            _VARRENDO.add(cid)
            _tarefa(_varrer(cid)).add_done_callback(lambda _, cid=cid: _VARRENDO.discard(cid))
            continue
        modo = PD.modo(cli["cfg"])
        bons, fora = await _separa_perdidas(cli, meus) if modo != "nao" else ([], {})
        lote, ids = int(time.time() * 1000), {b["aid"] for b in bons}
        with db() as c:
            for r in meus:
                c.execute("update perdidas set estado=?, lote=?, ok=? where aid=? and estado='espera'",
                          (("ir" if modo == "sozinho" else "perguntou") if r["aid"] in ids else "fora", lote, time.time(), r["aid"]))
        print(f"cliente {cid} voltou da pausa: {len(meus)} tip(s) guardada(s), {len(bons)} dá para pegar, fora {fora} ({modo})", flush=True)
        if bons:
            bts = [] if modo == "sozinho" else [[{"text": f"✅ Pegar {'essa' if len(bons) == 1 else f'as {len(bons)}'}", "callback_data": f"g:s:{lote}"},
                                                 {"text": "Deixar passar", "callback_data": f"g:n:{lote}"}]]
            await asyncio.to_thread(bot_cli.avisar, cid, PD.texto_lista(bons, fora, cli["cfg"]), False, None, bts)
        elif fora:
            await asyncio.to_thread(bot_cli.avisar, cid, "🔎 Olhei as tips que chegaram na pausa: nenhuma dá mais para pegar. " + PD.texto_fora(fora), True)


async def _varrer(cid):
    """pega as tips que o cliente confirmou, uma de cada vez (as tips novas passam no meio), conferindo TUDO de novo em cada uma."""
    import bot_cli
    import html as H
    puladas = []
    while True:
        with db() as c:
            r = c.execute("select * from perdidas where cliente=? and estado='ir' order by quando limit 1", (cid,)).fetchone()
        if not r:
            break
        r = dict(r)
        pega = lambda: next((x for x in clientes_ligados(todos=True) if x["id"] == cid), None)
        cli = pega()
        if not cli or cli["cfg"].get("pausado"):   # pausou de novo no meio: fica guardada
            with db() as c:
                c.execute("update perdidas set estado='espera' where cliente=? and estado='ir'", (cid,))
            break
        mot, p = None, {}
        if time.time() - float(r["ok"] or 0) > PD.VALE_OK:
            mot = "passou muito tempo desde o seu ok"
        else:
            try:
                p = await _abre_perdida(r, cli["cfg"])
                t0 = p["lista"][0][1]
                post = p["post"]
                if post and await asyncio.wait_for(TG.reagiu(cid, *str(post).rsplit(":", 1)), 30):
                    mot = "você deu 👍 no post, então entendi que pegou na mão"
                elif p["ref"] and t0.get("aporte"):
                    ok_ref = tem_post(cid, p["ref"]) or await asyncio.wait_for(TG.reagiu(cid, *str(p["ref"]).rsplit(":", 1)), 30)
                    for _, t in p["lista"]:
                        t["_ref_ok"] = ok_ref
            except Exception as e:   # sem conseguir olhar o 👍, a tip pode já estar pega na mão
                print(f"cliente {cid} tip da pausa {r['aid']}:", repr(e)[:150], flush=True)
                mot = "não consegui conferir se você já tinha pegado na mão"
        cli = pega()   # daqui até gravar 'fila' não tem espera: nenhuma outra tip entra no meio
        if not mot and (not cli or cli["cfg"].get("pausado")):
            continue
        if not mot and (pq := PD.porque_nao(p["quando"], p["ini"])):
            mot = {"comecou": "o jogo já começou", "velha": "a tip ficou velha"}.get(pq, "não sei a hora do jogo")
        if not mot:
            st, valor, casa, msg, t = decidir(cli, p["lista"], p["tip"], p["tk"])
            mot = None if st == "fila" else msg
            if not mot and _ja_no_track(cli, casa, dict(t, _t1=p["quando"]), t.get("odd"), round(sum(t["_valores"].values()), 2)):
                mot = "essa já está no seu Track"
        with db() as c:   # sai da lista ANTES de apostar: reinício no meio nunca aposta de novo
            foi = c.execute("update perdidas set estado=? where aid=? and estado='ir'", ("nao" if mot else "feito", r["aid"])).rowcount
            ap = c.execute("select jogo, pick, status from apostas where id=?", (r["aid"],)).fetchone()
            if mot and ap:
                c.execute("update apostas set msg=? where id=? and status='parado'", (f"chegou com o robô pausado · na volta não peguei: {mot}"[:400], r["aid"]))
        if not foi or not ap or ap["status"] != "parado":
            continue
        if mot:
            puladas.append((ap["jogo"], ap["pick"], mot))
            continue
        idas, extra = _poe_na_fila(cli, r["aid"], t, valor, f"🔎 chegou na pausa · {msg}", msg, p["extra"], agora=True)
        print(f"cliente {cid} tip da pausa ({r['aid']}): {msg}", flush=True)
        _tarefa(_avisa_falta(cli, t))
        await asyncio.gather(*[_tarefa(_rodar(cli, i, conta, dict(t, _tipster=p["tk"], **dict(extra, _post=p["post"] if not n else None)), v))
                               for n, (i, conta, v) in enumerate(idas)], return_exceptions=True)
    if puladas:
        ls = [f"• <b>{H.escape(j or '')}</b> · {H.escape(k or '')}: {H.escape(m)}" for j, k, m in puladas[:12]]
        await asyncio.to_thread(bot_cli.avisar, cid, "🔎 Da lista da pausa, não peguei:\n" + "\n".join(ls), True)


_SALDO_ZERO = {}   # (cliente, casa) -> quando a conferência leu 0,00 numa conta que tinha dinheiro


async def _sessao_uma():
    """31/12: confere UMA conta (a que está há mais tempo sem prova de que continua logada). -> o que viu, ou None se não era hora."""
    agora, fila = time.time(), []
    if any(n.get("ocupado") for n in A.NAV.values()):
        return None
    with db() as c:
        cs = {(r["cliente"], r["casa"]): dict(r) for r in c.execute("select * from casas")}
        if c.execute("select 1 from apostas where status='fila' limit 1").fetchone():
            return None
    for cli in clientes_ligados(todos=True):
        if cli["cfg"].get("modo") != "real" or cli["cfg"].get("pausado") or not MP.ativo(cli):
            continue
        for casa in cli["casas_ok"]:
            r = cs.get((cli["id"], casa)) or {}
            if A.base(casa) not in SE.URL:
                continue
            # saldo lido numa aposta ou login feito no painel também provam que está logada
            t = max(float(r.get(k) or 0) for k in (("sessao_t",) if r.get("deslogada") else ("sessao_t", "saldo_t", "quando")))
            # 02/01 (Victor: casa sem saldo no painel): acabou de conectar, apostou sem ler o saldo ou depositou -> lê já, uma vez
            if float(r.get("sessao_t") or 0) < max(float(r.get("saldo_ver") or 0), 0 if r.get("saldo_t") else float(r.get("quando") or 0)):
                t = 0
            if agora - t > SE.A_CADA * (1 + (cli["id"] * 7 + sum(map(ord, casa))) % 30 / 100):
                fila.append((t, casa, cli))
    if not fila:
        return None
    _, casa, cli = min(fila, key=lambda x: x[0])
    abertos = set(A.NAV)
    viu, det = await SE.conferir(A, cli, casa)
    sd = A.saldo_de(cli["id"], casa) if viu == "logada" else None
    sd = sd if sd and sd[2] >= agora else None
    if abertos - set(A.NAV):   # no limite de navegadores, a conferência fechou um aquecido: reabre já (a próxima tip não espera o Chrome)
        _tarefa(A.aquecer(clientes_ligados(todos=True)))
    if viu == "ocupada":
        return viu
    with db() as c:
        c.execute("update casas set sessao=?, sessao_t=? where cliente=? and casa=?", (f"{viu} {det}".strip(), time.time(), cli["id"], casa))
        if viu == "logada":
            c.execute("update casas set deslogada=0, sessao_ok=? where cliente=? and casa=?", (time.time(), cli["id"], casa))
        r = cs.get((cli["id"], casa)) or {}
        if sd and not sd[0] and float(r.get("saldo") or 0) and agora - _SALDO_ZERO.pop((cli["id"], casa), 0) > 3600:
            # tinha dinheiro e agora leu 0,00: pode ser a casa ainda carregando (1win, 01/01) -> só vale se a próxima leitura repetir
            _SALDO_ZERO[(cli["id"], casa)] = agora
            c.execute("update casas set saldo_ver=? where cliente=? and casa=?", (time.time() + 1, cli["id"], casa))
        elif sd:
            c.execute("update casas set saldo=?, saldo_moeda=?, saldo_t=? where cliente=? and casa=?", (sd[0], sd[1], sd[2], cli["id"], casa))
        # só acredito em "deslogada" na casa em que essa conferência já reconheceu alguma conta logada (a de qualquer cliente):
        # casa que mude a página não pode pausar a conta de quem está dentro
        provada = any(r["sessao_ok"] and A.base(r["casa"]) == A.base(casa) for r in c.execute("select casa, sessao_ok from casas"))
        antes = (cs.get((cli["id"], casa)) or {}).get("quando")
        mudou = c.execute("select quando from casas where cliente=? and casa=?", (cli["id"], casa)).fetchone()["quando"] != antes   # entrou pelo painel agora
    if viu != "logada" or det:
        print(f"sessão: cliente {cli['id']} {casa}: {viu} {det}", flush=True)
    if viu == "deslogada" and provada and not mudou:
        try:   # tem login salvo: entra sozinho, e o cliente nem precisa saber
            if LC.pode(cli["id"], casa) and (await A.entrar_agora(cli, casa))[0]:
                return "entrou"
        except Exception as e:   # (nunca o texto do erro: pode ter o que foi digitado)
            print(f"sessão: login {casa} do cliente {cli['id']}: {type(e).__name__}", flush=True)
        r = next((x for x in clientes_ligados(todos=True) if x["id"] == cli["id"]), None)
        if r and casa in r["casas_ok"]:
            await _deslogou(cli, casa, "Percebi na conferência, antes de chegar uma tip.")
    return viu


async def _laco_sessao():
    await asyncio.sleep(120)
    while True:
        try:
            await _sessao_uma()
        except Exception as e:
            print("laço sessão:", repr(e)[:150], flush=True)
        await asyncio.sleep(30)


async def _rodar(cli, aid, casa, t, valor):
    real = cli["cfg"]["modo"] == "real"
    t = {k: v for k, v in t.items() if k != "_valor_feito"}   # cópia: cada conta/ALT anota o próprio valor
    t["_aid"], pedido = aid, valor
    t.setdefault("_t1", time.time())
    if "_ini_ts" not in t:
        t["_ini_ts"] = _ini_ts(t)
    t0 = time.time()
    A.CLIQUE.set(marca := {"c": False})   # 31/12 (vigia): vira True logo antes do clique em apostar
    t["_min_cli"] = FI.odd_min(cli["cfg"], A.base(casa), t.get("_esp"), t.get("jogo") or "", (t.get("_so") or {}).get("liga") or "")   # da casa desta ida (na ALT, a dela)
    try:
        if t.get("_so"):   # 30/12: superodd da Cúpula
            so = {k: v for k, v in t["_so"].items() if k != "_valor_feito"}
            ok, res, odd, _ = await A.executar_so(cli, casa, so, valor, real)
            t["_valor_feito"] = so.get("_valor_feito")   # 31/12: a casa aceitou só uma parte
        elif t.get("_ivi"):   # 30/12: tip da Stake que a Ivibet paga igual ou mais
            ok, res, odd, _ = await A.executar_ivi(cli, casa, t["_ivi"], valor, real, float(t["_odd_min"]))
        else:
            ok, res, odd, _ = await A.executar(cli, casa, t, valor, real)
    except Exception as e:
        print(f"cliente {cli['id']} {A.nome(casa)}: erro {'DEPOIS' if marca['c'] else 'antes'} do clique: {e!r}"[:400], flush=True)
        ok, res, odd = False, VG.CAIU if real and marca["c"] else f"erro abrindo a casa: {e!r}"[:200], None
    if real and not ok and marca["c"] and (res == VG.CAIU or res.startswith("travou no bilhete")):
        # 31/12 (Victor: "sempre que recarregar ele tem que tentar de novo"): entra de novo e olha o saldo. Entrou = feita; com certeza não
        # entrou = conta como erro antes do clique (o vigia tenta de novo, com todas as conferências); na dúvida, continua "CONFIRA NA CASA"
        foi = await A.conferir_erro(cli, casa, t.get("_valor_feito") or valor, t0)
        if foi:
            ok, res = True, "✅ entrou (a página caiu na hora, abri a casa de novo e conferi pelo saldo)"
        elif foi is False:
            marca["c"] = False
            res = "a página da casa caiu 2 vezes e a aposta não entrou (o saldo não mudou)" if t.get("_recarregou") else "erro abrindo a casa: a página caiu e a aposta não entrou (o saldo não mudou)"
            t["_recarregou"] = True   # só uma ida a mais por esse motivo
    if not ok and real and not marca["c"] and saldo_estranho(cli, casa, valor, res):
        res = "não li o saldo direito (a casa mostrou menos do que você tinha) — não apostei"
    cru, tp = res, None if ok else VG.tipo(res, marca["c"])
    st = ("feita" if real else "teste") if ok else "erro"
    # 30/12: a casa limitou o valor (Thunderpick, Bota Ficha) -> painel, Track, saldo e aviso com o valor apostado, não o da tip
    if t.get("_valor_feito") and t["_valor_feito"] < valor and (ok or _INCERTO.search(res or "")):
        valor = t["_valor_feito"]
        with db() as c:
            c.execute("update apostas set valor=? where id=?", (valor, aid))
    if t.get("nota"):
        res = f"ℹ️ {t['nota']} · " + res
    with db() as c:
        c.execute("update apostas set status=?, msg=?, odd=coalesce(?, odd) where id=?", (st, (res if ok else texto_claro(res, t.get("odd")))[:400], odd, aid))
    print(f"cliente {cli['id']} {A.nome(casa)}: {res[:300]}", flush=True)
    alt_task = resto_task = None
    try:
        if ok:
            resto_task = _proxima_conta(cli, casa, t, ok, res, pedido, valor)
        else:
            alt_task = _proxima_conta(cli, casa, t, ok, res, pedido, 0) or _plano_alt(cli, casa, t, ok, res)
    except Exception as e:
        print(f"cliente {cli['id']} ALT:", repr(e)[:150], flush=True)
    novo_em = depois = None   # 31/12 (vigia): nova tentativa, só quando parou ANTES do clique e não vai para outra casa/conta
    if not ok and real and not alt_task:
        t["_tent"] = int(t.get("_tent") or 0)
        t["_erro1"] = re.sub(r"^(?:ℹ️ .*? · )?❌ ", "", texto_claro(cru, t.get("odd")))
        novo_em = VG.espera(cru, marca["c"], t["_tent"])
        depois = tp == "cliente" and not marca["c"] and not t.get("_esperou")
        if novo_em or depois:
            recado = f"🔁 tento de novo em {novo_em} s" if novo_em else "🔁 se você resolver em até 20 min, eu tento essa de novo"
            with db() as c:
                c.execute("update apostas set msg=? where id=?", (f"❌ {t['_erro1']} · {recado}"[:400], aid))
        elif t["_tent"]:
            with db() as c:
                c.execute("update apostas set msg=? where id=?", (f"❌ {t['_erro1']} (tentei {t['_tent'] + 1} vezes)"[:400], aid))
    if not ok and tp in ("defeito", "passageiro", "duvida") and not novo_em:
        try:
            arq = await A.foto(cli, casa, VG.FOTOS / f"{aid}.jpg")
            with db() as c:
                VG.anotar(c, casa, cru, t.get("jogo") or "", t.get("pick") or "", aid, arq)
        except Exception as e:
            print("vigia anotar:", repr(e)[:150], flush=True)
    sx = await saldo_depois(cli, casa, ok, real, valor, res, t0)
    if ok and real:
        if t.get("_ivi"):
            mt, ap = (t["_ivi"].get("aposta_top") or ""), (t["_ivi"].get("aposta_sel") or "")
        else:
            mt, ap = _top_sel("tip", t.get("pick"))
        track_planilhar(cli, aid, casa, t.get("jogo") or "", mt, ap, odd or t.get("odd"), valor,
                        (t.get("_ivi") or {}).get("inicio") or t.get("inicio"), TG.TIPSTER.get(t.get("_tipster"), t.get("_tipster") or "Cúpula Auto"))
    # 31/12 (Victor): em dúvida -> o aviso já diz que o robô está conferindo; o resultado vem respondendo esse aviso
    duvida = _duvidosa(ok, real, res)
    sd_antes = A.saldo_de(cli["id"], casa) if duvida else None
    if sd_antes and sd_antes[2] < t0:   # saldo de outra hora não prova nada
        sd_antes = None
    if duvida:
        with db() as c:
            c.execute("update apostas set msg='⏳ estou conferindo na casa se entrou · ' || msg where id=?", (aid,))
        try:   # já guarda: se o aviso demorar e o robô reiniciar, a conferência não se perde
            _conferir_guarda(cli, aid, casa, t, valor, odd, None, sd_antes)
        except Exception as e:
            print("guardar conferência:", repr(e)[:150], flush=True)
    mid_aviso = None
    # 30/12 (Bika: "pegou e não avisou"): o aviso sai ANTES do 👍 (o Telegram do cliente pode demorar ou cair)
    try:   # 29/12: aviso no @Cupulauto_bot do cliente
        import bot_cli
        import html as H
        f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
        cab = ("✅" if ok and real else "🧪" if ok else "⏳" if duvida else "❌") + f" <b>{nomec(cli, casa)}</b> · {TG.TIPSTER.get(t.get('_tipster'), t.get('_tipster') or '')}"
        mid_aviso = None if t.get("_muda") or (novo_em and t["_tent"]) else await asyncio.to_thread(bot_cli.avisar, cli["id"], "\n".join([cab, f"🆚 {H.escape(t.get('jogo') or '')}", f"📌 {H.escape(t.get('pick') or '')}",
                                f"🏷️ {f2(odd or t.get('odd'))} · 💰 R$ {f2(valor)}" + (f" · 🚦 limite R$ {f2(_lim_tip(t))}" if _lim_tip(t) else ""),
                                TXT_CONFERINDO if duvida else
                                H.escape(res if ok else texto_claro(res, t.get("odd")))] + ([sx] if sx else []) +
                                ([f"↪️ Vou tentar na <b>{nomec(cli, alt_task[1])}</b>"] if alt_task else []) +
                                ([f"↪️ Faltam R$ {f2(resto_task[3])}: vou pôr na <b>{nomec(cli, resto_task[1])}</b>"] if resto_task else []) +
                                ([f"🔁 Vou tentar de novo em {novo_em} s. Não aposte essa na mão agora, para não dobrar."] if novo_em else []) +
                                (["🔁 Se você resolver em até 20 min, eu tento essa de novo sozinho. Se for pegar na mão, dê 👍 no post para eu não repetir."] if depois else []) +
                                ([f"✔️ Entrou na {t['_tent'] + 1}ª tentativa."] if ok and t.get("_tent") else []) +
                                ([f"Tentei {t['_tent'] + 1} vezes."] if not ok and t.get("_tent") and not novo_em and not depois else [])))
    except Exception as e:
        print("aviso bot:", repr(e)[:120], flush=True)
    if duvida:   # (mesmo que o aviso não saia)
        try:
            _conferir_guarda(cli, aid, casa, t, valor, odd, mid_aviso, sd_antes)
        except Exception as e:
            print("guardar conferência:", repr(e)[:150], flush=True)
        _tarefa(_conferir_depois(cli, aid, casa, t, valor, odd, mid_aviso, sd_antes, pedido))
    if alt_task or resto_task:
        _tarefa(_rodar(cli, *(alt_task or resto_task)))
    if novo_em:
        _tarefa(_de_novo(cli, aid, casa, dict(t, _tent=t["_tent"] + 1, _reabrir=cru.startswith("erro abrindo")), pedido, novo_em))
    elif depois:
        _tarefa(_de_novo(cli, aid, casa, dict(t, _tent=t["_tent"] + 1, _esperou=True), pedido))
    # 29/12 (dono): 👍 automático pela conta do cliente no post da tip, igual ao do dono; 30/12 (dono: "quando você NÃO PEGAR A
    # APOSTA, precisa dar deslike na bet"): não entrou no real -> 👎 no post
    if real and t.get("_post") and not alt_task and not novo_em and not depois and not duvida:   # (indo para a ALT: o 👍/👎 fica para o resultado da ALT)
        emo = "👍" if ok else "👎"
        try:
            canal, mid = str(t["_post"]).rsplit(":", 1)
            await asyncio.wait_for(TG.curtir(cli["id"], canal, mid, emo), 180)
        except Exception as e:
            print(f"cliente {cli['id']} {emo}:", repr(e)[:150], flush=True)
            with db() as c:
                c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)", (time.time(), cli["id"], f"não consegui dar o {emo} no post da tip ({e!r})"[:200]))


TXT_CONFERINDO = "A casa não respondeu na hora. Estou conferindo na sua conta e te aviso em alguns minutos se entrou. Não aposte essa na mão agora, para não dobrar."
CONFERE_EM = (15, 60, 150, 300)   # s depois do aviso; a última é a que decide "não deu para saber"
_GUARDA_T = ("jogo", "pick", "odd", "inicio", "_post", "_tipster", "_ivi", "_tpg", "_jg_antes", "_ch_antes", "_t1")


def _duvidosa(ok, real, res):
    return real and not ok and bool(_INCERTO.search(res or "")) and not re.search(r"n[aã]o entrou", res or "", re.I)


def _conferir_guarda(cli, aid, casa, t, valor, odd, mid_aviso, sd):
    """31/12: a conferência fica no banco -> se o robô reiniciar no meio, ele continua ao ligar."""
    d = {"t": {k: t.get(k) for k in _GUARDA_T}, "valor": valor, "odd": odd, "mid": mid_aviso, "sd": sd}
    with db() as c:
        c.execute("insert or replace into conferindo(aid, cliente, casa, dados, quando) values(?,?,?,?,?)",
                  (aid, cli["id"], casa, json.dumps(d, ensure_ascii=False, default=str), time.time()))


def _conferir_retoma():
    with db() as c:
        rs = [dict(r) for r in c.execute("select * from conferindo")]
    cs = {x["id"]: x for x in clientes_ligados(todos=True)} if rs else {}
    for r in rs:
        if r["cliente"] not in cs:   # cliente desligado: a linha continua "confira na casa" no painel
            with db() as c:
                c.execute("delete from conferindo where aid=?", (r["aid"],))
            continue
        d = json.loads(r["dados"])
        print(f"cliente {r['cliente']} {r['casa']}: continuo a conferir a aposta {r['aid']} depois de reiniciar", flush=True)
        _tarefa(_conferir_depois(cs[r["cliente"]], r["aid"], r["casa"], d["t"], d["valor"], d["odd"], d["mid"], d["sd"]))


REPETE = ("thunderpick", "1win")   # 01/01 (Victor: "quando a casa tira o bilhete, ele pega de novo")


async def _conferir_depois(cli, aid, casa, t, valor, odd, mid_aviso, sd=None, pedido=None):
    """30/12 (dono): aposta em dúvida -> o robô olha na casa. 31/12 (Victor: "qdo for dnv, da vc o ok e avisa o cliente"): confere sozinho,
    em todas as casas que dão para ler, e responde o aviso com o resultado: entrou (marca feita, Track, 👍), não entrou (👎), e só pede para o
    cliente conferir quando não deu mesmo para saber. 01/01 (Victor): na Thunderpick e na 1win, com certeza de que NÃO entrou (2 conferências),
    monta o bilhete e tenta mais uma vez só. pedido = o valor da tip (None = o robô reiniciou no meio: não repete)."""
    import html as H
    import bot_cli
    r, nao = None, 0
    for espera in CONFERE_EM:
        await asyncio.sleep(espera)
        try:
            with db() as c:   # o saldo só prova alguma coisa se nenhuma outra aposta passou por essa conta depois
                outra = c.execute("select 1 from apostas where cliente=? and casa=? and id<>? and modo='real' and quando>?", (cli["id"], casa, aid, (sd or [0, "", 0])[2])).fetchone()
            r = await A.conferir_depois(cli, casa, t, valor, sd, not outra)
        except Exception as e:
            print(f"cliente {cli['id']} conferir {casa}:", repr(e)[:150], flush=True)
            r = None
        if r:
            break
        nao = nao + 1 if r is False else 0
        if nao >= 2:   # duas leituras seguidas, com mais de 1 min entre elas
            break
    r = True if r else False if nao >= 2 else None
    planilhou = _ja_no_track(cli, casa, t, odd or t.get("odd"), valor)
    if r is False and planilhou:   # 01/01: a casa diz que não e o print diz que sim -> não dá para saber (e não repete)
        r, planilhou = None, False
    if r is None and planilhou:   # 31/12 (Bika, San Jose Barracuda: ele mandou o print 4 min depois): o print da aposta é a prova que faltava
        r = True
    repete = r is False and bool(pedido) and A.base(casa) in REPETE and not t.get("_repetiu")
    with db() as c:
        c.execute("delete from conferindo where aid=?", (aid,))
        ap = c.execute("select status, msg from apostas where id=?", (aid,)).fetchone()
        if ap and ap["status"] == "feita":   # alguém já marcou: não põe no Track nem avisa de novo
            return
        velha = re.sub(r"^⏳ .*? · ", "", (ap["msg"] if ap else "") or "")
        if r:
            c.execute("update apostas set status='feita', msg=? where id=?", (f"✅ entrou (conferi na {A.nome(casa)})", aid))
        elif r is False:
            c.execute("update apostas set msg=? where id=?", (f"❌ não entrou: conferi na {A.nome(casa)} e nada foi apostado" + (" · 🔁 tento de novo agora" if repete else ""), aid))
        else:
            c.execute("update apostas set msg=? where id=?", (velha, aid))
    print(f"cliente {cli['id']} {A.nome(casa)}: conferi a aposta {aid} — {'ENTROU' if r else 'NÃO entrou' if r is False else 'não deu para saber'}", flush=True)
    if r and planilhou:
        print(f"cliente {cli['id']} Track: a aposta {aid} já estava lá pelo print", flush=True)
    elif r:
        if t.get("_ivi"):
            mt, sl = (t["_ivi"].get("aposta_top") or ""), (t["_ivi"].get("aposta_sel") or "")
        else:
            mt, sl = _top_sel("tip", t.get("pick"))
        track_planilhar(cli, aid, casa, t.get("jogo") or "", mt, sl, odd or t.get("odd"), valor, (t.get("_ivi") or {}).get("inicio") or t.get("inicio"),
                        TG.TIPSTER.get(t.get("_tipster"), t.get("_tipster") or "Cúpula Auto"))
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
    n = nomec(cli, casa)
    linhas = f"🆚 {H.escape(t.get('jogo') or '')}\n📌 {H.escape(t.get('pick') or '')}\n🏷️ {f2(odd or t.get('odd'))} · 💰 R$ {f2(valor)}"
    txt = (f"✅ <b>Entrou!</b> Conferi na sua conta da {n}.\n{linhas}\nJá pus no Track." if r else
           f"❌ <b>Não entrou.</b> Conferi na sua conta da {n} e nada foi apostado.\n{linhas}\n🔁 Vou montar o bilhete e tentar de novo agora. Não aposte essa na mão, para não dobrar." if repete else
           f"❌ <b>Não entrou.</b> Conferi na sua conta da {n} e nada foi apostado.\n{linhas}\nSe ainda quiser, pode pegar na mão." if r is False else
           f"⚠️ <b>Não consegui confirmar na {n}.</b> Olhe nas suas apostas em aberto se essa entrou:\n{linhas}")
    try:
        await asyncio.to_thread(bot_cli.avisar, cli["id"], txt, False, mid_aviso)
    except Exception as e:
        print("aviso conferi:", repr(e)[:120], flush=True)
    if repete:
        t2 = {k: v for k, v in t.items() if k not in ("_tpg", "_valor_feito")}
        return await _de_novo(cli, aid, casa, dict(t2, _tent=int(t.get("_tent") or 0) + 1, _repetiu=True, _erro1="não entrou"), pedido, 0)
    if t.get("_post") and r is not None:
        try:
            canal, mid = str(t["_post"]).rsplit(":", 1)
            await TG.curtir(cli["id"], canal, mid, "👍" if r else "👎")
        except Exception as e:
            print(f"cliente {cli['id']} 👍/👎:", repr(e)[:150], flush=True)


ESPERA_LINK = 600     # o link (ABRIR TIP) às vezes chega depois do post


async def _deslike(cli, canal, mid):
    try:
        await TG.curtir(cli["id"], canal, mid, "👎")
    except Exception as e:
        print(f"cliente {cli['id']} 👎:", repr(e)[:150], flush=True)


async def _avisa_nao_pegou(cli, tip, texto, msg, tk):
    """01/01 (Bika, Thunderpick: "não falou nem que pegou, nem que não pegou"): tip de casa ligada do cliente que o robô não conseguiu levar
    (múltipla, link que não chegou, texto que não leu) -> avisa no Telegram dele, com o link se houver."""
    import bot_cli
    import html as H
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
    v = float(tip.get("u") or 0) * unidade_de(cli["cfg"], tk)
    v = min(v, float(cli["cfg"].get("teto") or 1e9))
    link = next((u for u in re.findall(r"https://\S+", texto or "") if not re.match(r"https://(?:t\.me|telegram)", u)), None)
    nome = NOME.get(tip.get("casa"), tip.get("casa_txt") or "?")
    motivo = re.sub(r"^[^:]{1,40}: ", "", msg)
    ls = [f"⚠️ <b>{H.escape(nome)}</b> · {H.escape(str(TG.TIPSTER.get(tk, tk)))}: não peguei essa", f"🆚 {H.escape(tip.get('jogo') or '')}", f"📌 {H.escape(tip.get('pick') or '')}",
          f"🏷️ {f2(tip.get('odd'))} · 💰 R$ {f2(v)}", H.escape(motivo[:1].upper() + motivo[1:]) + ". Se quiser, pegue na mão."]
    if link:
        ls.append(f'👉 <a href="{H.escape(link, quote=True)}">Abrir na {H.escape(nome)}</a>')
    await asyncio.to_thread(bot_cli.avisar, cli["id"], "\n".join(ls))


BUSCA_LINK = (60, 240)   # s depois do post: se o link não veio pelo caminho normal, lê o post pela conta de um cliente do canal
_LINKS = {}              # post -> {"n": leituras, "us": [links]}


async def _busca_link(k, p):
    """01/01 (Girino, 4 tips sem link em 10 h): o link pode estar só no botão/texto do post no Telegram, ou ter sido posto depois."""
    for x in clientes_ligados():
        if int(p["canal"]) in x["canais"] and TG.ligado(x["id"]):
            try:
                us = await asyncio.wait_for(TG.links_msg(x["id"], int(p["canal"]), p["id"]), 60)
                if k in _LINKS:   # (o link pode ter chegado pelo caminho normal enquanto isso)
                    _LINKS[k]["us"] = list(dict.fromkeys(us))
                sites = sorted({u.split("/")[2] for u in us if u.count("/") >= 2})
                print(f"post {k}: o link não veio; li no Telegram e achei {len(us)} link(s): {sites}", flush=True)
            except Exception as e:
                print(f"post {k} links:", repr(e)[:120], flush=True)
            return


async def volta(est):
    try:
        P = json.loads(POSTS.read_text(encoding="utf-8"))
    except Exception as e:
        print("posts:", repr(e)); return
    novos = [(k, p) for k, p in P.items() if k not in est["vistos"] and int(p.get("canal") or 0) in CANAL_TIPSTER]
    if not novos:
        return
    CL = clientes_ligados()
    CL.sort(key=lambda x: 0 if x.get("admin") or x.get("plano") in ("completo", "teste") else 1)   # (todos saem juntos: ver apostador.LIMITE)
    for k, p in sorted(novos, key=lambda q: q[1].get("data") or ""):
        try:
            quando = datetime.fromisoformat(str(p.get("data")).replace("Z", "+00:00")).timestamp()
        except Exception:
            quando = time.time()
        if time.time() - quando > 1800:          # tip velha (ao ligar o serviço): não conta
            est["vistos"][k] = time.time()
            continue
        texto = p.get("texto") or ""
        cands, esperar = A.candidatos(texto)
        if esperar and p.get("id"):
            b = _LINKS.setdefault(k, {"n": 0, "us": []})
            if b["us"] and not A.candidatos(tx := texto + "\n" + "\n".join(b["us"]))[1]:
                texto = tx
                cands, esperar = A.candidatos(texto)
            elif b["n"] < len(BUSCA_LINK) and time.time() - quando > BUSCA_LINK[b["n"]]:
                b["n"] += 1
                _tarefa(_busca_link(k, p))
        if esperar and time.time() - quando < ESPERA_LINK:
            continue                              # volta no próximo giro (o link ainda não chegou)
        est["vistos"][k] = time.time()
        _LINKS.pop(k, None)
        tip = ler_tip(texto)
        if not cands and not tip:
            continue
        for _, t in cands:
            t["_texto"] = texto
            t["_esp"] = FI.esportes_do_post(texto)
            t["_lim"] = FI.limite_do_post(texto)
        for c, t in cands:
            if t.get("_promo") and clones(c):
                await A.ver_clones(c, clones(c), t)
        canal = int(p["canal"])
        for cli in CL:
            if canal not in cli["canais"] and CANAL_TIPSTER[canal] not in cli["tipsters"]:
                continue
            # 30/12 (Bika: "eu dei like na original"): APORTE/SOBRECARGA aponta a original (ref); o cliente tem a original se o
            # robô pegou aquele post para ele OU se ele mesmo deu 👍 nele (pegou na mão)
            if p.get("ref") and cands and re.search(r"aporte|sobrecarga", texto, re.I):
                ok_ref = tem_post(cli["id"], p["ref"])
                if not ok_ref and TG.ligado(cli["id"]):
                    try:
                        rc, rm = str(p["ref"]).rsplit(":", 1)
                        ok_ref = await TG.reagiu(cli["id"], rc, rm)
                    except Exception as e:
                        print(f"cliente {cli['id']} ref {p['ref']}:", repr(e)[:120], flush=True)
                for _, tt in cands:
                    tt["_ref_ok"] = ok_ref
            st, valor, casa, msg, t = decidir(cli, cands, tip, CANAL_TIPSTER[canal])
            if esperar and st == "sem_casa" and not cands:
                msg = "o link da tip não chegou em 10 min — não apostei"
            base = t or (cands[0][1] if cands else {}) or tip or {}
            contas = (t or {}).get("_contas") or [casa]
            for nconta, conta in enumerate(contas):
                valor = ((t or {}).get("_valores") or {}).get(conta, valor)
                with db() as c:
                    cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                                    " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (cli["id"], time.time(), k if not nconta else f"{k}~{nconta + 1}", CANAL_TIPSTER[canal], conta,
                                     base.get("jogo") or "", base.get("pick") or "", base.get("odd"), base.get("u"), valor,
                                     cli["cfg"]["modo"], st, msg))
                    aid = cur.lastrowid if cur.rowcount else None
                print(f"cliente {cli['id']} {k} {conta}: {msg}", flush=True)
                if not nconta:
                    _guarda_perdida(cli, aid, st, cands, texto=texto, tk=CANAL_TIPSTER[canal], k=k, quando=quando, ref=p.get("ref"),
                                    post=k if canal in cli["canais"] else None)
                # 30/12 (dono): o robô queria pegar, mas não deu (limite, sem saldo, saiu da conta) -> 👎 no post (real)
                if (aid and not nconta and canal in cli["canais"] and cli["cfg"].get("modo") == "real"
                        and st == "limite"):
                    _tarefa(_deslike(cli, canal, p["id"]))
                if aid and not nconta and st == "sem_casa" and str(msg).startswith(("💸", "🔑")):   # 31/12: espera o cliente (o 👎 fica para o fim)
                    _tarefa(_tip_espera(cli, aid, cands, tip, CANAL_TIPSTER[canal], {"_post": k if canal in cli["canais"] else None, "_cands": cands, "_tipobj": tip, "_k": k}))
                if aid and st == "filtro" and (t or {}).get("_alerta"):
                    _tarefa(_na_mao(cli, conta, t, CANAL_TIPSTER[canal], t.get("_limite")))
                if (aid and not nconta and tip and cli["cfg"].get("modo") == "real" and not cli["cfg"].get("pausado") and not str(msg).startswith(("💸", "🔑", "🛡️"))
                        and (st == "erro" or st == "sem_casa" and not cands and tip.get("casa") in {A.base(c) for c in cli["casas_ok"]})):
                    _tarefa(_avisa_nao_pegou(cli, tip, texto, msg, CANAL_TIPSTER[canal]))
                if aid and not nconta and str(msg).startswith("🛡️"):
                    cb, tb = next((x for x in cands if x[0] in cli["casas_barradas"]))
                    _tarefa(_na_mao(cli, cb, tb, CANAL_TIPSTER[canal]))
                if st == "fila" and aid and not nconta:
                    _tarefa(_avisa_falta(cli, t))
                if st == "fila" and aid:   # 👍 no post só uma vez (pela conta principal do Telegram)
                    _tarefa(_rodar(cli, aid, conta, dict(t, _tipster=CANAL_TIPSTER[canal],
                                                                     _post=k if canal in cli["canais"] and not nconta else None,
                                                                     **({"_cands": cands, "_tipobj": tip, "_k": k} if len(contas) == 1 else {})), valor))


# ------------------------------------------------------------------ 30/12 (dono): superodds da Cúpula
# "o grupo de superodds é um tópico dentro da Cúpula. Quem estiver dentro do grupo pode configurar pra pegar as tips":
# o cliente que é membro do grupo e marca "Cúpula · Superodds" no painel pega cada superodd, com o "Vale X%" na unidade
# dele (u = %), sem passar do limite da superodd (🚦) nem do teto dele. Fonte: o robô do dono (superodds_feed.json).
SO_FEED = Path("/opt/robo/superodds_feed.json")
CUPULA = -1004331145790


# 30/12 (dono: "quando chegar aposta na STAKE ... e tiver a mesma aposta com odd igual ou maior na IVIBET, o robô aposta lá
# (igual é comigo hoje)"): o bot da Cúpula (/opt/cupula/ivibet_peixe.py) já confere cada tip da Stake dos grupos do Peixe/Caçador
# na Ivibet e deixa o pedido em /opt/cupula/fila_chasing/ (o robô do dono pega dali). Aqui o cliente que segue o mesmo grupo e
# deixou "Stake → Ivibet" ligado (padrão) pega o mesmo pedido, na conta Ivibet dele, com a unidade dele.
IVI_FILA = Path("/opt/cupula/fila_chasing")
IVI_MENOR = Path("/opt/cupula/fila_ivi_menor")   # 30/12 (dono): Ivibet paga menos que a Stake, mas acima da justa (calculadora do Peixe)
IVI_TOPICO = {"Chimpa Chasing", "Cobaias do Chimpa"}   # 30/12: tópicos da Cúpula que o robô do dono pega na Ivibet (odd maior)
IVI_GRUPO = {"Peixe Águas": "aguas", "Peixe Girino": "girino", "Caçador Futebol": "cacador", "Caçador American Dream": "cacador_ad"}


def _porque_menor(casa, odd_tip, odd, u, u_tip=None):
    f = lambda v: f"{float(v):.2f}".replace(".", ",")
    if u_tip and u >= u_tip - 1e-9:
        return f"na {casa} a odd era {f(odd_tip)}, na Ivibet é {f(odd)}, ainda acima da justa: fui no valor da tip ({f(u)}%)"
    return f"na {casa} a odd era {f(odd_tip)}, na Ivibet é {f(odd)}: com odd menor, a calculadora do Peixe manda ir em {f(u)}%"


def _post_ivi(p):
    """01/01 (Bika: "e não deu like"): pedido da fila da Ivibet -> "canal:id" do post da tip (chave = "Caçador American Dream:123"), ou None."""
    nome, _, mid = str(p.get("chave") or "").rpartition(":")
    canal = next((c for c, tk in CANAL_TIPSTER.items() if tk == IVI_GRUPO.get(nome)), None)
    return f"{canal}:{mid}" if canal and mid.isdigit() else None


def _u_do_post(post):
    """01/01: quanto a tip manda ir (% da banca), lido do post como nas outras casas, ou None."""
    try:
        tx = (json.loads(POSTS.read_text(encoding="utf-8")).get(post) or {}).get("texto") or ""
    except Exception as e:
        print("posts (valor da tip):", repr(e)[:120], flush=True)
        return None
    pct = re.search(r"🛑\ufe0f?\s*(\d+(?:[.,]\d+)?)\s*%", tx)   # na superodd o 💰 é o limite da casa; o valor da tip é o 🛑
    if pct and not re.search(r"aporte|sobrecarga", tx, re.I):
        return float(pct.group(1).replace(",", "."))
    return CP.unidades(tx)


async def volta_ivi(est):
    try:
        fs = sorted(IVI_FILA.glob("*"), key=lambda f: f.name)[-60:] + sorted(IVI_MENOR.glob("*.json"), key=lambda f: f.name)[-60:]
    except Exception:
        return
    vs = est.setdefault("ivi_vistos", {})
    if not est.get("ivi_ini"):
        est["ivi_ini"] = 1
        for f in fs:
            vs[f.stem] = time.time()
        return
    novos = [f for f in fs if f.stem not in vs and f.suffix in (".json", ".lido")]
    if not novos:
        return
    try:
        import chasing_ponte as CH
    except Exception as e:
        print(f"Stake→Ivibet: não carreguei a ponte ({e!r})", flush=True)
        return
    CL = None
    for f in novos:
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue   # ainda sendo escrito: tenta de novo na próxima volta
        vs[f.stem] = time.time()
        tip = p.get("tip") or {}
        orig = p.get("origem") or str(p.get("chave") or "").split(":")[0]
        grupo = IVI_GRUPO.get(orig)
        topico = orig if orig in IVI_TOPICO else None
        if not p.get("achado") or not (topico or (str(tip.get("casa") or "").lower() == "stake" and grupo)):
            continue
        grupo = grupo or topico
        i, mot = CH.item(p)
        post = _post_ivi(p)
        u, u_tip = float(p.get("u") or 0), None
        if p.get("menor"):   # 01/01 (Bika: "não seguiu a %"): a calculadora só DIMINUI; odd menor nunca vale mais que a tip mandou
            u_tip = _u_do_post(post)
            u = min(u, u_tip or 0)   # não li o valor da tip -> não aposto (a linha no painel diz o porquê)
        if CL is None:
            CL = clientes_ligados()
        quem = ([x for x in CL if CUPULA in x["canais"] and topico in (x["cfg"].get("cupula_topicos") or [])] if topico else
                [x for x in CL if grupo in x["tipsters"] and x["cfg"].get("stake_ivi", True)])
        for cli in quem:
            odd_stake = float(tip.get("odd") or p.get("odd_min") or 0)
            odd_min = float(p["odd_min"]) if p.get("menor") else odd_stake   # menor: só acima da justa +2%
            t = {"jogo": (i or {}).get("jogo") or " x ".join(tip.get("times") or []), "pick": (i or {}).get("mercado") or str(tip.get("tipo") or ""),
                 "odd": (i or {}).get("odd") or odd_stake, "u": u, "_ivi": i, "_odd_min": odd_min, "_menor": bool(p.get("menor")), "_esp": [FI.esporte(tip.get("esporte"))]}
            if not i:
                st, valor, casa, msg, t2 = "sem_casa", 0, "ivibet", f"Stake → Ivibet: {mot}", None
            elif not t["u"]:
                st, valor, casa, msg, t2 = "sem_casa", 0, "ivibet", "Stake → Ivibet: a tip veio sem o valor (u)", None
            else:
                st, valor, casa, msg, t2 = decidir(cli, [("ivibet", t)], None, grupo)
                if st == "fila":
                    msg = re.sub(r"(?i)^⏳ indo na ivibet", lambda m: f"⏳ {tip.get('casa') or 'Stake'} @{odd_stake:g} → indo na Ivibet", msg)
                    if p.get("menor"):   # 31/12 (Bika: "pq ele pegou com stake menor?"): vai no recibo, não só no registro
                        t2 = dict(t2, nota=(f"{t2['nota']} · " if t2.get("nota") else "") + _porque_menor(tip.get("casa") or "Stake", odd_stake, t["odd"], t["u"], u_tip))
            contas = (t2 or {}).get("_contas") or [casa]
            canal = int(post.split(":")[0]) if post else None
            meu_post = post if canal in cli["canais"] else None   # 👍/👎 no post da tip, como nas outras casas
            for nconta, conta in enumerate(contas):
                valor = ((t2 or {}).get("_valores") or {}).get(conta, valor)
                with db() as c:
                    cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                                    " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (cli["id"], time.time(), f"ivi:{p.get('chave')}" + (f"~{nconta + 1}" if nconta else ""), grupo,
                                     conta or "ivibet", t["jogo"], t["pick"], t["odd"], t["u"], valor, cli["cfg"]["modo"], st, msg))
                    aid = cur.lastrowid if cur.rowcount else None
                print(f"cliente {cli['id']} Stake→Ivibet {p.get('chave')} {conta}: {msg}", flush=True)
                if not nconta:
                    _guarda_perdida(cli, aid, st, [("ivibet", t)], tk=grupo, post=meu_post)
                if aid and not nconta and st == "sem_casa" and str(msg).startswith(("💸", "🔑")):
                    _tarefa(_tip_espera(cli, aid, [("ivibet", t)], None, grupo, {"_post": meu_post}))
                if st == "fila" and aid and not nconta:
                    _tarefa(_avisa_falta(cli, t2))
                if st == "fila" and aid:
                    _tarefa(_rodar(cli, aid, conta, dict(t2, _tipster=grupo, _post=meu_post if not nconta else None), valor))
                if st == "filtro" and aid and (t2 or {}).get("_alerta"):
                    _tarefa(_na_mao(cli, conta, t2, grupo))


# 30/12 (dono: "membros da cúpula podem habilitar pro bot pegar só os tópicos que eles quiserem, nas casas que quiserem"):
# as tips que a Cúpula já leu e registrou (/opt/cupula/cupula_tips.json, só leitura) dos tópicos marcados pelo cliente no painel
# (cfg "cupula_topicos"). A tip vem estruturada (time, mercado, linha) -> vira o texto de seleção do Peixe que o leitor da
# plataforma da BR365 (BR365, 99play, Velvet, Betaro, Trunfo, Betou) já sabe achar na casa. Casas = as ligadas do cliente.
CUPULA_TIPS = Path("/opt/cupula/cupula_tips.json")
TOPICOS = ["Lemos", "Padovan All Sports", "Padovan NBANFL", "Envios Cúpula", "Chimpa Chasing", "Cobaias do Chimpa", "Lucxs", "Lucxs PROPS"]
_STAT = {"PTS": "Pontos", "REB": "Rebotes", "AST": "Assistências", "3PM": "Cestas de 3", "PRA": "Pontos + Rebotes + Assistências",
         "PR": "Pontos + Rebotes", "PA": "Pontos + Assistências", "RA": "Rebotes + Assistências", "STL": "Roubos de bola"}


def _n_br(x):
    return f"{float(x):g}".replace(".", ",")


def pick_da_tip(t):
    """tip estruturada da Cúpula -> "Seleção - Mercado[ - Período]" (o formato do Peixe que o leitor da BR365 entende) ou None."""
    tipo, esp, per = t.get("tipo"), t.get("esporte"), t.get("periodo") or "ft"
    if per not in ("ft", "1t") or t.get("quarto"):
        return None
    sp = " - 1º tempo" if per == "1t" else ""
    lado = {"over": "Mais", "under": "Menos"}.get(t.get("lado"))
    basq = esp == "basketball"
    if tipo == "total" and lado and t.get("linha") is not None:
        return f"{lado} de {_n_br(t['linha'])} - Total de {'pontos' if basq else 'gols'} do jogo{sp}"
    if tipo == "time_total" and lado and t.get("time") and t.get("linha") is not None:
        return f"{t['time']} {lado.lower()} de {_n_br(t['linha'])} - Total de {'pontos' if basq else 'gols'} do time{sp}"
    if tipo == "handicap" and t.get("time") and t.get("handicap") is not None:
        h = float(t["handicap"])
        return f"{t['time']} ({'+' if h > 0 else ''}{_n_br(h)}) - Handicap de {'pontos' if basq else 'gols'}{sp}"
    if tipo == "vencedor" and t.get("time"):
        return f"{t['time']} - " + ("Vencedor (sem empate)" if basq else "Resultado final (1X2)") + sp
    if tipo == "dnb" and t.get("time"):
        return f"{t['time']} - Empate anula{sp}"
    if tipo == "ambas":
        return f"{'Sim' if t.get('sim', True) else 'Não'} - Ambas marcam{sp}"
    if tipo == "jogador" and basq and lado and t.get("jogador") and t.get("stat") in _STAT and t.get("linha") is not None and not sp:
        return f"{t['jogador']} {lado.lower()} de {_n_br(t['linha'])} - {_STAT[t['stat']]}"
    return None


async def _cup_1win(k, t, tt, CL):
    """tip da Cúpula na 1win -> o cupom (sharebet) do texto ou dos links escondidos da mensagem (como o tips_1win do dono)."""
    us = re.findall(r"https?://\S+", str(t.get("texto") or ""))
    mid = str(t.get("msg_id") or "").split("#")[0]
    quem = next((x["id"] for x in CL if TG.ligado(x["id"])), None)
    if mid.isdigit() and quem:
        try:
            us += await TG.links_msg(quem, CUPULA, mid)
        except Exception as e:
            print("Cúpula 1win links:", repr(e)[:120], flush=True)
    sbs = [re.search(r"sharebet=([\w-]+)", u) for u in us if re.search(r"1\w*\.\w+/(?:\w{2}/)?betting", u)]
    ls = list(dict.fromkeys(f"https://1win.com/betting/?sharebet={m.group(1)}" for m in sbs if m))
    if "#" in k or len(ls) != 1:   # múltipla/escada (mais de um cupom): ainda não
        return dict(tt, _sem="tip da 1win com mais de um cupom (múltipla/escada) — ainda não" if len(ls) > 1 or "#" in k else None)
    if not pick_da_tip(t):   # pick = 1ª linha da tip, sem o link/print (como o tips_1win do dono)
        tx = re.split(r"\s(?:Futebol|Basquete|Tênis|Hóquei|Vôlei)\s·|💰|🔗", str(t.get("texto") or ""))[0]
        tx = re.split(r"\s*https?://|\s*ODD_BOTAO\b|\s*\|", tx)[0]
        tx = re.sub(r"\s+\d+(?:[.,]\d+)?\s*u\s*$", "", tx.strip())
        tt = dict(tt, pick=re.sub(r"^[^\wÀ-ú]+", "", tx).strip()[:150] or "?")
    return dict(tt, link=ls[0], sb=A.OP._link_1win(ls[0]), n_sel=1, aporte=False)


async def volta_cupula(est):
    CL = [x for x in clientes_ligados() if CUPULA in x["canais"] and x["cfg"].get("cupula_topicos")]
    if not CL:
        return
    try:
        if CUPULA_TIPS.stat().st_mtime == est.get("ct_mtime"):
            return
        est["ct_mtime"] = CUPULA_TIPS.stat().st_mtime
        tips = json.loads(CUPULA_TIPS.read_text(encoding="utf-8")).get("tips") or {}
    except Exception as e:
        print("tips da Cúpula:", repr(e)[:120], flush=True); return
    vs = est.setdefault("ct_vistos", {})
    agora = time.time()
    for k, t in list(tips.items())[-300:]:
        if k in vs or t.get("tipster") not in TOPICOS or t.get("tipster") in IVI_TOPICO:
            continue   # (Chasing/Cobaias: como no robô do dono, só pela Ivibet quando ela paga mais — volta_ivi)
        try:
            quando = datetime.fromisoformat(str(t.get("recebida")).replace("Z", "+00:00")).timestamp()
        except Exception:
            quando = 0
        vs[k] = agora
        if agora - quando > 1200 or t.get("status") not in (None, "aberta") or t.get("repetida_de"):
            continue   # tip velha, já liquidada ou repetida de outro tópico
        casa = next((c for rx, c in CASA_RX if re.search(rx, str(t.get("casa") or ""), re.I)), None)
        pick = pick_da_tip(t)
        jogo = " x ".join(t.get("times") or [])
        tt = {"jogo": jogo, "pick": pick or str(t.get("texto") or "")[:80], "odd": t.get("odd"), "u": float(t.get("unidades") or 0),
              "justa": justa_do_texto(t.get("texto"), t.get("odd")),
              "_esp": [FI.esporte(x.get("esporte")) for x in (t.get("pernas") or [t])]}
        if casa == "1win":   # 30/12 (dono: "faz os tópicos da cúpula pegarem em todas as casas"): a 1win vai pelo cupom
            tt = await _cup_1win(k, t, tt, CL)
        for cli in [x for x in CL if t["tipster"] in x["cfg"]["cupula_topicos"]]:
            if not casa:
                st, valor, cs, msg, t2 = "sem_casa", 0, "", f"{t.get('casa') or '?'}: o robô ainda não aposta nessa casa", None
            elif casa == "1win" and not tt.get("link"):
                st, valor, cs, msg, t2 = "sem_casa", 0, casa, tt.get("_sem") or "não achei o cupom da 1win (sharebet) na tip", None
            elif casa == "1win":
                st, valor, cs, msg, t2 = decidir(cli, [(casa, dict(tt))], None, t.get("tipster"))
            elif casa not in A.CASAS_TIP_CUPULA:
                st, valor, cs, msg, t2 = "sem_casa", 0, casa, f"{A.NOME.get(casa, casa)}: tip da Cúpula nessa casa ainda não liga no robô", None
            elif not pick or not jogo or not tt["u"]:
                st, valor, cs, msg, t2 = "sem_casa", 0, casa, "mercado da tip que o robô ainda não leva para a casa", None
            else:
                st, valor, cs, msg, t2 = decidir(cli, [(casa, tt)], None, t.get("tipster"))
            contas = (t2 or {}).get("_contas") or [cs]
            for nconta, conta in enumerate(contas):
                valor = ((t2 or {}).get("_valores") or {}).get(conta, valor)
                with db() as c:
                    cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                                    " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (cli["id"], agora, f"cup:{k}" + (f"~{nconta + 1}" if nconta else ""), t["tipster"], conta or "",
                                     jogo, tt["pick"], t.get("odd"), tt["u"], valor, cli["cfg"]["modo"], st, msg))
                    aid = cur.lastrowid if cur.rowcount else None
                print(f"cliente {cli['id']} Cúpula {k} {conta}: {msg}", flush=True)
                if not nconta:
                    _guarda_perdida(cli, aid, st, [(casa, dict(tt, inicio=(t.get("vinculo") or {}).get("inicio") or t.get("inicio")))], tk=t["tipster"])
                if aid and st == "filtro" and (t2 or {}).get("_alerta"):
                    _tarefa(_na_mao(cli, conta, t2, t["tipster"]))
                if aid and not nconta and str(msg).startswith("🛡️"):
                    _tarefa(_na_mao(cli, casa, tt, t["tipster"]))
                if aid and not nconta and st == "sem_casa" and str(msg).startswith(("💸", "🔑")):
                    _tarefa(_tip_espera(cli, aid, [(casa, dict(tt))], None, t["tipster"]))
                if st == "fila" and aid and not nconta:
                    _tarefa(_avisa_falta(cli, t2))
                if st == "fila" and aid:
                    _tarefa(_rodar(cli, aid, conta, dict(t2, _tipster=t["tipster"], _post=None), valor))
    est["ct_vistos"] = {a: b for a, b in vs.items() if b > agora - 3 * 86400}


async def volta_so(est):
    try:
        L = json.loads(SO_FEED.read_text(encoding="utf-8"))
    except Exception:
        return
    vs = est.setdefault("so_vistos", {})
    if not est.get("so_ini"):   # 1ª vez: o que já está no arquivo conta como visto
        est["so_ini"] = 1
        for d in L:
            vs[str(d.get("msg_id"))] = time.time()
        return
    novos = [d for d in L if str(d.get("msg_id")) not in vs]
    if not novos:
        return
    # 30/12 (dono): "Superodds" é um tópico que o cliente liga/desliga (sem escolha nenhuma = ligado, como era)
    CL = [x for x in clientes_ligados() if (CUPULA in x["canais"] or "superodds" in x["tipsters"])
          and (x["cfg"].get("cupula_topicos") is None or "Superodds" in x["cfg"]["cupula_topicos"])]
    for d in novos:
        mid = str(d.get("msg_id"))
        if time.time() - float(d.get("quando") or 0) > 1800:
            vs[mid] = time.time()
            continue
        if not d.get("vale_pct"):   # sem "Vale" ainda (a justa vem depois, na edição do post): espera a edição
            continue
        vs[mid] = time.time()
        casa_so = A.so_casa(d.get("casa"))
        pick = f"{d.get('lado') or ''} - {d.get('mercado') or ''}"
        t = {"jogo": d.get("jogo") or "", "pick": pick, "odd": d.get("odd"), "u": float(d["vale_pct"]), "_so": d, "_casa_so": casa_so, "_esp": [FI.esporte_da_so(d)]}
        if casa_so and CL:
            await A.ver_clones(casa_so, clones(casa_so), t)
        for cli in CL:
            casa = casa_so   # (decidir devolve a casa escolhida: cada cliente começa da casa da superodd)
            if not casa:
                st, valor, msg, t2 = "sem_casa", 0, f"{d.get('casa')}: o robô ainda não aposta superodd nessa casa", None
            else:
                # (a clone entra como 2ª opção: sem a casa da superodd conectada, vai inteira na clone)
                st, valor, casa, msg, t2 = decidir(cli, [(casa, t)] + [(k, t) for k in clones_com(casa, t)], None, "superodds")
            contas = (t2 or {}).get("_contas") or [casa]
            for nconta, conta in enumerate(contas):
                valor = ((t2 or {}).get("_valores") or {}).get(conta, valor)
                with db() as c:
                    cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                                    " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (cli["id"], time.time(), f"so:{mid}" + (f"~{nconta + 1}" if nconta else ""), "superodds", conta or "",
                                     t["jogo"], pick, d.get("odd"), t["u"], valor, cli["cfg"]["modo"], st, msg))
                    aid = cur.lastrowid if cur.rowcount else None
                print(f"cliente {cli['id']} superodd {mid} {conta}: {msg}", flush=True)
                if not nconta:
                    _guarda_perdida(cli, aid, st, [(casa_so, t)] + [(k, t) for k in clones_com(casa_so, t)], tk="superodds")
                if aid and st == "filtro" and (t2 or {}).get("_alerta"):
                    _tarefa(_na_mao(cli, conta, t2, "superodds", d.get("limite")))
                if aid and not nconta and str(msg).startswith("🛡️"):
                    _tarefa(_na_mao(cli, next((k for k in [casa_so] + clones(casa_so) if k in cli["casas_barradas"]), casa_so), t, "superodds", d.get("limite")))
                if aid and not nconta and st == "sem_casa" and str(msg).startswith(("💸", "🔑")):
                    _tarefa(_tip_espera(cli, aid, [(casa_so, t)] + [(k, t) for k in clones_com(casa_so, t)], None, "superodds"))
                if st == "fila" and aid and not nconta:
                    _tarefa(_avisa_falta(cli, t2))
                if st == "fila" and aid:
                    _tarefa(_rodar(cli, aid, conta, dict(t2, _tipster="superodds", _post=None), valor))


# ------------------------------------------------------------------ 29/12 (dono): EV+ automático do Elite
# Lê a mesma lista que o robô do dono já baixa do AutoTracker (/opt/robo/ev_ultima_lista.json, a cada 45 s) — nenhuma
# leitura a mais. Mesmas regras do dono: EV >= 2%, 2+ sharps, Pinnacle com MAX >= US$250, odd >= 1,60 e >= justa,
# jogo nas próximas 4 h (pré-jogo), sem linha suspeita; ¼ Kelly até 3u; no máximo 4u no mesmo jogo.
EV_LISTA = Path("/opt/robo/ev_ultima_lista.json")
EV_LIQ_PIN = 250   # fixo (dono): liquidez da Pinnacle — o cliente não muda
# 29/12 (dono): o resto o cliente configura na aba ⚡ EV+ (padrão = as regras do robô do dono)
EV_PADRAO = {"ev": False, "ev_de": "00:00", "ev_ate": "23:59", "ev_min": 2.0, "ev_odd_min": 1.6, "ev_odd_max": 10.0,
             "ev_horas": 4, "ev_u_max": 3.0, "ev_u_jogo": 4.0}


def ev_passa(i, cf=EV_PADRAO):
    try:
        ini = datetime.fromisoformat(str(i["inicio"]).replace("Z", "+00:00"))
    except Exception:
        return False
    agora = datetime.now(timezone.utc)
    if i.get("ao_vivo") or ini <= agora or ini - agora > timedelta(hours=float(cf["ev_horas"])):
        return False
    if (i.get("ev") or 0) < float(cf["ev_min"]) / 100 or (i.get("n_sharps") or 0) < 2 or (i.get("confianca") or 0) < 1 or i.get("suspeito"):
        return False
    pin = [s.get("limite") for s in i.get("sharps") or [] if s.get("nome") == "pinnacle"]
    if not pin or not isinstance(pin[0], (int, float)) or pin[0] < EV_LIQ_PIN:
        return False
    odd, justa = i.get("odd") or 0, i.get("justa") or 0
    return bool(i.get("url")) and justa > 0 and odd >= max(float(cf["ev_odd_min"]), justa) and odd <= float(cf["ev_odd_max"])


def ev_na_hora(cf):
    h = datetime.now(BRT).strftime("%H:%M")
    de, ate = cf.get("ev_de") or "00:00", cf.get("ev_ate") or "23:59"
    return de <= h <= ate if de <= ate else (h >= de or h <= ate)   # ex.: 20:00 até 02:00


def ev_u_jogo(cid, jogo):
    with db() as c:
        rs = c.execute("select jogo, u from apostas where cliente=? and tipster='ev' and quando>? and status in ('teste','feita','fila')",
                       (cid, time.time() - 86400)).fetchall()
    k = _chave_linha(jogo, "")[:40]
    return sum(float(r["u"] or 0) for r in rs if _chave_linha(r["jogo"], "")[:40] == k)


def _top_sel(tipster, pick):
    """pick guardado -> (mercado, seleção). EV+: "Mercado — tempo: Seleção"; tip dos grupos: "Seleção - Mercado"."""
    p = str(pick or "")
    if tipster == "ev" and ": " in p:
        a, b = p.split(": ", 1)
        return a.strip(), b.strip()
    # 30/12 (Soler: múltiplas que não fechavam e "1º período" lido como jogo inteiro): múltipla vai inteira, cada perna com o seu
    # mercado; e o tempo/período do fim faz parte do mercado ("X (-1,25) - Handicap de gols - 1º tempo"), não É o mercado
    if " / " in p and " - " in p:
        return "Múltipla", p.strip()
    if m := re.match(r"(.+) - ([^-]+(?:-[^ ][^-]*)*) - (\d\s*[ºªo°]\s*(?:tempo|per[ií]odo|quarto|set|metade|mapa|game)\w*)\s*$", p, re.I):
        return f"{m.group(2).strip()} - {m.group(3).strip()}", m.group(1).strip()
    if " - " in p:
        a, b = p.rsplit(" - ", 1)
        return b.strip(), a.strip()
    return p, p


def _mesmo_jogo(a, b):
    """31/12 (Soler: Ole Miss -6.5 na Ivibet e de novo na 1win): "USC" x "USC Trojans" passava como outro jogo, porque o mesmo_jogo do dono
    só olha palavras de 4 letras para cima. Repete a conta com as siglas (2 e 3 letras) esticadas. Serve só para NÃO repetir aposta."""
    import ev_autotracker as EVA
    estica = lambda s: re.sub(r"\b[A-Za-z]{3}\b", lambda m: m.group(0) * 2, s or "")
    return EVA.mesmo_jogo(a, b) or EVA.mesmo_jogo(estica(a), estica(b))


def ev_trava(cid, i, u0):
    """30/12 (dono: "pegou 2 linhas que são 1 depois da outra. Precisa ser EXATAMENTE IGUAL O MEU FILTRO"): as travas do robô
    do dono (ev_autotracker: trava_dupla, _regra_mercado e teto_estoura), com as apostas DESTE cliente das últimas 36 h
    (EV+ e tips dos grupos, teste ou real):
    - mesmo lado (mesmo time / mesma direção do mesmo mercado) em OUTRA linha do mesmo jogo -> não aposta;
    - no máximo 2 apostas no mesmo mercado do mesmo jogo (o outro lado pode: EV+ igual);
    - props: até 2u por aposta e 3u por jogador (todas as estatísticas juntas); Ivibet: empate não pega.
    -> (motivo ou None, u possivelmente limitado)."""
    import ev_autotracker as EVA
    top, sel, jogo = i.get("aposta_top") or "", i.get("aposta_sel") or "", i.get("jogo") or ""
    if i.get("casa") == "ivibet" and (i.get("lado") == "draw" or "empate" in EVA._sem(sel)):
        return "Ivibet: empate não pega", u0
    with db() as c:
        rs = [dict(r) for r in c.execute("select jogo, pick, u, tipster, casa from apostas where cliente=? and quando>? and status in ('teste','feita','fila')",
                                         (cid, time.time() - 36 * 3600))]
    f = lambda x: re.sub(r"[^a-z0-9.+-]", "", EVA._sem(x))
    g = EVA.grupo(jogo, top, sel)
    jg = EVA._jogador(top)
    no_merc, u_jog = [], 0.0
    for r in rs:
        if not (f(r["jogo"]) == f(jogo) or _mesmo_jogo(r["jogo"], jogo)):
            continue
        t2, s2 = _top_sel(r["tipster"], r["pick"])
        if f(t2) == f(top) and f(s2) == f(sel):
            return "já tenho essa mesma linha nesse jogo", u0
        if EVA.grupo(r["jogo"], t2, s2) == g:
            return f"🔁 já tenho aposta do mesmo lado neste jogo em outra linha ({s2}) — não repeti (regra do robô do dono)", u0
        if f(t2) == f(top):
            no_merc.append(s2)
        if jg and EVA._jogador(t2) == jg:
            u_jog += float(r["u"] or 0)
    if len(no_merc) >= 2:
        return f"já tenho 2 apostas nesse mercado desse jogo ({', '.join(no_merc)}) — máximo 2", u0
    if jg:
        u0 = min(u0, EVA.MAX_PROP_U)
        falta = round(EVA.TETO_JOGADOR_U - u_jog, 2)
        if falta < 0.25:
            return f"já tenho {u_jog:g}u nesse jogador — teto de {EVA.TETO_JOGADOR_U:g}u por jogador", u0
        u0 = min(u0, falta)
    return None, u0


async def volta_ev(est):
    try:
        if time.time() - EV_LISTA.stat().st_mtime > 300:
            return                                   # lista velha (robô do dono parado): não usa
        itens = json.loads(EV_LISTA.read_text(encoding="utf-8")).get("itens") or []
    except Exception as e:
        print("ev lista:", repr(e)[:120], flush=True); return
    itens = [dict(i, casa=A.EV_MAPA.get(i.get("casa"), i.get("casa"))) for i in itens]
    bons = [i for i in itens if i.get("casa") in A.EV_CASAS and i.get("url") and not i.get("ao_vivo")]
    if not bons:
        return
    CL = [x for x in clientes_ligados(todos=True) if x["cfg"].get("ev") and (x.get("admin") or x.get("plano") in ("completo", "teste"))   # 30/12: teste grátis = Elite
          and MP.ativo(x) and not x["cfg"].get("pausado") and ev_na_hora(x["cfg"])]
    vistos = est.setdefault("ev_vistos", {})
    for cli in CL:
        cf = cli["cfg"]
        if no_stop(cli):
            continue
        for i in sorted(bons, key=lambda x: -(x.get("ev") or 0)):
            casa = i["casa"]
            # 30/12 (dono: "um botão pra ele selecionar quais casas ele quer que puxe bets de EV+"); sem escolha = todas
            if isinstance(cf.get("ev_casas"), list) and casa not in cf["ev_casas"]:
                continue
            contas = contas_de(cli, casa)
            if not contas or not ev_passa(i, cf):
                continue
            k = f"{cli['id']}|{i.get('id')}"
            if k in vistos:
                continue
            vistos[k] = time.time()
            jogo, pick = i.get("jogo") or "", i.get("mercado") or ""
            if FI.avaliar(cf, A.base(casa), i.get("odd"), [FI.esporte(i.get("esporte"))], jogo, i.get("liga") or "")[0]:   # 30/12 (Victor): filtro do cliente
                continue
            if ja_tem(cli["id"], jogo, pick, dias=2):
                continue
            u0 = A.ev_unidades(i.get("odd"), i.get("justa"), cf["ev_u_max"])
            mot, u0 = ev_trava(cli["id"], i, u0)
            if mot:
                print(f"cliente {cli['id']} EV+ {casa} {jogo} | {pick}: {mot}", flush=True)
                continue
            i = dict(i, _u_max=u0)
            if ev_u_jogo(cli["id"], jogo) + u0 > float(cf["ev_u_jogo"]):
                continue
            valor0 = round(min(u0 * unidade_de(cf, "ev"), float(cf["teto"])), 2)
            vals = valores_contas(cli, casa, valor0) if len(contas) > 1 else {contas[0]: valor0}
            if not vals or (not sem_limite_dia(cli) and ja_hoje(cli["id"]) + sum(vals.values()) > float(cf["lim_dia"])):
                continue
            for nconta, (conta, vc) in enumerate(vals.items()):   # 30/12: o valor repartido entre as contas da casa
                with db() as c:
                    cur = c.execute("insert or ignore into apostas(cliente, quando, post, tipster, casa, jogo, pick, odd, u, valor, modo, status, msg)"
                                    " values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (cli["id"], time.time(), "ev:" + str(i.get("id")) + (f"~{nconta + 1}" if nconta else ""), "ev", conta,
                                     jogo, pick, i.get("odd"), round(u0 * vc / valor0, 3) if valor0 else u0, vc, cf["modo"], "fila",
                                     f"⏳ EV+ {i.get('ev', 0) * 100:.1f}% indo na {nomec(cli, conta)}: @ {i.get('odd')} (justa {i.get('justa')})"))
                    aid = cur.lastrowid if cur.rowcount else None
                if not aid:
                    continue
                print(f"cliente {cli['id']} EV+ {conta} {jogo} | {pick}", flush=True)
                _tarefa(_rodar_ev(cli, aid, conta, dict(i, _valor_max=vc) if len(contas) > 1 else i))
    corte = time.time() - 2 * 86400
    est["ev_vistos"] = {k: v for k, v in vistos.items() if v > corte}


async def _rodar_ev(cli, aid, casa, i):
    cf, real, t0 = cli["cfg"], cli["cfg"]["modo"] == "real", time.time()
    try:
        A.CLIQUE.set(marca := {"c": False})
        ok, res, odd, valor = await A.executar_ev(cli, casa, i, cf, real)
    except Exception as e:
        ok, res, odd, valor = False, VG.CAIU if real and marca["c"] else f"erro abrindo a casa: {e!r}"[:200], None, 0
    if not ok and real and not marca["c"] and saldo_estranho(cli, casa, valor, res):
        res = "não li o saldo direito (a casa mostrou menos do que você tinha) — não apostei"
    st = ("feita" if real else "teste") if ok else "erro"
    with db() as c:
        c.execute("update apostas set status=?, msg=?, odd=coalesce(?, odd), valor=case when ? > 0 then ? else valor end where id=?",
                  (st, res[:400], odd, valor or 0, valor or 0, aid))
    print(f"cliente {cli['id']} EV+ {A.nome(casa)}: {res[:160]}", flush=True)
    sx = await saldo_depois(cli, casa, ok, real, valor, res, t0)
    if ok and real and valor:
        track_planilhar(cli, aid, casa, i.get("jogo") or "", i.get("aposta_top") or "", i.get("aposta_sel") or "", odd or i.get("odd"),
                        valor, i.get("inicio"), "AutoTracker EV+")
    if not ok and not real:
        return                                        # no teste, só avisa o que montou
    if _duvidosa(ok, real, res) and valor:   # 31/12 (Victor): confere sozinho e responde o aviso, como nas tips
        try:
            import bot_cli
            import html as H
            sd = A.saldo_de(cli["id"], casa)
            t = {"jogo": i.get("jogo"), "pick": i.get("mercado"), "odd": i.get("odd"), "inicio": i.get("inicio"), "_tipster": "AutoTracker EV+", "_t1": t0,
                 "_ivi": {"aposta_top": i.get("aposta_top"), "aposta_sel": i.get("aposta_sel"), "inicio": i.get("inicio"), "_clique": i.get("_clique")}}
            sd = sd if sd and sd[2] >= t0 else None
            with db() as c:
                c.execute("update apostas set msg='⏳ estou conferindo na casa se entrou · ' || msg where id=?", (aid,))
            mid = await asyncio.to_thread(bot_cli.avisar, cli["id"], f"⏳ <b>{nomec(cli, casa)}</b> · ⚡ EV+ automático\n🆚 {H.escape(i.get('jogo') or '')}\n"
                                          f"📌 {H.escape(i.get('mercado') or '')}\n{TXT_CONFERINDO}")
            _conferir_guarda(cli, aid, casa, t, valor, odd, mid, sd)
            _tarefa(_conferir_depois(cli, aid, casa, t, valor, odd, mid, sd))
            return
        except Exception as e:
            print("conferir EV+:", repr(e)[:150], flush=True)
    try:
        import bot_cli
        import html as H
        f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
        cab = ("✅" if ok and real else "🧪" if ok else "❌") + f" <b>{nomec(cli, casa)}</b> · ⚡ EV+ automático"
        try:   # 30/12 (dono: "a liquidez da pina aparecer para os clientes também, igual aparece no meu")
            import ev_autotracker as EVA
            liq = EVA.txt_liq(i)
        except Exception:
            liq = ""
        await asyncio.to_thread(bot_cli.avisar, cli["id"], "\n".join([cab, f"🆚 {H.escape(i.get('jogo') or '')}", f"📌 {H.escape(i.get('mercado') or '')}",
                                f"🏷️ {f2(odd or i.get('odd'))} · justa {f2(i.get('justa'))} · 💰 R$ {f2(valor)}"] + ([liq] if liq else []) + [H.escape(res)] + ([sx] if sx else [])),
                                not ok and "💸" not in res and "logad" not in res)   # 30/12: "não peguei" do EV+ chega sem som (como no robô do dono)
    except Exception as e:
        print("aviso bot ev:", repr(e)[:120], flush=True)


async def _login_pedido(cid, casa):
    """31/12: o cliente salvou e-mail e senha no painel -> entra agora, marca a casa e avisa no Telegram dele."""
    cli = next((x for x in clientes_ligados(todos=True) if x["id"] == cid), None)
    if not cli:
        return
    try:
        ok, porque = await A.entrar_agora(cli, casa)
    except Exception as e:   # (nunca o texto do erro)
        print(f"login {casa} do cliente {cid}: não abriu ({type(e).__name__})", flush=True)
        ok, porque = LC.adiar(cid, casa)   # 01/01: nem o navegador abriu -> tenta de novo; no meio do login = parado
    if ok is None:
        return
    n = nomec(cli, casa)
    with db() as c:
        if ok:
            c.execute("update casas set estado='ok', quando=?, deslogada=0, bloqueada=0 where cliente=? and casa=?", (time.time(), cid, casa))
        c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)",
                  (time.time(), cid, f"🔐 {n}: " + ("o robô entrou com o login salvo" if ok else f"o robô não entrou com o login salvo ({porque})")))
    try:
        import bot_cli
        await asyncio.to_thread(bot_cli.avisar, cid, f"🔐 <b>{n}</b>: " + ("entrei na sua conta com o login salvo. Se ela cair, eu entro de novo sozinho."
                                if ok else f"não entrei com o login salvo: {porque}. " + ("Tentei por uns 30 min e parei. " if porque == LC.MOTIVO["abriu"] else "Tentei uma vez só e parei. ") + "Abra o painel (aba Casas) para corrigir ou toque em <b>Conectar</b>."))
    except Exception as e:
        print("aviso login:", type(e).__name__, flush=True)


async def _avisa_proxy(cid, casa):
    onde = f"a {A.nome(casa)}" if casa != "*" else "as casas"
    print(f"cliente {cid}: o proxy não chega em {casa}", flush=True)
    with db() as c:
        c.execute("insert into eventos(quando, cliente, texto) values(?,?,?)", (time.time(), cid, f"🌐 o proxy não está abrindo {onde}"))
    try:
        import bot_cli
        await asyncio.to_thread(bot_cli.avisar, cid,
            f"🌐 <b>O seu proxy não está abrindo {onde}</b>\nTestei {PS.FALHAS} vezes seguidas. Enquanto isso, as tips "
            f"{'dessa casa' if casa != '*' else 'das casas que usam o proxy'} podem não entrar. Se repetir, peça um endereço novo para quem vende o proxy.")
    except Exception as e:
        print("aviso proxy:", repr(e)[:120], flush=True)


SITE_PX = {**A.SO_URL, "cocobet": "https://cocobet.win/", "mystake": "https://mystake.win/", "botaficha": "https://botaficha.bet/", "betako": "https://betako.space/",
           "bullsw": "https://bullsw.com/", "copawin": "https://wncopa.com/", "luckvolt": "https://luckvolt-b3.com/"}


async def _laco_proxy():
    from urllib.parse import urlparse as _u
    await asyncio.sleep(60)
    while True:
        try:
            alvos = []
            for cli in clientes_ligados(todos=True):
                if cli["cfg"].get("modo") != "real":
                    continue
                for casa in sorted(cli["casas_ok"]):
                    url = CASA_SITE.get(casa) or SITE_PX.get(casa)
                    if url and (px := A.px_de(cli, casa)):   # (contas a mais: a mesma rede da principal, ou proxy próprio fora desta conferência)
                        alvos.append((cli["id"], casa, px, _u(url).hostname))
            await PS.volta(alvos, _avisa_proxy)
        except Exception as e:
            print("laço proxy:", type(e).__name__, flush=True)   # (sem o texto do erro: pode trazer o endereço do proxy)
        await asyncio.sleep(PS.CADA_S)


async def _laco_login():
    fazendo = set()
    LC.reiniciou()
    while True:
        try:
            for k in LC.pedidos():
                if k not in fazendo:
                    fazendo.add(k)
                    _tarefa(_login_pedido(*k)).add_done_callback(lambda _, k=k: fazendo.discard(k))
        except Exception as e:
            print("laço login:", type(e).__name__, flush=True)
        await asyncio.sleep(5)


async def main():
    criar()
    try:
        est = json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        est = {"vistos": {}}
    if not est["vistos"]:          # 1ª vez: tudo o que já existe conta como visto
        try:
            est["vistos"] = {k: time.time() for k in json.loads(POSTS.read_text(encoding="utf-8"))}
        except Exception:
            pass
    with db() as c:   # 31/12: esperava a nova tentativa (não tinha clicado) quando o serviço caiu
        VG.criar(c)
        c.execute("update apostas set msg=substr(msg, 1, instr(msg, ' · 🔁') - 1) || ' · o robô reiniciou antes de tentar de novo' where status in ('erro', 'sem_casa') and msg like '% · 🔁%'")
    VG.faxina_fotos()
    with db() as c:   # o que ficou na fila quando o serviço caiu: não sei se entrou
        c.execute("update apostas set status='erro', msg='o robô reiniciou no meio — confira na casa' where status='fila'")
    _conferir_retoma()
    _tarefa(A.faxina())
    _tarefa(_laco_login())
    _tarefa(_laco_proxy())
    _tarefa(_laco_sessao())
    print("robô dos clientes ligado (aposta com a sessão de cada cliente; teste/real pelo painel)", flush=True)
    while True:
        try:
            await volta(est)
            await volta_so(est)
            await volta_ivi(est)
            await volta_cupula(est)
            await volta_perdidas()
            if time.time() - est.get("ft_t", 0) > 600:
                est["ft_t"] = time.time(); await aviso_fim_teste(est)
            if time.time() - est.get("aq_t", 0) > 300:
                est["aq_t"] = time.time(); _tarefa(A.aquecer(clientes_ligados(todos=True)))
            if time.time() - est.get("ev_t", 0) > 45:
                est["ev_t"] = time.time(); await volta_ev(est)
            if time.time() - est.get("res_t", 0) > 300:
                est["res_t"] = time.time(); await asyncio.to_thread(resultados)
                await aviso_stop(est)
            corte = time.time() - 4 * 86400
            est["vistos"] = {k: v for k, v in est["vistos"].items() if v > corte}
            ESTADO.write_text(json.dumps(est), encoding="utf-8")
        except Exception as e:
            print("volta:", repr(e), flush=True)
        await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
