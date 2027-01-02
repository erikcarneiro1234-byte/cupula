const reais = v => Number(v).toFixed(2).replace(".", ",").replace(",00", "");
{
const API = "/cliente/api";
const $ = i => document.getElementById(i);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ini = n => n.replace(/[^A-Za-z0-9 ]/g, "").split(" ").map(x => x[0]).join("").slice(0, 2).toUpperCase();
const lg = n => LOGOS[n] ? `<img class="lg" src="data:image/webp;base64,${LOGOS[n]}" alt="">` : `<div class="ini" style="background:#3a4a42">${ini(n)}</div>`;
let tgManual = false, EU = null, ADM = null, modo = "teste", janelaCasa = null, TGL = null, tgPasso = "tel";

function evResumo() {   // 30/12 (dono): caixinha fechada mostra só o resumo das casas marcadas
  const r = $("evResumo"); if (!r) return;
  const m = [...document.querySelectorAll("[data-evc]")].filter(x => x.checked).map(x => x.closest("label").textContent.replace("(não conectada)", "").trim());
  r.textContent = m.length ? `🏠 ${m.length} casa${m.length > 1 ? "s" : ""}: ${m.join(", ")}` : "Nenhuma casa marcada — toque para escolher";
}

async function api(rota, corpo) {
  const r = await fetch(API + rota, corpo === undefined ? {credentials: "same-origin"} :
    {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo)});
  let j = {};
  try { j = await r.json(); } catch (e) {}
  if (!r.ok) throw Object.assign(new Error(j.erro || ("erro " + r.status)), {cod: r.status});
  return j;
}

function abas() {
  const a = [["inicio","Início"],["casas","Casas"],["grupos","Grupos"],["ev","⚡ EV+"],["filtros","🎯 Filtros"],["valores","Valores"]];
  if (EU && EU.admin) a.push(["problemas","🚨 Problemas"],["clientes","Clientes"],["eventos","Atividade"]);
  return a;
}
function nav() {
  if (!EU) { document.querySelectorAll("main>section").forEach(s => s.hidden = s.id !== "s-entrar"); $("nav").innerHTML = ""; return; }
  const a = abas(), cur = (location.hash || "").slice(1), atual = a.some(x => x[0] === cur) ? cur : "inicio";
  $("nav").innerHTML = a.map(([k, t]) => `<a href="#${k}" class="${k === atual ? "on" : ""}">${t}</a>`).join("");
  document.querySelectorAll("main>section").forEach(s => s.hidden = s.id !== "s-" + atual);
  if (atual === "clientes" || atual === "eventos") carregarAdm();
  if (atual === "problemas") carregarProblemas();
}

function contasAviso(e) {   // 30/12 (Bika: 0,65% entrou em 10 contas): mostra quanto sai de verdade
  const n = Math.max(0, ...(e.casas || []).map(k => +k.contas || 1)), cheio = $("contasValor").value === "cheio", u = +e.config.unidade || 100;
  $("contasAviso").textContent = n < 2 ? "" : cheio
    ? `⚠️ Cada tip sai repetida: com ${n} contas, uma tip de R$ ${u} vira R$ ${u * n} no total (até o seu máximo por aposta, somando as contas).`
    : `O valor da tip é o total. Exemplo: tip de R$ 120 com limite de R$ 50 por conta vai em 3 contas (50 + 50 + 20).`;
}
// 31/12 (Victor): e-mail e senha salvos (cifrados no servidor; a página nunca recebe de volta) -> o robô entra sozinho quando a conta cai
const lgAberto = new Set();
function lgHtml(c) {
  if (!c.lg_pode) return "";
  const g = c.lg, st = 'style="font-size:13px;margin:8px 0 0"';
  if (lgAberto.has(c.k)) return `<form data-lgform="${c.k}" style="display:grid;gap:8px;margin-top:10px">
    <label class="campo">E-mail da ${esc(c.n)}<input type="text" name="email" autocomplete="off" autocapitalize="none" spellcheck="false" required></label>
    <label class="campo">Senha da ${esc(c.n)}<input type="password" name="senha" autocomplete="new-password" required></label>
    <p class="suave" style="font-size:13px;margin:0">🔒 <b>Ao salvar, o seu e-mail e a sua senha ficam guardados, criptografados, no servidor da Cúpula.</b> Só o robô usa, para entrar nesta casa quando a conta cair. Você pode apagar quando quiser em "Apagar login". Se a casa recusar, ele tenta uma vez só e avisa você.</p>
    <div style="display:flex;gap:8px"><button class="b b1" type="submit">Salvar e entrar</button><button class="b b3" type="button" data-lgcancela="${c.k}">Cancelar</button></div></form>`;
  if (!g) return `<button class="b b3" data-lgabre="${c.k}" style="margin-top:8px;width:100%">🔐 Deixar o robô entrar sozinho</button>`;
  const txt = g.estado === "ok" ? "🔐 Login guardado criptografado: se a conta cair, o robô entra de novo. Dá para apagar quando quiser." : g.estado === "parado" ? `⚠️ O robô não entrou: ${esc(g.motivo)}. Ele parou de tentar.` : "🔐 Entrando na sua conta… leva até 1 minuto.";
  return `<p class="suave" ${st}>${txt}</p><div style="display:flex;gap:8px;margin-top:6px">${g.estado === "ok" || g.estado === "parado" ? `<button class="b b3" data-lgabre="${c.k}">${g.estado === "ok" ? "Trocar login" : "Salvar de novo"}</button>` : ""}<button class="b b3" data-lgapaga="${c.k}">Apagar login</button></div>`;
}
document.addEventListener("submit", async ev => {
  const f = ev.target, k = f.dataset && f.dataset.lgform; if (!k) return;
  ev.preventDefault();
  const corpo = {casa: k, email: f.email.value, senha: f.senha.value}; f.senha.value = "";
  try { EU = await api("/login_salvar", corpo); lgAberto.delete(k); tudo(); } catch (e) { alert(e.message); }
});
setInterval(async () => {   // enquanto o robô está entrando, o cartão se atualiza sozinho
  if (!EU || document.hidden || lgAberto.size || !EU.casas.some(c => c.lg && /pedido|entrando/.test(c.lg.estado))) return;
  try { EU = await api("/eu"); tudo(); } catch (e) {}
}, 5000);

