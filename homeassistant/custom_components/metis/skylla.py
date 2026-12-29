"""Forward spoken commands to the Skylla robot arm.

"Skylla, follow my hand", "tell Skylla to search for the scissors": Skylla's own
parser understands the command (park, follow, search, gripper, emergency stop ...).
Metis only recognises that the sentence is addressed to Skylla and passes the words on
to rest_command.skylla_command, which posts them to Skylla with the Metis bearer token.
"""

from __future__ import annotations

import logging

# How Whisper usually spells "Skylla"; "skill up" and "scylla" are the common ones.
_NAMES = ["skylla", "scylla", "skyla", "skylar", "skyler", "skilla", "skiller", "skill up", "skill a"]
_WIDE = _NAMES + ["skill", "scaler", "scala", "sailor", "killer", "robot arm", "the robot arm", "the arm"]

import re

_LOGGER = logging.getLogger(__name__)


def _alt(names: list[str]) -> str:
    return "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True))


# "tell/ask Skylla (to) <command>" — wide name list, because it is explicitly addressed
_TELL = re.compile(rf"^(?:please )?(?:tell|ask) (?:{_alt(_WIDE)})(?: to| that (?:it|she) should)? (.+)$")
# Direct address "Skylla <command>" (comma already stripped) — tight name list to avoid false hits
_ADDR = re.compile(rf"^(?:{_alt(_NAMES)}) (.+)$")


def parse(clean: str) -> str | None:
    """clean: lower case, no punctuation. Returns the command text for Skylla, or None."""
    for pattern in (_TELL, _ADDR):
        m = pattern.match(clean)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return None


async def command(hass, text: str) -> str:
    """Send the command to Skylla and return its spoken reply."""
    try:
        resp = await hass.services.async_call(
            "rest_command", "skylla_command", {"text": text},
            blocking=True, return_response=True,
        )
    except Exception:  # noqa: BLE001 - service missing or Skylla down: just say so
        return "Sorry, Skylla did not respond."
    if not resp or resp.get("status") not in (200, 201):
        return "Sorry, Skylla did not respond."
    content = resp.get("content")
    message = content.get("message") if isinstance(content, dict) else None
    return message or "Done."
