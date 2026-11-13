"""
Minha banca (pedido do usuário, 07/11/2026): aba do painel que SÓ o usuário vê (senha no Caddy, /minha-banca/) com o saldo
de cada casa, do banco, depósitos e saques.

- Todas as casas (Cloudbet também: pedido do usuário, 07/11 — ele atualiza à noite ou de manhã) e o banco: o usuário manda no privado do AUTOMAÇÃO (mensagem solta, sem responder nada):
    saldo stake 1500        -> o saldo da Stake agora é R$1.500
    deposito 99play 300     -> saiu R$300 do banco e entrou na 99play
    saque velvet 200        -> saiu R$200 da Velvet e entrou no banco
    banca                   -> resumo de todos os saldos
    desfazer                -> apaga o último lançamento
- Lucro de cada casa = saldo agora - saldo do 1º registro - depósitos + saques (depois do 1º registro).
"""
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BRT = timezone(timedelta(hours=-3))
PASTA = Path(__file__).parent
ARQ = PASTA / "banca.json"
SITE = PASTA / "site" / "minha-banca"
MODELO = PASTA / "banca_modelo.html"
_trava = threading.RLock()

CASAS = ["Cloudbet", "99play", "Stake", "Velvet", "CopaWin", "1win", "Futamina", "Kalshi", "Wallet", "Banco"]  # Wallet = carteira cripto (07/11)
APELIDOS = {"cloudbet": "Cloudbet", "cb": "Cloudbet", "cldbt": "Cloudbet", "99play": "99play", "99": "99play",
            "stake": "Stake", "velvet": "Velvet", "velvetspin": "Velvet", "velvetbet": "Velvet", "copawin": "CopaWin",
            "copa": "CopaWin", "1win": "1win", "wallet": "Wallet", "carteira": "Wallet", "banco": "Banco", "conta": "Banco", "nubank": "Banco",
            "futamina": "Futamina", "kalshi": "Kalshi"}  # Futamina e Kalshi: 13/11
AUTOMATICAS = set()  # (nenhuma: tudo manual, pedido do usuário 07/11)


def _agora():
    return datetime.now(BRT).isoformat(timespec="seconds")


def _ler():
    try:
        return json.loads(ARQ.read_text(encoding="utf-8"))
    except Exception:
        return {"saldos": {}, "inicio": {}, "movs": [], "historico": {}}


def _gravar(d):
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARQ)


def _valor(txt):
    """'1.234,56' / '1234.56' / '1500' / 'R$ 300' -> float."""
    t = re.sub(r"[^\d.,]", "", txt or "")
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1 or re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _casa(nome):
    return APELIDOS.get(re.sub(r"[^\w]", "", (nome or "").lower()))


def _r(v):
    return ("-" if v < 0 else "") + "R$" + f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _definir(d, casa, valor, quando):
    d["saldos"][casa] = {"valor": round(valor, 2), "em": quando}
    d["inicio"].setdefault(casa, {"valor": round(valor, 2), "em": quando})


def comando(texto):
    """Mensagem solta do usuário no AUTOMAÇÃO. Devolve a resposta, ou None se não é comando da banca."""
    t = " ".join((texto or "").split())
    if re.fullmatch(r"(?i)banca|saldos|minha banca", t):
        return resumo()
    if re.fullmatch(r"(?i)desfazer|desfaz", t):
        with _trava:
            d = _ler()
            if not d["movs"]:
                return "Nada para desfazer."
            m = d["movs"].pop()
            for casa, antes in (m.get("antes") or {}).items():
                if antes is None:
                    d["saldos"].pop(casa, None)
                    if (d["inicio"].get(casa) or {}).get("em") == m["em"]:
                        d["inicio"].pop(casa, None)
                else:
                    d["saldos"][casa] = antes
            _gravar(d)
        gerar()
        return f"↩️ Desfeito: {m['texto']}"
    # "deposito stake 300" ou "deposito 300 stake" (07/11: o usuário mandou o valor antes da casa; "99" e "1win" são casas)
    m = re.fullmatch(r"(?i)(saldo|dep[oó]sito|deposito|dep|saque)\s+(.+)", t)
    if not m:
        return _varios_saldos(texto)
    tipo = {"saldo": "saldo", "saque": "saque"}.get(m.group(1).lower(), "deposito")
    partes = [p for p in m.group(2).split() if p.lower() not in ("de", "na", "no", "da", "do", "r$")]
    if len(partes) != 2:
        return None
    a, b = partes
    if _casa(a) or (_valor(b) is not None and _valor(a) is None):
        nome_casa, txt_valor = a, b
    else:
        nome_casa, txt_valor = b, a
    casa, valor = _casa(nome_casa), _valor(txt_valor)
    if not casa:
        return f"😕 Não conheço a casa \"{nome_casa}\". Use: " + ", ".join(c.lower() for c in CASAS) + "."
    if valor is None:
        return "😕 Não entendi o valor."
    if casa == "Banco" and tipo != "saldo":
        return "😕 Depósito/saque é sempre de uma casa (ex.: deposito stake 300). Para o banco, use: saldo banco 1500."
    quando = _agora()
    with _trava:
        d = _ler()
        antes = {}
        if tipo == "saldo":
            antes[casa] = d["saldos"].get(casa)
            _definir(d, casa, valor, quando)
            d["inicio"][casa].setdefault("mov", len(d["movs"]))  # posição deste lançamento
            txt = f"💰 Saldo {casa}: {_r(valor)}"
        else:
            sinal = 1 if tipo == "deposito" else -1
            for c, s in ((casa, sinal), ("Banco", -sinal)):
                antes[c] = d["saldos"].get(c)
                if c in d["saldos"] and c not in AUTOMATICAS:
                    d["saldos"][c] = {"valor": round(d["saldos"][c]["valor"] + s * valor, 2), "em": quando}
            txt = (f"⬆️ Depósito {casa}: {_r(valor)}" if tipo == "deposito" else f"⬇️ Saque {casa}: {_r(valor)}")
        d["movs"].append({"em": quando, "tipo": tipo, "casa": casa, "valor": round(valor, 2), "texto": txt, "antes": antes})
        _gravar(d)
    gerar()
    return txt + "\n\n" + resumo()


