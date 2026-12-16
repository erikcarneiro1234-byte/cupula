import sys, json, sqlite3, shutil, hashlib
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(sys.argv[1]).resolve(); OUT=Path(sys.argv[2]); sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(Path(__file__).parent))
import foundation as fo, memory263 as m, main
from comum import Env
R={}
def rec(k,v): R[k]=v; print(k,'=>',json.dumps(v,ensure_ascii=False,default=str)[:250])
def err(fn):
    try: fn(); return 'ACEITO'
    except Exception as ex: return f'{type(ex).__name__}: {str(ex)[:60]}'
base=fo.workspace()/'verif2631'; leg=base/'legado'
def cnt(c): return {t:c.execute(f'select count(*) from {t}').fetchone()[0] for t in ('fonte','incidente','evidencia','historico','correcao','caso_teste','caso_revisao')}
# ---- 8-12 migracao
def copia(nome):
    d=base/nome; d.mkdir(); shutil.copy(leg/'mem'/'memory.db',d/'memory.db'); return d/'memory.db'
db=copia('mig_ok')
with closing(sqlite3.connect(db)) as c:
    antes=cnt(c); ev_antes=c.execute('select * from evidencia order by id').fetchall(); rv_antes=c.execute('select * from caso_revisao order by id').fetchall(); hist_antes=c.execute('select * from historico').fetchall()
    c.execute('pragma foreign_keys=on'); m.initialize(c)
    rec('8_versao_pos_migracao',c.execute('pragma user_version').fetchone()[0])
    rec('9_evidencias_linhas_preservadas',c.execute('select * from evidencia order by id').fetchall()==ev_antes)
    rec('9_revisoes_preservadas',c.execute('select * from caso_revisao order by id').fetchall()==rv_antes)
    rec('9_historico_preservado',sorted(c.execute('select * from historico').fetchall())==sorted(hist_antes))
    rec('9_contagens_antes_depois',[antes,cnt(c)])
    rec('15_canonicas_vs_linhas',[c.execute('select count(*) from evidencia_identidade').fetchone()[0],c.execute('select count(*) from evidencia').fetchone()[0]])
    rec('2_origens_preservadas',[c.execute('select count(*) from evidencia_origem').fetchone()[0],c.execute('select count(distinct evidencia_id||"-"||fonte_id) from (select ei.evidencia_id, e.fonte_id from evidencia e join evidencia_identidade ei on ei.hash=ei.hash where 0)').fetchone()[0]])
    rec('2_origens_por_canonica',c.execute('select ei.evidencia_id,count(o.fonte_id) from evidencia_identidade ei join evidencia_origem o on o.evidencia_id=ei.evidencia_id group by ei.evidencia_id').fetchall())
    rec('2_toda_fonte_antiga_referenciada',c.execute('select count(distinct fonte_id) from evidencia').fetchone()[0]==c.execute('select count(distinct fonte_id) from evidencia_origem').fetchone()[0])
    rec('10_confirmacao_rebaixada',c.execute('select esperado_status,esperado_json,campos_verificados from caso_teste').fetchall())
    rec('ciclo_pos_migracao',c.execute('select estado,count(*) from incidente_ciclo group by estado').fetchall())
    rec('integridade',[c.execute('pragma integrity_check').fetchone()[0],c.execute('pragma foreign_key_check').fetchall()])
# importacao apos migracao com mesmas fixtures
e=Env(ROOT,base,'mig_run'); e.out=db.parent
T={'t1':{'texto':'Over 2.5 @1.9','tipo':'total','odd':1.9,'odd_corrigida_de':2.2,'divergente':{'claude':'x'}},'t2':{'texto':'ML casa','status':'red','status_antes':'green'}}
e.w('divergencias',{'t1':{'regras':{'linha':2.5},'claude':{'linha':3.5},'quando':'2026-12-01T10:00:00+00:00'}})
e.tips(T); r=e.run()
rec('10_relatorio_caso_apos_reimport',[(x['esperado_status'],x['esperado']) for x in r['casos']])
rec('15_canonicas_apos_reimport',e.q('select count(*) from evidencia_identidade')[0][0])
# 11 rollback na migracao
db2=copia('mig_falha'); h0=hashlib.sha256(db2.read_bytes()).hexdigest()
orig=m.register_evidence; n=[0]
def boom(*a,**k):
    n[0]+=1
    if n[0]==5: raise RuntimeError('falha sintetica')
    return orig(*a,**k)
