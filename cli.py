"""Chat with the receptionist in the terminal.

python cli.py                 chat as patient "demo"
python cli.py --user ali      chat as another patient
python cli.py --models        list the Groq models your key can use
"""
import argparse
import os
import sqlite3
import sys
import uuid

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver

from app.db import Database
from app.llm import make_llm
from app.receptionist import Receptionist


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")  # Urdu on Windows
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", default="demo")
    parser.add_argument("--models", action="store_true")
    args = parser.parse_args()

    load_dotenv()
    if not os.getenv("GROQ_API_KEY"):
        sys.exit("GROQ_API_KEY is missing. Copy .env.example to .env and add your key.")
    if args.models:
        from groq import Groq
        print("\n".join(sorted(m.id for m in Groq().models.list().data)))
        return

    memory = SqliteSaver(sqlite3.connect("data/conversations.db", check_same_thread=False))
    bot = Receptionist(make_llm(), Database("data/clinic.db"), memory)
    print("Type a message, or 'exit' to stop.")
    while True:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() == "exit":
            break
        if text:
            print("Bot:", bot.handle("cli", args.user, uuid.uuid4().hex, text))


if __name__ == "__main__":
    main()
