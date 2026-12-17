"""The part of the API that only the staff dashboard uses.

Two locks: the shared secret proves the request comes from our own server, and the session proves a staff member logged in.
"""
import hashlib
import logging
import secrets
import time
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

from app.rules import CLINIC, DOCTORS
from app.text import format_when, say

log = logging.getLogger(__name__)
SESSION_HOURS = 12
MAX_WRONG, WRONG_WINDOW = 5, 15 * 60  # wrong passwords allowed in 15 minutes
# WhatsApp allows free messages only within 24 hours of the patient's last one. A little less, to be safe.
MESSAGE_WINDOW = timedelta(hours=23, minutes=45)


class Login(BaseModel):
    password: str = Field(max_length=200)


class SendResult(BaseModel):
    ok: bool


def phone(channel: str, user_id: str) -> str:
    """WhatsApp ids are phone numbers without the plus. Ids from other apps are not, so staff see nothing there."""
    return "+" + user_id if channel == "whatsapp" and user_id.isdigit() else ""


def can_message(bot, channel: str, user_id: str) -> bool:
    """Was the patient's last message recent enough? The chat memory knows when it was last saved."""
    saved = bot.chat_state(f"{channel}:{user_id}").created_at
    return channel == "whatsapp" and bool(saved) and datetime.now(timezone.utc) - datetime.fromisoformat(saved) < MESSAGE_WINDOW


def conversation(bot, channel: str, user_id: str) -> list[dict]:
    """What the patient and the bot wrote. Tool calls are left out."""
    messages = bot.chat_state(f"{channel}:{user_id}").values.get("messages", [])
    return [{"from": "patient" if isinstance(m, HumanMessage) else "bot", "text": str(m.content)}
            for m in messages if isinstance(m, (HumanMessage, AIMessage)) and m.content]


def works(doctor: dict, day: date) -> bool:
    return day.isoformat() not in CLINIC["closed_dates"] and day.strftime("%A") in doctor["days"]


