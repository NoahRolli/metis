"""Follow-up listening via the satellite's own firmware.

The Voice PE reopens its microphone as soon as its local playback ends, while
Orpheus is still speaking, and then hears the tail of the answer. Satellites with
the Metis firmware expose a "Follow-up" switch: Metis turns it on instead of
asking for continue_conversation, and the firmware waits until Orpheus is quiet
before it listens again. Satellites without the switch keep the old behaviour.
"""

from __future__ import annotations

from homeassistant.helpers import entity_registry as er

SUFFIX = "_follow_up"


def _switch_for(hass, device_id: str | None) -> str | None:
    if not device_id:
        return None
    registry = er.async_get(hass)
    for entry in er.async_entries_for_device(registry, device_id):
        if entry.domain == "switch" and entry.entity_id.endswith(SUFFIX):
            return entry.entity_id
    return None


async def arm(hass, device_id: str | None) -> bool:
    """Turns the satellite's follow-up switch on. False if it has none."""
    entity_id = _switch_for(hass, device_id)
    if entity_id is None:
        return False
    state = hass.states.get(entity_id)
    if state is None or state.state in ("unavailable", "unknown"):
        return False
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    return True
