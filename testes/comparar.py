"""Compara duas saídas do regressao.py (antes x depois). Sai com código 1 se alguma leitura mudou."""
import json
import sys

antes = json.load(open(sys.argv[1], encoding="utf-8"))
depois = json.load(open(sys.argv[2], encoding="utf-8"))
mudou = [k for k in antes if antes[k] != depois.get(k)]
print(f"{len(antes)} leituras conferidas, {len(mudou)} mudaram")
for k in mudou:
    print(f"\n  {k}\n    antes:  {str(antes[k])[:160]}\n    depois: {str(depois.get(k))[:160]}")
sys.exit(1 if mudou else 0)
