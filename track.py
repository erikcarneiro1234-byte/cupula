"""
Cúpula Track (25/11/2026): planilha de cada membro, pelo bot @CupulaTrack_bot.
👍 numa tip do grupo = planilha na hora (odd/casa da tip, valor = unidades x unidade da pessoa); tirou o 👍 = sai, se ainda
estiver pendente. Recibo silencioso no privado com os botões de ajuste. O resultado acompanha a tip (e as correções dela).
Aberto a todos os MEMBROS do grupo (25/11; quem sai do grupo perde o acesso). O bot NUNCA escreve no grupo (só no privado de quem tocou em Começar).
Chave em track_token.txt (não vai para o git); dados em cupula_track.json.
"""
import html
import json
import logging
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import cupula
import resultados as r
import seguro

PASTA = Path(__file__).resolve().parent
ARQ = PASTA / "cupula_track.json"
CHAVE = PASTA / "track_token.txt"
URL = "https://150-230-229-46.sslip.io/track/"  # painel na web (track_web.py)
ESPERA_TIP = 48 * 3600  # 👍 em mensagem ainda não lida: espera a tip ser registrada
BRT = timezone(timedelta(hours=-3))
CASAS = ["CopaWin", "Cloudbet", "Stake", "99play", "1win", "Kalshi", "LuckVolt", "BingoEmCasa", "Shuffle", "Velvetspin",
         "BC.Game", "Golazo", "MyStake"]
FRACAO = {"green": 1, "meio_green": 0.5, "devolvida": 0, "meio_red": -0.5, "red": -1}
NOME_STATUS = {"pendente": "⏳ Pendente", "green": "✅ Green", "meio_green": "✅ Meio green", "devolvida": "↩️ Devolvida",
               "meio_red": "❌ Meio red", "red": "❌ Red", "cashout": "💸 Cashout"}
log = logging.getLogger("track")
class _TravaTrack:
    """10/12 (bot separado em serviços): o Track é gravado por 2 processos (cupula = 👍 do Águas/Ivibet do Peixe;
    cupula-track = bot e painel). RLock dentro do processo + flock no arquivo entre processos (Linux; no PC só o RLock)."""
    def __init__(self):
        self._r, self._n, self._f = threading.RLock(), 0, None

    def __enter__(self):
        self._r.acquire()
        self._n += 1
        if self._n == 1:
            try:
                import fcntl
                arq = Path(__file__).resolve().parent / "track.lock"
                try:
                    self._f = open(arq, "a")
                except PermissionError:  # criado por um script com sudo: ler basta para o flock
                    self._f = open(arq, "r")
                fcntl.flock(self._f, fcntl.LOCK_EX)
            except ImportError:
                self._f = None
        return self

    def __exit__(self, *a):
        self._n -= 1
        if self._n == 0 and self._f:
            try:
                import fcntl
                fcntl.flock(self._f, fcntl.LOCK_UN)
            finally:
                self._f.close()
                self._f = None
        self._r.release()

    acquire = lambda self, *a, **k: self.__enter__() and True
    release = lambda self: self.__exit__()


_trava = _TravaTrack()
_mudou = threading.Condition()
_digitando = {}  # usuário -> (id da aposta ou None, campo): o próximo texto dele responde isso


from contextlib import contextmanager

_http_track = threading.local()


def _api(metodo, **dados):
    """A exceção do requests traz a chave na URL: nunca deixar ela subir para o log."""
    try:
        if not hasattr(_http_track, "sessao"):
            _http_track.sessao = requests.Session()
        resp = _http_track.sessao.post(f"https://api.telegram.org/bot{CHAVE.read_text().strip()}/{metodo}", json=dados,
                             timeout=20 + dados.get("timeout", 0)).json()
    except Exception as ex:
        raise RuntimeError(f"Telegram {metodo}: {type(ex).__name__}") from None
    if not resp.get("ok"):
        raise RuntimeError(f"Telegram {metodo}: {resp.get('description')}")
    return resp["result"]


BANCO_TRACK = True  # 06/12 ligado (Erik). 03/12: True = apostas no banco SQLite (cupula_track.db, banco.py); o JSON vira exportação.
#                      Ligar/desligar só com o serviço PARADO (desligar: rode antes _banco().exportar_json(forcar=True)).
_BANCO = None


def _banco():
    global _BANCO
    if _BANCO is None or _BANCO.json != ARQ:
        _BANCO = __import__("banco").Colecao(ARQ, "apostas", padrao={"usuarios": {}, "apostas": {}, "espera": {}, "seq": 0})
    return _BANCO


def _ler_consulta():
    """29/12: só para LER (não mexa no que volta): mesmo objeto enquanto o banco não muda (ler() custa ~230 ms)."""
    return _banco().ler_consulta() if BANCO_TRACK else _ler()


def _ler():
    if BANCO_TRACK:
        return _banco().ler()
    if not ARQ.exists():
        return {"usuarios": {}, "apostas": {}, "espera": {}, "seq": 0}
    return json.loads(ARQ.read_text(encoding="utf-8"))


HIST = PASTA / "track_historico"  # histórico importado (ex.: SharkTrack inteiro): um arquivo por pessoa, fora do principal
_hist = {}  # usuário -> (mtime, apostas)


def historico(u):
    """Apostas antigas importadas da pessoa ({id "h…": aposta}); lidas só quando o arquivo muda. Não mexa no que volta."""
    arq = HIST / f"{u}.json"
    try:
        q = arq.stat().st_mtime
    except OSError:
        return {}
    if u not in _hist or _hist[u][0] != q:
        _hist[u] = (q, json.loads(arq.read_text(encoding="utf-8")))
    return _hist[u][1]


def gravar_historico(u, apostas):
    HIST.mkdir(exist_ok=True)
    seguro.gravar_json(HIST / f"{u}.json", apostas, ensure_ascii=False)
    _hist.pop(u, None)
    with _mudou:
        _mudou.notify_all()


def _normalizar_recibo(b):
    # 16/12 (dono): um nome só por casa, venha a aposta de onde vier (print, 👍, painel, robôs): "TrunfoBet"/"Trunfo" ->
    # Trunfobet, "ODDSTURBO" -> Oddsturbo, "Copa Win" -> CopaWin
    if b.get("casa") and (c := casa_padrao(b["casa"])) and c != b["casa"]:  # 17/12: todas (Mystake/MyStake, Velvet Spin...)
        b["casa"] = c
    if b["status"] == "pendente":
        b.pop("liquidada", None)
        b.pop("liq_status", None)
    elif b.get("liq_status") != b["status"]:
        b["liquidada"], b["liq_status"] = _agora(), b["status"]


def _gravar(d):
    for b in d["apostas"].values():
        _normalizar_recibo(b)
    # 17/12 (dono: "padronizar o nome das casas"): as BANCAS também, um nome por casa ("TrunfoBet"/"Trunfopt" -> Trunfobet,
    # "br365" -> Br365, "Chute da sorte" -> ChuteDaSorte); com duas da mesma casa fica a configurada por último
    for us in d.get("usuarios", {}).values():
        bs = us.get("bancas") or {}
        if not bs or all(casa_padrao(k) == k for k in bs):
            continue
        novas = {}
        for k, v in sorted(bs.items(), key=lambda kv: str((kv[1] or {}).get("desde") or "")):
            novas[casa_padrao(k) or k] = v
        us["bancas"] = novas
    if BANCO_TRACK:  # grava só as apostas que mudaram
        _banco().gravar(d)
    else:
        seguro.gravar_json(ARQ, d, ensure_ascii=False)
    with _mudou:  # avisa as páginas abertas na hora (track_web: ação "espera")
        GRAVACOES[0] += 1
        _mudou.notify_all()


GRAVACOES = [0]  # nº de gravações: a página aberta só remonta a planilha quando ele muda (28/11: lentidão)


def _rs(v):
    return f"R${v:,.2f}".replace(",", "x").replace(".", ",").replace("x", ".")


def _num(texto):
    t = (texto or "").lower().replace("r$", "").replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if 0 < v < 1e7 else None  # (nan e infinito também ficam de fora)


_dolar = {}  # dia -> cotação já publicada


def dolar(dia=None):
    """Dólar do dia (PTAX venda do Banco Central, a mesma que o SharkTrack usa). Antes da publicação (~13h), fim de semana e
    feriado: a última publicada. None se o Banco Central não responder e não houver nenhuma guardada."""
    dia = dia or datetime.now(BRT).date()
    if dia in _dolar:
        return _dolar[dia]
    try:
        resp = requests.get("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoDolarPeriodo(dataInicial=@a,dataFinalCotacao=@b)"
                            f"?@a='{dia - timedelta(days=10):%m-%d-%Y}'&@b='{dia:%m-%d-%Y}'&$format=json", timeout=8).json()["value"]
        for x in resp:
            _dolar[datetime.fromisoformat(x["dataHoraCotacao"][:10]).date()] = round(float(x["cotacaoVenda"]), 4)
    except Exception as ex:
        log.error(f"Track: cotação do dólar ({type(ex).__name__})")
    antes = [d for d in _dolar if d <= dia]
    valor = _dolar[max(antes)] if antes else None
    if valor and dia < datetime.now(BRT).date():
        _dolar[dia] = valor  # dia passado sem cotação (fim de semana): não muda mais
    return valor


def dinheiro(texto, dia=None):
    """"85" / "R$ 85,00" -> (85.0, None, None) · "US$ 10" / "10 usdt" -> (58.83, 10.0, 5.8825) · None se não entender."""
    t = (texto or "").strip().lower()
    num = re.sub(r"us\$|u\$|\$|usdt|usdc|usd|d[oó]lar(?:es)?|r\s*\$|\s", "", t)
    v = _num(num)
    if not v:
        return None
    if re.match(r"r\s*\$", t) or not re.search(r"\$|usd|d[oó]lar", t):
        return v, None, None
    cot = dolar(dia)
    return (round(v * cot, 2), v, cot) if cot else None


def por_valor(b, texto):
    """Põe a stake na aposta (em reais ou dólar). False se não entender."""
    x = dinheiro(texto, datetime.fromisoformat(b["criada"]).astimezone(BRT).date())
    if not x:
        return False
    b["valor"] = x[0]
    b.pop("usd", None)
    b.pop("cotacao", None)
    if x[1]:
        b["usd"], b["cotacao"] = x[1], x[2]
    return True


def moeda_da_casa(b, us):
    """Casa que a pessoa cadastrou em dólar (aba Bancas): a stake vai para a planilha em dólar, pela cotação do dia em que
    foi planilhada (26/11: pedido do dono). Dólar que a pessoa digitou ("US$ 10") fica como está."""
    bancas = (us or {}).get("bancas") or {}
    casa = (b.get("casa") or "").lower()
    usd = next((v.get("moeda") == "USD" for k, v in bancas.items() if k.lower() == casa), False)
    if b.get("usd") and not b.get("usd_auto"):
        return
    if not usd or not b.get("valor"):
        if b.pop("usd_auto", None):
            b.pop("usd", None)
            b.pop("cotacao", None)
        return
    cot = b.get("cotacao") if b.get("usd_auto") else None
    cot = cot or dolar(datetime.fromisoformat(b["criada"]).astimezone(BRT).date())
    if cot:
        b["usd"], b["cotacao"], b["usd_auto"] = round(b["valor"] / cot, 2), cot, True


def _cambio(b):
    """" (US$10,00 × R$5,8825)" quando a aposta foi em dólar."""
    if not b.get("usd") or not b.get("cotacao"):
        return ""
    return f" (US${_rs(b['usd'])[2:]} × dólar R${b['cotacao']:.4f})".replace(".", ",") if b["usd"] < 1000 else \
        f" (US${_rs(b['usd'])[2:]} × dólar R${str(round(b['cotacao'], 4)).replace('.', ',')})"


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_membros = {}  # usuário -> (é membro?, quando conferi)


def liberado(u):
    """É membro do grupo da Cúpula? (confere no Telegram, vale 10 min; falha de conexão = vale a última resposta)"""
    u = str(u)
    antes = _membros.get(u)
    if antes and time.time() - antes[1] < 600:
        return antes[0]
    ok = None
    for tentativa in range(2):
        try:
            m = _api("getChatMember", chat_id=cupula.GRUPO, user_id=int(u))
            ok = m.get("status") in ("creator", "administrator", "member") or (m.get("status") == "restricted" and bool(m.get("is_member")))
            break
        except RuntimeError as ex:
            if "not found" in str(ex).lower() or "participant" in str(ex).lower() or "invalid" in str(ex).lower():
                ok = False
                break
            log.warning(f"Track: getChatMember {u} falhou ({ex})")
        except Exception as ex:  # rede (09/12: logo depois de reiniciar, o dono levou "só para membros" no print)
            log.warning(f"Track: getChatMember {u} falhou ({type(ex).__name__}: {ex})")
        time.sleep(1)
    if ok is None:  # não deu para conferir: vale a última resposta; sem ela, quem já usa o Track continua liberado
        if antes:
            return antes[0]
        try:
            return u in _ler()["usuarios"]
        except Exception:
            return False
    _membros[u] = (ok, time.time())
    return ok


