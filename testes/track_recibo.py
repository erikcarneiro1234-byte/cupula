from pathlib import Path
import tempfile,sys,types,time,json,threading
def testar(p,mod,antes=False):
 t=types.ModuleType("teste_track")
 t.__file__=str(p.resolve())
 sys.modules[t.__name__]=t
 exec(mod,t.__dict__)
 with tempfile.TemporaryDirectory() as tmp:
  t.ARQ=Path(tmp)/"teste.json"
  t._BANCO=None
  t._trava=threading.RLock()
  t.liberado=lambda u:u in ("123","456")
  t._link_aposta=lambda b:None
  t.r.BANCO_TIPS=False
  t.r._ler=lambda:{"tips":{}}
  t.CONTAS_CASAS={"123":{"teste":(2,50)}}
  us=dict(unidade=50,contas={"Teste":[dict(id="a",nome="A"),dict(id="b",nome="B")]})
  d=dict(usuarios={"123":us},espera={},seq=12689,apostas={str(i):dict(usuario="123",descricao="Teste",casa="Teste",criada="2030-01-01",status="pendente",valor=50.,odd=1.6,mao=[],unidade=50,tip=None,msg=12,contas=1,conta_lista=["a"]) for i in range(12689)})
  t.ARQ.write_text(json.dumps(d),encoding="utf8")
  t._ler()
  con=t._banco()._con()
  def linha(i="1"):
   return json.loads(con.execute("SELECT dados FROM linhas WHERE chave=?",(i,)).fetchone()[0])
  outra=linha("2")
  acks={}; ed=[]; msgs=[]; inicio=time.perf_counter
  def fake(m,**kw):
   if m=="answerCallbackQuery":
    acks.setdefault(kw["callback_query_id"],[]).append((inicio(),kw.get("text")))
   else:
    assert m in ("editMessageText","sendMessage")
    if not antes:assert not t._trava._is_owned() and not con.in_transaction
    if m=="editMessageText":ed.append((inicio(),kw))
    else:msgs.append(kw["text"])
   time.sleep(.08)
   return {"message_id":12}
  t._api=fake
  ids=[]
  def clique(data,user=123):
   cid=str(len(ids));ids.append(cid)
   c={"id":cid,"from":{"id":user},"data":data,"message":{"message_id":12}}
   ant=t._antecipar_cliques([{"callback_query":c}])
   t._clique(c,cid in ant)
  def texto(x):t._texto_recebido({"from":{"id":123},"text":x})
  try:
   if not antes:
    def proibido(*a):raise AssertionError("planilha inteira")
    t._ler=t._gravar=proibido
   start=inicio()
   clique("cc:1:1")
   assert linha()["valor"]==100 and len(ed)==1
   print("antes" if antes else "depois","conta, ms ate editar / retorno",round(1000*(ed[0][0]-start),2),round(1000*(inicio()-start),2))
   clique("dig:1:valor")
   start=inicio()
   texto("75,50")
   assert linha()["valor"]==75.5
   print("valor ms ate editar / retorno",round(1000*(ed[-1][0]-start),2),round(1000*(inicio()-start),2))
   if not antes:
    clique("cc:1:1");clique("cc:1:0")
    assert linha()["conta_lista"]==["a"]
    clique("ct:1:2");assert linha()["valor"]==100
    clique("res:1");clique("s:1:green");assert linha()["liq_status"]=="green"
    clique("s:1:auto");assert "liquidada" not in linha()
    clique("casa:1");clique("menu:1");clique("c:1:Teste")
    clique("casa:1");texto("Teste")
    clique("dig:1:odd");texto("0");texto("2,20");assert linha()["odd"]==2.2
    clique("dig:1:tipster");texto("Teste")
    clique("del:1",456);assert not linha().get("excluida")
    clique("del:1");assert linha()["excluida"]
    clique("volta:1");assert "excluida" not in linha()
    clique("dig:1:odd")
    con.execute("CREATE TEMP TRIGGER bloqueio BEFORE UPDATE ON linhas BEGIN SELECT RAISE(ABORT,'teste'); END")
    n=len(msgs),len(ed)
    try:texto("2,5")
    except Exception as e:assert "teste" in str(e)
    else:raise AssertionError()
    assert n==(len(msgs),len(ed)) and linha()["odd"]==2.2 and not con.in_transaction
    assert outra==linha("2")
   t._avisos_telegram.shutdown()
   assert all(len(acks[k])==1 for k in ids)
   print("ack ms",round((acks["0"][0][0]-ed[0][0])*1000,2),"relativo a editar",len(ids),"OK")
  finally:con.close()
if __name__=="__main__":
 p=Path(__file__).resolve().parents[1]/"track.py"
 sys.path.insert(0,str(p.parent))
 testar(p,compile(p.read_bytes(),str(p),"exec"))
