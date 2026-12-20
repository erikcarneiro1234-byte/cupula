from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from resultados import _legenda_props as ler
lucxs="⚽️ Liga — Equipe A x Equipe B\n👌 João Teste — Marca a qualquer momento\n📌 Entrada: 1,95u @4,98 na KALSHI | https://example.org\n🔁 Alt: Outra @4,73 (1,6u)\n🕒 Jogo: 20/12/2026 às 15:30 BRT"
t=ler('Lucxs PROPS',lucxs)
assert (t['stat'],t['linha'],t['jogador'],t['unidades'],t['odd'],t['casa'])==('G',.5,'João Teste',1.95,4.98,'Kalshi')
assert not ler('Lucxs PROPS',lucxs.replace('Entrada:', 'Alt:'))
assert not ler('Lucxs PROPS','📌 Múltipla: @34,65 na Augebet')
lemos="🏠 Kalshi\n🏀 A x B\n👤 INDIVIDUAL\nJoão TD\n🎯 @29,23 | 💰 0,25u"
ocr="NBA | João Teste triple dou... 5% | Buy Combo"
t=ler('Lemos',lemos,ocr)
assert (t['stat'],t['linha'],t['jogador'],t['unidades'],t['odd'])==('TD',2.5,'João Teste',.25,29.23)
assert not ler('Lemos',lemos,ocr.replace('triple','double'))
assert not ler('Lemos',lemos,ocr+' | João Outro triple double')
assert not ler('Lemos',lemos.replace("🏀","🏈"),ocr)
print('OK')
