const host = 'br.local.cupula.abas';
const dominios = chrome.runtime.getManifest().host_permissions;
const casas = Object.fromEntries(dominios.map(s => {
  const d = new URL(s).hostname.replace(/^www\./,'');
  const slug=d.split('.')[0];
  return [d,({betarobet:'betaro',trunfopt:'trunfobet'})[slug] || slug];
}));
function evento(raw) {
  try {
    const u = new URL(raw);
    const casa = casas[u.hostname.replace(/^www\./,'')];
    const m = u.hash.match(/^#\/(?:sport\/\d+\/(?:category\/\d+\/championship\/\d+\/)?)?event\/(\d{1,16})\/?$/);
    if (u.protocol==='https:' && !u.port && !u.username && !u.password && casa && /^\/sports\/?$/.test(u.pathname) && m)
      return {key:casa+':'+m[1],url:casa==='trunfobet'
        ? u.origin+'/sports'+(/^\?bt-path=(%2f|\/)bets$/i.test(u.search)?'?bt-path=%2Fbets':'')+u.hash
        : u.origin+'/sports#/event/'+m[1]};
  } catch {}
}
const recentes = new Map();
function novo(key) {
  const agora = Date.now();
  for (const [k,t] of recentes) if (agora-t>30000) recentes.delete(k);
  if (recentes.has(key)) return false;
  recentes.set(key,agora);
  return true;
}
function selo(text) {
  chrome.action.setBadgeText({text});
}
async function verificar(tab, url) {
  const item = evento(url);
  if (!item || tab.incognito || !tab.active || !novo(item.key)) return;
  try {
    selo('...');
    const r = await chrome.runtime.sendNativeMessage(host,{url:item.url});
    selo(({ok:'OK',login:'PIN','sem aviso':'—'})[r.status] || '!');
  } catch { recentes.delete(item.key); selo('!'); }
}
const pendentes = new Map();
async function aoFocar(windowId) {
  const alvo = pendentes.get(windowId);
  if (!alvo) return;
  try {
    if (!(await chrome.windows.get(windowId)).focused || pendentes.get(windowId)!==alvo) return;
    pendentes.delete(windowId);
    const tab = await chrome.tabs.get(alvo.id);
    if (tab.windowId !== windowId || tab.active ||
        evento(tab.pendingUrl || tab.url)?.key !== alvo.key) return;
    if ((await chrome.windows.get(windowId)).focused && !pendentes.has(windowId))
      await chrome.tabs.update(tab.id,{active:true});
  } catch {} // Aba fechada ou movida enquanto a janela estava em segundo plano.
}
async function abrir(raw) {
  const item = evento(raw);
  if (!item || !novo(item.key)) return;
  try {
    const wins = (await chrome.windows.getAll({windowTypes:['normal']})).filter(w=>!w.incognito);
    if (!wins.length) { recentes.delete(item.key); return; }
    const abas = await chrome.tabs.query({});
    const existente = abas.find(t=>wins.some(w=>w.id===t.windowId) &&
      evento(t.pendingUrl || t.url)?.key===item.key);
    const tab = existente || await chrome.tabs.create({url:item.url,active:false,windowId:wins[0].id});
    pendentes.delete(tab.windowId);
    if (!tab.active) pendentes.set(tab.windowId,{id:tab.id,key:item.key});
  } catch { recentes.delete(item.key); selo('!'); }
}
let canal;
const marcas = new Map();
async function preparar(tab) {
  if(tab.incognito || !evento(tab.url)) return;
  await chrome.scripting.executeScript({target:{tabId:tab.id},files:['destaque.js']});
}
async function entregar(tab,m) {
  if(tab.incognito || evento(tab.url)?.key!==m.key) return;
  try {
    const resposta=await chrome.tabs.sendMessage(tab.id,m).catch(()=>null);
    if(!resposta?.recebido) {
      await preparar(tab);
      if(marcas.get(m.key)!==m) return;
      await chrome.tabs.sendMessage(tab.id,m);
    }
  } catch {
    chrome.action.setBadgeText({tabId:tab.id,text:'!'}).catch(()=>{});
  }
}
let maisNova=0;
async function distribuir(m) {
  if (m.ate<=Date.now() || m.ate<marcas.get(m.key)?.ate) return;
  marcas.set(m.key,m);
  maisNova=Math.max(maisNova,m.ate);
  const tabs=(await chrome.tabs.query({})).filter(t=>!t.incognito && evento(t.url)?.key===m.key);
  if(m.marca && m.ate===maisNova && tabs.length && !tabs.some(t=>t.active)) {
    const t=tabs[0];
    pendentes.set(t.windowId,{id:t.id,key:m.key});
  }
  await Promise.all(tabs.map(t=>entregar(t,m)));
}
// Reativar somente a camada visual nas abas abertas antes da atualização.
chrome.tabs.query({}).then(tabs=>Promise.allSettled(tabs.map(preparar)));
function ligar() {
  canal = chrome.runtime.connectNative(host);
  canal.onMessage.addListener(m=>{if(m.pronto) selo(''); else if(m.url) abrir(m.url);
    else if (m.key && Object.values(casas).includes(m.key.split(':')[0])) distribuir(m); else selo('!');});
  canal.onDisconnect.addListener(()=>{
    void chrome.runtime.lastError;
    canal=null; selo('!');
    chrome.alarms.create('reconectar',{delayInMinutes:1});
  });
}
if(chrome.runtime.getManifest().name.endsWith('Erik')) {
  chrome.runtime.onMessage.addListener((m,sender)=>{
    const item = evento(sender.tab?.url || sender.url);
    if (!item || m.key!==item.key || sender.tab?.incognito || sender.frameId!==0 ||
        typeof m.marca!=='string' || !/^(?:[a-f0-9]{64})?$/.test(m.marca)) return;
    chrome.runtime.sendNativeMessage(host,{url:item.url,marca:m.marca,instante:Date.now()})
      .then(r=>selo(r.status==='ok' ? (m.marca?'ER':'') : '—')).catch(()=>selo('!'));
  });
  chrome.tabs.onUpdated.addListener((id,change,tab)=>{if(change.url) verificar(tab,change.url);});
  chrome.tabs.onCreated.addListener(tab=>verificar(tab,tab.pendingUrl||tab.url));
} else {
  chrome.runtime.onMessage.addListener((m,sender,reply)=>{
    if(sender.tab?.incognito || sender.frameId!==0) return;
    const item=evento(sender.tab?.url) || evento(sender.url);
    if (!item) return;
    if(m.consultar) reply(marcas.get(item.key) || null);
    if(['OK','NB','0','2+','...',''].includes(m.sinal))
      chrome.action.setBadgeText({tabId:sender.tab.id,text:m.sinal});
  });
  chrome.windows.onFocusChanged.addListener(aoFocar);
  chrome.windows.onRemoved.addListener(id=>pendentes.delete(id));
  chrome.alarms.onAlarm.addListener(a=>{if(a.name==='reconectar' && !canal) ligar();});
  ligar();
}
