"""
Tips da "Cúpula" (fórum do Telegram) -> oferta de aposta na Cloudbet com botão ✅ Apostar / ❌ Pular.

Fluxo:
  1. buscar(): lê as mensagens novas dos tópicos (com a SUA conta do Telegram, só leitura).
  2. Entende a tip (Lucxs: formato padronizado; Lemos: "Garland -7.5 Assists | 1,6u | link da Cloudbet").
  3. Acha o mesmo mercado na Cloudbet (jogo, jogador, mercado, linha) e confere a odd com o "fair" da tip.
  4. Manda a oferta no Telegram com os botões. Nada é apostado sem você apertar ✅.
  5. apostar(oferta): quando você aperta ✅, confere a odd de novo e aposta pela API oficial da Cloudbet.

1 unidade = 1% = R$50 (UNIDADE_BRL, desde 16/12/2026; R$100 de 07/12 a 15/12, R$50 de 07/11 a 06/12, R$100 de 03/11 a 06/11). Valor = unidades da tip × R$50, em USDC pela cotação da Cloudbet.
Os mercados de jogador não vêm na API de odds oficial, só nos dados públicos do site
(/sports-api/c/v6/sports/events/{id}); a aposta em si vai pela API oficial (/v4/bets/place/straight).
"""
import asyncio
import json
import logging
import math
import os
import re
import shutil
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone

# Tesseract com 1 thread: no servidor (2 CPUs limitadas) as threads brigam e um print levava 30-90 s; com 1, ~4 s
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
from pathlib import Path

import requests

import cloudbet as cb

PASTA = Path(__file__).resolve().parent
ESTADO = PASTA / "cupula_estado.json"
SESSAO = PASTA / "sessao_cupula"  # cópia do login do leitor_tips (os dois podem rodar ao mesmo tempo)
GRUPO = -1004331145790
TOPICOS = {54: "Lucxs", 44: "Lemos", 47: "2%", 53: "Envios Cúpula"}
UNIDADE_BRL = 50.0  # 1u = 1% = stake = R$50 (Erik, 16/12/2026: "toda a minha stake na cupula será de 50 reais"; R$100 de 07/12 a 15/12)
COTACAO = "https://www.cloudbet.com/sports-data/currency-service/v2/exchange-rate.json"  # a mesma do site
JANELA_MIN = 120  # tip com até 2 h (o bot estava desligado/atrasado) ainda é avaliada; as travas barram odd velha
POSTAR_NO_TOPICO = None  # odd maior na Cloudbet: responde a tip no tópico (None = TODOS os tópicos de tips)
_CONEXAO = {}  # cliente do Telegram + laço (para postar no grupo a partir de outra thread)
APOSTA_PELO_BOT = False  # 30/10: o usuário passou a apostar manualmente — a oferta vem sem botão (só o aviso com odd/valor/link)
LIMITE_APOSTA = None  # sem trava de valor (pedido do usuário 29/10); ex.: 50.0 = no máximo US$50 por aposta
SITE = "https://www.cloudbet.com/sports-api/c/v6/sports/events/{}?entities=all&locale=en"
LIGAS = {"NBA": ("basketball", "basketball-usa-nba"), "NHL": ("ice_hockey", "ice-hockey-usa-nhl"),
         "NFL": ("american_football", "american-football-usa-nfl"), "WNBA": ("basketball", "basketball-usa-wnba")}
# como o tipster escreve o mercado -> pedaço do nome do mercado na Cloudbet (player_props_<isto>_player_ou_incl_ot)
MERCADOS = {
    "basketball": [
        (r"p\s*\+\s*r\s*\+\s*a|pra\b|pontos\s*\+\s*rebotes\s*\+\s*assist", "points_and_assists_and_rebounds"),
        (r"p\s*\+\s*r\b|pontos\s*\+\s*rebotes", "points_and_rebounds"),
        (r"p\s*\+\s*a\b|pontos\s*\+\s*assist", "points_and_assists"),
        (r"r\s*\+\s*a\b|a\s*\+\s*r\b|rebotes\s*\+\s*assist", "assists_and_rebounds"),
        (r"roubos?\s*\+\s*tocos?|steals\s*\+\s*blocks", "steals_and_blocks"),
        (r"bolas? de 3|cestas? de 3|3\s*pt|3 pontos|threes|3 point", "three_pointers"),
        (r"rebot|rebound|\breb\b", "rebounds"),
        (r"assist|\bast\b", "assists"),
        (r"roubo|steal", "steals"),
        (r"toco|bloqueio|block", "blocks"),
        (r"turnover|perdas? de bola", "turnovers"),
        (r"ponto|point|\bpts\b", "points"),
    ],
    "ice_hockey": [
        (r"chutes? ao gol|shots? on (goal|target)|\bsog\b|finaliza", "shots_on_target"),
        (r"chutes? bloqueados?|blocked", "blocked_shots"),
        (r"defesa|save", "saves"),
        (r"assist", "assists"),
        (r"ponto|point", "points"),
        (r"\bgols?\b|goal", "goals"),
    ],
    "american_football": [
        (r"jardas? (de )?passe|passing yards", "passing_yards"),
        (r"jardas? (de )?corrida|rushing yards", "rushing_yards"),
        (r"jardas? (de )?recep|receiving yards", "receiving_yards"),
        (r"recep|receptions", "receptions"),
    ],
}

log = logging.getLogger("cupula")
_trava = threading.RLock()  # reentrante: a mesma linha de trabalho pode pegar de novo (antes travava tudo)


class _TravaArquivo:
    """19/12 (dono: "faz agora" — conferência/ao vivo num serviço próprio, cupula-resultados): os dois serviços gravam
    as mesmas tips, então a trava tem que valer entre os processos. RLock dentro do processo + flock em cupula.lock
    (igual à trava do Track, track._TravaTrack)."""
    def __init__(self):
        self._r, self._n, self._f = threading.RLock(), 0, None

    def __enter__(self):
        self._r.acquire()
        self._n += 1
        if self._n == 1:
            try:
                import fcntl
                arq = Path(__file__).resolve().parent / "cupula.lock"
                try:
                    self._f = open(arq, "a")
                except PermissionError:
                    self._f = open(arq, "r")
                fcntl.flock(self._f, fcntl.LOCK_EX)
            except ImportError:
                self._f = None
        return self

    def __exit__(self, *a):
        self._n -= 1
        if self._n == 0 and self._f:
            try:
                self._f.close()  # fechar solta o flock
            finally:
                self._f = None
        self._r.release()

    def acquire(self, *a, **k):
        self.__enter__()
        return True

    def release(self):
        self.__exit__()


_REF_POST = [None]  # 23/12: função que acha a tip original de um APORTE (montada junto com os canais do Peixe)

def trava_entre_processos():
    """Liga a trava entre processos (cupula_servidor.py e resultados_servidor.py chamam ao ligar)."""
    global _trava
    if not isinstance(_trava, _TravaArquivo):
        _trava = _TravaArquivo()


# ---- ponte (19/12): o serviço cupula-resultados não tem a conexão da conta do Telegram; para responder/editar no
# grupo PELA CONTA (tip postada por outro bot, que o bot não enxerga), pede ao serviço cupula por 127.0.0.1.
PONTE_PORTA = 8791


def ligar_ponte():
    """No serviço cupula: atende os pedidos do cupula-resultados (só da própria máquina)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class P(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                p = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if p.get("acao") == "responder":
                    r = responder_no_grupo(int(p["msg"]), p["texto"])
                elif p.get("acao") == "editar":
                    r = editar_no_grupo(int(p["msg"]), p["texto"])
                else:
                    raise ValueError("ação desconhecida")
                corpo, cod = json.dumps({"r": r}).encode(), 200
            except Exception as ex:
                corpo, cod = json.dumps({"erro": str(ex)}).encode(), 500
            self.send_response(cod)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", PONTE_PORTA), P)
    threading.Thread(target=srv.serve_forever, daemon=True, name="ponte").start()


def _pela_ponte(acao, msg_id, texto_html):
    """No cupula-resultados (PONTE=1): pede ao serviço cupula. None/False se não deu."""
    try:
        r = requests.post(f"http://127.0.0.1:{PONTE_PORTA}/", json={"acao": acao, "msg": msg_id, "texto": texto_html},
                          timeout=40)
        return r.json().get("r")
    except Exception as ex:
        log.error(f"Cúpula: ponte ({acao} {msg_id}) falhou -> {type(ex).__name__}")
        return None


PONTE = os.getenv("CUPULA_PONTE") == "1"
ARQ_TOPICOS = Path(__file__).with_name("cupula_topicos.json")


def salvar_topicos():
    """19/12: os tópicos lidos do grupo (só o serviço cupula lê) vão para arquivo: o cupula-resultados usa para postar
    o resultado no tópico certo."""
    try:
        tmp = ARQ_TOPICOS.with_suffix(".tmp")
        tmp.write_text(json.dumps({str(k): v for k, v in TOPICOS.items()}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ARQ_TOPICOS)
    except Exception as ex:
        log.error(f"Cúpula: salvar tópicos: {ex}")


def carregar_topicos():
    try:
        for k, v in json.loads(ARQ_TOPICOS.read_text(encoding="utf-8")).items():
            TOPICOS[int(k)] = v
    except FileNotFoundError:
        pass
    except Exception as ex:
        log.error(f"Cúpula: carregar tópicos: {ex}")


# ---------- estado (ofertas e última mensagem lida de cada tópico) ----------

_CACHE_EST = {"sig": None, "bytes": None}  # cópia na memória enquanto o arquivo não muda (15/11: servidor lento)
_CACHE_EST_TRAVA = threading.Lock()


def _ler():
    import pickle
    try:
        st = ESTADO.stat()
        sig = (st.st_mtime_ns, st.st_size, st.st_ino)
        with _CACHE_EST_TRAVA:
            if _CACHE_EST["sig"] == sig:
                return pickle.loads(_CACHE_EST["bytes"])
        e = json.loads(ESTADO.read_text(encoding="utf-8"))
        with _CACHE_EST_TRAVA:
            _CACHE_EST.update(sig=sig, bytes=pickle.dumps(e, protocol=5))
        return e
    except Exception:
        return {"ultimo": {}, "ofertas": {}}


def _gravar(e):
    __import__("seguro").gravar_json(ESTADO, e, ensure_ascii=False)  # sem recuo: 2 MB, gravado a cada mensagem


def oferta(oid):
    return _ler()["ofertas"].get(oid)


def _atualizar_oferta(oid, **campos):
    with _trava:
        e = _ler()
        e["ofertas"].setdefault(oid, {}).update(campos)
        _gravar(e)
        return e["ofertas"][oid]


SERVIDOR = "ubuntu@163.176.75.30"  # VPS Oracle A1 (São Paulo) onde a Cúpula roda 24 h (desde 16/11/2026)
CHAVE_SSH = Path.home() / ".ssh" / "vps_bot"


def baixar_do_servidor():
    """PC: copia o cupula_estado.json do servidor (ofertas/apostas feitas lá) para o painel saber tipster e cotação."""
    import subprocess
    tmp = ESTADO.with_suffix(".baixando")
    r = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-i", str(CHAVE_SSH),
                        f"{SERVIDOR}:/opt/cupula/cupula_estado.json", str(tmp)], capture_output=True, timeout=40,
                       stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # Windows: sem janela preta piscando
    if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 2:
        json.loads(tmp.read_text(encoding="utf-8"))  # só troca se veio inteiro
        os.replace(tmp, ESTADO)
        return True
    return False


def batimento_servidor():
    """PC: quando o servidor conferiu os resultados pela última vez (None = não consegui falar com ele)."""
    import subprocess
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-i", str(CHAVE_SSH), SERVIDOR,
                        "cat /opt/cupula/batimento.txt"], capture_output=True, timeout=40, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        return datetime.fromisoformat(r.stdout.decode().strip())
    except Exception:
        return None


def cotacao_das_apostas():
    """{id da aposta: R$ por USDC usado na hora da aposta} das apostas feitas pelo botão (R$77,50 / $14,308133)."""
    return {o["bet_id"]: o["valor_brl"] / o["stake_final"] for o in _ler()["ofertas"].values()
            if o.get("bet_id") and o.get("valor_brl") and o.get("stake_final")}


def tipster_das_apostas():
    """{id da aposta na Cloudbet: "Cúpula - Lucxs"} das apostas feitas pelo botão (para o painel)."""
    return {o["bet_id"]: f'Cúpula - {o["tipster"]}' for o in _ler()["ofertas"].values() if o.get("bet_id")}


def tipster_do_mercado():
    """{(evento, marketUrl): "Cúpula - Oca do indio"}: o 1º tipster cujo aviso da Cloudbet foi desse mercado. Liga a
    aposta feita À MÃO na Cloudbet (aposta manual desde 30/10) ao tipster, no painel pessoal."""
    saida = {}
    for o in sorted(_ler()["ofertas"].values(), key=lambda o: o.get("criada") or ""):
        m = o.get("mercado") or {}
        if m.get("marketUrl") and m.get("evento") and o.get("status") in ("avisada", "duplicada", "pendente", "apostada", "sem_valor"):
            saida.setdefault((str(m["evento"]), m["marketUrl"]), f'Cúpula - {o["tipster"]}')
    return saida


# ---------- entender a tip ----------

def _num(t):
    return float(t.replace(",", "."))


def _norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", t)


def _linha_e_lado(texto):
    """"Over 4,5" -> ("over", 4.5); "Under 2,5" -> ("under", 2.5); "5+" -> ("over", 4.5)."""
    t = texto.strip().lower()
    if m := re.search(r"(over|under|mais de|menos de|acima de|abaixo de)\s*([\d]+(?:[.,]\d+)?)", t):
        lado = "over" if m.group(1) in ("over", "mais de", "acima de") else "under"
        return lado, _num(m.group(2))
    if m := re.search(r"(\d+)\s*\+", t):
        return "over", int(m.group(1)) - 0.5
    return None, None


def _calculadora(texto):
    """Link "lucxstips.com.br/stake#f=1.8146&o=1.95&k=5" -> {"f": 1.8146, "k": 5, "p": ...} (None se não tiver)."""
    m = re.search(r"lucxstips\.com\.br/stake#(\S+)", texto or "")
    if not m:
        return None
    from urllib.parse import parse_qs
    q = {k: v[0] for k, v in parse_qs(m.group(1)).items()}
    f, k = q.get("f") or q.get("fair"), q.get("k") or q.get("kelly")
    # 26/12: link cortado no fim do texto ("stake#f=1") deu fair 1,00 e 25u no Chasing -> sem o k, ou com a fair longe
    # do "Fair atual" do post, a calculadora não vale (fica a stake/odd da tip)
    if not f or k not in ("4", "5", "6"):
        return None
    try:
        fv = float(f.replace(",", "."))
    except ValueError:
        return None
    fa = re.search(r"Fair atual:\s*@\s*([\d.,]+)", texto or "")
    if fv <= 1.01 or (fa and abs(fv / float(fa.group(1).replace(",", ".")) - 1) > 0.05):
        return None
    return {"f": float(f.replace(",", ".")), "k": int(k), "p": float(q["p"]) if q.get("p") else None}


def ler_lucxs(texto):
    if not texto or "Entrada:" not in texto:
        return None
    if texto.lstrip().startswith(("🔁", "🔄", "♻️")) or re.search(r"alternativa adicionada|essa bet voltou", texto, re.I):
        return None  # outra casa para a mesma tip já enviada (ou "voltou"): não é tip nova
    jogo = re.search(r"\b(NBA|NHL|NFL|WNBA)\s*[—–-]\s*(.+?)\s+(?:@|vs\.?|x)\s+(.+)", texto)
    prop = re.search(r"👌\s*(.+?)\s*[—–]\s*(.+?):\s*(.+)", texto)
    entrada = re.search(r"Entrada:\s*([\d.,]+)\s*u\s*@\s*([\d.,]+)", texto)
    if not (jogo and prop and entrada):
        return None
    lado, linha = _linha_e_lado(prop.group(3))
    fair = re.search(r"Fair atual:\s*@\s*([\d.,]+)", texto)
    quando = re.search(r"Jogo:\s*(\d{2})/(\d{2})/(\d{4})\s*às\s*(\d{1,2}):(\d{2})", texto)
    return {"liga": jogo.group(1), "fora": jogo.group(2).strip(), "casa": jogo.group(3).strip(),
            "jogador": prop.group(1).strip(), "mercado": prop.group(2).strip(), "lado": lado, "linha": linha,
            "unidades": _num(entrada.group(1)), "odd_tip": _num(entrada.group(2)),
            "tip_na_cloudbet": "cloudbet.com" in texto.split("Entrada:", 1)[1].splitlines()[0],
            "fair": _num(fair.group(1)) if fair else None,
            "kelly": _calculadora(texto),
            "inicio": datetime(int(quando.group(3)), int(quando.group(2)), int(quando.group(1)),
                               int(quando.group(4)), int(quando.group(5))).isoformat() if quando else None}


def ler_lemos(texto):
    """"Garland -7.5 Assists⛹️ | 1,6u | https://www.cloudbet.com/.../36993450" ("-" = Under, "+" = Over)."""
    if not texto:
        return None
    so_texto = re.sub(r"https?://\S+", " ", texto)  # jogador, linha, unidade e odd nunca do link
    linhas = [l.strip() for l in so_texto.splitlines() if l.strip()]
    if not linhas:
        return None
    m = re.match(r"(.+?)\s*([+-])\s*(\d+(?:[.,]\d+)?)\s+(\w[\wÀ-ú+ ]*)", linhas[0])  # "Edey-7.5 Rebotes" (colado)
    un = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*u\b", so_texto)
    if not (m and un):
        return None
    evento = re.search(r"cloudbet\.com/\S*?/(\d{6,})", texto)
    # ⛹️ / sem emoji: as props do Lemos são de NBA; 🏈 = NFL (14/11: "Darnell -2.5 Recepções🏈" era lida como NBA)
    esporte = "NHL" if "🏒" in texto else "NFL" if "🏈" in texto else "NBA"
    # link curto da Cloudbet (cldbt.cloud/go/...pulse): tip da própria Cloudbet, sem número do jogo
    da_cloudbet = bool(evento) or "cldbt.cloud" in texto
    return {"liga": esporte, "jogador": m.group(1).strip(), "mercado": m.group(4).strip(),
            "lado": "under" if m.group(2) == "-" else "over", "linha": _num(m.group(3)),
            "unidades": _num(un.group(1)), "fair": None,
            # odd da tip: a 1ª "@1.98" da mensagem; com link da Cloudbet e sem odd, a tip já é da própria Cloudbet
            "odd_tip": None if da_cloudbet else (_num(odd.group(1)) if (odd := re.search(r"@\s*(\d+[.,]\d+)", so_texto)) else None),
            "tip_na_cloudbet": da_cloudbet,
            "evento_cloudbet": int(evento.group(1)) if evento else None}


def ler_sniper(texto):
    """Chimpa Sniper (filtro de apostas do Lucxs, tópico 7401): "🎯 PASSOU O FILTRO — NBA · Ivica Zubac
    Indiana Pacers @ Memphis Grizzlies | Rebotes · Under 8,5 | odd @1.98 · fair @1.7747 · EV +11.6% | stake 1.8u · Stake"."""
    if not texto or "PASSOU O FILTRO" not in texto:
        return None
    import resultados
    tm = "|".join(resultados.NBA_TIMES)
    m = re.search(r"PASSOU O FILTRO\s*[—-]\s*(NBA)\s*·\s*(.+?)\s+(" + tm + r")\s*@\s*(" + tm + r")\s+([A-Za-zÀ-ú +]+?)\s*·\s*"
                  r"(under|over|menos de|mais de)\s*(\d+(?:[.,]\d+)?)\s*odd\s*@\s*(\d+(?:[.,]\d+)?)", texto, re.I | re.S)
    un = re.search(r"stake\s*(\d+(?:[.,]\d+)?)\s*u\b\s*·\s*([\w.]+)", texto, re.I)
    if not (m and un):
        return None
    fair = re.search(r"fair\s*@\s*(\d+(?:[.,]\d+)?)", texto, re.I)
    return {"liga": m.group(1).upper(), "fora": m.group(3), "casa": m.group(4), "jogador": m.group(2).strip(),
            "mercado": m.group(5).strip(), "lado": "under" if m.group(6).lower() in ("under", "menos de") else "over",
            "linha": _num(m.group(7)), "unidades": _num(un.group(1)), "odd_tip": _num(m.group(8)),
            "tip_na_cloudbet": un.group(2).lower() in ("cloudbet", "cldbt"), "fair": _num(fair.group(1)) if fair else None}