# ---------------------------------------------------------------- contas
def _lucro(b):
    """Lucro em R$ da aposta já decidida; None se pendente ou faltando valor/odd."""
    if b["status"] == "cashout":
        return round(b["recebido"] - b["valor"], 2) if b.get("valor") and b.get("recebido") is not None else None
    f = FRACAO.get(b["status"])
    if f is None or not b.get("valor"):
        return None
    if f > 0:
        return round(b["valor"] * f * (b["odd"] - 1), 2) if b.get("odd") else None
    return round(b["valor"] * f, 2)


def mercado_aposta(desc):
    """"Isak – Gols Over 0.5" -> ("Gols", "Isak – Over 0.5"); "Vencedor: Lille" -> ("Vencedor", "Lille")."""
    d = desc or ""
    if m := re.match(r"(?:Combo|M[uú]ltipla): ?(.+)", d, re.S):
        return "Múltipla", m.group(1)
    if m := re.match(r"(.+?) – (.+?) ?\b(Over|Under) ?([\d.]+.*)$", d):
        nome, merc, lado, resto = m.groups()
        if re.match(r"(Total|Chutes|Cart|Escanteios|Faltas|Defesas|Laterais|Tiros|Desarmes|Impedimentos)", nome):
            nome, merc = merc, nome  # "Total de gols – PSG Under 1.5"
            if not nome.strip():
                nome = ""
        return merc.strip() or d, f"{nome} – {lado} {resto}".strip(" –")
    if m := re.match(r"(Total de gols|Total de pontos|Cart[oõ]es|Escanteios|Chutes[^–]*?|Faltas) – (.+?) (Over|Under) ([\d.]+.*)$", d):
        return m.group(1), f"{m.group(2)} – {m.group(3)} {m.group(4)}"
    if m := re.match(r"([^:]{3,40}): (.+)$", d):
        return m.group(1), m.group(2)
    if m := re.match(r"(.*?) ?\b(Over|Under) ([\d.]+.*)$", d):
        return m.group(1) or "Total", f"{m.group(2)} {m.group(3)}"
    if m := re.match(r"(Handicap(?: de [\wçãõéêí]+)?) (.+)$", d):
        return m.group(1), m.group(2)
    if d == "Empate":
        return "Resultado final", d
    return "", d


def grupo_na_tip(chave, status):
    """(quantos membros planilharam a tip, lucro somado deles em R$ com esse resultado) — linha do post do resultado."""
    try:
        d = _ler()
    except Exception:
        return 0, 0.0
    bs = [b for b in d["apostas"].values() if b.get("tip") == chave and not b.get("excluida") and b.get("valor")]
    return len(bs), round(sum(_lucro(dict(b, status=status)) or 0 for b in bs), 2)


APELIDOS_CASA = {"finta": "Fintabet", "fintawin": "Fintabet", "bingoemcasa": "BingoEmCasa", "bingo": "BingoEmCasa",
                 "betonlineag": "Betonline", "betonline": "Betonline", "velvet": "Velvetspin", "bcgame": "BC.Game", "stakecom": "Stake",
                 "cloud": "Cloudbet", "cldbt": "Cloudbet", "copa": "CopaWin", "99": "99play", "br365": "br365", "golazo44": "Golazo",
                 "chutedasorte": "ChuteDaSorte", "brchutedasorte": "ChuteDaSorte", "ivibetwins": "Ivibet",  # 14/12 (dono: "puxa como ChutedaSorte")
                 # 16/12 (dono): "trunfo, trunfobet, trunfo bet / oddsturbo / copawin, copa win é tudo a mesma coisa"
                 "trunfo": "Trunfobet", "trunfobet": "Trunfobet", "trunfopt": "Trunfobet", "trunfobetpt": "Trunfobet",
                 "oddsturbo": "Oddsturbo", "copawin": "CopaWin"}
CASAS_UNICAS = {"Trunfobet", "Oddsturbo", "CopaWin"}  # casas com nome forçado ao gravar (_gravar)


_casa_cache = {}  # 17/12 (dono: "demora MUITO pra atualizar"): o _gravar passa por TODAS as apostas (11 mil) e cada
# casa_padrao custava ~0,1 ms -> 1,2 s com a trava presa a cada gravação. Nome -> nome padrão, guardado (limpa se crescer).


def casa_padrao(nome):
    """Sempre com a 1ª letra maiúscula (30/11, pedido do usuário: "lowvig" -> "Lowvig").
    """
    if isinstance(nome, str) and nome in _casa_cache:
        return _casa_cache[nome]
    c = _casa_padrao(nome)
    c = c[:1].upper() + c[1:] if c else c
    if isinstance(nome, str):
        if len(_casa_cache) > 5000:
            _casa_cache.clear()
        _casa_cache[nome] = c
    return c


def _casa_padrao(nome):
    """Um nome só para cada casa ("finta" = "Fintabet", "polymarket" = "Polymarket", "bet online ag" = "Betonline"), para a
    mesma casa nunca aparecer duas vezes nas Bancas e nos filtros (25/11). Casa desconhecida fica como foi escrita."""
    n = " ".join(str(nome or "").split())
    if not n:
        return None
    k = re.sub(r"[^a-z0-9]", "", r._norm(n))
    if k in APELIDOS_CASA:
        return APELIDOS_CASA[k]
    conhecidas = {re.sub(r"[^a-z0-9]", "", r._norm(c)): c for c in [*r.CASAS.values(), *CASAS]}
    if k in conhecidas:
        return conhecidas[k]
    via = r._casa_da_tip(n)  # "Cloudbet (USDT)", "stake.com", "finta.win"
    return via if via and len(k) >= 4 and re.sub(r"[^a-z0-9]", "", r._norm(via))[:4] == k[:4] else n


def valor_dinheiro(texto):
    """Valor em dinheiro: "1.500" = mil e quinhentos (ponto de milhar), "1.500,50", "300", "12.5" = doze e meio."""
    t = re.sub(r"[^\d.,]", "", str(texto or ""))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):
        t = t.replace(".", "")
    return _num(t)


def mov_banca(d, u, tipo, casa, valor, obs=None, moeda=None, conta=None):
    """Depósito / saque / saldo de uma casa (Bancas do painel). saldo = o saldo real de agora: recomeça a conta dali.
    conta (18/12): id de uma das contas da pessoa nessa casa (contas_acao) -> o lançamento/saldo é DAQUELA conta."""
    us = d["usuarios"][u]
    if tipo == "wallet":  # carteira cripto (MetaMask), em dólar: só o saldo de agora, com o histórico
        if valor is None or valor < 0 or valor > 1e8:
            raise ValueError("dados inválidos")
        us["wallet"] = dict(us.get("wallet") or {}, saldo=round(valor, 2), quando=_agora())
        us.setdefault("wallet_hist", []).append([_agora(), round(valor, 2)])
        us["wallet_hist"] = us["wallet_hist"][-400:]
        return "Wallet"
    if tipo in ("banco", "aporte", "retirada"):  # o BANCO: dinheiro da banca fora das casas (sempre em reais)
        if valor is None or valor < 0 or valor > 1e8:
            raise ValueError("dados inválidos")
        if tipo == "banco":
            us["banco"] = {"inicial": round(valor, 2), "desde": _agora()}
        else:
            us.setdefault("movs", []).append({"id": secrets.token_hex(4), "casa": "Banco", "tipo": tipo, "valor": round(valor, 2),
                                              "moeda": "BRL", "quando": _agora(), "obs": " ".join(str(obs or "").split())[:80] or None})
        return "Banco"
    casa = (casa_padrao(casa) or "")[:40]
    if not casa or tipo not in ("deposito", "saque", "saldo") or valor is None or valor < 0 or valor > 1e8:
        raise ValueError("dados inválidos")
    existentes = {c.lower(): c for c in [*(us.get("bancas") or {}), *(b.get("casa") or "" for b in d["apostas"].values() if b["usuario"] == u)] if c}
    casa = existentes.get(casa.lower(), casa)
    atual = (us.get("bancas") or {}).get(casa) or {}
    us["bancas_fora"] = [c for c in us.get("bancas_fora") or [] if c.lower() != casa.lower()]  # 21/12: casa tirada da tela volta com lançamento novo
    moeda = "USD" if (moeda or atual.get("moeda")) == "USD" else "BRL"  # casa em dólar: tudo dela em dólar (Cloudbet, Kalshi...)
    if conta:
        if not any(c["id"] == conta for c in contas_da_casa(us, casa)):
            raise ValueError("conta não encontrada")
    if tipo == "saldo":
        if conta:  # saldo real DESTA conta: a conta dela recomeça daqui (a da casa continua a mesma)
            atual_c = ((us.get("bancas_conta") or {}).get(casa) or {}).get(conta) or {}
            moeda_c = "USD" if (moeda or atual_c.get("moeda") or atual.get("moeda")) == "USD" else "BRL"
            us.setdefault("bancas_conta", {}).setdefault(casa, {})[conta] = {"inicial": round(valor, 2), "desde": _agora(), "moeda": moeda_c}
            return casa
        us.setdefault("bancas", {})[casa] = {"inicial": round(valor, 2), "desde": _agora(), "moeda": moeda}
        return casa
    us.setdefault("movs", []).append({"id": secrets.token_hex(4), "casa": casa, "tipo": tipo, "valor": round(valor, 2), "moeda": moeda,
                                      "cot": dolar() if moeda == "USD" else None, **({"conta": conta} if conta else {}),
                                      "quando": _agora(), "obs": " ".join(str(obs or "").split())[:80] or None})
    return casa


# ---- contas na mesma casa (18/12, dono: "tenho 5 contas em algumas casas, queria controlar o saldo de cada uma", igual ao
# SharkTrack): us["contas"] = {casa: [{id, nome, cor, ativa, fav}]}. Cada aposta/depósito/saque pode dizer de qual conta é
# ("conta" = id; aposta em N contas = "conta_lista"); sem dizer = a conta ★ (favorita) da casa.
CORES_CONTA = ["#94a3b8", "#ef4444", "#22c55e", "#f59e0b", "#3b82f6", "#a855f7", "#ec4899", "#14b8a6", "#f97316", "#84cc16"]


def contas_da_casa(us, casa):
    """Contas cadastradas da pessoa nessa casa (a grafia da casa não importa: "99play" = "99Play")."""
    k = re.sub(r"[^a-z0-9]", "", str(casa or "").lower())
    for c, lista in (us.get("contas") or {}).items():
        if re.sub(r"[^a-z0-9]", "", c.lower()) == k:
            return lista
    return []


def contas_acao(d, u, p):
    """Painel > Bancas > Contas nas casas: acao = nova | renomear | favorita | ativa | apagar."""
    us = d["usuarios"][u]
    acao = p.get("acao")
    casa = (casa_padrao(p.get("casa")) or "").strip()[:40]
    if not casa:
        raise ValueError("Escolha a casa")
    todas = us.setdefault("contas", {})
    chave = next((c for c in todas if re.sub(r"[^a-z0-9]", "", c.lower()) == re.sub(r"[^a-z0-9]", "", casa.lower())), casa)
    lista = todas.setdefault(chave, [])
    nome = " ".join(str(p.get("nome") or "").split())[:30]
    if acao == "nova":
        if not nome:
            raise ValueError("Dê um apelido para a conta")
        if any(c["nome"].lower() == nome.lower() for c in lista):
            raise ValueError("Já existe uma conta com esse apelido nessa casa")
        if len(lista) >= 20:
            raise ValueError("Máximo de 20 contas por casa")
        lista.append({"id": secrets.token_hex(3), "nome": nome, "cor": CORES_CONTA[len(lista) % len(CORES_CONTA)],
                      "ativa": True, "fav": not lista})
        return chave
    c = next((x for x in lista if x["id"] == p.get("id")), None)
    if not c:
        raise ValueError("Conta não encontrada")
    if acao == "renomear":
        if not nome:
            raise ValueError("Dê um apelido para a conta")
        if any(x is not c and x["nome"].lower() == nome.lower() for x in lista):
            raise ValueError("Já existe uma conta com esse apelido nessa casa")
        c["nome"] = nome
    elif acao == "favorita":  # a ★ é a conta das apostas/lançamentos que não dizem a conta
        for x in lista:
            x["fav"] = x is c
        c["ativa"] = True
    elif acao == "ativa":
        c["ativa"] = not c.get("ativa", True)
        if not c["ativa"] and c.get("fav"):
            outra = next((x for x in lista if x.get("ativa", True)), None)
            if not outra:
                raise ValueError("Tem que sobrar uma conta ativa")
            c["fav"], outra["fav"] = False, True
    elif acao == "apagar":
        lista.remove(c)
        if c.get("fav") and lista:
            (next((x for x in lista if x.get("ativa", True)), lista[0]))["fav"] = True
        (us.get("bancas_conta") or {}).get(chave, {}).pop(c["id"], None)
        for m in us.get("movs") or []:  # os lançamentos dela passam para a ★
            if m.get("conta") == c["id"]:
                m.pop("conta")
        if not lista:
            todas.pop(chave)
    else:
        raise ValueError("Ação desconhecida")
    return chave


