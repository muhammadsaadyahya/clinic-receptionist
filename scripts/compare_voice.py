"""Try my test recordings with Whisper: the hint without, and with, the doctors' names.

  .venv\\Scripts\\python.exe -m scripts.compare_voice

Every transcript is saved in tests/recordings/transcripts.json (private, not in git) and reused, so nothing
is paid for twice. It stops at Groq's daily limit: run it again later and it carries on.
"""
import hashlib
import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from groq import RateLimitError

from app.voice import HINTS, VoiceProblem, choose, groq_whisper

FOLDER = Path(__file__).parent.parent / "tests" / "recordings"
SAVED = FOLDER / "transcripts.json"
WITH_NAMES = {"ur": HINTS["ur"] + " ڈاکٹر عائشہ خان، ڈاکٹر بلال احمد، ڈاکٹر ثنا ملک۔",
              "en": HINTS["en"] + " Doctors: Dr Ayesha Khan, Dr Bilal Ahmed, Dr Sana Malik."}
# Most useful clips first, because the daily limit may stop us.
CLIPS = ["speech-long-pause", "speech-other-doctor", "speech-no-doctor", "speech-haan", "speech-ji", "speech-normal",
         "english-yes", "speech-short-sentence", "english-normal", "speech-quiet", "english-quiet"]


def key(audio: bytes, language: str, hint: str) -> str:
    return f"{hashlib.sha256(audio).hexdigest()[:16]}-{language}-{hashlib.sha256(hint.encode()).hexdigest()[:8]}"


def transcribe(audio, language, hints, saved):
    name = key(audio, language, hints[language])
    if name not in saved:
        saved[name] = groq_whisper(hints=hints)(audio, language)
        SAVED.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    return saved[name]


def main():
    load_dotenv()
    sys.stdout.reconfigure(encoding="utf-8")
    saved = json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {}
    for clip in CLIPS:
        file = FOLDER / f"{clip}.ogg"
        if not file.exists():
            print(f"\n{clip}: not recorded yet")
            continue
        audio = file.read_bytes()
        print(f"\n{clip}")
        for label, hints in {"no names": HINTS, "names": WITH_NAMES}.items():
            try:
                results = {language: transcribe(audio, language, hints, saved) for language in ("ur", "en")}
            except RateLimitError:
                sys.exit("\nGroq's limit is reached. Run this again later, it will carry on from here.")
            try:
                chosen = choose(results).language
            except VoiceProblem:
                chosen = "none, the patient is asked to type"
            print(f"  {label:9} chosen: {chosen}")
            for language, (text, score) in results.items():
                print(f"      {language} {score:.2f} {text.strip()}")


if __name__ == "__main__":
    main()