function tudo() {
  const e = EU, nc = new Set(e.casas.filter(c => c.estado === "ok").map(c => c.k.split("~")[0])).size, ng = e.tg_grupos.length + e.grupos.filter(g => g.on).length;
  $("quem").textContent = e.nome + (e.admin ? " · dono" : "");
  $("ola").textContent = "Olá, " + e.nome.split(" ")[0] + ".";
  $("botBox").innerHTML = e.bot ? `<div class="lin" style="gap:12px"><div style="flex:1"><h3>🤖 Bot do Telegram ligado</h3><p class="suave" style="font-size:14px">As suas apostas chegam no @Cupulauto_bot. Mande /menu lá para ligar/desligar casas ou pausar o robô.</p></div><a class="b b2" href="https://t.me/Cupulauto_bot" target="_blank" rel="noopener">Abrir</a></div>`
    : `<div class="lin" style="gap:12px"><div style="flex:1"><h3>🤖 Ligue o bot do Telegram</h3><p class="suave" style="font-size:14px">Receba cada aposta no celular e ligue/desligue as casas por um menu.</p></div><button class="b b1" id="botLigar">Ligar o bot</button></div>`;
  modo = e.config.modo;
  $("modoTag").textContent = modo === "real" ? "● REAL" : "● TESTE";
  $("modoTag").className = "tag " + (modo === "real" ? "t-ok" : "t-av");
  $("modoLinha").textContent = modo === "real" ? "O robô aposta de verdade nas suas casas." : "Modo teste: o robô monta os bilhetes e confere, mas não aposta.";
  if ($("kCasas")) $("kCasas").textContent = nc;
  $("planoLinha").innerHTML = esc("Plano " + e.plano + (e.pago_ate ? " · pago até " + e.pago_ate.split("-").reverse().join("/") : "")) +
    (!e.admin && e.preco > 0 ? ` <button class="b b1" id="pagar" style="margin-left:8px;min-height:34px;padding:4px 14px">${e.ativo ? "Pagar o próximo mês" : "Pagar agora"} · R$ ${reais(e.preco)}</button>` : "") +
    (!e.admin && e.plano_k === "teste" && e.pago_ate ? `<br>${e.ativo ? "Gostou? Escolha o seu plano:" : "<b style='color:#e07a5f'>O teste grátis acabou: o robô está parado.</b> Escolha o seu plano:"}<br>` +
      (e.planos_pagos || []).map(([k, n, p]) => `<button class="b ${k === "pro" ? "b1" : "b2"}" data-pagar="${k}" style="margin:6px 6px 0 0;min-height:34px;padding:4px 14px">${esc(n)} · R$ ${reais(p)}/mês</button>`).join("") : "") +
    (e.limites && (e.limites[0] || e.limites[1]) ? `<br><span class="suave" style="font-size:13px">Seu plano: ${e.limites[0] ? "até " + e.limites[0] + " grupos" : "grupos sem limite"} · ${e.limites[1] ? "até " + e.limites[1] + " casas" : "casas sem limite"}</span>` : "") +
    (!e.ativo && e.plano_k !== "teste" ? `<br><b style="color:#e07a5f">Assinatura vencida: o robô está parado.</b>` : "");
  const p = [["Assinatura" + (e.ativo ? "" : " (vencida)"), e.ativo], ["Ligar o Telegram", !!e.telegram], [`Conectar casas (${nc} conectadas)`, nc > 0], [`Escolher grupos (${ng} ligados)`, ng > 0]];
  $("passos").innerHTML = p.map(([t, ok], i) => `<div class="passo ${ok ? "ok" : ""}"><i>${ok ? "✓" : i + 1}</i><span>${esc(t)}</span></div>`).join("");
  if (e.casas.some(c => c.lg_pode)) $("fraseSenha").textContent = "A gente guarda só a sessão. A senha só fica guardada (criptografada) se você pedir para o robô entrar sozinho.";
  $("contaCasas").textContent = nc + " de " + e.casas.filter(c => c.conta === 1).length + " conectadas";
  // 30/12 (Soler): as casas ligadas em cima, as desligadas depois e as não conectadas embaixo (contas a mais junto da casa)
  const _rk = c => c.estado === "ok" ? (c.ativa === false ? 1 : 0) : 2, _pri = {};
  e.casas.forEach(c => { const b = c.k.split("~")[0]; if (c.conta === 1 || !(b in _pri)) _pri[b] = Math.min(_pri[b] ?? 9, _rk(c)); });
  const _ord = e.casas.map((c, n) => [c, n]).sort((x, y) => (_pri[x[0].k.split("~")[0]] - _pri[y[0].k.split("~")[0]]) || (x[1] - y[1])).map(x => x[0]);
  $("gradeCasas").innerHTML = _ord.length ? _ord.map(c => {
    const s = c.estado;
    // 30/12 (dono): conta a mais na mesma casa — só abre depois que o proxy dela for cadastrado pela Cúpula
    if (c.conta > 1 && !c.px) return `<div class="card casa"><div class="lin">${lg(c.logo)}<div style="flex:1"><h3>${esc(c.n)}</h3><small class="suave">falta o proxy dessa conta</small></div></div>
      <div><span class="tag t-av">aguardando proxy</span></div>
      <p class="suave" style="font-size:13px">Cada conta a mais precisa de um proxy próprio (pago por você). Mande o proxy para o suporte da Cúpula; quando ele for cadastrado, o botão Conectar aparece aqui.</p>
      <button class="b b3" data-tirar="${c.k}">Tirar essa conta</button></div>`;
    if (c.precisa_px && s !== "ok") return `<div class="card casa"><div class="lin">${lg(c.logo || c.n)}<div style="flex:1"><h3>${esc(c.n)}</h3><small class="suave">essa casa recusa o endereço do nosso servidor</small></div></div>
      <div><span class="tag t-av">precisa de proxy</span></div>
      <p class="suave" style="font-size:13px">A ${esc(c.n)} só abre com um proxy seu. Fale com o suporte da Cúpula para cadastrar; depois o botão Conectar aparece aqui.</p></div>`;
    const tag = s === "ok" ? `<span class="tag t-ok">conectada</span>` : s === "janela" ? `<span class="tag t-az">janela aberta</span>` :
      c.barrou ? `<span class="tag t-av">🛡️ a casa não deixou conectar: só aviso</span>` : c.api ? `<span class="tag t-no">em breve</span>` : `<span class="tag t-no">não conectada</span>`;
    const bt = c.api ? `<button class="b b2" disabled>Conexão por chave em breve</button>` :
      s === "ok" ? `<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="b b2" data-con="${c.k}" style="flex:1">Entrar de novo</button><button class="b b3" data-${c.conta > 1 ? "tirar" : "des"}="${c.k}">${c.conta > 1 ? "Tirar conta" : "Desconectar"}</button></div>` +
        (c.conta === 1 ? `<button class="b b3" data-nova="${c.k}" style="margin-top:8px;width:100%">➕ Outra conta na ${esc(c.n)}</button>` : "") :
      (s === "janela" ? `<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="b b1" data-con="${c.k}" style="flex:1">Voltar à janela</button><button class="b b3" data-jfechar="${c.k}">✖ Fechar sem salvar</button></div>`
        : c.barrou ? `<p class="suave" style="font-size:13px;margin:0 0 8px">A ${esc(c.n)} pediu uma verificação de segurança e não deixou entrar por aqui. <b>Não é a sua senha.</b> O robô avisa as tips dela ${EU.bot ? "no seu Telegram" : "no Telegram (ligue o bot no Início)"}, com o link, para você apostar na mão.${c.usa_px && !c.px_obrig && c.conta === 1 ? " <b>Antes, tente uma vez sem o proxy:</b> desmarque a opção aqui embaixo e conecte de novo. Vale só para esta casa; as outras continuam no seu proxy." : ""}</p><button class="b b2" data-con="${c.k}">Tentar conectar de novo</button>`
        : `<button class="b b1" data-con="${c.k}">Conectar</button>`);
    const sw = s === "ok" ? `<label class="sw" title="Apostar nessa casa"><input type="checkbox" data-ativa="${c.k}" ${c.ativa ? "checked" : ""} aria-label="Apostar na ${esc(c.n)}"><span></span></label>` : "";
    // 30/12 (dono): o cliente escolhe em quais casas usa o proxy dele (as que exigem ficam sempre com ele)
    const pxl = c.conta === 1 && !c.api ? (EU.proxy ? `<label style="display:flex;align-items:center;gap:8px;font-size:13px;margin:6px 0 0" class="suave"><input type="checkbox" data-pxcasa="${c.k}" ${c.usa_px ? "checked" : ""} ${c.px_obrig ? "disabled" : ""}> 🌐 abrir pelo meu proxy <b>(só esta casa)</b>${c.px_obrig ? " (obrigatório nessa casa)" : ""}</label>` : "")
      + `<small class="suave" style="display:block;font-size:12px;margin:2px 0 6px">${esc(c.px_info || "")}</small>` : "";
    return `<div class="card casa"><div class="lin">${lg(c.logo || c.n)}<div style="flex:1"><h3>${esc(c.n)}</h3>${c.contas > 1 ? `<small class="suave">👤 ${c.mail ? `<b>${esc(c.mail)}</b>` : "qual conta é essa?"} <button data-apel="${c.k}" style="background:none;border:0;padding:0;color:inherit;text-decoration:underline;font:inherit;cursor:pointer">${c.mail ? "mudar" : "dar um nome"}</button></small><br>` : ""}${s === "ok" ? `<small class="suave">${c.ativa ? "robô apostando aqui" : "desligada: o robô não aposta"}</small>` : ""}${s === "ok" && c.saldo != null ? `<br><small class="suave">🏦 Saldo: ${esc(c.saldo_moeda)} ${(+c.saldo).toLocaleString("pt-BR", {minimumFractionDigits: 2, maximumFractionDigits: 2})} · visto ${new Date(c.saldo_t * 1000).toDateString() === new Date().toDateString() ? "às" : new Date(c.saldo_t * 1000).toLocaleDateString("pt-BR", {day: "2-digit", month: "2-digit"}) + " às"} ${new Date(c.saldo_t * 1000).toLocaleTimeString("pt-BR", {hour: "2-digit", minute: "2-digit"})}</small>` : s === "ok" ? `<br><small class="suave">🏦 Saldo: ${c.ativa ? "ainda não consegui ler" : "ligue a casa para o robô ler"}</small>` : ""}</div>${sw}</div><div>${tag}${s === "ok" && c.sem_saldo ? ` <span class="tag t-av">💸 pausada: sem saldo</span>` : ""}${c.apr ? ` <span class="tag t-az">🧪 o robô ainda está aprendendo: não aposta aqui ainda</span>` : ""}${s === "ok" && c.deslogada ? ` <span class="tag t-av">🔑 saiu da conta: toque em Entrar de novo</span>` : ""}</div>${s === "ok" && c.sem_saldo ? `<button class="b b1" data-depositei="${c.k}">Já depositei</button>` : ""}${pxl}${bt}${lgHtml(c)}</div>`;
  }).join("") : `<p class="suave">Nenhuma casa liberada ainda — fale com a Cúpula.</p>`;
  cupDesenhar();
  $("listaGrupos").innerHTML = e.grupos.map(g => `<div class="grupo"><div><h3>${esc(g.n)}</h3><p class="suave" style="font-size:14px">${esc(g.d)}</p></div>
    ${g.breve ? `<span class="tag t-no">em breve</span>` : `<label class="sw"><input type="checkbox" data-g="${g.k}" ${g.on ? "checked" : ""} aria-label="${esc(g.n)}"><span></span></label>`}</div>`).join("");
  tgDesenhar();
  for (const k of ["unidade", "teto", "lim_dia", "stop"]) if (document.activeElement !== $(k)) $(k).value = e.config[k];
  if ($("contasValor")) { $("contasValor").value = e.config.contas_modo === "cheio" ? "cheio" : "partes"; contasAviso(e); $("contasValor").onchange = () => contasAviso(e); }
  if ($("cocoCasa")) $("cocoCasa").value = e.config.coco_casa || "cada";
  if ($("altFora")) $("altFora").value = e.config.alt_fora ? "1" : "0";
  if ($("perdidas")) { $("perdidas").value = e.config.perdidas || "perguntar"; if (document.activeElement !== $("perdidas_queda")) $("perdidas_queda").value = e.config.perdidas_queda ?? 5; }
  filtroDesenhar(e); filtroLista(e);
  uniTipDesenhar(e);
  cgDesenhar(e);
  if ($("stakeIvi")) $("stakeIvi").value = e.config.stake_ivi === false ? "0" : "1";
  if (!window._evcOuve) { window._evcOuve = 1; document.addEventListener("change", async ev => { if (ev.target.dataset && ev.target.dataset.cupt) {
    window.CUP_MEXEU = 1; $("cupMsg").textContent = "Salvando…";
    try { EU = await api("/config", {cupula_topicos: [...document.querySelectorAll("[data-cupt]")].filter(x => x.checked).map(x => x.dataset.cupt)});
      window.CUP_MEXEU = 0; $("cupMsg").textContent = "Tópicos salvos ✓"; } catch (e) { $("cupMsg").textContent = "Não salvou — tente de novo"; } return; }
  if (ev.target.dataset && ev.target.dataset.evc) {
    // 30/12 (Soler: "desmarco e aparece que não salva"): cada casa marcada/desmarcada já salva sozinha
    $("evCasas").dataset.mexeu = 1; $("evSalvo").textContent = "Salvando…"; evResumo();
    try { EU = await api("/config", {ev_casas: [...document.querySelectorAll("[data-evc]")].filter(x => x.checked).map(x => x.dataset.evc)});
      delete $("evCasas").dataset.mexeu; $("evSalvo").textContent = "Casas salvas ✓"; } catch (e) { $("evSalvo").textContent = "Não salvou — tente de novo"; } } }); }
  $("evBox").hidden = !e.ev_pode; $("evTrava").hidden = !!e.ev_pode;
  if (e.ev_pode) { $("evOn").checked = !!e.config.ev;
    for (const [id, k] of [["evDe","ev_de"],["evAte","ev_ate"],["ev_min","ev_min"],["ev_odd_min","ev_odd_min"],["ev_odd_max","ev_odd_max"],["ev_horas","ev_horas"],["ev_u_max","ev_u_max"],["ev_u_jogo","ev_u_jogo"]])
      if (document.activeElement !== $(id)) $(id).value = e.config[k];
    // 30/12: casas do EV+ (sem escolha salva = todas marcadas)
    const escolha = Array.isArray(e.config.ev_casas) ? e.config.ev_casas : null;
    if (!$("evCasas").dataset.mexeu) $("evCasas").innerHTML = (e.ev_casas || []).map(c =>
      `<label class="falso" style="gap:8px;cursor:pointer;opacity:${c.con ? 1 : .5}"><input type="checkbox" data-evc="${esc(c.k)}" ${(!escolha || escolha.includes(c.k)) ? "checked" : ""}> ${lg(c.n)} ${esc(c.n)}${c.con ? "" : " <small class='suave'>(não conectada)</small>"}</label>`).join("");
    evResumo(); }
  document.querySelectorAll("#modos button").forEach(b => b.classList.toggle("on", b.dataset.m === modo));
}

