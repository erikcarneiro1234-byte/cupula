import sys, json, shutil, sqlite3, tempfile, math, statistics
sys.argv=[sys.argv[0], sys.argv[1]]; exec(open(__file__.replace('testes_extra.py','shim.py')).read())
from pathlib import Path
from contextlib import closing
import main, engine, guardian, reviewer, sentinel, analytics, exporter as ex, hardening as h, core
OUT=Path(sys.argv[1]).parent/'out_extra'; shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
F=ROOT/'fixtures'; R={}
def fx(name):
    d=OUT/name; shutil.copytree(F,d); return d
def q(db,sql):
    with closing(sqlite3.connect(db)) as c: return c.execute(sql).fetchall()
# X01 A->B->A historico
d=fx('aba'); o=OUT/'aba_out'; p=d/'tips.json'; seq=[]
for odd in (2.5,2.6,2.5):
    t=json.loads(p.read_text(encoding='utf8')); t['tips']['Tipster C:32298']['odd']=odd; p.write_text(json.dumps(t,ensure_ascii=False),encoding='utf8'); main.run(d,o)
    seq.append(q(o/'memory.db',"select count(*) from historico h join incidente i on i.id=h.incidente_id where i.chave_tip='Tipster C:32298'")[0][0])
R['X01_ABA_historico_por_execucao']=seq
# X02 dois incidentes na mesma tip (leitura corrigida + liquidacao corrigida no log)
d=fx('multi'); t=json.loads((d/'tips.json').read_text(encoding='utf8')); t['tips']['Tipster E:28000']['corrigida_a_mao']='linha correta 6.5'; (d/'tips.json').write_text(json.dumps(t,ensure_ascii=False),encoding='utf8')
rows,_,_,_,_=engine.analyze(d); R['X02_incidentes_tip_28000']=[(r['dominio'],r['classificacao'],r['motivo']) for r in rows if r['key']=='Tipster E:28000']
# X03 reclassificacao deixa incidente antigo
d=fx('recl'); o=OUT/'recl_out'; main.run(d,o)
t=json.loads((d/'tips.json').read_text(encoding='utf8')); t['tips']['Tipster A:36061']['corrigida_a_mao']=True; (d/'tips.json').write_text(json.dumps(t,ensure_ascii=False),encoding='utf8'); main.run(d,o)
R['X03_incidentes_36061_apos_reclassificar']=q(o/'memory.db',"select classificacao,notas from incidente where chave_tip='Tipster A:36061' order by notas")
# X04 caso_teste com texto igual colapsa
d=fx('dup'); t=json.loads((d/'tips.json').read_text(encoding='utf8')); t['tips']['Tipster Z:1']=dict(t['tips']['Tipster B:23775']); (d/'tips.json').write_text(json.dumps(t,ensure_ascii=False),encoding='utf8')
o=OUT/'dup_out'; rep=main.run(d,o); R['X04_casos_relatorio_vs_banco']=[len(rep['casos']),q(o/'memory.db','select count(*) from caso_teste')[0][0]]
# X05 caso proposto nunca promovido (INSERT OR IGNORE)
d=fx('prom'); o=OUT/'prom_out'; main.run(d,o)
t=json.loads((d/'tips.json').read_text(encoding='utf8')); t['tips']['Tipster A:36050']['corrigida_a_mao']='linha correta 9.5'; (d/'tips.json').write_text(json.dumps(t,ensure_ascii=False),encoding='utf8'); rep=main.run(d,o)
R['X05_status_caso_36050_relatorio']=[c['esperado_status'] for c in rep['casos'] if 'Saddiq Bey Mais de 9.5' in c['entrada_texto']]
R['X05_status_caso_36050_banco']=q(o/'memory.db',"select esperado_status from caso_teste where entrada_texto like '%Mais de 9.5 Pontos 1u%'")
# X06 log regex: placar com parenteses e multiplas correcoes
d=fx('log'); (d/'log_trechos.txt').write_text('2026-12-08 04:40:00,001 Resultados: Tipster E:28000 CORRIGIDA green -> red (7 (ao vivo) -> 6 (final))\n2026-12-08 05:40:00,001 Resultados: Tipster E:28000 CORRIGIDA red -> green (6 (final) -> 7)\n',encoding='utf8')
rows,_,_,_,_=engine.analyze(d); R['X06_log_multiplo']=[(r['antes'],r['depois']) for r in rows if r['key']=='Tipster E:28000']
# X07 NaN crash
for name,fn in [('guardian',lambda: guardian.audit({'x':{'tipo':'total','esporte':'soccer','lado':'over','linha':2,'odd':float('nan')}},{},{})),
                ('reviewer',lambda: reviewer.review({'x':{'odd':2}},{},{'p':{'tipo':'correcao','mudancas':[{'onde':'tip','id':'x','mudar':{'odd':float('nan')}}]}},{},{})),
                ('snapshot_json_nan',lambda: json.loads('{"odd":NaN}'))]:
    try: fn(); R['X07_'+name]='sem erro'
    except Exception as e: R['X07_'+name]=type(e).__name__+': '+str(e)[:80]
