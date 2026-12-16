import sys; sys.argv=[sys.argv[0], sys.argv[1]]; exec(open(__file__.replace('x09b.py','shim.py')).read())
import hardening as h, json
tok=lambda p: p+'_'+'0'*32
rec={'usuario':tok('U'),'aposta':'Bilhete 99887766 CPF 123.456.789-09 tel (11) 98888-7777','jogo':'fulano@email.test','descricao':'token sk-FAKE-123 pix 123.456.789-09','mercado':'agencia 0001 conta 12345-6','leitura':{'jogador':'Rua Ficticia 123','times':['A','B'],'casa':'https://casa.test/?ref=USERID777'},'outras':[{'casa':'Bearer FAKE.JWT.TOKEN','odd':2,'u':1}],'casa':'senha=FAKE'}
try: h.validate_rows('track',{tok('A'):rec}); print('ACEITO track com PII sintetica em aposta/jogo/descricao/mercado/leitura/outras/casa')
except Exception as e: print('recusado',e)
m={'primeira':'x','exemplos':[{'aposta_id':tok('A'),'jogo':'CPF 123.456.789-09','aposta':'fulano@x.test','selecoes':[{'jogador':'(11) 98888-7777'}]}]}
try: h.validate_rows('cupula_mercados_novos',{'chave livre com email a@b.test':m}); print('ACEITO mercados_novos (chave livre e exemplos com PII)')
except Exception as e: print('recusado',e)
p={'tipo':'correcao','mudancas':[{'onde':'tip','id':tok('T'),'mudar':{'jogador':'CPF 123.456.789-09'}}]}
try: h.validate_rows('privado',{tok('R'):p}); print('ACEITO privado mudar.jogador com PII')
except Exception as e: print('recusado',e)
