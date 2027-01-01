"""Calls to the other agents: correction service, Home Assistant's own agent, Thoth."""

from __future__ import annotations

import asyncio
import logging

import aiohttp
from homeassistant.components import conversation
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import LOCAL_AGENT, REQUEST_TIMEOUT

_LOGGER = logging.getLogger(__name__)


async def correct(hass, url: str, text: str) -> dict:
    async with async_get_clientsession(hass).post(
        f"{url}/correct", json={"text": text},
        timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
    ) as resp:
        resp.raise_for_status()
        return await resp.json()


async def try_local(hass, text, user_input):
    """Built-in agent; None if it did not understand the sentence."""
    try:
        result = await conversation.async_converse(
            hass, text, None, user_input.context, language=user_input.language,
            agent_id=LOCAL_AGENT, device_id=user_input.device_id,
        )
    except HomeAssistantError:
        return None
    if result.response.response_type == intent.IntentResponseType.ERROR:
        return None
    return result


async def delegate(hass, agent_id, text, user_input, chat_log):
    result = await conversation.async_converse(
        hass, text, None, user_input.context,
        language=user_input.language, agent_id=agent_id, device_id=user_input.device_id,
    )
    # Only at DEBUG: transcripts stay out of the log unless debugging is switched on.
    speech = (result.response.speech or {}).get("plain", {}).get("speech")
    _LOGGER.debug("delegate %s | Q: %r | A: %r", agent_id, text, speech)
    return conversation.ConversationResult(
        response=result.response, conversation_id=chat_log.conversation_id,
        continue_conversation=result.continue_conversation,
    )


async def chat(hass, agent_id, text, user_input, chat_log, convo_id):
    """In-call conversation with Thoth. convo_id keeps the history across call turns;
    pass None on the first turn and reuse the id this returns for the next ones."""
    result = await conversation.async_converse(
        hass, text, convo_id, user_input.context,
        language=user_input.language, agent_id=agent_id, device_id=user_input.device_id,
    )
    speech = (result.response.speech or {}).get("plain", {}).get("speech")
    _LOGGER.debug("chat %s | Q: %r | A: %r", agent_id, text, speech)
    ha_result = conversation.ConversationResult(
        response=result.response, conversation_id=chat_log.conversation_id,
        continue_conversation=result.continue_conversation,
    )
    return ha_result, result.conversation_id


async def ask_once(hass, agent_id, text, user_input, timeout: float) -> str | None:
    """A question of Metis itself, outside any conversation. None if it fails or takes too long."""
    try:
        async with asyncio.timeout(timeout):
            result = await conversation.async_converse(
                hass, text, None, user_input.context,
                language=user_input.language, agent_id=agent_id, device_id=user_input.device_id,
            )
    except (TimeoutError, HomeAssistantError) as err:
        _LOGGER.debug("ask_once failed (%s)", type(err).__name__)
        return None
    if result.response.response_type == intent.IntentResponseType.ERROR:
        return None
    speech = (result.response.speech or {}).get("plain", {}).get("speech")
    _LOGGER.debug("ask_once | A: %r", speech)
    return speech


async def warm_up(hass, agent_id, user_input):
    """Load the model into memory when a call starts, so the first real answer is fast.
    Best effort: the reply is discarded and any error is ignored."""
    try:
        await conversation.async_converse(
            hass, "hello", None, user_input.context,
            language=user_input.language, agent_id=agent_id, device_id=user_input.device_id,
        )
    except Exception as err:  # noqa: BLE001 - warm-up must never break the call
        _LOGGER.debug("warm-up failed (%s)", type(err).__name__)