def staff_routes(bot, password: str, only_our_servers) -> APIRouter:
    if len(password) < 12:
        raise RuntimeError("STAFF_PASSWORD in .env must be at least 12 characters.")
    api, db = APIRouter(prefix="/staff", dependencies=[Depends(only_our_servers)]), bot.db
    wrong_tries: list[float] = []

    def fingerprint(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()  # a stolen database does not give working sessions

    def logged_in(x_staff_session: str = Header(default="")) -> str:
        if not x_staff_session or not db.session_is_open(fingerprint(x_staff_session)):
            raise HTTPException(401, "Please log in")
        return x_staff_session

    def rows(day_or_month: str) -> list[dict]:
        now = bot.now().strftime("%Y-%m-%d %H:%M")
        return [{"id": b["id"], "doctor_id": b["doctor_id"], "date": b["date"], "time": b["time"],
                 "patient_name": b["patient_name"], "phone": phone(b["channel"], b["user_id"]), "status": b["status"],
                 "can_cancel": b["status"] == "booked" and f"{b['date']} {b['time']}" > now,
                 "notice": b["notice"]} for b in db.bookings_in(day_or_month)]

    def cancel_and_tell(b: dict) -> str | None:
        """Cancel one booking and save the message for the patient. None if the booking has just changed."""
        language = bot.chat_state(f"{b['channel']}:{b['user_id']}").values.get("language", "roman")
        text = say("staff_cancelled", language, id=b["id"], doctor=DOCTORS[b["doctor_id"]]["name"],
                   when=format_when(b["date"], b["time"], language))
        notice = "waiting" if can_message(bot, b["channel"], b["user_id"]) else "call"
        # The booking must still be the one staff saw: the patient may have just moved it.
        return notice if db.staff_cancel(b, text, notice) else None

    @api.post("/login")
    def login(form: Login) -> dict:
        wrong_tries[:] = [t for t in wrong_tries if time.monotonic() - t < WRONG_WINDOW]
        if len(wrong_tries) >= MAX_WRONG:
            raise HTTPException(429, "Too many wrong passwords")
        if not secrets.compare_digest(form.password.encode(), password.encode()):
            wrong_tries.append(time.monotonic())
            log.warning("Wrong staff password")
            raise HTTPException(401, "Wrong password")
        token = secrets.token_urlsafe(32)
        db.open_session(fingerprint(token), SESSION_HOURS)
        return {"session": token, "hours": SESSION_HOURS}

    @api.post("/logout")
    def logout(session: Annotated[str, Depends(logged_in)]) -> dict:
        db.close_session(fingerprint(session))
        return {"ok": True}

    @api.get("/bookings", dependencies=[Depends(logged_in)])
    def bookings(day: date | None = None) -> dict:
        today = bot.now().date()
        day = day or today
        absent_ids = db.absent_doctors(day.isoformat())
        doctors = [{"id": d["id"], "name": d["name"], "speciality": d["speciality"], "start": d["start"], "end": d["end"],
                    "works": works(d, day), "absent": d["id"] in absent_ids} for d in DOCTORS.values()]
        return {"day": day.isoformat(), "today": today.isoformat(), "now": bot.now().strftime("%H:%M"), "doctors": doctors,
                "bookings": rows(day.isoformat())}

    @api.get("/month", dependencies=[Depends(logged_in)])
    def month(month: Annotated[str, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")] = "") -> dict:
        today = bot.now().date()
        month = month or today.strftime("%Y-%m")
        first = date.fromisoformat(month + "-01")
        days = [first + timedelta(days=i) for i in range(monthrange(first.year, first.month)[1])]
        return {"month": month, "today": today.isoformat(),
                "closed": [d.isoformat() for d in days if not any(works(doctor, d) for doctor in DOCTORS.values())],
                "doctors": [{"id": d["id"], "name": d["name"], "off": [x.isoformat() for x in days if not works(d, x)]}
                            for d in DOCTORS.values()],
                "bookings": rows(month)}

    @api.post("/bookings/{number}/cancel", dependencies=[Depends(logged_in)])
    def cancel(number: int) -> dict:
        b = db.booking(number)
        if not b or b["status"] != "booked":
            raise HTTPException(409, "This booking is no longer active")
        if f"{b['date']} {b['time']}" <= bot.now().strftime("%Y-%m-%d %H:%M"):
            raise HTTPException(409, "This appointment has already started")
        notice = cancel_and_tell(b)
        if not notice:
            raise HTTPException(409, "This booking has just changed")
        return {"notice": notice}

    @api.post("/doctors/{doctor_id}/absent", dependencies=[Depends(logged_in)])
    def absent(doctor_id: str, day: date) -> dict:
        """Stop new bookings first, then cancel the ones left, so none can slip in between.
        If it breaks halfway, doing it again finishes the job."""
        now, doctor = bot.now(), DOCTORS.get(doctor_id)
        if not doctor:
            raise HTTPException(404, "No such doctor")
        if day != now.date():  # a page left open since yesterday must not cancel the wrong day
            raise HTTPException(409, "This is only for today")
        if not works(doctor, day):
            raise HTTPException(409, "This doctor doesn't work today")
        db.mark_absent(doctor_id, day.isoformat())
        left = [b for b in db.bookings_in(day.isoformat())
                if b["doctor_id"] == doctor_id and b["status"] == "booked" and b["time"] > now.strftime("%H:%M")]
        notices = [cancel_and_tell(b) for b in left]
        return {"waiting": notices.count("waiting"), "call": notices.count("call")}

    @api.get("/help", dependencies=[Depends(logged_in)])
    def help_requests() -> list[dict]:
        return [{"id": r["id"], "reason": r["reason"], "since": r["created_at"] + "Z",
                 "phone": phone(r["channel"], r["user_id"]), "messages": conversation(bot, r["channel"], r["user_id"])}
                for r in db.open_requests()]

    @api.post("/help/{number}/done", dependencies=[Depends(logged_in)])
    def help_done(number: int) -> dict:
        if not db.close_request(number):
            raise HTTPException(409, "Already done")
        return {"ok": True}

    return api


def notice_routes(bot, only_our_servers) -> APIRouter:
    """n8n fetches messages to send, and reports back whether WhatsApp accepted them."""
    api, db = APIRouter(prefix="/notices", dependencies=[Depends(only_our_servers)]), bot.db

    @api.post("/take")
    def take() -> list[dict]:
        """Each notice is handed out once, so a fault can never send it again and again."""
        ready = []
        for n in db.take_notices():
            if can_message(bot, n["channel"], n["user_id"]):
                ready.append({"id": n["id"], "user_id": n["user_id"], "text": n["text"]})
            else:
                db.set_notice(n["id"], "call")
        return ready

    @api.post("/{number}/result")
    def result(number: int, sent: SendResult) -> dict:
        db.set_notice(number, "sent" if sent.ok else "call")
        return {"ok": True}

    return api
