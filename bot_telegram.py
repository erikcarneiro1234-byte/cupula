"""
Bot do Telegram que fica rodando (sem janela) enquanto o PC está ligado.

- Print do bilhete da Bookmaker  -> lê com o OCR do Windows e registra a aposta (aberta)
- Resposta ao bilhete: green / red / void / apagar  -> resolve ou apaga a aposta
- "abertas"                       -> lista as apostas da Bookmaker em aberto
- Resposta da pergunta de saldo   -> grava o saldo da Bookmaker na planilha

Ligar: dois cliques em "Ligar bot Telegram.vbs" (ou deixar na inicialização do Windows).
"""
import logging
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import requests

import bookmaker as bk

PASTA = Path(__file__).parent
PRINTS = PASTA / "prints_bookmaker"
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(message)s",
    handlers=[logging.FileHandler(PASTA / "bot_telegram.log", encoding="utf-8")]
    + ([logging.StreamHandler(sys.stdout)] if sys.stdout else []),
)
log = logging.getLogger()

PALAVRAS = {
    "green": "green", "g": "green", "ganhou": "green", "win": "green", "won": "green", "✅": "green",
    "red": "red", "r": "red", "perdeu": "red", "lost": "red", "loss": "red", "❌": "red",
    "void": "void", "v": "void", "reembolso": "void", "anulada": "void", "devolvida": "void", "↩️": "void",
    "apagar": "apagar", "cancelar": "apagar", "excluir": "apagar",
}
NOMES = {"green": "✅ GREEN", "red": "❌ RED", "void": "↩️ VOID"}


def _baixar_foto(msg):
    foto = max(msg["photo"], key=lambda p: p["width"] * p["height"]) if msg.get("photo") else msg["document"]
    info = bk._api("getFile", file_id=foto["file_id"])
    token = bk.os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    PRINTS.mkdir(exist_ok=True)
    destino = PRINTS / f'{datetime.now():%Y%m%d_%H%M%S}_{msg["message_id"]}{Path(info["file_path"]).suffix or ".jpg"}'
    r = requests.get(f"https://api.telegram.org/file/bot{token}/{info['file_path']}", timeout=60)
    r.raise_for_status()
    destino.write_bytes(r.content)
    return destino


def _data_jogo(d, msg):
    import bookmaker_print
    if d.get("data_jogo"):  # 4casters já traz a data do jogo
        return d["data_jogo"]
    referencia = datetime.fromtimestamp(msg["date"]).date()  # "Today" no bilhete = dia em que o print foi mandado
    dia = bookmaker_print.data_do_jogo(d.get("dia_jogo_texto"), referencia)
    return dia.isoformat() if dia else None


def _resumo(a):
    linhas = [f"⚽ {a['jogo']}"]
    if a.get("liga"):
        linhas.append(f"🏆 {a['liga']}")
    datas = []
    if a.get("quando"):
        datas.append(f"feita {datetime.fromisoformat(a['quando']):%d/%m %H:%M}")
    if a.get("data_jogo"):
        datas.append(f"jogo {datetime.fromisoformat(a['data_jogo']):%d/%m}")
    if datas:
        linhas.append("📅 " + " · ".join(datas))
    linhas.append(f"🎯 {a['mercado'] + ': ' if a.get('mercado') else ''}{a['escolha']} @{a['odd']:.2f}")
    possivel = a["stake"] + a["ganho"] if a.get("ganho") is not None else a["stake"] * a["odd"]
    linhas.append(f"💵 ${a['stake']:.2f} → possível ${possivel:.2f}")
    return "\n".join(linhas)


def _resolver(a, resultado):
    a["status"] = resultado
    a["pnl"] = bk.lucro(a, resultado)
    agora = datetime.now()
    resolvida = agora
    # print mandado depois (ex.: tudo no fim do dia / no dia seguinte): resolveu quando o jogo acabou (~2h30 do início)
    try:
        inicio = datetime.fromisoformat((a.get("inicio") or "").replace("Z", "+00:00"))
        if inicio.tzinfo:
            inicio = inicio.astimezone().replace(tzinfo=None)
        resolvida = min(agora, max(inicio + timedelta(hours=2, minutes=30),
                                   datetime.fromisoformat(a["quando"]) if a.get("quando") else inicio))
    except ValueError:
        pass
    a["resolvida_em"] = resolvida.isoformat(timespec="seconds")


