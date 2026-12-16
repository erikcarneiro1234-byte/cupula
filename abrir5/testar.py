from types import SimpleNamespace as S
from datetime import datetime, timezone, timedelta
from abas import evento, confere, publicar
import sqlite3
u = 'https://99play.me/sports#/event/12345678'
a = evento(u)
assert a == ('99play','12345678','99play.me')
assert not evento(u.replace('.me','.me.fake'))
assert not evento(u.replace('event/12345678','betHistory'))
m = S(raw_text='🔥 Super Odd · 99play · 🥇 Golden Boost',sender_id=1,chat_id=2,fwd_from=None,
      reply_to=S(reply_to_top_id=53,reply_to_msg_id=123),date=datetime.now(timezone.utc),entities=[S(url=u)])
assert confere(m,2,1,a)
assert not confere(m,2,3,a) and not confere(m,3,1,a)
assert not confere(m,2,1,evento(u+'0'))
m.reply_to.reply_to_top_id=54
assert not confere(m,2,1,a)
m.reply_to.reply_to_top_id=53
m.date-=timedelta(days=2)
assert not confere(m,2,1,a)
db=sqlite3.connect(':memory:')
db.execute('create table avisos(casa,numero,host,momento,primary key(casa,numero))')
publicar(db,a)
publicar(db,a)
assert db.execute('select count(*) from avisos').fetchone()[0]==1
print('Filtros OK')
from abas import marcar
import time
db.execute("CREATE TABLE marcas(numero PRIMARY KEY,marca,instante)")
agora=time.time()
assert marcar(db,a,'a'*64,agora)
assert marcar(db,a,'',agora+1)
assert marcar(db,a,'a'*64,agora)
assert not marcar(db,a,'invalido',agora+2)
assert not marcar(db,('betaro','1','betarobet.com'),'a'*64,agora)
assert db.execute('select marca from marcas').fetchone()[0]==''
print('Fila de destaques OK')
