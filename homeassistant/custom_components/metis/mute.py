"""Mute by voice: "mute" switches off the microphones of all voice satellites.

Uses the satellites' own mute switch (switch.*_mute of the ESPHome devices). A muted
satellite hears nothing, not even its wake word, so there is no voice command to undo
it: the button on the wall panel does that (nous-panel, system/metis_mute.py).
"""

from __future__ import annotations

import asyncio
import re

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

DELAY = 3.0  # seconds: let the satellite hand the answer to Orpheus first
_MUTE = re.compile(
    r"^(?:please )?(?:(?:go|switch|turn) (?:to |on )?)?(?:mute|moot)"
    r"(?: (?:yourself|metis|microphones?|the microphones?|mic|the mic|mode))?(?: please)?$"
)


def parse(clean: str) -> bool:
    """clean: lower case, no punctuation. "mute the music" is not meant for Metis itself."""
    return bool(_MUTE.match(clean))


def switches(hass) -> list[str]:
    """Mute switches of all reachable satellites."""
    found = []
    for entry in er.async_get(hass).entities.values():
        if entry.platform == "esphome" and entry.domain == "switch" and entry.entity_id.endswith("_mute"):
            state = hass.states.get(entry.entity_id)
            if state is not None and state.state in ("on", "off"):
                found.append(entry.entity_id)
    return sorted(found)


async def _later(hass, entities: list[str]) -> None:
    await asyncio.sleep(DELAY)
    try:
        await hass.services.async_call("switch", "turn_on", {"entity_id": entities}, blocking=True)
    except HomeAssistantError:
        pass  # the panel shows the real state


def start(hass) -> list[str]:
    """Mutes shortly after the answer. Returns the switches; empty = none reachable."""
    entities = switches(hass)
    if entities:
        hass.async_create_background_task(_later(hass, entities), "metis_mute")
    return entities