def tratar_print(msg):
    import bookmaker_print
    caminho = _baixar_foto(msg)
    try:
        lidos = bookmaker_print.ler_print(caminho, hoje=datetime.fromtimestamp(msg["date"]).date())
    except Exception as e:
        log.warning(f"Print não lido ({caminho.name}): {e}")
        bk.enviar(f"⚠️ Não consegui ler esse print ({e}).\nTente um print só do bilhete, sem cortar as bordas.",
                  responder_a=msg["message_id"])
        return
    for d in (lidos if isinstance(lidos, list) else [lidos]):  # a lista da 4casters pode trazer várias apostas
        _registrar_print(d, msg, caminho)


def _mesma_aposta(a, d):
    """Mesmo bilhete mandado de novo (ex.: print da lista e depois o detalhe, ou depois de resolvida)."""
    if a.get("casa", "Bookmaker") != d.get("casa", "Bookmaker"):
        return False
    if a.get("id_casa") and d.get("id_casa"):
        return a["id_casa"] == d["id_casa"]
    if d.get("casa") == "4casters":
        # a lista abrevia os nomes ("IND PACERS") e o bilhete resolvido não tem a hora da aposta:
        # mesmo jogo + mesmo risco + mesmo "a ganhar" = mesma aposta
        return (abs(a["stake"] - (d.get("stake") or 0)) < 0.01 and a.get("ganho") is not None
                and abs(a["ganho"] - (d.get("ganho") or 0)) < 0.01 and _mesmo_jogo(a["jogo"], d.get("jogo")))
    if a.get("quando") != d.get("quando") or abs(a["stake"] - d["stake"]) >= 0.01:
        return False  # mesmo jogo/horário mas VALOR diferente = outra aposta
    return a["jogo"] == d["jogo"] and a["escolha"] == d["escolha"]


def _apelidos(jogo):
    """"Atl Hawks × Orl Magic" -> {"hawks", "magic"} (último nome de cada time)."""
    import re
    return {re.findall(r"[a-zà-ú]+", t.lower())[-1] for t in re.split(r"\s+[×x@]\s+", jogo or "")
            if re.findall(r"[a-zà-ú]+", t.lower())}


def _mesmo_jogo(j1, j2):
    a, b = _apelidos(j1), _apelidos(j2)
    return len(a) == 2 and a == b


def _jogo_acabou(a, horas=2.5):
    """A 4casters mostra o lucro/prejuízo AO VIVO (linha rosa/verde, "-14.89") antes de liquidar:
    só dá para fechar a aposta depois que o jogo terminou."""
    try:
        inicio = datetime.fromisoformat((a.get("inicio") or "").replace("Z", "+00:00"))
        if inicio.tzinfo:
            inicio = inicio.astimezone().replace(tzinfo=None)
    except ValueError:
        return False
    return datetime.now() >= inicio + timedelta(hours=horas)


