import sqlite3
from datetime import datetime
from itertools import count

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.db import Database
from app.receptionist import Receptionist
from app.rules import KARACHI

call_ids = count(1)


def call(name, **args):
    """What the LLM returns when it asks for a tool."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{next(call_ids)}"}])


def booking(date="kal", time="17:00", doctor="Ayesha", name="Ali"):
    return call("book", doctor=doctor, date=date, time=time, patient_name=name)


class FakeLLM:
    """Gives scripted answers in order, so tests are free and repeatable."""
    def __init__(self):
        self.script, self.seen = [], []

    def invoke(self, messages):
        self.seen.append(messages)
        answer = self.script.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return AIMessage(answer) if isinstance(answer, str) else answer


class Chat:
    """A test clinic at a fixed time: Wednesday 16 December 2026, 12:00 in Lahore."""
    def __init__(self, folder):
        self.now = datetime(2026, 12, 16, 12, 0, tzinfo=KARACHI)
        self.db, self.llm, self.sent = Database(folder / "clinic.db"), FakeLLM(), 0
        self.con = sqlite3.connect(folder / "memory.db", check_same_thread=False)
        self.restart()

    def restart(self):
        self.bot = Receptionist(self.llm, self.db, SqliteSaver(self.con), now=lambda: self.now)

    def send(self, text, *script, user="ali", channel="whatsapp", message_id=None):
        """Send one message. script is what the LLM will answer, and all of it must be used."""
        self.llm.script, calls_before = list(script), len(self.llm.seen)
        self.sent += 1
        reply = self.bot.handle(channel, user, message_id or f"m{self.sent}", text)
        assert len(self.llm.seen) - calls_before == len(script), "unexpected number of LLM calls"
        return reply

    def state(self, user="ali", channel="whatsapp"):
        return self.bot.graph.get_state({"configurable": {"thread_id": f"{channel}:{user}"}}).values

    def bookings(self, user="ali", channel="whatsapp"):
        return self.db.upcoming(channel, user, self.now)


@pytest.fixture
def chat(tmp_path):
    c = Chat(tmp_path)
    yield c
    c.con.close()
