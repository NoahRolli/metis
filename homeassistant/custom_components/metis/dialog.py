"""Continuous conversation: after a successful turn Metis keeps listening.

The conversation ends on a closing phrase ("thank you", "that's all"), on silence
(the satellite stops by itself when nobody speaks), on a turn that did nothing,
and after MAX_FOLLOW_UPS turns in a row, so noise can never keep it open.
"""

from __future__ import annotations

import dataclasses
import time
import uuid

from . import listen
from .flow import _clean

MAX_FOLLOW_UPS = 5
GOOD_NIGHT = "Good night."  # also starts the scene (scene.py)
WINDOW = 30.0  # seconds after an answer in which a turn still counts as follow-up
CALL_WINDOW = 180.0  # seconds a "start call" conversation stays open between turns
SUCCESS = {"command", "local", "view", "llm"}
THANKS = ("thank you", "thanks", "thank u", "cheers")
CLOSING = THANKS + (
    "that s all", "that is all", "that s it", "that is it", "goodbye", "good bye", "bye",
    "good night", "goodnight", "nothing", "nothing else", "i m done", "we re done", "stop listening",
    # end the "start call" conversation (Whisper often writes "end call" as "and call")
    "end call", "end the call", "and call", "stop call", "stop the call", "exit call",
    "exit the call", "quit call", "close call", "call ended", "that s enough",
)


# Only as the whole sentence: "stop the music" must stay a command
EXACT = {"cancel", "stop", "never mind", "nevermind", "abort", "forget it", "no thanks", "nothing"}

# "start call": opens a longer conversation; anything that is not a command then goes to Thoth,
# until a closing phrase ends it. Includes Whisper's usual spellings of "start".
START = ("start call", "start a call", "start the call", "startcall", "star call",
         "begin call", "begin a call", "start conversation")


class Dialog:
    def __init__(self) -> None:
        self._open: dict[str, tuple[int, float]] = {}  # key -> (follow-ups, expires)
        self._ids: dict[str, str] = {}  # key -> id of the running conversation (journal)
        self._calls: dict[str, float] = {}  # key -> expiry of an open "start call" conversation

    def _turns(self, key: str) -> int:
        turns, expires = self._open.get(key, (0, 0.0))
        return turns if expires > time.monotonic() else 0

    def session(self, key: str) -> str:
        """Id shared by all turns of one conversation, so the journal can group them."""
        if key not in self._ids or self._open.get(key, (0, 0.0))[1] <= time.monotonic():
            self._ids[key] = uuid.uuid4().hex[:12]  # nothing open: a new conversation starts
        return self._ids[key]

    @staticmethod
    def closing(text: str) -> str | None:
        """The farewell for a closing phrase, else None. Answers in kind."""
        words = _clean(text).removeprefix("okay ").removeprefix("ok ")
        if words in EXACT:
            return "Okay."
        if not any(words == c or words.startswith(c + " ") for c in CLOSING):
            return None
        if words.startswith(THANKS):
            return "You're welcome."
        if words.startswith(("good night", "goodnight")):
            return GOOD_NIGHT
        if words.startswith(("goodbye", "bye")):
            return "Goodbye."
        return "Alright."

    def close(self, key: str) -> None:
        self._open.pop(key, None)

    @staticmethod
    def start_phrase(text: str) -> bool:
        """True for "start call" and its variants (opens a conversation with Thoth)."""
        words = _clean(text).removeprefix("okay ").removeprefix("ok ")
        return any(words == s or words.startswith(s + " ") for s in START)

    def start_call(self, key: str) -> None:
        self._calls[key] = time.monotonic() + CALL_WINDOW

    def in_call(self, key: str) -> bool:
        return self._calls.get(key, 0.0) > time.monotonic()

    def end_call(self, key: str) -> None:
        self._calls.pop(key, None)

    async def wrap_up(self, hass, key: str, turn: dict, result, user_input):
        """Decides whether the satellite listens again and arms its follow-up."""
        keep = False
        if turn.get("outcome") in SUCCESS and not turn.get("closing"):
            turns = self._turns(key)
            keep = turns < MAX_FOLLOW_UPS
            if keep:
                self._open[key] = (turns + 1, time.monotonic() + WINDOW)
        if self.in_call(key) and not turn.get("closing"):
            keep = True  # a call stays open regardless of outcome, until a closing phrase
            self._calls[key] = time.monotonic() + CALL_WINDOW
        wanted = result.continue_conversation or keep
        if not wanted:
            self.close(key)
        else:
            if not keep:  # a question ("Did you mean ...?") keeps the conversation open too
                self._open[key] = (self._turns(key), time.monotonic() + WINDOW)
            if await listen.arm(hass, user_input.device_id):
                # The firmware listens again once Orpheus is quiet. Questions too: with
                # continue_conversation the microphone opened while Orpheus was still asking.
                wanted = False
        return dataclasses.replace(result, continue_conversation=wanted)