// ---------------- Telegram do cliente
// 30/12 (dono: "deixa opção pro cliente escolher de qual tópico ele quer pegar dentro da cúpula"): aparece para quem tem a Cúpula
// (já salva ou na lista do Telegram); cada tópico liga/desliga na hora (config cupula_topicos). Sem escolha nenhuma = só Superodds.
const CUP_TOPICOS = ["Superodds", "Lemos", "Padovan All Sports", "Padovan NBANFL", "Envios Cúpula", "Chimpa Chasing", "Cobaias do Chimpa", "Lucxs", "Lucxs PROPS"];
function cupDesenhar() {
  const e = EU; if (!e || !$("cupTop")) return;
  const cup = g => String(g.id) === "-1004331145790";
  const membro = (e.tg_grupos || []).some(cup) || (TGL || []).some(cup);
  // 30/12 (dono: "logo abaixo aonde? precisa ficar bem visível"): a escolha fica DENTRO da linha da Cúpula, destacada
  const alvo = $("cupIn") || $("cupTop");
  $("cupTop").hidden = !membro || alvo !== $("cupTop");
  if (!membro || window.CUP_MEXEU) return;
  if (alvo !== $("cupTop")) alvo.style.cssText = "border:2px solid #4f7cff;border-radius:14px;padding:14px;margin:4px 0 14px;background:rgba(79,124,255,.10)";
  const ct = e.config.cupula_topicos || ["Superodds"];
  alvo.innerHTML = `<h3>🏛️ Tópicos da Cúpula — escolha aqui</h3><p class="suave" style="font-size:13px;margin:4px 0 10px">Escolha de quais tópicos da Cúpula o robô pega as tips
      (cada um liga e desliga na hora). Ele aposta só nas casas ligadas na aba Casas.<br>• <b>Superodds</b>: as superodds do grupo, com o "Vale X%" na sua unidade.
      <br>• <b>Lemos, Padovan, Envios e Lucxs</b>: nas casas BR365, 99play, Velvet, Betaro, Trunfo e Betou.<br>• <b>Chimpa Chasing e Cobaias</b>: como no robô da Cúpula,
      na Ivibet, quando ela paga mais que a casa da tip.${(e.tg_grupos || []).some(cup) ? "" : "<br><b>Ligue a Cúpula na lista acima e salve os grupos</b> para os tópicos valerem."}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px">${CUP_TOPICOS.map(n =>
        `<label class="falso" style="gap:8px;cursor:pointer"><input type="checkbox" data-cupt="${esc(n)}" ${ct.includes(n) ? "checked" : ""}> ${esc(n)}</label>`).join("")}</div>
      <p class="suave" id="cupMsg" style="font-size:13px;margin-top:8px"></p>`;
}

function tgDesenhar() {
  if (EU && EU.tg_passo && tgPasso === "tel" && !tgManual && !EU.telegram) tgPasso = EU.tg_passo;   // 30/12: voltou do app do Telegram
  const e = EU, b = $("tgBox");
  if (!e.tg_pronto) { b.innerHTML = `<p class="suave">A ligação com o Telegram está sendo preparada pela Cúpula. Volte em breve.</p>`; return; }
  if (!e.telegram) {
    b.innerHTML = tgPasso === "tel" ? `<div class="form"><label class="campo">Seu número do Telegram<input id="tgTel" type="tel" autocomplete="tel" placeholder="11 91234-5678"></label></div>
        <div class="linha" style="margin:12px 0 0"><span class="suave" id="tgMsg"></span><button class="b b1" id="tgCod">Receber código</button></div>`
      : tgPasso === "cod" ? `<p class="suave" style="margin-bottom:8px">O Telegram mandou um código no seu app (conversa "Telegram").</p>
        <div class="form"><label class="campo">Código<input id="tgCodigo" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="8"></label></div>
        <div class="linha" style="margin:12px 0 0"><button class="b b3" id="tgVolta">Trocar número</button><span class="suave" id="tgMsg"></span><button class="b b1" id="tgEntrar">Entrar</button></div>`
      : `<p class="suave" style="margin-bottom:8px">Sua conta tem verificação em duas etapas. Digite a sua senha do Telegram.</p>
        <div class="form"><label class="campo">Senha do Telegram<input id="tgSenha" type="password" autocomplete="current-password"></label></div>
        <div class="linha" style="margin:12px 0 0"><span class="suave" id="tgMsg"></span><button class="b b1" id="tgEntrarS">Entrar</button></div>`;
    return;
  }
  const esc_ = new Set(e.tg_grupos.map(g => g.id));
  const lista = TGL ? TGL.map(g => `<div class="grupo"><div><h3>${esc(g.titulo)}</h3><p class="suave" style="font-size:14px">${String(g.id) === "-1004331145790" ? "✅ o robô já aposta nesse — escolha os tópicos aqui embaixo 👇" : g.tipster ? "✅ o robô já aposta nesse (" + esc(g.tn) + ")" : "o robô ainda não lê esse grupo"}</p></div>
      <label class="sw"><input type="checkbox" data-tg="${g.id}" ${esc_.has(g.id) ? "checked" : ""} ${g.tipster ? "" : "disabled"} aria-label="${esc(g.titulo)}"><span></span></label></div>${String(g.id) === "-1004331145790" ? `<div id="cupIn"></div>` : ""}`).join("")
    : e.tg_grupos.length ? e.tg_grupos.map(g => `<div class="grupo"><div><h3>${esc(g.titulo)}</h3></div><span class="tag t-ok">ligado</span></div>${String(g.id) === "-1004331145790" ? `<div id="cupIn"></div>` : ""}`).join("")
    : `<p class="suave">Nenhum grupo escolhido ainda.</p>`;
  b.innerHTML = `<div class="linha" style="margin-bottom:10px"><h3>✓ ${esc(e.telegram.nome)}${e.telegram.user ? " · @" + esc(e.telegram.user) : ""}</h3>${TGL ? `<button class="b b1" id="tgSalvar">✓ Pronto</button>` : `<button class="b b3" id="tgSair">Desligar</button>`}</div>
    ${lista}
    <div class="linha" style="margin:12px 0 0"><span class="suave" id="tgMsg">${TGL ? "Cada grupo que você liga ou desliga já fica salvo." : ""}</span>${TGL ? `<button class="b b1" id="tgSalvar2">✓ Pronto</button>` : `<button class="b b2" id="tgVer">Escolher grupos</button>`}</div>`;
  cupDesenhar();
}
const tgMsg = t => { if ($("tgMsg")) $("tgMsg").textContent = t; };

