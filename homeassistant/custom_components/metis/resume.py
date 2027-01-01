"""Interrupted answers: after a quick command Metis goes on where she was cut off.

"Metis" while a long answer is being spoken makes the satellite stop Orpheus and report how
long he had been speaking (event esphome.metis_interrupted). From that the sentence he was in
is estimated. A command is carried out and the rest of the answer follows by itself; after a
new question only "continue" brings it back. Kept in memory only.
"""

from __future__ import annotations

import re
import time

EVENT = "esphome.metis_interrupted"
LONG = 100  # characters; shorter answers cannot be interrupted. Same limit in the firmware
CHARS_PER_S = 17.0  # speaking rate, measured with Jenny on Orpheus
WINDOW = 180.0  # seconds the rest stays available
BACK = "Now, where were we?"
DONE = {"command", "local", "view"}  # outcomes after which the answer goes on by itself

_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+[\"')\]]*|\n+|$)\s*")
_CONTINUE = re.compile(
    r"^(?:(?:okay|ok|now|so|and|yes|please|can you|could you|just) )*"
    r"(?:(?:continue|keep going|carry on)\b.*|(?:go on|go ahead|resume)(?: please)?)$"
)


def rest_of(text: str, seconds: float) -> str:
    """The answer from the sentence that was being spoken after so many seconds."""
    reached = max(0.0, seconds) * CHARS_PER_S
    for match in _SENTENCE.finditer(text):
        if match.end() > reached:
            return text[match.start():].strip()
    return ""


class Resume:
    def __init__(self) -> None:
        self._spoken: dict[str, str] = {}  # device -> last long answer
        self._rest: dict[str, tuple[str, float]] = {}  # device -> what is left of it, expires

    def interrupted(self, key: str | None, elapsed_ms) -> None:
        text = self._spoken.pop(key, None)
        try:
            rest = rest_of(text, float(elapsed_ms) / 1000) if text else ""
        except (TypeError, ValueError):
            return
        if rest:
            self._rest[key] = (rest, time.monotonic() + WINDOW)

    def _take(self, key: str) -> str | None:
        rest, expires = self._rest.pop(key, ("", 0.0))
        return rest if rest and expires > time.monotonic() else None

    def drop(self, key: str) -> None:
        self._rest.pop(key, None)
        self._spoken.pop(key, None)

    def wanted(self, key: str, clean: str) -> str | None:
        """The rest of the answer if the user asks for it ("continue"). clean: see flow._clean."""
        return self._take(key) if key in self._rest and _CONTINUE.match(clean) else None

    def speech(self, key: str, outcome: str, speech: str) -> str:
        """What to say for this turn, with the rest of an interrupted answer where it fits."""
        if outcome in DONE or (outcome == "noise" and not speech):  # noise: woken by mistake
            rest = self._take(key)
            if rest:
                speech = f"{speech} {BACK} {rest}" if speech else rest
        if len(speech) > LONG:
            self._spoken[key] = speech
        return speech
