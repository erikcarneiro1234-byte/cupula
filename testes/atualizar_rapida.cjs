const fs = require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const html=fs.readFileSync(require("node:path").join(__dirname,"../track_modelo.html"),"utf8");
const js=html.split("<script>")[1].split("</script>")[0];
new vm.Script(js);
const trechos = js.slice(js.indexOf("let filaEdicoes"),js.indexOf("async function requisicaoTrack"))+
 js.slice(js.indexOf("function linhaPainel"),js.indexOf("async function faz("));
const calls=[], historico={id:"h1"}, fixo={id:"2",valor:12};
const ctx={aba:"atu",sessaoCentral:0,gerCentral:0,modo:"u",FR:{green:1,red:-1},comHora:()=>null,
 D:{unidade:50,casas:[],apostas:[historico,{id:"1",valor:50},fixo]},TODAS:[],pinta(){},el:()=>({}),
 $:()=>({replaceChildren(){}}),requisicaoTrack:(nome,p)=>new Promise((resolve,reject)=>calls.push({p,resolve,reject}))};
vm.createContext(ctx);vm.runInContext(trechos,ctx);
ctx.TODAS=ctx.D.apostas.map(ctx.linhaPainel);
const enviar=(campos,id="1")=>ctx.api("editar",{ids:[id],campos});
const confirmar=(n,b)=>calls[n].resolve({edicao_parcial:true, apostas:[{id:"1",...b}]});
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const a=enviar({odd:2}), b=enviar({valor:75});
 await tick();assert.equal(calls.length,1);assert(calls[0].p.atualizar);
 confirmar(0,{valor:50,odd:2});ctx.recebe(await a);await tick();
 confirmar(1,{valor:75,odd:2});ctx.recebe(await b);
 assert.equal(ctx.TODAS[1].valor,1.5);assert.equal(ctx.D.apostas[1].valor,75);
 assert.equal(ctx.D.apostas[0],historico);assert.equal(ctx.D.apostas[2],fixo);
 const c=enviar({status:"green",casa:"Teste"});await tick();
 confirmar(2,{valor:75,odd:2,status:"green",casa:"Teste"});ctx.recebe(await c);
 assert.equal(ctx.TODAS[1].lucroR,75);assert.equal(ctx.TODAS[1].casa,"Teste");
 const d=enviar({odd:3});await tick();calls[3].resolve({edicao_parcial:true,apostas:[]});
 await assert.rejects(d,/incompleta/);assert.equal(ctx.TODAS[1].odd,2);
 const e=enviar({odd:2},"h1");await tick();assert(!calls[4].p.atualizar);
 calls[4].resolve({apostas:[historico]});await e;
 assert(!ctx.edicaoPontual({ids:["1"],campos:{obs:"nota"}}));
 console.log("OK: ordem, unidade, valor, resultado, casa, resposta incompleta e historico.");
})().catch(e=>{console.error(e);process.exitCode=1});