def ids_da_aposta(us, b):
    """Contas da casa em que a aposta foi feita (mesma regra do painel, contasDaAposta): conta_lista > conta > as N
    primeiras ativas (★ primeiro) > a ★."""
    T = contas_da_casa(us or {}, b.get("casa"))
    if not T:
        return []
    validas = {c["id"] for c in T}
    lista = [x for x in (b.get("conta_lista") or []) if x in validas]
    if lista:
        return lista
    if b.get("conta") in validas:
        return [b["conta"]]
    at = sorted((c for c in T if c.get("ativa", True)), key=lambda c: not c.get("fav"))
    n = b.get("contas") or 0
    if not n and (c := _contas(b)) and b.get("valor") and c[1]:  # 20/12: sem dizer quantas, sai do valor (R$150 = 3)
        n = int(round(float(b["valor"]) / c[1]))
    if n > 1:
        return [c["id"] for c in at[:n]]
    return [(next((c for c in T if c.get("fav")), None) or (at[0] if at else T[0]))["id"]]


def marcar_contas(b, lista):
    """20/12 (dono: Central de apostas): em quais contas da casa a aposta foi feita. Superodd (casa com contas
    contadas): valor = contas marcadas x limite por conta."""
    lista = list(dict.fromkeys(lista))
    if not lista:
        raise ValueError("Marque pelo menos uma conta")
    b["conta_lista"] = lista
    b.pop("conta", None)
    c = _contas(b)
    if c:
        b["contas"], b["valor"] = len(lista), round(len(lista) * c[1], 2)
        if "valor" not in b["mao"]:
            b["mao"].append("valor")


_so_cache = {"t": 0.0, "lista": [], "versao": ""}
BRT = timezone(timedelta(hours=-3))


_so_links = {"quando": 0.0, "d": {}}


def link_casa(chave):
    """21/12: {"url", "era"} da superodd do Envios (link do jogo na casa, odd antes do aumento); {} se não tem."""
    m = re.match(r"Envios Cúpula:(\d+)(?:#|$)", chave or "")
    if not m:
        return {}
    try:
        arq = ARQ.with_name("superodd_links.json")
        q = arq.stat().st_mtime
        if q != _so_links["quando"]:
            _so_links.update(d=json.loads(arq.read_text(encoding="utf-8")), quando=q)
    except Exception:
        pass
    return _so_links["d"].get(m.group(1)) or {}


def _so_extra(k):
    """21/12 (dono: "aparecer quanto a aposta vale"): odd de antes, quanto vale em u (1/4 Kelly, igual ao post) e a justa."""
    x = link_casa(k)
    return {"era": x.get("era"), "vale": x.get("vale"), "justa": x.get("justa"), "vista": "vale" in x}


def _so_abertas():
    """Superodds do Envios (e as cópias delas em outras casas) com jogo ainda por começar. Cache de 5 s."""
    if time.time() - _so_cache["t"] < 5:
        return _so_cache["lista"]
    agora, lista = datetime.now(timezone.utc), []
    for k, t in r._ler()["tips"].items():
        if not t.get("superodd") or t.get("status") not in (None, "aberta", "pendente"):
            continue
        ini = (t.get("vinculo") or {}).get("inicio") or t.get("inicio")
        try:
            dt = datetime.fromisoformat(str(ini))
            dt = dt if dt.tzinfo else dt.replace(tzinfo=BRT)
        except (TypeError, ValueError):
            continue
        if dt <= agora or dt > agora + timedelta(days=3):
            continue
        jogo = " x ".join(t.get("times") or [])
        txt = str(t.get("texto") or "")
        txt = txt.split(" · ", 1)[1] if jogo and txt.startswith(jogo) and " · " in txt else (txt or r.descricao(t))
        base = {"chave": k, "jogo": jogo, "inicio": dt.astimezone(BRT).isoformat(timespec="minutes"), "aposta": txt,
                "recebida": t.get("recebida")}
        lista.append(dict(base, id=k, origem="", casa=t.get("casa"), odd=t.get("odd"), link=link_tip(k), site=link_casa(k).get("url"),
                          **_so_extra(k)))
        for c in t.get("copias") or []:
            o = f"{t.get('tipster')}:{c.get('msg')}"
            lista.append(dict(base, id=f"{k}|{o}", origem=o, casa=c.get("casa") or t.get("casa"),
                              odd=c.get("odd") or t.get("odd"), link=link_tip(o), site=link_casa(o).get("url"),
                              **_so_extra(o)))
    lista.sort(key=lambda x: x.get("recebida") or "", reverse=True)
    _so_cache.update(t=time.time(), lista=lista, versao=",".join(x["id"] for x in lista))
    return lista


def so_versao():
    return _so_cache["versao"] if time.time() - _so_cache["t"] < 5 else (_so_abertas() and _so_cache["versao"])


SO_UNIDADE = {"1358662817": 100.0}  # 21/12 (dono): nas superodds a stake padrão dele é R$ 100 -> "quanto vale" = % x 100


def superodds_novas(d, u):
    """20/12 (dono: "nao era pra bet abrir no meu painel ja?"): superodds abertas que a pessoa ainda não planilhou, nas
    casas em que ela tem mais de uma conta. Aparecem na aba 🎯 Central; tocar nas contas já cria a aposta."""
    us = d["usuarios"].get(u) or {}
    if not us.get("contas"):
        return []
    fora = set(us.get("so_fora") or [])
    tem = {(b["tip"], b.get("tip_origem") or "") for b in d["apostas"].values()
           if b["usuario"] == u and b.get("tip") and not b.get("excluida")}
    tem_tip = {x[0] for x in tem}
    saida = []
    for x in _so_abertas():
        if x["id"] in fora or (x["origem"] and (x["chave"], x["origem"]) in tem) or (not x["origem"] and x["chave"] in tem_tip
                                                                                   and (x["chave"], "") in tem):
            continue
        cs = [c for c in contas_da_casa(us, x["casa"]) if c.get("ativa", True)]
        if len(cs) > 1:
            saida.append(x)
    un = SO_UNIDADE.get(u) or us.get("unidade")
    # 21/12 (dono: "voce deve pegar com 5 contas pra fechar esse valor"): limite por conta e o que ele já pegou da MESMA
    # aposta em outra casa (a superodd sai em várias; sem descontar, cada bilhete mandaria apostar o valor inteiro)
    mesma = lambda x: re.sub(r"[^a-z0-9.+-]", "", f"{x['jogo']}|{x['aposta']}".lower().replace(",", "."))
    qual, ja = {}, {}
    for x in _so_abertas():
        qual[(x["chave"], x["origem"])] = mesma(x)
    for b in d["apostas"].values():
        if b["usuario"] == u and b.get("tip") and not b.get("excluida") and b.get("status") == "pendente":
            m = qual.get((b["tip"], b.get("tip_origem") or ""))
            if m:
                ja[m] = ja.get(m, 0) + (b.get("valor") or 0)
    return [dict(x, un=un, lim=50.0, ja=round(ja.get(mesma(x), 0), 2)) for x in saida[:40]]


def pegar_superodd(d, u, chave, origem, lista):
    """Central: cria a aposta da superodd (igual ao 👍 na mensagem) já nas contas marcadas."""
    t = r._ler()["tips"].get(chave)
    if not t or not t.get("superodd"):
        raise ValueError("Superodd não encontrada")
    c = next((c for c in t.get("copias") or [] if origem and f"{t.get('tipster')}:{c.get('msg')}" == origem), None)
    if origem and not c:
        raise ValueError("Superodd não encontrada")
    i = _criar(d, u, chave, t, origem)
    if not i:
        raise ValueError("Você já tem essa aposta")
    b = d["apostas"][i]
    if c:
        if c.get("casa"):
            b["casa"] = c["casa"]
        if c.get("odd"):
            b["odd"] = c["odd"]
        b["mao"] = sorted(set(b["mao"]) | {"casa", "odd"})
        b["tip_origem"] = origem
        recontar(b)
    validas = {x["id"] for x in contas_da_casa(d["usuarios"][u], b.get("casa"))}
    lista = [str(x) for x in lista if str(x) in validas]
    if lista:
        marcar_contas(b, lista)
    log.info(f"Track: Central de {u} pegou a superodd {chave} {origem} em {len(lista)} contas -> aposta {i}")
    return i


def link_tip(chave):
    """Mensagem da tip no grupo ("Envios Cúpula:20264#1" -> t.me/c/4331145790/20264); None para aposta de fora."""
    m = re.search(r":(\d+)(?:#|$)", chave or "")
    return f"https://t.me/c/{str(abs(cupula.GRUPO))[3:]}/{m.group(1)}" if m else None


def nome_tipster(us, nome):
    """Nome do tipster no padrão da pessoa (usuarios[u]["nomes"]: {"envios cúpula": "Cupula"})."""
    chave = (nome or "").strip().lower()
    nome = ((us or {}).get("nomes") or {}).get(chave, nome)
    # mesma pessoa, mesmo tipster escrito diferente ("peixe"/"Peixe", 26/11 Bika): vale a grafia que ela já usa
    if us is not None and nome and isinstance(nome, str):
        g = us.setdefault("grafia", {})
        nome = g.setdefault(nome.strip().lower(), nome.strip())
    # 08/12 (dono: "Caçador" e "caçador" viraram 2 tipsters): um nome só, sempre com a 1ª letra maiúscula
    if nome and isinstance(nome, str):
        nome = " ".join(nome.split())
        nome = nome[:1].upper() + nome[1:]
        if us is not None:
            us["grafia"][nome.lower()] = nome
    return nome


def inicio_estimado(b):
    """Jogo que não achei em nenhuma fonte (divisões de baixo): 1 h depois da aposta, só para não ficar sem horário (26/11:
    pedido do dono). Fica marcado em "inicio_estimado" e é trocado pela hora certa se o jogo aparecer depois."""
    return (datetime.fromisoformat(b["criada"]).astimezone(BRT) + timedelta(hours=1)).isoformat(timespec="seconds")


def _da_tip(b, t, us=None):
    """Copia da tip o que a pessoa não mudou à mão. O valor usa a unidade que ela tinha ao planilhar."""
    desc = r.descricao(t)
    mercado, aposta = mercado_aposta(desc)
    if r.tripla_ht(t):
        mercado = "Tripla HT"
    novo = {"descricao": desc, "mercado": mercado, "aposta": aposta, "jogo": " x ".join(t.get("times") or []), "tipster": nome_tipster(us, t.get("tipster")),
            "esporte": t.get("esporte"), "inicio": (t.get("vinculo") or {}).get("inicio") or t.get("inicio"),
            "casa": casa_padrao(t.get("casa")), "odd": t.get("odd"),
            "valor": round(t["unidades"] * b["unidade"], 2) if t.get("unidades") else None,
            "status": t.get("status") if t.get("status") in FRACAO else "pendente"}
    if novo["inicio"]:
        if b.pop("inicio_estimado", None) and "inicio" not in b["mao"]:
            b["inicio"] = None  # (força trocar a hora estimada pela certa)
    elif "inicio" not in b["mao"] and (b.get("inicio_estimado") or not b.get("inicio")):
        novo["inicio"] = b["inicio"] if b.get("inicio_estimado") and b.get("inicio") else inicio_estimado(b)
        b["inicio_estimado"] = True
    mudou = [k for k, v in novo.items() if k not in b["mao"] and b.get(k) != v]
    b.update({k: novo[k] for k in mudou})
    if us is not None:
        moeda_da_casa(b, us)
    return mudou


