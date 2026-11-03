"""
Gera o Painel.html (Área de Trabalho) com a banca de cada casa e o histórico de apostas.
Roda sozinho depois da atualização das 23:55; também dá para rodar à mão: py painel.py
"""
import json
import re
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

PASTA = Path(__file__).parent
PLANILHA = Path(r"C:\Users\PC\Desktop\Saldo da Gringa.xlsx")
DESTINO = Path(r"C:\Users\PC\Desktop\Painel.html")
CASAS = ["Overtime", "4casters", "Cloudbet", "Limitless", "Predict", "Bookmaker", "Polymarket", "Kalshi", "Sx.bet"]
ATIVAS = {"Overtime", "4casters", "Polymarket", "Kalshi", "Cloudbet"}  # as outras só aparecem no histórico (desativadas em 21/10/2026)
CORES = {"Limitless": "#7CB518", "Predict": "#B35FB3", "Bookmaker": "#8A8A8A",
         "Polymarket": "#3B7DD8", "Kalshi": "#2FA36B", "Sx.bet": "#6FA3D9",
         "Overtime": "#E8833A", "4casters": "#5B5FC7", "Cloudbet": "#1FB5C9"}


def ler_planilha(ws=None):
    """Recalcula em Python o que as fórmulas fazem: [{data, casa, inicial, total}] (total None se vazio)."""
    if ws is None:
        ws = load_workbook(PLANILHA)["Registro"]
    linhas, anterior = [], {}
    for r in range(2, ws.max_row + 1):
        d, casa, c, disp, ap = (ws.cell(r, i).value for i in range(1, 6))
        if casa is None or d is None:
            continue
        d = d.date() if isinstance(d, datetime) else d
        if isinstance(c, (int, float)):
            inicial = float(c)
        else:  # fórmula: saldo final + em aposta do dia anterior, ou repete o inicial
            prev = anterior.get(casa)
            inicial = None if prev is None else (prev["total"] if prev["total"] is not None else prev["inicial"])
            # depósito/saque do dia somado na fórmula: "=IF(...)+104.32" (ver depositos.py)
            # (pode ter vários: "...)-5.00-10.41-200.00")
            ajuste = re.search(r"\)((?:\s*[+-]\s*\d+(?:\.\d+)?)+)\s*$", str(c or ""))
            if ajuste and inicial is not None:
                inicial += sum(float(x.replace(" ", "")) for x in re.findall(r"[+-]\s*\d+(?:\.\d+)?", ajuste.group(1)))
        total = None if disp is None else float(disp) + float(ap or 0)
        linha = {"data": d, "casa": casa, "inicial": inicial, "total": total,
                 "aberto": None if disp is None else float(ap or 0)}
        linhas.append(linha)
        anterior[casa] = linha
    return linhas


def bancas_do_dia(dia, ws=None):
    return {l["casa"]: (l["inicial"], l["total"]) for l in ler_planilha(ws) if l["data"] == dia}


def _bookmaker_ao_vivo(linhas):
    """Saldo da Bookmaker de agora, a partir do último saldo informado (planilha) + os prints mandados ao bot depois:
    aposta nova sai do disponível; resolvida devolve o retorno (green = apostado × odd, void = apostado, red = 0)."""
    import bookmaker
    preenchidas = [l for l in linhas if l["casa"] == bookmaker.CASA and l["total"] is not None]
    if not preenchidas:
        # casa nova, ainda sem saldo informado: parte do saldo inicial (os depósitos já estão nele)
        primeira = next((l for l in linhas if l["casa"] == bookmaker.CASA and l["inicial"] is not None), None)
        if not primeira:
            return None
        import depositos
        deps = [datetime.fromisoformat(d["quando"]) for d in depositos.ler() if d["casa"] == bookmaker.CASA]
        base = {"data": primeira["data"], "total": primeira["inicial"], "aberto": 0}
        fechamento = max(deps) if deps else datetime.combine(primeira["data"], datetime.min.time())
        return _manual_desde(base, fechamento, bookmaker)
    base = preenchidas[-1]
    fechamento = datetime.combine(base["data"], datetime.min.time()).replace(hour=23, minute=55)
    # saldo informado depois do fechamento (respondeu atrasado): o que aconteceu até a resposta já está nele
    informado = (bookmaker._ler_estado().get("informado_em") or {}).get(base["data"].isoformat())
    if informado:
        fechamento = max(fechamento, datetime.fromisoformat(informado))
    return _manual_desde(base, fechamento, bookmaker)


