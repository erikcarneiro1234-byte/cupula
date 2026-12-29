"""
Cúpula Track na web (25/11/2026): https://150-230-229-46.sslip.io/track/ — cada membro vê e edita SÓ a planilha dele.
Entrada sem senha: o @CupulaTrack_bot manda um código (/painel), que vale 10 min e uma vez só; o site guarda um cookie de
sessão (no arquivo fica só o hash). A página é fixa (track_modelo.html); os dados vêm da API, por trás do Caddy
(/track/api/* -> 127.0.0.1:8377).
"""
import copy
import hashlib
import json
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import track as T

PORTA = 8377
SESSAO_DIAS = 90
CODIGO_SEG = 600
LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
STATUS = set(T.NOME_STATUS)
CAMPOS = ("inicio", "criada", "jogo", "mercado", "aposta", "descricao", "casa", "tipster", "esporte", "valor", "odd", "status",
          "recebido", "obs", "unidade", "liquidada", "usd", "cotacao", "robo",
          "conta", "conta_lista", "unidade_de")  # 18/12: de qual conta da casa é a aposta (vazio = a ★ da casa)  # robo: 15/12 aba 🤖 Robô (aposta_auto.py)
_codigos = {}  # código -> (usuário, validade)
_desfazer = {}  # usuário -> {id: aposta antes da última edição}
_erros = []  # horários dos códigos errados (freio contra tentativa e erro)


def _hash(s):
    return hashlib.sha256(s.encode()).hexdigest()


def novo_codigo(u):
    with T._trava:
        for c in [c for c, (dono, ate) in _codigos.items() if dono == u or ate < time.time()]:
            _codigos.pop(c)
        c = "".join(secrets.choice(LETRAS) for _ in range(8))
        _codigos[c] = (u, time.time() + CODIGO_SEG)
        return c


def _entrar(codigo):
    """Código certo -> chave da sessão nova."""
    c = re.sub(r"[^A-Z0-9]", "", str(codigo or "").upper())
    with T._trava:
        agora = time.time()
        _erros[:] = [x for x in _erros if agora - x < 600]
        if len(_erros) >= 30:
            return None
        u, ate = _codigos.pop(c, (None, 0))
        if not u or ate < agora:
            _erros.append(agora)
            return None
        chave = secrets.token_urlsafe(32)
        d = T._ler()
        ss = d.setdefault("sessoes", {})
        for k in [k for k, s in ss.items() if s["ate"] < agora]:
            ss.pop(k)
        ss[_hash(chave)] = {"u": u, "ate": agora + SESSAO_DIAS * 86400}
        T._gravar(d)
        return chave


def sair_de_tudo(d, u):
    for k in [k for k, s in d.get("sessoes", {}).items() if s["u"] == u]:
        d["sessoes"].pop(k)


# ---------------------------------------------------------------- dados
class Invalido(Exception):
    pass


def _texto(v, nome, obrigatorio=False, tam=160):
    v = " ".join(str(v or "").split())[:tam]
    if obrigatorio and not v:
        raise Invalido(f"Falta: {nome}")
    return v or None


def _numero(v, nome, minimo, obrigatorio=False):
    if v in (None, ""):
        if obrigatorio:
            raise Invalido(f"Falta: {nome}")
        return None
    n = T._num(str(v)) if str(v) not in ("0", "0,00", "0.0") else 0.0
    if n is None or n < minimo:
        raise Invalido(f"{nome} inválido")
    return round(n, 4)


