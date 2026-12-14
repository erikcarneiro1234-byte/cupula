"""Raio-x diário (14/12/2026, dono: "faz o raio-x diário").

Uma mensagem por dia no privado AUTOMAÇÃO, às 9h (Brasília), com o que precisa de atenção — em vez de o dono descobrir
os problemas sozinho. Tudo certo = uma linha só. Só LÊ (tips, Track, logs, systemd); não muda nada.
"""
import json
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cupula

BRT = timezone(timedelta(hours=-3))
HORA = 9
ESTADO = cupula.PASTA / "raiox_estado.json"
LOG = cupula.PASTA / "cupula_servidor.log"
SERVICOS = ("cupula", "cupula-track", "cupula-oddscup", "caddy")
# fontes que, fora do ar, deixam algo sem liquidar/sem justa: (nome, regex na linha do log)
FONTES = (("Pinnacle", r"Pinnacle .*(?:503|falhou|HTTP Error)"), ("ESPN", r"espn\.com respondeu 4\d\d"),
          ("Flashscore", r"[Ff]lashscore.*(?:falhou|HTTP Error|403|503)"), ("365scores", r"365.*(?:falhou|HTTP Error|403|503)"),
          ("Telegram", r"Telegram.*(?:falhou|erro|Timeout)"), ("Claude", r"(?:Claude|API).*(?:sem crédito|limite|recusada)"))
_trava = threading.Lock()


def _dt(x):
    if not x:
        return None
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=BRT)


def _e(x):
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _nao_lidas(agora):
    import privado
    import resultados as R
    tips = R._ler()["tips"]
    out = []
    for it in privado._ler()["msgs"].values():
        if it.get("tipo") != "nao_entendi" or it.get("ignorada") or not it.get("recebida"):
            continue
        if (_dt(it["recebida"]) or agora) < agora - timedelta(hours=24):
            continue
        base = f"{it.get('tipster')}:{it.get('msg_id')}"
        if base in tips or any(k.startswith(base + "#") for k in tips):
            continue
        out.append(f"{it.get('tipster')} {it.get('msg_id')} ({((it.get('auto') or {}).get('motivo') or 'não entendida')[:70]})")
    return out


def _tips_presas(agora):
    import resultados as R
    out = []
    for k, t in R._ler()["tips"].items():
        if t.get("status") != "aberta":
            continue
        ini = _dt((t.get("vinculo") or {}).get("inicio") or t.get("inicio"))
        if ini and agora - timedelta(days=7) < ini < agora - timedelta(hours=12):  # só a última semana (o resto é histórico)
            out.append(f"{k} · {R.descricao(t)[:60]}")
    return out


def _apostas_presas(agora):
    import resultados as R
    import track as T
    out = []
    for i, b in T._ler()["apostas"].items():
        if b.get("status") != "pendente":
            continue
        ini = _dt(b.get("inicio"))
        cri = _dt(b.get("criada")) or agora
        if cri < agora - timedelta(days=7):
            continue  # só a última semana (o resto é histórico)
        velha = ini < agora - timedelta(hours=12) if ini else cri < agora - timedelta(hours=48)
        if velha:
            desc = R.descricao(b["leitura"]) if b.get("leitura") else (b.get("aposta") or b.get("descricao") or "")
            out.append(f"#{i} · {_e(str(desc)[:55])}")
    return out


def _servicos(agora):
    out = []
    for s in SERVICOS:
        try:
            p = subprocess.run(["systemctl", "show", s, "-p", "ActiveState", "-p", "NRestarts", "-p", "ActiveEnterTimestamp"],
                               capture_output=True, text=True, timeout=10).stdout
        except Exception:
            continue
        v = dict(x.split("=", 1) for x in p.splitlines() if "=" in x)
        if v.get("ActiveState") != "active":
            out.append(f"🔴 {s} está {v.get('ActiveState')}")
        elif int(v.get("NRestarts") or 0) > 0:
            out.append(f"🟠 {s} caiu e voltou sozinho {v['NRestarts']}x desde a última atualização")
    return out


