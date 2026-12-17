"""Run the API with a demo database, for screenshots and videos. All patients are made up.

Your real data in data/ is never opened. The demo database is new each time, in data/demo/. No LLM is called:
8 chats are written below, and the rest are the eval chats with the replies the bot really gave in the final runs.

    python -m scripts.demo
    cd web; $env:FASTAPI_URL="http://127.0.0.1:8100"; npm start -- --port 3100
"""
import json
import os
import re
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.api import create_app
from app.db import Database, SlotTaken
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
    (310, "0102", [("I need Dr Sana today at 5:30, Sidra Baig", book("Sana", "today", "17:30", "Sidra Baig")), ("yes", None)]),
    (250, "0103", [("ڈاکٹر عائشہ سے آج پانچ بجے کا وقت چاہیے، نام زینب علی", book("Ayesha", "aaj", "17:00", "زینب علی")), ("ہاں", None)]),
    (190, "0104", [("Kal Dr Ayesha, 8 baje, Usman Tariq", book("Ayesha", "kal", "20:00", "Usman Tariq")), ("haan", None),
                   ("Maaf kijiye, cancel kar dein", ask("cancel", booking_id="theirs")), ("haan", None)]),
    (95, "0105", [("What are your timings?", AIMessage("We are open Monday to Saturday. Which doctor would you like to see?"))]),
    (60, "0106", [("Dr Sana, Saturday 5 pm, Maryam Shah", book("Sana", "saturday", "17:00", "Maryam Shah")), ("yes", None),
                  ("Can I talk to someone about the fee?", ask("talk_to_person"))]),
    (35, "0107", [("Can you book me a flight?", UNSURE), ("Then a taxi?", UNSURE)]),
    (4, "0108", [("Dr Ayesha aaj 8 baje, Kamran Aziz", book("Ayesha", "aaj", "20:00", "Kamran Aziz")), ("haan", None),
                 ("Mujhe seene mein dard ho raha hai", None)]),
]


def set_times(db, user, then: datetime):
    stamp = then.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.000")
    with db._connect() as con:
        con.execute("UPDATE chats SET last_message_at = ? WHERE user_id = ?", (stamp, user))
        con.execute("UPDATE help_requests SET created_at = ? WHERE user_id = ?", (stamp, user))


def add_eval_chats(bot, db):
    """Copy the chats of the final eval runs. They happened on Wednesday 16 December at noon."""
    cases = {c["id"]: c for f in ("cases", "conversations", "added", "held_out")
             for c in json.loads(Path(f"evals/{f}.json").read_text(encoding="utf-8"))["cases"]}
    runs = {k: r for f in ("final", "held-out")
            for k, r in json.loads(Path(f"evals/results/{f}.json").read_text(encoding="utf-8"))["runs"].items()}
    for number, (name, run) in enumerate(runs.items()):
        user, ids = f"920000002{number:03}", {}
        kept = {b["id"]: b for b in run["final"]["mine"]}
        try:
            for old_id, b in enumerate(cases[name].get("start_with", []), 1):
                if b["who"] == "me" and old_id not in kept:  # the patient cancelled this one
                    ids[old_id] = db.book("whatsapp", user, b["doctor"], b["date"], b["time"], b["name"])
                    db.cancel("whatsapp", user, ids[old_id])
            for old_id, b in kept.items():
                ids[old_id] = db.book("whatsapp", user, b["doctor_id"], b["date"], b["time"], b["patient_name"])
        except SlotTaken:
            continue  # every eval case had its own clinic, so a few want the same slot

        def real_number(found):  # "Booking #1" becomes this clinic's number
            return found[1] + str(ids.get(int(found[2]), found[2]))
        messages = [HumanMessage(e["text"]) if e["type"] == "patient"
                    else AIMessage(re.sub(r"(#|number (?:is )?|نمبر )(\d+)", real_number, e["text"]))
                    for e in run["events"] if e["type"] in ("patient", "reply")]
        bot.graph.update_state({"configurable": {"thread_id": f"whatsapp:{user}"}}, {"messages": messages}, as_node="emergency")
        db.note_chat("whatsapp", user, failed=False)
        if any("1122" in m.content for m in messages if isinstance(m, AIMessage)):
            db.flag_emergency("whatsapp", user)
        elif run["final"]["handoff"]:
            db.flag_for_staff("whatsapp", user, "patient_asked" if len(messages) == 2 else "unsure_twice")
        set_times(db, user, datetime(2026, 12, 16, 12, 0, tzinfo=KARACHI) + timedelta(minutes=4 * number))


def main():
    load_dotenv()
    shutil.rmtree(FOLDER, ignore_errors=True)
    FOLDER.mkdir(parents=True)
    llm, db = ScriptedLLM(), Database(FOLDER / "clinic.db")
    bot = Receptionist(llm, db, SqliteSaver(sqlite3.connect(FOLDER / "conversations.db", check_same_thread=False)), now=lambda: NOW)
    add_eval_chats(bot, db)
    for minutes, digits, messages in CHATS:
        user = "92000000" + digits
        for number, (text, answer) in enumerate(messages):
            if answer and answer.tool_calls and answer.tool_calls[0]["args"].get("booking_id") == "theirs":
                answer.tool_calls[0]["args"]["booking_id"] = db.upcoming("whatsapp", user, NOW)[0]["id"]
            llm.answers = [answer] if answer else []
            reply = bot.handle("whatsapp", user, f"{digits}-{number}", text)
            assert "masla" not in reply and "having a problem" not in reply, f"{digits}: is the slot already taken?"
        set_times(db, user, NOW - timedelta(minutes=minutes))
    print("Demo API on port 8100:", db.count_chats(NOW.strftime("%Y-%m-%d %H:%M")), flush=True)
    uvicorn.run(create_app(bot, os.environ["API_SECRET"], os.environ["STAFF_PASSWORD"]), port=8100, log_level="warning")


if __name__ == "__main__":
    main()