def _validar(campo, v):
    if campo == "odd":
        n = _numero(v, "Odd", 1.0001)
        if n and n > 100000:
            raise Invalido("Odd inválida")
        return n
    if campo == "valor":
        if v in (None, ""):
            return None
        if not T.dinheiro(str(v)):
            raise Invalido("Stake inválida (ex.: 85,00 ou US$ 10)")
        return str(v)
    if campo == "recebido":
        return _numero(v, "Valor do cashout", 0)
    if campo == "status":
        if v not in STATUS:
            raise Invalido("Status inválido")
        return v
    if campo == "inicio":
        if not v:
            return None
        try:
            return datetime.strptime(str(v)[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=T.BRT).isoformat()
        except ValueError:
            raise Invalido("Data inválida") from None
    if campo == "conta":  # id de uma conta da pessoa na casa ("" = a ★); a casa é conferida no _mexer
        return str(v or "")[:12]
    if campo in ("jogo", "mercado", "aposta", "casa", "tipster", "esporte", "obs"):
        return _texto(v, campo, tam=300 if campo == "obs" else 160)
    raise Invalido("Campo desconhecido")


def _mexer(b, mud, us=None):
    novo = {c: _validar(c, v) for c, v in mud.items()}
    if novo.get("status") == "cashout" and novo.get("recebido", b.get("recebido")) is None:
        raise Invalido("Falta: valor do cashout")
    if novo.get("casa"):
        novo["casa"] = T.casa_padrao(novo["casa"])
    if novo.get("tipster"):  # 08/12: "caçador" = "Caçador" (mesma grafia, 1ª letra maiúscula)
        novo["tipster"] = T.nome_tipster(us, novo["tipster"])
    if "conta" in novo:
        if novo["conta"] and not any(x["id"] == novo["conta"] for x in T.contas_da_casa(us or {}, novo.get("casa") or b.get("casa"))):
            raise Invalido("Essa conta não é dessa casa")
        if not novo["conta"]:  # "" = volta para a ★ da casa
            novo.pop("conta")
            b.pop("conta", None)
        b.pop("conta_lista", None)  # escolheu UMA conta: deixa de dividir entre várias
    elif "casa" in novo and b.get("conta"):
        b.pop("conta", None)  # mudou a casa: a conta era da casa antiga
        b.pop("conta_lista", None)
    for c, v in novo.items():
        if c == "valor":
            if v is None or not T.por_valor(b, v):
                b["valor"] = None
                b.pop("usd", None)
            b.pop("usd_auto", None)
        else:
            b[c] = v
        if c not in b["mao"]:
            b["mao"].append(c)
        if c == "inicio":
            b.pop("inicio_estimado", None)
    if "casa" in novo and "valor" not in novo:
        T.recontar(b)  # 14/12: valor das contas acompanha a casa nova
    if {"casa", "valor"} & set(novo):
        T.moeda_da_casa(b, us)  # casa cadastrada em dólar: a stake vai em dólar
    if {"mercado", "aposta", "jogo"} & set(novo):
        b.pop("leitura", None)  # print corrigido à mão: o resultado automático era do que foi lido
    if "mercado" in novo or "aposta" in novo:
        b["descricao"] = ": ".join(x for x in (b.get("mercado"), b.get("aposta")) if x) or "Aposta"
        if "descricao" not in b["mao"]:
            b["mao"].append("descricao")


def _recibos(ids):
    """Atualiza os recibos do Telegram depois de responder ao site."""
    def faz():
        for i in ids[:40]:
            with T._trava:
                d = T._ler()
            b = d["apostas"].get(i)
            if b and b.get("msg"):  # 17/12: o Telegram FORA da trava (só edita o recibo; não grava nada)
                T._recibo(d, i)
    if ids:
        threading.Thread(target=faz, daemon=True).start()


def _linha(i, b):
    return dict({c: b.get(c) for c in CAMPOS}, id=i, link=T.link_tip(b.get("tip")) or T.link_tip(b.get("tip_origem")) or b.get("link_post"),  # 10/12: post do Peixe/Caçador
 origem="cupula" if b.get("tip") else b.get("origem") or "manual", daTip=bool(b.get("tip") or b.get("leitura")), auto=bool(b.get("tip") or b.get("leitura")) and "status" not in b["mao"],
                **({"contas": b.get("contas"), "contasMax": T._contas(b)[0]} if T._contas(b) else {}),
                **({"outras": b["outras"]} if b.get("outras") else {}),
                **({"site": x["url"]} if b["status"] == "pendente" and (x := T.link_casa(b.get("tip_origem") or b.get("tip"))) else {}))


_hlin = {}  # usuário -> (apostas do histórico, linhas prontas, hash): o histórico é grande, monta uma vez por mudança


def _historico(u):
    h = T.historico(u)
    if not h:
        return [], ""
    if u not in _hlin or _hlin[u][0] is not h:
        lin = [_linha(i, b) for i, b in h.items() if not b.get("excluida")]
        _hlin[u] = (h, lin, _hash(json.dumps(lin, sort_keys=True)))
    return _hlin[u][1], _hlin[u][2]


def _planilha(d, u, hh_tem=None):
    """hh_tem: o histórico importado que a página já tem; se é o mesmo, ele não vai de novo (34 mil apostas = 22 MB)."""
    us = d["usuarios"][u]
    minhas = [_linha(i, b) for i, b in d["apostas"].items() if b["usuario"] == u and not b.get("excluida")]
    j = {"nome": us.get("nome"), "unidade": us.get("unidade"), "casas": T.CASAS, "apostas": minhas,
         "bancas": us.get("bancas") or {}, "bancas_fora": us.get("bancas_fora") or [], "contas": us.get("contas") or {}, "bancas_conta": us.get("bancas_conta") or {},
         "unidade_tipster": us.get("unidade_tipster") or {},
         "banco": us.get("banco"), "wallet": us.get("wallet"), "wallet_auto": bool(us.get("wallet_end")), "wallet_hist": (us.get("wallet_hist") or [])[-60:], "movs": us.get("movs") or [], "dolar": T._dolar.get(max(T._dolar)) if T._dolar else None}
    j["so_novas"] = T.superodds_novas(d, u)  # 20/12: aba 🎯 Central (superodds ainda não planilhadas)
    j["b"] = _pagina()
    hl, hh = _historico(u)
    j["v"] = _hash(json.dumps(j, sort_keys=True) + hh)[:16]
    if hl and hh == hh_tem:
        j["hist"] = "igual"
    else:
        j["apostas"] = hl + minhas
    j["hh"] = hh
    return j


_vivo = {"quando": None, "dados": {}}


def _ao_vivo(u):
    """{id da aposta: {situacao, barra, partida}} das apostas pendentes da pessoa com jogo em andamento."""
    arq = T.PASTA / "site" / "aovivo.json"
    try:
        quando = arq.stat().st_mtime
        if quando != _vivo["quando"]:
            _vivo.update(dados=json.loads(arq.read_text(encoding="utf-8")), quando=quando)
    except Exception:
        pass  # (trocando o arquivo: fica com o anterior)
    j, dos_prints = _vivo["dados"], __import__("track_print").VIVO
    try:  # 10/12: o ao vivo das apostas de print vem do serviço cupula (arquivo), não mais da memória deste processo
        arq2 = T.PASTA / "track_vivo.json"
        if time.time() - arq2.stat().st_mtime < 90:
            if arq2.stat().st_mtime != _vivo.get("q2"):
                _vivo.update(prints=json.loads(arq2.read_text(encoding="utf-8")), q2=arq2.stat().st_mtime)
            dos_prints = _vivo.get("prints") or {}
        else:
            dos_prints = {}
    except Exception:
        dos_prints = _vivo.get("prints") or dos_prints
    if time.time() - (_vivo["quando"] or 0) > 90:
        j = {}  # parado: melhor nada do que placar velho
    saida = {}
    apostas = T._ler_consulta()["apostas"]   # 29/12: só lê (era ~230 ms por pedido)
    tp = __import__("track_print")
    ult = _vivo.setdefault("pernas_ult", {})
    try:   # 29/12: green/red de cada perna (track_print.vigiar_pernas)
        arq4 = T.PASTA / "track_pernas_res.json"
        if arq4.stat().st_mtime != _vivo.get("q4"):
            _vivo.update(pres=json.loads(arq4.read_text(encoding="utf-8")), q4=arq4.stat().st_mtime)
    except Exception:
        pass
    pres = _vivo.get("pres") or {}
    for i, b in apostas.items():
        if b["usuario"] != u or b["status"] != "pendente" or b.get("excluida"):
            continue
        k = b.get("tip")
        # 29/12 (dono: "pode subir e liga os dados das pernas"): múltipla = todas as pernas, uma caixa cada (cartão do Evobo)
        try:
            pernas, _t = tp.pernas_da_aposta(b)
        except Exception:
            pernas = []
        if pernas:
            lista, alguma = [], False
            for n, p in enumerate(pernas):
                v = dos_prints.get(f"print:{i}#{n}")
                if v:
                    ult[f"{i}#{n}"] = v
                    alguma = True
                v = v or ult.get(f"{i}#{n}")
                part, br = (v or {}).get("partida") or {}, (v or {}).get("barra") or {}
                ini = (p.get("vinculo") or {}).get("inicio")
                antes = not v and (not ini or datetime.fromisoformat(ini).astimezone(timezone.utc) > datetime.now(timezone.utc))
                item = {"jogo": " x ".join(p.get("times") or []), "mercado": __import__("resultados").descricao(p),
                        "estado": "antes" if antes else "vivo" if dos_prints.get(f"print:{i}#{n}") else "fim", "inicio": ini,
                        "casa": part.get("casa"), "fora": part.get("fora"), "relogio": part.get("relogio"),
                        "rotulo": br.get("rotulo") or "", "situacao": (v or {}).get("situacao"),
                        "resultado": (pres.get(f"{i}#{n}") or {}).get("r"), "res_txt": (pres.get(f"{i}#{n}") or {}).get("txt")}
                if item["resultado"]:
                    item["estado"] = "fim"
                if br and br.get("tipo") == "vs" and br.get("h") is not None:   # 29/12: handicap ao vivo (placar dos dois lados)
                    item["vs"] = {x: br.get(x) for x in ("casa", "fora", "h", "a", "alvo", "handicap", "europeu", "rotulo")}
                if br and br.get("tipo") != "vs" and br.get("linha") is not None:
                    item.update(valor=br.get("valor"), linha=br.get("linha"), lado=br.get("lado"))
                lista.append(item)
            if alguma:
                saida[i] = {"situacao": "", "barra": None, "partida": None, "pernas": lista}
                continue
        if k and k in (j.get("situacao") or {}):
            saida[i] = {"situacao": j["situacao"][k], "barra": (j.get("barras") or {}).get(k), "partida": (j.get("partidas") or {}).get(k)}
        elif not k and f"print:{i}" in dos_prints:
            saida[i] = dos_prints[f"print:{i}"]
        elif not k and (pernas := sorted((c, v) for c, v in dos_prints.items() if c.startswith(f"print:{i}#"))):
            # 11/12: múltipla de vários jogos: as pernas que estão rolando, juntas
            saida[i] = {"situacao": " | ".join(f"Perna {int(c.split('#')[1]) + 1}: {v['situacao']}" for c, v in pernas),
                        "barra": next((v["barra"] for _, v in pernas if v.get("barra")), None),
                        "barras": [v["barra"] for _, v in pernas if v.get("barra")],
                        "partida": pernas[0][1].get("partida")}
            # 25/12 (dono: "não tem barras individuais aqui no celular não" — combo da Kalshi, 3 pernas do mesmo jogador):
            # uma barra por perna; e, se as pernas são do mesmo jogo, o placar aparece uma vez só
            if len({str((v.get("partida") or {}).get("id")) for _, v in pernas}) == 1 and pernas[0][1].get("partida"):
                fim = [str(v["situacao"]).split(" · ", 1) for _, v in pernas]
                if all(len(x) == 2 for x in fim):
                    saida[i]["situacao"] = fim[0][1]
    # 28/12 (dono: "coloca a linha de fechamento no Track do jeito do teste"): linha da casa no início do jogo (modelo_nba/fech_track)
    try:
        arq3 = T.PASTA / "modelo_nba" / "fech_track.json"
        if arq3.stat().st_mtime != _vivo.get("q3"):
            _vivo.update(fech=json.loads(arq3.read_text(encoding="utf-8")), q3=arq3.stat().st_mtime)
        ft = _fech_mod()
        for i in saida:
            r = (_vivo.get("fech") or {}).get(str(i))
            if r and r.get("fech") and (tx := ft.texto(r)):
                saida[i] = dict(saida[i], fech=tx, fech_v=ft.veredito(r))
    except Exception:
        pass
    return {"vivo": saida, "atualizado": j.get("atualizado")}


TELA = "https://150-230-229-46.sslip.io/tela/vnc.html?path=tela/websockify&autoconnect=1&resize=off"
SERVICOS = [("robo", "Robô"), ("cupula", "Cúpula"), ("cupula-track", "Track"), ("cupula-resultados", "Resultados"),
            ("cupula-nba", "NBA"), ("cupula-oddscup", "AutoTracker"), ("robo-bknav", "Navegador Betako"), ("robo-bkproxy", "Proxy Betako")]
_srv = {"t": 0.0, "v": {}}


def _saude(u):
    """28/12 (dono: "coloca no lugar da Central"): painel "Saúde do robô". Só leitura de arquivos e do systemd.
    Devolve {alertas: [{cor, tit, txt, link?}], casas: [...], logins: [...], servicos: [...]}; alerta = precisa do dono."""
    import subprocess
    from datetime import datetime as _dt
    agora = time.time(); al, casas = [], []
    hm = lambda t: _dt.fromtimestamp(t, T.BRT).strftime("%H:%M") if agora - t < 20 * 3600 else _dt.fromtimestamp(t, T.BRT).strftime("%d/%m %H:%M")
    def ha(t):
        m = (agora - t) / 60
        return f"há {m:.0f} min" if m < 60 else f"há {m / 60:.0f} h" if m < 48 * 60 else f"há {m / 1440:.0f} dias"
    rs = lambda v: "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    try:
        S = json.loads((T.PASTA / "robo_saude.json").read_text(encoding="utf-8"))
    except Exception:
        S = {}
    if not S or agora - S.get("t", 0) > 300:
        al.append(dict(cor="vermelho", tit="🤖 O robô parou de dar notícia", txt=f"Último sinal {ha(S['t']) if S else '— nunca'}. Eu religo assim que vir."))
    # última aposta de cada casa (as do robô na planilha do dono)
    ult = {}
    with T._trava:
        ap = T._ler()["apostas"]
    for b in ap.values():
        if b.get("usuario") != u or b.get("excluida") or not (b.get("robo") or str(b.get("origem") or "").startswith("AutoTracker")):
            continue
        k = re.sub(r"\s+", "", str(b.get("casa") or "").lower())
        if b.get("criada", "") > ult.get(k, {}).get("criada", ""):
            ult[k] = b
    uni = float(S.get("unidade") or 100)
    for k, nome in S.get("casas") or []:
        sv, fa = (S.get("saldos") or {}).get(k), (S.get("falha") or {}).get(k)
        lg = (S.get("login") or {}).get(k)
        cor, st = "verde", []
        if k == "betako":
            bq = (S.get("betako") or {}).get("bloqueio")
            if bq:
                cor = "vermelho"
                if bq.get("tipo") == "verificacao":
                    st.append("pediu a verificação do Cloudflare")
                    al.append(dict(cor="vermelho", tit="🛡️ Betako pediu a verificação do Cloudflare", link=TELA,
                                   txt=f"As apostas na Betako estão pausadas desde {hm(bq.get('desde') or agora)}. Toque em \"Confirme que é humano\"."))
                else:
                    st.append("bloqueando o servidor")
                    al.append(dict(cor="vermelho", tit="🛡️ Betako bloqueando o servidor", txt=f"Desde {hm(bq.get('desde') or agora)}. Apostas pausadas; tento de novo sozinho.", link=TELA))
            elif (S.get("betako") or {}).get("navegador") is False:
                cor = "vermelho"; st.append("navegador da Betako fechado")
                al.append(dict(cor="vermelho", tit="🛡️ Navegador da Betako fechado", txt="Sem ele a Betako não aposta. Ele volta sozinho; se não voltar em 10 min, eu olho."))
            else:
                st.append("Cloudflare ok")
        if lg is False:
            cor = "vermelho"; st.insert(0, "DESLOGOU")
            al.append(dict(cor="vermelho", tit=f"🔑 {nome} deslogou", txt="As tips dela não entram até logar de novo pela tela.", link=TELA))
        elif lg:
            st.insert(0, "logada")
        if fa and (not sv or sv[1] < fa) and agora - fa > 2 * 3600:
            cor = "amarelo" if cor == "verde" else cor; st.append(f"não consegui ler o saldo desde {hm(fa)}")
            al.append(dict(cor="amarelo", tit=f"⚠️ {nome}: saldo não lido desde {hm(fa)}", txt="As apostas continuam saindo. Se as apostas também falharem, eu aviso."))
        elif sv and sv[0] < 2 * uni and agora - sv[1] < 3 * 86400:
            cor = "amarelo" if cor == "verde" else cor; st.append("saldo baixo (menos de 2u)")
            al.append(dict(cor="amarelo", tit=f"💰 {nome}: saldo baixo — {rs(sv[0])}", txt="Dá para menos de 2 apostas de 1u. Recarregue quando puder."))
        if sv:
            st.append(f"saldo lido {ha(sv[1])}")
        b = ult.get(re.sub(r"\s+", "", nome.lower()))
        ua = None
        if b:
            try:
                ua = f"última aposta {ha(datetime.fromisoformat(b['criada']).timestamp())} · {rs(float(b.get('valor') or 0))} @{str(b.get('odd')).replace('.', ',')}"
            except Exception:
                ua = None
        if not sv and not b:
            continue
        casas.append(dict(nome=nome, cor=cor, saldo=rs(sv[0]) if sv else "—", st=" · ".join(st) or "ok", ult=ua or "sem aposta ainda"))
    logins = []
    try:
        import base64
        p_ = (T.PASTA / "autotracker_token.txt").read_text().strip().split(".")[1]
        exp = json.loads(base64.urlsafe_b64decode(p_ + "=" * (-len(p_) % 4)))["exp"]
        falta = exp - agora
        cor = "verde" if falta > 3 * 3600 else "amarelo" if falta > 0 else "vermelho"
        logins.append(dict(nome="AutoTracker", cor=cor, saldo="ok" if falta > 0 else "vencido",
                           st=f"vale até {hm(exp) if falta < 20 * 3600 else _dt.fromtimestamp(exp, T.BRT).strftime('%d/%m %H:%M')} · renova sozinho",
                           ult="renova quando faltar menos de 4 h"))
        if falta <= 0:
            al.append(dict(cor="vermelho", tit="🔑 Login do AutoTracker venceu", txt="O EV+ parou. Eu tento renovar sozinho; se não der, te peço para entrar."))
        elif falta < 2 * 3600:
            al.append(dict(cor="amarelo", tit="🔑 Login do AutoTracker vence logo", txt=f"Vence às {hm(exp)} e ainda não renovou sozinho."))
    except Exception:
        pass
    if agora - _srv["t"] > 30:
        v = {}
        for s_, _ in SERVICOS:
            try:
                v[s_] = subprocess.run(["systemctl", "is-active", s_], capture_output=True, text=True, timeout=5).stdout.strip() == "active"
            except Exception:
                v[s_] = None
        _srv.update(t=agora, v=v)
    servicos = [dict(nome=n, ok=_srv["v"].get(s_)) for s_, n in SERVICOS]
    for x in servicos:
        if x["ok"] is False:
            al.append(dict(cor="vermelho", tit=f"⛔ {x['nome']} parado", txt="Eu religo; se estiver parado há mais de 5 min, me chame."))
    return dict(alertas=al, casas=casas, logins=logins, servicos=servicos, atualizado=hm(S.get("t") or agora))


def _fech_mod():
    if "fmod" not in _vivo:
        import importlib.util
        sp = importlib.util.spec_from_file_location("fech_track", T.PASTA / "modelo_nba" / "fech_track.py")
        m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); _vivo["fmod"] = m
    return _vivo["fmod"]


