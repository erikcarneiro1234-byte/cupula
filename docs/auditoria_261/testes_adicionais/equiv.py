import sys, json, shutil, tempfile
sys.argv=[sys.argv[0], sys.argv[1]]; exec(open(__file__.replace('equiv.py','shim.py')).read())
import hardening as h, exporter as ex, core
from pathlib import Path
from collections import Counter
OUT=Path(sys.argv[1]).parent/'out'; shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
KEY=b'k'*32
A=core.run(OUT/'core_a')
h.export(OUT/'snap', KEY)
B=core.run(OUT/'core_b', captured=h.load(OUT/'snap', KEY))
cmp=h.compare(A,B); L=h.links(h.build(KEY)[1])
T=lambda k: ex.token(KEY,'T',k); Aa=lambda k: ex.token(KEY,'A',k)
inv={T(k):k for k in json.load(open(ROOT/'fixtures/tips.json',encoding='utf8'))['tips']}
inv.update({Aa(k):'track:'+k for k in json.load(open(ROOT/'fixtures/track.json',encoding='utf8'))['apostas']})
inv.update({'track:'+Aa(k):'track:'+k for k in json.load(open(ROOT/'fixtures/track.json',encoding='utf8'))['apostas']})
for k in json.load(open(ROOT/'fixtures/divergencias.json',encoding='utf8')): inv[T(k)]=k
for m in json.load(open(ROOT/'fixtures/privado.json',encoding='utf8'))['msgs'].values():
    for c in m.get('mudancas',[]): inv[T(c['id'])]=c['id']
    if 'chave' in m: inv[T(m['chave'])]=m['chave']
def de(x): return inv.get(x,x)
res={}
res['resumo']={'antes':A['resumo'],'depois':B['resumo']}
res['links']={'total':len(L),'resolvidos':sum(x['resolvido'] for x in L),'nao_resolvidos':sum(not x['resolvido'] for x in L)}
res['compare_hardening']={k:v['igual'] for k,v in cmp.items()}
ma={r['key']:(r['classificacao'],r['motivo']) for r in A['memory']['registros']}
mb={de(r['key']):(r['classificacao'],r['motivo']) for r in B['memory']['registros']}
res['memory_classif_diff']={k:{'antes':ma.get(k),'depois':mb.get(k)} for k in sorted(set(ma)|set(mb)) if ma.get(k)!=mb.get(k)}
ca={c['incidente_id']:c for c in A['learning']}; 
res['learning']={'antes':[ (next(r['key'] for r in A['memory']['registros'] if r['id']==c['incidente_id']), c['esperado_status'], c['campos_verificados'], c['entrada_texto'][:60]) for c in A['learning']],
 'depois':[ (de(next(r['key'] for r in B['memory']['registros'] if r['id']==c['incidente_id'])), c['esperado_status'], c['campos_verificados'], c['entrada_texto'][:60]) for c in B['learning']]}
ga=Counter((a['base'],a['registro'],a['regra'],a['campo'],a['gravidade']) for a in A['guardian'])
gb=Counter((a['base'],de(a['registro']) if a['base']=='tips' else 'track:'+de(a['registro']).replace('track:',''),a['regra'],a['campo'],a['gravidade']) for a in B['guardian'])
ga2=Counter((b,(r if b=='tips' else 'track:'+r),ru,c,g) for (b,r,ru,c,g),n in ga.items() for _ in range(n))
res['guardian']={'antes':len(A['guardian']),'depois':len(B['guardian']),'so_antes':[list(k) for k in ga2-gb],'so_depois':[list(k) for k in gb-ga2],'regras_antes':Counter(a['regra'] for a in A['guardian']),'regras_depois':Counter(a['regra'] for a in B['guardian'])}
ra={p['ref']:(p['parecer'],sorted(f['codigo'] for f in p['achados'])) for p in A['reviewer']['propostas']}
rb=[(p['parecer'],sorted(f['codigo'] for f in p['achados'])) for p in B['reviewer']['propostas']]
res['reviewer']={'antes':ra,'depois':rb}
def fila(R,dec):
    return sorted((tuple(dec(x) for x in a['entidade']),a['gravidade'],tuple(a['modulos']),len(a['evidencias'])) for a in R['fila'])
fa=fila(A,lambda x:x); fb=fila(B,lambda x: de(x))
fa=[(tuple(('track:'+e[1]) if e[0]=='track' else e[1] if e[0]=='tips' else '/'.join(e) for e in [ent]),g,m,n) for ent,g,m,n in fa]
fb=[(tuple(('track:'+de(e[1]).replace('track:','')) if e[0]=='track' else de(e[1]) if e[0]=='tips' else '/'.join(e) for e in [ent]),g,m,n) for ent,g,m,n in fb]
res['fila']={'so_antes':[x for x in fa if x not in fb],'so_depois':[x for x in fb if x not in fa]}
res['analytics']={'tips_metricas_igual':A['analytics']['tips']['metricas']==B['analytics']['tips']['metricas'],'track_metricas_igual':A['analytics']['track']['metricas']==B['analytics']['track']['metricas'],'vinculos_antes':A['analytics']['vinculos']['contagens'],'vinculos_depois':B['analytics']['vinculos']['contagens'],'div_antes':len(A['analytics']['vinculos']['divergencias']),'div_depois':len(B['analytics']['vinculos']['divergencias']),'por_usuario_antes':list(A['analytics']['track']['por_usuario']),'por_usuario_depois':list(B['analytics']['track']['por_usuario']),'tips_por_esporte_igual':A['analytics']['tips']['por_esporte']==B['analytics']['tips']['por_esporte'],'track_status_antes':A['analytics']['track']['status'],'track_status_depois':B['analytics']['track']['status'],'track_exclusoes':[A['analytics']['track']['exclusoes'],B['analytics']['track']['exclusoes']],'track_lucro':[A['analytics']['track']['metricas']['lucro'],B['analytics']['track']['metricas']['lucro']],'tips_lucro':[A['analytics']['tips']['metricas']['lucro'],B['analytics']['tips']['metricas']['lucro']]}
res['sentinel_logs']={'antes':A['sentinel']['logs']['contagem'],'depois':B['sentinel']['logs']['contagem']}
res['memory_n']=[len(A['memory']['registros']),len(B['memory']['registros'])]
res['padroes']={'antes':A['memory']['padroes'],'depois':B['memory']['padroes']}
json.dump(res,open(OUT/'equiv_result.json','w',encoding='utf8'),ensure_ascii=False,indent=1,default=str)
print(json.dumps(res,ensure_ascii=False,indent=1,default=str)[:9000])