LEITORES = {"Lucxs": ler_lucxs, "Lemos": ler_lemos, "Chimpa Sniper": ler_sniper}
LEITOR_PADRAO = lambda texto: ler_lucxs(texto) or ler_lemos(texto) or ler_sniper(texto)  # tópicos novos: tenta todos
MESMO_TIPSTER = {"oca do indio": "Oca do indio", "solcianba 2627": "SolciaNBA"}  # tópicos diferentes, mesmo tipster: o nome que aparece no painel/resultados
COM_IMAGEM = {"2%", "Envios Cúpula"}  # o mercado vem num print da casa (1win, Stake, 99play, Cloudbet...)


def _parece_data(t):
    """"28.10" no print é a data do jogo (dia.mês de ontem, hoje ou amanhã), não a odd."""
    d, m = re.split(r"[.,]", t)
    hoje = datetime.now()
    return any((int(d), int(m)) == ((hoje + timedelta(days=k)).day, (hoje + timedelta(days=k)).month) for k in (-1, 0, 1))


def _print_da_cloudbet(texto):
    """O print é da própria Cloudbet? ("Aposta máxima", "Pulse", "CHI Bulls v NY Knicks", "Sobrenome, Nome - Total de")"""
    t = texto.lower()
    return bool("aposta máxima" in t or "pulse" in t or "cloudbet" in t
                or re.search(r"\b[A-Z]{2,3} [A-Z][\w ]+ v [A-Z]{2,3} [A-Z]", texto)
                or re.search(r"\b\w+, \w+ - total de", texto, re.I))


def ler_imagem(legenda, ocr):
    """Print da aposta + legenda ("1.5%" / "1.25u" + link). O jogador e o jogo são achados depois,
    comparando o texto do print com os jogos/jogadores da Cloudbet (achar_imagem)."""
    texto = " ".join(ocr.split())
    lado, linha = None, None
    if m := re.search(r"\b(mais|acima|over|más)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)", texto, re.I):
        lado, linha = "over", _num(m.group(2))
    elif m := re.search(r"\b(abaixo|menos|under)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)", texto, re.I):
        lado, linha = "under", _num(m.group(2))
    elif m := re.search(r"(\d+)\s*\+\s*(?:pontos|rebotes|assist|cestas|bolas)", texto, re.I):
        lado, linha = "over", int(m.group(1)) - 0.5
    elif (c := odd_do_print(texto)) and c.get("lado"):  # cupom/comprovante da Cloudbet: "U 10.5 @ 2.06"
        lado, linha = c["lado"], c["linha"]
    if lado is None:
        return None  # tabela da Cloudbet ("Acima de | Abaixo de"): o print não diz qual lado é
    # valor em dinheiro nunca é odd (13/11 Lemos 14060: "Ganha: R$ 18,33" da 99play virou @18,33; a odd era 1,83)
    sem_dinheiro = re.sub(r"(?:R\$|US\$|\$|€|USDT|USDC)\s*\d[\d.,]*", " ", texto)
    odds = [_num(o) for o in re.findall(r"(?<![\d.,:/$])(\d{1,2}[.,]\d{2,3})(?![\d.,:/])", sem_dinheiro)
            if 1.01 <= _num(o) <= 50 and abs(_num(o) - linha) > 0.001 and not _parece_data(o)]
    if m := re.search(r"(\d{1,2}[.,]\d{2})\s*[›>→»⇒➜]\s*(\d{1,2}[.,]\d{2})", texto):  # odd aumentada: vale a nova
        if 1.01 <= _num(m.group(2)) <= 50:
            odds.insert(0, _num(m.group(2)))
    so_texto = re.sub(r"https?://\S+", " ", legenda or "")  # unidade e odd nunca do link ("...T23%3A00" não é 23%)
    # cabeçalho do encaminhamento ("📍 2% - Alts · ver original 👤 2%"): o "2%" é o nome do canal/autor, não unidade
    so_texto = re.sub(r"\b2\s*%\s*-\s*Alts\b|👤\s*\S+", " ", so_texto, flags=re.I)
    un = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(u\b|%)", so_texto)
    # "Cloud / 1u / Min. @1.90" (SolciaNBA): "Min. @" é a odd MÍNIMA aceitável, não a odd da tip (17/11: todo aviso
    # "📈 Odd maior" do Solcia comparava a Cloudbet com o mínimo e saía "@1.92 > @1.90", que era a própria odd do print)
    so_texto = re.sub(r"\bm[ií]n(?:imo|\.)?\s*@\s*\d+[.,]\d+", " ", so_texto, flags=re.I)
    na_cloudbet = _print_da_cloudbet(texto) or "cloudbet" in (legenda or "").lower() or \
        bool(re.match(r"\W*cloud\b", re.sub(r"📍[^\n]*\n|👤[^\n]*\n", "", legenda or "").strip(), re.I))
    # odd da tip: a da legenda ("💰 3u @ 1,50") — MENOS quando o "@" é de outra casa ("ou stake @1.93"): aí é alternativa,
    # e a odd da tip é a do print (no print da Cloudbet, a odd que o tipster pegou)
    od = re.search(r"(?<![a-z])([a-z0-9]{3,12})?\s*@\s*(\d+[.,]\d+)", so_texto, re.I)
    outra_casa = od and od.group(1) and od.group(1).lower() not in ("cloudbet", "cldbt") and \
        any(c in od.group(1).lower() for c in ("stake", "99", "play", "1win", "bet", "pari", "win", "spin", "poly", "kalshi"))
    odd_tip = _num(od.group(2)) if od and not outra_casa else (odds[0] if odds else None)
    if na_cloudbet and odds and not (od and not outra_casa):
        odd_tip = odds[0]  # tip da própria Cloudbet: a odd da tip é a do print (a que o tipster pegou)
    if b := re.search(r"ODD_BOTAO (\d+\.\d+)", texto):  # botão azul da 1win = SEMPRE a odd da aposta
        odd_tip = _num(b.group(1))
    return {"imagem": True, "texto_img": texto, "jogador": "?", "mercado": texto, "lado": lado, "linha": linha,
            # a odd da legenda ("💰 3u @ 1,50") é a principal; no print pode ter odd riscada ("1,20 → 1,50")
            "odd_tip": odd_tip,
            "fair": None, "liga": None,
            "unidades": _num(un.group(1)) if un else 1.0,  # "1.5%" = 1,5u (sem nada: 1u)
            "tip_na_cloudbet": na_cloudbet,
            "evento_cloudbet": int(e.group(1)) if (e := re.search(r"cloudbet\.com/\S*?/(\d{6,})", legenda or "")) else None}


def odd_do_print(texto, lado=None, linha=None):
    """Formatos do print da Cloudbet (exemplos em exemplos_prints/cloudbet):
      cupom / comprovante: "U 1.5 | 2.04" ou "U 10.5 @ 2.06" (o OCR lê o "O" de Over como "0")
      tabela do mercado:   "Acima de | Abaixo de | 4.5 | 2.04 | 1.78" (os dois lados; o lado vem do texto da tip)
    Devolve {"lado", "linha", "odd"} (cupom) ou {"odd"} do lado/linha pedidos (tabela), ou None."""
    texto = " ".join(texto.split())
    # "O 1.5 | 2.70", "U 10.5 @ 2.06" ou "01.5 2.70" (linha e odd na mesma linha do print)
    if m := re.search(r"(?:^|\|)\s*([OU0])\s*(\d+[.,]5)\s*(?:@\s*|\|\s*|\s+)(\d+[.,]\d{2,3})\b", texto):
        achado = {"lado": "under" if m.group(1) == "U" else "over", "linha": _num(m.group(2)), "odd": _num(m.group(3))}
        if lado is None or (achado["lado"] == lado and abs(achado["linha"] - (linha or 0)) < 0.01):
            return achado
    # o OCR comeu o ponto: "025 2.45 | Anthony Davis - Total de assistências" = O 2.5 (02/11, 2%: tip não registrada);
    # só no cupom de prop ("Nome - Total de ..."), onde a linha sempre termina em .5
    if m := re.search(r"(?:^|\|)\s*([OU0])\s*(\d{1,2})5\s*(?:\|\s*|\s+)(\d+[.,]\d{2,3})\s*\|\s*[^|]{3,60}?\s-\s+Total de", texto):
        achado = {"lado": "under" if m.group(1) == "U" else "over", "linha": int(m.group(2)) + 0.5, "odd": _num(m.group(3))}
        if lado is None or (achado["lado"] == lado and abs(achado["linha"] - (linha or 0)) < 0.01):
            return achado
    if re.search(r"acima de", texto, re.I) and re.search(r"abaixo de", texto, re.I) and lado and linha is not None:
        for m in re.finditer(r"(\d+[.,]5)\s*\|\s*(\d+[.,]\d{2,3})\s*\|\s*(\d+[.,]\d{2,3})", texto):
            if abs(_num(m.group(1)) - linha) < 0.01:
                return {"lado": lado, "linha": linha, "odd": _num(m.group(2) if lado == "over" else m.group(3))}
    return None


def _parecido(nome, texto):
    """O nome do jogador aparece no texto do print? Tolera erro de leitura ("Sion Uames" = "Sion James")
    e o nome invertido da Cloudbet ("Mitchell, Donovan")."""
    import difflib
    t = _norm(texto)
    partes = nome.split()
    melhor = 0
    for alvo in {_norm(nome), _norm(" ".join(partes[1:] + partes[:1]))}:
        if alvo and alvo in t:
            return 1.0
        n = len(alvo)
        melhor = max([melhor] + [difflib.SequenceMatcher(None, alvo, t[i:i + n]).ratio() for i in range(0, max(1, len(t) - n + 1))])
    return melhor


def achar_imagem(tip):
    """Acha jogo, jogador e mercado na Cloudbet a partir do texto do print."""
    texto = tip["texto_img"]
    t_norm = " " + re.sub(r"[^a-z ]", " ", unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()) + " "
    candidatos = []
    for liga, (esporte, competicao) in LIGAS.items():
        if liga == "WNBA":
            continue
        mercado = _mercado_cloudbet(esporte, texto)
        if not mercado:
            continue
        try:
            eventos = [{"id": tip["evento_cloudbet"]}] if tip.get("evento_cloudbet") else _eventos(competicao)
        except Exception:
            continue
        for e in eventos:
            if not tip.get("evento_cloudbet"):
                apelidos = {_apelido((e.get("home") or {}).get("name")), _apelido((e.get("away") or {}).get("name"))} - {""}
                if not any(f" {a} " in t_norm for a in apelidos):
                    continue
            candidatos.append((esporte, mercado, e["id"]))
    for esporte, mercado, eid in candidatos[:6]:
        d = _detalhe(eid)
        subs = (d.get("markets", {}).get(mercado) or {}).get("submarkets", {})
        nomes = {}
        for k in subs:
            if "player_key=" in k:
                chave = re.search(r"player_key=([\w-]+)", k).group(1)
                nomes[chave] = " ".join(p.capitalize() for p in chave.removeprefix("s-").split("-"))
        nota, chave = max(((_parecido(n, texto), c) for c, n in nomes.items()), default=(0, None))
        if nota < 0.85:
            continue
        from apresentar import traduz_prop  # "points_and_rebounds" -> "Pontos + Rebotes"
        bruto = mercado.split("player_props_")[1].replace("_player_ou_incl_ot", "")
        tip["jogador"], tip["mercado"] = nomes[chave], traduz_prop(bruto.replace("_and_", " + ").replace("_", " "))
        return _selecao(d, subs, chave, tip, mercado)
    return None, "não consegui achar jogo/jogador do print na Cloudbet"


# ---------- achar o mercado na Cloudbet ----------

def _mercado_cloudbet(esporte, texto):
    t = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    if esporte == "basketball" and (combo := re.search(r"(?:ponto|rebot|assist)\w*(?:\s*\+\s*(?:ponto|rebot|assist)\w*)+", t)):
        tem = {k for k in ("ponto", "rebot", "assist") if k in combo.group(0)}
        chave = {frozenset({"ponto", "rebot", "assist"}): "points_and_assists_and_rebounds",
                 frozenset({"ponto", "rebot"}): "points_and_rebounds", frozenset({"ponto", "assist"}): "points_and_assists",
                 frozenset({"rebot", "assist"}): "assists_and_rebounds"}.get(frozenset(tem))
        if chave:
            return f"{esporte}.player_props_{chave}_player_ou_incl_ot"
    for padrao, chave in MERCADOS.get(esporte, []):
        if re.search(padrao, t):
            return f"{esporte}.player_props_{chave}_player_ou_incl_ot"
    return None


def _eventos(competicao):
    return [e for e in cb._get(f"/v2/odds/competitions/{competicao}").get("events", [])
            if e.get("type") == "EVENT_TYPE_EVENT" and e.get("status") in ("TRADING", "TRADING_LIVE")]


def _apelido(nome):
    p = re.findall(r"[a-z]+", unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode().lower())
    return p[-1] if p else ""


def _detalhe(eid):
    return requests.get(SITE.format(eid), headers={"User-Agent": "Mozilla/5.0"}, timeout=20).json()


def _jogador(subs, nome):
    """Acha o "player_key" do jogador nos submercados (nome completo; senão sobrenome, se for único)."""
    chaves = {re.search(r"player_key=([\w-]+)", k).group(1) for k in subs if "player_key=" in k}
    alvo = _norm(nome)
    # nome com hífen vem como "-minus-" na chave ("s-nickeil-alexander-minus-walker", 06/11 Lucxs 8761 ficou sem aviso)
    limpo = lambda c: c.removeprefix("s-").replace("-minus-", "-")
    exatos = [c for c in chaves if _norm(limpo(c)) == alvo]
    if exatos:
        return exatos[0]
    sobrenome = _norm(nome.split()[-1])
    partes = {c: limpo(c).split("-") for c in chaves}
    for teste in (lambda p: _norm(p[-1]) == sobrenome,  # "Garland"
                  lambda p: _norm(p[0]) == sobrenome,  # só o primeiro nome: "Lamelo"
                  lambda p: len(sobrenome) >= 4 and _norm(p[-1]).startswith(sobrenome[:4]),  # apelido: "Wemby"
                  lambda p: len(sobrenome) >= 4 and "".join(map(_norm, p)).startswith(sobrenome)):
        achados = [c for c, p in partes.items() if teste(p)]
        if len(achados) == 1:
            return achados[0]
        if achados:
            return None  # mais de um jogador possível: não arrisca
    return None


