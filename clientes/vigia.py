"""31/12/2026 (Victor: "você não tem um vigia? pra ver o erro, ensinar a corrigir sozinho?"): decide o que fazer com a aposta que
não saiu. Só separa e anota: quem aposta é o robo_cli/apostador. Depois do clique em apostar só repete na Thunderpick e na 1win, uma vez,
e só depois de conferir na conta duas vezes que não entrou (01/01, Victor; robo_cli._conferir_depois).

tipo(res, clicou):
  "duvida"      clicou em apostar e não sabe se entrou -> não repete, não vai para outra casa; "confira na casa"
  "passageiro"  a casa não abriu, não leu odd/saldo, bilhete não montou -> tenta de novo (30 s e 2 min)
  "cliente"     saldo ou login -> espera o cliente resolver (20 min)
  "mercado"     odd caiu, suspenso, linha saiu, limite, filtro -> não é problema
  "defeito"     o resto -> anotado (tabela defeitos + foto) para consertar o código, sempre com o ok do Victor
Relatório (sem nome de cliente): /opt/robo/venv/bin/python /opt/clientes/vigia.py [resolvido N]"""
import re
import sqlite3
import sys
import time
from pathlib import Path

PASTA = Path("/opt/clientes")
FOTOS = PASTA / "vigia_fotos"
ESPERAS = (30, 90)          # 1ª nova tentativa 30 s depois do erro, a 2ª 90 s depois dela (~2 min)
ESPERA_CLIENTE = 20 * 60    # saldo/login: quanto tempo a tip espera o cliente resolver
CAIU = "a página caiu depois de eu clicar em apostar. CONFIRA NA CASA (pode ter entrado)"

_NAO_ENTROU = re.compile(r"n[aã]o entrou", re.I)
_INCERTO = re.compile(r"confira na|pode ter entrado|travou no bilhete|n[aã]o confirmou", re.I)
_CLIENTE = re.compile(r"💸|n[aã]o est[aá] logad|deslogad|saldo insuficiente", re.I)
# precisa da pessoa ou da casa: repetir sozinho não adianta (e verificação de segurança o robô não tenta passar)
_PARADO = re.compile(r"🛡️|verifica[çc][aã]o|confirma[çc][aã]o de idade|proxy pr[óo]prio|conectada no painel|bloque", re.I)
_MERCADO = re.compile(r"abaixo d|acima da sua|odd (?:mudou|caiu)|suspens|n[aã]o est[aá] mais|saiu da|encerr|esgot|fechou|limit|🚫|"
                      r"j[aá] tem essa aposta|a superodd est[aá] @|super odd n[aã]o encontrada|n[aã]o achei a se[çc][aã]o", re.I)
_PASSAGEIRO = re.compile(r"^erro abrindo a casa|n[aã]o li o saldo|n[aã]o consegui ler o saldo|n[aã]o li a odd (?:do|no|total)|bilhete n[aã]o abriu|"
                         r"n[aã]o deixou p[oô]r|n[aã]o consegui (?:escrever o valor|p[oô]r no bilhete|ler os mercados|ler o 'Ganhos)|bilhete tinha sele[çc][oõ]es antigas|"
                         r"cupom tinha sele[çc][oõ]es antigas|(?:bilhete|cupom) ficou com|n[aã]o abriu (?:os mercados|a lista)|n[aã]o achei o campo d|"
                         r"n[aã]o consegui conferir na tela|n[aã]o achei o bot[aã]o dessa linha|cupom n[aã]o apareceu|n[aã]o deixou confirmar a nova|"
                         r"abriu sem mercados|janela de conex[aã]o|sem a cota[çc][aã]o do d[óo]lar|ficou desligado por 25 s", re.I)


def limpo(res):
    """tira a nota do começo ("ℹ️ ... · ") e o ❌."""
    return re.sub(r"^(?:ℹ️ .*? · )?\s*(?:❌\s*)?", "", str(res or ""))


def duvidosa(msg):
    """a aposta pode ter entrado? (a mesma regra que já impedia a ALT)"""
    return bool(_INCERTO.search(msg or "")) and not _NAO_ENTROU.search(msg or "")


