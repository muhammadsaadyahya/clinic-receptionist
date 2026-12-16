"""The one way in, for the command line and for FastAPI."""
import logging
import time
import traceback
from collections import defaultdict
from threading import Lock

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from app.graph import PHONE, Patient, build_graph
from app.rules import now_karachi
from app.text import detect_language, is_emergency, say

log = logging.getLogger(__name__)
TIME_LIMIT_SECONDS = 30

# WhatsApp gives 1,000 free messages a month. (25 + 7) x 31 days = 992, so a bug can't go past it.
# The reserved replies are only for emergencies and the "limit reached" notice.
DAILY_REPLIES = {"whatsapp": 25, "telegram": 100}
RESERVED_REPLIES = 7


class Receptionist:
    def __init__(self, llm, db, checkpointer, now=now_karachi):
        self.db, self.now = db, now
        self.graph = build_graph(llm, db, checkpointer, now)
        self.locks = defaultdict(Lock)  # one message at a time per patient

    def handle(self, channel: str, user_id: str, message_id: str, text: str | None) -> str | None:
        """Return the reply, or None if nothing should be sent."""
        thread_id = f"{channel}:{user_id}"
        text = (text or "").strip()
        try:
            if not self.db.first_time_seen(channel, message_id):
                return None
            if not self._may_reply(channel, urgent=is_emergency(text)):
                return self._limit_notice(channel, user_id, text)
            if not text:  # a photo, sticker or location
                return say("text_only", "roman")
            with self.locks[thread_id]:
                patient = Patient(channel, user_id, time.monotonic() + TIME_LIMIT_SECONDS)
                return self._run(thread_id, patient, text)
        except Exception as error:  # never leave the patient without a reply
            # Only the error type and place: the full error could contain the patient's words.
            place = traceback.extract_tb(error.__traceback__)[-1]
            log.error("Message failed: %s at %s:%s", type(error).__name__, place.name, place.lineno)
            key = "emergency" if is_emergency(text) else "failure"
            return say(key, detect_language(text), phone=PHONE)

    def _may_reply(self, channel: str, urgent: bool) -> bool:
        limit = DAILY_REPLIES.get(channel)  # the command line has no limit
        if limit is None:
            return True
        return self.db.count_reply(channel, self._today(), limit + (RESERVED_REPLIES if urgent else 0))

    def _limit_notice(self, channel: str, user_id: str, text: str) -> str | None:
        """Tell each patient once a day that the limit is reached, then stay quiet."""
        log.warning("Daily reply limit reached on %s", channel)
        first_today = self.db.first_time_seen(channel, f"limit-notice:{user_id}:{self._today()}")
        if first_today and self._may_reply(channel, urgent=True):
            return say("limit", detect_language(text), phone=PHONE)
        return None

    def _today(self) -> str:
        return self.now().date().isoformat()

    def _run(self, thread_id: str, patient: Patient, text: str) -> str:
        config = {"configurable": {"thread_id": thread_id}}
        paused = bool(self.graph.get_state(config).interrupts)
        step = Command(resume=text) if paused else {"messages": [HumanMessage(text)]}
        result = self.graph.invoke(step, config, context=patient)
        if result.get("__interrupt__"):
            return result["__interrupt__"][0].value
        return result["messages"][-1].content
