"""Conversation agent: correction service first, language model on request.

Privacy: transcripts never go to the Home Assistant log. If the journal is set up
(options), each turn is sent to Daedalus on Olymp, where it is stored encrypted for
feedback. Sentences starting with a word from PRIVATE_WORDS are never sent.
"""

from __future__ import annotations

import logging
import re
import time

import aiohttp
from homeassistant.components import conversation
from homeassistant.const import MATCH_ALL
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .const import (
    CONF_FALLBACK, CONF_JOURNAL_TOKEN, CONF_JOURNAL_URL, CONF_URL, CONF_VOICE_SPEED,
    DEFAULT_SPEED, LOCAL_AGENT,
    PENDING_TIMEOUT,
)
from . import agents, mute, panel, scene, skylla, view
from .dialog import GOOD_NIGHT, SUCCESS, Dialog
from .fixes import Fixes
from . import guard
from .flow import ACTION_PHRASE, ASK_THOTH, MAX_ATTEMPTS, SPOKEN, Pending, _clean, _is_no, _is_yes, say
from .journal import Journal
from .resume import EVENT, Resume

_LOGGER = logging.getLogger(__name__)
# Said after the first, second ... miss in a row; Metis listens again each time
REPEATS = ("Sorry, I didn't catch that. Could you say it again?", "Sorry, once more?")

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
        # Misses in a row per device (count, time): asks again REPEATS times, then gives up.
        self._misses: dict[str, tuple[int, float]] = {}
        # Last sentence Metis did not understand, for "ask Thoth" right after it
        self._missed: dict[str, tuple[str, float]] = {}
        self._key: str | None = None
        opts = entry.options
        self._journal = Journal(opts.get(CONF_JOURNAL_URL), opts.get(CONF_JOURNAL_TOKEN))
        # What happened in the current turn, for the journal
        self._turn: dict = {}
        self._dialog = Dialog()
        self._resume = Resume(opts.get(CONF_VOICE_SPEED, DEFAULT_SPEED))
        self._call_convo: dict[str, str] = {}  # per call: Thoth's conversation id (follow-up memory)
        self._fixes = Fixes(self._journal._url, self._journal._token)

    @property
    def supported_languages(self):
        return MATCH_ALL

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.hass.bus.async_listen(EVENT, self._interrupted))

    @callback
    def _interrupted(self, event) -> None:
        self._resume.interrupted(event.data.get("device_id"), event.data.get("elapsed_ms"))

    async def _async_handle_message(self, user_input, chat_log):
        # Keyed by device: the conversation id can change between turns.
        self._key = user_input.device_id or chat_log.conversation_id
        self._turn = {"outcome": "noise", "session": self._dialog.session(self._key)}
        heard, user_input = user_input, self._fixes.apply(self.hass, user_input)  # learned mishearings
        pending = self._pending.pop(self._key, None)
        if pending is not None and pending.expires < time.monotonic():
            pending = None
        farewell = self._dialog.closing(user_input.text)  # "thank you", "that's all"
        invented, voiced = await self.hass.async_add_executor_job(guard.check, user_input.text)
        _LOGGER.debug("voiced %s s for %d words", voiced, len(user_input.text.split()))
        if invented:  # Whisper wrote more than was said: switch nothing
            pending = None
            result = say("", user_input, chat_log)
        elif farewell == GOOD_NIGHT:  # lights off except the bed lamp, then the conversation ends
            self._dialog.end_call(self._key)
            ok = await scene.good_night(self.hass, user_input.context)
            self._note(outcome="command" if ok else "error", action="good_night",
                       targets=scene.NIGHT_ON + scene.NIGHT_OFF, closing=True)
            result = say(farewell if ok else "Good night. Some lights did not respond.", user_input, chat_log)
        elif mute.parse(_clean(user_input.text)):  # all microphones off, back on at the panel
            self._dialog.end_call(self._key)
            targets = mute.start(self.hass)
            self._note(outcome="local" if targets else "error", action="mute", targets=targets, closing=True)
            result = say("Muted." if targets else "Sorry, I can't reach the mute switch.", user_input, chat_log)
        elif farewell is not None:
            self._dialog.end_call(self._key)
            self._note(outcome="cancelled")
            result = say(farewell, user_input, chat_log)
        elif self._dialog.start_phrase(user_input.text):  # "start call": open a chat with Thoth
            self._dialog.start_call(self._key)
            self._call_convo.pop(self._key, None)  # a fresh call starts a fresh Thoth conversation
            self.hass.async_create_background_task(  # wake Thoth now, so the first answer is fast
                agents.warm_up(self.hass, self._fallback, user_input), "metis_warm_up")
            self._note(outcome="local", action="start_call")
            result = say('Okay, I\'m listening. Say "thank you" when you\'re done.',
                         user_input, chat_log, listen=True)
        elif rest := self._resume.wanted(self._key, _clean(user_input.text)):  # "continue"
            self._note(outcome="local", action="continue")
            result = say(rest, user_input, chat_log)
        elif pending is not None:
            result = await self._answer(pending, user_input, chat_log)
        else:
            result = await self._fresh(user_input.text, user_input, chat_log)
        if self._turn["outcome"] in SUCCESS:
            self._misses.pop(self._key, None)
        if farewell is not None or self._turn.get("closing"):
            self._resume.drop(self._key)
        spoken = (result.response.speech or {}).get("plain", {}).get("speech") or ""
        speech = self._resume.speech(self._key, self._turn["outcome"], spoken)
        if speech != spoken:
            result.response.async_set_speech(speech)
        result = await self._dialog.wrap_up(self.hass, self._key, self._turn, result, user_input)
        self._journal.send(self.hass, heard, result, self._turn)
        return result

    # --- Flow --------------------------------------------------------

    async def _fresh(self, text, user_input, chat_log):
        ask = ASK_THOTH.match(_clean(text))
        if ask:  # "ask Thoth what ...", or plain "ask Thoth" right after a miss
            missed, at = self._missed.pop(self._key, ("", 0.0))
            question = ask.group(1) or (missed if time.monotonic() - at < 60 else "")
            if not question:
                self._remember(chat_log, Pending("llm", ""))
                return say("What should I ask Thoth?", user_input, chat_log, listen=True)
            self._note(outcome="llm")
            return await agents.delegate(self.hass, self._fallback, question, user_input, chat_log)
        app, state = panel.parse(_clean(text)), panel.parse_screen(_clean(text))
        if app is not None:  # wall panel: "open Pallas", "go back home"
            ok = await panel.call(self.hass, "nous_panel_nav", {"app": app})
            self._note(outcome="local" if ok else "error", action="panel", targets=[app])
            return say(panel.speech(app, ok), user_input, chat_log)
        if state is not None:  # "turn on the screen", "screensaver"
            ok = await panel.call(self.hass, "nous_screen", {"state": state})
            self._note(outcome="local" if ok else "error", action="screen", targets=[state])
            return say(panel.SCREEN_SPEECH[state] if ok else panel.speech("", False), user_input, chat_log)
        arm_cmd = skylla.parse(_clean(text))
        if arm_cmd is not None:  # "Skylla, follow my hand" / "tell Skylla to search for the scissors"
            reply = await skylla.command(self.hass, arm_cmd)
            if skylla.opens_panel(arm_cmd):  # aktiver Befehl -> Skylla auch aufs Panel holen
                await panel.call(self.hass, "nous_panel_nav", {"app": "skylla"})
            self._note(outcome="local", action="skylla", targets=[arm_cmd])
            return say(reply, user_input, chat_log)
        # Camera in Daedalus ("show me the bay window", "closer")
        cmd = view.parse(_clean(text))
        if cmd is not None:
            status, label = await self._journal.view(self.hass, cmd)
            self._note(outcome="view" if status == 200 else "error")
            return say(view.speech(cmd, status, label), user_input, chat_log)
        # Home Assistant's own sentences first (lights, screensaver triggers ...): fast,
        # and so every command passes Metis and lands in the journal.
        local = await agents.try_local(self.hass, text, user_input)
        if local is not None:
            self._note(outcome="local")
            return conversation.ConversationResult(
                response=local.response, conversation_id=chat_log.conversation_id,
                continue_conversation=local.continue_conversation,
            )
        answer = _clean(text)
        if len(answer.split()) <= 1 or _is_yes(answer) or _is_no(answer):
            # Stray yes/no or a single word, often noise: never open a new question.
            return say("", user_input, chat_log)
        try:
            r = await agents.correct(self.hass, self._url, text)
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.warning("Correction service unavailable (%s), using built-in agent",
                            type(err).__name__)
            self._note(outcome="fallback")
            return await agents.delegate(self.hass, LOCAL_AGENT, text, user_input, chat_log)
        return await self._handle(r, text, user_input, chat_log, attempts=0)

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
            reply, convo = await agents.chat(self.hass, self._fallback, text, user_input,
                                             chat_log, self._call_convo.get(self._key))
            self._call_convo[self._key] = convo
            return reply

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

    # --- Helpers -----------------------------------------------------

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

    # --- Journal -----------------------------------------------------

    def _note(self, **values) -> None:
        self._turn.update({k: v for k, v in values.items() if v is not None})

    def _remember(self, chat_log, pending: Pending) -> None:
        pending.expires = time.monotonic() + PENDING_TIMEOUT
        self._pending[self._key] = pending
