import sys, os, json, subprocess, shutil
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve(); OUT=Path(sys.argv[2]); sys.path.insert(0,str(ROOT))
import foundation as fo, data262 as d, guardian, reviewer, analytics
R={}
def t(name,fn):
    try: r=fn(); R[name]='aceito' if r is None else r
    except Exception as e: R[name]=f'{type(e).__name__}: {str(e)[:80]}'
W=fo.workspace(); R['workspace']=str(W)
FAKE=Path(os.environ['USERPROFILE']).parent/'fake_externo'; FAKE.mkdir(exist_ok=True)
# 1 TEMP independente
os.environ.update(TEMP=str(FAKE),TMP=str(FAKE),TMPDIR=str(FAKE))
t('1a_TEMP_apontando_fake_externo', lambda: str(fo.safe_output(FAKE/'out')))
t('1b_dentro_workspace_com_TEMP_alterado', lambda: str(fo.safe_output(W/'ok')))
with fo.temporary_directory() as x: R['1c_temporary_directory_ignora_TEMP']=Path(x).parent==W
# HOME/USERPROFILE: subprocesso com home = pasta "projeto" ficticia
proj=Path(os.environ['USERPROFILE']).parent/'fake_projeto_real'; proj.mkdir(exist_ok=True)
code="import sys;sys.path.insert(0,sys.argv[1]);import foundation as f;from pathlib import Path;print(f.WORKSPACE);print(f.safe_output(f.workspace()/'saida'))"
r=subprocess.run([sys.executable,'-B','-c',code,str(ROOT)],env=dict(os.environ,USERPROFILE=str(proj),HOME=str(proj)),capture_output=True,text=True)
R['1d_USERPROFILE=projeto_ficticio']=(r.stdout.strip().replace('\n',' | ') or r.stderr.strip().splitlines()[-1])
R['1d_criou_pasta_no_projeto']=(proj/'.cupula-ai-offline-2621').exists()
# 2 links (junction nao precisa de privilegio)
alvo=FAKE/'alvo'; alvo.mkdir(exist_ok=True)
j=W/'junction_teste'
r=subprocess.run(['cmd','/c','mklink','/J',str(j),str(alvo)],capture_output=True,text=True); R['2a_mklink_J']=r.returncode==0
t('2b_saida_via_junction', lambda: str(fo.safe_output(j/'out')))
t('2c_saida_dentro_pasta_com_junction_filha', lambda: str(fo.safe_output(W)))  # p==r -> recusado mesmo
sub=W/'sub'; sub.mkdir(exist_ok=True); j2=sub/'jj'; subprocess.run(['cmd','/c','mklink','/J',str(j2),str(alvo)],capture_output=True)
t('2d_pasta_saida_contendo_junction', lambda: str(fo.safe_output(sub)))
hl=W/'hl'; hl.mkdir(exist_ok=True); (alvo/'a.txt').write_text('x'); 
try: os.link(alvo/'a.txt',hl/'a.txt'); t('2e_pasta_com_hardlink', lambda: str(fo.safe_output(hl)))
except OSError as e: R['2e_pasta_com_hardlink']='sem hardlink: '+str(e)
t('2f_opt_cupula', lambda: str(fo.safe_output('/opt/cupula/x')))
t('2g_pacote', lambda: str(fo.safe_output(ROOT/'x')))
t('2h_root_explicito_fora', lambda: str(fo.safe_output(FAKE/'x',root=FAKE)))
t('2i_traversal', lambda: str(fo.safe_output(str(W)+'/a/../../fake_externo/x')))
subprocess.run(['cmd','/c','rmdir',str(j)]); subprocess.run(['cmd','/c','rmdir',str(j2)])
shutil.rmtree(sub,ignore_errors=True); shutil.rmtree(hl,ignore_errors=True)
# 3/4 contrato e nao-invencao
K=b'k'*32
raw={'tips':{'a':{'status':'green','odd':2,'unidades':1,'pl_u':1,'liquidada_em':'2026-12-09T11:00:00'},'b':{'status':'red','odd':2,'unidades':1,'pl_u':-1,'liquidada_em':'2026-12-10T11:00:00+00:00'}},
     'track':{'c':{'status':'cashout','valor':100,'odd':2,'esporte':'esports'},'u':{'status':'green','valor':100,'odd':2,'usd':25.0,'esporte':'handball'},'z':{'status':'green','valor':100,'odd':2,'usd':0},'x':{'status':'green','valor':50,'odd':3,'excluida':'2026-12-09T11:00:00'},'g':{'status':'green','valor':10,'odd':2,'liquidada':'2026-12-09T11:00:00'}}}
with fo.temporary_directory() as tmp:
    p=Path(tmp)/'b'; d.export_synthetic(raw,K,p); v=d.load_synthetic(p,K)
a=analytics.analyze(v['tips'],v['track'])
R['3_tips']={k:str(a['tips']['metricas'][k]) for k in ('n','stake','lucro','drawdown_absoluto','sem_data_liquidacao')}|{'curva':len(a['tips']['metricas']['curva'])}
R['3_track']={k:str(a['track']['metricas'][k]) for k in ('n','stake','lucro','drawdown_absoluto','sem_data_liquidacao')}|{'exclusoes':a['track']['exclusoes'],'excluidas_logicamente':a['track']['excluidas_logicamente'],'curva':len(a['track']['metricas']['curva'])}
R['3_datas_preservadas_sem_fuso']=[r.get('liquidada_em') for r in v['tips'].values()]
t('3_excluida_texto_invalido', lambda: d.project({'tips':{},'track':{'1':{'excluida':'ontem'}}},K) and None)
t('3_usd_bool', lambda: d.project({'tips':{},'track':{'1':{'usd':True}}},K) and None)
t('3_status_desconhecido', lambda: d.project({'tips':{},'track':{'1':{'status':'void'}}},K) and None)
# 5 NaN/Inf
for nome,val in [('nan',float('nan')),('inf',float('inf')),('-inf',float('-inf'))]:
    t(f'5_guardian_{nome}_aninhado', lambda val=val: guardian.audit({'x':{'pernas':[{'odd':val}]}},{},{}))
    t(f'5_reviewer_{nome}_regressao', lambda val=val: reviewer.review({},{},{},{'k':[1,val]},{}))
t('5_guardian_valido_ainda_funciona', lambda: len(guardian.audit({'x':{'tipo':'total','esporte':'soccer','lado':'over','linha':2,'odd':2}},{},{})))
t('5_mensagem_sem_valor_bruto', lambda: guardian.audit({'CPF_123.456.789-09':{'odd':float('nan')}},{},{}))
# 6 CLI
for n in ('exporter.py','hardening.py'):
    r=subprocess.run([sys.executable,'-B',str(ROOT/n),'export','--snapshot','x'],capture_output=True,text=True,cwd=str(W)); R['6_cli_'+n]=(r.returncode,r.stderr.strip()[-60:])
    r=subprocess.run([sys.executable,'-B','-m',n[:-3]],capture_output=True,text=True,cwd=str(ROOT)); R['6_cli_-m_'+n]=(r.returncode,r.stderr.strip()[-60:])
json.dump(R,open(OUT/'verif2621.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
for k,v in R.items(): print(k,'=>',json.dumps(v,ensure_ascii=False,default=str)[:230])
