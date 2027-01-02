"""01/01/2027 (Victor: "se o cara quer dormir e desligar por segurança, dps ele acorda e vê"): tips que chegaram com o robô pausado.
Enquanto está pausado, o robo_cli guarda cada tip aqui (tabela perdidas). Quando o cliente volta, ele separa as que ainda dá para pegar (jogo
que não começou, dentro das regras dele) e manda a lista no bot com os botões; só aposta depois do toque. No painel (aba Valores) o cliente
escolhe: perguntar (padrão), pegar sozinho ou não pegar, e quanto a odd pode ter caído. Só contas e banco, sem rede.

perdidas.estado: espera (pausado) -> perguntou (lista mandada, com o nº do lote) -> ir (o cliente tocou em Pegar) -> feito | nao | fora"""
import json
import re
import time
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
MODOS = ("perguntar", "sozinho", "nao")
QUEDA = 5.0         # % que a odd pode ter caído (o cliente muda). Só aperta a regra de sempre: nunca abaixo da justa; sem justa, 2%
QUEDA_MAX = 20.0
JANELA_H = 12       # tip mais velha que isso não volta
ANTES = 180         # s: jogo que começa em menos de 3 min já não dá tempo
TETO_U = 10         # unidades numa varredura só
VALE_OK = 3600      # s: o "Pegar" do cliente vale por 1 h (robô parado no meio não aposta muito depois)


def modo(cf):
    return cf.get("perdidas") if cf.get("perdidas") in MODOS else "perguntar"


def queda(cf):
    try:
        return max(0.0, min(QUEDA_MAX, float(cf.get("perdidas_queda", QUEDA))))
    except (TypeError, ValueError):
        return QUEDA


def criar(c):
    c.execute("create table if not exists perdidas(aid integer primary key, cliente integer, quando real, dados text, estado text, lote integer, ok real)")


def guardar(c, aid, cid, dados, quando=None):
    c.execute("insert or ignore into perdidas(aid, cliente, quando, dados, estado) values(?,?,?,?,'espera')",
              (aid, cid, quando or time.time(), json.dumps(dados, ensure_ascii=False)))


def hora_do_post(texto, agora=None):
    """📆 do post ("30/12/2026 15h30", "01/01 às 20:30", hora de Brasília) -> segundos, ou None. Múltipla: o jogo que começa primeiro.
    Um 📆 sem hora = não sei (None), mesmo que os outros tenham."""
    agora, hs = agora or time.time(), []
    for l in re.findall(r"(?m)^[^\w\n]*📆[^\n]*$", str(texto or "")):
        ds = list(re.finditer(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?\b", l))   # ("28/12/2026 15h00 / 28/12/2026 17h45": uma por jogo)
        if not ds:
            return None
        for n, d in enumerate(ds):
            h = re.search(r"\b(\d{1,2})\s*(?:h|:)\s*(\d{2})?(?!\d)", l[d.end():ds[n + 1].start() if n + 1 < len(ds) else None])
            if not h:
                return None
            ano = int(d.group(3) or 0)
            ano = ano + 2000 if 0 < ano < 100 else ano
            try:
                x = datetime(ano or datetime.fromtimestamp(agora, BRT).year, int(d.group(2)), int(d.group(1)), int(h.group(1)) % 24, int(h.group(2) or 0), tzinfo=BRT)
                if int(h.group(1)) == 24:
                    x += timedelta(days=1)
                if not ano and x.timestamp() < agora - 180 * 86400:   # tip de dezembro para janeiro, sem o ano
                    x = x.replace(year=x.year + 1)
                elif not ano and x.timestamp() > agora + 180 * 86400:
                    x = x.replace(year=x.year - 1)
            except ValueError:
                return None
            hs.append(x.timestamp())
    return min(hs) if hs else None


def porque_nao(quando, ini, agora=None):
    """a hora ainda deixa? -> None ou o motivo."""
    agora = agora or time.time()
    if agora - quando > JANELA_H * 3600:
        return "velha"
    if not ini:
        return "sem_hora"
    return "comecou" if ini < agora + ANTES else None


_FORA = (("comecou", "já começou", "já começaram"), ("sem_hora", "sem a hora do jogo no post", "sem a hora do jogo no post"),
         ("velha", f"com mais de {JANELA_H} h", f"com mais de {JANELA_H} h"), ("casa", "em casa pausada (saldo ou login)", "em casa pausada (saldo ou login)"),
         ("limite", "passaria do seu limite", "passariam do seu limite"), ("teto", f"passaria do total de {TETO_U}u por vez", f"passariam do total de {TETO_U}u por vez"))


def texto_fora(fora):
    ps = [f"{n} {um if n == 1 else mais}" for k, um, mais in _FORA if (n := fora.get(k))]
    return ("Ficaram de fora: " + ", ".join(ps) + ".") if ps else ""


def texto_lista(itens, fora, cf):
    """itens = [{jogo, pick, casa, odd, valor, ini}] -> mensagem do bot (HTML)."""
    import html as H
    f2 = lambda v: f"{float(v):.2f}".replace(".", ",") if v else "—"
    n, tot, sozinho = len(itens), sum(float(i["valor"] or 0) for i in itens), modo(cf) == "sozinho"
    corta = lambda s, m: H.escape(s if len(s) <= m else s[:m - 1] + "…")
    ls = [f"🔎 <b>Enquanto você estava pausado</b>\n{'Chegou 1 tip que ainda não começou' if n == 1 else f'Chegaram {n} tips que ainda não começaram'}: até R$ {f2(tot)} no total.", ""]
    for i in itens[:12]:
        ls.append(f"• {datetime.fromtimestamp(i['ini'], BRT):%d/%m %H:%M} · <b>{corta(i['jogo'], 60)}</b>\n{corta(i['pick'], 90)} · {H.escape(i['casa'])} @{f2(i['odd'])} · R$ {f2(i['valor'])}")
    if n > 12:
        ls.append(f"• e mais {n - 12}")
    q = f"{queda(cf):g}".replace(".", ",")
    ls += ["", (f"Vou conferir a odd de agora em cada uma: se caiu mais de {q}% ou ficou abaixo da justa, não aposto." if queda(cf) else
                "Vou conferir a odd de agora em cada uma: se caiu, não aposto.")]
    if fora_t := texto_fora(fora):
        ls.append(fora_t)
    ls.append("Já pegou alguma na mão? Dê 👍 no post dela para eu não repetir." if sozinho else "Já pegou alguma na mão? Dê 👍 no post dela <b>antes</b> de tocar em Pegar.")
    return "\n".join(ls)


def responder(c, cid, lote, pegar, agora=None):
    """o toque do cliente no bot -> quantas tips mudaram (0 = lista antiga ou já respondida)."""
    return c.execute("update perdidas set estado=?, ok=? where cliente=? and lote=? and estado='perguntou'",
                     ("ir" if pegar else "nao", agora or time.time(), cid, int(lote))).rowcount
