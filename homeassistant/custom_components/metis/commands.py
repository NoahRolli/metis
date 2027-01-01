"""Device commands from the correction service: carry out, ask back, or give up politely."""

from __future__ import annotations

import logging
import re
import time

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from . import agents
from .const import PENDING_TIMEOUT
from .flow import ACTION_PHRASE, MAX_ATTEMPTS, SPOKEN, Pending, _clean, _is_no, _is_yes, say

_LOGGER = logging.getLogger(__name__)
# Said after the first, second ... miss in a row; Metis listens again each time
REPEATS = ("Sorry, I didn't catch that. Could you say it again?", "Sorry, once more?")


class Commands:
    """Part of MetisAgent (conversation.py), which holds the state used here."""

    async def _handle(self, r, text, user_input, chat_log, attempts):
        """Turns a service result into an action or a question. Never gives up silently."""
        _LOGGER.debug("status=%s entity=%s confidence=%.2f attempts=%d",
                      r["status"], r["entity"], r["confidence"], attempts)

        self._note(confidence=r["confidence"], action=r["action"])
        if r["status"] == "command":
            return await self._execute(r["action"], r["value"], r["targets"],
                                       r["name"], user_input, chat_log)

        if r["status"] == "clarify" and r["candidates"] and attempts < MAX_ATTEMPTS:
            self._remember(chat_log, Pending("clarify", text, r["action"], r["value"],
                                             r["candidates"], attempts))
            name = r["candidates"][0]["name"]
            self._note(outcome="clarify", targets=r["candidates"][0]["targets"])
            return say(f"Did you mean {name}?", user_input, chat_log, listen=True)

        # In a call, an utterance that is not a device command is a question for Thoth.
        if self._dialog.in_call(self._key):
            self._note(outcome="llm")
            return await self._ask(text, user_input, chat_log)

        # Not understood: ask to repeat. Thoth only on request ("ask Thoth ...").
        now = time.monotonic()
        self._missed[self._key] = (text, now)
        count, at = self._misses.pop(self._key, (0, 0.0))
        if now - at > PENDING_TIMEOUT:
            count = 0
        if count >= len(REPEATS):
            self._note(outcome="cancelled")
            return say("Sorry, I still didn't get that.", user_input, chat_log)
        self._misses[self._key] = (count + 1, now)
        self._note(outcome="clarify")
        return say(REPEATS[count], user_input, chat_log, listen=True)

    async def _answer(self, pending, user_input, chat_log):
        answer = _clean(user_input.text)

        if _is_no(answer):
            self._note(outcome="cancelled")
            return say("Okay, cancelled.", user_input, chat_log)

        if pending.kind == "llm":
            if not pending.text or _is_yes(answer):
                self._note(outcome="llm")
                question = pending.text or user_input.text
                return await agents.delegate(self.hass, self._fallback, question, user_input, chat_log)
            return await self._fresh(user_input.text, user_input, chat_log)

        # Clarification
        if _is_yes(answer):
            top = pending.candidates[0]
            return await self._execute(pending.action, pending.value, top["targets"],
                                       top["name"], user_input, chat_log)

        # The user named another device ("no, kitchen two").
        retry = re.sub(r"^\s*(no|nope)\b[\s,]*", "", user_input.text, flags=re.I)
        try:
            r = await agents.correct(self.hass, self._url, retry)
            if r["status"] != "command" and pending.action in ACTION_PHRASE:
                r2 = await agents.correct(self.hass, self._url, f"{ACTION_PHRASE[pending.action]} {retry}")
                if r2["status"] == "command" or r2["confidence"] > r["confidence"]:
                    r = r2
        except (aiohttp.ClientError, TimeoutError):
            self._note(outcome="error")
            return say("The correction service is not reachable.", user_input, chat_log)

        r["action"] = r["action"] or pending.action
        return await self._handle(r, retry, user_input, chat_log, pending.attempts + 1)

    async def _execute(self, action, value, targets, name, user_input, chat_log):
        self._note(outcome="command", action=action, targets=list(targets))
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
            self._note(outcome="error")
            speech = f"Something went wrong with {name}."
        return say(speech, user_input, chat_log)

    async def _ask(self, text, user_input, chat_log):
        """Thoth answers. In a call he knows what was said before."""
        if not self._dialog.in_call(self._key):
            return await agents.delegate(self.hass, self._fallback, text, user_input, chat_log)
        reply, convo = await agents.chat(self.hass, self._fallback, text, user_input,
                                         chat_log, self._call_convo.get(self._key))
        self._call_convo[self._key] = convo
        return reply
