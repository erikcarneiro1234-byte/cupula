"""Confere se o .env esta preenchido (nao mostra a chave)."""
import re, sys
from pathlib import Path
from dotenv import dotenv_values
v = dotenv_values(Path(__file__).parent / ".env", encoding="utf-8-sig")
i, h = (v.get("TG_API_ID") or "").strip(), (v.get("TG_API_HASH") or "").strip()
erros = []
if not i: erros.append("TG_API_ID esta VAZIO (cole o numero e salve com Ctrl+S)")
elif not i.isdigit(): erros.append("TG_API_ID tem que ser so numero (sera que trocou com o outro?)")
if not h: erros.append("TG_API_HASH esta VAZIO (cole o codigo longo e salve com Ctrl+S)")
elif not re.fullmatch(r"[0-9a-f]{32}", h): erros.append("TG_API_HASH tem que ter 32 letras/numeros")
print("\n".join("  X " + e for e in erros) or "  Chave OK")
sys.exit(bool(erros))
