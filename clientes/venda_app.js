const $ = id => document.getElementById(id);
const NOMES = {basico: "Start · R$ 49,90/mês", pro: "Pro · R$ 97/mês", completo: "Elite · R$ 197/mês", teste: "teste grátis de 2 dias"};
let plano = null;
const CASAS = [["CocoBet","Futebol, basquete, superodds"],["Bota Ficha","Futebol e basquete"],["1win","Simples e múltiplas"],["Bullsw","Mesma base da CopaWin"],["CopaWin","Futebol"],["BR365","Futebol e basquete"],["99play","Bilhete lateral"],["Betou","Mesma base da 99play"],["Ivibet","Quando paga igual ou mais"],["Betako","Linhas EV+"]];
const img = n => LOGOS[n] ? `<img src="data:image/webp;base64,${LOGOS[n]}" alt="">` : `<i class="lq">${n.slice(0, 2).toUpperCase()}</i>`;
$("casasG").innerHTML = CASAS.map(([n, d]) => `<div class="casa">${img(n)}<div><b>${n}</b></div></div>`).join("");
document.querySelectorAll("[data-logo]").forEach(e => { const l = LOGOS[e.dataset.logo]; if (l) e.src = "data:image/webp;base64," + l; });
document.addEventListener("click", e => {
  const b = e.target.closest("[data-plano]");
  if (b) { plano = b.dataset.plano; $("fTit").textContent = plano === "teste" ? "Começar o teste grátis de 2 dias" : "Assinar o " + NOMES[plano]; $("fIr").textContent = plano === "teste" ? "Começar o teste grátis" : "Ir para o pagamento"; $("fErro").hidden = true; $("fundo").hidden = false; $("fNome").focus(); }
  if (e.target.id === "fFechar" || e.target.id === "fundo") $("fundo").hidden = true;
});
$("form").addEventListener("submit", async e => {
  e.preventDefault();
  $("fIr").disabled = true; $("fIr").textContent = "Criando sua conta...";
  try {
    const r = await fetch("api/cadastro", {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({nome: $("fNome").value.trim(), telegram: $("fTg").value.trim(), plano})});
    const j = await r.json();
    if (!r.ok) throw new Error(j.erro || "não deu certo, tente de novo");
    location.href = j.link || "./";
  } catch (x) {
    $("fErro").textContent = x.message; $("fErro").hidden = false;
    $("fIr").disabled = false; $("fIr").textContent = plano === "teste" ? "Começar o teste grátis" : "Ir para o pagamento";
  }
});
