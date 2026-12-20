(() => {
  if (chrome.extension.inIncognitoContext) return;
  if (globalThis.__cupulaDestaque) return;
  globalThis.__cupulaDestaque=true;
  const origem = chrome.runtime.getManifest().name.endsWith('Erik');
  const seletor = 'article,[role="article"]';
  const botoes='button,[role="button"]';
  const slug=location.hostname.replace(/^www\./,'').split('.')[0];
  const casa=({trunfopt:'trunfobet',betarobet:'betaro'})[slug] || slug;
  const normal = s => s.normalize('NFKC').toLowerCase().replace(/(\d),(?=\d)/g,'$1.')
    .replace(/\s+/g,' ').trim();
  function jogo() {
    const id = location.hash.match(/^#\/(?:sport\/\d+\/(?:category\/\d+\/championship\/\d+\/)?)?event\/(\d{1,16})\/?$/);
    return /^\/sports\/?$/.test(location.pathname) && id ? casa+':'+id[1] : '';
  }
  function regiao(el) {
    const titulo=el.querySelector?.('#match-offers-title,h1,h2,h3,h4,h5,h6,[role="heading"]');
    return titulo && /super\s*odds? (da|desta) partida/i.test(titulo.textContent);
  }
  function estado(b) {
    const texto=normal(b.textContent);
    if (/^no bilhete/.test(texto)) return true;
    if (/^adicionar/.test(texto)) return false;
    const valor=b.getAttribute?.('aria-pressed') ?? b.getAttribute?.('aria-checked');
    return valor==='true'?true:valor==='false'?false:null;
  }
  function nomeCartao(el,b) {
    const partes=[];
    function ler(n) {
      if (n===b && b!==el) return;
      if (n.nodeType===3) {
        const txt=normal(n.nodeValue);
        if(txt) partes.push(txt);
      } else if (!['STYLE','SVG','SCRIPT'].includes(n.tagName?.toUpperCase())) {
        for(const filho of n.childNodes || []) ler(filho);
      }
    }
    ler(el);
    if (el===b) {
      // Na Velvet as duas últimas cotações fazem parte do botão.
      for(let i=0;i<2 && /^\d+\.\d+$/.test(partes.at(-1));i++) partes.pop();
    }
    return partes.join(' ');
  }
  function cartoes() {
    const lista = [];
    for (const el of document.querySelectorAll(seletor)) {
      if (!el.getClientRects().length) continue;
      const controles = [...el.querySelectorAll(botoes)].filter(b=>
        /^(adicionar|no bilhete)/.test(normal(b.textContent)));
      if (controles.length!==1) continue;
      if (!/super\s*odd/i.test(el.textContent) && !emOfertas(el)) continue;
      const itens = [...el.querySelectorAll('li,[role="listitem"]')]
        .map(li=>normal(li.innerText || li.textContent)).filter(Boolean);
      if (!itens.length) itens.push(nomeCartao(el,controles[0]));
      if (!itens.length || itens.some(x=>x.length<6 || x.length>500)) continue;
      lista.push({el, botao: controles[0], nome:JSON.stringify(itens), selecionado:estado(controles[0])});
    }
    if (casa!=='99play') {
      for(const b of document.querySelectorAll('button[aria-pressed],[role="button"][aria-pressed],button[aria-checked]')) {
        if(!b.getClientRects().length || lista.some(c=>c.el.contains(b)) || !emOfertas(b)) continue;
        const nome=nomeCartao(b,b);
        if(nome.length>=6 && nome.length<=500 && estado(b)!==null)
          lista.push({el:b, botao:b, nome:JSON.stringify([nome]),selecionado:estado(b)});
      }
    }
    return lista;
  }
  function emOfertas(el) {
    const area=el.closest('section,[role="region"],[aria-labelledby="match-offers-title"]');
    if (area && regiao(area)) return true;
    for(let p=el.parentElement;p && p!==document.body;p=p.parentElement) {
      if (p.querySelectorAll('article,button').length>70) break;
      if (regiao(p)) return true;
    }
    return false;
  }
  async function resumo(nome) {
    const bytes = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(nome));
    return Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('');
  }
  if (origem) {
    let versao=0;
    document.addEventListener('click',async e=>{
      const key=jogo();
      if (!key || !e.isTrusted || !e.target.closest(seletor+','+botoes)) return;
      const alvo=cartoes().find(c=>c.el.contains(e.target));
      if (!alvo) return;
      const atual=++versao;
      for (let i=0;i<24;i++) {
        await new Promise(r=>setTimeout(r,150));
        if (atual!==versao || jogo()!==key) return;
        const iguais=cartoes().filter(c=>c.nome===alvo.nome);
        if (iguais.length!==1 || iguais[0].selecionado===alvo.selecionado) continue;
        const marca=iguais[0].selecionado ? await resumo(alvo.nome) : '';
        if (atual===versao && jogo()===key) chrome.runtime.sendMessage({marca,key}).catch(()=>{});
        return;
      }
    },true);
    return;
  }
  const moldura=document.createElement('div');
  moldura.style.cssText='position:fixed;z-index:2147483646;pointer-events:none;display:none;box-sizing:border-box;border:5px solid #ffb000;border-radius:12px;box-shadow:inset 0 0 0 2px #653000';
  const etiqueta=document.createElement('span');
  etiqueta.textContent='★ ERIK';
  etiqueta.setAttribute('role','status');
  etiqueta.style.cssText='position:fixed;z-index:2147483646;pointer-events:none;background:#ffbe32;color:#241700;border-radius:5px;font:bold 12px Arial;padding:3px 7px;display:none';
  document.querySelectorAll('[data-cupula-overlay]').forEach(el=>el.remove());
  for(const el of [moldura,etiqueta]) el.setAttribute('data-cupula-overlay','');
  document.body.append(moldura,etiqueta);
  let ativo, alvo, anterior, versao=0, visto='';
  let ultimo=0,sinal;
  // Assistente de bilhete: APENAS adiciona a seleção ao bilhete (NUNCA clica em Apostar/Confirmar).
  const autoBilhete = globalThis.__cupulaAutoBilhete !== false;
  const tentados = new Set();
  function seguroParaAdicionar(item) {
    const b = item?.botao;
    if (!b || typeof b.click !== 'function' || item.selecionado !== false) return false;
    const txt = normal(b.textContent || '');
    if (/\b(apostar|fazer aposta|confirmar|place bet|enviar aposta|bet now|finalizar)\b/i.test(txt)) return false;
    if (/^adicionar\b/.test(txt)) return true;
    const valor = b.getAttribute?.('aria-pressed') ?? b.getAttribute?.('aria-checked');
    return valor === 'false';
  }
  function tentarAdicionar(item, ate) {
    if (!autoBilhete || !ate || tentados.has(ate)) return false;
    if (!seguroParaAdicionar(item)) return false;
    tentados.add(ate);
    try {
      item.botao.click();
      return true;
    } catch {
      return false;
    }
  }
  function rotuloEtiqueta(noBilhete) {
    etiqueta.textContent = noBilhete ? '★ ERIK · NO BILHETE' : '★ ERIK';
    etiqueta.style.background = noBilhete ? '#22c55e' : '#ffbe32';
    etiqueta.style.color = noBilhete ? '#052010' : '#241700';
  }
  function indicar(texto) {
    if(sinal===texto) return;
    sinal=texto;
    chrome.runtime.sendMessage({sinal:texto}).catch(()=>{});
  }
  function visibilidade(el) {
    const r=el.getBoundingClientRect();
    if(!r.width || !r.height) return 0;
    let a=r.left,b=r.right;
    for(let p=el.parentElement;p && p!==document.body;p=p.parentElement) {
      if(getComputedStyle(p).overflowX==='visible') continue;
      const caixa=p.getBoundingClientRect();
      a=Math.max(a,caixa.left); b=Math.min(b,caixa.right);
    }
    return Math.max(0,b-a)/r.width;
  }
  function posicionar() {
    if (!ativo) return;
    const r=ativo.getBoundingClientRect();
    const visivel=r.top>=0 && r.left>=0 && r.top<innerHeight && visibilidade(ativo)>.8;
    if(!moldura.isConnected) document.body.append(moldura,etiqueta);
    Object.assign(moldura.style,{display:visivel?'block':'none',top:r.top+'px',left:r.left+'px',
      width:r.width+'px',height:r.height+'px'});
    etiqueta.style.display=visivel?'block':'none';
    etiqueta.style.top=Math.max(0,r.top-10)+'px';
    etiqueta.style.left=(r.left+8)+'px';
  }
  function pintar(el) {
    if (ativo!==el) {
      ativo?.removeAttribute('data-cupula-erik');
      ativo=el;
      ativo?.setAttribute('data-cupula-erik','');
      moldura.style.display=etiqueta.style.display='none';
    }
    posicionar();
    if (ativo && document.visibilityState==='visible' && visto!==alvo.ate) {
      visto=alvo.ate;
      ativo.scrollIntoView({block:'nearest',inline:'center',behavior:'instant'});
      posicionar();
    }
  }
  async function conferir() {
    if (!chrome.runtime?.id && typeof chrome.runtime?.getURL==='function') return;
    const key=jogo(), atual=++versao;
    if (key!==anterior) {
      anterior=key; alvo=null; ultimo=0; pintar(null);
    }
    if (key && Date.now()-ultimo>3500) {
      ultimo=Date.now();
      const resposta=await chrome.runtime.sendMessage({consultar:true}).catch(()=>null);
      if(atual!==versao || key!==jogo()) return;
      if (resposta?.key===key && (!alvo || resposta.ate>=alvo.ate)) alvo=resposta;
    }
    if (!alvo?.marca || alvo.key!==jogo() || alvo.ate<=Date.now()) {
      if(key) indicar('');
      return pintar(null);
    }
    const lista=cartoes();
    const hashes=await Promise.all(lista.map(async c=>{
      const itens=JSON.parse(c.nome);
      const compacto=itens.map(x=>x.replace(/\s+(?=3pt conseguidos|reb\.-ast|pontos |assistências |rebotes )/g,''));
      const separado=itens.map(x=>x.replace(/(\d)(3pt conseguidos|reb\.-ast|pontos |assistências |rebotes )/g,'$1 $2'));
      return Promise.all([...new Set([c.nome,JSON.stringify(compacto),JSON.stringify(separado)])].map(resumo));
    }));
    if (atual!==versao || key!==jogo()) return;
    const iguais=lista.filter((_,i)=>hashes[i].includes(alvo.marca));
    const unicos=iguais.length>1 ? iguais.filter(c=>visibilidade(c.el)>.5) : iguais;
    if (unicos.length===1) {
      const clicou = tentarAdicionar(unicos[0], alvo.ate);
      const noBilhete = clicou || unicos[0].selecionado === true;
      rotuloEtiqueta(noBilhete);
      indicar(noBilhete ? 'NB' : 'OK');
      pintar(unicos[0].el);
    } else {
      rotuloEtiqueta(false);
      indicar(iguais.length?'2+':'0');
      pintar(null);
    }
  }
  chrome.runtime.onMessage.addListener((m,sender,reply)=>{
    if (m.key===jogo()) {anterior=m.key; alvo=m; conferir(); reply?.({recebido:true});}
  });
  window.addEventListener('scroll',posicionar,true);
  window.addEventListener('resize',posicionar);
  window.addEventListener('hashchange',conferir);
  document.addEventListener('visibilitychange',conferir);
  setInterval(conferir,900);
  conferir();
})();