# ---------------------------------------------------------------- recibo
def _texto(b):
    e = html.escape
    linhas = ["🗑 <b>Excluída</b>" if b.get("excluida") else f"<b>{NOME_STATUS[b['status']]}</b>", f"📌 <b>{e(b['descricao'])}</b>"]
    if b.get("jogo"):
        linhas.append(f"🆚 {e(b['jogo'])}")
    if b.get("inicio"):
        try:
            i = datetime.fromisoformat(b["inicio"])
            linhas.append(f"🗓 {(i.astimezone(BRT) if i.tzinfo else i):%d/%m %H:%M}")
        except ValueError:
            pass
    linhas.append(f"🏠 {e(b['casa'])}" if b.get("casa") else "🏠 ⚠️ falta a casa")
    linhas.append(f"🏷 Odd {b['odd']:g}" if b.get("odd") else "🏷 ⚠️ falta a odd")
    linhas.append(f"💵 {_rs(b['valor'])}{_cambio(b)}" if b.get("valor") else "💵 ⚠️ falta o valor")
    if b.get("valor") and b.get("odd"):  # 30/11 (pedido do usuário): quanto volta se der green
        linhas.append(f"💰 Retorno potencial: {_rs(b['valor'] * b['odd'])}")
    if b.get("tipster"):
        linhas.append(f"🗣 {e(b['tipster'])}")
    if b.get("unidade_de") and b.get("unidade"):  # 18/12: unidade própria desse tipster
        linhas.append(f"📏 Unidade do {e(b['unidade_de'].title())}: {_rs(b['unidade'])}")
    lucro = _lucro(b)
    if lucro is not None and not b.get("excluida"):
        linhas.append(f"📊 <b>{'+' if lucro > 0 else '-' if lucro < 0 else ''}{_rs(abs(lucro))}</b>")
    return "\n".join(linhas)


# 08/12 (dono): 5 contas na 99play, cada uma passa R$ 50. Aposta da 99play entra com as 5 (R$ 250) e o recibo tem os
# botões "5 contas · 4 · 3 · 2 · 1" para ele acertar o valor com 1 toque quando alguma conta não passou.
# 14/12 (dono): "05 contas da 99play, 01 da Velvet, 02 da Betaro, 03 da Br365" -> todas iguais à 99play (superodd:
# valor padrão = contas x R$50; muda pelo bot ou pelo painel)
# 15/12 (dono, contas por perfil do navegador): Erik 99play/Betou/Betaro; Bianca Velvet/Betou/Betaro/99play;
# Débora (perfis nexell e pedro) e Rafael (Edge) Velvet/Betaro/99play -> 99play 5, Velvet 4, Betaro 5, Betou 2, Br365 0
# 20/12 (dono, perfil a perfil): 99play Matheus(perfil Erik)/Bianca/Pedro/Rafael/Viviane = 5; Betou Erik/Bianca/Débora/
# Pedro/Rafael = 5; Betaro Erik/Bianca/Pedro/Rafael = 4; Velvet Bianca/Débora/Pedro/Rafael = 4; Br365 Débora/Pedro/Rafael = 3;
# Trunfobet Erik/Bianca/Débora/Pedro/Rafael = 5; Golazo só a do Erik
CONTAS_CASAS = {"1358662817": {"99play": (5, 50.0), "velvetspin": (4, 50.0), "betaro": (4, 50.0), "betou": (5, 50.0),
                               "br365": (3, 50.0), "trunfobet": (5, 50.0)}}  # 15/12 (dono): "br365 tenho 3"; 17/12: "tenho 5 trunfobets agora", "só 4 contas da 99 agora"; 18/12: "tenho 5 contas da 99 agora"
CONTAS_99 = {u: c["99play"] for u, c in CONTAS_CASAS.items()}  # (nome antigo)
DESDE_CONTAS = "2026-12-08T16:50"  # apostas de antes ficam como estavam
DESDE_CONTAS_OUTRAS = "2026-12-14T17:00"  # Velvet/Betaro/Br365: só as novas
DESDE_CONTAS_CASA = {"betou": "2026-12-15T14:45", "br365": "2026-12-15T17:00", "trunfobet": "2026-12-17T12:00"}  # casa que entrou depois: só as novas


def _contas(b):
    """(contas, limite) se a aposta é de casa em que a pessoa tem contas contadas; senão None."""
    casa = str(b.get("casa") or "").lower().replace(" ", "")
    c = (CONTAS_CASAS.get(str(b.get("usuario"))) or {}).get(casa)
    desde = DESDE_CONTAS if casa == "99play" else DESDE_CONTAS_CASA.get(casa, DESDE_CONTAS_OUTRAS)
    return c if c and b.get("criada", "") >= desde else None


def _e_superodd(b):
    """09/12 (dono): 5 contas só nas superodds (Golden Boost) da 99play que o bot puxa do AutoTracker e posta no Envios
    Cúpula. Tip normal da 99play = valor do tipster ou do print."""
    chave = b.get("tip")
    if not chave:
        return False
    tips = r._ler()["tips"]
    base = chave.split("#")[0]
    return any(t.get("superodd") for k, t in tips.items() if k == chave or k.split("#")[0] == base)


def recontar(b):
    """14/12 (dono: trocou Betaro (2 contas) -> Velvet (1 conta) e ficou R$100): o valor que veio das contas acompanha a
    casa nova (todas as contas dela x limite); casa sem contas: fica o valor, sai o contador."""
    if b.get("contas") is None:
        return
    c = _contas(b)
    if c:
        b["contas"], b["valor"] = c[0], round(c[0] * c[1], 2)
    else:
        b.pop("contas", None)


def _contas_padrao(b):
    """Aposta nova da 99play: valor = todas as contas x limite (só uma vez; depois vale o toque nos botões ou o valor digitado)."""
    c = _contas(b)
    if c and "contas" not in b and "valor" not in b["mao"] and b["status"] == "pendente" and _e_superodd(b):
        b["contas"], b["valor"] = c[0], round(c[0] * c[1], 2)
        b["mao"].append("valor")


def _botoes(i, b, parte=None, t=None, us=None):
    def bt(txt, *acao):
        return {"text": txt, "callback_data": ":".join(map(str, acao))}
    if b.get("excluida"):
        return [[bt("↩️ Desfazer exclusão", "volta", i)]]
    if parte == "casa":
        lista = []
        for a in (t or {}).get("alternativas") or []:
            if a.get("casa") and a["casa"] not in lista:
                lista.append(a["casa"])
        lista += [c for c in CASAS if c not in lista]
        bs = [bt(c, "c", i, c[:30]) for c in lista[:12]]
        return [bs[k:k + 3] for k in range(0, len(bs), 3)] + [[bt("⬅️ Voltar", "menu", i)]]
    if parte == "status":
        bs = [bt(NOME_STATUS[s], "s", i, s) for s in ("green", "red", "meio_green", "meio_red", "devolvida", "pendente")]
        return [bs[0:2], bs[2:4], bs[4:6], [bt("🔄 Seguir a Cúpula", "s", i, "auto"), bt("⬅️ Voltar", "menu", i)]]
    contas = []
    T = [c for c in contas_da_casa(us, b.get("casa")) if c.get("ativa", True)] if us else []
    if (c := _contas(b)) and len(T) > 1:  # 20/12: um botão por conta (✅ = pegou nela); valor = marcadas x limite
        marc = set(ids_da_aposta(us, b))
        bs = [bt(("✅ " if x["id"] in marc else "▫️ ") + x["nome"][:18], "cc", i, k) for k, x in enumerate(T)]
        contas = [bs[k:k + 3] for k in range(0, len(bs), 3)]
    elif (c := _contas(b)) and c[0] > 1:
        contas = [[bt(("✅ " if b.get("contas") == n else "") + (f"{n} contas" if n == c[0] else str(n)), "ct", i, n)
                   for n in range(c[0], 0, -1)]]
    if b.get("outras"):  # 09/12: aposta do aviso "Mesma aposta em outras casas": um botão por casa
        fu = lambda v: f"{float(v):.2f}".rstrip("0").rstrip(".").replace(".", ",")
        bs = [bt(("✅ " if o["casa"] == b.get("casa") and abs(o["odd"] - (b.get("odd") or 0)) < 1e-9 else "")
                 + f"{o['casa']} @{fu(o['odd'])}" + (f" {fu(o['u'])}u" if o.get("u") else ""), "oc", i, n)
              for n, o in enumerate(b["outras"][:12])]
        contas = [bs[k:k + 2] for k in range(0, len(bs), 2)] + contas
    return contas + [[bt("✏️ Odd", "dig", i, "odd"), bt("💰 Valor", "dig", i, "valor"), bt("🏠 Casa", "casa", i)],
            [bt("📊 Resultado", "res", i)] + ([] if b.get("tip") else [bt("🗣 Tipster", "dig", i, "tipster")]) + [bt("🗑 Excluir", "del", i)]] + \
        ([[{"text": "↗ Abrir a tip", "url": _link_aposta(b)}]] if _link_aposta(b) else [])


def _horas_antes(iso, h):
    try:
        return (datetime.fromisoformat(iso) - timedelta(hours=h)).isoformat()[:19]
    except Exception:
        return "9999"


def _link_aposta(b):
    """Link da tip de origem: a do grupo; aposta de print -> o post do Peixe/Caçador do mesmo jogo (09/12: em TODAS)."""
    if link_tip(b.get("tip")):
        return link_tip(b["tip"])
    if b.get("link_post"):
        return b["link_post"]
    P = __import__("ivibet_peixe")
    tp = P._n(b.get("tipster") or "")
    url = None
    try:
        if tp.startswith("ca") or "peixe" in tp:
            url = P.achar_post(b.get("jogo"), b.get("criada"), tp)
        elif "cupula" in tp or tp in ("envios", "cupula"):  # print de tip do grupo: a tip do mesmo jogo
            times = P.dois_times(b.get("jogo"))
            if len(times) == 2:
                fa, fb = P._fichas(times[0]), P._fichas(times[1])
                ok = [(t.get("recebida") or "", k) for k, t in r._ler()["tips"].items()
                      if t.get("recebida") and (b.get("criada") or "") >= t["recebida"][:19] >= _horas_antes(b.get("criada"), 24)
                      and fa & set(re.findall(r"[a-z0-9]{4,}", P._n(" ".join(t.get("times") or []))))
                      and fb & set(re.findall(r"[a-z0-9]{4,}", P._n(" ".join(t.get("times") or []))))]
                if fa and fb and ok:
                    url = link_tip(max(ok)[1])
    except Exception:
        url = None
    if url:
        b["link_post"] = url  # fica guardado (quem chama grava a planilha)
    return url


def _mandar(u, texto, botoes=None):
    dados = {"chat_id": int(u), "text": texto, "parse_mode": "HTML", "disable_notification": True,
             "link_preview_options": {"is_disabled": True}}
    if botoes:
        dados["reply_markup"] = {"inline_keyboard": botoes}
    return _api("sendMessage", **dados)


def _recibo(d, i, parte=None):
    """Manda o recibo ou atualiza o que já foi mandado."""
    b = d["apostas"][i]
    _contas_padrao(b)
    t = _tip_recibo(b) if parte == "casa" else None
    teclado = _botoes(i, b, parte, t, d.get("usuarios", {}).get(str(b.get("usuario"))))
    u = str(b["usuario"])
    if parte == "casa" and not b.get("excluida"):
        _digitando[u] = (i, "casa")  # com a lista de casas na tela, dá para só escrever o nome (25/11)
    elif _digitando.get(u) == (i, "casa"):
        _digitando.pop(u, None)
    try:
        if b.get("msg"):
            _api("editMessageText", chat_id=int(b["usuario"]), message_id=b["msg"], text=_texto(b), parse_mode="HTML",
                 reply_markup={"inline_keyboard": teclado})
        else:
            b["msg"] = _mandar(b["usuario"], _texto(b), teclado)["message_id"]
    except Exception as ex:
        if "not modified" not in str(ex):
            log.error(f"Track: recibo {i} falhou ({ex})")


# ---------------------------------------------------------------- 👍
# 12/12 (dono): unidade própria por grupo, só para ele: no Lucxs Props ("Anytime + PROPS") R$50 em vez de R$100
# 18/12 (pedido de membro, "igual no Shark"): cada pessoa tem a SUA lista us["unidade_tipster"] = {"lucxs props": 50.0}, que ela
# edita pelo painel (Conta) ou pelo bot (/unidade lucxs 50). A regra do dono foi para a lista dele; esta constante fica vazia.
UNIDADE_POR_TIPSTER = {}


def _palavras(s):
    import unicodedata
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", " ", s).split()


def regra_tipster(us, u, tipster):
    """(nome da regra, unidade) da pessoa para esse tipster, ou None. Vale a regra cujas palavras estão TODAS no nome do
    tipster; com mais de uma, a mais específica ("lucxs props" ganha de "lucxs")."""
    tp = set(_palavras(tipster))
    regras = {**(UNIDADE_POR_TIPSTER.get(u) or {}), **((us or {}).get("unidade_tipster") or {})}
    boas = [(len(_palavras(k)), k, v) for k, v in regras.items() if _palavras(k) and set(_palavras(k)) <= tp and v]
    if not boas:
        return None
    _, k, v = max(boas)
    return k, float(v)


