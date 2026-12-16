from datetime import timedelta

from langchain_core.messages import ToolMessage

from app.receptionist import Receptionist
from app.tools import TOOLS
from tests.conftest import booking, call


def last_tool_result(chat):
    return [m for m in chat.state()["messages"] if isinstance(m, ToolMessage)][-1].content


# --- booking and confirmation ---

def test_nothing_is_booked_before_yes(chat):
    question = chat.send("Kal Dr Ayesha se 5 baje appointment chahiye, naam Ali", booking())
    assert "Thursday 17 December, 5:00 PM" in question and "Ali" in question
    assert chat.bookings() == []

    reply = chat.send("haan")  # no LLM call needed
    assert "Book ho gayi" in reply
    [saved] = chat.bookings()
    assert (saved["doctor_id"], saved["date"], saved["time"]) == ("ayesha", "2026-12-17", "17:00")


def test_no_means_nothing_is_booked(chat):
    chat.send("book", booking())
    chat.send("nahi", "Theek hai, book nahi ki.")
    assert chat.bookings() == []


def test_change_is_not_a_yes_and_asks_again(chat):
    chat.send("book", booking())
    question = chat.send("haan but 6 baje", booking(time="18:00"))
    assert "6:00 PM" in question and chat.bookings() == []
    chat.send("haan")
    assert [b["time"] for b in chat.bookings()] == ["18:00"]


def test_kal_does_not_move_if_yes_comes_after_midnight(chat):
    chat.now = chat.now.replace(hour=23, minute=55)
    chat.send("kal", booking())
    chat.now += timedelta(minutes=10)
    chat.send("haan")
    assert chat.bookings()[0]["date"] == "2026-12-17"


def test_late_yes_cannot_book_the_past(chat):
    chat.send("kal", booking())
    chat.now += timedelta(days=3)
    chat.send("haan", "Woh waqt guzar gaya.")
    assert "NOT done" in last_tool_result(chat)
    assert chat.db.taken_times("ayesha", "2026-12-17") == set()


def test_pause_survives_a_restart(chat):
    chat.send("book", booking())
    chat.restart()
    chat.send("haan")
    assert len(chat.bookings()) == 1


def test_slot_taken_during_the_pause(chat):
    chat.send("book", booking())
    chat.send("book", booking(name="Sara"), user="sara")
    chat.send("haan", user="sara")
    chat.send("haan", "5 baje wali slot abhi book ho gayi.")
    assert chat.bookings() == [] and len(chat.bookings("sara")) == 1
    assert "5:30 PM" in last_tool_result(chat)  # other times are offered


def test_past_date_is_refused_without_asking(chat):
    chat.send("book", booking(date="2026-12-10"), "Yeh date guzar chuki hai.")
    assert "past" in last_tool_result(chat) and chat.bookings() == []


# --- cancelling and identity ---

def test_cancel_own_booking_then_slot_is_free(chat):
    number = chat.db.book("whatsapp", "ali", "ayesha", "2026-12-17", "17:00", "Ali")
    chat.send("cancel my booking", call("cancel", booking_id=number))
    assert len(chat.bookings()) == 1  # still there until yes
    chat.send("yes")
    assert chat.bookings() == []
    chat.db.book("whatsapp", "sara", "ayesha", "2026-12-17", "17:00", "Sara")


def test_moving_a_booking_does_not_need_the_name_again(chat):
    """The LLM sees the name on the patient's own booking, and never a name from someone else's."""
    chat.send("book", booking(name="Rabia Noor"))
    chat.send("haan")
    chat.send("book", booking(time="18:00", name="Kamran Other"), user="sara")
    chat.send("haan", user="sara")
    chat.send("meri appointment kisi aur din kar dein", "Kis din aur kis waqt?")
    prompt = chat.llm.seen[-1][0].content
    assert "for Rabia Noor" in prompt
    assert "Kamran" not in prompt


