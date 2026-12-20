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
            def acao(rapida,campos,ids=None):
                return w._acao("sim","editar",dict(ids=ids or ["1"],campos=campos,atualizar=rapida))
            for rapida in (False,True):
                tempos=[]
                for campos in ({"odd":"1,75"},{"valor":"75,50"},{"casa":"Teste"},{"status":"green"}):
                    inicio=time.perf_counter()
                    a=acao(rapida,campos)
                    tamanho=len(json.dumps(a,ensure_ascii=False).encode())
                    tempos.append((time.perf_counter()-inicio)*1000)
                    assert bool(a.get("edicao_parcial"))==rapida
                    item=next(b for b in a["apostas"] if b["id"]=="1")
                    assert item==w._linha("1",T._ler()["apostas"]["1"])
                print("rapida" if rapida else "anterior",round(statistics.median(tempos),2),"ms",tamanho,"bytes")
                dados=T._ler()["apostas"]["1"]
                assert dados["liq_status"]=="green" and dados["valor"]==75.5 and dados["odd"]==1.75
                assert dados["casa"].lower()=="teste" and dados["liquidada"]
                if not rapida:
                    esperado=dados.copy()
                    esperado.pop("liquidada")
                    acao(False,{"status":"pendente","valor":50,"odd":1.6,"casa":"99play"})
                else:
                    dados.pop("liquidada")
                    assert dados==esperado
            v=base_db.versao()
            for campos,ids in [({"odd":0},["1"]),({"status":"cashout"},["1"]),({"status":"invalido"},["1"]),
                               ({"valor":"abc"},["1"]),({"odd":2},["1","2"]),({"casa":"teste"},["4"]),
                               ({"status":"green"},["h1"]),({"usuario":"x"},["1"])]:
                try: acao(True,campos,ids)
                except w.Invalido: pass
                else: raise AssertionError(campos)
            assert base_db.versao()==v and T._ler()["apostas"]["1"]["odd"]==1.75
            with patch.object(T,"_ler",side_effect=AssertionError("leitura completa")):
                a=acao(True,{"status":"pendente"},["1","5"])
                assert len(a["apostas"])==2
            assert not T._ler()["apostas"]["1"].get("liquidada")
            w._acao("sim","desfazer_edicao",{})
            assert T._ler()["apostas"]["1"]["status"]=="green"
            a=acao(True,{"status":"cashout","recebido":"12,50"})
            assert a["apostas"][0]["recebido"]==12.5
            fim=T._ler()["apostas"]
            assert all(fim[i]==ant for i,ant in d["apostas"].items() if i!="1")
            print("OK: sessao, isolamento, equivalencia, lote, rollback, resultado, reabertura e desfazer")
        finally:
            base_db._con().close()
if __name__=="__main__":
    testar()
