"""Voice activity detection: is anyone speaking in this voice note, and where is the silence?

Uses the Silero model with ONNX Runtime. See models/silero_vad for its source and licence.
"""
import io
from functools import cache
from pathlib import Path

import numpy as np
import onnxruntime
import soundfile

MODEL = Path(__file__).parent.parent / "models" / "silero_vad" / "silero_vad.onnx"
RATE = 16_000      # the model needs 16,000 samples a second
CHUNK = 512        # it judges 32 milliseconds at a time
CONTEXT = 64       # and also wants the end of the chunk before
SPEECH_SCORE = 0.3  # 0.5 missed a short "haan" in loud traffic; steady noise rarely reaches 0.3
MIN_CHUNKS = 3     # about a tenth of a second, so a very short "haan" still counts

# For cutting silence, in samples
EDGE = int(0.3 * RATE)         # kept before the first word and after the last one
LONG_PAUSE = 2 * RATE          # only pauses longer than this are shortened
SHORT_PAUSE = int(0.5 * RATE)  # what is left of them, so words don't run together


@cache
def load_model():
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 1
    return onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])


def read_sound(audio: bytes) -> np.ndarray:
    """Open the voice note as one channel at 16,000 samples a second."""
    sound, rate = soundfile.read(io.BytesIO(audio), dtype="float32", always_2d=True)
    sound = sound.mean(axis=1)
    if rate == RATE:
        return sound
    if rate % RATE == 0:  # for example 48,000: average every 3 samples
        step = rate // RATE
        return sound[:len(sound) // step * step].reshape(-1, step).mean(axis=1)
    length = int(len(sound) * RATE / rate)
    return np.interp(np.arange(length) * rate / RATE, np.arange(len(sound)), sound).astype("float32")


def speech_scores(sound: np.ndarray) -> list[float]:
    """One score from 0 (no speech) to 1 (speech) for each 32 milliseconds."""
    # Half a second of silence on both sides helps with clips that start or end in the middle of a word.
    sound = np.pad(sound, RATE // 2)
    sound = np.pad(sound, (CONTEXT, -len(sound) % CHUNK)).astype("float32")
    state, scores = np.zeros((2, 1, 128), dtype="float32"), []
    for start in range(CONTEXT, len(sound), CHUNK):
        piece = sound[None, start - CONTEXT:start + CHUNK]
        score, state = load_model().run(None, {"input": piece, "state": state, "sr": np.array(RATE, dtype="int64")})
        scores.append(float(score[0, 0]))
    return scores


def has_speech(audio: bytes) -> bool:
    return sum(score >= SPEECH_SCORE for score in speech_scores(read_sound(audio))) >= MIN_CHUNKS


def cut_silence(audio: bytes) -> bytes:
    """Remove silence at the start and end, and shorten long pauses. Same audio back if there's nothing to cut."""
    sound = read_sound(audio)
    # Where each piece with speech starts. speech_scores adds half a second in front, so take that off.
    speech = [i * CHUNK - RATE // 2 for i, score in enumerate(speech_scores(sound)) if score >= SPEECH_SCORE]
    if not speech:
        return audio
    parts, start = [], speech[0] - EDGE
    for this, following in zip(speech, speech[1:]):
        if following - (this + CHUNK) > LONG_PAUSE:
            parts.append((start, this + CHUNK + SHORT_PAUSE // 2))
            start = following - SHORT_PAUSE // 2
    parts.append((start, speech[-1] + CHUNK + EDGE))
    shorter = np.concatenate([sound[max(0, start):end] for start, end in parts])
    if len(shorter) == len(sound):
        return audio
    file = io.BytesIO()  # in memory only
    soundfile.write(file, shorter, RATE, format="FLAC")  # FLAC loses no quality
    return file.getvalue()
