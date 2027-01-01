"""Journal: sends each turn to Daedalus on Olymp (stored encrypted there, for feedback).

Runs in the background and never delays or breaks an answer. Transcripts never go to
the Home Assistant log. Sentences starting with a word from PRIVATE_WORDS are skipped.
"""

from __future__ import annotations

import logging
import re

import aiohttp
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import JOURNAL_TIMEOUT, PRIVATE_WORDS

_LOGGER = logging.getLogger(__name__)
MAX_SPEECH = 8000  # characters, the same limit as in Daedalus: a longer entry would be rejected


class Journal:
    def __init__(self, url: str | None, token: str | None) -> None:
        self._url = (url or "").strip().rstrip("/")
        self._token = (token or "").strip()

    def send(self, hass, user_input, result, turn: dict) -> None:
        words = re.sub(r"[^a-z0-9\s]", " ", user_input.text.lower()).split()
        if not (self._url and self._token and words) or words[0] in PRIVATE_WORDS:
            return
        speech = (result.response.speech or {}).get("plain", {}).get("speech") or None
        entry = {
            "heard": user_input.text[:1000],
            "outcome": turn.get("outcome", "noise"),
            "device": (user_input.device_id or "")[:80] or None,
            "action": turn.get("action"),
            "targets": [str(t) for t in turn.get("targets", [])][:20],
            "confidence": turn.get("confidence"),
            "speech": speech[:MAX_SPEECH] if speech else None,
            "session": turn.get("session"),
        }
        hass.async_create_background_task(self._post(hass, entry), "metis_journal")

    async def view(self, hass, cmd: dict) -> tuple[int, str | None]:
        """Sends a camera command to Daedalus and waits briefly for the answer."""
        if not (self._url and self._token):
            return 0, None
        session = async_get_clientsession(hass)
        try:
            async with session.post(
                f"{self._url}/api/view", json=cmd,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=3),
            ) as resp:
                data = await resp.json(content_type=None) if resp.status == 200 else {}
                return resp.status, data.get("label")
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return 0, None

    async def _post(self, hass, entry: dict) -> None:
        session = async_get_clientsession(hass)
        try:
            async with session.post(
                f"{self._url}/api/metis/turns",
                json=entry,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=JOURNAL_TIMEOUT),
            ) as resp:
                if resp.status != 200:
                    _LOGGER.warning("Journal rejected the entry (HTTP %s)", resp.status)
        except (aiohttp.ClientError, TimeoutError) as err:
            # Only the error type, never the transcript
            _LOGGER.warning("Journal not reachable (%s)", type(err).__name__)