_versao = {"quando": None, "b": ""}


def _pagina():
    """Versão da página (mudou = os painéis abertos recarregam sozinhos)."""
    try:
        arq = T.PASTA / "track_modelo.html"
        q = arq.stat().st_mtime
        if q != _versao["quando"]:
            _versao.update(quando=q, b=hashlib.sha256(arq.read_bytes()).hexdigest()[:12])
    except OSError:
        pass
    return _versao["b"]


def _esperar(u, v, hh=None):
    """A página fica pendurada aqui e recebe a planilha no instante em que ela muda (ou a mesma, depois de 25 s)."""
    # 28/11 (bot do Telegram lento): antes remontava a planilha inteira a cada 5 s SEGURANDO a trava das gravações (a do
    # Bika leva 0,8 s e tem 23 MB) -> cada alteração pelo bot esperava a fila. Agora só remonta quando houve gravação e
    # fora da trava; a cada 20 s remonta de qualquer jeito (o que muda sem gravar, ex.: cotação).
    # 18/12 (dono: "tá demorando muito pra aparecer no painel depois que chega no bot"): aposta gravada por OUTRO serviço
    # (leitor/likes no cupula) não mexia no contador deste processo -> só aparecia na remontagem de 20 s. Agora o sinal
    # inclui a versão do banco (consulta leve), conferida a cada 1 s.
    fim = time.time() + 25
    feito, quando = None, 0

    def sinal():
        try:
            return (T.GRAVACOES[0], T._banco().versao() if T.BANCO_TRACK else 0, T.so_versao())
        except Exception:
            return (T.GRAVACOES[0], 0, "")
    while True:
        g = sinal()
        if g != feito or time.time() - quando > 20:
            j = _planilha(T._ler(), u, hh)
            feito, quando = g, time.time()
            if j["v"] != v:
                return j
        if time.time() >= fim:
            return {"v": j["v"], "b": j["b"]}  # nada mudou: não manda a planilha de novo
        with T._mudou:
            if T.GRAVACOES[0] == g[0]:
                T._mudou.wait(min(1, max(0.1, fim - time.time())))


