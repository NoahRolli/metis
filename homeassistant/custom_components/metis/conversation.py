"""Conversation agent: correction service first, language model on request.

Privacy: transcripts are never logged. Only the outcome is.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import aiohttp
from homeassistant.components import conversation
from homeassistant.const import MATCH_ALL
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_FALLBACK, CONF_URL, LOCAL_AGENT, PENDING_TIMEOUT, REQUEST_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)

YES = {"yes", "yeah", "yep", "yup", "sure", "correct", "right", "ok", "okay", "do it"}
NO = {"no", "nope", "cancel", "abort", "never mind", "nevermind", "no thanks"}
ACTION_PHRASE = {"turn_on": "turn on", "turn_off": "turn off", "set_brightness": "set"}
SPOKEN = {"turn_on": "Turned on", "turn_off": "Turned off", "toggle": "Toggled"}
# Clarifying questions before Metis offers the language model instead.
MAX_ATTEMPTS = 2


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


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([MetisAgent(entry)])


class MetisAgent(conversation.ConversationEntity):
    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, entry) -> None:
        self._attr_unique_id = entry.entry_id
        self._url = entry.data[CONF_URL].rstrip("/")
        self._fallback = entry.data[CONF_FALLBACK]
        self._pending: dict[str, Pending] = {}
        # When Metis last offered Thoth, per device, to stop question loops.
        self._last_offer: dict[str, float] = {}
        self._key: str | None = None

    @property
    def supported_languages(self):
        return MATCH_ALL

    async def _async_handle_message(self, user_input, chat_log):
        # Keyed by device: the conversation id can change between turns.
        self._key = user_input.device_id or chat_log.conversation_id
        pending = self._pending.pop(self._key, None)
        if pending is not None and pending.expires < time.monotonic():
            pending = None
        if pending is not None:
            return await self._answer(pending, user_input, chat_log)
        return await self._fresh(user_input.text, user_input, chat_log)

    # --- Flow --------------------------------------------------------

    async def _fresh(self, text, user_input, chat_log):
        answer = _clean(text)
        if len(answer.split()) <= 1 or _is_yes(answer) or _is_no(answer):
            # Stray yes/no or a single word, often noise: never open a new question.
            return self._say("", user_input, chat_log)
        try:
            r = await self._correct(text)
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.warning("Correction service unavailable (%s), using built-in agent",
                            type(err).__name__)
            return await self._delegate(LOCAL_AGENT, text, user_input, chat_log)
        return await self._handle(r, text, user_input, chat_log, attempts=0)

    async def _handle(self, r, text, user_input, chat_log, attempts):
        """Turns a service result into an action or a question. Never gives up silently."""
        _LOGGER.debug("status=%s entity=%s confidence=%.2f attempts=%d",
                      r["status"], r["entity"], r["confidence"], attempts)

        if r["status"] == "command":
            return await self._execute(r["action"], r["value"], r["targets"],
                                       r["name"], user_input, chat_log)

        if r["status"] == "clarify" and r["candidates"] and attempts < MAX_ATTEMPTS:
            self._remember(chat_log, Pending("clarify", text, r["action"], r["value"],
                                             r["candidates"], attempts))
            name = r["candidates"][0]["name"]
            return self._say(f"Did you mean {name}?", user_input, chat_log, listen=True)

        now = time.monotonic()
        if now - self._last_offer.get(self._key, 0.0) < PENDING_TIMEOUT:
            return self._say("Okay, never mind.", user_input, chat_log)
        self._last_offer[self._key] = now
        self._remember(chat_log, Pending("llm", text))
        if r["status"] == "clarify":
            question = "I'm still not sure which device you mean. Should I ask Thoth?"
        else:
            question = "I didn't catch a device. Should I ask Thoth?"
        return self._say(question, user_input, chat_log, listen=True)

    async def _answer(self, pending, user_input, chat_log):
        answer = _clean(user_input.text)

        if _is_no(answer):
            return self._say("Okay, cancelled.", user_input, chat_log)

        if pending.kind == "llm":
            if _is_yes(answer):
                return await self._delegate(self._fallback, pending.text, user_input, chat_log)
            return await self._fresh(user_input.text, user_input, chat_log)

        # Clarification
        if _is_yes(answer):
            top = pending.candidates[0]
            return await self._execute(pending.action, pending.value, top["targets"],
                                       top["name"], user_input, chat_log)

        # The user named another device ("no, kitchen two").
        retry = re.sub(r"^\s*(no|nope)\b[\s,]*", "", user_input.text, flags=re.I)
        try:
            r = await self._correct(retry)
            if r["status"] != "command" and pending.action in ACTION_PHRASE:
                r2 = await self._correct(f"{ACTION_PHRASE[pending.action]} {retry}")
                if r2["status"] == "command" or r2["confidence"] > r["confidence"]:
                    r = r2
        except (aiohttp.ClientError, TimeoutError):
            return self._say("The correction service is not reachable.", user_input, chat_log)

        r["action"] = r["action"] or pending.action
        return await self._handle(r, retry, user_input, chat_log, pending.attempts + 1)

    # --- Helpers -----------------------------------------------------

    async def _correct(self, text: str) -> dict:
        session = async_get_clientsession(self.hass)
        async with session.post(
            f"{self._url}/correct",
            json={"text": text},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            resp.raise_for_status()
            return await resp.json()

    async def _execute(self, action, value, targets, name, user_input, chat_log):
        try:
            if action == "set_brightness" and value is not None:
                await self.hass.services.async_call(
                    "light", "turn_on",
                    {"entity_id": targets, "brightness_pct": value},
                    blocking=True, context=user_input.context,
                )
                speech = f"Set {name} to {value} percent."
            else:
                service = action if action in ("turn_on", "turn_off") else "toggle"
                await self.hass.services.async_call(
                    "homeassistant", service, {"entity_id": targets},
                    blocking=True, context=user_input.context,
                )
                speech = f"{SPOKEN[service]} {name}."
        except HomeAssistantError as err:
            _LOGGER.warning("Switching %s failed: %s", targets, err)
            speech = f"Something went wrong with {name}."
        return self._say(speech, user_input, chat_log)

    async def _delegate(self, agent_id, text, user_input, chat_log):
        result = await conversation.async_converse(
            self.hass, text, None, user_input.context,
            language=user_input.language, agent_id=agent_id,
            device_id=user_input.device_id,
        )
        return conversation.ConversationResult(
            response=result.response,
            conversation_id=chat_log.conversation_id,
            continue_conversation=result.continue_conversation,
        )

    def _remember(self, chat_log, pending: Pending) -> None:
        pending.expires = time.monotonic() + PENDING_TIMEOUT
        self._pending[self._key] = pending

    @staticmethod
    def _say(text, user_input, chat_log, listen=False):
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(text)
        return conversation.ConversationResult(
            response=response,
            conversation_id=chat_log.conversation_id,
            continue_conversation=listen,
        )
