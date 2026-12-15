"""The one way in. The command line uses it today, FastAPI will use it on Day 2."""
import logging
import time
from collections import defaultdict
from threading import Lock

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from app.graph import PHONE, Patient, build_graph
from app.rules import now_karachi
from app.text import detect_language, is_emergency, say

log = logging.getLogger(__name__)
TIME_LIMIT_SECONDS = 30


class Receptionist:
    def __init__(self, llm, db, checkpointer, now=now_karachi):
        self.db = db
        self.graph = build_graph(llm, db, checkpointer, now)
        self.locks = defaultdict(Lock)  # one message at a time per patient

    def handle(self, channel: str, user_id: str, message_id: str, text: str) -> str | None:
        """Return the reply, or None if this message was already handled."""
        thread_id = f"{channel}:{user_id}"
        try:
            if not self.db.first_time_seen(channel, message_id):
                return None
            with self.locks[thread_id]:
                patient = Patient(channel, user_id, time.monotonic() + TIME_LIMIT_SECONDS)
                return self._run(thread_id, patient, text)
        except Exception:  # never leave the patient without a reply
            log.exception("Message failed")
            key = "emergency" if is_emergency(text) else "failure"
            return say(key, detect_language(text), phone=PHONE)

    def _run(self, thread_id: str, patient: Patient, text: str) -> str:
        config = {"configurable": {"thread_id": thread_id}}
        paused = bool(self.graph.get_state(config).interrupts)
        step = Command(resume=text) if paused else {"messages": [HumanMessage(text)]}
        result = self.graph.invoke(step, config, context=patient)
        if result.get("__interrupt__"):
            return result["__interrupt__"][0].value
        return result["messages"][-1].content
