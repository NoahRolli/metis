"""Turns a written answer into one that can be read out: no markup, lists as sentences."""

from __future__ import annotations

import re

_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_LIST = re.compile(r"^\s*(?:[-*•+]|#{1,6})\s+")
_MARKS = re.compile(r"[*_`~|<>\[\]{}\\]+")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+")


def speakable(text: str, pause: str = " ") -> str:
    """pause: what the voice gets between paragraphs (blank lines), a space for none."""
    parts = [_plain(part) for part in re.split(r"\n\s*\n", text)]
    return pause.join(part for part in parts if part) or text.strip()


def _plain(text: str) -> str:
    text = _URL.sub("a link", _LINK.sub(r"\1", text))
    lines = []
    for line in text.splitlines():
        line = _EMOJI.sub("", _MARKS.sub("", _LIST.sub("", line)))
        line = " ".join(line.split())
        if line:  # a heading or list entry ends like a sentence, so the voice pauses
            lines.append(line if line[-1] in ".!?:;,\"')" else line + ".")
    return " ".join(lines)
