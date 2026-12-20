"""Benchmark em banco temporário, sem acesso à planilha ou ao Telegram."""
import json, sys, time, tempfile, threading, statistics
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path.cwd()))
import track_web as w
T = w.T

def testar():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        T.ARQ = base / 'teste.json'
        T.HIST = base / 'hist'
        T._hist = {}
        T._trava = threading.RLock()
        T._BANCO = None
        T.CONTAS_CASAS = {"sim": {"99play": (3, 50.)}}
        T.superodds_novas = lambda *a: []
        T._dolar = {}
        w._historico = lambda u: ([], "")
        w._recibos = lambda ids: None
        b = dict(usuario="sim", casa="99play", criada="2030-01-01", status="pendente",
                 valor=50., odd=1.6, mao=[], unidade=50, tip=None)
        us = dict(contas={"99play":[dict(id="a"),dict(id="b"),dict(id="c",ativa=False)]})
        d = dict(usuarios={"sim":us},sessoes={},apostas={str(i): dict(b) for i in range(12689)})
        d["apostas"]["2"]["usuario"]="outro"
        d["apostas"]["3"].update(status="green",liq_status="green",liquidada="2030-01-01")
        token="sintetico_apenas_para_teste"
        d["sessoes"][w._hash(token)]={"u":"sim","ate":time.time()+3600}
        d["apostas"]["4"]["excluida"]=True
        T.ARQ.write_text(json.dumps(d),encoding="utf8")
        base_db=T._banco()
        try:
            T._ler()
            site=object.__new__(w.Site)
            site.headers={"X-Chave":token}
            with patch.object(T,"liberado",return_value=True):
                assert site._quem(True)==site._quem()==("sim",w._hash(token))
                site.headers={"X-Chave":token+"x"}
                assert site._quem(True)==(None,None)
            site.headers={"X-Chave":token}
            with patch.object(T,"liberado",return_value=False):
                assert site._quem(True)==(None,None)
            def acao(rapida,lista,**kw):
                p=dict(ids=["1"], central=rapida, casa_central="99play", lista=lista)
                p.update(kw)
                return w._acao("sim","conta_lista",p)
            for rapida in [False,True]:
                tempos=[]
                for i in range(4):
                    t=time.perf_counter()
                    a=acao(rapida,["a","b"] if i%2==0 else ["a"])
                    size=len(json.dumps(a,ensure_ascii=False).encode())
                    tempos.append((time.perf_counter()-t)*1000)
                    assert bool(a.get("parcial"))==rapida
                    if rapida:
                        assert len(a["apostas"])==1
                    assert T._ler()["apostas"]["1"]["valor"]==(100 if i%2==0 else 50)
                print("rapida" if rapida else "anterior", round(statistics.median(tempos),2),"ms",size,"bytes")
            v=base_db.versao()
            for kw in (dict(ids=["2"]),dict(ids=["3"]),dict(ids=["4"]),dict(ids=["h1"]),dict(ids=["1","2"]),
                       dict(casa_central="outra"),dict(lista=[]),dict(lista=["a","a"]),dict(lista=["b","c"]),dict(lista=["x"])):
                try: acao(True,kw.pop("lista",["b"]),**kw)
                except w.Invalido: pass
                else: raise AssertionError("aceite indevido")
            with patch.object(w,"_linha",side_effect=RuntimeError("teste")):
                try: acao(True,["b"])
                except RuntimeError: pass
                else: raise AssertionError()
            assert base_db.versao()==v
            with patch.object(T,"_ler",side_effect=AssertionError("leitura completa")):
                acao(True,["a"])
                assert base_db.versao()==v
                acao(True,["a","b"])
            assert base_db.versao()==v+1
            fim=T._ler()["apostas"]
            assert fim["1"]["conta_lista"]==["a","b"] and fim["1"]["valor"]==100
            assert all(fim[i]==ant for i,ant in d["apostas"].items() if i!="1")
            print("OK: isolamento, valor, rejeicoes, rollback, versao, cache e repeticao")
        finally:
            base_db._con().close()
if __name__=="__main__":
    testar()
