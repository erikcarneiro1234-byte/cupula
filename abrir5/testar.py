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
assert not marcar(db,('betaro','1','trunfopt.com'),'a'*64,agora)
assert db.execute('select marca from marcas').fetchone()[0]==''
from abas import CASAS
for casa,hosts in CASAS.items():
    assert marcar(db,(casa,a[1],hosts[0]),'b'*64,agora+2)
assert db.execute("select count(*) from marcas").fetchone()[0]==len(CASAS)
print('Fila de destaques OK')
from abas import endereco
link='https://trunfopt.com/sports?bt-path=%2Fbets#/sport/67/category/522/championship/2980/event/18349077'
curto='https://trunfopt.com/sports#/event/18349077'
assert evento(curto)==evento(link)==('trunfobet','18349077','trunfopt.com')
m.date=datetime.now(timezone.utc)
m.raw_text="🔥 Super Odd · Trunfobet · 🥇 Golden Boost"
m.entities=[S(url=curto)]
assert confere(m,2,1,evento(link))
assert not confere(m,2,1,evento(link+'1'))
publicar(db,evento(link),link)
assert db.execute('SELECT rota FROM rotas_trunfo').fetchone()[0]==link
assert endereco(evento(link),link+'2')==curto
print('Trunfobet OK')