def _manual_desde(base, fechamento, bookmaker):
    """Saldo de agora da casa manual: saldo-base + depósitos/saques e apostas depois de `fechamento`."""
    disponivel = base["total"] - (base["aberto"] or 0)
    try:  # depósitos/saques depois do saldo informado (os de antes já estão no saldo)
        import depositos
        disponivel += sum(d["valor"] for d in depositos.ler()
                          if d["casa"] == bookmaker.CASA and datetime.fromisoformat(d["quando"]) > fechamento)
    except Exception as e:
        print(f"Bookmaker ao vivo: depósitos -> {e}")
    aberto = 0.0
    for a in [x for x in bookmaker.ler_apostas() if x.get("casa", "Bookmaker") == bookmaker.CASA]:
        feita = datetime.fromisoformat(a.get("quando") or a["registrada_em"])
        if not a.get("quando") and a.get("inicio"):
            # print sem a hora da aposta (mandado depois, já resolvida): foi apostada antes do jogo começar
            inicio = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00"))
            inicio = inicio.astimezone().replace(tzinfo=None) if inicio.tzinfo else inicio
            feita = min(feita, inicio)
        if feita > fechamento:  # apostada depois do último saldo informado: saiu do disponível
            disponivel -= a["stake"]
        if a["status"] == "aberta":
            aberto += a["stake"]
        elif datetime.fromisoformat(a["resolvida_em"]) > fechamento:  # resolvida depois: o retorno voltou
            disponivel += a["stake"] + (a.get("pnl") or 0)
    return {"disponivel": round(disponivel, 2), "aberto": round(aberto, 2)}


def _resumo_reacoes():
    """[{grupo, dia, reacao, n}] das tips de cada canal (dia em que a tip foi postada, horário local)."""
    import collections
    import leitor_tips
    cont = collections.Counter()
    for t in leitor_tips.ler_tips()["tips"]:
        dia = datetime.fromisoformat(t["postada_em"]).astimezone().date().isoformat()
        cont[(t["grupo"], dia, t.get("reacao") or "sem")] += 1
    return [{"grupo": g, "dia": d, "reacao": r, "n": n} for (g, d, r), n in cont.items()]


def _cotacoes():
    try:
        import cupula
        return {"Cloudbet": cupula.reais_por_usdc()}
    except Exception:
        return {}


