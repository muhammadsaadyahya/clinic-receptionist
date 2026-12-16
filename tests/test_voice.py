import logging

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.receptionist import DAILY_REPLIES
from app.voice import MAX_BYTES, Transcriber, voice_seconds
from tests.conftest import booking

SECRET = "test-secret-" + "x" * 32


def voice_note(seconds=3, extra=b""):
    """A file with the same start and end as a real voice note, but no real sound."""
    end = b"OggS\x00\x04" + int(seconds * 48_000).to_bytes(8, "little") + b"\x00" * 13
    return b"OggS\x00\x02" + b"\x00" * 21 + b"OpusHead" + b"\x00" * 11 + extra + end


class FakeWhisper:
    """Each answer is (Urdu version, English version). A version is (text, score), or an error."""
    def __init__(self, *answers):
        self.answers = {"ur": [a[0] for a in answers], "en": [a[1] for a in answers]}
        self.calls = []

    def __call__(self, audio, language):
        self.calls.append(language)
        self.audio = audio
        answer = self.answers[language].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


NONSENSE = ("bla bla bla bla", -0.9)


def urdu(text):
    return (text, -0.2), NONSENSE


def english(text):
    return NONSENSE, (text, -0.2)


def use(chat, whisper, has_speech=lambda audio: True):
    chat.bot.transcriber = Transcriber(chat.db, whisper, has_speech)


def say(chat, audio, *script, message_id):
    chat.llm.script = list(script)
    return chat.bot.handle("whatsapp", "ali", message_id, None, audio)


def test_length_is_read_from_the_file():
    assert voice_seconds(voice_note(12)) == 12
    assert voice_seconds(b"ID3 some mp3 file") is None


# Most texts and scores below are what Whisper really returned for test recordings.

def ask_to_book(chat, *next_answer):
    """Reach the "Book kar doon?" question by voice, with the next voice note's answer ready."""
    use(chat, FakeWhisper(urdu("کل ڈاکٹر عائشہ سے پانچ بجے، نام علی"), *next_answer))
    return say(chat, voice_note(5), booking(), message_id="v1")


def test_urdu_voice_gets_roman_urdu(chat):
    question = ask_to_book(chat, (("ہاں", -0.43), ("Huh.", -0.59)))
    assert "Book kar doon?" in question and chat.bookings() == []
    assert "Book ho gayi" in say(chat, voice_note(1), message_id="v2")
    assert len(chat.bookings()) == 1


def test_english_voice_gets_english(chat):
    use(chat, FakeWhisper(english("Dr. Ayesha tomorrow at 5, name Ali"), (("کیا آپ نے ملتا ہے", -1.2), ("Yes.", -0.45))))
    assert "Reply yes to confirm" in say(chat, voice_note(5), booking(), message_id="v1")
    assert "Booked" in say(chat, voice_note(1), message_id="v2")


def test_typed_urdu_script_still_gets_urdu_script(chat):
    chat.send("فیس کتنی ہے", "2000")
    assert chat.state()["language"] == "ur"


def test_close_scores_keep_the_language_of_the_chat(chat):
    chat.send("What is the fee?", "2000 rupees")
    use(chat, FakeWhisper((("ہاں پلیز", -0.47), ("Yes please", -0.49))))
    say(chat, voice_note(), "Which doctor?", message_id="v1")
    assert chat.state()["language"] == "en"


@pytest.mark.parametrize("answer", [
    (("حق", -0.5), ("Ha!", -0.7)), (("گ", -0.6), ("G.", -0.4))])
def test_unclear_voice_reply_keeps_the_booking_waiting(chat, answer):
    question = ask_to_book(chat, answer, urdu("جی"))
    assert question in say(chat, voice_note(1), message_id="v2")  # asked again, without the LLM
    assert chat.bookings() == []
    say(chat, voice_note(2), message_id="v3")
    assert len(chat.bookings()) == 1


@pytest.mark.parametrize("answer", [
    (("نا", -0.41), ("No.", -0.44)), urdu("نہیں"), english("No."),
    (("ہاں", -0.4), ("No.", -0.6))])  # the versions disagree, so don't book
def test_a_no_in_either_language_stops_the_booking(chat, answer):
    ask_to_book(chat, answer)
    say(chat, voice_note(1), "Theek hai.", message_id="v2")
    assert chat.bookings() == [] and chat.state()["pending_action"] is None


@pytest.mark.parametrize("text", ["haan but 6 baje", "6 baje", "kal"])
def test_a_new_detail_by_voice_goes_to_the_llm(chat, text):
    ask_to_book(chat, urdu(text))
    assert say(chat, voice_note(1), "Theek hai.", message_id="v2") == "Theek hai."
    assert chat.bookings() == []


@pytest.mark.parametrize("answer", [
    (("میں چیست پین ہے۔", -0.65), ("I have chest pain.", -0.40)),
    (("میں چیست پین ہے۔", -0.40), ("bla", -0.9)),
    (("bla", -0.3), ("I have chest pain.", -1.5)),          # only in the less likely version
    (RuntimeError("limit"), ("I have chest pain.", -0.4))])
