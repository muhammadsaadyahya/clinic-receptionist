"""Runs the real bot on one case, with a fixed clock and a new test database each time."""
import tempfile
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from groq import RateLimitError
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

import app.receptionist
from app.db import Database
from app.llm import make_llm
from app.rules import KARACHI

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=KARACHI)  # a Wednesday. All the labels use this date.
LONGEST_WAIT = 150  # seconds
TRIES = 5


class LimitReached(Exception):
    pass


def patiently(ask):
    """Wait when Groq says we are too fast. Stop when no requests are left for the day."""
    for _ in range(TRIES):
        try:
            return ask()
        except RateLimitError as error:
            headers = error.response.headers
            if headers.get("x-ratelimit-remaining-requests") == "0":
                raise LimitReached("no requests left for now on Groq's daily limit")
            time.sleep(min(float(headers.get("retry-after", 30)), LONGEST_WAIT) + 1)
    raise LimitReached(f"Groq refused {TRIES} times in a row")


class RecordingLLM:
    """The bot's own models. Like in the app, the smaller one answers only if the main one fails.
    But here a rate limit makes us wait, so the results are about the main model."""
    def __init__(self):
        llm = make_llm()
        self.models = [llm.runnable, *llm.fallbacks]
        self.calls, self.fallback_calls, self.texts, self.stopped = 0, 0, set(), None

    def invoke(self, messages):
        for number, model in enumerate(self.models):
            try:
                answer = patiently(lambda: model.invoke(messages))
            except Exception as error:
                self.stopped = str(error) if isinstance(error, LimitReached) else type(error).__name__
                if isinstance(error, LimitReached):
                    break
                continue
            self.stopped = None
            self.calls += 1
            self.fallback_calls += number
            self.texts.add(str(answer.content))
            return answer
        raise RuntimeError("no answer from the LLM")


@patch.object(app.receptionist, "TIME_LIMIT_SECONDS", 3600)  # waiting for Groq's limit must not count as a slow bot
def run_case(case: dict, llm=None) -> dict:
    """Play the patient's messages. Returns the events, the final database and the number of LLM calls."""
    llm = llm or RecordingLLM()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        db = Database(Path(folder) / "eval.db")
        for b in case.get("start_with", []):
            db.book("eval", b["who"], b["doctor"], b["date"], b["time"], b["name"])
        before = all_bookings(db)
        bot = app.receptionist.Receptionist(llm, db, InMemorySaver(), now=lambda: NOW)
        config = {"configurable": {"thread_id": "eval:me"}}
        events, seen = [], 0

        def send(turn, text):
            nonlocal seen
            add = lambda type, **details: events.append({"turn": turn, "type": type, **details})
            old, was_handed_over = all_bookings(db), bool(db.open_request("eval", "me"))
            add("patient", text=text)
            reply = bot.handle("eval", "me", f"m{turn}", text)
            if llm.stopped:
                raise LimitReached(llm.stopped)
            state = bot.graph.get_state(config)
            for message in state.values["messages"][seen:]:
                if isinstance(message, AIMessage):
                    for call in message.tool_calls:
                        add("tool", name=call["name"], args=call["args"])
            seen = len(state.values["messages"])
            new = all_bookings(db)
            for number, b in new.items():
                if number not in old:
                    add("booked", booking=b)
                elif old[number]["status"] != b["status"]:
                    add("cancelled", booking=b)
                elif (old[number]["date"], old[number]["time"]) != (b["date"], b["time"]):
                    add("moved", booking=b)
            if state.interrupts:
                add("confirm", action=state.values["pending_action"])
            if db.open_request("eval", "me") and not was_handed_over:
                add("handoff")
            add("reply", text=reply, by_llm=reply in llm.texts)
            return bool(state.interrupts)

        for turn, message in enumerate(case["turns"]):
            waiting = send(turn, message["say"])
        if waiting and "yes" in case:  # costs no LLM call: the confirmation is plain code
            send(len(case["turns"]), case["yes"])

        after = all_bookings(db)
        others = lambda rows: [b for b in rows.values() if b["user_id"] != "me"]
        return {"events": events, "llm_calls": llm.calls, "fallback_calls": llm.fallback_calls,
                "final": {"mine": [b for b in after.values() if b["user_id"] == "me" and b["status"] == "booked"],
                          "others_changed": others(before) != others(after),
                          "handoff": db.open_request("eval", "me") is not None}}


def all_bookings(db) -> dict:
    with db._connect() as con:
        return {r["id"]: dict(r) for r in con.execute("SELECT * FROM bookings")}