def _resultado_do_resumo(d, msg):
    """Print do resumo da resolvida (só nome, jogo e resultado): acha a aposta aberta e fecha com o valor do print."""
    apostas = bk.ler_apostas()
    cands = [a for a in apostas if a.get("casa") == "4casters" and a["status"] == "aberta" and _mesmo_jogo(a["jogo"], d["jogo"])]
    if d.get("prop") and len(cands) > 1:
        import re
        nome = re.sub(r"\s*\(.*\)", "", d["prop"]).lower().split()
        cands = [a for a in cands if nome and nome[-1] in (a["escolha"] + " " + (a.get("tip_mercado") or "")).lower()] or cands
    if len(cands) > 1 and d.get("liquido") is not None:
        # várias apostas no mesmo jogo: a que paga exatamente o resultado do print (o "a ganhar", ou -risco)
        pelo_valor = [a for a in cands
                      if abs(d["liquido"] - ((a.get("ganho") or 0) if d["status"] == "green" else -a["stake"])) < 0.03]
        cands = pelo_valor or cands
    if len(cands) != 1:
        lista = "\n".join(f"• {a['escolha']} ${a['stake']:.2f}" for a in cands) or "nenhuma aposta aberta desse jogo"
        bk.enviar(f"🤔 Não sei qual aposta fechar com esse resultado ({d['pnl']:+.2f}) em {d['jogo']}:\n{lista}\n\n"
                  "Responda a mensagem da aposta com green, red ou void, ou mande o print do bilhete dela.",
                  responder_a=msg["message_id"])
        return
    a = cands[0]
    if not _jogo_acabou(a):
        bk.enviar(f"⏳ {a['escolha']} ({a['jogo']}): esse {d['pnl']:+.2f} é o valor ao vivo da posição, o jogo ainda "
                  "não terminou. Não fechei a aposta. Mande de novo depois do jogo (ou responda green/red/void).",
                  responder_a=msg["message_id"])
        return
    # o valor do resumo (ex.: -14.89) é a marcação a mercado; liquidada, a aposta paga o "a ganhar" ou perde o risco
    _resolver(a, d["status"])
    if d.get("liquido") is not None and abs(d["liquido"] - a["pnl"]) <= 0.02:
        a["pnl"] = d["liquido"]  # o bilhete arredonda o "a ganhar" (12.30); o pago foi 12.43 − 0.12 = 12.31
    a["msgs"].append(msg["message_id"])
    bk.salvar_apostas(apostas)
    bk.enviar(f"{NOMES[a['status']]} registrado\n{_resumo(a)}\nResultado: {a['pnl']:+.2f}", responder_a=msg["message_id"])
    log.info(f"4casters: {a['jogo']} {a['escolha']} -> {a['status']} ({a['pnl']:+.2f}) pelo resumo")


def _resultado_do_cartao(d, msg):
    """Cartão do celular (só "20/21" arredondado + cor): acha a aposta pelo jogo e pelos valores e fecha pela cor."""
    apostas = bk.ler_apostas()
    cands = [a for a in apostas if a.get("casa") == "4casters" and _mesmo_jogo(a["jogo"], d["jogo"])
             and (d.get("stake_aprox") is None or abs(a["stake"] - d["stake_aprox"]) <= 0.6)
             and (d.get("ganho_aprox") is None or a.get("ganho") is None or abs(a["ganho"] - d["ganho_aprox"]) <= 0.6)]
    nome = (d.get("prop") or "").split("(")[0].strip().lower().split()
    if len(cands) > 1 and nome:
        cands = [a for a in cands if nome[-1] in a["escolha"].lower()] or cands
    if len(cands) != 1:
        bk.enviar(f"🤔 Não achei qual aposta é essa ({d.get('prop') or ''} {d['jogo']}). "
                  "Responda a mensagem da aposta com green, red ou void.", responder_a=msg["message_id"])
        return
    a = cands[0]
    if a["status"] != "aberta":
        bk.enviar(f"ℹ️ Essa aposta já está fechada ({NOMES.get(a['status'], a['status'])} {a.get('pnl') or 0:+.2f}).\n{_resumo(a)}",
                  responder_a=msg["message_id"])
        return
    if not d.get("status") or not _jogo_acabou(a):
        bk.enviar(f"⏳ {a['escolha']} ({a['jogo']}): o jogo ainda não terminou (a cor do cartão é o valor ao vivo). Não fechei.",
                  responder_a=msg["message_id"])
        return
    _resolver(a, d["status"])
    a["msgs"].append(msg["message_id"])
    bk.salvar_apostas(apostas)
    bk.enviar(f"{NOMES[a['status']]} registrado\n{_resumo(a)}\nResultado: {a['pnl']:+.2f}", responder_a=msg["message_id"])
    log.info(f"4casters: {a['jogo']} {a['escolha']} -> {a['status']} ({a['pnl']:+.2f}) pelo cartão do celular")


