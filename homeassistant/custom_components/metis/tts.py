"""Metis' voice: Kokoro on Thoth, with Piper as a fallback.

Orpheus gets the sound as media-source://tts/tts.metis (see firmware/). Where Kokoro runs and
which voice speaks is set in the options of the integration. Without an address, or when
Kokoro does not answer, Piper speaks, so Metis never falls silent. Texts are never logged.
"""

from __future__ import annotations

import logging

import aiohttp
from homeassistant.components import tts
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_VOICE, CONF_VOICE_SPEED, CONF_VOICE_URL, CONF_VOICE_VOLUME, DEFAULT_SPEED, DEFAULT_VOICE,
    DEFAULT_VOLUME, FALLBACK_TTS, FALLBACK_TTS_LANGUAGE, FALLBACK_TTS_VOICE,
    PARAGRAPH_PAUSE, VOICES,
)
from .speakable import speakable

_LOGGER = logging.getLogger(__name__)
LANGUAGE = "en-GB"
PAUSE = f" [pause:{PARAGRAPH_PAUSE}s] "  # Kokoro turns exactly this form into silence
# Options, so that Home Assistant does not replay a sentence cached with other settings
VOLUME, SPEED = "volume", "speed"
# Quick to notice that Thoth is off, patient while a long answer is being spoken
TIMEOUT = aiohttp.ClientTimeout(total=120, connect=2, sock_read=30)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([MetisVoice(entry)])


class MetisVoice(tts.TextToSpeechEntity):
    _attr_name = "Metis"
    _attr_default_language = LANGUAGE
    _attr_supported_languages = [LANGUAGE]
    _attr_supported_options = [tts.ATTR_VOICE, VOLUME, SPEED]

    def __init__(self, entry) -> None:
        self.entity_id = "tts.metis"  # the firmware asks for this name
        self._attr_unique_id = f"{entry.entry_id}_voice"
        self._url = (entry.options.get(CONF_VOICE_URL) or "").strip().rstrip("/")
        self._attr_default_options = {
            tts.ATTR_VOICE: entry.options.get(CONF_VOICE, DEFAULT_VOICE),
            VOLUME: entry.options.get(CONF_VOICE_VOLUME, DEFAULT_VOLUME),
            SPEED: entry.options.get(CONF_VOICE_SPEED, DEFAULT_SPEED),
        }

    @callback
    def async_get_supported_voices(self, language):
        return [tts.Voice(key, name) for key, name in VOICES.items()]

    async def async_get_tts_audio(self, message, language, options):
        """The whole answer at once."""
        response = await self._open(message, options)
        if response is not None:
            try:
                async with response:
                    return "mp3", await response.read()
            except (aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.warning("Kokoro stopped answering (%s), using Piper", type(err).__name__)
        return await self._piper(message)

    async def async_stream_tts_audio(self, request):
        """Sound as it is made, so that a long answer does not start late."""
        message = "".join([part async for part in request.message_gen])
        response = await self._open(message, request.options)
        if response is None:
            extension, data = await self._piper(message)
            return tts.TTSAudioResponse(extension, _once(data))
        return tts.TTSAudioResponse("mp3", _chunks(response))

    async def _open(self, message, options) -> aiohttp.ClientResponse | None:
        """The running answer from Kokoro, or None if it cannot be reached."""
        if not self._url:
            return None
        options = options or {}
        voice = options.get(tts.ATTR_VOICE)
        body = {
            "model": "kokoro", "voice": voice if voice in VOICES else DEFAULT_VOICE,
            "input": speakable(message, PAUSE), "response_format": "mp3", "stream": True,
            "volume_multiplier": float(options.get(VOLUME, DEFAULT_VOLUME)),
            "speed": float(options.get(SPEED, DEFAULT_SPEED)),
        }
        try:
            response = await async_get_clientsession(self.hass).post(
                f"{self._url}/v1/audio/speech", json=body, timeout=TIMEOUT)
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.warning("Kokoro not reachable (%s), using Piper", type(err).__name__)
            return None
        if response.status != 200:
            _LOGGER.warning("Kokoro answered HTTP %s, using Piper", response.status)
            response.release()
            return None
        return response

    async def _piper(self, message):
        return await tts.async_get_media_source_audio(self.hass, tts.generate_media_source_id(
            self.hass, speakable(message), FALLBACK_TTS, FALLBACK_TTS_LANGUAGE,
            {tts.ATTR_VOICE: FALLBACK_TTS_VOICE}))


async def _once(data):
    yield data


async def _chunks(response):
    async with response:
        async for chunk in response.content.iter_chunked(4096):
            yield chunk
