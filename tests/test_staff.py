from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import staff
from app.api import create_app
from app.db import SlotTaken
from tests.conftest import booking, call

SECRET, PASSWORD = "test-secret-" + "x" * 32, "correct horse battery"
PHONE = "923001234567"


@pytest.fixture
def web(chat):
    return TestClient(create_app(chat.bot, SECRET, PASSWORD), headers={"X-API-Secret": SECRET})


@pytest.fixture
def desk(web):
    """A logged-in staff member."""
    web.headers["X-Staff-Session"] = web.post("/staff/login", json={"password": PASSWORD}).json()["session"]
    return web


def book_one(chat, **details):
    chat.send("book", booking(**details), user=PHONE)
    chat.send("haan", user=PHONE)


# --- who gets in ---

@pytest.mark.parametrize("method, path", [
    ("get", "/staff/bookings"), ("get", "/staff/month"), ("post", "/staff/bookings/1/cancel"),
    ("post", "/staff/doctors/ayesha/absent?day=2026-12-16"), ("get", "/staff/help"), ("post", "/staff/help/1/done")])
def test_every_page_needs_a_login_and_the_secret(web, method, path):
    assert getattr(web, method)(path).status_code == 401
    web.headers["X-Staff-Session"] = "made-up"
    assert getattr(web, method)(path).status_code == 401
    web.headers["X-Staff-Session"] = web.post("/staff/login", json={"password": PASSWORD}).json()["session"]
    web.headers["X-API-Secret"] = "wrong"
    assert getattr(web, method)(path).status_code == 401


