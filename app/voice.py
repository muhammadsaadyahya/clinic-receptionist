"""Turns a voice note into text. The audio stays in memory only and is never written to disk."""
import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.text import is_emergency
from app.vad import cut_silence, has_speech

log = logging.getLogger(__name__)
MAX_SECONDS = 60
MAX_BYTES = 1_000_000  # far more than 60 seconds of a WhatsApp voice note
MIN_SCORE = -1.0    # Whisper's confidence: 0 is best. Correct results were -0.2 to -0.6, nonsense -1.2 and below
CLOSE_SCORES = 0.1  # with a smaller gap we can't tell which language it was

# Without a hint, Whisper heard "appointment" as "vitamin". No doctors' names here: it invented them from silence.
HINTS = {"ur": "مریض کلینک میں اپائنٹمنٹ بک یا کینسل کروانا چاہتا ہے۔",
         "en": "A patient is messaging a clinic to book or cancel an appointment."}


class VoiceProblem(Exception):
    """key is the name of the fixed message to send the patient."""
    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def voice_seconds(audio: bytes) -> float | None:
    """Length of an Ogg Opus file, the format of WhatsApp and Telegram voice notes. None for other files.

    The last "page" of the file holds the total number of samples, and Opus always counts 48,000 a second.
    So we know the length before paying for transcription.
    """
    if not audio.startswith(b"OggS") or b"OpusHead" not in audio[:200]:
        return None
    last_page = audio.rfind(b"OggS")
    return int.from_bytes(audio[last_page + 6:last_page + 14], "little") / 48_000


@dataclass
class Heard:
    text: str       # the version Whisper was more sure about
    other: str      # the version in the other language
    language: str   # how to reply: "roman" for Urdu, or "en"
    close: bool     # both versions were about equally likely


class Transcriber:
    def __init__(self, db, whisper, has_speech=has_speech, cut_silence=cut_silence):
        """whisper: a function (audio, language) -> (text, score)."""
        self.db, self.whisper = db, whisper
        self.has_speech, self.cut_silence = has_speech, cut_silence
        self.vad_failures = 0  # in a row

    def listen(self, audio: bytes) -> Heard:
        seconds = voice_seconds(audio)
        if seconds is None:
            raise VoiceProblem("voice_failed")
        if seconds > MAX_SECONDS or len(audio) > MAX_BYTES:
            raise VoiceProblem("voice_too_long")

        fingerprint = hashlib.sha256(audio).hexdigest()
        saved = self.db.saved_transcript(fingerprint)
        if saved:
            return choose(json.loads(saved))
        if not self._someone_speaks(audio):
            raise VoiceProblem("no_speech")  # Whisper would invent words
        audio = self._without_silence(audio)
        # Whisper guesses the language badly on short clips, so we try both and compare.
        with ThreadPoolExecutor(2) as pool:
            results = dict(zip(("ur", "en"), pool.map(lambda language: self._try(audio, language), ("ur", "en"))))
        heard = choose(results)
        self.db.save_transcript(fingerprint, json.dumps(results))
        return heard

    def _try(self, audio: bytes, language: str) -> tuple[str, float] | None:
        try:
            text, score = self.whisper(audio, language)
            return text.strip(), score
        except Exception as error:  # limit reached, model down, timeout
            log.warning("Transcription failed: %s", type(error).__name__)
            return None

    def _someone_speaks(self, audio: bytes) -> bool:
        try:
            answer = self.has_speech(audio)
        except Exception as error:  # a broken check must not block patients
            self.vad_failures += 1
            log.error("VAD FAILED (%s), audio sent straight to Whisper. Failures in a row: %s",
                      type(error).__name__, self.vad_failures)
            return True
        self.vad_failures = 0
        return answer

    def _without_silence(self, audio: bytes) -> bytes:
        """Whisper can invent words in long silences."""
        try:
            return self.cut_silence(audio)
        except Exception as error:
            log.warning("Silence cut failed (%s), using the original audio", type(error).__name__)
            return audio


def choose(results: dict) -> Heard:
    """Pick the version Whisper was more sure about. results: {"ur": (text, score) or None, "en": ...}"""
    reply_in = {"ur": "roman", "en": "en"}
    for language, result in results.items():  # an emergency in either version wins, however unsure
        if result and is_emergency(result[0]):
            return Heard(result[0], "", reply_in[language], close=False)
    if None in results.values():  # with only one version we can't tell if it's the right language
        raise VoiceProblem("voice_failed")
    best, other = sorted(results, key=lambda language: results[language][1], reverse=True)
    (text, score), (other_text, other_score) = results[best], results[other]
    if score < MIN_SCORE or not any(c.isalpha() for c in text):
        raise VoiceProblem("voice_failed")
    return Heard(text, other_text, reply_in[best], close=score - other_score < CLOSE_SCORES)


def groq_whisper(model: str = "whisper-large-v3", hints: dict = HINTS):
    """The smaller "turbo" model is not used as a backup: it got real recordings badly wrong."""
    from groq import Groq
    # Groq often refuses a second request sent straight away. The client then waits as long as Groq asks.
    client = Groq(timeout=10, max_retries=2)

    def transcribe(audio: bytes, language: str) -> tuple[str, float]:
        answer = client.audio.transcriptions.create(
            file=("voice.ogg" if audio.startswith(b"OggS") else "voice.flac", audio), model=model, temperature=0, response_format="verbose_json",
            language=language, prompt=hints[language])
        scores = [part["avg_logprob"] for part in answer.segments]
        return answer.text, sum(scores) / len(scores) if scores else -9.0
    return transcribe
