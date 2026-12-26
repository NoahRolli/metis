"""Guard against invented transcripts.

Whisper sometimes writes a whole command for a murmur ("mhm" became "turn off the
kitchen lights"), steered by its initial prompt. The recording of the current run
(assist_pipeline debug recording in the tmpfs on Talos) shows how long someone
actually spoke. More words than that time allows means the text was invented.
Fails open: without a fresh recording nothing is blocked.
"""

from __future__ import annotations

import array
import glob
import math
import os
import time

REC_DIR = "/config/assist_rec"
MAX_AGE = 20.0  # seconds: the recording must belong to this run
FRAME = 320  # 20 ms at 16 kHz, 16 bit mono
MIN_RMS = 300  # quietest level counted as voice
MAX_WORDS_PER_S = 8.0  # normal speech: 3-5 words per voiced second
MIN_WORDS = 3  # "yes", "thank you" are too short to judge


def _latest() -> str | None:
    files = glob.glob(f"{REC_DIR}/**/*stt*.wav", recursive=True)
    if not files:
        return None
    newest = max(files, key=os.path.getmtime)
    return newest if time.time() - os.path.getmtime(newest) < MAX_AGE else None


def voiced_seconds(path: str) -> float | None:
    """Seconds of the recording clearly above its own noise floor."""
    with open(path, "rb") as fh:
        data = fh.read()[44:]  # skip the WAV header (may not be final yet)
    samples = array.array("h")
    samples.frombytes(data[: len(data) // 2 * 2])
    levels = [
        math.sqrt(sum(x * x for x in samples[i:i + FRAME]) / FRAME)
        for i in range(0, len(samples) - FRAME + 1, FRAME)
    ]
    if len(levels) < 10:
        return None
    floor = sorted(levels)[len(levels) // 5]
    threshold = max(MIN_RMS, floor * 3)
    return sum(1 for v in levels if v > threshold) * FRAME / 16000


def check(text: str) -> tuple[bool, float | None]:
    """(invented, voiced seconds). Blocking: run in the executor."""
    words = len(text.split())
    path = _latest()
    voiced = voiced_seconds(path) if path else None
    if voiced is None or words < MIN_WORDS:
        return False, voiced
    return voiced < 0.2 or words / voiced > MAX_WORDS_PER_S, voiced