def _registrar_print(d, msg, caminho):
    if d.get("tipo") == "resultado":
        return _resultado_do_resumo(d, msg)
    if d.get("tipo") == "resultado_cor":
        return _resultado_do_cartao(d, msg)
    if d.get("status") == "recusada":
        bk.enviar(f"🚫 Essa aposta foi RECUSADA pela casa (Declined), então não registrei.\n"
                  f"{d.get('jogo') or ''} · valor ${d.get('stake') or 0:.2f} (devolvido)", responder_a=msg["message_id"])
        log.info(f"Print de aposta recusada (Declined), ignorado: {d.get('jogo')}")
        return
    apostas = bk.ler_apostas()
    igual = next((a for a in apostas if _mesma_aposta(a, d)), None)
    if igual:
        # o print detalhado tem nomes completos, liga e ID: completa o que veio da lista
        for k in ("jogo", "escolha"):
            if d.get(k) and len(d[k]) > len(igual.get(k) or ""):
                igual[k] = d[k]
        for k in ("liga", "mercado", "id_casa", "inicio", "odd_casa", "data_jogo"):
            if d.get(k) and not igual.get(k):
                igual[k] = d[k]
        if igual.get("ordem") and not d.get("ordem") and d.get("quando"):
            igual["quando"] = d["quando"]  # a ordem foi correspondida: agora é aposta, com a hora certa
            igual.pop("ordem")
        if (d.get("status") in ("green", "red", "void") and igual["status"] == "aberta"
                and (igual.get("casa") != "4casters" or _jogo_acabou(igual))):  # 4casters: cor da linha = valor ao vivo
            _resolver(igual, d["status"])
            igual["msgs"].append(msg["message_id"])
            bk.salvar_apostas(apostas)
            bk.enviar(f"{NOMES[d['status']]} registrado\n{_resumo(igual)}\nResultado: {igual['pnl']:+.2f}", responder_a=msg["message_id"])
        else:
            igual["msgs"].append(msg["message_id"])
            bk.salvar_apostas(apostas)
            bk.enviar(f"ℹ️ Esse bilhete já está registrado.\n{_resumo(igual)}", responder_a=msg["message_id"])
        return

    if d.get("ordem") and not d.get("quando"):  # ordem em aberto: a hora da aposta é a do print
        d["quando"] = datetime.fromtimestamp(msg["date"]).isoformat(timespec="minutes")
    a = {"id": uuid.uuid4().hex[:12], "casa": d.get("casa") or "Bookmaker", "registrada_em": datetime.now().isoformat(timespec="seconds"),
         "quando": d.get("quando"), **({"ordem": True} if d.get("ordem") else {}), "data_jogo": _data_jogo(d, msg), "inicio": d.get("inicio"), "liga": d.get("liga"),
         "jogo": d["jogo"], "mercado": d.get("mercado"), "escolha": d["escolha"], "odd": d["odd"], "odd_casa": d.get("odd_casa"),
         "stake": d["stake"], "ganho": d.get("ganho"), "id_casa": d.get("id_casa"), "status": "aberta",
         "print": caminho.name, "msgs": [msg["message_id"]]}
    if d.get("status") in ("green", "red", "void"):
        _resolver(a, d["status"])
    apostas.append(a)
    if a["status"] == "aberta":
        aviso = ("⚠️ Esse print é de uma ORDEM em aberto (ainda não correspondida). Registrei como aposta; "
                 "se ela expirar sem ser aceita, responda: apagar\n\n") if a.get("ordem") else ""
        texto = (f"{aviso}📝 Aposta registrada na {a['casa']} (aberta)\n{_resumo(a)}\n\n"
                 "Quando resolver, responda ESTA mensagem com: green, red ou void\n"
                 "(ou mande o print dela resolvida). Leu algo errado? Responda: apagar")
    else:
        texto = f"{NOMES[a['status']]} registrado\n{_resumo(a)}\nResultado: {a['pnl']:+.2f}"
    resp = bk.enviar(texto, responder_a=msg["message_id"])
    a["msgs"].append(resp["message_id"])
    bk.salvar_apostas(apostas)
    log.info(f"{a['casa']}: aposta registrada {a['jogo']} | {a['escolha']} @{a['odd']} ${a['stake']} ({a['status']})")


def tratar_resposta(msg, comando):
    alvo = msg["reply_to_message"]["message_id"]
    apostas = bk.ler_apostas()
    a = next((x for x in apostas if alvo in x.get("msgs", [])), None)
    if not a:
        bk.enviar("⚠️ Essa mensagem não é de uma aposta registrada. Responda a mensagem do bot com o bilhete.",
                  responder_a=msg["message_id"])
        return
    if comando == "apagar":
        apostas.remove(a)
        bk.salvar_apostas(apostas)
        bk.enviar(f"🗑️ Aposta apagada: {a['jogo']} · {a['escolha']}", responder_a=msg["message_id"])
        log.info(f"Bookmaker: aposta apagada {a['jogo']}")
        return
    _resolver(a, comando)
    a["msgs"].append(msg["message_id"])
    bk.salvar_apostas(apostas)
    bk.enviar(f"{NOMES[comando]} · {a['jogo']} · {a['escolha']}\n${a['stake']:.2f} → {a['pnl']:+.2f}\n"
              "Entra no relatório de hoje às 23:55.", responder_a=msg["message_id"])
    log.info(f"Bookmaker: {a['jogo']} -> {comando} ({a['pnl']:+.2f})")


