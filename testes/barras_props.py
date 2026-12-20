import sys,types
from pathlib import Path
def testar(mod,path):
 t=types.ModuleType('teste_resultados')
 sys.modules[t.__name__]=t
 t.__file__=str(path.resolve())
 exec(mod,t.__dict__)
 p=dict(tipo='jogador',jogador='Jogador Teste',stat='REC',lado='under',linha=3.5)
 tip=dict(tipo='combo',pernas=[p,dict(p,stat='REC_YDS',linha=36.5)])
 row=dict(playerId=1,values=[dict(columnNum=10,value="0"),dict(columnNum=11,value="-2")])
 table=dict(categoryId=3,rows=[row])
 g=dict(homeCompetitor=dict(id=10,lineups=dict(playersStatistics=dict(tables=[table]))),awayCompetitor=dict(id=11),members=[dict(id=1,name='Jogador Teste')])
 assert [x['valor'] for x in t._barras_nfl(tip,g)]==[0,-2]
 assert t._barras_nfl(dict(p,quarto=1),g)==[]
 assert t._barras_nfl(dict(p,jogador='Desconhecido'),g)[0]['valor'] is None
 g['members'].append(dict(id=2,name='Jogador Teste'))
 assert t._barras_nfl(p,g)[0]['valor'] is None
 g['events']=[dict(competitorId=10,eventType=dict(name='Cartão Amarelo'))]*4
 g['startTime']=t.datetime.now(t.timezone.utc).isoformat()
 c=dict(lado='over',linha=2.5)
 assert t._divergencia_cartoes(c,g,1)==('aguardar',)
 assert t._divergencia_cartoes(c,g,3) is None
 g['startTime']='2020-01-01T00:00:00Z'
 assert t._divergencia_cartoes(c,g,1)[0]=='conferir'
 print('OK')
 return t
if __name__=='__main__':
 path=Path(__file__).resolve().parents[1]/'resultados.py'
 sys.path.insert(0,str(path.parent))
 testar(compile(path.read_bytes(),str(path),'exec'),path)