# X08 Guardian FP/FN sinteticos
def rules(r): return sorted({(a['regra'],a['gravidade']) for a in guardian.audit({'x':r},{},{})})
base=dict(esporte='soccer',odd=2.0)
R['X08_ambas_sem_campos']=rules(dict(base,tipo='ambas'))
R['X08_tipo_inexistente']=rules(dict(base,tipo='xyz'))
R['X08_combo_multiesporte_sem_esporte']=rules({'tipo':'combo','odd':3,'pernas':[dict(base,tipo='vencedor',time='A'),dict(esporte='basketball',tipo='vencedor',time='B')]})
R['X08_texto_roubos_em_outra_parte']=rules({'tipo':'jogador','esporte':'basketball','jogador':'P','stat':'PTS','lado':'over','linha':20.5,'odd':2,'texto':'P pontos over 20.5 (ontem fez 3 roubos de bola)'})
R['X08_handicap_texto_1tempo_ft']=rules({'tipo':'handicap','esporte':'soccer','time':'A','handicap':-1,'odd':2,'periodo':'ft','texto':'A -1 (gol no 1º tempo ajuda)'})
R['X08_soccer_quarto_texto']=rules({'tipo':'total','esporte':'soccer','lado':'over','linha':2.5,'odd':2,'texto':'2 quarto lugar na tabela'})
R['X08_basquete_quarto_errado_sem_texto']=rules({'tipo':'total','esporte':'basketball','lado':'over','linha':50.5,'odd':2,'quarto':5})
R['X08_tenis_set_invalido']=rules({'tipo':'total','esporte':'tennis','lado':'over','linha':9.5,'odd':2,'set':9})
R['X08_handicap_string']=rules({'tipo':'handicap','esporte':'soccer','time':'A','handicap':'abc','odd':2})
# X09 privacidade: campos livres aceitos pelo validador
tok=lambda p: p+'_'+'0'*32
rec_track={'usuario':tok('U'),'aposta':'Bilhete 99887766 CPF 123.456.789-09 tel (11) 98888-7777','jogo':'fulano@email.test','descricao':'token sk-FAKE-123 pix chave 123.456.789-09','mercado':'agencia 0001 conta 12345-6','placar':None,'leitura':{'jogador':'Rua Ficticia 123, apto 4','times':['A','B']},'outras':[{'casa':'https://casa.test/?ref=USERID777','odd':2,'u':1}]}
try: h.validate_rows('track',{tok('A'):rec_track}); R['X09_validate_rows_track_pii']='ACEITO'
except Exception as e: R['X09_validate_rows_track_pii']='recusado '+str(e)
try: h.validate_rows('divergencias',{tok('T'):{'regras':'CPF 123.456.789-09','claude':'senha=FAKE123','quando':'x'}}); R['X09_validate_rows_div_pii']='ACEITO'
except Exception as e: R['X09_validate_rows_div_pii']='recusado '+str(e)
try: h.validate_rows('tips',{tok('T'):{'placar':'cliente 11 98888-7777','jogador':'joao@x.test','texto':'1º tempo'}}); R['X09_validate_rows_tips_pii']='ACEITO'
except Exception as e: R['X09_validate_rows_tips_pii']='recusado '+str(e)
R['X09_projecao_exporter_track']=sorted(ex.project(rec_track,ex.TRACK))
R['X09_selection_leitura']=ex.selection({'jogador':'Rua Ficticia 123','texto':'segredo','pernas':[{'jogador':'a@b.test','x':1}]})
R['X09_sanitize']=[h.sanitize('CPF 123.456.789-09 1º tempo'),h.sanitize('2 periodo fulano@x.test')]
R['X09_token_colisao_int_str']=ex.token(b'k'*32,'T',36050)==ex.token(b'k'*32,'T','36050')
# X10 lock obsoleto
p=OUT/'lk'/'snap'; p.parent.mkdir(); (p.parent/'.snap.lock').mkdir()
try: h.export(p,b'k'*32); R['X10_lock_obsoleto']='exportou'
except Exception as e: R['X10_lock_obsoleto']=type(e).__name__
# X11 sentinel falha persistente / MAD
def serie(vals,n=100):
    return [{'fonte':'S','dia':f'2026-12-{i+1:02d}','erros':v,'consultas':n,'completo':True} for i,v in enumerate(vals)]
