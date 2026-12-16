import sys, os, json, tempfile, subprocess
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve(); sys.path.insert(0,str(ROOT))
import foundation as fo, data262 as d, guardian, reviewer, exporter, hardening as h
R={}
def tryit(name,fn):
    try: r=fn(); R[name]='OK/aceito' if r is None else r
    except Exception as e: R[name]=f'{type(e).__name__}: {str(e)[:90]}'
TMP=Path(tempfile.gettempdir())
# AUD-001
tryit('G1_saida_fora_do_temp', lambda: str(fo.safe_output(Path.home()/'OneDrive'/'x')))
tryit('G2_opt_cupula', lambda: str(fo.safe_output('/opt/cupula/x')))
tryit('G3_pacote', lambda: str(fo.safe_output(ROOT/'out')))
tryit('G4_raiz_temp_propria', lambda: str(fo.safe_output(TMP)))
tryit('G5_ancestral_do_pacote', lambda: str(fo.safe_output(ROOT.parent)))
code="import sys;sys.path.insert(0,sys.argv[1]);import foundation as f;from pathlib import Path;print(f.safe_output(Path.home()/'OneDrive'/'Documentos'/'Bot Nomade'/'x'))"
env=dict(os.environ,TMP='C:\\',TEMP='C:\\',TMPDIR='C:\\')
r=subprocess.run([sys.executable,'-c',code,str(ROOT)],env=env,capture_output=True,text=True)
R['G6_TEMP=C:\\ libera pasta do projeto real']=(r.stdout.strip() or r.stderr.strip().splitlines()[-1])
d2=TMP/'aud262_link_test'; 
# AUD-013
tryit('N1_guardian_audit_nan_memoria', lambda: len(guardian.audit({'x':{'tipo':'total','esporte':'soccer','lado':'over','linha':2,'odd':float('nan')}},{},{})))
tryit('N2_reviewer_nan_memoria', lambda: reviewer.review({'x':{'odd':2}},{},{'p':{'tipo':'correcao','mudancas':[{'onde':'tip','id':'x','mudar':{'odd':float('nan')}}]}},{},{})['pareceres'])
tryit('N3_strict_dup', lambda: fo.strict_loads('{"a":1,"a":2}'))
tryit('N4_strict_1e999', lambda: fo.strict_loads('{"a":1e999}'))
tryit('N5_strict_int_gigante', lambda: type(fo.strict_loads('{"a":'+'9'*5000+'}')).__name__)
# AUD-002/017 data262
K=b'k'*32
real_track={'tips':{},'track':{'1':{'usuario':'111','status':'cashout','valor':100,'odd':2,'excluida':'2026-12-09T11:00:00+00:00','usd':25.0,'esporte':'esports'}}}
for f,v in [('status','cashout'),('excluida','2026-12-09T11:00:00+00:00'),('usd',25.0),('esporte','esports'),('esporte','handball')]:
    tryit(f'S_track_{f}={v}', lambda f=f,v=v: d.project({'tips':{},'track':{'1':{f:v}}},K) and None)
tryit('S_tip_liquidada_sem_fuso', lambda: d.project({'tips':{'a':{'liquidada_em':'2026-12-09T11:00:00'}},'track':{}},K) and None)
tryit('S_tip_casa_variacoes', lambda: d.project({'tips':{'a':{'casa':'br365'},'b':{'casa':'BR365'}},'track':{}},K)[0]['tips'].__len__() and (len({r['casa'] for r in d.project({'tips':{'a':{'casa':'br365'},'b':{'casa':'BR365'}},'track':{}},K)[0]['tips'].values()})))
canary='CPF 123.456.789-09 fulano@x.test (11)98888-7777 sk-FAKE'
for f in ['status','esporte','odd','liquidada_em','excluida']:
    tryit(f'P_canario_em_{f}', lambda f=f: d.project({'tips':{},'track':{'1':{f:canary}}},K) and None)
def leak():
    raw={'tips':{canary:{'tipster':canary,'casa':canary,'odd':2,'status':'green','unidades':1,'pl_u':1,'texto':canary}},'track':{canary:{'usuario':canary,'tip':canary,'descricao':canary,'jogo':canary,'aposta':canary,'valor':10,'odd':2,'status':'red'}}}
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'b'; d.export_synthetic(raw,K,p); blob=b''.join(x.read_bytes() for x in p.iterdir())
        return {'vazou':any(s.encode() in blob for s in ['123.456.789-09','fulano@x.test','98888','sk-FAKE']),'manifest_omitted':json.loads((p/'manifest.json').read_text())['omitted']}
tryit('P_export_completo_canarios', leak)
def outside():
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'b'; d.export_synthetic({'tips':{'a':{'odd':2}},'track':{}},K,p)
        import shutil; dst=ROOT.parent/'bundle_fora_temp_test'
        return 'sem teste (pacote ja esta dentro do TEMP neste ambiente)'
tryit('P_load_exige_temp', outside)
# legado ainda aceita texto livre
tok=lambda p: p+'_'+'0'*32
tryit('L_legado_validate_rows_track_pii', lambda: h.validate_rows('track',{tok('A'):{'usuario':tok('U'),'aposta':canary,'descricao':canary}}))
# drift: valores e datas preservados (reidentificacao)
p,_=d.project({'tips':{},'track':{'9':{'valor':137.42,'odd':2.31,'liquidada':'2026-12-14T22:16:25+00:00','status':'green'}}},K)
R['R_reidentificacao_campos_preservados']=next(iter(p['track'].values()))
json.dump(R,open(Path(sys.argv[2])/'verif262.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
for k,v in R.items(): print(k,'=>',json.dumps(v,ensure_ascii=False,default=str)[:200])