def move(booking_id=1, date="monday", time="18:00"):
    return call("move", booking_id=booking_id, date=date, time=time)


def when(chat, user="ali"):
    return [(b["id"], b["date"], b["time"], b["patient_name"]) for b in chat.bookings(user)]


def test_moving_keeps_the_booking_and_frees_the_old_slot(chat):
    chat.send("book", booking(name="Rabia"))
    chat.send("haan")
    question = chat.send("move it to Monday at 6 pm please", move())
    assert "Old time: Thursday 17 December, 5:00 PM. New time: Monday 21 December, 6:00 PM" in question
    assert when(chat) == [(1, "2026-12-17", "17:00", "Rabia")]  # nothing changes before the yes
    assert "Moved" in chat.send("yes")
    assert when(chat) == [(1, "2026-12-21", "18:00", "Rabia")]
    assert "17:00" not in chat.db.taken_times("ayesha", "2026-12-17")


def test_no_means_nothing_is_moved(chat):
    chat.send("book", booking())
    chat.send("haan")
    chat.send("move it to Monday", move())
    chat.send("nahi", "Theek hai.")
    assert when(chat) == [(1, "2026-12-17", "17:00", "Ali")]


def test_old_slot_is_kept_if_the_new_one_is_taken_during_the_pause(chat):
    chat.send("book", booking())
    chat.send("haan")
    chat.send("move it to Monday", move())
    chat.db.book("whatsapp", "sara", "ayesha", "2026-12-21", "18:00", "Sara")
    chat.send("haan", "Woh waqt abhi kisi aur ne le liya.")
    assert when(chat) == [(1, "2026-12-17", "17:00", "Ali")]


def test_cannot_move_someone_elses_booking(chat):
    chat.send("book", booking())
    chat.send("haan")
    chat.send("move booking 1", move(), "You have no such booking.", user="sara")
    assert not chat.db.move("whatsapp", "sara", 1, "2026-12-21", "18:00")
    assert when(chat) == [(1, "2026-12-17", "17:00", "Ali")]


def test_cannot_cancel_someone_elses_booking(chat):
    number = chat.db.book("whatsapp", "sara", "ayesha", "2026-12-17", "17:00", "Sara")
    chat.send(f"cancel #{number}", call("cancel", booking_id=number), "I can't find that booking.")
    assert not chat.db.cancel("whatsapp", "ali", number)  # the database refuses too
    assert len(chat.bookings("sara")) == 1


def test_same_user_id_on_two_channels_is_two_patients(chat):
    number = chat.db.book("whatsapp", "123", "ayesha", "2026-12-17", "17:00", "Ali")
    assert chat.bookings("123", "cli") == []
    chat.send("cancel", call("cancel", booking_id=number), "Not found.", user="123", channel="cli")
    assert len(chat.bookings("123", "whatsapp")) == 1


def test_identity_is_not_something_the_llm_can_set():
    for tool in TOOLS:
        assert not {"user_id", "channel"} & set(tool.model_fields)


# --- emergencies ---

def test_emergency_never_reaches_the_llm(chat):
    assert "1122" in chat.send("mujhe seene mein dard hai")


def test_emergency_during_the_pause(chat):
    chat.send("book", booking())
    assert "1122" in chat.send("chest pain")
    assert chat.bookings() == []
    assert chat.send("yes", "How can I help?") == "How can I help?"  # the old booking is no longer waiting
    assert chat.bookings() == []


# --- being unsure, and asking for a person ---

def test_missing_detail_is_not_unsure(chat):
    chat.send("appointment chahiye", "Kis doctor se?")
    chat.send("Dr Ayesha", "Kis din?")
    assert chat.state()["unsure_count"] == 0
    assert chat.db.open_request("whatsapp", "ali") is None


def test_unsure_twice_in_a_row_flags_the_chat(chat):
    chat.send("asdf", call("not_sure"))
    assert chat.state()["unsure_count"] == 1
    assert chat.db.open_request("whatsapp", "ali") is None
    assert "staff" in chat.send("qwer", call("not_sure"))
    assert chat.db.open_request("whatsapp", "ali")["reason"] == "unsure_twice"
    assert chat.state()["needs_human"] and chat.state()["unsure_count"] == 0


