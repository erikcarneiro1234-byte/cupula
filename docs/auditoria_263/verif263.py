import sys, json, shutil, sqlite3, subprocess
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
ROOT=Path(sys.argv[1]).resolve(); OUT=Path(sys.argv[2]); sys.path.insert(0,str(ROOT))
import foundation as fo, main, memory263 as m
R={}
def rec(k,v): R[k]=v; print(k,'=>',json.dumps(v,ensure_ascii=False,default=str)[:260])
class Env:
    def __init__(s,base,name):
        s.f=base/name/'fx'; s.out=base/name/'mem'; shutil.copytree(ROOT/'fixtures',s.f)
        for n in ('divergencias','cupula_mercados_novos','regressao_antes','regressao_depois'): s.w(n,{})
        s.w('track',{'apostas':{}}); s.w('privado',{'msgs':{}}); (s.f/'log_trechos.txt').write_text('',encoding='utf8')
    def w(s,n,v): (s.f/(n+'.json')).write_text(json.dumps(v),encoding='utf8')
    def tips(s,d): s.w('tips',{'tips':d})
    def run(s): return main.run(s.f,s.out)
    def q(s,sql,*a):
        with closing(sqlite3.connect(s.out/'memory.db')) as c: return c.execute(sql,a).fetchall()
    def counts(s): return {t:s.q(f'select count(*) from {t}')[0][0] for t in ('fonte','incidente','evidencia','historico','correcao','caso_teste','caso_revisao')}