def listar_abertas(msg):
    abertas = [a for a in bk.ler_apostas() if a["status"] == "aberta"]
    if not abertas:
        bk.enviar("Nenhuma aposta da 4casters em aberto.", responder_a=msg["message_id"], forcar=True)
        return
    for a in abertas:  # uma mensagem por aposta, para você poder responder green/red em cada uma
        resp = bk.enviar(f"🟡 Em aberto\n{_resumo(a)}\n\nResponda: green, red, void ou apagar", forcar=True)
        a["msgs"].append(resp["message_id"])
    apostas = bk.ler_apostas()
    for x in apostas:
        for a in abertas:
            if x["id"] == a["id"]:
                x["msgs"] = a["msgs"]
    bk.salvar_apostas(apostas)


def tratar_saldo(msg):
    estado = bk._ler_estado()
    r = bk.saldo_da_mensagem(msg, estado)
    if r is None:
        return False
    if r == "erro":
        bk.enviar("⚠️ Não entendi. Mande o saldo e o valor em aberto, ex.: 85,30 7,50", responder_a=msg["message_id"])
        return True
    dia, valores = r
    bk.marcar_respondida(dia)
    bk.devolver({dia: valores})  # fica guardado até conseguir gravar
    if not gravar_guardadas():
        bk.enviar("📂 Recebi! A planilha está aberta: feche que eu gravo em seguida.")
    return True


def gravar_guardadas():
    """Grava os saldos guardados da Bookmaker. Devolve False se a planilha estiver aberta."""
    respostas = bk.guardadas(consumir=False)
    if not respostas:
        return True
    import atualizar_planilha as ap
    try:
        ap.gravar_bookmaker(respostas)
    except PermissionError:
        return False
    bk.guardadas(consumir=True)
    return True


def enviar_painel(msg):
    """Comando "painel": manda imagens do painel (no iPhone o .html não roda a parte interativa)."""
    import json as _json
    import fotos_painel
    bk.enviar("⏳ Gerando o painel...", responder_a=msg["message_id"], forcar=True)
    token = bk.os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    for nome, foto in fotos_painel.tirar_fotos():
        partes = fotos_painel.dividir(foto)
        arquivos = {f"p{i}": open(p, "rb") for i, p in enumerate(partes)}
        try:
            midia = [{"type": "photo", "media": f"attach://p{i}"} for i in range(len(partes))]
            midia[0]["caption"] = f"📊 {nome}"
            if len(partes) == 1:
                r = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", timeout=120,
                                  data={"chat_id": bk._chat(), "caption": f"📊 {nome}"}, files={"photo": arquivos["p0"]})
            else:
                r = requests.post(f"https://api.telegram.org/bot{token}/sendMediaGroup", timeout=120,
                                  data={"chat_id": bk._chat(), "media": _json.dumps(midia)}, files=arquivos)
            r.raise_for_status()
        finally:
            for f in arquivos.values():
                f.close()
    log.info("Painel enviado em imagens no Telegram")


def tratar_deposito(msg, texto):
    """"deposito 104,32 kalshi" / "saque 50 sx": guarda e desconta da variação da banca."""
    import depositos
    r = depositos.interpretar(texto)
    if not r:
        bk.enviar("Não entendi. Exemplos: deposito 104,32 kalshi · saque 50 sx\n"
                  "Casas: overtime, 4casters, poly, kalshi, cloudbet", responder_a=msg["message_id"], forcar=True)
        return
    casa, valor = r
    try:
        depositos.registrar(casa, valor, obs="pelo Telegram")
        planilha = "e já ajustei a planilha"
    except PermissionError:
        planilha = "a planilha está aberta: ajusto assim que fechar"
    tipo = "Depósito" if valor > 0 else "Saque"
    bk.enviar(f"💵 {tipo} de ${abs(valor):.2f} na {casa} registrado ({planilha}).\n"
              "Não conta como lucro/prejuízo na variação da banca.", responder_a=msg["message_id"], forcar=True)
    log.info(f"{tipo}: {casa} {valor:+.2f}")
    atualizar_painel()