def test_wrong_passwords_are_blocked_after_five(web):
    codes = [web.post("/staff/login", json={"password": "guess"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert web.post("/staff/login", json={"password": PASSWORD}).status_code == 429


def test_logout_and_old_sessions_stop_working(desk, chat):
    assert desk.get("/staff/bookings").status_code == 200
    with chat.db._connect() as con:
        assert desk.headers["X-Staff-Session"] not in str([tuple(r) for r in con.execute("SELECT * FROM staff_sessions")])
        con.execute("UPDATE staff_sessions SET expires_at = datetime('now', '-1 minute')")
    assert desk.get("/staff/bookings").status_code == 401
    desk.headers["X-Staff-Session"] = desk.post("/staff/login", json={"password": PASSWORD}).json()["session"]
    desk.post("/staff/logout")
    assert desk.get("/staff/bookings").status_code == 401


def test_dashboard_needs_a_real_password(chat):
    with pytest.raises(RuntimeError):
        create_app(chat.bot, SECRET, "short")
    assert TestClient(create_app(chat.bot, SECRET)).post("/staff/login", json={"password": ""}).status_code == 404


# --- bookings ---

def test_bookings_of_one_day(desk, chat):
    book_one(chat, name="Ali")
    today = desk.get("/staff/bookings").json()
    assert (today["day"], today["now"], today["bookings"]) == ("2026-12-16", "12:00", [])
    assert [d["id"] for d in today["doctors"] if d["works"]] == ["ayesha", "bilal"]  # a Wednesday
    assert not any(d["works"] for d in desk.get("/staff/bookings?day=2026-12-25").json()["doctors"])  # closed
    row = desk.get("/staff/bookings?day=2026-12-17").json()["bookings"][0]
    assert row == {"id": 1, "doctor_id": "ayesha", "date": "2026-12-17", "time": "17:00", "patient_name": "Ali", "phone": "+" + PHONE,
                   "status": "booked", "can_cancel": True, "notice": None}
    assert desk.get("/staff/bookings?day=tomorrow").status_code == 422


def test_bookings_of_one_month(desk, chat):
    book_one(chat)
    chat.db.book("whatsapp", "920000000001", "ayesha", "2027-01-04", "17:00", "Next month")
    row, = desk.get("/staff/month").json()["bookings"]
    assert (row["patient_name"], row["date"], row["status"]) == ("Ali", "2026-12-17", "booked")
    desk.post("/staff/bookings/1/cancel")  # still listed, so staff can see who was told
    row, = desk.get("/staff/month?month=2026-12").json()["bookings"]
    assert (row["status"], row["notice"]) == ("cancelled", "waiting")
    assert desk.get("/staff/month?month=2027-01").json()["bookings"][0]["patient_name"] == "Next month"


def test_month_knows_the_closed_days(desk):
    closed = desk.get("/staff/month", params={"month": "2026-12"}).json()["closed"]
    assert closed == ["2026-12-06", "2026-12-13", "2026-12-20", "2026-12-25", "2026-12-27"]  # Sundays and the holiday
    off = {d["id"]: d["off"] for d in desk.get("/staff/month", params={"month": "2026-12"}).json()["doctors"]}
    assert off["ayesha"] == closed and "2026-12-05" in off["bilal"]  # Dr Bilal has Saturdays off
    assert desk.get("/staff/month", params={"month": "2026-13"}).status_code == 422


def test_cancel_frees_the_slot_and_tells_the_patient_once(desk, chat):
    book_one(chat)
    assert desk.post("/staff/bookings/1/cancel").json() == {"notice": "waiting"}
    assert chat.bookings(PHONE) == [] and "17:00" not in chat.db.taken_times("ayesha", "2026-12-17")
    notice, = desk.post("/notices/take").json()
    assert notice["user_id"] == PHONE and "5:00 PM" in notice["text"]
    assert desk.post("/notices/take").json() == []  # never handed out twice
    desk.post(f"/notices/{notice['id']}/result", json={"ok": True})
    assert desk.get("/staff/bookings?day=2026-12-17").json()["bookings"][0]["notice"] == "sent"
    assert desk.post("/staff/bookings/1/cancel").status_code == 409


def test_staff_are_told_to_call_when_whatsapp_refuses(desk, chat):
    book_one(chat)
    desk.post("/staff/bookings/1/cancel")
    number = desk.post("/notices/take").json()[0]["id"]
    desk.post(f"/notices/{number}/result", json={"ok": False})
    assert desk.get("/staff/bookings?day=2026-12-17").json()["bookings"][0]["notice"] == "call"


def test_staff_are_told_to_call_after_24_hours(desk, chat, monkeypatch):
    book_one(chat)
    monkeypatch.setattr(staff, "MESSAGE_WINDOW", timedelta(0))
    assert desk.post("/staff/bookings/1/cancel").json() == {"notice": "call"}
    assert desk.post("/notices/take").json() == []


def test_a_notice_that_waited_too_long_is_not_sent(desk, chat, monkeypatch):
    book_one(chat)
    desk.post("/staff/bookings/1/cancel")
    monkeypatch.setattr(staff, "MESSAGE_WINDOW", timedelta(0))
    assert desk.post("/notices/take").json() == []
    assert desk.get("/staff/bookings?day=2026-12-17").json()["bookings"][0]["notice"] == "call"


def test_past_appointment_cannot_be_cancelled(desk, chat):
    book_one(chat)
    chat.now += timedelta(days=2)
    assert not desk.get("/staff/bookings?day=2026-12-17").json()["bookings"][0]["can_cancel"]
    assert desk.post("/staff/bookings/1/cancel").status_code == 409


def test_a_booking_moved_at_the_same_moment_is_not_cancelled(chat):
    book_one(chat)
    seen = chat.db.booking(1)
    chat.db.move("whatsapp", PHONE, 1, "2026-12-18", "18:00")
    assert not chat.db.staff_cancel(seen, "text", "waiting")
    assert chat.bookings(PHONE)[0]["date"] == "2026-12-18" and chat.db.take_notices() == []


# --- doctor absent today ---

TODAY = "2026-12-16"
ABSENT = f"/staff/doctors/ayesha/absent?day={TODAY}"


def test_absent_doctor_cancels_only_their_bookings_of_today(desk, chat):
    book_one(chat, date="aaj", time="17:00")                                        # can get a WhatsApp message
    chat.db.book("whatsapp", "920000000001", "ayesha", TODAY, "18:00", "Old chat")  # wrote too long ago
    chat.db.book("whatsapp", "920000000002", "bilal", TODAY, "13:00", "Other doctor")
    chat.db.book("whatsapp", "920000000003", "ayesha", "2026-12-17", "18:00", "Tomorrow")
    assert desk.post(ABSENT).json() == {"waiting": 1, "call": 1}
    answer = desk.get("/staff/bookings").json()
    assert {b["patient_name"]: (b["status"], b["notice"]) for b in answer["bookings"]} == {
        "Ali": ("cancelled", "waiting"), "Old chat": ("cancelled", "call"), "Other doctor": ("booked", None)}
    assert [d["id"] for d in answer["doctors"] if d["absent"]] == ["ayesha"]
    tomorrow = desk.get("/staff/bookings?day=2026-12-17").json()
    assert tomorrow["bookings"][0]["status"] == "booked" and not any(d["absent"] for d in tomorrow["doctors"])
    notice, = desk.post("/notices/take").json()
    assert notice["user_id"] == PHONE


def test_absent_doctor_gets_no_new_bookings_that_day(desk, chat):
    desk.post(ABSENT)
    chat.send("free times?", call("check_slots", doctor="Ayesha", date="aaj"), "Not today")
    assert "not at the clinic" in chat.llm.seen[-1][-1].content
    chat.send("book", booking(date="aaj"), "Not today")
    assert "not at the clinic" in chat.llm.seen[-1][-1].content
    book_one(chat, date="kal")                                # another day still works
    book_one(chat, date="aaj", doctor="Bilal", time="13:00")  # and another doctor
    assert [(b["doctor_id"], b["date"]) for b in chat.bookings(PHONE)] == [("bilal", TODAY), ("ayesha", "2026-12-17")]


def test_a_yes_after_the_doctor_became_absent_books_nothing(desk, chat):
    chat.send("book", booking(date="aaj"))  # the bot now waits for a yes
    desk.post(ABSENT)
    chat.send("haan", "Sorry, not today")
    assert "NOT done" in chat.llm.seen[-1][-1].content and "not at the clinic" in chat.llm.seen[-1][-1].content
    assert chat.bookings() == []


def test_the_database_itself_refuses_an_absent_day(chat):
    number = chat.db.book("whatsapp", PHONE, "ayesha", "2026-12-17", "17:00", "Ali")
    chat.db.mark_absent("ayesha", TODAY)
    with pytest.raises(SlotTaken):
        chat.db.book("whatsapp", PHONE, "ayesha", TODAY, "17:00", "Ali")
    with pytest.raises(SlotTaken):
        chat.db.move("whatsapp", PHONE, number, TODAY, "17:00")
    assert chat.bookings(PHONE)[0]["date"] == "2026-12-17"


def test_absent_twice_tells_no_one_twice_and_finishes_a_half_done_job(desk, chat):
    book_one(chat, date="aaj")
    chat.db.mark_absent("ayesha", TODAY)  # as if the server stopped before cancelling
    assert desk.post(ABSENT).json() == {"waiting": 1, "call": 0}
    assert desk.post(ABSENT).json() == {"waiting": 0, "call": 0}
    assert len(desk.post("/notices/take").json()) == 1


def test_absent_leaves_appointments_that_already_started(desk, chat):
    chat.db.book("whatsapp", PHONE, "bilal", TODAY, "11:30", "Seen already")
    assert desk.post(f"/staff/doctors/bilal/absent?day={TODAY}").json() == {"waiting": 0, "call": 0}
    assert desk.get("/staff/bookings").json()["bookings"][0]["status"] == "booked"


@pytest.mark.parametrize("doctor, day, code", [
    ("ayesha", "2026-12-17", 409), ("ayesha", "2026-12-15", 409),  # only today
    ("sana", TODAY, 409),                                         # doesn't work on Wednesdays
    ("nobody", TODAY, 404), ("ayesha", "", 422)])
def test_absent_is_refused_when_it_makes_no_sense(desk, chat, doctor, day, code):
    assert desk.post(f"/staff/doctors/{doctor}/absent?day={day}").status_code == code
    assert not chat.db.absent_doctors(TODAY) and not chat.db.absent_doctors("2026-12-17")


# --- chats that need a person ---

def test_help_page_shows_the_conversation_until_done(desk, chat):
    chat.send("I want to talk to a person", call("talk_to_person"), user=PHONE)
    request, = desk.get("/staff/help").json()
    assert request["reason"] == "patient_asked" and request["phone"] == "+" + PHONE
    assert [m["from"] for m in request["messages"]] == ["patient", "bot"]
    assert desk.post(f"/staff/help/{request['id']}/done").status_code == 200
    assert desk.get("/staff/help").json() == []
    assert desk.post(f"/staff/help/{request['id']}/done").status_code == 409