with closing(sqlite3.connect(db2)) as c:
    with patch.object(m,'register_evidence',side_effect=boom): rec('11_falha',err(lambda: m.initialize(c)))
    rec('11_pos_falha',[c.execute('pragma user_version').fetchone()[0],sorted(x[0] for x in c.execute("select name from sqlite_master where type='table'") if x[0] in ('evidencia_origem','evidencia_identidade','incidente_ciclo','revisao_vinculo')),cnt(c)==antes, c.execute("select esperado_status from caso_teste").fetchone()[0]])
with closing(sqlite3.connect(db2)) as c: rec('11_remigra_apos_falha',err(lambda: m.initialize(c))+' v'+str(c.execute('pragma user_version').fetchone()[0]))
# falha apos o UPDATE de rebaixamento (no PRAGMA)
db3=copia('mig_falha2')
class Wrap:
    def __init__(s,c): s.c=c
    def __getattr__(s,a): return getattr(s.c,a)
    def execute(s,sql,*a):
        if sql.startswith('PRAGMA user_version=2'): raise RuntimeError('falha no fim')
        return s.c.execute(sql,*a)
with closing(sqlite3.connect(db3)) as c:
    rec('11b_falha_no_fim',err(lambda: m.initialize(Wrap(c))))
    rec('11b_pos',[c.execute('pragma user_version').fetchone()[0],c.execute("select esperado_status from caso_teste").fetchone()[0],c.execute("select count(*) from sqlite_master where name='evidencia_identidade'").fetchone()[0]])
# 12 bancos incompletos
casos={'v1_sem_caso_revisao':lambda c:(c.executescript(m.base_schema()),c.execute('drop table caso_revisao'),c.execute('pragma user_version=1')),
 'v2_sem_ext':lambda c:(c.executescript(m.base_schema()),c.execute('pragma user_version=2')),
 'v2_tabela_extra':lambda c:(c.executescript(m.base_schema()+m.EXT+'create table lixo(x);'),c.execute('pragma user_version=2')),
 'v0_com_tabela':lambda c:c.execute('create table x(y)'),'v3':lambda c:c.execute('pragma user_version=3'),
 'v1_fk_quebrada':lambda c:(c.executescript(m.base_schema()),c.execute("insert into evidencia(incidente_id,fonte_id,tipo,antes_disponivel) values('nao','99','t',0)"),c.execute('pragma user_version=1'))}
res={}
for k,prep in casos.items():
    with closing(sqlite3.connect(':memory:')) as c: prep(c); c.commit(); res[k]=err(lambda: m.initialize(c))
rec('12_bancos_incompletos',res)
# ---- 1/15 100 importacoes com alteracoes irrelevantes via main.run
e=Env(ROOT,base,'cem'); T={'t1':{'texto':'Over 2.5','tipo':'total','odd':2,'odd_corrigida_de':3,'divergente':{'claude':'x'}},'t2':{'texto':'ML','status':'red','status_antes':'green'}}
e.w('divergencias',{'t1':{'regras':{'linha':2.5},'claude':{'linha':3.5},'quando':'2026-12-01T10:00:00+00:00'}})
for i in range(100):
    T['ruido']={'texto':'ruido %d'%i}; e.tips(T); e.run()