def _meta_central(con):
    # Uma consulta com a mesma sessão e os mesmos usuários da leitura completa.
    return {k: json.loads(v) for k, v in con.execute(
        "SELECT chave,dados FROM meta WHERE chave IN ('usuarios','sessoes')")}


def _contas_central(u, i, p):
    lista = p.get("lista")
    if not isinstance(lista, list) or not lista or not all(isinstance(x, str) for x in lista):
        raise Invalido("Escolha pelo menos uma conta")
    with T._trava:
        banco = T._banco()
        con = banco._con()
        banco._begin(con)
        try:
            linha = con.execute("SELECT dados FROM linhas WHERE chave=?", (i,)).fetchone()
            b = json.loads(linha[0]) if linha else {}
            if b.get("usuario") != u or b.get("excluida") or b.get("status") != "pendente":
                raise Invalido("Aposta indisponível. Atualize a página.")
            if b.get("casa") != p.get("casa_central"):
                raise Invalido("A casa mudou. Atualize a página.")
            us = json.loads(con.execute("SELECT dados FROM meta WHERE chave='usuarios'").fetchone()[0]).get(u)
            if us is None:
                raise Invalido("Usuário não encontrado")
            validas = {c["id"] for c in T.contas_da_casa(us, b["casa"]) if c.get("ativa") is not False}
            if not set(lista) <= validas or len(set(lista)) != len(lista):
                raise Invalido("Contas inválidas. Atualize a página.")
            antes = copy.deepcopy(b)
            T.marcar_contas(b, lista)
            mudou = b != antes
            if mudou:
                con.execute("UPDATE linhas SET dados=? WHERE chave=?", (json.dumps(b, ensure_ascii=False), i))
                if con.execute("UPDATE controle SET versao=versao+1 WHERE id=1").rowcount != 1:
                    raise RuntimeError("Versão indisponível")
            resposta = {"parcial": True, "apostas": [_linha(i, b)]}
        except BaseException:
            banco._fim(con, ok=False)
            raise
        banco._fim(con)
        if mudou:
            with T._mudou:
                T.GRAVACOES[0] += 1
                T._mudou.notify_all()
    if mudou and b.get("msg"):
        _recibos([i])
    return resposta


