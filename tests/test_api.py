import logging

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.receptionist import DAILY_REPLIES, RESERVED_REPLIES, Receptionist
from tests.conftest import booking

SECRET = "test-secret-" + "x" * 32


@pytest.fixture
def web(chat):
    return TestClient(create_app(chat.bot, SECRET))


def post(web, secret=SECRET, **changes):
    body = {"channel": "whatsapp", "user_id": 123, "message_id": "1", "text": "chest pain", **changes}
    return web.post("/messages", json=body, headers={"X-API-Secret": secret} if secret else {})


# --- who may call us ---

@pytest.mark.parametrize("secret", [None, "wrong", SECRET + "x"])
def test_request_without_the_right_secret_is_refused(web, chat, secret):
    assert post(web, secret=secret).status_code == 401
    assert chat.db.first_time_seen("whatsapp", "1")  # the message never reached the bot


def test_message_in_common_format_gets_a_reply(web):
    answer = post(web)
    assert answer.status_code == 200 and "1122" in answer.json()["reply"]
    assert post(web).json() == {"reply": None}  # the same message again


def test_an_unknown_chat_app_is_refused(web):
    assert post(web, channel="telegram").status_code == 422


def test_app_will_not_start_with_a_weak_secret(chat):
    with pytest.raises(RuntimeError):
        create_app(chat.bot, "")


def test_photo_or_sticker_gets_a_polite_reply(web):
    assert "text" in post(web, text=None).json()["reply"]


# --- the copy for Google Sheets ---

def get_bookings(web, secret=SECRET):
    return web.get("/bookings", headers={"X-API-Secret": secret})


def test_bookings_need_the_secret(web):
    assert get_bookings(web, "wrong").status_code == 401


def test_copy_has_booking_details_and_number_only_and_shows_moves_and_cancellations(web, chat):
    book = lambda user, date, time, name: chat.db.book("whatsapp", user, "ayesha", date, time, name)
    book("923001234567", "2026-12-15", "17:00", "Yesterday")
    moved = book("923001234567", "2026-12-17", "17:00", "Ali")
    cancelled = chat.db.book("cli", "555", "ayesha", "2026-12-17", "18:00", "=1+1")
    chat.db.move("whatsapp", "923001234567", moved, "2026-12-18", "19:00")
    chat.db.cancel("cli", "555", cancelled)
    assert get_bookings(web).json() == [
        {"booking_number": moved, "doctor": "Dr Ayesha Khan", "date": "2026-12-18", "time": "19:00",
         "patient_name": "Ali", "phone": "…4567", "status": "booked"},
        {"booking_number": cancelled, "doctor": "Dr Ayesha Khan", "date": "2026-12-17", "time": "18:00",
         "patient_name": "'=1+1", "phone": "", "status": "cancelled"}]


# --- private details stay out of logs and errors ---

SYMPTOM = "mujhe zzbukhar hai"


def test_symptoms_are_not_logged_even_when_things_fail(chat, web, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    chat.llm.script = [RuntimeError(f"bad request: {SYMPTOM}")]
    post(web, text=SYMPTOM, message_id="a")

    def crash(*args):
        raise ValueError(SYMPTOM)
    monkeypatch.setattr(Receptionist, "_run", crash)
    assert "staff" in post(web, text=SYMPTOM, message_id="b").json()["reply"]  # the second failure in a row
    assert "ValueError" in caplog.text and "zzbukhar" not in caplog.text


def test_error_reply_does_not_repeat_the_message(web):
    answer = post(web, channel="sms", text=SYMPTOM)
    assert answer.status_code == 422 and "zzbukhar" not in answer.text


# --- daily limit ---

def test_whatsapp_can_never_pass_the_free_monthly_messages():
    assert (DAILY_REPLIES["whatsapp"] + RESERVED_REPLIES) * 31 < 1000


def test_daily_limit(chat, monkeypatch):
    monkeypatch.setitem(DAILY_REPLIES, "whatsapp", 2)
    chat.send("hello", "Hi!")
    chat.send("hello", "Hi!")
    assert "limit" in chat.send("hello")          # told once, without using the LLM
    assert chat.send("hello") is None             # then quiet
    assert "1122" in chat.send("chest pain")      # emergencies still get through
    assert chat.send("hello", "Hi!", channel="cli") == "Hi!"  # other channels are separate

    chat.now = chat.now.replace(day=17)
    assert chat.send("hello", "Hi!") == "Hi!"     # a new day starts again


def test_a_loop_stops_completely_at_the_hard_limit(chat):
    replies = [chat.send("chest pain") for _ in range(50)]
    assert sum(r is not None for r in replies) == DAILY_REPLIES["whatsapp"] + RESERVED_REPLIES


def test_yes_over_the_limit_books_nothing(chat, monkeypatch):
    monkeypatch.setitem(DAILY_REPLIES, "whatsapp", 1)
    chat.send("book", booking())
    chat.send("haan")
    assert chat.bookings() == []
