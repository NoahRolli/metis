"""Learned mishearings from the journal corrections ("ddos" -> "daedalus").

Daedalus derives them carefully from thumbs down + correction (never words that
appear in working commands). Metis rewrites the transcript before handling it; the
journal keeps the original. Refreshed in the background, never delays an answer.
"""

from __future__ import annotations

import dataclasses
import re
import time

import aiohttp
from homeassistant.helpers.aiohttp_client import async_get_clientsession

REFRESH = 300.0  # seconds


class Fixes:
    def __init__(self, url: str, token: str) -> None:
        self._url, self._token = url, token
        self._rules: list[tuple[re.Pattern, str]] = []
        self._loaded = 0.0
        self._busy = False

    def apply(self, hass, user_input):
        """user_input with learned replacements (same object if nothing applies)."""
        if self._url and self._token and not self._busy and time.monotonic() - self._loaded > REFRESH:
            self._busy = True
            hass.async_create_background_task(self._refresh(hass), "metis_fixes")
        text = user_input.text
        for pattern, target in self._rules:
            text = pattern.sub(target, text)
        return user_input if text == user_input.text else dataclasses.replace(user_input, text=text)

    async def _refresh(self, hass) -> None:
        try:
            async with async_get_clientsession(hass).post(
                f"{self._url}/api/metis/fixes", json={},
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self._rules = [
                        (re.compile(r"\b" + r"\s+".join(map(re.escape, f["from"].split())) + r"\b", re.I), f["to"])
                        for f in data.get("fixes", [])[:500]
                        if f.get("from") and f.get("to")
                    ]
                    self._loaded = time.monotonic()
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError):
            self._loaded = time.monotonic() - REFRESH + 60  # try again in a minute
        finally:
            self._busy = False
