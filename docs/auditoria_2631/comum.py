import json, shutil, sqlite3
from pathlib import Path
from contextlib import closing
class Env:
    def __init__(s,root,base,name):
        s.f=base/name/'fx'; s.out=base/name/'mem'; s.f.parent.mkdir(parents=True,exist_ok=True); shutil.copytree(root/'fixtures',s.f)
        for n in ('divergencias','cupula_mercados_novos','regressao_antes','regressao_depois'): s.w(n,{})
        s.w('track',{'apostas':{}}); s.w('privado',{'msgs':{}}); (s.f/'log_trechos.txt').write_text('',encoding='utf8')
    def w(s,n,v): (s.f/(n+'.json')).write_text(json.dumps(v),encoding='utf8')
    def tips(s,d): s.w('tips',{'tips':d})
    def run(s):
        import main; return main.run(s.f,s.out)
    def q(s,sql,*a):
        with closing(sqlite3.connect(s.out/'memory.db')) as c: return c.execute(sql,a).fetchall()
