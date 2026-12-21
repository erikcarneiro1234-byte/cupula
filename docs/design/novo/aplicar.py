"""Aplica o visual novo por cima do track_modelo.html atual (uso: python aplicar.py ENTRADA SAIDA).
Cada troca exige achar o trecho uma vez só: se a página mudou naquele ponto, para e avisa em vez de estragar."""
import json
import re
import sys
from pathlib import Path

AQUI = Path(__file__).parent
h = Path(sys.argv[1]).read_bytes().decode("utf-8")
crlf = "\r\n" in h
h = h.replace("\r\n", "\n")


def troca(a, b):
    global h
    n = h.count(a)
    if n != 1:
        sys.exit(f"PAROU: achei {n}x -> {a[:90]!r}")
    h = h.replace(a, b)


def entre(ini, fim, novo):
    """Troca de `ini` (inclusive) até `fim` (exclusive)."""
    global h
    if h.count(ini) != 1:
        sys.exit(f"PAROU: achei {h.count(ini)}x -> {ini[:90]!r}")
    i = h.index(ini)
    h = h[:i] + novo + h[h.index(fim, i):]


# ---------- cores
entre(":root { color-scheme:dark;", ':root[data-theme="light"] {', """:root { color-scheme:dark; --bg:#101413; --painel:#141a17; --card:#19201d; --card2:#25302b; --borda:#2a3530; --forte:#43534b;
    --texto:#f2f6f3; --suave:#a1afa8; --verde:#35d07f; --vermelho:#ff7480; --amarelo:#f5b942; --azul:#6bb5ff;
    --fverde:#1b3a2a; --fverm:#40242a; --famar:#3b3119; --fazul:#1e3348; }
  """)
entre(':root[data-theme="light"] {', '  /* tema "Noite"', """:root[data-theme="light"] { color-scheme:light; --bg:#f1f4f0; --painel:#fff; --card:#fff; --card2:#e6ece6; --borda:#d5ddd6; --forte:#b4c1b7;
    --texto:#14201a; --suave:#56655d; --verde:#0b7a45; --vermelho:#c22436; --amarelo:#8a5a00; --azul:#1c6fc0;
    --fverde:#ddf1e5; --fverm:#fbe0e3; --famar:#faeccb; --fazul:#e0edfb; }
""")
troca("</style>", (AQUI / "estilo.css").read_text(encoding="utf-8") + "</style>")

# ---------- menu
IC = {
    "dash": '<path d="M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z"/>',
    "atu": '<path d="M4 6l1.500 1.500L8 5M4 13l1.500 1.500L8 12M4 19.500h4M12 6.500h8M12 13h8M12 19.500h8"/>',
    "cen": '<path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4zM14 6v2M14 11v2M14 16v2"/>',
    "viv": '<circle cx="12" cy="12" r="2"/><path d="M8 8a5.700 5.700 0 0 0 0 8M16 8a5.700 5.700 0 0 1 0 8M5 5a9.900 9.900 0 0 0 0 14M19 5a9.900 9.900 0 0 1 0 14"/>',
    "jog": '<path d="M4 6h16v14H4zM4 10h16M8 3v4M16 3v4"/>',
    "ana": '<path d="M4 4v16h16M7 15l4-5 3 3 5-6"/>',
    "ban": '<path d="M4 7h15a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a2 2 0 0 1 2-2h11v3M16 13.500h.01"/>',
    "rob": '<path d="M5 9h14v10H5zM12 9V5M9 13.500v1M15 13.500v1M2 13v3M22 13v3"/><circle cx="12" cy="4" r="1"/>',
    "mais": '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3"/>',
}
svg = lambda k: f'<svg viewBox="0 0 24 24" aria-hidden="true">{IC[k]}</svg>'
marca = re.search(r'<div class="topo">\s*<img src="([^"]+)"', h).group(1)
abas = [("aDash", "dash", "Resumo", ""), ("aAtu", "atu", "Apostas", ""), ("aCen", "cen", "Central", '<span class="qt" id="nCen"></span>'),
        ("aViv", "viv", "Ao vivo", '<span id="nViv"></span><span class="ponto"></span>'), ("aJog", "jog", "Jogos do dia", ""),
        ("aAna", "ana", "Análise", ""), ("aBan", "ban", "Bancas", ""), ("aRob", "rob", "Robô", "")]
novo = f'<nav class="abas" aria-label="Menu"><div class="marca"><img src="{marca}" alt="">Cúpula Track</div>'
novo += "".join(f'<button id="{i}">{svg(k)}{n}{x}</button>' for i, k, n, x in abas) + "</nav>"
novo += '\n  <nav class="rodape" aria-label="Menu do celular">'
for k, i, n in (("dash", "aDash", "Resumo"), ("atu", "aAtu", "Apostas"), ("cen", "aCen", "Central"), ("viv", "aViv", "Ao vivo"), ("mais", "", "Mais")):
    faz = f"$('{i}').click();scrollTo(0,0)" if i else "$('dMais').showModal()"
    novo += f'<button data-a="{k}" onclick="{faz}">{svg(k)}{n}' + ('<span class="qt" id="rCen"></span>' if k == "cen" else "") + "</button>"
novo += "</nav>"
m = re.search(r'<div class="abas"><button id="aDash">.*?</div>(?=\n)', h)
if not m:
    sys.exit("PAROU: menu não encontrado")