q=e.q
rec('1_100imports',dict(fontes=q('select count(*) from fonte')[0][0],evid_linhas=q('select count(*) from evidencia')[0][0],evid_canonicas=q('select count(*) from evidencia_identidade')[0][0],origens=q('select count(*) from evidencia_origem')[0][0],incidentes=q('select count(*) from incidente')[0][0],historico=q('select count(*) from historico')[0][0]))
rec('1_evid_t1',q("select e.tipo,count(distinct e.id),count(o.fonte_id) from evidencia e join incidente i on i.id=e.incidente_id join evidencia_origem o on o.evidencia_id=e.id where i.chave_tip='t1' group by e.tipo"))
rec('7_ciclo',q("select i.chave_tip,c.estado from incidente_ciclo c join incidente i on i.id=c.incidente_id where i.chave_tip in ('t1','t2') or i.chave_tip like 'ruido%' order by 1"))
del T['t2']; e.tips(T); e.run()
rec('7_t2_ausente',q("select i.classificacao,c.estado from incidente_ciclo c join incidente i on i.id=c.incidente_id where i.chave_tip='t2'"))
rec('13_historico_sem_evidencias',all('evidencias' not in json.loads(x[0]) for x in q("select estado_json from historico")))
rec('13_tamanho_medio_estado',q("select avg(length(estado_json)) from historico")[0][0])
# ---- 3-6 confirmacao
with closing(sqlite3.connect(e.out/'memory.db')) as c:
    c.execute('pragma foreign_keys=on')
    rows=c.execute("select t.id,t.incidente_id from caso_teste t").fetchall(); cid,iid=rows[0]
    fid=c.execute("select id from fonte where tipo='snapshot_tips' limit 1").fetchone()[0]
    outro=c.execute("select id from incidente where id!=? limit 1",(iid,)).fetchone()[0]
    with c: ev=m.register_evidence(c,(iid,fid,'revisao_sintetica','linha',None,json.dumps({'linha':2.5}),0,None,None)); ev_outro=m.register_evidence(c,(outro,fid,'revisao_sintetica','linha',None,json.dumps({'linha':2.5}),0,None,None)); ev_div=c.execute("select e.id from evidencia e where e.incidente_id=? and e.tipo!='revisao_sintetica' limit 1",(iid,)).fetchone()[0]
    def v(exp,src,rev='rev-1'):
        def f():
            with c: m.verify_case(c,cid,exp,review_ref=rev,source_ref=src,now='t')
        return err(f)
    rec('3_semantica',{k:v(x,f'evidencia:{ev}') for k,x in {'linha_txt':{'linha':'abc'},'odd_neg':{'odd':-5},'odd_1':{'odd':1},'quarto_0':{'quarto':0},'quarto_float':{'quarto':1.0},'esporte_x':{'esporte':'curling'},'tipo_x':{'tipo':'xyz'},'lado_x':{'lado':'talvez'},'linha_bool':{'linha':True},'linha_1e300':{'linha':1e300},'linha_neg_total':{'tipo':'total','linha':-7.5}}.items()})
    rec('4_referencias',{'inexistente':v({'linha':2.5},'evidencia:99999'),'formato_livre':v({'linha':2.5},'fonte-x'),'outro_incidente':v({'linha':2.5},f'evidencia:{ev_outro}'),'evid_nao_revisao':v({'linha':2.5},f'evidencia:{ev_div}'),'valor_divergente':v({'linha':3.5},f'evidencia:{ev}'),'subconjunto':v({'linha':2.5,'tipo':'total'},f'evidencia:{ev}'),'review_ref=source_ref':v({'linha':2.5},f'evidencia:{ev}',rev=f'evidencia:{ev}')})
    rec('5_confirmacao_com_evidencia_criada_pelo_proprio_chamador',v({'linha':2.5},f'evidencia:{ev}'))
    rec('5_fonte_da_evidencia_de_revisao',c.execute('select f.tipo from evidencia_origem o join fonte f on f.id=o.fonte_id where o.evidencia_id=?',(ev,)).fetchall())
    rec('5_estado_caso',c.execute('select esperado_status,esperado_json from caso_teste where id=?',(cid,)).fetchone())
    rec('5_vinculo',c.execute('select count(*) from revisao_vinculo').fetchone()[0])
rec('15_relatorio_vs_banco',[(x['esperado_status'],x['esperado']) for x in e.run()['casos']][:2])
# ---- 6 episodios e A->B->A
e=Env(ROOT,base,'ep')
for odd,de in ((2.0,2.5),(1.7,2.0),(2.0,2.5)): e.tips({'t1':{'texto':'Over','tipo':'total','odd':odd,'odd_corrigida_de':de}}); e.run()
rec('6_episodios_automaticos',e.q("select count(*) from incidente where chave_tip='t1' and notas='odd_corrigida_de'")[0][0])
rec('6_historico_ABA',[(json.loads(x[0])['antes']['odd'],json.loads(x[0])['depois']['odd']) for x in e.q("select h.estado_json from historico h join incidente i on i.id=h.incidente_id where i.chave_tip='t1' order by h.rowid")])
# ---- 14 guardas
rec('14_guardas',{k:err(lambda p=p: main.run(ROOT/'fixtures',p)) for k,p in {'opt':Path('/opt/cupula/m'),'pacote':ROOT/'m'}.items()})
json.dump(R,open(OUT/'verif2631.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