def _varios_saldos(texto):
    """Só "casa valor", uma por linha, sem a palavra saldo (08/11: o usuário mandou "stake 1903.32 / cloudbet 6.623 /
    ... / wallet 644" e nada foi lançado). Vale só se TODAS as linhas forem casa + valor; senão não é comando."""
    pares = []
    for linha in (texto or "").splitlines():
        partes = [p for p in linha.split() if p.lower() not in ("de", "na", "no", "da", "do", "r$", "saldo", "-", ":", "=")]
        if not partes:
            continue
        if len(partes) != 2:
            return None
        a, b = (x.strip(":=-") for x in partes)
        casa, valor = (_casa(a), _valor(b)) if _casa(a) else (_casa(b), _valor(a))
        if not casa or valor is None:
            return None
        pares.append((casa, valor))
    if not pares or len({c for c, _ in pares}) != len(pares):
        return None
    quando = _agora()
    with _trava:
        d = _ler()
        for casa, valor in pares:
            antes = {casa: d["saldos"].get(casa)}
            _definir(d, casa, valor, quando)
            d["inicio"][casa].setdefault("mov", len(d["movs"]))
            d["movs"].append({"em": quando, "tipo": "saldo", "casa": casa, "valor": round(valor, 2),
                              "texto": f"💰 Saldo {casa}: {_r(valor)}", "antes": antes})
        _gravar(d)
    gerar()
    return "\n".join(f"💰 Saldo {c}: {_r(v)}" for c, v in pares) + "\n\n" + resumo()


def _calcular(d):
    casas = []
    for casa in CASAS:
        s = d["saldos"].get(casa)
        ini = d["inicio"].get(casa)
        # só o que veio DEPOIS do 1º saldo lançado (pela ordem dos lançamentos)
        depois = [m for i, m in enumerate(d["movs"]) if m["casa"] == casa and ini and i > ini.get("mov", -1)]
        dep = sum(m["valor"] for m in depois if m["tipo"] == "deposito")
        saq = sum(m["valor"] for m in depois if m["tipo"] == "saque")
        lucro = round(s["valor"] - ini["valor"] - dep + saq, 2) if s and ini and casa != "Banco" else None
        casas.append({"casa": casa, "saldo": s["valor"] if s else None, "em": s["em"] if s else None,
                      "inicio": ini, "depositos": round(dep, 2), "saques": round(saq, 2), "lucro": lucro,
                      "automatica": casa in AUTOMATICAS})
    total = round(sum(c["saldo"] or 0 for c in casas), 2)
    lucro = round(sum(c["lucro"] or 0 for c in casas), 2)
    return casas, total, lucro


def resumo():
    with _trava:
        d = _ler()
    casas, total, lucro = _calcular(d)
    linhas = [f"• {c['casa']}: {_r(c['saldo'])}" + (f" ({'+' if c['lucro'] >= 0 else ''}{_r(c['lucro'])})" if c["lucro"] else "")
              for c in casas if c["saldo"] is not None]
    faltam = [c["casa"] for c in casas if c["saldo"] is None]
    return ("🏦 <b>Minha banca</b>\n" + "\n".join(linhas) + f"\n<b>Total: {_r(total)}</b>"
            + (f"\nLucro nas casas: {'+' if lucro >= 0 else ''}{_r(lucro)}" if lucro else "")
            + (f"\n\nSem saldo ainda: {', '.join(faltam)} (mande: saldo {faltam[0].lower()} 1000)" if faltam else ""))


def gerar():
    """Escreve site/minha-banca/ (dados.json + index.html). A pasta é protegida por senha no Caddy."""
    with _trava:
        d = _ler()
        casas, total, lucro = _calcular(d)
        dia = datetime.now(BRT).strftime("%Y-%m-%d")
        d.setdefault("historico", {})[dia] = {"total": total, "casas": {c["casa"]: c["saldo"] for c in casas if c["saldo"] is not None}}
        _gravar(d)
    dados = {"casas": casas, "total": total, "lucro": lucro, "historico": d["historico"],
             "movs": [{k: v for k, v in m.items() if k != "antes"} for m in d["movs"][-200:]][::-1],
             "atualizado": datetime.now(BRT).strftime("%d/%m/%Y %H:%M")}
    SITE.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(dados, ensure_ascii=False)
    for nome, conteudo in (("dados.json", texto),
                           ("index.html", MODELO.read_text(encoding="utf-8").replace("__DADOS__", texto))):
        tmp = SITE / f"{nome}.tmp"
        tmp.write_text(conteudo, encoding="utf-8")
        tmp.replace(SITE / nome)


def vigiar():
    """Regera a página de tempos em tempos (o gráfico guarda o total de cada dia)."""
    while True:
        try:
            gerar()
        except Exception as ex:
            try:
                import resultados
                resultados.log.error(f"banca: {ex}")
            except Exception:
                pass
        time.sleep(1800)