async function apostas() {
  try {
    const R = await api("/apostas"), L = R.apostas;
    const brl = v => (v < 0 ? "-" : v > 0 ? "+" : "") + "R$ " + Math.abs(v).toLocaleString("pt-BR", {maximumFractionDigits: 0});
    const cor = v => v > 0 ? "color:#3ddc84" : v < 0 ? "color:#e07a5f" : "";
    $("kAp").textContent = R.hoje.n; $("kVal").textContent = "R$ " + R.hoje.valor.toFixed(0);
    /* 30/12 (Soler: um número no painel, outro no Track): com Track, os lucros são os da página do Track */
    const K = R.track, lh = K ? K.hoje.lucro : R.hoje.lucro, lm = K ? K.mes.lucro : R.mes.lucro;
    $("kHoje").textContent = brl(lh); $("kHoje").style.cssText = cor(lh);
    $("kMes").textContent = brl(lm); $("kMes").style.cssText = cor(lm);
    const fora = K && (K.mes.n !== R.mes.n || Math.abs(K.mes.lucro - R.mes.lucro) > 1);
    $("kNota").hidden = !K; $("kNota").textContent = K ? "Lucros iguais aos do seu Cúpula Track, pelo dia do jogo." + (fora ? ` Só as apostas do robô: ${brl(R.hoje.lucro || 0)} hoje e ${brl(R.mes.lucro)} no mês.` : "") : "";
    const m = K ? {n: K.mes.n, roi: K.mes.roi, acerto: K.mes.green + K.mes.red ? Math.round(100 * K.mes.green / (K.mes.green + K.mes.red)) : null} : R.mes, tp = R.tipster[0];
    $("amostra").innerHTML = `<div class="linha" style="margin-bottom:10px"><h3>Seu mês</h3><span class="tag t-az">amostra do Cúpula Track</span></div>
      <div class="kpis">
        <div class="card"><small>Apostas</small><b>${m.n}</b></div>
        <div class="card"><small>Acerto</small><b>${m.acerto == null ? "—" : m.acerto + "%"}</b></div>
        <div class="card"><small>ROI</small><b style="${cor(m.roi || 0)}">${m.roi == null ? "—" : (m.roi > 0 ? "+" : "") + String(m.roi).replace(".", ",") + "%"}</b></div>
      </div>
      ${tp ? `<p class="suave" style="font-size:14px;margin:12px 0 6px">Por grupo</p>
      <div class="grupo"><div><h3>${esc(tp.t)}</h3><p class="suave" style="font-size:14px">${tp.n} apostas · ${tp.acerto == null ? "sem resultado ainda" : tp.acerto + "% de acerto"}</p></div><b style="${cor(tp.lucro)}">${brl(tp.lucro)}</b></div>` : ""}
      <div style="position:relative;margin-top:8px">
        <div style="filter:blur(6px);pointer-events:none;user-select:none" aria-hidden="true">
          <div class="grupo"><div><h3>Lucro por casa</h3><p class="suave">CocoBet · Bota Ficha · Bullsw</p></div><b>+R$ 000</b></div>
          <div class="grupo"><div><h3>Gráfico da banca</h3><p class="suave">dia a dia, por grupo e por mercado</p></div><b>+00%</b></div>
          ${R.mais ? `<div class="grupo"><div><h3>Mais ${R.mais} grupo(s)</h3><p class="suave">acerto e lucro de cada um</p></div><b>R$ 000</b></div>` : ""}
        </div>
        <div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:6px;text-align:center">
          ${EU && EU.track ? `<b>✅ Você já tem o Cúpula Track</b>
          <span class="suave" style="font-size:14px">o relatório completo (por casa, por grupo, gráfico da banca) está lá, na mesma conta do Telegram</span>
          <a class="b b1" href="/track/" target="_blank" rel="noopener" style="min-height:36px;padding:6px 16px;text-decoration:none">Abrir o Cúpula Track</a>` : `<b>🔒 Relatório completo no Cúpula Track</b>
          <span class="suave" style="font-size:14px">lucro por casa, por grupo e por mercado, gráfico da banca e muito mais</span>
          <button class="b b1" id="assTrack" style="min-height:36px;padding:6px 16px">Quero o Cúpula Track</button>`}
        </div>
      </div>
      <p class="suave" style="font-size:13px;margin-top:10px">${m.fechadas} de ${m.n} apostas com resultado (o resultado sai quando o jogo termina).</p>`;
    // 29/12 (dono: "isso aq ta mto feio. Deixa em quadrinhos, bota emojis"): cada aposta num cartão
    const ST = {feita: ["✅", "Apostada", "ok"], teste: ["🧪", "Teste", "az"], fila: ["⏳", "Na fila", "av"], erro: ["❌", "Não entrou", "er"],
                sem_casa: ["🏠", "Sem casa", "no"], filtro: ["🎯", "Fora do seu filtro", "no"], parado: ["⏸️", "Parado", "no"], repetida: ["🔁", "Repetida", "no"], limite: ["🛑", "Limite do dia", "av"]};
    const RES = {green: ["🟢", "Green", "ok"], red: ["🔴", "Red", "er"], devolvida: ["↩️", "Devolvida", "no"], void: ["↩️", "Devolvida", "no"]};
    const NC = Object.fromEntries((EU.casas || []).map(c => [c.k, c.n]));
    const quando = q => new Date(q * 1000).toLocaleString("pt-BR", {day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"}).replace(",", " ·");
    const real = v => v ? "R$ " + Number(v).toLocaleString("pt-BR", {minimumFractionDigits: 2, maximumFractionDigits: 2}) : "";
    if (L.length) $("feedAp").innerHTML = L.slice(0, 25).map(a => {
      const st = ST[a.status] || ["•", a.status || "", "no"], rs = RES[(a.resultado || "").toLowerCase()];
      const mc = a.status === "sem_casa" && /^([^:]{2,30}): o robô ainda não aposta/.exec(a.msg || "");   // a casa da tip é outra (Stake etc.)
      const cn = mc ? mc[1] : NC[a.casa] || (a.casa ? a.casa[0].toUpperCase() + a.casa.slice(1) : "");
      const lg = LOGOS[cn] ? `<img class="lg" src="data:image/webp;base64,${LOGOS[cn]}" alt="">` : `<span class="ini" style="background:#1B2C6B">${esc((cn || "?").slice(0, 2).toUpperCase())}</span>`;
      const jogos = String(a.jogo || "").split(" / "), picks = String(a.pick || "").split(" / ");
      const pernas = jogos.length > 1 ? jogos.map((g, n) => `<div class="perna"><b>${n + 1}</b><span>${esc(g)}<small>📌 ${esc(picks[n] || picks[0] || "")}</small></span></div>`).join("")
        : `<h4>🆚 ${esc(a.jogo)}</h4><p class="pk">📌 ${esc(a.pick)}</p>`;
      return `<div class="apc st-${st[2]}">
        <div class="apc-t">${lg}<b>${esc(cn || "—")}</b><span class="tag t-${st[2]}">${st[0]} ${st[1]}</span><time>${quando(a.quando)}</time></div>
        ${a.tipster === "ev" ? `<span class="tag t-az" style="align-self:flex-start">⚡ EV+ automático</span>` : ""}${jogos.length > 1 ? `<h4>🎟️ Múltipla · ${jogos.length} jogos</h4>` : ""}${pernas}
        <div class="apc-n"><span>🏷️ <b>@${esc(a.odd ?? "?")}</b></span><span>💰 <b>${esc(a.u ?? "?")}u</b>${a.valor ? " · " + real(a.valor) : ""}</span>
          ${rs ? `<span class="tag t-${rs[2]}" style="margin-left:auto">${rs[0]} ${rs[1]}${a.lucro ? " " + brl(a.lucro) : ""}</span>` : ""}</div>
        ${a.msg ? `<p class="apc-m">💬 ${esc(a.msg)}</p>` : ""}
      </div>`;
    }).join("");
  } catch (e) {}
}

async function carregar() {
  try { EU = await api("/eu"); tudo(); apostas(); }
  catch (e) { EU = null; if (e.cod !== 401) $("msgEntrar").textContent = "Não consegui abrir o painel: " + e.message; }
  nav();
}

async function entrarComCodigo(codigo) {
  try { await api("/entrar", {codigo}); return true; }
  catch (e) { $("msgEntrar").textContent = e.message; return false; }
}

// 30/12 (Victor): "cada cliente seleciona o seu": escolhe a casa, depois os esportes e a odd mínima/máxima. Nada vem ligado.
let fCasa = "";
const fOdd = v => v ? Number(v).toFixed(2).replace(".", ",") : "";
const fNome = (e, k) => k === "*" ? "Todas as casas" : (e.casas.find(c => c.k === k) || {n: k}).n;
const fFaixa = r => r.min && r.max ? `${fOdd(r.min)} a ${fOdd(r.max)}` : r.min ? `a partir de ${fOdd(r.min)}` : r.max ? `até ${fOdd(r.max)}` : "qualquer odd";
const filtroResumo = (e, r) => e.filtro.esportes.filter(([k]) => r.esp[k]).map(([k, t]) => `${t}: ${fFaixa(r.esp[k])}`).join(" · ") + (r.lim ? `${Object.keys(r.esp).length ? " · " : "Todos os esportes · "}🚦 limite da aposta até R$ ${fOdd(r.lim)}` : "") + (r.alerta ? " · 🔔 alerta ligado" : "");
function filtroDesenhar(e, forcar) {
  const b = $("filtroBox"); if (!b || !e.filtro || (!forcar && b.dataset.casa !== undefined)) return;   // (não apaga o que o cliente está mexendo)
  const fs = e.config.filtros || {}, r = fs[fCasa] || {esp: {}}, at = e.filtro.atalho;
  const cs = e.casas.filter(c => c.conta === 1 && !c.api), op = c => `<option value="${esc(c.k)}" ${c.k === fCasa ? "selected" : ""}>${esc(c.n)}${fs[c.k] ? " 🎯" : ""}</option>`;
  const lin = ([k, t]) => { const v = r.esp[k]; return `<div class="grupo" style="display:block">
      <label style="display:flex;align-items:center;gap:10px;cursor:pointer;min-height:44px"><input type="checkbox" data-esp="${esc(k)}" ${v ? "checked" : ""}> <b>${esc(t)}</b></label>
      <div class="form" data-faixa="${esc(k)}" style="margin:4px 0 10px;grid-template-columns:1fr 1fr" ${v ? "" : "hidden"}><label class="campo">Odd mínima<input data-emin="${esc(k)}" type="text" inputmode="decimal" placeholder="1,60 (padrão)" value="${fOdd(v && v.min)}"></label>
        <label class="campo">Odd máxima<input data-emax="${esc(k)}" type="text" inputmode="decimal" placeholder="sem máxima" value="${fOdd(v && v.max)}"></label></div></div>`; };
  b.dataset.casa = fCasa;
  b.innerHTML = `<label class="campo">1. Casa<select id="fCasa"><option value="">Escolha a casa</option><option value="*" ${fCasa === "*" ? "selected" : ""}>Todas as casas${fs["*"] ? " 🎯" : ""}</option>
      <optgroup label="Conectadas">${cs.filter(c => c.estado === "ok").map(op).join("")}</optgroup><optgroup label="Outras">${cs.filter(c => c.estado !== "ok").map(op).join("")}</optgroup></select></label>` + (!fCasa ? "" : `
    ${fCasa === "*" ? `<p class="suave" style="font-size:14px;margin-top:8px">Vale nas casas que não têm um filtro só delas.</p>` : ""}
    ${at.casas.includes(fCasa) ? `<button class="b b2" id="fAtalho" type="button" style="margin-top:14px;width:100%">Usar a sugestão: NBA e futebol, odd ${fOdd(at.min)} a ${fOdd(at.max)}</button>
      <p class="suave" style="font-size:13px;margin-top:6px">Nessa casa, o resto costuma fazer a conta ser limitada mais rápido.</p>` : ""}
    <h3 style="margin:18px 0 4px;font-size:16px">2. Esportes e odds</h3>
    <p class="suave" style="font-size:14px;margin-bottom:6px">Marque o esporte e diga a odd dele. O que ficar desmarcado o robô não pega nessa casa.</p>
    ${e.filtro.esportes.map(lin).join("")}
    <h3 style="margin:18px 0 4px;font-size:16px">3. Limite da aposta <small class="suave">(opcional)</small></h3>
    <label class="campo">Pegar só tips com limite de até R$<input id="fLim" type="text" inputmode="decimal" placeholder="sem filtro de limite" value="${fOdd(r.lim)}"></label>
    <p class="suave" style="font-size:14px;margin-top:6px">É o "🚦 Limite da aposta" que vem na tip. Ex.: 50 pega as de limite R$ 50 e pula as de R$ 999. Com isso preenchido, tip que não diz o limite também fica de fora. Não vale para o EV+.</p>
    <label style="display:flex;align-items:flex-start;gap:10px;cursor:pointer;margin-top:18px"><input type="checkbox" id="fAlerta" ${r.alerta ? "checked" : ""} style="margin-top:4px;flex:none">
      <span><b>🔔 Me avisar quando a odd passar da máxima</b><br><span class="suave" style="font-size:14px">O robô não aposta, só manda um alerta no Telegram. Só em tips e superodds que valem mais de 1% (1 unidade).${e.bot ? "" : " Precisa ligar o bot do Telegram na aba Início."}</span></span></label>
    <button class="b b1" id="fSalvar" type="button" style="margin-top:16px;width:100%">Salvar o filtro</button>`) + `<p class="suave" id="fMsg" role="status" style="margin-top:10px"></p>`;
}
const filtroFaixas = () => document.querySelectorAll("[data-esp]").forEach(x => { document.querySelector(`[data-faixa="${x.dataset.esp}"]`).hidden = !x.checked; });
function filtroLista(e) {
  const fs = e.config.filtros || {}, ks = Object.keys(fs);
  if ($("filtroLista")) $("filtroLista").innerHTML = ks.length ? ks.map(k => `<div class="grupo"><div><h3>${esc(fNome(e, k))}</h3><p class="suave" style="font-size:14px">${esc(filtroResumo(e, fs[k]))}</p></div>
    <div style="display:flex;gap:8px;flex:none"><button class="b b2" type="button" data-feditar="${esc(k)}">✏️ Editar</button><button class="b b3" type="button" data-ftirar="${esc(k)}">Tirar</button></div></div>`).join("") : `<p class="suave">Nenhum filtro: o robô pega tudo o que os seus grupos mandam.</p>`;
}
async function filtroSalvar(q) {
  $("fMsg").textContent = "Salvando…";
  try { EU = await api("/filtro", q); } catch (e) { $("fMsg").textContent = "Não salvou: " + e.message; return; }
  filtroDesenhar(EU, true); filtroLista(EU);
  $("fMsg").textContent = q.tirar ? `${fNome(EU, q.casa)}: filtro tirado ✓` : `${fNome(EU, q.casa)}: filtro salvo ✓`;
}
document.addEventListener("change", ev => { if (ev.target.id === "fCasa") { fCasa = ev.target.value; filtroDesenhar(EU, true); } if (ev.target.dataset && ev.target.dataset.esp) filtroFaixas(); });

async function entrarComLink() {
  const h = /^#entrar=([\w-]+)$/.exec(location.hash);   // botão "Abrir o painel" da mensagem do bot
  if (h) { history.replaceState(null, "", location.pathname); await entrarComCodigo(h[1]); return; }
  const k = new URLSearchParams(location.search).get("k");
  if (!k) return;
  try { await api("/entrar", {k}); }
  catch (e) { $("msgEntrar").textContent = e.message; }
  history.replaceState(null, "", location.pathname + location.hash);
}

async function abrirJanela(casa) {
  const c = EU.casas.find(x => x.k === casa);
  $("jTit").textContent = "Abrindo a " + c.n + "… pode levar até 1 min (a tela fica preta enquanto isso)";
  $("jTela").src = "about:blank";
  $("fundo").classList.add("ab");
  try {
    const r = await api("/janela", {casa, cel: matchMedia("(max-width:600px) and (orientation:portrait)").matches});
    janelaCasa = casa;
    document.querySelector(".janela").classList.toggle("cel", !!r.cel);
    $("jTit").textContent = c.n;
    $("jTela").src = "/cliente/vnc/vnc.html?autoconnect=1&resize=scale&reconnect=1&show_dot=1&quality=6&compression=2&path=" +
      encodeURIComponent("cliente/vnc/websockify?token=" + r.token);
  } catch (e) { $("jTit").textContent = "Não abriu: " + e.message; janelaCasa = null; }
}

async function digitarNaJanela(texto, enter) {
  if (!janelaCasa) return;
  try { await api("/digitar", {casa: janelaCasa, texto, enter}); $("dMsg").textContent = enter ? "Enviado com Enter." : "Enviado."; }
  catch (e) { $("dMsg").textContent = e.message; }
}
// Ctrl+V dentro da janela (o noVNC é do mesmo endereço): pega o texto colado e escreve pela casa
$("jTela").addEventListener("load", () => {
  try {
    const d = $("jTela").contentDocument;
    if (!d || d.location.href === "about:blank") return;
    d.addEventListener("paste", e => {
      const t = (e.clipboardData || window.clipboardData).getData("text");
      if (t) { e.preventDefault(); digitarNaJanela(t, false); }
    }, true);
    d.addEventListener("keydown", e => {           // o noVNC engole o Ctrl+V: lê a área de transferência direto
      if ((e.ctrlKey || e.metaKey) && (e.key === "v" || e.key === "V") && navigator.clipboard && navigator.clipboard.readText) {
        e.preventDefault(); e.stopImmediatePropagation();
        navigator.clipboard.readText().then(t => t && digitarNaJanela(t, false)).catch(() => { $("dMsg").textContent = "Cole no campo \"Digitar na janela\" aqui embaixo."; });
      }
    }, true);
  } catch (e) {}
});

// 30/12 (Bika: "aonde fecho a janela?"): fecha a janela da casa SEM salvar nada (a conexão que existia continua como estava)
// 30/12 (dono: "tem gente que usa unidade diferente por grupo"): unidade por tipster/tópico (vazio = a unidade geral)
const UT_NOME = {aguas: "Peixe · Águas Profundas", girino: "Peixe Girino", cacador: "Caçador Futebol", cacador_ad: "Caçador American Dream", superodds: "Cúpula · Superodds", ev: "EV+ automático"};
function uniTipDesenhar(e) {
  const box = $("uniTip"); if (!box || box.contains(document.activeElement)) return;
  const ks = [];
  for (const g of e.tg_grupos || []) if (g.tipster && !ks.includes(g.tipster)) ks.push(g.tipster);
  const cup = (e.tg_grupos || []).some(g => String(g.id) === "-1004331145790");
  if (cup) for (const t of (e.config.cupula_topicos || ["Superodds"])) { const k = t === "Superodds" ? "superodds" : t; if (!ks.includes(k)) ks.push(k); }
  if (e.config.ev && !ks.includes("ev")) ks.push("ev");
  for (const k of Object.keys(e.config.unidade_tip || {})) if (!ks.includes(k)) ks.push(k);
  if (!ks.length) { box.innerHTML = ""; return; }
  const ut = e.config.unidade_tip || {};
  box.innerHTML = `<h3 style="margin:4px 0">Unidade por tipster <small class="suave">(opcional)</small></h3>
    <p class="suave" style="font-size:13px;margin:2px 0 8px">Deixe vazio para usar a unidade geral (R$ ${esc(String(e.config.unidade))}). Ex.: 1u = R$ 100 no Águas e R$ 30 no Girino.</p>
    <div class="form">${ks.map(k => `<label class="campo">${esc(UT_NOME[k] || ("Cúpula · " + k))}<input data-ut="${esc(k)}" type="number" min="1" step="5" placeholder="R$ ${esc(String(e.config.unidade))}" value="${ut[k] ? esc(String(ut[k])) : ""}"></label>`).join("")}</div>`;
}

// 30/12 (dono): casas por grupo — dentro de Grupos, cada grupo/tópico escolhe em quais casas o robô pega (nenhuma marcada = todas)
let CG_ABERTO = null;
function cgChaves(e) {
  const ks = [];
  for (const g of e.tg_grupos || []) if (g.tipster && !ks.includes(g.tipster)) ks.push(g.tipster);
  const cup = (e.tg_grupos || []).some(g => String(g.id) === "-1004331145790");
  if (cup) for (const t of (e.config.cupula_topicos || ["Superodds"])) { const k = t === "Superodds" ? "superodds" : t; if (!ks.includes(k)) ks.push(k); }
  return ks;
}
function cgDesenhar(e, forca) {
  const box = $("cgBox"); if (!box || !forca && CG_ABERTO && box.contains(document.activeElement)) return;
  const ks = cgChaves(e);
  if (!ks.length) { box.style.display = "none"; return; }
  box.style.display = "";
  const cg = e.config.casas_grupo || {};
  const casas = []; const vistas = new Set();
  for (const c of e.casas || []) { const b = c.k.split("~")[0]; if (!vistas.has(b)) { vistas.add(b); casas.push({k: b, n: (c.n || b).replace(/ · conta \d+$/, "")}); } }
  const nomeC = k => (casas.find(c => c.k === k) || {n: k}).n;
  box.innerHTML = `<h3 style="margin:0 0 4px">🏠 Casas por grupo</h3>
    <p class="suave" style="font-size:13px;margin:0 0 10px">Escolha em quais casas o robô pega as tips de cada grupo. Nenhuma marcada = <b>todas</b> as casas que você conectou.</p>
    ${ks.map(k => { const sel = cg[k] || []; const ab = CG_ABERTO === k;
      return `<div class="grupo" style="flex-wrap:wrap"><div style="flex:1"><h3>${esc(UT_NOME[k] || ("Cúpula · " + k))}</h3>
        <p class="suave" style="font-size:14px">${sel.length ? "Só: " + sel.map(x => esc(nomeC(x))).join(", ") : "Todas as casas"}</p></div>
        <button class="b b3" data-cg="${esc(k)}">${ab ? "Fechar" : "Escolher casas"}</button>
        ${ab ? `<div style="flex-basis:100%;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px;margin-top:10px">
          ${casas.map(c => `<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" data-cgc="${esc(c.k)}" ${sel.includes(c.k) ? "checked" : ""}> ${esc(c.n)}</label>`).join("")}</div>
          <div class="linha" style="flex-basis:100%;margin-top:10px"><button class="b b3" data-cgtodas="${esc(k)}">Todas as casas</button><button class="b b1" data-cgsalvar="${esc(k)}">Salvar</button></div>` : ""}</div>`; }).join("")}`;
}
document.addEventListener("click", async ev => {
  const t = ev.target.closest("[data-cg],[data-cgsalvar],[data-cgtodas]"); if (!t) return;
  if (t.dataset.cg !== undefined) { CG_ABERTO = CG_ABERTO === t.dataset.cg ? null : t.dataset.cg; cgDesenhar(EU, true); return; }
  const k = t.dataset.cgsalvar || t.dataset.cgtodas;
  const marc = t.dataset.cgtodas ? [] : [...document.querySelectorAll("#cgBox [data-cgc]:checked")].map(x => x.dataset.cgc);
  const cg = {...(EU.config.casas_grupo || {})}; cg[k] = marc;
  try { EU = await api("/config", {casas_grupo: cg}); CG_ABERTO = null; tudo(); cgDesenhar(EU, true); } catch (e) { alert(e.message); }
});

async function fecharJanela(casa) {
  if (!confirm("Fechar SEM salvar? Se você já entrou na conta, toque em Cancelar e use \"Terminei, salvar\".")) return;
  $("jTela").src = "about:blank"; $("fundo").classList.remove("ab"); janelaCasa = null;
  if (!casa) return;
  try { EU = await api("/janela_fechar", {casa}); tudo(); } catch (e) { alert(e.message); }
}

// 30/12 (Bika, 99play "Verification failed"): a casa não deixou entrar -> fecha e o robô passa a só avisar as tips dela
async function barrou() {
  const casa = janelaCasa, c = EU.casas.find(x => x.k === casa);
  // 30/12 (Bika, 99play): nela falhou com e sem proxy, mas em outra casa pode ser ele; com o proxy ligado, primeiro sugere tentar sem ele, uma vez
  if (casa && c && c.usa_px && !c.px_obrig && c.conta === 1 && confirm(`A ${c.n} está abrindo pelo seu proxy, e às vezes é o proxy que a casa recusa. Sem ele pode funcionar ou não.\n\nToque em OK para fechar a janela. Depois desmarque "abrir pelo meu proxy" no cartão da ${c.n} e tente conectar mais uma vez. Isso vale só para a ${c.n}: as outras casas continuam no seu proxy.\n\nJá tentou sem o proxy ou não quer desligar? Toque em Cancelar.`)) {
    $("jTela").src = "about:blank"; $("fundo").classList.remove("ab"); janelaCasa = null;
    try { EU = await api("/janela_fechar", {casa}); tudo(); } catch (e) { alert(e.message); }
    return;
  }
  if (!casa || !confirm("A casa mostrou uma verificação de segurança e não deixou você entrar?\n\nO robô vai te avisar as tips dela no Telegram, com o link, para você apostar na mão. Você pode tentar conectar de novo quando quiser.")) return;
  $("jTela").src = "about:blank"; $("fundo").classList.remove("ab"); janelaCasa = null;
  try { EU = await api("/janela_barrou", {casa}); tudo(); } catch (e) { alert(e.message); }
}

async function terminei() {
  const casa = janelaCasa;
  $("jTela").src = "about:blank";
  $("fundo").classList.remove("ab");
  janelaCasa = null;
  if (!casa) return;
  // 30/12: o painel confere se a conta ficou logada antes de dar a casa como conectada
  const card = document.querySelector(`[data-con="${casa}"]`); if (card) { card.disabled = true; card.textContent = "Conferindo o login…"; }
  try {
    EU = await api("/janela_fim", {casa}); tudo();
    if (EU.duvida) {   // 31/12 (Bika, Thunderpick): a verificação caiu na nossa conferência; quem sabe se entrou é a pessoa
      if (confirm(`Não consegui conferir a ${EU.duvida} por aqui, porque a casa pediu uma verificação.\n\nVocê viu o SEU SALDO na janela antes de tocar em Terminei?\n\nOK = sim, vi o saldo\nCancelar = não, a verificação travou`)) EU = await api("/janela_sim", {casa});
      else EU = await api("/janela_barrou", {casa});
      tudo();
    }
  } catch (e) { alert(e.message); try { EU = await api("/eu"); tudo(); } catch (_) {} }
}

function alertar(t) { $("salvo").textContent = t; }

// ---------------- admin
const PXMSG = {};   // o que deu no último "Salvar proxy" de cada cliente
const PXSEL = {};   // casas marcadas para receber o proxy colado, por cliente
const pxCasas = c => Object.keys(c.casas || {}).filter(k => c.casas[k].lib || c.casas[k].estado === "ok" || c.casas[k].px || k.includes("~"));
const pxNome = k => ((ADM.casas.find(q => q.k === k.split("~")[0]) || {}).n || k) + (k.includes("~") ? " " + k.split("~")[1] : "");
async function carregarAdm() {
  try { ADM = await api("/adm"); } catch (e) { return; }
  const pl = ADM.planos;
  $("chStatus").textContent = "· Telegram " + (ADM.tg_pronto ? "✓" : "falta") + " · Mercado Pago " + (ADM.mp_pronto ? "✓" : "falta");
  if (ADM.proxies) $("pxStatus").textContent = `· ${ADM.proxies.livres} livre(s) · ${ADM.proxies.em_uso} em uso`;
  $("listaCli").innerHTML = ADM.clientes.map(c => `<div class="card">
    <div class="linha" style="margin-bottom:8px"><h3>${esc(c.nome)} ${c.admin ? '<span class="tag t-az">dono</span>' : ""} ${c.track ? '<span class="tag t-ok">tem Cúpula Track</span>' : ""}</h3>
      <span class="suave" style="font-size:14px">${esc(c.telegram || "")}</span></div>
    <div class="form" style="margin-bottom:10px">
      <label class="campo">Plano<select data-ed="plano" data-id="${c.id}">${Object.entries(pl).map(([k, v]) => `<option value="${k}" ${k === c.plano ? "selected" : ""}>${esc(v[0])}</option>`).join("")}</select></label>
      <label class="campo">Pago até<input type="date" data-ed="pago_ate" data-id="${c.id}" value="${esc(c.pago_ate || "")}"></label>
      <label class="campo">Proxy do cliente ${c.proxy ? '<span class="tag t-ok">cadastrado</span>' : '<span class="tag t-av">sem proxy</span>'}
        <input type="password" autocomplete="off" data-pxp="${c.id}" placeholder="cole o novo aqui (host:porta:usuário:senha)"></label>
      <button class="b b2" data-pxpsalvar="${c.id}" style="align-self:end">Salvar como proxy principal</button>
    </div>
    <p class="suave" style="font-size:13px;margin-bottom:6px">Ou use só em algumas casas: cole o proxy acima, marque e salve (🌐 = já tem proxy próprio). As "sem proxy" estão com ele desligado: "Marcar todas" pula essas, e salvar nelas liga de novo.</p>
    <div class="chips">${pxCasas(c).map(k => `<button class="chip ${(PXSEL[c.id] || new Set()).has(k) ? "on" : "off"}" data-pxk="${k}" data-pxde="${c.id}" ${c.casas[k].px_off ? "data-pxoff=\"1\"" : ""} style="text-decoration:none">${esc(pxNome(k))}${c.casas[k].px_off ? " (sem proxy)" : c.casas[k].px ? " 🌐" : ""}</button>`).join("")}</div>
    <div class="linha" style="margin:10px 0"><button class="b b2" data-pxkmarcar="${c.id}">Marcar todas</button>
      <button class="b b2" data-pxksalvar="${c.id}">Salvar nas marcadas</button><button class="b b2" data-pxksalvar="${c.id}" data-pxtirar="1">Tirar das marcadas</button></div>
    <p data-pxpmsg="${c.id}" class="suave" style="font-size:14px;margin:0 0 10px">${esc(PXMSG[c.id] || "")}</p>
    <p class="suave" style="font-size:13px;margin-bottom:6px">Casas liberadas (toque para trocar)</p>
    <div class="chips">${ADM.casas.map(k => { const x = (c.casas || {})[k.k] || {};
      return `<button class="chip ${x.lib ? "on" : "off"}" data-cli="${c.id}" data-casa="${k.k}" data-lib="${x.lib ? 0 : 1}">${esc(k.n)}${x.estado === "ok" ? " ✓" : ""}</button>`; }).join("")}</div>
    ${Object.entries(c.casas || {}).filter(([k]) => k.includes("~")).map(([k, x]) => { const nm = ((ADM.casas.find(q => q.k === k.split("~")[0]) || {}).n || k) + " · conta " + k.split("~")[1];
      return `<div class="form" style="margin-top:10px"><label class="campo">${esc(nm)} ${x.px ? '<span class="tag t-ok">proxy ok</span>' : '<span class="tag t-av">falta proxy</span>'}${x.estado === "ok" ? " ✓ conectada" : ""}
        <input type="password" autocomplete="off" data-px="${k}" placeholder="proxy que o cliente mandou (host:porta:usuário:senha)"></label>
        <button class="b b2" data-pxsalvar="${k}" data-pxcli="${c.id}" style="align-self:end">Salvar proxy</button></div>`; }).join("")}
    <div class="linha" style="margin:12px 0 0"><span></span><button class="b b2" data-link="${c.id}">Gerar novo link</button></div>
  </div>`).join("");
  const nome = id => (ADM.clientes.find(c => c.id === id) || {}).nome || "?";
  $("eventos").innerHTML = ADM.eventos.map(e => `<div class="ap"><span class="suave" style="font-size:13px">${new Date(e.quando * 1000).toLocaleString("pt-BR", {day:"2-digit", month:"2-digit", hour:"2-digit", minute:"2-digit"})}</span>
    <div><b>${esc(nome(e.cliente))}</b><small>${esc(e.texto)}</small></div><div></div></div>`).join("") || `<p class="suave">Nada ainda.</p>`;
}
// 30/12 (dono): todo problema dos clientes (aposta que não saiu, página/janela que não abriu, proxy, login que caiu)
async function carregarProblemas() {
  let j; try { j = await api("/problemas"); } catch (e) { return; }
  const hm = q => new Date(q * 1000).toLocaleString("pt-BR", {day:"2-digit", month:"2-digit", hour:"2-digit", minute:"2-digit"});
  // 31/12 (vigia): o mesmo erro em vários jogos e clientes = uma linha só
  $("defeitosCard").hidden = !(j.defeitos || []).length;
  $("defeitos").innerHTML = (j.defeitos || []).map(d => `<div class="ap"><span class="suave" style="font-size:13px">${hm(d.ultima)}</span>
    <div><b>${esc(d.casa || "?")}</b> · ${d.vezes}x<small>${esc(d.motivo)}</small></div><div></div></div>`).join("");
  $("problemas").innerHTML = (j.problemas || []).map(p => `<div class="ap"><span class="suave" style="font-size:13px">${hm(p.quando)}</span>
    <div><b>${esc(p.nome || "?")}</b> <span class="suave">(cliente ${p.cliente})</span>${p.casa ? ` · <b>${esc(p.casa)}</b>` : ""}<small>${esc(p.texto)}</small></div><div></div></div>`).join("")
    || `<p class="suave">Nenhum problema até agora.</p>`;
}
setInterval(() => { if ((location.hash || "") === "#problemas" && EU && EU.admin) carregarProblemas(); }, 30000);

function mostrarLink(k) {
  $("linkTxt").textContent = location.origin + "/cliente/?k=" + k;
  $("linkBox").hidden = false; $("copiado").textContent = "";
  $("linkBox").scrollIntoView({behavior: "smooth", block: "center"});
}

addEventListener("hashchange", nav);
document.addEventListener("click", async e => {
  const t = e.target.closest("button"); if (!t) return;
  try {
    if (t.id === "botLigar") { const r = await api("/bot_link", {}); window.open(r.url, "_blank"); return; }
    if (t.dataset.con) abrirJanela(t.dataset.con);
    if (t.dataset.lgabre) { lgAberto.add(t.dataset.lgabre); tudo(); }
    if (t.dataset.lgcancela) { lgAberto.delete(t.dataset.lgcancela); tudo(); }
    if (t.dataset.lgapaga && confirm("Apagar o e-mail e a senha salvos dessa casa?")) { EU = await api("/login_apagar", {casa: t.dataset.lgapaga}); tudo(); }
    if (t.dataset.des) { EU = await api("/desconectar", {casa: t.dataset.des}); tudo(); }
    if (t.dataset.nova) { EU = await api("/conta_nova", {casa: t.dataset.nova}); tudo(); }
    if (t.dataset.apel) {   // 31/12 (Victor): qual conta é a "conta 2" (o robô lê o começo do e-mail; aqui o cliente corrige)
      const c0 = EU.casas.find(x => x.k === t.dataset.apel) || {}, nm = prompt(`Nome da ${c0.n} nos avisos (o começo do e-mail dela, por exemplo):`, c0.mail || "");
      if (nm !== null) { EU = await api("/conta_apelido", {casa: t.dataset.apel, nome: nm}); tudo(); }
      return; }
    if (t.dataset.tirar && confirm("Tirar essa conta do robô? A sessão dela é apagada.")) { EU = await api("/conta_remover", {casa: t.dataset.tirar}); tudo(); }
    if (t.dataset.pxk) { const s = PXSEL[t.dataset.pxde] = PXSEL[t.dataset.pxde] || new Set(), k = t.dataset.pxk, on = !s.has(k);
      s[on ? "add" : "delete"](k); t.classList.toggle("on", on); t.classList.toggle("off", !on); return; }
    if (t.dataset.pxkmarcar) { const id = t.dataset.pxkmarcar, bs = [...document.querySelectorAll(`[data-pxde="${id}"]:not([data-pxoff])`)], on = !bs.every(b => b.classList.contains("on"));
      PXSEL[id] = new Set(on ? bs.map(b => b.dataset.pxk) : []); bs.forEach(b => { b.classList.toggle("on", on); b.classList.toggle("off", !on); }); return; }
    if (t.dataset.pxpsalvar || t.dataset.pxksalvar) {   // 31/12 (Victor: "faz um botão pra salvar"): salva, testa e diz o que deu
      const so = !!t.dataset.pxksalvar, tirar = !!t.dataset.pxtirar, id = t.dataset.pxpsalvar || t.dataset.pxksalvar, casas = [...(PXSEL[id] || [])],
        i = document.querySelector(`input[data-pxp="${id}"]`), m = document.querySelector(`[data-pxpmsg="${id}"]`), v = i.value.trim();
      if (!v && !tirar) { m.textContent = "Cole o proxy no campo antes de salvar."; return; }
      if (so && !casas.length) { m.textContent = "Marque pelo menos uma casa."; return; }
      t.disabled = true; m.textContent = tirar ? "Tirando…" : "Salvando e testando…";
      try { PXMSG[id] = (await api(so ? "/adm/casas_proxy" : "/adm/editar", so ? {id: +id, casas, proxy: tirar ? "" : v} : {id: +id, proxy: v})).px_msg || "✓ Salvo.";
        delete PXSEL[id]; await carregarAdm(); }
      catch (x) { m.textContent = "❌ Não salvou: " + x.message; } finally { t.disabled = false; }
      return; }
    if (t.dataset.pxsalvar) { const i = document.querySelector(`input[data-px="${t.dataset.pxsalvar}"]`);
      ADM = await api("/adm/conta_proxy", {id: +t.dataset.pxcli, casa: t.dataset.pxsalvar, proxy: i.value}); carregarAdm(); }
    if (t.id === "entBt") { t.disabled = true; try { $("msgEntrar").textContent = ""; if (await entrarComCodigo($("entCod").value)) { $("entCod").value = ""; await carregar(); } } finally { t.disabled = false; } }
    if (t.id === "fAtalho") { const a = EU.filtro.atalho; document.querySelectorAll("[data-esp]").forEach(x => { const k = x.dataset.esp; x.checked = a.esportes.includes(k);
      if (x.checked) { document.querySelector(`[data-emin="${k}"]`).value = fOdd(a.min); document.querySelector(`[data-emax="${k}"]`).value = fOdd(a.max); } });
      filtroFaixas(); $("fMsg").textContent = "Confira e toque em Salvar o filtro."; }
    if (t.id === "fSalvar") await filtroSalvar({casa: fCasa, alerta: $("fAlerta").checked, lim: $("fLim").value, esp: Object.fromEntries([...document.querySelectorAll("[data-esp]")].filter(x => x.checked)
      .map(x => [x.dataset.esp, {min: document.querySelector(`[data-emin="${x.dataset.esp}"]`).value, max: document.querySelector(`[data-emax="${x.dataset.esp}"]`).value}]))});
    if (t.dataset.feditar) { fCasa = t.dataset.feditar; filtroDesenhar(EU, true); $("fMsg").textContent = `Mude o que quiser em ${fNome(EU, fCasa)} e toque em Salvar o filtro.`; $("filtroBox").scrollIntoView({behavior: "smooth", block: "start"}); }
    if (t.dataset.ftirar) await filtroSalvar({casa: t.dataset.ftirar, tirar: 1});
    if (t.id === "jFim") terminei();
    if (t.id === "jBarrou") barrou();
    if (t.id === "jFechar" || t.dataset.jfechar) fecharJanela(t.dataset.jfechar || janelaCasa);
    if (t.dataset.depositei) { EU = await api("/casa_saldo_ok", {casa: t.dataset.depositei}); tudo(); }
    if (t.id === "dEnv" || t.id === "dEnter") { const v = $("dTxt").value; $("dTxt").value = ""; digitarNaJanela(v, t.id === "dEnter"); }
    if (t.id === "dVer") { const p = $("dTxt").type === "password"; $("dTxt").type = p ? "text" : "password"; t.textContent = p ? "Esconder" : "Mostrar"; }
    if (t.dataset.m) { modo = t.dataset.m; document.querySelectorAll("#modos button").forEach(b => b.classList.toggle("on", b.dataset.m === modo)); }
    if (t.id === "evSalvar") {
      const q = {ev: $("evOn").checked, ev_de: $("evDe").value, ev_ate: $("evAte").value};
      for (const k of ["ev_min","ev_odd_min","ev_odd_max","ev_horas","ev_u_max","ev_u_jogo"]) q[k] = +$(k).value;
      q.ev_casas = [...document.querySelectorAll("[data-evc]")].filter(x => x.checked).map(x => x.dataset.evc);
      delete $("evCasas").dataset.mexeu; EU = await api("/config", q); tudo(); $("evSalvo").textContent = "Salvo.";
    }
    if (t.id === "salvar") {
      const q = {modo, contas_modo: $("contasValor").value, stake_ivi: $("stakeIvi").value === "1", coco_casa: $("cocoCasa").value, alt_fora: $("altFora").value === "1", perdidas: $("perdidas").value, perdidas_queda: $("perdidas_queda").value === "" ? 5 : +$("perdidas_queda").value,
                 unidade_tip: Object.fromEntries([...document.querySelectorAll("[data-ut]")].map(x => [x.dataset.ut, +x.value || 0]))}; for (const k of ["unidade", "teto", "lim_dia", "stop"]) q[k] = +$(k).value;
      EU = await api("/config", q); tudo(); $("salvo").textContent = "Salvo.";
    }
    if (t.id === "assTrack") { await api("/quero_track", {}); t.textContent = "Pedido enviado — a Cúpula vai te chamar"; t.disabled = true; }
    if (t.id === "pagar") { t.disabled = true; const r = await api("/pagar", {}); location.href = r.link; }
    if (t.dataset.pagar) { t.disabled = true; const r = await api("/pagar", {plano: t.dataset.pagar}); location.href = r.link; }
    if (t.id === "tgCod") { tgMsg("Pedindo o código…"); await api("/tg/codigo", {tel: $("tgTel").value}); tgPasso = "cod"; tgManual = false; tgDesenhar(); }
    if (t.id === "tgVolta") { tgPasso = "tel"; tgManual = true; tgDesenhar(); }
    if (t.id === "tgEntrar" || t.id === "tgEntrarS") {
      tgMsg("Entrando…");
      const r = await api("/tg/entrar", t.id === "tgEntrar" ? {codigo: $("tgCodigo").value} : {senha: $("tgSenha").value});
      if (r.senha) { tgPasso = "senha"; tgDesenhar(); } else { tgPasso = "tel"; await carregar(); location.hash = "grupos"; }
    }
    if (t.id === "tgVer") { tgMsg("Lendo os seus grupos…"); TGL = (await api("/tg/grupos", {})).grupos; tgDesenhar(); }
    if (t.id === "tgSalvar" || t.id === "tgSalvar2") {
      const ids = [...document.querySelectorAll("[data-tg]:checked")].map(x => +x.dataset.tg);
      EU = await api("/tg/escolher", {ids}); TGL = null; tudo();
    }
    if (t.id === "tgSair" && confirm("Desligar o seu Telegram do robô?")) { EU = await api("/tg/sair", {}); TGL = null; tudo(); }
    if (t.id === "chSalvar") {
      ADM = await api("/adm/chaves", {api_id: $("chId").value, api_hash: $("chHash").value, mp_token: $("chMp").value});
      $("chId").value = $("chHash").value = $("chMp").value = ""; $("chMsg").textContent = "Salvo."; carregarAdm(); carregar();
    }
    if (t.id === "pxSalvar") {
      t.disabled = true;
      try { const n = $("pxLista").value.trim().split("\n").filter(Boolean).length; ADM = await api("/adm/proxies", {lista: $("pxLista").value}); $("pxLista").value = ""; $("pxMsg").textContent = n + " linha(s) enviada(s)."; carregarAdm(); }
      catch (x) { $("pxMsg").textContent = x.message; } finally { t.disabled = false; }
    }
    if (t.id === "novoBt") $("novoForm").hidden = !$("novoForm").hidden;
    if (t.id === "criar") {
      const r = await api("/adm/novo", {nome: $("nNome").value.trim() || "Cliente", telegram: $("nTg").value.trim(), plano: $("nPlano").value});
      $("novoForm").hidden = true; $("nNome").value = ""; $("nTg").value = "";
      await carregarAdm(); mostrarLink(r.chave);
    }
    if (t.dataset.link) { const r = await api("/adm/link", {id: +t.dataset.link}); mostrarLink(r.chave); }
    if (t.dataset.cli) { ADM = await api("/adm/casa", {id: +t.dataset.cli, casa: t.dataset.casa, lib: +t.dataset.lib}); carregarAdm(); if (+t.dataset.cli) carregar(); }
    if (t.id === "copiar") { try { await navigator.clipboard.writeText($("linkTxt").textContent); $("copiado").textContent = "Copiado."; } catch (x) { $("copiado").textContent = "Selecione e copie à mão."; } }
  } catch (x) { alertar(x.message); if (t.id && t.id.startsWith("tg")) tgMsg(x.message); if (t.id === "pagar" || t.dataset.pagar) { t.disabled = false; alert(x.message); } if (t.dataset.cli || t.dataset.link) alert(x.message); }
});
// 30/12 (dono: "depois que eu ativar os grupos, essa lista precisa sumir"): cada chave de grupo já salva; "Pronto" fecha a lista
document.addEventListener("change", async e => {
  if (!e.target.dataset || e.target.dataset.tg === undefined) return;
  const ids = [...document.querySelectorAll("[data-tg]:checked")].map(x => +x.dataset.tg);
  try { EU = await api("/tg/escolher", {ids}); tgMsg("✓ salvo"); cupDesenhar(); cgDesenhar(EU); }
  catch (er) { e.target.checked = !e.target.checked; tgMsg(er.message); }
});
document.addEventListener("change", async e => {
  const t = e.target;
  try {
    if (t.dataset.pxcasa) {
      try { EU = await api("/casa_proxy", {casa: t.dataset.pxcasa, on: t.checked}); tudo();
        if (EU.casas.find(x => x.k === t.dataset.pxcasa)?.estado === "ok") alert("Pronto. Como o site vai ver outro endereço, toque em \"Entrar de novo\" nessa casa para a conta não cair.");
      } catch (e) { alert(e.message); t.checked = !t.checked; } return; }
    if (t.dataset.ativa) { EU = await api("/casa_ativa", {casa: t.dataset.ativa, on: t.checked}); tudo(); return; }
    if (t.dataset.g) { const g = {}; document.querySelectorAll("[data-g]").forEach(x => g[x.dataset.g] = x.checked); EU = await api("/grupos", {grupos: g}); tudo(); }
    if (t.dataset.ed) {
      await api("/adm/editar", {id: +t.dataset.id, [t.dataset.ed]: t.value.trim()});
      carregarAdm();
    }
  } catch (x) { alertar(x.message); }
});
addEventListener("keydown", e => {
  if (e.key === "Escape" && $("fundo").classList.contains("ab")) terminei();
  if (e.key === "Enter" && e.target.id === "dTxt") { e.preventDefault(); const v = $("dTxt").value; $("dTxt").value = ""; digitarNaJanela(v, true); }
});
entrarComLink().then(carregar);
setInterval(() => { if (EU && !document.hidden) apostas(); }, 30000);
}
