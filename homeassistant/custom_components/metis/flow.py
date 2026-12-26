"""Shared helpers of the conversation flow: answers, phrases, open questions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from homeassistant.components import conversation
from homeassistant.helpers import intent

YES = {"yes", "yeah", "yep", "yup", "sure", "correct", "right", "ok", "okay", "do it"}
NO = {"no", "nope", "cancel", "abort", "never mind", "nevermind", "no thanks"}
ACTION_PHRASE = {"turn_on": "turn on", "turn_off": "turn off", "set_brightness": "set"}
SPOKEN = {"turn_on": "Turned on", "turn_off": "Turned off", "toggle": "Toggled"}
# Clarifying questions before Metis gives up.
MAX_ATTEMPTS = 2
# "ask Thoth ...": the only way to the language model. Whisper's usual spellings of Thoth.
ASK_THOTH = re.compile(
    r"^(?:please )?(?:ask|tell|use) (?:thoth|toth|thot|tot|tote|thought|taught|tooth|the tote)\b"
    r"(?: (?:about|to|if|whether) )?\s*(.*)$"
)


def _clean(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9\s]", " ", text.lower()).split())


def _is_yes(answer: str) -> bool:
    words = answer.split()
    return answer in YES or (0 < len(words) <= 3 and words[0] in YES)


def _is_no(answer: str) -> bool:
    return answer in NO


@dataclass
class Pending:
    """An open question, waiting for the next utterance."""
    kind: str                      # "clarify" or "llm"
    text: str
    action: str | None = None
    value: int | None = None
    candidates: list[dict] = field(default_factory=list)
    attempts: int = 0
    expires: float = 0.0


def say(text, user_input, chat_log, listen=False):
    response = intent.IntentResponse(language=user_input.language)
    response.async_set_speech(text)
    return conversation.ConversationResult(
        response=response, conversation_id=chat_log.conversation_id, continue_conversation=listen,
    )