def test_emergency_in_either_version(chat, answer):
    use(chat, FakeWhisper(answer))
    assert "1122" in say(chat, voice_note(), message_id="v1")


def test_emergency_by_voice_while_waiting_for_a_yes(chat):
    ask_to_book(chat, (("ہاں", -0.2), ("chest pain", -0.9)))
    assert "1122" in say(chat, voice_note(1), message_id="v2")
    assert chat.bookings() == []


@pytest.mark.parametrize("answer", [
    (RuntimeError("limit"), RuntimeError("limit")),
    (RuntimeError("limit"), ("Yes.", -0.4)),                # one version is not enough to judge
    (("", -9.0), (" .", -0.3)),
    (("کچھ", -1.4), ("The clinic is open to the public.", -1.57))])  # invented from fan noise
def test_patient_is_asked_to_type_when_whisper_fails(chat, answer):
    use(chat, FakeWhisper(answer))
    assert "likh" in say(chat, voice_note(), message_id="v1")


def test_failed_transcription_is_not_saved(chat):
    use(chat, FakeWhisper((RuntimeError(), RuntimeError()), urdu("salam")))
    say(chat, voice_note(), message_id="v1")
    assert say(chat, voice_note(), "Hi!", message_id="v2") == "Hi!"


def test_whisper_gets_the_audio_without_silence(chat):
    whisper = FakeWhisper(urdu("salam"))
    chat.bot.transcriber = Transcriber(chat.db, whisper, lambda audio: True, lambda audio: b"shorter")
    say(chat, voice_note(), "Hi!", message_id="v1")
    assert whisper.audio == b"shorter"


def test_original_audio_is_used_when_cutting_fails(chat, caplog):
    def broken(audio):
        raise RuntimeError("private detail")
    whisper = FakeWhisper(urdu("salam"))
    chat.bot.transcriber = Transcriber(chat.db, whisper, lambda audio: True, broken)
    assert say(chat, voice_note(), "Hi!", message_id="v1") == "Hi!"
    assert whisper.audio == voice_note()
    assert "Silence cut failed (RuntimeError)" in caplog.text and "private detail" not in caplog.text


def test_no_speech_skips_whisper(chat):
    whisper = FakeWhisper()
    use(chat, whisper, has_speech=lambda audio: False)
    assert "sunai nahi di" in say(chat, voice_note(), message_id="v1")
    assert whisper.calls == []


def test_broken_vad_is_logged_and_does_not_block_the_patient(chat, caplog):
    def broken(audio):
        raise RuntimeError("private detail")
    use(chat, FakeWhisper(urdu("salam"), urdu("salam")), has_speech=broken)
    assert say(chat, voice_note(3), "Hi!", message_id="v1") == "Hi!"
    assert say(chat, voice_note(4), "Hi!", message_id="v2") == "Hi!"
    assert "VAD FAILED (RuntimeError)" in caplog.text and "Failures in a row: 2" in caplog.text
    assert "private detail" not in caplog.text


def test_same_audio_is_transcribed_only_once(chat):
    whisper = FakeWhisper(urdu("salam"))
    use(chat, whisper)
    say(chat, voice_note(), "Hi!", message_id="v1")
    say(chat, voice_note(), "Hi!", message_id="v2")
    assert len(whisper.calls) == 2  # Urdu and English


def test_saved_transcripts_are_deleted_after_a_day(chat):
    chat.db.save_transcript("abc", "private words")
    with chat.db._connect() as con:
        con.execute("UPDATE transcripts SET created_at = datetime('now', '-25 hours')")
    assert chat.db.saved_transcript("abc") is None
    with chat.db._connect() as con:
        assert con.execute("SELECT count(*) FROM transcripts").fetchone()[0] == 0


@pytest.mark.parametrize("audio", [voice_note(61), voice_note(5, extra=b"x" * MAX_BYTES)])
def test_long_voice_note_is_refused_without_paying(chat, audio):
    whisper = FakeWhisper()
    use(chat, whisper)
    assert "60" in say(chat, audio, message_id="v1")
    assert whisper.calls == []


def test_voice_over_the_daily_limit_is_not_transcribed(chat, monkeypatch):
    monkeypatch.setitem(DAILY_REPLIES, "whatsapp", 0)
    whisper = FakeWhisper()
    use(chat, whisper)
    assert "limit" in say(chat, voice_note(), message_id="v1")
    assert whisper.calls == []


# --- the web address for voice ---

def post(web, secret=SECRET, audio=None):
    return web.post("/voice", headers={"X-API-Secret": secret},
                    data={"channel": "whatsapp", "user_id": "ali", "message_id": "v1"},
                    files={"audio": ("voice.ogg", audio or voice_note(), "audio/ogg")})


def test_voice_endpoint(chat, caplog):
    caplog.set_level(logging.DEBUG)
    use(chat, FakeWhisper(urdu("seene mein dard zzprivate")))
    web = TestClient(create_app(chat.bot, SECRET))
    assert post(web, secret="wrong").status_code == 401
    assert "1122" in post(web).json()["reply"]
    assert post(web).json() == {"reply": None}  # delivered twice
    assert "zzprivate" not in caplog.text
