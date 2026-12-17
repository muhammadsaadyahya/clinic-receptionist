"""Run the API with a demo database, for screenshots and videos. All patients are made up.

Your real data in data/ is never opened. The demo database is new each time, in data/demo/. No LLM is used.

    python -m scripts.demo
    cd web; $env:FASTAPI_URL="http://127.0.0.1:8100"; npm start -- --port 3100
"""
import os
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from langchain_core.messages import AIMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.api import create_app
from app.db import Database
from app.receptionist import Receptionist
from app.rules import KARACHI

FOLDER = Path("data/demo")
NOW = datetime(2026, 12, 17, 16, 10, tzinfo=KARACHI)  # a Thursday, when all three doctors work


class ScriptedLLM:
    """Says what we wrote below, so the demo is always the same."""
    answers: list = []

    def invoke(self, messages):
        return self.answers.pop(0)


def ask(tool, **details):
    return AIMessage("", tool_calls=[{"name": tool, "args": details, "id": tool}])


def book(doctor, day, time, name):
    return ask("book", doctor=doctor, date=day, time=time, patient_name=name)


UNSURE = ask("not_sure", reason="other")
# (minutes ago, the last 4 digits of a made-up number, [(message, LLM answer or None if code answers alone), ...])
CHATS = [
    (400, "0101", [("Assalam o alaikum, Dr Bilal ka time chahiye kal", AIMessage("Walaikum salam! Kis waqt aana hai, aur naam kya hai?")),
                   ("Rayyan, 11 baje", book("Bilal", "2026-12-18", "11:00", "Rayyan Malik")), ("haan", None)]),
    (310, "0102", [("I need Dr Sana today at 5:30, Hira Qureshi", book("Sana", "today", "17:30", "Hira Qureshi")), ("yes", None)]),
    (250, "0103", [("ڈاکٹر عائشہ سے آج پانچ بجے کا وقت چاہیے، نام فاطمہ نور", book("Ayesha", "aaj", "17:00", "فاطمہ نور")), ("ہاں", None)]),
    (190, "0104", [("Kal Dr Ayesha, 6 baje, Usman Tariq", book("Ayesha", "kal", "18:00", "Usman Tariq")), ("haan", None),
                   ("Maaf kijiye, cancel kar dein", ask("cancel", booking_id=4)), ("haan", None)]),
    (95, "0105", [("What are your timings?", AIMessage("We are open Monday to Saturday. Which doctor would you like to see?"))]),
    (60, "0106", [("Dr Sana, Saturday 4 pm, Maryam Shah", book("Sana", "saturday", "16:00", "Maryam Shah")), ("yes", None),
                  ("Can I talk to someone about the fee?", ask("talk_to_person"))]),
    (35, "0107", [("Can you book me a flight?", UNSURE), ("Then a taxi?", UNSURE)]),
    (4, "0108", [("Dr Ayesha aaj 7 baje, Kamran Aziz", book("Ayesha", "aaj", "19:00", "Kamran Aziz")), ("haan", None),
                 ("Mujhe seene mein dard ho raha hai", None)]),
]


def main():
    load_dotenv()
    shutil.rmtree(FOLDER, ignore_errors=True)
    FOLDER.mkdir(parents=True)
    llm, db = ScriptedLLM(), Database(FOLDER / "clinic.db")
    bot = Receptionist(llm, db, SqliteSaver(sqlite3.connect(FOLDER / "conversations.db", check_same_thread=False)), now=lambda: NOW)
    for minutes, digits, messages in CHATS:
        user = "92000000" + digits
        for number, (text, answer) in enumerate(messages):
            llm.answers = [answer] if answer else []
            print(digits, bot.handle("whatsapp", user, f"{digits}-{number}", text))
        then = (NOW - timedelta(minutes=minutes)).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.000")
        with db._connect() as con:
            con.execute("UPDATE chats SET last_message_at = ? WHERE user_id = ?", (then, user))
            con.execute("UPDATE help_requests SET created_at = ? WHERE user_id = ?", (then, user))
    uvicorn.run(create_app(bot, os.environ["API_SECRET"], os.environ["STAFF_PASSWORD"]), port=8100, log_level="warning")


if __name__ == "__main__":
    main()