def gerar_painel(ws=None):
    versao = datetime.now().isoformat(timespec="seconds")
    import bookmaker
    import relatorio
    apostas = relatorio.ler_historico()
    # Bookmaker resolvida pelo bot aparece na hora, sem esperar o relatório das 23:55
    ids = {(a["casa"], a["id"]) for a in apostas}
    apostas += [a for a in bookmaker.resolvidas_para_relatorio() if (a["casa"], a["id"]) not in ids]
    import abertas
    abertas_em, abertas_lista = abertas.todas()

    # dia de hoje ao vivo: enquanto a planilha não fecha o dia (23:55), usa os saldos buscados a cada 15 min
    linhas = ler_planilha(ws)
    saldos = abertas.ler_saldos()
    hoje = datetime.now().date()
    ao_vivo_em = saldos["atualizado"] if (saldos["atualizado"] or "")[:10] == hoje.isoformat() else None
    saldos["casas"][bookmaker.CASA] = _bookmaker_ao_vivo(linhas)
    for l in linhas:
        l["ao_vivo"] = False
        s = saldos["casas"].get(l["casa"])
        if ao_vivo_em and l["data"] == hoje and l["total"] is None and s:
            l["total"], l["aberto"], l["ao_vivo"] = s["disponivel"] + s["aberto"], s["aberto"], True

    # de qual grupo veio cada aposta (cruzando com as tips dos canais)
    try:
        import tipsters
        tips = tipsters.leitor_tips.ler_tips()["tips"]
        for lista, campo_feita in ((apostas, "feita_em"), (abertas_lista, "quando")):
            alvos = [dict(a, feita_em=a.get(campo_feita)) for a in lista]
            for a, r in zip(lista, tipsters.atribuir(alvos, tips)):
                a["tipster"], a["adm"], a["tip_mercado"], a["tip_como"] = r["grupo"], r.get("adm"), r.get("mercado"), r.get("como")
                a["_tip_dia"], a["_tip_hora"] = r.get("data_jogo"), r.get("hora_jogo")
                a["_tip_esporte"] = r.get("esporte")
        import cupula  # aposta feita pelo botão da Cúpula: o tipster é certo (veio da própria oferta)
        pelo_botao = cupula.tipster_das_apostas()
        pelo_mercado = cupula.tipster_do_mercado()  # aposta manual: o aviso da Cúpula do mesmo mercado diz o tipster
        for a in apostas + abertas_lista:
            if a.get("casa") == "Cloudbet" and a.get("id") in pelo_botao:
                a["tipster"], a["tip_como"], a["tip_mercado"] = pelo_botao[a["id"]], "botão", None
            elif a.get("casa") == "Cloudbet" and (str(a.get("evento_id")), a.get("mercado_url")) in pelo_mercado:
                a["tipster"] = pelo_mercado[(str(a["evento_id"]), a["mercado_url"])]
                a["tip_como"], a["tip_mercado"] = "aviso da Cúpula (mesmo mercado)", None
    except Exception as e:
        print(f"Tipsters: ERRO -> {e}")
    try:  # resultado das apostas abertas ANTES da casa liquidar (mesma conferência do tópico 📊 Resultados)
        import previas
        previas.aplicar(apostas, abertas_lista)
    except Exception as e:
        print(f"Prévias: ERRO -> {e}")
    try:  # Cloudbet: reais pela cotação da própria casa (a do momento da aposta, nas feitas pelo botão)
        import cupula
        cot_botao = cupula.cotacao_das_apostas()
        cot_agora = cupula.reais_por_usdc()
        for a in apostas + abertas_lista:
            if a.get("casa") == "Cloudbet":
                a["cotacao"] = cot_botao.get(a.get("id"), cot_agora)
    except Exception as e:
        print(f"Cotação Cloudbet: ERRO -> {e}")

    # horário do jogo: o que a casa informa; senão, o da tip (Kalshi, Bookmaker e Predict não informam)
    import relatorio as _rel
    # 4casters/Bookmaker: horário do print não é confiável (a 4casters mostra o mercado principal 10 min depois
    # do início real); usa o horário oficial do jogo quando acha
    try:
        import horarios
        for a in apostas + abertas_lista:
            if a.get("casa") in ("4casters", "Bookmaker", "Overtime") and a.get("jogo"):
                perto = None
                if a.get("inicio"):  # pode vir com fuso ("...Z", Overtime) ou sem (horário local, prints)
                    perto = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00"))
                    if perto.tzinfo:
                        perto = perto.astimezone().replace(tzinfo=None)
                oficial = horarios.inicio_oficial(a["jogo"], a.get("data_jogo"), perto)
                if oficial:
                    a["inicio"] = oficial.isoformat(timespec="minutes")
    except Exception as e:
        print(f"Horário oficial: ERRO -> {e}")
    for a in apostas + abertas_lista:
        if a.get("casa") == "Kalshi" and not a.get("inicio"):
            a["inicio"] = _rel.inicio_kalshi(a.get("ticker"))
        if a.get("inicio"):
            local = datetime.fromisoformat(a["inicio"].replace("Z", "+00:00")).astimezone()
            a["data_jogo"], a["hora_jogo"] = local.date().isoformat(), local.strftime("%H:%M")
        elif a.get("_tip_hora") and (not a.get("data_jogo") or a.get("_tip_dia") == a.get("data_jogo")):
            a["data_jogo"], a["hora_jogo"] = a.get("_tip_dia") or a.get("data_jogo"), a["_tip_hora"]
        a.pop("_tip_dia", None), a.pop("_tip_hora", None)

    # jogo / aposta / mercado legíveis (cada casa guarda de um jeito)
    import apresentar
    for a in apostas + abertas_lista:
        a["jogo_exib"], a["aposta_exib"], a["mercado_exib"] = apresentar.exibir(a)
        jogador = apresentar.jogador_da_tip(a.get("aposta_exib"), a.get("tip_mercado"))
        if jogador:  # print da 4casters sem o nome do jogador: completa com a tip (mesma linha e mesmo lado)
            a["aposta_exib"], a["mercado_exib"] = jogador
        a["esporte_grupo"] = apresentar.esporte(a, a.pop("_tip_esporte", None))
        a["mercado_grupo"] = apresentar.grupo_mercado(a["mercado_exib"], a["aposta_exib"])

    dados = {
        "gerado": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "versao": versao,
        "casas": [{"casa": c, "cor": CORES[c], "ativa": c in ATIVAS} for c in CASAS],
        "cotacoes": _cotacoes(),  # R$ por dólar de cada casa que tem cotação própria (Cloudbet)
        "linhas": [{"data": l["data"].isoformat(), "casa": l["casa"], "inicial": l["inicial"], "total": l["total"],
                    "aberto": l["aberto"], "ao_vivo": l["ao_vivo"]} for l in linhas],
        "ao_vivo_em": ao_vivo_em,
        "apostas": apostas,
        "abertas": abertas_lista, "abertas_em": abertas_em,
        "tips_reacoes": _resumo_reacoes(),
        "depositos": __import__("depositos").ler(),
    }
    # lê o modelo a cada vez: mudanças no visual valem mesmo com o bot já rodando
    html = (PASTA / "painel_modelo.html").read_text(encoding="utf-8")
    DESTINO.write_text(html.replace("__DADOS__", json.dumps(dados, ensure_ascii=False, default=str)), encoding="utf-8")
    # a página aberta confere este arquivo a cada 15 s e recarrega quando o painel é refeito (ex.: print novo)
    DESTINO.with_name("painel_versao.js").write_text(f'window.PAINEL_VERSAO = "{versao}";', encoding="utf-8")
    return DESTINO


if __name__ == "__main__":
    print(f"Painel gerado: {gerar_painel()}")