def test_medical_question_gets_a_clear_refusal(chat):
    reply = chat.send("Which medicine should I take?", call("not_sure", reason="medical_advice"))
    assert "can't give medical advice" in reply
    assert chat.state()["unsure_count"] == 1  # outside its job, so it still counts


def test_asking_about_other_patients_gets_a_clear_refusal(chat):
    chat.db.book("whatsapp", "sara", "ayesha", "2026-12-17", "17:00", "Sara")
    reply = chat.send("Who else has a booking?", call("not_sure", reason="other_patients"))
    assert "can't share other patients' information" in reply
    assert "Sara" not in str(chat.llm.seen)  # the LLM is never given other patients' details


def test_understood_message_resets_the_count(chat):
    chat.send("asdf", call("not_sure"))
    chat.send("hello", "Hi!")
    chat.send("qwer", call("not_sure"))
    assert chat.state()["unsure_count"] == 1
    assert chat.db.open_request("whatsapp", "ali") is None


def test_a_lookup_before_not_sure_does_not_reset_the_count(chat):
    chat.send("asdf", call("not_sure"))
    chat.send("qwer", call("clinic_faq", question="qwer"), call("not_sure"))
    assert chat.db.open_request("whatsapp", "ali") is not None


def test_asking_for_a_person_hands_over_at_once(chat):
    assert "staff" in chat.send("I want to talk to a person", call("talk_to_person"))
    assert chat.db.open_request("whatsapp", "ali")["reason"] == "patient_asked"


def test_bot_still_answers_after_handover(chat):
    chat.send("person please", call("talk_to_person"))
    assert chat.send("hello", "Hi!") == "Hi!"


# --- limits and failures ---

def test_tool_limit(chat):
    lookups = [call("clinic_faq", question="?") for _ in range(6)]
    assert "problem" in chat.send("What is the fee?", *lookups)  # the sixth is refused
    assert sum(isinstance(m, ToolMessage) for m in chat.state()["messages"]) == 5


def test_time_limit(chat, monkeypatch):
    monkeypatch.setattr("app.receptionist.TIME_LIMIT_SECONDS", -1)
    assert "problem" in chat.send("hello")


def test_llm_failure_gives_a_polite_reply_and_chat_continues(chat):
    assert "problem" in chat.send("hello", RuntimeError("rate limit"))
    assert chat.send("hello", "Hi!") == "Hi!"


def test_messy_reply_is_asked_for_once_more(chat):
    assert chat.send("hello", "Naam?Aap ka naam?", "Aap ka naam?") == "Aap ka naam?"
    assert chat.send("hello", "Naam?Aap ka naam?", RuntimeError("limit")) == "Naam?Aap ka naam?"


def test_bad_tool_arguments_do_not_crash(chat):
    assert chat.send("book", call("book", doctor="Ayesha"), "Which day?") == "Which day?"


def test_crash_still_gives_a_reply(chat, monkeypatch):
    monkeypatch.setattr(Receptionist, "_run", lambda *args: 1 / 0)
    assert "problem" in chat.send("hello")
    assert "1122" in chat.send("chest pain")


def test_same_message_twice_is_ignored(chat):
    chat.send("book", booking())
    chat.send("haan", message_id="same")
    assert chat.send("haan", message_id="same") is None
    assert len(chat.bookings()) == 1


def test_slots_leave_out_taken_times(chat):
    chat.db.book("whatsapp", "sara", "ayesha", "2026-12-17", "17:00", "Sara")
    chat.send("kal slots?", call("check_slots", doctor="Dr Ayesha", date="kal"), "5:30 free hai")
    assert "5:30 PM" in last_tool_result(chat) and "5:00 PM" not in last_tool_result(chat)