with fo.temporary_directory() as tmp:
    B=Path(tmp)
    # X01 A->B->A (odd corrigida) com dados proprios
    e=Env(B,'x01')
    for odd in (1.8,2.1,1.8,1.8): e.tips({'t1':{'texto':'Over 2.5 gols @1.8','tipo':'total','odd':odd,'odd_corrigida_de':1.5}}); e.run()
    rec('X01_estados_odd',[json.loads(x[0])['depois']['odd'] for x in e.q("select h.estado_json from historico h join incidente i on i.id=h.incidente_id where i.chave_tip='t1' and i.notas='odd_corrigida_de' order by h.rowid")])
    # X01b: A->B->A de classificacao (suspeito -> inconclusivo -> suspeito)
    e=Env(B,'x01b')
    for st in ('div','mao','div'):
        e.tips({'t1':{'texto':'Under 9.5 escanteios','tipo':'total',**({'divergente':{'claude':'x'}} if st=='div' else {'corrigida_a_mao':True})}}); e.run()
    rec('X01b_classificacoes',[json.loads(x[0])['classificacao'] for x in e.q("select h.estado_json from historico h join incidente i on i.id=h.incidente_id where i.chave_tip='t1' order by h.rowid")])
    rec('X01b_incidente_atual',e.q("select classificacao,notas from incidente where chave_tip='t1'"))
    # Reimportacao identica
    e=Env(B,'reimp'); e.tips({'t1':{'texto':'Over 2.5','tipo':'total','odd':2,'odd_corrigida_de':3,'divergente':{'claude':'x'}},'t2':{'texto':'ML casa','status':'red','status_antes':'green'}})
    (e.f/'log_trechos.txt').write_text('Resultados: t2 CORRIGIDA green -> red (2 -> 1)',encoding='utf8')
    e.run(); a=e.counts(); e.run(); b=e.counts(); rec('reimport_identica_igual',a==b); rec('reimport_contagens',b)
    # Mudanca irrelevante no tips.json (outra tip sem incidente) -> duplica evidencias?
    d=json.loads((e.f/'tips.json').read_text()); d['tips']['t9']={'texto':'sem incidente'}; e.w('tips',d); e.run(); c2=e.counts()
    rec('mudanca_irrelevante_contagens',c2); rec('evidencia_duplicada_por_nova_fonte',c2['evidencia']-b['evidencia'])
    rec('evid_t1_por_tipo',e.q("select ev.tipo,count(*) from evidencia ev join incidente i on i.id=ev.incidente_id where i.chave_tip='t1' group by ev.tipo"))
    # X02 multiplos incidentes + episodios no mesmo campo
    e=Env(B,'x02'); e.tips({'t1':{'texto':'Over','tipo':'total','odd':2.0,'odd_corrigida_de':2.5,'corrigida_a_mao':True,'status':'red','status_antes':'green'}})
    e.run(); rec('X02_incidentes',e.q("select dominio,notas,classificacao from incidente where chave_tip='t1' order by notas"))
    e.tips({'t1':{'texto':'Over','tipo':'total','odd':1.7,'odd_corrigida_de':2.0,'corrigida_a_mao':True,'status':'red','status_antes':'green'}}); e.run()
    rec('X02_segundo_episodio_odd_mesmo_incidente',e.q("select count(*) from incidente where chave_tip='t1' and notas='odd_corrigida_de'")[0][0])
    rec('X02_historico_odd',[ (json.loads(x[0])['antes']['odd'],json.loads(x[0])['depois']['odd']) for x in e.q("select h.estado_json from historico h join incidente i on i.id=h.incidente_id where i.chave_tip='t1' and i.notas='odd_corrigida_de' order by h.rowid")])
    # X03 reclassificacao: evidencias preservadas; mudanca de categoria de campo
    e=Env(B,'x03'); e.tips({'t1':{'texto':'BTTS','tipo':'btts','divergente':{'claude':'x'}}}); e.w('divergencias',{'t1':{'regras':{'tipo':'btts'},'claude':{'tipo':'total'},'quando':'2026-12-01T10:00:00+00:00'}}); e.run()
    ev1=e.q("select count(*) from evidencia")[0][0]
    e.w('divergencias',{}); e.tips({'t1':{'texto':'BTTS','tipo':'btts','corrigida_a_mao':True}}); e.run()
    rec('X03_incidentes_t1',e.q("select notas,classificacao from incidente where chave_tip='t1'"))
    rec('X03_evidencias_antes_depois',[ev1,e.q("select count(*) from evidencia")[0][0]]); rec('X03_tipos_evidencia',e.q("select tipo from evidencia order by id"))
    e.tips({'t1':{'texto':'BTTS','tipo':'btts','odd':2,'odd_corrigida_de':3}}); e.run()
    rec('X03_troca_categoria_incidente_antigo_fica',e.q("select notas,classificacao from incidente where chave_tip='t1' order by notas"))
    # X04 colisao
    e=Env(B,'x04'); e.tips({k:{'texto':'Mesmo texto @2','tipo':'total','divergente':{'claude':'x'}} for k in ('a','b','c')}); r=e.run()
    rec('X04_casos_distintos',[len(r['casos']),len({x['id'] for x in r['casos']}),e.q('select count(*) from caso_teste')[0][0]])
    # X05 promocao
    e=Env(B,'x05'); e.tips({'t1':{'texto':'Over 2.5 @1.9','tipo':'total','divergente':{'claude':'x'}}}); r=e.run(); cid=r['casos'][0]['id']; rec('X05_status_inicial',r['casos'][0]['esperado_status'])
    with closing(sqlite3.connect(e.out/'memory.db')) as c:
        res={}
        for nome,args in [('refs_iguais',({'linha':2.5},'r','r')),('refs_vazias',({'linha':2.5},' ','s')),('campo_fora',({'texto':'x'},'r','s')),('valor_none',({'linha':None},'r','s')),('nan',({'linha':float('nan')},'r','s')),('tipo_absurdo',({'linha':'abc','odd':-5},'rev-1','src-1'))]:
            try:
                with c: m.verify_case(c,cid,args[0],review_ref=args[1],source_ref=args[2],now='t'); res[nome]='ACEITO'
            except Exception as ex: res[nome]=type(ex).__name__
        rec('X05_verify_validacoes',res)
        try:
            with c: m.verify_case(c,cid,{'linha':2.5},review_ref='rev-2',source_ref='src-2',now='t')
            rec('X05_conflito','aceito (sem erro)')
        except Exception as ex: rec('X05_conflito',type(ex).__name__)
        try:
            with c: m.verify_case(c,'nao-existe',{'linha':2.5},review_ref='a',source_ref='b',now='t')
        except Exception as ex: rec('X05_caso_inexistente',type(ex).__name__)
        rec('X05_refs_ligadas_a_evidencia',bool(c.execute("select 1 from evidencia where trecho like '%src-1%'").fetchone()))
    r=e.run(); rec('X05_relatorio_vs_banco',[r['casos'][0]['esperado_status'],r['casos'][0]['esperado'],e.q('select esperado_status,esperado_json from caso_teste')])
    rec('X05_revisoes',len(e.q('select * from caso_revisao')))
    # 9 aplicada/status_antes/corrigida_a_mao
    e=Env(B,'aud011'); e.tips({'t1':{'texto':'Over','tipo':'total','linha':3},'t2':{'texto':'ML','status':'void','status_antes':'red'},'t3':{'texto':'Handicap','corrigida_a_mao':True,'linha':-1}})
    e.w('privado',{'msgs':{'p1':{'tipo':'correcao','aplicada':'2026-12-01T10:00:00+00:00','mudancas':[{'onde':'tip','id':'t1','mudar':{'linha':3}}]}}}); r=e.run()
    rec('AUD011_classificacoes',sorted({(x['key'],x['motivo'],x['classificacao']) for x in r['registros']}))
    rec('AUD011_casos_status',[x['esperado_status'] for x in r['casos']])
    rec('AUD011_correcao_registrada',e.q("select origem,count(*) from correcao group by origem"))
    rec('AUD011_algum_confirmado_humano',e.q("select count(*) from incidente where classificacao='confirmado_humano'")[0][0])
    # 10 rollback no meio da importacao (apos incidentes gravados)
    e=Env(B,'rb'); e.tips({'t1':{'texto':'Over','divergente':{'claude':'x'}}}); e.run(); antes=e.counts()
    e.tips({'t1':{'texto':'Over','corrigida_a_mao':True},'t2':{'texto':'novo','divergente':{'claude':'y'}},'t3':{'texto':'novo3','divergente':{'claude':'z'}}})
    orig=m.observe; n=[0]
    def boom(*a):
        n[0]+=1
        if n[0]==2: raise RuntimeError('falha sintetica')
        return orig(*a)
    with patch('memory263.observe',side_effect=boom):
        try: e.run(); rec('rollback','sem erro?!')
        except RuntimeError: pass
    rec('rollback_contagens_iguais',e.counts()==antes); rec('rollback_integridade',e.q('pragma integrity_check')[0][0])
    rec('rollback_relatorio_nao_gerado',len(list(e.out.glob('relatorio-*.json'))))
    # versionamento
    for nome,prep in [('legado_sem_versao',lambda c:c.executescript((ROOT/'schema.sql').read_text(encoding='utf8'))),('v99',lambda c:c.execute('pragma user_version=99')),('v1_tabela_faltando',lambda c:c.executescript('create table caso_revisao(x); pragma user_version=1;'))]:
        o=B/('ver_'+nome); o.mkdir(); 
        with closing(sqlite3.connect(o/'memory.db')) as c: prep(c); c.commit()
        e=Env(B,'verf_'+nome); e.out=o; e.tips({'t1':{'texto':'x','divergente':{'claude':'x'}}})
        try: e.run(); rec('versao_'+nome,'ACEITO')
        except Exception as ex: rec('versao_'+nome,f'{type(ex).__name__}: {str(ex)[:70]}')
    # guarda de saida do main
    for nome,p in [('opt',Path('/opt/cupula/m')),('pacote',ROOT/'m')]:
        try: main.run(ROOT/'fixtures',p); rec('guarda_'+nome,'ACEITO')
        except Exception as ex: rec('guarda_'+nome,type(ex).__name__)
json.dump(R,open(OUT/'verif263.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