def _editar_atualizar(u, p):
    """Edição de lançamentos existentes. Mesma validação do editor completo."""
    ids, campos = p.get("ids"), p.get("campos")
    if not isinstance(ids, list) or not 1 <= len(ids) <= 100 or not all(
            isinstance(i, str) and i.isdigit() for i in ids):
        raise Invalido("Seleção inválida")
    if not isinstance(campos, dict) or not campos or not set(campos) <= {
            "odd", "valor", "casa", "conta", "status", "recebido"}:
        raise Invalido("Campos inválidos")
    ids = list(dict.fromkeys(ids))
    antes, linhas, recibos = {}, [], []
    with T._trava:
        banco = T._banco()
        con = banco._con()
        banco._begin(con)
        try:
            us = json.loads(con.execute("SELECT dados FROM meta WHERE chave='usuarios'").fetchone()[0]).get(u)
            if us is None:
                raise Invalido("Usuário não encontrado")
            mudou = False
            for i in ids:
                row = con.execute("SELECT dados FROM linhas WHERE chave=?", (i,)).fetchone()
                b = json.loads(row[0]) if row else {}
                if b.get("usuario") != u or b.get("excluida"):
                    raise Invalido("Aposta não encontrada")
                antes[i] = copy.deepcopy(b)
                _mexer(b, campos, us)
                # Espelha a normalização das linhas alteradas em track._gravar.
                if b.get("casa"):
                    b["casa"] = T.casa_padrao(b["casa"]) or b["casa"]
                if b["status"] == "pendente":
                    b.pop("liquidada", None)
                    b.pop("liq_status", None)
                elif b.get("liq_status") != b["status"]:
                    b["liquidada"], b["liq_status"] = T._agora(), b["status"]
                if b != antes[i]:
                    con.execute("UPDATE linhas SET dados=? WHERE chave=?", (json.dumps(b, ensure_ascii=False), i))
                    mudou = True
                    if b.get("msg"):
                        recibos.append(i)
                linhas.append(_linha(i, b))
            if mudou and con.execute("UPDATE controle SET versao=versao+1 WHERE id=1").rowcount != 1:
                raise RuntimeError("Versão indisponível")
        except BaseException:
            banco._fim(con, ok=False)
            raise
        banco._fim(con)
        _desfazer[u] = antes
        if mudou:
            with T._mudou:
                T.GRAVACOES[0] += 1
                T._mudou.notify_all()
    if recibos:
        _recibos(recibos)
    return {"edicao_parcial": True, "apostas": linhas}