def _unidade_tip(d, u, t):
    r = regra_tipster(d["usuarios"][u], u, (t or {}).get("tipster"))
    return r[1] if r else d["usuarios"][u]["unidade"]


def unidade_tipster(us, tipster, valor):
    """Liga (valor) ou desliga (valor None) a unidade própria de um tipster. Devolve o nome guardado (minúsculo, sem acento).
    Vale para as próximas apostas: as já planilhadas guardam a unidade com que entraram."""
    nome = " ".join(_palavras(tipster))[:40]
    if not nome:
        raise ValueError("Diga o tipster (ex.: Lucxs)")
    regras = us.setdefault("unidade_tipster", {})
    if valor is None:
        if nome not in regras:
            raise ValueError(f"Não há unidade própria para {nome}")
        regras.pop(nome)
        return nome
    if not 0.01 <= float(valor) <= 1e6:
        raise ValueError("Valor inválido")
    regras[nome] = round(float(valor), 2)
    return nome


def texto_unidades(us):
    regras = us.get("unidade_tipster") or {}
    base = f"Sua unidade: <b>{_rs(us['unidade'])}</b>" if us.get("unidade") else "Sua unidade ainda não foi definida (/unidade 100)."
    if not regras:
        return base + "\nNenhum tipster com unidade própria.\n\nPara um grupo usar outra unidade: <code>/unidade lucxs 50</code>"
    linhas = [f"• {html.escape(k.title())}: <b>{_rs(v)}</b>" for k, v in sorted(regras.items())]
    return (base + "\n\n📏 <b>Unidade por tipster</b>\n" + "\n".join(linhas) +
            "\n\nMudar: <code>/unidade lucxs 50</code> · voltar ao normal: <code>/unidade lucxs</code>")


def _casas_da_tip(t):
    """12/12: casa principal + alternativas da tip (casa, odd e u de cada) para escolher onde pegou (botões e painel)."""
    alts = [a for a in (t or {}).get("alternativas") or [] if a.get("casa") and a.get("odd")]
    if not alts or not t.get("casa") or not t.get("odd"):
        return None
    lista = [{"casa": t["casa"], "odd": t["odd"], "u": t.get("unidades")}]
    nc = lambda c: re.sub(r"[^a-z0-9]", "", str(c).lower())
    for a in alts:
        a = dict(a, casa=next((c for c in CASAS if nc(c) == nc(a["casa"])), a["casa"]))
        if not any(o["casa"] == a["casa"] for o in lista):
            lista.append({"casa": a["casa"], "odd": a["odd"], "u": a.get("unidades") or (t.get("unidades") if abs(
                a["odd"] - t["odd"]) < 1e-9 else None)})
    return lista


def _criar(d, u, chave, t, origem=None):
    """Uma aposta por pessoa e tip. Devolve o id, ou None se ela já tem.
    origem: 13/12 (dono: 👍 na superodd da br365 não planilhou) a mensagem repetida da tip em OUTRA casa (cópia) é outra
    aposta: só conta como "já tem" a aposta vinda dessa mesma mensagem.
    origem "": 14/12 (dono: 👍 na Velvet não planilhou, já tinha a da Betaro da cópia) 👍 na mensagem ORIGINAL da tip: só
    conta a aposta que veio dela (sem tip_origem)."""
    for b in d["apostas"].values():
        if b["usuario"] == u and b["tip"] == chave and not b.get("excluida") \
                and (origem is None or (b.get("tip_origem") or "") == origem):
            return None
    d["seq"] += 1
    i = str(d["seq"])
    b = d["apostas"][i] = {"usuario": u, "tip": chave, "criada": _agora(), "mao": [], "status": "pendente",
                           "unidade": _unidade_tip(d, u, t)}
    if rg := regra_tipster(d["usuarios"][u], u, (t or {}).get("tipster")):
        b["unidade_de"] = rg[0]
    _da_tip(b, t, d["usuarios"][u])
    _contas_padrao(b)
    if (casas := _casas_da_tip(t)) and len(casas) > 1:
        b["outras"] = casas  # 12/12: botões "casa @odd" no recibo e seletor no painel (igual ao "outras casas")
    return i


def _msg(t):
    """Nº da mensagem da tip ("20118#1" = uma das várias apostas da mensagem 20118)."""
    return str((t or {}).get("msg_id")).split("#")[0]


def _tentar(d, u, msg_id, tips):
    """👍 de alguém numa mensagem: planilha as tips dela. False = ainda não tem tip (fica esperando)."""
    us = d["usuarios"].get(u)
    if not us or not us.get("unidade"):
        return False
    achei = [(k, t) for k, t in tips.items() if _msg(t) == str(msg_id) and t.get("status") != "descartada"]
    # 10/12: mensagem que repetiu uma tip do mesmo tópico (superodd de novo em outra casa): a tip original, com a casa e
    # a odd da mensagem repetida
    copia = {}
    if not achei:
        for k, t in tips.items():
            c = next((c for c in t.get("copias") or [] if str(c.get("msg")) == str(msg_id)), None)
            if c and t.get("status") != "descartada":
                achei.append((k, t))
                copia[k] = c
    for k, t in achei:
        if t.get("status") in FRACAO:  # já terminou: pode ser só um "curti"
            _mandar(u, f"Essa tip já terminou, então não planilhei:\n📌 <b>{html.escape(r.descricao(t))}</b>",
                    [[{"text": "📥 Planilhar mesmo assim", "callback_data": f"velha:{k}"}]])
            continue
        i = _criar(d, u, k, t, f"{t.get('tipster')}:{msg_id}" if k in copia else "")
        b = d["apostas"].get(i) if i else None
        if b and k in copia:
            c = copia[k]
            if c.get("casa"):
                b["casa"] = c["casa"]
            if c.get("odd"):
                b["odd"] = c["odd"]
            b["mao"] = sorted(set(b["mao"]) | {"casa", "odd"})
            b["tip_origem"] = f"{t.get('tipster')}:{msg_id}"
            recontar(b)  # 14/12: as contas são as da casa da mensagem repetida (Velvet 1), não as da tip (Betaro 2)
        if b and (us.get("recibo", True) or not (b.get("casa") and b.get("odd") and b.get("valor"))):
            _gravar(d)  # primeiro na planilha, depois o recibo
            _recibo(d, i, None if b.get("casa") else "casa")
    return bool(achei)


def _curtir_ivibet(d, u, msg, antes, agora, x):
    """09/12 (dono): 👍 no aviso "Odd maior na Ivibet" do grupo -> aposta da tip na Ivibet (odd da Ivibet, stake da tip);
    tirar o 👍 -> exclui (se pendente). True = a mensagem era um aviso da Ivibet (já tratado). Chamado com _trava."""
    import ivibet
    chave, a = next(((k, v) for k, v in ivibet._ler_avisadas().items() if v.get("msg") == msg), (None, None))
    if not chave or _linhas_outras(msg):  # 09/12: cartão com Ivibet + outras casas -> _curtir_outras escolhe a casa
        return False
    t = r._ler()["tips"].get(chave)
    if not t:
        return True
    if agora and not antes:
        i = next((i for i, b in d["apostas"].items() if b["usuario"] == u and b["tip"] == chave and not b.get("excluida")), None)
        if i and d["apostas"][i]["status"] != "pendente":
            return True
        i = i or _criar(d, u, chave, t)
        if not i:
            return True
        b = d["apostas"][i]
        b["casa"], b["odd"], b["ivibet_aviso"] = "Ivibet", a.get("odd_agora") or a["odd"], msg
        b.pop("contas", None)
        # stake: a da tip; com a calculadora do Lucxs no post, a dela na odd da Ivibet (09/12)
        un = __import__("ivibet").unidades(t, b["odd"]) or t.get("unidades")
        if un:
            b["valor"] = round(float(un) * float(b.get("unidade") or d["usuarios"][u]["unidade"]), 2)
        b["mao"] = sorted(set((b.get("mao") or []) + ["casa", "odd", "valor"]))
        if b.get("outras") and not any(o["casa"] == "Ivibet" for o in b["outras"]):
            # 12/12: a Ivibet do aviso entra na lista de casas da tip (o painel mostrava "Stake" selecionada)
            b["outras"].insert(0, {"casa": "Ivibet", "odd": b["odd"], "u": un})
        _gravar(d)
        _recibo(d, i)
        _gravar(d)
        log.info(f"Track: 👍 de {u} no aviso Ivibet {msg} -> aposta {i} ({chave} @{b['odd']})")
    elif antes and not agora:
        if any(e.get("emoji") == "👾" for e in x["new_reaction"]):
            return True
        for i, b in d["apostas"].items():
            if b["usuario"] == u and b.get("ivibet_aviso") == msg and not b.get("excluida") and b["status"] == "pendente":
                b["excluida"] = _agora()
                if b.get("msg"):
                    _recibo(d, i)
        _gravar(d)
    return True


def _outra_casa(d, i, n):
    """Põe a aposta na casa nº n do aviso "Mesma aposta em outras casas" (casa, odd e stake daquela casa)."""
    b = d["apostas"][i]
    o = (b.get("outras") or [])[n]
    b["casa"], b["odd"] = o["casa"], o["odd"]
    if o.get("u"):
        b["valor"] = round(float(o["u"]) * float(b["unidade"]), 2)
    b.pop("contas", None)
    b["mao"] = sorted(set((b.get("mao") or []) + ["casa", "odd", "valor"]))


def _linhas_outras(msg):
    import autotracker
    try:
        av = json.loads(autotracker._OUTRAS_ARQ.read_text(encoding="utf-8"))
    except Exception:
        return None
    return next(((k, v) for k, v in av.items() if v.get("msg") == msg and v.get("linhas")), None)


def _curtir_outras(d, u, msg, antes, agora, x):
    """09/12 (dono): 👍 no aviso "🔎 Mesma aposta em outras casas" -> aposta da tip na casa de maior odd do aviso; o recibo
    traz um botão por casa do aviso para trocar (casa, odd e stake dela). Tirar o 👍 -> exclui (se pendente)."""
    import autotracker
    try:
        av = json.loads(autotracker._OUTRAS_ARQ.read_text(encoding="utf-8"))
    except Exception:
        return False
    chave, a = next(((k, v) for k, v in av.items() if v.get("msg") == msg), (None, None))
    if not chave:
        return False
    t = r._ler()["tips"].get(chave)
    if not t or not a.get("linhas"):
        return True
    linhas = list(a["linhas"])
    import ivibet  # 09/12: cartão único -> a Ivibet do mesmo cartão entra na lista de casas
    iv = next((v for v in ivibet._ler_avisadas().values() if v.get("msg") == msg), None)
    if iv and not any(str(l["casa"]).lower() == "ivibet" for l in linhas):
        o = iv.get("odd_agora") or iv["odd"]
        if not (iv.get("cabeca") or "").startswith("⚠️"):  # odd caiu abaixo da tip/fair: a Ivibet sai da lista
            linhas.append({"casa": "Ivibet", "odd": o, "u": ivibet.unidades(t, o) or t.get("unidades")})
            linhas.sort(key=lambda l: -l["odd"])
    if agora and not antes:
        i = next((i for i, b in d["apostas"].items() if b["usuario"] == u and msg in (b.get("outras_aviso"), b.get("ivibet_aviso"))
                  and not b.get("excluida")), None)
        if i:
            return True
        d["seq"] += 1
        i = str(d["seq"])
        b = d["apostas"][i] = {"usuario": u, "tip": chave, "criada": _agora(), "mao": [], "status": "pendente",
                               "unidade": _unidade_tip(d, u, t)}
        if rg := regra_tipster(d["usuarios"][u], u, (t or {}).get("tipster")):
            b["unidade_de"] = rg[0]
        _da_tip(b, t, d["usuarios"][u])
        b["outras"], b["outras_aviso"] = linhas, msg
        _outra_casa(d, i, 0)
        _gravar(d)
        _recibo(d, i)
        _gravar(d)
        log.info(f"Track: 👍 de {u} no aviso outras casas {msg} -> aposta {i} ({chave} {b['casa']} @{b['odd']})")
    elif antes and not agora:
        if any(e.get("emoji") == "👾" for e in x["new_reaction"]):
            return True
        for i, b in d["apostas"].items():
            if b["usuario"] == u and msg in (b.get("outras_aviso"), b.get("ivibet_aviso")) and not b.get("excluida") \
                    and b["status"] == "pendente":
                b["excluida"] = _agora()
                if b.get("msg"):
                    _recibo(d, i)
        _gravar(d)
    return True


