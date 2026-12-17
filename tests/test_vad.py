"""Checks the real Silero model. No internet and no Whisper."""
import io
from pathlib import Path

import numpy as np
import pytest
import soundfile

from app.vad import has_speech, read_sound

RECORDINGS = Path(__file__).parent / "recordings"  # private, so not in git
SPEECH = sorted([*RECORDINGS.glob("speech-*"), *RECORDINGS.glob("english-*")])
NOISE = sorted(RECORDINGS.glob("noise-*"))
random = np.random.default_rng(1)
SECONDS, RATE = 4, 48_000


def as_voice_note(sound):
    file = io.BytesIO()
    soundfile.write(file, sound, RATE, format="OGG", subtype="OPUS")
    return file.getvalue()


def rumble(volume):
    """Low, steady noise, like a fan or distant traffic."""
    sound = np.convolve(random.normal(size=SECONDS * RATE), np.ones(200) / 200, mode="same")
    return sound / np.abs(sound).max() * volume


def hum(volume):
    """An electric fan: a few low tones and some hiss."""
    time = np.arange(SECONDS * RATE) / RATE
    sound = sum(np.sin(2 * np.pi * f * time) / n for n, f in enumerate((50, 100, 150, 300), 1))
    return (sound / 2 + random.normal(size=len(time)) * 0.1) * volume


@pytest.mark.parametrize("sound", [
    np.zeros(SECONDS * RATE), rumble(0.1), rumble(0.8), hum(0.05), hum(0.4),
    random.normal(size=SECONDS * RATE) * 0.02, random.normal(size=SECONDS * RATE) * 0.2],
    ids=["silence", "quiet traffic", "loud traffic", "quiet fan", "loud fan", "quiet hiss", "loud hiss"])
def test_no_speech(sound):
    assert not has_speech(as_voice_note(sound))


def test_sound_is_converted_to_the_rate_the_model_needs():
    assert abs(len(read_sound(as_voice_note(np.zeros(SECONDS * RATE)))) - SECONDS * 16_000) < 1_000


@pytest.mark.skipif(not SPEECH, reason="add speech-*.ogg files to tests/recordings")
@pytest.mark.parametrize("file", SPEECH, ids=lambda f: f.name)
def test_my_speech_is_never_rejected(file):
    assert has_speech(file.read_bytes())


@pytest.mark.skipif(not NOISE, reason="add noise-*.ogg files to tests/recordings")
@pytest.mark.parametrize("file", NOISE, ids=lambda f: f.name)
def test_my_background_noise_has_no_speech(file):
    assert not has_speech(file.read_bytes())
