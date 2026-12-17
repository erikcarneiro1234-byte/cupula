const assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs');
const url='https://99play.me/sports#/event/12345678';
let abas=[], novas=[], pedidos=[], ativadas=[];
const chrome={runtime:{onMessage:{addListener(){}},getManifest:()=>({name:'Erik',host_permissions:['https://99play.me/*','https://99play.io/*','https://betarobet.com/*','https://trunfopt.com/*']}),
sendNativeMessage:async (host,m)=>{pedidos.push(m.url);return {status:'ok'}}},
tabs:{query:async()=>abas,get:async id=>abas.find(t=>t.id===id),create:async a=>{novas.push(a);return {...a,id:3}},update:async(id,opt)=>ativadas.push([id,opt.active]),onUpdated:{addListener(){}},onCreated:{addListener(){}}},
windows:{getAll:async()=>[{id:1}],get:async()=>({focused:true})},action:{setBadgeText(){}}};
const ctx={chrome,URL};
vm.runInNewContext(fs.readFileSync(__dirname+'/worker.js','utf8').replace(/^\uFEFF/,''),ctx);
(async()=>{
  await Promise.all([ctx.abrir(url),ctx.abrir(url)]);
  assert.equal(novas.length,1);assert.equal(novas[0].active,false);
  abas=[{windowId:1,id:3,url}];
  await ctx.aoFocar(2);
  assert.equal(ativadas.length,0);
  await ctx.aoFocar(1);
  assert.deepEqual(ativadas,[[3,true]]);
  abas=[{windowId:1,id:4,url:url.replace('.me','.io')+'1'},{windowId:1,id:5,pendingUrl:url+'2'}];
  await ctx.abrir(url+'1');await ctx.abrir(url+'2');await ctx.abrir(url.replace('.me','.me.fake'));
  assert.equal(novas.length,1);
  const betaro=url.replace('99play.me','betarobet.com');
  abas=[{windowId:1,id:6,active:true,url:'https://br365.io/sports#/betHistory'},
        {windowId:1,id:7,url:betaro}];
  await ctx.abrir(betaro);
  assert.equal(ativadas.length,1);
  await ctx.aoFocar(1);
  await ctx.aoFocar(1);
  assert.deepEqual(ativadas,[[3,true],[7,true]]);
  assert.equal(novas.length,1);
  await ctx.verificar({active:true},url.replace('sports','sports?privado=abc')+'3');
  assert.deepEqual(pedidos,[url+'3']);
  const injetadas=[],entregas=[];
  abas=[{id:9,url,windowId:1},{id:10,url,incognito:true},{id:11,url:betaro}];
  chrome.scripting={executeScript:async p=>injetadas.push(p.target.tabId)};
  chrome.tabs.sendMessage=async id=>{
    if(!injetadas.includes(id)) throw Error('aba antiga');
    entregas.push(id);return {recebido:true};
  };
  const aviso={key:'99play:12345678',ate:Date.now()+60000,marca:'teste'};
  await ctx.distribuir(aviso);
  await ctx.distribuir({...aviso,ate:aviso.ate+1});
  assert.deepEqual(injetadas,[9]);
  assert.deepEqual(entregas,[9,9]);
  await ctx.aoFocar(1);
  assert.deepEqual(ativadas.at(-1),[9,true]);
  assert.equal(novas.length,1);
  const trunfo='https://trunfopt.com/sports?bt-path=%2Fbets#/sport/67/category/522/championship/2980/event/18349077';
  const curto='https://trunfopt.com/sports#/event/18349077';
  assert.equal(ctx.evento(trunfo).key,ctx.evento(curto).key);
  assert.equal(ctx.evento(trunfo.replace('pt.com','pt.com.fake')),undefined);
  await ctx.abrir(trunfo);await ctx.abrir(curto);
  assert.equal(novas.length,2); assert.equal(novas[1].url,trunfo); assert.equal(novas[1].active,false);
  console.log('Abas OK');
})();
