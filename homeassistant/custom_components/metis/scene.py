"""Scenes by voice. "Good night": every light off, only the bed lamp stays on.

Lights are listed by hand: Home Assistant also counts the LED rings of the voice
satellites as lights. A new lamp must be added here. The plant lamps are plugs
with their own schedule and stay as they are.
"""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError

NIGHT_ON = ["light.bed_1"]
NIGHT_OFF = [
    "light.alexandria", "light.entrance_1", "light.living_room_1", "light.kitchen_1",
    "light.kitchen_2", "light.tolomeo", "light.bedroom_main", "light.bed_2",
]


async def good_night(hass, context) -> bool:
    """Bed lamp first, so it never gets completely dark. True if Home Assistant accepted both."""
    ok = True
    for service, entities in (("turn_on", NIGHT_ON), ("turn_off", NIGHT_OFF)):
        try:
            await hass.services.async_call(
                "light", service, {"entity_id": entities}, blocking=True, context=context,
            )
        except HomeAssistantError:
            ok = False
    return ok