def achar(tip):
    """Devolve (dados do mercado na Cloudbet, motivo se não achou)."""
    esporte, competicao = LIGAS.get(tip["liga"], (None, None))
    if not esporte:
        return None, f"liga {tip['liga']} ainda não suportada"
    mercado = _mercado_cloudbet(esporte, tip["mercado"])
    if not mercado or tip.get("linha") is None:
        return None, f"mercado \"{tip['mercado']}\" não reconhecido"
    if tip.get("evento_cloudbet"):
        candidatos = [{"id": tip["evento_cloudbet"]}]
    else:
        candidatos = _eventos(competicao)
        if tip.get("fora") or tip.get("casa"):
            apelidos = {_apelido(tip.get("fora")), _apelido(tip.get("casa"))} - {""}
            candidatos = [e for e in candidatos
                          if apelidos & {_apelido((e.get("home") or {}).get("name")), _apelido((e.get("away") or {}).get("name"))}]
        if tip.get("inicio"):
            hora = datetime.fromisoformat(tip["inicio"]).astimezone(timezone.utc)
            candidatos = [e for e in candidatos if abs(datetime.fromisoformat(e["cutoffTime"].replace("Z", "+00:00")) - hora)
                          <= timedelta(hours=3)]
    for ev in candidatos[:15]:  # sem jogo definido (Lemos sem link): procura o jogador nos jogos da liga
        d = _detalhe(ev["id"])
        subs = (d.get("markets", {}).get(mercado) or {}).get("submarkets", {})
        chave = _jogador(subs, tip["jogador"])
        if not chave:
            continue
        return _selecao(d, subs, chave, tip, mercado)
    return None, "jogo/jogador não encontrado na Cloudbet"


def _link(d):
    """Página do jogo na Cloudbet, já na aba "Props de jogadores" (as ofertas são todas de jogador; a Cloudbet não tem
    link que ponha a aposta direto no bilhete): .../sports/basketball/usa-nba/37008289?markets-tab=playerProps"""
    esporte, comp = (d.get("sport") or {}).get("key", ""), (d.get("competition") or {}).get("key", "")
    return f"https://www.cloudbet.com/pt-br/sports/{esporte}/{comp.removeprefix(esporte + '-')}/{d['id']}?markets-tab=playerProps"


def _selecao(d, subs, chave, tip, mercado):
    """A seleção (lado + linha) do jogador no mercado; ou o motivo de não ter."""
    if True:
        for s in subs.values():
            for sel in s.get("selections", []):
                if (sel["outcome"] == tip["lado"] and f"player_key={chave}&" in sel["params"] + "&"
                        and abs(_num(re.search(r"total=([\d.]+)", sel["params"]).group(1)) - tip["linha"]) < 0.01):
                    if sel.get("status") != "SELECTION_ENABLED" or not sel.get("price"):
                        return None, "mercado fechado na Cloudbet agora"
                    return {"evento": d["id"], "jogo": d.get("name"), "inicio": d.get("cutoffTime"), "link": _link(d),
                            "marketUrl": sel["marketUrl"], "odd": float(sel["price"]),
                            "max": float(sel.get("maxStake") or 0), "min": float(sel.get("minStake") or 0)}, None
        linhas = sorted({re.search(r"total=([\d.]+)", sel["params"]).group(1) for s in subs.values()
                         for sel in s.get("selections", []) if f"player_key={chave}&" in sel["params"] + "&"})
        return None, f"a Cloudbet não tem a linha {tip['linha']:g} (tem: {', '.join(linhas) or 'nenhuma'})"


# ---------- Telegram: oferta com botões ----------

_cotacao_cache = {}


def reais_por_usdc():
    """Cotação que a própria Cloudbet usa para mostrar/aceitar o valor em R$ (atualiza a cada 5 min)."""
    if time.time() - _cotacao_cache.get("em", 0) > 300:
        r = requests.get(COTACAO, headers={"User-Agent": "Mozilla/5.0"}, timeout=20).json()["rates"]
        _cotacao_cache.update(valor=float(r["BRL"]["value"]) / float(r[cb.MOEDA]["value"]), em=time.time())
    return _cotacao_cache["valor"]


def kelly(fair, odd, k, p=None):
    """Calculadora do Lucxs (lucxstips.com.br/stake, stake-core.mjs): unidades = (odd·p − 1)/(odd − 1)/k × 100,
    arredondado para 0,05u (meio para cima). p = 1/fair (ou o "p" do link). 0 = sem valor."""
    from decimal import Decimal, ROUND_HALF_UP
    p = Decimal(str(p)) if p else 1 / Decimal(str(fair))
    o = Decimal(str(odd))
    fracao = max(Decimal(0), (o * p - 1) / (o - 1) / Decimal(k))
    return float((fracao * 100 * 20).quantize(Decimal(1), rounding=ROUND_HALF_UP) / 20)


def unidades(tip, odd):
    """Unidades da aposta: com a calculadora do Lucxs, recalcula com a odd da CLOUDBET (odd maior = vale mais);
    sem calculadora, as unidades que a tip mandou."""
    if tip.get("kelly") and odd:
        return kelly(tip["kelly"]["f"], odd, tip["kelly"]["k"], tip["kelly"].get("p"))
    return tip["unidades"]


def _valor_brl(tip, odd=None):
    """Valor em reais = unidades × UNIDADE_BRL (1u = 1% = R$50); com LIMITE_APOSTA, limitado por ele."""
    u = unidades(tip, odd)
    if LIMITE_APOSTA:
        u = min(u, math.floor(LIMITE_APOSTA * reais_por_usdc() / UNIDADE_BRL * 20) / 20)  # trava, em 0,05u
    return round(u * UNIDADE_BRL, 2)


def _valor_certo(tip, odd=None):
    """Valor em USDC (moeda da conta) que dá exatamente o valor em reais, pela cotação da Cloudbet."""
    return round(_valor_brl(tip, odd) / reais_por_usdc(), 6)


def conferir(o, odd):
    """Todas as travas, antes de oferecer e de novo antes de apostar. Devolve o motivo para NÃO apostar, ou None.
    Regras do usuário (29/10): odd da Cloudbet MAIOR que a da tip e ACIMA do fair; valor certo."""
    tip, m = o["tip"], o["mercado"]
    if not odd or odd <= 1:
        return "mercado sem odd na Cloudbet"
    if tip.get("odd_tip") and not _paga_mais(odd, tip["odd_tip"], tip):
        return f"Cloudbet @{odd:g} não paga mais que a tip (@{tip['odd_tip']:g})"
    if tip.get("fair") and odd <= tip["fair"]:
        return f"Cloudbet @{odd:g} não está acima do fair (@{tip['fair']:g})"
    if not tip.get("odd_tip") and not tip.get("tip_na_cloudbet"):
        return "a tip não tem odd para comparar"
    if tip.get("kelly") and unidades(tip, odd) <= 0:
        return f"pela calculadora do Lucxs, @{odd:g} não tem valor (fair {tip['kelly']['f']:g})"
    valor = o["valor"]
    if abs(o.get("valor_brl", 0) - _valor_brl(tip, odd)) > 0.001 or abs(valor - _valor_certo(tip, odd)) > 0.000001:
        return (f"valor R${o.get('valor_brl', 0):.2f} / ${valor:.2f} diferente do certo "
                f"(R${_valor_brl(tip, odd):.2f} = {unidades(tip, odd):g}u @{odd:g})")
    if valor <= 0 or (LIMITE_APOSTA and valor > LIMITE_APOSTA):
        return f"valor ${valor:.2f} fora da trava (máximo ${LIMITE_APOSTA or 0:.0f})"
    if m.get("max") and valor > m["max"]:
        return f"a Cloudbet aceita no máximo ${m['max']:.2f} nesse mercado"
    if m.get("min") and valor < m["min"]:
        return f"abaixo do mínimo da Cloudbet (${m['min']:.2f})"
    return None


def _paga_mais(odd, odd_tip, tip):
    """Cloudbet tem que pagar MAIS que a tip; se a tip já é da Cloudbet, basta pagar o mesmo."""
    return odd >= odd_tip if tip.get("tip_na_cloudbet") else odd > odd_tip