def _acao(u, nome, p):
    if nome == "editar" and p.get("atualizar") is True and T.BANCO_TRACK:
        return _editar_atualizar(u, p)
    if nome == "conta_lista" and p.get("central") is True and T.BANCO_TRACK:
        ids = p.get("ids")
        if not isinstance(ids, list) or len(ids) != 1 or not isinstance(ids[0], str) or not ids[0].isdigit():
            raise Invalido("Aposta inválida")
        return _contas_central(u, ids[0], p)
    with T._trava:
        d = T._ler()
        if nome == "planilha":
            return _planilha(d, u, p.get("hh"))
        ids = list(dict.fromkeys(str(i) for i in (p.get("ids") or [])))
        H = None  # histórico importado: entra junto só para a ação e volta para o arquivo dele no fim
        if any(i.startswith("h") for i in [*ids, *(_desfazer.get(u) or {})]):
            H = copy.deepcopy(T.historico(u))
            d["apostas"].update(H)
        if len(ids) > 5000:
            raise Invalido("Muitas apostas de uma vez (máximo 5.000)")
        if any((d["apostas"].get(i) or {}).get("usuario") != u for i in ids):
            raise Invalido("Aposta não encontrada")
        if nome == "editar":
            if not ids or not isinstance(p.get("campos"), dict):
                raise Invalido("Nada para mudar")
            antes = {i: copy.deepcopy(d["apostas"][i]) for i in ids}
            for i in ids:
                _mexer(d["apostas"][i], p["campos"], d["usuarios"][u])
            _desfazer[u] = antes
        elif nome == "desfazer_edicao":  # volta a última edição (em massa ou não) desta pessoa
            ids = []
            for i, b in (_desfazer.pop(u, None) or {}).items():
                atual = d["apostas"].get(i)
                if atual and not atual.get("excluida"):
                    d["apostas"][i] = dict(b, msg=atual.get("msg")) if atual.get("msg") else b
                    ids.append(i)
        elif nome == "seguir":  # volta a seguir o resultado da Cúpula
            tips = T.r._ler()["tips"]
            for i in ids:
                b = d["apostas"][i]
                t = tips.get(b["tip"])
                if t:
                    b["mao"] = [m for m in b["mao"] if m not in ("status", "recebido")]
                    b["status"] = t["status"] if t.get("status") in T.FRACAO else "pendente"
                elif b.get("leitura"):
                    b["mao"] = [m for m in b["mao"] if m not in ("status", "recebido")]
                    b["status"] = "pendente"
                    b.pop("conferir", None)
        elif nome == "contas":  # 99play em várias contas (08/12): stake = contas x valor por conta, igual ao botão do recibo
            for i in ids:
                b, c = d["apostas"][i], T._contas(d["apostas"][i])
                if not c:
                    raise Invalido("Só para apostas da 99play")
                n = max(1, min(int(_numero(p.get("n"), "Contas", 1, True)), c[0]))
                b.pop("conta_lista", None)  # (número de contas: volta para as N primeiras)
                b["contas"], b["valor"] = n, round(n * c[1], 2)
                if "valor" not in b["mao"]:
                    b["mao"].append("valor")
        elif nome == "outra":  # 09/12: casa do aviso "Mesma aposta em outras casas" (igual aos botões do recibo)
            for i in ids:
                b = d["apostas"][i]
                if not b.get("outras"):
                    raise Invalido("Essa aposta não veio do aviso de outras casas")
                T._outra_casa(d, i, max(0, min(int(_numero(p.get("n"), "Casa", 0, True)), len(b["outras"]) - 1)))
        elif nome == "excluir":
            for i in ids:
                d["apostas"][i]["excluida"] = T._agora()
        elif nome == "desfazer":
            for i in ids:
                d["apostas"][i].pop("excluida", None)
        elif nome == "nova":
            c = p.get("campos") or {}
            if not isinstance(c, dict):
                raise Invalido("Dados inválidos")
            for k, rot in (("aposta", "aposta"), ("odd", "odd"), ("valor", "stake")):
                _texto(c.get(k), rot, True)
            if len([1 for b in d["apostas"].values() if b["usuario"] == u]) > 20000:
                raise Invalido("Planilha cheia")
            b = {"usuario": u, "tip": None, "criada": T._agora(), "mao": [], "status": "pendente",
                 "unidade": d["usuarios"][u].get("unidade")}
            _mexer(b, c, d["usuarios"][u])
            d["seq"] += 1
            d["apostas"][str(d["seq"])] = b
        elif nome == "banca":
            try:
                T.mov_banca(d, u, p.get("tipo"), p.get("casa"), (T.valor_dinheiro(p.get("valor")) if T.valor_dinheiro(p.get("valor")) is not None else _numero(p.get("valor"), "Valor", 0, True)), p.get("obs"),
                            moeda=p.get("moeda"), conta=str(p.get("conta") or "")[:12] or None)
            except ValueError:
                raise Invalido("Confira a casa e o valor") from None
        elif nome == "conta":  # 18/12: contas na mesma casa (nova / renomear / favorita / ativa / apagar)
            try:
                T.contas_acao(d, u, p)
            except ValueError as ex:
                raise Invalido(str(ex)) from None
        elif nome == "conta_lista":  # aposta dividida entre várias contas da casa (ex.: 99play em 4 contas)
            for i in ids:
                b = d["apostas"][i]
                validas = {x["id"] for x in T.contas_da_casa(d["usuarios"][u], b.get("casa"))}
                lista = [str(x) for x in (p.get("lista") or []) if str(x) in validas]
                if not lista:
                    raise Invalido("Escolha pelo menos uma conta")
                T.marcar_contas(b, lista)  # 20/12 (Central de apostas): superodd = contas marcadas x limite
        elif nome == "so_pegar":  # 20/12: Central — superodd ainda não planilhada, nas contas tocadas
            try:
                ids = [T.pegar_superodd(d, u, str(p.get("chave") or ""), str(p.get("origem") or ""), p.get("lista") or [])]
            except ValueError as ex:
                raise Invalido(str(ex)) from None
        elif nome == "so_fora":  # 20/12: Central — "não vou pegar" (some da lista)
            us = d["usuarios"][u]
            us["so_fora"] = ((us.get("so_fora") or []) + [str(p.get("id") or "")[:120]])[-300:]
        elif nome == "banca_esconder":  # 21/12: tira da aba Bancas uma casa sem saldo; apostas e lançamentos ficam guardados
            us, casa = d["usuarios"][u], str(p.get("casa") or "").strip()[:40]
            if casa and casa not in (us.get("bancas_fora") or []):
                us["bancas_fora"] = ((us.get("bancas_fora") or []) + [casa])[-200:]
        elif nome == "banca_apagar":
            us = d["usuarios"][u]
            if p.get("mov"):
                us["movs"] = [m for m in us.get("movs") or [] if m["id"] != p["mov"]]
            elif p.get("casa"):
                (us.get("bancas") or {}).pop(str(p["casa"]), None)
                us["movs"] = [m for m in us.get("movs") or [] if m["casa"] != p["casa"]]
        elif nome == "unidade_tipster":  # 18/12: unidade própria de um tipster (valor vazio = volta ao normal)
            try:
                v = p.get("valor")
                T.unidade_tipster(d["usuarios"][u], p.get("tipster"), None if v in (None, "") else _numero(v, "Unidade", 0.01, True))
            except ValueError as ex:
                raise Invalido(str(ex)) from None
        elif nome == "unidade":
            d["usuarios"][u]["unidade"] = _numero(p.get("valor"), "Unidade", 0.01, True)
        elif nome == "sair_de_tudo":
            sair_de_tudo(d, u)
        else:
            raise Invalido("Ação desconhecida")
        if H is not None:
            T.gravar_historico(u, {i: d["apostas"].pop(i) for i in list(d["apostas"]) if i.startswith("h")})
        T._gravar(d)
        if nome in ("editar", "desfazer_edicao", "seguir", "excluir", "desfazer", "contas", "outra", "conta_lista"):
            _recibos(ids)
        return _planilha(d, u, p.get("hh"))