h = h.replace(m.group(0), novo)
mais = '<dialog id="dMais"><div class="mais">'
for i, k, n in (("aJog", "jog", "Jogos do dia"), ("aAna", "ana", "Análise"), ("aBan", "ban", "Bancas"), ("aRob", "rob", "Robô")):
    mais += f"<button onclick=\"$('dMais').close();$('{i}').click();scrollTo(0,0)\">{svg(k)}{n}</button>"
IC.update(conta='<circle cx="12" cy="8" r="4"/><path d="M4 20c1-4 4-6 8-6s7 2 8 6"/>', tema='<path d="M20 14A8 8 0 1 1 10 4a6.500 6.500 0 0 0 10 10z"/>', uni='<path d="M7 4v16M3 8l4-4 4 4M17 20V4M13 16l4 4 4-4"/>', fecha='<path d="M6 6l12 12M18 6L6 18"/>')
for i, k, n in (("bConta", "conta", "Conta e unidade"), ("bTema", "tema", "Trocar tema"), ("bUni", "uni", "Trocar entre R$ e unidades")):
    mais += f"<button onclick=\"$('dMais').close();$('{i}').click()\">{svg(k)}{n}</button>"
mais += "<button onclick=\"$('dMais').close()\">" + svg("fecha") + "Fechar</button></div></dialog>\n"
troca('<dialog id="dMas">', mais + '<dialog id="dMas">')
troca('id="bNova">+ Nova aposta<', 'id="bNova">+ Nova aposta<')

# ---------- código
entre("function pintaCentral() {", "function pintaJogos() {", "")
logos = json.loads((AQUI / "logos.json").read_text(encoding="utf-8"))
troca('/* ao vivo: o pedido fica pendurado', "const LOGOS = " + json.dumps(logos, separators=(",", ":")) + ";\n"
      + (AQUI / "codigo.js").read_text(encoding="utf-8") + "/* ao vivo: o pedido fica pendurado")
troca('TODAS = [], aba = "atu"', 'TODAS = [], aba = "dash"')
troca('aba = "dash"; if (per === "criadas" || per === "hoje") per = "mes"; pinta();', 'aba = "dash"; if (per === "criadas") per = "hoje"; pinta();')
troca("  marcaFiltros();\n  if (aba === \"ban\")", "  marcaFiltros(); marcaMenu();\n  if (aba === \"ban\")")
# resumo: topo novo, linha do dia e tabela antes dos blocos que já existiam
troca('const G = el("div", "dg"); S.replaceChildren(K, G);', 'const G = el("div", "dg"); K.firstChild && K.children[2] && K.children[2].remove(); S.replaceChildren(...[resumoTopo(l), linhaDoDia(), resumoTabela(l), K, G].filter(Boolean));')
# logos nas telas que já existiam
troca('      if (c.k === "casa") { const oc = outras(b), ct = contas(b); if (oc || ct) { td.replaceChildren(...[oc, ct].filter(Boolean));',
      '      if (c.k === "casa" && b.casa) td.replaceChildren(comLogo(b.casa));\n'
      '      if (c.k === "casa") { const oc = outras(b), ct = contas(b); if (oc || ct) { const cx = el("span", "comlg"), qd = el("span"); qd.append(...[oc, ct].filter(Boolean)); cx.append(logoCasa(b.casa), qd); td.replaceChildren(cx);')
troca('a.append(caixa(b), m); const p = el("div", "b")', 'a.append(caixa(b), logoCasa(b.casa, "g"), m); const p = el("div", "b")')
troca('av = el("span", "av", x.casa.replace(/[^A-Za-z0-9]/g, "").slice(0, 2).toUpperCase() || "?");', 'av = logoCasa(x.casa, "g");')
troca('const sm = el("small", "", [b.mercado, b.casa, b.tipster].filter(Boolean).join(" · ")), it = abrirTip(b);',
      'const sm = el("small", "", [b.mercado, b.casa, b.tipster].filter(Boolean).join(" · ")), it = abrirTip(b); if (b.casa) sm.prepend(logoCasa(b.casa, "p"), " ");')
troca('const r = el("tr"); r.append(el("td", "", br(x)),', 'const r = el("tr"), n1 = el("td"); n1.append(por === "casa" ? comLogo(x) : br(x)); r.append(n1,')
troca('a.append(el("b", "", x.k), el("b", cor(x.lu), sn(x.lu)));', 'a.append(t === "Resumo por casa" ? comLogo(x.k) : el("b", "", x.k), el("b", cor(x.lu), sn(x.lu)));')
troca('t = el("div"); t.append(el("b", "", casa), el("small", "", ` ${l.length} conta', 't = el("div", "comlg"); t.append(logoCasa(casa), el("b", "", casa), el("small", "", ` ${l.length} conta')

troca('d.append(x, el("small", "", [quando(b.quando).slice(-5), b.jogo, b.mercado].filter(Boolean).join(" · "))); q.append(d); });',
      'const sm = el("small", "", [quando(b.quando).slice(-5), b.jogo, b.mercado].filter(Boolean).join(" · ")); if (b.casa) sm.prepend(logoCasa(b.casa, "p"), " "); d.append(x, sm); q.append(d); });')

Path(sys.argv[2]).write_bytes((h.replace("\n", "\r\n") if crlf else h).encode("utf-8"))
print("ok", len(h))
