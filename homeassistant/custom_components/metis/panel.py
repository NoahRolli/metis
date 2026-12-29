"""Wall panel by voice: "open Pallas", "go back home", "reload the page", "screen off".

Handled inside Metis (not as Home Assistant sentence triggers): the pipeline would
answer those before Metis, so the conversation ended and nothing reached the journal.
Home Assistant only forwards the app key to the panel (rest_command.nous_panel_nav);
which URL belongs to it is known only to the panel extension.
"""

from __future__ import annotations

import re

APPS = {
    "homeassistant": ("Home Assistant", ["home assistant"]),
    "music": ("Music Assistant", ["music assistant", "music app", "music"]),
    "daedalus": ("Daedalus", ["daedalus", "dedalus", "daedalos", "3d model", "three d model",
                              "apartment model", "model"]),
    "metis": ("the Metis journal", ["metis journal", "metis log", "voice journal", "journal", "metis"]),
    "pallas": ("Pallas", ["pallas", "palace", "palas", "knowledge base", "notes"]),
    # Whisper has no idea of "Nous": its usual spellings. The key stays "olymp" (panel, nous-screen).
    "olymp": ("Nous", ["nous", "noose", "noos", "nus", "nose", "news", "olymp", "olympus", "olympe",
                       "server dashboard", "servers"]),
    # Whisper hears "Skylla" in many ways; "skill up" and "scylla" are the usual ones.
    "skylla": ("Skylla", ["skylla", "scylla", "skyla", "skylar", "skyler", "skilla", "skiller",
                          "skill up", "skill a", "skill", "scaler", "scala", "scallop", "sclop", "scalop",
                          "scallup", "sailor", "killer",
                          "robot arm", "the robot arm", "the arm", "arm"]),
}
_OPEN = re.compile(r"^(?:please )?(?:open|launch|go to|switch to|bring up|show(?: me)?) (?:the )?(.+)$")
_HOME = re.compile(
    r"^(?:(?:go|get|return|take me|bring me) )?(?:back )?(?:to )?(?:the )?"
    r"(?:home|start|homescreen)(?: (?:screen|page))?$"
    r"|^(?:open|show) (?:the )?(?:home screen|homescreen|start page|start screen)$"
)
_RELOAD = re.compile(r"^(?:reload|refresh) (?:the )?(?:page|panel|screen|display)$")
_DEV = r"(?:the )?(?:screen|display|panel)"
_SAVER = r"(?:the )?(?:screensaver|screen saver)"
# Screen state for nous-screen (rest_command.nous_screen); order matters: saver first
_SCREEN = [
    (re.compile(rf"^(?:(?:stop|close|end|exit|deactivate) {_SAVER}|(?:turn|switch) off {_SAVER}|{_SAVER} off)$"), "active"),
    (re.compile(rf"^(?:(?:start|show|activate) {_SAVER}|(?:turn|switch) on {_SAVER})$"), "saver"),
    (re.compile(rf"^(?:shut ?down(?: {_DEV})?|(?:turn|switch) off {_DEV}|{_DEV} off)$"), "off"),
    (re.compile(rf"^(?:wake up(?: {_DEV})?|(?:turn|switch) on {_DEV}|{_DEV} on)$"), "active"),
]
SCREEN_SPEECH = {"active": "Screen on.", "saver": "Screensaver on.", "off": "Screen off."}


def parse_screen(clean: str) -> str | None:
    """Screen state ("active", "saver", "off") or None."""
    for pattern, state in _SCREEN:
        if pattern.match(clean):
            return state
    return None


def parse(clean: str) -> str | None:
    """clean: lower case, no punctuation. Returns the app key, "home", "reload" or None."""
    if _RELOAD.match(clean):
        return "reload"
    if _HOME.match(clean) and clean not in ("home", "start"):
        return "home"
    m = _OPEN.match(clean)
    if m:
        target = m.group(1).removesuffix(" app").strip()
        for key, (_, names) in APPS.items():
            if target in names:
                return key
    return None


def speech(key: str, ok: bool) -> str:
    if not ok:
        return "Sorry, the panel did not respond."
    if key == "reload":
        return "Reloading."
    if key == "home":
        return "Back to the home screen."
    return f"Opening {APPS[key][0]}."


async def call(hass, service: str, data: dict) -> bool:
    """rest_command.nous_panel_nav / nous_screen; True if the panel answered 200."""
    try:
        resp = await hass.services.async_call(
            "rest_command", service, data, blocking=True, return_response=True,
        )
    except Exception:  # noqa: BLE001 - service missing or panel down: just say so
        return False
    return bool(resp) and resp.get("status") == 200
