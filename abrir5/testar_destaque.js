const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const script=fs.readFileSync(__dirname+'/destaque.js','utf8');
function simular(origem,hostname='99play.io',autoBilhete=true){
  const eventos={},saida=[],lista=[];
  const criar=nome=>{
    const botao={textContent:'Adicionar',clicks:0,click(){this.clicks++;}};
    const el={textContent:'SUPER ODD 1.50',getClientRects:()=>[1],getBoundingClientRect:()=>({left:100,right:350,top:120,width:250,height:200}),
      scrollIntoView(){},contains:x=>x===botao,querySelectorAll:q=>q.startsWith('li')?[{innerText:nome}]:[botao],
      setAttribute(){el.marcado=true},removeAttribute(){el.marcado=false}};
    const reg={querySelector:()=>({textContent:'SUPER ODDS DA PARTIDA'})};
    el.closest=()=>reg;
    botao.closest=()=>el;
    if(hostname==='betarobet.com'){
      el.textContent=nome;
      el.childNodes=[{nodeType:3,nodeValue:nome},botao];
      botao.textContent='Adicionar 1,40 1,60';
      el.querySelectorAll=q=>q.startsWith('li')?[]:[botao];
    }
    if(hostname==='velvetspin.io'){
      el.childNodes=[nome,'1,40','1,60'].map(nodeValue=>({nodeType:3,nodeValue}));
      el.textContent=nome+' 1,40 1,60';
      el.getAttribute=()=>String(!!el.selecionado);
      el.contains=x=>x===el;
      el.clicks=0;
      el.click=function(){this.clicks++; this.selecionado=true;};
      el.botao=el;lista.push(el);return el;
    }
    el.botao=botao;lista.push(el);return el;
  };
  const camada=[];
  const doc={visibilityState:'visible',querySelectorAll:q=>q.startsWith('article')?(hostname==='velvetspin.io'?[]:lista):q.startsWith('button')&&hostname==='velvetspin.io'?lista:[],head:{append(){}},body:{append(...els){camada.push(...els)}},
    createElement:()=>({setAttribute(){},style:{}}),addEventListener:(e,f)=>eventos[e]=f};
  const runtime={getManifest:()=>({name:origem?'Erik':'Destino'}),sendMessage:async m=>{saida.push(m)},
    onMessage:{addListener:f=>eventos.receber=f}};
  vm.runInNewContext(script,{chrome:{extension:{},runtime},location:{hostname,hash:'#/event/123',pathname:'/sports'},
    document:doc,window:doc,innerHeight:800,crypto:globalThis.crypto,TextEncoder,setTimeout,setInterval:f=>eventos.tick=f,
    __cupulaAutoBilhete:autoBilhete});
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
  assert.equal(d.botao.clicks,1);
  assert.equal(outro.botao.clicks,0);
  // Próximo tick não pode clicar de novo no mesmo evento!
  await b.eventos.tick();
  assert.equal(d.botao.clicks,1);
  await trocar('Adicionar');assert.ok(!d.marcado);
  const repetido=b.criar(nome);await trocar('No bilhete');
  assert.ok(!repetido.marcado&&!d.marcado);
  assert.equal(repetido.botao.clicks,0);
  // Com autoBilhete desligado não clica em Adicionar
  const manual=simular(false,'99play.io',false);
  const cm=manual.criar(nome);
  manual.eventos.receber({...a.saida.at(-1),marca:require('node:crypto').createHash('sha256').update(JSON.stringify([nome.replace('5.5','5.5')])).digest('hex'),key:'99play:123',ate:Date.now()+60000});
  await manual.eventos.tick();
  assert.equal(cm.botao.clicks,0);
  const j=simular(false), nomeJa='ja morant (por) mais 1.5 3pt conseguidos (incluindo prorrogação)';
  const marca= require('node:crypto').createHash('sha256').update(JSON.stringify([nomeJa])).digest('hex');
  const ja=j.criar(nomeJa.replace(' 3pt','3pt'));
  const clone=j.criar(nomeJa);
  clone.getBoundingClientRect=()=>({width:0,height:0});
  j.eventos.receber({marca,key:'99play:123',ate:Date.now()+60000});
  await j.eventos.tick();
  assert.ok(ja.marcado && !clone.marcado);
  assert.equal(ja.botao.clicks,1);
  assert.equal(j.camada[0].style.display,'block');
  assert.equal(j.camada[1].textContent,'★ ERIK · NO BILHETE');
  console.log('Destaque, bilhete assistido (1 clique), mercado diferente, remoção e duplicidade OK');
  for(const [dominio,casa] of Object.entries({'betarobet.com':'betaro','trunfopt.com':'trunfobet',
    'betou.fun':'betou','br365.io':'br365','velvetspin.io':'velvetspin'})){
    const origem=simular(true,dominio),destino=simular(false,dominio);
    const escolhido=origem.criar(nome),correto=destino.criar(nome),errado=destino.criar('Outro mercado');
    const p=origem.eventos.click({target:escolhido.botao,isTrusted:true});
    if(casa==='velvetspin') escolhido.selecionado=true;
    else escolhido.botao.textContent='No bilhete';
    await p;
    const aviso={...origem.saida.at(-1),ate:Date.now()+60000};
    assert.equal(aviso.key,casa+':123');
    destino.eventos.receber({...aviso,key:'99play:123'});
    await destino.eventos.tick();assert.ok(!correto.marcado);
    destino.eventos.receber(aviso);await destino.eventos.tick();
    assert.ok(correto.marcado&&!errado.marcado,casa);
    console.log(casa,'OK');
  }
})();
