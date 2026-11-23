"""
Lista de "não lidas" (roda NO SERVIDOR): tips que o bot perguntou no AUTOMAÇÃO (❓) e que ainda não viraram tip nem foram
marcadas "ignorar". Com --registrar, tenta de novo com o leitor atual (depois de o Claude corrigir o leitor).
Uso: sudo PYTHONPATH=/opt/cupula venv/bin/python testes/nao_lidas.py [--registrar]
"""
import sys

import privado
import resultados as r

registrar = "--registrar" in sys.argv
tips = r._ler()["tips"]
pendentes = []
for ref, it in privado._ler()["msgs"].items():
    if it.get("tipo") != "nao_entendi" or it.get("ignorada"):
        continue
    base = f"{it['tipster']}:{it['msg_id']}"
    if base in tips or any(k.startswith(base + "#") for k in tips):
        continue
    pendentes.append((ref, it))

print(f"{len(pendentes)} não lidas")
for ref, it in pendentes:
    print(f"\n== {it['tipster']}:{it['msg_id']} (ref {ref}) recebida {it.get('recebida')}")
    print("  legenda:", " ".join((it.get("texto") or "").split())[:200])
    if it.get("resposta"):
        print("  o usuário escreveu:", " ".join(it["resposta"].split())[:200])
    print("  print:", " ".join((it.get("ocr") or "").split())[:500])
    try:
        t = r.entender(it.get("texto") or "", it.get("ocr") or "")
    except Exception as ex:  # uma leitura que quebra não pode parar a lista inteira (23/11)
        print("  leitor atual: ERRO", ex)
        continue
    print("  leitor atual:", r.descricao(t) if t.get("tipo") else "-", t.get("odd"), t.get("unidades"), t.get("times"))
    if registrar and t.get("tipo"):
        r.registrar(it["tipster"], int(it["msg_id"]) if str(it["msg_id"]).isdigit() else it["msg_id"],
                    it.get("texto") or "", it.get("ocr") or "", it.get("recebida"))
        feita = r._ler()["tips"].get(f"{it['tipster']}:{it['msg_id']}")
        print("  -> registrada:" if feita else "  -> NÃO registrou (ver o porquê)", feita and r.descricao(feita))
