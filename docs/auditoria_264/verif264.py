import sys, json, sqlite3, shutil, hashlib, subprocess
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(sys.argv[1]).resolve(); OUT=Path(sys.argv[2]); sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(Path(__file__).parent))
import foundation as fo, memory263 as m, learning264 as L, main
from comum import Env
R={}
def rec(k,v): R[k]=v; print(k,'=>',json.dumps(v,ensure_ascii=False,default=str)[:300])
def err(fn):
    try: r=fn(); return 'ACEITO' if r is None or isinstance(r,str) else r
    except Exception as ex: return f'{type(ex).__name__}: {str(ex)[:60]}'
H=lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
base=fo.workspace()/'verif2631'; W=fo.workspace()/'v264'; W.mkdir(exist_ok=True)
# ---- cenario realista: importacao normal
e=Env(ROOT,W,'imp')
T={'a':{'texto':'Over 2.5 @1.9','tipo':'total','esporte':'soccer','casa':'br365','divergente':{'claude':'x'}},
   'b':{'texto':'Under 3 @1.8','tipo':'total','esporte':'soccer','casa':'br365','divergente':{'claude':'x'}},
   'c':{'texto':'Over 220.5','tipo':'total','esporte':'basketball','casa':'br365','divergente':{'claude':'x'}},
   'd':{'texto':'Flamengo vence','tipo':'vencedor','esporte':'soccer','casa':'br365','divergente':{'claude':'x'}},
   'e':{'texto':'Over 2.5 @1.2.3','tipo':'total','esporte':'soccer','casa':'br365','divergente':{'claude':'x'}},
   'f':{'texto':'Over 1.5','tipo':'total','esporte':'soccer','casa':'br365','corrigida_a_mao':True},
   'g':{'texto':'Over 9'+'9'*400,'tipo':'total','esporte':'soccer','casa':'br365','divergente':{'claude':'x'}}}
e.tips(T); r=e.run(); mem=e.out/'memory.db'; reg=W/'imp'/'review.db'
cid={x['entrada_texto']:x['id'] for x in r['casos']}
rec('casos_importados',len(cid))
# 1 importador alimenta registry?
rec('1_registry_existe_apos_import',reg.exists())
with closing(sqlite3.connect(mem)) as c: rec('1_tabela_review_na_memoria',c.execute("select count(*) from sqlite_master where name in ('review','result')").fetchone()[0])
# 2 confirmacao antiga/autodeclarada na memoria
with closing(sqlite3.connect(mem)) as c, c:
    c.execute("update caso_teste set esperado_status='confirmado',esperado_json='{\"linha\": 2.5}'")
    iid=c.execute('select incidente_id from caso_teste where id=?',(cid['Over 2.5 @1.9'],)).fetchone()[0]; fid=c.execute('select id from fonte limit 1').fetchone()[0]
    ev=m.register_evidence(c,(iid,fid,'revisao_sintetica','linha',None,'{"linha": 2.5}',0,None,None))
    m.verify_case(c,cid['Over 2.5 @1.9'],{'linha':2.5},review_ref='rev',source_ref=f'evidencia:{ev}',now='t')
