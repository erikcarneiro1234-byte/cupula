"""Mostra os grupos/canais da sua conta com o ID, para colocar em config.GRUPOS.
Rodar: python listar_grupos.py"""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient

load_dotenv(Path(__file__).parent / ".env")


async def main():
    async with TelegramClient(str(Path(__file__).parent / "sessao_telegram"),
                              int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"]) as c:
        async for d in c.iter_dialogs():
            if d.is_group or d.is_channel:
                print(f"{d.id:>16}   {d.name}")

asyncio.run(main())