def _fontes(agora):
    """Erros por fonte nas últimas 24 h (lê só o fim do log)."""
    corte = (agora - timedelta(hours=24)).astimezone(BRT).strftime("%Y-%m-%d %H:%M")
    cont = {n: 0 for n, _ in FONTES}
    ultimo = {}
    try:
        with open(LOG, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 60_000_000))
            for linha in f:
                linha = linha.decode("utf-8", "ignore")
                if linha[:16] < corte:
                    continue
                for n, rx in FONTES:
                    if re.search(rx, linha):
                        cont[n] += 1
                        ultimo[n] = linha[11:16]
    except OSError:
        return []
    return [f"{n}: {c} erros (último {ultimo[n]})" for n, c in cont.items() if c >= 20]


def _token():
    try:
        import autotracker
        v = autotracker.validade_token()
    except Exception:
        return "🔴 token do AutoTracker: não consegui ler"
    if not v:
        return "🔴 token do AutoTracker: sem token"
    h = (v - datetime.now(timezone.utc)).total_seconds() / 3600
    if h <= 0:
        return "🔴 token do AutoTracker VENCIDO: superodds da 99play paradas"
    if h < 12:
        return f"🟠 token do AutoTracker vence às {v.astimezone(BRT):%H:%M}"
    return None


def _divergencias(agora):
    arq = cupula.PASTA / "track_print_divergencias.json"
    try:
        lista = json.loads(arq.read_text(encoding="utf-8"))
    except Exception:
        return 0
    return sum(1 for x in lista if (_dt(x.get("quando")) or agora) >= agora - timedelta(hours=24))


def montar():
    agora = datetime.now(timezone.utc)
    alertas = []  # (título, [itens])

    def bloco(titulo, itens, mostrar=5):
        if itens:
            linhas = "\n".join(f"  • {x}" for x in itens[:mostrar]) + (f"\n  • … e mais {len(itens) - mostrar}" if len(itens) > mostrar else "")
            alertas.append(f"{titulo} ({len(itens)})\n{linhas}")

    for nome, f in (("_nao_lidas", lambda: bloco("📝 Tips não lidas nas últimas 24 h", [_e(x) for x in _nao_lidas(agora)])),
                    ("_tips_presas", lambda: bloco("⏳ Tips sem resultado 12 h depois do jogo", [_e(x) for x in _tips_presas(agora)])),
                    ("_apostas_presas", lambda: bloco("⏳ Apostas do Track pendentes depois do jogo", _apostas_presas(agora))),
                    ("_servicos", lambda: alertas.extend(_servicos(agora))),
                    ("_fontes", lambda: bloco("🌐 Fontes com muitos erros (24 h)", _fontes(agora), 6))):
        try:
            f()
        except Exception as ex:
            alertas.append(f"⚠️ não consegui conferir {nome.strip('_').replace('_', ' ')} ({type(ex).__name__})")
    if t := _token():
        alertas.append(t)
    livre = shutil.disk_usage(str(cupula.PASTA)).free / 1e9
    if livre < 5:
        alertas.append(f"💾 pouco espaço no servidor: {livre:.1f} GB livres")
    extra = []
    if n := _divergencias(agora):
        extra.append(f"🔍 conferência dupla dos prints corrigiu {n} leitura{'s' if n > 1 else ''}")
    data = agora.astimezone(BRT)
    if not alertas:
        return f"🩺 <b>Raio-x {data:%d/%m}</b>: tudo verde ✅" + ("".join(f"\n{x}" for x in extra))
    return (f"🩺 <b>Raio-x {data:%d/%m}</b> · {len(alertas)} ponto{'s' if len(alertas) > 1 else ''} de atenção\n\n"
            + "\n\n".join(alertas) + ("\n\n" + "\n".join(extra) if extra else ""))


def _ja_mandou(dia):
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8")).get("dia") == dia
    except Exception:
        return False


def vigiar():
    time.sleep(120)
    while True:
        try:
            agora = datetime.now(BRT)
            dia = agora.date().isoformat()
            if agora.hour >= HORA and not _ja_mandou(dia):
                with _trava:
                    ESTADO.write_text(json.dumps({"dia": dia}), encoding="utf-8")  # antes de mandar: nunca 2x no dia
                    import privado
                    privado.enviar(montar(), silencioso=True)
                    cupula.log.info("Raio-x diário enviado")
        except Exception as ex:
            cupula.log.error(f"Raio-x: falhou ({type(ex).__name__}: {ex})")
        time.sleep(300)


if __name__ == "__main__":  # teste: só mostra o texto, não manda
    print(montar())