r=sentinel.analyze(serie([2]*7+[30]*8)); R['X11_persistente_alertas_dias']=[a['dia'] for a in r['alertas']]
r=sentinel.analyze(serie([0]*7+[5])); R['X11_mad_zero_5pct']=[(a['dia'],a['gravidade']) for a in r['alertas']]
r=sentinel.analyze(serie([0]*7+[5],n=20)); R['X11_baixo_volume_20_consultas_5_erros']=[(a['dia'],a['gravidade'],a['taxa']) for a in r['alertas']]
r=sentinel.analyze(serie([2]*7+[30])+[{'fonte':'S','dia':'2026-12-09','erros':0,'consultas':0,'completo':True}]); R['X11_dia_sem_consultas']=[w['estado'] for w in r['janelas'] if w['dia']=='2026-12-09']
try: sentinel.analyze([{'fonte':'S','dia':'2026-12-01','erros':True,'consultas':100,'completo':True}]); R['X11_bool']='aceito'
except Exception as e: R['X11_bool']=str(e)
r=sentinel.analyze(serie([2,2,2,2,2,2,2,24,2,2,2,2,2,2,2,24])); R['X11_contaminacao_baseline']=[(a['dia'],round(a['baseline_mediana'],3)) for a in r['alertas']]
# X12 Analytics amostra
t=json.loads((F/'tips.json').read_text(encoding='utf8'))['tips']; a=json.loads((F/'track.json').read_text(encoding='utf8'))['apostas']
an=analytics.analyze(t,a); m=an['tips']['metricas']; mt=an['track']['metricas']
R['X12_tips']={'stake':str(m['stake']),'lucro':str(m['lucro']),'roi':str(m['roi_pct']),'dd':str(m['drawdown_absoluto']),'sem_data':m['sem_data_liquidacao']}
R['X12_track']={'stake':str(mt['stake']),'lucro':str(mt['lucro']),'roi':str(mt['roi_pct']),'dd':str(mt['drawdown_absoluto']),'sem_data':mt['sem_data_liquidacao']}
R['X12_track_meio']=[str(analytics.profit(s,analytics.number(100),analytics.number(1.9))) for s in ('meio_green','meio_red','devolvida','cashout')]
R['X12_tip_odd_1']=str(analytics.analyze({'x':{'status':'green','unidades':1,'odd':1.0,'pl_u':0}},{})['tips']['metricas']['lucro'])
R['X12_track_negativo']=analytics.analyze({},{'a':{'status':'green','valor':-50,'odd':2}})['track']['exclusoes']
R['X12_usuario_no_relatorio']=list(an['track']['por_usuario'])
# X13 core: memoria historica descartada
with tempfile.TemporaryDirectory() as tmp:
    rep=core.run(Path(tmp)/'c'); R['X13_core_arquivos']=sorted(p.name.split('-')[-1] for p in (Path(tmp)/'c').iterdir())
# X14 snapshot.read aceita chave duplicada / NaN dentro do sqlite
import subprocess, snapshot
s=OUT/'snapdup'; subprocess.run([sys.executable,str(F/'gerar_sqlite.py'),str(s)],check=True,capture_output=True)
with closing(sqlite3.connect(s/'cupula_tips.db')) as c:
    c.execute("update linhas set dados=? where chave='Tipster B:23775'",('{"odd":NaN,"odd":1.5,"status":"green"}',)); c.commit(); c.execute('pragma wal_checkpoint(TRUNCATE)'); c.execute('pragma journal_mode=DELETE')
(s/'manifest.json').write_text(json.dumps(snapshot.manifest(s)))
try: dd,_=snapshot.read(s); R['X14_snapshot_dup_nan']='ACEITO: '+json.dumps(dd['cupula_tips.db']['tips']['Tipster B:23775'])
except Exception as e: R['X14_snapshot_dup_nan']='recusado '+str(e)
json.dump(R,open(OUT/'extra_result.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
for k,v in R.items(): print(k,'=>',json.dumps(v,ensure_ascii=False,default=str)[:400])
