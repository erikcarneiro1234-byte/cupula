from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from resultados import _legenda_props as ler
texto="🐒 macacada com os craques do dia 🐒\n"+"".join(f"👌 Jogador {i} (Time A x Time B · 20/12 14:30) · nota 60\n" for i in range(4))+"📌 Múltipla: @34,65 na Augebet (= Outra)\n🔁 Alt: Outra @32,06\n1u quadra"
t=ler("Lucxs PROPS",texto)
assert len(t['pernas'])==4 and t['unidades']==1 and t['odd']==34.65
assert all(p['stat']=='G' and p['linha']==0.5 for p in t['pernas'])
for outro in [texto.replace("quadra","tripla"),texto.replace("Jogador 1","Jogador 2"),texto.replace("1u quadra",""),texto.replace("nota 60","assistência")]:
    assert not ler("Lucxs PROPS",outro)
assert not ler("Lemos",texto)