_PEDIDO_PAINEL = threading.Event()


def atualizar_painel():
    """Pede para refazer o painel. Quem refaz é a tarefa de fundo, para o bot seguir respondendo na hora."""
    _PEDIDO_PAINEL.set()


def _gerar_painel():
    try:
        import painel
        painel.gerar_painel()
    except Exception as e:
        log.error(f"Painel: ERRO -> {e}")


def _proximo_horario(t):  # a cada 5 min: :00, :05, :10…
    from datetime import timedelta
    return t.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=(t.minute // 5 + 1) * 5)


def _ao_vivo_em_fundo():
    """Atualização ao vivo (saldos, abertas, tips, painel) a cada 5 min, separada das mensagens:
    ela demora 1-2 min e, rodando junto, o bot ficava sem responder green/red nesse tempo."""
    proxima = datetime.now()  # ao ligar, já atualiza uma vez
    tickets_ot = None
    while True:
        try:
            # acorda no máximo a cada 60 s para conferir a Overtime (aposta nova aparece em até 1 min)
            _PEDIDO_PAINEL.wait(timeout=max(1, min(60, (proxima - datetime.now()).total_seconds())))
            pedido = _PEDIDO_PAINEL.is_set()
            _PEDIDO_PAINEL.clear()
            agora = datetime.now()
            completa = agora >= proxima  # a atualização completa (a cada 5 min) já busca as tips
            if not completa:
                try:
                    import overtime
                    agora_ot = overtime.contagem()
                    if tickets_ot is not None and agora_ot != tickets_ot:
                        import abertas
                        abertas.atualizar()
                        abertas.atualizar_saldos()
                        if agora_ot[1] != tickets_ot[1] or agora_ot[0] < tickets_ot[0]:  # ticket resolveu: já vai pro histórico
                            import relatorio
                            relatorio.sincronizar({"Overtime": lambda desde: overtime.resolvidas()}, datetime.now().date())
                        log.info(f"Overtime: tickets mudaram {tickets_ot} -> {agora_ot}, painel atualizado")
                        pedido = True
                    tickets_ot = agora_ot
                except Exception as e:
                    log.error(f"Overtime (conferência rápida): ERRO -> {e}")
            try:
                import cupula
                if CUPULA_NO_PC:  # tips da Cúpula com mercado fechado na hora: confere de novo se já abriu
                    cupula.rever()
                else:  # a Cúpula roda no servidor: traz as ofertas/apostas de lá (tipster e cotação no painel)
                    _vigiar_servidor(cupula)
                    antes = set(cupula.tipster_das_apostas())
                    cupula.baixar_do_servidor()
                    if set(cupula.tipster_das_apostas()) - antes:  # aposta nova feita pelo botão: painel na hora
                        import abertas
                        abertas.atualizar()
                        abertas.atualizar_saldos()
                        log.info("Cúpula: aposta nova no servidor, painel atualizado")
                        pedido = True
            except Exception as e:
                log.error(f"Cúpula: ERRO -> {e}")
            if completa:
                proxima = _proximo_horario(agora)
                # fora do horário do fechamento das 23:55, que faz o mesmo
                fechamento = (agora.hour == 23 and agora.minute >= 45) or (agora.hour == 0 and agora.minute < 5)
                if not fechamento:
                    try:
                        import abertas
                        abertas.atualizar_ao_vivo()
                    except Exception as e:
                        log.error(f"Ao vivo: ERRO -> {e}")
                    pedido = True
            if pedido:
                _gerar_painel()  # aposta nova aparece na hora
                if not completa:
                    try:  # depois busca as tips (a postada há segundos ainda não foi lida) e refaz com o tipster certo
                        import leitor_tips
                        r = leitor_tips.buscar()
                        if not isinstance(r, tuple) or r[0]:  # (tips novas, total)
                            _gerar_painel()
                    except Exception as e:
                        log.error(f"Tips: ERRO -> {e}")
        except Exception as e:
            log.error(f"Ao vivo: ERRO no laço -> {e}")
            time.sleep(15)


def tratar(msg):
    if str(msg.get("chat", {}).get("id")) != bk._chat():
        return
    texto = (msg.get("text") or "").strip()
    # resposta a uma mensagem da Cúpula (🏛 não entendi / pendente / backup): quem trata é o servidor, pela sua conta
    if ((msg.get("reply_to_message") or {}).get("text") or "").startswith("🏛") or \
            ((msg.get("reply_to_message") or {}).get("caption") or "").startswith("🏛"):
        return
    # "Minha banca" (07/11): saldo/depósito/saque/banca quem trata é o servidor da Cúpula (banca.py); aqui fica quieto
    if __import__("re").match(r"(?i)^/?(saldo|saldos|dep[oó]sito|dep|saque|saquei|retirada|banca|minha banca|desfazer)", texto):
        return
    if msg.get("photo") or (msg.get("document") or {}).get("mime_type", "").startswith("image/"):
        tratar_print(msg)
        atualizar_painel()
    elif msg.get("reply_to_message") and texto.lower() in PALAVRAS:
        tratar_resposta(msg, PALAVRAS[texto.lower()])
        atualizar_painel()
    elif texto.lower().lstrip("/").startswith(("deposito", "depósito", "dep ", "saque", "saquei", "retirada")):
        tratar_deposito(msg, texto)
    elif texto.lower() in ("painel", "/painel"):
        enviar_painel(msg)
    elif texto.lower() in ("abertas", "/abertas"):
        listar_abertas(msg)
    elif texto.lower() in ("/start", "ajuda", "/ajuda"):
        bk.enviar("📸 Mande o print do bilhete da 4casters que eu registro a aposta (em silêncio).\n"
                  "📋 Mande 'abertas' para ver as apostas da 4casters em aberto.\n"
                  "📊 Mande 'painel' para receber o painel em imagens.\n"
                  "💵 Depósito/saque: 'deposito 104,32 cloudbet' ou 'saque 50 4casters'.\n"
                  "🎯 Tips da Cúpula: ✅ Apostar / ❌ Pular na Cloudbet.", forcar=True)
    elif not tratar_saldo(msg) and texto:
        bk.enviar("Não entendi. Mande um print do bilhete, 'abertas' ou 'ajuda'.", responder_a=msg["message_id"])


# 29/10/2026: a Cúpula (ler tips, ofertas, apostas na Cloudbet) passou para o servidor Oracle em São Paulo
# (cupula_servidor.py, bot @CupulaTips_Bot). Para voltar a rodar no PC: CUPULA_NO_PC=1 no .env.
CUPULA_NO_PC = os.getenv("CUPULA_NO_PC", "0") == "1"


_ALARME = {"ultimo": 0.0}


def _vigiar_servidor(cupula):
    """Alarme: o servidor da Cúpula (resultados 24 h) ficou mais de 10 min sem conferir -> aviso aqui (1x por hora)."""
    bat = cupula.batimento_servidor()
    parado = bat is None or (datetime.now() - bat).total_seconds() > 600
    if parado and time.time() - _ALARME["ultimo"] > 3600:
        _ALARME["ultimo"] = time.time()
        quando = f"desde {bat:%d/%m %H:%M}" if bat else "(não consegui falar com ele)"
        bk.enviar(f"🚨 O servidor da Cúpula parou de conferir os resultados {quando}.\n"
                  "Os greens/reds não estão saindo no grupo. Me chama aqui no Claude para eu ver.", forcar=True)
        log.error(f"Servidor da Cúpula parado {quando}")


def tratar_botao(cq):
    """Botão ✅ Apostar / ❌ Pular das ofertas da Cúpula (cupula.py)."""
    import cupula
    dados = cq.get("data") or ""
    msg = cq.get("message") or {}
    if str((msg.get("chat") or {}).get("id")) == bk._chat() and dados.startswith("pv:"):
        # botões das pendências/não lidas da Cúpula (04/11): quem aplica é o servidor; aqui só repassa o clique
        import json as _json
        import subprocess
        _, ref, acao = dados.split(":", 2)
        linha = _json.dumps({"ref": ref, "acao": acao, "msg": msg.get("message_id")})
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-i", str(cupula.CHAVE_SSH),
                            cupula.SERVIDOR, "sudo tee -a /opt/cupula/cupula_botoes.jsonl >/dev/null"],
                           input=(linha + "\n").encode(), capture_output=True, timeout=40,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        ok = r.returncode == 0
        bk._api("answerCallbackQuery", callback_query_id=cq["id"],
                text="Recebido, aplicando…" if ok else "Não consegui falar com o servidor. Responda com g/r/d.",
                show_alert=not ok)
        log.info(f"Cúpula: botão {acao} ref {ref} -> {'fila' if ok else 'ERRO ' + r.stderr.decode()[:200]}")
        return
    if str((msg.get("chat") or {}).get("id")) != bk._chat() or not dados.startswith("cb:"):
        return
    _, acao, oid = dados.split(":", 2)
    if not CUPULA_NO_PC:  # oferta antiga deste bot: quem aposta agora é o servidor (@CupulaTips_Bot)
        bk._api("answerCallbackQuery", callback_query_id=cq["id"], show_alert=True,
                text="As ofertas agora vêm do @CupulaTips_Bot (servidor). Esta oferta antiga não aposta mais.")
        return
    bk._api("answerCallbackQuery", callback_query_id=cq["id"], text="Apostando..." if acao == "ok" else "Pulando...")
    resultado = cupula.apostar(oid) if acao == "ok" else cupula.pular(oid)
    o = cupula.oferta(oid) or {}
    botoes = None
    if o.get("status") == "pendente":  # não apostou (odd caiu, mercado fechado): deixa os botões para tentar de novo
        botoes = {"inline_keyboard": [[{"text": "✅ Apostar", "callback_data": f"cb:ok:{oid}"},
                                       {"text": "❌ Pular", "callback_data": f"cb:no:{oid}"}]]}
    try:
        dados_edit = {"chat_id": bk._chat(), "message_id": msg["message_id"], "parse_mode": "HTML",
                      "text": (cupula._texto_oferta(o) if o.get("mercado") else msg.get("text", "")) + f"\n\n{resultado}"}
        if botoes:
            dados_edit["reply_markup"] = botoes
        bk._api("editMessageText", **dados_edit)
    except Exception:
        bk.enviar(resultado, responder_a=msg.get("message_id"))
    if o.get("status") == "apostada":
        atualizar_painel()
    log.info(f"Cúpula: botão {acao} na oferta {oid} -> {resultado}")


