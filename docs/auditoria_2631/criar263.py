import sys, json, sqlite3
from pathlib import Path
from contextlib import closing
ROOT=Path(sys.argv[1]); sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(Path(__file__).parent))
import foundation as fo, memory263 as m
from comum import Env
base=fo.workspace()/'verif2631'; base.mkdir(exist_ok=True)
e=Env(ROOT,base,'legado')
T={'t1':{'texto':'Over 2.5 @1.9','tipo':'total','odd':1.9,'odd_corrigida_de':2.2,'divergente':{'claude':'x'}},'t2':{'texto':'ML casa','status':'red','status_antes':'green'}}
e.w('divergencias',{'t1':{'regras':{'linha':2.5},'claude':{'linha':3.5},'quando':'2026-12-01T10:00:00+00:00'}})
for i in range(5):
    T['extra%d'%i]={'texto':'irrelevante %d'%i}; e.tips(T); r=e.run()
cid=[x for x in r['casos']][0]['id']
with closing(sqlite3.connect(e.out/'memory.db')) as c:
    with c: m.verify_case(c,cid,{'linha':2.5},review_ref='rev-antiga',source_ref='fonte-antiga',now='t')
    out={t:c.execute(f'select count(*) from {t}').fetchone()[0] for t in ('fonte','incidente','evidencia','historico','correcao','caso_teste','caso_revisao')}
    out['user_version']=c.execute('pragma user_version').fetchone()[0]
    out['confirmados']=c.execute("select count(*) from caso_teste where esperado_status='confirmado'").fetchone()[0]
    out['evid_distintas_conteudo']=c.execute('select count(*) from (select distinct incidente_id,tipo,campo,antes_json,depois_json,antes_disponivel,quando,trecho from evidencia)').fetchone()[0]
print(json.dumps(out)); print(e.out/'memory.db')
