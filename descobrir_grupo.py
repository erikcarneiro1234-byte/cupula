"""Faz o login no Telegram (só na 1ª vez) e lista seus chats com o número de cada um."""
from bot import PASTA, TG_API_HASH, TG_API_ID
from telethon.sync import TelegramClient

with TelegramClient(str(PASTA / "sessao_peixe"), int(TG_API_ID), TG_API_HASH) as client:
    print("\nSeus chats (número | nome):\n")
    for d in client.iter_dialogs():
        marca = "   <-- esse?" if "peixe" in d.name.lower() else ""
        print(f"{d.id} | {d.name}{marca}")
    print("\nCopie o número do Peixe Nômade (com o sinal de menos) para GRUPO_ID no .env")
