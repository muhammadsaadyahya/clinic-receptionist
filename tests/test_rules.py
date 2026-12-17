from datetime import datetime
from threading import Barrier, Thread

import pytest

from app.db import Database, SlotTaken
from app.rules import KARACHI, RuleError, check_bookable, find_doctor, resolve_date
from app.text import detect_language, is_emergency, is_messy, is_yes

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=KARACHI)  # Wednesday


@pytest.mark.parametrize("word, expected", [
    ("aaj", "2026-12-16"), ("kal", "2026-12-17"), ("کل", "2026-12-17"), ("parson", "2026-12-18"),
    ("Friday", "2026-12-18"), ("جمعہ", "2026-12-18"), ("جمعے", "2026-12-18"), ("jumme", "2026-12-18"), ("Wednesday", "2026-12-16"), ("2026-12-21", "2026-12-21")])
def test_day_words(word, expected):
    assert resolve_date(word, NOW).isoformat() == expected


def test_unclear_date_is_refused():
    with pytest.raises(RuleError):
        resolve_date("sometime soon", NOW)


@pytest.mark.parametrize("doctor, day, time, reason", [
    ("Ayesha", "2026-12-15", "17:00", "in the past"),
    ("Bilal", "2026-12-16", "11:00", "cannot be booked"),   # earlier today
    ("Ayesha", "2026-12-20", "17:00", "not available"),     # Sunday
    ("Ayesha", "2026-12-25", "17:00", "closed"),
    ("Ayesha", "2026-12-17", "21:00", "cannot be booked"),  # closing time
    ("Ayesha", "2026-12-17", "17:10", "cannot be booked"),  # between slots
    ("Ayesha", "2027-12-17", "17:00", "days ahead")])
def test_times_that_cannot_be_booked(doctor, day, time, reason):
    with pytest.raises(RuleError, match=reason):
        check_bookable(find_doctor(doctor), resolve_date(day, NOW), time, NOW)


def test_two_people_book_the_same_slot_at_the_same_moment(tmp_path):
    db = Database(tmp_path / "clinic.db")
    for hour in range(10, 20):
        barrier, results = Barrier(2), []

        def attempt(user):
            barrier.wait()
            try:
                db.book("whatsapp", user, "ayesha", "2026-12-17", f"{hour}:00", user)
                results.append("booked")
            except SlotTaken:
                results.append("taken")

        threads = [Thread(target=attempt, args=(u,)) for u in ("ali", "sara")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert sorted(results) == ["booked", "taken"]


@pytest.mark.parametrize("text", [
    "I have chest pain", "my chest hurts", "pain in my chest", "I can't breathe", "I can’t breathe",
    "heavy bleeding", "she is bleeding a lot", "mujhe seene mein dard hai", "seenay me bohat dard",
    "saans nahi aa rahi", "saans lene mein mushkil", "bohat khoon beh raha hai", "khoon nahi ruk raha",
    "سینے میں درد ہے", "سانس نہیں آ رہی", "بہت خون بہہ رہا ہے",
    "میں چیست پین ہے۔", "چیسٹ میں درد ہے", "ہارٹ اٹیک", "بہت بلیڈنگ ہے",
    "abbu ko saans lene mein bohat takleef ho rahi hai", "saans lene me kaafi zyada mushkil hai",
    "saans lene mein dikkat ho rahi hai", "seene mein bohat zyada shadeed dard hai",
    "سانس لینے میں بہت تکلیف ہو رہی ہے", "امی کو سانس لینے میں بہت زیادہ دشواری ہے", "سینے میں بہت زیادہ شدید درد ہے",
    "she has trouble with breathing", "very difficult to breathe", "he is struggling to breathe", "my chest is really hurting",
    "he has a lot of trouble breathing", "ammi behosh ho gayi hain", "khoon bohat zyada beh raha hai",
    "severe pain in my chest", "my chest hurts a lot",
    "Mera sena maa dard haa", "seena bohat dukh raha hai", "sina mein takleef hai", "ammi ke seene ma bohat zyada jalan hai",
    "seenay mai dard"])
def test_emergency_words(text):
    assert is_emergency(text)


@pytest.mark.parametrize("text", [
    "kal appointment chahiye", "what is the fee?", "blood test hota hai?", "sar mein dard hai", "فیس کتنی ہے",
    "chest specialist ka time chahiye", "saans ke doctor ka time chahiye", "appointment lene mein bohat mushkil hai",
    "اپائنٹمنٹ لینے میں بہت مشکل ہے", "چیسٹ سپیشلسٹ کا ٹائم چاہیے",
    "Dr Sana Malik se appointment chahiye", "Dr Sana ki fees kitni hai", "Sana Malik ke paas kal 4 baje", "takleef ke liye maazrat, kal aa jaunga"])
def test_normal_messages_are_not_emergencies(text):
    assert not is_emergency(text)


@pytest.mark.parametrize("text", ["Yes!", "haan", "Ji haan.", "theek hai", "ہاں", "جی", "یس", "ہاں پلیز"])
def test_yes(text):
    assert is_yes(text)


@pytest.mark.parametrize("text", ["haan but 6 baje", "no", "nahi", "yes, at 7", "", "نہیں", "Ha!", "G.", "حق"])
def test_not_a_clear_yes(text):
    assert not is_yes(text)


def test_messy_replies():
    assert is_messy("Aap ka naam kya hai?Aap kis doctor")
    assert is_messy("3:00 PM. कृपया बताइए।")
    assert not is_messy("Dr.Ayesha ki fees 2000 hai. Aap ka naam? 5:30 PM theek hai?")
    assert not is_messy("آپ کو کس ڈاکٹر کی اپائنٹمنٹ چاہیے؟ کس دن؟")


def test_language():
    assert detect_language("What is the fee?") == "en"
    assert detect_language("fees kitni hai") == "roman"
    assert detect_language("appointment chahiye") == "roman"
    assert detect_language("I want to cancel my appointment", previous="roman") == "en"
    assert detect_language("فیس کتنی ہے") == "ur"
    assert detect_language("5", previous="roman") == "roman"
