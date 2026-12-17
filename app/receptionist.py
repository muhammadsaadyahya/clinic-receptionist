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
from app.text import MESSAGES, detect_language, is_emergency, is_no, is_unclear, say
from app.voice import VoiceProblem

log = logging.getLogger(__name__)
TIME_LIMIT_SECONDS = 30

# WhatsApp gives 1,000 free messages a month. (25 + 7) x 31 days = 992, so a bug can't go past it.
# The reserved replies are only for emergencies and the "limit reached" notice.
DAILY_REPLIES = {"whatsapp": 25}
RESERVED_REPLIES = 7

# After this many failed replies in a row, staff are asked to help. These fixed replies mean the bot failed.
MAX_FAILURES = 2
FAILED = {say(key, language, phone=PHONE): language for key in (
    "failure", "voice_failed", "unsure", "medical_advice", "other_patients") for language in MESSAGES[key]}


class Receptionist:
    def __init__(self, llm, db, checkpointer, now=now_karachi, transcriber=None):
        self.db, self.now, self.transcriber = db, now, transcriber
        self.graph = build_graph(llm, db, checkpointer, now)
        self.locks = defaultdict(Lock)  # one message at a time per patient

    def handle(self, channel: str, user_id: str, message_id: str, text: str | None,
               audio: bytes | None = None) -> str | None:
        """Return the reply, or None if nothing should be sent."""
        text = (text or "").strip()
        try:
            if not self.db.first_time_seen(channel, message_id):
                return None
            reply = self._answer(channel, user_id, text, audio)
        except Exception as error:  # the database is broken, but the 1122 reply needs no database
            log.error("Message failed: %s", type(error).__name__)
            reply = say("emergency" if is_emergency(text) else "failure", detect_language(text), phone=PHONE)
        return self._tell_staff(channel, user_id, text, reply)

    def _tell_staff(self, channel: str, user_id: str, text: str, reply: str | None) -> str | None:
        """Runs after the reply is ready, so no problem here can stop it. Never logs or saves what was written."""
        try:
            if is_emergency(text) or "1122" in (reply or ""):  # the second part also covers voice notes
                self.db.flag_emergency(channel, user_id)
        except Exception as error:
            log.error("Emergency not saved for staff: %s", type(error).__name__)
        try:
            if self.db.note_chat(channel, user_id, failed=reply in FAILED) >= MAX_FAILURES:
                self.db.flag_for_staff(channel, user_id, "failed_twice")
                self.db.note_chat(channel, user_id, failed=False)
                return say("handoff", FAILED[reply], phone=PHONE)
        except Exception as error:
            log.error("Chat list not updated: %s", type(error).__name__)
        return reply

    def _answer(self, channel: str, user_id: str, text: str, audio: bytes | None) -> str | None:
        thread_id = f"{channel}:{user_id}"
        heard = None
        try:
            if not self._may_reply(channel, urgent=is_emergency(text)):
                return self._limit_notice(channel, user_id, text)
            if audio is not None:
                # Done here and not in the graph: graph state is saved to disk, and audio must not be.
                # A voice "haan" also has to become text before a paused graph can continue.
                heard = self.transcriber.listen(audio)
                text = heard.text
            if not text:  # a photo, sticker or location
                return say("text_only", "roman")
            with self.locks[thread_id]:
                patient = Patient(channel, user_id, time.monotonic() + TIME_LIMIT_SECONDS)
                return self._run(thread_id, patient, text, heard)
        except VoiceProblem as problem:
            return say(problem.key, self.chat_state(thread_id).values.get("language", "roman"))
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

    def chat_state(self, thread_id: str):
        return self.graph.get_state({"configurable": {"thread_id": thread_id}})

    def _run(self, thread_id: str, patient: Patient, text: str, heard=None) -> str:
        config = {"configurable": {"thread_id": thread_id}}
        state = self.chat_state(thread_id)
        question = state.interrupts[0].value if state.interrupts else None  # waiting for a yes
        if heard:
            before = state.values.get("language")
            patient.voice_language = before if heard.close and before else heard.language
            if question and is_no(heard.other):
                text = heard.other  # a clear no in either version stops the booking
            elif question and is_unclear(text):
                # The graph is not resumed, so the same booking keeps waiting.
                return f"{say('unclear_yes', patient.voice_language)}\n{question}"
        step = Command(resume=text) if question else {"messages": [HumanMessage(text)]}
        result = self.graph.invoke(step, config, context=patient)
        if result.get("__interrupt__"):
            return result["__interrupt__"][0].value
        return result["messages"][-1].content