def _reacao(x):
    if x["chat"].get("type") == "private":  # 👍 do dono num aviso Ivibet do Peixe (08/12) vira aposta
        try:
            __import__("ivibet_peixe").curtir(x)
        except Exception as ex:
            log.error(f"Track: 👍 no aviso Ivibet falhou ({type(ex).__name__}: {ex})")
        return
    if x["chat"]["id"] == __import__("cartao").AVISOS:
        # 14/12 (dono): 👍 na cópia do grupo "Avisos de odd" = 👍 no cartão original do grupo
        orig = __import__("cartao").original_da_copia(x["message_id"])
        if not orig:  # cópia de aviso do Peixe/Caçador
            try:
                __import__("ivibet_peixe").curtir(x)
            except Exception as ex:
                log.error(f"Track: 👍 na cópia do aviso Peixe falhou ({type(ex).__name__}: {ex})")
            return
        x = dict(x, message_id=orig, chat=dict(x["chat"], id=cupula.GRUPO))
        # 14/12 (dono: "meu like nao vai aparecer na msg original também?"): o 👍 dele aparece no original (pela conta dele)
        if str((x.get("user") or {}).get("id")) == "1358662817" and \
                any(e.get("emoji") == "👍" for e in x.get("new_reaction") or []) and \
                not any(e.get("emoji") == "👍" for e in x.get("old_reaction") or []):
            try:
                with cupula._trava:  # a fila é do processo do leitor (arquivo): aqui só soma, sem regravar a velha
                    cupula._reagir_depois.clear()
                cupula.reagir_no_grupo(int(orig), "👍", "agora")
            except Exception as ex:
                log.error(f"Track: 👍 no original {orig} falhou ({type(ex).__name__})")
    if x["chat"]["id"] != cupula.GRUPO or not x.get("user"):
        return
    u = str(x["user"]["id"])
    if x["user"].get("is_bot"):
        return

    def tem(lista):
        return any(e.get("emoji") == "👍" for e in lista)
    antes, agora = tem(x["old_reaction"]), tem(x["new_reaction"])
    msg = x["message_id"]
    with _trava:
        d = _ler()
        if not (d["usuarios"].get(u) or {}).get("unidade"):
            return  # ainda não usa o Track: o 👍 é só um 👍
        if _curtir_ivibet(d, u, msg, antes, agora, x) or _curtir_outras(d, u, msg, antes, agora, x):
            return
        if agora and not antes:
            if not _tentar(d, u, msg, r._ler()["tips"]):
                d["espera"][f"{u}:{msg}"] = time.time()
        elif antes and not agora:
            if any(e.get("emoji") == "👾" for e in x["new_reaction"]):
                return  # o 👾 do bot (sai pela conta do dono) troca a reação: não é a pessoa tirando o 👍
            d["espera"].pop(f"{u}:{msg}", None)
            tips = r._ler()["tips"]  # (15/12: a aposta do robô, aba 🤖 Robô, não sai com o 👍)
            for i, b in d["apostas"].items():
                if b["usuario"] == u and not b.get("excluida") and b["status"] == "pendente" and not b.get("robo") and \
                        (_msg(tips.get(b["tip"])) == str(msg) if not b.get("tip_origem") else
                         str(b["tip_origem"]).endswith(f":{msg}")):  # 10/12: 👍 na mensagem repetida
                    b["excluida"] = _agora()
                    if b.get("msg"):
                        _recibo(d, i)
        else:
            return
        _gravar(d)


# ---------------------------------------------------------------- privado
def _resumo(d, u):
    meus = [b for b in [*d["apostas"].values(), *historico(u).values()] if b["usuario"] == u and not b.get("excluida")]
    fim = [b for b in meus if _lucro(b) is not None]
    lucro, apostado = sum(_lucro(b) for b in fim), sum(b["valor"] for b in fim)
    pend = [b for b in meus if b["status"] == "pendente"]
    txt = (f"📊 <b>Sua planilha</b>\nDecididas: {len(fim)} · apostado {_rs(apostado)}\n"
           f"Lucro: <b>{'-' if lucro < 0 else '+' if lucro > 0 else ''}{_rs(abs(lucro))}</b>")
    if apostado:
        txt += f" · ROI {lucro / apostado * 100:+.1f}%".replace(".", ",")
    txt += f"\nPendentes: {len(pend)} · {_rs(sum(b.get('valor') or 0 for b in pend))}"
    falta = [b for b in meus if not (b.get("valor") and b.get("odd"))]
    return txt + (f"\n⚠️ {len(falta)} sem odd ou valor (fora da conta)" if falta else "")


def _dia_jogo(b):
    """Dia (Brasília) do jogo da aposta; sem horário, o dia em que foi planilhada."""
    try:
        x = datetime.fromisoformat(b.get("inicio") or b["criada"])
        return (x.astimezone(BRT) if x.tzinfo else x).date()
    except (ValueError, TypeError):
        return None


def _resumo_dia(d, u, dia, agora=None):
    """Resumo das apostas com JOGO no dia (26/11, pedido do dono): /resumo = hoje até agora; às 9h do dia seguinte vai
    sozinho o de ontem (jogo de NBA acaba depois das 2h: à meia-noite ainda faltava resultado). None se não apostou."""
    us = d["usuarios"].get(u) or {}
    meus = [b for b in d["apostas"].values() if b["usuario"] == u and not b.get("excluida") and _dia_jogo(b) == dia]
    if not meus:
        return None
    fim = [b for b in meus if _lucro(b) is not None]
    lucro, apostado = sum(_lucro(b) for b in fim), sum(b["valor"] for b in fim)
    g, r_ = sum(1 for b in fim if _lucro(b) > .004), sum(1 for b in fim if _lucro(b) < -.004)
    pend = [b for b in meus if b["status"] == "pendente"]
    sinal = lambda v: ("+" if v > .004 else "-" if v < -.004 else "") + _rs(abs(v))
    # em unidades: cada aposta com a unidade que a pessoa tinha ao planilhar (trocou de R$ 50 para R$ 100: as antigas seguem em 50)
    lucro_u = sum(_lucro(b) / (b.get("unidade") or us.get("unidade") or 1) for b in fim)
    un = lambda v: f" ({'+' if v > .004 else '-' if v < -.004 else ''}{abs(v):.2f}u)".replace(".", ",") if us.get("unidade") else ""
    titulo = f"📅 <b>Seu dia até agora</b> ({dia:%d/%m}, {agora:%H:%M})" if agora else f"📅 <b>Resumo de {dia:%d/%m}</b>"
    txt = f"{titulo}\n\n{len(meus)} aposta{'s' if len(meus) > 1 else ''} · ✅ {g} · ❌ {r_}"
    if len(fim) - g - r_:
        txt += f" · ↩️ {len(fim) - g - r_}"
    if fim:
        txt += f"\nLucro: <b>{sinal(lucro)}</b>{un(lucro_u)}"
        if apostado:
            txt += f" · ROI {lucro / apostado * 100:+.1f}%".replace(".", ",")
        txt += f"\nApostado: {_rs(apostado)}"
    if pend:
        txt += f"\n⏳ {len(pend)} em aberto · {_rs(sum(b.get('valor') or 0 for b in pend))}"
    nome = lambda b: html.escape(f"Tripla HT · {b.get('jogo') or ''}" if b.get("mercado") == "Tripla HT" else b["descricao"])[:70]
    if len(fim) >= 2:
        melhor, pior = max(fim, key=_lucro), min(fim, key=_lucro)
        if _lucro(melhor) > .004:
            txt += f"\n\n🏆 {nome(melhor)} · {sinal(_lucro(melhor))}"
        if _lucro(pior) < -.004:
            txt += f"\n💀 {nome(pior)} · {sinal(_lucro(pior))}"
    falta = [b for b in meus if not (b.get("valor") and b.get("odd"))]
    if falta:
        txt += f"\n⚠️ {len(falta)} sem odd ou valor (fora da conta)"
    return txt


MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


def _resumo_mes(d, u, hoje):
    """Bloco "No mês" do /resumo (26/11: no lugar do total da planilha): apostas com jogo no mês corrente."""
    us = d["usuarios"].get(u) or {}
    meus = [b for b in [*d["apostas"].values(), *historico(u).values()] if b["usuario"] == u and not b.get("excluida")
            and (x := _dia_jogo(b)) and (x.year, x.month) == (hoje.year, hoje.month)]
    fim = [b for b in meus if _lucro(b) is not None]
    lucro, apostado = sum(_lucro(b) for b in fim), sum(b["valor"] for b in fim)
    lucro_u = sum(_lucro(b) / (b.get("unidade") or us.get("unidade") or 1) for b in fim)
    pend = [b for b in meus if b["status"] == "pendente"]
    txt = (f"📊 <b>No mês ({MESES[hoje.month - 1]})</b>\nDecididas: {len(fim)} · apostado {_rs(apostado)}\n"
           f"Lucro: <b>{'-' if lucro < -.004 else '+' if lucro > .004 else ''}{_rs(abs(lucro))}</b>")
    if us.get("unidade"):
        txt += f" ({'-' if lucro_u < -.004 else '+' if lucro_u > .004 else ''}{abs(lucro_u):.2f}u)".replace(".", ",")
    if apostado:
        txt += f" · ROI {lucro / apostado * 100:+.1f}%".replace(".", ",")
    return txt + f"\nPendentes: {len(pend)} · {_rs(sum(b.get('valor') or 0 for b in pend))}"


def _laco_resumo():
    """Às 9h (Brasília) manda o resumo de ONTEM para quem apostou (e não desligou com /resumodiario)."""
    while True:
        try:
            agora = datetime.now(BRT)
            if agora.hour >= 9:
                with _trava:
                    d = _ler()
                    hoje = agora.date().isoformat()
                    if "resumo_enviado" not in d:  # 1ª vez ligado: começa no dia seguinte (não manda o de ontem fora de hora)
                        d["resumo_enviado"] = hoje
                        _gravar(d)
                        envios = []
                    elif d.get("resumo_enviado") != hoje and agora.hour < 14:  # (bot parado de manhã: até 14h ainda manda)
                        ontem = agora.date() - timedelta(days=1)
                        envios = [(u, t) for u, us in d["usuarios"].items() if not us.get("sem_resumo") and liberado(u)
                                  and (t := _resumo_dia(d, u, ontem))]
                        d["resumo_enviado"] = hoje
                        _gravar(d)
                    else:
                        envios = []
                for u, t in envios:
                    try:
                        _mandar(u, t + "\n\n<i>Para não receber mais: /resumodiario</i>")
                    except Exception as ex:
                        log.error(f"Track: resumo diário {u} ({type(ex).__name__})")
                    time.sleep(1)
        except Exception as ex:
            log.error(f"Track: resumo diário ({type(ex).__name__}: {ex})")
        time.sleep(60)


AJUDA = ("Dê 👍 numa tip da Cúpula e ela entra na sua planilha: só dê 👍 no que apostou. Tirou o 👍, sai.\n\n"
         "📷 Aposta de outro grupo: mande o print aqui com a legenda\n<i>1ª linha: casa\n2ª linha: tipster\n"
         "3ª linha (opcional): valor (R$ ou US$) ou unidades</i>\n\n"
         "/tutorial – como funciona, em 3 passos\n/resumo – seu dia até agora e o mês\n/resumodiario – liga/desliga o resumo das 9h\n/pendentes – apostas em aberto\n/unidade 50 – valor da sua unidade\n"
         "/unidade lucxs 50 – unidade própria de um tipster · /unidades – ver a lista\n"
         "/painel – sua planilha completa, no navegador\n/sair – desconecta o painel de todos os aparelhos\n"
         "/recibo – liga/desliga o recibo de cada aposta\n"
         "/deposito stake 300 · /saque stake 200 · /saldo stake 1500 – controle de cada casa (em dólar: /saldo cloudbet US$ 300)\n"
         "/banco 1000 · /aporte 500 · /retirada 200 – o dinheiro fora das casas\n"
         "/wallet 334 – saldo da carteira (MetaMask), em dólar · /wallet 0x… – lê sozinho da blockchain")


TUTORIAL = (
    "📘 <b>Passo 1 de 3 · Planilhar</b>\n\nApostou numa tip da Cúpula? Dê 👍 nela no grupo e pronto: entra na sua planilha "
    "com casa, odd e valor. Tirou o 👍, sai.\n\nSó dê 👍 no que você apostou de verdade.",
    "📷 <b>Passo 2 de 3 · Aposta de fora</b>\n\nApostou em outro grupo ou por conta própria? Mande o print aqui, com a legenda:\n"
    "<i>1ª linha: casa\n2ª linha: tipster</i>\n\nEu leio o print e planilho. Pode mandar vários de uma vez.",
    "📈 <b>Passo 3 de 3 · Painel</b>\n\nMande /painel e eu te dou um código para abrir sua planilha no navegador: lucro, gráficos, "
    "apostas ao vivo e o saldo de cada casa (aba Bancas).\n\nOs resultados das tips da Cúpula entram sozinhos quando o jogo acaba. "
    "Para ver este tutorial de novo: /tutorial")