def tipo(res, clicou=False):
    r = limpo(res)
    if duvidosa(r):
        return "duvida"
    if _PARADO.search(r):
        return "defeito"
    if _CLIENTE.search(r):
        return "cliente"
    if _MERCADO.search(r) and not r.startswith("erro abrindo"):
        return "mercado"
    if _PASSAGEIRO.search(r) and not clicou:
        return "passageiro"
    return "defeito"


def espera(res, clicou, tentativas):
    """segundos até a próxima tentativa, ou None. Depois do clique em apostar: sempre None."""
    if clicou or tipo(res, clicou) != "passageiro" or tentativas >= len(ESPERAS):
        return None
    return ESPERAS[tentativas]


def chave(casa, res):
    """o mesmo defeito com outro jogo/valor/cliente = a mesma chave."""
    r = limpo(res)
    erro = re.search(r"net::\w+|\w+(?:Error|Exception)\b", r) if r.startswith("erro abrindo") else None
    if erro:
        r = "erro abrindo a casa " + erro.group(0)
    r = re.sub(r"\([^)]*\)|'[^']*'|\"[^\"]*\"|\d+(?:[.,]\d+)*|[@$+\-—]", " ", r)
    return str(casa or "?").split("~")[0] + "|" + re.sub(r"\s+", " ", r).strip().lower()[:70]


def criar(c):
    c.execute("""create table if not exists defeitos(id integer primary key, chave text unique, casa text, motivo text, vezes integer,
                 primeira real, ultima real, jogo text, pick text, aposta integer, foto text, resolvido real default 0)""")


def anotar(c, casa, res, jogo="", pick="", aposta=None, foto=None, agora=None):
    """soma +1 no defeito (o exemplo guardado é o último). Aposta que já contou não conta de novo."""
    agora, k = agora or time.time(), chave(casa, res)
    r = c.execute("select aposta from defeitos where chave=?", (k,)).fetchone()
    if r and aposta and r[0] == aposta:
        return k
    c.execute("insert into defeitos(chave, casa, motivo, vezes, primeira, ultima, jogo, pick, aposta, foto) values(?,?,?,1,?,?,?,?,?,?)"
              " on conflict(chave) do update set vezes=vezes+1, ultima=excluded.ultima, motivo=excluded.motivo, jogo=excluded.jogo,"
              " pick=excluded.pick, aposta=excluded.aposta, foto=coalesce(excluded.foto, foto)",
              (k, str(casa or "").split("~")[0], limpo(res)[:400], agora, agora, jogo, pick, aposta, foto))
    return k


def abertos(c, dias=3):
    """defeitos dos últimos dias que não foram resolvidos (ou que voltaram depois de resolvidos)."""
    return c.execute("select id, casa, motivo, vezes, primeira, ultima, jogo, pick, aposta, foto from defeitos"
                     " where ultima > resolvido and ultima > ? order by vezes desc, ultima desc", (time.time() - dias * 86400,)).fetchall()


def faxina_fotos(dias=5, maximo=150):
    try:
        fs = sorted(FOTOS.glob("*.jpg"), key=lambda f: f.stat().st_mtime, reverse=True)
        for i, f in enumerate(fs):
            if i >= maximo or time.time() - f.stat().st_mtime > dias * 86400:
                f.unlink(missing_ok=True)
    except OSError as e:
        print("vigia fotos:", repr(e)[:100], flush=True)


if __name__ == "__main__":
    with sqlite3.connect(PASTA / "clientes.db", timeout=20) as con:
        criar(con)
        if sys.argv[1:2] == ["resolvido"]:
            con.execute("update defeitos set resolvido=? where id=?", (time.time(), int(sys.argv[2])))
        for d in abertos(con):
            h = time.strftime("%d/%m %H:%M", time.gmtime(d[5] - 3 * 3600))
            print(f"#{d[0]} {d[1]} · {d[3]}x · última {h} · aposta {d[8]}\n   {d[2]}\n   ex.: {d[6]} · {d[7]}\n   foto: {d[9] or '-'}")
