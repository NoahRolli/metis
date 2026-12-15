"""Records wake word samples for training, hands-free.

Each take is announced by a short beep, then recorded for a fixed time.
Between takes there is a pause, so you can step to a different spot in
the room without touching the keyboard.

Output: 16 kHz, mono, 16 bit WAV - the format the trainer expects.
Recordings go to data/ (ignored by git): they contain your voice and
never leave the house.

Usage:
    python scripts/record_samples.py --label metis --count 20
    python scripts/record_samples.py --label negative --count 20 --seconds 3
"""

import argparse
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
OUTPUT_ROOT = Path("data/wakeword")


def beep(frequency: float = 880.0, duration: float = 0.15) -> None:
    """Short tone that marks the start of a take."""
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    tone = 0.3 * np.sin(2 * np.pi * frequency * t)
    sd.play(tone.astype(np.float32), SAMPLE_RATE)
    sd.wait()


def record(seconds: float) -> np.ndarray:
    """Records one take as 16 bit mono samples."""
    frames = int(SAMPLE_RATE * seconds)
    audio = sd.rec(frames, samplerate=SAMPLE_RATE, channels=1, dtype="int16")
    sd.wait()
    return audio


def save(audio: np.ndarray, path: Path) -> None:
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(audio.tobytes())


def next_index(folder: Path, label: str) -> int:
    """Continues numbering, so later sessions do not overwrite earlier ones."""
    existing = sorted(folder.glob(f"{label}_*.wav"))
    if not existing:
        return 1
    return int(existing[-1].stem.rsplit("_", 1)[1]) + 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", default="metis", help="metis or negative")
    parser.add_argument("--count", type=int, default=20, help="number of takes")
    parser.add_argument("--seconds", type=float, default=2.0, help="length of a take")
    parser.add_argument("--pause", type=float, default=3.0, help="pause between takes")
    return parser.parse_args()


def run(args: argparse.Namespace) -> None:
    folder = OUTPUT_ROOT / args.label
    folder.mkdir(parents=True, exist_ok=True)
    index = next_index(folder, args.label)

    print(f"{args.count} takes of {args.seconds}s, {args.pause}s pause. Start in 3 s.")
    time.sleep(3)
    for take in range(args.count):
        beep()
        audio = record(args.seconds)
        path = folder / f"{args.label}_{index:03d}.wav"
        save(audio, path)
        peak = int(np.abs(audio).max())
        hint = "  (very quiet - closer or louder?)" if peak < 1000 else ""
        print(f"[{take + 1}/{args.count}] {path.name} peak={peak}{hint}")
        index += 1
        time.sleep(args.pause)
    print(f"Done. Files in {folder}/")


if __name__ == "__main__":
    run(parse_args())