def _token_autotracker(p):
    """Token novo do AutoTracker vindo do favorito do dono (a senha do favorito fica em autotracker_chave.txt)."""
    import hmac
    import autotracker as AT
    try:
        certa = AT.ARQ_CHAVE.read_text().strip()
    except OSError:
        return 503, {"erro": "favorito ainda não configurado no servidor"}
    if not certa or not hmac.compare_digest(str(p.get("chave") or ""), certa):
        time.sleep(2)
        return 403, {"erro": "favorito errado (senha não confere)"}
    try:
        v = AT.trocar_token(str(p.get("token") or ""))
    except ValueError as ex:
        return 400, {"erro": str(ex)}
    return 200, {"ok": True, "vale_ate": v.astimezone(T.BRT).strftime("%d/%m %H:%M") if v else None}


# ---------------------------------------------------------------- servidor
class Site(BaseHTTPRequestHandler):
    server_version = "track"
    sys_version = ""
    timeout = 20

    def log_message(self, *a):
        pass

    def _responder(self, cod, obj, cookie=None):
        corpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(cod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie is not None:
            chave, idade = cookie
            self.send_header("Set-Cookie", f"track={chave}; Path=/track/; Max-Age={idade}; HttpOnly; Secure; SameSite=Lax")
        self.end_headers()
        self.wfile.write(corpo)

    def _quem(self, central=False):
        # cookie; se o navegador perdeu o cookie (navegador de dentro do Telegram, 25/11), a cópia que a página guardou
        m = re.search(r"(?:^|;\s*)track=([\w-]{20,80})", self.headers.get("Cookie") or "") or             re.fullmatch(r"([\w-]{20,80})", self.headers.get("X-Chave") or "")
        if not m:
            return None, None
        h = _hash(m.group(1))
        d = _meta_central(T._banco()._con()) if central and T.BANCO_TRACK else T._ler()  # 19/12: só leitura (cópia consistente do banco): sem a trava, o clique não espera a volta das tips
        s = d.get("sessoes", {}).get(h)
        if not s or s["ate"] < time.time() or s["u"] not in d["usuarios"]:
            return None, None
        return (s["u"], h) if T.liberado(s["u"]) else (None, None)  # (fora da trava: pode consultar o Telegram)

    def do_GET(self):
        self._responder(405, {"erro": "use POST"})

    def do_POST(self):
        try:
            # o cabeçalho próprio só sai do nosso site (outro site não consegue mandar sem permissão do navegador)
            if self.headers.get("X-Track") != "1":
                return self._responder(403, {"erro": "pedido recusado"})
            tam = int(self.headers.get("Content-Length") or 0)
            if not 0 <= tam <= 65536:
                return self._responder(413, {"erro": "grande demais"})
            p = json.loads(self.rfile.read(tam) or b"{}")
            if not isinstance(p, dict):
                raise Invalido("Dados inválidos")
            nome = self.path.split("?")[0].rsplit("/", 1)[-1]
            if nome == "autotracker-token":  # 03/12: favorito do dono no Chrome -> página autotracker-token.html
                return self._responder(*_token_autotracker(p))
            if nome == "entrar":
                chave = _entrar(p.get("codigo"))
                if not chave:
                    return self._responder(401, {"erro": "Código errado ou vencido. Peça outro ao bot com /painel."})
                return self._responder(200, {"ok": True, "chave": chave}, (chave, SESSAO_DIAS * 86400))
            u, sessao = self._quem((nome == "conta_lista" and p.get("central") is True) or
                                   (nome == "editar" and p.get("atualizar") is True))
            if not u:
                return self._responder(401, {"erro": "entre de novo"})
            if nome == "oddscup":  # painel OddsCup (30/11): mesmo login do Track, só membro do grupo
                import oddscup
                return self._responder(200, oddscup.dados())
            if nome in ("nba", "nba_rot"):  # 21/12: site de NBA (/track/nba/), só para o dono; os dados vêm prontos do cupula-nba
                if str(u) != "1358662817":
                    return self._responder(403, {"erro": "Página só do dono por enquanto."})
                pasta = T.PASTA / "modelo_nba"
                try:
                    if nome == "nba":
                        d = json.loads((pasta / "site.json").read_text(encoding="utf-8"))
                        return self._responder(200, d if d["v"] != p.get("v") else {"v": d["v"]})
                    time_ = str(p.get("time") or "")
                    if not re.fullmatch(r"[A-Z]{3}", time_):
                        return self._responder(400, {"erro": "Time errado"})
                    return self._responder(200, {"d": json.loads((pasta / "rot" / f"{time_}.json").read_text(encoding="utf-8"))})
                except (OSError, ValueError):
                    return self._responder(404, {"erro": "Ainda não tenho esses dados. Tente em alguns minutos."})
            if nome == "saude":  # 28/12: aba "Saúde do robô" (no lugar da Central), só para o dono
                if str(u) != "1358662817":
                    return self._responder(403, {"erro": "Só do dono."})
                return self._responder(200, _saude(str(u)))
            if nome in ("jogos", "jogo"):  # 11/12: aba "Jogos do dia" (365scores, só leitura)
                import jogos_dia
                if nome == "jogos":
                    dia = str(p.get("dia") or "")
                    if dia and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dia):
                        raise Invalido("Data inválida")
                    return self._responder(200, jogos_dia.lista(u, dia or None, str(p.get("esporte") or "futebol")))
                return self._responder(200, jogos_dia.detalhe(u, int(p.get("id"))))
            if nome == "sair":
                with T._trava:
                    d = T._ler()
                    d.get("sessoes", {}).pop(sessao, None)
                    T._gravar(d)
                return self._responder(200, {"ok": True}, ("", 0))
            self._responder(200, _esperar(u, str(p.get("v")), p.get("hh")) if nome == "espera" else
                            _ao_vivo(u) if nome == "vivo" else _acao(u, nome, p))
        except (BrokenPipeError, ConnectionResetError):
            pass  # fechou a página
        except Invalido as ex:
            self._responder(400, {"erro": str(ex)})
        except (ValueError, TypeError, AttributeError):
            self._responder(400, {"erro": "Dados inválidos"})
        except Exception as ex:
            T.log.error(f"Track web: {type(ex).__name__}: {ex}")
            self._responder(500, {"erro": "Erro no servidor. Tente de novo."})


