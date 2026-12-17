"""Emergencies and failures that go to staff, and the list of chats."""
import logging
import sqlite3
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.staff import copy_old_chats
from tests.conftest import booking, call
from tests.test_staff import PASSWORD, PHONE, SECRET, book_one
from tests.test_voice import FakeWhisper, say, urdu, use, voice_note

OTHER = "920000000002"


@pytest.fixture
def desk(chat):
    web = TestClient(create_app(chat.bot, SECRET, PASSWORD), headers={"X-API-Secret": SECRET})
    web.headers["X-Staff-Session"] = web.post("/staff/login", json={"password": PASSWORD}).json()["session"]
    return web


def waiting(desk):
    return [(r["reason"], r["phone"]) for r in desk.get("/staff/help").json()]


# --- emergencies ---

def test_emergency_is_answered_and_put_on_top_once(desk, chat):
    chat.send("I want a person", call("talk_to_person"), user="920000000009")
    chat.send("chest pain", user=PHONE)
    chat.send("chest pain", user=OTHER)
    assert [p for _, p in waiting(desk)] == ["+" + OTHER, "+" + PHONE, "+920000000009"]
    for _ in range(5):
        assert "1122" in chat.send("mujhe seene mein dard hai", user=PHONE)
    assert waiting(desk) == [("emergency", "+" + PHONE), ("emergency", "+" + OTHER), ("patient_asked", "+920000000009")]


def test_emergency_in_a_voice_note_reaches_staff(desk, chat):
    use(chat, FakeWhisper(urdu("سینے میں درد ہے")))
    assert "1122" in say(chat, voice_note(), message_id="v1")
    assert chat.db.open_requests()[0]["reason"] == "emergency"


def test_a_waiting_chat_becomes_an_emergency_and_stays_one(desk, chat):
    chat.send("I want a person", call("talk_to_person"), user=PHONE)
    chat.send("chest pain", user=PHONE)
    chat.send("I want a person", call("talk_to_person"), user=PHONE)
    assert waiting(desk) == [("emergency", "+" + PHONE)]


def test_done_removes_it_and_asking_again_brings_it_back(desk, chat):
    chat.send("chest pain", user=PHONE)
    number = desk.get("/staff/help").json()[0]["id"]
    desk.post(f"/staff/help/{number}/done")
    assert waiting(desk) == []
    chat.send("I want a person", call("talk_to_person"), user=PHONE)
    assert waiting(desk) == [("patient_asked", "+" + PHONE)]


@pytest.mark.parametrize("broken", ["flag_emergency", "note_chat", "first_time_seen", "count_reply"])
def test_1122_reply_survives_a_failed_save(chat, caplog, monkeypatch, broken):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error near zzpain")
    monkeypatch.setattr(chat.db, broken, fail)
    caplog.set_level(logging.DEBUG)
    assert "1122" in chat.send("zzpain chest pain", user=PHONE)
    assert "OperationalError" in caplog.text
    assert "zzpain" not in caplog.text and PHONE not in caplog.text


def test_1122_reply_survives_a_database_that_is_gone(chat, monkeypatch):
    monkeypatch.setattr(chat.db, "path", "no/such/folder/clinic.db")
    assert "1122" in chat.send("chest pain", user=PHONE)


def test_emergency_save_fails_but_the_chat_is_still_listed(desk, chat, monkeypatch):
    monkeypatch.setattr(chat.db, "flag_emergency", lambda *a: 1 / 0)
    assert "1122" in chat.send("chest pain", user=PHONE)
    assert desk.get("/staff/chats").json()["counts"]["all"] == 1


def test_symptoms_are_not_in_our_tables(chat):
    chat.send("chest pain zzbukhar", user=PHONE)
    with chat.db._connect() as con:
        assert "zzbukhar" not in "\n".join(con.iterdump())


def test_emergency_does_not_change_the_prompt(chat):
    """The evals were run with this prompt. An emergency must not add to it."""
    chat.send("chest pain", user=PHONE)
    chat.send("hello", "Hi!", user=PHONE)
    assert "Staff have already" not in chat.llm.seen[-1][0].content


# --- the bot failed twice in a row ---

ERROR = RuntimeError("Groq is down")
UNSURE = call("not_sure", reason="other")


@pytest.mark.parametrize("first, second", [(ERROR, ERROR), (ERROR, UNSURE), (UNSURE, ERROR)])
def test_two_failures_in_a_row_ask_staff(desk, chat, first, second):
    chat.send("hello", first, user=PHONE)
    assert waiting(desk) == []
    assert "staff" in chat.send("hello", second, user=PHONE)
    assert waiting(desk) == [("failed_twice", "+" + PHONE)]


def test_a_good_reply_resets_the_count(desk, chat):
    for _ in range(3):
        chat.send("hello", ERROR, user=PHONE)
        chat.send("hello", "Hi!", user=PHONE)
    assert waiting(desk) == []
    chat.send("hello", ERROR, user=PHONE)
    chat.send("hello", ERROR, user=PHONE)
    assert len(waiting(desk)) == 1


def test_failures_of_two_patients_are_not_added_up(desk, chat):
    chat.send("hello", ERROR, user=PHONE)
    chat.send("hello", ERROR, user=OTHER)
    assert waiting(desk) == []