r0=L.evaluate(mem,reg); rec('2_status_sem_registry',sorted({x['status']+':'+x['reason'] for x in r0['results']}))
# 3 rotulo declarado
rec('3_modo',r0['mode'])
# 5 declaracoes invalidas/conflitos
a=cid['Over 2.5 @1.9']
inv={'lado_x':{'lado':'talvez'},'odd_1':{'odd':1},'nan':{'linha':float('nan')},'tipo_handicap':{'tipo':'handicap'},'total_neg':{'tipo':'total','linha':-1},'campo_fora':{'jogador':'x'},'vazio':{},'linha_str':{'linha':'2.5'},'linha_bool':{'linha':True}}
rec('5_invalidos',{k:err(lambda v=v: L.declare(mem,reg,a,v,'rev-1')) for k,v in inv.items()})
rec('5_ref_vazia',err(lambda: L.declare(mem,reg,a,{'linha':2.5},'  ')))
rec('5_caso_inexistente',err(lambda: L.declare(mem,reg,'nao-existe',{'linha':2.5},'r')))
rec('5_mesmo_arquivo_caixa_diferente',err(lambda: L.declare(mem,Path(str(mem).upper()),a,{'linha':2.5},'r')))
rec('5_ok',err(lambda: L.declare(mem,reg,a,{'linha':2.5,'lado':'over'},'rev-1')))
rec('5_repetida',err(lambda: L.declare(mem,reg,a,{'linha':2.5,'lado':'over'},'rev-1')))
rec('5_mesma_expectativa_outra_ref',err(lambda: L.declare(mem,reg,a,{'linha':2.5,'lado':'over'},'rev-2')))
rec('5_conflitante',err(lambda: L.declare(mem,reg,a,{'linha':3.5},'rev-3')))
rec('5_compativel_subconjunto',err(lambda: L.declare(mem,reg,a,{'linha':2.5},'rev-4')))
for t,exp in [('Under 3 @1.8',{'linha':3.5,'lado':'under'}),('Over 220.5',{'linha':220.5}),('Flamengo vence',{'linha':1}),('Over 2.5 @1.2.3',{'linha':2.5}),('Over 1.5',{'linha':1.5})]:
    if t in cid: L.declare(mem,reg,cid[t],exp,'rev-x')
# 4 identidade: revisao adulterada (incidente/entrada trocados) e ignorada
with closing(sqlite3.connect(reg)) as c, c:
    c.execute("insert into review values('fake1',?, 'outro-incidente', 'x', '{\"linha\": 9}', 'r')",(cid['Over 220.5'],))
    c.execute("insert into review values('fake2',?, ?, 'hash-errado', '{\"linha\": 9}', 'r')",(cid['Over 1.5'] if 'Over 1.5' in cid else a, iid))
r1=L.evaluate(mem,reg)
rec('4_rev_adulteradas_usadas',[x['case_id'][:8] for x in r1['results'] if set(x['review_ids'])&{'fake1','fake2'}])
txt={v:k for k,v in cid.items()}
rec('9_status_por_caso',{txt[x['case_id']][:20]:(x['status'],x['reason'],x.get('actual')) for x in r1['results']})
rec('6_unique_evidence_import',r1['unique_evidence'])
rec('8_padroes',[(p['signature'],p['incidents'],p['unique_evidence']) for p in r1['patterns']])
rec('8_fila',[(len(q['incident_ids']),len(q['evidence_ids']),len(q['failed_tests']),q['recommendation']) for q in r1['queue']])
# 12 referencias existentes
with closing(sqlite3.connect(mem)) as c:
    incs={x[0] for x in c.execute('select id from incidente')}; evs={x[0] for x in c.execute('select evidencia_id from evidencia_identidade')}
with closing(sqlite3.connect(reg)) as c: res={x[0] for x in c.execute('select id from result')}
pids={p['id'] for p in r1['patterns']}
rec('12_refs',dict(incidentes_ok=all(set(q['incident_ids'])<=incs for q in r1['queue']),evidencias_ok=all(set(q['evidence_ids'])<=evs for q in r1['queue']),testes_ok=all(set(q['failed_tests'])<=res for q in r1['queue']),padrao_ok=all(q['pattern_id'] in pids for q in r1['queue']),padrao_persistido=False))
# 7 reimportacoes sucessivas
n0=(len(r1['patterns']),len(r1['queue']),sum(p['incidents'] for p in r1['patterns']),r1['unique_evidence'])
for i in range(20):
    T['ruido']={'texto':'ruido %d'%i}; e.tips(T); e.run()