def ligar():
    pasta = T.PASTA / "site" / "track"
    pasta.mkdir(parents=True, exist_ok=True)
    for velha in pasta.iterdir():  # páginas do 1º modelo (uma pasta secreta por pessoa): não existem mais
        if velha.is_dir() and re.fullmatch(r"[0-9a-f]{32}", velha.name):
            shutil.rmtree(velha, ignore_errors=True)
    tmp = pasta / "index.tmp"
    tmp.write_text((T.PASTA / "track_modelo.html").read_text(encoding="utf-8"), encoding="utf-8")
    tmp.replace(pasta / "index.html")
    tmp = pasta / "tk.tmp"  # 03/12: página que recebe o token do AutoTracker pelo favorito do Chrome
    tmp.write_text((T.PASTA / "autotracker_token.html").read_text(encoding="utf-8"), encoding="utf-8")
    tmp.replace(pasta / "autotracker-token.html")
    oc = pasta / "oddscup"  # OddsCup (30/11): /track/oddscup/ — o cookie do Track vale aqui também
    oc.mkdir(exist_ok=True)
    # 02/12: o modelo depende da FONTE do OddsCup — "autotracker" (clone do AutoTracker) ou "proprio" (pipeline antigo)
    try:
        import oddscup
        modelo = "oddscup_modelo.html" if getattr(oddscup, "FONTE", "autotracker") == "autotracker" else "oddscup_modelo_proprio.html"
    except Exception:
        modelo = "oddscup_modelo.html"
    tmp = oc / "index.tmp"
    tmp.write_text((T.PASTA / modelo).read_text(encoding="utf-8"), encoding="utf-8")
    tmp.replace(oc / "index.html")
    for tentativa in range(30):  # 10/12: serviço próprio — ao reiniciar junto, a porta pode ainda estar com o processo antigo
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", PORTA), Site)
            break
        except OSError:
            time.sleep(2)
    else:
        raise RuntimeError(f"Track: porta {PORTA} ocupada")
    srv.serve_forever()
