"""Interrupted answers: after a quick command Metis goes on where she was cut off.

"Metis" while a long answer is being spoken makes the satellite stop Orpheus and report how
long he had been speaking (event esphome.metis_interrupted). From that the sentence he was in
is estimated. A command is carried out and the rest of the answer follows by itself; after a
new question only "continue" brings it back. Kept in memory only.
"""

from __future__ import annotations

import random
import re
import time

EVENT = "esphome.metis_interrupted"
LONG = 100  # characters; shorter answers cannot be interrupted. Same limit in the firmware
PAUSE = 0.8  # seconds between paragraphs, as const.PARAGRAPH_PAUSE
CHARS_PER_S = 15.0  # speaking rate of Kokoro at speed 1, an estimate
WINDOW = 180.0  # seconds the rest stays available
# In one paragraph with the rest: on its own, Kokoro garbles a sentence this short
BACK = ("As I was saying,", "Let's continue.", "Anyway, let's go on.", "So, back to it.", "Right, let's carry on.")
LONG_SENTENCE = 100  # characters; longer ones are not repeated from the start
DONE = {"command", "local", "view"}  # outcomes after which the answer goes on by itself

_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+[\"')\]]*|\n+|$)\s*")
_CLAUSE = re.compile(r"[,;:\u2013\u2014]\s+")
_CONTINUE = re.compile(
    r"^(?:(?:okay|ok|now|so|and|yes|please|can you|could you|just) )*"
    r"(?:(?:continue|keep going|carry on)\b.*|(?:go on|go ahead|resume)(?: please)?)$"
)


def rest_of(text: str, seconds: float, rate: float = CHARS_PER_S) -> str:
    """The answer from the sentence that was being spoken after so many seconds."""
    reached = max(0.0, seconds) * rate
    for match in _SENTENCE.finditer(text):
        if match.end() > reached:
            return text[_clause(match, reached):].strip()
        if re.search(r"\n\s*\n", match.group()):  # then it was silent for a moment
            reached -= PAUSE * rate
    return ""


def _clause(sentence: re.Match, reached: float) -> int:
    """Where to go on within a sentence: a long one from the clause that was being spoken."""
    start = sentence.start()
    if len(sentence.group().strip()) > LONG_SENTENCE:
        for comma in _CLAUSE.finditer(sentence.group()):
            at = sentence.start() + comma.end()
            if at <= reached and sentence.end() - at >= 20:  # not just the last few words
                start = at
    return start


class Resume:
    def __init__(self, speed: float = 1.0) -> None:
        self._back = ""  # the last transition, so that it is not used twice in a row
        self._rate = CHARS_PER_S * speed
        self._spoken: dict[str, str] = {}  # device -> last long answer
        self._rest: dict[str, tuple[str, float]] = {}  # device -> what is left of it, expires

    def interrupted(self, key: str | None, elapsed_ms) -> None:
        text = self._spoken.pop(key, None)
        try:
            rest = rest_of(text, float(elapsed_ms) / 1000, self._rate) if text else ""
        except (TypeError, ValueError):
            return
        if rest:
            self._rest[key] = (rest, time.monotonic() + WINDOW)

    def _transition(self, rest: str) -> str:
        self._back = random.choice([b for b in BACK if b != self._back])
        return f"{self._back} {rest[0].upper() + rest[1:] if self._back.endswith('.') else rest}"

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
                speech = f"{speech}\n\n{self._transition(rest)}" if speech else rest  # paragraph: a pause
        if len(speech) > LONG:
            self._spoken[key] = speech
        return speech
