"""Testa a leitura de uma mensagem sem Telegram nem navegador.
Rodar: python testar_mensagem.py   e cole a mensagem (termine com uma linha vazia + Enter)."""
from parser_msg import parse
print("Cole a mensagem e aperte Enter duas vezes:")
linhas = []
while True:
    l = input()
    if not l and linhas and not linhas[-1]:
        break
    linhas.append(l)
so = parse("\n".join(linhas))
print(so if so else "NÃO reconheci como super odd")
if so:
    from casas.plataforma import calcular_stake
    print("Stake que seria apostada: R$", calcular_stake(so))
