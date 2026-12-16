const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const script=fs.readFileSync(__dirname+'/destaque.js','utf8');
function simular(origem){
  const eventos={},saida=[],lista=[];
  const criar=nome=>{
    const botao={textContent:'Adicionar'};
    const el={textContent:'SUPER ODD 1.50',getClientRects:()=>[1],getBoundingClientRect:()=>({left:100,right:350,top:120,width:250,height:200}),
      scrollIntoView(){},contains:x=>x===botao,querySelectorAll:q=>q.startsWith('li')?[{innerText:nome}]:[botao],
      setAttribute(){el.marcado=true},removeAttribute(){el.marcado=false}};
    botao.closest=()=>el;
    el.botao=botao;lista.push(el);return el;
  };
  const camada=[];
  const doc={visibilityState:'visible',querySelectorAll:()=>lista,head:{append(){}},body:{append(...els){camada.push(...els)}},
    createElement:()=>({setAttribute(){},style:{}}),addEventListener:(e,f)=>eventos[e]=f};
  const runtime={getManifest:()=>({name:origem?'Erik':'Destino'}),sendMessage:async m=>{saida.push(m)},
    onMessage:{addListener:f=>eventos.receber=f}};
  vm.runInNewContext(script,{chrome:{extension:{},runtime},location:{hash:'#/event/123',pathname:'/sports'},
    document:doc,window:doc,innerHeight:800,crypto:globalThis.crypto,TextEncoder,setTimeout,setInterval:f=>eventos.tick=f});
  return {criar,eventos,saida,camada};
}
(async()=>{
  const a=simular(true), b=simular(false);
  const nome='Stephon Castle (SAS) mais 5.5 Assistências (incluindo Prorrogação)';
  const c=a.criar(nome),d=b.criar(nome.replace('5.5','5,5')),outro=b.criar(nome.replace('Assistências','Pontos'));
  const trocar=async text=>{
    const concluido=a.eventos.click({target:c.botao,isTrusted:true});
    c.botao.textContent=text;await concluido;
    b.eventos.receber({...a.saida.at(-1),key:'99play:123',ate:Date.now()+10000});
    await b.eventos.tick();
  };
  await trocar('No bilhete');assert.ok(d.marcado);assert.ok(!outro.marcado);
  assert.equal(d.botao.textContent,'Adicionar');
  await trocar('Adicionar');assert.ok(!d.marcado);
  const repetido=b.criar(nome);await trocar('No bilhete');
  assert.ok(!repetido.marcado&&!d.marcado);
  const j=simular(false), nomeJa='ja morant (por) mais 1.5 3pt conseguidos (incluindo prorrogação)';
  const marca= require('node:crypto').createHash('sha256').update(JSON.stringify([nomeJa])).digest('hex');
  const ja=j.criar(nomeJa.replace(' 3pt','3pt'));
  const clone=j.criar(nomeJa);
  clone.getBoundingClientRect=()=>({width:0,height:0});
  j.eventos.receber({marca,key:'99play:123',ate:Date.now()+60000});
  await j.eventos.tick();
  assert.ok(ja.marcado && !clone.marcado);
  assert.equal(j.camada[0].style.display,'block');
  assert.equal(j.camada[1].textContent,'★ ERIK');
  console.log('Destaque, mercado diferente, remoção e duplicidade OK');
})();
