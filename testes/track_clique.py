import sys, tempfile, threading, json, time, types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]) if __name__=="__main__" and __file__.endswith("track_clique.py") else str(Path.cwd()))
def testar(mod,antes=False):
 t=types.ModuleType("track_teste")
 t.__file__=str(p.resolve())
 sys.modules[t.__name__]=t
 exec(mod,t.__dict__)
 with tempfile.TemporaryDirectory() as tmp:
  t.ARQ=Path(tmp)/"teste.json"
  t._BANCO=None
  t._trava=threading.RLock()
  t.liberado=lambda u:True
  t._recibo=lambda *a,**k:None
  acks=[]; msgs=[]; recebeu=threading.Event()
  def fake(m,**kw):
   if m=="answerCallbackQuery":
    acks.append((time.perf_counter(),kw));recebeu.set()
   else:
    assert m=="sendMessage"
    msgs.append((time.perf_counter(),kw["text"]))
    time.sleep(.08)
   return {"message_id":12}
  t._api=fake
  d=dict(usuarios={"123":dict(unidade=50)},espera={},seq=12689,apostas={str(i):dict(usuario="123",casa="Teste",criada="2030-01-01",status="pendente",valor=50.,odd=1.6,mao=[],unidade=50,tip=None,msg=12) for i in range(12689)})
  t.ARQ.write_text(json.dumps(d),encoding="utf8")
  t._ler()
  con=t._banco()._con()
  try:
   c={"id":"a","from":{"id":123},"data":"dig:1:valor","message":{"message_id":12}}
   start=time.perf_counter()
   if antes:t._clique(c)
   else:
    ids=t._antecipar_cliques([{"callback_query":c},{"callback_query":dict(c,id="b",data="cc:1:0")}])
    assert ids=={"a"}
    t._clique(c,True)
   assert recebeu.wait(2) and len(acks)==1 and t._digitando["123"]==("1","valor")
   print("antes" if antes else "depois","ack / pedido ms",*[round(1000*(x[0][0]-start),2) for x in (acks,msgs)])
   start=time.perf_counter()
   t._texto_recebido({"from":{"id":123,"first_name":"Teste"},"text":"75,50"})
   assert t._ler()["apostas"]["1"]["valor"]==75.5
   print("edicao ms",round((time.perf_counter()-start)*1000,2))
   if not antes:
    def falha():raise AssertionError("acesso integral")
    t._ler=falha
    for campo in ("odd","tipster","valor"):
     t._clique(dict(c,data="dig:1:"+campo),True)
     assert t._digitando.pop("123")==("1",campo)
    n=len(msgs)
    t._clique(dict(c,id="x",**{"from":{"id":987}}),True)
    t._clique(dict(c,data="dig:999999:valor"),True)
    t.liberado=lambda u:False
    t._clique(c,True)
    assert len(msgs)==n and not t._digitando
    t._avisos_telegram.shutdown()
    assert len(acks)==1
    print("OK")
  finally:con.close()
if __name__=="__main__":
 p=Path(__file__).resolve().parents[1]/"track.py"
 testar(compile(p.read_bytes(),str(p),"exec"))
