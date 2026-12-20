import types, sys, threading
from pathlib import Path
from unittest.mock import patch
def testar(p,mod):
    t=types.ModuleType("leitor_teste")
    t.__file__=str(p.resolve())
    exec(mod,t.__dict__)
    base="🏠 CopaWin\n🆚 Schalke 04 x Borussia Monchengladbach\n⚽ Futebol\n📌 Menos de 4,5 - Total de cartões do jogo\n🏷 1.83\n"
    nota="\nAPORTE: já temos 1,25u. Originalmente 1,96u, o campo 💰 apenas completa."
    post=base+"💰 1,96u\n🏠 CopaWin\n🆚 Schalke 04 x Borussia Monchengladbach\n💰 0,75u"+nota
    aguas=base+"Limite da aposta: R$ 200,00\n🛑 1,96%\n💰 US$ 13,20 (R$ 75,00)"+nota
    for campo,u in [("💰 0,75u",.75),("💰️ 0.75 U",.75),("💰 0,50%",.5),("💰 R$ 25,00",.25),
                    ("💰 US$ 12.00 (R$ 1.250,00)",12.5),("💰 0u",None),("",None),("💰 ???",None),
                    ("💰 US$ 12,00",None),("💰 1,2u\n💰 inválido",None)]:
        r=t.ler(base+"🛑 1,96%\n"+campo+nota)
        assert (r and r["unidades"])==u,campo
    assert t.ler(post.replace("💰 0,75u", "")) is None
    assert t.ler(base+"💰 2,50u")["unidades"]==2.5
    assert t.ler(base+"Limite da aposta: R$ 100,00\n🛑 2,17%\n💰 R$ 15,00")["unidades"]==2.17
    t.DONO="teste"
    d={"usuarios":{"teste":{"unidade":50}},"seq":0,"apostas":{}}
    track=types.SimpleNamespace(_trava=threading.RLock(),_ler=lambda:d,_gravar=lambda x:None,_recibo=lambda *a:None,
                                nome_tipster=lambda us,n:n,_agora=lambda:"2030-01-01")
    with patch.dict(sys.modules,track=track,track_print=types.SimpleNamespace(leitura_pelo_texto=lambda b:None)):
        for n,(nome,texto) in enumerate([("Caçador Futebol",post),("Peixe Águas",aguas)],1):
            i=t._criar(n,texto,"teste",nome)
            b=d["apostas"][i]
            assert b["valor"]==37.50 and b["odd"]==1.83 and b["tipster"]==nome
        assert t._criar(3,base+"🛑 1,96%"+nota,"teste") is None
        assert len(d["apostas"])==2
    print("OK 16 casos, dois canais, 0.75u = R$37.50")
if __name__=="__main__":
    p=Path(__file__).resolve().parents[1]/"aguas_like.py"
    testar(p,compile(p.read_bytes(),str(p),"exec"))
