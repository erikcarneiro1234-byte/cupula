// Testes locais do código da Central sem rede ou contas reais.
const assert = require("node:assert/strict"), fs = require("node:fs"), vm = require("node:vm");
const html=fs.readFileSync(require("node:path").join(__dirname,"../track_modelo.html"),"utf8");
const js=html.split("<script>")[1].split("</script>")[0];
new vm.Script(js);
const fragment=js.slice(js.indexOf("// Central: seleção local"),js.indexOf("function pintaJogos()"));
function el(tag,cls="",text="") {
  const classes=new Set(cls.split(" "));
  return {style:{},children:[],textContent:text,attr:{},classList:{toggle(k,on){if(on)classes.add(k);else classes.delete(k)}},
    setAttribute(k,v){this.attr[k]=v},append(...a){this.children.push(...a)},replaceChildren(...a){this.children=a}};
}
const L=el(), calls=[], avisos=[];
let time=0, timer;
const ctx={D:{},aba:"cen",Date:{now:()=>time},window:{addEventListener(){}},el,
  AP:["1","2"].map(id=>({id,casa:"Teste",status:"pendente",conta_lista:["a"]})),
  contasDe:()=>["a","b","c"].map(id=>({id,nome:id})),contasDaAposta:b=>b.conta_lista,
  $:id=>id==="cLista"?L:el(),dec:String,rsR:String,avisa:t=>avisos.push(t),
  setTimeout:f=>timer=f,clearTimeout:()=>timer=null,
  api:(n,p)=>new Promise((resolve,reject)=>calls.push({n,p,resolve,reject})),
  recebe:j=>{ctx.AP=j.apostas;ctx.pintaCentral()}};
vm.createContext(ctx); vm.runInContext(fragment,ctx); ctx.pintaCentral();
const buttons=(i=0)=>L.children[i].children.at(-1).children;
const sel=(i=0)=>buttons(i).slice(0,3).filter(b=>b.attr["aria-pressed"]==="true").map(b=>b.children[2]).join("");
const tick=()=>{time+=200;const f=timer;timer=null; if(f)f()};
const settle=()=>new Promise(r=>setImmediate(r));
ctx.D.apostas=ctx.AP;
ctx.TODAS=ctx.AP;
for (const b of ctx.AP) b.k=1;
async function ok(i){
  const {p,resolve}=calls[i];
  assert.equal(p.central,true);assert.equal(p.casa_central,"Teste");
  resolve({parcial:true,apostas:[{id:p.ids[0],conta_lista:p.lista,valor:p.lista.length*50}]});
  await settle();
}
(async()=>{
  buttons()[0].onclick(); assert.equal(sel(),"a");assert.equal(calls.length,0);
  buttons()[1].onclick();assert.equal(sel(),"ab");buttons()[2].onclick();assert.equal(sel(),"abc");
  assert.equal(calls.length,0);tick();assert.equal(calls.length,1);
  buttons()[0].onclick();ctx.pintaCentral();assert.equal(sel(),"bc");
  buttons(1)[3].onclick();assert.equal(sel(1),"abc");tick();assert.equal(calls.length,1);
  await ok(0);assert.equal(sel(),"bc");assert.equal(calls[1].p.lista.join(""),"bc");
  await ok(1);assert.equal(calls[2].p.ids[0],"2");await ok(2);
  assert.equal(sel(1),"abc");assert.equal(sel(),"bc");
  assert.equal(ctx.AP[0].valorR,100);assert.equal(ctx.AP[1].valorR,150);
  buttons()[3].onclick();tick();calls[3].reject(new Error());await settle();
  assert.equal(sel(),"bc");assert.match(avisos.at(-1),/confirmar/);
  buttons()[3].onclick();tick();calls[4].resolve({apostas:ctx.AP});await settle();assert.equal(sel(),"bc");
  buttons()[3].onclick();tick();ctx.limparCentral();ctx.pintaCentral();assert.equal(sel(),'bc');await ok(5);assert.equal(sel(),"bc");
  buttons()[3].onclick();tick();
  calls[6].resolve({apostas:ctx.AP.map(b=>b.id==="1"?{...b,conta_lista:["a","b","c"]}:b)});
  await settle();assert.equal(sel(),"abc");
  console.log("OK: resposta imediata, agrupamento, cliques durante salvamento, segunda aposta, Todas, minimo, falha, divergencia, sessao.");
})().catch(e=>{console.error(e);process.exitCode=1});