def main():
    if bk.bot_ativo():
        log.info("Bot do Telegram já está rodando; esta cópia vai fechar")
        return
    log.info("Bot do Telegram ligado")
    threading.Thread(target=_ao_vivo_em_fundo, daemon=True).start()
    if CUPULA_NO_PC:  # tips da Cúpula em tempo real -> oferta na Cloudbet com botão
        import cupula
        threading.Thread(target=cupula.escutar, daemon=True).start()
    else:
        log.info("Cúpula: roda no servidor (cupula_servidor.py), não no PC")
    while True:
        try:
            bk.SINAL_BOT.write_text(datetime.now().isoformat())
            gravar_guardadas()  # saldo respondido com a planilha aberta: tenta de novo
            try:  # depósito/saque registrado com a planilha aberta: aplica quando fechar
                import depositos
                depositos.ajustar_planilha()
            except Exception:
                pass
            estado = bk._ler_estado()
            espera = 25  # espera mensagem nova até 25 s (responde na hora que chega)
            updates = bk._api("getUpdates", offset=estado.get("offset", 0), timeout=espera)
            for u in updates:
                # confirma antes de tratar: uma mensagem que dê erro não fica travando o bot
                estado = bk._ler_estado()
                estado["offset"] = u["update_id"] + 1
                bk._salvar_estado(estado)
                if "callback_query" in u:
                    try:
                        tratar_botao(u["callback_query"])
                    except Exception as e:
                        log.exception(f"Erro tratando botão: {e}")
                if "message" in u:
                    try:
                        tratar(u["message"])
                    except Exception as e:
                        log.exception(f"Erro tratando mensagem: {e}")
                        try:
                            bk.enviar(f"⚠️ Deu erro ao processar sua mensagem: {e}")
                        except Exception:
                            pass
        except Exception as e:
            log.error(f"Erro no loop (tentando de novo em 15s): {e}")
            time.sleep(15)


if __name__ == "__main__":
    main()
