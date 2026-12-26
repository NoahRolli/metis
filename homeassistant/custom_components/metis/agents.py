"""Calls to the other agents: correction service, Home Assistant's own agent, Thoth."""

from __future__ import annotations

import aiohttp
from homeassistant.components import conversation
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import LOCAL_AGENT, REQUEST_TIMEOUT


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
    return conversation.ConversationResult(
        response=result.response, conversation_id=chat_log.conversation_id,
        continue_conversation=result.continue_conversation,
    )