def _tutorial(u):
    def vai():
        for t in TUTORIAL:
            time.sleep(2)
            _mandar(u, t)
    threading.Thread(target=vai, daemon=True).start()


def _usuario(d, pessoa):
    return d["usuarios"].setdefault(str(pessoa["id"]), {"nome": pessoa.get("first_name"), "unidade": None, "recibo": True,
                                                        "desde": _agora()})


def _valor_digitado(campo, txt, us):
    return (casa_padrao(txt[:30]) if campo == "casa" else nome_tipster(us, txt[:30])) if campo in ("casa", "tipster") else txt if campo == "valor" and dinheiro(txt) else None if campo == "valor" else _num(txt)


def _texto_recebido(m):
    u, txt = str(m["from"]["id"]), (m.get("text") or "").strip()
    if not liberado(u):
        _mandar(u, "O Cúpula Track é só para membros do grupo da Cúpula.")
        return
    if m.get("photo") or m.get("document"):
        __import__("track_print").recebido(m)
        return
    cmd, _, resto = txt.partition(" ")
    if not cmd.startswith("/") and _digitando.get(u, (None,))[0] is not None and BANCO_TRACK:
        return _editar_digitado(u, txt)
    with _trava:
        d = _ler()
        us = _usuario(d, m["from"])
        if cmd.startswith("/"):
            _digitando.pop(u, None)
        if cmd == "/resumo":
            agora = datetime.now(BRT)
            dia = _resumo_dia(d, u, agora.date(), agora) or f"📅 <b>Seu dia até agora</b> ({agora:%d/%m, %H:%M})\n\nNenhuma aposta com jogo hoje."
            _mandar(u, dia + "\n\n" + _resumo_mes(d, u, agora.date()))
        elif cmd == "/resumodiario":
            us["sem_resumo"] = not us.get("sem_resumo")
            _mandar(u, "🔕 Resumo diário desligado. Para ligar de novo: /resumodiario" if us["sem_resumo"] else
                    "🔔 Resumo diário ligado: todo dia às 9h chega o resumo das apostas do dia anterior.")
        elif cmd == "/pendentes":
            p = [b for b in d["apostas"].values() if b["usuario"] == u and not b.get("excluida") and b["status"] == "pendente"]
            linhas = [f"• {html.escape(b['descricao'][:90])} @{b.get('odd') or '?'} · "
                      f"{_rs(b['valor']) if b.get('valor') else 'sem valor'}" for b in p[-30:]]
            _mandar(u, f"⏳ <b>{len(p)} pendentes</b>\n" + "\n".join(linhas))
        elif cmd in ("/painel", "/start") and (cmd == "/painel" or resto == "painel"):
            c = __import__("track_web").novo_codigo(u)
            _mandar(u, f"📈 <b>Seu painel</b>\n\nEntre em {URL}\ncom o código <code>{c[:4]}-{c[4:]}</code>\n\n"
                       "Vale 10 minutos e uma vez só. Não mande para ninguém.",
                    [[{"text": "Abrir no navegador", "url": f"{URL}#{c}"}]])
        elif cmd == "/sair":
            __import__("track_web").sair_de_tudo(d, u)
            _mandar(u, "🔒 Saí de todos os aparelhos. Para entrar de novo: /painel")
        elif cmd == "/wallet" and __import__("carteira").endereco_ok(resto):   # 26/12: um ou vários endereços (EVM/Solana)
            es = __import__("carteira").enderecos(resto)
            us["wallet_end"] = " ".join(es)
            _mandar(u, f"👛 {'Carteira ligada' if len(es) == 1 else f'{len(es)} carteiras ligadas (somadas)'}: o saldo passa a vir da "
                       "blockchain sozinho (a cada 10 min). Só leitura.\nPara desligar: /wallet desligar")
            threading.Thread(target=_ler_carteiras, daemon=True).start()
        elif cmd == "/wallet" and resto.strip().lower() in ("desligar", "off"):
            us.pop("wallet_end", None)
            _mandar(u, "👛 Leitura automática desligada. Atualize com /wallet 334,21.")
        elif cmd == "/wallet":
            v = valor_dinheiro(resto) if resto.strip() else None
            if v is None:
                w = us.get("wallet")
                _mandar(u, f"👛 Wallet: US${_rs(w['saldo'])[2:]}" if w else "Use assim: /wallet 334,21")
            else:
                mov_banca(d, u, "wallet", "Wallet", v)
                _mandar(u, f"👛 Wallet: US${_rs(v)[2:]} anotado.")
        elif cmd in ("/banco", "/aporte", "/retirada"):
            v = valor_dinheiro(resto) if resto.strip() else None
            if v is None:
                _mandar(u, f"Use assim: {cmd} 1000")
            else:
                mov_banca(d, u, cmd[1:], "Banco", v)
                _mandar(u, {"/banco": "🏦 Saldo do banco", "/aporte": "➕ Aporte", "/retirada": "➖ Retirada"}[cmd] + f": {_rs(v)} anotado.")
        elif cmd in ("/deposito", "/depósito", "/saque", "/saldo"):
            m = re.fullmatch(r"(.+?)\s+((?:r\$|us\$|u\$|\$)?\s*[\d.,]+)\s*(usd|usdt|d[oó]lar(?:es)?|reais)?", resto.strip(), re.I)
            v = valor_dinheiro(m.group(2)) if m else None
            dol = bool(m and (re.search(r"\$", m.group(2)) and not re.match(r"r\$", m.group(2), re.I) or (m.group(3) or "").lower() not in ("", "reais")))
            if not m or v is None:
                _mandar(u, f"Use assim: {cmd} stake 300")
            else:
                casa = mov_banca(d, u, {"/saque": "saque", "/saldo": "saldo"}.get(cmd, "deposito"), m.group(1), v, moeda="USD" if dol else None)
                em_dolar = (d["usuarios"][u].get("bancas") or {}).get(casa, {}).get("moeda") == "USD"
                quanto = f"US${_rs(v)[2:]}" if em_dolar else _rs(v)
                _mandar(u, {"/saque": "💸 Saque", "/saldo": "🏦 Saldo"}.get(cmd, "💰 Depósito") + f" de {quanto} na {html.escape(casa)} anotado."
                        + ("\nA conta da casa recomeça deste valor." if cmd == "/saldo" else "") + "\nVeja tudo em Bancas, no /painel.")
        elif cmd == "/tutorial":
            _tutorial(u)
        elif cmd == "/recibo":
            us["recibo"] = not us.get("recibo", True)
            _mandar(u, "🔔 Recibos ligados." if us["recibo"] else "🔕 Recibos desligados (só aviso se faltar casa, odd ou valor).")
        elif cmd == "/unidades" or (cmd == "/unidade" and re.search(r"[A-Za-zÀ-ú]", resto or "")):
            # 18/12: unidade por tipster. "/unidade lucxs 50" liga · "/unidade lucxs" (ou "lucxs normal") volta ao normal
            m = re.fullmatch(r"(.+?)\s+(?:r\$\s*)?(\d+(?:[.,]\d+)?)", (resto or "").strip(), re.I)
            try:
                if cmd == "/unidades" or not resto:
                    pass
                elif m and _num(m.group(2)):
                    nome = unidade_tipster(us, m.group(1), _num(m.group(2)))
                    _mandar(u, f"✅ {html.escape(nome.title())}: unidade <b>{_rs(_num(m.group(2)))}</b> nas próximas tips dele.")
                else:
                    nome = unidade_tipster(us, re.sub(r"\s+(normal|padr[aã]o|tirar|remover)$", "", resto.strip(), flags=re.I), None)
                    _mandar(u, f"✅ {html.escape(nome.title())} volta a usar a sua unidade normal.")
            except ValueError as ex:
                _mandar(u, f"⚠️ {html.escape(str(ex))}")
            _mandar(u, texto_unidades(us))
        elif cmd == "/unidade" and _num(resto):
            _unidade(d, u, _num(resto))
        elif cmd.startswith("/") or u not in _digitando:
            if us["unidade"] and cmd != "/unidade":
                _mandar(u, f"🏛 <b>Cúpula Track</b>\n{AJUDA}\n\nSua unidade: {_rs(us['unidade'])}")
            else:
                _digitando[u] = (None, "unidade")
                _mandar(u, "🏛 <b>Cúpula Track</b>\n\nQuanto vale <b>1 unidade</b> (1%) para você? Toque ou digite o valor:",
                        [[{"text": f"R${v}", "callback_data": f"u:{v}"} for v in (10, 25, 50, 100)]])
        else:
            i, campo = _digitando[u]
            v = _valor_digitado(campo, txt, us)
            if not v or (campo == "odd" and v <= 1):
                _mandar(u, "Não entendi. Mande só o número, ex.: " + ("2,10" if campo == "odd" else "85,00 (ou US$ 10 para dólar)"))
                return
            _digitando.pop(u, None)
            if campo == "unidade":
                _unidade(d, u, v)
            else:
                _mudar(d, i, campo, v)
                _gravar(d)
                _mandar(u, "✅ Mudado.")
                return
        _gravar(d)


def _unidade(d, u, v):
    novo = d["usuarios"][u].get("unidade") is None and not d["usuarios"][u].get("tutorial")
    d["usuarios"][u]["unidade"] = v  # vale das próximas em diante: as já planilhadas ficam com o valor que têm
    _digitando.pop(u, None)
    if not novo:
        _mandar(u, f"✅ Sua unidade: <b>{_rs(v)}</b>\n\n{AJUDA}")
    else:  # primeira vez: em vez da lista de comandos, o tutorial em 3 mensagens curtas
        d["usuarios"][u]["tutorial"] = _agora()
        _mandar(u, f"✅ Sua unidade: <b>{_rs(v)}</b>\n\nAgora, em 1 minuto, como funciona:")
        _tutorial(u)


def _mudar(d, i, campo, v, atualizar=True):
    b = d["apostas"][i]
    if campo == "valor" and isinstance(v, str):
        por_valor(b, v)
        b.pop("usd_auto", None)
    else:
        b[campo] = v
    if campo not in b["mao"]:
        b["mao"].append(campo)
    if campo in ("casa", "valor"):
        moeda_da_casa(b, d["usuarios"].get(b["usuario"]))
    if atualizar:
        _recibo(d, i, None if b.get("casa") else "casa")


from concurrent.futures import ThreadPoolExecutor

_avisos_telegram = ThreadPoolExecutor(max_workers=4, thread_name_prefix="track-ack")


def _responder_clique(cid, aviso=None):
    try:
        _api("answerCallbackQuery", callback_query_id=cid, **({"text": aviso} if aviso else {}))
    except Exception as ex:
        log.warning("Track: falha no reconhecimento do clique (%s)", type(ex).__name__)


def _antecipar_cliques(lote):
    # Só retirar o indicador de espera. Ações com aviso dependem do resultado.
    enviados = set()
    for x in lote:
        c = x.get("callback_query") or {}
        if (c.get("data") or "").partition(":")[0] in ("dig", "res", "menu", "casa", "c", "s", "del", "volta"):
            if c.get("id") and c["id"] not in enviados:
                _avisos_telegram.submit(_responder_clique, c["id"])
                enviados.add(c["id"])
    return enviados


def _pedir_campo(u, i, campo):
    _digitando.pop(u, None)
    _mandar(u, "✏️ " + {"odd": "Digite a odd (ex.: 2,10)", "valor": "Digite o valor (ex.: 85,00 ou US$ 10)",
                        "casa": "Digite o nome da casa", "tipster": "Digite o nome do tipster"}[campo])
    _digitando[u] = (i, campo)


def _abrir_campo(c, u, partes):
    # A abertura não altera a planilha. Se mudou a mensagem, usar o fluxo de gravação.
    if not BANCO_TRACK or partes[0] != "dig" or len(partes) != 3:
        return False
    i = partes[1]
    linha = _banco()._con().execute("SELECT dados FROM linhas WHERE chave=?", (i,)).fetchone()
    b = json.loads(linha[0]) if linha else {}
    if b.get("usuario") != u or b.get("excluida"):
        return True
    if b.get("msg") != c["message"]["message_id"]:
        return False
    _pedir_campo(u, i, partes[2])
    return True


