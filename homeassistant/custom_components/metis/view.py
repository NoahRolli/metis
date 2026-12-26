"""Camera commands for Daedalus, the 3D twin of the flat.

"show me the bay window", "show the top view of the kitchen", "closer",
"further", "overview". Parsed here, resolved and executed by Daedalus.
"""

from __future__ import annotations

import re

_SHOW = re.compile(
    r"^(?:show|display) (?:me )?(?:the )?(?:(front|top|side) (?:view )?(?:of )?(?:the )?)?(.+?)"
    r"(?:(?: from)?(?: the)? (front|top|side) view)?$"
)
_CLOSER = {"closer", "zoom in", "go closer", "move closer", "bigger", "larger", "nearer"}
_FURTHER = {"further", "farther", "zoom out", "further away", "smaller", "move back", "go back"}
_OVERVIEW = {"overview", "show everything", "show the whole flat", "show the whole apartment",
             "reset view", "reset the view", "whole flat", "whole apartment"}
# Never camera commands: they belong to Home Assistant (screen saver, screen)
_NOT_VIEW = ("screensaver", "screen saver", "screen", "display", "panel")


_COUNT = {"twice": 2, "two times": 2, "2 times": 2, "three times": 3, "3 times": 3, "thrice": 3,
          "a lot": 2, "much": 2, "way": 3, "a bit": 0.5, "a little": 0.5, "slightly": 0.5}


def _amount(clean: str) -> tuple[str, float]:
    """Splits "twice closer", "closer two times", "a bit closer" into ("closer", factor)."""
    for words, n in sorted(_COUNT.items(), key=lambda x: -len(x[0])):
        if clean.startswith(words + " "):
            return clean[len(words) + 1:], n
        if clean.endswith(" " + words):
            return clean[: -len(words) - 1], n
    return clean, 1


def parse(clean: str) -> dict | None:
    """clean: lower case, no punctuation. Returns the Daedalus view command or None."""
    core, amount = _amount(clean)
    if core in _CLOSER:
        return {"op": "closer", "amount": amount}
    if core in _FURTHER:
        return {"op": "further", "amount": amount}
    if clean in _OVERVIEW:
        return {"op": "overview"}
    m = _SHOW.match(clean)
    if not m:
        return None
    target = m.group(2).strip()
    if not target or any(w in target for w in _NOT_VIEW):
        return None
    return {"op": "show", "target": target[:80], "mode": m.group(1) or m.group(3) or "front"}


def speech(cmd: dict, status: int, label: str | None) -> str:
    if status == 404:
        return f"I don't know {cmd.get('target')} in the model."
    if status != 200:
        return "Daedalus is not reachable."
    if cmd["op"] == "show":
        return f"Showing {label or cmd['target']}."
    return {"closer": "Closer.", "further": "Further away.", "overview": "Overview."}[cmd["op"]]