def _texto_oferta(o):
    t, m = o["tip"], o["mercado"]
    lado = "Over" if t["lado"] == "over" else "Under"
    ref = f"tip @{t['odd_tip']:g}" if t.get("odd_tip") else "tip sem odd"
    if t.get("fair"):
        ref += f" · fair {t['fair']:g}"
    inicio = datetime.fromisoformat(m["inicio"].replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
    return (f"🎯 <b>Cúpula – {o['tipster']}</b>\n"
            f"{m['jogo']} · {inicio}\n"
            f"<b>{t['jogador']} – {t['mercado']} {lado} {t['linha']:g}</b>\n"
            f"Cloudbet <b>@{m['odd']:g}</b> ({ref})\n"
            f"{o['valor_brl'] / UNIDADE_BRL:g}u = <b>R${o['valor_brl']:.2f}</b> (${o['valor']:.2f}) → retorno R${o['valor_brl'] * m['odd']:.2f}"
            + (f"\n🧮 Calculadora: {unidades(t, m['odd']):g}u com @{m['odd']:g} (tip: {t['unidades']:g}u @{t['odd_tip']:g})"
               if t.get("kelly") else "")
            + (" · limitado pela trava de valor" if unidades(t, m["odd"]) * UNIDADE_BRL > o["valor_brl"] + 0.001 else ""))


def _env(nome):
    if not os.getenv(nome):
        from dotenv import load_dotenv
        load_dotenv(PASTA / ".env")
    return os.getenv(nome, "").strip()


_TOPICO_MORTO = set()


def _api(metodo, **dados):
    """Telegram pelo bot da Cúpula (@CupulaTips_Bot, CUPULA_BOT_TOKEN); sem ele, pelo bot pessoal."""
    token = _env("CUPULA_BOT_TOKEN") or _env("TELEGRAM_BOT_TOKEN")
    espera = dados.get("timeout", 0)
    if dados.get("reply_parameters") and dados.get("message_thread_id") in _TOPICO_MORTO:
        dados = {k: v for k, v in dados.items() if k != "message_thread_id"}
    r = requests.post(f"https://api.telegram.org/bot{token}/{metodo}", json=dados, timeout=20 + espera)
    if r.status_code == 400 and dados.get("message_thread_id") and dados.get("reply_parameters") and \
            "thread not found" in r.text:
        # 16/11: o tópico do Lucxs mudou de número (o 54 não existe mais) e TODO aviso respondendo tip do Lucxs falhava.
        # Respondendo a tip, o Telegram já põe a resposta no tópico dela: manda de novo sem o nº do tópico
        # 14/12: não é erro (o envio sai certo) — era o alerta "Erro repetido no bot"; guarda e não tenta mais esse nº
        _TOPICO_MORTO.add(dados["message_thread_id"])
        log.info(f"Telegram: tópico {dados['message_thread_id']} não existe; respondendo sem o nº do tópico")
        dados = {k: v for k, v in dados.items() if k != "message_thread_id"}
        r = requests.post(f"https://api.telegram.org/bot{token}/{metodo}", json=dados, timeout=20 + espera)
    r.raise_for_status()
    return r.json()["result"]


def _chat():
    return _env("TELEGRAM_CHAT_ID")


def _mandar(texto, botoes=None):
    dados = {"chat_id": _chat(), "text": texto, "parse_mode": "HTML", "disable_web_page_preview": True,
             "disable_notification": not botoes}  # só a oferta com botão toca; os avisos chegam em silêncio
    if botoes:
        dados["reply_markup"] = {"inline_keyboard": [botoes]}
    return _api("sendMessage", **dados)


def tratar_botao(cq):
    """Botão ✅ Apostar / ❌ Pular das ofertas. Devolve True se apostou (para atualizar o painel)."""
    dados = cq.get("data") or ""
    msg = cq.get("message") or {}
    if str((msg.get("chat") or {}).get("id")) != _chat() or not dados.startswith("cb:"):
        return False
    _, acao, oid = dados.split(":", 2)
    _api("answerCallbackQuery", callback_query_id=cq["id"], text="Apostando..." if acao == "ok" else "Pulando...")
    resultado = apostar(oid) if acao == "ok" else pular(oid)
    o = oferta(oid) or {}
    editar = {"chat_id": _chat(), "message_id": msg["message_id"], "parse_mode": "HTML",
              "text": (_texto_oferta(o) if o.get("mercado") else msg.get("text", "")) + f"\n\n{resultado}"}
    if o.get("status") == "pendente":  # não apostou (odd caiu, mercado fechado, limite): deixa os botões para tentar de novo
        texto_ok = "✅ Apostar o máximo aceito" if o.get("parcial") else "✅ Apostar"
        editar["reply_markup"] = {"inline_keyboard": [[{"text": texto_ok, "callback_data": f"cb:ok:{oid}"},
                                                       {"text": "❌ Pular", "callback_data": f"cb:no:{oid}"}]]}
    try:
        _api("editMessageText", **editar)
    except Exception:
        _mandar(resultado)
    log.info(f"Cúpula: botão {acao} na oferta {oid} -> {resultado}")
    return o.get("status") == "apostada"


OFERTAS_NO_PRIVADO = False  # 21/11, pedido do usuário: parar os avisos de oferta da Cloudbet no privado dele


def _mandar_oferta(texto, botoes=None):
    """Aviso de oferta da Cloudbet no privado do usuário (desligado desde 21/11: OFERTAS_NO_PRIVADO)."""
    if not OFERTAS_NO_PRIVADO:
        return {}
    return _mandar(texto, botoes) or {}


def _oferecer(tipster, msg_id, texto, tip, oid=None):
    if oid is None:
        with _trava:
            e = _ler()
            if any(o.get("msg_tip") == msg_id and o.get("tipster") == tipster for o in e["ofertas"].values()):
                return  # já tratada
    mercado, motivo = achar_imagem(tip) if tip.get("imagem") else achar(tip)
    if oid and not mercado:
        _atualizar_oferta(oid, conferida=datetime.now().isoformat(timespec="seconds"))
        return  # continua aguardando
    revendo = oid is not None  # mercado estava fechado e abriu agora (rever, a cada 5 min)
    oid = oid or uuid.uuid4().hex[:10]
    criada = (_ler()["ofertas"].get(oid) or {}).get("criada") if revendo else None  # mantém a hora da tip (limite de 3 h)
    base = {"tipster": tipster, "msg_tip": msg_id, "tip": tip, "criada": criada or datetime.now().isoformat(timespec="seconds")}
    if not mercado and motivo == "mercado fechado na Cloudbet agora":
        _atualizar_oferta(oid, **base, status="aguardando", motivo=motivo)
        _mandar_oferta(f"⏳ <b>Cúpula – {tipster}</b>: {tip['jogador']} – {tip['mercado']} "
                f"{'Over' if tip['lado'] == 'over' else 'Under'} {tip['linha']:g}\n"
                "Mercado ainda fechado na Cloudbet: te mando a oferta quando abrir.")
        return
    if not mercado:
        _atualizar_oferta(oid, **base, status="nao_achou", motivo=motivo)
        lado = "Over" if tip["lado"] == "over" else "Under"
        o_que = (f"print ({lado} {tip['linha']:g})" if tip.get("imagem") and tip["jogador"] == "?"
                 else f"{tip['jogador']} – {tip['mercado']} {lado} {tip['linha']:g}")
        _mandar_oferta(f"🔎 <b>Cúpula – {tipster}</b>: {o_que}\nNão ofereço na Cloudbet: {motivo}.")
        return
    duplicada = any(o.get("mercado", {}).get("marketUrl") == mercado["marketUrl"] and o.get("status") in ("pendente", "apostada", "avisada")
                    for o in _ler()["ofertas"].values())
    valor, valor_brl = _valor_certo(tip, mercado["odd"]), _valor_brl(tip, mercado["odd"])
    # regra do usuário (29/10): só oferece se a Cloudbet pagar MAIS que a odd que o grupo mandou
    minimo = tip.get("odd_tip")
    o = dict(base, mercado=mercado, valor=valor, valor_brl=valor_brl, minimo=minimo, referencia=str(uuid.uuid4()))
    if motivo := conferir(o, mercado["odd"]):
        if revendo:
            # tip antiga cujo mercado abriu depois: sem valor, não avisa (só mandaria "não ofereço" horas depois);
            # continua olhando até 3 h depois da tip, caso a odd melhore
            _atualizar_oferta(oid, **o, status="aguardando", motivo=motivo, conferida=datetime.now().isoformat(timespec="seconds"))
            return
        _atualizar_oferta(oid, **o, status="sem_valor", motivo=motivo)
        _mandar_oferta(_texto_oferta(o) + f"\n⚠️ {motivo}: não ofereço.")
        return
    paga_mais = (POSTAR_NO_TOPICO is None or tipster in POSTAR_NO_TOPICO) and tip.get("odd_tip") and mercado["odd"] > tip["odd_tip"]
    if duplicada:
        # mesma aposta já oferecida (outro tópico/tip repetida): não manda outro botão, mas responde ESTA tip no grupo
        _atualizar_oferta(oid, **o, status="duplicada")
        if paga_mais:
            _postar_no_topico(oid, o)
        return
    aviso = (f"🕐 Mercado abriu agora na Cloudbet (tip das {datetime.fromisoformat(base['criada']):%H:%M})\n"
             if revendo else "")
    try:  # já mandada por outro tipster? (o registro do resultado vem antes da oferta, então já se sabe)
        repetida = __import__("resultados").repetida_texto(tipster, msg_id)
    except Exception as ex:
        log.error(f"Cúpula: repetida no aviso -> {ex}")
        repetida = ""
    if not APOSTA_PELO_BOT:  # aposta manual: o aviso traz tudo (odd, valor, calculadora) e o link do jogo, sem botão
        r = _mandar_oferta(aviso + _texto_oferta(o) + f"\n🔗 {mercado['link']}" + (f"\n{repetida}" if repetida else "")
                    + "\n<i>Aposte manualmente na Cloudbet.</i>")
        _atualizar_oferta(oid, **o, status="avisada", msg_oferta=r.get("message_id"))
    else:
        r = _mandar_oferta(aviso + _texto_oferta(o), [{"text": "✅ Apostar", "callback_data": f"cb:ok:{oid}"},
                                       {"text": "❌ Pular", "callback_data": f"cb:no:{oid}"}])
        _atualizar_oferta(oid, **o, status="pendente", msg_oferta=r.get("message_id"))
    log.info(f"Cúpula {tipster}: oferta {oid} {mercado['marketUrl']} @{mercado['odd']} ${valor}")
    if paga_mais:
        _postar_no_topico(oid, o)  # só quando a Cloudbet paga MAIS (tip já da Cloudbet com a mesma odd: não posta)


def _texto_grupo(o):
    """Aviso para o grupo (sem valores em reais nem botão: cada um tem sua banca)."""
    t, m = o["tip"], o["mercado"]
    lado = "Over" if t["lado"] == "over" else "Under"
    ganho = (m["odd"] / t["odd_tip"] - 1) * 100 if t.get("odd_tip") else None
    ref = f"tip @{t['odd_tip']:g}" + (f" (+{ganho:.1f}%)" if ganho else "") if t.get("odd_tip") else ""
    if t.get("fair"):
        ref += f" · fair {t['fair']:g}"
    u = unidades(t, m["odd"])
    return (f"📈 <b>Odd maior na Cloudbet</b>\n"
            f"<b>{t['jogador']} – {t['mercado']} {lado} {t['linha']:g}</b>\n"
            f"Cloudbet <b>@{m['odd']:g}</b> · {ref}\n"
            + (f"🧮 Calculadora: <b>{u:g}u</b> com @{m['odd']:g}\n" if t.get("kelly") else f"{t['unidades']:g}u\n")
            + (f"🎯 Aposta pronta (abre o bilhete): {o['link_aposta']}" if o.get("link_aposta") else f"🔗 {m['link']}"))


LINK_COMPARTILHADO = re.compile(r"https?://(?:cldbt\.cloud/go|(?:www\.)?cloudbet\.com)/[\w-]+/shared/sports/bets/[0-9a-f-]{36}")


def receber_link_compartilhado(url, texto="", resposta_a=None):
    """Você colou no @CupulaTips_Bot o link de compartilhar da aposta (Cloudbet > Minhas apostas > compartilhar):
    vai para a resposta "📈 Odd maior" da aposta (a do jogador escrito junto, "link do Sion James", ou a sua última
    aposta pelo botão) e das tips repetidas do mesmo mercado."""
    e = _ler()
    feitas = [(k, o) for k, o in e["ofertas"].items() if o.get("status") == "apostada" and o.get("apostada_em")]
    if not feitas:
        return "Não achei aposta feita pelo botão para pôr esse link."
    palavras = lambda s: re.findall(r"[a-z]+", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())
    resto = set(palavras(texto.replace(url, "")))

    def jogador(o):  # tip de print fica com jogador "?": o nome vem do mercado ("player_key=s-sion-james")
        if (o["tip"].get("jogador") or "?") != "?":
            return " ".join(palavras(o["tip"]["jogador"]))
        m = re.search(r"player_key=s-([a-z0-9-]+)", o["mercado"].get("marketUrl", ""))
        return m.group(1).replace("-", " ") if m else ""
    # 1º: link mandado como RESPOSTA à mensagem da oferta -> é dessa aposta; 2º: nome do jogador escrito junto;
    # 3º: a última aposta pelo botão
    respondida = [(k, o) for k, o in feitas if resposta_a and o.get("msg_oferta") == resposta_a]
    citadas = [(k, o) for k, o in feitas if jogador(o) and jogador(o).split()[-1] in resto]
    oid, o = respondida[0] if respondida else max(citadas or feitas, key=lambda x: x[1]["apostada_em"])
    if not respondida and datetime.now() - datetime.fromisoformat(o["apostada_em"]) > timedelta(hours=12):
        return "Sua última aposta pelo botão foi há mais de 12 h; não sei de qual tip é esse link."
    alvo = o["mercado"]["marketUrl"]
    nome = f"{jogador(o).title()} {'Over' if o['tip']['lado'] == 'over' else 'Under'} {o['tip']['linha']:g}"
    editadas = []
    for k, x in e["ofertas"].items():
        mesmo = x.get("mercado", {}).get("marketUrl") == alvo
        if not mesmo and x.get("link_aposta") != url:
            continue
        # o mesmo link mandado de novo para outra tip (foi parar na errada antes): a errada volta ao link do jogo
        novo = url if mesmo else None
        _atualizar_oferta(k, link_aposta=novo)
        if not x.get("msg_grupo") or not _CONEXAO.get("cliente"):
            continue
        x = dict(x, link_aposta=novo)
        async def editar(x=x):
            return await _CONEXAO["cliente"].edit_message(GRUPO, x["msg_grupo"], _texto_grupo(x), parse_mode="html",
                                                          link_preview=False)
        try:
            asyncio.run_coroutine_threadsafe(editar(), _CONEXAO["laco"]).result(timeout=30)
            if mesmo:
                editadas.append(x["tipster"])
        except Exception as ex:
            log.error(f"Cúpula: não consegui editar a resposta {x['msg_grupo']} -> {ex}")
    if editadas:
        return f"✅ Link da aposta posto no grupo ({nome}): resposta do 📈 editada em {', '.join(editadas)}."
    return (f"Guardei o link para {nome}, mas essa tip não teve resposta \"📈 Odd maior\" no grupo "
            "(a Cloudbet não pagava mais que a tip), então não há o que editar.")


def responder_no_grupo(msg_id, texto_html):
    """Responde uma mensagem do grupo pela conta do usuário (a que lê a Cúpula). Devolve o nº da resposta ou None."""
    if not (_CONEXAO.get("cliente") and _CONEXAO.get("laco")):
        return _pela_ponte("responder", msg_id, texto_html) if PONTE else None
    async def enviar():
        return await _CONEXAO["cliente"].send_message(GRUPO, texto_html, reply_to=msg_id, parse_mode="html", link_preview=False)
    try:
        return asyncio.run_coroutine_threadsafe(enviar(), _CONEXAO["laco"]).result(timeout=30).id
    except Exception as ex:
        log.error(f"Cúpula: não consegui responder a msg {msg_id} pela conta -> {ex}")
        return None


def editar_no_grupo(msg_id, texto_html):
    """Edita uma mensagem que a conta do usuário mandou no grupo (aviso da Ivibet quando a odd cai). True = editou."""
    if not (_CONEXAO.get("cliente") and _CONEXAO.get("laco")):
        return bool(_pela_ponte("editar", msg_id, texto_html)) if PONTE else False
    async def editar():
        return await _CONEXAO["cliente"].edit_message(GRUPO, msg_id, texto_html, parse_mode="html", link_preview=False)
    try:
        asyncio.run_coroutine_threadsafe(editar(), _CONEXAO["laco"]).result(timeout=30)
        return True
    except Exception as ex:
        log.error(f"Cúpula: não consegui editar a msg {msg_id} pela conta -> {type(ex).__name__}")
        return False


_reagir_depois = {}  # msg_id -> (tópico, emoji, quando): reação pela conta esperando o usuário ler a mensagem
# guardada em arquivo: o serviço reinicia a cada atualização e a fila sumia (04/11: 👾 do Chimpa Sniper nunca saiu)
_ARQ_REACOES = PASTA / "cupula_reacoes.json"


def _salvar_reacoes():
    try:
        _ARQ_REACOES.write_text(json.dumps({str(k): v for k, v in _reagir_depois.items()}), encoding="utf-8")
    except Exception:
        pass


def _carregar_reacoes():
    try:
        for k, v in json.loads(_ARQ_REACOES.read_text(encoding="utf-8")).items():
            _reagir_depois.setdefault(int(k), tuple(v))
    except Exception:
        pass


def reagir_no_grupo(msg_id, emoji, topico=None):
    """Reação pela conta do usuário (tip postada por outro bot: o bot não enxerga). Reagir pela conta marca o tópico
    como LIDO e some a notificação no celular (usuário perdia a aposta, 31/10) -> só reage DEPOIS que o usuário leu a
    mensagem (reacoes_pendentes(), na volta do laço)."""
    with _trava:
        # junta o que já está no arquivo antes de gravar: outro processo (script de correção, rotina) gravava a fila
        # dele por cima e o 👾 das tips sumia (06/11 Chimpa 8755/8771 ficaram sem 👾)
        _carregar_reacoes()
        _reagir_depois[msg_id] = (topico, emoji, time.time())
        _salvar_reacoes()
    return True


async def reacoes_pendentes(cliente):
    """Reage pela conta nas mensagens que o usuário JÁ leu (até onde ele leu em cada tópico). Desiste depois de 24 h."""
    with _trava:
        _carregar_reacoes()
    if not _reagir_depois:
        return
    from telethon.tl.functions.messages import SendReactionRequest
    from telethon.tl.types import ReactionEmoji
    try:
        from telethon.tl.functions.channels import GetForumTopicsByIDRequest
    except ImportError:
        from telethon.tl.functions.messages import GetForumTopicsByIDRequest
    with _trava:
        pendentes = dict(_reagir_depois)
    topicos = sorted({tp for tp, _, _ in pendentes.values() if tp and tp != "agora"})
    lido = {}
    if topicos:
        r = await cliente(GetForumTopicsByIDRequest(GRUPO, topics=topicos))
        lido = {tp.id: getattr(tp, "read_inbox_max_id", 0) or 0 for tp in r.topics}
    for msg_id, (topico, emoji, quando) in pendentes.items():
        if time.time() - quando > 24 * 3600:
            with _trava:
                _carregar_reacoes()
                _reagir_depois.pop(msg_id, None)
                _salvar_reacoes()
            continue
        # "agora": 14/12 👍 do dono na cópia do grupo "Avisos de odd" repetido na mensagem original (ele já viu)
        if topico != "agora" and (not topico or lido.get(topico, 0) < msg_id):
            continue  # o usuário ainda não leu: não mexe (senão vira lida e some a notificação)
        try:
            # junta com a reação que o usuário já deu (25/11: o 👾 apagava o 👍 dele, que planilha no Cúpula Track)
            m = await cliente.get_messages(GRUPO, ids=msg_id)
            minhas = [x.reaction for x in ((m.reactions.results if m and m.reactions else None) or [])
                      if getattr(x, "chosen_order", None) is not None and getattr(x.reaction, "emoticon", "") != emoji]
            await cliente(SendReactionRequest(peer=GRUPO, msg_id=msg_id, reaction=minhas + [ReactionEmoji(emoticon=emoji)]))
        except Exception as ex:
            log.error(f"Cúpula: não consegui reagir na msg {msg_id} pela conta -> {ex}")
        with _trava:
            _carregar_reacoes()
            _reagir_depois.pop(msg_id, None)
            _salvar_reacoes()


def _postar_no_topico(oid, o):
    """Responde a tip do tipster no próprio tópico (com a conta do usuário, a mesma que lê o grupo)."""
    if not (_CONEXAO.get("cliente") and _CONEXAO.get("laco")):
        return
    async def enviar():
        return await _CONEXAO["cliente"].send_message(GRUPO, _texto_grupo(o), reply_to=o["msg_tip"],
                                                      parse_mode="html", link_preview=False)
    try:
        msg = asyncio.run_coroutine_threadsafe(enviar(), _CONEXAO["laco"]).result(timeout=30)
        _atualizar_oferta(oid, msg_grupo=msg.id)
        log.info(f"Cúpula: aviso no tópico {o['tipster']} (msg {msg.id}) para a oferta {oid}")
    except Exception as ex:
        log.error(f"Cúpula: não consegui postar no tópico {o['tipster']} -> {ex}")


# ---------- ler o Telegram (conectado o tempo todo: a tip chega na hora em que é postada) ----------

def _topico(m):
    """Número do tópico do fórum de uma mensagem (o tópico "Chat" geral não tem reply_to)."""
    r = m.reply_to
    if not r or not getattr(r, "forum_topic", False):
        return 1
    return getattr(r, "reply_to_top_id", None) or r.reply_to_msg_id


def _processar(tipster, msg_id, texto, arquivo=None):
    responder_link_depois(tipster, msg_id)
    # 1º (rápido, só o texto): registra a tip e avisa no grupo se é REPETIDA de outro tipster — em segundos
    _registrar_resultado(tipster, msg_id, texto, None, ocr="", final=not arquivo)
    try:
        _processar_oferta(tipster, msg_id, texto, arquivo)
    finally:  # depois, com o print lido: completa o registro (tip só em imagem / odd principal do print)
        if arquivo:
            _registrar_resultado(tipster, msg_id, texto, arquivo)


def _conferir_e_avisar(tipster, msg_id):
    # 18/12 (dono: "não pode demorar. nunca. tem que ser instantaneo. as odds da golazo dropam muito rápido"): a aposta
    # automática sai NA HORA, sem esperar a 2ª leitura (Claude, 7-60 s)
    threading.Thread(target=__import__("aposta_auto").checar, args=(tipster, msg_id), daemon=True).start()
    # 24/12 (dono: "pode reduzir esses 12 segundos"): Chasing na Bet25 (pegue na mão) também sai antes da 2ª leitura
    threading.Thread(target=__import__("ivibet").bet25_ja, args=(tipster, msg_id), daemon=True).start()
    try:
        __import__("segunda_leitura").conferir(tipster, msg_id)
    except Exception as ex:
        log.error(f"2ª leitura {tipster}:{msg_id}: {type(ex).__name__}: {ex}")
    # 08/12: a mesma prop na Ivibet pagando igual ou mais; 09/12: outras casas (feed do AutoTracker)
    # 15/12: aposta automática (Chimpa -> Cloudbet/Golazo; modo em aposta_auto_estado.json, começa em simulação)
    for f in (__import__("ivibet").checar, __import__("autotracker").outras_casas):
        threading.Thread(target=f, args=(tipster, msg_id), daemon=True).start()


def _registrar_resultado(tipster, msg_id, texto, arquivo=None, ocr=None, recebida=None, final=True):
    try:
        import resultados
        if arquivo and ocr is None:
            ocr = ler_print(arquivo)
        resultados.registrar(tipster, msg_id, texto, ocr or "", recebida)
        if recebida is None:  # tip nova: repetida do Águas Profundas / sobrecarga no jogador (15/11)
            threading.Thread(target=__import__("aguas").checar_novas, args=(tipster, msg_id), daemon=True).start()
            # 09/12: 2ª leitura (Claude) antes dos avisos que dependem da leitura; divergente -> sem aviso
            threading.Thread(target=_conferir_e_avisar, args=(tipster, msg_id), daemon=True).start()
    except Exception as ex:
        log.error(f"Resultados {tipster} msg {msg_id}: ERRO -> {ex}")
    if final:  # última tentativa: parece aposta e não virou tip -> pergunta no seu privado (AUTOMAÇÃO)
        try:
            import privado
            import leitor_visao
            if arquivo:
                # 2º leitor (RapidOCR, 16/11): confere linha/odd da tip lida do print; se o Tesseract não entendeu, tenta
                # montar a tip com ele (só registra se bater com o que o Tesseract/legenda também viram)
                import leitor2
                import resultados
                base = str(msg_id).split("#")[0]
                feita = any(k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#") for k in resultados._ler()["tips"])
                try:
                    if feita:
                        leitor2.conferir(tipster, msg_id, texto, ocr, arquivo)
                    else:
                        feita = leitor2.tentar_registrar(tipster, msg_id, texto, ocr, arquivo, recebida)
                except Exception as ex:
                    log.error(f"2º leitor {tipster} msg {msg_id}: {ex}")
            if arquivo and leitor_visao.ligado():
                import resultados
                base = str(msg_id).split("#")[0]
                feita = any(k == f"{tipster}:{base}" or k.startswith(f"{tipster}:{base}#") for k in resultados._ler()["tips"])
                if not feita:  # o OCR não entendeu: lê o print com o Claude antes de te perguntar
                    leitor_visao.registrar_pela_visao(tipster, msg_id, texto, arquivo, recebida)
                else:  # registrada pelo OCR: confere a odd com a leitura do Claude
                    leitor_visao.conferir_odd(tipster, msg_id, arquivo)
            privado.checar_nao_entendida(tipster, msg_id, texto, ocr, recebida)
        except Exception as ex:
            log.error(f"Privado {tipster} msg {msg_id}: {ex}")


def _processar_oferta(tipster, msg_id, texto, arquivo=None):
    leitor = LEITORES.get(tipster) or (None if tipster in COM_IMAGEM else LEITOR_PADRAO)
    tip = leitor(texto) if leitor else None
    if not tip:
        return  # conversa, resultados, tip sem mercado
    if arquivo and tip.get("tip_na_cloudbet") and not tip.get("odd_tip"):
        # Lemos: texto "Kessler -10.5 Rebotes" + print da Cloudbet com a odd que ele pegou -> a Cloudbet tem que pagar
        # pelo menos isso
        try:
            achado = odd_do_print(ler_print(arquivo), tip["lado"], tip["linha"])
            if achado and achado.get("odd"):
                tip["odd_tip"] = achado["odd"]
        except Exception as ex:
            log.error(f"Cúpula {tipster} msg {msg_id}: print não lido -> {ex}")
    elif arquivo and tipster == "Lemos" and achar(tip)[0]:
        # print de outra casa (99play, Stake...): a odd principal é a do print; a do texto ("Stake @1.89") é alternativa.
        # Só lê o print (~40 s no servidor) se a Cloudbet TEM a aposta: senão o "não ofereço" sai na hora
        try:
            do_print = ler_imagem("", ler_print(arquivo))
            if (do_print and do_print.get("odd_tip") and do_print["lado"] == tip["lado"]
                    and abs(do_print["linha"] - tip["linha"]) < 0.01):
                tip["odd_tip"] = max(do_print["odd_tip"], tip.get("odd_tip") or 0)
        except Exception as ex:
            log.error(f"Cúpula {tipster} msg {msg_id}: print não lido -> {ex}")
    try:
        _oferecer(tipster, msg_id, texto, tip)
    except Exception as ex:
        log.error(f"Cúpula {tipster} msg {msg_id}: ERRO -> {ex}")


_ocr_cache = {}


def ler_print(arquivo):
    """Texto do print (OCR do Windows, ampliado 2x como nos prints da 4casters). Lido uma vez por arquivo."""
    chave = str(arquivo)
    if chave not in _ocr_cache:
        if len(_ocr_cache) > 200:
            _ocr_cache.clear()
        guardado = Path(f"{arquivo}.txt")  # o texto lido fica ao lado do print: depois de reiniciar não lê de novo
        if guardado.exists():
            _ocr_cache[chave] = guardado.read_text(encoding="utf-8")
        else:
            _ocr_cache[chave] = _ler_print(arquivo)
            try:
                guardado.write_text(_ocr_cache[chave], encoding="utf-8")
            except Exception:
                pass
    return _ocr_cache[chave]


def _ler_print(arquivo):
    import tempfile
    try:
        import ocr_windows as ocr  # PC (Windows)
    except Exception:
        import ocr_tesseract as ocr  # servidor (Linux)
    from PIL import Image
    im = Image.open(arquivo).convert("RGB")
    im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    tmp = Path(tempfile.gettempdir()) / f"cupula_ocr_{uuid.uuid4().hex[:8]}.png"  # várias tips ao mesmo tempo
    im.save(tmp)
    try:
        linhas, _, _ = ocr.ler_imagem(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    return " | ".join(l["texto"] for l in sorted(linhas, key=lambda l: (l["y"], l["x"])))


def _tip_da_planilha(tipster, msg_id):
    """Print que o leitor da oferta não entende (Kalshi "Sabonis: 15+" com o lado NÃO, 08/11 SolciaNBA): usa a tip já
    registrada no resultados (jogador, mercado, lado, linha, jogo) para procurar a odd maior na Cloudbet."""
    try:
        import resultados
        t = resultados._ler()["tips"].get(f"{tipster}:{msg_id}")
    except Exception:
        return None
    if not t or t.get("tipo") != "jogador" or t.get("lado") not in ("over", "under") or t.get("linha") is None:
        return None
    v = t.get("vinculo") or {}
    liga = {"nba": "NBA", "nhl": "NHL", "nfl": "NFL", "wnba": "WNBA"}.get(((v.get("espn") or ["/"])[0]).split("/")[-1]) or \
        {"basketball": "NBA", "hockey": "NHL", "football": "NFL"}.get(t.get("esporte")) or \
        ("NBA" if t.get("stat") in ("PTS", "REB", "AST", "3PM", "PRA", "PR", "PA", "RA", "STL", "BLK", "SB") else None)
    nome = resultados.NOME_STAT.get(t.get("stat"))
    if not liga or not nome or t.get("stat") in ("DD", "TD"):
        return None
    times = (v.get("_cheios") or v.get("_times") or t.get("times") or [None, None]) + [None, None]
    return {"liga": liga, "fora": times[0], "casa": times[1], "jogador": t["jogador"], "mercado": nome,
            "lado": t["lado"], "linha": t["linha"], "unidades": t.get("unidades") or 1.0, "odd_tip": t.get("odd"),
            "tip_na_cloudbet": t.get("casa") == "Cloudbet", "fair": None, "inicio": v.get("inicio")}


def _processar_imagem(tipster, msg_id, legenda, arquivo):
    responder_link_depois(tipster, msg_id)
    ocr = None
    try:
        ocr = ler_print(arquivo) if arquivo else ""  # (print que não baixou: segue com a legenda)
        _registrar_resultado(tipster, msg_id, legenda, arquivo, ocr)  # repetida? avisa logo depois de ler o print
        tip = ler_imagem(legenda, ocr) or _tip_da_planilha(tipster, msg_id)
        if tip:
            _oferecer(tipster, msg_id, legenda, tip)
        else:
            log.info(f"Cúpula {tipster} msg {msg_id}: print sem Over/Under de jogador, sem oferta")
    except Exception as ex:
        log.error(f"Cúpula {tipster} msg {msg_id} (print): ERRO -> {ex}")
    finally:
        if ocr is None:
            _registrar_resultado(tipster, msg_id, legenda, arquivo, ocr)


def _marcar_lida(topico, msg_id):
    with _trava:
        e = _ler()
        if msg_id > e["ultimo"].get(str(topico), 0):
            e["ultimo"][str(topico)] = msg_id
            _gravar(e)


TOPICOS_DO_USUARIO = {"Envios Cúpula"}  # tópicos onde o próprio usuário posta tips (com a conta que o bot usa)


def _sua_tip(nome, m):
    """Mensagem da SUA conta que é tip: só nos seus tópicos de envio, e nunca os posts do bot pela conta (📈 🔁 ✅ ❌ ↩️)."""
    return nome in TOPICOS_DO_USUARIO and not (m.message or "").lstrip().startswith(("📈", "🔁", "✅", "❌", "↩️"))


async def _de_tipster(m, nome=None):
    """Tip de verdade nos tópicos: encaminhada do canal do tipster (Lemos, Lucxs, Oca), postada por bot (2% - Alts) ou pela
    sua conta. Mensagem de MEMBRO (conversa, print da aposta dele) não é tip — 30/10: um print de membro virou tip do Oca."""
    if nome in TOPICOS_DO_USUARIO and not m.fwd_from and getattr(m.reply_to, "reply_to_top_id", None):
        # RESPOSTA a outra mensagem no Envios = conversa/aviso de membro, não tip nova (08/11 Envios 11024: card "CJ Stroud
        # menos de 33.5" respondendo a tip do jordan virou tip)
        return False
    if m.fwd_from or m.out or nome in TOPICOS_DO_USUARIO:  # Envios Cúpula: os membros mandam tips ali
        return True
    try:
        quem = m.sender or await m.get_sender()
    except Exception:
        return True  # sem saber quem mandou: não descarta
    return bool(getattr(quem, "bot", False))


# tips novas têm linhas de trabalho só delas (antes dividiam 6 com lesões, respostas, votos...: ficavam na fila)
from concurrent.futures import ThreadPoolExecutor
_exec_tips = ThreadPoolExecutor(8, thread_name_prefix="tip")
_exec_marcas = ThreadPoolExecutor(1, thread_name_prefix="marca")

# vigia (16/11): tips sendo processadas agora -> hora em que começaram. Passou de 5 min = travou: aviso no privado
_em_andamento = {}
_ja_avisei_travada = set()
VIGIA_MIN = 5


def vigiar_tips_travadas():
    """Chamado a cada ~30 s: tip parada há mais de VIGIA_MIN minutos (download, leitura, Cloudbet) -> te avisa uma vez."""
    agora = time.time()
    for (nome, mid), desde in list(_em_andamento.items()):
        if agora - desde > VIGIA_MIN * 60 and (nome, mid) not in _ja_avisei_travada:
            _ja_avisei_travada.add((nome, mid))
            log.error(f"Vigia: {nome} msg {mid} parada há {int((agora - desde) / 60)} min")
            try:
                __import__("privado").enviar(f"⏳ <b>Vigia:</b> a tip de <b>{nome}</b> (msg {mid}) está há "
                                             f"{int((agora - desde) / 60)} min sendo lida e ainda não terminou. Confira no grupo.")
            except Exception as ex:
                log.error(f"Vigia: aviso falhou ({ex})")

BOT_ID = None  # id do @CupulaTips_Bot (o número antes do ":" no token): mensagens dele nos tópicos nunca são tip


async def _escutar_async():
    global BOT_ID
    from dotenv import load_dotenv
    from telethon import TelegramClient, events
    load_dotenv(PASTA / ".env")
    try:
        BOT_ID = int(_env("CUPULA_BOT_TOKEN").split(":")[0])
    except Exception:
        BOT_ID = None
    if not SESSAO.with_suffix(".session").exists() and (PASTA / "sessao_tips.session").exists():
        shutil.copy(PASTA / "sessao_tips.session", SESSAO.with_suffix(".session"))  # PC: mesmo login do leitor
    cliente = TelegramClient(str(SESSAO), int(_env("TG_API_ID")), _env("TG_API_HASH"))
    await cliente.connect()
    if not await cliente.is_user_authorized():
        raise RuntimeError("login do Telegram expirou (rode py leitor_tips.py --login)")
    grupo = await cliente.get_entity(GRUPO)
    laco = asyncio.get_running_loop()
    _CONEXAO.update(cliente=cliente, laco=laco)

    e = _ler()
    piso = {t: e["ultimo"].get(str(t)) for t in TOPICOS}  # o que já foi lido antes de ligar
    vistos = set()
    tarefas = set()

    def _tarefa(coro):  # guarda a referência: sem isso o Python pode descartar a tarefa no meio
        tarefa = asyncio.create_task(coro)
        tarefas.add(tarefa)
        tarefa.add_done_callback(tarefas.discard)

    async def tratar(m):
        topico = _topico(m)
        nome = TOPICOS.get(topico)
        if not nome or m.id in vistos or (piso.get(topico) is not None and m.id <= piso[topico]):
            return
        vistos.add(m.id)  # a mesma mensagem pode chegar pelo tempo real E pela conferência de 2 s
        # fora do laço do Telegram (gravar o estado leva ~1 s no servidor e travava a leitura das próximas tips)
        laco.run_in_executor(_exec_marcas, _marcar_lida, topico, m.id)
        if (m.out and not m.fwd_from and not _sua_tip(nome, m)) or m.sender_id == BOT_ID:
            return  # sua conta (📈, avisos, conversa) ou o próprio @CupulaTips_Bot (resultados, repetidas): não é tip
        if not await _de_tipster(m, nome):
            log.info(f"Cúpula {nome} msg {m.id}: mensagem de membro (não encaminhada, não é bot): não é tip")
            return
        if m.date < datetime.now(timezone.utc) - timedelta(minutes=JANELA_MIN):
            return  # tip velha (o bot estava desligado): não oferece
        _em_andamento[(nome, m.id)] = time.time()  # vigia (16/11): tip que passar de 5 min aqui dentro -> aviso no privado
        try:
            if m.photo and (nome in COM_IMAGEM or not (LEITORES.get(nome) or LEITOR_PADRAO)(m.message or "")):
                # 2% / Envios / tópico novo sem tip no texto: o mercado está no print
                arquivo = await _baixar(m)
                await laco.run_in_executor(_exec_tips, _processar_imagem, nome, m.id, m.message or "", arquivo)
                return
            arquivo = None
            if m.photo:  # Lemos: o print mostra a odd da Cloudbet que ele pegou
                arquivo = await _baixar(m)
            # achar o mercado faz consultas na Cloudbet: roda fora do laço do Telegram para não travar as próximas
            await laco.run_in_executor(_exec_tips, _processar, nome, m.id, m.message or "", arquivo)
        except Exception as ex:
            log.error(f"Cúpula {nome} msg {m.id}: ERRO -> {ex}")
        finally:
            _em_andamento.pop((nome, m.id), None)

    async def _baixar(m):
        """Baixa o print com limite de tempo (15/11: o download do print do Aldama travou, o arquivo ficou vazio e a tip
        nunca foi lida). Tenta 2 vezes; se não der, segue só com o texto (a tip vai para as não lidas se precisar do print)."""
        destino = str(PASTA / "cupula_prints" / f"{m.id}.jpg")
        for tentativa in range(2):
            try:
                arq = await asyncio.wait_for(m.download_media(file=destino), timeout=90)
                if arq and Path(arq).stat().st_size > 0:
                    return arq
            except Exception as ex:
                log.error(f"Cúpula msg {m.id}: download do print falhou ({ex}), tentativa {tentativa + 1}")
        return None

    # 1ª vez: só marca onde parou (não oferece tips antigas)
    for topico in TOPICOS:
        if piso[topico] is None:
            msgs = [m async for m in cliente.iter_messages(grupo, reply_to=topico, limit=1)]
            piso[topico] = msgs[0].id if msgs else 0
            _marcar_lida(topico, piso[topico])

    # ao ligar: print baixado cuja leitura foi cortada pelo reinício (09/11 Lemos 11942 ficou sem odd e sem jogo: a tip
    # já existia só com a legenda e nada lia o print de novo) -> lê agora, em segundo plano
    def _prints_cortados():
        try:
            import resultados
            tips = resultados._ler()["tips"]
            limite = time.time() - 6 * 3600
            for f in sorted((PASTA / "cupula_prints").glob("*.jpg")):
                if f.stat().st_mtime < limite or Path(f"{f}.txt").exists() or not f.stem.isdigit():
                    continue
                t = next((x for x in tips.values() if str(x.get("msg_id")).split("#")[0] == f.stem), None)
                if t and t.get("status") == "aberta" and "#" not in str(t.get("msg_id")):
                    log.info(f"Cúpula {t['tipster']} msg {f.stem}: print sem leitura (reinício), lendo de novo")
                    _processar_imagem(t["tipster"], int(f.stem), t.get("texto") or "", str(f))
        except Exception as ex:
            log.error(f"Cúpula: prints sem leitura -> {ex}")
    threading.Thread(target=_prints_cortados, daemon=True).start()

    # ao ligar: o que ficou para trás em cada tópico (até JANELA_MIN)
    for topico in TOPICOS:
        async for m in cliente.iter_messages(grupo, reply_to=topico, limit=40, min_id=piso[topico] or 0):
            _tarefa(tratar(m))

    async def atualizar_topicos():
        """Todos os tópicos do grupo são de tips, menos o Chat (1) e o 📊 Resultados (tópicos novos entram sozinhos)."""
        try:
            from telethon.tl.functions.channels import GetForumTopicsRequest
        except ImportError:
            from telethon.tl.functions.messages import GetForumTopicsRequest
        try:
            r = await cliente(GetForumTopicsRequest(grupo, offset_date=0, offset_id=0, offset_topic=0, limit=100))
        except TypeError:
            r = await cliente(GetForumTopicsRequest(channel=grupo, offset_date=0, offset_id=0, offset_topic=0, limit=100))
        resultados_id = __import__("resultados")._ler().get("topico")
        for tp in r.topics:
            titulo = re.sub(r"[^\w%À-ú .'-]", "", getattr(tp, "title", "") or "").strip()
            if tp.id in (1, resultados_id) or not titulo or tp.id in TOPICOS:
                continue
            # mesmo tipster em dois tópicos ("OCA DO INDIO" e "Oca do indio"): um nome só (pedido do usuário, 30/10)
            titulo = next((n for n in TOPICOS.values() if n.lower() == titulo.lower()), titulo)
            titulo = MESMO_TIPSTER.get(titulo.lower(), titulo)
            TOPICOS[tp.id] = titulo
            if tp.id not in piso:
                ultimas = [m async for m in cliente.iter_messages(grupo, reply_to=tp.id, limit=1)]
                piso[tp.id] = ultimas[0].id if ultimas else 0
            log.info(f"Cúpula: tópico novo lido: {titulo} ({tp.id})")
        salvar_topicos()

    varridas = set()
    ligou_em = datetime.now(timezone.utc)  # tips que chegaram com o bot desligando/ligando: até 5 min antes disto

    fila_varredura = asyncio.Semaphore(1)  # varredura: um print antigo por vez

    async def tratar_oferta_atrasada(m, nome):
        """Mesmo caminho de uma tip nova (registro + aviso da Cloudbet), para tip que chegou com o bot reiniciando."""
        texto = m.message or ""
        if m.photo and (nome in COM_IMAGEM or not (LEITORES.get(nome) or LEITOR_PADRAO)(texto)):
            arquivo = await m.download_media(file=str(PASTA / "cupula_prints" / f"{m.id}.jpg"))
            await laco.run_in_executor(None, _processar_imagem, nome, m.id, texto, arquivo)
        else:
            arquivo = await m.download_media(file=str(PASTA / "cupula_prints" / f"{m.id}.jpg")) if m.photo else None
            await laco.run_in_executor(None, _processar, nome, m.id, texto, arquivo)
        log.info(f"Cúpula: varredura refez {nome} msg {m.id} (chegou com o bot reiniciando)")

    async def varrer():
        """A cada 15 min: mensagens das últimas 6 h que não viraram tip e não passaram pelo bot nesta sessão (chegaram com
        o servidor reiniciando ou travado) são lidas e registradas no tópico de resultados (só registra; não oferece)."""
        import resultados
        registradas = {(t["tipster"], str(t.get("msg_id")).split("#")[0]) for t in resultados._ler()["tips"].values()}
        com_oferta = {(o.get("tipster"), o.get("msg_tip")) for o in _ler()["ofertas"].values()}
        desde = datetime.now(timezone.utc) - timedelta(hours=6)
        # só o que chegou nos 5 min antes de o bot ligar (reinício/queda); o que veio antes disso já tinha passado pelo bot
        recente = ligou_em - timedelta(minutes=5)
        for topico, nome in list(TOPICOS.items()):
            async for m in cliente.iter_messages(grupo, reply_to=topico, limit=150):
                if m.date < desde:
                    break
                # tip recente que não passou pelo bot nesta sessão (reinício no meio): refaz o aviso da Cloudbet também
                if m.sender_id == BOT_ID or not await _de_tipster(m, nome):
                    continue  # mensagem do próprio @CupulaTips_Bot (resultado/aviso) ou de membro: nunca é tip
                if m.date >= recente and m.id not in vistos and m.id not in varridas and (nome, m.id) not in com_oferta \
                        and not (m.out and not m.fwd_from and not _sua_tip(nome, m)):
                    varridas.add(m.id)
                    try:
                        _tarefa(tratar_oferta_atrasada(m, nome))  # em paralelo: não segura a leitura das tips novas
                    except Exception as ex:
                        log.error(f"Cúpula: varredura (oferta) {nome} msg {m.id} -> {ex}")
                    continue
                if m.id in vistos or m.id in varridas or (nome, str(m.id)) in registradas or \
                        (m.out and not m.fwd_from and not _sua_tip(nome, m)):
                    continue
                varridas.add(m.id)
                texto = m.message or ""
                if texto.lstrip().startswith(("📈", "🔁", "✅", "❌", "↩️")) or not (texto or m.photo):
                    continue
                async def registrar_atrasada(m=m, nome=nome, texto=texto):
                    # fora do caminho das tips novas E uma de cada vez: o servidor é pequeno, e vários OCR juntos
                    # deixavam o print de uma tip nova na fila (aviso da Cloudbet saindo 2 min depois)
                    async with fila_varredura:
                        arquivo = await m.download_media(file=str(PASTA / "cupula_prints" / f"{m.id}.jpg")) if m.photo else None
                        await laco.run_in_executor(None, _registrar_resultado, nome, m.id, texto, arquivo, None,
                                                   m.date.isoformat(timespec="seconds"))
                    if m.date >= datetime.now(timezone.utc) - timedelta(hours=3):
                        responder_link_depois(nome, m.id)  # tip lida pela varredura (bot reiniciou no meio): link também
                    log.info(f"Cúpula: varredura leu {nome} msg {m.id} (não tinha passado pelo bot)")
                _tarefa(registrar_atrasada())

    await atualizar_topicos()

    # Peixe Esperto - Águas Profundas: desde 16/11 lido DIRETO do canal de tips (a conta entrou nele; antes: os posts
    # encaminhados no CHAT) -> guarda só props de NBA/NFL/NHL e confere repetida/sobrecarga com a Cúpula (aguas.py)
    import aguas
    try:
        chat_aguas = await cliente.get_entity(aguas.CANAL_ID)
    except Exception as ex:
        chat_aguas = None
        log.error(f"Águas: canal não encontrado ({ex})")
    aguas_vistos = set()

    def _post_aguas(m):
        return bool(m.message)

    async def tratar_aguas(m, avisar=True):
        if m.id in aguas_vistos or not _post_aguas(m):
            return
        aguas_vistos.add(m.id)
        recente = m.date >= datetime.now(timezone.utc) - timedelta(minutes=30)

        def fazer():
            tip = aguas.ler_post(m.id, m.message or "", m.date)  # (nº do post no canal: o mesmo de antes)
            if tip and avisar and recente:
                aguas.avisar_post_aguas(tip)
            if avisar and recente:  # 26/12 (dono): post com link do Pulse -> aposta na Cloudbet ("cloudbet on")
                import aposta_auto
                aposta_auto.aguas_cloudbet(m.id, m.message or "", m.date)
        try:
            await laco.run_in_executor(_exec_tips, fazer)
        except Exception as ex:
            log.error(f"Águas msg {m.id}: {ex}")

    async def conferir_aguas(limite=40, avisar=True, horas=None):
        if chat_aguas is None:
            return
        desde = datetime.now(timezone.utc) - timedelta(hours=horas) if horas else None
        async for m in cliente.iter_messages(chat_aguas, limit=limite):
            if desde and m.date < desde:
                break
            if m.id not in aguas_vistos:
                _tarefa(tratar_aguas(m, avisar))

    if chat_aguas is not None:
        try:
            # ao ligar: guarda as tips das últimas 30 h (sem avisar de novo)
            await conferir_aguas(500, avisar=False, horas=30)
        except Exception as ex:
            log.error(f"Águas: leitura inicial falhou ({ex})")

    # canal @NBAInjuries: INJURY REPORT (foto) e notícias "❌Fulano OUT" -> aviso nas tips de jogador abertas de hoje
    import lesoes
    # + canal @nba_injurynews: notícias, lista do dia, liberados e escalações confirmadas
    canais_lesao = {c: {"ent": None, "ultimo": 0} for c in lesoes.CANAIS}

    async def ler_canal_lesoes(limite=10):
        mudou = False
        for nome_canal, canal_lesao in canais_lesao.items():
            try:
                mudou |= await ler_um_canal(nome_canal, canal_lesao, limite)
            except Exception as ex:
                log.error(f"Lesões: canal {nome_canal} falhou ({ex})")
        if mudou:
            import resultados
            await laco.run_in_executor(None, resultados.checar_lesoes_abertas)

    async def ler_um_canal(nome_canal, canal_lesao, limite):
        if canal_lesao["ent"] is None:
            canal_lesao["ent"] = await cliente.get_entity(nome_canal)
        novas = [m async for m in cliente.iter_messages(canal_lesao["ent"], limit=limite, min_id=canal_lesao["ultimo"])]
        mudou = False
        for m in sorted(novas, key=lambda m: m.id):
            canal_lesao["ultimo"] = max(canal_lesao["ultimo"], m.id)
            quando = m.date.isoformat(timespec="seconds")
            if m.photo and "injury report" in (m.message or "").lower():
                if (PASTA / "lesoes" / f"{m.id}.jpg").exists():
                    continue  # já lido antes de reiniciar (OCR pesa no servidor: não lê de novo)
                (PASTA / "lesoes").mkdir(exist_ok=True)
                arq = await m.download_media(file=str(PASTA / "lesoes" / f"{m.id}.jpg"))
                jogadores = await laco.run_in_executor(None, lesoes.ler_relatorio, arq)
                if jogadores:
                    lesoes.guardar_relatorio(quando, jogadores)
                    mudou = True
                    log.info(f"Lesões: INJURY REPORT {m.id} lido ({len(jogadores)} jogadores)")
            elif m.message and (novos_lesao := lesoes.guardar_noticia(quando, m.message, nome_canal)):
                mudou = True
                log.info(f"Lesões: {nome_canal} {m.id}: {m.message[:80]}")
                # vigia do Victor (20/11): notícia nova de jogador que joga hoje -> aviso no privado dele
                try:
                    import vigia_poly
                    laco.run_in_executor(None, vigia_poly.novas_do_canal, novos_lesao, quando, m.message, nome_canal)
                except Exception as ex:
                    log.error(f"Vigia: canal -> aviso falhou ({ex})")
        return mudou

    await ler_canal_lesoes(40)
    # 20/11 (vigia do Victor: a odd da Polymarket cai em 15-30 s depois da notícia): os canais de lesão em TEMPO REAL —
    # o Telegram avisa a conta assim que o canal posta (a leitura a cada 1 min fica de reserva)
    trava_lesoes = asyncio.Lock()

    async def canal_lesao_novo(_ev):
        async with trava_lesoes:
            try:
                await ler_canal_lesoes()
            except Exception as ex:
                log.error(f"Lesões: tempo real falhou ({ex})")
    try:
        ents = [c["ent"] for c in canais_lesao.values() if c["ent"] is not None]
        if ents:
            cliente.add_event_handler(canal_lesao_novo, events.NewMessage(chats=ents))
            # o canal EDITA a notícia (20/11: "✅ De'Andre Hunter (hip) - AVAILABLE for Friday" editada às 23:00): a
            # mensagem editada também é lida
            from telethon import utils as tg_utils
            nome_por_id = {tg_utils.get_peer_id(c["ent"]): n for n, c in canais_lesao.items() if c["ent"] is not None}

            async def canal_lesao_editado(ev):
                m = ev.message
                nome_canal = nome_por_id.get(ev.chat_id)
                if not nome_canal or not m.message:
                    return
                quando = (m.edit_date or m.date).isoformat(timespec="seconds")
                try:
                    novos = lesoes.guardar_noticia(quando, m.message, nome_canal)
                    if novos:
                        log.info(f"Lesões: {nome_canal} {m.id} (editada): {m.message[:80]}")
                        import vigia_poly
                        await laco.run_in_executor(None, vigia_poly.novas_do_canal, novos, quando, m.message, nome_canal)
                except Exception as ex:
                    log.error(f"Lesões: editada falhou ({ex})")
            cliente.add_event_handler(canal_lesao_editado, events.MessageEdited(chats=ents))
            log.info(f"Lesões: canais em tempo real ({len(ents)}, novas e editadas)")
    except Exception as ex:
        log.error(f"Lesões: tempo real não ligou ({ex})")

    # suas respostas (03/11): no privado do AUTOMAÇÃO (❓ não entendi / ⏳ pendente) e no tópico 📊 Resultados (corrigir um
    # resultado respondendo a mensagem dele). Lidas pela SUA conta: quem lê as mensagens do bot AUTOMAÇÃO é o PC.
    import privado
    import resultados as res_mod
    try:
        bot_auto = await cliente.get_entity(privado.bot_id())
    except Exception as ex:
        bot_auto = None
        log.error(f"Privado: sem o bot AUTOMAÇÃO ({ex})")
    try:   # 23/12 (dono: avisos de todas as automações num lugar só): avisos do robô de apostas -> AUTOMAÇÃO
        __import__("avisos_robo").iniciar()
    except Exception as ex:
        log.error(f"Avisos do robô: não liguei ({ex})")
    res_id = res_mod._ler().get("topico")
    est_priv = privado._ler()
    ult = {"privado": est_priv.get("ultimo_privado"), "resultados": est_priv.get("ultimo_resultados")}

    async def _ultimo(ent, **kw):
        ms = [m async for m in cliente.iter_messages(ent, limit=1, **kw)]
        return ms[0].id if ms else 0

    if bot_auto and ult["privado"] is None:
        ult["privado"] = await _ultimo(bot_auto)
    if res_id and ult["resultados"] is None:
        ult["resultados"] = await _ultimo(grupo, reply_to=res_id)

    async def checar_votos():
        """👍/👎 nas tips (5 min a 3 h depois de postadas): mais 👎 = ninguém pegou -> sai do painel (03/11)."""
        agora_utc = datetime.now(timezone.utc)
        ids, copias = {}, {}
        for k, t in res_mod._ler()["tips"].items():
            if t.get("status") not in ("aberta", "descartada") or not t.get("recebida"):
                continue
            rec = datetime.fromisoformat(t["recebida"])
            if rec.tzinfo is None:
                rec = rec.replace(tzinfo=timezone.utc)
            base = str(t.get("msg_id", "")).split("#")[0]
            if base.isdigit() and timedelta(minutes=5) <= agora_utc - rec <= timedelta(hours=3):
                ids.setdefault(int(base), []).append(k)
                # 14/12 (dono: 👍 no Barrett da 99play não planilhou): a mesma aposta repostada em outra casa (cópia) conta
                # junto — 👎 na Betaro (limite/odd caiu lá) não pode descartar a tip que vale na 99play
                for c_ in t.get("copias") or []:
                    if str(c_.get("msg") or "").isdigit():
                        copias.setdefault(int(base), set()).add(int(c_["msg"]))
        if not ids:
            return
        votos = {}
        todos = set(ids) | {x for v in copias.values() for x in v}
        for m in await cliente.get_messages(grupo, ids=list(todos)):
            if not m or not m.reactions:
                continue
            c = {getattr(rc.reaction, "emoticon", None): rc.count for rc in m.reactions.results}
            votos[m.id] = (c.get("👍", 0), c.get("👎", 0))
        for base, cs in copias.items():  # vale a mensagem MAIS bem votada (👎 é "a odd caiu NAQUELA casa"): só descarta
            # se todas (original e cópias) tiverem mais 👎 que 👍
            votos[base] = min((votos.get(x, (0, 0)) for x in [base, *cs]), key=lambda v: v[1] - v[0])
        await laco.run_in_executor(None, res_mod.aplicar_votos, ids, votos)

    async def _texto_correcao(m):
        """Texto de uma mensagem do AUTOMAÇÃO para o corretor (encaminhada: diz de onde veio)."""
        if not m:
            return ""
        txt = m.message or ""
        if m.fwd_from:
            try:
                ch = await m.forward.get_chat() if m.forward else None
                de = getattr(ch, "title", None) or getattr(await m.forward.get_sender(), "first_name", None)
            except Exception:
                de = None
            de = de or getattr(m.fwd_from, "from_name", None) or "outro chat"
            txt = f"(mensagem encaminhada de {de}:)\n{txt}"
        return txt

    async def _imagens_correcao(m):
        """Foto (ou imagem enviada como arquivo) da mensagem: [(bytes, tipo)]."""
        if not m:
            return []
        try:
            if m.photo:
                return [(await m.download_media(file=bytes), "image/jpeg")]
            tipo = getattr(getattr(m, "file", None), "mime_type", "") or ""
            if m.document and tipo in ("image/jpeg", "image/png", "image/webp", "image/gif"):
                return [(await m.download_media(file=bytes), tipo)]
        except Exception as ex:
            log.error(f"Corretor: baixar imagem: {ex}")
        return []

    async def ler_respostas():
        await laco.run_in_executor(None, privado.processar_botoes)
        if bot_auto:
            novas = [m async for m in cliente.iter_messages(bot_auto, limit=20, min_id=ult["privado"] or 0)]
            import corretor
            for m in sorted(novas, key=lambda m: m.id):
                ult["privado"] = max(ult["privado"] or 0, m.id)
                if m.out and not m.reply_to and (m.message or m.photo or m.fwd_from):
                    # mensagem solta no AUTOMAÇÃO: comandos da "Minha banca" (saldo stake 1500 / deposito 99play 300 / banca)
                    if m.message and not m.fwd_from and not m.photo:
                        import avisos_robo  # 23/12: /super /ev /coco /bota /nba /live /saldos... = comandos do robô
                        if await laco.run_in_executor(None, avisos_robo.botao, m.message):   # 23/12: painel de botões
                            log.info(f"Painel: '{m.message[:40]}'")
                            continue
                        if avisos_robo.comando(m.message):
                            log.info(f"Robô: comando '{m.message[:40]}'")
                            continue
                        import aposta_auto  # 15/12: "apostas on/off/teste" (aposta automática)
                        txt = await laco.run_in_executor(None, aposta_auto.comando, m.message)
                        if txt:
                            await laco.run_in_executor(None, privado.enviar, txt)
                            log.info(f"Aposta auto: '{m.message[:40]}'")
                            continue
                        import banca
                        txt = await laco.run_in_executor(None, banca.comando, m.message)
                        if txt:
                            await laco.run_in_executor(None, privado.enviar, txt)
                            log.info(f"Banca: '{m.message[:40]}'")
                            continue
                    # 11/12: o resto é pedido de correção (corretor.py): junta texto + print + encaminhada
                    corretor.na_fila(await _texto_correcao(m), await _imagens_correcao(m), m.date)
                    continue
                if not (m.out and m.reply_to and m.message):
                    continue
                alvo = await m.get_reply_message()
                import avisos_robo  # 23/12: "coloquei saldo" respondendo um aviso de saldo -> o robô tenta a tip de novo
                if alvo and await laco.run_in_executor(None, avisos_robo.resposta, alvo.message or "", m.message):
                    log.info(f"Robô: refazer pedido ('{m.message[:40]}')")
                    continue
                txt = await laco.run_in_executor(None, privado.resposta_privado, (alvo.message if alvo else ""), m.message)
                if txt is None or (txt and txt.startswith("😕")):
                    # 11/12: resposta que os comandos curtos não entendem (ou a uma mensagem qualquer): corretor
                    corretor.pedido([m.message], await _imagens_correcao(alvo) if alvo else [],
                                    contexto=await _texto_correcao(alvo) if alvo else None)
                    log.info(f"Privado: resposta '{m.message[:40]}' -> corretor")
                elif txt:
                    await laco.run_in_executor(None, privado.enviar, txt)
                    log.info(f"Privado: resposta '{m.message[:40]}' -> {txt[:80]}")
            corretor.soltar_fila()
        if res_id:
            novas = [m async for m in cliente.iter_messages(grupo, reply_to=res_id, limit=20, min_id=ult["resultados"] or 0)]
            for m in sorted(novas, key=lambda m: m.id):
                ult["resultados"] = max(ult["resultados"] or 0, m.id)
                alvo = getattr(m.reply_to, "reply_to_msg_id", None)
                if not (m.out and m.message and alvo and alvo != res_id):
                    continue
                feito = await laco.run_in_executor(None, privado.corrigir_resultado, alvo, m.message)
                if feito:
                    await m.delete()  # o comando some do grupo; a confirmação vai para o seu privado
                    await laco.run_in_executor(None, privado.enviar, f"✏️ Corrigida pelo tópico Resultados:\n{feito[1]}")
                    log.info(f"Privado: correção '{m.message[:40]}' em {feito[0]}")
        with privado._trava:
            e = privado._ler()
            e.update(ultimo_privado=ult["privado"], ultimo_resultados=ult["resultados"])
            privado._gravar(e)

    # tempo real (o Telegram às vezes não entrega mensagens de grupo com tópicos para a conexão)...
    cliente.add_event_handler(lambda ev: tratar(ev.message), events.NewMessage(chats=[grupo]))

    # tip EDITADA que ainda não virou tip (21/11 Envios 17918: "1,25" sem o "u" e depois editada para "1,25u" — ficou nas
    # não lidas): lê de novo com o texto novo. Tip já registrada editada: não mexe
    async def tip_editada(ev):
        m = ev.message
        nome = TOPICOS.get(_topico(m))
        if not nome or m.id not in vistos:
            return
        import resultados as res_ed
        base = f"{nome}:{m.id}"
        tips = await laco.run_in_executor(None, lambda: res_ed._ler()["tips"])
        if base in tips or any(k.startswith(base + "#") for k in tips):
            return
        vistos.discard(m.id)
        log.info(f"Cúpula {nome} msg {m.id}: editada e ainda sem tip — lendo de novo")
        await tratar(m)
    cliente.add_event_handler(tip_editada, events.MessageEdited(chats=[grupo]))
    if chat_aguas is not None:
        cliente.add_event_handler(lambda ev: tratar_aguas(ev.message), events.NewMessage(chats=[chat_aguas]))
    if True:  # 19/12: sem acesso ao Águas (ChannelPrivate) o vigia dos 👍 não ligava e o Caçador parava junto
        # 09/12 (dono): 👍 dele num post do Águas -> aposta no Cúpula Track com a stake do post (aguas_like.py).
        # O Telegram não avisa reação em canal: olha os últimos posts a cada minuto (chosen_order = reação da conta)
        async def vigiar_curtidas_aguas():
            import aguas_like
            falhas = {}  # (canal, post) -> tentativas de abrir a tip do Caçador
            sem = {}  # (canal, post) -> vezes seguidas sem o 👍 (só exclui na 2ª: o Telegram às vezes manda resumido)
            from telethon import functions as tl_f, types as tl_t

            async def meus(canal, msgs):
                """{post: True/False/None} — None = o Telegram não disse qual é a reação da conta (resumida): não mexe."""
                ok = {}
                ck = getattr(canal, "id", canal)
                # 10/12: a cada 15 s o Telegram mandava esperar (FloodWait ~2x/min): respeita a espera pedida e pede só
                # os 15 posts mais novos (os mais velhos ficam com a reação da lista)
                if time.time() >= _espera_flood.get(ck, 0):
                    try:  # reações completas (com a da conta); a lista do get_messages às vezes vem "min" (sem chosen_order)
                        r = await cliente(tl_f.messages.GetMessagesReactionsRequest(peer=canal, id=[m.id for m in msgs[:15]]))
                        for up in getattr(r, "updates", []) or []:
                            if isinstance(up, tl_t.UpdateMessageReactions):
                                ok[up.msg_id] = up.reactions
                    except Exception as ex:
                        if getattr(ex, "seconds", None):
                            _espera_flood[ck] = time.time() + ex.seconds + 1
                        log.info(f"👍 reações completas falharam ({type(ex).__name__}"
                                 + (f", esperar {ex.seconds} s" if getattr(ex, "seconds", None) else "") + ")")
                out = {}
                for m in msgs:
                    re_ = ok.get(m.id, m.reactions)
                    if re_ is None:
                        v = False
                    elif getattr(re_, "min", False):
                        v = None
                    else:
                        v = any(getattr(rc, "chosen_order", None) is not None and
                                getattr(rc.reaction, "emoticon", None) == "👍" for rc in re_.results or [])
                    k = (getattr(canal, "id", canal), m.id)
                    if v is False:
                        sem[k] = sem.get(k, 0) + 1
                        v = False if sem[k] >= 2 else None
                    elif v:
                        sem.pop(k, None)
                    out[m.id] = v
                resumo = (len(ok), sum(1 for m in msgs if getattr(ok.get(m.id, m.reactions), "min", False)),
                          sorted(i for i, v in out.items() if v))
                if _ultimo_resumo.get(str(canal)[-12:]) != resumo:  # log só quando muda
                    _ultimo_resumo[str(canal)[-12:]] = resumo
                    log.info(f"👍 {str(getattr(canal, 'title', canal))[:30]}: {len(msgs)} posts, completas {resumo[0]}, "
                             f"resumidas {resumo[1]}, com o seu 👍: {resumo[2]}")
                return out
            _ultimo_resumo = {}
            _espera_flood = {}
            while True:
                try:
                    if chat_aguas is None:
                        raise RuntimeError("sem acesso ao canal do Águas")
                    # 19/12: 100 posts (o Caçador posta 40+/dia: o 👍 num post de 9 h antes ficava fora dos 30)
                    msgs = [m for m in await cliente.get_messages(chat_aguas, limit=100) if m.message]
                    eu = await meus(chat_aguas, msgs)
                    posts = {m.id: (m.message, eu[m.id]) for m in msgs if eu[m.id] is not None}
                    await laco.run_in_executor(_exec_tips, aguas_like.curtidas, posts,
                                               lambda pid: f"https://t.me/c/{str(aguas.CANAL_ID)[4:]}/{pid}")
                except Exception as ex:
                    if chat_aguas is not None or not falhas.get("_aguas"):  # (sem acesso: avisa 1 vez só)
                        log.error(f"Águas 👍: {type(ex).__name__}: {ex}")
                    falhas["_aguas"] = 1
                # 09/12 (dono): o mesmo nos canais do Caçador; o mercado fica dentro do ABRIR TIP -> abre (pela conta do
                # dono, igual ao bot já faz com as da Stake) só o post curtido que ainda não virou aposta
                import ivibet_peixe
                for canal, nome_c in ivibet_peixe.CACADOR.items():
                    try:
                        pref = f"{canal}:"
                        posts = {}
                        msgs = [m for m in await cliente.get_messages(canal, limit=100) if m.message]
                        eu = await meus(canal, msgs)
                        for m in msgs:
                            meu = eu[m.id]
                            if meu is None:
                                continue
                            texto = None
                            if meu and aguas_like.falta(m.id, pref) and falhas.get((canal, m.id), 0) < 3:
                                aberta = await ivibet_peixe.abrir_tip(cliente, m, so_stake=False)
                                texto = f"{aberta}\n{m.message}" if aberta else None
                                if not aberta:
                                    falhas[(canal, m.id)] = falhas.get((canal, m.id), 0) + 1
                                    log.info(f"{nome_c} 👍 post {m.id}: não consegui abrir a tip")
                            posts[m.id] = (texto, meu)
                        await laco.run_in_executor(_exec_tips, lambda: aguas_like.curtidas(
                            posts, lambda pid, c=canal: f"https://t.me/c/{str(c)[4:]}/{pid}", nome_c, pref))
                    except Exception as ex:
                        log.error(f"{nome_c} 👍: {type(ex).__name__}: {ex}")
                await asyncio.sleep(15)  # 09/12 (dono): likes a cada 15 s
        _tarefa(vigiar_curtidas_aguas())
    # 08/12: posts da Stake nos canais do Peixe (Girino, Águas) que a Ivibet paga igual ou mais -> aviso no Track do dono
    try:
        import ivibet_peixe
        chats_peixe = []
        for c in ivibet_peixe.CANAIS:  # 19/12: um canal sem acesso (Águas) não derruba os outros
            try:
                chats_peixe.append(await cliente.get_entity(c))
            except Exception as ex:
                log.error(f"Peixe/Ivibet: sem acesso ao canal {c} ({type(ex).__name__})")

        def _ref_post(chat, m):
            """23/12: post de APORTE -> "canal:nº" da tip original (link "neste post" ou resposta)."""
            if not re.search(r"\b(aporte|sobrecarga)\b", m.message or "", re.I):
                return None
            for e in (m.entities or []):
                u = getattr(e, "url", None) or ""
                if mm := re.search(r"t\.me/c/(\d+)/(\d+)", u):
                    return f"-100{mm.group(1)}:{mm.group(2)}"
                if mm := re.search(r"t\.me/(?!c/)[A-Za-z]\w+/(\d+)", u):
                    return f"{chat}:{mm.group(1)}"
            r = getattr(m, "reply_to", None)
            return f"{chat}:{r.reply_to_msg_id}" if r and getattr(r, "reply_to_msg_id", None) else None
        _REF_POST[0] = _ref_post

        async def tratar_peixe_ivibet(ev):
            m = ev.message
            if m.message:
                await laco.run_in_executor(_exec_tips, ivibet_peixe.guardar_post, ev.chat_id, m.id, ivibet_peixe.com_link(m), m.date,
                                           _ref_post(ev.chat_id, m))
                await laco.run_in_executor(_exec_tips, ivibet_peixe.checar, ev.chat_id, m.id, m.message, m.date)
        cliente.add_event_handler(tratar_peixe_ivibet, events.NewMessage(chats=chats_peixe))
    except Exception as ex:
        log.error(f"Ivibet x Peixe: não liguei ({type(ex).__name__}: {ex})")
    # 09/12 (dono): Caçador esconde o mercado no ABRIR TIP -> abre a tip da Stake pela conta do dono e checa na Ivibet
    try:
        import ivibet_peixe
        chats_cacador = [await cliente.get_entity(c) for c in ivibet_peixe.CACADOR]

        async def tratar_cacador_ivibet(ev):
            m = ev.message
            if m.message:
                await laco.run_in_executor(_exec_tips, ivibet_peixe.guardar_post, ev.chat_id, m.id, ivibet_peixe.com_link(m), m.date,
                                           _REF_POST[0](ev.chat_id, m) if _REF_POST[0] else None)
            try:
                if m.date < datetime.now(timezone.utc) - timedelta(minutes=30):
                    return
                texto = await ivibet_peixe.abrir_tip(cliente, m)
            except Exception as ex:
                log.error(f"Ivibet Caçador msg {m.id}: não abri a tip ({type(ex).__name__}: {ex})")
                return
            if texto:
                await laco.run_in_executor(_exec_tips, ivibet_peixe.guardar_post, ev.chat_id, m.id, texto, m.date)
                await laco.run_in_executor(_exec_tips, ivibet_peixe.checar, ev.chat_id, m.id, texto, m.date)
        cliente.add_event_handler(tratar_cacador_ivibet, events.NewMessage(chats=chats_cacador))
    except Exception as ex:
        log.error(f"Ivibet x Caçador: não liguei ({type(ex).__name__}: {ex})")
    # 09/12: posts dos últimos 2 dias dos canais do Peixe/Caçador (para o "Abrir a tip" das apostas de print)
    try:
        import ivibet_peixe
        desde = datetime.now(timezone.utc) - timedelta(days=2)
        for c in list(ivibet_peixe.CANAIS) + list(ivibet_peixe.CACADOR):
            try:  # 19/12: um canal sem acesso não para os outros
                ent = await cliente.get_entity(c)
            except Exception as ex:
                log.error(f"Peixe/Caçador: sem acesso ao canal {c} ({type(ex).__name__})")
                continue
            async for m in cliente.iter_messages(ent, limit=400):
                if m.date < desde:
                    break
                if m.message:
                    await laco.run_in_executor(_exec_tips, ivibet_peixe.guardar_post, c, m.id, ivibet_peixe.com_link(m), m.date,
                                               _REF_POST[0](c, m)
                                               if _REF_POST[0] else None)
                # 23/12: Caçador das últimas 8h sem o texto do ABRIR TIP (o robô de apostas precisa do link da casa) -> reabre
                if c in ivibet_peixe.CACADOR and m.date > datetime.now(timezone.utc) - timedelta(hours=8) and m.message \
                        and re.search(r"coco\s*bet|bota\s*ficha|my\s*stake|1\s*win", m.message, re.I):
                    try:
                        ps = json.loads(Path(ivibet_peixe._POSTS).read_text(encoding="utf-8"))
                        if "http" not in (ps.get(f"{c}:{m.id}") or {}).get("texto", ""):
                            texto = await ivibet_peixe.abrir_tip(cliente, m)
                            if texto:
                                await laco.run_in_executor(_exec_tips, ivibet_peixe.guardar_post, c, m.id, texto, m.date)
                                log.info(f"Caçador msg {m.id}: reabri o ABRIR TIP")
                    except Exception as ex:
                        log.error(f"Caçador msg {m.id}: não reabri a tip ({type(ex).__name__}: {ex})")
    except Exception as ex:
        log.error(f"Peixe/Caçador: não li os posts antigos ({type(ex).__name__}: {ex})")
    # 09/12 (dono): "edita o aviso quando a odd cair" -> vigia das odds dos avisos Ivibet (grupo e Track)
    try:
        import ivibet
        ivibet.ligar_vigia()
    except Exception as ex:
        log.error(f"Ivibet vigia: não liguei ({type(ex).__name__}: {ex})")
    log.info("Cúpula: escutando as tips em tempo real + conferindo o grupo a cada 2 s")
    # ...então confere o grupo a cada 2 s: pega o que chegou e também o que estava atrasado (até JANELA_MIN)
    volta = 0
    while cliente.is_connected():
        volta += 1
        if volta % 150 == 0:  # ~5 min
            try:
                await atualizar_topicos()
            except Exception as ex:
                log.error(f"Cúpula: lista de tópicos falhou ({ex})")
        # ~4 s: 👾 pela conta nas tips (de outro bot, ex.: 2%) que o usuário já leu. Era 1x por minuto: o usuário abria o
        # tópico, não via nada e a marca só aparecia depois que ele saía (16/11). Sem pendência não consulta nada.
        if volta % 2 == 1:
            try:
                await reacoes_pendentes(cliente)
            except Exception as ex:
                log.error(f"Cúpula: reações pendentes falharam ({ex})")
        if volta % 30 == 15:  # ~1 min (era 2 min; 20/11, vigia do Victor): canal de lesões da NBA
            try:
                await ler_canal_lesoes()
            except Exception as ex:
                log.error(f"Lesões: canal falhou ({ex})")
        if volta % 5 == 3:  # ~10 s: suas respostas no AUTOMAÇÃO / correções no tópico Resultados
            try:
                await ler_respostas()
            except Exception as ex:
                log.error(f"Privado: respostas falharam ({ex})")
        if volta % 15 == 11:  # ~30 s: vigia das tips travadas
            try:
                await laco.run_in_executor(None, vigiar_tips_travadas)
            except Exception as ex:
                log.error(f"Vigia: {ex}")
        if volta % 15 == 7:  # ~30 s: Águas Profundas (o tempo real perde mensagens de grupo grande)
            try:
                await conferir_aguas()
            except Exception as ex:
                log.error(f"Águas: conferência falhou ({ex})")
        if volta % 30 == 20:  # ~1 min: 👍/👎 nas tips (mais 👎 depois de 5 min = sai do painel)
            try:
                await checar_votos()
            except Exception as ex:
                log.error(f"Cúpula: votos falharam ({ex})")
        if volta % 5 == 3:  # ~10 s: time da tripla HT abriu 1 x 0 no 1º tempo -> responde a tip (Over 1.5 HT @2+)
            try:
                import ht_relatorio
                await laco.run_in_executor(None, ht_relatorio.vigiar_gols)
                # depois do aviso de gol: Over 1.5 HT da Pinnacle chegou a @1.90 -> responde a tip de novo (30/11)
                await laco.run_in_executor(None, ht_relatorio.vigiar_odd_ht)
            except Exception as ex:
                log.error(f"Vigia HT: {ex}")
        if volta % 30 == 25:  # ~1 min: relatório do Método HT quando fecha um horário (privado, para repassar no WhatsApp)
            try:
                import ht_relatorio
                await laco.run_in_executor(None, ht_relatorio.verificar)
            except Exception as ex:
                log.error(f"Método HT: relatório falhou ({ex})")
        if volta % 30 == 10:  # ~1 min: EV+ na Golazo x fair da Pinnacle (30/11) — em paralelo, a volta leva ~20 s
            try:
                import golazo_ev
                threading.Thread(target=golazo_ev.varrer, daemon=True).start()
            except Exception as ex:
                log.error(f"Golazo EV: {ex}")
        if volta % 30 == 5:  # ~1 min: planilha Win To Nil 1º tempo (monta às 21h; fair atual 25 min antes de cada jogo)
            try:
                import winnil
                await laco.run_in_executor(None, winnil.ciclo)
            except Exception as ex:
                log.error(f"Win To Nil: {ex}")
        if volta % 300 == 120:  # ~10 min: pendências (⏳) e o backup diário
            try:
                await laco.run_in_executor(None, privado.pendencias)
                await laco.run_in_executor(None, privado.backup_diario)
            except Exception as ex:
                log.error(f"Privado: pendências/backup falharam ({ex})")
        if volta % 450 == 30:  # ~15 min (a 1ª logo depois de ligar: pega o que chegou com o servidor fora)
            try:
                await varrer()
            except Exception as ex:
                log.error(f"Cúpula: varredura falhou ({ex})")
        try:
            menor = min(v for v in piso.values() if v is not None)
            async for m in cliente.iter_messages(grupo, limit=25, min_id=menor):
                if m.id not in vistos and TOPICOS.get(_topico(m)):
                    _tarefa(tratar(m))
        except Exception as ex:
            log.error(f"Cúpula: conferência falhou ({ex})")
            await asyncio.sleep(10)
        await asyncio.sleep(2)


def escutar():
    """Fica conectado no grupo para sempre (roda numa thread do bot). Se cair, reconecta."""
    while True:
        try:
            asyncio.run(_escutar_async())
        except Exception as ex:
            log.error(f"Cúpula: conexão caiu ({ex}); reconectando em 15 s")
        time.sleep(15)


def rever():
    """Chamado pelo bot a cada minuto: tips cujo mercado estava fechado são conferidas de novo a cada 5 min
    (até 3 h depois da tip)."""
    try:  # 16/12: aposta automática tenta de novo o que pode ter mudado (odd baixa, sem oferta, sem valor)
        __import__("aposta_auto").retentar()
    except Exception as ex:
        log.error(f"Aposta auto: nova tentativa falhou ({ex})")
    agora = datetime.now()
    for oid, o in list(_ler()["ofertas"].items()):
        if o.get("status") != "aguardando":
            continue
        if agora - datetime.fromisoformat(o["criada"]) > timedelta(hours=3):
            _atualizar_oferta(oid, status="nao_abriu")
            continue
        if agora - datetime.fromisoformat(o.get("conferida") or o["criada"]) < timedelta(minutes=5):
            continue
        try:
            _oferecer(o["tipster"], o["msg_tip"], "", o["tip"], oid=oid)
        except Exception as ex:
            log.error(f"Cúpula aguardando {oid}: ERRO -> {ex}")


# ---------- apostar (quando você aperta ✅) ----------

def _odd_agora(o):
    d = _detalhe(o["mercado"]["evento"])
    chave = o["mercado"]["marketUrl"].split("/")[0]
    for s in (d.get("markets", {}).get(chave) or {}).get("submarkets", {}).values():
        for sel in s.get("selections", []):
            if sel["marketUrl"] == o["mercado"]["marketUrl"]:
                return (float(sel["price"]) if sel.get("status") == "SELECTION_ENABLED" and sel.get("price") else None), d
    return None, d


def apostar(oid):
    """Faz a aposta da oferta (só se a odd ainda estiver >= mínimo e o jogo não começou). Devolve o texto do resultado."""
    if not APOSTA_PELO_BOT:  # botões de ofertas antigas: a aposta agora é manual
        return "🖐️ A aposta pelo bot está desligada: aposte manualmente na Cloudbet."
    with _trava:
        o = _ler()["ofertas"].get(oid)
        if not o:
            return "Oferta não encontrada."
        if o.get("status") != "pendente":
            return f"Essa oferta já foi tratada ({o.get('status')})."
        o["status"] = "apostando"
        e = _ler()
        e["ofertas"][oid] = o
        _gravar(e)
    try:
        inicio = datetime.fromisoformat(o["mercado"]["inicio"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) >= inicio:
            _atualizar_oferta(oid, status="expirada")
            return "⏰ O jogo já começou: não apostei."
        odd, _ = _odd_agora(o)
        if not odd:
            _atualizar_oferta(oid, status="pendente")
            return "🔒 Mercado fechado na Cloudbet agora. Tente de novo daqui a pouco."
        # valor recalculado com a odd de AGORA (calculadora do Lucxs) e a cotação de AGORA (R$ -> USDT)
        o["valor"], o["valor_brl"] = _valor_certo(o["tip"], odd), _valor_brl(o["tip"], odd)
        _atualizar_oferta(oid, valor=o["valor"], valor_brl=o["valor_brl"])
        if motivo := conferir(o, odd):  # tudo de novo, com a odd de AGORA
            _atualizar_oferta(oid, status="pendente", odd_atual=odd)
            return f"📉 Não apostei: {motivo}."
        disponivel = cb.disponivel()
        if disponivel < o["valor"]:
            _atualizar_oferta(oid, status="pendente")
            return f"💸 Não apostei: saldo da Cloudbet em {cb.MOEDA} ${disponivel:.2f} é menor que ${o['valor']:.2f}."
        if o.get("parcial"):  # a Cloudbet recusou pelo limite e você apertou "apostar o máximo aceito": nova referência
            o["referencia"] = str(uuid.uuid4())
            _atualizar_oferta(oid, referencia=o["referencia"])
        corpo = {"referenceId": o["referencia"], "currency": cb.MOEDA, "stake": f"{o['valor']:.6f}",
                 "acceptPartialStake": bool(o.get("parcial")), "priceChange": {"value": "BETTER"},
                 "selection": {"eventId": str(o["mercado"]["evento"]), "marketUrl": o["mercado"]["marketUrl"],
                               "price": str(odd)}}
        r = requests.post(cb.API + "/v4/bets/place/straight", headers={"X-API-Key": cb._chave()}, json=corpo, timeout=20, **cb.proxy())
        resp = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        estado, bet_id = resp.get("state"), resp.get("betId")
        for _ in range(8):  # "PENDING_ACCEPTANCE": a casa ainda está processando
            if estado != "PENDING_ACCEPTANCE":
                break
            time.sleep(2)
            itens = cb._get("/v4/bets", {"referenceIds": o["referencia"]}).get("items", [])
            if itens:
                estado, bet_id, resp = itens[0].get("state"), itens[0].get("betId"), itens[0]
        if estado == "ACCEPTED":
            # confere o que a Cloudbet registrou de fato (valor e odd)
            itens = cb._get("/v4/bets", {"referenceIds": o["referencia"]}).get("items", []) or [resp]
            stake_casa, preco = float(itens[0].get("stake") or 0), float(itens[0].get("price") or 0)
            _atualizar_oferta(oid, status="apostada", bet_id=bet_id, odd_final=preco, stake_final=stake_casa,
                              apostada_em=datetime.now().isoformat(timespec="seconds"))
            alerta = ""
            if o.get("parcial") and stake_casa < o["valor"] - 0.00001 and preco >= odd - 1e-9:
                alerta = f"\nℹ️ A Cloudbet aceitou só ${stake_casa:.2f} (o máximo dela para você nessa aposta; pedido ${o['valor']:.2f})"
            elif abs(stake_casa - o["valor"]) > 0.00001 or preco < odd - 1e-9:
                alerta = f"\n🚨 CONFIRA: a Cloudbet registrou ${stake_casa:.2f} @{preco:g} (pedido ${o['valor']:.2f} @{odd:g})"
                log.error(f"Cúpula: aposta {bet_id} diferente do pedido: {alerta}")
            brl = stake_casa * reais_por_usdc()
            return f"✅ Apostado: R${brl:.2f} (${stake_casa:.2f}) @{preco:g} → retorno R${brl * preco:.2f}{alerta}"
        motivo = resp.get("rejectionCode") or resp.get("error") or f"HTTP {r.status_code}"
        if motivo == "STAKE_ABOVE_MAX" and not o.get("parcial"):
            # a Cloudbet tem um limite (da sua conta) menor que o valor: deixa o botão para apostar o máximo que ela aceitar
            _atualizar_oferta(oid, status="pendente", parcial=True, motivo=motivo)
            return ("⚠️ A Cloudbet limita o valor nessa aposta (menos que $" + f"{o['valor']:.2f}). "
                    "Aperte <b>Apostar o máximo aceito</b> para apostar até o limite dela, na mesma odd ou melhor.")
        _atualizar_oferta(oid, status="pendente" if estado == "PENDING_ACCEPTANCE" else "recusada", motivo=motivo)
        if estado == "PENDING_ACCEPTANCE":
            return "⏳ A Cloudbet ainda está processando. Confira em Minhas apostas."
        return f"❌ A Cloudbet recusou: {motivo}"
    except Exception as ex:
        _atualizar_oferta(oid, status="pendente")
        return f"⚠️ Erro ao apostar: {ex}"


def pular(oid):
    o = oferta(oid)
    if not o or o.get("status") != "pendente":
        return "Essa oferta já foi tratada."
    _atualizar_oferta(oid, status="pulada")
    return "❌ Pulada."


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    if "--teste" in sys.argv:  # só mostra o que acharia para as últimas tips (não manda nada)
        amostras = json.loads(Path(os.environ["TEMP"], "cupula_amostras.json").read_text(encoding="utf-8"))
        for topico, msgs in amostras.items():
            nome = TOPICOS[int(topico)]
            for m in msgs:
                tip = LEITORES.get(nome, lambda t: None)(m["texto"])
                if tip:
                    print(nome, "|", tip["jogador"], tip["mercado"], tip["lado"], tip["linha"], tip["unidades"], "u")
                    print("   ->", achar(tip))
    else:
        escutar()


# ---------- link do jogo nas tips do SolciaNBA (pedido 14/11: ele nunca manda o link) ----------
LINK_TOPICOS = {"SolciaNBA"}  # tópicos em que o bot responde a tip com o link do jogo na casa da tip
_ARQ_LINKS = PASTA / "cupula_links.json"  # tips já respondidas com o link (não repete depois de reiniciar)
_links_trava = threading.Lock()


def _links_feitos():
    try:
        return set(json.loads(_ARQ_LINKS.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _palavras_time(nome):
    t = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z]{3,}", t)) - {"the"}


def _link_kalshi(times, inicio_utc):
    """Jogo da NBA na Kalshi (série KXNBAGAME): título "Denver vs New Orleans", subtítulo "DEN vs NOP (Nov 14)"."""
    dia = (inicio_utc - timedelta(hours=5)).strftime("%y%b%d").upper()  # data do jogo nos EUA (ET): 26NOV14
    cursor, achados = "", []
    for _ in range(5):
        r = requests.get("https://api.elections.kalshi.com/trade-api/v2/events",
                         params={"series_ticker": "KXNBAGAME", "status": "open", "limit": 200, "cursor": cursor},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=20).json()
        for ev in r.get("events") or []:
            if f"-{dia}" not in ev["event_ticker"]:
                continue
            alvo = _palavras_time(f"{ev.get('title')} {ev.get('sub_title')}")
            if all(_palavras_time(t) & alvo for t in times):
                achados.append(ev["event_ticker"])
        cursor = r.get("cursor")
        if not cursor:
            break
    if len(achados) == 1:
        return f"https://kalshi.com/markets/kxnbagame/professional-basketball-game/{achados[0].lower()}"
    return None


def _link_polymarket(times, inicio_utc):
    """Jogo da NBA na Polymarket: evento "nba-bkn-mem-2026-11-14" (busca pública pelos apelidos dos times)."""
    dia = (inicio_utc - timedelta(hours=5)).strftime("%Y-%m-%d")
    apelidos = [(t or "").split()[-1] for t in times]
    r = requests.get("https://gamma-api.polymarket.com/public-search", params={"q": " ".join(apelidos)},
                     headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}, timeout=20).json()
    achados = [e["slug"] for e in r.get("events") or []
               if e.get("slug", "").startswith("nba-") and e["slug"].endswith(dia)
               and all(_norm(a) in _norm(e.get("title") or "") for a in apelidos)]
    return f"https://polymarket.com/event/{achados[0]}" if len(set(achados)) == 1 else None


STAKE_LIGAS = {"basketball/nba": "basketball/usa/nba", "hockey/nhl": "ice-hockey/usa/nhl", "football/nfl": "american-football/usa/nfl"}


def _link_stake(t):
    """Link do jogo na Stake SEM acessar a Stake (ela bloqueia o servidor), pelo jeito que ela monta o endereço:
    ".../nba/<início do jogo em ms>-<time da casa>-<visitante>" (16/11: conferido com 46 links do Lucxs, 44 iguais; os 2
    diferentes eram jogo com horário 30 min diferente na ESPN). Só NBA/NHL/NFL, com o jogo ligado na ESPN."""
    import resultados
    espn = (t.get("vinculo") or {}).get("espn")
    if not espn or espn[0] not in STAKE_LIGAS:
        return None
    s = resultados._get(f"https://site.api.espn.com/apis/site/v2/sports/{espn[0]}/summary", {"event": espn[1]}, validade=3600)
    comp = s["header"]["competitions"][0]
    nome = lambda lado: next(c for c in comp["competitors"] if c["homeAway"] == lado)["team"]["displayName"]
    slug = lambda n: re.sub(r"[^a-z0-9]+", "-", resultados._norm(n).replace(".", "")).strip("-")
    ms = int(datetime.fromisoformat(comp["date"].replace("Z", "+00:00")).timestamp() * 1000)
    return f"https://stake.com/pt/sports/{STAKE_LIGAS[espn[0]]}/{ms}-{slug(nome('home'))}-{slug(nome('away'))}"


def _link_cloudbet(tipster, chave_msg):
    tip = _tip_da_planilha(tipster, chave_msg)
    if not tip:
        return None
    mercado, _ = achar(tip)
    return (mercado or {}).get("link")


def _responder_link(tipster, msg_id):
    """Espera a tip ser registrada e ligada ao jogo (até 10 min) e responde no tópico com o link do jogo na casa."""
    import resultados
    base = str(msg_id).split("#")[0]
    with _links_trava:
        if base in _links_feitos():
            return
    for _ in range(30):
        tips = {k: t for k, t in resultados._ler()["tips"].items()
                if t.get("tipster") == tipster and str(t.get("msg_id")).split("#")[0] == base}
        prontas = [t for t in tips.values() if (t.get("vinculo") or {}).get("inicio")]
        if tips and len(prontas) == len(tips):
            break
        time.sleep(20)
    else:
        if not tips:
            return
    links = []
    for chave, t in tips.items():
        casa, v = t.get("casa"), t.get("vinculo") or {}
        times = v.get("_cheios") or v.get("_times") or t.get("times") or []
        try:
            inicio = datetime.fromisoformat(v["inicio"]).astimezone(timezone.utc) if v.get("inicio") else \
                datetime.fromisoformat(t["recebida"]).astimezone(timezone.utc)
            if casa == "Cloudbet":
                link = _link_cloudbet(tipster, chave.split(":", 1)[1])
            elif casa == "Kalshi" and len(times) == 2:
                link = _link_kalshi(times, inicio)
            elif casa == "Polymarket" and len(times) == 2:
                link = _link_polymarket(times, inicio)
            elif casa == "Stake" and t.get("tipo") != "combo":  # pedido 16/11
                link = _link_stake(t)
            else:
                link = None
        except Exception as ex:
            log.error(f"Cúpula: link {chave} ({casa}) -> {ex}")
            link = None
        if link and (casa, link) not in links:
            links.append((casa, link))
        elif casa in ("Cloudbet", "Kalshi", "Polymarket", "Stake") and not link:
            log.info(f"Cúpula: link {chave}: não achei o jogo na {casa} (times {times})")
    if not links:
        return
    texto = "\n".join(f'🔗 <a href="{u}">Jogo na {c}</a>' for c, u in links)
    if responder_no_grupo(int(base), texto):
        with _links_trava:
            feitos = _links_feitos()
            feitos.add(base)
            _ARQ_LINKS.write_text(json.dumps(sorted(feitos)[-500:]), encoding="utf-8")
        log.info(f"Cúpula: link respondido em {tipster} msg {base}: {links}")


_links_andando = set()


def responder_link_depois(tipster, msg_id):
    base = str(msg_id).split("#")[0]
    with _links_trava:
        if tipster not in LINK_TOPICOS or base in _links_andando:
            return  # já procurando o link dessa tip (tempo real + varredura): não responde 2 vezes
        _links_andando.add(base)

    def rodar():
        try:
            _responder_link(tipster, msg_id)
        finally:
            with _links_trava:
                _links_andando.discard(base)
    threading.Thread(target=rodar, daemon=True).start()