def test_after_asking_staff_the_count_starts_again(desk, chat):
    chat.send("hello", ERROR, user=PHONE)
    chat.send("hello", ERROR, user=PHONE)
    desk.post(f"/staff/help/{desk.get('/staff/help').json()[0]['id']}/done")
    chat.send("hello", ERROR, user=PHONE)
    assert waiting(desk) == []


# --- the list of chats ---

def listed(desk, **query):
    return [(c["name"], c["status"]) for c in desk.get("/staff/chats", params=query).json()["chats"]]


def test_every_chat_page_needs_a_login(desk):
    del desk.headers["X-Staff-Session"]
    assert desk.get("/staff/chats").status_code == 401 and desk.get("/staff/chats/1").status_code == 401


def test_status_and_filters(desk, chat):
    book_one(chat, name="Ali")                                           # booked
    chat.send("hello", "Hi!", user="920000000001")                       # never booked
    for user, name in (("920000000002", "Sara"), ("920000000003", "Omar"), ("920000000004", "Hina")):
        chat.send("hello", "Hi!", user=user)
    number = chat.db.book("whatsapp", "920000000002", "ayesha", "2026-12-18", "17:00", "Sara")
    chat.db.cancel("whatsapp", "920000000002", number)                   # cancelled
    chat.db.book("whatsapp", "920000000003", "ayesha", "2026-12-14", "17:00", "Omar")  # already over
    kept = chat.db.book("whatsapp", "920000000004", "ayesha", "2026-12-19", "17:00", "Hina")
    gone = chat.db.book("whatsapp", "920000000004", "ayesha", "2026-12-19", "17:30", "Baby Hina")
    chat.db.cancel("whatsapp", "920000000004", gone)                     # one cancelled, one still coming: booked
    assert listed(desk) == [("Hina", "booked"), ("Omar", "past"), ("Sara", "cancelled"), (None, "none"), ("Ali", "booked")]
    assert listed(desk, show="booked") == [("Hina", "booked"), ("Ali", "booked")]
    assert listed(desk, show="cancelled") == [("Sara", "cancelled")]
    assert desk.get("/staff/chats").json()["counts"] == {"all": 5, "booked": 2, "cancelled": 1}
    assert desk.get("/staff/chats?show=everyone").status_code == 422
    opened = [desk.get(f"/staff/chats/{c['id']}").json() for c in desk.get("/staff/chats").json()["chats"]]
    assert opened[0]["booking"]["id"] == kept and opened[3]["booking"] is None


def test_needs_help_shows_the_name_if_there_is_one(desk, chat):
    book_one(chat, name="Ali")
    chat.send("chest pain", user=PHONE)
    chat.send("chest pain", user=OTHER)
    assert [r["name"] for r in desk.get("/staff/help").json()] == [None, "Ali"]


def test_a_new_message_moves_a_chat_to_the_top(desk, chat):
    book_one(chat, name="Ali")
    chat.send("hello", "Hi!", user=OTHER)
    chat.send("hello", "Hi!", user=PHONE)
    assert listed(desk)[0][0] == "Ali"


def test_the_list_has_no_message_text_and_no_numbers(desk, chat):
    chat.send("zzbukhar hai", "Kis din?", user=PHONE)
    answer = desk.get("/staff/chats")
    assert set(answer.json()["chats"][0]) == {"id", "name", "status", "last"}
    assert "zzbukhar" not in answer.text and "Kis din" not in answer.text and PHONE not in answer.text


def test_twenty_chats_at_a_time(desk, chat):
    for i in range(45):
        chat.db.note_chat("whatsapp", f"9200000001{i:02}", failed=False)
    pages = [desk.get(f"/staff/chats?page={n}").json() for n in (1, 2, 3)]
    assert [(len(p["chats"]), p["more"]) for p in pages] == [(20, True), (20, True), (5, False)]
    assert len({c["id"] for p in pages for c in p["chats"]}) == 45
    assert desk.get("/staff/chats?page=0").status_code == 422


def test_opening_a_chat(desk, chat):
    book_one(chat, name="Ali")
    answer = desk.get("/staff/chats/1").json()
    assert (answer["name"], answer["phone"], answer["status"]) == ("Ali", "+" + PHONE, "booked")
    assert answer["booking"] == {"id": 1, "date": "2026-12-17", "time": "17:00", "doctor_id": "ayesha", "doctor": "Dr Ayesha Khan"}
    assert answer["messages"][0] == {"from": "patient", "text": "book"}
    assert desk.get("/staff/chats/99").status_code == 404


def test_only_whatsapp_chats_are_shown(desk, chat):
    chat.send("chest pain", user="demo", channel="cli")
    assert desk.get("/staff/chats").json()["counts"]["all"] == 0 and waiting(desk) == []
    assert desk.get("/staff/chats/1").status_code == 404


def test_old_chats_are_listed_once(desk, chat):
    chat.send("hello", "Hi!", user=PHONE)
    with chat.db._connect() as con:
        con.execute("DELETE FROM chats")  # as before this table existed
    copy_old_chats(chat.bot, [f"whatsapp:{PHONE}"])
    before = desk.get("/staff/chats").json()
    copy_old_chats(chat.bot, [f"whatsapp:{PHONE}"])
    assert before["counts"]["all"] == 1 and desk.get("/staff/chats").json() == before