r2=L.evaluate(mem,reg); n1=(len(r2['patterns']),len(r2['queue']),sum(p['incidents'] for p in r2['patterns']),r2['unique_evidence'])
rec('7_antes_depois_20_reimports(padroes,fila,incidentes,evid)',[n0,n1])
# 11 persistencia entre processos
with closing(sqlite3.connect(reg)) as c: k0=[c.execute('select count(*) from result').fetchone()[0],c.execute('select count(*) from review').fetchone()[0]]
code="import sys,json;sys.path.insert(0,sys.argv[1]);import learning264 as L;r=L.evaluate(sys.argv[2],sys.argv[3]);print(json.dumps(sorted((x['case_id'],x['status']) for x in r['results'])))"
o=[subprocess.run([sys.executable,'-B','-c',code,str(ROOT),str(mem),str(reg)],capture_output=True,text=True).stdout for _ in range(2)]
with closing(sqlite3.connect(reg)) as c: k1=[c.execute('select count(*) from result').fetchone()[0],c.execute('select count(*) from review').fetchone()[0]]
rec('11_resultados_iguais_entre_processos',o[0]==o[1] and o[0]!='')
rec('11_linhas_registry_antes_depois(result,review)',[k0,k1])
# 6 banco migrado 27/9
leg=base/'legado'/'mem'/'memory.db'; d=W/'mig'; d.mkdir(exist_ok=True); shutil.copy(leg,d/'memory.db')
with closing(sqlite3.connect(d/'memory.db')) as c: rows=c.execute('select count(*) from evidencia').fetchone()[0]; m.initialize(c)
rec('6_migrado_linhas_vs_unique',[rows,L.evaluate(d/'memory.db',d/'review.db')['unique_evidence']])
# 13 V7 arquivo fisico
v7=W/'v7.db'
with closing(sqlite3.connect(v7)) as c: c.executescript(m.base_schema()); c.execute("insert into evidencia(incidente_id,fonte_id,tipo,antes_disponivel) values('nao',99,'t',0)"); c.execute('pragma user_version=1'); c.commit()
h0=H(v7)
with closing(sqlite3.connect(v7)) as c: rec('13_recusa',err(lambda: m.initialize(c)))
e2=Env(ROOT,W,'v7run'); e2.out=W/'v7dir'; e2.out.mkdir(exist_ok=True); shutil.copy(v7,e2.out/'memory.db'); h2=H(e2.out/'memory.db')
rec('13_recusa_via_main',err(lambda: e2.run()))
rec('13_hash_arquivo_igual',[H(v7)==h0, H(e2.out/'memory.db')==h2, sorted(p.name for p in e2.out.iterdir())])
with closing(sqlite3.connect(v7)) as c: rec('13_versao_e_tabelas',[c.execute('pragma user_version').fetchone()[0],c.execute("select count(*) from sqlite_master where name='evidencia_identidade'").fetchone()[0]])
# 14 falha na validacao pre-commit (2a quick_check falha)
d14=W/'v14.db'; shutil.copy(leg,d14); h14=H(d14)
class Wrap:
    def __init__(s,c): s.c=c; s.n=0
    def __getattr__(s,a): return getattr(s.c,a)
    def execute(s,sql,*a):
        if sql=='PRAGMA quick_check':
            s.n+=1
            if s.n==2:
                class F:
                    def fetchone(_): return ('corrompido',)
                return F()
        return s.c.execute(sql,*a)
with closing(sqlite3.connect(d14)) as c:
    w=Wrap(c); rec('14_falha_pre_commit',err(lambda: m.initialize(w))); rec('14_quick_checks_chamados',w.n)
    rec('14_pos',[c.execute('pragma user_version').fetchone()[0],c.execute("select count(*) from sqlite_master where name in ('evidencia_identidade','evidencia_origem','incidente_ciclo','revisao_vinculo')").fetchone()[0],c.execute("select esperado_status from caso_teste").fetchone()[0]])
rec('14_hash_arquivo_igual',H(d14)==h14)
# 15 guardas do learning
rec('15_guardas',{'registry_opt':err(lambda: L.registry('/opt/cupula/r.db')),'registry_pacote':err(lambda: L.registry(ROOT/'r.db')),'memoria_fora':err(lambda: L.read_memory(Path(sys.argv[2])/'x.db'))})
json.dump(R,open(OUT/'verif264.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