def _tip_recibo(b):
    chave = b.get("tip")
    if not chave:
        return None
    if not r.BANCO_TIPS:
        return r._ler()["tips"].get(chave)
    linha = r._banco()._con().execute("SELECT dados FROM linhas WHERE chave=?", (chave,)).fetchone()
    return json.loads(linha[0]) if linha else None


@contextmanager
def _registro_recibo(u, i, restaurar=False):
    # A mesma trava dos demais escritores. Nunca passar a visão parcial para _gravar.
    with _trava:
        if not BANCO_TRACK:
            d = _ler()
            b = d["apostas"].get(i)
            if not b or b["usuario"] != u or (b.get("excluida") and not restaurar):
                yield None
                return
            yield d
            _gravar(d)
            return
        banco = _banco()
        con = banco._con()
        banco._begin(con)
        mudou = False
        try:
            linha = con.execute("SELECT dados FROM linhas WHERE chave=?", (i,)).fetchone()
            b = json.loads(linha[0]) if linha else {}
            if b.get("usuario") != u or (b.get("excluida") and not restaurar):
                yield None
            else:
                us = json.loads(con.execute("SELECT dados FROM meta WHERE chave='usuarios'").fetchone()[0]).get(u) or {}
                yield {"usuarios": {u: us}, "apostas": {i: b}}
                if b != json.loads(linha[0]):
                    _normalizar_recibo(b)
                    con.execute("UPDATE linhas SET dados=? WHERE chave=?", (json.dumps(b, ensure_ascii=False), i))
                    if con.execute("UPDATE controle SET versao=versao+1 WHERE id=1").rowcount != 1:
                        raise RuntimeError("Versão indisponível")
                    mudou = True
        except BaseException:
            banco._fim(con, ok=False)
            raise
        banco._fim(con)
        if mudou:
            with _mudou:
                GRAVACOES[0] += 1
                _mudou.notify_all()


def _editar_digitado(u, txt):
    i, campo = _digitando[u]
    with _registro_recibo(u, i) as d:
        if d is None:
            _digitando.pop(u, None)
            return
        b = d["apostas"][i]
        v = _valor_digitado(campo, txt, d["usuarios"][u])
        valido = v and (campo != "odd" or v > 1)
        if valido:
            _mudar(d, i, campo, v, atualizar=False)
            _contas_padrao(b)
    if not valido:
        return _mandar(u, "Não entendi. Mande só o número, ex.: " + ("2,10" if campo == "odd" else "85,00 (ou US$ 10 para dólar)"))
    _digitando.pop(u, None)
    _recibo(d, i, None if b.get("casa") else "casa")
    _mandar(u, "✅ Mudado.")


def _acao_recibo(c, u, partes):
    acao, i = partes[:2]
    aviso = parte = None
    with _registro_recibo(u, i, acao == "volta") as d:
        if d is None:
            return None, None, None
        b = d["apostas"][i]
        b["msg"] = c["message"]["message_id"]
        if acao == "c":
            casa = casa_padrao(":".join(partes[2:]))
            t = _tip_recibo(b) or {}
            alt = next((a for a in t.get("alternativas") or [] if a.get("casa") == casa), None)
            if alt:  # a tip dava odd/unidade para essa casa
                for campo, v in (("odd", alt.get("odd")), ("valor", round((alt.get("unidades") or 0) * b["unidade"], 2))):
                    if v and campo not in b["mao"]:
                        b[campo] = v
                        b["mao"].append(campo)
            _mudar(d, i, "casa", casa, atualizar=False)
            if not alt:
                recontar(b)
        elif acao == "s":
            if partes[2] == "auto":
                b["mao"] = [m for m in b["mao"] if m != "status"]
                st = (_tip_recibo(b) or {}).get("status")
                b.pop("conferir", None)
                b["status"] = st if st in FRACAO else "pendente"
            elif partes[2] in NOME_STATUS:
                _mudar(d, i, "status", partes[2], atualizar=False)
        elif acao == "oc" and b.get("outras"):  # 09/12: casa do aviso "Mesma aposta em outras casas"
            _outra_casa(d, i, max(0, min(int(partes[2]), len(b["outras"]) - 1)))
            aviso = f"{b['casa']} @{b['odd']:g}: {_rs(b['valor'])}"
        elif acao == "cc":  # 20/12: liga/desliga uma conta da casa nessa aposta
            us_ = d["usuarios"].get(str(b.get("usuario"))) or {}
            T = [c for c in contas_da_casa(us_, b.get("casa")) if c.get("ativa", True)]
            k = int(partes[2])
            if 0 <= k < len(T):
                marc = ids_da_aposta(us_, b)
                x = T[k]["id"]
                nova = [y for y in marc if y != x] if x in marc else marc + [x]
                if nova:
                    marcar_contas(b, [y for y in (c["id"] for c in T) if y in nova])
                    aviso = f"{len(nova)} conta{'s' if len(nova) > 1 else ''}: {_rs(b['valor'])}"
                else:
                    aviso = "Fica pelo menos uma conta"
        elif acao == "ct" and (c_ := _contas(b)):  # 08/12: quantas contas da 99play pegaram
            b.pop("conta_lista", None)
            n = max(1, min(int(partes[2]), c_[0]))
            b["contas"], b["valor"] = n, round(n * c_[1], 2)
            if "valor" not in b["mao"]:
                b["mao"].append("valor")
            aviso = f"{n} conta{'s' if n > 1 else ''}: {_rs(b['valor'])}"
        elif acao in ("casa", "res", "menu"):
            parte = {"casa": "casa", "res": "status"}.get(acao)
        elif acao == "del":
            b["excluida"] = _agora()
        elif acao == "volta":
            b.pop("excluida", None)
        if acao != "dig":
            _contas_padrao(b)
        if acao == "s" and not b.get("casa"):
            parte = "casa"
    return d, parte, aviso


def _clique(c, antecipado=False):
    u, partes = str(c["from"]["id"]), c["data"].split(":")
    aviso = None
    try:
        if not liberado(u) or _abrir_campo(c, u, partes):
            return
        if partes[0] in ("dig", "c", "s", "oc", "cc", "ct", "casa", "res", "menu", "del", "volta"):
            d, parte, aviso = _acao_recibo(c, u, partes)
            if not antecipado:
                _avisos_telegram.submit(_responder_clique, c["id"], aviso)
                antecipado = True
            if d is not None:
                if partes[0] == "dig":
                    _pedir_campo(u, partes[1], partes[2])
                else:
                    _recibo(d, partes[1], parte)
            return
        with _trava:
            d = _ler()
            acao = partes[0]
            if acao == "u":
                _usuario(d, c["from"])
                _unidade(d, u, float(partes[1]))
            elif acao == "ptodas":
                aviso = __import__("track_print").planilhar_todas(c, u)
                return
            elif acao in ("pok", "pno"):
                aviso = __import__("track_print").clique(c, u, acao, partes[1])
                return
            elif acao == "velha":
                chave = ":".join(partes[1:])
                t = r._ler()["tips"].get(chave)
                i = _criar(d, u, chave, t) if t and (d["usuarios"].get(u) or {}).get("unidade") else None
                if i:
                    d["apostas"][i]["msg"] = c["message"]["message_id"]
                    _recibo(d, i)
                else:
                    aviso = "Já está na sua planilha."
            _gravar(d)
    finally:
        if not antecipado:
            _responder_clique(c["id"], aviso)


# ---------------------------------------------------------------- acompanhar as tips
def _precisa_sincronizar():
    """19/12 (dono: "tá tudo muito lento... demorando pra alterar no painel"): a volta de 10 s segurava a trava do Track
    (painel e bot esperando) por 0,6-4,5 s mesmo quando não tinha nada para mudar. Agora confere SEM a trava, numa cópia;
    só pega a trava quando há 👍 esperando tip ou alguma aposta muda."""
    # 30/12 (servidor no limite): as tips aqui só são LIDAS -> cópia compartilhada em vez de copiar as ~19 mil tips a cada 10 s
    d, tips = _ler(), (r._banco().ler_consulta()["tips"] if r.BANCO_TIPS else r._ler()["tips"])
    if d["espera"]:
        return True
    for b in d["apostas"].values():
        t = tips.get(b["tip"])
        if b.get("excluida") or not t or t.get("status") == "descartada":
            continue
        if _da_tip(b, t, d["usuarios"].get(b["usuario"])):
            return True
    return False


def _sincronizar():
    if not _precisa_sincronizar():
        return
    with _trava:
        d, tips, mexeu = _ler(), r._ler()["tips"], False
        for k, quando in list(d["espera"].items()):
            u, msg = k.split(":")
            if time.time() - quando > ESPERA_TIP or _tentar(d, u, int(msg), tips):
                d["espera"].pop(k)
                mexeu = True
        for i, b in d["apostas"].items():
            t = tips.get(b["tip"])
            # tip descartada (ou apagada): a aposta da pessoa continua, ela marca o resultado
            if b.get("excluida") or not t or t.get("status") == "descartada":
                continue
            if _da_tip(b, t, d["usuarios"].get(b["usuario"])):
                mexeu = True
                if b.get("msg"):
                    _recibo(d, i)
        if mexeu:
            _gravar(d)


def _ler_carteiras():
    """Wallet de quem ligou o endereço: lê o saldo na blockchain (só leitura). Histórico: no máximo 1 registro por hora."""
    import carteira
    with _trava:
        quem = {u: x["wallet_end"] for u, x in _ler()["usuarios"].items() if x.get("wallet_end")}
    for u, end in quem.items():
        lido = carteira.ler(end)
        if not lido:
            continue
        with _trava:
            d = _ler()
            us = d["usuarios"].get(u)
            if not us or us.get("wallet_end") != end:
                continue
            us["wallet"] = {"saldo": lido["total"], "quando": _agora(), "itens": lido["itens"], "auto": True}
            h = us.setdefault("wallet_hist", [])
            if not h or h[-1][0][:13] != _agora()[:13] or abs(h[-1][1] - lido["total"]) >= 0.01:
                if h and h[-1][0][:13] == _agora()[:13]:
                    h.pop()
                h.append([_agora(), lido["total"]])
            us["wallet_hist"] = h[-400:]
            _gravar(d)


def _laco_carteiras():
    while True:
        try:
            _ler_carteiras()
        except Exception as ex:
            log.error(f"Track: wallet ({type(ex).__name__}: {ex})")
        time.sleep(600)


def _laco_tips():
    while True:
        try:
            _sincronizar()
        except Exception as ex:
            log.error(f"Track: conferência falhou ({type(ex).__name__}: {ex})")
        time.sleep(10)


def vigiar():
    if not CHAVE.exists():
        log.error("Track: falta track_token.txt")
        return
    try:
        _api("setMyCommands", commands=[{"command": c, "description": t} for c, t in (
            ("painel", "Sua planilha completa"), ("tutorial", "Como funciona, em 3 passos"), ("resumo", "Seu dia até agora e o mês"), ("resumodiario", "Liga/desliga o resumo das 9h"), ("pendentes", "Apostas em aberto"),
            ("unidade", "Valor da sua unidade"), ("unidades", "Unidade por tipster"), ("recibo", "Liga/desliga os recibos"), ("deposito", "Depósito numa casa"), ("saque", "Saque de uma casa"), ("saldo", "Saldo real de uma casa"), ("wallet", "Saldo da wallet (US$)"), ("sair", "Desconectar o painel"))])
    except Exception as ex:
        log.error(f"Track: {ex}")
    threading.Thread(target=_laco_tips, daemon=True).start()
    threading.Thread(target=dolar, daemon=True).start()
    threading.Thread(target=_laco_resumo, daemon=True).start()  # resumo do dia anterior, às 9h
    threading.Thread(target=_laco_carteiras, daemon=True).start()  # wallets ligadas à blockchain (só leitura)  # cotação do dia já guardada (o painel usa nas casas em dólar)
    __import__("track_print").ligar()  # prints de apostas de fora
    threading.Thread(target=__import__("track_web").ligar, daemon=True).start()  # painel na web
    offset = None
    while True:
        try:
            lote = _api("getUpdates", offset=offset, timeout=25,
                        allowed_updates=["message", "callback_query", "message_reaction"])
        except Exception as ex:
            log.error(f"Track: {ex}")
            time.sleep(5)
            continue
        antecipados = _antecipar_cliques(lote)
        for x in lote:
            offset = x["update_id"] + 1
            try:
                if x.get("message_reaction"):
                    _reacao(x["message_reaction"])
                elif x.get("callback_query"):
                    _clique(x["callback_query"], x["callback_query"].get("id") in antecipados)
                elif (x.get("message") or {}).get("chat", {}).get("type") == "private":
                    _texto_recebido(x["message"])
            except Exception as ex:
                log.error(f"Track: update falhou ({type(ex).__name__}: {ex})")
