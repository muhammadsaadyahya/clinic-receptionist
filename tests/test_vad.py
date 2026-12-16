"""Checks the real Silero model. No internet and no Whisper."""
import io
from pathlib import Path

import numpy as np
import pytest
import soundfile

from app import vad
from app.vad import CHUNK, RATE as VAD_RATE, cut_silence, has_speech, read_sound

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


# --- cutting silence ---

def seconds_left(monkeypatch, length, *speech):
    """Cut a clip that has speech only at these (start, end) seconds. Return its new length."""
    def scores(sound):
        starts = range(-VAD_RATE // 2, len(sound) + VAD_RATE // 2, CHUNK)
        return [float(any(a * VAD_RATE <= s < b * VAD_RATE for a, b in speech)) for s in starts]
    monkeypatch.setattr(vad, "speech_scores", scores)
    audio = as_voice_note(random.normal(size=int(length * RATE)) * 0.01)
    cut = cut_silence(audio)
    return "unchanged" if cut == audio else len(read_sound(cut)) / VAD_RATE


@pytest.mark.parametrize("length, speech, expected", [
    (6, [(3, 4)], 1.6),                      # 0.3 s kept on each side
    (10, [(1, 3), (8, 9)], 4.1),             # the 5 s pause becomes 0.5 s
    (5, [(1, 2), (3.8, 4)], 3.6),            # a 1.8 s pause is left alone
    (14, [(0, 1), (4, 5), (9, 10)], 4.3),    # two long pauses
])
def test_silence_is_cut(monkeypatch, length, speech, expected):
    assert seconds_left(monkeypatch, length, *speech) == pytest.approx(expected, abs=0.1)


def test_nothing_to_cut_returns_the_same_audio(monkeypatch):
    assert seconds_left(monkeypatch, 2, (0, 2)) == "unchanged"
    assert seconds_left(monkeypatch, 2) == "unchanged"  # no speech found: never send an empty clip


@pytest.mark.skipif(not SPEECH, reason="add speech-*.ogg files to tests/recordings")
@pytest.mark.parametrize("file", SPEECH, ids=lambda f: f.name)
def test_cutting_keeps_all_my_speech(file):
    def speech_pieces(audio):
        return sum(score >= vad.SPEECH_SCORE for score in vad.speech_scores(read_sound(audio)))
    before, cut = speech_pieces(file.read_bytes()), cut_silence(file.read_bytes())
    assert speech_pieces(cut) >= before * 0.9
    assert len(read_sound(cut)) <= len(read_sound(file.read_bytes()))


@pytest.mark.skipif(not SPEECH, reason="add speech-*.ogg files to tests/recordings")
@pytest.mark.parametrize("file", SPEECH, ids=lambda f: f.name)
def test_my_speech_is_never_rejected(file):
    assert has_speech(file.read_bytes())


@pytest.mark.skipif(not NOISE, reason="add noise-*.ogg files to tests/recordings")
@pytest.mark.parametrize("file", NOISE, ids=lambda f: f.name)
def test_my_background_noise_has_no_speech(file):
    assert not has_speech(file.read_bytes())
