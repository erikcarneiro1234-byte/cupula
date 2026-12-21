/* ---------- 21/12: visual novo (Modelo 1 + linha do dia) ---------- */
/* logo de cada casa (imagens dentro da página; casa sem logo = iniciais na cor dela) */
const LOGO_AP = {bulls:"bullsw", luck:"luckvolt", trunfo:"trunfobet", trunfopt:"trunfobet", tunfobet:"trunfobet", finta:"fintabet", fintawin:"fintabet", ivi:"ivibet", poly:"polymarket", vegabet:"vega", velvet:"velvetspin", auge:"augebet",
  golazo44:"golazo", bingo:"bingoemcasa", bet25margemzero:"bet25", betarobet:"betaro", botafica:"botaficha", kalahi:"kalshi", sporttsbetting:"sportsbetting", sportsberting:"sportsbetting", sportsbettingag:"sportsbetting", betonlineag:"betonline"};
function logoCasa(nome, cls) {
  const k = chC(nome || ""), s = el("span", "lg" + (cls ? " " + cls : "")), d = LOGOS[LOGO_AP[k] || k]; s.setAttribute("aria-hidden", "true");
  if (d) { const i = el("img"); i.src = "data:image/webp;base64," + d; i.alt = ""; s.append(i); }
  else { s.textContent = (nome || "?").replace(/[^A-Za-z0-9]/g, "").slice(0, 2).toUpperCase() || "?"; s.style.background = corCasa(nome || "?"); }
  return s;
}
const comLogo = (nome, cls, txt) => { const x = el("span", "comlg"); x.append(logoCasa(nome, cls), el("span", "", txt == null ? nome : txt)); return x; };
/* "Mais de 2,5" ou "Sim" sozinho não diz nada: leva o mercado junto */
const nomeAposta = b => (b.robo ? "🤖 " : "") + (b.mercado && /^(sim|n[aã]o|mais|menos|over|under|[+-]?\d)/i.test(b.aposta || "") ? /^sim$/i.test(b.aposta) ? b.mercado : `${b.mercado}: ${b.aposta}` : b.aposta || "");
/* "Jogador - Fulano (CHE) Total de Chutes: Mais de 1,5" -> mercado "Total de Chutes", seleção "Fulano: mais de 1,5" */
function partesAposta(t) {
  t = String(t || ""); const i = t.lastIndexOf(": "); if (i < 1) return ["", t];
  const m = t.slice(0, i).trim(), s = t.slice(i + 2).trim(), j = m.match(/^Jogador(?:a)?\s*-\s*(.+?)\s*\([^)]{2,4}\)\s*(.+)$/);
  return j ? [j[2], /^sim$/i.test(s) ? j[1] : `${j[1]}: ${s.charAt(0).toLowerCase() + s.slice(1)}`] : /^sim$/i.test(s) ? ["", m] : [m, s];
}
function comecaEm(t) {
  if (!t) return ["", false];
  const d = new Date(comHora(t)), f = (d - Date.now()) / 6e4, k = dia(d), h = quando(d).slice(-5);
  const q = k === dia(Date.now()) ? "Hoje" : k === dia(Date.now() + 864e5) ? "Amanhã" : brDia(k), perto = f > 0 && f < 180;
  return [`${q} ${h}` + (perto ? `, em ${f < 60 ? Math.ceil(f) + " min" : Math.floor(f / 60) + "h" + String(Math.floor(f % 60)).padStart(2, "0")}` : ""), perto];
}
function botoesConta(cls, T, tem, muda) {
  const g = el("div", "ctas" + (cls ? " " + cls : "")), l = T.map(c => {
    const x = el("button", "cta"), p = el("i"); p.style.background = c.cor; x.type = "button"; x.title = c.nome;
    x.append(p, el("span", "", c.nome)); x.onclick = () => muda(c.id); g.append(x); return [x, c.id]; });
  g.acerta = () => l.forEach(([x, i]) => x.setAttribute("aria-pressed", String(tem(i)))); g.acerta(); return g;
}
function acoesNova(x, m) {
  const a = el("div", "acb"), ok = el("button", "ok" + (m.size ? " vai" : ""), m.size ? `Peguei em ${m.size}, ${rsR(m.size * 50).replace(",00", "")}` : "Escolha as contas"), no = el("button", "", "Não peguei");
  ok.type = no.type = "button";
  ok.onclick = async () => { if (!m.size) return avisa("Toque nas contas em que pegou"); ok.disabled = true;
    if (await faz("so_pegar", {chave:x.chave, origem:x.origem, lista:[...m]}, `Planilhada em ${m.size} conta${m.size > 1 ? "s" : ""}`)) delete CEN_SEL[x.id]; ok.disabled = false; };
  no.onclick = () => faz("so_fora", {id:x.id}, "Tirei da lista"); a.append(ok, no); return a;
}
const CEN_AB = new Set(), CEN_PL = new Set();  /* o que a pessoa abriu na Central */
const selNova = x => CEN_SEL[x.id] || (CEN_SEL[x.id] = new Set()), contasAtivas = c => contasDe(c).filter(z => z.ativa !== false), novasSO = () => (D && D.so_novas) || [];
const vira = (S, i) => S.has(i) ? S.delete(i) : S.add(i);
function oddNova(x) { const o = el("div", "bil-o"); o.append(el("b", "", dec(x.odd || 0, 2))); if (x.era) o.append(el("small", "", "era " + dec(x.era, 2))); return o; }
function cartaoNova(x, aberto) {
  const k = el("div", "bil" + (aberto ? "" : " fec")), a = el("div", "bil-a"), m = el("div", "bil-m"), tx = el("div"), [me, se] = partesAposta(x.aposta), [q, ja] = comecaEm(x.inicio);
  if (!aberto) {
    tx.append(el("strong", "", se), el("small", "", [me, x.casa, x.jogo, q].filter(Boolean).join(", "))); m.append(logoCasa(x.casa, "g"), tx, oddNova(x)); a.append(m); k.append(a);
    k.tabIndex = 0; k.setAttribute("role", "button"); k.onclick = () => { CEN_AB.add(x.id); pintaCentral(); }; k.onkeydown = e => { if (e.key === "Enter") k.onclick(); }; return k;
  }
  const t = el("div", "bil-t"); t.append(comLogo(x.casa), el("span", ja ? "ja" : "", q));
  if (me) tx.append(el("small", "", me)); tx.append(el("strong", "", se), el("small", "", x.jogo || "")); m.append(tx, oddNova(x)); a.append(t, m);
  const p = el("div", "pic"); p.append(el("i"));
  const c = el("div", "bil-c"), T = contasAtivas(x.casa), S = selNova(x), pg = el("div", "bil-p"), td = el("button", "lk", "Todas"); td.type = "button";
  td.onclick = () => { T.forEach(z => S.add(z.id)); pintaCentral(); };
  pg.append(el("span", "", "Em quais contas pegou?"), td);
  c.append(pg, botoesConta("", T, i => S.has(i), i => { vira(S, i); pintaCentral(); }), acoesNova(x, S)); k.append(a, p, c); return k;
}
function linhaPlanilhada(b) {
  const T = contasAtivas(b.casa), ids = T.map(c => c.id), k = el("div", "pla"), bt = el("button"), tx = el("div"), v = el("div", "vl"), vt = el("span"), ps = el("div", "pips");
  const pi = ids.map(() => { const i = el("i"); ps.append(i); return i; }); vt.setAttribute("aria-live", "polite"); v.append(vt, ps); bt.type = "button";
  tx.append(el("b", "", b.mercado && b.aposta && !b.aposta.includes(b.mercado) ? `${b.mercado}: ${b.aposta}` : b.descricao || b.aposta || ""),
    el("small", "", [`${b.casa} a ${dec(b.odd || 0, 2)}`, b.jogo, b.inicio ? comecaEm(b.quando)[0] : "", b.tipster].filter(Boolean).join(", ")));
  bt.append(logoCasa(b.casa, "g"), tx, v);
  const ab = el("div", "ab"), tem = () => pendCentral.get(b.id)?.lista || contasDaAposta(b), mudar = l => { marcarCentral(b.id, l, b.casa); acerta(); };
  const g = botoesConta("", T, i => tem().includes(i), i => { const at = tem(); mudar(ids.filter(z => at.includes(z) !== (z === i))); });
  const td = el("button", "lk", "Marcar todas"); td.type = "button"; td.onclick = () => mudar(ids.slice()); ab.append(g, td);
  function acerta() { const at = tem(); g.acerta(); pi.forEach((i, n) => i.className = at.includes(ids[n]) ? "on" : ""); vt.textContent = pendCentral.has(b.id) ? "Salvando…" : rs(b.valor || 0); ps.title = `${at.length} de ${T.length} contas`; }
  const abre = () => { ab.hidden = !CEN_PL.has(b.id); bt.setAttribute("aria-expanded", String(!ab.hidden)); };
  bt.onclick = () => { vira(CEN_PL, b.id); abre(); }; abre(); acerta(); k.append(bt, ab); return k;
}
function pintaCentral() {
  const L = $("cLista"), agora = Date.now(), NV = novasSO(), P = [], largo = innerWidth > 760;
  const ab = AP.filter(b => b.status === "pendente" && !b.excluida && contasAtivas(b.casa).length > 1 && (!b.inicio || new Date(comHora(b.quando)).getTime() > agora - 3 * 36e5))
    .sort((x, y) => (y.criada || "").localeCompare(x.criada || "")).slice(0, 80);
  marcaMenu(); $("cInfo").textContent = "";
  if (!ab.length && !NV.length) { L.replaceChildren(el("div", "vazio", "Nenhuma superodd nova nem aposta aberta em casa com várias contas. As superodds do Envios aparecem aqui sozinhas.")); return; }
  const tit = (t, s) => { const h = el("div", "tith"); h.append(el("h2", "", t), el("span", "", s)); return h; };
  if (NV.length) { const B = el("div", "bils"), nenhuma = !NV.some(x => CEN_AB.has(x.id)); NV.forEach((x, i) => B.append(cartaoNova(x, largo || CEN_AB.has(x.id) || (nenhuma && !i)))); P.push(tit("Superodds novas", `${NV.length} para conferir`), B); }
  if (ab.length) { const B = el("div"); ab.forEach(b => B.append(linhaPlanilhada(b))); P.push(tit("Já planilhadas", `${ab.length} aberta${ab.length > 1 ? "s" : ""}, ${rs(ab.reduce((z, b) => z + (b.valor || 0), 0))}`), B); }
  L.replaceChildren(...P);
}
/* resumo: lucro grande, gráfico do mês, superodds novas do lado, linha do dia */
const TIT = {dash:"Resumo", atu:"Apostas", cen:"Central", viv:"Ao vivo", jog:"Jogos do dia", ana:"Análise", ban:"Bancas", rob:"Robô"};
const NLU = {hoje:"Lucro de hoje", ontem:"Lucro de ontem", amanha:"Amanhã", "7":"Lucro em 7 dias", mes:"Lucro do mês", tudo:"Lucro total", datas:"Lucro no período", criadas:"Lucro das últimas"};
const inteiro = t => t.replace(/,00(?=u?$)/, "");
function graficoArea(fim) {
  const dias = somaPor(fim, b => dia(b.quando)).sort((a, b) => a.k < b.k ? -1 : 1); if (dias.length < 2) return null;
  const cel = innerWidth < 760, W = cel ? 380 : 800, H = cel ? 170 : 230, E = 52, B = 22; let ac = 0;
  const ys = [0, ...dias.map(d => ac += d.lu)], t = escala(Math.min(...ys), Math.max(...ys)), a = t[0], z = t[t.length - 1], n = ys.length;
  const x = i => 4 + i * (W - E - 12) / (n - 1), y = v => 8 + (H - B - 12) * (1 - (v - a) / ((z - a) || 1)), s = sv("svg", {viewBox:`0 0 ${W} ${H}`, role:"img", "aria-label":"Lucro acumulado " + sn(ac)});
  t.forEach(v => { s.append(sv("line", {x1:0, x2:W - E, y1:y(v), y2:y(v), style:`stroke:var(${v === 0 ? "--forte" : "--borda"})`})); const q = sv("text", {x:W, y:y(v) + 4, "text-anchor":"end"}); q.textContent = curto(v); s.append(q); });
  const p = ys.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "), c = ac >= 0 ? "--verde" : "--vermelho";
  s.append(sv("polygon", {points:`${x(0)},${y(0)} ${p} ${x(n - 1)},${y(0)}`, style:`fill:var(${c});opacity:.13`}), sv("polyline", {points:p, fill:"none", style:`stroke:var(${c})`, "stroke-width":2.5, "stroke-linejoin":"round"}),
    sv("circle", {cx:x(n - 1), cy:y(ac), r:5, style:`fill:var(${c});stroke:var(--bg)`, "stroke-width":2}));
  const k = cel ? 3 : 5; [...new Set(Array.from({length:k}, (_, i) => Math.round(i * (dias.length - 1) / (k - 1))))].forEach((i, o, l) => {
    const q = sv("text", {x:o ? x(i + 1) : 0, y:H - 3, "text-anchor":o ? o === l.length - 1 ? "end" : "middle" : "start"}); q.textContent = brDia(dias[i].k); s.append(q); });
  return s;
}
function resumoTopo(l) {
  const so = (x, f) => x.reduce((z, b) => z + (f(b) || 0), 0), fim = l.filter(b => b.lucro != null).sort((a, b) => new Date(a.quando) - new Date(b.quando)), pe = l.filter(b => b.status === "pendente");
  const lu = so(fim, b => b.lucro), g = fim.filter(b => b.lucro > .004).length, r = fim.filter(b => b.lucro < -.004).length, pouco = ["hoje", "ontem", "amanha", "criadas"].includes(per);
  const mes = pouco ? AP.filter(b => b.lucro != null && naJanela(b, "mes") && passa(b, F)) : fim, H = el("div", "her"), E = el("div"), li = el("div", "lin");
  li.append(el("div", "lu " + cor(lu), sn(lu)), el("span", "", outra(fim, "l", 1)), el("span", "", [`${g} green`, `${r} red`, pe.length ? `${pe.length} aberta${pe.length > 1 ? "s" : ""}` : "", `ROI ${pct(lu, so(fim, b => b.valor))}`].filter(Boolean).join(", ")));
  E.append(el("div", "rot", NLU[per] || "Lucro"), li);
  const fx = el("div", "fxd"), ult = fim.slice(-60);
  [...ult.map(b => b.lucro > .004 ? "g" : b.lucro < -.004 ? "r" : ""), ...pe.slice(0, 60 - ult.length).map(() => "")].forEach(c => fx.append(el("i", c))); if (fx.childElementCount) E.append(fx);
  const gr = graficoArea(mes), pg = el("div", "peg"), lm = so(mes, b => b.lucro), todasP = AP.filter(b => b.status === "pendente"); if (gr) E.append(gr);
  if (pouco) { const m = el("span"); m.append("Mês: ", el("b", "", sn(lm)), `, ROI ${pct(lm, so(mes, b => b.valor))}`); pg.append(m); }
  pg.append(el("span", "", `Em aberto: ${rs(so(todasP, b => b.valor))} em ${todasP.length} aposta${todasP.length === 1 ? "" : "s"}`)); E.append(pg); H.append(E);
  const NV = novasSO(); if (!NV.length) { H.classList.add("so"); return H; }
  const N = el("div", "nvp"), h = el("header"), lk = el("button", "lk", NV.length > 2 ? `Ver as ${NV.length}` : "Abrir Central"); lk.onclick = () => $("aCen").click(); h.append(el("span", "", "Superodds novas"), lk); N.append(h);
  NV.slice(0, 2).forEach(x => {
    const k = el("div", "mini"), m = el("div", "bil-m"), t = el("div"), [me, se] = partesAposta(x.aposta), S = selNova(x), o = oddNova(x), s = el("strong", "", se);
    o.firstChild.style.fontSize = "25px"; s.style.fontSize = "15px"; t.append(s, el("small", "", [me, x.jogo, comecaEm(x.inicio)[0]].filter(Boolean).join(", "))); m.append(logoCasa(x.casa, "g"), t, o);
    k.append(m, botoesConta("cur", contasAtivas(x.casa), i => S.has(i), i => { vira(S, i); pinta(); }), acoesNova(x, S)); N.append(k); });
  H.append(N); return H;
}
let LDX = null;  /* onde a pessoa deixou a linha do dia rolada */
function linhaDoDia() {
  const agora = Date.now(), hj = dia(agora), D0 = per === "ontem" ? dia(agora - 864e5) : per === "amanha" ? dia(agora + 864e5) : hj, zero = +new Date(D0 + "T00:00:00-03:00");
  const l = AP.filter(b => b.quando && dia(b.quando) === D0 && passa(b, F)).sort((a, b) => new Date(a.quando) - new Date(b.quando)), nv = novasSO().filter(x => dia(x.inicio) === D0);
  if (!l.length && !nv.length) return null;
  const val = b => b.lucro != null ? inteiro(sn(b.lucro)) : b.valor ? inteiro(rs(b.valor)) : "—", hora = t => quando(t).slice(-5), nome = nomeAposta;
  const S = el("div", "ldia"), h = el("div", "tith"); h.append(el("h2", "", D0 === hj ? "Linha do dia" : "Linha do dia " + brDia(D0)), el("span", "", `${l.length} aposta${l.length === 1 ? "" : "s"}` + (nv.length ? `, ${nv.length} nova${nv.length > 1 ? "s" : ""}` : ""))); S.append(h);
  const abreCen = x => { CEN_AB.clear(); CEN_AB.add(x.id); $("aCen").click(); scrollTo(0, 0); };
  if (innerWidth <= 760) {
    const V = el("div", "ldv"), it = [...l.map(b => ({t:+new Date(b.quando), b})), ...nv.map(x => ({t:+new Date(x.inicio), x}))].sort((a, b) => a.t - b.t);
    const linha = ({b, x}) => { const r = el("button", "ldl" + (x ? " nova" : "")), t = el("div"); r.type = "button";
      if (x) { const [me, se] = partesAposta(x.aposta); t.append(el("b", "", se), el("small", "", ["Nova", me, x.jogo].filter(Boolean).join(", "))); r.append(el("time", "", hora(x.inicio)), logoCasa(x.casa), t, el("strong", "", dec(x.odd || 0, 2))); r.onclick = () => abreCen(x); }
      else { t.append(el("b", "", nome(b)), el("small", "", [nome(b).includes(b.mercado || "") ? "" : b.mercado, b.jogo, odd(b.odd) && "a " + odd(b.odd)].filter(Boolean).join(", "))); r.append(el("time", "", b.inicio ? hora(b.quando) : "—"), logoCasa(b.casa), t, el("strong", cor(b.lucro || 0), val(b))); r.onclick = () => abrirStatus(b); }
      return r; };
    const seg = (n, a, extra, lim) => { if (!a.length) return; const t = el("h3", "", n); if (extra) t.append(extra); V.append(t, ...a.slice(0, lim).map(linha));
      if (a.length > lim) { const m = el("button", "lk", `Ver todas as ${a.length}`); m.onclick = () => $("aAtu").click(); V.append(m); } };
    const ab = it.filter(i => i.x || i.b.lucro == null), fim = it.filter(i => i.b && i.b.lucro != null).reverse(), lu = fim.reduce((z, i) => z + i.b.lucro, 0);
    seg("Em jogo", ab.filter(i => i.t <= agora), null, 12); seg("Depois", ab.filter(i => i.t > agora), null, 12); seg("Já foram", fim, el("span", cor(lu), sn(lu)), 8); S.append(V); return S;
  }
  /* PC: trilho de horas; apostas do mesmo jogo ficam no mesmo cartão */
  const G = new Map(); l.forEach(b => { const k = b.quando + "|" + sem(b.jogo); if (!G.has(k)) G.set(k, {t:b.quando, jogo:b.jogo, l:[]}); G.get(k).l.push(b); });
  const C = [...G.values(), ...nv.map(x => ({t:x.inicio, jogo:x.jogo, x}))].map(g => ({...g, h:(new Date(g.t) - zero) / 36e5, a:36 + 25 * (g.x ? 1 : Math.min(g.l.length, 5) + (g.l.length > 5 ? 1 : 0))})).sort((a, b) => a.h - b.h);
  const ha = (agora - zero) / 36e5, eHj = D0 === hj, ini = Math.floor(Math.min(C[0].h, eHj ? ha : 99)), ult = Math.max(C[C.length - 1].h, eHj ? ha : 0), CW = 216, X = v => 26 + (v - ini) * 128, R = el("div", "ldr"), T = el("div", "ldt"), postos = [];
  C.forEach(g => { g.x0 = X(g.h); g.y0 = 34;
    postos.filter(p => p.x0 < g.x0 + CW + 8 && g.x0 < p.x0 + CW + 8).sort((a, b) => a.y0 - b.y0).forEach(p => { if (g.y0 + g.a + 8 > p.y0 && g.y0 < p.y0 + p.a + 8) g.y0 = p.y0 + p.a + 8; }); postos.push(g); });
  const W = X(ult) + CW + 20, H = Math.max(...postos.map(p => p.y0 + p.a)) + 10; T.style.cssText = `width:${W}px;height:${H}px`;
  for (let v = ini; X(v) < W && v <= 30; v++) { const u = el("u"), m = el("small", "", `${v % 24}h`); u.style.left = m.style.left = X(v) + "px"; if (!eHj || Math.abs(X(v) - X(ha) + 10) > 40) T.append(m); T.append(u); }
  if (eHj) { const a = el("i", "ag"), r = el("span", "agr", hora(agora)); a.style.left = X(ha) - 1 + "px"; r.style.left = X(ha) + "px"; T.append(a, r); }
  C.forEach(g => { const c = el("div", "ldc" + (g.x ? " nova" : "")), t = el("h4"), vivo = g.l && g.l.some(b => VIVO.vivo[b.id]); c.style.cssText = `left:${g.x0}px;top:${g.y0}px;height:${g.a}px`;
    t.append(el("span", "", g.jogo || "Sem jogo"), vivo ? el("em", "", "ao vivo") : el("span", "", hora(g.t))); t.title = g.jogo || ""; c.append(t);
    const lin = (casa, tx, v, cl, f, ti) => { const b = el("button"); b.type = "button"; b.title = ti; b.append(logoCasa(casa, "p"), el("span", "", tx), el("b", cl, v)); b.onclick = f; c.append(b); };
    if (g.x) lin(g.x.casa, partesAposta(g.x.aposta)[1], dec(g.x.odd || 0, 2), "", () => abreCen(g.x), "Superodd nova: " + g.x.aposta);
    else { g.l.slice(0, 5).forEach(b => lin(b.casa, nome(b), val(b), cor(b.lucro || 0), () => abrirStatus(b), [b.mercado, b.aposta, b.casa, odd(b.odd), b.tipster].filter(Boolean).join(", ")));
      if (g.l.length > 5) { const m = el("button", "", `mais ${g.l.length - 5}`); m.type = "button"; m.onclick = () => { $("busca").value = g.jogo || ""; $("aAtu").click(); }; c.append(m); } }
    T.append(c); });
  R.append(T); S.append(R); const alvo = LDX && LDX[0] === D0 ? LDX : null;
  requestAnimationFrame(() => { if (alvo) { R.scrollLeft = alvo[1]; R.scrollTop = alvo[2]; } else if (eHj) R.scrollLeft = Math.max(0, X(ha) - R.clientWidth * .35); R.onwheel = R.onpointerdown = () => R.onscroll = () => LDX = [D0, R.scrollLeft, R.scrollTop]; });
  return S;
}
function resumoTabela(l) {
  if (!l.length || innerWidth <= 760) return null;
  const S = el("div"), h = el("div", "tith"), lk = el("button", "lk", `Ver todas (${l.length})`), Q = el("div", "res5"), t = el("table"), th = el("thead"), tr = el("tr"), tb = el("tbody"); lk.onclick = () => $("aAtu").click(); h.append(el("h2", "", "Últimas apostas"), lk);
  [["Hora"], ["Aposta"], ["Jogo"], ["Casa"], ["Odd", 1], ["Valor", 1], ["Resultado", 1]].forEach(([n, d]) => tr.append(el("th", d ? "d" : "", n))); th.append(tr);
  [...l].sort((a, b) => new Date(b.quando) - new Date(a.quando)).slice(0, 10).forEach(b => {
    const r = el("tr"), q = (c, x) => { const d = el("td", c); d.append(x); r.append(d); return d; }, k = dia(b.quando);
    q("", b.inicio ? (k === dia(Date.now()) ? "" : brDia(k) + " ") + quando(b.quando).slice(-5) : "—"); q("", el("b", "", nomeAposta(b))).title = [b.mercado, b.aposta].filter(Boolean).join(": ");
    q("", b.jogo || "—"); q("", comLogo(b.casa || "Sem casa")); q("d", el("b", "", odd(b.odd) || "—")); q("d", b.valor ? rs(b.valor) : "—"); q("d", el("b", b.lucro != null ? cor(b.lucro) : "esp", b.lucro != null ? sn(b.lucro) : NST[b.status]));
    r.onclick = () => abrirStatus(b); tb.append(r); });
  t.append(th, tb); Q.append(t); S.append(h, Q); return S;
}
function marcaMenu() {
  document.body.dataset.aba = aba;
  document.querySelector(".topo h1").textContent = TIT[aba] || "Cúpula Track"; const n = novasSO().length; ["nCen", "rCen"].forEach(i => $(i).textContent = n || "");
  document.querySelectorAll(".rodape [data-a]").forEach(b => { const o = b.dataset.a === aba || (b.dataset.a === "mais" && ["jog", "ana", "ban", "rob"].includes(aba)); b.classList.toggle("on", o); if (o) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
}
